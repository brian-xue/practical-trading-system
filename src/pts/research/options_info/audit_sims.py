"""Synthetic experiments behind the Phase 7 methodology audit of E7-1 and E7-2.

Every parameter is an assumption. The experiments measure how wrong a *method* is when the truth
is known; they say nothing about real option prices. Each function returns plain numbers and takes
a seed, so ``scripts/p7_e71_audit.py`` reproduces the published tables exactly.

Notation: ``o`` ordinary daily SD, ``j`` event (jump) SD, ``n1`` / ``n2`` trading days from the
snapshot to the first and second expiry. The event window's true SD is sqrt(o^2 + j^2).
"""

from __future__ import annotations

import math

import numpy as np
from scipy.stats import binom, norm
from scipy.stats import t as tdist

from pts.research import e72_gate as gate

from .events import DAY
from .pricing import american_tree, atm_straddle_vol, black, implied_vol
from .synthetic import event_straddles, jump_nodes

PAIRS = {
    "weekly, 1 and 6 days": (1, 6),
    "weekly, 3 and 8 days": (3, 8),
    "week then month, 3 and 23": (3, 23),
    "monthly only, 8 and 28": (8, 28),
    "monthly only, 17 and 37": (17, 37),
}


def _extract(V1, V2, n1, n2):
    """Doc 12 estimator in total variances; days as integers. Returns (s2, ordinary one-day var)."""
    rate = (V2 - V1) / (n2 - n1)
    return V1 - rate * (n1 - 1), rate


# ---------------------------------------------------------------- 1. circular parity validation
def parity_circularity(seed: int = 1, reps: int = 20_000) -> dict:
    """One stale leg at the at-the-money strike: what each check sees.

    The single-strike check solves F from C - P at strike K and then tests parity at K with that F.
    The leave-one-out check uses four neighbouring strikes, each with independent mid noise of up
    to a quarter of its half-spread.
    """
    rng = np.random.default_rng(seed)
    F, D, T, v = 100.0, 1.0, 5 * DAY, 0.60
    ks = np.array([95.0, 97.5, 100.0, 102.5, 105.0])
    c0, p0 = black(F, ks, T, v, D, 1), black(F, ks, T, v, D, -1)
    hs = np.maximum(0.03 * (c0 + p0) / 2, 0.02)  # per-leg half-spread, 3% of the average leg
    out = {}
    for shock in (0.0, 0.05, 0.10, 0.20, 0.40):
        noise = rng.uniform(-0.25, 0.25, (reps, 2, 5)) * hs
        c, p = c0 + noise[:, 0], p0 + noise[:, 1]
        c[:, 2] *= 1 - shock
        fk = ks + (c - p) / D
        single_resid = np.abs(c[:, 2] - p[:, 2] - D * (fk[:, 2] - ks[2]))
        others = np.median(np.delete(fk, 2, axis=1), axis=1)
        loo = np.abs(fk[:, 2] - others)
        # volatility and event SD from the straddle at the (wrong) single-strike forward
        iv_bad = np.array([implied_vol(c[i, 2], fk[i, 2], 100.0, T, D, 1)[0] for i in range(300)])
        out[f"{shock:.0%}"] = {
            "single_strike_residual_max": float(single_resid.max()),
            "single_strike_filter_rejects": float((single_resid > 0.02 * p[:, 2]).mean()),
            "leave_one_out_rejects": float((loo > 2 * hs[2]).mean()),
            "forward_error_bp": float(np.mean(fk[:, 2] / F - 1) * 1e4),
            "atm_vol_error": float(np.nanmean(iv_bad) / v - 1),
        }
    # both legs stale by the same amount: parity can't see it at all
    both = {}
    for shock in (0.10, 0.20):
        c, p = c0[2] * (1 - shock), p0[2] * (1 - shock)
        both[f"{shock:.0%}"] = {
            "parity_residual_at_true_forward": float(abs(c - p)),
            "atm_vol_error": implied_vol(c, F, 100.0, T, D, 1)[0] / v - 1,
        }
    return {"one_leg_low": out, "both_legs_low": both}


