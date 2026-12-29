"""Phase 6/7 revision 4.1 calculations (2026-12-29). Illustrative, assumption-driven, synthetic.

Writes docs/phase6_7/results/p6p7_rev41.json. Revision 4 (scripts/p6p7_rev4.py, p6p7_rev4.json)
is left unchanged; ``pts.research.e72_gate.simulate`` reproduces it exactly with its default
``hist_set=(8,)``.

Two gaps found in review of revision 4, each reproduced here before the fix:

* ``e7_2``: the skill gate's pre-declared benchmark set used only the RMS of a name's last 8
  moves. A mechanical forecast that blends the implied move with the RMS of a longer public price
  history (20, 40 or 80 earlier moves) estimates a persistent name effect better and can pass as
  "skill". Revision 4.1 adds 20-, 40- and 80-move blends to the set (80 earnings moves is about
  20 years, more history than most names have) and recomputes every scenario.
* ``e6_1``: the business-forecast gate compared each forecast with the best *single* benchmark.
  A mechanical weighted average of two benchmarks whose errors are not perfectly correlated beats
  each of them and can pass the 25-of-36 gate. Revision 4.1 adds pre-declared averages to the set.

Run: uv run --frozen python scripts/p6p7_rev41.py [--quick]
"""

from __future__ import annotations

import argparse
import math
import tempfile
import zlib
from dataclasses import replace
from pathlib import Path

import numpy as np

from pts.research.e72_gate import Forecaster, World, simulate
from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6p7_rev41.json"
OUT_QUICK = Path(tempfile.gettempdir()) / "p6p7_rev41_quick.json"
REV4_SET = (8,)
REV41_SET = (8, 20, 40, 80)
DESIGN_SCORED = 16  # revision 4 design: 2 burn-in plus 16 scored seasons


def _seed(label: str) -> int:
    return zlib.crc32(label.encode())


# --------------------------------------------------------------------------- E7-2


def _run(
    label, cls, world, fc, reps, scored=DESIGN_SCORED, names=27, sets=(REV4_SET, REV41_SET), batch=1_000
):
    row = {"label": label, "class": cls, "names": names, "scored_seasons": scored}
    for hs in sets:
        r = simulate(
            world,
            fc,
            reps=reps,
            scored=scored,
            names=names,
            seed=_seed(f"{label}|{scored}|{names}"),
            hist_set=hs,
            batch=batch,
        )
        key = "rev4_set" if hs == REV4_SET else "rev41_set"
        row[key] = {
            "skill_pass": r["rev4_skill"],
            "skill_pass_after_futility": r["rev4_skill_after_futility"],
            "futility_stop": r["rev4_futility_stop"],
            "mean_season_diff": r["rev4_skill_mean_season_diff"],
        }
    row["reps"] = reps
    return row


def e7_2_long_history(reps: int):
    """Reproduction of the gap and the corrected set, for long-history blends (mechanical)."""
    rows = []
    for sd_b in (0.0, 0.15, 0.3):
        world = World(c0=0.85, sd_a=0.2, sd_b=sd_b)
        for n in (20, 40, 80):
            rows.append(
                _run(
                    f"blend half implied, half RMS of last {n} moves, name effect SD {sd_b}",
                    "mechanical",
                    world,
                    Forecaster("blend", w=0.5, hist_n=n),
                    reps,
                )
            )
    w3 = World(c0=0.85, sd_a=0.2, sd_b=0.3)
    rows.append(
        _run(
            "blend half implied, half RMS of last 160 moves (about 40 years), name effect SD 0.3",
            "mechanical, longer than the set",
            w3,
            Forecaster("blend", w=0.5, hist_n=160),
            reps,
            batch=250,
        )
    )
    for w in (0.4, 0.6):
        rows.append(
            _run(
                f"blend weight {w} on implied, 40 moves, name effect SD 0.3",
                "mechanical, off the grid",
                w3,
                Forecaster("blend", w=w, hist_n=40),
                reps,
            )
        )
    rows.append(
        _run(
            "name rolling k=2, name effect SD 0.3", "mechanical", w3, Forecaster("name_rolling", k=2.0), reps
        )
    )
    return rows


