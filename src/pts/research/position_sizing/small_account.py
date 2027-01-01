"""What whole shares, few names and small balances do to a target allocation."""

from __future__ import annotations

import numpy as np

SIZES = [5_000, 10_000, 25_000, 50_000, 100_000]


def share_prices(rng, paths: int, n: int) -> np.ndarray:
    """Illustrative prices: median $120, with about one in ten above $400."""
    return np.clip(np.exp(rng.normal(np.log(120), 0.95, (paths, n))), 8, 3000)


def whole_shares(capital: float, target: np.ndarray, price: np.ndarray) -> np.ndarray:
    """Round down, then buy one more share of the most underweight affordable name."""
    want = capital * target / price
    q = np.floor(want + 1e-9)
    cash = capital * target.sum(1) - (q * price).sum(1)
    for _ in range(target.shape[1]):
        gap = (want - q) * price
        gap = np.where(price <= cash[:, None] + 1e-9, gap, -np.inf)
        i = gap.argmax(1)
        r = np.arange(len(q))
        ok = gap[r, i] > 0.5 * price[r, i]  # only when that brings the holding nearer its target
        if not ok.any():
            break
        q[r[ok], i[ok]] += 1
        cash[ok] -= price[r, i][ok]
    return q


def study(
    capital: float, n: int, seed: int, paths: int = 4000, gross: float = 0.75, idio: float = 0.30
) -> dict:
    rng = np.random.default_rng([seed, int(capital), n])
    p = share_prices(rng, paths, n)
    t = np.full((paths, n), gross / n)
    w = whole_shares(capital, t, p) * p / capital
    miss = w - t
    return {
        "capital": capital,
        "names": n,
        "position": capital * gross / n,
        "names_held": float((w > 0).sum(1).mean()),
        "share_with_a_missing_name": float((w == 0).any(1).mean()),
        "invested": float(w.sum(1).mean()),
        "tracking_error": float((idio * np.sqrt((miss**2).sum(1))).mean()),
        "largest_gap": float(np.abs(miss).max(1).mean()),
    }
