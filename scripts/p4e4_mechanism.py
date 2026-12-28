"""Phase 4 Experiment 4 sensitivity and mechanism studies (supplementary, after the frozen
confirmation). Nothing here changes a confirmation verdict.

Seeds 45xxxx, disjoint from exploration (41xxxx) and confirmation (440000+). Writes
docs/phase4/exp4/results/mech_<section>.json. Run from the repository root:

    uv run python scripts/p4e4_mechanism.py all
    uv run python scripts/p4e4_mechanism.py decomp ratio

Sections:
  decomp  counterfactual decomposition of four headline comparisons into exposure (time in the
          market and cash share), deployment timing, cash interest, transaction costs,
          information and rebalancing, with the interaction terms reported (order dependence);
  dist    full distributions for the lump-sum figure (A1 and A2, 5 years);
  traj    representative monthly account trajectories with identical cash flows;
  ratio   annual contribution / wealth as a state variable for reserve and gate policies;
  margin  confirmation verdicts re-read at margins of 0.25%, 0.5% and 1% (no new runs).
"""

from __future__ import annotations

import importlib.util
import json
import os
import sys
import time
from pathlib import Path

import numpy as np

from pts.portfolio.position import cashflow as CF
from pts.portfolio.position import exp4 as X
from pts.portfolio.position import policies4 as PL

OUT = Path(os.environ.get("P4E4_RESULTS", "docs/phase4/exp4/results_v2"))  # v1 results stay in results/
CAL = 4000
_spec = importlib.util.spec_from_file_location("p4e4_confirm", Path(__file__).with_name("p4e4_confirm.py"))
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)


def _r(x):
    if isinstance(x, dict):
        return {k: _r(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_r(v) for v in x]
    if isinstance(x, (float, np.floating)):
        return None if not np.isfinite(x) else round(float(x), 6)
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.ndarray):
        return _r(x.tolist())
    return x


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"mech_{name}.json").write_text(json.dumps(_r(obj), indent=1))


def run(env, years, flow_fn, pols, seed, paths, ex=None, signal=None, rf0=False, keep=()):
    """X.run_cell with an optional counterfactual: cash earns nothing (rf0). Prices unchanged."""
    ex = ex or CF.CFExec()
    tg = X.target_of(env, years)
    out = {k: X.Rec(k, years) for k in pols}
    done, k = 0, 0
    while done < paths:
        m = min(X.CHUNK, paths - done)
        s = X.chunk_seed(seed, k)
        mk = X.market(env, years, s, m, signal)
        if rf0:
            mk.rf_d = np.zeros_like(mk.rf_d)
        fl = flow_fn(mk, s)
        for name, fac in pols.items():
            out[name].add(CF.run(fac(), mk, fl, ex, target=tg), keep_monthly=name in keep)
        done += m
        k += 1
    return out


def dmean(a: X.Rec, b: X.Rec, floor=0.0) -> tuple[float, float]:
    d = X._logw(a.a["liquidation"], floor) - X._logw(b.a["liquidation"], floor)
    return float(np.mean(d)), float(np.std(d, ddof=1) / np.sqrt(len(d)))


# ----------------------------------------------------------------------------- decomposition

CASES = {
    # name: env, years, flows spec, x, base, paths, signal for x, zero-skill signal
    "D1_lump_sched12": (
        "A1_iid_pos",
        5,
        {"kind": "lump", "amount": 100_000.0},
        "sched12",
        "immediate",
        8000,
        None,
        None,
    ),
    "D2_monthly_tactical10": (
        "A1_iid_pos",
        10,
        {"kind": "monthly", "amount": 1000.0},
        "tactical10",
        "immediate",
        4000,
        None,
        None,
    ),
    "D3_signal_gate_acc60": (
        "A7_hidden_regimes",
        10,
        {"kind": "monthly", "amount": 1000.0},
        "gate_signal",
        "immediate",
        4000,
        {"kind": "regime", "accuracy": 0.6},
        {"kind": "regime", "accuracy": 0.5},
    ),
    "D4_rebal_waterfill": (
        "M1_four_asset",
        10,
        {"kind": "holdings", "holdings": 120_000.0, "amount": 1000.0},
        "contrib_waterfill",
        "monthly",
        2000,
        None,
        None,
    ),
}


