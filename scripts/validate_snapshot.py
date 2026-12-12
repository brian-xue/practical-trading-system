"""Bench checks on a snapshot before any result from it is trusted.

1. Integrity: reload and re-hash every dataset (load_snapshot raises on mismatch).
2. Data quality: re-run the bar checks against the exchange calendar.
3. Market replication: SPY's adjusted daily return vs the Ken French market return
   (Mkt-RF + RF). They are different portfolios (S&P 500 vs all CRSP stocks), so the check
   is a tolerance band, not equality: daily correlation >= 0.98 and annualised tracking
   difference within 2.5 percentage points. A failure means the price or factor data
   (or our parsing) is wrong somewhere.

Writes validation.json next to the snapshot and a small committed copy (manifest without
data, plus the checks) to reports/data/<snapshot_id>.json, so reports can cite it.

Usage:  python scripts/validate_snapshot.py [snapshot_id|latest|latest:<data config name>]
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from _env import load_env, redact

from pts.data.checks import expected_sessions, validate_bars
from pts.data.store import load_snapshot, pivot_field, resolve_snapshot


def replicate_market(bars: pd.DataFrame, factors: pd.DataFrame) -> dict:
    spy = pivot_field(bars, "close")["SPY"].pct_change()
    ff = factors.set_index("session")
    mkt = ff["mkt_rf"] + ff["rf"]
    both = pd.concat([spy, mkt], axis=1, keys=["spy", "mkt"]).dropna()
    corr = float(both.corr().iloc[0, 1])
    years = len(both) / 252
    ann = lambda r: float((1 + r).prod() ** (1 / years) - 1)  # noqa: E731
    diff = ann(both["spy"]) - ann(both["mkt"])
    te = float((both["spy"] - both["mkt"]).std() * np.sqrt(252))
    return {
        "days": len(both),
        "daily_corr": corr,
        "spy_ann_return": ann(both["spy"]),
        "ff_market_ann_return": ann(both["mkt"]),
        "ann_difference": diff,
        "tracking_error": te,
        "passed": bool(corr >= 0.98 and abs(diff) <= 0.025),
    }


def main(snapshot: str) -> int:
    load_env()
    path = resolve_snapshot(snapshot)
    manifest, data = load_snapshot(path)  # integrity check happens here
    bars = data["bars"]
    w = manifest.get("window", {})
    sessions = expected_sessions(
        pd.Timestamp(w.get("start", bars.session.min())),
        pd.Timestamp(w.get("end", bars.session.max())),
    )
    quality = validate_bars(bars, sessions)
    report = {
        "snapshot_id": manifest["snapshot_id"],
        "integrity": "ok",
        "quality_valid": quality.valid,
        "quality": quality.to_dict(),
    }
    if "factors" in data and "SPY" in set(bars.symbol):
        report["market_replication"] = replicate_market(bars, data["factors"])
    out = path / "validation.json"
    out.write_text(json.dumps(report, indent=2, default=str))
    if not (bars["source"] == "synthetic").all():  # synthetic checks stay local
        tracked = Path(__file__).resolve().parents[1] / "reports" / "data"
        tracked.mkdir(parents=True, exist_ok=True)
        summary = {"manifest": manifest, "validation": report}
        (tracked / f"{manifest['snapshot_id']}.json").write_text(
            redact(json.dumps(summary, indent=2, default=str))
        )
    rep = report.get("market_replication", {})
    print(f"snapshot {manifest['snapshot_id']}: integrity ok, quality valid={quality.valid}")
    if rep:
        print(
            f"market replication passed={rep['passed']} corr={rep['daily_corr']:.4f} "
            f"SPY {rep['spy_ann_return']:.2%} vs FF mkt {rep['ff_market_ann_return']:.2%} "
            f"(diff {rep['ann_difference']:+.2%}, TE {rep['tracking_error']:.2%})"
        )
    print(f"report: {out}")
    ok = quality.valid and rep.get("passed", True)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "latest"))
