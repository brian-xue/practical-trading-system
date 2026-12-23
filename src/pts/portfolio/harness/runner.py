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
from pts.portfolio.types import PortfolioTargets

HARNESS_VERSION = "m3.0/2026-12-23"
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


def _oracle(world: World, t: int, ex: ExecutionSpec, access: str) -> OracleInfo | None:
    if access == "observable":
        return None
    tr, o = world.truth, world.observable
    if access == "parameter_oracle":
        return OracleInfo(mu_next=tr.mu.iloc[t + 1].copy(), cash_next=float(o.cash_rate.iloc[t + 1]))
    if access == "perfect_foresight":
        T = len(o.close)
        start = t + 1
        end = t + 1 + ex.rebalance_every
        exit_px = o.open.iloc[end] if end < T else o.close.iloc[T - 1]
        rf = o.cash_rate.to_numpy()[start : min(end, T)]
        return OracleInfo(
            realized_hold=(exit_px / o.open.iloc[start] - 1.0).copy(),
            cash_hold=float(np.prod(1.0 + rf) - 1.0),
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
            val = h * OP[t]
            e_open = c + val.sum()
            e = e_open
            if k:
                for _ in range(100):  # equity after costs: e = e_open - k * sum|w e - val|
                    new = e_open - k * np.abs(w * e - val).sum()
                    if abs(new - e) <= 1e-14 * e_open:
                        e = new
                        break
                    e = new
            dv = w * e - val
            cst = k * np.abs(dv).sum()
            h = (w * e) / OP[t]
            c = c - dv.sum() - cst
            if c < 0 and c > -1e-9 * e_open:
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
    res = run_portfolio(
        o.open,
        o.close,
        sched,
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
    """
    o, tr = world.observable, world.truth
    OP, C = o.open.to_numpy(), o.close.to_numpy()
    rf = o.cash_rate.to_numpy()
    s = ex.warmup
    E = run.equity
    years = (len(E) - 1 - s) / YEAR
    seg = E[s:]
    if np.any(seg <= 0):
        raise ValueError("equity reached zero; total-loss paths need explicit handling")
    R = seg[1:] / seg[:-1] - 1.0
    rf_e = rf[s + 1 :]
    log_g = math.log(seg[-1] / seg[0]) / years
    cash_g = float(np.log1p(rf_e).sum()) / years
    sd = float(R.std(ddof=1))
    mean_eq = float(seg.mean())
    wc = run.shares * C / E[:, None]  # weights at each close
    gross_close = wc.sum(axis=1)
    dd = seg / np.maximum.accumulate(seg) - 1.0

    # attribution
    t_idx = np.arange(s + 1, len(E))
    wg = wc[t_idx - 1]  # held through the overnight move into session t
    pre_int_cash = run.cash[t_idx] / (1.0 + rf[t_idx])
    e_open_post = pre_int_cash + (run.shares[t_idx] * OP[t_idx]).sum(axis=1)
    wi = run.shares[t_idx] * OP[t_idx] / e_open_post[:, None]  # held through open-to-close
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

    # exposure-matched benchmark: same invested weight, spread equally, no costs
    ew = (C[t_idx] / C[t_idx - 1] - 1.0).mean(axis=1)
    g_prev = gross_close[t_idx - 1]
    em = (1.0 - g_prev) * rf[t_idx] + g_prev * ew
    em_g = float(np.log1p(em).sum()) / years

    out = {
        "ann_log_growth": log_g,
        "excess_log_growth": log_g - cash_g,
        "ann_vol": sd * math.sqrt(YEAR),
        "sharpe": float((R - rf_e).mean() / sd * math.sqrt(YEAR)) if sd > 0 else float("nan"),
        "max_drawdown": float(dd.min()),
        "worst_session": float(R.min()),
        "turnover_ann": float(run.traded[s + 1 :].sum()) / mean_eq / years,
        "cost_drag_ann": float(run.cost[s + 1 :].sum()) / mean_eq / years,
        "mean_gross": float(gross_close[s + 1 :].mean()),
        "mean_cash_weight": float(1.0 - gross_close[s + 1 :].mean()),
        "n_rebalances": float(sum(1 for w in targets.values() if w is not None)),
        "exposure_matched_log_growth": em_g,
        "excess_vs_exposure_matched": log_g - em_g,
        **parts,
    }
    out.update(_selection_stats(world, targets))
    return out


def _selection_stats(world: World, targets) -> dict[str, float]:
    """False discoveries of an asset-selection rule against the truth.

    An asset is "truly attractive" at a decision if its true expected excess return for
    the next session is positive. Rates are pooled over all decisions on the path.

    Only the session's continuous return is used, not overnight gaps, so these statistics
    describe signal-selection rules; they are not meaningful for event rules, whose edge
    sits in a gap (use ``attr_gap_expected`` for those)."""
    tr, o = world.truth, world.observable
    names = world.spec.names
    col = {a: j for j, a in enumerate(names)}
    ts = [t for t, w in targets.items() if w is not None]
    nan = float("nan")
    if not ts:
        return dict.fromkeys(_SEL_KEYS, nan)
    ts_a = np.asarray(ts)
    sel = np.zeros((len(ts), len(names)), bool)
    for r_, t in enumerate(ts):
        for a, x in targets[t].items():
            sel[r_, col[a]] = x > 0
    ex_mu = tr.mu.to_numpy()[ts_a + 1] - o.cash_rate.to_numpy()[ts_a + 1][:, None]
    pos = ex_mu > 1e-12  # ignore floating-point residue of mu - rf (a zero edge stays zero)
    tp, fp = int((sel & pos).sum()), int((sel & ~pos).sum())
    fn, tn = int((~sel & pos).sum()), int((~sel & ~pos).sum())
    bias = nan
    if o.forecast is not None and tr.latent is not None and sel.any():
        err = o.forecast.to_numpy()[ts_a] - tr.latent.to_numpy()[ts_a]
        bias = float(err[sel].mean())
    return {
        "sel_precision": tp / (tp + fp) if tp + fp else nan,
        "sel_fp_rate": fp / (fp + tn) if fp + tn else nan,
        "sel_fn_rate": fn / (fn + tp) if fn + tp else nan,
        "sel_winners_curse": bias,
        "sel_true_edge_selected": float(ex_mu[sel].mean()) * YEAR if sel.any() else nan,
        "sel_true_edge_all": float(ex_mu.mean()) * YEAR,
    }


_SEL_KEYS = (
    "sel_precision",
    "sel_fp_rate",
    "sel_fn_rate",
    "sel_winners_curse",
    "sel_true_edge_selected",
    "sel_true_edge_all",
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
    """Cross-path statistics per policy and metric, with Monte Carlo standard errors."""
    out: dict = {}
    for pol, g in per_path.groupby("policy", sort=True):
        st: dict = {"n_paths": len(g)}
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
        lg = g["ann_log_growth"].to_numpy(float)
        es5, n5 = _tail_mean(lg, 0.05)
        es1, n1 = _tail_mean(lg, 0.01)
        dd = g["max_drawdown"].to_numpy(float)
        n = len(dd)
        p20, p40 = float((dd <= -0.20).mean()), float((dd <= -0.40).mean())
        st["tails"] = {
            "es05_ann_log_growth": es5,
            "es05_se": _tail_se(lg, 0.05),
            "es05_n_tail": n5,
            "es01_ann_log_growth": es1,
            "es01_se": _tail_se(lg, 0.01),
            "es01_n_tail": n1,
            "p_drawdown_20": p20,
            "p_drawdown_20_se": math.sqrt(p20 * (1 - p20) / n),
            "p_drawdown_40": p40,
            "p_drawdown_40_se": math.sqrt(p40 * (1 - p40) / n),
        }
        out[pol] = st
    return out


def paired(per_path: pd.DataFrame, reference: str, metric: str = "ann_log_growth") -> dict:
    """Paired differences (policy - reference) across common paths, with MC standard errors."""
    wide = per_path.pivot(index="path", columns="policy", values=metric)
    if reference not in wide:
        return {}
    out = {}
    for pol in wide.columns:
        if pol == reference:
            continue
        d = (wide[pol] - wide[reference]).dropna().to_numpy()
        if len(d) < 2:
            continue
        se = float(d.std(ddof=1) / math.sqrt(len(d)))
        out[pol] = {
            "n": len(d),
            "mean_diff": float(d.mean()),
            "se": se,
            "ci95": [float(d.mean() - 1.96 * se), float(d.mean() + 1.96 * se)],
            "frac_better": float((d > 0).mean()),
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
