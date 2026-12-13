"""Stage 1 audit, issues P1-6 and P1-7 and P2-11, from the committed ledger and run reports
only (no market data needed):

1. Trial classes. Every ledger row gets one role: discovery (a pre-registered primary of a
   new hypothesis), confirmatory (a pre-registered test of an earlier result on data it did
   not use), robustness (the same rule under other costs, parameters or windows),
   reproduction (the same trial rerun, same result: not a new trial), diagnostic (a run
   that measures a data property, not a strategy), or control (a no-learning comparison).
   Roles come from ROLES below, written from the pre-registrations in configs/experiments.
2. Minimum detectable effects. For each strategy-vs-equal-weight Sharpe difference: the
   bootstrap standard error (95% interval width / 3.92), the smallest true difference the
   design would detect with 80% power at a two-sided 5% level (2.80 x SE), and a
   non-superiority check: is the one-sided 95% upper bound (difference + 1.645 SE) below a
   smallest economically meaningful improvement of 0.10, 0.20 or 0.30 Sharpe?
3. The H-2 survivorship figure: the gap between compound annual returns against the gap
   between average monthly returns x 12.

Writes reports/audit/ledger_audit.json and prints a summary.
"""

from __future__ import annotations

import glob
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "audit" / "ledger_audit.json"
Z80, Z975, Z95 = 0.8416, 1.95996, 1.6449
SESOI = (0.10, 0.20, 0.30)

ROLES = {
    "H-1-0001": ("discovery", "v0 trend + vol target, 2017+"),
    "H-1-0002": ("reproduction", "H-1-0001 rerun on a clean commit, identical result"),
    "H-1-0003": ("robustness", "single 3-month lookback"),
    "H-1-0004": ("robustness", "single 6-month lookback"),
    "H-1-0005": ("robustness", "single 12-month lookback"),
    "H-1-0006": ("robustness", "no trading band"),
    "H-1-0007": ("robustness", "costs x3"),
    "H-1-0008": ("robustness", "20% target vol"),
    "H-1-0009": ("robustness", "portfolio-level vol target, a sensitivity run that became the v1 design"),
    "H-1-0010": ("confirmatory", "v0 on 2007-2016, data the 2017+ runs did not use"),
    "H-1-0011": ("confirmatory", "v1 on 2007-2016"),
    "H-1-0012": ("robustness", "v0 2007-2026 (overlaps 0001 and 0010)"),
    "H-1-0013": ("robustness", "v1 2007-2026 (overlaps 0009 and 0011)"),
    "H-1-0014": ("reproduction", "H-1-0010 on the cloud worker"),
    "H-1-0015": ("reproduction", "H-1-0011 on the cloud worker"),
    "H-1-0016": ("reproduction", "H-1-0012 on the cloud worker"),
    "H-1-0017": ("reproduction", "H-1-0013 on the cloud worker"),
    "H-3-0001": ("discovery", "HAR sizing of v0, 2007-2016"),
    "H-3-0002": ("discovery", "HAR sizing of v1, 2007-2016"),
    "H-3-0003": ("robustness", "HAR v0, 2007-2026"),
    "H-3-0004": ("robustness", "HAR v1, 2007-2026"),
    "H-2-0001": ("discovery", "S&P 500 PIT momentum"),
    "H-2-0002": ("discovery", "S&P 500 PIT low vol"),
    "H-2-0003": ("robustness", "momentum, 10 bps"),
    "H-2-0004": ("robustness", "low vol, 10 bps"),
    "H-2-0005": ("diagnostic", "momentum on today's members: measures survivorship bias"),
    "H-4-0001": ("discovery", "earnings drift"),
    "H-4-0002": ("discovery", "insider purchases"),
    "H-4-0003": ("robustness", "earnings drift, 10 bps"),
    "H-4-0004": ("robustness", "insider purchases, 10 bps"),
    "H-6-0001": ("discovery", "S&P 500 gbm ranking"),
    "H-6-0002": ("discovery", "S&P 500 ridge ranking"),
    "H-6-0003": ("robustness", "gbm, 10 bps"),
    "H-6-0004": ("robustness", "ridge, 10 bps"),
    "H-6-0005": ("control", "equal-weight composite of the same features, no learning"),
    "H-7-0001": ("discovery", "Russell 2000 momentum"),
    "H-7-0002": ("discovery", "Russell 2000 low vol"),
    "H-7-0003": ("discovery", "Russell 2000 gbm ranking"),
    "H-7-0004": ("robustness", "momentum, 25 bps"),
    "H-7-0005": ("robustness", "low vol, 25 bps"),
    "H-7-0006": ("robustness", "gbm, 25 bps"),
    "H-8-0001": ("discovery", "loser filter on volatility; idea suggested by H-7 on the same data"),
    "H-8-0002": ("discovery", "loser filter on gbm; same data as H-7-0003"),
    "H-8-0003": ("robustness", "filter_vol, 25 bps"),
    "H-8-0004": ("robustness", "filter_gbm, 25 bps"),
    "H-8-0005": ("robustness", "filter_vol drops 10%"),
    "H-8-0006": ("robustness", "filter_vol drops 30%"),
}

