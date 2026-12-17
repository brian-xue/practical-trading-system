"""Feasibility probe for a longer large-cap history (S&P 500, 2008-2016).

Reads no prices. It measures whether the free sources we already use could give a
point-in-time S&P 500 stock panel for 2008-2016, a period no Stage 1 or Stage 2 test has
inspected at stock level:
- membership spells from the fja05680/sp500 change file (already used for 2016+);
- whether each spell's ticker is listed in Tiingo's public supported-tickers file with dates
  that cover the spell, and how many tickers are reused (one symbol, several listings);
- how many of those symbols already have a CIK in the XBRL CIK map (fundamentals from 2009);
- how many Tiingo requests a full download would need, against the free-tier limits that Brian
  confirms on his account page (the numbers below are inputs, not facts we measured).
Also (2026-12-17 brief): coverage by year and sector, coverage of spells that ended in a removal
and of symbols whose listing ended near it (delisted), symbol reuse and ambiguous listings,
XBRL and CIK availability by year, an estimate of storage, and how covered and uncovered spells
differ. No price, return or strategy result is read.
Writes reports/s2_review/history_probe.json.

Usage:  python scripts/history_probe.py [--per-month-symbols 500] [--per-day-requests 1000]
                                        [--price-sample 40] [--years 2017-2021]

Audit additions (2026-12-17 07:32Z brief, Amendment 3 of the validation plan):
- `period_usability`: 2008-2011 and 2012-2016 judged separately against fixed thresholds;
- `measured_vs_projected`: which numbers come from the files read and which are projections;
- `price_gap_sample` (optional, --price-sample N, needs TIINGO_API_KEY): N spells drawn with a
  fixed seed (half covered, half removed-from-index) whose daily bars are downloaded only to count
  sessions with no bar inside the member spell. Bars are not kept and no return is computed.
"""

from __future__ import annotations

import argparse
import io
import json
import math
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd
import requests

from pts.data import membership, sic
from pts.data.store import load_snapshot, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]
TIINGO_TICKERS = "https://apimedia.tiingo.com/docs/tiingo/daily/supported_tickers.zip"
START, END = pd.Timestamp("2008-01-01"), pd.Timestamp("2016-12-31")
# Spell ends are exclusive, so the window ends at the start of the day after END. Clipping to END
# itself dropped 2016-12-31 and left no members at the 2016 year end (XBRL check for 2016 was None).
END_EXCL = END + pd.Timedelta(days=1)


def set_window(lo: int, hi: int) -> None:
    """Probe another calendar window (e.g. 2017-2021) under the same thresholds; the window is
    judged as one block. The default 2008-2016 run keeps its two blocks."""
    global START, END, END_EXCL, BLOCKS
    START, END = pd.Timestamp(lo, 1, 1), pd.Timestamp(hi, 12, 31)
    END_EXCL = END + pd.Timedelta(days=1)
    BLOCKS = {f"{lo}_{hi}": (lo, hi)}


UA = {"User-Agent": "practical-trading-system research (personal use)"}


def tiingo_table(raw: bytes) -> pd.DataFrame:
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        name = next(n for n in z.namelist() if n.endswith(".csv"))
        # keep_default_na=False: tickers such as "NA" or "NULL" are real symbols, not missing values
        t = pd.read_csv(z.open(name), keep_default_na=False, na_values=[""])
    t = t[t["assetType"].fillna("").astype(str).str.lower().eq("stock")].copy()
    t = t[t["ticker"].notna() & t["ticker"].astype("string").str.strip().ne("")].copy()
    t["symbol"] = t["ticker"].astype("string").map(membership.normalise_ticker)
    t["startDate"] = pd.to_datetime(t["startDate"], errors="coerce")
    t["endDate"] = pd.to_datetime(t["endDate"], errors="coerce")
    return t


MISS_REASONS = ("not_listed", "listing_dates_missing", "split_listings", "starts_late", "ends_early", "both")


