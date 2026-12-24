"""Closed-loop simulator for position managers (Phase 4.0).

Formal timeline (``sizing="close"``, the default):

1. At the close of t, mark holdings at close-t prices: wealth W_t, actual weights w_pre
   (so price drift since the last trade is seen, never assumed away).
2. Update observable estimates (rolling return variance, forecast persistence, forecast scale,
   target-change variance) from data up to t.
3. The target rule builds w_tgt from the forecast published at close t (optionally a stale
   one, ``signal_lag``).
4. The trade rule requests weights w_req.
5. Mandatory checks (``apply_mandatory``): long-only, no leverage (gross <= ``max_gross``),
   per-name hard cap (a breach, active or caused by prices, is cut back to ``reset_to``),
   forced exits, and untradeable names (no close price) left as they are. These run after the
   trade rule, so no band or speed can hold a position through them.
6. Orders are share quantities sized with close-t prices and W_t: they are fixed before the
   open of t+1 and never re-sized with the next open (no look-ahead).
7. At the open of t+1: sells fill first at the open price, less costs. Buys fill against the
   cash actually held plus those sale proceeds (proceeds settle in time for same-open buys:
   a declared sequencing assumption); if cash is short, all buys are scaled down pro rata and
   the remainder is recorded as unfilled. A name with no open price (zero / delisted) is not
   filled. With ``integer_shares`` quantities are whole shares (target shares rounded, scaled
   buys floored). Costs: ``k_real`` per unit of traded notional (times 1 + ``stress_cost_mult``
   x stress level), with an optional minimum fee per order.
8. Cash earns the session's cash rate. The book is marked at the close of t+1, and step 1
   repeats with the holdings that actually resulted.

``sizing="open"`` is the Phase 3 convention (``harness.runner.execute_fast``): requested
weights are applied at the open with open equity and an exact cost solve. It exists only to
reproduce Phase 3 results path by path and to measure what the formal sizing changes.

``reference_run`` is a deliberately plain per-path implementation of the same accounting with
explicit orders; ``tests/test_position_sim.py`` checks that both agree.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from pts.portfolio.position.arrays import MarketArrays
from pts.portfolio.position.managers import DecisionState, Policy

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

    def __post_init__(self) -> None:
        if self.sizing not in ("close", "open"):
            raise ValueError("sizing must be 'close' or 'open'")
        if self.sizing == "open" and (self.integer_shares or self.fee_min or self.min_notional):
            raise ValueError("Phase 3 compatible sizing supports proportional costs only")
        if self.capital <= 0 or self.k_real_bps < 0 or self.warmup < 2:
            raise ValueError("bad settings")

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


def estimates(arr: MarketArrays, cfg: SimConfig) -> Estimates:
    C = arr.close
    r = np.zeros_like(C)
    prev = C[:, :-1]
    r[:, 1:] = np.divide(C[:, 1:] - prev, prev, out=np.zeros_like(prev), where=prev > 0)
    var = _rolling_mean(r * r, cfg.var_lookback)
    F = arr.forecast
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
def apply_mandatory(w_req: np.ndarray, st: DecisionState, cfg: SimConfig, forced: np.ndarray | None):
    """Rules that override any discretionary request. Returns (weights, n_mandatory per path)."""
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
    over = g > cfg.max_gross + 1e-12
    if over.any():
        # scale tradable names down so that gross <= max_gross (untradeable ones stay as they are)
        fixed = np.where(st.tradable, 0.0, w).sum(1)
        room = np.maximum(cfg.max_gross - fixed, 0.0)
        tw = np.where(st.tradable, w, 0.0).sum(1)
        s = np.where(over, np.divide(room, tw, out=np.zeros_like(tw), where=tw > 0), 1.0)
        w = np.where(st.tradable, w * s[:, None], w)
        n_mand += over
    return w, n_mand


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


def run(
    arr: MarketArrays,
    policy: Policy,
    target_fn,
    cfg: SimConfig,
    *,
    est: Estimates | None = None,
    forced: np.ndarray | None = None,
    oracle_phi: float | None = None,
    keep_weights: bool = False,
    trace: list | None = None,
) -> RunResult:
    """Vectorised closed loop over all paths of ``arr``."""
    OP, C, F, rf = arr.open, arr.close, arr.forecast, arr.rf
    P, T, m = C.shape
    est = est or estimates(arr, cfg)
    policy.reset(P, m)
    s0 = cfg.warmup
    N = T - 1 - s0
    k_est = cfg.k_est
    k0 = cfg.k_real_bps / 1e4

    cash = np.full(P, float(cfg.capital))
    for t in range(1, s0 + 1):
        cash *= 1.0 + rf[t]
    h = np.zeros((P, m))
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
            "buy_orders",
            "sell_orders",
            "reversals",
            "unfilled_events",
            "cash_limited_events",
            "mandatory",
            "entries",
            "held_asset_days",
            "decisions",
            "track_l1",
            "outside_2pct",
        )
    }
    last_sign = np.zeros((P, m))
    last_day = np.full((P, m), -(10**9))
    dst = np.zeros((P, m))
    unfilled = np.zeros((P, m))
    tvar = np.zeros((P, m))
    w_raw_prev = None
    lam_t = 0.5 ** (1.0 / cfg.tvar_hl)
    w_raw_last = np.zeros((P, m))
    W_hist = [] if keep_weights else None

    for i, t in enumerate(range(s0, T - 1)):
        Ct = C[:, t]
        tradable = Ct > 0
        val = np.where(tradable, h * Ct, 0.0)
        W = cash + val.sum(1)
        w_pre = np.divide(val, W[:, None], out=np.zeros_like(val), where=W[:, None] > 0)
        decide = ((t - s0) % policy.decide_every) == (policy.offset % policy.decide_every)
        orders = np.zeros((P, m))
        w_req_open = None
        if decide:
            ft = F[:, max(t - cfg.signal_lag, 0)]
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
            w_req = policy.trade(st)
            w_req, n_mand = apply_mandatory(w_req, st, cfg, None if forced is None else forced[:, t])
            cnt["mandatory"] += n_mand
            cnt["decisions"] += 1
            w_raw_last = w_raw
            if cfg.sizing == "close":
                d_sh = np.divide(w_req * W[:, None], Ct, out=h.copy(), where=tradable)
                if cfg.integer_shares:  # round half up, with a tolerance so float noise cannot flip ties
                    d_sh = np.floor(d_sh + 0.5 + 1e-9)
                orders = np.where(tradable, d_sh - h, 0.0)
                exits = (d_sh <= 0) & (h > 0)
                if cfg.min_notional > 0:
                    small = (np.abs(orders) * Ct < cfg.min_notional) & ~exits
                    orders = np.where(small, 0.0, orders)
                orders = np.where(np.abs(orders) < 1e-12 * np.maximum(np.abs(h), 1.0), 0.0, orders)
            else:
                w_req_open = w_req

        # ------------------------------------------------ open of t+1
        Ot = OP[:, t + 1]
        live = Ot > 0
        kr = k0 * (1.0 + cfg.stress_cost_mult * arr.stress[:, t + 1])
        h_old = h.copy()
        ov_dollar = np.where(tradable, h_old * Ct, 0.0)
        if w_req_open is not None:  # Phase 3 compatible: size at the open with open equity
            vo = np.where(live, h * Ot, 0.0)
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
            filled = np.where(live, np.divide(w_req_open * e[:, None], Ot, out=h.copy(), where=live) - h, 0.0)
            h = h + filled
            cash = cash - dv.sum(1) - cst
            cash = np.where((cash < 0) & (cash > -1e-9 * np.maximum(e_open, 1.0)), 0.0, cash)
            tr = np.abs(dv).sum(1)
            unf = np.zeros((P, m))
        else:
            q = np.where(live, orders, 0.0)
            unf = orders - q  # dead at the open
            sell_n = np.where(q < 0, -q * Ot, 0.0)
            sell_c = _fee(sell_n, kr[:, None], cfg.fee_min)
            avail = cash + sell_n.sum(1) - sell_c.sum(1)
            buy_q = np.where(q > 0, q, 0.0)
            buy_n = buy_q * Ot
            buy_c = _fee(buy_n, kr[:, None], cfg.fee_min)
            need = buy_n.sum(1) + buy_c.sum(1)
            short = need > avail * (1 + 1e-12) + 1e-9
            if short.any():
                nb = (buy_n > 0).sum(1)
                gross_n = (buy_n * (1 + kr[:, None])).sum(1)
                s = np.clip(
                    np.divide(avail - nb * cfg.fee_min, gross_n, out=np.zeros(P), where=gross_n > 0), 0.0, 1.0
                )
                s = np.where(short, s, 1.0)
                new_q = buy_q * s[:, None]
                if cfg.integer_shares:
                    new_q = np.floor(new_q + 1e-9)
                unf = unf + (buy_q - new_q)
                buy_q = new_q
                buy_n = buy_q * Ot
                buy_c = _fee(buy_n, kr[:, None], cfg.fee_min)
                cnt["cash_limited_events"] += short
            sell_q = np.where(q < 0, q, 0.0)
            filled = sell_q + buy_q
            h = h + filled
            cst = sell_c.sum(1) + buy_c.sum(1)
            cash = avail - buy_n.sum(1) - buy_c.sum(1)
            cash = np.where((cash < 0) & (cash > -1e-7), 0.0, cash)
            tr = sell_n.sum(1) + buy_n.sum(1)
        cnt["unfilled_events"] += (np.abs(unf) > 1e-9).any(1)
        unfilled = unf
        if trace is not None:
            trace.append((t, orders.copy(), filled.copy(), cst.copy()))
        id_dollar = np.where(live, h * Ot, 0.0)
        cash = cash * (1.0 + rf[t + 1])
        C1 = C[:, t + 1]
        W1 = cash + np.where(C1 > 0, h * C1, 0.0).sum(1)

        # ------------------------------------------------ bookkeeping
        traded_mask = np.abs(filled) > 1e-9
        sgn = np.sign(filled)
        rev = (
            traded_mask & (last_sign != 0) & (sgn != last_sign) & ((t + 1 - last_day) <= cfg.reversal_window)
        )
        cnt["reversals"] += rev.sum(1)
        last_sign = np.where(traded_mask, sgn, last_sign)
        last_day = np.where(traded_mask, t + 1, last_day)
        cnt["orders"] += traded_mask.sum(1)
        cnt["buy_orders"] += (filled > 1e-9).sum(1)
        cnt["sell_orders"] += (filled < -1e-9).sum(1)
        cnt["entries"] += ((h_old <= 1e-12) & (h > 1e-12)).sum(1)
        cnt["held_asset_days"] += (h > 1e-12).sum(1)
        dst = np.where(traded_mask, 0.0, dst + 1.0)
        w_close = np.divide(
            np.where(C1 > 0, h * C1, 0.0), W1[:, None], out=np.zeros((P, m)), where=W1[:, None] > 0
        )
        gap_l1 = np.abs(w_close - w_raw_last).sum(1)
        cnt["track_l1"] += gap_l1
        cnt["outside_2pct"] += (np.abs(w_close - w_raw_last) > 0.02).mean(1)

        R = np.divide(W1, W, out=np.zeros(P), where=W > 0) - 1.0
        Wd = np.where(W > 0, W, np.nan)
        A["cash"] += rf[t + 1]
        A["base"] += np.nan_to_num((id_dollar * arr.base[:, t + 1]).sum(1) / Wd)
        A["pred"] += np.nan_to_num((id_dollar * arr.pred[:, t + 1]).sum(1) / Wd)
        A["gap"] += np.nan_to_num((ov_dollar * arr.gap_exp[:, t + 1]).sum(1) / Wd)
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
    extra = {"weights": np.stack(W_hist, axis=1)} if W_hist is not None else {}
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
) -> np.ndarray:
    """Plain per-path implementation with explicit orders (formal sizing only). Returns the
    wealth at closes warmup..T-1. Used to check ``run``; slow by design."""
    if cfg.sizing != "close":
        raise ValueError("the reference executor implements the formal timeline only")
    a = arr.subset([path_index])
    est = estimates(a, cfg)
    OP, C, F, rf = a.open[0], a.close[0], a.forecast[0], a.rf
    T, m = C.shape
    policy.reset(1, m)
    k_est = cfg.k_est
    cash = float(cfg.capital)
    for t in range(1, cfg.warmup + 1):
        cash *= 1.0 + rf[t]
    shares = [0.0] * m
    out = [cash]
    tvar = np.zeros((1, m))
    w_raw_prev = None
    lam_t = 0.5 ** (1.0 / cfg.tvar_hl)
    dst = np.zeros((1, m))
    unfilled = np.zeros((1, m))
    for t in range(cfg.warmup, T - 1):
        price = [float(C[t, j]) for j in range(m)]
        value = [shares[j] * price[j] if price[j] > 0 else 0.0 for j in range(m)]
        W = cash + sum(value)
        w_pre = [v / W if W > 0 else 0.0 for v in value]
        orders: list[tuple[int, float]] = []  # (asset, signed shares)
        if ((t - cfg.warmup) % policy.decide_every) == (policy.offset % policy.decide_every):
            ft = F[max(t - cfg.signal_lag, 0)][None, :]
            var_t = est.var[:, t]
            w_raw, _ = target_fn(ft, var_t)
            if w_raw_prev is not None:
                tvar = lam_t * tvar + (1 - lam_t) * (w_raw - w_raw_prev) ** 2 / policy.decide_every
            w_raw_prev = w_raw
            wp = np.array([w_pre])
            trd = np.array([[p > 0 for p in price]])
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
                tradable=trd,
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
            w_req, _ = apply_mandatory(
                policy.trade(st), st, cfg, None if forced is None else forced[[path_index], t]
            )
            for j in range(m):
                if price[j] <= 0:
                    continue
                target_sh = float(w_req[0, j]) * W / price[j]
                if cfg.integer_shares:
                    target_sh = float(math.floor(target_sh + 0.5 + 1e-9))
                q = target_sh - shares[j]
                is_exit = target_sh <= 0 and shares[j] > 0
                if cfg.min_notional > 0 and abs(q) * price[j] < cfg.min_notional and not is_exit:
                    continue
                if abs(q) < 1e-12 * max(abs(shares[j]), 1.0):
                    continue
                orders.append((j, q))
        # open of t+1: sells first, then buys within available cash
        k = cfg.k_real_bps / 1e4 * (1.0 + cfg.stress_cost_mult * float(a.stress[0, t + 1]))

        def fee(n: float, k: float = k) -> float:
            c = k * n
            return max(c, cfg.fee_min) if (cfg.fee_min > 0 and n > 0) else c

        filled = [0.0] * m
        for j, q in orders:
            o = float(OP[t + 1, j])
            if q < 0 and o > 0:
                n = -q * o
                cash += n - fee(n)
                shares[j] += q
                filled[j] = q
        buys = [(j, q) for j, q in orders if q > 0 and OP[t + 1, j] > 0]
        need = sum(q * OP[t + 1, j] + fee(q * OP[t + 1, j]) for j, q in buys)
        if need > cash * (1 + 1e-12) + 1e-9:
            gross_n = sum(q * OP[t + 1, j] * (1 + k) for j, q in buys)
            s = min(max((cash - len(buys) * cfg.fee_min) / gross_n, 0.0), 1.0) if gross_n > 0 else 0.0
            buys = [(j, (math.floor(q * s + 1e-9) if cfg.integer_shares else q * s)) for j, q in buys]
        for j, q in buys:
            o = float(OP[t + 1, j])
            n = q * o
            cash -= n + fee(n)
            shares[j] += q
            filled[j] = q
        if -1e-7 < cash < 0:
            cash = 0.0
        if trace is not None:
            trace.append((t, list(orders), list(filled)))
        dst = np.where(np.abs(np.array([filled])) > 1e-9, 0.0, dst + 1.0)
        cash *= 1.0 + rf[t + 1]
        W1 = cash + sum(shares[j] * C[t + 1, j] for j in range(m) if C[t + 1, j] > 0)
        out.append(W1)
    return np.array(out)
