"""Closed-loop simulator for position managers (Phase 4.0).

Formal timeline (``sizing="close"``, the default):

1. At the close of t, mark holdings: wealth W_t, actual weights w_pre (so price drift since the
   last trade is seen, never assumed away). A missing or invalid close (zero, negative, NaN) is
   not a loss: the position is marked at its last valid close (see "Prices" below).
2. Update observable estimates (rolling return variance, forecast persistence, forecast scale,
   target-change variance) from data up to t. With ``signal_lag`` L the forecast estimates use
   only forecasts published up to t - L, the same information boundary as the target.
3. On a decision session the target rule builds w_tgt from the forecast published at close t
   (or at t - L), and the trade rule requests weights w_req. On every other session the request
   is "hold" (w_req = w_pre).
4. Mandatory checks (``apply_mandatory``) run on **every** session, whatever the policy's
   decision frequency: long-only, no leverage (gross <= ``max_gross``), per-name hard cap (a
   breach, active or caused by prices, is cut back to ``reset_to``), forced exits. Names that
   cannot trade (no fresh close, suspended, delisted) are left as they are. On a non-decision
   session only names whose request a mandatory rule changed get an order. A mandatory cut
   (cap breach at the close, portfolio gross above ``max_gross`` at the close, forced exit) is
   never dropped by ``min_notional``, even when the discretionary rule asked for the same
   reduction; purchases are never exempt. A forced exit that does not fill (no open
   price, suspension, no fresh close) stays pending and is retried every session until the
   position is gone; while it is pending the name gets no buy. Only a delisting cancels it.
5. Orders are share quantities sized with close-t prices and W_t: they are fixed before the
   open of t+1 and never re-sized with the next open (no look-ahead). With ``integer_shares``
   the target share count is rounded half up, unless rounding up would break the hard cap or the
   gross limit; then it is rounded down (constraint-aware rounding).
6. At the open of t+1: a delisting dated t+1 first turns the position into cash at its final
   value. Sells fill at the open price, less costs. Buys are then checked against what actually
   happened (execution-time feasibility, the Phase 3 rules): (a) no buy takes a name above the
   hard cap at the open; (b) buys never take gross above ``max(max_gross, gross after the
   realised sales)``, so a sale that failed (no open price, suspension) cannot be "replaced" by
   a buy funded with spare cash; (c) buys and their costs fit in the cash actually held plus the
   realised sale proceeds (proceeds settle in time for same-open buys: a declared sequencing
   assumption); (d) after the buys and their actual fees, no name that was within the cap at
   the open (bought or not) ends above it: a fee-funded buy cannot push an unchanged holding
   over the cap. Passive breaches present at the open do not block buys (the next session's
   mandatory check cuts them), and sales are never limited. All four checks use the actual fee
   of each filled order, max(k x notional, fee_min), on post-fee equity. When a check binds,
   buys are scaled down pro rata (closed form without a minimum fee, exact bisection with one)
   and the remainder is recorded as unfilled (whole shares are floored); a feasible buy set is
   never reduced. A name with no open price is not filled. Costs: ``k_real`` per unit of traded
   notional (times 1 + ``stress_cost_mult`` x stress level), with an optional minimum fee per
   order.
7. Cash earns the session's cash rate. The book is marked at the close of t+1, and step 1
   repeats with the holdings that actually resulted.

Prices (same policy as the Phase 3 engine, ``pts.portfolio.pricing``):

- temporarily missing quote: marked at the last valid close; no trade without a fresh price;
- stale price: a carried mark older than ``max_stale`` sessions on a held position stops the
  run (``StalePriceError``, the default) or, with ``on_stale_limit="carry_flagged"``, keeps the
  mark and counts the session in ``stale_beyond_limit``;
- trading suspension: explicit ``suspended`` flags override ordinary tradability: no orders
  and no fills even if prices print, and prints during the suspension are ignored for
  valuation. The mark is the last valid pre-suspension close, it counts as a stale session and
  the same stale limit applies; fresh valuation resumes with the first valid close after the
  suspension. (Return-variance estimates still use the reported closes.)
- delisting: explicit ``delist`` events (session, final value per share); the position becomes
  cash at the open of that session at no cost; a final value of 0 is the only way a holding is
  valued at 0 (confirmed permanent loss).

``sizing="open"`` is the Phase 3 convention (``harness.runner.execute_fast``): requested
weights are applied at the open with open equity and an exact cost solve. It exists only to
reproduce Phase 3 results path by path and to measure what the formal sizing changes; it
supports neither hard caps, a gross limit below 1, nor price events.

``reference_run`` is a deliberately plain per-path implementation of the same accounting with
explicit orders; ``tests/test_position_sim.py``, ``tests/test_position_bugfix.py`` and
``tests/test_position_v12.py`` and ``tests/test_position_v13.py`` check that both agree.

Corrections of 2026-12-25 (independent review; docs/phase4/exp1/CORRECTIONS_BUGFIX_2026-12-25.md):
mandatory checks on every session, execution-time gross and cap limits after failed sales,
carried marks instead of zero marks, constraint-aware integer rounding, lagged forecast
estimates. Results produced before them are kept unchanged under their original versions.

Corrections v1.2 (second review, of 15ad424; docs/phase4/exp1/CORRECTIONS_V12_2026-12-25.md):
persistent pending forced exits, mandatory reductions exempt from ``min_notional``, exact
minimum-fee feasibility, post-fee whole-portfolio cap check, suspension marks that ignore
prints. v1 and v1.1 results are kept; v1.2 results are stored separately.

Correction v1.3 (review of 4d50338; docs/phase4/exp1/CORRECTIONS_V13_2026-12-25.md): the names
the mandatory rules require to be cut are measured from the actual pre-trade weights (per-name
cap, forced exits and the portfolio gross limit), so a passive gross breach is cut at the next
open even when the discretionary target already asks for the same cut. Only cuts are exempt
from ``min_notional``; a discretionary purchase that a mandatory rule merely scaled down is
filtered like any other purchase. No published Experiment 1 result uses ``min_notional``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from pts.portfolio.position.arrays import MarketArrays
from pts.portfolio.position.managers import DecisionState, Policy
from pts.portfolio.pricing import StalePriceError

YEAR = 252
_EPS = 1e-12


@dataclass
class SimConfig:
    capital: float = 100_000.0
    warmup: int = 252
    k_real_bps: float = 5.0  # realised one-way proportional cost
    k_est_bps: float | None = None  # what the policy believes (None: = k_real_bps)
    stress_cost_mult: float = 0.0  # realised cost x (1 + mult * stress level)
    fee_min: float = 0.0  # minimum cost per filled order, in currency
    integer_shares: bool = False
    min_notional: float = 0.0  # orders smaller than this (currency) are not sent (exits excepted)
    hard_cap: float | None = 0.30  # mandatory per-name limit on requested weight
    reset_to: float = 0.25  # weight a breach is cut back to
    max_gross: float = 1.0
    sizing: str = "close"  # "close" (formal) or "open" (Phase 3 compatible)
    signal_lag: int = 0  # use the forecast published L sessions earlier
    var_lookback: int = 63
    phi_lookback: int = 252
    fsd_lookback: int = 252
    tvar_hl: float = 20.0
    reversal_window: int = 20
    max_stale: int = 5  # sessions a held position may be marked at a carried close (Phase 3: 5)
    on_stale_limit: str = "raise"  # "raise" (default) or "carry_flagged"

    def __post_init__(self) -> None:
        if self.sizing not in ("close", "open"):
            raise ValueError("sizing must be 'close' or 'open'")
        if self.sizing == "open" and (self.integer_shares or self.fee_min or self.min_notional):
            raise ValueError("Phase 3 compatible sizing supports proportional costs only")
        if self.sizing == "open" and (self.hard_cap is not None or self.max_gross < 1.0):
            raise ValueError("Phase 3 compatible sizing supports no hard cap and no gross limit below 1")
        if self.capital <= 0 or self.k_real_bps < 0 or self.warmup < 2:
            raise ValueError("bad settings")
        if self.signal_lag < 0 or self.max_stale < 0:
            raise ValueError("signal_lag and max_stale must be >= 0")
        if self.on_stale_limit not in ("raise", "carry_flagged"):
            raise ValueError("on_stale_limit must be 'raise' or 'carry_flagged'")

    @property
    def k_est(self) -> float:
        return (self.k_real_bps if self.k_est_bps is None else self.k_est_bps) / 1e4


# --------------------------------------------------------------------------- estimates
def _rolling_mean(x: np.ndarray, n: int, axis: int = 1) -> np.ndarray:
    """Trailing mean over the last n entries up to and including t (fewer at the start)."""
    cs = np.cumsum(x, axis=axis)
    out = cs.copy()
    sl_hi = [slice(None)] * x.ndim
    sl_lo = [slice(None)] * x.ndim
    sl_hi[axis] = slice(n, None)
    sl_lo[axis] = slice(None, -n)
    out[tuple(sl_hi)] = cs[tuple(sl_hi)] - cs[tuple(sl_lo)]
    cnt = np.minimum(np.arange(1, x.shape[axis] + 1), n).astype(float)
    shape = [1] * x.ndim
    shape[axis] = -1
    return out / cnt.reshape(shape)


@dataclass
class Estimates:
    var: np.ndarray  # (P, T, m) rolling mean squared close-to-close return up to t
    phi: np.ndarray  # (P, T) pooled AR(1) of the forecast over the last phi_lookback pairs
    f_sd: np.ndarray  # (P, T) pooled forecast sd over the last fsd_lookback sessions
    phi2: np.ndarray | None = None  # (P, T) pooled lag-2 ratio of the forecast (same window as phi)


def available_forecast(F: np.ndarray, lag: int) -> np.ndarray:
    """The forecast series as seen with a publication lag: row t holds the forecast published at
    t - lag (zeros before any is available). Everything forecast-dependent uses this series."""
    if lag == 0:
        return F
    out = np.zeros_like(F)
    out[:, lag:] = F[:, :-lag]
    return out


def valid_prices(x: np.ndarray) -> np.ndarray:
    """Finite and > 0; anything else (zero, negative, NaN) is a missing print, not a price."""
    return np.isfinite(x) & (x > 0)


def carried_marks(C: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Last valid close at or before t (0 before the first one) and its age in sessions
    (-1 before the first valid close). Causal: uses past rows only."""
    ok = valid_prices(C)
    T = C.shape[1]
    idx = np.where(ok, np.arange(T)[None, :, None], -1)
    last = np.maximum.accumulate(idx, axis=1)
    mark = np.take_along_axis(np.where(ok, C, 0.0), np.maximum(last, 0), axis=1)
    mark = np.where(last >= 0, mark, 0.0)
    age = np.where(last >= 0, np.arange(T)[None, :, None] - last, -1)
    return mark, age


