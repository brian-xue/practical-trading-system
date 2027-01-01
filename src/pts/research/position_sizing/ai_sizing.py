"""Sizing on forecasts from several AI or human sources, scored one year at a time.

A source states ``x_j = scale * (slope * a + e_common + e_j)`` about a name's annual alpha
``a ~ N(0, tau^2)``. ``scale`` above one is overconfidence. ``slope`` is zero for a source
without skill and negative for a misleading one. ``e_common`` is shared by all sources.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from pts.research.position_sizing.policies import project

TAU = 0.06  # spread of true alpha across names, a year
IDIO = 0.30
N = 10


@dataclass(frozen=True)
class World:
    name: str
    slope: float = 1.0
    noise: float = 0.12  # total error sd of one source
    rho: float = 0.0  # share of the error variance common to all sources
    scale: float = 1.0
    sources: int = 5
    conf: str = "none"  # "none": stated confidence is unrelated to accuracy, "real": it is not


WORLDS = [
    World("independent and honest"),
    World("correlated errors", rho=0.8),
    World("correlated and overconfident", rho=0.8, scale=2.5),
    World("no skill", slope=0.0),
    World("no skill and correlated", slope=0.0, rho=0.8),
    World("misleading", slope=-0.5, rho=0.8),
    World("informative confidence", rho=0.8, conf="real"),
]
RULES = [
    "equal weight", "one source", "count of sources", "average, believed", "average, halved", "capped tilt",
    "confidence weighted", "calibrated on 50", "calibrated on 200", "calibrated on 1000", "gated on 200",
    "correct model",
]  # fmt: skip


def draw(w: World, rng, paths: int, n: int = N):
    """True alphas, stated forecasts ``(paths, sources, n)`` and stated confidence."""
    a = TAU * rng.standard_normal((paths, n))
    conf = rng.random((paths, n))
    sd = w.noise * np.ones((paths, n))
    if w.conf == "real":
        sd = w.noise * np.sqrt(2 * (1 - conf) + 0.02)  # the average error variance is unchanged
    common = np.sqrt(w.rho) * rng.standard_normal((paths, 1, n))
    own = np.sqrt(1 - w.rho) * rng.standard_normal((paths, w.sources, n))
    x = w.scale * (w.slope * a[:, None] + sd[:, None] * (common + own))
    return a, x, conf, sd


def weights(edge: np.ndarray, k: float = 1.0, cap: float = 0.25) -> np.ndarray:
    """Fully invested weights: equal weight plus ``k`` times the Kelly tilt on ``edge``."""
    n = edge.shape[1]
    raw = 1 / n + k * (edge - edge.mean(1, keepdims=True)) / IDIO**2
    lo, hi = raw.min(1) - 1, raw.max(1)
    for _ in range(50):  # shift so that the clipped weights sum to one
        mid = (lo + hi) / 2
        big = np.clip(raw - mid[:, None], 0, cap).sum(1) > 1
        lo, hi = np.where(big, mid, lo), np.where(big, hi, mid)
    return project(raw - hi[:, None], cap, 1.0)


def growth_gain(w: np.ndarray, a: np.ndarray) -> np.ndarray:
    """Expected annual log growth above equal weight, given the true alphas."""
    n = w.shape[1]
    return ((w - 1 / n) * a).sum(1) - 0.5 * IDIO**2 * ((w**2).sum(1) - 1 / n)


def slope_from_history(w: World, rng, paths: int, count: int) -> tuple[np.ndarray, np.ndarray]:
    """Calibration slope and its t-statistic from ``count`` resolved one-year forecasts."""
    a, x, _, _ = draw(w, rng, paths, count)
    f = x.mean(1)
    y = a + IDIO * rng.standard_normal(a.shape)
    sxx = (f**2).sum(1)
    b = (f * y).sum(1) / sxx
    res = ((y - b[:, None] * f) ** 2).sum(1) / (count - 1)
    return b, b / np.sqrt(res / sxx)


def true_slope(w: World, sources: int | None = None) -> float:
    m = sources or w.sources
    v = w.noise**2 * (w.rho + (1 - w.rho) / m)
    return w.slope * TAU**2 / (w.slope**2 * TAU**2 + v) / w.scale


def simulate(w: World, seed: int, paths: int = 20000, cap: float = 0.25) -> dict[str, np.ndarray]:
    def size(edge, k=1.0):
        return weights(edge, k, cap)

    rng = np.random.default_rng([seed, *w.name.encode()])
    a, x, conf, sd = draw(w, rng, paths)
    mean = x.mean(1)
    believed = TAU**2 / (TAU**2 + w.noise**2)  # what one honest source's forecast is worth
    many = TAU**2 / (TAU**2 + w.noise**2 / w.sources)  # the same if all errors were independent
    hist = {c: slope_from_history(w, rng, paths, c) for c in (50, 200, 1000)}
    out = {
        "equal weight": size(0 * a),
        "one source": size(believed * x[:, 0]),
        "count of sources": size(many * mean),
        "average, believed": size(mean),
        "average, halved": size(0.5 * mean),
        "capped tilt": (lambda t: t / t.sum(1, keepdims=True))(
            1 / N * (1 + 0.5 * np.clip(mean / 0.10, -1, 1))
        ),
        "confidence weighted": size(2 * conf * many * mean),
        "gated on 200": size(np.where(hist[200][1] > 1.645, hist[200][0], 0)[:, None] * mean, 0.5),
    }
    for c, (b, _) in hist.items():
        out[f"calibrated on {c}"] = size(np.maximum(b, 0)[:, None] * mean, 0.5)
    if w.conf == "real":
        v = sd**2 * (w.rho + (1 - w.rho) / w.sources)
        out["correct model"] = size(w.slope * TAU**2 / (w.slope**2 * TAU**2 + v) / w.scale * mean)
    else:
        out["correct model"] = size(true_slope(w) * mean)
    return {
        k: np.column_stack([growth_gain(v, a), v.max(1), (v < 1e-6).mean(1)])
        for k, v in ((r, out[r]) for r in RULES)
    }