# ---------------------------------------------------------------- 2. American exercise, dividends
def american_effects(steps: int = 800) -> list[dict]:
    """Treat American mids as European. True volatility known; S = 100, r = 4%."""
    rows = []
    r = 0.04
    for days, v, div, borrow in (
        (5, 0.60, 0.0, 0.0), (5, 0.60, 0.5, 0.0), (21, 0.35, 0.0, 0.0), (21, 0.35, 0.5, 0.0),
        (21, 0.25, 1.0, 0.0), (63, 0.35, 0.0, 0.0), (63, 0.25, 1.0, 0.0), (126, 0.25, 1.0, 0.0),
        (21, 0.60, 0.0, 0.10), (21, 0.60, 0.0, 0.30),
    ):  # fmt: skip
        T = days * DAY
        divs = ((T * 0.5, div),) if div else ()
        D = math.exp(-r * T)
        # the escrowed-dividend tree puts volatility on S - PV(div)
        pv = div * math.exp(-r * T * 0.5)
        F = (100 - pv) * math.exp((r - borrow) * T)
        K = 100.0
        q = {cp: american_tree(100.0, K, T, r, v, cp, divs, steps, True, borrow) for cp in (1, -1)}
        e = {cp: american_tree(100.0, K, T, r, v, cp, divs, steps, False, borrow) for cp in (1, -1)}
        f_par = K + (q[1] - q[-1]) / D
        iv_par = implied_vol(q[1], f_par, K, T, D, 1)[0]
        f_nodiv = 100 * math.exp(r * T)
        iv_c = implied_vol(q[1], f_nodiv, K, T, D, 1)[0]
        iv_p = implied_vol(q[-1], f_nodiv, K, T, D, -1)[0]
        rows.append(
            {
                "days": days, "vol": v, "dividend": div, "borrow": borrow,
                "early_exercise_call": q[1] - e[1], "early_exercise_put": q[-1] - e[-1],
                "parity_residual_vs_true_forward_pct_of_price": abs(q[1] - q[-1] - D * (F - K))
                / ((q[1] + q[-1]) / 2) * 100,
                "parity_forward_error_bp": (f_par / F - 1) * 1e4,
                "atm_vol_error_parity_forward": iv_par / v - 1,
                "call_minus_put_vol_if_dividend_and_borrow_ignored": iv_c - iv_p,
                "mean_vol_error_if_ignored": (iv_c + iv_p) / 2 / v - 1,
            }
        )  # fmt: skip
    return rows


# ---------------------------------------------------------------- 3. tail shape: normal inversion
def shape_bias() -> list[dict]:
    """Recovered / true event-window SD when the market's own jump distribution is fat-tailed."""
    rows = []
    for nu in (4.0, 5.0, 8.0, math.inf):
        nodes = jump_nodes(nu)
        for o, j in ((0.02, 0.06), (0.02, 0.03), (0.03, 0.12)):
            for label, (n1, n2) in PAIRS.items():
                st = event_straddles(np.array([n1, n2]) * o * o, j, nodes)
                V = atm_straddle_vol(st, 1.0, 1.0) ** 2
                s2, _ = _extract(V[0], V[1], n1, n2)
                true = math.hypot(o, j)
                rows.append({"nu": nu, "o": o, "j": j, "pair": label,
                             "ratio": math.sqrt(s2) / true if s2 > 0 else math.nan})  # fmt: skip
    return rows


def shape_score_cost(nu: float = 4.0, ratio: float = 0.90, reps: int = 2_000_000, seed: int = 3) -> dict:
    """Expected t(4) log-score lost per event by stating ``ratio`` times the true SD."""
    rng = np.random.default_rng(seed)
    x2 = rng.standard_t(nu, reps) ** 2 / (nu / (nu - 2))
    d = gate.t4_logscore(x2, np.zeros(reps)) - gate.t4_logscore(x2, np.full(reps, math.log(ratio)))
    return {"ratio": ratio, "loss_per_event": float(d.mean()), "sd_per_event": float(d.std())}