def miss_reason(g: pd.DataFrame | None, a: pd.Timestamp, b: pd.Timestamp, tol: pd.Timedelta) -> str:
    """Why a spell is not covered (audit 2026-12-17, diagnostic only; the coverage rule is unchanged).

    not_listed: the symbol is absent from the list (renamed, reused or dropped names land here);
    listing_dates_missing: a listing has no start or end date, so no span can be checked;
    split_listings: the union of the symbol's listings spans the spell but no single listing does;
    starts_late / ends_early / both: the listings miss the start, the end, or both."""
    if g is None:
        return "not_listed"
    if g["startDate"].isna().any() or g["endDate"].isna().any():
        return "listing_dates_missing"
    lo, hi = g["startDate"].min(), g["endDate"].max()
    late, early = lo > a + tol, hi < b - tol
    if not late and not early:
        return "split_listings"
    return "both" if late and early else ("starts_late" if late else "ends_early")


def miss_breakdown(cov: pd.DataFrame) -> dict:
    """Uncovered spells and member-days by reason, overall and for removed spells, plus every uncovered
    symbol with its reason, so renamed or mis-dated names can be checked by hand (no prices read)."""
    days = (cov["b"] - cov["a"]).dt.days
    miss = cov[~cov["covered"]]
    out = {"spells": {}, "member_day_share_of_all": {}, "removed_spells": {}}
    for k in MISS_REASONS:
        m = miss["miss_reason"].eq(k)
        out["spells"][k] = int(m.sum())
        out["member_day_share_of_all"][k] = round(float(days[miss.index[m]].sum() / days.sum()), 4)
        out["removed_spells"][k] = int((m & miss["removed"]).sum())
    out["uncovered_symbols"] = (
        miss.sort_values("symbol")[["symbol", "a", "b", "removed", "miss_reason"]]
        .assign(a=lambda d: d["a"].dt.date.astype(str), b=lambda d: d["b"].dt.date.astype(str))
        .to_dict("records")
    )
    return out


def coverage(spells: pd.DataFrame, tt: pd.DataFrame, tol_days: int = 7) -> pd.DataFrame:
    """Per spell inside START..END: listed (symbol present), covered (some listing spans the
    clipped spell within ``tol_days``), reused (symbol has several listings), ambiguous (two or
    more listings overlap the spell), removed (left the index before END) and delisted_at_removal
    (the symbol's last listing ended within 45 days of leaving: merger, buyout or failure)."""
    s = spells.copy()
    s["a"] = s["start"].clip(lower=START)
    s["b"] = s["end"].fillna(END_EXCL).clip(upper=END_EXCL)
    s = s[s["a"] < s["b"]]
    by = {k: g for k, g in tt.groupby("symbol")}
    tol = pd.Timedelta(days=tol_days)
    out = []
    for r in s.itertuples():
        g = by.get(r.symbol)
        listed = g is not None
        covered = bool(listed and ((g["startDate"] <= r.a + tol) & (g["endDate"] >= r.b - tol)).any())
        reason = "" if covered else miss_reason(g, r.a, r.b, tol)
        overl = int(((g["startDate"] < r.b) & (g["endDate"] > r.a)).sum()) if listed else 0
        removed = pd.notna(r.end) and r.end < END_EXCL
        last_end = g["endDate"].max() if listed else pd.NaT
        delisted = bool(removed and pd.notna(last_end) and abs((last_end - r.end).days) <= 45)
        out.append(
            (
                r.symbol,
                r.a,
                r.b,
                listed,
                covered,
                bool(listed and len(g) > 1),
                overl > 1,
                removed,
                delisted,
                reason,
            )
        )
    cols = [
        "symbol",
        "a",
        "b",
        "listed",
        "covered",
        "reused",
        "ambiguous",
        "removed",
        "delisted_at_removal",
        "miss_reason",
    ]
    return pd.DataFrame(out, columns=cols)


def member_days_by_year(cov: pd.DataFrame) -> dict:
    """Share of member-days covered, per calendar year."""
    out = {}
    for y in range(START.year, END.year + 1):
        lo, hi = pd.Timestamp(y, 1, 1), pd.Timestamp(y + 1, 1, 1)
        d = (cov["b"].clip(upper=hi) - cov["a"].clip(lower=lo)).dt.days.clip(lower=0)
        if d.sum():
            out[y] = {
                "spells": int((d > 0).sum()),
                "covered_share_of_member_days": round(float((d * cov["covered"]).sum() / d.sum()), 4),
            }
    return out


