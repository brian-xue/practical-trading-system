"""Phase 6/7 revision 5: E6-1/E6-2 evaluation redesign, human-AI power, calibrated agent votes,
log-growth annualisation and the E7-2 null at the final horizon (2026-12-29).

Synthetic stress tests of decision rules, not estimates of live skill. Every world parameter is an
assumption stated in ``World``; the results JSON records them. Revision 4 and 4.1 scripts and
results are left unchanged.

Run: uv run --frozen python scripts/p6p7_rev5.py [--reps 2000] [--quick]
"""

from __future__ import annotations

import argparse
import hashlib
import math
import time
from dataclasses import asdict, dataclass, replace
from pathlib import Path

import numpy as np

from pts.research import e61_eval as ev
from pts.research.agent_votes import calibrated_table
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6p7_rev5.json"


def _seed(label: str) -> int:
    return int(hashlib.sha256(label.encode()).hexdigest()[:8], 16)


# --------------------------------------------------------------------------- E6-1 world


@dataclass(frozen=True)
class World:
    n_drivers: int = 12
    per_driver: int = 3
    frac_margin: float = 1 / 3  # share of cards that are margins (pp); the rest are log quantities
    scale_log_median: float = 5.0  # declared scale, log points
    scale_margin_median: float = 1.5  # declared scale, percentage points
    scale_dispersion: float = 0.5  # SD of log declared scale across cards
    scale_misspec: float = 0.0  # SD of log(true error scale / declared scale)
    driver_rho: float = 0.3  # within-driver correlation of every forecast's standardised error
    tails_df: float = 0.0  # 0 = normal; otherwise Student-t df (unit variance)
    p_miss_bg: float = 0.35  # no guidance on the card
    p_miss_ba: float = 0.10  # no consensus (and so no BB)
    p_bb_short: float = 0.20  # fewer than 4 past quarters: BB = BA
    beat_bias: float = 0.30  # consensus error mean (outcome above consensus), standardised
    guide_bias: float = 0.50  # guidance error mean (conservative guidance), standardised


# Standardised error SDs and correlations of BA, BG, BH, BS [A]. BB is BA plus an estimated beat.
SD4 = np.array([1.0, 1.15, 1.35, 1.35])
CORR4 = np.array(
    [
        [1.0, 0.7, 0.3, 0.3],
        [0.7, 1.0, 0.3, 0.3],
        [0.3, 0.3, 1.0, 0.5],
        [0.3, 0.3, 0.5, 1.0],
    ]
)


def _noise(rng, shape, df):
    if df and df > 2:
        return rng.standard_t(df, size=shape) / math.sqrt(df / (df - 2))
    return rng.standard_normal(shape)


def _clustered(rng, reps, w: World, driver, k: int = 1):
    """(k, reps, n) unit-variance noise with within-driver correlation ``w.driver_rho``."""
    n = driver.size
    e = _noise(rng, (k, reps, n), w.tails_df)
    if w.driver_rho <= 0:
        return e
    d = _noise(rng, (k, reps, w.n_drivers), w.tails_df)[..., driver]
    return math.sqrt(w.driver_rho) * d + math.sqrt(1 - w.driver_rho) * e


def draw(w: World, reps: int, rng):
    """One batch of journals: single-rule errors (5, reps, n) with nan, scales (reps, n), the
    population-optimal combination error (reps, n), its SD, and auxiliary arrays."""
    n = w.n_drivers * w.per_driver
    driver = np.arange(n) % w.n_drivers  # cards from all drivers interleave in time
    chol = np.linalg.cholesky(CORR4)
    z = np.einsum("ij,jrn->irn", chol, _clustered(rng, reps, w, driver, 4)) * SD4[:, None, None]
    mu = np.array([-w.beat_bias, -w.guide_bias, 0.0, 0.0])
    z = z + mu[:, None, None]
    is_margin = rng.random((reps, n)) < w.frac_margin
    med = np.where(is_margin, w.scale_margin_median, w.scale_log_median)
    scale = med * np.exp(w.scale_dispersion * rng.standard_normal((reps, n)))
    true_scale = scale * np.exp(w.scale_misspec * rng.standard_normal((reps, n)))
    beat_est = w.beat_bias + 0.15 * rng.standard_normal((reps, n))
    short = rng.random((reps, n)) < w.p_bb_short
    bb = z[0] + np.where(short, 0.0, beat_est)
    std = np.stack([z[0], bb, z[1], z[2], z[3]])  # BA, BB, BG, BH, BS
    miss_ba = rng.random((reps, n)) < w.p_miss_ba
    miss_bg = rng.random((reps, n)) < w.p_miss_bg
    std[0] = np.where(miss_ba, np.nan, std[0])
    std[1] = np.where(miss_ba, np.nan, std[1])
    std[2] = np.where(miss_bg, np.nan, std[2])
    # Population-optimal combination of BA, BG, BH, BS by second moment, renormalised per card.
    cov = CORR4 * np.outer(SD4, SD4) + np.outer(mu, mu)
    inv = np.linalg.inv(cov)
    ones = np.ones(4)
    w_opt = inv @ ones / (ones @ inv @ ones)
    comp = std[[0, 2, 3, 4]]
    av = ~np.isnan(comp)
    num = np.einsum("k,krn->rn", w_opt, np.nan_to_num(comp))
    den = np.einsum("k,krn->rn", w_opt, av.astype(float))
    c_opt = num / den
    sd_c = float(np.sqrt(1.0 / (ones @ inv @ ones)))
    return {
        "std": std,
        "bench": std * true_scale,
        "scale": scale,
        "true_scale": true_scale,
        "driver": driver,
        "c_opt": c_opt,
        "sd_c": sd_c,
        "w_opt": w_opt,
    }


