"""Track A, before A-2: two point-in-time checks. No returns are computed.

1. Historical SIC codes. The A revenue rule (version 1) used today's SIC code from the SEC
   submissions file for every past date. The SEC Financial Statement Data Sets (FSDS) carry the
   SIC on each filing (sub.txt), so this script reads sub.txt from one quarter a year (Q1,
   2011-2026 by default) and measures, for member stocks at each month end 2012-2026:
   - how many companies changed SIC code, crossed the financial boundary (6000-6799), or
     changed division or revenue-rule bucket;
   - how many member-months today's code would classify differently from the code on the
     company's latest filing before that month end (the point-in-time code), and how many
     have no earlier filing (then today's code is the flagged fallback).
2. The pre_revenue flag as of each date. A company is pre-revenue on date d when it had filed
   XBRL before d but no positive value of any revenue-like tag (the canonical revenue tags plus
   the alternative tags of the sector check) before d. The script compares that with the
   version 1 flag, which looked at every filing up to today.

Writes a small auxiliary snapshot (xbrl_pit_aux_v1: SIC per filing, today's SIC, and each
company's first revenue and first XBRL filing dates) for A-2, and
reports/a2/pit_checks__<facts snapshot>.json (statistics only).

Downloads: the FSDS zips it lacks (about 50-80 MB each) and the small submissions files it
lacks; reads the cached companyfacts.zip once more for the alternative revenue tags.

Usage:  uv run python scripts/a2_pit_checks.py [--facts-snapshot latest:xbrl_fundamentals_v1]
                                               [--quarters 2011q1 2012q1 ...]
"""

from __future__ import annotations

import argparse
import gzip
import io
import json
import os
import sys
import zipfile
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from _env import load_env, redact

from pts.data import edgar, sic, xbrl
from pts.data.store import load_snapshot, resolve_snapshot, write_snapshot

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "edgar"
OUT = ROOT / "reports" / "a2"
FSDS = "https://www.sec.gov/files/dera/data/financial-statement-data-sets/{q}.zip"
COMPANYFACTS = "https://www.sec.gov/Archives/edgar/daily-index/xbrl/companyfacts.zip"
DEFAULT_QUARTERS = [f"{y}q1" for y in range(2011, 2027)]


# ----------------------------------------------------------------------------- inputs


def read_sub(path: Path, ciks: set[int]) -> pd.DataFrame:
    with zipfile.ZipFile(path) as z:
        sub = pd.read_csv(io.BytesIO(z.read("sub.txt")), sep="\t", dtype=str, low_memory=False)
    cik = pd.to_numeric(sub["cik"], errors="coerce")
    return sub[cik.isin(ciks)]


def current_sic(sec: edgar.SecClient, cik: int) -> int | None:
    """Today's SIC from the main submissions file (cached as SecClient.submissions does)."""
    path = sec.cache_dir / f"submissions/CIK{cik:010d}.json.gz"
    if path.exists():
        main = json.loads(gzip.decompress(path.read_bytes()))
    else:
        main = sec.get(edgar.SUBMISSIONS_URL.format(cik=cik)).json()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(json.dumps(main).encode()))
    try:
        v = int(main.get("sic") or 0)
    except (TypeError, ValueError):
        return None
    return v or None


def revenue_like_facts(zip_path: Path, ciks: set[int]) -> pd.DataFrame:
    frames = []
    for n, company in enumerate(xbrl.iter_companyfacts(zip_path, ciks), 1):
        f = xbrl.facts_frame(company, tags=xbrl.REVENUE_LIKE_TAGS)
        if len(f):
            frames.append(f)
        if n % 1000 == 0:
            print(f"  {n} companies read", flush=True)
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame(columns=xbrl.COLUMNS)


def first_dates(facts: pd.DataFrame, rev: pd.DataFrame) -> pd.DataFrame:
    """Per company: first XBRL filing date (any fact), first filing date of a positive
    revenue-like value, and the tag of that first value."""
    first_x = facts.groupby("cik")["filed"].min().rename("first_xbrl_filed")
    pos = rev[rev["val"] > 0].sort_values(["filed", "accn"])
    first = pos.groupby("cik").head(1).set_index("cik")
    out = pd.concat(
        [first_x, first["filed"].rename("first_revenue_filed"), first["tag"].rename("first_revenue_tag")],
        axis=1,
    )
    out.index = out.index.astype(int)
    return out.reset_index(names="cik")


