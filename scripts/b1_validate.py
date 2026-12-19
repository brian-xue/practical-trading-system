"""Independent Monte Carlo validation of the locked B-1 decision rule (draft rev 3.1).

Pre-registered design: docs/prereg/B1_VALIDATION_DESIGN.md. Every replication builds a synthetic
world, runs the production pipeline (run_b1a, run_b1b, run_b1b_return, decide) with the locked
configuration, and records the outcomes and every p the rule variants use. No real filing, price,
return or volatility is read.

    uv run python scripts/b1_validate.py calibrate            # effect-size calibration (own seeds)
    uv run python scripts/b1_validate.py run [--only NAME]    # all pre-registered scenarios
    uv run python scripts/b1_validate.py summarize            # tables, CIs, acceptance checks
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

import b1_run as R  # noqa: E402

from pts.evaluate import holm  # noqa: E402
from pts.text import b1_eval as be  # noqa: E402
from pts.text import b1_features as bf  # noqa: E402
from pts.text import b1_pipeline as bp  # noqa: E402
from pts.text import b1_synthetic as bs  # noqa: E402

OUT = ROOT / "reports" / "b1" / "validation"
CALIB = OUT / "calibration.json"
BULK_DRAWS = 1999
PROD_DRAWS = 10000
CALIB_BASE = 9_000_000
SEED_BASE = 10_000_000

# Scenario knobs. a: B-1a world, b: B-1b world. Effects are targets on the estimands (mean monthly
# partial IC for B-1a, beta_x for B-1b), turned into generator parameters by the calibration.
STRONG_A = {"issuer_sd": 0.02, "issuer_signal_sd": 0.08}
STRONG_B = {"firm_mean_sd": 0.6, "feature_issuer_sd": 0.3}
SCENARIOS: dict[str, dict] = {
    "S0_baseline_null": {"k": 0, "reps": 1000, "ic": 0.0, "beta": 0.0},
    "S1_partial_b1a_effect": {"k": 1, "reps": 400, "ic": 0.02, "beta": 0.0},
    "S2_partial_b1b_effect": {"k": 2, "reps": 400, "ic": 0.0, "beta": 0.10},
    "S3_weak_issuer_null": {
        "k": 3,
        "reps": 300,
        "ic": 0.0,
        "beta": 0.0,
        "a": {"issuer_sd": 0.0},
        "b": {"firm_mean_sd": 0.15},
    },
    "S4_strong_issuer_null": {"k": 4, "reps": 300, "ic": 0.0, "beta": 0.0, "a": STRONG_A, "b": STRONG_B},
    "S5_industry_null": {
        "k": 5,
        "reps": 300,
        "ic": 0.0,
        "beta": 0.0,
        "a": {"industry_sd": 0.03, "industry_signal_sd": 0.05},
        "b": {"industry_sd": 0.04, "feature_industry_sd": 0.2},
    },
    "S6_timevarying_vol_null": {
        "k": 6,
        "reps": 300,
        "ic": 0.0,
        "beta": 0.0,
        "a": {"vol_regime": True},
        "b": {"mkt_sd": 0.12},
    },
    "S7_unbalanced_null": {"k": 7, "reps": 300, "ic": 0.0, "beta": 0.0, "unbalanced": True},
    "S8_correlated_null": {"k": 8, "reps": 300, "ic": 0.0, "beta": 0.0, "link_rho": -0.5},
    "S9_correlated_partial_b1b": {"k": 9, "reps": 300, "ic": 0.0, "beta": 0.10, "link_rho": -0.5},
    "P1_b1a_ic_0.005": {"k": 10, "reps": 200, "n_firms": 450, "ic": 0.005, "beta": 0.0},
    "P2_b1a_ic_0.010": {"k": 11, "reps": 200, "n_firms": 450, "ic": 0.010, "beta": 0.0},
    "P3_b1a_ic_0.015": {"k": 12, "reps": 200, "n_firms": 450, "ic": 0.015, "beta": 0.0},
    "P4_b1a_ic_0.030": {"k": 13, "reps": 200, "n_firms": 450, "ic": 0.030, "beta": 0.0},
    "P5_b1b_beta_0.05": {"k": 14, "reps": 200, "n_firms": 450, "ic": 0.0, "beta": 0.05},
    "P6_b1b_beta_0.15": {"k": 15, "reps": 200, "n_firms": 450, "ic": 0.0, "beta": 0.15},
    "T1_lower_boundary": {"k": 16, "reps": 300, "ic": -0.02, "beta": -0.10},
    "T2_beyond_lower_boundary": {"k": 17, "reps": 300, "ic": -0.025, "beta": -0.125},
    "T3_lower_boundary_strong_issuer": {
        "k": 18,
        "reps": 300,
        "ic": -0.02,
        "beta": -0.10,
        "a": STRONG_A,
        "b": STRONG_B,
    },
    "D0_baseline_null_10000_draws": {"k": 0, "reps": 200, "ic": 0.0, "beta": 0.0, "draws": PROD_DRAWS},
}


def rep_seed(k: int, i: int) -> int:
    return SEED_BASE + 1_000_000 * k + 1000 * i


def locked_cfg() -> dict:
    return R.synthetic_cfg(R.load_config())


def cfg_sha() -> str:
    return hashlib.sha256((ROOT / "configs/experiments/b1_primary.yaml").read_bytes()).hexdigest()


def load_calibration() -> dict:
    return json.loads(CALIB.read_text())


def gamma_for(ic: float, cal: dict) -> float:
    return ic / cal["b1a_ic_per_gamma"]


def effect_for(beta: float, cal: dict) -> float:
    """Invert the calibrated beta(effect) curve (odd, monotone) by linear interpolation."""
    if beta == 0:
        return 0.0
    e = np.array([0.0, *cal["b1b_effect_grid"]])
    b = np.array([0.0, *cal["b1b_beta_mean"]])
    return float(math.copysign(np.interp(abs(beta), b, e), beta))


def build_world(seed: int, gamma: float, effect: float, spec: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    a = dict(spec.get("a", {}))
    b = dict(spec.get("b", {}))
    nf = int(spec.get("n_firms", 300))
    fk = {k: a.pop(k) for k in ("issuer_signal_sd", "industry_signal_sd") if k in a}
    f, dates = bs.b1a_filings(seed, n_firms=nf, **fk)
    sig = bf.monthly_signal(f, dates, "cosine_nostop")
    panel = bs.b1a_returns(seed, sig, gamma, n_firms=nf, **a).merge(
        sig[["date", "cik", "signal", "fresh"]].rename(columns={"signal": "sim_rank"}),
        on=["date", "cik"],
        how="left",
    )
    panel["rf_new_share_rank_reversed"] = np.random.default_rng(seed + 9).uniform(-0.5, 0.5, len(panel))
    link = None
    if spec.get("link_rho"):
        k10 = f[(f["base_form"] == "10-K") & ~f["is_amendment"]].dropna(subset=["cosine_nostop"])
        z = (k10["cosine_nostop"] - k10["cosine_nostop"].mean()) / k10["cosine_nostop"].std()
        # the 10-K accession of year y in the B-1a world is "cik-y-0", as in the B-1b world
        link = pd.Series(z.to_numpy(), index=k10["accession"].to_numpy())
        b["link"], b["link_rho"] = link, spec["link_rho"]
    if spec.get("unbalanced"):
        b["gone_frac"] = 0.15
    mode = "positive" if effect else "zero"
    ff, ret = bs.b1b_world(seed + 100, mode, n_firms=nf, effect=effect, **b)
    ev = bf.b1b_events(ff)
    ev = ev[ev["origin"] >= "2017-01-01"]
    if spec.get("unbalanced"):
        u = np.random.default_rng([seed, 14])
        ciks = panel["cik"].unique()
        n_d = panel["date"].nunique()
        entry = np.where(u.random(len(ciks)) < 0.3, u.integers(1, 30, len(ciks)), 0)
        exit_ = np.where(u.random(len(ciks)) < 0.3, u.integers(30, n_d, len(ciks)), n_d)
        di = panel["date"].rank(method="dense").astype(int) - 1
        e = panel["cik"].map(dict(zip(ciks, entry, strict=True)))
        x = panel["cik"].map(dict(zip(ciks, exit_, strict=True)))
        panel = panel[(di >= e) & (di < x)].copy()
        panel.loc[u.random(len(panel)) < 0.10, "sim_rank"] = np.nan
        ev = ev.copy()
        ev.loc[u.random(len(ev)) < 0.10, "x"] = np.nan
    ev = be.vol_targets(ret, ev, 63, ret.index[-1])
    return panel, ev


def _f(x):
    return None if x is None or (isinstance(x, float) and not math.isfinite(x)) else float(x)


def one_rep(job: tuple) -> dict:
    name, i, seed, gamma, effect, spec, draws = job
    cfg = locked_cfg()
    panel, ev = build_world(seed, gamma, effect, spec)
    a = bp.run_b1a(panel, cfg, draws, seed + 500)
    b = bp.run_b1b(ev, cfg, draws, seed + 600)
    r = bp.run_b1b_return(panel, cfg)
    d = bp.decide(a, b, r, cfg)
    reg = b["regression"]
    return {
        "scenario": name,
        "i": i,
        "seed": seed,
        "draws": draws,
        "a": {
            "outcome": d["B-1a"]["outcome"],
            "ic": _f(a["partial_ic"]["mean"]),
            "t": _f(a["partial_ic"]["t"]),
            "net_mean": _f((a.get("economics") or {}).get("net_mean")),
            "p": {
                "analytic": _f(a["partial_ic"]["p"]),
                "bootstrap": _f(a["bootstrap"]["p"]),
                "pooled_cluster": _f(be.cluster_p(a.get("issuer_cluster_t"))),
                "twoway": _f(a["issuer_twoway"]["p"]),
            },
            "se": {
                "nw": _f(a["partial_ic"]["se"]),
                "boot": _f(a["bootstrap"].get("se")),
                "twoway": _f(a["issuer_twoway"].get("se_twoway")),
            },
            "tost_robust": bool(a["tost"]["equivalent"]),
            "tost_nw": bool(a["tost_newey_west_only"]["equivalent"]),
        },
        "b": {
            "outcome": d["B-1b"]["outcome"],
            "beta": _f(reg["beta_x"]),
            "t": _f(reg["t"]),
            "p": {
                "analytic": _f(reg["p"]),
                "bootstrap": _f(b["bootstrap"]["p"]),
                "cluster": _f(be.cluster_p(reg.get("t_issuer"))),
            },
            "se": {
                "dk": _f(reg["se_dk"]),
                "boot": _f(b["bootstrap"].get("se")),
                "issuer": _f(reg["se_issuer"]),
            },
            "tost_robust": bool(b["tost"]["equivalent"]),
            "tost_dk": bool(b["tost_driscoll_kraay_only"]["equivalent"]),
            "events": int(reg["n"]),
        },
        "secondary_pass": d["secondary_pass"],
        "missing_p": d["missing_p"],
    }


def _pool(jobs: list, workers: int):
    if workers == 1:
        yield from map(one_rep, jobs)
        return
    with ProcessPoolExecutor(max_workers=workers) as ex:
        yield from ex.map(one_rep, jobs, chunksize=2)


# ----------------------------------------------------------------------------- calibration


def _calib_b1a(seed: int) -> float:
    f, dates = bs.b1a_filings(seed)
    sig = bf.monthly_signal(f, dates, "cosine_nostop")
    p = bs.b1a_returns(seed, sig, 0.01).merge(
        sig[["date", "cik", "signal"]].rename(columns={"signal": "sim_rank"}), on=["date", "cik"], how="left"
    )
    return float(be.partial_ic(p, "sim_rank", "label", R.SYN_PRICE, R.SYN_FUND).mean())


def _calib_b1b(job: tuple[int, float]) -> float:
    seed, eff = job
    ff, ret = bs.b1b_world(seed, "positive", effect=eff)
    ev = bf.b1b_events(ff)
    ev = be.vol_targets(ret, ev[ev["origin"] >= "2017-01-01"], 63, ret.index[-1])
    return float(be.b1b_regression(ev[ev["eligible"].fillna(False).astype(bool)], 4)["beta_x"])


def calibrate(workers: int) -> dict:
    t0 = time.time()
    seeds_a = [CALIB_BASE + 1000 * i for i in range(40)]
    grid = [0.005, 0.01, 0.02, 0.035, 0.05]
    jobs_b = [(CALIB_BASE + 500_000 + 1000 * i, e) for e in grid for i in range(40)]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        ics = list(ex.map(_calib_b1a, seeds_a))
        betas = list(ex.map(_calib_b1b, jobs_b, chunksize=4))
    bm = [float(np.mean(betas[j * 40 : (j + 1) * 40])) for j in range(len(grid))]
    bse = [float(np.std(betas[j * 40 : (j + 1) * 40], ddof=1) / math.sqrt(40)) for j in range(len(grid))]
    out = {
        "seeds_b1a": [seeds_a[0], seeds_a[-1]],
        "seeds_b1b": [jobs_b[0][0], jobs_b[39][0]],
        "b1a_gamma": 0.01,
        "b1a_mean_ic": float(np.mean(ics)),
        "b1a_mean_ic_se": float(np.std(ics, ddof=1) / math.sqrt(len(ics))),
        "b1a_ic_per_gamma": float(np.mean(ics)) / 0.01,
        "b1b_effect_grid": grid,
        "b1b_beta_mean": bm,
        "b1b_beta_se": bse,
        "seconds": round(time.time() - t0, 1),
        "note": "calibration seeds are disjoint from all validation and earlier seeds; no inference is used",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    CALIB.write_text(json.dumps(out, indent=1))
    return out


# ----------------------------------------------------------------------------- run


def run(only: list[str] | None, workers: int, limit: int | None) -> None:
    cal = load_calibration()
    raw = OUT / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    for name, spec in SCENARIOS.items():
        if only and name not in only:
            continue
        path = raw / f"{name}.jsonl"
        done = set()
        if path.exists():
            done = {json.loads(line)["i"] for line in path.read_text().splitlines() if line.strip()}
        n = spec["reps"] if limit is None else min(limit, spec["reps"])
        g, e = gamma_for(spec["ic"], cal), effect_for(spec["beta"], cal)
        jobs = [
            (name, i, rep_seed(spec["k"], i), g, e, spec, spec.get("draws", BULK_DRAWS))
            for i in range(n)
            if i not in done
        ]
        t0 = time.time()
        print(f"{name}: {len(jobs)} to run (gamma {g:.5f}, effect {e:.4f})", flush=True)
        with path.open("a") as fh:
            for j, row in enumerate(_pool(jobs, workers), 1):
                fh.write(json.dumps(row) + "\n")
                fh.flush()
                if j % 50 == 0:
                    print(f"  {name} {j}/{len(jobs)} {time.time() - t0:.0f}s", flush=True)
        print(f"  {name} done in {time.time() - t0:.0f}s", flush=True)


# ----------------------------------------------------------------------------- summarize

SUPPORT = {"supported_small", "supported_meaningful", "eligible_prospective"}
RULES = {
    "analytic_only": {"a": ("analytic",), "b": ("analytic",)},
    "rev2_analytic_bootstrap": {"a": ("analytic", "bootstrap"), "b": ("analytic", "bootstrap")},
    "rev3_pooled_cluster": {
        "a": ("analytic", "bootstrap", "pooled_cluster"),
        "b": ("analytic", "bootstrap", "cluster"),
    },
    "rev3_1_locked": {"a": ("analytic", "bootstrap", "twoway"), "b": ("analytic", "bootstrap", "cluster")},
}


def cp_ci(x: int, n: int) -> list[float]:
    from scipy.stats import beta

    lo = 0.0 if x == 0 else float(beta.ppf(0.025, x, n - x + 1))
    hi = 1.0 if x == n else float(beta.ppf(0.975, x + 1, n - x))
    return [round(lo, 4), round(hi, 4)]


def rate(x: int, n: int) -> dict:
    return {"count": x, "n": n, "rate": round(x / n, 4) if n else None, "ci95": cp_ci(x, n) if n else None}


def rule_pass(row: dict, hyp: str, rule: str) -> bool:
    """The t >= 1 gate and Holm over {B-1a, B-1b} applied to each kind of p, as in decide()."""
    if (row[hyp]["t"] or -9) < 1.0:
        return False
    for ka, kb in zip(RULES[rule]["a"], RULES[rule]["b"], strict=True):
        fam = {"a": row["a"]["p"][ka], "b": row["b"]["p"][kb]}
        full, _ = be.family_p(fam, ["a", "b"])
        if holm(full)[hyp] >= 0.05:
            return False
    return True


def summarize() -> dict:
    cal = load_calibration()
    res: dict = {"config_sha256": cfg_sha(), "calibration": cal, "scenarios": {}}
    rows_all = {}
    for name, spec in SCENARIOS.items():
        path = OUT / "raw" / f"{name}.jsonl"
        if not path.exists():
            continue
        rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
        rows = sorted({r["i"]: r for r in rows}.values(), key=lambda r: r["i"])
        rows_all[name] = rows
        n = len(rows)
        s: dict = {"planned": spec["reps"], "n": n, "target_ic": spec["ic"], "target_beta": spec["beta"]}
        s["achieved"] = {
            "b1a_mean_ic": round(float(np.nanmean([r["a"]["ic"] for r in rows])), 5),
            "b1a_mean_net_monthly": round(float(np.nanmean([r["a"]["net_mean"] or np.nan for r in rows])), 6),
            "b1b_mean_beta": round(float(np.nanmean([r["b"]["beta"] for r in rows])), 4),
            "b1a_sd_t": round(float(np.nanstd([r["a"]["t"] for r in rows], ddof=1)), 3),
            "b1b_sd_t": round(float(np.nanstd([r["b"]["t"] for r in rows], ddof=1)), 3),
        }
        for hyp, key in (("a", "B-1a"), ("b", "B-1b")):
            oc = pd.Series([r[hyp]["outcome"] for r in rows]).value_counts().to_dict()
            sup = sum(r[hyp]["outcome"] in SUPPORT for r in rows)
            s[key] = {
                "outcomes": {k: rate(v, n) for k, v in oc.items()},
                "statistical_support": rate(sup, n),
                "economic_threshold": rate(
                    sum(r[hyp]["outcome"] in ("supported_meaningful", "eligible_prospective") for r in rows),
                    n,
                ),
                "eligible_prospective": rate(
                    sum(r[hyp]["outcome"] == "eligible_prospective" for r in rows), n
                ),
                "inconclusive": rate(sum(r[hyp]["outcome"] == "inconclusive" for r in rows), n),
                "stop_equivalent": rate(sum(r[hyp]["outcome"] == "stop_equivalent" for r in rows), n),
                "stop_any": rate(sum(r[hyp]["outcome"].startswith("stop") for r in rows), n),
                "tost_naive_equivalent_and_t_below_1": rate(
                    sum(
                        r[hyp]["tost_nw" if hyp == "a" else "tost_dk"] and (r[hyp]["t"] or 9) < 1
                        for r in rows
                    ),
                    n,
                ),
                "rules": {rule: rate(sum(rule_pass(r, hyp, rule) for r in rows), n) for rule in RULES},
            }
        s["family_any_support"] = rate(
            sum(r["a"]["outcome"] in SUPPORT or r["b"]["outcome"] in SUPPORT for r in rows), n
        )
        s["family_rules"] = {
            rule: rate(sum(rule_pass(r, "a", rule) or rule_pass(r, "b", rule) for r in rows), n)
            for rule in RULES
        }
        s["missing_p_reps"] = sum(any(v for v in r["missing_p"].values()) for r in rows)
        res["scenarios"][name] = s
    if "D0_baseline_null_10000_draws" in rows_all and "S0_baseline_null" in rows_all:
        base = {r["i"]: r for r in rows_all["S0_baseline_null"]}
        pairs = [(base[r["i"]], r) for r in rows_all["D0_baseline_null_10000_draws"] if r["i"] in base]
        agree = sum(
            x["a"]["outcome"] == y["a"]["outcome"] and x["b"]["outcome"] == y["b"]["outcome"]
            for x, y in pairs
        )
        res["draw_count_check"] = {
            "pairs": len(pairs),
            "both_outcomes_agree": rate(agree, len(pairs)) if pairs else None,
            "family_1999": rate(
                sum(x["a"]["outcome"] in SUPPORT or x["b"]["outcome"] in SUPPORT for x, _ in pairs),
                len(pairs),
            ),
            "family_10000": rate(
                sum(y["a"]["outcome"] in SUPPORT or y["b"]["outcome"] in SUPPORT for _, y in pairs),
                len(pairs),
            ),
            "max_abs_bootstrap_p_diff": round(
                max(
                    max(
                        abs(x["a"]["p"]["bootstrap"] - y["a"]["p"]["bootstrap"]),
                        abs(x["b"]["p"]["bootstrap"] - y["b"]["p"]["bootstrap"]),
                    )
                    for x, y in pairs
                ),
                4,
            )
            if pairs
            else None,
        }
    res["acceptance"] = acceptance(res)
    (OUT / "summary.json").write_text(json.dumps(res, indent=1))
    return res


def acceptance(res: dict) -> dict:
    """Pre-registered criteria (B1_VALIDATION_DESIGN.md section 5)."""
    sc = res["scenarios"]
    out = {}

    def lower_ok(r: dict) -> bool:
        return r["ci95"][0] <= 0.05

    if "S0_baseline_null" in sc:
        s = sc["S0_baseline_null"]
        out["A1_baseline_fwer"] = {
            "pass": lower_ok(s["family_any_support"]) and s["family_any_support"]["rate"] <= 0.065,
            **s["family_any_support"],
        }
        out["A2_baseline_each"] = {
            "pass": all(lower_ok(s[h]["statistical_support"]) for h in ("B-1a", "B-1b")),
            "B-1a": s["B-1a"]["statistical_support"],
            "B-1b": s["B-1b"]["statistical_support"],
        }
    part = {
        "S1_partial_b1a_effect": "B-1b",
        "S2_partial_b1b_effect": "B-1a",
        "S9_correlated_partial_b1b": "B-1a",
    }
    out["A3_partial_nulls"] = {
        n: {
            "true_null": h,
            **sc[n][h]["statistical_support"],
            "pass": lower_ok(sc[n][h]["statistical_support"]),
        }
        for n, h in part.items()
        if n in sc
    }
    alt = [n for n in sc if n[:2] in ("S3", "S4", "S5", "S6", "S7", "S8")]
    out["A4_alternative_dependence"] = {
        n: {
            **sc[n]["family_any_support"],
            "pass": lower_ok(sc[n]["family_any_support"]),
            "caution": sc[n]["family_any_support"]["rate"] > 0.08,
        }
        for n in alt
    }
    eq = {}
    for n in (
        "S1_partial_b1a_effect",
        "T1_lower_boundary",
        "T2_beyond_lower_boundary",
        "T3_lower_boundary_strong_issuer",
    ):
        if n in sc:
            hyps = ["B-1a"] if n.startswith("S1") else ["B-1a", "B-1b"]
            for h in hyps:
                r = sc[n][h]["stop_equivalent"]
                eq[f"{n}:{h}"] = {**r, "pass": lower_ok(r)}
    if "S2_partial_b1b_effect" in sc:
        r = sc["S2_partial_b1b_effect"]["B-1b"]["stop_equivalent"]
        eq["S2_partial_b1b_effect:B-1b"] = {**r, "pass": lower_ok(r)}
    out["A5_false_equivalence"] = eq
    if "draw_count_check" in res and res["draw_count_check"]["pairs"]:
        d = res["draw_count_check"]
        out["A6_draw_count"] = {
            "pass": d["both_outcomes_agree"]["rate"] >= 0.98
            and abs(d["family_1999"]["rate"] - d["family_10000"]["rate"]) <= 0.01,
            **d,
        }
    flat = [v["pass"] for k, v in out.items() if isinstance(v, dict) and "pass" in v]
    for k in ("A3_partial_nulls", "A4_alternative_dependence", "A5_false_equivalence"):
        flat += [v["pass"] for v in out.get(k, {}).values()]
    out["all_pass"] = all(flat) if flat else None
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("calibrate")
    c.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    r = sub.add_parser("run")
    r.add_argument("--only", nargs="*")
    r.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    r.add_argument("--limit", type=int)
    sub.add_parser("summarize")
    sub.add_parser("pack")
    args = ap.parse_args(argv)
    if args.cmd == "calibrate":
        print(json.dumps(calibrate(args.workers), indent=1))
    elif args.cmd == "run":
        run(args.only, args.workers, args.limit)
    elif args.cmd == "summarize":
        res = summarize()
        print(json.dumps(res["acceptance"], indent=1))
    elif args.cmd == "pack":
        for p in sorted((OUT / "raw").glob("*.jsonl")):
            with gzip.open(p.with_suffix(".jsonl.gz"), "wt") as fh:
                fh.write(p.read_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
