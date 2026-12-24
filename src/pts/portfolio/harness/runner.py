"""Experiment runner: decisions, execution, ex-post evaluation and aggregation.

The six layers of the harness and where each lives:

1. hidden truth            ``dgp.Truth`` (generated, never given to ordinary policies)
2. observable information  ``dgp.Observable``, sliced to the decision close here
3. forecasts and estimates ``Observable.forecast`` (and anything a policy computes itself)
4. portfolio decisions     ``decide_path`` -> {decision position: weights or None}
5. realized outcomes       ``execute_fast`` / ``execute_engine`` -> ``PathRun``
6. ex-post evaluation      ``evaluate_path`` (may read the truth) and ``summarize``

Execution modes:

- ``engine``: the corrected M1-M2 ``run_portfolio`` (sleeve accounting, invariants,
  participation limits, whole shares). The reference.
- ``fast``: a vectorised book with fractional shares, a linear cost of ``cost_bps`` per
  unit of traded notional and no liquidity limits. Same timing (decide at the close of t,
  trade at the open of t+1, cash earns the daily rate after trading). It matches the
  engine to rounding error with zero costs and to within the cost term otherwise
  (tests/test_m3_harness.py); it exists so that 5,000-10,000-path confirmation runs fit
  on a laptop. It cannot model participation limits or whole shares.

Common random numbers: every policy in a run sees the same ``World`` for a given path;
market paths depend only on (MarketSpec, seed, path), never on the list of policies.
"""

from __future__ import annotations

import hashlib
import json
import math
import platform
import subprocess
import sys
import time
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd

from pts.backtest.costs import CostModel
from pts.portfolio.engine import PortfolioResult, run_portfolio
from pts.portfolio.harness.dgp import YEAR, MarketSpec, World, generate
from pts.portfolio.harness.policies import Observation, OracleInfo, Policy
from pts.portfolio.harness.rng import stream
from pts.portfolio.pricing import Delisting
from pts.portfolio.types import PortfolioTargets

HARNESS_VERSION = "m3.2/2026-12-24"
WEIGHT_TOL = 1e-9


@dataclass(frozen=True)
class ExecutionSpec:
    mode: Literal["fast", "engine"] = "fast"
    capital: float = 100_000.0
    cost_bps: float = 0.0  # one-way cost per unit of traded notional (engine: half spread)
    impact_coef: float = 0.0  # engine only
    participation: float | None = None  # engine only
    round_shares: bool = False  # engine only
    rebalance_every: int = 5
    warmup: int = 63

    def __post_init__(self) -> None:
        if self.mode not in ("fast", "engine"):
            raise ValueError("mode must be 'fast' or 'engine'")
        if self.mode == "fast" and (self.impact_coef or self.participation is not None or self.round_shares):
            raise ValueError("impact, participation and whole shares need mode='engine'")
        if self.rebalance_every < 1 or self.warmup < 1 or self.capital <= 0 or self.cost_bps < 0:
            raise ValueError("bad execution settings")


@dataclass(frozen=True)
class ExperimentConfig:
    name: str
    market: MarketSpec
    execution: ExecutionSpec = field(default_factory=ExecutionSpec)
    n_paths: int = 500
    seed: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @property
    def experiment_id(self) -> str:
        """Stable id of the market and execution settings (not of the policies)."""
        blob = json.dumps({"harness": HARNESS_VERSION, "config": self.to_dict()}, sort_keys=True, default=str)
        return hashlib.sha256(blob.encode()).hexdigest()[:16]


def policy_id(p: Policy) -> str:
    blob = json.dumps(
        {"class": type(p).__name__, "name": p.name, "params": p.params()}, sort_keys=True, default=str
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:12]


def decision_positions(n_days: int, ex: ExecutionSpec) -> list[int]:
    """Decision closes: warmup, warmup + every, ... (each needs a later session)."""
    return list(range(ex.warmup, n_days - 1, ex.rebalance_every))


# ----------------------------------------------------------------------------- layer 4
def _observation(world: World, t: int) -> Observation:
    return Observation(world.observable, t)


def holding_window(n_days: int, t: int, h: int) -> tuple[np.ndarray, np.ndarray, bool]:
    """The interval a decision at the close of ``t`` can earn, with rebalance interval h.

    It fills at the open of t+1 and exits at the open of t+1+h, or at the last close if
    the path ends first. Returns (intraday sessions held, overnight gaps held, exits at an
    open). The gap into t+1 occurs before the fill and is excluded; the gap into t+1+h
    occurs before the exit and is included."""
    end = t + 1 + h
    sessions = np.arange(t + 1, min(end, n_days))
    gaps = np.arange(t + 2, min(end, n_days - 1) + 1)
    return sessions, gaps, end < n_days