# ----------------------------------------------------------------------------- checks


def member_dates(cmap: pd.DataFrame, dates) -> pd.DataFrame:
    rows = []
    m = cmap.dropna(subset=["cik"])
    for d in map(pd.Timestamp, dates):
        live = m[(m["start"] <= d) & (m["end"].isna() | (m["end"] >= d))]
        live = live.drop_duplicates(["universe", "symbol"])
        rows.append(live[["universe", "symbol", "cik"]].assign(date=d))
    out = pd.concat(rows, ignore_index=True)
    out["cik"] = out["cik"].astype(int)
    return out


def company_changes(hist: pd.DataFrame) -> tuple[dict, list[dict]]:
    g = hist.groupby("cik")["sic"]
    seq = g.agg(lambda s: list(dict.fromkeys(s)))  # distinct codes in filing order
    changed = seq[seq.map(len) > 1]
    fin = changed.map(lambda v: len({sic.is_financial(x) for x in v}) > 1)
    div = changed.map(lambda v: len({sic.division(x) for x in v}) > 1)
    bucket = changed.map(lambda v: len({sic.sic_bucket(x) for x in v}) > 1)
    examples = []
    for cik in changed[fin].index[:25]:
        h = hist[hist["cik"] == cik]
        steps = h.loc[h["sic"].ne(h["sic"].shift()), ["filed", "sic"]]
        examples.append(
            {"cik": int(cik), "codes": [[str(r.filed.date()), int(r.sic)] for r in steps.itertuples()]}
        )
    summary = {
        "companies_with_filings": int(seq.size),
        "changed_code": int(changed.size),
        "changed_share": float(changed.size / seq.size) if seq.size else None,
        "crossed_financial_boundary": int(fin.sum()),
        "changed_division": int(div.sum()),
        "changed_revenue_rule_bucket": int(bucket.sum()),
    }
    return summary, examples


def classification_impact(md: pd.DataFrame, discovery_end: pd.Timestamp) -> dict:
    """Disagreements between today's code and the point-in-time code over member-months."""
    md = md.copy()
    md["pit_known"] = md["pit_sic"].notna()
    md["cur_fin"] = md["cur_sic"].map(sic.is_financial)
    md["pit_fin"] = md["pit_sic"].map(sic.is_financial)
    both = md["pit_known"] & md["cur_sic"].notna()
    md["fin_differs"] = both & (md["cur_fin"] != md["pit_fin"])
    md["div_differs"] = both & (md["cur_sic"].map(sic.division) != md["pit_sic"].map(sic.division))
    md["bucket_differs"] = both & (md["cur_sic"].map(sic.sic_bucket) != md["pit_sic"].map(sic.sic_bucket))
    md["group_differs"] = both & (md["cur_sic"].map(sic.major_group) != md["pit_sic"].map(sic.major_group))
    md["code_differs"] = both & (md["cur_sic"] != md["pit_sic"])
    # what the A-2 sample would gain or lose: non-financial by the point-in-time code vs today's
    md["dropped_by_current"] = md["fin_differs"] & (md["pit_fin"] == False)  # noqa: E712
    md["added_by_current"] = md["fin_differs"] & (md["pit_fin"] == True)  # noqa: E712

    def summ(x: pd.DataFrame) -> dict:
        n = len(x)
        b = x["pit_known"] & x["cur_sic"].notna()
        nb = int(b.sum())
        return {
            "member_months": n,
            "pit_known_share": float(x["pit_known"].mean()) if n else None,
            "today_missing_share": float(x["cur_sic"].isna().mean()) if n else None,
            "compared": nb,
            "code_differs_share": float(x.loc[b, "code_differs"].mean()) if nb else None,
            "major_group_differs_share": float(x.loc[b, "group_differs"].mean()) if nb else None,
            "division_differs_share": float(x.loc[b, "div_differs"].mean()) if nb else None,
            "bucket_differs_share": float(x.loc[b, "bucket_differs"].mean()) if nb else None,
            "financial_flag_differs": int(x["fin_differs"].sum()),
            "financial_flag_differs_share": float(x.loc[b, "fin_differs"].mean()) if nb else None,
            "non_financial_then_but_financial_today": int(x["dropped_by_current"].sum()),
            "financial_then_but_non_financial_today": int(x["added_by_current"].sum()),
        }

    out = {}
    for u, g in md.groupby("universe"):
        out[u] = {
            "discovery_2012_2021": summ(g[g["date"] <= discovery_end]),
            "all_2012_latest": summ(g),
            "by_year_code_differs_share": {
                str(y): float(gy.loc[gy["pit_known"] & gy["cur_sic"].notna(), "code_differs"].mean())
                for y, gy in g.groupby(g["date"].dt.year)
                if (gy["pit_known"] & gy["cur_sic"].notna()).any()
            },
        }
    return out


