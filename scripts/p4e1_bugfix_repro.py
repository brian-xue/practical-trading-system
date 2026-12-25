"""Reproduce the five issues of the 2026-12-25 independent review on the Phase 4.0 simulator.

Prints one line per case with the observed value and the value a correct simulator gives.
Written to run on the code before the fix (3b27742) and after it, so the same script documents
the failure and the correction:

    uv run --frozen python scripts/p4e1_bugfix_repro.py --out docs/phase4/exp1/bugfix/repro_after.json
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from test_position_sim import FixedTarget, synth

from pts.portfolio.harness.dgp import MarketSpec, SignalSpec
from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M
from pts.strict_json import dumps_strict


class Seq(M.TradeRule):
    def __init__(self, *ws):
        self.ws = [np.asarray(w, float)[None] for w in ws]
        self.n = 0

    def __call__(self, st):
        w = self.ws[min(self.n, len(self.ws) - 1)]
        self.n += 1
        return np.broadcast_to(w, st.w_pre.shape).copy()


def case1():
    T = 30
    C = np.full((T, 2), 100.0)
    a = synth(C.copy(), C)
    forced = np.zeros((1, T, 2), bool)
    forced[0, 12, 0] = True
    r = sim.run(
        a,
        M.Policy("wk", M.Immediate(), decide_every=5),
        FixedTarget([0.25, 0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
        forced=forced,
        keep_weights=True,
    )
    w = float(r.extra["weights"][0][12 - 5, 0])
    return {
        "case": "P0-1 one-day forced exit, weekly policy",
        "observed_weight_after_signal": w,
        "correct": 0.0,
        "ok": abs(w) < 1e-12,
    }


def case2():
    T = 12
    C = np.full((T, 2), 100.0)
    a = synth(C.copy(), C)
    a.open[0, 7, 0] = 0.0
    r = sim.run(
        a,
        M.Policy("rot", Seq([0.5, 0.0], [0.0, 0.5])),
        FixedTarget([0.5, 0.5]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None, max_gross=0.5),
        keep_weights=True,
    )
    g = float(r.extra["weights"][0][1].sum())
    return {
        "case": "P0-2 failed sale of A in A->B rotation, max gross 50%",
        "observed_gross": g,
        "correct_max": 0.5,
        "ok": g <= 0.5 + 1e-12,
    }


def case3():
    T = 15
    C = np.full((T, 1), 100.0)
    a = synth(C.copy(), C)
    a.close[0, 9, 0] = 0.0
    a.open[0, 9, 0] = 0.0
    r = sim.run(
        a,
        M.Policy("hold", M.Immediate(), decide_every=1000),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=None),
    )
    path = [float(x) for x in r.wealth[0, 3:6]]
    return {
        "case": "P0-3 one-session missing quote, 25% held",
        "observed_wealth": path,
        "correct": [100_000.0] * 3,
        "ok": min(path) > 99_999.0,
    }


def case4():
    T = 12
    C = np.full((T, 1), 400.0)
    a = synth(C.copy(), C)
    r = sim.run(
        a,
        M.Policy("imm"),
        FixedTarget([0.25]),
        sim.SimConfig(k_real_bps=0, warmup=5, hard_cap=0.30, integer_shares=True, capital=1_000.0),
        keep_weights=True,
    )
    w = float(r.extra["weights"][0].max())
    return {
        "case": "P0-4 $1,000, $400 share, 25% target, 30% cap, whole shares",
        "observed_max_weight": w,
        "correct_max": 0.30,
        "ok": w <= 0.30 + 1e-12,
    }


def case5():
    sig = SignalSpec(pred_vol=0.001, persistence=0.9, noise_ratio=1.5)
    arr = arrays.build(
        MarketSpec(n_assets=10, n_days=420, premium=0.05, signal=sig), 48719, range(2), cache=False
    )
    b = arrays.MarketArrays(**{k: getattr(arr, k) for k in arr.__dataclass_fields__})
    b.forecast = arr.forecast.copy()
    t_star = 300
    b.forecast[:, t_star] *= 50.0
    out = {}
    for name, pol in [
        ("kalman", M.Policy("fk", M.Partial(0.5), M.ForecastKalman())),
        ("hysteresis", M.Policy("hys", M.Immediate(), M.Hysteresis())),
        ("benefit", M.Policy("ben", M.BenefitRule(0.05))),
    ]:
        t1, t2 = [], []
        cfg = sim.SimConfig(k_real_bps=5, signal_lag=1)
        sim.run(arr, pol, targets.CappedLinear(), cfg, trace=t1)
        sim.run(b, pol, targets.CappedLinear(), cfg, trace=t2)
        o1 = {t: o for t, o, *_ in t1}[t_star]
        o2 = {t: o for t, o, *_ in t2}[t_star]
        out[name] = float(np.abs(o1 - o2).max())
    return {
        "case": "P1-5 signal_lag=1: change the unavailable forecast at t, max |order change| at t",
        "observed": out,
        "correct": 0.0,
        "ok": max(out.values()) == 0.0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    rows = [case1(), case2(), case3(), case4(), case5()]
    for r in rows:
        print(
            ("OK   " if r["ok"] else "FAIL ") + r["case"],
            {k: v for k, v in r.items() if k not in ("case", "ok")},
        )
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(["git", "status", "--porcelain", "src"], capture_output=True, text=True).stdout
    )
    Path(a.out).write_text(
        dumps_strict({"code": head + ("+worktree" if dirty else ""), "cases": rows}, indent=2)
    )


if __name__ == "__main__":
    main()
