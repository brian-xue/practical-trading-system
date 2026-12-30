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
from dataclasses import dataclass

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
    h = hashlib.sha256(json.dumps([model, req.task, req.item_id, req.system, req.user]).encode()).hexdigest()
    return h[:16]


_call_id = call_id_for  # earlier name, kept for the revision 5 tests


class MockAdapter:
    """Returns canned output from ``responder(request)``; token counts are approximated so the
    cost path is exercised, priced at the ``as_model`` list price but never billed."""

    def __init__(self, responder: Callable[[Request], str], as_model: str = "mock"):
        self.responder = responder
        self.model = as_model

    def call(self, req: Request, budget: Budget | None = None) -> Response:
        text = self.responder(req)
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
        return Response(text, ti, to, usd=0.0, model=f"mock:{self.model}")


# Thinking and reasoning tokens are billed as output and can exceed the visible answer, so the
# bound reserves this multiple of max_out for providers whose cap may not cover thinking.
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


class AnthropicBatch:
    """Message Batches API at half the list price. Every request is reserved and written to the
    ledger as pending *before* the batch is submitted; results reconcile each one. Requests that
    error or expire are refunded (not billed). If polling stops early, the batch id is kept in
    ``state_path`` and the pending charges stay counted until ``resume`` collects the results."""

    URL = "https://api.anthropic.com/v1/messages/batches"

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

    def run(self, reqs: list[Request], budget: Budget | None, state_path) -> dict[str, Response]:
        reqs = [Request(r.task, r.item_id, r.system, r.user, r.max_out, batch=True) for r in reqs]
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
        from pathlib import Path

        Path(state_path).write_text(
            json.dumps(
                {
                    "batch_id": batch["id"],
                    "model": self.model,
                    "calls": {c: r.item_id for c, r in ids.items()},
                }
            )
        )
        return self.collect(batch["id"], ids, budget, key)

    def collect(self, batch_id: str, ids: dict[str, Request], budget: Budget, key: str):
        h = self.inner.headers(key)
        for _ in range(self.max_polls):
            st = json.loads(TRANSPORT("GET", f"{self.URL}/{batch_id}", h, None))
            if st.get("processing_status") == "ended":
                break
            SLEEP(self.poll_seconds)
        else:
            raise TimeoutError(f"batch {batch_id} not finished; pending charges stay on the ledger")
        out = {}
        for line in TRANSPORT("GET", st["results_url"], h, None).splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            cid, res = rec["custom_id"], rec["result"]
            r = ids.get(cid)
            if r is None:
                continue
            if res["type"] != "succeeded":
                budget.release(cid, r.task, f"batch result {res['type']}")
                continue
            text, tin, tout, cr, cw, stop = AnthropicAdapter.parse(res["message"])
            usd = call_cost(self.model, tin, tout, cache_read=cr, cache_write=cw, batch=True)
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
            out[r.item_id] = Response(text, tin, tout, cr, cw, usd, self.model, stop)
        return out


class RecordedAdapter:
    """Replays saved outputs (JSON lines with item_id and text) so scoring can be rerun for free."""

    def __init__(self, path: str, model: str):
        self.model = model
        self._out = {}
        with open(path) as fh:
            for line in fh:
                if line.strip():
                    r = json.loads(line)
                    self._out[r["item_id"]] = r["text"]

    def call(self, req: Request, budget: Budget | None = None) -> Response:
        return Response(self._out[req.item_id], 0, 0, model=f"recorded:{self.model}")
