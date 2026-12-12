"""H-2 data: S&P 500 point-in-time membership plus daily bars for every member, and a
coverage report that says how much of the survivorship-free universe the free source has.

Usage:  python scripts/download_sp500.py [configs/data/sp500_daily.yaml]
Writes a snapshot under data/snapshots/ (bars, membership spells, factors; never committed)
and reports/h2/coverage__<snapshot>.json (counts and problem tickers only, committed).
Read-only market data; about 750 symbols from Alpaca, a few minutes.
"""

from __future__ import annotations

import hashlib
import json
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import alpaca_keys, load_env, read_yaml

from pts.data import membership as mb
from pts.data.alpaca import bars_frame, fetch_daily_bars, make_client
from pts.data.checks import expected_sessions
from pts.data.coverage import member_day_coverage, spell_coverage, splice_suspects
from pts.data.free_sources import fetch_ff3_daily, fetch_ff_momentum_daily, fetch_text
from pts.data.store import write_snapshot

ROOT = Path(__file__).resolve().parents[1]
SOURCES = {
    "fja05680": mb.FJA05680_URL,
    "hanshof": mb.HANSHOF_URL,
    "wikipedia_current": mb.WIKIPEDIA_RAW,
}
TERMS = {
    "fja05680": "github.com/fja05680/sp500; no licence file; derived from Clenow (Trading Evolved) "
    "and index announcements. Personal research use; not redistributed.",
    "hanshof": "github.com/hanshof/sp500_constituents; MIT licence; derived from Wikipedia.",
    "wikipedia_current": "Wikipedia, CC BY-SA; current constituents table only.",
}


def fetch_membership(cfg: dict) -> tuple[dict[str, pd.Series], frozenset | None, dict]:
    raw_dir = ROOT / "data" / "raw" / "membership"
    raw_dir.mkdir(parents=True, exist_ok=True)
    wanted = [cfg["membership"]["primary"], *cfg["membership"].get("cross_check", [])]
    histories, current, meta = {}, None, {}
    for name in wanted:
        try:
            text = fetch_text(SOURCES[name])
        except Exception as exc:
            if name == cfg["membership"]["primary"]:
                raise
            meta[name] = {"url": SOURCES[name], "error": f"{type(exc).__name__}: {str(exc)[:200]}"}
            continue
        sha = hashlib.sha256(text.encode()).hexdigest()
        (raw_dir / f"{name}__{sha[:12]}.txt").write_text(text)
        meta[name] = {
            "url": SOURCES[name],
            "sha256": sha,
            "terms": TERMS[name],
            "fetched_at": datetime.now(UTC).isoformat(),
        }
        if name == "wikipedia_current":
            current = mb.parse_wikipedia_current(text)
            meta[name]["members"] = len(current)
        else:
            histories[name] = mb.parse_changes_csv(text)
            meta[name]["last_change"] = str(histories[name].index.max().date())
    return histories, current, meta


def fetch_bars(cfg: dict, symbols: list[str], start: date, end: date, fetched_at: datetime):
    client = make_client(*alpaca_keys())
    feed = cfg["alpaca"].get("feed", "sip")
    adj = cfg["alpaca"].get("adjustment", "all")
    failed: list[str] = []

    def get(batch: list[str]) -> list[pd.DataFrame]:
        try:
            return [
                fetch_daily_bars(client, batch, start, end, feed=feed, adjustment=adj, fetched_at=fetched_at)
            ]
        except Exception as exc:
            if len(batch) == 1:
                failed.append(f"{batch[0]}: {type(exc).__name__}: {str(exc)[:120]}")
                return []
            mid = len(batch) // 2
            return get(batch[:mid]) + get(batch[mid:])

    n = int(cfg["alpaca"].get("batch_size", 50))
    frames = []
    for i in range(0, len(symbols), n):
        frames += get(symbols[i : i + n])
        print(f"  bars: {min(i + n, len(symbols))}/{len(symbols)} symbols", flush=True)
    rows = [r for f in frames for r in f.to_dict("records")]
    return bars_frame(rows), failed


