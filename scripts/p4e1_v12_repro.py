"""Reproduce the five issues of the second independent review (of commit 15ad424).

Runs on the code before the v1.2 corrections and after them, so one script documents both the
failure and the correction. Also counts, on the original 300-path small-account exploration
cells (seed 20261227), the paths where an execution-time buy reduction was not needed: the
requested buy set was feasible under the exact fee model (per-name cap on the post-fee equity,
cash, gross) and was still cut.

    uv run --frozen python scripts/p4e1_v12_repro.py --out docs/phase4/exp1/bugfix_v12/repro_before.json
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_position_sim import FixedTarget, synth

from pts.portfolio.position import arrays, sim, targets
from pts.portfolio.position import managers as M
from pts.strict_json import dumps_strict

S0 = 5  # warmup in the hand-made cases; the close of session u is weights row u - S0 - 1


def w_at(r, u, j=0):
    return float(r.extra["weights"][0][u - S0 - 1, j])


class HoldThenBuy(M.TradeRule):
    """Leaves asset 0 where it is and asks for ``wb`` of asset 1 from the second decision on."""

    def __init__(self, w0, wb):
        self.w0, self.wb, self.n = w0, wb, 0

    def __call__(self, st):
        self.n += 1
        w = np.zeros_like(st.w_pre)
        if self.n == 1:
            w[:, 0] = self.w0
        else:
            w[:, 0] = st.w_pre[:, 0]
            w[:, 1] = self.wb
        return w


# ---------------------------------------------------------------- issue 1
def case1():
    out = {}
    for name, every in (("daily", 1), ("weekly", 5)):
        T = 30
        C = np.full((T, 2), 100.0)
        a = synth(C.copy(), C)
        forced = np.zeros((1, T, 2), bool)
        forced[0, 12, 0] = True  # one-session signal at the close of 12 (off-cycle for weekly)
        a.open[0, 13, 0] = np.nan  # the sale cannot fill at the open of 13
        r = sim.run(
            a,
            M.Policy(name, M.Immediate(), decide_every=every),
            FixedTarget([0.25, 0.25]),
            sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
            forced=forced,
            keep_weights=True,
        )
        out[name] = {"weight_close_13": w_at(r, 13), "weight_close_14": w_at(r, 14)}
    ok = all(v["weight_close_14"] == 0.0 for v in out.values())
    return {
        "case": "1 one-session forced exit whose sale fails at the next open",
        "observed": out,
        "correct": "weight 0 at the close of 14 (retried at the open of 14)",
        "ok": ok,
    }


# ---------------------------------------------------------------- issue 2
def case2():
    out = {}
    for name, pol in (
        ("daily immediate", M.Policy("d", M.Immediate())),
        ("weekly immediate", M.Policy("w", M.Immediate(), decide_every=5)),
    ):
        T = 20
        C = np.full((T, 1), 100.0)
        C[11:] = 130.0  # opens and closes jump at session 11 (not a weekly decision day)
        a = synth(C.copy(), C)
        r = sim.run(
            a,
            pol,
            FixedTarget([0.25]),
            sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=0.30, capital=1_000.0, min_notional=75.0),
            keep_weights=True,
        )
        out[name] = {"weight_close_11": w_at(r, 11), "weight_close_12": w_at(r, 12)}
    ok = all(v["weight_close_12"] <= 0.30 + 1e-12 for v in out.values())
    return {
        "case": "2 $1,000, 25% target, 30% cap, $75 minimum trade, price 100 -> 130",
        "observed": out,
        "correct": "weight <= 0.30 at the close of 12 for every policy",
        "ok": ok,
    }


# ---------------------------------------------------------------- issue 3
def case3():
    T = 10
    C = np.full((T, 1), 100.0)
    a = synth(C.copy(), C)
    tr: list = []
    sim.run(
        a,
        M.Policy("imm"),
        FixedTarget([0.30]),
        sim.SimConfig(
            k_real_bps=5, fee_min=1.0, warmup=S0, hard_cap=0.30, capital=1_001.10, integer_shares=True
        ),
        trace=tr,
    )
    first = tr[0]
    req, fil = float(first[1][0, 0]), float(first[2][0, 0])
    return {
        "case": "3 $1,001.10, $100 share, 30% cap, 3 shares requested, 5 bp, $1 minimum fee",
        "requested_shares": req,
        "filled_shares": fil,
        "correct": 3.0,
        "ok": fil == 3.0,
    }


# ---------------------------------------------------------------- issue 4
def case4():
    T = 14
    C = np.full((T, 2), 100.0)
    # after the first purchase (250 shares, 50 bp) cash is 74,875: A drifts to 29.99% at the close of 8
    C[8:, 0] = 100.0 * 0.2999 * 74_875 / (25_000 * (1 - 0.2999))
    a = synth(C.copy(), C)
    r = sim.run(
        a,
        M.Policy("hb", HoldThenBuy(0.25, 0.5), decide_every=3),  # decisions at 5, 8, 11
        FixedTarget([0.25, 0.5]),
        sim.SimConfig(k_real_bps=50, warmup=S0, hard_cap=0.30),
        keep_weights=True,
    )
    w8 = w_at(r, 8)
    wa = w_at(r, 9)  # after the B purchase at the open of 9 (prices flat from 8 on: close = open)
    return {
        "case": "4 A at 29.99% (cap 30%) left alone while B is bought at 50 bp",
        "weight_A_close_8": w8,
        "weight_A_after_B_purchase": wa,
        "correct_max": 0.30,
        "ok": wa <= 0.30 + 1e-12,
    }


# ---------------------------------------------------------------- issue 5
def case5():
    T = 20
    C = np.full((T, 1), 100.0)
    a = synth(C.copy(), C)
    sus = np.zeros((1, T, 1), bool)
    sus[0, 10:13] = True
    a.close[0, 10:13, 0] = [80.0, 70.0, 60.0]  # prints while suspended
    a.open[0, 10:13, 0] = [80.0, 70.0, 60.0]
    r = sim.run(
        a,
        M.Policy("hold", M.Immediate(), decide_every=1000),
        FixedTarget([0.5]),
        sim.SimConfig(k_real_bps=0, warmup=S0, hard_cap=None),
        suspended=sus,
    )
    wpath = [float(x) for x in r.wealth[0, 10 - S0 - 1 : 14 - S0]]
    return {
        "case": "5 suspended sessions 10-12 with price prints 80/70/60, resume at 100",
        "observed_wealth_closes_9_to_13": wpath,
        "correct": [100_000.0] * 5,
        "stale_marks": float(r.counts["stale_marks"][0]),
        "ok": min(wpath) > 99_999.0 and float(r.counts["stale_marks"][0]) == 3.0,
    }


# ---------------------------------------------------------------- 300-path diagnostic
def _exact_fee(q, op, kr, fm):
    n = q * op
    c = kr[:, None] * n
    if fm > 0:
        c = np.where(n > 0, np.maximum(c, fm), 0.0)
    return c


def reductions(n_paths=300):
    import p4e1_explore as X

    cells = {
        "$1,000 whole shares, $1 minimum fee": {"integer_shares": True, "capital": 1_000, "fee_min": 1.0},
        "$10,000 whole shares, $1 minimum fee": {"integer_shares": True, "capital": 10_000, "fee_min": 1.0},
        "$1,000 whole shares, no minimum fee": {"integer_shares": True, "capital": 1_000},
    }
    pols = {
        "A5 immediate weekly": lambda: M.Policy("A5", M.Immediate(), decide_every=5),
        "A1 immediate daily": lambda: M.Policy("A1", M.Immediate()),
        "B partial 0.33": lambda: M.Policy("B0.33", M.Partial(0.33)),
        "F forecast EWMA 5 + B partial 0.5": lambda: M.Policy("Ff5+B.5", M.Partial(0.5), M.ForecastEWMA(5)),
    }
    arr = arrays.build(X.env("base"), X.SEED, range(n_paths))
    orig = sim.limit_buys
    out = {}
    for cname, over in cells.items():
        cfg = sim.SimConfig(k_real_bps=5, **over)
        est = sim.estimates(arr, cfg)
        res = {}
        for pname, mk in pols.items():
            flag = np.zeros(n_paths, bool)
            flag2 = np.zeros(n_paths, bool)
            calls = {"n": 0, "unneeded": 0}

            def wrapped(buy_q, Ot, live, h_after, mark, avail, kr, c, _f=flag, _f2=flag2, _k=calls):
                px = np.where(live, Ot, mark)
                V = (h_after * px).sum(1)
                E = avail + V
                fee = _exact_fee(buy_q, Ot, kr, c.fee_min).sum(1)
                Ep = E - fee
                B = (buy_q * Ot).sum(1)
                tol = 1 + 1e-12
                ok = B + fee <= avail * tol + 1e-9
                Geff = np.maximum(c.max_gross, np.divide(V, E, out=np.zeros_like(V), where=E > 0))
                ok &= V + B <= Geff * Ep * tol + 1e-9
                ok2 = ok.copy()
                if c.hard_cap is not None:
                    capE = c.hard_cap * Ep[:, None] * tol + 1e-9
                    ok &= ~((buy_q > 0) & ((h_after + buy_q) * Ot > capE)).any(1)
                    within = h_after * px <= c.hard_cap * E[:, None] * tol + 1e-9
                    prot = (buy_q <= 0) & (h_after > 0) & within
                    ok2 = ok & ~(prot & (h_after * px > capE)).any(1)
                else:
                    ok2 = ok
                res_ = orig(buy_q, Ot, live, h_after, mark, avail, kr, c)
                cut = (res_[0] < buy_q - 1e-9).any(1)
                _f |= ok & cut
                _f2 |= ok2 & cut
                _k["n"] += int(cut.sum())
                _k["unneeded"] += int((ok2 & cut).sum())
                return res_

            sim.limit_buys = wrapped
            try:
                sim.run(arr, mk(), targets.CappedLinear(), cfg, est=est)
            finally:
                sim.limit_buys = orig
            res[pname] = {
                "paths_with_unneeded_reduction": int(flag.sum()),
                "paths_with_unneeded_reduction_incl_unbought_cap": int(flag2.sum()),
                "reduction_events": calls["n"],
                "unneeded_reduction_events": calls["unneeded"],
            }
        out[cname] = res
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--no-diagnostic", action="store_true")
    a = ap.parse_args()
    rows = [case1(), case2(), case3(), case4(), case5()]
    for r in rows:
        print(
            ("OK   " if r["ok"] else "FAIL ") + r["case"],
            {k: v for k, v in r.items() if k not in ("case", "ok")},
        )
    diag = None if a.no_diagnostic else reductions()
    if diag:
        for c, v in diag.items():
            print(c, {p: x["paths_with_unneeded_reduction"] for p, x in v.items()})
    head = subprocess.run(
        ["git", "rev-parse", "--short", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    dirty = bool(
        subprocess.run(["git", "status", "--porcelain", "src"], capture_output=True, text=True).stdout
    )
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(
        dumps_strict(
            {"code": head + ("+worktree" if dirty else ""), "cases": rows, "small_account_reductions": diag},
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