def forecasters(d, w: World, rng, reps):
    """Null forecasters (no information beyond the rules) and informed ones, in native units."""
    s = d["std"]
    ts = d["true_scale"]
    ba, bb, bg, bh, bs = s
    fb = np.where(np.isnan(bg), np.where(np.isnan(ba), bh, ba), bg)
    ba_f = np.where(np.isnan(ba), bh, ba)  # a copier with no consensus falls back to history
    bb_f = np.where(np.isnan(bb), bh, bb)
    with np.errstate(invalid="ignore"):
        mean_av = np.nanmean(s, axis=0)
    nulls = {
        "copy BA (BH where no BA)": ba_f,
        "copy BB (BH where no BB)": bb_f,
        "copy BG, else BA, else BH": fb,
        "copy BH": bh,
        "copy BS": bs,
        "mean of available rules": mean_av,
        "0.6 BA + 0.4 BH (off grid)": 0.6 * ba_f + 0.4 * bh,
        "0.9 BA + 0.1 BG (off grid)": np.where(np.isnan(bg), ba_f, 0.9 * ba_f + 0.1 * bg),
        "mean of BA, BH, BS (not in set)": (ba_f + bh + bs) / 3,
        "population-optimal combination": d["c_opt"],
        "BA plus beat (+0.30, not BB)": ba_f + w.beat_bias,
        "BA plus noise (SD 0.3)": ba_f + 0.3 * _clustered(rng, reps, w, d["driver"])[0],
        "rule picked at random per card": np.where(rng.random(ba_f.shape) < 0.5, ba_f, bh),
    }
    informed = {}
    for q in (0.1, 0.2, 0.3, 0.5):
        eps = _clustered(rng, reps, w, d["driver"])[0]
        informed[f"informed q={q}"] = (1 - q) * d["c_opt"] + math.sqrt(q * (1 - q)) * d["sd_c"] * eps
    return {k: v * ts for k, v in nulls.items()}, {k: v * ts for k, v in informed.items()}


RULES = (
    "rev4: wins vs ex-post best single, 25/36",
    "rev4.1: wins vs ex-post best incl. averages, 25/36",
    "wins vs every benchmark, 25/36 pro rata",
    "rev5: scaled abs-loss IUT + interim futility",
    "scaled abs-loss IUT, no interim",
    "scaled squared-loss IUT, no interim",
    "bounded relative-loss IUT, no interim",
    "rev5 + ex-post convex-combination guard",
)


def _apply_rules(f, d, *, rules=RULES):
    b, sc, drv = d["bench"], d["scale"], d["driver"]
    out = {}
    for r in rules:
        if r.startswith("rev4:"):
            out[r] = ev.old_rule_pass(f, b)[0]
        elif r.startswith("rev4.1"):
            out[r] = ev.old_rule_pass(f, b, with_combos=True)[0]
        elif r.startswith("wins vs every"):
            out[r] = ev.win_iut_pass(f, b, sc, drv)
        elif r.startswith("rev5: scaled"):
            out[r] = ev.protocol_pass(f, b, sc, drv)
        elif r.startswith("scaled abs"):
            out[r] = ev.protocol_pass(f, b, sc, drv, interim=False)
        elif r.startswith("scaled squared"):
            out[r] = ev.evaluate(f, b, sc, drv, loss="sq")["pass"]
        elif r.startswith("bounded"):
            out[r] = ev.evaluate(f, b, sc, drv, loss="rel")["pass"]
        elif r.startswith("rev5 + ex-post"):
            out[r] = ev.protocol_pass(f, b, sc, drv) & ev.convex_guard_pass(f, b, sc, drv)
    return {k: float(np.mean(v)) for k, v in out.items()}


