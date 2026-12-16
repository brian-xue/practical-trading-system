"""S2-0: availability timestamps for every dataset in every local snapshot.

For each dataset this applies the rule in ``pts.data.availability.AVAILABILITY_RULES`` and
reports how exact the rule is, how many records it covers, how many have no public time,
and the lag from the record's own date to when it was public. A dataset without a rule is
listed under ``missing_rule`` so it cannot reach a backtest unnoticed.

Writes reports/s2_0/availability__<snapshot>.json (statistics only, no prices).

    uv run python scripts/s2_0_availability.py              # every snapshot under data/snapshots
    uv run python scripts/s2_0_availability.py --snapshot ID
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from pts.data import availability as av
from pts.data.store import DEFAULT_ROOT, load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "reports" / "s2_0"
FILING_DATES = ROOT / "reports" / "audit" / "nport_filing_dates.json"

# The column each dataset's records are dated by, to measure the lag to public time.
RECORD_DATE = {
    "bars": "session",
    "factors": "session",
    "momentum_factor": "session",
    "membership": "start",
    "holdings": "report_date",
    "earnings_events": "filing_date",
    "insider_purchases": "filing_date",
    "issuers": "start",
}


def _filing_dates(path: Path) -> dict[str, dict]:
    if not path.exists():
        return {}
    funds = json.loads(path.read_text())["funds"]
    return {f: av.load_filing_dates(path, f) for f in funds}


def dataset_report(name: str, rule_name: str, df: pd.DataFrame, filing_dates: dict) -> dict:
    rule = av.availability_rule(rule_name)
    out = {"rule_name": rule_name, "status": rule["status"], "rule": rule["rule"], "records": len(df)}
    try:
        pub = av.public_from(rule_name, df, filing_dates)
    except (KeyError, ValueError) as e:
        out["error"] = str(e)
        return out
    out["missing_public_time"] = int(pub.isna().sum())
    date_col = RECORD_DATE.get(rule_name, "start" if rule_name.startswith("membership_") else None)
    if date_col and date_col in df.columns:
        rec = pd.to_datetime(df[date_col]).dt.normalize()
        lag = (pub.dt.tz_convert(av.NY).dt.tz_localize(None).dt.normalize() - rec).dt.days.dropna()
        if len(lag):
            out["lag_days"] = {
                "min": int(lag.min()),
                "median": float(lag.median()),
                "p95": float(lag.quantile(0.95)),
                "max": int(lag.max()),
            }
            out["negative_lag_records"] = int((lag < 0).sum())
    if rule_name.startswith("membership_") or (rule_name == "membership" and "end" in df.columns):
        ends = df["end"].notna().sum() if "end" in df.columns else 0
        out["closed_spells"] = int(ends)
    return out


def snapshot_report(path: Path, filing_dates: dict) -> dict:
    manifest, data = load_snapshot(path)
    cfg = manifest.get("config") or {}
    primary = cfg.get("primary")
    report = {
        "snapshot": path.name,
        "config_name": cfg.get("name"),
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "datasets": {},
        "missing_rule": [],
    }
    for name, df in data.items():
        rule_name = f"membership_{primary.lower()}" if name == "membership" and primary else name
        try:
            av.availability_rule(rule_name)
        except KeyError:
            report["missing_rule"].append(name)
            continue
        report["datasets"][name] = dataset_report(name, rule_name, df, filing_dates)
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--snapshot", help="snapshot id; default every snapshot under data/snapshots")
    ap.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    ap.add_argument("--filing-dates", type=Path, default=FILING_DATES)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args(argv)
    filing_dates = _filing_dates(a.filing_dates)
    if a.snapshot:
        paths = [resolve_snapshot(a.snapshot, a.root)]
    else:
        paths = sorted(p for p in Path(a.root).iterdir() if (p / "manifest.json").exists())
    if not paths:
        print("no snapshots found", file=sys.stderr)
        return 1
    a.out.mkdir(parents=True, exist_ok=True)
    for p in paths:
        rep = snapshot_report(p, filing_dates)
        target = a.out / f"availability__{p.name}.json"
        target.write_text(json.dumps(rep, indent=1, default=str) + "\n")
        bad = [n for n, d in rep["datasets"].items() if d.get("error") or d.get("missing_public_time")]
        print(
            f"{p.name}: {len(rep['datasets'])} datasets, missing rule {rep['missing_rule']}, problems {bad}"
        )
        print(f"  wrote reports/s2_0/{target.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