def pre_revenue_flags(md: pd.DataFrame, first: pd.DataFrame) -> pd.DataFrame:
    md = md.merge(first, on="cik", how="left")
    d = md["date"]
    has_xbrl = md["first_xbrl_filed"].notna() & (md["first_xbrl_filed"] < d)
    rev_before = md["first_revenue_filed"].notna() & (md["first_revenue_filed"] < d)
    md["asof_state"] = np.where(~has_xbrl, "no_xbrl_yet", np.where(rev_before, "revenue", "pre_revenue"))
    # version 1: never any positive revenue-like value up to today
    md["v1_pre_revenue"] = md["first_revenue_filed"].isna() & md["first_xbrl_filed"].notna()
    return md


def pre_revenue_impact(md: pd.DataFrame, discovery_end: pd.Timestamp) -> dict:
    def summ(x: pd.DataFrame) -> dict:
        n = len(x)
        asof_pre = x["asof_state"] == "pre_revenue"
        return {
            "member_months": n,
            "no_xbrl_yet_share": float((x["asof_state"] == "no_xbrl_yet").mean()) if n else None,
            "asof_pre_revenue": int(asof_pre.sum()),
            "v1_pre_revenue": int(x["v1_pre_revenue"].sum()),
            "asof_pre_but_v1_not": int((asof_pre & ~x["v1_pre_revenue"]).sum()),
            "v1_pre_but_asof_not": int((~asof_pre & x["v1_pre_revenue"]).sum()),
            "companies_asof_pre_revenue": int(x.loc[asof_pre, "cik"].nunique()),
            "companies_v1_pre_revenue": int(x.loc[x["v1_pre_revenue"], "cik"].nunique()),
        }

    out = {}
    for u, g in md.groupby("universe"):
        nf = g[g["pit_fin"] == False]  # noqa: E712  non-financial by the point-in-time code
        out[u] = {
            "non_financial_discovery_2012_2021": summ(nf[nf["date"] <= discovery_end]),
            "non_financial_all": summ(nf),
            "first_revenue_tags": {
                k: int(v)
                for k, v in g.drop_duplicates("cik")["first_revenue_tag"].value_counts().head(12).items()
            },
        }
    return out