NEW_TRIAL_ROLES = ("discovery", "confirmatory", "control")


def main() -> int:
    rows = [json.loads(line) for line in (ROOT / "ledger" / "trials.jsonl").read_text().splitlines() if line]
    roles = {}
    for r in rows:
        t = r["trial_id"]
        if r.get("purpose") == "audit_correction":
            # Stage 1 audit reruns with corrected data (configs/experiments/audit/): the same
            # strategies, so they add no new idea to the family; reported beside the originals
            role, note = "correction", "audit rerun with corrected data, same strategy"
        elif t not in ROLES:
            print(f"no role written for {t}")
            return 1
        else:
            role, note = ROLES[t]
        roles[t] = {
            "role": role,
            "note": note,
            "experiment": r["experiment"],
            "idea_source": r["idea_source"],
        }
    counts: dict[str, int] = {}
    for v in roles.values():
        counts[v["role"]] = counts.get(v["role"], 0) + 1

    mde = {}
    for f in sorted(glob.glob(str(ROOT / "reports" / "runs" / "*.json"))):
        d = json.loads(Path(f).read_text())
        for bench, s in d.get("sharpe_difference_vs", {}).items():
            if not bench.startswith("equal_weight"):
                continue
            lo, hi = s["bootstrap_ci95"]
            se = (hi - lo) / (2 * Z975)
            diff = s["difference"]
            upper = diff + Z95 * se
            mde[d["trial_id"]] = {
                "role": roles.get(d["trial_id"], {}).get("role"),
                "benchmark": bench,
                "difference": round(diff, 3),
                "ci95": [round(lo, 3), round(hi, 3)],
                "se": round(se, 3),
                "return_correlation": round(s["return_correlation"], 3),
                "mde80": round((Z975 + Z80) * se, 3),
                "upper95_one_sided": round(upper, 3),
                "rules_out_improvement_of": {str(x): bool(upper < x) for x in SESOI},
            }

    h2 = json.loads((ROOT / "reports" / "h2" / "checks__20261212-8e232d919190.json").read_text())
    s = h2["survivorship_gross_ew"]
    surv = {
        "pit_cagr": s["pit_ann_return"],
        "current_cagr": s["current_ann_return"],
        "cagr_gap": s["current_ann_return"] - s["pit_ann_return"],
        "mean_monthly_gap_x12": s["ann_gap"],
        "months": s["months"],
        "note": "the 4.7% figure is 12 x the mean monthly difference (arithmetic); the CAGRs "
        "differ by 5.4 points because compounding widens the gap. Same 115 months, both gross.",
    }
    out = {"roles": roles, "role_counts": counts, "mde": mde, "h2_survivorship": surv}
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(out, indent=1))

    print(
        f"roles: {counts}; new trials (discovery, confirmatory, control): "
        f"{sum(counts.get(k, 0) for k in NEW_TRIAL_ROLES)}"
    )
    print(
        f"{'trial':9} {'role':12} {'diff':>6} {'se':>5} {'mde80':>6} {'upper':>6}  rules out +0.1/+0.2/+0.3"
    )
    for t, m in mde.items():
        r = m["rules_out_improvement_of"]
        print(
            f"{t:9} {m['role'] or '':12} {m['difference']:6.3f} {m['se']:5.3f} {m['mde80']:6.3f} "
            f"{m['upper95_one_sided']:6.3f}  {r['0.1']!s:5} {r['0.2']!s:5} {r['0.3']!s:5}"
        )
    gap, mean_gap = surv["cagr_gap"], surv["mean_monthly_gap_x12"]
    print(f"H-2 survivorship: CAGR gap {gap:.4f}, mean monthly gap x 12 {mean_gap:.4f}")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
