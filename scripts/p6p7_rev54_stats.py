"""Phase 6/7 revision 5.4: E6-1 / E6-2 statistics without the symmetry assumption.

Offline, synthetic, no data and no journal. Writes docs/phase6_7/results/p6p7_rev54_stats.json.

1. Reproduces the review's two counterexamples exactly (by enumeration, not simulation):
   the skewed-loss E6-1 journal and the linked-call E6-2 journal, under the revision 5 tests and
   the revision 5.4 bounded tests.
2. Simulates false-pass rates and power of three E6-1 tests (driver sign-flip, Hoeffding, betting),
   each with the futility interim at two thirds of the cards, at 36, 72 and 96 cards, in worlds that
   are symmetric, skewed, heavy-tailed, correlated within drivers and correlated across drivers.
3. Simulates E6-2 (revision 5 McNemar on calls against the driver-level bounded test).
4. Recomputes the human-AI power under the actual design: three familiarity strata, 1:1 assignment
   in permuted blocks of 4 within each stratum, tested by re-randomisation over that design.

Every number is labelled as one of: "guaranteed" (follows from a stated assumption by a proof in
pts.research.e6_bounded), "assumption" (needs a property the data may lack) or "empirical" (a
simulation of the stated worlds, with its Monte Carlo standard error).

    uv run python scripts/p6p7_rev54_stats.py [--reps 2000]
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import p6p7_rev5 as rev5  # noqa: E402

from pts.research import e6_bounded as eb  # noqa: E402
from pts.research import e61_eval as ev  # noqa: E402

OUT = ROOT / "docs" / "phase6_7" / "results" / "p6p7_rev54_stats.json"
METHODS = ("signflip", "hoeffding", "betting")


def _seed(s: str) -> int:
    return int(hashlib.sha256(("rev54" + s).encode()).hexdigest()[:8], 16)


def _pass(method, f, b, s, drv):
    if method == "signflip":
        return ev.protocol_pass(f, b, s, drv)
    return eb.protocol_pass_bounded(f, b, s, drv, method=method)


# --------------------------------------------------------------------------- 1. counterexamples


def e61_counterexample():
    """Review's journal: forecast 10, BA 19, other rules 20..23 (pp); per driver Y = 14 w.p. 0.9 and
    19 otherwise, the same Y on its three cards. E|10 - Y| = 4.5 = E|19 - Y|, so the forecast is no
    better than BA. Exact pass probability: the verdict depends only on how many rare drivers fall
    in the interim part and in the rest, so each (k1, k2) is evaluated once and weighted."""
    out = {}
    for g in (12, 24, 32):
        n = 3 * g
        k_int = eb.interim_cards(n) // 3
        drv = np.repeat(np.arange(g), 3)
        res = {m: 0.0 for m in METHODS}
        nopath = {}
        for k1 in range(k_int + 1):
            for k2 in range(g - k_int + 1):
                rare = np.zeros(g, bool)
                rare[:k1] = True
                rare[k_int : k_int + k2] = True
                y = np.where(rare[drv], 19.0, 14.0)[None]
                b = np.arange(19.0, 24.0)[:, None, None] - y
                f = 10.0 - y
                s = np.full_like(f, 5.0)
                w = math.comb(k_int, k1) * math.comb(g - k_int, k2) * 0.1 ** (k1 + k2) * 0.9 ** (g - k1 - k2)
                for m in METHODS:
                    ok = bool(_pass(m, f, b, s, drv)[0])
                    res[m] += w * ok
                    if k1 == k2 == 0:
                        nopath[m] = ok
        out[f"{n} cards"] = {
            "true_expected_differential_vs_BA": 0.0,
            "exact_false_pass": {m: round(res[m], 6) for m in METHODS},
            "no_rare_outcome_path_passes": nopath,
            "probability_of_no_rare_outcome": round(0.9**g, 6),
            "label": "exact enumeration of the stated world",
        }
    return out


def e62_counterexample():
    """Review's journal: 7 drivers of 3 perfectly linked calls; outcome side a fair coin per driver;
    forecast +1, BA 0, other rules -1 (equally good in expectation). Exact over all 2**7 patterns."""
    driver = np.repeat(np.arange(7), 3)
    ys = np.array(list(itertools.product([-1.0, 1.0], repeat=7)))[:, driver]
    b = np.array([0.0, -1.0, -1.0, -1.0, -1.0])[:, None, None] - ys
    f = 1 - ys
    one = np.ones_like(ys)
    rev5_ok, n = ev.e62_numeric_pass(f, b, driver, margin=0.25, scale=one)
    out = {"calls": int(n[0]), "drivers": 7, "nominal_alpha": 0.05, "rev5_mcnemar": float(rev5_ok.mean())}
    for m in ("hoeffding", "betting"):
        ok, _ = eb.e62_bounded_pass(f, b, driver, margin=0.25, scale=one, method=m)
        out[f"rev54_{m}"] = float(ok.mean())
    out["label"] = "exact enumeration of the stated world"
    return out


# --------------------------------------------------------------------------- 2. E6-1 simulations


def skewed_world(g: int, reps: int, rng, *, p_rare=0.1, shift=0.0, common=0.0):
    """Null (shift 0) or informed (shift > 0, in pp) skewed journals. Per driver a rare state with
    probability ``p_rare`` (0.1) moves the outcome so that, before the shift, the forecast and BA have
    equal expected absolute loss on every card. ``common`` > 0 makes the rare state
    shared across drivers (a latent factor): a breach of independence across drivers."""
    n = 3 * g
    drv = np.repeat(np.arange(g), 3)
    if common > 0:
        z = math.sqrt(common) * rng.standard_normal((reps, 1)) + math.sqrt(1 - common) * rng.standard_normal(
            (reps, g)
        )
        from scipy.stats import norm

        rare = z > norm.ppf(1 - p_rare)
    else:
        rare = rng.random((reps, g)) < p_rare
    # Forecast 10, BA 19, rules 20..23; outcome 14 normally, r = 22 in the rare state. For any
    # r >= 19, (1-p)*4 + p*(r-10) = (1-p)*5 + p*(r-19) holds exactly when p = 0.1: equal expected
    # loss against BA, every other rule worse. Outcome noise (SD 0.5) stays inside the linear parts.
    r = 22.0
    y = np.where(rare[:, drv], r, 14.0) + 0.5 * rng.standard_normal((reps, n))
    f = 10.0 + shift - y
    b = np.arange(19.0, 24.0)[:, None, None] - y[None]
    s = np.full((reps, n), 5.0)
    return f, b, s, drv


def world_null_power(w, reps, label):
    """Symmetric-family worlds from revision 5 (normal or t errors, driver correlation): the worst
    null forecaster's pass rate and informed forecasters' power for each method."""
    rng = np.random.default_rng(_seed(label))
    d = rev5.draw(w, reps, rng)
    nulls, informed = rev5.forecasters(d, w, rng, reps)
    row = {"world": label, "cards": w.n_drivers * w.per_driver}
    for m in METHODS:
        worst = max(float(np.mean(_pass(m, f, d["bench"], d["scale"], d["driver"]))) for f in nulls.values())
        row[f"{m}_worst_null"] = round(worst, 4)
        for k, f in informed.items():
            row[f"{m}_power_{k.split()[-1]}"] = round(
                float(np.mean(_pass(m, f, d["bench"], d["scale"], d["driver"]))), 4
            )
    return row


def skewed_rows(reps):
    rows = []
    for g in (12, 24, 32):
        for label, kw in (
            ("skewed null, independent drivers", {}),
            ("skewed null, common factor 0.5 across drivers", {"common": 0.5}),
            ("skewed, forecast 1 pp better", {"shift": 1.0}),
            ("skewed, forecast 2 pp better", {"shift": 2.0}),
        ):
            rng = np.random.default_rng(_seed(f"{label}{g}"))
            f, b, s, drv = skewed_world(g, reps, rng, **kw)
            row = {"world": label, "cards": 3 * g}
            for m in METHODS:
                row[m] = round(float(np.mean(_pass(m, f, b, s, drv))), 4)
            rows.append(row)
    return rows


def symmetric_rows(reps):
    base = rev5.World()
    worlds = {}
    for g in (12, 24, 32):
        worlds[f"base, {3 * g} cards"] = replace(base, n_drivers=g)
        worlds[f"t4 tails, {3 * g} cards"] = replace(base, n_drivers=g, tails_df=4.0)
        worlds[f"within-driver correlation 0.8, {3 * g} cards"] = replace(base, n_drivers=g, driver_rho=0.8)
    for g in (64, 100):  # how large a journal the bounded tests need
        worlds[f"base, {3 * g} cards"] = replace(base, n_drivers=g)
    return [world_null_power(w, reps, k) for k, w in worlds.items()]


# --------------------------------------------------------------------------- 3. E6-2 simulation


def e62_rows(reps):
    rows = []
    for g, per in ((15, 4), (24, 3), (32, 3)):
        w = rev5.World(n_drivers=g, per_driver=per, driver_rho=0.6)
        rng = np.random.default_rng(_seed(f"e62{g}"))
        d = rev5.draw(w, reps, rng)
        nulls, informed = rev5.forecasters(d, w, rng, reps)
        row = {"cards": g * per, "drivers": g, "within_driver_rho": 0.6}
        for meth in ("rev5_mcnemar", "hoeffding", "betting"):

            def run(f, meth=meth, d=d):
                if meth == "rev5_mcnemar":
                    return ev.e62_numeric_pass(f, d["bench"], d["driver"], margin=0.25, scale=d["scale"])[0]
                return eb.e62_bounded_pass(
                    f, d["bench"], d["driver"], margin=0.25, scale=d["scale"], method=meth
                )[0]

            row[f"{meth}_worst_null"] = round(max(float(np.mean(run(f))) for f in nulls.values()), 4)
            row[f"{meth}_power_q0.5"] = round(float(np.mean(run(informed["informed q=0.5"]))), 4)
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- 4. human-AI power


def human_ai(reps, n_draws=499):
    """Same item model as revision 5 (scripts/p6p7_rev5.py human_ai_power), with the actual design:
    familiarity strata (familiar, adjacent, unfamiliar in equal shares, in random order of sealing),
    1:1 in permuted blocks of 4 within each stratum, tested by re-randomisation. The AI's error SD
    differs by stratum (1.2 / 1.0 / 0.85 times Brian's), so the AI helps most where he knows least."""
    out = []
    rng = np.random.default_rng(_seed("hai"))
    for n_items in (36, 72, 144):
        g = n_items // 3
        drv = np.arange(n_items) % g
        strata = rng.integers(0, 3, n_items)
        sd_a = np.array([1.2, 1.0, 0.85])[strata]
        for t, a in ((0.1, 0.5), (0.0, 0.5), (0.1, 0.3)):
            dshock = rng.standard_normal((reps, g, 3))[:, drv, :]
            e = rng.standard_normal((reps, n_items, 3))
            z = math.sqrt(0.3) * dshock + math.sqrt(0.7) * e
            h1 = z[..., 0]
            a2 = sd_a * (0.4 * z[..., 0] + math.sqrt(1 - 0.16) * z[..., 1])
            h1p = (1 - t) * h1
            h2 = (1 - a) * h1p + a * a2 + 0.2 * z[..., 2]
            lh1, la2, lh2, lh1p = map(np.abs, (h1, a2, h2, h1p))
            arms = np.stack([eb.block_assign(strata, rng) for _ in range(reps)])
            imp = np.where(arms, lh1 - lh2, lh1 - lh1p)
            p_design = eb.rerandomization_p(imp, arms, strata, rng, n_draws=n_draws)
            # The revision 5 calculation: independent coin per item, sign-flip over drivers on the
            # mixed vector. Kept for comparison only.
            coin = rng.random((reps, n_items)) < 0.5
            mixed = np.where(coin, lh1 - lh2, -(lh1 - lh1p))
            m, pres = ev.driver_means(mixed, np.ones_like(coin), drv, g)
            fl = ev._flips(g) if g <= 16 else ev._flips(g, max_exact=0, n_random=4096, seed=1)
            p_old = ev.signflip_p(m, pres, fl)
            # Null check of the design test: H2 drawn from the same law as H1' (no AI effect).
            imp0 = np.where(arms, lh1 - lh1p, lh1 - lh1p)
            p_null = eb.rerandomization_p(imp0, arms, strata, rng, n_draws=n_draws)
            out.append(
                {
                    "items": n_items,
                    "time_benefit": t,
                    "adoption": a,
                    "power_AI_beyond_time_design_test": round(float(np.mean(p_design <= 0.05)), 4),
                    "power_AI_beyond_time_rev5_calc": round(float(np.mean(p_old <= 0.05)), 4),
                    "false_pass_design_test_no_effect": round(float(np.mean(p_null <= 0.05)), 4),
                    "true_mean_loss": {
                        "H1": round(float(lh1.mean()), 3),
                        "H1prime": round(float(lh1p.mean()), 3),
                        "H2": round(float(lh2.mean()), 3),
                        "A2": round(float(la2.mean()), 3),
                    },
                }
            )
    return out


def mc_se(p, reps):
    return math.sqrt(max(p * (1 - p), 1e-12) / reps)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reps", type=int, default=2000)
    ap.add_argument("--hai-reps", type=int, default=600)
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args(argv)
    res = {
        "labels": {
            "guaranteed": "follows by proof from independence across drivers and bounds fixed at sealing",
            "assumption": "the sign-flip test needs each driver's mean differential to be symmetric about 0",
            "empirical": "simulation of the stated worlds; Monte Carlo SE about sqrt(p(1-p)/reps)",
        },
        "interim": "two thirds of the planned cards (24 of 36, 48 of 72, 64 of 96), futility only",
        "e61_counterexample": e61_counterexample(),
        "e62_counterexample": e62_counterexample(),
    }
    print(json.dumps(res["e61_counterexample"], indent=1))
    print(json.dumps(res["e62_counterexample"], indent=1))
    res["reps"] = a.reps
    res["e61_skewed"] = skewed_rows(a.reps)
    for r in res["e61_skewed"]:
        print(r)
    res["e61_symmetric_family"] = symmetric_rows(a.reps)
    for r in res["e61_symmetric_family"]:
        print(r)
    res["e62"] = e62_rows(a.reps)
    for r in res["e62"]:
        print(r)
    res["human_ai_reps"] = a.hai_reps
    res["human_ai"] = human_ai(a.hai_reps)
    for r in res["human_ai"]:
        print(r)
    res["mc_se_at_5pct"] = round(mc_se(0.05, a.reps), 4)
    res["world_defaults"] = asdict(rev5.World())
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, indent=1) + "\n")
    print("wrote", a.out)


if __name__ == "__main__":
    main()