# ---------------------------------------------------------------- 4. spread noise and exclusions
def noise_and_exclusions(seed: int = 4, reps: int = 200_000) -> list[dict]:
    """Mid error uniform within half of the quoted half-spread, independent across the four legs."""
    rng = np.random.default_rng(seed)
    rows = []
    for o, j in ((0.02, 0.06), (0.02, 0.03), (0.02, 0.015)):
        true = math.hypot(o, j)
        for label, (n1, n2) in PAIRS.items():
            V = np.array([n1 * o * o + j * j, n2 * o * o + j * j])
            for spread in (0.02, 0.05, 0.10, 0.20):  # full spread / mid, per leg
                e = rng.uniform(-0.25, 0.25, (reps, 2, 2)).mean(-1) * spread  # straddle relative error
                Vh = V * (1 + e) ** 2
                s2, rate = _extract(Vh[:, 0], Vh[:, 1], n1, n2)
                neg, low = rate <= 0, (rate > 0) & (s2 <= rate)
                keep = ~(neg | low)
                ls = np.log(np.sqrt(s2[keep]) / true)
                rows.append(
                    {
                        "o": o, "j": j, "pair": label, "spread": spread, "k": (n1 - 1) / (n2 - n1),
                        "excluded_negative_rate": float(neg.mean()),
                        "excluded_below_ordinary": float(low.mean()),
                        "log_sd_noise": float(ls.std()) if keep.any() else math.nan,
                        "log_sd_bias_after_exclusion": float(ls.mean()) if keep.any() else math.nan,
                    }
                )  # fmt: skip
    return rows


# ---------------------------------------------------------------- 5. term structure not flat
def term_structure_bias() -> list[dict]:
    """Ordinary variance decays from today's level to a long-run level (half-life in days)."""
    rows = []
    o_lr, j = 0.02, 0.06
    for start in (0.5, 1.5, 2.25, 4.0):  # today's variance / long-run variance
        for hl in (10, 40):
            d = np.arange(1, 60)
            daily = o_lr**2 * (1 + (start - 1) * 0.5 ** ((d - 1) / hl))
            cum = np.cumsum(daily)
            for label, (n1, n2) in PAIRS.items():
                s2, _ = _extract(cum[n1 - 1] + j * j, cum[n2 - 1] + j * j, n1, n2)
                r = math.sqrt(s2 / (daily[0] + j * j)) if s2 > 0 else math.nan
                rows.append({"start_ratio": start, "half_life": hl, "pair": label, "sd_ratio": r})
    return rows


# ---------------------------------------------------------------- 6. second event
def second_event_bias() -> list[dict]:
    """A second scheduled event of SD ``e``, before the first expiry or between the two."""
    rows = []
    o = 0.02
    for j in (0.06, 0.03):
        true2 = o * o + j * j
        for name, e in (("macro day, beta 1.3 x 1.0%", 0.013), ("peer report or product day, 2.5%", 0.025),
                        ("trial or court ruling, 8%", 0.08)):  # fmt: skip
            for label, (n1, n2) in PAIRS.items():
                before, _ = _extract(n1 * o * o + j * j + e * e, n2 * o * o + j * j + e * e, n1, n2)
                between, _ = _extract(n1 * o * o + j * j, n2 * o * o + j * j + e * e, n1, n2)
                row = {"j": j, "second_event": name, "pair": label}
                for nm, s2 in (("before_first_expiry", before), ("between_expiries", between)):
                    row[nm] = math.sqrt(s2 / true2) if s2 > 0 else math.nan
                rows.append(row)
    return rows