def estimates(arr: MarketArrays, cfg: SimConfig) -> Estimates:
    C = np.where(valid_prices(arr.close), arr.close, 0.0)
    r = np.zeros_like(C)
    prev = C[:, :-1]
    r[:, 1:] = np.divide(C[:, 1:] - prev, prev, out=np.zeros_like(prev), where=(prev > 0) & (C[:, 1:] > 0))
    var = _rolling_mean(r * r, cfg.var_lookback)
    F = available_forecast(arr.forecast, cfg.signal_lag)
    ab = np.zeros(F.shape[:2])
    aa = np.zeros(F.shape[:2])
    ab[:, 1:] = (F[:, :-1] * F[:, 1:]).sum(2)
    aa[:, 1:] = (F[:, :-1] ** 2).sum(2)
    n = cfg.phi_lookback
    num = _rolling_mean(ab, n) * np.minimum(np.arange(1, F.shape[1] + 1), n)
    den = _rolling_mean(aa, n) * np.minimum(np.arange(1, F.shape[1] + 1), n)
    phi = np.clip(np.divide(num, den, out=np.zeros_like(num), where=den > 0), 0.0, 0.999)
    a2 = np.zeros(F.shape[:2])
    a2[:, 2:] = (F[:, :-2] * F[:, 2:]).sum(2)
    num2 = _rolling_mean(a2, n) * np.minimum(np.arange(1, F.shape[1] + 1), n)
    phi2 = np.clip(np.divide(num2, den, out=np.zeros_like(num2), where=den > 0), -1.0, 1.0)
    f_sd = np.sqrt(_rolling_mean((F**2).mean(2), cfg.fsd_lookback))
    return Estimates(var=var, phi=phi, f_sd=f_sd, phi2=phi2)


# --------------------------------------------------------------------------- mandatory
# v1.4: relative tolerance on the portfolio gross limit. The buy checks accept gross up to
# max_gross x (1 + 1e-12) plus 1e-9 in currency, so an absolute 1e-12 test counted states the buy
# checks had accepted as breaches (floating-point noise started a mandatory cut).
GROSS_RTOL = 1e-9


def gross_over(g: np.ndarray, cfg: SimConfig) -> np.ndarray:
    return g > cfg.max_gross * (1.0 + GROSS_RTOL)


def _order_fees(dw: np.ndarray, W: np.ndarray, cfg: SimConfig) -> np.ndarray:
    """Estimated fees (decision-time cost belief) of moving weights by ``dw`` at wealth W."""
    n = np.abs(dw) * W[:, None]
    c = cfg.k_est * n
    if cfg.fee_min > 0:
        c = np.where(n > 1e-12 * np.maximum(W[:, None], 1.0), np.maximum(c, cfg.fee_min), 0.0)
    return c.sum(1)


