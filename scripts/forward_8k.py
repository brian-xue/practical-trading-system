"""H-E2 forward collector: material agreement reaction-continuation events, from 2027-02-01
(docs/prereg/H_E2_FORWARD_SPEC.md, frozen; registry entry HE2 v1).

    uv run python scripts/forward_8k.py record --dry-run   # any time: latest finished day, writes nothing
    uv run python scripts/forward_8k.py record             # each trading evening from 2027-01-29 on
    uv run python scripts/forward_8k.py verify             # private records against the public hashes

Run `record` every trading day between 17:00 New York (14:00 on an early-close day) and 09:30
the next session. It downloads the current S&P 500 list (Wikipedia, cross-checked with the
fja05680 history), the SEC submissions of every member, and Alpaca daily closes, then:

- writes one record for the next session (decision date N) holding every core 1.01 event whose
  reaction window ended at today's close, with its reaction and direction; a night with no event
  still gets an empty record, which shows the collector ran;
- appends events it finds too late (window ended before today and in no record) to a private
  diagnostic list, never to the primary record;
- writes the record privately (data/forward_private/ or PTS_FORWARD_DIR) and its SHA-256 to
  ledger/forward_hashes.jsonl, to commit and push the same evening.

Nothing is traded. Before the activation date only --dry-run runs.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
from _env import alpaca_keys, load_env, redact

from pts import forward
from pts import forward_8k as f8
from pts import forward_registry as reg
from pts.data import alpaca, edgar, eightk
from pts.data import membership as mb
from pts.data.checks import expected_sessions
from pts.data.sec_events import submissions_frame

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "sec"
UA = {"User-Agent": "pts-research/1.0"}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout


def registry_entry() -> dict:
    """The frozen HE2 v1 entry, refusing if the spec file no longer matches its hash."""
    entry = next(
        (
            s
            for s in reg.specs(ROOT / reg.SPEC_LOG)
            if s["strategy_id"] == f8.STRATEGY_ID and s["version"] == f8.VERSION
        ),
        None,
    )
    if entry is None:
        raise SystemExit("HE2 v1 is not in ledger/forward_specs.jsonl; nothing to collect for.")
    sha = hashlib.sha256((ROOT / f8.SPEC).read_bytes()).hexdigest()
    if sha != entry["spec_sha256"]:
        raise SystemExit(
            f"{f8.SPEC} changed since it was frozen (hash {sha[:12]} vs {entry['spec_sha256'][:12]})."
        )
    return entry


def recorded_accessions(root: Path) -> set[str]:
    out: set[str] = set()
    for p in sorted((root / f8.SIGNAL_ID).glob("*.json")) if (root / f8.SIGNAL_ID).exists() else []:
        rec = json.loads(p.read_text())
        out |= {e["accession"] for e in rec.get("extra", {}).get("events", [])}
    late = root / f"{f8.SIGNAL_ID}_late.jsonl"
    if late.exists():
        out |= {json.loads(x)["accession"] for x in late.read_text().splitlines() if x.strip()}
    return out


def membership() -> tuple[dict[int, list[str]], dict]:
    """cik -> member tickers, from the current Wikipedia list, with the fja05680 history as a
    cross-check and SEC's ticker file for CIKs."""
    import requests

    wiki = requests.get(mb.WIKIPEDIA_RAW, timeout=60, headers=UA)
    wiki.raise_for_status()
    current = mb.parse_wikipedia_current(wiki.text)
    info: dict = {"source": "Wikipedia current constituents", "members": len(current)}
    try:
        fja = requests.get(mb.FJA05680_URL, timeout=60, headers=UA)
        fja.raise_for_status()
        changes = mb.parse_changes_csv(fja.text)
        latest = changes.iloc[-1]
        info["fja05680_last_change"] = str(changes.index[-1].date())
        info["only_in_wikipedia"] = sorted(current - latest)
        info["only_in_fja05680"] = sorted(latest - current)
    except Exception as exc:  # the cross-check is informative only
        info["fja05680_error"] = type(exc).__name__
    if len(current) < 490:
        raise SystemExit(f"the Wikipedia list has {len(current)} members; refusing (page format changed?)")
    client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=5.0)
    tickers = client.ticker_list()
    cik_symbols: dict[int, list[str]] = {}
    unmapped = []
    for t in sorted(current):
        cik = tickers.get(t) or tickers.get(t.replace(".", "-")) or tickers.get(t.replace(".", ""))
        if cik is None:
            unmapped.append(t)
        else:
            cik_symbols.setdefault(int(cik), []).append(t)
    info["unmapped_tickers"] = unmapped
    return cik_symbols, info


