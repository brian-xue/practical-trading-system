"""Frozen confirmation run for the Kelly decomposition study (synthetic only).

    uv run --frozen python scripts/m32_kelly_confirm.py [--workers 4]

Reads docs/phase3/m32/kelly_confirmation_protocol.json (frozen before any confirmation result
was seen; see KELLY_CONFIRMATION_PROTOCOL.md), refuses to run if that file differs from the
committed version or from the sha256 recorded in the protocol document, runs every cell on the
protocol's seed and path range, and applies the protocol's decision rules mechanically.

Writes docs/phase3/m32/kelly_confirmation_results.json and per-path CSVs to runs/m32/.
``--paths`` and ``--cells`` exist only for a smoke test; their output goes to a separate file
and is marked ``smoke``.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import subprocess
import sys
import time
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import stats

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from m32_kelly_decomp import kelly_ref, q_rules, repro_policies, run_cell  # noqa: E402
from m32_sizing_study import BASE_EX, BASE_MK  # noqa: E402

from pts.portfolio.harness.gq import GConst, GFull, GKelly, GQPolicy, QEqual, QLinear  # noqa: E402

PROTO = ROOT / "docs" / "phase3" / "m32" / "kelly_confirmation_protocol.json"
PROTO_MD = ROOT / "docs" / "phase3" / "m32" / "KELLY_CONFIRMATION_PROTOCOL.md"


def confirm_policies(h: int = 5) -> list:
    k = kelly_ref()
    q = q_rules()
    P = repro_policies(h)[:2]  # ew_elig, kelly_raw_0.5
    for n in ("eq", "lin", "dk", "ck", "krp", "kshp", "kshf", "ksup"):
        P.append(GQPolicy(f"gk:{n}", q[n], GKelly(k), rebalance_every=h))
    P.append(GQPolicy("g70:eq", QEqual(), GConst(0.7), rebalance_every=h))
    P.append(GQPolicy("g70:lin", QLinear(), GConst(0.7), rebalance_every=h))
    P.append(GQPolicy("vk:lin", QLinear(), GFull(), match=("vol", k, GKelly(k)), rebalance_every=h))
    return P


def cell_spec(spec: dict):
    mk, ex = BASE_MK, replace(BASE_EX, cost_bps=float(spec["cost_bps"]))
    m = spec.get("market", "base")
    if m == "het_vol":
        mk = replace(BASE_MK, idio_vol=tuple(0.10 + 0.04 * i for i in range(10)))
    elif m == "duplicates":
        mk = replace(BASE_MK, duplicates=((1, 0), (3, 2), (5, 4)))
    elif m != "base":
        raise ValueError(m)
    return mk, ex


def _es(x: np.ndarray, a: float) -> float:
    q = np.quantile(x, a)
    return float(x[x <= q].mean())


def classify(lo: float, hi: float, margin: float) -> str:
    """Decision rule of the protocol (section 5), applied to a simultaneous CI [lo, hi] for
    a - b, where larger is better for a."""
    if lo > margin:
        return "better_by_at_least_margin"
    if hi < -margin:
        return "worse_by_at_least_margin"
    if -margin < lo and hi < margin:
        if lo > 0:
            return "better_but_below_margin"
        if hi < 0:
            return "worse_but_below_margin"
        return "practically_equivalent"
    if lo > 0:
        return "better_size_uncertain"
    if hi < 0:
        return "worse_size_uncertain"
    return "inconclusive"


def analyse(pp: pd.DataFrame, cmp: list, proto: dict) -> list:
    g = pp.pivot(index="path", columns="policy", values="ann_log_growth") * 100
    dd = pp.pivot(index="path", columns="policy", values="max_drawdown")
    m = len(cmp)
    fam_alpha = proto["family_alpha"]
    z_sim = stats.norm.ppf(1 - fam_alpha / (2 * m))  # Bonferroni simultaneous CI
    z95 = stats.norm.ppf(0.975)
    mde = proto["minimum_effects"]
    rng = np.random.default_rng(proto["bootstrap_seed"])
    n = len(g)
    boot_idx = rng.integers(0, n, (proto["bootstrap_reps"], n))
    out, pvals = [], []
    for c in cmp:
        a, b = c["a"], c["b"]
        d = (g[a] - g[b]).to_numpy()
        mean, se = float(d.mean()), float(d.std(ddof=1) / math.sqrt(n))
        lo, hi = mean - z_sim * se, mean + z_sim * se
        p0 = float(2 * stats.norm.sf(abs(mean / se))) if se > 0 else 1.0
        marg = mde["growth_pp"]
        p_tost = (
            float(max(stats.norm.sf((mean + marg) / se), stats.norm.sf((marg - mean) / se)))
            if se > 0
            else 1.0
        )
        pvals.append(p0)
        rec = {
            "id": c["id"],
            "a": a,
            "b": b,
            "question": c["question"],
            "growth_pp": {
                "mean_diff": mean,
                "se": se,
                "sim_ci": [lo, hi],
                "sim_ci_level": 1 - fam_alpha,
                "p_two_sided": p0,
                "p_tost_margin": p_tost,
                "median_diff": float(np.median(d)),
                "classification": classify(lo, hi, marg),
            },
        }
        for thr, key in ((-0.20, "p_dd20_pp"), (-0.40, "p_dd40_pp")):
            e = ((dd[a] <= thr).astype(float) - (dd[b] <= thr).astype(float)).to_numpy() * 100
            em, es_ = float(e.mean()), float(e.std(ddof=1) / math.sqrt(n))
            rec[key] = {
                "a": float((dd[a] <= thr).mean() * 100),
                "b": float((dd[b] <= thr).mean() * 100),
                "diff": em,
                "se": es_,
                "ci95": [em - z95 * es_, em + z95 * es_],
            }
            if key == "p_dd20_pp":
                rec[key]["sim_ci"] = [em - z_sim * es_, em + z_sim * es_]
                rec[key]["classification"] = classify(
                    -(em + z_sim * es_), -(em - z_sim * es_), mde["dd_event_pp"]
                )
        ga, gb = g[a].to_numpy(), g[b].to_numpy()
        alpha = proto["es_tail"]
        es_d = _es(ga, alpha) - _es(gb, alpha)
        bs = np.array([_es(ga[i], alpha) - _es(gb[i], alpha) for i in boot_idx])
        es_se = float(bs.std(ddof=1))
        rec["es_growth_pp"] = {
            "tail": alpha,
            "a": _es(ga, alpha),
            "b": _es(gb, alpha),
            "diff": float(es_d),
            "boot_se": es_se,
            "sim_ci": [float(es_d - z_sim * es_se), float(es_d + z_sim * es_se)],
            "classification": classify(es_d - z_sim * es_se, es_d + z_sim * es_se, mde["es_pp"]),
        }
        out.append(rec)
    # Holm adjustment of the growth p-values (reported alongside the simultaneous CIs)
    order = np.argsort(pvals)
    adj, run = [0.0] * m, 0.0
    for k, i in enumerate(order):
        run = max(run, min(1.0, (m - k) * pvals[i]))
        adj[i] = run
    for rec, p in zip(out, adj, strict=True):
        rec["growth_pp"]["p_holm"] = p
    return out


def check_frozen() -> str:
    raw = PROTO.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    md = PROTO_MD.read_text()
    mm = re.search(r"protocol JSON sha256: `([0-9a-f]{64})`", md)
    if not mm or mm.group(1) != sha:
        raise SystemExit("protocol JSON does not match the sha256 recorded in KELLY_CONFIRMATION_PROTOCOL.md")
    rel = PROTO.relative_to(ROOT).as_posix()
    diff = subprocess.run(["git", "diff", "--quiet", "HEAD", "--", rel], cwd=ROOT)
    if diff.returncode != 0:
        raise SystemExit("protocol JSON has uncommitted changes")
    return sha


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--paths", type=int, default=None, help="smoke test only")
    ap.add_argument("--cells", default=None, help="smoke test only")
    a = ap.parse_args()
    smoke = a.paths is not None or a.cells is not None
    sha = hashlib.sha256(PROTO.read_bytes()).hexdigest() if smoke else check_frozen()
    proto = json.loads(PROTO.read_text())
    head = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True
    ).stdout.strip()
    res = {"protocol_sha256": sha, "git_head": head, "smoke": smoke, "cells": {}}
    out = (
        ROOT
        / "docs"
        / "phase3"
        / "m32"
        / ("kelly_confirmation_smoke.json" if smoke else "kelly_confirmation_results.json")
    )
    for cell in proto["cells"]:
        if a.cells and cell["name"] not in a.cells.split(","):
            continue
        mk, ex = cell_spec(cell)
        n = a.paths if a.paths is not None else cell["n_paths"]
        paths = list(range(cell["first_path"], cell["first_path"] + n))
        t0 = time.perf_counter()
        stage = "confirm_smoke" if smoke else "confirm"
        pp = run_cell(
            stage, cell["name"], mk, ex, proto["seed"], paths, confirm_policies, a.workers, diag_on=False
        )
        cmp = [c for c in proto["comparisons"] if cell["role"] == "primary" or c.get("in_secondary", True)]
        g = pp.groupby("policy")
        res["cells"][cell["name"]] = {
            "role": cell["role"],
            "n_paths": n,
            "paths": [paths[0], paths[-1]],
            "policy_means": {
                p: {
                    "ann_log_growth_pct": float(x["ann_log_growth"].mean() * 100),
                    "median_ann_log_growth_pct": float(x["ann_log_growth"].median() * 100),
                    "mean_gross": float(x["mean_gross"].mean()),
                    "turnover_ann": float(x["turnover_ann"].mean()),
                    "cost_drag_ann_pct": float(x["cost_drag_ann"].mean() * 100),
                    "mean_eff_positions": float(x["mean_eff_positions"].mean()),
                    "p_dd20_pct": float((x["max_drawdown"] <= -0.2).mean() * 100),
                    "p_dd40_pct": float((x["max_drawdown"] <= -0.4).mean() * 100),
                    "p_ruin": float(x["ruined"].mean()) if "ruined" in x else 0.0,
                    "ann_vol_pct": float(x["ann_vol"].mean() * 100),
                }
                for p, x in g
            },
            "comparisons": analyse(pp, cmp, proto),
            "runtime_s": time.perf_counter() - t0,
        }
        print(f"{cell['name']}: {n} paths in {time.perf_counter() - t0:.0f}s", flush=True)
        out.write_text(json.dumps(res, indent=1))
    out.write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
