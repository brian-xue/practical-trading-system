"""Model adapters. ``MockAdapter`` is deterministic and offline. The provider adapters build the
request and refuse to send it unless ``live=True`` AND the environment variable
``PTS_AI_EVAL_ALLOW_PAID=1`` is set AND a ``Budget`` is supplied that can cover the worst-case cost.
No key is read here: the provider SDK reads its own standard environment variable on the
machine where the run is approved. Nothing in this repository sets any of these.
"""

from __future__ import annotations

import hashlib
import json
import os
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


class LiveCallRefused(RuntimeError):
    pass


def approx_tokens(text: str) -> int:
    """Rough count (4 characters per token) used only for the pre-call worst-case bound."""
    return max(1, len(text) // 4)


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
        call_id = _call_id(self.model, req)
        if budget is not None:  # a mock spends nothing; it logs what the call would have cost
            budget.reserve(call_id, req.task, 0.0)
            budget.settle(
                call_id,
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


def _call_id(model: str, req: Request) -> str:
    h = hashlib.sha256(json.dumps([model, req.task, req.item_id, req.system, req.user]).encode()).hexdigest()
    return h[:16]


def _guard(model: str, req: Request, budget: Budget | None, live: bool) -> str:
    if not live or os.environ.get("PTS_AI_EVAL_ALLOW_PAID") != "1":
        raise LiveCallRefused(
            "paid calls are off: needs live=True and PTS_AI_EVAL_ALLOW_PAID=1 (owner approval)"
        )
    if budget is None:
        raise LiveCallRefused("paid calls need a Budget with a cap")
    call_id = _call_id(model, req)
    budget.reserve(
        call_id, req.task, worst_case_cost(model, approx_tokens(req.system + req.user) * 2, req.max_out)
    )
    return call_id


class AnthropicAdapter:
    """Claude Messages API. Imports the ``anthropic`` SDK only when a live call is allowed."""

    def __init__(self, model: str, *, live: bool = False, effort: str = "low"):
        if PRICES[model].provider != "anthropic":
            raise ValueError(model)
        self.model, self.live, self.effort = model, live, effort

    def call(self, req: Request, budget: Budget | None = None) -> Response:
        call_id = _guard(self.model, req, budget, self.live)
        try:
            import anthropic

            msg = anthropic.Anthropic().messages.create(
                model=self.model,
                max_tokens=req.max_out,
                system=[{"type": "text", "text": req.system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": req.user}],
                output_config={"effort": self.effort},
            )
        except Exception:
            budget.release(call_id)
            raise
        if msg.stop_reason == "refusal":
            text = '{"refusal": true}'
        else:
            text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        u = msg.usage
        cr, cw = (
            getattr(u, "cache_read_input_tokens", 0) or 0,
            getattr(u, "cache_creation_input_tokens", 0) or 0,
        )
        usd = call_cost(self.model, u.input_tokens, u.output_tokens, cache_read=cr, cache_write=cw)
        budget.settle(
            call_id,
            req.task,
            {
                "model": self.model,
                "item": req.item_id,
                "tok_in": u.input_tokens,
                "tok_out": u.output_tokens,
                "cache_read": cr,
                "cache_write": cw,
                "usd": round(usd, 6),
                "stop_reason": msg.stop_reason,
            },
        )
        return Response(text, u.input_tokens, u.output_tokens, cr, cw, usd, self.model)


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


# OpenAI and Google adapters are left as documented stubs on purpose: neither SDK is installed
# here, and X1/X2 can start with Anthropic plus the deterministic baseline. The owner can add them
# in the same shape (guard -> call -> settle) once a paid run is approved.