def e7_2_scenarios(reps: int):
    """The revision 4 scenario list, rerun on both benchmark sets at the 16-season design."""
    base = World(c0=0.85, sd_a=0.10, phi=0.0, sd_b=0.08)
    rows = []
    add = rows.append
    add(_run("raw implied, VRP 0.85", "null", base, Forecaster("raw"), reps))
    for c in (0.8, 0.85, 0.9):
        add(_run(f"fixed haircut {c}, truth 0.85", "mechanical", base, Forecaster("fixed", c=c), reps))
    add(_run("rolling common haircut", "mechanical", base, Forecaster("rolling"), reps))
    add(_run("blend w=0.6 haircut 0.9", "mechanical", base, Forecaster("blend", w=0.6, c=0.9), reps))
    add(
        _run(
            "fixed 0.8, heavy tails t3", "mechanical", replace(base, nu=3.0), Forecaster("fixed", c=0.8), reps
        )
    )
    add(
        _run(
            "fixed 0.8, persistent season error phi 0.8",
            "mechanical",
            replace(base, sd_a=0.2, phi=0.8),
            Forecaster("fixed", c=0.8),
            reps,
        )
    )
    add(
        _run(
            "oracle name effect (company-specific)",
            "company",
            replace(base, sd_b=0.25),
            Forecaster("oracle_name"),
            reps,
        )
    )
    for tau in (0.2, 0.3, 0.4):
        for q in (0.25, 0.5):
            for G in (12, 16, 20):
                add(
                    _run(
                        f"informative tau {tau} q {q}",
                        "event",
                        replace(base, tau=tau),
                        Forecaster("informative", q=q),
                        reps,
                        scored=G,
                    )
                )
    for G in (12, 16):
        add(
            _run(
                "informative tau 0.3 q 0.5, 50 names",
                "event",
                replace(base, tau=0.3),
                Forecaster("informative", q=0.5),
                reps,
                scored=G,
                names=50,
            )
        )
    add(
        _run(
            "informative tau 0.3 q 0.5, t3 tails",
            "event",
            replace(base, tau=0.3, nu=3.0),
            Forecaster("informative", q=0.5),
            reps,
        )
    )
    return rows


# --------------------------------------------------------------------------- E6-1

COMBO_WEIGHTS = (0.25, 0.5, 0.75)  # pre-declared weights on the stronger benchmark


def e6_1_pass(f_err, b_errs, threshold=25):
    """Pass indicator for each journal. f_err: (reps, n); b_errs: (K, reps, n) signed errors.

    A card wins if |f| < |best| where best is the benchmark with the lowest total absolute error
    over the journal (chosen after the fact). Ties lose.
    """
    tot = np.abs(b_errs).sum(-1)  # (K, reps)
    best = tot.argmin(0)
    be = b_errs[best, np.arange(b_errs.shape[1])]
    wins = (np.abs(f_err) < np.abs(be)).sum(-1)
    return wins >= threshold, wins


