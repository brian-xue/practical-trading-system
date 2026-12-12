"""H-2 data and code checks that are not trials (nothing goes in the ledger):

1. Replication: the gross monthly return of our momentum long-short (top minus bottom
   quintile of eligible S&P 500 names by 12-1 return) against Ken French's UMD factor.
   Pre-registered: correlation >= 0.5, else suspect our data or code before any H-2 result.
2. Survivorship: gross monthly equal-weight return of point-in-time members versus today's
   members applied backwards (the naive universe), annualised.
3. Universe size by year and the reused-ticker segments the panel dropped.

Usage:  python scripts/h2_checks.py [--snapshot latest:sp500_daily_v1]
Writes reports/h2/checks__<snapshot>.json (statistics only; no prices).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from _env import read_yaml

from pts.data.panel import build_member_panel
from pts.data.store import load_snapshot, resolve_snapshot
from pts.strategies.cross_section import equal_weight_eligible, long_short_spread, momentum_scores

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "experiments" / "h2_base.yaml"
UMD_MIN_CORRELATION = 0.5


def _panel(bars, spells, cfg, mode):
    rule = cfg["membership_universe"]
    return build_member_panel(
        bars,
        spells,
        start=pd.Timestamp(cfg["data"]["start"]),
        end=pd.Timestamp(cfg["data"]["end"]),
        extra_symbols=list(rule.get("extra_symbols", [])),
        mode=mode,
        min_history=int(rule["min_history"]),
        history_slack=int(rule["history_slack"]),
        gap_sessions=int(rule["gap_sessions"]),
    )


def _monthly_ew(panel) -> pd.Series:
    w = equal_weight_eligible(panel.eligible)
    px = panel.close.loc[w.index]
    fwd = (px.shift(-1) / px - 1.0).shift(1)  # return over the month after each decision
    return (w.shift(1) * fwd).sum(axis=1, min_count=1).dropna()


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--snapshot", default=None)
    a = p.parse_args()
    cfg = read_yaml(BASE)
    snap = resolve_snapshot(a.snapshot or cfg["data"]["snapshot"])
    manifest, data = load_snapshot(snap)
    bars, spells = data["bars"], data["membership"]
    synthetic = bool((bars["source"] == "synthetic").any())
    first = pd.Timestamp(cfg["data"]["first_decision"])

    pit = _panel(bars, spells, cfg, "point_in_time")
    report: dict = {"data_snapshot": manifest["snapshot_id"], "window": cfg["data"], "universe": pit.info}
    n_elig = pit.eligible.sum(axis=1)
    report["eligible_median_by_year"] = {
        int(y): float(v) for y, v in n_elig.groupby(n_elig.index.year).median().items()
    }

    params = cfg.get("strategy", {}).get("params", {})
    scores = momentum_scores(pit.close, 252, 21)
    spread = long_short_spread(pit.close, scores, pit.eligible, q=params.get("top", 0.2))
    spread = spread[spread.index > first]
    umd = None
    if "momentum_factor" in data:
        mom = data["momentum_factor"].set_index("session")["mom"]
        monthly = (1 + mom).groupby(mom.index.to_period("M")).prod() - 1
        ours = pd.Series(spread.to_numpy(), index=spread.index.to_period("M"))
        both = pd.concat([ours, monthly], axis=1, keys=["ours", "umd"]).dropna()
        corr = float(both["ours"].corr(both["umd"])) if len(both) > 2 else float("nan")
        umd = {
            "months": len(both),
            "correlation": corr,
            "threshold": UMD_MIN_CORRELATION,
            "passes": bool(corr >= UMD_MIN_CORRELATION),
            "ours_mean_monthly": float(both["ours"].mean()),
            "umd_mean_monthly": float(both["umd"].mean()),
        }
    report["momentum_vs_ken_french_umd"] = umd

    cur = _panel(bars, spells, cfg, "current")
    ew_pit, ew_cur = _monthly_ew(pit), _monthly_ew(cur)
    both = pd.concat([ew_pit, ew_cur], axis=1, keys=["pit", "current"]).dropna()
    both = both[both.index > first]
    report["survivorship_gross_ew"] = {
        "months": len(both),
        "pit_ann_return": float((1 + both["pit"]).prod() ** (12 / len(both)) - 1) if len(both) else None,
        "current_ann_return": float((1 + both["current"]).prod() ** (12 / len(both)) - 1)
        if len(both)
        else None,
        "ann_gap": float(12 * (both["current"] - both["pit"]).mean()) if len(both) else None,
        "monthly_gap_t": float(
            (both["current"] - both["pit"]).mean()
            / ((both["current"] - both["pit"]).std(ddof=1) / np.sqrt(len(both)))
        )
        if len(both) > 2
        else None,
    }

    print(f"snapshot {manifest['snapshot_id']}{'  [SYNTHETIC]' if synthetic else ''}")
    print(f"eligible names, median by year: {report['eligible_median_by_year']}")
    print(f"reused-ticker segments dropped: {len(pit.info['reused_segments_dropped'])}")
    if umd:
        print(
            f"momentum long-short vs Ken French UMD: corr {umd['correlation']:.2f} "
            f"over {umd['months']} months "
            f"({'passes' if umd['passes'] else 'FAILS'} the {UMD_MIN_CORRELATION} check); mean monthly "
            f"ours {umd['ours_mean_monthly']:+.2%}, UMD {umd['umd_mean_monthly']:+.2%}"
        )
    s = report["survivorship_gross_ew"]
    if s["months"]:
        print(
            f"equal weight, gross: point-in-time {s['pit_ann_return']:.2%}/yr, today's members "
            f"{s['current_ann_return']:.2%}/yr, survivorship gap {s['ann_gap']:+.2%}/yr "
            f"(t {s['monthly_gap_t']:.1f})"
        )
    if synthetic:
        print("synthetic data: report not written")
        return 0
    out = ROOT / "reports" / "h2" / f"checks__{manifest['snapshot_id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str))
    print(f"report: {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