def sec_decomp():
    out = {}
    for i, (name, (env, years, fspec, xn, bn, paths, sig, sig0)) in enumerate(CASES.items()):
        t0 = time.time()
        seed = 451000 + 100 * i
        tg = X.target_of(env, years) if env in X.MULTI_ENVS else None
        fl = C.flows(fspec, tg)
        fx, fb = C.policy(xn, tg), C.policy(bn, tg)
        w, _ = X.calibrate(env, years, fl, fx, seed, CAL, None, sig)
        pols = {"x": fx, "b": fb, "emg": lambda w=w, tg=tg: PL.Glide(w, target=tg)}
        if env in X.MULTI_ENVS:
            pols["buyhold"] = lambda tg=tg: PL.FixedMix(1.0, tg, "none", "prop")
        base = run(env, years, fl, pols, seed, paths, None, sig)
        noc = run(env, years, fl, pols, seed, paths, CF.CFExec(cost_mult=0.0), sig)
        nor = run(env, years, fl, pols, seed, paths, None, sig, rf0=True)
        both = run(env, years, fl, pols, seed, paths, CF.CFExec(cost_mult=0.0), sig, rf0=True)
        tot, se = dmean(base["x"], base["b"])
        blk = {
            "env": env,
            "years": years,
            "x": xn,
            "b": bn,
            "paths": paths,
            "total": tot,
            "se_total": se,
            "exposure_emg_minus_b": dmean(base["emg"], base["b"])[0],
            "timing_x_minus_emg": dmean(base["x"], base["emg"])[0],
            "total_zero_cost": dmean(noc["x"], noc["b"])[0],
            "total_zero_interest": dmean(nor["x"], nor["b"])[0],
            "total_zero_both": dmean(both["x"], both["b"])[0],
            "exposure_zero_both": dmean(both["emg"], both["b"])[0],
            "timing_zero_both": dmean(both["x"], both["emg"])[0],
            "mean_exposure": {k: float(np.mean(r.a["exp_mean"])) for k, r in base.items()},
        }
        blk["costs"] = blk["total"] - blk["total_zero_cost"]
        blk["interest"] = blk["total"] - blk["total_zero_interest"]
        blk["costs_after_interest_removed"] = blk["total_zero_interest"] - blk["total_zero_both"]
        blk["interest_after_costs_removed"] = blk["total_zero_cost"] - blk["total_zero_both"]
        blk["interaction_cost_interest"] = blk["costs"] - blk["costs_after_interest_removed"]
        if "buyhold" in base:
            blk["rebalancing_monthly_minus_buyhold"] = dmean(base["b"], base["buyhold"])[0]
            blk["rebalancing_monthly_minus_buyhold_zero_cost"] = dmean(noc["b"], noc["buyhold"])[0]
            blk["te_cov"] = {k: float(np.mean(r.a["te_cov"])) for k, r in base.items()}
            blk["cost_over_contrib"] = {
                k: float(np.mean((r.a["commission"] + r.a["spread"]) / r.a["contrib"]))
                for k, r in base.items()
            }
        if sig0:
            z = run(env, years, fl, {"x0": fx}, seed, paths, None, sig0)["x0"]
            blk["information_x_minus_zero_skill"] = dmean(base["x"], z)[0]
            blk["zero_skill_minus_b"] = dmean(z, base["b"])[0]
            blk["zero_skill_mean_exposure"] = float(np.mean(z.a["exp_mean"]))
        out[name] = blk
        print(f"decomp {name} {time.time() - t0:.0f}s total {100 * tot:+.2f}", flush=True)
    save("decomp", out)


# ----------------------------------------------------------------------------- distributions

QS = (0.01, 0.05, 0.10, 0.25, 0.50, 0.75, 0.90, 0.95, 0.99)


def sec_dist():
    out = {}
    pols = {
        "immediate": PL.Immediate,
        "sched3": lambda: PL.Schedule(3),
        "sched6": lambda: PL.Schedule(6),
        "sched12": lambda: PL.Schedule(12),
        "sched24": lambda: PL.Schedule(24),
        "hybrid50_12": lambda: PL.Schedule(12, init_frac=0.5),
    }
    edges = np.linspace(-0.40, 0.40, 81)
    for i, env in enumerate(("A1_iid_pos", "A2_iid_zero")):
        t0 = time.time()
        res = run(env, 5, X.flows_lump(100_000.0), pols, 452000 + 10 * i, 8000)
        li = res["immediate"].a["liquidation"]
        blk = {}
        for k, r in res.items():
            ratio = r.a["liquidation"] / r.a["contrib"]
            d = np.log(r.a["liquidation"]) - np.log(li)
            blk[k] = {
                "q_liq_over_contrib": dict(zip([str(q) for q in QS], np.quantile(ratio, QS), strict=True)),
                "mean_liq_over_contrib": float(np.mean(ratio)),
                "mean_log": float(np.mean(np.log(ratio))),
                "nav_maxdd_mean": float(np.mean(r.a["nav_maxdd"])),
                "exp_mean": float(np.mean(r.a["exp_mean"])),
                "d_log_vs_immediate": float(np.mean(d)),
                "p_trail_immediate": float(np.mean(d < 0)),
                "hist_d_log": np.histogram(np.clip(d, edges[0], edges[-1]), edges)[0].tolist(),
                "hist_ratio": np.histogram(np.clip(ratio, 0.2, 3.0), np.linspace(0.2, 3.0, 57))[0].tolist(),
            }
        blk["edges_d_log"] = edges.tolist()
        blk["edges_ratio"] = np.linspace(0.2, 3.0, 57).tolist()
        out[f"{env}_lump_5y"] = blk
        print(f"dist {env} {time.time() - t0:.0f}s", flush=True)
    save("dist", out)