def e6_1_world(w: World, reps: int, label: str, rules=RULES):
    rng = np.random.default_rng(_seed("e61" + label))
    d = draw(w, reps, rng)
    nulls, informed = forecasters(d, w, rng, reps)
    rows = []
    for kind, group in (("null", nulls), ("informed", informed)):
        for name, f in group.items():
            row = {"forecaster": name, "kind": kind}
            row.update(_apply_rules(f, d, rules=rules))
            pm = ev.iut_pmax(f, d["bench"], d["scale"], d["driver"])
            fut = ev.interim_futile(
                f, d["bench"], d["scale"], d["driver"], n_interim=round(2 * f.shape[-1] / 3)
            )
            row["alpha_sweep_with_interim"] = {
                str(a): float(np.mean((pm <= a) & ~fut)) for a in (0.05, 0.1, 0.2)
            }
            row["interim_stop"] = float(fut.mean())
            rows.append(row)
    worst_null = {r: max(x[r] for x in rows if x["kind"] == "null") for r in rules}
    return {
        "world": asdict(w),
        "reps": reps,
        "w_opt": [round(float(x), 4) for x in d["w_opt"]],
        "rows": rows,
        "worst_null_pass": worst_null,
    }


SENSITIVITY = {
    "base": World(),
    "independent cards": World(driver_rho=0.0),
    "driver correlation 0.5": World(driver_rho=0.5),
    "t4 tails": World(tails_df=4.0),
    "scale misdeclared (SD 0.5)": World(scale_misspec=0.5),
    "high missingness": World(p_miss_bg=0.6, p_miss_ba=0.3),
    "no consensus bias": World(beat_bias=0.0, guide_bias=0.0),
    "16 drivers (48 cards)": World(n_drivers=16),
    "24 drivers (72 cards)": World(n_drivers=24),
    "32 drivers (96 cards)": World(n_drivers=32),
}


def counterexample():
    """The review's 36-card journal (all margins in pp, every rule present)."""
    obs = np.array([12, 12, 16] * 11 + [12, 12, 12], float)
    rules = {"BA": 10, "BB": 10, "BG": 15, "BH": 9, "BS": 8}
    bench = np.stack([np.full(36, v) - obs for v in rules.values()])
    drv = np.arange(36) // 3
    user = bench[0].copy()
    old, wins = ev.old_rule_pass(user, bench)
    r = ev.evaluate(user, bench, np.ones(36), drv)
    i_ba = r["labels"].index("BA")
    return {
        "totals_native": {k: float(np.abs(bench[i]).sum()) for i, k in enumerate(rules)},
        "rev4_wins_vs_selected": int(wins),
        "rev4_pass": bool(old),
        "rev5_pass": bool(r["pass"]),
        "rev5_p_vs_BA": float(r["p"][i_ba]),
        "rev5_interim_futile": bool(ev.interim_futile(user, bench, np.ones(36), drv)),
    }


# --------------------------------------------------------------------------- E6-2


def e6_2(reps: int):
    """Old (side of consensus vs 50%) and revision 5 (paired against every rule) E6-2 rules, on
    numeric calls. Journal of 60 cards from 15 drivers so 20 differing calls are reachable."""
    w = World(n_drivers=15, per_driver=4)
    rng = np.random.default_rng(_seed("e62"))
    d = draw(w, reps, rng)
    nulls, informed = forecasters(d, w, rng, reps)
    rows = []
    for kind, group in (("null", nulls), ("informed", informed)):
        for name, f in group.items():
            old = ev.e62_old_pass(f, d["bench"], d["driver"])
            new, ndiff = ev.e62_numeric_pass(f, d["bench"], d["driver"], margin=0.25, scale=d["scale"])
            rows.append(
                {
                    "forecaster": name,
                    "kind": kind,
                    "rev4_pass": float(old.mean()),
                    "rev5_pass": float(new.mean()),
                    "mean_differing_calls": float(ndiff.mean()),
                }
            )
    return {"world": asdict(w), "reps": reps, "rows": rows}


# --------------------------------------------------------------------------- human-AI power


