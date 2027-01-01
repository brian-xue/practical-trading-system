"""Forward, at-the-money volatility, skew and a tail probability from one expiry."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from scipy.special import ndtr

from .pricing import delta, implied_vol


@dataclass(frozen=True)
class ForwardEstimate:
    forward: float
    method: str  # parity_multi | parity_single | carry | none
    n_strikes: int
    residual: float  # worst leave-one-out parity residual, in price units
    residual_in_halfspreads: float  # the same, divided by that strike's combined half-spread
    carry_gap: float  # parity forward / carry forward - 1 (NaN without a carry forward)
    flags: tuple = ()


def _pairs(slice_: pd.DataFrame) -> pd.DataFrame:
    ok = slice_[slice_["usable"]]
    c = ok[ok["right"] == "C"].set_index("strike")
    p = ok[ok["right"] == "P"].set_index("strike")
    k = c.index.intersection(p.index)
    out = pd.DataFrame(
        {
            "c": c.loc[k, "mid"],
            "p": p.loc[k, "mid"],
            "hs": (c.loc[k, "ask"] - c.loc[k, "bid"] + p.loc[k, "ask"] - p.loc[k, "bid"]) / 2.0,
        }
    )
    return out.sort_index()


def estimate_forward(
    slice_: pd.DataFrame,
    D: float,
    *,
    carry_forward: float | None = None,
    n_near: int = 5,
    max_residual_halfspreads: float = 1.0,
) -> ForwardEstimate:
    """Median parity forward over the ``n_near`` strikes nearest the money.

    Parity used at one strike to *solve* for the forward can't also *check* that strike: the
    residual is zero by construction. Here each strike is checked against the forward from the
    other strikes, and the result is compared with a carry forward (spot, rate, dividends) when
    one is given. With a single usable pair the residual is NaN and ``unverified`` is flagged.
    """
    pr = _pairs(slice_)
    if pr.empty:
        if carry_forward is not None:
            return ForwardEstimate(carry_forward, "carry", 0, math.nan, math.nan, 0.0, ("no_parity_pair",))
        return ForwardEstimate(math.nan, "none", 0, math.nan, math.nan, math.nan, ("no_parity_pair",))
    k = pr.index.to_numpy(float)
    f = k + (pr["c"].to_numpy() - pr["p"].to_numpy()) / D
    centre = carry_forward if carry_forward is not None else float(k[np.argmin(np.abs(pr["c"] - pr["p"]))])
    near = np.argsort(np.abs(k - centre), kind="stable")[:n_near]
    f, hs = f[near], np.maximum(pr["hs"].to_numpy()[near], 1e-9)
    n = len(f)
    fwd = float(np.median(f))
    gap = fwd / carry_forward - 1.0 if carry_forward is not None else math.nan
    if n == 1:
        return ForwardEstimate(fwd, "parity_single", 1, math.nan, math.nan, gap, ("unverified",))
    loo = np.array([f[i] - np.median(np.delete(f, i)) for i in range(n)]) * D
    worst = int(np.argmax(np.abs(loo) / hs))
    r, rh = float(loo[worst]), float(abs(loo[worst]) / hs[worst])
    flags = []
    if rh > max_residual_halfspreads:
        flags.append("parity_residual")
    if n < 3:
        flags.append("few_strikes")
    return ForwardEstimate(fwd, "parity_multi", n, r, rh, gap, tuple(flags))


@dataclass(frozen=True)
class Slice:
    T: float
    forward: ForwardEstimate
    atm_vol: float
    atm_vol_err: float  # half the bid-to-ask volatility width: a bound, not a standard error
    atm_strike_gap: float  # |K/F - 1| of the nearest strike used
    put25: float
    call25: float
    skew25: float  # put25 - call25
    smile: tuple = field(default=(), repr=False)  # (strikes, vols) out of the money
    flags: tuple = ()


def _vol(px, F, K, T, D, cp):
    return implied_vol(float(px), F, float(K), T, D, cp)[0]


def build_slice(slice_: pd.DataFrame, T: float, D: float, *, carry_forward: float | None = None) -> Slice:
    """ATM volatility interpolated in strike to the forward, and 25-delta wings.

    The at-the-money volatility uses the two strikes around the forward (call/put average at each),
    so a coarse strike grid does not turn skew into noise. Wings are interpolated in delta and are
    NaN when the chain doesn't reach 25 delta: they're never extrapolated.
    """
    flags: list[str] = []
    fe = estimate_forward(slice_, D, carry_forward=carry_forward)
    F = fe.forward
    nan = math.nan
    if not math.isfinite(F) or T <= 0:
        return Slice(T, fe, nan, nan, nan, nan, nan, nan, (), (*fe.flags, "no_forward"))
    ok = slice_[slice_["usable"]]
    pr = _pairs(slice_)
    atm = err = gap = nan
    if not pr.empty:
        ks = pr.index.to_numpy(float)
        lo, hi = ks[ks <= F], ks[ks > F]
        use = [float(x) for x in ([lo.max()] if len(lo) else []) + ([hi.min()] if len(hi) else [])]
        if len(use) < 2:
            flags.append("forward_outside_strikes")
        pts = []
        for kk in use:
            row = {r: ok[(ok["strike"] == kk) & (ok["right"] == r)].iloc[0] for r in ("C", "P")}
            mids = [_vol(row[r]["mid"], F, kk, T, D, 1 if r == "C" else -1) for r in "CP"]
            his = [_vol(row[r]["ask"], F, kk, T, D, 1 if r == "C" else -1) for r in "CP"]
            m = float(np.nanmean(mids)) if np.isfinite(mids).any() else nan
            h = float(np.nanmean(his)) if np.isfinite(his).any() else nan
            if math.isfinite(m):
                pts.append((kk, m, h - m))
        if pts:
            x = np.array([p[0] for p in pts])
            atm = float(np.interp(F, x, [p[1] for p in pts]))
            err = float(np.interp(F, x, [p[2] for p in pts]))
            gap = float(np.min(np.abs(x / F - 1.0)))
    if not math.isfinite(atm):
        flags.append("no_atm_vol")
    # out-of-the-money smile
    K, V, DL = [], [], []
    for r, cp in (("P", -1), ("C", 1)):
        g = ok[(ok["right"] == r) & ((ok["strike"] - F) * cp > 0)].sort_values("strike")
        for kk, m in zip(g["strike"], g["mid"], strict=True):
            v = _vol(m, F, kk, T, D, cp)
            if math.isfinite(v):
                K.append(float(kk))
                V.append(v)
                DL.append(float(delta(F, kk, T, v, cp)))
    wing = {}
    for cp in (-1, 1):
        d = np.array([x for x in DL if x * cp > 0])
        v = np.array([y for x, y in zip(DL, V, strict=True) if x * cp > 0])
        o = np.argsort(np.abs(d))
        ad = np.abs(d)[o]
        ok25 = len(ad) >= 2 and ad[0] <= 0.25 <= ad[-1]
        wing[cp] = float(np.interp(0.25, ad, v[o])) if ok25 else nan
    if not math.isfinite(wing[-1] - wing[1]):
        flags.append("no_25_delta")
    return Slice(
        T, fe, atm, err, gap, wing[-1], wing[1], wing[-1] - wing[1], (tuple(K), tuple(V)), (*fe.flags, *flags)
    )


def risk_neutral_prob_below(s: Slice, level: float) -> float:
    """Risk-neutral P(S_T < level * F), from the smile and its local slope.

    A *priced* probability, not a forecast: Martin and Shi (2025) report 3.1% risk-neutral against
    2.1% realised for S&P 500 stocks being at least 20% down after one month. Both are about the
    price at the end of the period, not about touching that level on the way. NaN outside quoted strikes.
    """
    k, v = (np.array(a) for a in s.smile) if s.smile else (np.array([]), np.array([]))
    if len(k) < 3 or not math.isfinite(s.forward.forward):
        return math.nan
    o = np.argsort(k)
    k, v = k[o], v[o]
    F, x = s.forward.forward, level * s.forward.forward
    if not k[0] <= x <= k[-1]:
        return math.nan
    h = 1e-4 * F
    sig = float(np.interp(x, k, v))
    slope = float((np.interp(min(x + h, k[-1]), k, v) - np.interp(max(x - h, k[0]), k, v)) / (2 * h))
    sd = sig * math.sqrt(s.T)
    d2 = math.log(F / x) / sd - 0.5 * sd
    d1 = d2 + sd
    vega = F * math.exp(-0.5 * d1 * d1) / math.sqrt(2 * math.pi) * math.sqrt(s.T)
    return float(min(max(ndtr(-d2) + vega * slope, 0.0), 1.0))