def apply_mandatory(w_req: np.ndarray, st, cfg: SimConfig, forced: np.ndarray | None):
    """Rules that override any discretionary request. ``st`` needs ``w_pre`` and ``tradable``,
    and ``wealth`` for the fee-aware gross cut (v1.4). Returns (weights, n_mandatory per path).

    v1.4: with a minimum fee (``fee_min`` > 0) the gross limit applies after the estimated fees
    of the orders the request implies, so that the gross at unchanged prices is within the limit
    after those fees; with proportional costs only the rule is unchanged. Before v1.4 the cut landed
    exactly on the limit at pre-fee wealth; its own fees pushed gross back over the limit, and
    with a minimum fee the cut repeated every session at unchanged prices and targets
    (docs/phase4/exp1/CORRECTIONS_V14_2026-12-27.md)."""
    w = np.maximum(np.nan_to_num(w_req, nan=0.0), 0.0)  # long-only
    n_mand = np.zeros(w.shape[0])
    if cfg.hard_cap is not None:
        breach = w > cfg.hard_cap + 1e-12
        n_mand += breach.sum(1)
        w = np.where(breach, min(cfg.reset_to, cfg.hard_cap), w)
    if forced is not None:
        f_on = forced & (w > 0)
        n_mand += f_on.sum(1)
        w = np.where(forced, 0.0, w)
    w = np.where(st.tradable, w, st.w_pre)  # nothing can be done without a price
    g = w.sum(1)
    over = gross_over(g, cfg)
    n_mand += over
    W = getattr(st, "wealth", None)
    fee_aware = W is not None and cfg.fee_min > 0
    if fee_aware:
        # v1.4: with a minimum fee the request must also fit after the fees of its own orders
        Wv = np.asarray(W, dtype=float)

        def fee_frac(wx):
            dw = np.where(st.tradable, wx - st.w_pre, 0.0)
            return np.divide(_order_fees(dw, Wv, cfg), Wv, out=np.zeros_like(g), where=Wv > 0)

        over = over | (g > cfg.max_gross * (1.0 - fee_frac(w)) * (1.0 + GROSS_RTOL))
    if over.any():
        # scale tradable names down so that gross <= max_gross (untradeable ones stay as they are)
        fixed = np.where(st.tradable, 0.0, w).sum(1)
        tw = np.where(st.tradable, w, 0.0).sum(1)
        ff = np.zeros_like(g)
        for _ in range(6 if fee_aware else 1):
            room = np.maximum(cfg.max_gross * (1.0 - ff) - fixed, 0.0)
            s = np.where(over, np.divide(room, tw, out=np.zeros_like(tw), where=tw > 0), 1.0)
            w_s = np.where(st.tradable, w * s[:, None], w)
            if fee_aware:
                ff = fee_frac(w_s)
        w = w_s
    return w, n_mand


def target_shares(w_req, W, price, h, tradable, cfg: SimConfig, fixed_value=None):
    """Share counts for requested weights (close-t prices, wealth W). Untradeable names keep h.

    With ``integer_shares``: round half up, then round down any name whose rounded-up count
    would exceed the hard cap, then (if still needed) round down rounded-up names, largest
    excess first, until gross fits ``max_gross``. ``fixed_value`` is the value of positions that
    cannot trade (carried marks), which counts toward gross."""
    d = np.divide(w_req * W[:, None], price, out=h.copy(), where=tradable)
    if not cfg.integer_shares:
        return d
    lo = np.floor(d + 1e-9)
    r = np.floor(d + 0.5 + 1e-9)
    up = tradable & (r > lo)
    if cfg.hard_cap is not None:
        over = up & (r * price > cfg.hard_cap * W[:, None] * (1 + 1e-12))
        r = np.where(over, lo, r)
        up = up & ~over
    r = np.where(tradable, r, h)
    fv = np.zeros(W.shape) if fixed_value is None else fixed_value
    for _ in range(r.shape[1]):
        g = np.where(tradable, r * price, 0.0).sum(1) + fv
        bad = (g > cfg.max_gross * W * (1 + 1e-12)) & up.any(1)
        if not bad.any():
            break
        # largest rounding excess first; exact ties (e.g. capped names) go to the lowest index,
        # whatever the floating-point noise (excess quantised to 1e-9 shares)
        exc = np.where(up, np.floor((r - d) * 1e9 + 0.5), -np.inf)
        j = np.argmax(exc, axis=1)
        sel = np.zeros_like(up)
        sel[np.arange(len(j)), j] = True
        sel &= bad[:, None]
        r = np.where(sel, lo, r)
        up &= ~sel
    return r


def _tol(x):
    return x * (1 + 1e-12) + 1e-9


def _buy_checks(q, Ot, h_after, protect, prot_val, V, E, avail, kr, G_eff, cfg: SimConfig):
    """Exact execution-time checks of a buy set ``q`` (rows = paths), with the actual fees
    ``max(k n, fee_min)`` per filled order. Returns (cash ok, gross ok, cap ok, protect ok)."""
    n = q * Ot
    fee = _fee(n, kr[:, None], cfg.fee_min).sum(1)
    B = n.sum(1)
    Ep = E - fee
    cash_ok = B + fee <= _tol(avail)
    risk_ok = V + B <= _tol(G_eff * Ep)
    if cfg.hard_cap is None:
        ones = np.ones(q.shape[0], bool)
        return cash_ok, risk_ok, ones, ones
    capE = cfg.hard_cap * Ep[:, None]
    cap_ok = ~((q > 0) & ((h_after + q) * Ot > _tol(capE))).any(1)
    prot_ok = ~(protect & (prot_val > _tol(capE))).any(1)
    return cash_ok, risk_ok, cap_ok, prot_ok


_BISECT = 60


