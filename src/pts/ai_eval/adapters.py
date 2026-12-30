"""Model adapters (revision 5.1, 2026-12-30).

``MockAdapter`` is deterministic and offline. The three provider adapters speak plain HTTPS with
the standard library, so no provider SDK has to be installed, and every network exchange goes
through ``TRANSPORT``, which the tests replace with a stub. A provider adapter refuses to send
anything unless ``live=True`` AND ``PTS_AI_EVAL_ALLOW_PAID=1`` AND a ``Budget`` can cover the
call's worst case AND the provider's standard key variable is set on the machine where the owner
approved the run. Nothing in this repository sets any of these, and no key is ever logged.

Status of each adapter (be plain about it):

- ``AnthropicAdapter`` (Messages API) and ``AnthropicBatch`` (Message Batches API, half price):
  request and response shapes follow the official API reference; tested here only against stubs.
- ``OpenAIAdapter`` (Responses API) and ``GeminiAdapter`` (generateContent): request shapes follow
  the official references read on 2026-12-30; tested only against stubs, standard price, no batch.
  The first live use of each should be a one-item smoke run with a cap of a few cents.

Billing on failure: an HTTP 4xx answer means the provider refused the request and did not bill
it, so the pending charge is refunded. Anything else after the request left (timeout, dropped
connection, 5xx, an unreadable answer) keeps the whole worst case on the ledger.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, replace

from .budget import Budget
from .prices import PRICES, call_cost, worst_case_cost


@dataclass(frozen=True)
class Request:
    task: str  # e.g. "X1"
    item_id: str
    system: str
    user: str
    max_out: int = 1200
    batch: bool = False
    attempt: int = 1  # revision 5.3: a resend of a cut-off answer is attempt 2 or 3 (a new call id)


# Answer caps (``max_out``). Revision 5.3: on Claude Haiku 5.5 / Sonnet 5.6 / Opus 5.6, OpenAI
# reasoning models and Gemini thinking models the cap covers thinking *and* the visible answer, and
# thinking is on by default (Sonnet 5.6 cannot turn it off). The revision 5.2 caps (X1 1,500, X2 300)
# left little or no room for thinking, so a cut-off answer would have scored as a model failure.
# Each cap is the longest expected answer plus headroom for low-effort thinking; a cap only bounds
# the worst case, typical spend follows the tokens actually produced.
CAPS = {
    "X1": 4000,  # 10 fields as JSON with verbatim quotes: about 700-1,200 answer tokens
    "X2": 1000,  # one short JSON object: about 100-200 answer tokens
    "X6_summary": 3000,  # summary of up to about 900 tokens
    "X6_quiz": 6000,  # 10 questions + 3-6 risks with quotes: about 2,000-2,500 answer tokens
}
# A resend of a cut-off answer doubles the item's previous cap, never above this.
RESEND_CAP_MAX = 16000
MAX_ATTEMPTS = 3  # the first call and at most two capped resends

# Stop values that mean the answer was cut off by the cap (or the context), not finished by the model.
TRUNCATION_STOPS = frozenset(
    {
        "max_tokens",  # Anthropic
        "model_context_window_exceeded",  # Anthropic
        "incomplete:max_output_tokens",  # OpenAI Responses (adapter's own form)
        "MAX_TOKENS",  # Gemini finishReason
    }
)


def is_truncated(stop: str | None) -> bool:
    return stop in TRUNCATION_STOPS


@dataclass(frozen=True)
class Response:
    text: str
    tok_in: int
    tok_out: int
    cache_read: int = 0
    cache_write: int = 0
    usd: float = 0.0
    model: str = "mock"
    stop: str | None = None


class LiveCallRefused(RuntimeError):
    pass


class TransportError(RuntimeError):
    def __init__(self, status: int | None, message: str):
        super().__init__(f"HTTP {status}: {message}")
        self.status = status


def _urllib_transport(method: str, url: str, headers: dict, body: dict | None, timeout: float = 300):
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        raise TransportError(exc.code, exc.read().decode("utf-8", "replace")[:500]) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TransportError(None, str(exc)) from None


# (method, url, headers, body) -> response text. Tests replace this with a stub.
TRANSPORT: Callable[..., str] = _urllib_transport
SLEEP: Callable[[float], None] = time.sleep


def approx_tokens(text: str) -> int:
    """Rough count (4 characters per token) used only for the pre-call worst-case bound."""
    return max(1, len(text) // 4)


def call_id_for(model: str, req: Request) -> str:
    key = [model, req.task, req.item_id, req.system, req.user]
    if req.attempt > 1:  # a resend is a new call; the first attempt keeps its revision 5 id
        key.append(f"attempt:{req.attempt}")
    h = hashlib.sha256(json.dumps(key).encode()).hexdigest()
    return h[:16]


_call_id = call_id_for  # earlier name, kept for the revision 5 tests


class StaleRecord(RuntimeError):
    """A saved answer does not belong to this request (other document, prompt, model or settings)."""


def binding_for(model: str | None, req: Request, effort: str | None = None) -> str:
    """Revision 5.4 (review of 5.3): what a saved answer is an answer to. Two document versions with
    one item id replayed the first answer for both. A record now carries this hash of the model,
    the effort setting, the task, the item id, the system prompt and the full user message (which
    holds the document); a replay whose hash differs is refused. The cap and the attempt are left
    out on purpose: a resend of a cut-off answer is the same question with more room."""
    key = [model, effort, req.task, req.item_id, req.system, req.user]
    return hashlib.sha256(json.dumps(key).encode()).hexdigest()[:24]


def adapter_binding(adapter, req: Request) -> str:
    own = getattr(adapter, "binding_for_request", None)  # a replay adapter answers for its record
    if own is not None:
        return own(req)
    return binding_for(getattr(adapter, "model", None), req, getattr(adapter, "effort", None))


class MockAdapter:
    """Returns canned output from ``responder(request)``; token counts are approximated so the
    cost path is exercised, priced at the ``as_model`` list price but never billed."""

    def __init__(self, responder: Callable[[Request], str | tuple], as_model: str = "mock"):
        self.responder = responder
        self.model = as_model

    def call(self, req: Request, budget: Budget | None = None) -> Response:
        out = self.responder(req)  # text, or (text, stop) to simulate a cut-off answer
        text, stop = out if isinstance(out, tuple) else (out, None)
        ti, to = approx_tokens(req.system + req.user), approx_tokens(text)
        usd = call_cost(self.model, ti, to, batch=req.batch) if self.model in PRICES else 0.0
        cid = call_id_for(self.model, req)
        if budget is not None:  # a mock spends nothing; it logs what the call would have cost
            budget.reserve(cid, req.task, 0.0)
            budget.settle(
                cid,
                req.task,
                {
                    "model": f"mock:{self.model}",
                    "item": req.item_id,
                    "tok_in": ti,
                    "tok_out": to,
                    "usd": 0.0,
                    "would_cost_usd": round(usd, 6),
                },
            )
        return Response(text, ti, to, usd=0.0, model=f"mock:{self.model}", stop=stop)


# Thinking and reasoning tokens are billed as output and can exceed the visible answer, so the
# bound reserves this multiple of max_out for providers whose cap may not cover thinking.
# Revision 5.3: Google's thinking guide (read 2026-12-30) says maxOutputTokens includes thought
# tokens, so 3.0 is now only extra caution in the pre-call reservation; it is kept (a reservation
# is a guard, and loosening it is not needed: Gemini runs one call at a time).
THINKING_ALLOWANCE = {"anthropic": 1.0, "openai": 1.0, "google": 3.0}


def worst_case(model: str, req: Request) -> float:
    p = PRICES[model]
    out = int(req.max_out * THINKING_ALLOWANCE.get(p.provider, 1.0))
    return worst_case_cost(model, approx_tokens(req.system + req.user) * 2, out) * (
        p.batch_discount if req.batch else 1.0
    )


def _guard(model: str, req: Request, budget: Budget | None, live: bool) -> str:
    if not live or os.environ.get("PTS_AI_EVAL_ALLOW_PAID") != "1":
        raise LiveCallRefused(
            "paid calls are off: needs live=True and PTS_AI_EVAL_ALLOW_PAID=1 (owner approval)"
        )
    if budget is None:
        raise LiveCallRefused("paid calls need a Budget with a cap")
    cid = call_id_for(model, req)
    if budget.already_paid(cid):
        raise LiveCallRefused(f"call {cid} ({req.item_id}) is already on the ledger; not paying twice")
    budget.reserve(cid, req.task, worst_case(model, req))
    return cid


def _key(var: str) -> str:
    k = os.environ.get(var, "").strip()
    if not k:
        raise LiveCallRefused(f"{var} is not set on this machine")
    return k


class _HttpAdapter:
    provider = ""
    key_var = ""

    def __init__(self, model: str, *, live: bool = False, effort: str = "low"):
        if PRICES[model].provider != self.provider:
            raise ValueError(f"{model} is not a {self.provider} model")
        self.model, self.live, self.effort = model, live, effort

    # subclasses: build(req) -> (url, headers, body); parse(obj) -> (text, tin, tout, cread, cwrite, stop)
    def call(self, req: Request, budget: Budget | None = None) -> Response:
        cid = _guard(self.model, req, budget, self.live)
        try:
            url, headers, body = self.build(req, _key(self.key_var))
        except LiveCallRefused:
            budget.release(cid)
            raise
        budget.dispatch(cid, req.task, {"model": self.model, "item": req.item_id})
        try:
            raw = TRANSPORT("POST", url, headers, body)
        except TransportError as exc:
            if exc.status is not None and 400 <= exc.status < 500:
                budget.release(cid, req.task, str(exc))
            else:
                budget.charge_uncertain(
                    cid, req.task, {"model": self.model, "item": req.item_id, "error": str(exc)[:200]}
                )
            raise
        try:
            obj = json.loads(raw)
            text, tin, tout, cr, cw, stop = self.parse(obj)
        except Exception as exc:  # answered but unreadable: assume it was billed
            budget.charge_uncertain(
                cid,
                req.task,
                {"model": self.model, "item": req.item_id, "error": f"unreadable answer: {exc}"[:200]},
            )
            raise
        usd = call_cost(self.model, tin, tout, cache_read=cr, cache_write=cw)
        budget.settle(
            cid,
            req.task,
            {
                "model": self.model,
                "item": req.item_id,
                "tok_in": tin,
                "tok_out": tout,
                "cache_read": cr,
                "cache_write": cw,
                "usd": round(usd, 6),
                "stop_reason": stop,
                **model_check(self.model, self.returned_model(obj)),
            },
        )
        return Response(text, tin, tout, cr, cw, usd, self.model, stop)

    @staticmethod
    def returned_model(obj: dict) -> str | None:
        return obj.get("model")


def model_check(requested: str, returned: str | None) -> dict:
    """Providers can route a retired name to another model (and price). Record the name the API
    returned and flag a mismatch, so a run on the wrong model is visible in the ledger. A dated
    snapshot of the requested name (``gpt-6-luna-2026-...``) is not a mismatch."""
    if not returned:
        return {}
    r = returned.removeprefix("models/")
    same = r == requested or r.startswith(requested + "-")
    return {"model_returned": r} if same else {"model_returned": r, "model_mismatch": True}


class AnthropicAdapter(_HttpAdapter):
    """Claude Messages API, ``POST /v1/messages``. ``input_tokens`` excludes cached tokens."""

    provider, key_var = "anthropic", "ANTHROPIC_API_KEY"
    URL = "https://api.anthropic.com/v1/messages"

    def params(self, req: Request) -> dict:
        return {
            "model": self.model,
            "max_tokens": req.max_out,
            "system": req.system,
            "messages": [{"role": "user", "content": req.user}],
            "output_config": {"effort": self.effort},
        }

    def headers(self, key: str) -> dict:
        return {"x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"}

    def build(self, req, key):
        return self.URL, self.headers(key), self.params(req)

    @staticmethod
    def parse(m: dict):
        u = m["usage"]
        if m.get("stop_reason") == "refusal":
            text = '{"refusal": true}'
        else:
            text = "".join(b.get("text", "") for b in m.get("content", []) if b.get("type") == "text")
        return (
            text,
            u["input_tokens"],
            u["output_tokens"],
            u.get("cache_read_input_tokens") or 0,
            u.get("cache_creation_input_tokens") or 0,
            m.get("stop_reason"),
        )


class OpenAIAdapter(_HttpAdapter):
    """OpenAI Responses API, ``POST /v1/responses``. ``input_tokens`` includes cached tokens, so
    the cached part is split out before pricing; ``max_output_tokens`` includes reasoning."""

    provider, key_var = "openai", "OPENAI_API_KEY"
    URL = "https://api.openai.com/v1/responses"

    def build(self, req, key):
        body = {
            "model": self.model,
            "instructions": req.system,
            "input": req.user,
            "max_output_tokens": req.max_out,
            "reasoning": {"effort": self.effort},
            "text": {"format": {"type": "json_object"}},
            "store": False,
        }
        return self.URL, {"authorization": f"Bearer {key}", "content-type": "application/json"}, body

    @staticmethod
    def parse(r: dict):
        u = r["usage"]
        cached = (u.get("input_tokens_details") or {}).get("cached_tokens") or 0
        text = "".join(
            c.get("text", "")
            for o in r.get("output", [])
            if o.get("type") == "message"
            for c in o.get("content", [])
            if c.get("type") == "output_text"
        )
        stop = r.get("status")
        if (r.get("incomplete_details") or {}).get("reason"):
            stop = f"incomplete:{r['incomplete_details']['reason']}"
        return text, u["input_tokens"] - cached, u["output_tokens"], cached, 0, stop


class GeminiAdapter(_HttpAdapter):
    """Gemini API ``models/{model}:generateContent``. Thinking tokens (``thoughtsTokenCount``) are
    billed as output; ``promptTokenCount`` includes cached tokens."""

    provider, key_var = "google", "GEMINI_API_KEY"
    URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

    def build(self, req, key):
        body = {
            "systemInstruction": {"parts": [{"text": req.system}]},
            "contents": [{"role": "user", "parts": [{"text": req.user}]}],
            "generationConfig": {
                "maxOutputTokens": req.max_out,
                "responseMimeType": "application/json",
                "thinkingConfig": {"thinkingLevel": self.effort},
            },
        }
        return (
            self.URL.format(model=self.model),
            {"x-goog-api-key": key, "content-type": "application/json"},
            body,
        )

    @staticmethod
    def parse(r: dict):
        u = r["usageMetadata"]
        cached = u.get("cachedContentTokenCount") or 0
        cand = (r.get("candidates") or [{}])[0]
        text = "".join(
            p.get("text", "") for p in (cand.get("content") or {}).get("parts", []) if not p.get("thought")
        )
        out = (u.get("candidatesTokenCount") or 0) + (u.get("thoughtsTokenCount") or 0)
        return text, u["promptTokenCount"] - cached, out, cached, 0, cand.get("finishReason")

    @staticmethod
    def returned_model(obj: dict) -> str | None:
        return obj.get("modelVersion")


ADAPTERS = {"anthropic": AnthropicAdapter, "openai": OpenAIAdapter, "google": GeminiAdapter}


def provider_adapter(model: str, *, live: bool, effort: str = "low"):
    return ADAPTERS[PRICES[model].provider](model, live=live, effort=effort)


class BatchNotCollected(RuntimeError):
    """The batch was submitted (and its worst case is on the ledger) but its results could not be
    collected now. Rerunning the same command collects it; nothing is submitted twice."""


class AnthropicBatch:
    """Message Batches API at half the list price. Every request is reserved and written to the
    ledger as pending *before* the batch is submitted; results reconcile each one. Requests that
    error or expire are refunded (not billed).

    Revision 5.2: the batch id, model, task and call ids are saved in ``state_path`` right after
    submission. While that state is not marked collected, ``run`` does not submit anything: it
    resumes polling and collecting that batch (still behind ``live``, PTS_AI_EVAL_ALLOW_PAID and the
    key, but without a second reservation). A failed poll is retried a few times and then stops
    with ``BatchNotCollected``; each answer is handed to ``sink`` as soon as it is read, so a crash
    part-way loses nothing already read; an unreadable result keeps its worst case (uncertain) and
    is written to ``<state>.unreadable.jsonl`` instead of stopping the run."""

    URL = "https://api.anthropic.com/v1/messages/batches"
    POLL_RETRIES = 5

    def __init__(
        self,
        model: str,
        *,
        live: bool = False,
        effort: str = "low",
        poll_seconds: float = 60,
        max_polls: int = 1440,
    ):
        self.inner = AnthropicAdapter(model, live=live, effort=effort)
        self.model, self.poll_seconds, self.max_polls = model, poll_seconds, max_polls
        self.resumed = False

    @staticmethod
    def open_state(state_path) -> dict | None:
        """The saved state of a submitted batch whose results were not all collected, if any."""
        from pathlib import Path

        p = Path(state_path)
        if not p.exists():
            return None
        st = json.loads(p.read_text())
        return None if st.get("collected") else st

    def run(
        self,
        reqs: list[Request],
        budget: Budget | None,
        state_path,
        sink: Callable[[str, Response], None] | None = None,
    ) -> dict[str, Response]:
        from pathlib import Path

        st = self.open_state(state_path)
        if st is not None:
            return self.resume(st, reqs, budget, state_path, sink)
        reqs = [replace(r, batch=True) for r in reqs]  # keeps attempt (revision 5.3)
        ids = {}
        try:
            for r in reqs:
                ids[call_id_for(self.model, r)] = r
                _guard(self.model, r, budget, self.inner.live)
            key = _key("ANTHROPIC_API_KEY")
        except Exception:
            for cid in ids:
                budget.release(cid) if budget else None
            raise
        for cid, r in ids.items():
            budget.dispatch(cid, r.task, {"model": self.model, "item": r.item_id, "batch": True})
        body = {"requests": [{"custom_id": cid, "params": self.inner.params(r)} for cid, r in ids.items()]}
        try:
            batch = json.loads(TRANSPORT("POST", self.URL, self.inner.headers(key), body))
        except TransportError as exc:
            if exc.status is not None and 400 <= exc.status < 500:
                for cid, r in ids.items():
                    budget.release(cid, r.task, str(exc))
            else:
                for cid, r in ids.items():
                    budget.charge_uncertain(cid, r.task, {"model": self.model, "error": str(exc)[:200]})
            raise
        Path(state_path).parent.mkdir(parents=True, exist_ok=True)
        Path(state_path).write_text(
            json.dumps(
                {
                    "batch_id": batch["id"],
                    "model": self.model,
                    "tasks": {c: r.task for c, r in ids.items()},
                    "calls": {c: r.item_id for c, r in ids.items()},
                    # revision 5.5: what each call asked, so a resume can tell a changed request
                    "bindings": {c: binding_for(self.model, r, self.inner.effort) for c, r in ids.items()},
                    "effort": self.inner.effort,
                    "collected": False,
                }
            )
        )
        out = self.collect(batch["id"], ids, budget, key, sink=sink, state_path=state_path)
        self._mark_collected(state_path)
        return out

    def resume(self, st: dict, reqs, budget, state_path, sink=None) -> dict[str, Response]:
        """Collect a batch submitted by an earlier run. Pays nothing new and submits nothing."""
        if st.get("model") != self.model:
            raise LiveCallRefused(
                f"{state_path} holds an uncollected batch for {st.get('model')}, not {self.model}"
            )
        if not self.inner.live or os.environ.get("PTS_AI_EVAL_ALLOW_PAID") != "1":
            raise LiveCallRefused("collecting a batch needs live=True and PTS_AI_EVAL_ALLOW_PAID=1")
        if budget is None:
            raise LiveCallRefused("collecting a batch needs the Budget (ledger) it was charged to")
        key = _key("ANTHROPIC_API_KEY")
        by_item = {r.item_id: replace(r, batch=True) for r in reqs}
        tasks, saved = st.get("tasks", {}), st.get("bindings")
        ids, stale = {}, {}
        for cid, item in st["calls"].items():
            cur = by_item.get(item)
            # Revision 5.5: the submitted call answers the current request only if the request is
            # the same question: same call id (model, task, item, prompt, document, attempt) and,
            # where the state saved it, the same binding (which adds the effort setting). Otherwise
            # the answer is still collected and its charge settled (it was paid), but it is kept
            # apart under its own binding and never handed to the sink for the changed request.
            same = (
                cur is not None
                and call_id_for(self.model, cur) == cid
                and (saved is None or saved.get(cid) == binding_for(self.model, cur, self.inner.effort))
                and (st.get("effort") in (None, self.inner.effort))
            )
            if same:
                ids[cid] = cur
            else:
                ids[cid] = Request(tasks.get(cid, "?"), item, "", "", 0, batch=True)
                stale[cid] = (saved or {}).get(cid)
        self.resumed = True
        self.superseded = sorted(st["calls"][c] for c in stale)
        out = self.collect(st["batch_id"], ids, budget, key, sink=sink, state_path=state_path, stale=stale)
        self._mark_collected(state_path)
        return out

    @staticmethod
    def _mark_collected(state_path) -> None:
        from pathlib import Path

        p = Path(state_path)
        st = json.loads(p.read_text())
        st["collected"] = True
        p.write_text(json.dumps(st))

    def _superseded(self, state_path, cid, item_id, binding, resp) -> None:
        """Keep a collected answer to a request that changed after submission, under its own
        binding, in ``<state>.superseded.jsonl``: it was paid for, but it answers the old question."""
        from pathlib import Path

        if state_path is None:
            return
        p = Path(str(state_path) + ".superseded.jsonl")
        rec = {
            "call_id": cid,
            "item_id": item_id,
            "binding": binding,
            "model": resp.model,
            "text": resp.text,
            "usd": resp.usd,
            "stop": resp.stop,
            "batch": True,
        }
        with p.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")

    def _get(self, url: str, h: dict, batch_id: str) -> str:
        for attempt in range(self.POLL_RETRIES):
            try:
                return TRANSPORT("GET", url, h, None)
            except TransportError as exc:
                if attempt == self.POLL_RETRIES - 1:
                    raise BatchNotCollected(
                        f"batch {batch_id}: {exc}. Its charges stay pending on the ledger; rerun the "
                        "same command to collect it (nothing is submitted again)"
                    ) from None
                SLEEP(min(self.poll_seconds, 2.0**attempt * 5))
        raise AssertionError("unreachable")

    def collect(
        self,
        batch_id: str,
        ids: dict[str, Request],
        budget: Budget,
        key: str,
        *,
        sink: Callable[[str, Response], None] | None = None,
        state_path=None,
        stale: dict[str, str | None] | None = None,
    ):
        stale = stale or {}
        h = self.inner.headers(key)
        for _ in range(self.max_polls):
            st = json.loads(self._get(f"{self.URL}/{batch_id}", h, batch_id))
            if st.get("processing_status") == "ended":
                break
            SLEEP(self.poll_seconds)
        else:
            raise BatchNotCollected(
                f"batch {batch_id} not finished; pending charges stay on the ledger; rerun the same "
                "command later to collect it"
            )
        out = {}
        for line in self._get(st["results_url"], h, batch_id).splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                cid, res = rec["custom_id"], rec["result"]
            except (ValueError, KeyError, TypeError):
                self._unreadable(state_path, line, "unreadable result line")
                continue
            r = ids.get(cid)
            if r is None:
                continue
            if res.get("type") != "succeeded":
                if budget.is_pending(cid):
                    budget.release(cid, r.task, f"batch result {res.get('type')}")
                continue
            try:
                text, tin, tout, cr, cw, stop = AnthropicAdapter.parse(res["message"])
                usd = call_cost(self.model, tin, tout, cache_read=cr, cache_write=cw, batch=True)
            except Exception as exc:  # answered but unreadable: assume it was billed
                if budget.is_pending(cid):
                    budget.charge_uncertain(
                        cid,
                        r.task,
                        {"model": self.model, "item": r.item_id, "error": f"unreadable: {exc}"[:200]},
                    )
                self._unreadable(state_path, line, str(exc))
                continue
            resp = Response(text, tin, tout, cr, cw, usd, self.model, stop)
            if cid in stale:  # revision 5.5: an answer to a request that has since changed
                self._superseded(state_path, cid, r.item_id, stale[cid], resp)
            elif sink is not None:  # write the answer first: a crash after this loses no answer
                sink(r.item_id, resp)
            if not budget.is_settled(cid):
                budget.settle(
                    cid,
                    r.task,
                    {
                        "model": self.model,
                        "item": r.item_id,
                        "tok_in": tin,
                        "tok_out": tout,
                        "usd": round(usd, 6),
                        "batch": True,
                        "stop_reason": stop,
                        **model_check(self.model, res["message"].get("model")),
                    },
                )
            out[r.item_id] = resp
        return out

    @staticmethod
    def _unreadable(state_path, line: str, why: str) -> None:
        if state_path is None:
            return
        from pathlib import Path

        p = Path(str(state_path) + ".unreadable.jsonl")
        with p.open("a") as fh:
            fh.write(json.dumps({"why": why[:200], "line": line[:20000]}) + "\n")


class RecordedAdapter:
    """Replays saved outputs (JSON lines with item_id and text) so scoring can be rerun for free.
    Revision 5.4: a saved line with a ``binding`` is replayed only for the request it answered (same
    model, prompts and document, at the effort it was recorded with; pass ``effort`` to require one);
    a line without one is replayed only with ``allow_unbound=True`` (records written before 5.4)."""

    def __init__(self, path: str, model: str, *, effort: str | None = None, allow_unbound: bool = False):
        self.model, self.effort, self.allow_unbound = model, effort, allow_unbound
        self._out = {}
        with open(path) as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    self._out[r["item_id"]] = r  # later lines win

    def binding_for_request(self, req: Request) -> str:
        r = self._out.get(req.item_id)
        if r is None:
            raise KeyError(req.item_id)
        bound = r.get("binding")
        if bound is None:
            if not self.allow_unbound:
                raise StaleRecord(f"{req.item_id}: saved answer has no binding; pass allow_unbound to replay")
            return binding_for(self.model, req, self.effort)
        effort = self.effort if self.effort is not None else r.get("effort")
        if bound != binding_for(self.model, req, effort):
            raise StaleRecord(
                f"{req.item_id}: saved answer is for another document, prompt, model or setting"
            )
        return bound

    def call(self, req: Request, budget: Budget | None = None) -> Response:
        self.binding_for_request(req)
        r = self._out[req.item_id]
        return Response(r["text"], 0, 0, model=f"recorded:{self.model}", stop=r.get("stop"))