# ----------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--quarters", nargs="*", default=DEFAULT_QUARTERS)
    ap.add_argument("--first-date", default="2012-01-31")
    a = ap.parse_args(argv)
    load_env()
    sec = edgar.SecClient(os.getenv("SEC_USER_AGENT", ""), RAW, per_second=8.0)

    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    facts, cmap = fds["xbrl_facts"], fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    ciks = set(cmap["cik"].dropna().astype(int))
    print(f"facts snapshot {fman['snapshot_id']}: {len(ciks)} companies", flush=True)

    print("FSDS sub.txt (SIC on each filing) ...", flush=True)
    subs, failed = [], {}
    for q in a.quarters:
        try:
            path = sec.cached_file(FSDS.format(q=q), f"fsds/{q}.zip")
            s = read_sub(path, ciks)
            subs.append(s)
            print(f"  {q}: {len(s):,} filings by member companies", flush=True)
        except Exception as e:  # a quarter not yet published, or a download error
            failed[q] = redact(f"{type(e).__name__}: {e}")[:200]
            print(f"  {q}: skipped ({failed[q]})", flush=True)
    hist = sic.sic_history(pd.concat(subs, ignore_index=True))

    print("today's SIC (submissions files, cached after the first run) ...", flush=True)
    cur = {}
    for n, cik in enumerate(sorted(ciks), 1):
        try:
            cur[cik] = current_sic(sec, cik)
        except Exception:
            cur[cik] = None
        if n % 500 == 0:
            print(f"  {n}/{len(ciks)}", flush=True)
    current = pd.DataFrame({"cik": list(cur), "sic": [cur[k] for k in cur]})

    last = cmap["end"].dropna().max()
    dates = pd.date_range(a.first_date, min(last, pd.Timestamp.today()), freq="ME")
    md = member_dates(cmap, dates)
    md["pit_sic"] = sic.pit_sic(hist, md).to_numpy()
    md["cur_sic"] = md["cik"].map(cur)
    discovery_end = pd.Timestamp("2021-12-31")

    print("revenue-like tags (companyfacts.zip again) ...", flush=True)
    zpath = sec.cached_file(COMPANYFACTS, "bulk/companyfacts.zip")
    rev = revenue_like_facts(zpath, ciks)
    first = first_dates(facts, rev)
    md["pit_fin"] = md["pit_sic"].map(sic.is_financial)
    md.loc[md["pit_sic"].isna(), "pit_fin"] = md.loc[md["pit_sic"].isna(), "cur_sic"].map(sic.is_financial)
    md = pre_revenue_flags(md, first)

    newest = hist.sort_values("filed").groupby("cik").tail(1).set_index("cik")["sic"]
    agree = current.dropna().set_index("cik")["sic"].reindex(newest.index).dropna()
    changes, examples = company_changes(hist)
    report = {
        "facts_snapshot": fman["snapshot_id"],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "fsds_quarters_used": sorted(set(a.quarters) - set(failed)),
        "fsds_quarters_skipped": failed,
        "rule": {
            "pit_sic": "SIC on the company's latest FSDS filing filed strictly before the date "
            "(one quarter a year sampled); today's code is the flagged fallback when none",
            "pre_revenue": "XBRL filed before the date, but no positive revenue-like value filed "
            "before the date (canonical revenue tags plus xbrl.ALT_REVENUE_TAGS)",
        },
        "sic": {
            "companies": changes,
            "today_vs_newest_fsds_agree_share": float((agree == newest.reindex(agree.index)).mean())
            if len(agree)
            else None,
            "member_months": classification_impact(md, discovery_end),
            "financial_boundary_examples": examples,
        },
        "pre_revenue": pre_revenue_impact(md, discovery_end),
    }

    hist_out = hist[["cik", "filed", "sic", "form"]]
    snap = write_snapshot(
        {
            "sic_history": hist_out,
            "current_sic": current.astype({"cik": int}),
            "first_revenue": first,
        },
        {
            "name": "xbrl_pit_aux_v1",
            "source": "SEC FSDS sub.txt (free), SEC submissions files, SEC companyfacts bulk file",
            "facts_snapshot": fman["snapshot_id"],
            "fsds_quarters": report["fsds_quarters_used"],
            "revenue_like_tags": sorted(f"{t[0]}:{t[1]}" for t in xbrl.REVENUE_LIKE_TAGS),
        },
    )
    report["aux_snapshot"] = snap.name
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"pit_checks__{fman['snapshot_id']}.json"
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")

    s = report["sic"]
    print(
        json.dumps(
            {"companies": s["companies"], "today_vs_newest_fsds": s["today_vs_newest_fsds_agree_share"]},
            indent=1,
        )
    )
    for u, v in s["member_months"].items():
        d = v["discovery_2012_2021"]
        print(
            f"{u}: SIC code differs {d['code_differs_share']:.3f} of member-months, division "
            f"{d['division_differs_share']:.3f}, financial flag {d['financial_flag_differs']} "
            f"({d['non_financial_then_but_financial_today']} non-financial then); "
            f"no earlier filing {1 - d['pit_known_share']:.3f}"
        )
    for u, v in report["pre_revenue"].items():
        d = v["non_financial_discovery_2012_2021"]
        print(
            f"{u}: pre-revenue as of date {d['asof_pre_revenue']} member-months "
            f"({d['companies_asof_pre_revenue']} companies), version 1 flag {d['v1_pre_revenue']}; "
            f"differ {d['asof_pre_but_v1_not']} + {d['v1_pre_but_asof_not']}; no XBRL yet "
            f"{d['no_xbrl_yet_share']:.3f}"
        )
    print(f"aux snapshot {snap.name}; wrote {out.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