def limit_buys(buy_q, Ot, live, h_after, mark, avail, kr, cfg: SimConfig):
    """Execution-time feasibility of buys after the realised sales (Phase 3 rules, exact fees).

    ``h_after``: holdings after the sales; ``mark``: price used for names that cannot be valued
    at the open (their carried close). Constraints, all on the realised post-trade portfolio
    with the actual fees ``max(k n, fee_min)`` of the orders that fill:

    - cash: buys and their fees fit in the cash after the sales;
    - gross: V + B <= max(max_gross, V / E) x (E - fees) (Phase 3 headroom rule);
    - cap, bought names: (h + q) O <= hard_cap x (E - fees);
    - cap, names not bought (v1.2): a name within the cap after the sales may not be pushed
      above it by the fees of buys elsewhere (an avoidable, execution-induced breach). A name
      already above the cap after the sales (passive or caused by sale fees) does not block buys;
      the next session's mandatory check cuts it.

    Step 1 clips each bought name to its cap room on the equity left after the fees of the
    requested set (exact for that set). If the clipped set passes every check it fills as
    requested: a feasible set is never reduced. Otherwise all buys are scaled by the largest
    common factor s that passes (closed form for proportional costs, bisection on the exact
    checks when a minimum fee applies; whole shares are floored). Returns (buy quantities,
    cap-limited, risk-limited, cash-limited, breach-prevented) flags per path."""
    P = buy_q.shape[0]
    px = np.where(live, Ot, mark)
    V = (h_after * px).sum(1)
    E = avail + V
    G = cfg.max_gross
    G_eff = np.maximum(G, np.divide(V, E, out=np.zeros(P), where=E > 0))
    cap_lim = np.zeros(P, bool)
    protect = np.zeros_like(buy_q, dtype=bool)
    prot_val = h_after * px
    if cfg.hard_cap is not None:
        fee_req = _fee(buy_q * Ot, kr[:, None], cfg.fee_min).sum(1)
        E_req = E - fee_req  # exact equity after the requested buys
        room_j = np.maximum(cfg.hard_cap * E_req[:, None] - h_after * Ot, 0.0)
        q_max = np.divide(room_j, Ot, out=np.zeros_like(room_j), where=Ot > 0)
        clip = buy_q > q_max * (1 + 1e-12) + 1e-12
        cap_lim = clip.any(1)
        buy_q = np.where(clip, q_max, buy_q)
        if cfg.integer_shares:
            buy_q = np.where(clip, np.floor(buy_q + 1e-9), buy_q)
        protect = (buy_q <= 0) & (h_after > 0) & (prot_val <= _tol(cfg.hard_cap * E[:, None]))
    B = (buy_q * Ot).sum(1)
    if cfg.fee_min == 0:
        # proportional costs: the v1.1 closed forms (exact), plus the names-not-bought check
        need = B * (1 + kr)
        cash_short = need > avail * (1 + 1e-12) + 1e-9
        risk_short = (V + B) > G_eff * (E - kr * B) * (1 + 1e-12) + 1e-9
        s_cash = np.divide(avail, B * (1 + kr), out=np.ones(P), where=B > 0)
        s_risk = np.divide(G_eff * E - V, B * (1 + G_eff * kr), out=np.ones(P), where=B > 0)
        prot_short = np.zeros(P, bool)
        s_prot = np.ones(P)
        if cfg.hard_cap is not None:
            capE = cfg.hard_cap * (E - kr * B)
            prot_short = (protect & (prot_val > _tol(capE[:, None]))).any(1)
            if prot_short.any():
                L = np.where(protect, prot_val, 0.0).max(1) / cfg.hard_cap
                s_prot = np.divide(E - L, kr * B, out=np.ones(P), where=(kr * B) > 0)
        s = np.ones(P)
        s = np.where(cash_short, np.minimum(s, s_cash), s)
        s = np.where(risk_short, np.minimum(s, s_risk), s)
        s = np.where(prot_short, np.minimum(s, s_prot), s)
        s = np.clip(s, 0.0, 1.0)
        risk_lim = risk_short & (s_risk < s_cash - 1e-12)
        cash_lim = cash_short & ~risk_lim
        shrink = cash_short | risk_short | prot_short
        prot_lim = prot_short
        if shrink.any():
            new_q = buy_q * s[:, None]
            if cfg.integer_shares:
                new_q = np.floor(new_q + 1e-9)
            buy_q = np.where(shrink[:, None], new_q, buy_q)
        return buy_q, cap_lim, risk_lim, cash_lim, prot_lim
    # minimum fee: exact checks, bisection on the common scale factor where needed
    c_ok, r_ok, k_ok, p_ok = _buy_checks(buy_q, Ot, h_after, protect, prot_val, V, E, avail, kr, G_eff, cfg)
    shrink = ~(c_ok & r_ok & k_ok & p_ok) & (buy_q > 0).any(1)
    risk_lim = np.zeros(P, bool)
    cash_lim = np.zeros(P, bool)
    prot_lim = np.zeros(P, bool)
    if shrink.any():
        ix = np.flatnonzero(shrink)
        q0 = buy_q[ix]
        sub = (Ot[ix], h_after[ix], protect[ix], prot_val[ix], V[ix], E[ix], avail[ix], kr[ix], G_eff[ix])

        def scaled(s):
            q = q0 * s[:, None]
            return np.floor(q + 1e-9) if cfg.integer_shares else q

        lo = np.zeros(len(ix))
        hi = np.ones(len(ix))
        for _ in range(_BISECT):
            mid = 0.5 * (lo + hi)
            ok = np.logical_and.reduce(_buy_checks(scaled(mid), sub[0], *sub[1:], cfg=cfg))
            lo = np.where(ok, mid, lo)
            hi = np.where(ok, hi, mid)
        q_new = scaled(lo)
        hc, hr, _, hp = _buy_checks(scaled(hi), sub[0], *sub[1:], cfg=cfg)
        risk_lim[ix] = ~hr
        cash_lim[ix] = ~hc & hr
        prot_lim[ix] = ~hp
        buy_q = buy_q.copy()
        buy_q[ix] = q_new
    return buy_q, cap_lim, risk_lim, cash_lim, prot_lim


# --------------------------------------------------------------------------- result
@dataclass
class RunResult:
    policy: dict
    config: dict
    wealth: np.ndarray  # (P, N+1) wealth at closes warmup..T-1
    ret: np.ndarray  # (P, N) session returns
    cost: np.ndarray  # (P, N) currency
    traded: np.ndarray  # (P, N) |filled notional|, buys + sells
    gross: np.ndarray  # (P, N) gross weight at the close
    gross_ov: np.ndarray  # (P, N) gross carried overnight into the session
    gross_id: np.ndarray  # (P, N) gross held intraday (after the open fills)
    attr: dict  # name -> (P,) annualised arithmetic contributions
    counts: dict  # name -> (P,) per-path counts / averages
    extra: dict = field(default_factory=dict)


def _fee(n: np.ndarray, k, fee_min: float) -> np.ndarray:
    c = k * n
    if fee_min > 0:
        c = np.where(n > 0, np.maximum(c, fee_min), 0.0)
    return c


class _St:  # minimal state for apply_mandatory on non-decision sessions
    def __init__(self, w_pre, tradable, wealth=None):
        self.w_pre, self.tradable, self.wealth = w_pre, tradable, wealth


def _events(arr, delist, suspended):
    P, T, m = arr.close.shape
    if delist is None:
        dt = np.full((P, m), -1, dtype=np.int64)
        dv = np.zeros((P, m))
    else:
        dt = np.asarray(delist[0], dtype=np.int64).reshape(P, m)
        dv = np.asarray(delist[1], float).reshape(P, m)
        if np.any(dv[dt >= 0] < 0) or not np.all(np.isfinite(dv)):
            raise ValueError("delisting final values must be finite and >= 0")
    sus = np.zeros((P, T, m), bool) if suspended is None else np.asarray(suspended, bool)
    return dt, dv, sus


def _stale_check(held, age, cfg: SimConfig, where: str):
    """Held positions marked at a carried close older than the limit."""
    beyond = held & (age > cfg.max_stale)
    if beyond.any() and cfg.on_stale_limit == "raise":
        raise StalePriceError(
            f"a held position has no valid close for more than {cfg.max_stale} sessions ({where}); "
            "add a delisting event, or use on_stale_limit='carry_flagged' for diagnostics"
        )
    return beyond