def record(a: argparse.Namespace) -> int:
    now = datetime.now(UTC)
    entry = registry_entry()
    activation = pd.Timestamp(entry["activation_date"])
    today = pd.Timestamp(now).tz_convert(f8.NY).normalize().tz_localize(None)
    sessions = expected_sessions(today - pd.Timedelta(days=90), today + pd.Timedelta(days=60))
    close_hours = edgar.session_close_hours(sessions)
    try:
        t, n = f8.run_window(now, sessions, close_hours, allow_late=a.dry_run)
    except f8.WindowError as exc:
        print(exc)
        return 2
    if a.dry_run:
        print(f"dry run: reaction windows ending {t.date()} (decision date {n.date()}); writes nothing")
    if n < activation and not a.dry_run:
        print(f"HE2 v1 activates {activation.date()}; until then use --dry-run (decision date {n.date()}).")
        return 2
    root = forward.private_dir()
    if not a.dry_run and (root / f8.SIGNAL_ID / f"{n.date()}.json").exists():
        print(f"the record for {n.date()} is already written; records are write-once. Run verify.")
        return 0
    if not a.dry_run and _git("status", "--porcelain", "--", f8.SPEC, "src", "scripts/forward_8k.py").strip():
        print("Commit or discard local changes to the code first, so the record names the exact code.")
        return 2
    load_env()
    keys = alpaca_keys()
    if not keys or not os.getenv("SEC_USER_AGENT"):
        print("Set ALPACA_API_KEY_ID, ALPACA_API_SECRET_KEY and SEC_USER_AGENT in .env.")
        return 1
    try:
        cik_symbols, minfo = membership()
        print(
            f"  members {minfo['members']} tickers -> {len(cik_symbols)} companies; "
            f"no SEC CIK for {minfo['unmapped_tickers'] or 'none'}; "
            f"only in Wikipedia {minfo.get('only_in_wikipedia', '?')}, "
            f"only in fja05680 {minfo.get('only_in_fja05680', '?')}"
        )
        client = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=5.0)
        frames, fails = [], []
        since = today - pd.Timedelta(days=f8.LOOKBACK_DAYS)
        for i, cik in enumerate(sorted(cik_symbols), 1):
            try:
                # main file only: the last 1,000 filings, refreshed tonight
                subs = submissions_frame([client.get(edgar.SUBMISSIONS_URL.format(cik=cik)).json()])
            except Exception as exc:
                fails.append({"cik": cik, "error": type(exc).__name__})
                continue
            subs = subs[subs["filing_date"] >= since]
            if len(subs):
                frames.append(eightk.eightk_events(subs, cik))
            if i % 100 == 0:
                print(f"  submissions {i}/{len(cik_symbols)}", flush=True)
    except SystemExit:
        raise
    except Exception as exc:
        print(f"download failed: {type(exc).__name__}: {redact(str(exc))[:200]}")
        return 1
    if len(fails) > 10:
        print(f"{len(fails)} member submissions failed to download; refusing to write a partial record.")
        return 1
    filings = pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
    if filings.empty:
        events, steps = (
            pd.DataFrame(columns=["accession", "reaction_window_end", "portfolio_entry_session"]),
            {},
        )
    else:
        filings["acceptance_local"] = edgar.acceptance_local(filings["acceptance_raw"], f8.ACCEPTANCE_READING)
        events, steps = f8.candidates(filings, set(cik_symbols), sessions, close_hours)
    due, missed = f8.split_due_and_late(events, t, recorded_accessions(root), activation)
    rows, skipped = pd.DataFrame(), []
    if len(due):
        syms = sorted({s for c in due["cik"] for s in cik_symbols.get(int(c), [])} | {"SPY"})
        start = pd.Timestamp(due["reaction_window_start"].min()).date()
        try:
            bars = alpaca.fetch_daily_bars(alpaca.make_client(*keys), syms, start, t.date(), fetched_at=now)
        except Exception as exc:
            print(f"Alpaca download failed: {type(exc).__name__}: {redact(str(exc))[:200]}")
            return 1
        rows, skipped = f8.reactions(due, bars[["symbol", "session", "close"]], cik_symbols)
    print(f"session {t.date()} closed; record for decision date {n.date()}")
    print(f"  filter steps: {steps}")
    print(f"  due: {len(due)}, recorded: {len(rows)}, skipped: {len(skipped)}, found late: {len(missed)}")
    for s in skipped:
        print(f"    skipped {s}")
    if len(rows):
        print(rows[["symbol", "accession", "reaction", "direction"]].to_string(index=False))
    if fails:
        print(f"  submissions failed for {len(fails)} CIKs: {[x['cik'] for x in fails]}")
    if a.dry_run:
        print("dry run: nothing written.")
        return 0
    commit = _git("rev-parse", "--short", "HEAD").strip()
    extra = {
        "prereg_sha256": entry["spec_sha256"],
        "reaction_window_end": str(t.date()),
        "events": rows.to_dict("records"),
        "skipped": skipped,
        "filter_steps": steps,
        "membership": minfo,
        "submission_failures": fails,
        "acceptance_reading": f8.ACCEPTANCE_READING,
        "entry_bar_rule": "entry-session bar checked when the outcome is valued",
    }
    rec = forward.write_record(
        signal_id=f8.SIGNAL_ID,
        decision_date=n,
        predictions=pd.DataFrame({"symbol": rows.get("symbol", []), "score": rows.get("reaction", [])}),
        weights=pd.DataFrame({"symbol": rows.get("symbol", []), "weight": rows.get("direction", [])}),
        model_version=f"{f8.SIGNAL_ID}@{commit}",
        snapshot_id=f"live-{now.strftime('%Y%m%dT%H%M%SZ')}",
        data_through=t,
        public_log=ROOT / forward.PUBLIC_LOG,
        now=now,
        extra=extra,
    )
    if len(missed):
        late = root / f"{f8.SIGNAL_ID}_late.jsonl"
        with late.open("a") as fh:
            for r in missed.itertuples(index=False):
                fh.write(
                    json.dumps(
                        {
                            "accession": str(r.accession),
                            "cik": int(r.cik),
                            "reaction_window_end": str(r.reaction_window_end),
                            "portfolio_entry_session": str(r.portfolio_entry_session),
                            "found_at": now.isoformat(timespec="seconds"),
                            "label": "late",
                        },
                        sort_keys=True,
                    )
                    + "\n"
                )
    print(f"record {n.date()} written, sha256 {rec['sha256'][:16]}. Commit and push the hash tonight:")
    print(f'  git add ledger/forward_hashes.jsonl && git commit -m "HE2 record {n.date()}" && git push')
    return 0


def verify(a: argparse.Namespace) -> int:
    out = forward.verify(public_log=ROOT / forward.PUBLIC_LOG)
    print(out)
    return 0 if not out["problems"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("record")
    r.add_argument("--dry-run", action="store_true")
    sub.add_parser("verify")
    a = ap.parse_args(argv)
    return record(a) if a.cmd == "record" else verify(a)


if __name__ == "__main__":
    raise SystemExit(main())