# ---------------------------------------------------------------- 6b. all together
def combined_error(seed: int = 14, reps: int = 60_000) -> dict:
    """Extraction error of the doc 12 recipe with every source switched on at once.

    Assumed mix: 70% of events have weekly expiries (report 1-4 days before the first, second five
    days later), 30% only monthly ones (1-20 days, second 20 days later). Spreads 3-12% and 6-25%
    of mid. Student-t(4) jumps. Today's ordinary variance differs from its long-run level (log SD
    0.5, half-life 20 days). Macro days 12% of days at SD 1.3%; other company events 2.5% SD with a
    1% chance a day.
    """
    rng = np.random.default_rng(seed)
    wk = rng.random(reps) < 0.7
    n1 = np.where(wk, rng.integers(1, 5, reps), rng.integers(1, 21, reps))
    n2 = n1 + np.where(wk, 5, 20)
    spread = np.where(wk, rng.uniform(0.03, 0.12, reps), rng.uniform(0.06, 0.25, reps))
    o = 0.02 * np.exp(rng.normal(0, 0.25, reps))
    j = 0.055 * np.exp(rng.normal(0, 0.45, reps))
    start = np.exp(rng.normal(0, 0.5, reps))
    d = np.arange(1, 41)
    daily = (o**2)[:, None] * (1 + (start[:, None] - 1) * 0.5 ** ((d - 1) / 20))
    extra = (rng.random((reps, 40)) < 0.12) * 0.013**2 + (rng.random((reps, 40)) < 0.01) * 0.025**2
    extra[:, 0] = 0.0
    idx = np.arange(reps)
    nodes = jump_nodes(4.0, n=161)
    err = rng.uniform(-0.25, 0.25, (reps, 2, 2)).mean(-1) * spread[:, None]

    def run(term=True, second=True, shape=True, noise=True):
        dd = daily if term else np.repeat(daily[:, :1], 40, 1)
        cum = np.cumsum(dd + (extra if second else 0.0), 1)
        W = np.stack([cum[idx, n1 - 1], cum[idx, n2 - 1]], 1)
        if shape:
            V = atm_straddle_vol(event_straddles(W, j[:, None], nodes), 1.0, 1.0) ** 2
        else:
            V = W + (j**2)[:, None]
        if noise:
            V = V * (1 + err) ** 2
        s2, rate = _extract(V[:, 0], V[:, 1], n1, n2)
        keep = (rate > 0) & (s2 > rate)
        true = np.sqrt(daily[:, 0] + j**2)
        le = np.full(reps, np.nan)
        le[keep] = np.log(np.sqrt(s2[keep]) / true[keep])
        out = {}
        for nm, m in (("all", np.ones(reps, bool)), ("weekly", wk), ("monthly_only", ~wk)):
            x = le[m & keep]
            out[nm] = {
                "excluded": float(1 - keep[m].mean()),
                "mean_log_error": float(x.mean()),
                "sd_log_error": float(x.std()),
                "share_off_by_20pct": float((np.abs(x) > 0.2).mean()),
                "median_jump_kept": float(np.median(j[m & keep])),
                "median_jump_excluded": float(np.median(j[m & ~keep])) if (m & ~keep).any() else None,
            }
        return out

    off = dict(term=False, second=False, shape=False, noise=False)
    res = {"everything on": run()}
    for k, nm in (("noise", "quote noise only"), ("term", "term structure only"),
                  ("second", "second events only"), ("shape", "fat-tail conversion only")):  # fmt: skip
        res[nm] = run(**{**off, k: True})
    return res


# ---------------------------------------------------------------- 7. day counts and provider IV
def clock_errors() -> dict:
    """(a) D-1 snapshot with days counted from the wrong start; (b) calendar IV on a trading clock."""
    o = 0.02
    a = []
    for j in (0.06, 0.03):
        true = math.hypot(o, j)
        for label, (n1, n2) in PAIRS.items():
            N1, N2 = n1 + 1, n2 + 1  # days from the D-1 snapshot
            V1, V2 = N1 * o * o + j * j, N2 * o * o + j * j
            right, rate = _extract(V1, V2, N1, N2)
            wrong = V1 - rate * (n1 - 1)  # T1 counted from the window start, not the snapshot
            a.append({"j": j, "pair": label, "counted_from_snapshot": math.sqrt(right) / true,
                      "counted_from_window_start": math.sqrt(wrong) / true})  # fmt: skip
    b = []
    for name, n1, c1, n2, c2 in (
        ("Wed close, Fri and next Fri", 2, 2, 7, 9), ("Thu close, Fri and next Fri", 1, 1, 6, 8),
        ("Mon close, Fri and next Fri", 4, 4, 9, 11), ("Fri close, next Fri and the one after", 5, 7, 10, 14),
        ("Wed close, Fri and a month on", 2, 2, 22, 30),
    ):  # fmt: skip
        j = 0.06
        V1, V2 = n1 * o * o + j * j, n2 * o * o + j * j
        sig1, sig2 = math.sqrt(V1 / (c1 / 365)), math.sqrt(V2 / (c2 / 365))  # provider, calendar / 365
        W1, W2 = sig1**2 * n1 / 252, sig2**2 * n2 / 252  # reader plugs in trading days / 252
        s2, _ = _extract(W1, W2, n1, n2)
        b.append({"case": name, "sd_ratio": math.sqrt(s2) / math.hypot(o, j) if s2 > 0 else math.nan})
    return {"d_minus_1_day_count": a, "provider_iv_wrong_clock": b}