# ----------------------------------------------------------------------------- trajectories


def sec_traj():
    out = {}
    cells = (
        (
            "A1_iid_pos",
            10,
            "monthly_1k",
            X.flows_monthly(1000.0),
            {
                "immediate": PL.Immediate,
                "tactical10": lambda: PL.Tactical(0.10),
                "buffer10": lambda: PL.Tactical(0.10, levels=()),
            },
        ),
        (
            "C2_early_crash_slow",
            10,
            "monthly_1k",
            X.flows_monthly(1000.0),
            {
                "immediate": PL.Immediate,
                "tactical10": lambda: PL.Tactical(0.10),
                "buffer10": lambda: PL.Tactical(0.10, levels=()),
            },
        ),
        (
            "A1_iid_pos",
            5,
            "lump_100k",
            X.flows_lump(100_000.0),
            {
                "immediate": PL.Immediate,
                "sched12": lambda: PL.Schedule(12),
                "dip10_start": lambda: PL.WaitDip(0.10, "start", None),
            },
        ),
    )
    for i, (env, years, fk, fl, pols) in enumerate(cells):
        res = run(env, years, fl, pols, 453000 + 10 * i, 400, keep=tuple(pols))
        li = res["immediate"].a["liquidation"]
        order = np.argsort(li)
        pick = {f"p{int(100 * q)}": int(order[int(q * (len(li) - 1))]) for q in (0.1, 0.5, 0.9)}
        mWs = {k: np.concatenate(r.mW) for k, r in res.items()}
        M = mWs["immediate"].shape[1]
        if fk.startswith("monthly"):
            # a deposit at each month start, the first at j = 0, none on the final session
            contrib = 1000.0 * np.minimum(np.arange(M) + 1, M - 1)
        else:
            contrib = np.full(M, 100_000.0)
        blk = {"cum_contrib": contrib.tolist(), "paths": {}}
        for lab, j in pick.items():
            blk["paths"][lab] = {k: (mWs[k][j]).tolist() for k in pols}
            blk["paths"][lab]["terminal_liq"] = {k: float(res[k].a["liquidation"][j]) for k in pols}
        out[f"{env}_{fk}_{years}y"] = blk
    save("traj", out)


# ----------------------------------------------------------------------------- contribution / wealth


def sec_ratio():
    out = {}
    pols = {
        "immediate": PL.Immediate,
        "tactical10": lambda: PL.Tactical(0.10),
        "buffer10": lambda: PL.Tactical(0.10, levels=()),
        "gate_value": lambda: PL.Gate("value", 12, ma=252, thr=0.05),
    }
    for i, env in enumerate(("A1_iid_pos", "MR2_fast", "A7_hidden_regimes")):
        for j, H in enumerate((0.0, 12_000.0, 60_000.0, 120_000.0, 300_000.0, 1_200_000.0)):
            t0 = time.time()
            res = run(env, 10, X.flows_holdings(H, 1000.0), pols, 454000 + 100 * i + j, 2000)
            blk = {"H": H, "initial_ratio": (12_000.0 / H) if H else None}
            for k, r in res.items():
                row = {
                    "exp_mean": float(np.mean(r.a["exp_mean"])),
                    "cash_mean": float(np.mean(r.a["cash_mean"])),
                }
                if k != "immediate":
                    p = X.paired(r, res["immediate"])
                    row.update(
                        {kk: p[kk] for kk in ("d_log", "se", "p_trail", "d_q05", "d_exp", "d_ce3_log")}
                    )
                blk[k] = row
            out[f"{env}_H{int(H)}"] = blk
            print(f"ratio {env} H={H:.0f} {time.time() - t0:.0f}s", flush=True)
    save("ratio", out)


# ----------------------------------------------------------------------------- margins


def sec_margin():
    conf = json.loads((OUT / "confirm.json").read_text())
    z = X.z_simultaneous(18)
    out = {}
    for hid, h in conf.items():
        if not isinstance(h, dict) or "paired" not in h:
            continue
        p = h["paired"]
        out[hid] = {
            "prediction": h["verdict"]["prediction"],
            "d_log": p["d_log"],
            "se": p["se"],
            **{f"margin_{m}": X.verdict(p["d_log"], p["se"], m, z)[0] for m in (0.0025, 0.005, 0.01)},
            "margin_0.005_unadjusted_z1.96": X.verdict(p["d_log"], p["se"], 0.005, 1.96)[0],
        }
    save("margin", out)


SECTIONS = {
    "decomp": sec_decomp,
    "dist": sec_dist,
    "traj": sec_traj,
    "ratio": sec_ratio,
    "margin": sec_margin,
}


def main(argv):
    names = [n for n in SECTIONS if n != "margin"] if not argv or argv == ["all"] else argv
    for nm in names:
        SECTIONS[nm]()


if __name__ == "__main__":
    main(sys.argv[1:])
