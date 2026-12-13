"""H-4 validity checks and event studies (not trials; nothing goes in the ledger):

1. Timing: mean |abnormal return| on days -3..+3 around each earnings event session, against
   the all-days average. Pre-registered: the peak is on day 0 at >= 2x the average. A peak on
   day -1 would mean lookahead; on +1, that our event day is a day early.
2. Coverage: share of member-quarters with an earnings event (>= 85% required), and the
   median number of names each H-4 portfolio holds (insider_purchases needs >= 10).
3. Event studies (secondary outcomes): cumulative abnormal return after the signal is known,
   by EAR quintile (trailing breakpoints, as the strategy uses) and after qualifying insider
   purchases; month-clustered t-stats; first half vs second half of the window.

Usage:  python scripts/h4_checks.py [--snapshot latest:sp500_edgar_v1]
Writes reports/h4/checks__<snapshot>.json (statistics only; no prices).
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
from _env import deep_merge, read_yaml

from pts.data.panel import build_member_panel
from pts.data.store import load_snapshot, resolve_snapshot
from pts.strategies import events as ev

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "experiments" / "h4_base.yaml"
VARIANTS = ROOT / "configs" / "experiments" / "h4_event_signals.yaml"
TIMING_MIN_RATIO = 2.0
COVERAGE_MIN = 0.85
MIN_MEDIAN_HOLDINGS = 10


def _round(d):
    if isinstance(d, dict):
        return {k: _round(v) for k, v in d.items()}
    if isinstance(d, float):
        return round(d, 5)
    return d


def timing_check(ar: pd.DataFrame, events: pd.DataFrame) -> dict:
    idx = ar.index
    e = events[events["symbol"].isin(ar.columns)].dropna(subset=["event_session"])
    pos = idx.get_indexer(pd.DatetimeIndex(e["event_session"]))
    col = ar.columns.get_indexer(e["symbol"])
    keep = (pos >= 3) & (pos + 3 < len(idx)) & (col >= 0)
    pos, col = pos[keep], col[keep]
    a = ar.abs().to_numpy()
    by_day = {}
    for k in range(-3, 4):
        by_day[k] = float(np.nanmean(a[pos + k, col]))
    base = float(np.nanmean(a))
    peak = max(by_day, key=by_day.get)
    return {
        "events": len(pos),
        "mean_abs_ar_by_day": {str(k): v for k, v in by_day.items()},
        "mean_abs_ar_all_days": base,
        "peak_day": peak,
        "peak_ratio": by_day[peak] / base if base else None,
        "pass": bool(peak == 0 and base and by_day[0] / base >= TIMING_MIN_RATIO),
    }


def halves(values: pd.Series, dates: pd.Series, split: pd.Timestamp) -> dict:
    d = pd.DatetimeIndex(dates)
    first = np.asarray(d < split)
    return {
        "first_half": ev.month_clustered_t(values[first], dates[first]),
        "second_half": ev.month_clustered_t(values[~first], dates[~first]),
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--snapshot", default=None)
    a = p.parse_args()
    base = read_yaml(BASE)
    variants = read_yaml(VARIANTS)["variants"]
    snap = resolve_snapshot(a.snapshot or base["data"]["snapshot"])
    manifest, data = load_snapshot(snap)
    rule = base["membership_universe"]
    panel = build_member_panel(
        data["bars"],
        data["membership"],
        start=pd.Timestamp(base["data"]["start"]),
        end=pd.Timestamp(base["data"]["end"]),
        extra_symbols=list(rule.get("extra_symbols", [])),
        min_history=int(rule["min_history"]),
        history_slack=int(rule["history_slack"]),
        gap_sessions=int(rule["gap_sessions"]),
    )
    first = pd.Timestamp(base["data"]["first_decision"])
    end = panel.close.index[-1]
    split = first + (end - first) / 2
    ar = ev.abnormal_returns(panel.close_raw, panel.member)
    report: dict = {
        "data_snapshot": manifest["snapshot_id"],
        "synthetic_data": bool((data["bars"]["source"] == "synthetic").any()),
        "window": {"first_decision": str(first.date()), "end": str(end.date()), "split": str(split.date())},
    }

    # 1. timing
    events = data["earnings_events"]
    report["timing"] = timing_check(ar, events)

    # 2. coverage and holdings
    member = panel.member
    mq = member.groupby(member.index.to_period("Q")).any()
    ev_q = events.assign(q=pd.DatetimeIndex(events["event_session"]).to_period("Q"))
    have = set(zip(ev_q["symbol"], ev_q["q"], strict=False))
    cells = [(s, q) for q in mq.index for s in mq.columns[mq.loc[q].to_numpy()]]
    cov = sum((s, q) in have for s, q in cells) / len(cells) if cells else None
    report["coverage"] = {
        "member_quarters": len(cells),
        "with_earnings_event": cov,
        "pass": bool(cov is not None and cov >= COVERAGE_MIN),
    }
    holdings = {}
    for name in ("earnings_drift", "insider_purchases"):
        params = deep_merge(base["strategy"]["params"], variants[name]["strategy"]["params"])
        if name == "earnings_drift":
            w = ev.earnings_drift_weights(
                panel.close,
                eligible=panel.eligible,
                close_raw=panel.close_raw,
                earnings_events=events,
                member=panel.member,
                **params,
            )
        else:
            w = ev.insider_purchase_weights(
                panel.close, eligible=panel.eligible, insider_purchases=data["insider_purchases"], **params
            )
        w = w[w.index >= first]
        n = (w > 0).sum(axis=1)
        holdings[name] = {
            "median_names": float(n.median()),
            "p10_names": float(n.quantile(0.1)),
            "weeks_in_cash": int((n == 0).sum()),
            "weeks": len(n),
            "median_names_by_year": {int(y): float(v) for y, v in n.groupby(n.index.year).median().items()},
        }
    holdings["insider_purchases"]["pass"] = (
        holdings["insider_purchases"]["median_names"] >= MIN_MEDIAN_HOLDINGS
    )
    report["holdings"] = holdings

    # 3a. earnings drift event study
    ear = ev.announcement_returns(events, panel.close_raw, panel.member)
    kpos = ear["known_pos"].to_numpy()
    vals = ear["ear"].to_numpy()
    quint = np.full(len(ear), np.nan)
    for i in range(len(ear)):
        w = (kpos <= kpos[i]) & (kpos > kpos[i] - 252)
        if w.sum() >= 200:
            quint[i] = np.searchsorted(np.quantile(vals[w], [0.2, 0.4, 0.6, 0.8]), vals[i], side="right")
    ear["quintile"] = quint + 1
    cars = ev.event_car(ar, ear["symbol"].to_numpy(), kpos, [5, 21, 63])
    ear = pd.concat([ear, cars], axis=1)
    ear = ear[(ear["known_session"] >= first) & ear["quintile"].notna()]
    drift: dict = {"events": len(ear)}
    for h in (5, 21, 63):
        c = f"car_{h}"
        by_q = {int(q): ev.month_clustered_t(g[c], g["known_session"]) for q, g in ear.groupby("quintile")}
        top = ear[ear["quintile"] == 5].set_index("known_session")[c]
        bot = ear[ear["quintile"] == 1].set_index("known_session")[c]
        tm = top.groupby(top.index.to_period("M")).mean()
        bm = bot.groupby(bot.index.to_period("M")).mean()
        spread = (tm - bm).dropna()
        se = spread.std(ddof=1) / np.sqrt(len(spread)) if len(spread) > 1 else np.nan
        sp_dates = pd.Series(spread.index.to_timestamp())
        drift[c] = {
            "by_quintile": by_q,
            "top_minus_bottom": {
                "mean": float(spread.mean()) if len(spread) else None,
                "t": float(spread.mean() / se) if se and np.isfinite(se) and se > 0 else None,
                "months": len(spread),
            },
            "top_quintile_halves": halves(
                ear.loc[ear["quintile"] == 5, c].reset_index(drop=True),
                ear.loc[ear["quintile"] == 5, "known_session"].reset_index(drop=True),
                split,
            ),
            "top_minus_bottom_halves": {
                "first_half": float(spread[sp_dates.to_numpy() < split].mean()) if len(spread) else None,
                "second_half": float(spread[sp_dates.to_numpy() >= split].mean()) if len(spread) else None,
            },
        }
    report["earnings_drift_event_study"] = drift

    # 3b. insider purchase event study
    params = variants["insider_purchases"]["strategy"]["params"]
    q = ev.qualifying_purchases(
        data["insider_purchases"], min_value=float(params["min_value"]), owners=tuple(params["owners"])
    )
    q = q[q["symbol"].isin(panel.close.columns)].copy()
    q["known"] = ev.insider_known_sessions(q, panel.close.index)
    q = q.dropna(subset=["known"])
    # one event per company per known session (several insiders filing the same day count once)
    q = q.drop_duplicates(["symbol", "known"]).reset_index(drop=True)
    qpos = panel.close.index.get_indexer(pd.DatetimeIndex(q["known"]))
    q = pd.concat([q, ev.event_car(ar, q["symbol"].to_numpy(), qpos, [21, 63, 126])], axis=1)
    q = q[q["known"] >= first]
    ins: dict = {"events": len(q), "companies": int(q["symbol"].nunique())}
    for h in (21, 63, 126):
        c = f"car_{h}"
        ins[c] = {
            "all": ev.month_clustered_t(q[c], q["known"]),
            **halves(q[c].reset_index(drop=True), q["known"].reset_index(drop=True), split),
        }
    report["insider_event_study"] = ins

    out = ROOT / "reports" / "h4"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"checks__{manifest['snapshot_id']}.json"
    path.write_text(json.dumps(_round(report), indent=2, default=str))

    t = report["timing"]
    print(
        f"timing: peak day {t['peak_day']}, ratio {t['peak_ratio']:.2f} -> {'PASS' if t['pass'] else 'FAIL'}"
    )
    print("  mean |AR| by day: " + ", ".join(f"{k}: {v:.4f}" for k, v in t["mean_abs_ar_by_day"].items()))
    c = report["coverage"]
    print(f"coverage: {c['with_earnings_event']:.1%} of member-quarters -> {'PASS' if c['pass'] else 'FAIL'}")
    for name, h in holdings.items():
        print(f"holdings {name}: median {h['median_names']:.0f} names, {h['weeks_in_cash']} weeks in cash")
    for h in (5, 21, 63):
        tb = drift[f"car_{h}"]["top_minus_bottom"]
        if tb["mean"] is not None:
            print(f"drift CAR +{h}: top-bottom {tb['mean']:.2%} (t {tb['t'] or float('nan'):.2f})")
    for h in (21, 63, 126):
        al = ins[f"car_{h}"]["all"]
        if al["mean"] is not None:
            print(
                f"insider CAR +{h}: {al['mean']:.2%} (t {al['t'] or float('nan'):.2f}, {al['events']} events)"
            )
    print(f"report: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