# ---------------------------------------------------------------- 8. contaminated closing record
def contamination() -> list[dict]:
    """After-close report, record stamped 17:15: part of the event variance is already resolved."""
    rows = []
    o, j = 0.02, 0.06
    true = math.hypot(o, j)
    for left in (1.0, 0.5, 0.2, 0.05, 0.0):
        for label in ("weekly, 1 and 6 days", "weekly, 3 and 8 days"):
            n1, n2 = PAIRS[label]
            s2, rate = _extract(n1 * o * o + left * j * j, n2 * o * o + left * j * j, n1, n2)
            rows.append({"event_variance_left": left, "pair": label, "sd_ratio": math.sqrt(s2) / true,
                         "excluded": bool(s2 <= rate * (1 + 1e-9))})  # fmt: skip
    return rows


# ---------------------------------------------------------------- 9. gates of E7-1
def stage1_gate(seed: int = 9, reps: int = 40_000, names: int = 25, days: int = 10) -> list[dict]:
    """Chance of passing 'at least 20 names usable on at least 90% of 10 days' (25 names)."""
    rng = np.random.default_rng(seed)
    rows = []
    for p in (0.85, 0.90, 0.93, 0.95, 0.98):
        for outage in (0.0, 0.05):  # chance a day fails for every name
            up = rng.random((reps, 1, days)) >= outage
            ok = (rng.random((reps, names, days)) < p) & up
            good = ok.mean(-1) >= 0.9 - 1e-12
            rows.append({"true_usable_rate": p, "day_outage": outage,
                         "pass": float((good.sum(-1) >= 20).mean())})  # fmt: skip
    return rows


def proposed_gate(seed: int = 15, reps: int = 40_000, days: int = 10) -> list[dict]:
    """Replacement data gate: 24 names in three liquidity tiers of eight, ten sessions.

    Source gate: whole-source failures on at most 1 of 10 sessions. Tier gate (each tier judged by
    itself, failed sessions left out): at least 85% of name-sessions usable and no more than one of
    the eight names usable on under 70% of sessions. Names differ: usable rates are Beta with SD
    about 0.05 around the tier's rate.
    """
    rng = np.random.default_rng(seed)
    rows = []
    for p in (0.70, 0.80, 0.85, 0.90, 0.95, 0.98):
        k = max(p * (1 - p) / 0.05**2 - 1, 2.0)
        for outage in (0.0, 0.05, 0.20):
            up = rng.random((reps, days)) >= outage
            rate = rng.beta(p * k, (1 - p) * k, (reps, 8, 1))
            ok = (rng.random((reps, 8, days)) < rate) & up[:, None, :]
            n_up = np.maximum(up.sum(-1), 1)
            per_name = ok.sum(-1) / n_up[:, None]
            src = up.sum(-1) >= days - 1
            tier = (per_name.mean(-1) >= 0.85 - 1e-12) & ((per_name < 0.7 - 1e-12).sum(-1) <= 1)
            rows.append({"true_usable_rate": p, "day_outage": outage, "source_gate": float(src.mean()),
                         "tier_gate": float(tier.mean()), "both": float((src & tier).mean())})  # fmt: skip
    return rows