def group_share(cov: pd.DataFrame, col: str, mask: pd.Series) -> dict:
    days = (cov["b"] - cov["a"]).dt.days
    out = {}
    for k, idx in cov[mask].groupby(col).groups.items():
        d = days.loc[idx]
        out[str(k)] = {
            "spells": len(idx),
            "covered_share_of_member_days": round(float((d * cov.loc[idx, "covered"]).sum() / d.sum()), 4)
            if d.sum()
            else None,
        }
    return out


def covered_vs_uncovered(cov: pd.DataFrame) -> dict:
    """How the spells we would miss differ from those we would keep (no prices read)."""
    days = (cov["b"] - cov["a"]).dt.days
    out = {}
    for name, m in (("covered", cov["covered"]), ("uncovered", ~cov["covered"])):
        c = cov[m]
        out[name] = {
            "spells": len(c),
            "removed_before_end_share": round(float(c["removed"].mean()), 4) if len(c) else None,
            "delisted_at_removal_share": round(float(c["delisted_at_removal"].mean()), 4) if len(c) else None,
            "median_spell_days": float(days[m].median()) if len(c) else None,
            "median_start_year": float(c["a"].dt.year.median()) if len(c) else None,
            "has_cik_share": round(float(c["has_cik"].mean()), 4) if len(c) and "has_cik" in c else None,
            "division_shares": c["division"].value_counts(normalize=True).round(3).head(8).to_dict()
            if "division" in c
            else {},
        }
    return out


def xbrl_by_year(cov: pd.DataFrame, first_filed: pd.Series) -> dict:
    """Share of member-days at year end whose company had filed any XBRL fact by then."""
    out = {}
    for y in range(START.year, END.year + 1):
        ye = pd.Timestamp(y, 12, 31)
        act = cov[(cov["a"] <= ye) & (cov["b"] > ye)]
        if len(act):
            f = act["cik"].map(first_filed)
            out[y] = {
                "members": len(act),
                "with_cik": round(float(act["cik"].notna().mean()), 4),
                "with_xbrl_by_year_end": round(float((f <= ye).mean()), 4),
            }
    return out


def summarise(cov: pd.DataFrame, cik_symbols: set[str], per_month: int, per_day: int) -> dict:
    days = (cov["b"] - cov["a"]).dt.days
    syms = cov["symbol"].nunique()
    return {
        "window": [str(START.date()), str(END.date())],
        "spells": len(cov),
        "symbols": syms,
        "listed_share_of_spells": float(cov["listed"].mean()),
        "covered_share_of_spells": float(cov["covered"].mean()),
        "covered_share_of_member_days": float((days * cov["covered"]).sum() / days.sum()),
        "reused_symbol_share": float(cov.groupby("symbol")["reused"].any().mean()),
        "symbols_with_cik_in_current_map": float(cov["symbol"].drop_duplicates().isin(cik_symbols).mean()),
        "ambiguous_spell_share": float(cov["ambiguous"].mean()),
        "removed_spells": int(cov["removed"].sum()),
        "removed_spells_covered_share": float(cov.loc[cov["removed"], "covered"].mean())
        if cov["removed"].any()
        else None,
        "delisted_at_removal_spells": int(cov["delisted_at_removal"].sum()),
        "delisted_at_removal_covered_share": float(cov.loc[cov["delisted_at_removal"], "covered"].mean())
        if cov["delisted_at_removal"].any()
        else None,
        "by_year": member_days_by_year(cov),
        "covered_vs_uncovered": covered_vs_uncovered(cov),
        "uncovered_examples": cov.loc[~cov["covered"], "symbol"].drop_duplicates().head(25).tolist(),
        "miss_breakdown": miss_breakdown(cov),
        "download_estimate": {
            "requests": syms,
            "months_at_symbol_limit": math.ceil(syms / per_month) if per_month else None,
            "days_at_request_limit": math.ceil(syms / per_day) if per_day else None,
            "limits_assumed": {"symbols_per_month": per_month, "requests_per_day": per_day},
            # a daily bar row compresses to roughly 40 bytes in Parquet (our 2016+ snapshots)
            "storage_mb_estimate": round(syms * 2270 * 40 / 1e6, 1),
        },
        "corporate_actions_and_delisting": {
            "splits_dividends": "Tiingo daily bars carry split and dividend adjustments (as for 2016+)",
            "delisting_returns": "not in any free source; estimated from the last price and the removal "
            "reason as in S2-0, with the severe sensitivity",
        },
    }