def expected_hold(
    world: World, t: int, h: int, *, regimes: Literal["current", "actual"] = "actual"
) -> tuple[np.ndarray, float, np.ndarray, int]:
    """Expected simple return of each asset over ``holding_window(t, h)``, the cash return
    over the same interval, the expected open-to-close return of the fill session t+1 alone,
    and the number of sessions held.

    Conditioning: the DGP's parameters and the state at the close of t. The predictable
    part of session j is k_j * s_{j-1}; for j > t+1 the future state enters through
    E[s_{j-1} | s_t] = phi^(j-1-t) s_t, never through its realized value. Expected gaps
    (jump drift, events with their true p) are parameters and are known ahead.

    ``regimes``: "current" (what the parameter oracle gets) holds the premium and the
    signal loading in effect at session t fixed over the interval: the oracle does not
    foresee a regime change or a scheduled change in the loading. "actual" (for ex-post
    evaluation, e.g. selection statistics) uses the parameters actually in force in each
    session, still with expected, not realized, future states.

    Approximation: E[prod(1 + x_j)] is taken as prod(1 + E[x_j]). The neglected terms are
    conditional covariances of the predictable parts across sessions, k^2 * Var(s) per
    pair (1e-6 for the default pred_vol of 0.001), identical across assets with the same
    loading, so they shift all assets alike and do not change rankings."""
    tr, o = world.truth, world.observable
    T = len(o.close)
    sess, gaps, _ = holding_window(T, t, h)
    comp = tr.components
    rf = o.cash_rate.to_numpy()
    m = len(world.spec.names)
    alpha = comp["alpha"].to_numpy()[t]
    if regimes == "actual":
        prem = comp["premium"].to_numpy()[sess]
        k = tr.coef.to_numpy()[sess]
    elif regimes == "current":
        prem = np.broadcast_to(comp["premium"].to_numpy()[t], (len(sess), m))
        k = np.full(len(sess), float(tr.coef.to_numpy()[t]))
        sig = world.spec.signal
        if sig is not None and sig.edge_vol > 0 and tr.coef_base is not None:
            # the loading's drift d_t = k_t - k_sched_t is a state known at t; its future
            # values enter through E[d_j | d_t] = q^(j-t) d_t (regime and schedule held fixed)
            base = float(tr.coef_base.to_numpy()[t])
            k = base + (k - base) * sig.edge_persistence ** (sess - t).astype(float)
    else:
        raise ValueError("regimes must be 'current' or 'actual'")
    exp_r = rf[sess][:, None] + prem + alpha[None, :]
    if tr.latent is not None:
        phi = world.spec.signal.persistence
        s_t = tr.latent.to_numpy()[t]
        decay = phi ** (sess - 1 - t).astype(float)
        exp_r = exp_r + (k * decay)[:, None] * s_t[None, :]
    gap_e = comp["gap"].to_numpy()[gaps]
    hold = np.prod(1.0 + exp_r, axis=0) * np.prod(1.0 + gap_e, axis=0) - 1.0
    cash = float(np.prod(1.0 + rf[sess]) - 1.0)
    return hold, cash, exp_r[0], len(sess)


def _oracle(world: World, t: int, ex: ExecutionSpec, access: str) -> OracleInfo | None:
    if access == "observable":
        return None
    o = world.observable
    names = o.close.columns
    T = len(o.close)
    if access == "parameter_oracle":
        hold, cash, sess1, n = expected_hold(world, t, ex.rebalance_every, regimes="current")
        return OracleInfo(
            mu_hold=pd.Series(hold, index=names),
            mu_session=pd.Series(sess1, index=names),
            cash_session=float(o.cash_rate.iloc[t + 1]),
            cash_hold=cash,
            hold_sessions=n,
        )
    if access == "perfect_foresight":
        sess, _, at_open = holding_window(T, t, ex.rebalance_every)
        exit_px = o.open.iloc[sess[-1] + 1] if at_open else o.close.iloc[T - 1]
        rf = o.cash_rate.to_numpy()[sess]
        entry = o.open.iloc[t + 1]
        r = (exit_px / entry.where(entry > 0) - 1.0).fillna(-1.0)  # a dead asset cannot be bought
        return OracleInfo(
            realized_hold=r.copy(), cash_hold=float(np.prod(1.0 + rf) - 1.0), hold_sessions=len(sess)
        )
    raise ValueError(f"unknown access level {access!r}")


def _clean(w: Mapping[str, float] | None, assets: Sequence[str], who: str) -> dict[str, float] | None:
    if w is None:
        return None
    out = {}
    for a, x in w.items():
        if a not in assets:
            raise ValueError(f"{who}: unknown asset {a!r}")
        if not np.isfinite(x) or x < -WEIGHT_TOL:
            raise ValueError(f"{who}: weight for {a} must be finite and >= 0, got {x}")
        if x > WEIGHT_TOL:
            out[a] = float(x)
    if sum(out.values()) > 1.0 + WEIGHT_TOL:
        raise ValueError(f"{who}: weights sum to {sum(out.values()):.6g} > 1 (no leverage)")
    return out


