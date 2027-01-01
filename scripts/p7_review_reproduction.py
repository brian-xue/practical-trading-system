"""Reproduce the 2027-01-01 review findings on the Phase 7 code as it stood at commit ab98fdf.

git worktree add /tmp/p7-before ab98fdf
PYTHONPATH=/tmp/p7-before/src:/tmp/p7-before/tests python scripts/p7_review_reproduction.py --out FILE

Synthetic and offline. Nothing here uses the corrected code: it documents the state before it.
"""

from __future__ import annotations

import argparse
import copy
import json
import math
from pathlib import Path

import numpy as np
import test_p7_hand_card as base  # from the old tree, see above
from scipy.stats import binom, norm
from scipy.stats import t as tdist

from pts.research import e72_gate as gate
from pts.research.options_info import audit_sims, hand_card


def finding_1_weights(reps: int = 400_000) -> dict:
    """Least-squares weights the report used, beside the 50/50 rule the card uses."""
    out = {}
    c = math.log(0.06)
    for noise, drift in ((0.20, 0.35), (0.35, 0.35), (0.20, 0.15), (0.35, 0.15)):
        rng = np.random.default_rng(12)
        name, evt = rng.normal(0, 0.35, reps), rng.normal(0, drift, reps)
        ls = c + name + evt
        x = np.exp(ls) * gate._unit_eps(rng, reps, 4.0)
        past = gate._unit_eps(rng, (reps, 8), 4.0) * np.exp(rng.normal(0, drift, (reps, 8)))
        hist = c + name + 0.5 * np.log((past**2).mean(-1))
        imp = ls + math.log(1.15) + rng.normal(0, noise, reps)
        A = np.column_stack([np.ones(reps), hist, imp])
        b = np.linalg.lstsq(A, ls, rcond=None)[0]
        # what the card computes from the same information: mean absolute moves, fixed shrinkage,
        # fixed equal weights, and no rescaling to the realised level
        pa = np.abs(past * np.exp(c + name)[:, None]).mean(-1)
        typical = float(pa.mean())
        pasts = np.exp(0.5 * np.log(pa) + 0.5 * math.log(typical))
        card_past = np.log(pasts / hand_card.T4_ABS)
        card_both = 0.5 * (card_past + imp)
        cell = {"oracle_intercept": b[0], "oracle_weight_history": b[1], "oracle_weight_implied": b[2]}
        for k, f in {
            "report: oracle weights, rescaled after the fact": gate.season_rescale(
                x[None] ** 2, (A @ b)[None]
            )[0],
            "card: past moves only": card_past,
            "card: fixed 50/50": card_both,
        }.items():
            w = np.minimum(0.01 / (1.65 * np.exp(f)), 0.25)
            loss = -w * x
            cell[k] = {
                "log_sd_error": float((f - ls).std()),
                "mean_log_level": float((f - ls).mean()),
                "loss_over_cap": float((loss > 0.01).mean()),
                "loss_over_2x_cap": float((loss > 0.02).mean()),
                "mean_weight": float(w.mean()),
            }
        out[f"noise {noise}, drift {drift}"] = cell
    return out


def finding_2_exposure() -> dict:
    """Mean position in the old table: the blend held more, not less, after the rescaling."""
    r = audit_sims.sizing_value()
    return {
        k: {x: r[k][x] for x in ("mean_weight", "loss_over_cap", "loss_over_2x_cap")}
        for k in ("same size for every name", "last 8 reports, shrunk", "implied move and last 8, weighted")
    }


def finding_3_stale() -> dict:
    """Both legs of both expiries low by the same share: does the card notice?"""
    fresh = hand_card.evaluate(base.card(), base.SETTINGS)
    out = {"fresh": {"implied": fresh.implied_abs, "shares": fresh.shares, "notes": list(fresh.notes)}}
    for cut in (0.10, 0.20, 0.30):
        c = copy.deepcopy(base.card())
        for e in ("expiry_1", "expiry_2"):
            for q in hand_card.QUOTES:
                c[e][q] *= 1 - cut
        r = hand_card.evaluate(c, base.SETTINGS)
        out[f"both legs {cut:.0%} low"] = {
            "implied": r.implied_abs,
            "shares": r.shares,
            "notes": list(r.notes),
        }
    c = copy.deepcopy(base.card())
    c["expiry_1"]["call_bid"] *= 0.85
    c["expiry_1"]["call_ask"] *= 0.85
    r = hand_card.evaluate(c, base.SETTINGS)
    out["first call 15% low"] = {"implied": r.implied_abs, "shares": r.shares, "notes": list(r.notes)}
    c = base.card()
    c["quote_time"] = "2027-02-03 11:05"
    try:
        hand_card.evaluate(c, base.SETTINGS)
        out["quote time accepted"] = True
    except hand_card.CardError as e:
        out["quote time accepted"] = f"no: {e}"
    return out


def finding_4_quantile() -> dict:
    q = hand_card.TAIL
    t4 = tdist(4)
    s = math.sqrt(2)
    return {
        "normal": {"P(loss>budget)": norm.cdf(-q), "5% quantile in SDs": -norm.ppf(0.05)},
        "t4": {"P(loss>budget)": t4.cdf(-q * s), "5% quantile in SDs": -t4.ppf(0.05) / s},
        "wording": {"settings": hand_card.SETTINGS_TEMPLATE.splitlines()[2]},
    }


def finding_5_gates() -> dict:
    """Exact E7-1 gate probabilities, against the simulated ones in the audit."""
    sim = {(r["true_usable_rate"], r["day_outage"]): r["pass"] for r in audit_sims.stage1_gate()}
    out = {}
    for (p, o), s in sim.items():
        exact = 0.0
        for up in range(11):
            pu = binom.pmf(up, 10, 1 - o)
            good = binom.sf(8, up, p) if up >= 9 else 0.0
            exact += pu * binom.sf(19, 25, good)
        out[f"rate {p:.0%}, outage {o:.0%}"] = {"simulated": s, "exact": float(exact)}
    return out


def finding_5_lazarus() -> dict:
    """Square roots of the published averages, with the rounding each one carries."""
    iv, text_rv, ret_sd = 0.0033, 0.002, 0.0424
    return {
        "sqrt implied variance 0.0033": math.sqrt(iv),
        "range from rounding": [math.sqrt(0.00325), math.sqrt(0.00335)],
        "sqrt of 0.002 (one digit, text)": math.sqrt(text_rv),
        "SD of returns (Table 1)": ret_sd,
        "variance from Table 1 SD": ret_sd**2,
        "ratio as published before": math.sqrt(iv / 0.0020),
        "ratio with Table 1 SD": math.sqrt(iv) / ret_sd,
        "variance ratio with Table 1 SD": iv / ret_sd**2,
        "median implied SD": math.sqrt(0.0021),
        "average implied SD if variance is lognormal": math.sqrt(iv) * (1 + (0.0035 / iv) ** 2) ** (-1 / 8),
    }


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    res = {
        "about": "State at commit ab98fdf, before any correction. Synthetic.",
        "finding_1_weights": finding_1_weights(),
        "finding_2_exposure": finding_2_exposure(),
        "finding_3_stale": finding_3_stale(),
        "finding_4_quantile": finding_4_quantile(),
        "finding_5_gates": finding_5_gates(),
        "finding_5_lazarus": finding_5_lazarus(),
    }
    text = json.dumps(res, indent=1, default=float)
    if a.out:
        a.out.write_text(text + "\n")
    print(text)


if __name__ == "__main__":
    main()