# Fixed before the run: a block is usable for a stock-level design when listings cover at least
# 95% of member-days in every year, removed spells are covered at least 80%, and (for designs
# that use fundamentals) at least 90% of members have filed XBRL by each year end.
USABLE = {"member_days_covered": 0.95, "removed_covered": 0.80, "xbrl_by_year_end": 0.90}
BLOCKS = {"2008_2011": (2008, 2011), "2012_2016": (2012, 2016)}


def period_usability(cov: pd.DataFrame, by_year: dict, xbrl: dict) -> dict:
    out = {"thresholds": USABLE}
    for name, (lo, hi) in BLOCKS.items():
        yrs = [y for y in range(lo, hi + 1)]
        cov_y = {y: by_year.get(y, by_year.get(str(y), {})).get("covered_share_of_member_days") for y in yrs}
        x_y = {y: xbrl.get(y, {}).get("with_xbrl_by_year_end") for y in yrs}
        a = cov["a"].clip(lower=pd.Timestamp(lo, 1, 1))
        b = cov["b"].clip(upper=pd.Timestamp(hi + 1, 1, 1))
        inside = b > a
        rem = cov[inside & cov["removed"] & (cov["b"] < pd.Timestamp(hi + 1, 1, 1))]
        rem_cov = float(rem["covered"].mean()) if len(rem) else None
        price_ok = all(v is not None and v >= USABLE["member_days_covered"] for v in cov_y.values())
        rem_ok = rem_cov is not None and rem_cov >= USABLE["removed_covered"]
        fund_ok = all(v is not None and v >= USABLE["xbrl_by_year_end"] for v in x_y.values())
        out[name] = {
            "member_days_covered_by_year": cov_y,
            "removed_spells": len(rem),
            "removed_spells_covered_share": None if rem_cov is None else round(rem_cov, 4),
            "xbrl_by_year_end": x_y,
            "usable_price_designs": bool(price_ok and rem_ok),
            "usable_fundamental_designs": bool(price_ok and rem_ok and fund_ok),
        }
    return out


