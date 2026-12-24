"""Target portfolio construction, vectorised over paths (layer 3).

A target is a function of decision-time information only: the forecast f_t published at the
close of t and, for the volatility-scaled variants, close prices up to t. All builders return
weights of shape (P, m) and the gross shortfall caused by the per-name cap.

``CappedLinear`` reproduces Phase 3's ``GQPolicy("g70:lin", QLinear(), GConst(0.7))`` with
``EdgeAbove(0)`` eligibility and cap 0.25: there the estimated edge is f * H with H > 0 the
same for every asset, so eligibility is f > 0 and the relative weights are f / sum(f) over the
eligible names. ``tests/test_position_targets.py`` checks the equality against GQPolicy.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

_EPS = 1e-12


def cap_fill_rows(g, q: np.ndarray, cap: float | None) -> tuple[np.ndarray, np.ndarray]:
    """Row-wise ``harness.gq.cap_fill``: weights g * q (q rows sum to 1 or 0) with a per-name
    cap, the excess redistributed in proportion to q among uncapped names (water-filling)."""
    P, m = q.shape
    g = np.broadcast_to(np.asarray(g, float), (P,)).copy()
    w = g[:, None] * q
    short = np.zeros(P)
    if cap is None:
        return w, short
    support = q > _EPS
    n_sup = support.sum(1)
    full = (g > cap * n_sup + 1e-12) & (g > 0)
    fixed = np.zeros((P, m), bool)
    for _ in range(m + 1):
        over = (w > cap + 1e-15) & ~fixed & ~full[:, None]
        if not over.any():
            break
        fixed |= over
        rest = g - cap * fixed.sum(1)
        free = support & ~fixed
        qs = np.where(free, q, 0.0).sum(1)
        scale = np.divide(rest, qs, out=np.zeros(P), where=qs > 0)
        w = np.where(fixed, cap, np.where(free, scale[:, None] * q, 0.0))
    if full.any():
        w[full] = np.where(support[full], cap, 0.0)
        short[full] = g[full] - w[full].sum(1)
    w[g <= 0] = 0.0
    return w, short


def _norm_rows(x: np.ndarray) -> np.ndarray:
    s = x.sum(1, keepdims=True)
    return np.divide(x, s, out=np.zeros_like(x), where=s > _EPS)


@dataclass
class CappedLinear:
    """Gross ``g`` spread in proportion to the positive forecasts, capped per name."""

    g: float = 0.7
    cap: float | None = 0.25
    name: str = "capped_linear"

    def __call__(self, f: np.ndarray, var: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        q = _norm_rows(np.where(f > 0, f, 0.0))
        g = np.where(q.sum(1) > 0, self.g, 0.0)
        return cap_fill_rows(g, q, self.cap)


@dataclass
class EqualEligible:
    """Gross ``g`` spread equally over names with a positive forecast."""

    g: float = 0.7
    cap: float | None = 0.25
    name: str = "equal_eligible"

    def __call__(self, f: np.ndarray, var: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        q = _norm_rows((f > 0).astype(float))
        g = np.where(q.sum(1) > 0, self.g, 0.0)
        return cap_fill_rows(g, q, self.cap)


@dataclass
class TopK:
    """Gross ``g`` spread equally over the k largest positive forecasts (ties: lower index)."""

    k: int = 3
    g: float = 0.7
    cap: float | None = 0.25
    name: str = "top_k"

    def __call__(self, f: np.ndarray, var: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        P, m = f.shape
        order = np.argsort(-f, axis=1, kind="stable")
        rank = np.empty_like(order)
        rank[np.arange(P)[:, None], order] = np.arange(m)[None, :]
        q = _norm_rows(((rank < self.k) & (f > 0)).astype(float))
        g = np.where(q.sum(1) > 0, self.g, 0.0)
        return cap_fill_rows(g, q, self.cap)


@dataclass
class SignalOverVariance:
    """Relative weights f / var (a diagonal Kelly shape), gross ``g``, capped. ``var`` is an
    observable variance estimate (rolling close-to-close returns)."""

    g: float = 0.7
    cap: float | None = 0.25
    name: str = "signal_over_var"

    def __call__(self, f: np.ndarray, var: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        v = var if var is not None else np.ones_like(f)
        q = _norm_rows(np.where(f > 0, f / np.maximum(v, 1e-12), 0.0))
        g = np.where(q.sum(1) > 0, self.g, 0.0)
        return cap_fill_rows(g, q, self.cap)


@dataclass
class FixedFractional:
    """A fixed weight ``each`` per eligible name: gross moves with breadth (reference)."""

    each: float = 0.07
    name: str = "fixed_fractional"

    def __call__(self, f: np.ndarray, var: np.ndarray | None = None) -> tuple[np.ndarray, np.ndarray]:
        w = np.where(f > 0, self.each, 0.0)
        return w, np.zeros(f.shape[0])


TARGETS = {
    "capped_linear": CappedLinear,
    "equal_eligible": EqualEligible,
    "top_k": TopK,
    "signal_over_var": SignalOverVariance,
    "fixed_fractional": FixedFractional,
}