def run(
    arr: MarketArrays,
    policy: Policy,
    target_fn,
    cfg: SimConfig,
    *,
    est: Estimates | None = None,
    forced: np.ndarray | None = None,
    delist: tuple[np.ndarray, np.ndarray] | None = None,
    suspended: np.ndarray | None = None,
    oracle_phi: float | None = None,
    keep_weights: bool = False,
    trace: list | None = None,
) -> RunResult:
    """Vectorised closed loop over all paths of ``arr``.

    ``forced``: (P, T, m) bool, forced-exit signals known at the close of t.
    ``delist``: ((P, m) session index or -1, (P, m) final value per share).
    ``suspended``: (P, T, m) bool, trading suspended in session t (no orders sized at the close
    of a suspended session, no fills at the open of one)."""
    OP, C, F, rf = arr.open, arr.close, arr.forecast, arr.rf
    P, T, m = C.shape
    if cfg.sizing == "open" and (forced is not None or delist is not None or suspended is not None):
        raise ValueError("Phase 3 compatible sizing supports no forced exits or price events")
    est = est or estimates(arr, cfg)
    FA = available_forecast(F, cfg.signal_lag)
    d_t, d_v, SUS = _events(arr, delist, suspended)
    # v1.2: a print during an explicit suspension is not a valid valuation price
    MK, AGE = carried_marks(np.where(SUS, np.nan, C))
    OK_O = valid_prices(OP)
    policy.reset(P, m)
    s0 = cfg.warmup
    N = T - 1 - s0
    k_est = cfg.k_est
    k0 = cfg.k_real_bps / 1e4

    cash = np.full(P, float(cfg.capital))
    for t in range(1, s0 + 1):
        cash *= 1.0 + rf[t]
    h = np.zeros((P, m))
    gone = (d_t >= 0) & (d_t <= s0)
    wealth = np.zeros((P, N + 1))
    wealth[:, 0] = cash
    ret = np.zeros((P, N))
    cost = np.zeros((P, N))
    traded = np.zeros((P, N))
    gross = np.zeros((P, N))
    g_ov = np.zeros((P, N))
    g_id = np.zeros((P, N))
    A = {k: np.zeros(P) for k in ("cash", "base", "pred", "gap", "cost", "total")}
    cnt = {
        k: np.zeros(P)
        for k in (
            "orders",
            "fee_floor_dropped",
            "buy_orders",
            "sell_orders",
            "reversals",
            "unfilled_events",
            "cash_limited_events",
            "risk_limited_events",
            "cap_limited_events",
            "mandatory",
            "mandatory_off_cycle",
            "entries",
            "held_asset_days",
            "decisions",
            "track_l1",
            "outside_2pct",
            "stale_marks",
            "stale_beyond_limit",
            "suspended_days",
            "delistings",
            "exits_pending",
            "exit_retries",
            "exits_completed",
            "exits_cancelled",
            "exit_pending_sessions",
            "passive_breach_open",
            "exec_breach_unavoidable",
            "exec_breach_prevented",
            "passive_gross_breach",
        )
    }
    pend = np.zeros((P, m), bool)  # v1.2: forced exits not yet completed
    last_sign = np.zeros((P, m))
    last_day = np.full((P, m), -(10**9))
    dst = np.zeros((P, m))
    unfilled = np.zeros((P, m))
    tvar = np.zeros((P, m))
    w_raw_prev = None
    lam_t = 0.5 ** (1.0 / cfg.tvar_hl)
    w_raw_last = np.zeros((P, m))
    W_hist = [] if keep_weights else None
    G_open = np.zeros((P, N)) if keep_weights else None  # gross after the fills, open equity
    G_sold = np.zeros((P, N)) if keep_weights else None  # gross after the sales only (headroom)

    for i, t in enumerate(range(s0, T - 1)):
        mk_t = MK[:, t]
        fresh = AGE[:, t] == 0
        tradable = fresh & ~SUS[:, t] & ~gone
        Ct = np.where(fresh, C[:, t], 0.0)
        val = h * mk_t
        W = cash + val.sum(1)
        w_pre = np.divide(val, W[:, None], out=np.zeros_like(val), where=W[:, None] > 0)
        decide = ((t - s0) % policy.decide_every) == (policy.offset % policy.decide_every)
        orders = np.zeros((P, m))
        w_req_open = None
        pend_prev = pend
        if forced is None:
            f_t = None
        else:
            f_new = forced[:, t] & (h > 1e-12)
            cnt["exits_pending"] += (f_new & ~pend).sum(1)
            pend = pend | f_new
            f_t = forced[:, t] | pend  # a pending exit stays forced until it is filled
        breach_pre = (w_pre > cfg.hard_cap + 1e-12) if cfg.hard_cap is not None else np.zeros((P, m), bool)
        must_go = (f_t & (h > 1e-12)) if f_t is not None else np.zeros((P, m), bool)
        # v1.3: names the mandatory rules require to be cut, measured from the actual pre-trade
        # weights (per-name cap, forced exits and the portfolio gross limit). A sale of such a name
        # is mandatory even when the discretionary target already asks for it.
        w_need, _ = apply_mandatory(w_pre, _St(w_pre, tradable, W), cfg, f_t)
        need_cut = tradable & (w_need < w_pre - 1e-12)
        g_pre = w_pre.sum(1)
        cnt["passive_gross_breach"] += gross_over(g_pre, cfg)
        if decide:
            ft = FA[:, t]
            var_t = est.var[:, t]
            w_raw, _ = target_fn(ft, var_t)
            if w_raw_prev is not None:
                d = (w_raw - w_raw_prev) ** 2 / policy.decide_every
                tvar = lam_t * tvar + (1 - lam_t) * d
            w_raw_prev = w_raw
            aux = {
                "f_sd": est.f_sd[:, t],
                "dt": policy.decide_every,
                "rho1": est.phi[:, t],
                "rho2": est.phi2[:, t],
            }
            w_tgt = policy.target(ft, var_t, target_fn, w_pre, aux)
            st = DecisionState(
                t=t,
                w_pre=w_pre,
                wealth=W,
                cash=cash,
                shares=h,
                price=Ct,
                tradable=tradable,
                f=ft,
                w_tgt=w_tgt,
                w_raw=w_raw,
                var=var_t,
                tvar=tvar,
                phi=est.phi[:, t],
                k_est=k_est,
                days_since_trade=dst,
                unfilled=unfilled,
                oracle_phi=oracle_phi,
            )
            w_disc = policy.trade(st)
            w_req, n_mand = apply_mandatory(w_disc, st, cfg, f_t)
            send = tradable
            # mandatory status does not depend on whether the discretionary rule asked for the same
            # change (v1.2): a pre-trade breach or a forced exit is mandatory either way
            changed = np.abs(w_req - np.maximum(np.nan_to_num(w_disc, nan=0.0), 0.0)) > 1e-12
            mand_mask = tradable & (changed | breach_pre | must_go)
            cnt["mandatory"] += n_mand
            cnt["decisions"] += 1
            w_raw_last = w_raw
        else:
            w_req, n_mand = apply_mandatory(w_pre, _St(w_pre, tradable, W), cfg, f_t)
            mand_mask = tradable & ((np.abs(w_req - w_pre) > 1e-12) | must_go)
            send = mand_mask
            cnt["mandatory"] += n_mand
            cnt["mandatory_off_cycle"] += n_mand
        if cfg.sizing == "close":
            if decide or mand_mask.any():
                fixed_v = np.where(tradable, 0.0, val).sum(1)
                d_sh = target_shares(w_req, W, Ct, h, tradable, cfg, fixed_v)
                orders = np.where(send, d_sh - h, 0.0)
                exits = (d_sh <= 0) & (h > 0)
                if cfg.min_notional > 0:
                    small = (
                        (np.abs(orders) * Ct < cfg.min_notional)
                        & ~exits
                        & ~((mand_mask | need_cut) & (orders < 0))  # v1.3: only cuts are exempt
                    )
                    orders = np.where(small, 0.0, orders)
                if cfg.fee_min > 0:
                    # v1.4: a discretionary order whose minimum fee is at least its own notional is
                    # not sent (exits and mandatory cuts excepted). Without it a rule that trades
                    # to exact weights sold the drift its own fees had caused, every session, at
                    # unchanged prices and targets.
                    uneco = (
                        (orders != 0)
                        & (np.abs(orders) * Ct <= cfg.fee_min)
                        & ~exits
                        & ~((mand_mask | need_cut) & (orders < 0))
                    )
                    cnt["fee_floor_dropped"] += uneco.sum(1)
                    orders = np.where(uneco, 0.0, orders)
                orders = np.where(np.abs(orders) < 1e-12 * np.maximum(np.abs(h), 1.0), 0.0, orders)
        elif decide:
            w_req_open = w_req

        # ------------------------------------------------ open of t+1
        u = t + 1
        dl = (d_t == u) & ~gone
        if dl.any():  # delisting: cash at the final value, before any fill, at no cost
            cash = cash + (np.where(dl, h * d_v, 0.0)).sum(1)
            cnt["delistings"] += (dl & (h > 0)).sum(1)
            h = np.where(dl, 0.0, h)
            gone = gone | dl
        Ot = OP[:, u]
        live = OK_O[:, u] & ~SUS[:, u] & ~gone
        Ot_l = np.where(live, Ot, 0.0)
        kr = k0 * (1.0 + cfg.stress_cost_mult * arr.stress[:, u])
        h_old = h.copy()
        ov_dollar = h_old * mk_t
        cap_lim = risk_lim = cash_lim = prot_lim = np.zeros(P, bool)
        if w_req_open is not None:  # Phase 3 compatible: size at the open with open equity
            vo = h * Ot_l
            e_open = cash + vo.sum(1)
            e = e_open.copy()
            for _ in range(100):
                new = e_open - kr * np.abs(w_req_open * e[:, None] - vo).sum(1)
                done = np.abs(new - e) <= 1e-14 * np.maximum(e_open, 1.0)
                e = new
                if done.all():
                    break
            dv = np.where(live, w_req_open * e[:, None] - vo, 0.0)
            cst = kr * np.abs(dv).sum(1)
            filled = np.where(
                live, np.divide(w_req_open * e[:, None], Ot_l, out=h.copy(), where=live) - h, 0.0
            )
            h = h + filled
            cash = cash - dv.sum(1) - cst
            cash = np.where((cash < 0) & (cash > -1e-9 * np.maximum(e_open, 1.0)), 0.0, cash)
            tr = np.abs(dv).sum(1)
            unf = np.zeros((P, m))
        else:
            q = np.where(live, orders, 0.0)
            unf = orders - q  # no fill price at the open
            sell_q = np.where(q < 0, q, 0.0)
            sell_n = -sell_q * Ot_l
            sell_c = _fee(sell_n, kr[:, None], cfg.fee_min)
            avail = cash + sell_n.sum(1) - sell_c.sum(1)
            h_after = h + sell_q
            buy_q0 = np.where(q > 0, q, 0.0)
            px0 = np.where(live, Ot, mk_t)
            if G_sold is not None:
                vs = (h_after * px0).sum(1)
                es = avail + vs
                G_sold[:, i] = np.divide(vs, es, out=np.zeros(P), where=es > 0)
            if cfg.hard_cap is not None:
                v0 = h * px0
                e0 = cash + v0.sum(1)
                pas = (h > 1e-12) & (v0 > _tol(cfg.hard_cap * e0[:, None]))
                cnt["passive_breach_open"] += pas.sum(1)
            buy_q, cap_lim, risk_lim, cash_lim, prot_lim = limit_buys(
                buy_q0, Ot_l, live, h_after, mk_t, avail, kr, cfg
            )
            unf = unf + (buy_q0 - buy_q)
            buy_n = buy_q * Ot_l
            buy_c = _fee(buy_n, kr[:, None], cfg.fee_min)
            filled = sell_q + buy_q
            h = h + filled
            cst = sell_c.sum(1) + buy_c.sum(1)
            cash = avail - buy_n.sum(1) - buy_c.sum(1)
            cash = np.where((cash < 0) & (cash > -1e-7), 0.0, cash)
            tr = sell_n.sum(1) + buy_n.sum(1)
            v1 = h * px0
            e1 = cash + v1.sum(1)
            if G_open is not None:
                G_open[:, i] = np.divide(v1.sum(1), e1, out=np.zeros(P), where=e1 > 0)
            if cfg.hard_cap is not None:
                new_b = (h > 1e-12) & (v1 > _tol(cfg.hard_cap * e1[:, None])) & ~pas
                cnt["exec_breach_unavoidable"] += new_b.sum(1)
            cnt["exec_breach_prevented"] += prot_lim
            if forced is not None:
                cnt["exit_retries"] += (pend_prev & (orders < 0) & (h_old > 1e-12)).sum(1)
        cnt["cash_limited_events"] += cash_lim
        cnt["risk_limited_events"] += risk_lim
        cnt["cap_limited_events"] += cap_lim
        cnt["unfilled_events"] += (np.abs(unf) > 1e-9).any(1)
        cnt["suspended_days"] += (SUS[:, u] & (h > 0)).sum(1)
        if forced is not None:
            gone_now = pend & dl
            cnt["exits_cancelled"] += gone_now.sum(1)
            cnt["exits_completed"] += (pend & ~gone_now & (h <= 1e-12)).sum(1)
            pend = pend & (h > 1e-12)
            cnt["exit_pending_sessions"] += pend.sum(1)
        unfilled = unf
        if trace is not None:
            trace.append((t, orders.copy(), filled.copy(), cst.copy()))
        id_dollar = h * np.where(live, Ot, mk_t)
        cash = cash * (1.0 + rf[u])
        mk1 = MK[:, u]
        held = h > 1e-12
        stale = held & (AGE[:, u] > 0)
        beyond = _stale_check(held, AGE[:, u], cfg, f"session {u}")
        cnt["stale_marks"] += stale.sum(1)
        cnt["stale_beyond_limit"] += beyond.sum(1)
        W1 = cash + (h * mk1).sum(1)

        # ------------------------------------------------ bookkeeping
        traded_mask = np.abs(filled) > 1e-9
        sgn = np.sign(filled)
        rev = traded_mask & (last_sign != 0) & (sgn != last_sign) & ((u - last_day) <= cfg.reversal_window)
        cnt["reversals"] += rev.sum(1)
        last_sign = np.where(traded_mask, sgn, last_sign)
        last_day = np.where(traded_mask, u, last_day)
        cnt["orders"] += traded_mask.sum(1)
        cnt["buy_orders"] += (filled > 1e-9).sum(1)
        cnt["sell_orders"] += (filled < -1e-9).sum(1)
        cnt["entries"] += ((h_old <= 1e-12) & (h > 1e-12)).sum(1)
        cnt["held_asset_days"] += (h > 1e-12).sum(1)
        dst = np.where(traded_mask, 0.0, dst + 1.0)
        w_close = np.divide(h * mk1, W1[:, None], out=np.zeros((P, m)), where=W1[:, None] > 0)
        gap_l1 = np.abs(w_close - w_raw_last).sum(1)
        cnt["track_l1"] += gap_l1
        cnt["outside_2pct"] += (np.abs(w_close - w_raw_last) > 0.02).mean(1)

        R = np.divide(W1, W, out=np.zeros(P), where=W > 0) - 1.0
        Wd = np.where(W > 0, W, np.nan)
        A["cash"] += rf[u]
        A["base"] += np.nan_to_num((id_dollar * arr.base[:, u]).sum(1) / Wd)
        A["pred"] += np.nan_to_num((id_dollar * arr.pred[:, u]).sum(1) / Wd)
        A["gap"] += np.nan_to_num((ov_dollar * arr.gap_exp[:, u]).sum(1) / Wd)
        A["cost"] += np.nan_to_num(-cst / Wd)
        A["total"] += R
        wealth[:, i + 1] = W1
        ret[:, i] = R
        cost[:, i] = cst
        traded[:, i] = tr
        gross[:, i] = w_close.sum(1)
        g_ov[:, i] = np.nan_to_num(ov_dollar.sum(1) / Wd)
        g_id[:, i] = np.nan_to_num(id_dollar.sum(1) / Wd)
        if W_hist is not None:
            W_hist.append(w_close)

    years = N / YEAR
    attr = {k: v / years for k, v in A.items()}
    attr["noise"] = attr["total"] - attr["cash"] - attr["base"] - attr["pred"] - attr["gap"] - attr["cost"]
    cnt["track_l1"] /= N
    cnt["outside_2pct"] /= N
    extra = (
        {"weights": np.stack(W_hist, axis=1), "gross_open": G_open, "gross_after_sales": G_sold}
        if W_hist is not None
        else {}
    )
    import dataclasses

    return RunResult(
        policy=policy.describe(),
        config=dataclasses.asdict(cfg),
        wealth=wealth,
        ret=ret,
        cost=cost,
        traded=traded,
        gross=gross,
        gross_ov=g_ov,
        gross_id=g_id,
        attr=attr,
        counts=cnt,
        extra=extra,
    )