def human_ai_power(reps: int):
    """Power of the revision 5 human-AI contrasts by sign-flip on scaled absolute loss.

    Per item: H1 (Brian alone) and A2 (AI alone) standardised errors, correlation 0.4, SDs 1 and
    ``sd_a``. Items are randomised 1:1 to an AI second review (H2) or a time-matched second review
    without AI (H1'). H1' = H1 shrunk toward the truth by a share ``t`` (benefit of more time).
    H2 = (1 - a) H1' + a A2 + independent judgement noise, with adoption ``a``; when ``a`` is set so
    H2 has lower MSE than both H1' and A2 there is real complementarity. Items in groups of 3 share
    a driver (correlation 0.3).
    """
    from pts.research.e61_eval import _flips, driver_means, signflip_p

    out = []
    rng = np.random.default_rng(_seed("hai"))
    for n_items in (36, 72, 144):
        for sd_a, t, a in ((1.0, 0.1, 0.5), (0.85, 0.1, 0.5), (1.2, 0.1, 0.3), (1.0, 0.0, 0.5)):
            g = n_items // 3
            drv = np.arange(n_items) % g
            flips = _flips(g) if g <= 16 else _flips(g, max_exact=0, n_random=4096, seed=1)
            dshock = rng.standard_normal((reps, g, 3))[:, drv, :]
            e = rng.standard_normal((reps, n_items, 3))
            z = math.sqrt(0.3) * dshock + math.sqrt(0.7) * e
            h1 = z[..., 0]
            a2 = sd_a * (0.4 * z[..., 0] + math.sqrt(1 - 0.16) * z[..., 1])
            h1p = (1 - t) * h1
            h2 = (1 - a) * h1p + a * a2 + 0.2 * z[..., 2]
            arm_ai = rng.random((reps, n_items)) < 0.5
            avail_all = np.ones((reps, n_items), bool)

            def p_of(dd, avail, drv=drv, g=g, flips=flips):
                m, pres = driver_means(dd, avail, drv, g)
                return signflip_p(m, pres, flips)

            lh1, la2, lh2, lh1p = np.abs(h1), np.abs(a2), np.abs(h2), np.abs(h1p)
            # H1 vs A2 (both directions: report power to detect whichever is better)
            p_h1a2 = p_of(lh1 - la2, avail_all)
            p_a2h1 = p_of(la2 - lh1, avail_all)
            # H2 vs H1 within the AI arm; H1' vs H1 within the control arm
            p_h2h1 = p_of(lh1 - lh2, arm_ai)
            # AI effect beyond time: difference of improvements, items in AI arm minus control arm
            imp = np.where(arm_ai, lh1 - lh2, -(lh1 - lh1p))
            p_ai_vs_time = p_of(imp, avail_all)
            # H2 vs A2 within the AI arm
            p_h2a2 = p_of(la2 - lh2, arm_ai)
            out.append(
                {
                    "items": n_items,
                    "sd_ai_rel_h1": sd_a,
                    "time_benefit": t,
                    "adoption": a,
                    "true_mean_scaled_loss": {
                        "H1": float(lh1.mean()),
                        "A2": float(la2.mean()),
                        "H1prime": float(lh1p.mean()),
                        "H2": float(lh2.mean()),
                    },
                    "power_H1_vs_A2_either_way": float(np.mean((p_h1a2 <= 0.025) | (p_a2h1 <= 0.025))),
                    "power_H2_beats_H1": float(np.mean(p_h2h1 <= 0.05)),
                    "power_AI_beyond_time_control": float(np.mean(p_ai_vs_time <= 0.05)),
                    "power_H2_beats_A2": float(np.mean(p_h2a2 <= 0.05)),
                }
            )
    return out


def copy_ai_example():
    """The review's F1 counterexample under the revision 5 outcome-based contrasts."""
    y, h1, a2 = 10.0, 11.0, 16.0
    h2 = a2
    return {
        "outcome": y,
        "H1": h1,
        "A2": a2,
        "H2": h2,
        "old_F1_holds": abs(a2 - h2) < abs(h1 - h2),
        "rev5_H2_minus_H1_loss": abs(h2 - y) - abs(h1 - y),
        "rev5_H2_minus_A2_loss": abs(h2 - y) - abs(a2 - y),
        "rev5_reading": "H2 is worse than H1 by 5 pp and ties A2: no AI-assistance gain, no human gain",
    }


# --------------------------------------------------------------------------- doc 08 annualisation


