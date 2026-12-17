"""A-3 post-hoc audit: complete holding months only (a diagnostic, not a new confirmation).

The locked A-3 look (A-3-0013..0024) ran from the 2026-11-30 decision to the last price in the
snapshot, 2026-12-11. Its monthly series therefore ends with a partial December 2026, and the
last monthly IC uses a forward return that stops on 2026-12-11. The pre-registration counted
"about 58 full holding months"; the reported tests used 59 observations.

This script re-examines that look without retuning anything:

- it reads the saved equity curves of the locked runs (``runs/locked/<run_id>/``); no strategy
  is simulated again;
- it keeps only complete calendar months: months whose last NYSE session is in the data;
- every comparison (scored equal weight, SPY, RSP, QUAL, SPHQ) uses the same month-end
  sessions, taken from the strategy's own curve, so no series ends on a different day;
- for the information test it rebuilds the frozen A-3 panel and drops decisions whose
  forward month is incomplete;
- it reports three different economic statements separately: superiority over zero, superiority
  over the +0.10% a month margin, and equivalence within +-0.10% (TOST), for both the reported
  series and the complete-month series, at the original Newey-West lag and the default lag.

It is logged once in the ledger as ``purpose: diagnostic_reuse`` (``confirmatory: false``), which
also makes any later locked look of this signal non-confirmatory.

  uv run python scripts/a3_audit.py
  git add ledger reports/a3 && git commit -m "A-3 complete-month audit" && git push
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from pts import evaluate as ev
from pts import ledger
from pts import locked as locked_period
from pts.data.checks import expected_sessions
from pts.data.store import load_snapshot, pivot_field, resolve_snapshot

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


a3 = _load("a3_run")
a2 = a3.a2
e1 = a3.e1

REASON = (
    "post-hoc audit requested by Brian on 2026-12-17: drop the incomplete December 2026 month and "
    "any decision whose forward month is incomplete, with identical month-end sessions for every "
    "benchmark; no change to the signal, portfolio or decision rule"
)
ORIGINAL_LAG = 3  # the Newey-West lag the locked look used (n = 59)
MARGIN = a3.ECONOMIC_MARGIN


# ----------------------------------------------------------------------------- months


def month_last_sessions(start: pd.Timestamp, end: pd.Timestamp) -> pd.Series:
    """Last NYSE session of every calendar month touching [start, end], indexed by month end."""
    s = expected_sessions(start, end + pd.offsets.MonthEnd(1) + pd.Timedelta(days=7))
    s = pd.Series(s, index=s)
    return s.groupby(s.index.to_period("M")).max().rename(lambda p: p.to_timestamp("M"))


def complete_month_ends(index: pd.DatetimeIndex, data_end: pd.Timestamp) -> pd.DatetimeIndex:
    """Calendar month ends (``resample('ME')`` labels) whose last NYSE session is on or before
    ``data_end`` and present in ``index``."""
    last = month_last_sessions(index.min(), data_end)
    have = set(pd.DatetimeIndex(index))
    keep = [m for m, s in last.items() if s <= data_end and s in have]
    return pd.DatetimeIndex(keep)


def monthly_on_sessions(close: pd.Series, sessions: pd.DatetimeIndex) -> pd.Series:
    """Monthly returns from closes on exactly ``sessions`` (one per month), labelled by month end."""
    c = close.reindex(sessions)
    r = c.pct_change()
    r.index = pd.DatetimeIndex(r.index.to_period("M").to_timestamp("M")).as_unit("ns")
    return r.iloc[1:]


# ----------------------------------------------------------------------------- tests


def three_tests(x: pd.Series, lag: int | None) -> dict:
    """Superiority over 0, superiority over +margin, and TOST equivalence within +-margin."""
    s = ev.nw_mean(x, lag)
    if s["t"] is None:
        return {"n": s["n"]}
    t_margin = (s["mean"] - MARGIN) / s["se"]
    eq = ev.tost(x, MARGIN, lag)
    return {
        "n": s["n"],
        "lag": s["lag"],
        "mean": s["mean"],
        "se": s["se"],
        "superior_to_zero": {"t": s["t"], "p_one_sided": ev.one_sided_p(s["t"])},
        "superior_to_margin": {"t": float(t_margin), "p_one_sided": ev.one_sided_p(float(t_margin))},
        "equivalence_tost": {"p": eq["p"], "equivalent_at_5pct": eq["equivalent"]},
        "ci90": [s["mean"] - 1.645 * s["se"], s["mean"] + 1.645 * s["se"]],
    }


def both_lags(x: pd.Series) -> dict:
    return {"original_lag": three_tests(x, ORIGINAL_LAG), "default_lag": three_tests(x, None)}


# ----------------------------------------------------------------------------- inputs


def locked_rows(paths: list[Path]) -> dict[str, dict]:
    rows = locked_period.prior_looks(a3.SIGNAL_ID, paths)
    return {r["config"]["a3"]["variant"]: r for r in rows}


def load_curve(runs_dir: Path, row: dict) -> pd.Series:
    f = runs_dir / "locked" / row["run_id"] / "equity.parquet"
    if not f.exists():
        raise FileNotFoundError(f"{f} is missing; the audit reads the saved curves of the locked look")
    eq = pd.read_parquet(f)["strategy"]
    eq.index = pd.to_datetime(eq.index)
    return eq


def audit_config(rows: dict[str, dict]) -> dict:
    prim = rows["primary"]["config"]
    return {
        "name": "a3_audit__complete_months",
        "hypothesis": "A-3",
        "stage": 2,
        "purpose": locked_period.DIAGNOSTIC,
        "role": "diagnostic",
        "idea_source": "a3_locked_look_audit",
        "data": prim["data"],
        "membership_universe": prim["membership_universe"],
        "locked": {
            "signal_id": a3.SIGNAL_ID,
            "reason": REASON,
            "diagnostic_of": sorted(r["trial_id"] for r in rows.values()),
        },
    }


# ----------------------------------------------------------------------------- analysis


def economic_audit(curves: dict[str, pd.Series], etf_close: pd.DataFrame | None, variants: dict) -> dict:
    prim = curves["primary"]
    data_end = prim.index.max()
    full = complete_month_ends(prim.index, data_end)
    sess = prim.index.to_series().groupby(prim.index.to_period("M")).max()
    sess.index = sess.index.to_timestamp("M")
    sess_complete = pd.DatetimeIndex(sess.reindex(full).dropna())
    out: dict = {
        "data_end": str(data_end.date()),
        "reported_months": len(e1.monthly(prim)),
        "complete_months": max(len(sess_complete) - 1, 0),
        "dropped_month_ends": [str(m.date()) for m in e1.monthly(prim).index if m not in set(full)],
    }
    out["variants"] = {}
    for name, v in variants.items():
        b = v.get("bench")
        if not b or name not in curves or b not in curves:
            continue
        eq, beq = curves[name], curves[b]
        reported = (e1.monthly(eq) - e1.monthly(beq)).dropna()
        cm = (monthly_on_sessions(eq, sess_complete) - monthly_on_sessions(beq, sess_complete)).dropna()
        out["variants"][name] = {
            "benchmark": b,
            "reported": both_lags(reported),
            "complete_months": both_lags(cm),
        }
    if etf_close is not None:
        m = monthly_on_sessions(prim, sess_complete)
        bm = monthly_on_sessions(curves["ew_scored"], sess_complete)
        etf = {t: monthly_on_sessions(etf_close[t], sess_complete) for t in etf_close}
        common = m.index
        for t in etf:
            common = common.intersection(etf[t].dropna().index)
        common = common.intersection(bm.dropna().index)
        out["etf_alignment"] = {
            "months": len(common),
            "first": str(common.min().date()) if len(common) else None,
            "last": str(common.max().date()) if len(common) else None,
            "etf_last_session": {t: str(etf_close[t].dropna().index.max().date()) for t in etf_close},
        }
        out["primary_minus_etf_complete_months"] = {
            t: three_tests((m - etf[t]).reindex(common), ORIGINAL_LAG) for t in etf
        }
        out["primary_minus_scored_ew_on_etf_months"] = three_tests((m - bm).reindex(common), ORIGINAL_LAG)
    return out


def ic_audit(nf: pd.DataFrame, data_end: pd.Timestamp, col: str) -> dict:
    dates = pd.DatetimeIndex(sorted(set(nf.index.get_level_values(0))))
    ends = pd.Series([*list(dates[1:]), data_end], index=dates)
    last = month_last_sessions(dates.min(), data_end)
    last_by_period = {m.to_period("M"): s for m, s in last.items()}
    ok = [d for d, e in ends.items() if last_by_period.get(e.to_period("M")) == e]
    pic, _slope = a2.partial_and_fm(nf, col)
    ric = ev.rank_ic(nf[col], nf["label"])
    pic = pd.Series(pic)
    pic.index = pd.to_datetime(pic.index)

    def summ(x: pd.Series) -> dict:
        s = ev.nw_mean(x)
        return {**s, "p_one_sided": ev.one_sided_p(s["t"])}

    return {
        "decisions_reported": len(dates),
        "decisions_complete": len(ok),
        "dropped_decisions": [str(d.date()) for d in dates if d not in set(ok)],
        "partial_ic": {"reported": summ(pic), "complete": summ(pic.reindex(ok))},
        "rank_ic": {"reported": summ(ric), "complete": summ(ric.reindex(ok))},
    }


def build_panel(log) -> tuple[pd.DataFrame, pd.Timestamp]:
    snaps = a3.CONFIRM_SNAPSHOTS
    _fman, fds = load_snapshot(resolve_snapshot(snaps["facts"]))
    _aman, aux = load_snapshot(resolve_snapshot(snaps["aux"]))
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    for k in ("first_xbrl_filed", "first_revenue_filed"):
        aux["first_revenue"][k] = pd.to_datetime(aux["first_revenue"][k])
    aux["sic_history"]["filed"] = pd.to_datetime(aux["sic_history"]["filed"])
    prepared = a3.fu.prepare(fds["xbrl_facts"])
    wind = a3.WINDOWS["confirm"]
    spec = {**a2.UNIVERSES["sp500"], **{k: wind[k] for k in ("start", "first_decision")}}
    spec["snapshot"] = snaps["prices"]
    manifest, sds = load_snapshot(resolve_snapshot(spec["snapshot"]))
    _m, _p, data_end, df = a2.universe_rows(
        "sp500", spec, cmap, aux, prepared, {}, log, end=wind["end"], ds=(manifest, sds)
    )
    nf = a2.rank_signals(df[df["excluded"].isna()].copy())
    return a3.add_composites(nf), pd.Timestamp(data_end)


def etf_closes() -> pd.DataFrame | None:
    try:
        _bman, bench = load_snapshot(resolve_snapshot(a3.CONFIRM_SNAPSHOTS["bench"]))
    except FileNotFoundError:
        return None
    bars = bench["bars"]
    close = pivot_field(bars[bars["symbol"].isin(a3.ETFS)], "close")
    close.index = pd.to_datetime(close.index)
    return close


# ----------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ledger", default=str(ROOT / ledger.DEFAULT_LEDGER))
    ap.add_argument("--runs-dir", default=str(ROOT / "runs"))
    ap.add_argument("--report-dir", default=str(a3.OUT))
    ap.add_argument("--skip-ic", action="store_true", help="tests only: skip rebuilding the panel")
    a = ap.parse_args(argv)
    log = lambda m: print(m, flush=True)  # noqa: E731

    lp = Path(a.ledger)
    paths = [lp, lp.parent / "shards"]
    rows = locked_rows(paths)
    if "primary" not in rows or "ew_scored" not in rows:
        print(f"no locked A-3 look in {lp}; nothing to audit")
        return 2
    cfg = audit_config(rows)
    data_end_guard = pd.Timestamp(rows["primary"]["window"]["end"])
    lock = locked_period.check(cfg, data_end_guard, paths, ROOT)

    curves = {v: load_curve(Path(a.runs_dir), r) for v, r in rows.items()}
    vs = a3.variants(a3.PRIMARY_RULE)
    econ = economic_audit(curves, etf_closes(), vs)
    info = None
    if not a.skip_ic:
        nf, data_end = build_panel(log)
        info = ic_audit(nf, data_end, f"comp_{a3.PRIMARY_RULE}")

    p = econ["variants"]["primary"]
    rep_o, cm_o = p["reported"]["original_lag"], p["complete_months"]["original_lag"]
    changed = (
        rep_o["equivalence_tost"]["equivalent_at_5pct"] != cm_o["equivalence_tost"]["equivalent_at_5pct"]
    )
    reading = {
        "tost_conclusion_changes": bool(changed),
        "complete_months_tost_equivalent": cm_o["equivalence_tost"]["equivalent_at_5pct"],
        "complete_months_superior_to_zero": bool(cm_o["superior_to_zero"]["p_one_sided"] <= a3.ALPHA),
        "complete_months_superior_to_margin": bool(cm_o["superior_to_margin"]["p_one_sided"] <= a3.ALPHA),
        "information_confirmed_complete": None
        if info is None
        else bool(
            info["partial_ic"]["complete"]["mean"] > 0
            and info["partial_ic"]["complete"]["p_one_sided"] <= a3.ALPHA
        ),
        "status": "diagnostic only; the pre-registered A-3 decision stands as recorded",
    }
    results = {"economic": econ, "information": info, "reading": reading}
    rec = {
        "hypothesis": "A-3",
        "experiment": cfg["name"],
        "idea_source": cfg["idea_source"],
        "purpose": cfg["purpose"],
        "role": "diagnostic",
        "git": ledger.git_info(),
        "config_hash": ledger.config_hash(cfg),
        "experiment_hash": ledger.experiment_hash(cfg),
        "config": cfg,
        "data_snapshot": rows["primary"]["data_snapshot"],
        "synthetic_data": False,
        "window": rows["primary"]["window"],
        "locked": lock,
        "results": {"reading": reading},
    }
    entry = ledger.append_trial(rec, lp)
    report = {
        "trial_id": entry["trial_id"],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "diagnostic_of": cfg["locked"]["diagnostic_of"],
        "locked": lock,
        "margin_monthly": MARGIN,
        "alpha_one_sided": a3.ALPHA,
        **results,
    }
    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    f = out / f"a3_audit__{a3.CONFIRM_SNAPSHOTS['facts']}.json"
    f.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print_summary(report, log)
    log(f"{entry['trial_id']} logged as {locked_period.DIAGNOSTIC}; wrote {f.name}")
    return 0


def _fmt(x, s="+.4f"):
    return "-" if x is None or (isinstance(x, float) and not np.isfinite(x)) else format(x, s)


def print_summary(rep: dict, log) -> None:
    e = rep["economic"]
    log(f"data end {e['data_end']}; months reported {e['reported_months']}, complete {e['complete_months']}")
    log(f"dropped month ends: {e['dropped_month_ends']}")
    log("pair | series | n lag | mean/mo (t) | p>0 | p>+0.10% | TOST p (equivalent)")
    for name, v in e["variants"].items():
        for ser in ("reported", "complete_months"):
            for lag in ("original_lag", "default_lag"):
                r = v[ser][lag]
                if "mean" not in r:
                    continue
                if lag == "default_lag" and r.get("lag") == v[ser]["original_lag"].get("lag"):
                    continue  # same lag as the original: the line would repeat
                log(
                    f"  {name:14s} {ser:15s} {r['n']:3d} {r['lag']:2d} | {_fmt(r['mean'])} "
                    f"({_fmt(r['superior_to_zero']['t'], '+.2f')}) | "
                    f"{_fmt(r['superior_to_zero']['p_one_sided'], '.3f')} | "
                    f"{_fmt(r['superior_to_margin']['p_one_sided'], '.3f')} | "
                    f"{_fmt(r['equivalence_tost']['p'], '.5f')} "
                    f"({r['equivalence_tost']['equivalent_at_5pct']})"
                )
    if "etf_alignment" in e:
        al = e["etf_alignment"]
        log(
            f"ETF months {al['months']} ({al['first']} to {al['last']}); "
            f"ETF last sessions {al['etf_last_session']}"
        )
        for t, r in e["primary_minus_etf_complete_months"].items():
            if "mean" in r:
                log(f"  primary - {t}: {_fmt(r['mean'])} (t {_fmt(r['superior_to_zero']['t'], '+.2f')})")
    i = rep["information"]
    if i:
        log(
            f"decisions reported {i['decisions_reported']}, complete {i['decisions_complete']}; "
            f"dropped {i['dropped_decisions']}"
        )
        for k in ("partial_ic", "rank_ic"):
            a, b = i[k]["reported"], i[k]["complete"]
            log(
                f"  {k}: reported {_fmt(a['mean'])} (t {_fmt(a['t'], '+.2f')}) -> "
                f"complete {_fmt(b['mean'])} (t {_fmt(b['t'], '+.2f')}, p {_fmt(b['p_one_sided'], '.3f')})"
            )
    log(f"reading: {rep['reading']}")


if __name__ == "__main__":
    raise SystemExit(main())
