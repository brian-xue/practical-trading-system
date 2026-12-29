"""List prices in USD per million tokens, from official pricing pages read on 2026-12-29, in force
from 2027-01-01. Kept in step with ``scripts/p6_ai_costs_rev5.py`` by a test."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Price:
    provider: str
    p_in: float
    p_out: float
    p_cache_read: float
    cache_write_mult: float = 0.0  # 0 = no write charge
    batch_discount: float = 0.5


PRICES: dict[str, Price] = {
    "claude-haiku-5-5": Price("anthropic", 0.10, 0.50, 0.01, 1.25),
    "claude-sonnet-5-6": Price("anthropic", 2.00, 10.00, 0.10, 1.25),
    "claude-opus-5-6": Price("anthropic", 4.00, 20.00, 0.20, 1.25),
    "gpt-6-luna": Price("openai", 0.10, 0.50, 0.01),
    "gpt-6.1-terra": Price("openai", 1.00, 5.00, 0.05),
    "gemini-3.5-flash-lite": Price("google", 0.30, 2.50, 0.03),
    "gemini-3.8-flash": Price("google", 1.50, 7.50, 0.15),
    "mock": Price("mock", 0.0, 0.0, 0.0),
}


def call_cost(
    model: str, tok_in: int, tok_out: int, *, cache_read: int = 0, cache_write: int = 0, batch: bool = False
) -> float:
    """Cost of one call. ``tok_in`` excludes cached tokens; thinking tokens count as output."""
    p = PRICES[model]
    usd = (
        tok_in * p.p_in
        + cache_read * p.p_cache_read
        + cache_write * p.p_in * (p.cache_write_mult or 1.0)
        + tok_out * p.p_out
    ) / 1e6
    return usd * (p.batch_discount if batch else 1.0)


def worst_case_cost(model: str, tok_in_estimate: int, max_out: int) -> float:
    """Upper bound used before a call: all input uncached, output at the ``max_out`` cap."""
    return call_cost(model, tok_in_estimate, max_out)
