"""S2-0: hand-check material for the largest unresolved one-day moves (plan rev 4, Appendix A).

For each of the N largest unverified stock-months in the Stage 1 audit report (WOLF and FULC
first), this gathers the evidence the plan lists:

  * the move in the snapshot (adjusted as of the snapshot date)
  * the move in a fresh Alpaca download, unadjusted (raw) and adjusted (all), with the
    ticker resolved as of the day before the move and as of a week after it (a change
    shows that Alpaca maps the ticker to a different security)
  * the move in Tiingo, unadjusted and adjusted, with any split factor or dividend nearby
    (Tiingo is a second, independent price source)
  * volume on the day against the 20 sessions before
  * the company's SEC filings within 45 days (8-K items, Form 25/15, merger and
    registration filings), found from Forms 3/4/5 filed under the ticker

Writes reports/s2_0/extreme_moves__<snapshot>.json with ratios, log returns, split factors
and filing metadata only (no price levels), which is committed, and the full price windows
to data/s2_0/ (local, never committed). Classification (genuine, corporate action needing an
adjustment, or data error) is done by hand from this file and recorded with its source in
configs/data/price_corrections.yaml.

Usage:  uv run python scripts/s2_0_extreme_moves.py [--n 20]
Needs Alpaca keys, SEC_USER_AGENT and TIINGO_API_KEY in .env (each part is skipped with a
note if its key is missing). About 60 Alpaca, 20 Tiingo and 40 SEC requests; a minute or two.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from _env import alpaca_keys, load_env, read_yaml, redact

from pts.data import alpaca, edgar, sec_events, tiingo
from pts.data.store import load_snapshot, pivot_field, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
OUT = ROOT / "reports" / "s2_0"
LOCAL = ROOT / "data" / "s2_0"
AUDIT = ROOT / "reports" / "audit"
FORMS = (
    sec_events.MERGER_DOC_FORMS
    + sec_events.DELIST_FORMS
    + sec_events.DEREG_FORMS
    + (
        "S-1",
        "S-3",
        "424B3",
        "424B4",
        "424B5",
        "10-K",
        "10-Q",
        "NT 10-K",
        "NT 10-Q",
        "DEF 14A",
        "PRE 14A",
    )
)
# 8-K items that bear on a price discontinuity: 1.03 bankruptcy, 2.01 acquisition, 3.01 listing,
# 3.03 rights of holders changed, 5.01 control, 5.03 charter amendment (reverse splits), 8.01 other
ITEMS = ("1.01", "1.03", "2.01", "3.01", "3.02", "3.03", "5.01", "5.03", "7.01", "8.01")


def logret(s: pd.Series, d: pd.Timestamp) -> tuple[float, str | None]:
    """log(close on d / close on the previous available session) and that session."""
    s = s.dropna()
    s = s[s > 0]
    if d not in s.index:
        return np.nan, None
    prev = s[s.index < d]
    if prev.empty:
        return np.nan, None
    return float(np.log(s[d] / prev.iloc[-1])), str(prev.index[-1].date())


_Q: dict = {}


def quarter_filings(sec: edgar.SecClient, y: int, q: int) -> pd.DataFrame | None:
    """Ticker filings from one cached Form 3/4/5 zip, parsed once per run."""
    if (y, q) not in _Q:
        try:
            _Q[(y, q)] = edgar.ticker_filings(edgar.read_form345_zip(sec.form345(y, q))["submission"])
        except Exception:
            _Q[(y, q)] = None
    return _Q[(y, q)]


def window(s: pd.Series, d: pd.Timestamp, n: int = 10) -> pd.Series:
    s = s.dropna()
    pos = s.index.searchsorted(d)
    return s.iloc[max(0, pos - n) : pos + n + 1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--snapshot", default=None, help="default: the H-7 small-cap snapshot")
    a = ap.parse_args()
    load_env()

    snap_sel = a.snapshot or read_yaml(ROOT / "configs/experiments/h7_base.yaml")["data"]["snapshot"]
    manifest, ds = load_snapshot(resolve_snapshot(snap_sel))
    snap = manifest["snapshot_id"]
    audit = json.loads((AUDIT / f"stage1_audit__{snap}.json").read_text())
    moves = audit["extremes"]["largest_unverified_stock_months"][: a.n]
    close = pivot_field(ds["bars"], "close")
    volume = pivot_field(ds["bars"], "volume")

    keys = alpaca_keys()
    client = alpaca.make_client(*keys) if keys else None
    ttoken = os.getenv("TIINGO_API_KEY", "")
    ua = os.getenv("SEC_USER_AGENT", "")
    sec = edgar.SecClient(ua, RAW) if ua and "@" in ua else None
    fallback = {}
    if sec is not None:
        try:
            fallback = sec.ticker_list()
        except Exception:
            fallback = {}

    notes, out, local = [], [], {}
    if client is None:
        notes.append("Alpaca keys missing: fresh Alpaca prices skipped")
    if not ttoken:
        notes.append("TIINGO_API_KEY missing: Tiingo skipped")
    if sec is None:
        notes.append("SEC_USER_AGENT missing: SEC filings skipped")

    for rank, m in enumerate(moves, 1):
        key, d = m["key"], pd.Timestamp(m["session"])
        rec: dict = {
            "rank": rank,
            "key": key,
            "session": str(d.date()),
            "audit_logret": m["logret"],
            "audit_month_return": m["month_return"],
            "audit_cause": m["cause"],
        }
        lw = {}
        if key in close.columns:
            rec["snapshot_logret"], rec["snapshot_prev_session"] = logret(close[key], d)
            v = volume[key].dropna()
            before = v[v.index < d].tail(20)
            if d in v.index and len(before):
                rec["volume_ratio_vs_20d"] = float(v[d] / before.mean()) if before.mean() > 0 else None
            lw["snapshot_close"] = window(close[key], d)
        lo, hi = (d - pd.Timedelta(days=40)).date(), (d + pd.Timedelta(days=40)).date()
        if client is not None:
            for asof_label, asof in (
                ("asof_before", (d - pd.Timedelta(days=1)).date()),
                ("asof_after", (d + pd.Timedelta(days=7)).date()),
            ):
                for adj in ("raw", "all"):
                    try:
                        b = alpaca.fetch_daily_bars(client, [key], lo, hi, adjustment=adj, asof=asof)
                        s = b.set_index("session")["close"] if len(b) else pd.Series(dtype=float)
                        r, _prev = logret(s, d)
                        rec[f"alpaca_{adj}_{asof_label}_logret"] = r
                        rec[f"alpaca_{adj}_{asof_label}_sessions"] = len(s)
                        rec[f"alpaca_{adj}_{asof_label}_first_last"] = (
                            [str(s.index.min().date()), str(s.index.max().date())] if len(s) else None
                        )
                        lw[f"alpaca_{adj}_{asof_label}"] = window(s, d)
                    except Exception as exc:
                        rec[f"alpaca_{adj}_{asof_label}_error"] = (
                            f"{type(exc).__name__}: {redact(str(exc))[:120]}"
                        )
        if ttoken:
            try:
                recs = tiingo.fetch_tiingo_json(key, lo, hi, ttoken)
                t = pd.DataFrame(recs)
                if len(t):
                    t["session"] = pd.to_datetime(t["date"]).dt.tz_localize(None).dt.normalize()
                    t = t.set_index("session")
                    rec["tiingo_raw_logret"], _ = logret(t["close"], d)
                    rec["tiingo_adj_logret"], _ = logret(t["adjClose"], d)
                    near = t[(t.index >= d - pd.Timedelta(days=30)) & (t.index <= d + pd.Timedelta(days=30))]
                    rec["tiingo_split_factors"] = {
                        str(i.date()): float(x) for i, x in near["splitFactor"].items() if float(x) != 1.0
                    }
                    rec["tiingo_dividends"] = {
                        str(i.date()): float(x) for i, x in near["divCash"].items() if float(x) != 0.0
                    }
                    lw["tiingo_close"] = window(t["close"], d)
                    lw["tiingo_adj_close"] = window(t["adjClose"], d)
                else:
                    rec["tiingo_note"] = "no rows"
            except Exception as exc:
                rec["tiingo_error"] = f"{type(exc).__name__}: {redact(str(exc))[:120]}"
        if sec is not None:
            try:
                tf = []
                for y, q in edgar.quarters(d - pd.Timedelta(days=400), d + pd.Timedelta(days=60)):
                    f = quarter_filings(sec, y, q)
                    if f is None:
                        continue
                    tf.append(f[f["ticker"] == edgar.norm_ticker(pd.Series([key])).iloc[0]])
                f345 = pd.concat(tf, ignore_index=True) if tf else pd.DataFrame()
                spell = pd.DataFrame(
                    {
                        "symbol": [key],
                        "start": [d - pd.Timedelta(days=365)],
                        "end": [d + pd.Timedelta(days=30)],
                    }
                )
                cm = edgar.map_spells_to_cik(spell, f345, end=d) if len(f345) else None
                cik = None if cm is None or pd.isna(cm.at[0, "cik"]) else int(cm.at[0, "cik"])
                rec["cik_method"] = "form345" if cik else None
                if cik is None and edgar.norm_ticker(pd.Series([key])).iloc[0] in fallback:
                    cik, rec["cik_method"] = (
                        int(fallback[edgar.norm_ticker(pd.Series([key])).iloc[0]]),
                        "sec_ticker_list",
                    )
                rec["cik"] = cik
                if cik:
                    if cm is not None:
                        rec["issuer_name"] = cm.at[0, "issuer_name"]
                    fl = sec_events.submissions_frame(sec.submissions(cik))
                    near = fl[
                        (fl["filing_date"] >= d - pd.Timedelta(days=45))
                        & (fl["filing_date"] <= d + pd.Timedelta(days=45))
                    ]
                    keep = near["form"].isin(FORMS) | (
                        near["form"].astype(str).str.startswith("8-K")
                        & near["item_list"].map(lambda xs: bool(set(xs) & set(ITEMS)))
                    )
                    rec["filings"] = [
                        {
                            "form": r.form,
                            "filing_date": str(r.filing_date.date()),
                            "items": ",".join(r.item_list),
                            "accession": r.accessionNumber,
                            "primary_document": r.primaryDocument,
                        }
                        for r in near[keep].itertuples(index=False)
                    ]
            except Exception as exc:
                rec["sec_error"] = f"{type(exc).__name__}: {redact(str(exc))[:120]}"
        # automatic hints only; the classification is done by hand
        hints = []
        raw = rec.get("alpaca_raw_asof_before_logret")
        adj = rec.get("alpaca_all_asof_before_logret")
        snapr = rec.get("snapshot_logret")
        if (
            adj is not None
            and snapr is not None
            and np.isfinite(adj)
            and np.isfinite(snapr)
            and abs(adj - snapr) > 0.2
        ):
            hints.append(
                "fresh adjusted move differs from the snapshot: adjustment changed since the snapshot"
            )
        if (
            raw is not None
            and adj is not None
            and np.isfinite(raw)
            and np.isfinite(adj)
            and abs(raw - adj) > 0.2
        ):
            hints.append("raw and adjusted moves differ: a split or adjustment on or near the day")
        if rec.get("tiingo_split_factors"):
            hints.append("Tiingo shows a split factor within 30 days")
        fa, fb = rec.get("alpaca_raw_asof_before_first_last"), rec.get("alpaca_raw_asof_after_first_last")
        if fa and fb and fa != fb:
            hints.append(
                "Alpaca date ranges differ as of before and after: the ticker maps to another security"
            )
        vr = rec.get("volume_ratio_vs_20d")
        if vr is not None and np.isfinite(vr) and vr < 1.0 and snapr is not None and abs(snapr) > 0.5:
            hints.append("volume below its 20-day average on a move over 65%: likely a price-series artifact")
        sec_flags = {
            "1.03": "bankruptcy (8-K 1.03)",
            "3.03": "change in shareholder rights (8-K 3.03)",
            "5.03": "charter change, often a reverse split (8-K 5.03)",
        }
        day = pd.Timestamp(rec["session"])
        for f in rec.get("filings", []):
            fd = pd.Timestamp(f["filing_date"])
            near_day = abs((fd - day).days) <= 5
            if near_day and f["form"].startswith("25"):
                hints.append(f"Form {f['form']} (delisting) filed {f['filing_date']}: old security delisted")
            for it, label in sec_flags.items():
                if near_day and it in str(f.get("items", "")).split(","):
                    hints.append(f"{label} filed {f['filing_date']}")
        if raw is None and adj is None:
            hints.append("no fresh Alpaca bars: ticker may have changed")
        rec["hints"] = sorted(set(hints))
        out.append(rec)
        local[f"{rank:02d}_{key}"] = {
            k: {str(i.date()): float(x) for i, x in s.items()} for k, s in lw.items()
        }
        print(
            f"{rank:2d} {key:6s} {d.date()} snapshot {rec.get('snapshot_logret')} | "
            f"hints: {'; '.join(hints) or '-'}",
            flush=True,
        )

    OUT.mkdir(parents=True, exist_ok=True)
    LOCAL.mkdir(parents=True, exist_ok=True)
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_snapshot": snap,
        "notes": notes,
        "moves": out,
    }
    path = OUT / f"extreme_moves__{snap}.json"
    path.write_text(redact(json.dumps(report, indent=1, default=str)))
    (LOCAL / f"extreme_moves_prices__{snap}.json").write_text(json.dumps(local, indent=1))
    print(
        f"wrote reports/s2_0/{path.name} (committed) and data/s2_0/extreme_moves_prices__{snap}.json (local)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