def annualisation():
    import json

    data = json.loads((ROOT / "docs" / "phase6_7" / "results" / "p6p7_rev4.json").read_text())
    out = {}
    for budget in ("0.01", "0.025"):
        rows = data["p1_1_contracts"][budget]["rows"]
        res = {}
        for s0 in sorted({r["S0"] for r in rows}):
            sub = [r for r in rows if r["S0"] == s0 and r["continuous_best"] == "call_otm_120"]
            if not sub:
                continue
            accts = {}
            for acct in sub[0]["by_account"]:
                losses = [(r["continuous_best_mlg"] - r["by_account"][acct]["mlg"], r["expiry"]) for r in sub]
                accts[acct] = {
                    "mean_horizon_gap": float(np.mean([x for x, _ in losses])),
                    "mean_per_year_gap": float(np.mean([x / t for x, t in losses])),
                    "max_per_year_gap": float(np.max([x / t for x, t in losses])),
                }
            res[str(s0)] = {
                "scenarios": len(sub),
                "expiries": sorted({r["expiry"] for r in sub}),
                "by_account": accts,
            }
        out[budget] = res
    return out


# --------------------------------------------------------------------------- E7-2 null at 16 seasons


def e7_2_final(reps: int):
    """E7-2 under the final protocol (2 burn-in + 16 scored seasons, futility at 8, the revision
    4.1 benchmark set). Summarises the revision 4.1 run and repeats the worst mechanical rows and
    one power row with fresh seeds as an independent check."""
    import json

    from pts.research.e72_gate import Forecaster, simulate
    from pts.research.e72_gate import World as W72

    prev = json.loads((ROOT / "docs" / "phase6_7" / "results" / "p6p7_rev41.json").read_text())
    rows = prev["e7_2_scenarios"] + prev["e7_2_long_history"]
    # Null and mechanical forecasters only: "event" rows carry real information and the "company"
    # oracle knows each name's true effect, so both are power rows, not false-pass checks.
    mech = [r for r in rows if r["class"] not in ("event", "company") and r["scored_seasons"] == 16]
    worst = max(mech, key=lambda r: r["rev41_set"]["skill_pass_after_futility"])
    base = W72(c0=0.85, sd_a=0.10, phi=0.0, sd_b=0.08)
    checks = {
        "fixed haircut 0.80, t3 tails": (replace(base, nu=3.0), Forecaster("fixed", c=0.8)),
        "fixed 0.80, persistent season error phi 0.8": (
            replace(base, sd_a=0.2, phi=0.8),
            Forecaster("fixed", c=0.8),
        ),
        "blend half implied, 40 moves, name effect 0.3": (
            W72(c0=0.85, sd_a=0.2, sd_b=0.3),
            Forecaster("blend", w=0.5, hist_n=40),
        ),
        "informative tau 0.3 q 0.5 (power)": (replace(base, tau=0.3), Forecaster("informative", q=0.5)),
    }
    fresh = {}
    for name, (wld, fc) in checks.items():
        r = simulate(wld, fc, reps=reps, scored=16, seed=_seed("rev5 e72 " + name), hist_set=(8, 20, 40, 80))
        fresh[name] = {
            "skill_pass": r["rev4_skill"],
            "skill_pass_after_futility": r["rev4_skill_after_futility"],
            "futility_stop": r["rev4_futility_stop"],
        }
    return {
        "rev41_mechanical_rows_at_16": len(mech),
        "rev41_max_mechanical_pass_after_futility": worst["rev41_set"]["skill_pass_after_futility"],
        "rev41_worst_row": worst["label"],
        "fresh_seed_checks": fresh,
        "fresh_reps": reps,
    }


# --------------------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--quick", action="store_true", help="base world only, fewer reps (tests)")
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    t0 = time.time()
    reps = 300 if a.quick else a.reps
    worlds = {"base": SENSITIVITY["base"]} if a.quick else SENSITIVITY
    res = {
        "meta": {"reps": reps, "script": "scripts/p6p7_rev5.py", "quick": a.quick},
        "e6_1_counterexample": counterexample(),
        "e6_1_protocol": {k: e6_1_world(w, reps, k) for k, w in worlds.items()},
        "e6_2": e6_2(reps),
        "human_ai_power": human_ai_power(max(500, reps // 2)),
        "human_ai_copy_example": copy_ai_example(),
        "agent_votes_calibrated": calibrated_table(),
        "doc08_annualisation": annualisation(),
    }
    if not a.quick:
        res["e7_2_final_horizon"] = e7_2_final(1000)
    res["meta"]["seconds"] = round(time.time() - t0, 1)
    a.out.write_text(dumps_strict(res, indent=1) + "\n")
    print(f"wrote {a.out} in {res['meta']['seconds']} s")


if __name__ == "__main__":
    main()