def card_gate() -> dict:
    """E7-1 stage 2: two problems with 36 cards."""
    idle = {f"{q:.0%}": 1 - (1 - q) ** 36 for q in (0.01, 0.02, 0.05)}
    # cards where our view disagrees with the options view, compared with the rest; return SD 30%
    power = {}
    for n_dis in (9, 12, 18):
        se = 0.30 * math.sqrt(1 / n_dis + 1 / (36 - n_dis))
        df = 34
        crit = tdist.ppf(0.95, df)
        power[str(n_dis)] = {
            "difference_needed_for_80pct_power": float((crit + tdist.ppf(0.8, df)) * se),
            "power_if_true_difference_is_5pp": float(1 - norm.cdf(crit - 0.05 / se)),
        }
    return {"at_least_one_idle_change_in_36_cards": idle, "disagreement_test": power}


# ---------------------------------------------------------------- 10. calibration versus skill
def gate_worlds(
    kind: str,
    *,
    seed: int = 10,
    reps: int = 4_000,
    scored: int = 16,
    names: int = 27,
    nu: float = 4.0,
    sd_name: float = 0.35,
    sd_event: float = 0.15,
    meas_noise: float = 0.15,
    tenor_bias: float = 0.0,
    slope: float = 1.0,
    tau: float = 0.0,
    q: float = 0.0,
    extended: bool = False,
    batch: int = 200,
) -> float:
    """Pass rate of doc 12's question-3 rule for forecasters built only from option quotes.

    The market's true event SD is ``m``. The benchmark ``s`` is what the doc 12 recipe extracts from
    quotes: ``log s = log m + bias + noise``. The bias hits a random 40% of names each season (those
    without a nearby weekly expiry). Truth: log sigma = centre + slope * (log m - centre) + u.

    Forecasters, none with company knowledge except ``informed``:
      haircut      0.8 x s
      cleaned      m itself (a better reading of the same quotes)
      tenor        s with the known tenor bias removed
      shrunk       s pulled toward the season's average by a slope learnt from earlier seasons'
                   cross-section (here: its population value)
      informed     s plus a signal holding a share q of u

    The historical blends see the season's true level without extraction noise, as in
    ``e72_gate``, so they already repair part of it and the false-pass rates here are on the low side.

    ``extended`` adds benchmarks any option reader could compute: four slopes, four tenor shifts
    and a better reading of the same quotes that still has log noise 0.05. ``informed`` then starts
    from that better reading, because the forecaster may use it too.
    """
    rng = np.random.default_rng(seed)
    passed = done = 0
    L0 = math.log(0.06)
    while done < reps:
        b = min(batch, reps - done)
        done += b
        nj = rng.normal(0, sd_name, (b, 1, names))
        lm = L0 + nj + rng.normal(0, sd_event, (b, scored, names))
        u = rng.normal(0, tau, lm.shape) if tau else np.zeros(lm.shape)
        ls_true = L0 + slope * (lm - L0) + u
        x2 = (np.exp(ls_true) * gate._unit_eps(rng, lm.shape, nu)) ** 2
        far = rng.random(lm.shape) < 0.4
        ls = lm + tenor_bias * far + rng.normal(0, meas_noise, lm.shape)
        eps2 = gate._unit_eps(rng, (*lm.shape, 80), nu) ** 2
        base_h = ls_true - u + rng.normal(0, 0.1, lm.shape)
        hist = {n: base_h + 0.5 * np.log(eps2[..., :n].mean(-1)) for n in (8, 20, 40, 80)}
        ratio2 = x2 / np.exp(2 * ls)
        prev = np.arange(scored)[None, :, None].astype(float)
        cum = np.cumsum(ratio2, 1)
        cum_all = np.cumsum(ratio2.mean(-1), 1)
        name_log, roll = np.zeros(lm.shape), np.zeros((b, scored, 1))
        name_log[:, 1:] = 0.5 * np.log(cum[:, :-1] / np.arange(1, scored)[None, :, None])
        roll[:, 1:, 0] = 0.5 * np.log(cum_all[:, :-1] / np.arange(1, scored))
        best_read = lm + rng.normal(0, 0.05, lm.shape)
        var_m = sd_name**2 + sd_event**2
        rel = slope * var_m / (var_m + meas_noise**2)
        if kind == "haircut":
            ours = ls + math.log(0.8)
        elif kind == "cleaned":
            ours = lm
        elif kind == "tenor":
            ours = ls - tenor_bias * far
        elif kind == "shrunk":
            ours = L0 + rel * (ls - L0)
        elif kind == "informed":
            e = tau * math.sqrt((1 - q) / q) if 0 < q < 1 else 0.0
            ours = (best_read if extended else ls) + q * (u + rng.normal(0, 1, u.shape) * e)
        else:
            raise ValueError(kind)
        cands = [ls] + [w * ls + (1 - w) * h for h in hist.values() for w in (0.0, 0.25, 0.5, 0.75)]
        cands += [ls + roll + prev / (prev + k) * (name_log - roll) for k in gate.NAME_SHRINK]
        if extended:
            centre = ls.mean(-1, keepdims=True)
            cands += [centre + a * (ls - centre) for a in (0.5, 0.7, 0.85, 1.15)]
            cands += [ls - t * far for t in (-0.2, -0.1, 0.1, 0.2)]
            cands += [best_read, centre + 0.85 * (best_read - centre)]
        cs = np.stack([gate.t4_logscore(x2, gate.season_rescale(x2, c)).mean(-1) for c in cands])
        mine = gate.t4_logscore(x2, gate.season_rescale(x2, ours)).mean(-1)
        d = mine - cs[cs.sum(-1).argmax(0), np.arange(b)]
        passed += int(gate._ttest_pass(d).sum())
    return passed / reps


