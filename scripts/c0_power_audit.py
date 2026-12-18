"""Stage 2 audit of C-0 (items 1, 4, 6 and 7 of Brian's brief of 2026-12-17 07:32Z).

No price or return is read: everything here is counts, dates and assumed variances, so nothing is
a trial. Fixed in docs/prereg/C0_EVENT_FEASIBILITY.md, Amendment 3, before the first run.

Usage:  python scripts/c0_power_audit.py [--facts-snapshot latest:xbrl_fundamentals_v1]
Uses the same cached inputs as scripts/c0_event_feasibility.py (submissions JSON, Form 3/4/5 sets,
the XBRL facts snapshot) and, if present, the all-filings 5.02 labels from `--all-502`.

Writes reports/c0/power_audit__<snapshot>.json with:
- timestamps: which acceptance-time reading matches EDGAR's filing dates; hour profile; how far
  the first run's Eastern reading moved events; early closes; weekends and holidays; amendments
  and same-day duplicates; first tradable and first executable sessions;
- SUE: point-in-time decile tails and the two-sample MDE and power by window (pooled, usable,
  replication 2012-2016, discovery 2017-2021), written rule and factor model with and without the
  tails' covariance;
- earnings-announcement return (EAR): the sample, with tails assigned at random (no returns);
- the SUE-with-reaction signal: sample restrictions and the delay its slower input imposes;
- restructuring and impairment: co-filed earnings and other items, and power after exclusions;
- every 8-K family, insider purchases and (if labelled) top-officer departures: one-sample MDE
  under the written rule and the overlapping-window factor model, beside the first run's numbers.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import c0_event_feasibility as c0
import numpy as np
import pandas as pd

from pts.data import edgar, eightk
from pts.features import event_dependence as dep
from pts.features import power

ROOT = c0.ROOT
OUT = c0.OUT
SIGMA = c0.SIGMA_21D
WINDOW = 21
EFFECT = 0.01  # the 1.0% of the written admission rule
RHOS = (0.0, 0.02, 0.05, 0.10)
PERIODS = {
    "pooled_2009_2021": (2009, 2021, "the written gate's sample"),
    "usable_2011_2021": (2011, 2021, "years with SUE coverage of at least 70%"),
    "replication_2012_2016": (2012, 2016, "not inspected by any project run; post-publication for PEAD"),
    "discovery_2017_2021": (2017, 2021, "exploratory reuse: Stage 1 H-4 inspected earnings and insider here"),
}
PROCESSING_MINUTES = 30
SEED = 20261218
MIN_REF = 200  # SUE values needed in the look-back window before tails are set


def _hours(local: pd.Series) -> pd.Series:
    return local.dt.hour + local.dt.minute / 60.0


def timestamp_audit(ev: pd.DataFrame, sessions: pd.DatetimeIndex, closes: pd.Series, reading: dict) -> dict:
    loc = ev["acceptance_local"]
    east = edgar.acceptance_local(ev["acceptance_raw"], "eastern")
    fts = edgar.first_tradable_session(loc, sessions, close_hours=closes)
    fts_flat = edgar.first_tradable_session(loc, sessions)
    fts_east = edgar.first_tradable_session(east, sessions)
    exe = edgar.executable_session(loc, sessions, PROCESSING_MINUTES)
    sess = pd.DatetimeIndex(sessions).normalize()

    def pos(d):
        return session_index(sessions, d)

    shift_east = (pos(fts_east) - pos(fts)).dropna()
    h = _hours(loc)
    on_session = loc.dt.normalize().isin(sess)
    dst = loc.dt.tz_localize(edgar.NY, ambiguous="NaT", nonexistent="NaT").map(
        lambda t: bool(t.dst()) if pd.notna(t) else None
    )
    orig = ev[~ev["is_amendment"]]
    dup = {}
    for fam in [*eightk.FAMILIES, "earnings"]:
        g = orig[orig[fam]].assign(fts=fts.loc[orig[orig[fam]].index])
        dup[fam] = {
            "filings": len(g),
            "same_issuer_same_first_session_extra": int(len(g) - len(g.drop_duplicates(["cik", "fts"]))),
        }
    amend = ev[ev["is_amendment"]]
    return {
        "acceptance_time_reading": reading,
        "hour_profile_new_york": {
            "pre_open_before_0930": round(float((h < 9.5).mean()), 4),
            "regular_0930_1600": round(float(((h >= 9.5) & (h < 16)).mean()), 4),
            "after_close_1600_1730": round(float(((h >= 16) & (h < 17.5)).mean()), 4),
            "late_after_1730": round(float((h >= 17.5).mean()), 4),
            "median_hour": round(float(h.median()), 2),
        },
        "eastern_reading_effect": {
            "share_first_session_later_under_eastern": round(float((shift_east > 0).mean()), 4),
            "share_first_session_earlier_under_eastern": round(float((shift_east < 0).mean()), 4),
            "note": "later = the first run waited longer than needed (no look-ahead);"
            " earlier would be a leak",
        },
        "early_close_days": {
            "filings_on_early_close_days": int(loc.dt.normalize().isin(closes[closes < 16].index).sum()),
            "first_session_moved_by_early_close": int((fts != fts_flat).sum()),
        },
        "accepted_on_non_session_day_share": round(float((~on_session).mean()), 4),
        "daylight_saving_share": round(float(dst.dropna().astype(bool).mean()), 4),
        "amendments": {
            "share": round(float(ev["is_amendment"].mean()), 4),
            "rule": "8-K/A never starts an event; it can only follow an original already counted",
            "amendments_without_original_same_issuer_within_30d": int(
                sum(
                    1
                    for c, d in zip(amend["cik"], amend["filing_date"], strict=False)
                    if not (
                        (orig["cik"] == c)
                        & (orig["filing_date"] <= d)
                        & (orig["filing_date"] >= d - pd.Timedelta(days=30))
                    ).any()
                )
            )
            if len(amend) <= 5000
            else None,
        },
        "duplicates_collapsed_per_family": dup,
        "executable_minus_first_tradable_sessions": {
            str(k): round(float(v), 4)
            for k, v in (pos(exe) - pos(fts)).dropna().value_counts(normalize=True).sort_index().items()
        },
        "rules": {
            "first_tradable_session": "the session whose own close (13:00 on early-close days)"
            " is after acceptance",
            "first_executable_session": "first 09:30 open at or after acceptance"
            f" + {PROCESSING_MINUTES} minutes",
            "reaction_window": "close of day -2 to close of day +1 around the first tradable session (day 0);"
            " a reaction signal trades first at the open of day +2",
            "date_only_inputs": "XBRL filed dates and Form 4 filing dates: the first session after that date",
            "compound_signal": "the latest executable session of all its inputs",
        },
    }


def session_index(sessions: pd.DatetimeIndex, days: pd.Series) -> pd.Series:
    """Integer position of each day in ``sessions`` (NaN where the day is missing)."""
    sess = pd.DatetimeIndex(sessions).normalize()
    d = pd.to_datetime(pd.Series(days)).dt.normalize()
    out = pd.Series(np.nan, index=d.index)
    ok = d.notna()
    out[ok] = sess.searchsorted(d[ok].to_numpy())
    return out


def by_period(frame: pd.DataFrame, year_col: str = "year"):
    if year_col not in frame.columns:
        frame = frame.assign(**{year_col: pd.Series(dtype=int)})
    for name, (lo, hi, note) in PERIODS.items():
        yield name, note, frame[(frame[year_col] >= lo) & (frame[year_col] <= hi)]


def sue_audit(ctx: dict, sessions: pd.DatetimeIndex) -> tuple[dict, pd.DataFrame]:
    s = c0.sue_frame(ctx)
    s = s[s["sue"].notna()].copy()
    s["exec"] = edgar.date_only_executable(pd.to_datetime(s["filed"]), sessions)
    s = s.dropna(subset=["exec"])
    s["session"] = session_index(sessions, s["exec"]).astype(int)
    s["year"] = s["exec"].dt.year
    s["tail"] = power.pit_tails(s["sue"], s["filed"], q=0.1, lookback_days=365, min_ref=MIN_REF)
    out = {
        "valid_sue": len(s),
        "tail_rule": "top / bottom 10% against SUE values filed in the previous 365 days"
        f" (at least {MIN_REF})",
        "no_breakpoint_share": round(float(s["tail"].isna().mean()), 4),
        "periods": {},
    }
    for name, note, g in by_period(s):
        top, bot = g[g["tail"] == "top"], g[g["tail"] == "bottom"]
        prof = power.spread_profile(top, bot, sigma=SIGMA, rhos=RHOS, window=WINDOW, effect=EFFECT)
        prof.update(
            note=note,
            valid_sue=len(g),
            gate_written_rule_passes=bool(prof.get("written_rule_two_sample_mde", 1) <= 0.01),
            tail_sessions_shared={
                "top_weighted_events_per_session": round(
                    dep.weighted_cluster_size(top.groupby("session").size().to_numpy()), 2
                )
                if len(top)
                else None,
                "bottom_weighted_events_per_session": round(
                    dep.weighted_cluster_size(bot.groupby("session").size().to_numpy()), 2
                )
                if len(bot)
                else None,
                "sessions_with_both_tails": len(set(top["session"]) & set(bot["session"])),
            },
        )
        out["periods"][name] = prof
    return out, s


def ear_audit(
    orig: pd.DataFrame, fts: pd.Series, sessions: pd.DatetimeIndex, draws: int = 20
) -> tuple[dict, pd.DataFrame]:
    e = orig[orig["earnings"]].assign(fts=fts.loc[orig[orig["earnings"]].index]).dropna(subset=["fts"])
    e = e.drop_duplicates(["cik", "fts"])
    w = edgar.reaction_window(e["fts"], sessions)
    e = e.assign(exec=w["executable"]).dropna(subset=["exec"])
    e["session"] = session_index(sessions, e["exec"]).astype(int)
    e["year"] = e["exec"].dt.year
    e["quarter"] = e["exec"].dt.to_period("Q")
    out = {
        "earnings_8k_events": len(e),
        "tail_rule": "assumed: 10% top and 10% bottom drawn at random within each calendar quarter "
        f"({draws} draws, seed {SEED}); real tails need returns and are left to C-1",
        "periods": {},
    }
    rng = np.random.default_rng(SEED)
    for name, note, g in by_period(e):
        mdes = {r: [] for r in RHOS}
        bounds = {r: [] for r in RHOS}
        written = None
        for _ in range(draws):
            u = pd.Series(rng.random(len(g)), index=g.index)
            rank = u.groupby(g["quarter"]).rank(pct=True)
            top, bot = g[rank > 0.9], g[rank <= 0.1]
            prof = power.spread_profile(top, bot, sigma=SIGMA, rhos=RHOS, window=WINDOW, effect=EFFECT)
            if "by_assumed_rho" not in prof:
                continue
            written = prof
            for r in RHOS:
                row = prof["by_assumed_rho"][f"rho_{r:g}"]
                mdes[r].append(row["mde_spread"])
                bounds[r].append(row["mde_no_cross_covariance_bound"])
        if written is None:
            out["periods"][name] = {"note": note, "events": len(g), "n_top": 0, "n_bottom": 0}
            continue
        out["periods"][name] = {
            "note": note,
            "events": len(g),
            "n_top": written["n_top"],
            "n_bottom": written["n_bottom"],
            "written_rule_two_sample_mde": written["written_rule_two_sample_mde"],
            "written_rule_power_at_effect": written["written_rule_power_at_effect"],
            "factor_model": {
                f"rho_{r:g}": {
                    "mde_spread_median": round(float(np.median(mdes[r])), 4),
                    "mde_spread_max": round(float(np.max(mdes[r])), 4),
                    "power_at_effect_median": round(
                        power.power(EFFECT, float(np.median(mdes[r])) / power.Z_MDE), 3
                    ),
                    "mde_no_cross_covariance_bound_median": round(float(np.median(bounds[r])), 4),
                }
                for r in RHOS
            },
        }
    return out, e


def agreement_audit(sue: pd.DataFrame, ear: pd.DataFrame, sessions: pd.DatetimeIndex) -> dict:
    """SUE-with-reaction: each SUE quarter matched to the latest earnings 8-K of the same issuer
    within the 75 days before the XBRL filing; usable at the later of the two inputs."""
    rows = []
    e_by = {c: g.sort_values("fts") for c, g in ear.groupby("cik")}
    for r in sue.itertuples(index=False):
        g = e_by.get(r.cik)
        if g is None:
            continue
        cand = g[
            (g["fts"] <= pd.Timestamp(r.filed)) & (g["fts"] >= pd.Timestamp(r.filed) - pd.Timedelta(days=75))
        ]
        if cand.empty:
            continue
        m = cand.iloc[-1]
        rows.append({"cik": r.cik, "sue": r.sue, "sue_exec": r.exec, "ear_exec": m["exec"]})
    a = pd.DataFrame(rows)
    if a.empty:
        return {"matched": 0}
    a["exec"] = a[["sue_exec", "ear_exec"]].max(axis=1)
    a["session"] = session_index(sessions, a["exec"]).astype(int)
    a["year"] = a["exec"].dt.year
    delay = session_index(sessions, a["exec"]) - session_index(sessions, a["ear_exec"])
    out = {
        "restrictions": {
            "earnings_8k_events": len(ear),
            "valid_sue_quarters": len(sue),
            "sue_matched_to_an_earnings_8k": len(a),
            "earnings_8k_without_usable_sue_share": round(1 - len(a) / max(1, len(ear)), 4),
        },
        "delay_sessions_from_reaction_signal_to_compound_signal": power_delay_summary(delay),
        "share_compound_after_10_sessions": round(float((delay > 10).mean()), 4),
        "leg_rule": "assumed: long when SUE > 0 and the reaction is positive, short when both negative;"
        " reaction signs drawn at random (independent of SUE), so each leg is about a quarter",
        "periods": {},
    }
    rng = np.random.default_rng(SEED + 1)
    for name, note, g in by_period(a):
        pos = rng.random(len(g)) < 0.5
        top = g[(g["sue"] > 0) & pos]
        bot = g[(g["sue"] < 0) & ~pos]
        prof = power.spread_profile(top, bot, sigma=SIGMA, rhos=RHOS, window=WINDOW, effect=EFFECT)
        prof["note"] = note
        prof["matched"] = len(g)
        out["periods"][name] = prof
    return out


def power_delay_summary(x: pd.Series) -> dict:
    x = x.dropna()
    if x.empty:
        return {}
    return {
        "median": float(x.median()),
        "p75": float(x.quantile(0.75)),
        "p90": float(x.quantile(0.9)),
        "same_session_share": round(float((x == 0).mean()), 4),
    }


def family_events(orig: pd.DataFrame, fam: str, exe: pd.Series, sessions) -> pd.DataFrame:
    g = orig[orig[fam]].assign(exec=exe.loc[orig[orig[fam]].index]).dropna(subset=["exec"])
    g = g.drop_duplicates(["cik", "exec"])
    g["session"] = session_index(sessions, g["exec"]).astype(int)
    g["year"] = g["exec"].dt.year
    return g


def mean_by_period(g: pd.DataFrame) -> dict:
    out = {}
    for name, note, p in by_period(g):
        prof = power.mean_profile(p, sigma=SIGMA, rhos=RHOS, window=WINDOW, effect=EFFECT)
        prof["note"] = note
        if "written_rule_mde" in prof:
            prof["gate_written_rule_passes"] = bool(
                prof["events"] >= 300 and prof["written_rule_mde"] <= 0.01
            )
        out[name] = prof
    return out


def restructuring_audit(orig: pd.DataFrame, exe: pd.Series, sessions) -> dict:
    fam = "restructuring_impairment"
    g = family_events(orig, fam, exe, sessions)
    earn = orig[orig["earnings"]].groupby("cik")["filing_date"].apply(lambda s: np.sort(s.to_numpy()))
    other = [f for f in eightk.FAMILIES if f != fam]

    def near_earnings(r, days):
        e = earn.get(r.cik)
        if e is None:
            return False
        d = np.datetime64(r.filing_date)
        j = np.searchsorted(e, d - np.timedelta64(days, "D"))
        return bool(j < len(e) and e[j] <= d + np.timedelta64(days, "D"))

    # Executable rule (C-0 Amendment 5): only earnings 8-Ks public by the event's entry session.
    known = eightk.earnings_known_at_entry(
        orig, exe.reindex(orig.index), sessions, processing_minutes=PROCESSING_MINUTES
    )
    g["earnings_known_at_entry"] = known.loc[g.index]
    g["same_filing_earnings"] = g["earnings"]
    # The +/- day sets below look at filings after entry: EX-POST attribution diagnostics only.
    g["earnings_within_1d"] = [near_earnings(r, 1) for r in g.itertuples(index=False)]
    g["earnings_within_5d"] = [near_earnings(r, 5) for r in g.itertuples(index=False)]
    g["other_family_same_filing"] = g[other].any(axis=1)
    g["reg_fd_or_other_same_filing"] = g["reg_fd"] | g["other"]
    cofiled = {f: int(g[f].sum()) for f in other if g[f].sum()}
    sets = {
        "A_all_events": g,
        "B_expost_no_earnings_within_1d": g[~g["earnings_within_1d"]],
        "C_expost_B_and_no_other_family_in_filing": g[
            ~g["earnings_within_1d"] & ~g["other_family_same_filing"]
        ],
        "D_expost_no_earnings_within_5d": g[~g["earnings_within_5d"]],
        "E_executable_no_earnings_known_at_entry": g[~g["earnings"] & ~g["earnings_known_at_entry"]],
    }
    return {
        "events": len(g),
        "original_gate": {
            "rule": "at least 300 events 2009-2021 and written-rule MDE <= 1.0%",
            "first_run_events": 705,
            "first_run_mde": 0.0127,
            "result": "failed (recorded as written; Brian kept the family as limited-evidence exploratory)",
        },
        "confounders": {
            "same_filing_earnings_share": round(float(g["same_filing_earnings"].mean()), 4),
            "earnings_known_at_entry_share": round(float(g["earnings_known_at_entry"].mean()), 4),
            "expost_earnings_within_1d_share": round(float(g["earnings_within_1d"].mean()), 4),
            "expost_earnings_within_5d_share": round(float(g["earnings_within_5d"].mean()), 4),
            "other_family_same_filing_share": round(float(g["other_family_same_filing"].mean()), 4),
            "reg_fd_or_8_01_same_filing_share": round(float(g["reg_fd_or_other_same_filing"].mean()), 4),
            "co_filed_family_counts": cofiled,
        },
        "after_exclusions": {k: mean_by_period(v) for k, v in sets.items()},
        "exclusion_note": (
            "B, C and D use filings up to 1 or 5 days after the event (ex-post attribution, not "
            "executable); E is the executable rule (C-0 Amendment 5)"
        ),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--skip-form345", action="store_true", help="tests only")
    a = ap.parse_args(argv)
    ctx = c0.load_context(a.facts_snapshot)
    sessions = ctx["sessions"]
    closes = edgar.session_close_hours(sessions)
    snap = ctx["fman"]["snapshot_id"]
    print(f"{len(ctx['ciks'])} S&P 500 companies from {snap}", flush=True)
    ev, _fails, _sic, reading = c0.load_8k(ctx)
    print(f"acceptance time reading: {reading}", flush=True)
    fts = edgar.first_tradable_session(ev["acceptance_local"], sessions, close_hours=closes)
    exe = edgar.executable_session(ev["acceptance_local"], sessions, PROCESSING_MINUTES)
    report = {
        "purpose": "audit of C-0 power and timing (no prices or returns read; not a trial)",
        "prereg": "docs/prereg/C0_EVENT_FEASIBILITY.md (Amendment 3)",
        "facts_snapshot": snap,
        "assumptions": {
            "sigma_21d_abnormal": SIGMA,
            "window_sessions": WINDOW,
            "z": power.Z_MDE,
            "effect_for_power": EFFECT,
            "assumed_rho_common_daily_component": RHOS,
            "written_rule_allowance": c0.CLUSTER_INFLATION,
            "processing_minutes": PROCESSING_MINUTES,
        },
        "measured_vs_assumed": {
            "measured": "event counts, dates, sessions, issuers, overlaps, tail membership of SUE",
            "assumed": "sigma, rho, EAR tails and signs (need returns), effect size for power",
        },
    }
    report["timestamps"] = timestamp_audit(ev, sessions, closes, reading)
    orig = ev[~ev["is_amendment"]]

    print("SUE ...", flush=True)
    report["sue"], sue = sue_audit(ctx, sessions)
    print("EAR ...", flush=True)
    report["ear"], ear = ear_audit(orig, fts, sessions)
    report["sue_with_reaction"] = agreement_audit(sue, ear, sessions)
    print("restructuring ...", flush=True)
    report["restructuring"] = restructuring_audit(orig, exe, sessions)

    print("families ...", flush=True)
    fams = {}
    for fam in eightk.FAMILIES:
        g = family_events(orig, fam, exe, sessions)
        if len(g):
            old = dep.dependence_profile(g.assign(month=g["filing_date"].dt.to_period("M")), sigma=SIGMA)
            fams[fam] = {
                "estimand": "one-sample mean 21-session abnormal return (one-sample formula is correct)",
                "first_run_dependence_deff_rho_0.1": old.get("by_assumed_same_day_correlation", {})
                .get("rho_0.1", {})
                .get("deff_two_way"),
                "periods": mean_by_period(g),
            }
    report["families"] = fams

    labels = OUT / f"item502_all_labels__{snap}.csv"
    if labels.exists():
        lab = pd.read_csv(labels)
        top = orig[orig["accession"].isin(set(lab.loc[lab["rule"] == "top_departure", "accession"]))]
        top = top.assign(management_change=True)
        g = family_events(top, "management_change", exe, sessions)
        report["top_officer_departures"] = {
            "source": labels.name,
            "events": len(g),
            "periods": mean_by_period(g),
            "note": "rule labels; usable only if the blind hand read passes",
        }
    else:
        report["top_officer_departures"] = {
            "pending": "run c0_event_feasibility.py --only-502 --all-502 first"
        }

    if not a.skip_form345:
        print("insider ...", flush=True)
        _tr, _buys, opp, clusters = c0.insider_events(ctx)
        oe = opp.groupby(["issuer_cik", "filing_date"]).size().reset_index()
        ins = {}
        for name, frame, col in (("opportunistic", oe, "filing_date"), ("clusters", clusters, "event_date")):
            d = pd.DataFrame(
                {"cik": frame["issuer_cik"].to_numpy(), "date": pd.to_datetime(frame[col]).to_numpy()}
            )
            d["exec"] = edgar.date_only_executable(d["date"], sessions)
            d = d.dropna(subset=["exec"])
            d["session"] = session_index(sessions, d["exec"]).astype(int)
            d["year"] = d["exec"].dt.year
            ins[name] = {"periods": mean_by_period(d)}
        report["insider"] = ins

    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"power_audit__{snap}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    summary(report)
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
    return 0


def summary(rep: dict) -> None:
    t = rep["timestamps"]
    print("acceptance reading:", t["acceptance_time_reading"])
    print("hours:", t["hour_profile_new_york"], "| eastern effect:", t["eastern_reading_effect"])
    print("period | n top/bottom | written MDE (power) | factor rho .05 MDE (power) | no-cross bound")
    for label, block in (
        ("SUE", rep["sue"]["periods"]),
        ("SUE+reaction", rep["sue_with_reaction"].get("periods", {})),
    ):
        for k, p in block.items():
            r = p.get("by_assumed_rho", {}).get("rho_0.05", {})
            print(
                f"  {label:12s} {k:22s} {p.get('n_top')}/{p.get('n_bottom')} | "
                f"{p.get('written_rule_two_sample_mde')} ({p.get('written_rule_power_at_effect')}) | "
                f"{r.get('mde_spread')} ({r.get('power_at_effect')}) | "
                f"{r.get('mde_no_cross_covariance_bound')}"
            )
    for k, p in rep["ear"]["periods"].items():
        if "factor_model" not in p:
            continue
        f = p["factor_model"]["rho_0.05"]
        print(
            f"  {'EAR':12s} {k:22s} {p['n_top']}/{p['n_bottom']} | {p['written_rule_two_sample_mde']} "
            f"({p['written_rule_power_at_effect']}) | "
            f"{f['mde_spread_median']} ({f['power_at_effect_median']})"
        )
    print("one-sample families | period | n | written MDE (power) | factor rho .05 MDE (power)")
    rows = [(f, v["periods"]) for f, v in rep["families"].items()]
    rows += [(f"restructuring {k}", v) for k, v in rep["restructuring"]["after_exclusions"].items()]
    rows += [(f"insider {k}", v["periods"]) for k, v in rep.get("insider", {}).items()]
    if "periods" in rep.get("top_officer_departures", {}):
        rows.append(("top departures", rep["top_officer_departures"]["periods"]))
    for name, periods in rows:
        for k, p in periods.items():
            if not p.get("events"):
                continue
            r = p["by_assumed_rho"]["rho_0.05"]
            print(
                f"  {name:42s} {k:22s} {p['events']:6d} | {p['written_rule_mde']} "
                f"({p['written_rule_power_at_effect']}) | {r['mde']} ({r['power_at_effect']})"
            )


if __name__ == "__main__":
    raise SystemExit(main())
