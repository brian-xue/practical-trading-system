"""Simulations of the earnings sizing rule *as the calculator applies it*. Synthetic; no market data.

Written for the review of 2027-01-01. The earlier table (``audit_sims.sizing_value``) used weights fitted
to each simulated world and rescaled every rule to the realised level afterwards. Nobody can do either.
Here the rule reads cent-rounded quotes with a spread, goes through the calculator's own steps
(``card_limits`` is tested to return the same share count as ``hand_card.evaluate``), and keeps its
fixed 50/50 weights. Fitted weights and the true SD appear only as theoretical limits.

Every strategy sees the same paths. Rules that need a number (uniform cut, flat cap) get it once from a
development world with its own seed. Rules matched to the calculator's exposure *after* the fact are for
attribution only and are named ``matched``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from scipy.interpolate import RegularGridInterpolator
from scipy.special import ndtr
from scipy.stats import norm
from scipy.stats import t as tdist

from . import hand_card as hc
from . import sizing_rule as rule
from .events import DAY, NORMAL_ABS
from .pricing import black
from .synthetic import jump_nodes

RATE = 0.04
HOLD = np.array([0.20, 0.15, 0.15, 0.10, 0.10, 0.08, 0.07, 0.05, 0.05, 0.05])  # normal position sizes
ACCOUNT = 100_000.0
BUDGET = 0.01
MEMORY = 8  # past reports on the card


# ---------------------------------------------------------------- option prices with a fat-tailed event
def _equivalent_vol_table():
    """Black SD (vol x sqrt T) of an option on exp(t(4) jump + normal noise), on a grid."""
    x, p = jump_nodes(4.0, n=241)
    ord_sd = np.geomspace(0.002, 0.20, 22)
    jump = np.geomspace(0.003, 0.60, 34)
    z = np.linspace(-0.05, 0.05, 11)  # ln(K / F)
    osd, J, Z = np.meshgrid(ord_sd, jump, z, indexing="ij")
    f = np.exp(J[..., None] * x)
    f = f / (f * p).sum(-1, keepdims=True)
    k = np.exp(Z)[..., None]
    sd = osd[..., None]
    d1 = np.log(f / k) / sd + 0.5 * sd
    call = ((f * ndtr(d1) - k * ndtr(d1 - sd)) * p).sum(-1)
    lo, hi = np.full(call.shape, 1e-5), np.full(call.shape, 4.0)
    for _ in range(60):
        mid = 0.5 * (lo + hi)
        up = black(1.0, np.exp(Z), 1.0, mid) < call
        lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
    return RegularGridInterpolator((np.log(ord_sd), np.log(jump), z), np.log(0.5 * (lo + hi)),
                                   bounds_error=False, fill_value=None)  # fmt: skip


_TABLE = None


def option_sd(ordinary_sd, jump_sd, z):
    global _TABLE
    if _TABLE is None:
        _TABLE = _equivalent_vol_table()
    pts = np.stack(np.broadcast_arrays(np.log(ordinary_sd), np.log(jump_sd), z), -1)
    return np.exp(_TABLE(pts))


def quotes(spot, strike, years, ordinary_sd, jump_sd, half, rate=RATE):
    """Cent-rounded (call bid, call ask, put bid, put ask)."""
    F = spot * np.exp(rate * years)
    D = np.exp(-rate * years)
    sd = option_sd(ordinary_sd, jump_sd, np.log(strike / F))
    out = []
    for cp in (1, -1):
        m = black(F, strike, 1.0, sd, D, cp)
        h = np.maximum(m * half, 0.01)
        out += [np.maximum(np.floor((m - h) * 100 + 1e-9) / 100, 0.0), np.ceil((m + h) * 100 - 1e-9) / 100]
    return out


# ---------------------------------------------------------------- the calculator, for arrays
def _implied_sd(price, F, K, D, cp):
    """Black SD by bisection; NaN where there is no time value."""
    tv = price - D * np.maximum(cp * (F - K), 0.0)
    lo, hi = np.full(price.shape, 1e-6), np.full(price.shape, 5.0)
    for _ in range(50):
        mid = 0.5 * (lo + hi)
        up = black(F, K, 1.0, mid, D, cp) < price
        lo, hi = np.where(up, mid, lo), np.where(up, hi, mid)
    return np.where(tv > 1e-9 * F, 0.5 * (lo + hi), np.nan)


def read_implied_abs(spot, legs, rate=RATE):
    """Average implied move as the calculator's simple mode reads it; NaN where it falls back.

    ``legs``: two tuples (strike, trading days, calendar years, call bid, call ask, put bid, put ask).
    """
    V, T, good = [], [], True
    for k, n, yrs, cb, ca, pb, pa in legs:
        D = np.exp(-rate * yrs)
        cm, pm = (cb + ca) / 2, (pb + pa) / 2
        with np.errstate(divide="ignore", invalid="ignore"):
            wide = ((ca - cb) / cm > 0.25) | ((pa - pb) / pm > 0.25)
        ok = ~wide & (cb > 0) & (pb > 0) & (cm >= 0.02) & (pm >= 0.02)
        F = k + (cm - pm) / D
        ok &= np.abs(F / (spot / D) - 1) <= hc.MAX_SPOT_GAP
        F = np.where(ok, F, spot / D)
        v = _implied_sd(cm, F, k, D, 1)
        V.append(v * v)
        T.append(n * DAY)
        good = good & ok & np.isfinite(v)
    k = (T[0] - DAY) / (T[1] - T[0])
    rate_var = (V[1] - V[0]) / (T[1] - T[0])
    s2 = (1 + k) * V[0] - k * V[1]
    o2 = rate_var * DAY
    with np.errstate(invalid="ignore"):
        ok = (
            good
            & (rate_var > 0)
            & (s2 > o2)
            & (np.sqrt(np.maximum(s2, 0)) >= hc.MIN_HUMP * np.sqrt(np.maximum(o2, 0)))
        )
        return np.where(ok, NORMAL_ABS * np.sqrt(np.maximum(s2, 0)), np.nan)


def card_limits(spot, implied, past_mean, n_past, typical, account=ACCOUNT, budget=BUDGET):
    """Share limits and SDs for the three ways the card can go: both, past only, options only.

    Where options are unusable, ``both`` and ``options`` use past reports, as the calculator does.
    """
    past = rule.shrink_past(past_mean, n_past, typical)
    imp = np.where(np.isfinite(implied), implied, past)
    out = {}
    for name, a in (("both", rule.blend_abs(imp, past)), ("past", past), ("options", imp)):
        sd = rule.sd_from_abs(a)
        out[name] = (np.floor(rule.max_weight(budget, sd) * account / spot + 1e-9), sd)
    return out


# ---------------------------------------------------------------- worlds
@dataclass(frozen=True)
class World:
    """True log move SD = centre + name + season + event part. The option market sees some of it."""

    label: str = ""
    sd_name: float = 0.35
    sd_season: float = 0.15  # common to all names in a season
    sd_event: float = 0.35  # part of each report's size that past reports can't show
    share: float = 1.0  # share of the season and event part in option prices; negative = the wrong way
    noise: float = 0.20
    premium: float = 1.15  # implied over true, on average
    source: str = "truth"  # truth | past (market only repeats past reports) | noise (unrelated to the name)
    error_link: float = 0.0  # share of the past reports' own error that option prices repeat
    flip: float = 0.0  # chance per season of switching to ``share_bad`` and back
    share_bad: float = -0.7
    monthly: float = 0.2  # names without weekly expiries
    wide: float = 0.05  # cards whose spread is too wide to use
    nu: float = 4.0
    drift: float = 0.002  # mean return on a report day


WORLDS = {
    "strong": World("options carry most of the event information"),
    "weak": World("options carry a little", share=0.3, noise=0.30),
    "none": World("options only repeat past reports", source="past", noise=0.20),
    "overpriced": World("strong, but priced 50% too high", premium=1.5),
    "underpriced": World("strong, but priced 35% too low", premium=0.65),
    "regimes": World("strong, turning misleading for a while", flip=0.15),
    "linked errors": World("options repeat most of the error in past reports", error_link=0.7),
    "misleading": World("options quiet before large moves, loud before small ones", share=-0.7, noise=0.30),
    "noise": World("options unrelated to the stock", source="noise", noise=0.50),
}
DEVELOPMENT = World("development: between strong and weak", share=0.65, noise=0.25)


@dataclass
class Events:
    x: np.ndarray  # return on the report day, (paths, seasons, names)
    true_sd: np.ndarray
    limits: dict
    implied: np.ndarray
    past: np.ndarray
    spot: np.ndarray
    fallback: float


def simulate(w: World, *, seed: int, paths: int = 2_000, seasons: int = 16) -> Events:
    rng = np.random.default_rng(seed)
    names, total = len(HOLD), seasons + MEMORY
    shape = (paths, total, names)
    name = rng.normal(0, w.sd_name, (paths, 1, names))
    hidden = rng.normal(0, w.sd_season, (paths, total, 1)) + rng.normal(0, w.sd_event, shape)
    base = math.log(0.055) + name
    sd = np.exp(base + hidden)
    eps = (
        rng.standard_t(w.nu, shape) * math.sqrt((w.nu - 2) / w.nu)
        if math.isfinite(w.nu)
        else rng.standard_normal(shape)
    )
    x = np.clip(w.drift + sd * eps, -0.95, None)
    typed = np.round(np.abs(x) * 1000) / 1000  # one decimal in percent
    past_mean = np.stack([typed[:, t - MEMORY : t].mean(1) for t in range(MEMORY, total)], 1)
    x, sd, hidden = x[:, MEMORY:], sd[:, MEMORY:], hidden[:, MEMORY:]
    typical = past_mean.mean(-1, keepdims=True)
    past = rule.shrink_past(past_mean, MEMORY, typical)
    noise = rng.normal(0, w.noise, x.shape)
    share = np.full((paths, seasons, 1), w.share)
    if w.flip:
        state = np.zeros((paths, 1), bool)
        for t in range(seasons):
            state ^= rng.random((paths, 1)) < w.flip
            share[:, t] = np.where(state, w.share_bad, w.share)
    ref = np.log(past / rule.T4_ABS)
    if w.source == "past":
        m = ref + noise
    elif w.source == "noise":
        m = math.log(0.055) + noise
    else:
        m = base + share * hidden + w.error_link * (ref - np.log(sd)) + noise
    jump = np.exp(m) * w.premium
    # the screen
    spot = np.round(np.exp(rng.normal(math.log(110), 0.7, (paths, seasons, names))), 2)
    step = np.where(spot < 50, 1.0, np.where(spot < 200, 2.5, 5.0))
    strike = np.maximum(np.round(spot / step), 1) * step
    daily = np.exp(rng.normal(math.log(0.017), 0.25, x.shape))
    monthly = np.broadcast_to(rng.random((paths, 1, names)) < w.monthly, x.shape)
    n1 = np.where(monthly, rng.integers(3, 15, x.shape), rng.integers(1, 5, x.shape))
    n2 = n1 + np.where(monthly, 20, 5)
    later = daily * np.exp(rng.normal(0, 0.10, x.shape))  # calmer or livelier after the first expiry
    half = np.exp(rng.normal(math.log(0.02), 0.5, x.shape))
    half = np.where(rng.random(x.shape) < w.wide, 0.2, half)
    legs = []
    for n in (n1, n2):
        o = np.sqrt((n1 - 1) * daily**2 + (n - n1) * later**2)
        yrs = np.round(n * 7 / 5) / 365
        q = quotes(spot, strike, yrs, np.maximum(o, 0.002), jump, half)
        legs.append((strike, n, yrs, *q))
    implied = read_implied_abs(spot, legs)
    limits = card_limits(spot, implied, past_mean, MEMORY, typical)
    return Events(x, sd, limits, implied, past, spot, float(np.isnan(implied).mean()))


# ---------------------------------------------------------------- strategies
def _shares(weight, spot):
    """Whole shares, rounded down, as a weight."""
    return np.floor(weight * ACCOUNT / spot + 1e-9) * spot / ACCOUNT


def _match(fun, target, lo, hi):
    """Number that gives ``fun`` the target mean exposure (increasing in it)."""
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        lo, hi = (mid, hi) if fun(mid).mean() < target else (lo, mid)
    return 0.5 * (lo + hi)


def positions(e: Events, calib: dict, seed: int) -> dict:
    """Weight held over each report. Nobody ever buys more than the normal position."""
    full = np.broadcast_to(_shares(HOLD, e.spot), e.x.shape)

    def capped(limit_weight):
        return np.minimum(full, _shares(limit_weight, e.spot))

    def rule_weight(sd):
        return capped(rule.max_weight(BUDGET, sd))

    rng = np.random.default_rng(seed)
    order = np.argsort(rng.random(e.x.shape), -1)
    both = e.limits["both"][1]
    out = {
        "no adjustment": full,
        "uniform cut (set in development)": _shares(calib["uniform"] * HOLD, e.spot),
        "flat cap (set in development)": capped(calib["cap"]),
        "past reports only": rule_weight(e.limits["past"][1]),
        "options only": rule_weight(e.limits["options"][1]),
        "calculator (fixed 50/50)": rule_weight(both),
        "calculator, estimates shuffled": rule_weight(np.take_along_axis(both, order, -1)),
    }
    t = out["calculator (fixed 50/50)"].mean()
    k = _match(lambda z: np.minimum(z, 1) * full, t, 0.0, 1.0)
    c = _match(lambda z: np.minimum(z, full), t, 0.0, 1.0)
    out["matched uniform cut (hindsight)"] = k * full
    out["matched flat cap (hindsight)"] = np.minimum(c, full)
    past_cap = rule.max_weight(BUDGET, e.limits["past"][1])
    f = _match(lambda z: np.minimum(z * past_cap, full), t, 0.2, 5.0)
    out["matched past reports (hindsight)"] = np.minimum(f * past_cap, full)
    A = np.column_stack([np.ones(e.x.size), np.log(e.past.ravel()),
                         np.log(np.where(np.isfinite(e.implied), e.implied, e.past)).ravel()])  # fmt: skip
    b = np.linalg.lstsq(A, np.log(e.true_sd).ravel(), rcond=None)[0]
    out["theory: weights fitted to this world"] = rule_weight(np.exp(A @ b).reshape(e.x.shape))
    out["theory: true SD known"] = rule_weight(e.true_sd)
    return out


def calibrate(*, seed: int = 101, paths: int = 1_000) -> dict:
    """One number each for the uniform cut and the flat cap, from the development world only."""
    e = simulate(DEVELOPMENT, seed=seed, paths=paths)
    full = np.broadcast_to(_shares(HOLD, e.spot), e.x.shape)
    t = np.minimum(full, _shares(rule.max_weight(BUDGET, e.limits["both"][1]), e.spot)).mean()
    return {
        "uniform": _match(lambda z: _shares(z * HOLD, e.spot), t, 0.0, 1.0),
        "cap": _match(lambda z: np.minimum(full, _shares(z, e.spot)), t, 0.0, 1.0),
        "mean_exposure_in_development": float(t),
    }


COST = 0.0005  # one way, on each share sold before and bought back after
CASH_DAY = RATE / 252


def _path_stats(w, full, x) -> dict:
    """Per-path averages, so that differences between strategies can be paired."""
    pnl = w * x
    cut = full - w
    cost = 2 * COST * cut
    net = pnl - cost + CASH_DAY * cut
    years = x.shape[1] / 4
    ax = (1, 2)
    over = np.maximum(-pnl - BUDGET, 0)
    return {
        "exposure": w.mean(ax),
        "over budget": (pnl < -BUDGET).mean(ax),
        "over 2x budget": (pnl < -2 * BUDGET).mean(ax),
        "loss beyond budget per report, bp": 1e4 * over.mean(ax),
        "annual return from reports, %": 100 * net.sum(ax) / years,
        "annual gains given up, %": 100 * (cut * np.maximum(x, 0)).sum(ax) / years,
        "annual losses avoided, %": 100 * (cut * np.maximum(-x, 0)).sum(ax) / years,
        "annual trading cost, %": 100 * cost.sum(ax) / years,
        "annual turnover": 2 * cut.sum(ax) / years,
    }


def _tails(w, full, x) -> dict:
    net = w * x - 2 * COST * (full - w) + CASH_DAY * (full - w)
    one = np.sort(net.ravel())
    season = np.sort(net.sum(-1).ravel())
    return {
        "average of worst 1% of reports, %": 100 * float(one[: max(len(one) // 100, 1)].mean()),
        "worst report in 1,000, %": 100 * float(np.quantile(one, 0.001)),
        "average of worst 5% of seasons, %": 100 * float(season[: max(len(season) // 20, 1)].mean()),
    }


PAIRS = {
    "calculator minus past reports only": ("calculator (fixed 50/50)", "past reports only"),
    "calculator minus matched past reports": ("calculator (fixed 50/50)", "matched past reports (hindsight)"),
    "calculator minus matched flat cap": ("calculator (fixed 50/50)", "matched flat cap (hindsight)"),
    "calculator minus matched uniform cut": ("calculator (fixed 50/50)", "matched uniform cut (hindsight)"),
    "calculator minus shuffled": ("calculator (fixed 50/50)", "calculator, estimates shuffled"),
    "calculator minus flat cap (feasible)": ("calculator (fixed 50/50)", "flat cap (set in development)"),
    "calculator minus fitted weights (theory)": (
        "calculator (fixed 50/50)",
        "theory: weights fitted to this world",
    ),
}
PAIR_FIELDS = ("exposure", "over budget", "over 2x budget", "loss beyond budget per report, bp",
               "annual return from reports, %")  # fmt: skip


def compare(w: World, calib: dict, *, seed: int, paths: int = 2_000) -> dict:
    e = simulate(w, seed=seed, paths=paths)
    pos = positions(e, calib, seed + 1)
    full = pos["no adjustment"]
    stats = {k: _path_stats(v, full, e.x) for k, v in pos.items()}
    table = {
        k: {**{f: float(v.mean()) for f, v in s.items()}, **_tails(pos[k], full, e.x)}
        for k, s in stats.items()
    }
    pairs = {}
    for label, (a, b) in PAIRS.items():
        pairs[label] = {}
        for f in PAIR_FIELDS:
            d = stats[a][f] - stats[b][f]
            pairs[label][f] = {"mean": float(d.mean()), "se": float(d.std(ddof=1) / math.sqrt(len(d)))}
    f = "loss beyond budget per report, bp"
    steps = ("no adjustment", "matched uniform cut (hindsight)", "matched flat cap (hindsight)",
             "matched past reports (hindsight)", "calculator (fixed 50/50)")  # fmt: skip
    none, uni, cap, past, calc = (table[k][f] for k in steps)
    total = none - calc
    err = {k: np.log(v[1]) - np.log(e.true_sd) for k, v in e.limits.items()}
    return {
        "world": w.label,
        "option prices unusable": e.fallback,
        "table": table,
        "pairs": pairs,
        "share of the reduction in loss beyond budget": {
            "holding less, evenly": (none - uni) / total,
            "trimming the largest positions": (uni - cap) / total,
            "knowing which stocks moved most in the past": (cap - past) / total,
            "option prices": (past - calc) / total,
        },
        "estimate error (log SD)": {
            k: {"bias": float(v.mean()), "spread": float(v.std())} for k, v in err.items()
        },
    }


# ---------------------------------------------------------------- what the budget means under other shapes
def unit_moves(kind: str, rng, n: int) -> np.ndarray:
    """Draws with mean 0 and SD 1."""
    if kind == "normal":
        return rng.standard_normal(n)
    if kind.startswith("t("):
        nu = float(kind[2:-1])
        return rng.standard_t(nu, n) * math.sqrt((nu - 2) / nu)
    if kind == "skewed down":  # two-piece t(4), downside scale 1.6 times the upside
        z = np.abs(rng.standard_t(4, n))
        a, b = 1.6, 1.0
        down = rng.random(n) < a / (a + b)
        y = np.where(down, -a * z, b * z)
        m1, m2 = 1.0, 2.0  # E|t4| and E t4^2
        mean = (b * b - a * a) / (a + b) * m1
        var = (a**3 + b**3) / (a + b) * m2 - mean**2
        return (y - mean) / math.sqrt(var)
    if kind == "jump":  # 4% of reports bring a fall of about 4.5 ordinary SDs
        j = rng.random(n) < 0.04
        y = rng.standard_normal(n) + np.where(j, -4.5 + rng.standard_normal(n), 0.0)
        mean = 0.04 * -4.5
        var = 1 + 0.04 * (4.5**2 + 1) - mean**2
        return (y - mean) / math.sqrt(var)
    if kind == "calm or wild":  # one report in five has four times the SD
        s = np.where(rng.random(n) < 0.2, 4.0, 1.0)
        return rng.standard_normal(n) * s / math.sqrt(0.8 + 0.2 * 16)
    raise ValueError(kind)


SHAPES = ("normal", "t(6)", "t(4)", "t(3)", "skewed down", "jump", "calm or wild")


def budget_meaning(*, seed: int = 21, n: int = 4_000_000) -> dict:
    """Chance and size of losses beyond the budget when the average move, or the SD, is known exactly
    or with error. Losses are in units of the budget."""
    out = {}
    for i, kind in enumerate(SHAPES):
        rng = np.random.default_rng(seed + i)
        x = unit_moves(kind, rng, n)
        mabs = float(np.abs(x).mean())
        row = {"average move / SD": mabs, "5% fall, in SDs": float(-np.quantile(x, 0.05)),
               "5% fall, in average moves": float(-np.quantile(x, 0.05)) / mabs}  # fmt: skip
        for label, sd_hat in (
            ("SD known", 1.0),
            ("average move known", mabs / rule.T4_ABS),
            ("average move, 25% log error", mabs / rule.T4_ABS * np.exp(rng.normal(0, 0.25, n))),
            ("average move, 45% log error", mabs / rule.T4_ABS * np.exp(rng.normal(0, 0.45, n))),
        ):
            loss = -x / (rule.MULT * sd_hat)
            b = loss > 1
            row[label] = {
                "chance over budget": float(b.mean()),
                "average loss when over": float(loss[b].mean()),
                "1 in 1,000": float(np.quantile(loss, 0.999)),
            }
        out[kind] = row
    return out


def conversions() -> dict:
    """Read a known event back through the calculator: true average move and SD against what it finds."""
    out = {}
    spot = 100.0
    for nu in (4.0, math.inf):
        x, p = jump_nodes(nu)
        for j in (0.03, 0.06, 0.12):
            r = np.exp(j * x)
            r = r / (r * p).sum() - 1
            true_abs, true_sd = float((np.abs(r) * p).sum()), math.sqrt(float((r * r * p).sum()))
            legs = []
            for n in (2, 7):
                o = 0.015 * math.sqrt(n - 1)
                d = np.log(r + 1) / o
                fj, sd = r + 1, o
                d1 = d + 0.5 * sd
                c = float(((fj * ndtr(d1) - ndtr(d1 - sd)) * p).sum())
                v = float(_implied_sd(np.array([c]), np.array([1.0]), 1.0, 1.0, 1)[0])
                legs.append((n, v * v))
            (n1, v1), (n2, v2) = legs
            k = (n1 - 1) / (n2 - n1)
            s = math.sqrt((1 + k) * v1 - k * v2)
            out[f"{'t(4)' if nu == 4 else 'normal'}, SD {j:.0%}"] = {
                "true average move": true_abs, "calculator average move": NORMAL_ABS * s,
                "true SD": true_sd, "calculator SD": NORMAL_ABS * s / rule.T4_ABS,
                "calculator average / true": NORMAL_ABS * s / true_abs,
                "calculator SD / true": NORMAL_ABS * s / rule.T4_ABS / true_sd,
            }  # fmt: skip
    del spot
    return out


# ---------------------------------------------------------------- when is the calculator worth opening
def size_threshold() -> dict:
    """Largest position for a budget and a move SD, and the chance a position of k budgets goes over."""
    budgets, sds = (0.0025, 0.005, 0.01, 0.02, 0.03), (0.03, 0.05, 0.08, 0.12, 0.18, 0.25)
    grid = {f"{b:.2%}": {f"{s:.0%}": float(rule.max_weight(b, s)) for s in sds} for b in budgets}
    rng = np.random.default_rng(31)
    n = 4_000_000
    sd = np.exp(math.log(0.055) + rng.normal(0, math.sqrt(0.35**2 + 0.35**2 + 0.15**2), n))
    x = sd * unit_moves("t(4)", rng, n)
    multiples = {}
    for k in (1, 2, 3, 4, 5, 7, 10, 15):
        loss = k * np.minimum(-x, 1.0)
        multiples[f"{k} x budget"] = {
            "chance over budget, unknown stock": float((loss > 1).mean()),
            "chance over 2x budget": float((loss > 2).mean()),
            "share of reports whose limit would be lower": float(
                (rule.max_weight(1.0 / 100, sd) * 100 < k).mean()
            ),
        }
    accounts = {}
    for a in (5_000, 10_000, 25_000, 50_000, 100_000):
        accounts[f"${a:,}"] = {
            f"{b:.1%} budget": {
                "3 x budget, dollars": 3 * b * a,
                "5% position, dollars": 0.05 * a,
                "one share of $150, as weight": 150 / a,
                "limit at 9% SD, whole $150 shares": math.floor(
                    float(rule.max_weight(b, 0.09)) * a / 150 + 1e-9
                ),
            }
            for b in (0.005, 0.01, 0.02)
        }
    return {"largest position": grid, "multiples of the budget": multiples, "accounts": accounts}


# ---------------------------------------------------------------- how many reports would prove anything
def _clustered_n(d: np.ndarray, per_season: int, power: float = 0.8, alpha: float = 0.05) -> dict:
    """``d``: (seasons, names) per-report gains. One-sided z test on season means."""
    z = norm.ppf(1 - alpha) + norm.ppf(power)
    m, sd = float(d.mean()), float(d.std(ddof=1))
    between = float(d.mean(-1).std(ddof=1))
    iid = math.ceil((z * sd / m) ** 2) if m > 0 else None
    seasons = math.ceil((z * between / m) ** 2) if m > 0 else None
    return {"gain per report": m, "SD per report": sd, "reports if independent": iid,
            "seasons if clustered": seasons,
            "reports if clustered": None if seasons is None else seasons * per_season}  # fmt: skip


def sample_sizes(world: World, *, seed: int, paths: int = 4_000) -> dict:
    """Reports needed for the calculator to beat past reports alone, for three different outcomes.

    For the two loss outcomes the past-only limits are scaled to the same average position, so that
    simply holding less doesn't count as a gain.
    """
    from ..e72_gate import t4_logscore

    e = simulate(world, seed=seed, paths=paths)
    both, past = e.limits["both"][1], e.limits["past"][1]
    flat = (-1, e.x.shape[-1])
    score = (t4_logscore(e.x**2, np.log(both)) - t4_logscore(e.x**2, np.log(past))).reshape(flat)
    wb = np.minimum(HOLD, rule.max_weight(BUDGET, both))
    cap = rule.max_weight(BUDGET, past)
    wp = np.minimum(HOLD, _match(lambda z: np.minimum(HOLD, z * cap), wb.mean(), 0.2, 5.0) * cap)
    hit = ((wp * e.x < -BUDGET).astype(float) - (wb * e.x < -BUDGET)).reshape(flat)
    over = (np.maximum(-wp * e.x - BUDGET, 0) - np.maximum(-wb * e.x - BUDGET, 0)).reshape(flat)
    names = e.x.shape[-1]
    return {
        "forecast score (log density)": _clustered_n(score, names),
        "how often a loss passes the budget": _clustered_n(hit, names),
        "loss beyond the budget": _clustered_n(over, names),
    }


def old_sample_sizes(*, seed: int = 12, reps: int = 400_000) -> dict:
    """Rebuild 153, 213, 375 and 616 from the earlier table and repeat them for the calculator's rule."""
    from .. import e72_gate as gate

    z = norm.ppf(0.95) + norm.ppf(0.8)
    out = {}
    for noise, drift in ((0.20, 0.35), (0.35, 0.35), (0.20, 0.15), (0.35, 0.15)):
        rng = np.random.default_rng(seed)
        name, evt = rng.normal(0, 0.35, reps), rng.normal(0, drift, reps)
        ls = math.log(0.06) + name + evt
        x2 = (np.exp(ls) * gate._unit_eps(rng, reps, 4.0)) ** 2
        past = gate._unit_eps(rng, (reps, 8), 4.0) * np.exp(rng.normal(0, drift, (reps, 8)))
        hist = math.log(0.06) + name + 0.5 * np.log((past**2).mean(-1))
        imp = ls + math.log(1.15) + rng.normal(0, noise, reps)

        def fit(cols, y=ls):
            A = np.column_stack([np.ones(reps), *cols])
            return A @ np.linalg.lstsq(A, y, rcond=None)[0]

        a, b = (gate.season_rescale(x2[None], f[None])[0] for f in (fit([hist, imp]), fit([hist])))
        d = gate.t4_logscore(x2, a) - gate.t4_logscore(x2, b)
        pa = np.abs(past * np.exp(math.log(0.06) + name)[:, None]).mean(-1)
        pp = np.log(rule.sd_from_abs(rule.shrink_past(pa, 8, pa.mean())))
        c = gate.t4_logscore(x2, 0.5 * (pp + imp)) - gate.t4_logscore(x2, pp)
        cell = {}
        for label, v in (("fitted weights, rescaled (old)", d), ("calculator rule", c)):
            m, s = float(v.mean()), float(v.std())
            cell[label] = {
                "gain per report": m,
                "SD per report": s,
                "effect size (gain / SD)": m / s,
                "reports for 80% power": math.ceil((z * s / m) ** 2) if m > 0 else None,
            }
        out[f"noise {noise}, drift {drift}"] = cell
    return out


def with_(w: World, **kw) -> World:
    return replace(w, **kw)


def t4_exact(mult: float) -> float:
    return float(tdist.cdf(-mult * math.sqrt(2), 4))