GATE_CELLS = {
    "fixed 0.8 haircut": dict(kind="haircut"),
    "cleaner reading, extraction noise 0.05": dict(kind="cleaned", meas_noise=0.05),
    "cleaner reading, extraction noise 0.10": dict(kind="cleaned", meas_noise=0.10),
    "cleaner reading, extraction noise 0.15": dict(kind="cleaned", meas_noise=0.15),
    "cleaner reading, extraction noise 0.25": dict(kind="cleaned", meas_noise=0.25),
    "tenor fix, bias +0.20, noise 0.10": dict(kind="tenor", tenor_bias=0.20, meas_noise=0.10),
    "tenor fix, bias +0.30, noise 0.10": dict(kind="tenor", tenor_bias=0.30, meas_noise=0.10),
    "shrink to average, slope 1.0, noise 0.25": dict(kind="shrunk", meas_noise=0.25),
    "shrink to average, slope 0.7, noise 0.15": dict(kind="shrunk", slope=0.7),
    "informed, tau 0.3, q 0.5, noise 0.15": dict(kind="informed", tau=0.3, q=0.5),
}


def gate_cell(name: str, extended: bool, reps: int) -> float:
    """One cell of the calibration-versus-skill table (picklable, for a process pool)."""
    return gate_worlds(**GATE_CELLS[name], reps=reps, extended=extended)


# ---------------------------------------------------------------- 11. what an implied move means
def implied_move_meaning(seed: int = 11, reps: int = 2_000_000) -> dict:
    """A perfectly fair straddle: how often is it 'too expensive'? And what does a premium need?"""
    rng = np.random.default_rng(seed)
    out = {}
    for nu in (4.0, math.inf):
        x = np.abs(gate._unit_eps(rng, reps, nu))
        m, sd = float(x.mean()), float(x.std())
        cv = sd / m
        out["normal" if math.isinf(nu) else f"t{nu:.0f}"] = {
            "mean_abs_over_sd": m,
            "share_of_events_inside_a_fair_implied_move": float((x < m).mean()),
            "share_inside_one_sd": float((x < 1).mean()),
            "sd_of_realised_over_implied": cv,
            "events_for_80pct_power_to_see_10pct_premium": math.ceil(
                ((1.645 + 0.8416) * cv * 0.9 / 0.1) ** 2
            ),
            "events_for_80pct_power_to_see_20pct_premium": math.ceil(
                ((1.645 + 0.8416) * cv * 0.8 / 0.2) ** 2
            ),
        }
    return out