def _std(rng, reps, n, driver_rho, per_driver=3):
    """Unit normals; cards in groups of ``per_driver`` share a driver shock (correlation driver_rho)."""
    e = rng.standard_normal((reps, n))
    if driver_rho <= 0:
        return e
    d = np.repeat(rng.standard_normal((reps, -(-n // per_driver))), per_driver, axis=1)[:, :n]
    return math.sqrt(driver_rho) * d + math.sqrt(1 - driver_rho) * e


def _two_bench(rng, reps, n, s1, s2, rho, driver_rho=0.0):
    z1 = _std(rng, reps, n, driver_rho)
    z2 = rho * z1 + math.sqrt(1 - rho**2) * _std(rng, reps, n, driver_rho)
    return s1 * z1, s2 * z2


def _sets(e1, e2):
    single = np.stack([e1, e2])
    combos = np.stack([e1, e2] + [w * e1 + (1 - w) * e2 for w in COMBO_WEIGHTS])
    return single, combos


def e6_1_combinations(reps: int, n: int = 36, threshold: int = 25, driver_rho: float = 0.0):
    """Mechanical averages of two unbiased benchmarks against the single and combined sets.

    Benchmark 1 (consensus-like) has error SD 6 points; benchmark 2 (history-like) 6 or 8 points;
    correlation 0.3, 0.5 or 0.7. Cards come in groups of three per driver; ``driver_rho`` is the
    correlation of errors within a driver (0 = independent cards). Informed forecasters know a
    share q of the error left after the variance-optimal fixed average.
    """
    rng = np.random.default_rng(20261229)
    rows = []
    for s2 in (6.0, 8.0):
        for rho in (0.3, 0.5, 0.7):
            e1, e2 = _two_bench(rng, reps, n, 6.0, s2, rho, driver_rho)
            single, combos = _sets(e1, e2)
            w_opt = (s2**2 - rho * 6.0 * s2) / (36.0 + s2**2 - 2 * rho * 6.0 * s2)
            fcs = {f"average w={w}": w * e1 + (1 - w) * e2 for w in (0.5, 0.6, 0.75)}
            fcs[f"variance-optimal average w={w_opt:.2f}"] = w_opt * e1 + (1 - w_opt) * e2
            c_opt = w_opt * e1 + (1 - w_opt) * e2
            sd_c = float(np.sqrt(np.var(c_opt)))
            for q in (0.25, 0.5):
                fcs[f"informed q={q}"] = (1 - q) * c_opt + math.sqrt(
                    q * (1 - q)
                ) * sd_c * rng.standard_normal(c_opt.shape)
            for name, f in fcs.items():
                p1, w1 = e6_1_pass(f, single, threshold)
                p2, w2 = e6_1_pass(f, combos, threshold)
                rows.append(
                    {
                        "bench2_sd": s2,
                        "rho": rho,
                        "forecaster": name,
                        "rev4_single_pass": float(p1.mean()),
                        "rev41_combined_pass": float(p2.mean()),
                        "rev4_mean_win_rate": float(w1.mean() / n),
                        "rev41_mean_win_rate": float(w2.mean() / n),
                    }
                )
    return {
        "assumptions": {
            "cards": n,
            "threshold": threshold,
            "bench1_sd": 6.0,
            "combo_weights_on_bench1": list(COMBO_WEIGHTS),
            "driver_correlation": driver_rho,
            "cards_per_driver": 3,
        },
        "rows": rows,
    }


# Four benchmarks (consensus BA, guidance BG, history BH, statistical BS): error SDs in points and
# error correlations [A]. Guidance moves with consensus; the two EDGAR baselines move together.
MULTI_NAMES = ("BA", "BG", "BH", "BS")
MULTI_SD = np.array([6.0, 7.0, 8.0, 8.0])
MULTI_CORR = np.array(
    [
        [1.0, 0.7, 0.3, 0.3],
        [0.7, 1.0, 0.3, 0.3],
        [0.3, 0.3, 1.0, 0.5],
        [0.3, 0.3, 0.5, 1.0],
    ]
)


def rev41_set(errs):
    """Revision 4.1 benchmark set from single benchmarks (K, reps, n): the singles, every pair at
    weights 0.25/0.5/0.75 and the equal-weight mean of all."""
    k = errs.shape[0]
    out = list(errs)
    for i in range(k):
        for j in range(i + 1, k):
            out += [w * errs[i] + (1 - w) * errs[j] for w in COMBO_WEIGHTS]
    out.append(errs.mean(0))
    return np.stack(out)


def e6_1_four_benchmarks(reps: int, n: int = 36, threshold: int = 25, driver_rho: float = 0.0):
    """Mechanical combinations and informed forecasters against four correlated benchmarks."""
    rng = np.random.default_rng(20261230)
    cov = MULTI_CORR * np.outer(MULTI_SD, MULTI_SD)
    chol = np.linalg.cholesky(MULTI_CORR)
    z = np.stack([_std(rng, reps, n, driver_rho) for _ in range(4)])  # (4, reps, n)
    errs = np.einsum("ij,jrn->irn", chol, z) * MULTI_SD[:, None, None]
    single, full = errs, rev41_set(errs)
    ones = np.ones(4)
    inv = np.linalg.inv(cov)
    w_opt = inv @ ones / (ones @ inv @ ones)
    c_opt = np.einsum("i,irn->rn", w_opt, errs)
    sd_c = float(np.sqrt(1.0 / (ones @ inv @ ones)))
    fcs = {
        "0.6 BA + 0.4 BH (off the grid)": 0.6 * errs[0] + 0.4 * errs[2],
        "mean of BA, BH and BS (not in the set)": errs[[0, 2, 3]].mean(0),
        "0.5 BG + 0.5 BS (in the set)": 0.5 * errs[1] + 0.5 * errs[3],
        "variance-optimal four-way average (true weights)": c_opt,
    }
    for q in (0.25, 0.5, 0.75):
        fcs[f"informed q={q}"] = (1 - q) * c_opt + math.sqrt(q * (1 - q)) * sd_c * _std(
            rng, reps, n, driver_rho
        )
    rows = []
    for name, f in fcs.items():
        p1, w1 = e6_1_pass(f, single, threshold)
        p2, w2 = e6_1_pass(f, full, threshold)
        rows.append(
            {
                "forecaster": name,
                "rev4_single_pass": float(p1.mean()),
                "rev41_combined_pass": float(p2.mean()),
                "rev4_mean_win_rate": float(w1.mean() / n),
                "rev41_mean_win_rate": float(w2.mean() / n),
            }
        )
    return {
        "assumptions": {
            "benchmarks": list(MULTI_NAMES),
            "error_sd": MULTI_SD.tolist(),
            "error_corr": MULTI_CORR.tolist(),
            "variance_optimal_weights": [round(float(x), 4) for x in w_opt],
            "rev41_set_size": int(full.shape[0]),
            "cards": n,
            "threshold": threshold,
            "driver_correlation": driver_rho,
        },
        "rows": rows,
    }


# --------------------------------------------------------------------------- main


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true", help="small replication counts, for a smoke run")
    args = ap.parse_args()
    q = args.quick
    r_e7 = 300 if q else 3_000
    res = {
        "generated": "2026-12-29",
        "revision": "4.1",
        "status": "synthetic stress tests on stated assumptions; not market estimates",
        "e7_2_long_history": e7_2_long_history(r_e7),
        "e7_2_scenarios": e7_2_scenarios(r_e7),
        "e6_1_combinations": e6_1_combinations(2_000 if q else 40_000),
        "e6_1_combinations_driver_rho_0_3": e6_1_combinations(2_000 if q else 40_000, driver_rho=0.3),
        "e6_1_four_benchmarks": e6_1_four_benchmarks(2_000 if q else 40_000),
        "e6_1_four_benchmarks_driver_rho_0_3": e6_1_four_benchmarks(2_000 if q else 40_000, driver_rho=0.3),
    }
    out = OUT_QUICK if q else OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(dumps_strict(res, indent=1))
    print("wrote", out)


if __name__ == "__main__":
    main()