def main(config_path: str) -> int:
    load_env()
    if alpaca_keys() is None:
        print("Set ALPACA_API_KEY_ID and ALPACA_API_SECRET_KEY in .env (paper account keys).")
        return 2
    cfg = read_yaml(config_path)
    start = date.fromisoformat(cfg["start"])
    all_sessions = expected_sessions(pd.Timestamp(start), pd.Timestamp(date.today()))
    end = (
        date.fromisoformat(cfg["end"])
        if cfg.get("end")
        else all_sessions[all_sessions < pd.Timestamp(date.today())][-1].date()
    )
    sessions = expected_sessions(pd.Timestamp(start), pd.Timestamp(end), cfg.get("calendar", "XNYS"))
    fetched_at = datetime.now(UTC)

    print("membership ...")
    histories, current, src_meta = fetch_membership(cfg)
    primary = histories[cfg["membership"]["primary"]]
    spells = mb.intervals(primary, start=pd.Timestamp(start))
    spells = spells[spells["start"] <= pd.Timestamp(end)].reset_index(drop=True)
    checks: dict = {}
    for name, other in histories.items():
        if name == cfg["membership"]["primary"]:
            continue
        last = min(primary.index.max(), other.index.max())
        d = mb.compare_sources(primary, other, str(start), str(last.date()))
        checks[f"daily_symmetric_difference_vs_{name}"] = {
            "through": str(last.date()),
            "mean": float(d.mean()),
            "max": int(d.max()),
            "by_year_mean": {str(k.year): round(float(v), 1) for k, v in d.resample("YE").mean().items()},
            "only_in_primary_on_last_day": sorted(mb.members_on(primary, last) - mb.members_on(other, last)),
            "only_in_other_on_last_day": sorted(mb.members_on(other, last) - mb.members_on(primary, last)),
        }
    if current is not None:
        latest = mb.members_on(primary, pd.Timestamp(end))
        checks["primary_latest_vs_wikipedia_current"] = {
            "primary_last_change": str(primary.index.max().date()),
            "only_in_primary": sorted(latest - current),
            "only_in_wikipedia": sorted(current - latest),
        }

    symbols = sorted(set(spells["symbol"]) | set(cfg.get("extra_symbols", [])))
    print(f"bars for {len(symbols)} symbols, {start} .. {end} ...")
    bars, failed = fetch_bars(cfg, symbols, start, end, fetched_at)

    cov = spell_coverage(bars, spells, sessions)
    by_year = member_day_coverage(bars, spells, sessions)
    splices = splice_suspects(bars[bars["symbol"].isin(spells["symbol"])], sessions=sessions)
    no_data = sorted(set(spells["symbol"]) - set(bars["symbol"]))
    left = cov[cov["left_index"]]

    datasets = {"bars": bars, "membership": spells.assign(source=cfg["membership"]["primary"])}
    if cfg.get("factors", {}).get("ken_french_ff3_daily"):
        ff = fetch_ff3_daily()
        datasets["factors"] = ff[(ff.session >= pd.Timestamp(start)) & (ff.session <= pd.Timestamp(end))]
    if cfg.get("factors", {}).get("ken_french_momentum_daily"):
        mom = fetch_ff_momentum_daily()
        datasets["momentum_factor"] = mom[
            (mom.session >= pd.Timestamp(start)) & (mom.session <= pd.Timestamp(end))
        ]

    total_exp, total_cov = int(cov["expected"].sum()), int(cov["covered"].sum())
    report = {
        "window": {"start": str(start), "end": str(end)},
        "membership_sources": src_meta,
        "membership_checks": checks,
        "spells": len(spells),
        "symbols_in_universe": int(spells["symbol"].nunique()),
        "member_days_expected": total_exp,
        "member_day_coverage": round(total_cov / total_exp, 4) if total_exp else None,
        "member_day_coverage_by_year": {str(k): round(float(v), 4) for k, v in by_year.items()},
        "spells_full_coverage": int((cov["coverage"] >= 0.999).sum()),
        "spells_below_95pct": int((cov["coverage"] < 0.95).sum()),
        "spells_with_no_bars": int((cov["covered"] == 0).sum()),
        "left_index_spells": len(left),
        "left_index_member_day_coverage": round(float(left["covered"].sum() / left["expected"].sum()), 4)
        if len(left)
        else None,
        "symbols_with_no_bars": no_data[:100],
        "worst_spells": [
            {k: (str(v.date()) if isinstance(v, pd.Timestamp) else v) for k, v in r.items()}
            for r in cov.sort_values("coverage").head(60).to_dict("records")
            if r["coverage"] < 0.999
        ],
        "splice_suspects": len(splices),
        "splice_examples": [
            {
                "symbol": r["symbol"],
                "session": str(r["session"].date()),
                "kind": r["kind"],
                "value": round(r["value"], 3),
            }
            for r in splices.head(60).to_dict("records")
        ],
        "fetch_failures": failed[:50],
        "terms": "Alpaca market data: personal use, no redistribution. Bars stay in data/ (gitignored).",
    }
    meta = {
        "config": cfg,
        "config_file": config_path,
        "provider": "alpaca",
        "feed_used": cfg["alpaca"].get("feed", "sip"),
        "window": report["window"],
        "fetched_at": fetched_at.isoformat(),
        "membership_sources": src_meta,
        "coverage_summary": {
            k: report[k]
            for k in ("member_day_coverage", "spells_below_95pct", "spells_with_no_bars", "splice_suspects")
        },
    }
    path = write_snapshot(datasets, meta)
    out = ROOT / "reports" / "h2"
    out.mkdir(parents=True, exist_ok=True)
    (out / f"coverage__{path.name}.json").write_text(json.dumps(report, indent=2, default=str))

    print(f"\nsnapshot: {path.name}  ({len(bars)} bar rows, {len(symbols)} symbols)")
    print(
        f"member-day coverage {report['member_day_coverage']:.2%}; by year "
        + ", ".join(f"{k} {v:.1%}" for k, v in report["member_day_coverage_by_year"].items())
    )
    print(
        f"spells {report['spells']}: full {report['spells_full_coverage']}, below 95% "
        f"{report['spells_below_95pct']}, no bars {report['spells_with_no_bars']}; "
        f"left-index spells {report['left_index_spells']} covered "
        f"{report['left_index_member_day_coverage']:.1%}"
    )
    print(f"splice suspects {report['splice_suspects']}; fetch failures {len(failed)}")
    for k, v in checks.items():
        print(f"{k}: " + json.dumps({kk: vv for kk, vv in v.items() if kk != "by_year_mean"})[:400])
    print(f"report: reports/h2/coverage__{path.name}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1] if len(sys.argv) > 1 else "configs/data/sp500_daily.yaml"))