# --------------------------------------------------------------------------- reference
def reference_run(
    arr: MarketArrays,
    path_index: int,
    policy: Policy,
    target_fn,
    cfg: SimConfig,
    forced: np.ndarray | None = None,
    trace: list | None = None,
    delist: tuple[np.ndarray, np.ndarray] | None = None,
    suspended: np.ndarray | None = None,
) -> np.ndarray:
    """Plain per-path implementation with explicit orders (formal sizing only). Returns the
    wealth at closes warmup..T-1. Used to check ``run``; slow by design. ``forced``,
    ``delist`` and ``suspended`` are given for all paths, as for ``run``."""
    if cfg.sizing != "close":
        raise ValueError("the reference executor implements the formal timeline only")
    a = arr.subset([path_index])
    est = estimates(a, cfg)
    OP, C, F, rf = a.open[0], a.close[0], a.forecast[0], a.rf
    T, m = C.shape
    lag = cfg.signal_lag
    policy.reset(1, m)
    k_est = cfg.k_est
    cap, G = cfg.hard_cap, cfg.max_gross

    def ok(x: float) -> bool:
        return bool(np.isfinite(x)) and x > 0

    if delist is None:
        dl_t, dl_v = [-1] * m, [0.0] * m
    else:
        dl_t = [int(x) for x in np.asarray(delist[0]).reshape(-1, m)[path_index]]
        dl_v = [float(x) for x in np.asarray(delist[1]).reshape(-1, m)[path_index]]
    sus = (lambda t, j: False) if suspended is None else (lambda t, j: bool(suspended[path_index, t, j]))

    cash = float(cfg.capital)
    for t in range(1, cfg.warmup + 1):
        cash *= 1.0 + rf[t]
    shares = [0.0] * m
    gone = [0 <= dl_t[j] <= cfg.warmup for j in range(m)]
    last_px = [0.0] * m
    last_ix = [-1] * m
    for t in range(cfg.warmup + 1):
        for j in range(m):
            if ok(C[t, j]) and not sus(t, j):
                last_px[j], last_ix[j] = float(C[t, j]), t
    pend = [False] * m
    out = [cash]
    tvar = np.zeros((1, m))
    w_raw_prev = None
    lam_t = 0.5 ** (1.0 / cfg.tvar_hl)
    dst = np.zeros((1, m))
    unfilled = np.zeros((1, m))
    for t in range(cfg.warmup, T - 1):
        fresh = [last_ix[j] == t for j in range(m)]
        trd = [fresh[j] and not sus(t, j) and not gone[j] for j in range(m)]
        price = [float(C[t, j]) if fresh[j] else 0.0 for j in range(m)]
        value = [shares[j] * last_px[j] for j in range(m)]
        W = cash + sum(value)
        w_pre = [v / W if W > 0 else 0.0 for v in value]
        wp = np.array([w_pre])
        trd_a = np.array([trd])
        if forced is None:
            f_t = None
            must = [False] * m
        else:
            for j in range(m):
                if bool(forced[path_index, t, j]) and shares[j] > 1e-12:
                    pend[j] = True
            f_t = np.array([[bool(forced[path_index, t, j]) or pend[j] for j in range(m)]])
            must = [pend[j] and shares[j] > 1e-12 for j in range(m)]
        brk = [cap is not None and w_pre[j] > cap + 1e-12 for j in range(m)]
        w_need, _ = apply_mandatory(wp, _St(wp, trd_a, np.array([W])), cfg, f_t)
        need = [trd[j] and float(w_need[0, j]) < w_pre[j] - 1e-12 for j in range(m)]
        decide = ((t - cfg.warmup) % policy.decide_every) == (policy.offset % policy.decide_every)
        orders: list[tuple[int, float]] = []
        req = None
        if decide:
            ft = (F[t - lag] if t - lag >= 0 else np.zeros(m))[None, :]
            var_t = est.var[:, t]
            w_raw, _ = target_fn(ft, var_t)
            if w_raw_prev is not None:
                tvar = lam_t * tvar + (1 - lam_t) * (w_raw - w_raw_prev) ** 2 / policy.decide_every
            w_raw_prev = w_raw
            aux1 = {
                "f_sd": est.f_sd[:, t],
                "dt": policy.decide_every,
                "rho1": est.phi[:, t],
                "rho2": est.phi2[:, t],
            }
            w_tgt = policy.target(ft, var_t, target_fn, wp, aux1)
            st = DecisionState(
                t=t,
                w_pre=wp,
                wealth=np.array([W]),
                cash=np.array([cash]),
                shares=np.array([shares]),
                price=np.array([price]),
                tradable=trd_a,
                f=ft,
                w_tgt=w_tgt,
                w_raw=w_raw,
                var=var_t,
                tvar=tvar,
                phi=est.phi[:, t],
                k_est=k_est,
                days_since_trade=dst,
                unfilled=unfilled,
            )
            disc = np.maximum(np.nan_to_num(policy.trade(st), nan=0.0), 0.0)
            w_req, _ = apply_mandatory(disc, st, cfg, f_t)
            req = [float(x) for x in w_req[0]]
            mand = [
                trd[j] and (abs(req[j] - float(disc[0, j])) > 1e-12 or brk[j] or must[j]) for j in range(m)
            ]
            send = list(trd)
        else:
            w_req, _ = apply_mandatory(wp, _St(wp, trd_a, np.array([W])), cfg, f_t)
            req = [float(x) for x in w_req[0]]
            mand = [trd[j] and (abs(req[j] - w_pre[j]) > 1e-12 or must[j]) for j in range(m)]
            send = list(mand)
        if decide or any(mand):
            # target share counts (constraint-aware integer rounding)
            raw = [req[j] * W / price[j] if trd[j] else shares[j] for j in range(m)]
            tgt = list(raw)
            if cfg.integer_shares:
                up = [False] * m
                lo = [0.0] * m
                for j in range(m):
                    if not trd[j]:
                        continue
                    lo[j] = float(math.floor(raw[j] + 1e-9))
                    r = float(math.floor(raw[j] + 0.5 + 1e-9))
                    if r > lo[j] and cap is not None and r * price[j] > cap * W * (1 + 1e-12):
                        r = lo[j]
                    tgt[j] = r
                    up[j] = r > lo[j]
                fixed = sum(value[j] for j in range(m) if not trd[j])
                for _ in range(m):
                    g = sum(tgt[j] * price[j] for j in range(m) if trd[j]) + fixed
                    if not (g > G * W * (1 + 1e-12)) or not any(up):
                        break
                    best, bj = -math.inf, -1
                    for j in range(m):
                        ex = math.floor((tgt[j] - raw[j]) * 1e9 + 0.5)
                        if up[j] and ex > best:
                            best, bj = ex, j
                    tgt[bj], up[bj] = lo[bj], False
            for j in range(m):
                if not send[j]:
                    continue
                q = tgt[j] - shares[j]
                is_exit = tgt[j] <= 0 and shares[j] > 0
                if (
                    cfg.min_notional > 0
                    and abs(q) * price[j] < cfg.min_notional
                    and not is_exit
                    and not ((mand[j] or need[j]) and q < 0)
                ):
                    continue
                if (
                    cfg.fee_min > 0
                    and q != 0
                    and abs(q) * price[j] <= cfg.fee_min
                    and not is_exit
                    and not ((mand[j] or need[j]) and q < 0)
                ):
                    continue
                if abs(q) < 1e-12 * max(abs(shares[j]), 1.0):
                    continue
                orders.append((j, q))
        # ---- open of t+1
        u = t + 1
        for j in range(m):
            if dl_t[j] == u and not gone[j]:
                cash += shares[j] * dl_v[j]
                shares[j] = 0.0
                gone[j] = True
        live = [ok(OP[u, j]) and not sus(u, j) and not gone[j] for j in range(m)]
        k = cfg.k_real_bps / 1e4 * (1.0 + cfg.stress_cost_mult * float(a.stress[0, u]))

        def fee(n: float, k: float = k) -> float:
            c = k * n
            return max(c, cfg.fee_min) if (cfg.fee_min > 0 and n > 0) else c

        filled = [0.0] * m
        for j, q in orders:
            if q < 0 and live[j]:
                n = -q * float(OP[u, j])
                cash += n - fee(n)
                shares[j] += q
                filled[j] = q
        buys = {j: q for j, q in orders if q > 0 and live[j]}
        px = [float(OP[u, j]) if live[j] else last_px[j] for j in range(m)]
        V = sum(shares[j] * px[j] for j in range(m))
        E = cash + V
        g_eff = max(G, V / E if E > 0 else 0.0)

        def tol(x: float) -> float:
            return x * (1 + 1e-12) + 1e-9

        if cap is not None:  # clip to the cap room on the equity after the requested buys' fees
            e_req = E - sum(fee(q * float(OP[u, j])) for j, q in buys.items())
            for j in list(buys):
                o = float(OP[u, j])
                qmax = max(cap * e_req - shares[j] * o, 0.0) / o
                if buys[j] > qmax * (1 + 1e-12) + 1e-12:
                    buys[j] = float(math.floor(qmax + 1e-9)) if cfg.integer_shares else qmax
        prot = [
            cap is not None and buys.get(j, 0.0) <= 0 and shares[j] > 0 and shares[j] * px[j] <= tol(cap * E)
            for j in range(m)
        ]

        o_u = [float(x) for x in OP[u]]

        def checks(bq: dict, o_u=o_u, E=E, cash=cash, V=V, g_eff=g_eff, prot=prot, px=px) -> tuple:
            B = sum(q * o_u[j] for j, q in bq.items())
            fees = sum(fee(q * o_u[j]) for j, q in bq.items() if q > 0)
            ep = E - fees
            c_ok = B + fees <= tol(cash)
            r_ok = V + B <= tol(g_eff * ep)
            p_ok = True
            if cap is not None:
                for j, q in bq.items():
                    if q > 0 and (shares[j] + q) * o_u[j] > tol(cap * ep):
                        p_ok = False
                for j in range(m):
                    if prot[j] and shares[j] * px[j] > tol(cap * ep):
                        p_ok = False
            return c_ok, r_ok, p_ok

        def scale(s: float, buys=buys) -> dict:
            return {
                j: (float(math.floor(q * s + 1e-9)) if cfg.integer_shares else q * s) for j, q in buys.items()
            }

        B = sum(q * OP[u, j] for j, q in buys.items())
        if buys and B > 0 and not all(checks(buys)):
            if cfg.fee_min == 0:  # closed form (proportional costs)
                s = 1.0
                if B * (1 + k) > cash * (1 + 1e-12) + 1e-9:
                    s = min(s, cash / (B * (1 + k)))
                if V + B > g_eff * (E - k * B) * (1 + 1e-12) + 1e-9:
                    s = min(s, (g_eff * E - V) / (B * (1 + g_eff * k)))
                e_k = E - k * B
                if cap is not None and any(prot[j] and shares[j] * px[j] > tol(cap * e_k) for j in range(m)):
                    L = max(shares[j] * px[j] for j in range(m) if prot[j]) / cap
                    if k * B > 0:
                        s = min(s, (E - L) / (k * B))
                buys = scale(min(max(s, 0.0), 1.0))
            else:  # minimum fee: bisection on the exact checks
                lo, hi = 0.0, 1.0
                for _ in range(_BISECT):
                    mid = 0.5 * (lo + hi)
                    if all(checks(scale(mid))):
                        lo = mid
                    else:
                        hi = mid
                buys = scale(lo)
        for j, q in buys.items():
            n = q * float(OP[u, j])
            cash -= n + fee(n)
            shares[j] += q
            filled[j] = q
        if -1e-7 < cash < 0:
            cash = 0.0
        if trace is not None:
            trace.append((t, list(orders), list(filled)))
        for j in range(m):
            if pend[j] and shares[j] <= 1e-12:
                pend[j] = False
        dst = np.where(np.abs(np.array([filled])) > 1e-9, 0.0, dst + 1.0)
        cash *= 1.0 + rf[u]
        for j in range(m):
            if ok(C[u, j]) and not sus(u, j):
                last_px[j], last_ix[j] = float(C[u, j]), u
            elif shares[j] > 1e-12 and u - last_ix[j] > cfg.max_stale and cfg.on_stale_limit == "raise":
                raise StalePriceError(f"stale mark beyond {cfg.max_stale} sessions at session {u}")
        out.append(cash + sum(shares[j] * last_px[j] for j in range(m)))
    return np.array(out)
