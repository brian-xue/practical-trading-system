"""Cross-check two snapshots of the same symbols from different vendors (e.g. Tiingo vs
Alpaca) on the sessions they share.

For each symbol: correlation of adjusted daily close-to-close returns, annualised return of
each, their difference, and how many days differ by more than 0.5%. Two vendors' adjusted
returns should agree closely; a failure points at a bad adjustment or a data error.
Pass: correlation >= 0.995 and annualised difference within 0.5 percentage points.

Writes reports/data/compare_<a>_vs_<b>.json (committed; no data rows).
Usage:  python scripts/compare_snapshots.py latest:etf_daily_tiingo_v1 latest:etf_daily_v1
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from pts.data.store import load_snapshot, pivot_field, resolve_snapshot


def compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    ca, cb = pivot_field(a, "close"), pivot_field(b, "close")
    out = {}
    for sym in sorted(set(ca.columns) & set(cb.columns)):
        both = pd.concat([ca[sym], cb[sym]], axis=1, keys=["a", "b"]).dropna()
        r = both.pct_change().dropna()
        if len(r) < 20:
            continue
        years = len(r) / 252
        ann = {k: float((1 + r[k]).prod() ** (1 / years) - 1) for k in ("a", "b")}
        corr = float(r["a"].corr(r["b"]))
        diff = ann["a"] - ann["b"]
        out[sym] = {
            "sessions": len(r),
            "first": str(r.index[0].date()),
            "last": str(r.index[-1].date()),
            "daily_corr": corr,
            "ann_return_a": ann["a"],
            "ann_return_b": ann["b"],
            "ann_difference": diff,
            "days_diff_over_0.5pct": int(((r["a"] - r["b"]).abs() > 0.005).sum()),
            "passed": bool(corr >= 0.995 and abs(diff) <= 0.005),
        }
    return out


def main(a: str, b: str) -> int:
    pa, pb = resolve_snapshot(a), resolve_snapshot(b)
    (ma, da), (mb, db) = load_snapshot(pa), load_snapshot(pb)
    result = compare(da["bars"], db["bars"])
    report = {"a": ma["snapshot_id"], "b": mb["snapshot_id"], "symbols": result}
    report["passed"] = bool(result) and all(v["passed"] for v in result.values())
    out_dir = Path(__file__).resolve().parents[1] / "reports" / "data"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"compare_{ma['snapshot_id']}_vs_{mb['snapshot_id']}.json"
    out.write_text(json.dumps(report, indent=2))
    for sym, v in result.items():
        flag = "ok  " if v["passed"] else "FAIL"
        print(
            f"{flag} {sym:4s} corr {v['daily_corr']:.4f}  {v['ann_return_a']:.2%} vs "
            f"{v['ann_return_b']:.2%}  days >0.5% apart: {v['days_diff_over_0.5pct']}"
        )
    print(f"passed={report['passed']}  report: {out}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