def decide_path(world: World, policy: Policy, ex: ExecutionSpec) -> dict[int, dict[str, float] | None]:
    """Layer 4. The policy sees only observable data up to each decision close (plus the
    hidden fields its declared access level allows)."""
    assets = world.spec.names
    policy.reset(assets, stream(world.seed, "policy", policy.name, world.path))
    out: dict[int, dict[str, float] | None] = {}
    for t in decision_positions(world.spec.n_days, ex):
        w = policy.decide(_observation(world, t), _oracle(world, t, ex, policy.access))
        out[t] = _clean(w, assets, policy.name)
    return out


# ----------------------------------------------------------------------------- layer 5
@dataclass
class PathRun:
    equity: np.ndarray  # at each close
    cash: np.ndarray
    shares: np.ndarray  # held at each close (after any trade at that session's open)
    cost: np.ndarray  # charged per session
    traded: np.ndarray  # |external notional| per session
    mode: str
    engine: PortfolioResult | None = None


def execute_fast(
    world: World, targets: Mapping[int, Mapping[str, float] | None], ex: ExecutionSpec
) -> PathRun:
    o = world.observable
    OP, C = o.open.to_numpy(), o.close.to_numpy()
    rf = o.cash_rate.to_numpy()
    T, m = C.shape
    col = {a: j for j, a in enumerate(o.close.columns)}
    k = ex.cost_bps / 1e4
    trades: dict[int, np.ndarray] = {}
    for t, w in targets.items():
        if w is None:
            continue
        v = np.zeros(m)
        for a, x in w.items():
            v[col[a]] = x
        trades[t + 1] = v
    shares = np.zeros((T, m))
    cash = np.zeros(T)
    cost = np.zeros(T)
    traded = np.zeros(T)
    h = np.zeros(m)
    c = float(ex.capital)
    cash[0] = c
    for t in range(1, T):
        w = trades.get(t)
        if w is not None:
            live = OP[t] > 0  # a zero open is a dead asset: it can be neither bought nor sold
            w = np.where(live, w, 0.0)
            val = h * np.where(live, OP[t], 0.0)
            e_open = c + val.sum()
            e = e_open
            if k and e_open > 0:
                for _ in range(100):  # equity after costs: e = e_open - k * sum|w e - val|
                    new = e_open - k * np.abs(w * e - val).sum()
                    if abs(new - e) <= 1e-14 * e_open:
                        e = new
                        break
                    e = new
            dv = np.where(live, w * e - val, 0.0)
            cst = k * np.abs(dv).sum()
            h = np.where(live, (w * e) / np.where(live, OP[t], 1.0), h)
            c = c - dv.sum() - cst
            if c < 0 and c > -1e-9 * max(e_open, 1.0):
                c = 0.0
            cost[t], traded[t] = cst, np.abs(dv).sum()
        c *= 1.0 + rf[t]
        shares[t] = h
        cash[t] = c
    equity = cash + (shares * C).sum(axis=1)
    return PathRun(equity=equity, cash=cash, shares=shares, cost=cost, traded=traded, mode="fast")


def execute_engine(
    world: World, targets: Mapping[int, Mapping[str, float] | None], ex: ExecutionSpec
) -> PathRun:
    o = world.observable
    idx = o.close.index
    sched = {
        idx[t]: PortfolioTargets(date=idx[t], weights={"main": dict(w)}, budgets={"main": 1.0})
        for t, w in targets.items()
        if w is not None
    }
    # A zero price in the DGP is a confirmed total loss (an event with down = 100%), not
    # missing data: hand it to the engine as a worthless delisting on the session whose
    # open is first zero, so it is not treated as a stale mark.
    OP = o.open.to_numpy()
    delist = {}
    for j, a in enumerate(o.open.columns):
        z = np.nonzero(OP[:, j] <= 0)[0]
        if len(z):
            delist[a] = Delisting(date=idx[z[0]], final_value=0.0)
    res = run_portfolio(
        o.open.where(o.open > 0),
        o.close.where(o.close > 0),
        sched,
        delistings=delist or None,
        cost_model=CostModel(half_spread_bps=ex.cost_bps, impact_coef=ex.impact_coef),
        initial_cash=ex.capital,
        cash_rate=o.cash_rate,
        volume=o.volume,
        participation=ex.participation,
        round_shares=ex.round_shares,
    )
    traded = np.zeros(len(idx))
    if len(res.trades):
        pos = {d: i for i, d in enumerate(idx)}
        for d, n in res.trades.groupby("session")["notional"].apply(lambda s: s.abs().sum()).items():
            traded[pos[pd.Timestamp(d)]] = n
    return PathRun(
        equity=res.equity.to_numpy(),
        cash=res.cash.to_numpy(),
        shares=res.positions.reindex(columns=o.close.columns).to_numpy(),
        cost=res.costs.to_numpy(),
        traded=traded,
        mode="engine",
        engine=res,
    )


def execute(world: World, targets, ex: ExecutionSpec) -> PathRun:
    return execute_engine(world, targets, ex) if ex.mode == "engine" else execute_fast(world, targets, ex)


