"""Phase 4 Experiment 2, correction round v2 (protocol exp2-correction-v2, 2026-12-27).

Reruns only what the four review findings on 407b957 touch. Frozen v1 results in
docs/phase4/exp2/results/ are never rewritten; v2 results go to docs/phase4/exp2/results/v2/.

  signal   2C: recalibrate the causal active-drawdown threshold (same calibration seeds and
           target as v1), rerun continue / benchmark / active_dd_fallback on the v1 confirmation
           paths, and compute the v2 detection classes for every tested detector.
  misspec  post-hoc check of v1 (thresholds calibrated at the assumed skill) for the causal
           active-drawdown rule, on the v1 post-hoc seeds.
  cap      drawdown cap on executed wealth: breach frequency and severity of the v1 paper cap and
           of the executed cap on the v1 confirmation paths; economic contrasts for the executed
           cap with matched constants calibrated on the v1 matching seeds.
  vshape   exit and re-entry over a grid of decline and recovery durations (new seeds).
  tests    v2 test families (Holm over the same families as v1, v2 rows substituted).

Usage: uv run --frozen python scripts/p4e2_v2.py {signal,misspec,cap,vshape,tests} [--workers W]
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

import p4e2_common as C
import p4e2_confirm as K
import p4e2_misspec_check as MS

from pts.portfolio.position import breakdown as B
from pts.portfolio.position import dynamic as D
from pts.portfolio.position import env2 as E
from pts.portfolio.position import managers as M
from pts.portfolio.position import sim as S
from pts.strict_json import dumps_strict

PROTOCOL_VERSION = "exp2-correction-v2"
RESULTS = Path("docs/phase4/exp2/results/v2")
FROZEN = Path("docs/phase4/exp2/results")
DD_LIMIT = 0.20
SEED_VSHAPE = 31227021  # new: duration grid confirmation paths
SEED_VSHAPE_MATCH = 31227022  # new: duration grid matched constants
PATHS_VSHAPE = 2000
PATHS_VSHAPE_MATCH = 1000

# Smoke mode (P4E2V2_SMOKE=1): tiny path counts, output outside the repo. Never used for results.
if os.environ.get("P4E2V2_SMOKE"):
    RESULTS = Path(os.environ.get("P4E2V2_SMOKE_DIR", "/tmp/p4e2v2/smoke"))
    PATHS_VSHAPE, PATHS_VSHAPE_MATCH = 40, 40
    for _k in ("PATHS_AB", "PATHS_MATCH", "PATHS_SIG", "PATHS_CAL"):
        setattr(K, _k, 40)
FALLS = (1, 5, 15, 30)
RECOVERS = (10, 30, 60, 120)
COOLDOWNS = (5, 10, 21, 42, 63)
VSHAPE_EXTRA = (
    "trailing10%+re_immediate",
    "trailing10%+re_recover+0%",
    "trailing10%+re_recover+5%",
    "trailing10%+re_trendsma50",
    "trailing10%+re_volnorm",
    "trailing10%+re_recover+0%_ramp21",
    "trailing10%_cut0.5+re_recover+0%",
    "trailing5%+re_cooldown21d",
    "fixed10%+re_cooldown21d",
    "voltrail3s+re_recover+0%",
    "trendsma200+re_trendsma200",
)
SIG_DETECTORS = ("cusum", "rollmean252", "active_dd_v1", "active_dd", "bayes252", "bocpd", "oracle")


# ------------------------------------------------------------------ shared
def _write(name: str, doc: dict) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    doc.setdefault("protocol", PROTOCOL_VERSION)
    (RESULTS / name).write_text(dumps_strict(doc, indent=1))
    print("WROTE", RESULTS / name, flush=True)


def _load(path: Path) -> dict:
    import json

    return json.loads(path.read_text())


def run_exec_cap(arr, rule: D.ExecutedDrawdownCap, cfg) -> S.RunResult:
    """Desired weight 1 from the first decision; the executed-wealth cap decides the trade."""
    w = np.ones(arr.close.shape[:2])
    w[:, : C.START] = 0.0
    return S.run(D.desired_to_arrays(arr, w), M.Policy("desired", trade=rule), D.Desired(1.0), cfg)


def breach_stats(wealth: np.ndarray, limit: float = DD_LIMIT) -> dict:
    """Maximum drawdown of the executed account (marked at closes) against ``limit``."""
    dd = (1.0 - wealth / np.maximum.accumulate(wealth, axis=1)).max(1)
    over = dd > limit
    ex = dd[over] - limit
    return {
        "paths": int(dd.size),
        "breaches": int(over.sum()),
        "breach_rate": float(over.mean()),
        "max_dd_worst": float(dd.max()),
        "max_dd_mean": float(dd.mean()),
        "max_dd_p99": float(np.quantile(dd, 0.99)),
        "excess_mean_given_breach": float(ex.mean()) if ex.size else 0.0,
        "excess_max": float(ex.max()) if ex.size else 0.0,
    }


# ------------------------------------------------------------------ 2C signal
def calibrate_active_dd(ic: float, mu0: float, paths: int, seed: int) -> float:
    arr, _ = E.generate(C.signal_env("none", ic), seed, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    w_act = C.STRATEGY.active(si)
    return B.calibrate_threshold(
        lambda h: B.ActiveDrawdown(h=h, init="causal"),
        si.u,
        C.START,
        mu0,
        K.FA_TARGET,
        0.2,
        8.0,
        extra={"w_act": w_act, "r": si.r, "w0": C.STRATEGY.w0},
        increasing=True,
    )


def _states(si, thr_v1: dict, h_v2: float, mu0: float, loading, full: bool) -> dict:
    st = C.STRATEGY
    w_act = st.active(si)
    extra = {"w_act": w_act, "r": si.r, "w0": st.w0}
    out = {
        "active_dd": B.ActiveDrawdown(h=h_v2, init="causal").alarms(si.u, C.START, mu0, **extra),
        "active_dd_v1": B.ActiveDrawdown(h=thr_v1["active_dd"], init="pooled_v1").alarms(
            si.u, C.START, mu0, **extra
        ),
    }
    if full:
        out["cusum"] = B.Cusum(h=thr_v1["cusum"]).alarms(si.u, C.START, mu0)
        out["rollmean252"] = B.RollMean(n=252, h=thr_v1["rollmean252"]).alarms(si.u, C.START, mu0)
        out["bayes252"] = 1.0 - B.BayesSlope(252).scale(si.u, C.START, mu0)
        out["bocpd"] = 1.0 - B.BOCPD().scale(si.u, C.START, mu0)
        out["oracle"] = (loading < 1.0 - 1e-9).astype(float)
    return out


def _sig_cell(args):
    kind, ic, idx, paths, mult, thr_v1, h_v2 = args
    t0 = time.time()
    mu0 = ic * mult
    arr, truth = E.generate(C.signal_env(kind, ic), K.SEED_CONFIRM + 100_000 + 1000 * idx, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    cfg = C.sim_cfg(5.0)
    st = C.STRATEGY
    states = _states(si, thr_v1, h_v2, mu0, truth.loading, full=(mult == 1.0))
    tab = {
        "continue": B.BreakdownPolicy(st, None, B.Response("continue"), "continue"),
        "fallback_benchmark": B.BreakdownPolicy(st, None, B.Response("benchmark"), "fallback_benchmark"),
        "active_dd_fallback": B.BreakdownPolicy(
            st, B.ActiveDrawdown(h=h_v2, init="causal"), B.Response("fallback"), "active_dd_fallback"
        ),
        # frozen v1 detector replayed on the same paths: must reproduce confirm_signal.json
        "active_dd_fallback_v1replay": B.BreakdownPolicy(
            st,
            B.ActiveDrawdown(h=thr_v1["active_dd"], init="pooled_v1"),
            B.Response("fallback"),
            "active_dd_fallback_v1replay",
        ),
    }
    pp = {}
    for lab, pol in tab.items():
        w, _ = pol.weights(si, C.START, mu0, loading=truth.loading)
        pp[lab] = C.per_path(C.execute(arr, w, cfg))
    out = {
        "env": f"{kind}_ic{ic:g}",
        "kind": kind,
        "ic": ic,
        "mu0_mult": mult,
        "thresholds_v1": thr_v1,
        "active_dd_threshold_v2": h_v2,
        "alarm_changed_paths": int((states["active_dd"] != states["active_dd_v1"]).any(1).sum()),
        "policies": {},
        "detection_v2": {
            k: B.detection_stats_v2(v.astype(float), truth.tau, truth.loading, C.START)
            for k, v in states.items()
        },
    }
    for lab, p in pp.items():
        row = {"summary": C.summary(p)}
        if lab != "continue":
            row["vs_continue"] = K.compare(p, pp["continue"])
        if lab.startswith("active_dd_fallback"):
            row["vs_benchmark"] = K.compare(p, pp["fallback_benchmark"])
        out["policies"][lab] = row
    out["runtime_s"] = time.time() - t0
    print(f"signal {out['env']} x{mult:g} done {out['runtime_s']:.0f}s", flush=True)
    return out


def do_signal(workers: int) -> None:
    t0 = time.time()
    frozen = _load(FROZEN / "confirm_signal.json")
    thr_v1 = {(r["ic"], r["mu0_mult"]): r["thresholds"] for r in frozen["results"]}
    h_v2 = {}
    for ic in K.SIG_ICS:
        for mult in K.SIG_MULTS:
            h_v2[(ic, mult)] = calibrate_active_dd(ic, ic * mult, K.PATHS_CAL, K.SEED_CAL2 + round(ic * 1000))
            print("calibrated active_dd v2", ic, mult, round(h_v2[(ic, mult)], 4), flush=True)
    jobs, i = [], 0
    for kind in K.SIG_KINDS:
        for ic in K.SIG_ICS:
            for mult in K.SIG_MULTS:
                jobs.append((kind, ic, i, K.PATHS_SIG, mult, thr_v1[(ic, mult)], h_v2[(ic, mult)]))
            i += 1
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_sig_cell, jobs))
    _write(
        "signal_v2.json",
        {
            "seed": K.SEED_CONFIRM + 100_000,
            "paths": K.PATHS_SIG,
            "cal_seed": K.SEED_CAL2,
            "cal_paths": K.PATHS_CAL,
            "fa_target": K.FA_TARGET,
            "active_dd_threshold_v2": {f"{ic:g}x{m:g}": h for (ic, m), h in h_v2.items()},
            "results": res,
            "runtime_s": time.time() - t0,
        },
    )


# ------------------------------------------------------------------ post-hoc misspecification
def _ms_cell(args):
    kind, ic, mult, idx, paths, h = args
    mu0 = ic * mult
    arr, truth = E.generate(C.signal_env(kind, ic), MS.SEED_EVAL + 1000 * idx, paths)
    si = B.SignalInputs.build(arr.close[:, :, 0], arr.forecast[:, :, 0], C.START)
    cfg = C.sim_cfg(5.0)
    st = C.STRATEGY
    w_act = st.active(si)
    al = B.ActiveDrawdown(h=h, init="causal").alarms(si.u, C.START, mu0, w_act=w_act, r=si.r, w0=st.w0)
    wc = w_act.copy()
    wc[:, : C.START] = 0.0
    wv = np.where(al, st.w0, w_act)
    wv[:, : C.START] = 0.0
    pc = C.per_path(C.execute(arr, wc, cfg))
    pv = C.per_path(C.execute(arr, wv, cfg))
    print(f"misspec {kind} ic{ic:g} x{mult:g} done", flush=True)
    return {
        "kind": kind,
        "ic": ic,
        "mu0_mult": mult,
        "active_dd_threshold_v2": h,
        "vs_continue": K.compare(pv, pc),
        "detection_v2": B.detection_stats_v2(al.astype(float), truth.tau, truth.loading, C.START),
    }


def do_misspec(workers: int, paths: int = 1000) -> None:
    if os.environ.get("P4E2V2_SMOKE"):
        paths = 40
    cal = {}
    for ic in MS.ICS:
        for mult in MS.MULTS:
            a = ic * mult
            cal[(ic, mult)] = calibrate_active_dd(a, a, paths, MS.SEED_CAL + round(a * 1000))
    jobs, idx = [], 0
    for ic in MS.ICS:
        for mult in MS.MULTS:
            for kind in MS.KINDS:
                jobs.append((kind, ic, mult, idx, paths, cal[(ic, mult)]))
                idx += 1
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_ms_cell, jobs))
    _write(
        "posthoc_misspec_v2.json",
        {
            "note": "post-hoc check, outside both protocols; causal active-drawdown only",
            "seeds": {"calibration": MS.SEED_CAL, "evaluation": MS.SEED_EVAL},
            "paths": paths,
            "results": res,
        },
    )


# ------------------------------------------------------------------ drawdown cap
CAP_RULES = {"ddcap20%_m3": (0.80, 3.0), "ddcap10%_m5": (0.90, 5.0)}
CAP_CELLS = {"k5": (5.0, "base"), "k20": (20.0, "base"), "small": (5.0, "small_account")}


def _cap_match(args):
    idx, name, paths = args
    arr, _ = E.generate(C.ENVS[name], K.SEED_MATCH + 1000 * idx, paths)
    out = {}
    for cell, (k, acct) in CAP_CELLS.items():
        cfg = C.sim_cfg(k, acct)
        grid = {}
        for c in np.round(np.arange(0.05, 1.0001, 0.05), 2):
            w = np.full(arr.close.shape[:2], c)
            w[:, : C.START] = 0.0
            grid[float(c)] = C.summary(C.per_path(C.execute(arr, w, cfg)))
        cs = np.array(sorted(grid))
        g = np.array([grid[c]["gross"] for c in cs])
        v = np.array([grid[c]["vol"] for c in cs])
        a, m = CAP_RULES["ddcap20%_m3"]
        s = C.summary(C.per_path(run_exec_cap(arr, D.ExecutedDrawdownCap(alpha=a, mult=m), cfg)))
        out[cell] = {
            "gross": s["gross"],
            "vol": s["vol"],
            "const_exposure": float(np.interp(s["gross"], g, cs)),
            "const_vol": float(np.interp(s["vol"], v, cs)),
        }
    print(f"cap match {name} done", flush=True)
    return name, out


def _cap_env(args):
    idx, name, paths, match = args
    t0 = time.time()
    arr, _ = E.generate(C.ENVS[name], K.SEED_CONFIRM + 1000 * idx, paths)
    obs = SimpleNamespace(C=arr.close[:, :, 0])
    out = {"env": name, "paths": paths, "breach": {}, "cells": {}}
    k5 = C.sim_cfg(5.0)
    k0 = C.sim_cfg(0.0)
    imm = M.Policy("desired", trade=M.Immediate())
    for lab, (a, m) in CAP_RULES.items():
        wp = D.DrawdownCap(alpha=a, mult=m).weights(obs, C.START)
        lim = 1.0 - a
        b = {
            "v1_paper_k5": breach_stats(C.execute(arr, wp, k5).wealth, lim),
            "v1_paper_k0": breach_stats(C.execute(arr, wp, k0).wealth, lim),
            "v1_paper_k5_no_band": breach_stats(
                S.run(D.desired_to_arrays(arr, wp), imm, D.Desired(1.0), k5).wealth, lim
            ),
        }
        for cell, (k, acct) in CAP_CELLS.items():
            r = run_exec_cap(arr, D.ExecutedDrawdownCap(alpha=a, mult=m), C.sim_cfg(k, acct))
            b[f"v2_exec_{cell}"] = breach_stats(r.wealth, lim)
            if lab == "ddcap20%_m3":
                cfg = C.sim_cfg(k, acct)
                pp = C.per_path(r)
                bh = C.per_path(C.execute(arr, D.StopPolicy().weights(obs, C.START), cfg))
                v1 = C.per_path(C.execute(arr, wp, cfg))
                mc = match[cell]
                ce = round(mc["const_exposure"], 4)
                cv = round(mc["const_vol"], 4)
                consts = {}
                for lev in {ce, cv}:
                    w = np.full(arr.close.shape[:2], lev)
                    w[:, : C.START] = 0.0
                    consts[lev] = C.per_path(C.execute(arr, w, cfg))
                out["cells"][cell] = {
                    "summary": C.summary(pp),
                    "const_exposure_level": ce,
                    "const_vol_level": cv,
                    "vs_bh": K.compare(pp, bh),
                    "vs_matched_exposure": K.compare(pp, consts[ce]),
                    "vs_matched_vol": K.compare(pp, consts[cv]),
                    "vs_v1_paper_cap": K.compare(pp, v1),
                }
        out["breach"][lab] = b
    out["runtime_s"] = time.time() - t0
    print(f"cap {name} done {out['runtime_s']:.0f}s", flush=True)
    return out


def do_cap(workers: int) -> None:
    t0 = time.time()
    with ProcessPoolExecutor(workers) as ex:
        match = dict(ex.map(_cap_match, [(i, e, K.PATHS_MATCH) for i, e in enumerate(K.AB_ENVS)]))
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_cap_env, [(i, e, K.PATHS_AB, match[e]) for i, e in enumerate(K.AB_ENVS)]))
    _write(
        "cap_v2.json",
        {
            "seed": K.SEED_CONFIRM,
            "match_seed": K.SEED_MATCH,
            "paths": K.PATHS_AB,
            "match_paths": K.PATHS_MATCH,
            "rules": CAP_RULES,
            "match": match,
            "results": res,
            "runtime_s": time.time() - t0,
        },
    )


# ------------------------------------------------------------------ duration grid
def vshape_policies() -> dict:
    pols = {p.label: p for p in C.grid_policies()}
    out = {lab: pols[lab] for lab in VSHAPE_EXTRA}
    for n in COOLDOWNS:
        p = D.StopPolicy(D.Exit("trailing", L=0.10), D.Reentry("cooldown", n=n))
        out[p.label] = p
    return out


def vshape_spec(fall: int, recover: int) -> E.Env2Spec:
    base = C.ENVS["v_recovery"]
    return replace(
        base, name=f"v_f{fall}_r{recover}", episodes=replace(base.episodes, fall=fall, recover=recover)
    )


def _vs_cell(args):
    idx, fall, recover = args
    t0 = time.time()
    spec = vshape_spec(fall, recover)
    cfg = C.sim_cfg(5.0)
    pols = vshape_policies()
    # matched constants on separate paths
    am, _ = E.generate(spec, SEED_VSHAPE_MATCH + 1000 * idx, PATHS_VSHAPE_MATCH)
    om = D.Obs.build(am.close[:, :, 0])
    const_rows = {}
    for c in C.CONST_LEVELS:
        w = np.full(am.close.shape[:2], c)
        w[:, : C.START] = 0.0
        const_rows[c] = C.summary(C.per_path(C.execute(am, w, cfg)))
    cs = np.array(sorted(const_rows))
    g = np.array([const_rows[c]["gross"] for c in cs])
    levels = {}
    for lab, p in pols.items():
        s = C.summary(C.per_path(C.execute(am, p.weights(om, C.START), cfg)))
        levels[lab] = round(float(np.interp(s["gross"], g, cs)), 4)
    del am, om
    arr, _ = E.generate(spec, SEED_VSHAPE + 1000 * idx, PATHS_VSHAPE)
    o = D.Obs.build(arr.close[:, :, 0])
    bh = C.per_path(C.execute(arr, D.StopPolicy().weights(o, C.START), cfg))
    cache = {}
    rows = {}
    for lab, p in pols.items():
        w = p.weights(o, C.START)
        pp = C.per_path(C.execute(arr, w, cfg))
        lev = levels[lab]
        if lev not in cache:
            wc = np.full(arr.close.shape[:2], lev)
            wc[:, : C.START] = 0.0
            cache[lev] = C.per_path(C.execute(arr, wc, cfg))
        rows[lab] = {
            "summary": C.summary(pp),
            "const_exposure_level": lev,
            "vs_bh": K.compare(pp, bh),
            "vs_matched_exposure": K.compare(pp, cache[lev]),
        }
        if isinstance(p, D.StopPolicy):
            rows[lab]["episodes"] = D.episodes_stats(o.C, w, C.START)
    print(f"vshape fall {fall} recover {recover} done {time.time() - t0:.0f}s", flush=True)
    return {"fall": fall, "recover": recover, "spec": spec.key(), "buy_hold": C.summary(bh), "policies": rows}


def do_vshape(workers: int) -> None:
    t0 = time.time()
    jobs = [(i, f, r) for i, (f, r) in enumerate((f, r) for f in FALLS for r in RECOVERS)]
    with ProcessPoolExecutor(workers) as ex:
        res = list(ex.map(_vs_cell, jobs))
    _write(
        "vshape_v2.json",
        {
            "seed": SEED_VSHAPE,
            "match_seed": SEED_VSHAPE_MATCH,
            "paths": PATHS_VSHAPE,
            "match_paths": PATHS_VSHAPE_MATCH,
            "falls": FALLS,
            "recovers": RECOVERS,
            "results": res,
            "runtime_s": time.time() - t0,
        },
    )


# ------------------------------------------------------------------ test families
def do_tests() -> None:
    v1 = _load(FROZEN / "confirm_tests.json")
    sig = _load(RESULTS / "signal_v2.json")
    cap = _load(RESULTS / "cap_v2.json")
    v2rows = {(r["env"], r["mu0_mult"]): r for r in sig["results"]}
    caprows = {r["env"]: r["cells"] for r in cap["results"]}
    doc = {"protocol": PROTOCOL_VERSION, "margin": K.MARGIN, "alpha": K.ALPHA, "families": {}, "changes": []}
    contrast_of = {
        "P1": ("vs_matched_exposure", "k5"),
        "S1": ("vs_bh", "k5"),
        "S2": ("vs_matched_vol", "k5"),
        "S3": ("vs_matched_exposure", "k20"),
        "S4": ("vs_matched_exposure", "small"),
    }
    for fam, items in v1["families"].items():
        code = fam.split(":")[0].split()[0]
        new = {}
        for key, it in items.items():
            lab, env = key.split(" | ")
            d = {"mean": it["mean"], "se": it["se"], "ci95": it["ci95"], "p": it["p"]}
            dd = it["dd_diff"]
            src = "v1"
            if lab == "active_dd_fallback":
                mult = 1.0 if code in ("P2", "S6") else float(fam.split("x")[-1])
                r = v2rows[(env, mult)]["policies"]["active_dd_fallback"]
                c = r["vs_benchmark" if code == "S6" else "vs_continue"]
                d = {k: c["log_growth"][k] for k in ("mean", "se", "ci95", "p")}
                dd = c["max_dd"]["mean"]
                src = "v2"
            elif lab == "ddcap20%_m3" and code in contrast_of:
                ctr, cell = contrast_of[code]
                c = caprows[env][cell][ctr]
                d = {k: c["log_growth"][k] for k in ("mean", "se", "ci95", "p")}
                dd = c["max_dd"]["mean"]
                src = "v2 (executed cap)"
            elif lab == "ddcap20%_m3" and code == "S5":
                src = "v1 (no v2 shuffle for a closed-loop rule)"
            new[key] = (d, dd, src, it["class"])
        for d, *_ in new.values():
            d["ci90"] = [d["mean"] - 1.644854 * d["se"], d["mean"] + 1.644854 * d["se"]]
        adj = K.holm({k: v[0]["p"] for k, v in new.items()})
        out = {}
        for k, (d, dd, src, old_cls) in new.items():
            cls = K.classify(d, adj[k], dd)
            out[k] = {**d, "p_holm": adj[k], "dd_diff": dd, "class": cls, "class_v1": old_cls, "source": src}
            if cls != old_cls:
                doc["changes"].append({"family": fam, "item": k, "v1": old_cls, "v2": cls, "source": src})
        doc["families"][fam] = out
    _write("tests_v2.json", doc)
    print("class changes:", len(doc["changes"]))
    for ch in doc["changes"]:
        print(" ", ch)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["signal", "misspec", "cap", "vshape", "tests"])
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    t0 = time.time()
    {
        "signal": lambda: do_signal(a.workers),
        "misspec": lambda: do_misspec(a.workers),
        "cap": lambda: do_cap(a.workers),
        "vshape": lambda: do_vshape(a.workers),
        "tests": do_tests,
    }[a.what]()
    print("V2_DONE", a.what, f"{time.time() - t0:.0f}s", flush=True)


if __name__ == "__main__":
    main()