def price_gap_sample(cov: pd.DataFrame, n: int, seed: int, sessions: pd.DatetimeIndex) -> dict:
    """Download daily bars for ``n`` spells and count member sessions with no bar. Nothing is kept."""
    import os
    from datetime import date

    from pts.data.tiingo import fetch_tiingo_json

    token = os.getenv("TIINGO_API_KEY", "")
    if not token or n <= 0:
        return {"skipped": "no TIINGO_API_KEY or --price-sample 0"}
    covd = cov[cov["covered"] & ~cov["removed"]]
    remd = cov[cov["removed"] & cov["listed"]]
    pick = pd.concat(
        [
            covd.sample(min(n // 2, len(covd)), random_state=seed),
            remd.sample(min(n - n // 2, len(remd)), random_state=seed),
        ]
    )
    rows = []
    for r in pick.itertuples(index=False):
        a, b = max(r.a, START), min(r.b, END_EXCL)
        want = sessions[(sessions >= a) & (sessions < b)]
        try:
            recs = fetch_tiingo_json(
                r.symbol.replace(".", "-"), date(a.year, a.month, a.day), date(b.year, b.month, b.day), token
            )
            got = pd.DatetimeIndex(pd.to_datetime([x["date"] for x in recs]).tz_localize(None).normalize())
            miss = int((~want.isin(got)).sum())
            rows.append(
                {
                    "group": "removed" if r.removed else "covered",
                    "sessions": len(want),
                    "missing": miss,
                    "error": None,
                }
            )
        except Exception as exc:
            rows.append(
                {
                    "group": "removed" if r.removed else "covered",
                    "sessions": len(want),
                    "missing": len(want),
                    "error": type(exc).__name__,
                }
            )
    f = pd.DataFrame(rows)
    out = {"seed": seed, "spells": len(f), "note": "bars downloaded to count gaps only; not stored"}
    for g, x in f.groupby("group"):
        out[g] = {
            "spells": len(x),
            "failed_requests": int(x["error"].notna().sum()),
            "missing_session_share": round(float(x["missing"].sum() / max(1, x["sessions"].sum())), 4),
            "spells_complete_share": round(float((x["missing"] == 0).mean()), 4),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-month-symbols", type=int, default=500)
    ap.add_argument("--per-day-requests", type=int, default=1000)
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--aux-snapshot", default="latest:xbrl_pit_aux_v1")
    ap.add_argument("--price-sample", type=int, default=0, help="spells whose bars are checked for gaps")
    ap.add_argument("--seed", type=int, default=20261218)
    ap.add_argument("--years", help="another window, e.g. 2017-2021 (default 2008-2016)")
    a = ap.parse_args(argv)
    name = "history_probe.json"
    if a.years:
        lo, hi = (int(x) for x in a.years.split("-"))
        set_window(lo, hi)
        name = f"history_probe__{lo}_{hi}.json"
    changes = membership.parse_changes_csv(requests.get(membership.FJA05680_URL, headers=UA, timeout=60).text)
    spells = membership.intervals(changes, start=START)
    tt = tiingo_table(requests.get(TIINGO_TICKERS, headers=UA, timeout=120).content)
    cik_by_symbol: dict[str, int] = {}
    first_filed = pd.Series(dtype="datetime64[ns]")
    try:
        _, facts = load_snapshot(resolve_snapshot(a.facts_snapshot))
        cm = facts["xbrl_cik_map"].dropna(subset=["cik"])
        cm = cm.assign(symbol=cm["symbol"].map(membership.normalise_ticker))
        cik_by_symbol = (
            cm.drop_duplicates("symbol", keep="first").set_index("symbol")["cik"].astype(int).to_dict()
        )
        first_filed = pd.to_datetime(facts["xbrl_facts"].groupby("cik")["filed"].min())
    except (FileNotFoundError, KeyError, ValueError):
        pass
    sic_now: dict[int, object] = {}
    try:
        _, aux = load_snapshot(resolve_snapshot(a.aux_snapshot))
        sic_now = aux["current_sic"].set_index("cik")["sic"].to_dict()
    except (FileNotFoundError, KeyError, ValueError):
        pass
    cov = coverage(spells, tt)
    cov["cik"] = cov["symbol"].map(cik_by_symbol)
    cov["has_cik"] = cov["cik"].notna()
    cov["division"] = cov["cik"].map(lambda c: sic.division(sic_now.get(int(c))) if pd.notna(c) else "no_cik")
    rep = summarise(cov, set(cik_by_symbol), a.per_month_symbols, a.per_day_requests)
    rep["by_sector_current_sic"] = group_share(cov, "division", cov["a"].notna())
    rep["xbrl_by_year"] = xbrl_by_year(cov, first_filed)
    rep["filing_text"] = (
        "EDGAR holds 10-K and 10-Q text for every SEC registrant from the mid-1990s; availability "
        "follows the CIK share above"
    )
    rep["period_usability"] = period_usability(cov, rep["by_year"], rep["xbrl_by_year"])
    rep["measured_vs_projected"] = {
        "measured": "spells, listing dates, symbol reuse, CIK and XBRL availability (files read)",
        "projected": "download requests, months and days at the assumed free-tier limits, storage",
        "not_measured": "actual daily-bar gaps (only in price_gap_sample, if run), delisting returns",
    }
    if a.price_sample:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from _env import load_env

        from pts.data.checks import expected_sessions

        load_env()
        rep["price_gap_sample"] = price_gap_sample(cov, a.price_sample, a.seed, expected_sessions(START, END))
    print(json.dumps(rep, indent=1, default=str))
    path = ROOT / "reports/s2_review" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(rep, indent=1, default=str))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