# ----------------------------------------------------------------------------- layer 6
def _ret(num: np.ndarray, den: np.ndarray) -> np.ndarray:
    """num / den - 1 where den > 0; 0 where den <= 0 (an asset already worth nothing)."""
    out = np.zeros(np.broadcast(num, den).shape)
    np.divide(num, den, out=out, where=den > 0)
    return np.where(den > 0, out - 1.0, 0.0)


def _exposures(world: World, run: PathRun, t_idx: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Weights carried through the overnight gap into each session (close weights of t-1)
    and through its open-to-close move (post-trade weights at the open of t)."""
    o = world.observable
    OP, C = o.open.to_numpy(), o.close.to_numpy()
    rf = o.cash_rate.to_numpy()
    E = run.equity
    w_ov = run.shares[t_idx - 1] * C[t_idx - 1] / E[t_idx - 1][:, None]
    pre_int_cash = run.cash[t_idx] / (1.0 + rf[t_idx])
    e_open_post = pre_int_cash + (run.shares[t_idx] * OP[t_idx]).sum(axis=1)
    w_in = run.shares[t_idx] * OP[t_idx] / e_open_post[:, None]
    return w_ov, w_in


def exposure_matched_returns(
    world: World, g_ov: np.ndarray, g_in: np.ndarray, t_idx: np.ndarray
) -> np.ndarray:
    """Session returns of the gross exposure-matched benchmark.

    Each session t is split at the open, where the strategy trades:
    1 + b_t = (1 + g_ov * gap_ew) * (1 + g_in * r_ew + (1 - g_in) * rf_t), with g_ov the
    strategy's invested weight at the close of t-1 (carried through the gap), g_in its
    realized post-trade invested weight at the open of t, gap_ew and r_ew the equal-weight
    average gap and open-to-close return of all assets, and cash earning rf_t during the
    session only (the executors' convention). It matches the strategy's realized exposure
    path, overnight and intraday separately, and its cash accrual. It does not match which
    assets are held, their weights, or costs (it pays none). With one asset and zero costs
    it reproduces any strategy exactly (tests)."""
    o = world.observable
    OP, C = o.open.to_numpy(), o.close.to_numpy()
    rf = o.cash_rate.to_numpy()
    gap_ew = _ret(OP[t_idx], C[t_idx - 1]).mean(axis=1)
    r_ew = _ret(C[t_idx], OP[t_idx]).mean(axis=1)
    return (1.0 + g_ov * gap_ew) * (1.0 + g_in * r_ew + (1.0 - g_in) * rf[t_idx]) - 1.0


def implementable_benchmark(
    world: World, run: PathRun, targets: Mapping[int, Mapping[str, float] | None], ex: ExecutionSpec
) -> np.ndarray:
    """Equity path of the cost-adjusted implementable benchmark.

    An equal-weight book over all live assets that trades only at the opens where the
    strategy trades, to the strategy's realized post-trade invested weight, pays a linear
    ``cost_bps`` on its own traded notional, and otherwise drifts with prices like the
    strategy. It controls for exposure, rebalance dates, drift and linear costs; it does not
    model the engine's market impact or participation limits (its trades are always filled)."""
    o = world.observable
    OP, C = o.open.to_numpy(), o.close.to_numpy()
    rf = o.cash_rate.to_numpy()
    T, m = C.shape
    k = ex.cost_bps / 1e4
    trade_at = {t + 1 for t, w in targets.items() if w is not None}
    h = np.zeros(m)
    c = float(ex.capital)
    eq = np.zeros(T)
    eq[0] = c
    for t in range(1, T):
        if t in trade_at:
            _, w_in = _exposures(world, run, np.array([t]))
            g = float(np.nansum(w_in))
            live = OP[t] > 0
            n_live = int(live.sum())
            w = np.where(live, g / n_live, 0.0) if n_live else np.zeros(m)
            val = h * np.where(live, OP[t], 0.0)
            e_open = c + val.sum()
            e = e_open
            if k and e_open > 0:
                for _ in range(100):
                    new = e_open - k * np.abs(w * e - val).sum()
                    if abs(new - e) <= 1e-14 * e_open:
                        e = new
                        break
                    e = new
            dv = np.where(live, w * e - val, 0.0)
            h = np.where(live, (w * e) / np.where(live, OP[t], 1.0), h)
            c = c - dv.sum() - k * np.abs(dv).sum()
        c *= 1.0 + rf[t]
        eq[t] = c + float((h * C[t]).sum())
    return eq


def _session_es(R: np.ndarray, q: float) -> float:
    """Mean of the worst q share of session returns on one path (a negative number = loss).
    Added 2026-12-24: the per-path daily expected shortfall used by the M3.2 sizing study, as
    opposed to ``summarize``'s cross-path tail of annual log growth."""
    if len(R) == 0:
        return float("nan")
    k = max(1, math.floor(q * len(R)))
    return float(np.sort(R)[:k].mean())


RUIN_TOL = 1e-9  # equity at or below this fraction of capital counts as zero (engine rounding leaves ~1e-12)


def evaluate_path(
    world: World, run: PathRun, targets: Mapping[int, Mapping[str, float] | None], ex: ExecutionSpec
) -> dict[str, float]:
    """Per-path metrics from the first possible trade (session warmup + 1) to the end.

    Attribution splits the arithmetic sum of daily returns into expected parts (cash,
    factor premium, static alpha, predictive component, expected overnight move), costs
    and the unexpected remainder ("noise"), all annualised. It uses the truth and is for
    evaluation only. Shares of a sum of simple returns, not of log growth: the parts
    add up to the arithmetic total, and the cross terms of overnight and intraday moves
    fall into "noise".

    Total loss: if equity reaches zero the path is ruined. Its log growth is -inf, its
    terminal wealth multiple 0 and its ruin session is recorded; return-based statistics
    use the sessions up to and including the ruin, and benchmark and attribution metrics
    are NaN (undefined once nothing is left). Ruined paths are kept and counted, never
    dropped or floored (``summarize`` reports the ruin probability separately).
    """
    o, tr = world.observable, world.truth
    C = o.close.to_numpy()
    rf = o.cash_rate.to_numpy()
    s = ex.warmup
    E = run.equity
    years = (len(E) - 1 - s) / YEAR
    seg = E[s:]
    if seg[0] <= RUIN_TOL * ex.capital:
        raise ValueError("equity is zero before the first possible trade")
    dead = np.nonzero(seg <= RUIN_TOL * ex.capital)[0]
    ruined = len(dead) > 0
    nan = float("nan")
    n_reb = float(sum(1 for w in targets.values() if w is not None))
    if ruined:
        r0 = int(dead[0])
        seg_r = np.append(seg[:r0], 0.0)
        R = seg_r[1:] / seg_r[:-1] - 1.0
        rf_e = rf[s + 1 : s + 1 + len(R)]
        sd = float(R.std(ddof=1)) if len(R) > 1 else nan
        out = dict.fromkeys(_PATH_KEYS, nan)
        out.update(
            {
                "ruined": 1.0,
                "ruin_session": float(s + r0),
                "terminal_wealth_multiple": 0.0,
                "ann_log_growth": -math.inf,
                "excess_log_growth": -math.inf,
                "ann_vol": sd * math.sqrt(YEAR),
                "sharpe": float((R - rf_e).mean() / sd * math.sqrt(YEAR)) if sd > 0 else nan,
                "max_drawdown": -1.0,
                "worst_session": float(R.min()),
                "es05_session": _session_es(R, 0.05),
                "n_rebalances": n_reb,
            }
        )
        out.update(dict.fromkeys(_SEL_KEYS, nan))
        return out

    R = seg[1:] / seg[:-1] - 1.0
    rf_e = rf[s + 1 :]
    log_g = math.log(seg[-1] / seg[0]) / years
    cash_g = float(np.log1p(rf_e).sum()) / years
    sd = float(R.std(ddof=1))
    mean_eq = float(seg.mean())
    wc = run.shares * C / E[:, None]  # weights at each close
    gross_close = wc.sum(axis=1)
    dd = seg / np.maximum.accumulate(seg) - 1.0
    w_in = wc[s + 1 :]
    sq = (w_in**2).sum(axis=1)
    eff_n = np.where(sq > 0, gross_close[s + 1 :] ** 2 / np.where(sq > 0, sq, 1.0), np.nan)
    beta_v = tr.beta.to_numpy()

    # attribution
    t_idx = np.arange(s + 1, len(E))
    wg, wi = _exposures(world, run, t_idx)
    comp = {k: v.to_numpy()[t_idx] for k, v in tr.components.items()}
    parts = {
        "attr_cash": float(rf[t_idx].sum()),
        "attr_premium": float((wi * comp["premium"]).sum()),
        "attr_alpha": float((wi * comp["alpha"]).sum()),
        "attr_predictive": float((wi * comp["predictive"]).sum()),
        "attr_gap_expected": float((wg * comp["gap"]).sum()),
        "attr_cost": float(-(run.cost[t_idx] / E[t_idx - 1]).sum()),
    }
    parts["attr_noise"] = float(R.sum()) - sum(parts.values())
    parts = {k: v / years for k, v in parts.items()}

    # benchmarks (corrected 2026-12-24: the earlier version applied the previous close's
    # exposure to the whole close-to-close return, missing the intraday exposure taken at
    # the fill and overstating excess returns at entries)
    g_ov, g_in = wg.sum(axis=1), wi.sum(axis=1)
    em = exposure_matched_returns(world, g_ov, g_in, t_idx)
    em_g = float(np.log1p(em).sum()) / years
    ib = implementable_benchmark(world, run, targets, ex)[s:]
    ib_g = math.log(ib[-1] / ib[0]) / years if ib[-1] > 0 else -math.inf

    turnover = float(run.traded[s + 1 :].sum()) / mean_eq / years
    out = {
        "ruined": 0.0,
        "ruin_session": nan,
        "terminal_wealth_multiple": float(seg[-1] / seg[0]),
        "ann_log_growth": log_g,
        "excess_log_growth": log_g - cash_g,
        "ann_vol": sd * math.sqrt(YEAR),
        "sharpe": float((R - rf_e).mean() / sd * math.sqrt(YEAR)) if sd > 0 else nan,
        "max_drawdown": float(dd.min()),
        "worst_session": float(R.min()),
        "es05_session": _session_es(R, 0.05),
        "mean_eff_positions": float(np.nanmean(eff_n)) if np.isfinite(eff_n).any() else 0.0,
        "mean_factor_exposure": float((w_in @ beta_v).mean()),
        "max_weight": float(w_in.max()) if w_in.size else 0.0,
        "turnover_ann": turnover,
        "round_trips_ann": turnover / 2.0,
        "cost_drag_ann": float(run.cost[s + 1 :].sum()) / mean_eq / years,
        "mean_gross": float(gross_close[s + 1 :].mean()),
        "mean_gross_overnight": float(g_ov.mean()),
        "mean_gross_intraday": float(g_in.mean()),
        "mean_cash_weight": float(1.0 - gross_close[s + 1 :].mean()),
        "n_rebalances": n_reb,
        "exposure_matched_log_growth": em_g,
        "excess_vs_exposure_matched": log_g - em_g,
        "implementable_benchmark_log_growth": ib_g,
        "excess_vs_implementable": log_g - ib_g,
        **parts,
    }
    out.update(_selection_stats(world, targets, ex))
    return out


def _selection_stats(world: World, targets, ex: ExecutionSpec) -> dict[str, float]:
    """False discoveries of an asset-selection rule against the truth.

    An asset is "truly attractive" at a decision if its true expected excess return over
    the decision's holding interval (fill open to exit open; ``expected_hold`` with the
    parameters actually in force) is positive. That interval excludes the gap before the
    fill and includes the gaps the position carries, so the statistics apply to signal
    rules and event rules alike. Rates are pooled over all decisions on the path.

    ``sel_true_edge_selected`` is the mean expected excess return per session of the
    interval, annualised; ``sel_true_edge_session_selected`` uses only the open-to-close
    move of the fill session, for comparison with one-session readings."""
    o = world.observable
    names = world.spec.names
    col = {a: j for j, a in enumerate(names)}
    ts = [t for t, w in targets.items() if w is not None]
    nan = float("nan")
    if not ts:
        return dict.fromkeys(_SEL_KEYS, nan)
    rf = o.cash_rate.to_numpy()
    sel = np.zeros((len(ts), len(names)), bool)
    ex_hold = np.zeros((len(ts), len(names)))
    ex_sess = np.zeros((len(ts), len(names)))
    for r_, t in enumerate(ts):
        for a, x in targets[t].items():
            sel[r_, col[a]] = x > 0
        hold, cash, s1, n = expected_hold(world, t, ex.rebalance_every, regimes="actual")
        ex_hold[r_] = (hold - cash) / n
        ex_sess[r_] = s1 - rf[t + 1]
    pos = ex_hold > 1e-12  # ignore floating-point residue (a zero edge stays zero)
    tp, fp = int((sel & pos).sum()), int((sel & ~pos).sum())
    fn, tn = int((~sel & pos).sum()), int((~sel & ~pos).sum())
    bias = nan
    tr = world.truth
    if o.forecast is not None and tr.latent is not None and sel.any():
        ts_a = np.asarray(ts)
        err = o.forecast.to_numpy()[ts_a] - tr.latent.to_numpy()[ts_a]
        bias = float(err[sel].mean())
    return {
        "sel_precision": tp / (tp + fp) if tp + fp else nan,
        "sel_fp_rate": fp / (fp + tn) if fp + tn else nan,
        "sel_fn_rate": fn / (fn + tp) if fn + tp else nan,
        "sel_winners_curse": bias,
        "sel_true_edge_selected": float(ex_hold[sel].mean()) * YEAR if sel.any() else nan,
        "sel_true_edge_session_selected": float(ex_sess[sel].mean()) * YEAR if sel.any() else nan,
        "sel_true_edge_all": float(ex_hold.mean()) * YEAR,
    }


_SEL_KEYS = (
    "sel_precision",
    "sel_fp_rate",
    "sel_fn_rate",
    "sel_winners_curse",
    "sel_true_edge_selected",
    "sel_true_edge_session_selected",
    "sel_true_edge_all",
)
_PATH_KEYS = (
    "mean_eff_positions",
    "mean_factor_exposure",
    "max_weight",
    "turnover_ann",
    "round_trips_ann",
    "cost_drag_ann",
    "mean_gross",
    "mean_gross_overnight",
    "mean_gross_intraday",
    "mean_cash_weight",
    "exposure_matched_log_growth",
    "excess_vs_exposure_matched",
    "implementable_benchmark_log_growth",
    "excess_vs_implementable",
    "attr_cash",
    "attr_premium",
    "attr_alpha",
    "attr_predictive",
    "attr_gap_expected",
    "attr_cost",
    "attr_noise",
)


# ----------------------------------------------------------------------------- aggregation
def _tail_mean(x: np.ndarray, q: float) -> tuple[float, int]:
    n = max(1, math.floor(q * len(x)))
    return float(np.sort(x)[:n].mean()), n


def _tail_se(x: np.ndarray, q: float) -> float:
    """Asymptotic standard error of the lower-tail mean (expected shortfall) at level q:
    sqrt((Var(X | X <= VaR) + (1 - q) (ES - VaR)^2) / (n q)). NaN with fewer than two tail
    observations, where no error estimate is meaningful."""
    xs = np.sort(x)
    k = max(1, math.floor(q * len(xs)))
    if k < 2:
        return float("nan")
    tail = xs[:k]
    es, var = float(tail.mean()), float(xs[k - 1])
    return math.sqrt((float(tail.var(ddof=1)) + (1 - q) * (es - var) ** 2) / (len(xs) * q))


def summarize(per_path: pd.DataFrame) -> dict:
    """Cross-path statistics per policy and metric, with Monte Carlo standard errors.

    Non-finite values are never dropped silently: each metric reports ``n`` (finite
    values used) beside ``n_paths``. Log growth gets its own treatment because a ruined
    path has log growth -inf: ``ruin`` gives the ruin probability with its standard error;
    the mean over all paths is -inf whenever any path is ruined (that is what the expected
    log growth of a strategy with a positive ruin probability is), the median and the tail
    means include ruined paths, and ``mean_survivors`` is labeled as conditional on
    survival. ``terminal_wealth_multiple`` (0 for a ruined path) has a finite mean."""
    out: dict = {}
    for pol, g in per_path.groupby("policy", sort=True):
        n = len(g)
        st: dict = {"n_paths": n}
        for col in per_path.columns:
            if col in ("policy", "path"):
                continue
            x = g[col].to_numpy(float)
            x = x[np.isfinite(x)]
            if len(x) == 0:
                st[col] = {"n": 0}
                continue
            sd = float(x.std(ddof=1)) if len(x) > 1 else float("nan")
            st[col] = {
                "n": len(x),
                "mean": float(x.mean()),
                "se": sd / math.sqrt(len(x)) if len(x) > 1 else float("nan"),
                "sd": sd,
                "median": float(np.median(x)),
                "p05": float(np.quantile(x, 0.05)),
                "p95": float(np.quantile(x, 0.95)),
            }
        lg_all = g["ann_log_growth"].to_numpy(float)
        ruined = g["ruined"].to_numpy(float) > 0 if "ruined" in g else np.zeros(n, bool)
        pr = float(ruined.mean())
        surv = st.get("ann_log_growth", {"n": 0})
        st["ruin"] = {
            "n_ruined": int(ruined.sum()),
            "p_ruin": pr,
            "p_ruin_se": math.sqrt(pr * (1 - pr) / n),
        }
        st["ann_log_growth"] = {
            **surv,
            "mean": -math.inf if ruined.any() else surv.get("mean", float("nan")),
            "median": float(np.median(lg_all)),
            "mean_survivors": surv.get("mean", float("nan")),
            "se_survivors": surv.get("se", float("nan")),
            "n_survivors": int((~ruined).sum()),
        }
        es5, n5 = _tail_mean(lg_all, 0.05)
        es1, n1 = _tail_mean(lg_all, 0.01)
        dd = g["max_drawdown"].to_numpy(float)
        p20, p40 = float((dd <= -0.20).mean()), float((dd <= -0.40).mean())
        st["tails"] = {
            "es05_ann_log_growth": es5,
            "es05_se": _tail_se(lg_all, 0.05) if np.isfinite(es5) else float("nan"),
            "es05_n_tail": n5,
            "es01_ann_log_growth": es1,
            "es01_se": _tail_se(lg_all, 0.01) if np.isfinite(es1) else float("nan"),
            "es01_n_tail": n1,
            "p_drawdown_20": p20,
            "p_drawdown_20_se": math.sqrt(p20 * (1 - p20) / n),
            "p_drawdown_40": p40,
            "p_drawdown_40_se": math.sqrt(p40 * (1 - p40) / n),
        }
        out[pol] = st
    return out


def paired(per_path: pd.DataFrame, reference: str, metric: str = "ann_log_growth") -> dict:
    """Paired differences (policy - reference) across common paths, with MC standard errors.

    Only paths where both values are finite enter the mean; for log growth those are the
    paths both survive. The ruin counts beside it say how many paths were left out and
    on which side, so a policy that wins on survivors but is ruined more often shows it."""
    wide = per_path.pivot(index="path", columns="policy", values=metric)
    if reference not in wide:
        return {}
    ruin = (
        per_path.pivot(index="path", columns="policy", values="ruined").fillna(0.0) > 0
        if "ruined" in per_path
        else None
    )
    out = {}
    for pol in wide.columns:
        if pol == reference:
            continue
        both = np.isfinite(wide[pol]) & np.isfinite(wide[reference])
        d = (wide[pol] - wide[reference])[both].to_numpy()
        row: dict = {}
        if ruin is not None:
            rp, rr = ruin[pol], ruin[reference]
            row.update(
                {
                    "n_ruin_policy_only": int((rp & ~rr).sum()),
                    "n_ruin_reference_only": int((rr & ~rp).sum()),
                    "n_ruin_both": int((rp & rr).sum()),
                }
            )
        if len(d) < 2:
            if row:
                out[pol] = {"n": len(d), **row}
            continue
        se = float(d.std(ddof=1) / math.sqrt(len(d)))
        out[pol] = {
            "n": len(d),
            "mean_diff": float(d.mean()),
            "se": se,
            "ci95": [float(d.mean() - 1.96 * se), float(d.mean() + 1.96 * se)],
            "frac_better": float((d > 0).mean()),
            **row,
        }
    return out


def environment() -> dict:
    try:
        commit = subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False, timeout=5
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        commit = ""
    return {
        "harness": HARNESS_VERSION,
        "python": sys.version.split()[0],
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "platform": platform.platform(),
        "git_commit": commit or None,
        "utc": pd.Timestamp.now(tz="UTC").isoformat(),
    }


@dataclass
class ExperimentResult:
    config: ExperimentConfig
    policies: list[dict]
    per_path: pd.DataFrame
    summary: dict
    paired: dict
    timing: dict
    env: dict

    def to_dict(self) -> dict:
        return {
            "experiment_id": self.config.experiment_id,
            "name": self.config.name,
            "config": self.config.to_dict(),
            "policies": self.policies,
            "summary": self.summary,
            "paired": self.paired,
            "timing": self.timing,
            "environment": self.env,
        }

    def save(self, out_dir: str | Path) -> Path:
        d = Path(out_dir) / f"{self.config.name}-{self.config.experiment_id}"
        d.mkdir(parents=True, exist_ok=True)
        (d / "result.json").write_text(json.dumps(self.to_dict(), indent=2, sort_keys=True, default=str))
        self.per_path.to_csv(d / "per_path.csv", index=False)
        return d


def run_experiment(
    cfg: ExperimentConfig,
    policies: Sequence[Policy],
    *,
    references: Iterable[str] = ("cash", "equal_weight"),
    paths: Iterable[int] | None = None,
) -> ExperimentResult:
    names = [p.name for p in policies]
    if len(set(names)) != len(names):
        raise ValueError(f"policy names must be unique: {names}")
    ex = cfg.execution
    rows: list[dict] = []
    tm = {"generate": 0.0, "decide": 0.0, "execute": 0.0, "evaluate": 0.0}
    path_list = list(range(cfg.n_paths) if paths is None else paths)
    for i in path_list:
        t0 = time.perf_counter()
        world = generate(cfg.market, cfg.seed, i)
        tm["generate"] += time.perf_counter() - t0
        for p in policies:
            t0 = time.perf_counter()
            tg = decide_path(world, p, ex)
            t1 = time.perf_counter()
            run = execute(world, tg, ex)
            t2 = time.perf_counter()
            met = evaluate_path(world, run, tg, ex)
            t3 = time.perf_counter()
            tm["decide"] += t1 - t0
            tm["execute"] += t2 - t1
            tm["evaluate"] += t3 - t2
            rows.append({"policy": p.name, "path": i, **met})
    per_path = pd.DataFrame(rows)
    tm["paths"] = len(path_list)
    tm["total"] = sum(v for k, v in tm.items() if k != "paths")
    return ExperimentResult(
        config=cfg,
        policies=[
            {
                "name": p.name,
                "class": type(p).__name__,
                "access": p.access,
                "params": p.params(),
                "id": policy_id(p),
            }
            for p in policies
        ],
        per_path=per_path,
        summary=summarize(per_path),
        paired={r: paired(per_path, r) for r in references},
        timing=tm,
        env=environment(),
    )


@dataclass
class Replay:
    world: World
    targets: dict[int, dict[str, float] | None]
    run: PathRun
    metrics: dict[str, float]


def replay(cfg: ExperimentConfig, policy: Policy, path: int, *, mode: str | None = None) -> Replay:
    """Regenerate one path and rerun one policy on it (optionally in another mode)."""
    ex = cfg.execution if mode is None else ExecutionSpec(**{**asdict(cfg.execution), "mode": mode})
    world = generate(cfg.market, cfg.seed, path)
    tg = decide_path(world, policy, ex)
    run = execute(world, tg, ex)
    return Replay(world=world, targets=tg, run=run, metrics=evaluate_path(world, run, tg, ex))
