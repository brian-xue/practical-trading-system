"""Phase 4 Experiment 4: environments, scenarios, paired statistics and calibration helpers.

Everything here is synthetic. The environments are illustrative assumptions chosen to separate
mechanisms (premium sign, volatility, predictability, crashes, cash yield, income risk); none is
an estimate from market data.

Design rules (see docs/phase4/exp4/PROTOCOL.md):

* Paired paths. Every policy in a cell runs on the same market paths and the same external cash
  flows, so differences come only from deployment decisions.
* Chunked generation. Markets are drawn in chunks of ``CHUNK`` paths with seeds derived from the
  cell seed, so results do not depend on memory limits and any chunk can be reproduced.
* Exposure-matched benchmark (EMG). For a policy X, the mean risky share of X right after each
  month's opening fills (session 21m + 1) is measured on independent calibration paths, and the
  benchmark rebalances to that share at the same open of every month on the evaluation paths
  (a fixed monthly-rebalanced glide). X - EMG is the timing component; EMG - Immediate is the
  exposure (time in the market) component. v1 matched the share at the close before the month's
  orders, which lagged the policy by one month (2026-12-28 correction round).
* Calibration uncertainty. The calibration paths are split into ``K_CAL`` batches; each batch
  gives its own glide, and the spread of their paired differences gives the calibration
  standard error, added in quadrature to the path standard error.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field

import numpy as np
from scipy.stats import norm

from . import cashflow as CF
from . import env3 as E3
from . import env4 as E4
from . import policies4 as PL

YEAR, MONTH = CF.YEAR, CF.MONTH
WARM = 252
CHUNK = 1000
K_CAL = 4
RF = 0.02

# ----------------------------------------------------------------------------- environments

ST = E3.State
OV = E3.Overlay


def _days(years: float) -> int:
    return WARM + round(years * YEAR)


def single_env(key: str, years: float) -> tuple[E3.Env3Spec, float]:
    """(env3 spec, inflation) for a single-asset environment over ``years`` after warm-up.
    Crash timing is placed relative to the evaluation window (``years`` after warm-up)."""
    T = _days(years)

    def frac(a, b):  # evaluation-window fractions -> full-path fractions
        return ((WARM + a * (T - WARM)) / T, (WARM + b * (T - WARM)) / T)

    z = 0.5 * 0.18**2 - RF  # zero log drift of the price with f_vol 0.18
    infl = 0.025
    S = E3.Env3Spec
    if key == "A1_iid_pos":
        sp = S(key, n_days=T, states=(ST(mu=0.05),))
    elif key == "A2_iid_zero":
        sp = S(key, n_days=T, states=(ST(mu=0.0),))
    elif key == "A3_iid_neg":
        sp = S(key, n_days=T, states=(ST(mu=-0.03),))
    elif key == "A4_low_vol":
        sp = S(key, n_days=T, f_vol=0.10, states=(ST(mu=0.03),))
    elif key == "A5_high_vol":
        sp = S(key, n_days=T, f_vol=0.30, states=(ST(mu=0.08),))
    elif key == "A6_fat_garch":
        sp = S(key, n_days=T, tails_dof=4.0, garch=(0.08, 0.88, 0.06), states=(ST(mu=0.05),))
    elif key == "A7_hidden_regimes":
        # bull: +9% excess, 0.8 x vol; bear: -15% excess, 1.6 x vol; mean bull 2 yr, bear 9 months
        sp = S(
            key,
            n_days=T,
            states=(ST(mu=0.09, vol=0.8), ST(mu=-0.15, vol=1.6)),
            trans=((1 - 1 / 500, 1 / 500), (1 / 190, 1 - 1 / 190)),
        )
    elif key == "T1_up_trend":
        sp = S(key, n_days=T, states=(ST(mu=0.05, trend=(0.995, 0.0025)),))
    elif key == "T2_down_trend":
        sp = S(key, n_days=T, states=(ST(mu=-0.10, trend=(0.995, 0.0025)),))
    elif key == "MR1_slow":  # half-life 160 sessions, stationary deviation SD 10%
        sp = S(key, n_days=T, f_vol=0.12, states=(ST(mu=0.05, x_hl=160, x_vol=E3.innovation_vol(160, 0.10)),))
    elif key == "MR2_fast":  # half-life 20 sessions, stationary deviation SD 5%
        sp = S(key, n_days=T, f_vol=0.15, states=(ST(mu=0.05, x_hl=20, x_vol=E3.innovation_vol(20, 0.05)),))
    elif key == "C1_early_crash_fast":
        o = OV("v", depth=0.35, fall=40, recover=160, start=frac(0.02, 0.12))
        sp = S(key, n_days=T, states=(ST(mu=0.05),), overlays=(o,))
    elif key == "C2_early_crash_slow":
        o = OV("v", depth=0.40, fall=120, recover=4 * YEAR, start=frac(0.02, 0.12))
        sp = S(key, n_days=T, states=(ST(mu=0.05),), overlays=(o,))
    elif key == "C3_late_crash":
        o = OV("v", depth=0.35, fall=40, recover=None, start=frac(0.85, 0.95))
        sp = S(key, n_days=T, states=(ST(mu=0.05),), overlays=(o,))
    elif key == "C4_sideways":  # zero log drift, range-bound around a flat value
        sp = S(
            key,
            n_days=T,
            f_vol=0.06,
            states=(ST(mu=0.5 * 0.06**2 - RF, x_hl=60, x_vol=E3.innovation_vol(60, 0.10)),),
        )
    elif key == "C5_impairment":  # permanent jumps: 0.10 per year, mean -30%
        sp = S(key, n_days=T, states=(ST(mu=0.05),), breaks=(0.10, -0.30, 0.10))
    elif key == "C6_zero_log_drift":
        sp = S(key, n_days=T, states=(ST(mu=z),))
    elif key == "I1_inflation":  # 5% inflation, 2% cash: negative real cash return
        sp, infl = S(key, n_days=T, states=(ST(mu=0.05),)), 0.05
    elif key == "I2_high_cash_yield":  # 5% cash, 3% premium
        sp = S(key, n_days=T, rf=0.05, states=(ST(mu=0.03),))
    else:
        raise KeyError(key)
    return sp, infl


SINGLE_ENVS = (
    "A1_iid_pos",
    "A2_iid_zero",
    "A3_iid_neg",
    "A4_low_vol",
    "A5_high_vol",
    "A6_fat_garch",
    "A7_hidden_regimes",
    "T1_up_trend",
    "T2_down_trend",
    "MR1_slow",
    "MR2_fast",
    "C1_early_crash_fast",
    "C2_early_crash_slow",
    "C3_late_crash",
    "C4_sideways",
    "C5_impairment",
    "C6_zero_log_drift",
    "I1_inflation",
    "I2_high_cash_yield",
)

A4 = E4.SPY_EFA_IEF_GLD
TARGET4 = np.array([0.40, 0.20, 0.30, 0.10])
TARGET2 = np.array([0.60, 0.40])


def multi_env(key: str, years: float) -> tuple[E4.MultiSpec, np.ndarray]:
    T = _days(years)
    M = E4.MultiSpec
    if key == "M1_four_asset":
        return M(key, A4, E4.CORR4, n_days=T), TARGET4
    if key == "M2_two_asset":
        a = (A4[0], A4[2])
        return M(key, a, ((1.0, -0.2), (-0.2, 1.0)), n_days=T), TARGET2
    if key == "M3_corr_regimes":  # inflation regime: stock-bond correlation turns positive
        reg = E4.Regime(corr=E4.CORR4_INFL, vol_mult=(1.2, 1.2, 1.5, 1.2), mu_add=(-0.04, -0.04, -0.03, 0.03))
        return M(
            key,
            A4,
            E4.CORR4,
            n_days=T,
            regimes=(reg,),
            trans=((1 - 1 / 750, 1 / 750), (1 / 500, 1 - 1 / 500)),
        ), TARGET4
    if key == "M4_dispersion":  # one asset trends away: high relative drift
        a = (
            E4.MAsset("EQ_US", 0.08, 0.16),
            E4.MAsset("EQ_INTL", 0.00, 0.18, 1.5),
            E4.MAsset("BOND", 0.01, 0.06),
            E4.MAsset("GOLD", 0.02, 0.15, 1.5),
        )
        return M(key, a, E4.CORR4, n_days=T), TARGET4
    if key == "M5_crash_jumps":  # common equity jumps, bonds rally a little
        return (
            M(
                key,
                A4,
                E4.CORR4,
                n_days=T,
                tails_dof=5.0,
                common_jump=(0.3, -0.12, 0.05),
                jump_beta=(1.0, 1.1, -0.15, 0.2),
            ),
            TARGET4,
        )
    raise KeyError(key)


MULTI_ENVS = ("M1_four_asset", "M2_two_asset", "M3_corr_regimes", "M4_dispersion", "M5_crash_jumps")


def chunk_seed(seed: int, k: int) -> int:
    return int(seed) * 1009 + 7919 * int(k) + 17


def market(
    env: str, years: float, seed: int, paths: int, signal: dict | None = None, px_scale: float = 1.0
) -> CF.MMarket:
    """One chunk of ``paths`` paths for ``env``. ``signal``: {'kind': 'regime', 'accuracy', 'lag',
    'rho'} or {'kind': 'value', 'noise'} attaches an observable synthetic signal. ``px_scale``
    multiplies every price (whole-share granularity for small accounts); returns are unchanged."""
    if env in MULTI_ENVS:
        sp, _ = multi_env(env, years)
        mk = E4.generate_multi(sp, seed=seed, paths=paths, warmup=WARM)
    else:
        sp, infl = single_env(env, years)
        mk3 = E3.generate(sp, seed=seed, paths=paths, with_truth=True)
        mk = E4.from_env3(mk3, inflation=infl, warmup=WARM)
    if signal:
        if signal["kind"] == "regime":
            mk.signal = E4.regime_signal(
                mk.truth["state"], 0, signal["accuracy"], seed, signal.get("lag", 0), signal.get("rho", 0.0)
            )
        elif signal["kind"] == "value":
            X = mk.truth["X"]
            mk.signal = -E4.valuation_signal(X, value_noise_scale(env, years), signal["noise"], seed)
        else:
            raise KeyError(signal["kind"])
    if px_scale != 1.0:
        mk.open = mk.open * px_scale
        mk.close = mk.close * px_scale
    return mk


def value_noise_scale(env: str, years: float) -> float:
    """Scale of the observation noise of the synthetic valuation signal: the stationary standard
    deviation of the hidden deviation X implied by the generating model, known before any path is
    drawn (v2, 2026-12-28 correction round). v1 used the standard deviation of X over the whole
    simulated horizon of the chunk, so the noise on a past signal depended on future deviations."""
    sp, _ = single_env(env, years)
    sds = {E3.stationary_sd(st.x_hl, st.x_vol) for st in sp.states}
    if len(sds) != 1 or not (0.0 < next(iter(sds)) < math.inf):
        raise ValueError(
            f"{env}: valuation signal needs one positive, finite stationary deviation SD, got {sds}"
        )
    return float(next(iter(sds)))


def target_of(env: str, years: float = 1.0) -> np.ndarray | None:
    return multi_env(env, years)[1] if env in MULTI_ENVS else None


# ----------------------------------------------------------------------------- flows

FlowFn = Callable[[CF.MMarket, int], CF.Flows]


def flows_lump(amount: float = 100_000.0) -> FlowFn:
    def f(mk, seed):
        return CF.Flows(contrib=E4.lump(mk.P, E4.n_flow(mk.T, WARM), amount))

    return f


def flows_monthly(amount: float, initial: float = 0.0) -> FlowFn:
    def f(mk, seed):
        return CF.Flows(contrib=E4.monthly(mk.P, E4.n_flow(mk.T, WARM), amount, initial=initial))

    return f


def flows_holdings(holdings: float, amount: float, weights=None) -> FlowFn:
    """Scenario C with an existing invested portfolio (no time-zero cash) plus contributions."""

    def f(mk, seed):
        c = E4.monthly(mk.P, E4.n_flow(mk.T, WARM), amount, initial=0.0)
        c[:, 0] = 0.0
        w = weights if weights is not None else (np.ones(mk.N) / mk.N if mk.N > 1 else None)
        return CF.Flows(contrib=c, holdings0=holdings, weights0=w)

    return f


def flows_income(spec: E4.IncomeSpec) -> FlowFn:
    def f(mk, seed):
        c, w, d = E4.uncertain_income(mk, spec, seed, WARM)
        fl = CF.Flows(contrib=c, withdraw=w)
        fl.diag = d  # type: ignore[attr-defined]
        return fl

    return f


# ----------------------------------------------------------------------------- per-path record

FIELDS = (
    "liquidation",
    "wealth",
    "contrib",
    "withdrawn",
    "unpaid",
    "cash_only",
    "real_liq",
    "twr",
    "mwr",
    "mwr_status",
    "nav_maxdd",
    "nav_uw_frac",
    "nav_uw_max",
    "exp_mean",
    "cash_mean",
    "interest",
    "commission",
    "spread",
    "turnover",
    "turnover_forced",
    "n_buys",
    "n_sells",
    "sold",
    "forced_sold",
    "realized",
    "te_cov",
    "drift_max",
)


@dataclass
class Rec:
    name: str
    years: float
    a: dict = field(default_factory=dict)  # field -> (P,) concatenated over chunks
    mexp_sum: np.ndarray | None = None  # sum over paths of monthly exposure (M+1,)
    mexp_post_sum: np.ndarray | None = None  # sum over paths of post-fill month-start exposure (M,)
    mW: list = field(default_factory=list)  # optional (P, M+1) monthly wealth, kept for figures
    diag: dict = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.a["liquidation"])

    def add(self, r: CF.CFResult, keep_monthly: bool = False):
        for f in FIELDS:
            v = np.asarray(getattr(r, f), float)
            self.a[f] = v if f not in self.a else np.concatenate([self.a[f], v])
        s = r.monthly_exp.sum(0)
        self.mexp_sum = s if self.mexp_sum is None else self.mexp_sum + s
        if r.monthly_exp_post is not None:
            sp = r.monthly_exp_post.sum(0)
            self.mexp_post_sum = sp if self.mexp_post_sum is None else self.mexp_post_sum + sp
        if keep_monthly:
            self.mW.append(r.monthly_W)
        for k, v in (r.diag or {}).items():
            v = np.asarray(v)
            if v.ndim == 1 and len(v) == len(r.liquidation):
                self.diag[k] = v if k not in self.diag else np.concatenate([self.diag[k], v])

    def mexp(self) -> np.ndarray:
        return self.mexp_sum / self.n

    def mexp_post(self) -> np.ndarray:
        return self.mexp_post_sum / self.n


def run_cell(
    env: str,
    years: float,
    flow_fn: FlowFn,
    policies: dict[str, Callable[[], PL.Policy]],
    seed: int,
    paths: int,
    ex: CF.CFExec | None = None,
    signal: dict | None = None,
    keep_monthly: tuple[str, ...] = (),
    chunk: int = CHUNK,
    px_scale: float = 1.0,
) -> dict[str, Rec]:
    """Run every policy on the same ``paths`` paths (chunked) and the same flows."""
    ex = ex or CF.CFExec()
    tg = target_of(env, years)
    out = {k: Rec(k, years) for k in policies}
    k = 0
    done = 0
    while done < paths:
        m = min(chunk, paths - done)
        s = chunk_seed(seed, k)
        mk = market(env, years, s, m, signal, px_scale)
        fl = flow_fn(mk, s)
        for name, fac in policies.items():
            r = CF.run(fac(), mk, fl, ex, target=tg)
            out[name].add(r, keep_monthly=name in keep_monthly)
            fd = getattr(fl, "diag", None)
            if fd:
                for kk, v in fd.items():
                    key = "flow_" + kk
                    out[name].diag[key] = (
                        v if key not in out[name].diag else np.concatenate([out[name].diag[key], v])
                    )
        done += m
        k += 1
        del mk
    return out


def calibrate(
    env: str,
    years: float,
    flow_fn: FlowFn,
    fac: Callable[[], PL.Policy],
    seed: int,
    paths: int,
    ex: CF.CFExec | None = None,
    signal: dict | None = None,
    k_cal: int = K_CAL,
    basis: str = "post_fill",
) -> tuple[np.ndarray, list[np.ndarray]]:
    """Mean monthly exposure path of a policy on independent calibration paths: the full path and
    one path per batch (``k_cal`` batches).

    ``basis`` says which exposure the glide's month m matches. "post_fill" (v2, default): the
    policy's risky share at the open of session 21m + 1 right after that open's fills, the moment
    the glide itself rebalances, so both hold the same exposure from the same instant. "pre_trade"
    (v1, kept only to reproduce the original results): the share at the close of 21m before that
    close's orders execute, which is the previous month's decision and put the glide one month
    behind the policy (2026-12-28 correction round)."""
    if basis not in ("post_fill", "pre_trade"):
        raise ValueError(basis)
    per = max(1, paths // k_cal)
    parts = []
    for b in range(k_cal):
        r = run_cell(env, years, flow_fn, {"x": fac}, seed * 31 + 1000 + b, per, ex, signal)["x"]
        parts.append(r.mexp_post() if basis == "post_fill" else r.mexp())
    return np.mean(parts, axis=0), parts


# ----------------------------------------------------------------------------- statistics


def _logw(x: np.ndarray, floor: float = 0.0) -> np.ndarray:
    """ln(x + floor). With no withdrawals terminal wealth is strictly positive (no borrowing, no
    short sales) and floor is 0. With withdrawals an account can be drained to exactly zero, where
    the log ratio is undefined and a single drained path would dominate a mean; those comparisons
    use a stated floor (scenario D: one month of base contribution)."""
    return np.log(np.maximum(x + floor, 1e-9))


def ce(x: np.ndarray, gamma: float) -> float:
    """Certainty equivalent of a positive outcome x under CRRA(gamma)."""
    x = np.maximum(np.asarray(x, float), 1e-9)
    if abs(gamma - 1.0) < 1e-12:
        return float(np.exp(np.mean(np.log(x))))
    return float(np.mean(x ** (1 - gamma)) ** (1 / (1 - gamma)))


def paired(a: Rec, b: Rec, cal: list[Rec] | None = None, floor: float = 0.0) -> dict:
    """Paired comparison of terminal liquidation wealth, a versus b (same paths and flows).

    d_log: mean of ln((W_a + floor) / (W_b + floor)) (primary; floor 0 unless withdrawals can
    drain the account); its path SE and, when ``cal`` (batch-calibrated variants of b) is given,
    a calibration SE = sd over batches of the batch estimates / sqrt(K)."""
    wa, wb = a.a["liquidation"], b.a["liquidation"]
    c = np.maximum(a.a["contrib"], 1e-9)
    d = _logw(wa, floor) - _logw(wb, floor)
    n = len(d)
    se = float(np.std(d, ddof=1) / math.sqrt(n))
    se_cal = 0.0
    if cal:
        est = [float(np.mean(_logw(wa, floor) - _logw(x.a["liquidation"], floor))) for x in cal]
        se_cal = float(np.std(est, ddof=1) / math.sqrt(len(est))) if len(est) > 1 else 0.0
    dW = (wa - wb) / c
    ra, rb = wa / c, wb / c
    out = {
        "n": n,
        "d_log": float(np.mean(d)),
        "se_path": se,
        "se_cal": se_cal,
        "se": math.sqrt(se**2 + se_cal**2),
        "d_mean_W_over_contrib": float(np.mean(dW)),
        "se_mean_W": float(np.std(dW, ddof=1) / math.sqrt(n)),
        "d_median_ratio": float(np.median(ra) - np.median(rb)),
        "p_trail": float(np.mean(wa < wb)),
        "q05_a": float(np.quantile(ra, 0.05)),
        "q05_b": float(np.quantile(rb, 0.05)),
        "d_q05": float(np.quantile(ra, 0.05) - np.quantile(rb, 0.05)),
        "es05_a": float(np.mean(np.sort(ra)[: max(1, n // 20)])),
        "es05_b": float(np.mean(np.sort(rb)[: max(1, n // 20)])),
        "d_ce3_log": math.log(ce(ra + floor / c, 3.0) / ce(rb + floor / c, 3.0)),
        "d_ce6_log": math.log(ce(ra + floor / c, 6.0) / ce(rb + floor / c, 6.0)),
        "floor": float(floor),
        "p_drained_a": float(np.mean(wa < 0.01 * c)),
        "p_drained_b": float(np.mean(wb < 0.01 * c)),
        "regret_q01": float(np.quantile(d, 0.01)),
        "regret_min": float(np.min(d)),
        "gain_q99": float(np.quantile(d, 0.99)),
        "d_exp": float(np.mean(a.a["exp_mean"] - b.a["exp_mean"])),
        "d_interest_over_contrib": float(np.mean((a.a["interest"] - b.a["interest"]) / c)),
        "d_costs_over_contrib": float(
            np.mean((a.a["commission"] + a.a["spread"] - b.a["commission"] - b.a["spread"]) / c)
        ),
        "d_nav_maxdd": float(np.mean(a.a["nav_maxdd"] - b.a["nav_maxdd"])),
    }
    return out


def verdict(d: float, se: float, margin: float, z: float) -> tuple[str, float, float]:
    """Four exhaustive, non-overlapping outcomes for an interval [d - z se, d + z se]:
    Better (lower > +margin), Worse (upper < -margin), Equivalent (both within [-margin, +margin],
    endpoints included), otherwise Inconclusive."""
    lo, hi = d - z * se, d + z * se
    if lo > margin:
        return "Better", lo, hi
    if hi < -margin:
        return "Worse", lo, hi
    if lo >= -margin and hi <= margin:
        return "Equivalent", lo, hi
    return "Inconclusive", lo, hi


def z_simultaneous(m: int, alpha: float = 0.05) -> float:
    """Bonferroni two-sided critical value for m simultaneous intervals."""
    return float(norm.ppf(1 - alpha / (2 * max(1, m))))


def summary(r: Rec, floor: float = 0.0) -> dict:
    """Per-policy measures. ``floor`` (dollars) is added to terminal wealth only in the log and
    certainty-equivalent measures, as in ``paired``."""
    a = r.a
    c = np.maximum(a["contrib"], 1e-9)
    rel = a["liquidation"] / c
    relf = rel + floor / c
    q5 = np.quantile(rel, 0.05)
    st = a["mwr_status"]
    return {
        "n": r.n,
        "mean_liq_over_contrib": float(np.mean(rel)),
        "median_liq_over_contrib": float(np.median(rel)),
        "q05": float(q5),
        "es05": float(np.mean(rel[rel <= q5])),
        "mean_log": float(np.mean(np.log(np.maximum(relf, 1e-9)))),
        "ce3": ce(relf, 3.0),
        "p_drained": float(np.mean(a["liquidation"] < 0.01 * c)),
        "real_mean_over_contrib": float(np.mean(a["real_liq"] / c)),
        "net_gain_over_contrib": float(np.mean((a["liquidation"] + a["withdrawn"] - c) / c)),
        "twr": float(np.nanmean(a["twr"])),
        # v2: only unique IRRs (status 0) are averaged, as ACCOUNTING_SPEC.md says; v1 kept status 1
        "mwr": CF.mwr_mean(a["mwr"], st),
        "mwr_undefined": float(np.mean(st == 2)),
        "mwr_nonunique": float(np.mean(st == 1)),
        "nav_maxdd": float(np.mean(a["nav_maxdd"])),
        "nav_uw_frac": float(np.mean(a["nav_uw_frac"])),
        "nav_uw_max_years": float(np.mean(a["nav_uw_max"]) / YEAR),
        "exp_mean": float(np.mean(a["exp_mean"])),
        "cash_mean": float(np.mean(a["cash_mean"])),
        "interest_over_contrib": float(np.mean(a["interest"] / c)),
        "costs_over_contrib": float(np.mean((a["commission"] + a["spread"]) / c)),
        "turnover": float(np.mean(a["turnover"])),  # voluntary trades only
        "turnover_forced": float(np.mean(a["turnover_forced"])),  # withdrawal sales (v2.2)
        "buys_per_year": float(np.mean(a["n_buys"]) / r.years),
        "sells_per_year": float(np.mean(a["n_sells"]) / r.years),
        "sold_over_contrib": float(np.mean(a["sold"] / c)),
        "realized_over_contrib": float(np.mean(a["realized"] / c)),
        "p_realized_gain": float(np.mean(a["realized"] > 1e-9)),
        "te_cov": float(np.mean(a["te_cov"])),
        "drift_max": float(np.mean(a["drift_max"])),
        "p_unpaid": float(np.mean(a["unpaid"] > 1e-6)),
    }


# ----------------------------------------------------------------------------- analytics


def delay_cost_lump(mu: float, months: float) -> float:
    """IID, arithmetic excess drift mu: expected terminal wealth of investing after a delay of
    ``months`` relative to now is exp(-mu * tau) (cash earns the risk-free rate meanwhile)."""
    return 1.0 - math.exp(-mu * months / 12.0)


def dca_expected_ratio(mu: float, months: int, step_months: float = 1.0) -> float:
    """E[W_DCA] / E[W_lump] for k equal installments at 0, step, 2 step, ... (continuous
    compounding, IID): mean of exp(-mu * tau_i) over the installment dates."""
    k = max(1, round(months / step_months))
    taus = np.arange(k) * step_months / 12.0
    return float(np.mean(np.exp(-mu * taus)))


def first_passage_prob(d: float, years: float, mu: float, sigma: float, rf: float = RF) -> float:
    """P(price falls ``d`` below today's price within ``years``) for a GBM with arithmetic drift
    rf + mu and volatility sigma (continuous monitoring; daily closes hit slightly less often)."""
    a = -math.log(1.0 - d)
    nu = rf + mu - 0.5 * sigma**2
    s = sigma * math.sqrt(years)
    return float(
        norm.cdf((-a - nu * years) / s) + math.exp(-2 * nu * a / sigma**2) * norm.cdf((-a + nu * years) / s)
    )


def wait_for_dip_ratio(
    d: float, years: float, mu: float, sigma: float, rf: float = RF, n: int = 4000
) -> float:
    """E[W_wait] / E[W_lump] = E[exp(-mu * min(tau, T))] for 'wait for a d drop below today's price,
    never forced' (continuous GBM). Computed from the first-passage density on a grid."""
    a = -math.log(1.0 - d)
    nu = rf + mu - 0.5 * sigma**2
    t = np.linspace(1e-6, years, n)
    dens = a / (sigma * np.sqrt(2 * math.pi * t**3)) * np.exp(-((a + nu * t) ** 2) / (2 * sigma**2 * t))
    hit = np.trapezoid(dens * np.exp(-mu * t), t)
    p_hit = np.trapezoid(dens, t)
    return float(hit + (1 - p_hit) * math.exp(-mu * years))


def merton_share(mu: float, sigma: float, gamma: float) -> float:
    return mu / (gamma * sigma**2)


def no_sell_feasible(holdings: np.ndarray, target: np.ndarray, contribution: float) -> bool:
    """Contribution-only rebalancing reaches the target exactly iff C >= max_i V_i / w_i - W."""
    W = float(np.sum(holdings))
    need = float(np.max(np.asarray(holdings) / np.asarray(target)) - W)
    return contribution >= need - 1e-9