# ---------------------------------------------------------------- 12. does it help a position size?
def sizing_value(
    seed: int = 12, reps: int = 400_000, imp_noise: float = 0.20, drift: float = 0.35, premium: float = 1.15
) -> dict:
    """THEORETICAL: best weights for each simulated world, and levels rescaled with hindsight.

    The calculator does neither. ``sizing_sims`` has the results for its real rule (review of
    2027-01-01); this function is kept so that the first round's table can be reproduced.

    Size = budget / (1.65 x stated move SD). The budget is a loss quantile, not a maximum.

    The true event SD has a name part, known to history, and an event part of log SD ``drift`` that
    past reports can't show. The implied move sees both with log noise ``imp_noise`` and a premium.
    Stated SDs are then each scaled so that the average realised risk is the same, so the comparison
    is about *ranking* events, not about the overall level. "Shrunk" pulls a name's history toward
    the average of all names by the best weight, which is the fair equity-only benchmark.
    """
    rng = np.random.default_rng(seed)
    name = rng.normal(0, 0.35, reps)
    evt = rng.normal(0, drift, reps)
    ls = math.log(0.06) + name + evt
    x = np.exp(ls) * gate._unit_eps(rng, reps, 4.0)
    past = gate._unit_eps(rng, (reps, 8), 4.0) * np.exp(rng.normal(0, drift, (reps, 8)))
    hist = math.log(0.06) + name + 0.5 * np.log((past**2).mean(-1))
    imp = ls + math.log(premium) + rng.normal(0, imp_noise, reps)
    c = math.log(0.06)

    def fit(*xs):  # best linear combination of log inputs (population fit; large sample)
        A = np.column_stack([np.ones(reps), *xs])
        return A @ np.linalg.lstsq(A, ls, rcond=None)[0]

    fc = {"same size for every name": np.full(reps, c), "last 8 reports": hist,
          "last 8 reports, shrunk": fit(hist), "implied move": imp,
          "implied move and last 8, weighted": fit(hist, imp)}  # fmt: skip
    cap = 0.01
    out = {}
    scores = {}
    for k, f in fc.items():
        f = gate.season_rescale(x[None] ** 2, f[None])[0]
        scores[k] = gate.t4_logscore(x**2, f)
        w = np.minimum(cap / (1.65 * np.exp(f)), 0.25)
        loss = -w * x
        out[k] = {
            "log_sd_error": float((f - ls).std()),
            "loss_over_cap": float((loss > cap).mean()),
            "loss_over_2x_cap": float((loss > 2 * cap).mean()),
            "mean_weight": float(w.mean()),
            "median_abs_error_of_risk": float(np.median(np.abs(w * np.exp(ls) * 1.65 / cap - 1))),
        }
    both = "implied move and last 8, weighted"
    for a, b in (("implied move", "last 8 reports, shrunk"), (both, "last 8 reports, shrunk"),
                 (both, "implied move")):  # fmt: skip
        d = scores[a] - scores[b]
        t = float(d.mean() / d.std())
        out[f"{a} minus {b}"] = {
            "score_gain_per_event": float(d.mean()),
            "events_for_80pct_power": math.ceil(((1.645 + 0.8416) / t) ** 2) if t > 0 else None,
        }
    return out


def crash_probability_power() -> dict:
    """How long a small list needs to check a 20%-fall probability, if outcomes were independent."""
    rows = {}
    for p_hi, p_lo, label in ((0.06, 0.01, "one month"), (0.25, 0.08, "twelve months")):
        # names split in two halves by option-implied crash risk; test that the halves differ
        pbar = (p_hi + p_lo) / 2
        null, alt = math.sqrt(2 * pbar * (1 - pbar)), math.sqrt(p_hi * (1 - p_hi) + p_lo * (1 - p_lo))
        n = ((1.645 * null + 0.8416 * alt) / (p_hi - p_lo)) ** 2  # fmt: skip
        rows[label] = {"high_half": p_hi, "low_half": p_lo, "independent_name_periods": math.ceil(2 * n)}
    return rows


def pass_binomial(names: int, need: int, p: float) -> float:
    return float(binom.sf(need - 1, names, p))
