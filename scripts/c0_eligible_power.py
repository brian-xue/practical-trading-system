"""Final eligible-sample power for the C-1 candidates (C-0 Amendment 4, Brian 2026-12-17 15:44Z).

No return is read: counts, dates, a trading calendar and assumed variances only, so nothing
here is a trial. Since Amendment 6 the research price panel is opened only to check which
(symbol, session) pairs have a bar, so events the experiment could not price are not counted.

The binding sample is 2017-2021 (the only eligible stock-level block
before the locked 2022-2026 window), after every filter the experiment itself would apply:

- original 8-Ks only (8-K/A dropped), S&P 500 members on the filing date;
- one event per issuer per executable session;
- earnings confounding removed, EXECUTABLE rule (C-0 Amendment 5, 2026-12-17): no item 2.02 in
  the filing, and no earnings 8-K accepted from one day before the event's acceptance time up to
  the estimand's entry decision (that 8-K's own executable session on or before the entry
  session, 30-minute processing delay). An announcement known only after entry never changes the
  decision. The first version used +/- one calendar day of filing dates, which let a later
  announcement remove an earlier trade (look-ahead); it is kept only as an ex-post diagnostic;
- the subtype taxonomy below (fixed before any return is read);
- entry bars (Amendment 7, replacing Amendment 6's entry-and-exit rule): the member symbol has a
  bar on the entry session (for the spread also the two reaction closes, known before entry). A
  missing EXIT bar never removes an entered event: it is classified (ticker change followed by
  CIK, late exit after a gap, or stopped trading valued by the delisting rule) and counted;
- timing: the 21-session holding window, counted from the first session the estimand can trade,
  must end on or before the last 2021 session, so no outcome would come from 2022-2026.

Each subtype is reported under two estimands, because a family's admission does not carry over
from one to the other:
- mean: one-sample mean 21-session abnormal return, entered at the first executable open;
- reaction spread: long events whose [-1, +1] reaction is positive, short those whose reaction is
  negative, entered at the open after the reaction window closes. Reaction signs need returns, so
  they are ASSUMED: drawn at random with a fixed seed at 50/50 (the best split) and, as a
  sensitivity, 70/30.

Multiplicity: the written gate uses z = 2.8 (5% two-sided, 80% power). The report also gives the
MDE with a Bonferroni-adjusted z for k = 1..4 confirmatory hypotheses in the C-1 family, as a
bound on what Holm or max-t would cost. The admission rule itself is unchanged.

Usage:  python scripts/c0_eligible_power.py [--facts-snapshot latest:xbrl_fundamentals_v1]
Writes reports/c0/eligible_power__<snapshot>.json.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from statistics import NormalDist

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import c0_event_feasibility as c0
import numpy as np
import pandas as pd

from pts.data import edgar, eightk
from pts.data.checks import expected_sessions
from pts.data.panel import drop_reused_segments
from pts.data.store import load_snapshot, resolve_snapshot
from pts.features import power

ROOT = c0.ROOT
OUT = c0.OUT
SIGMA = c0.SIGMA_21D
INFLATION = c0.CLUSTER_INFLATION
WINDOW = 21
EFFECT = 0.01
GATE_N = 300
GATE_MDE = 0.01
ELIGIBLE = (2017, 2021)
LAST_ELIGIBLE_DAY = pd.Timestamp("2021-12-31")
PROCESSING_MINUTES = 30
REACTION_SESSIONS = 2  # [-1, +1] around the first market response session; entry at the next open
# (kept as a check: event_timeline gives the same reaction entry, see tests/test_c0_eligible_power.py)
SEED = 20261219
SPLITS = (0.5, 0.7)
K_TESTS = (1, 2, 3, 4)
GAP_SESSIONS = 20  # same reuse guard as the research panel and panel_coverage.py
# Ticker held by a different company inside a member spell (Amendment 6). The panel's IR bars
# start 2017-05-12, Gardner Denver's first NYSE day (ticker GDI); Gardner Denver took the name and
# ticker IR on 2020-03-02, when the member Ingersoll-Rand plc became Trane Technologies (TT). Bars
# before that date belong to the wrong company and are treated as absent.
IDENTITY_SWAPS = (("IR", pd.Timestamp("2020-03-02")),)

# Subtypes fixed before any return is read (Amendment 4). Order matters: the first match wins.
MA_SUBTYPES = (
    ("financing_to_new_obligations", lambda it: "2.03" in it),
    ("acquisition_completed_2_01", lambda it: "2.01" in it),
    ("routine_compensation_5_02", lambda it: "5.02" in it),
    ("core", lambda it: True),
)
NO_SUBTYPES = (
    ("triggering_event_2_04", lambda it: "2.04" in it),
    ("direct_obligation_2_03", lambda it: "2.03" in it),
)


def item_set(items: str) -> set[str]:
    return {x for x in str(items or "").split(",") if x}


def subtype(items: str, table) -> str | None:
    it = item_set(items)
    for name, rule in table:
        if rule(it):
            return name
    return None


def window_fits(
    start: pd.Series, sessions: pd.DatetimeIndex, last_day: pd.Timestamp, window: int
) -> pd.Series:
    """True where ``window`` sessions counted from ``start`` (inclusive) end on or before
    ``last_day``."""
    end = edgar.shift_sessions(start, sessions, window - 1)
    return end.notna() & (end <= last_day)


def eligible_frame(
    orig: pd.DataFrame,
    sessions: pd.DatetimeIndex,
    closes: pd.Series | None = None,
    *,
    years: tuple[int, int] = ELIGIBLE,
    last_day: pd.Timestamp = LAST_ELIGIBLE_DAY,
) -> tuple[pd.DataFrame, dict]:
    """Every original 8-K with its entry sessions, earnings-confounding flags and window checks.
    Returns the frame and the step-by-step counts of the shared filters."""
    # one timeline for the counts, the C-1 run and the forward collectors (edgar.event_timeline)
    tm = edgar.event_timeline(
        orig["acceptance_local"], sessions, closes, estimand="mean", processing_minutes=PROCESSING_MINUTES
    )
    tr = edgar.event_timeline(
        orig["acceptance_local"], sessions, closes, estimand="reaction", processing_minutes=PROCESSING_MINUTES
    )
    f = orig.assign(
        exec=tm["portfolio_entry_session"],
        fts=tm["first_market_response_session"],
        reaction_entry=tr["portfolio_entry_session"],
        earnings_within_1d_expost=eightk.earnings_within_days_expost(orig, 1),
    )
    f["earnings_known_mean"] = eightk.earnings_known_at_entry(
        f, f["exec"], sessions, processing_minutes=PROCESSING_MINUTES
    )
    f["earnings_known_reaction"] = eightk.earnings_known_at_entry(
        f, f["reaction_entry"], sessions, processing_minutes=PROCESSING_MINUTES
    )
    f["year"] = f["exec"].dt.year
    f = f[f["year"].between(*years)]
    f["mean_window_fits"] = window_fits(f["exec"], sessions, last_day, WINDOW)
    f["reaction_window_fits"] = window_fits(f["reaction_entry"], sessions, last_day, WINDOW)
    f["confounded_mean"] = f["earnings"] | f["earnings_known_mean"]
    f["confounded_reaction"] = f["earnings"] | f["earnings_known_reaction"]
    f["confounded_expost"] = f["earnings"] | f["earnings_within_1d_expost"]
    return f, {"original_8ks_in_years": len(f)}


def bar_index(bars: pd.DataFrame, cmap: pd.DataFrame, sessions: pd.DatetimeIndex) -> set:
    """(symbol, session) pairs with a usable close in the research panel, after the same
    reused-ticker guard as the research panel. Only presence is kept: no price or return is read
    into the report (Amendment 6)."""
    b = bars[np.isfinite(bars["close"]) & (bars["close"] > 0)][["symbol", "session"]].copy()
    b["session"] = pd.to_datetime(b["session"]).dt.normalize()
    b = b[b["symbol"].isin(set(cmap["symbol"])) & b["session"].isin(sessions)]
    spells = cmap[["symbol", "start", "end"]].drop_duplicates()
    b, _dropped = drop_reused_segments(b.assign(close=1.0), spells, sessions, GAP_SESSIONS)
    for sym, first_valid in IDENTITY_SWAPS:
        b = b[~((b["symbol"] == sym) & (b["session"] < first_valid))]
    return set(zip(b["symbol"], b["session"], strict=False))


LATE_EXIT_SESSIONS = 10  # a suspension or gap: exit at the first bar within this many sessions
EXIT_CLASSES = ("exit_bar", "ticker_change_followed", "late_exit_gap", "stopped_trading")


def entry_and_exit(
    f: pd.DataFrame, cmap: pd.DataFrame, have: set, sessions: pd.DatetimeIndex
) -> pd.DataFrame:
    """Ex-ante entry eligibility and ex-post exit observability, kept apart (Amendment 7).

    Entry (decided at the entry timestamp, no later information):
      mean      a bar on the entry session (the order fills at the open);
      reaction  bars on the close before the first tradable session, the close one session
                after it (the reaction, known before entry) and the entry session.
    The event's member symbol is the spell covering its filing date; any share class.

    Exit (what happens to an ENTERED position; never removes it):
      exit_bar                a bar on the scheduled exit session (entry + 20);
      ticker_change_followed  no bar under the entry symbol, but another symbol of the same CIK
                              has one (the company is followed through the ticker change);
      late_exit_gap           no bar on the exit session but one within LATE_EXIT_SESSIONS after
                              it (suspension or provider gap): exit at that bar;
      stopped_trading         none of the above: the security ceased trading in the window
                              (merger, acquisition, delisting); valued at its last close plus the
                              pre-set delisting return (src/pts/data/delisting.py).
    Adds entry_ok_mean, exit_mean, entry_ok_reaction, exit_reaction (exit is None if not entered)
    and stopped_removed_mean (True when a stopped position's spell ended inside the window)."""
    sess = pd.DatetimeIndex(sessions).normalize()
    pos_of = {d: i for i, d in enumerate(sess)}
    bars: dict[str, set[int]] = {}
    for sym, d in have:
        i = pos_of.get(pd.Timestamp(d).normalize())
        if i is not None:
            bars.setdefault(sym, set()).add(i)

    def p(series: pd.Series) -> np.ndarray:
        idx = sess.get_indexer(pd.to_datetime(series).dt.normalize())
        return np.where(pd.isna(series), -1, idx)

    exe, fts, rent = p(f["exec"]), p(f["fts"]), p(f["reaction_entry"])
    m = cmap[["symbol", "start", "end", "cik"]].copy()
    m["cik"] = m["cik"].astype("int64")
    by_cik = {c: g for c, g in m.groupby("cik")}
    n = len(f)
    out = {k: [None] * n for k in ("entry_ok_mean", "exit_mean", "entry_ok_reaction", "exit_reaction")}
    removed = [False] * n

    def exit_class(entering: list, all_syms: list, xpos: int) -> str:
        if any(xpos in bars.get(s, ()) for s in entering):
            return "exit_bar"
        if any(xpos in bars.get(s, ()) for s in all_syms if s not in entering):
            return "ticker_change_followed"
        late = range(xpos + 1, xpos + 1 + LATE_EXIT_SESSIONS)
        if any(any(j in bars.get(s, ()) for j in late) for s in entering):
            return "late_exit_gap"
        return "stopped_trading"

    for r, (cik, fd) in enumerate(zip(f["cik"].astype("int64"), f["filing_date"], strict=False)):
        g = by_cik.get(cik)
        if g is None:
            out["entry_ok_mean"][r] = out["entry_ok_reaction"][r] = False
            continue
        cover = g[(g["start"] <= fd) & (g["end"].isna() | (fd <= g["end"]))]
        syms, all_syms = sorted(set(cover["symbol"])), sorted(set(g["symbol"]))
        for est, need, entry in (
            ("mean", (exe[r],), exe[r]),
            ("reaction", (fts[r] - 1, fts[r] + 1, rent[r]), rent[r]),
        ):
            if entry < 0 or fts[r] < 0:
                out[f"entry_ok_{est}"][r] = False
                continue
            entering = [s for s in syms if all(i in bars.get(s, ()) for i in need)]
            out[f"entry_ok_{est}"][r] = bool(entering)
            if entering:
                xpos = entry + WINDOW - 1
                cls = exit_class(entering, all_syms, xpos)
                out[f"exit_{est}"][r] = cls
                if est == "mean" and cls == "stopped_trading" and xpos < len(sess):
                    ends = cover[cover["symbol"].isin(entering)]["end"]
                    removed[r] = bool(ends.notna().any() and (ends.dropna() <= sess[xpos]).any())
    res = f.copy()
    for k, v in out.items():
        res[k] = v
    res["entry_ok_mean"] = res["entry_ok_mean"].astype(bool)
    res["entry_ok_reaction"] = res["entry_ok_reaction"].astype(bool)
    res["stopped_removed_mean"] = removed
    return res


def exit_counts(g: pd.DataFrame, col: str) -> dict:
    out = {c: int((g[col] == c).sum()) for c in EXIT_CLASSES}
    if col == "exit_mean" and "stopped_removed_mean" in g:
        out["stopped_trading_spell_ended_in_window"] = int(
            ((g[col] == "stopped_trading") & g["stopped_removed_mean"]).sum()
        )
    return out


def _steps(g: pd.DataFrame) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    steps = {"family_filings": len(g)}
    g = g.dropna(subset=["exec"]).drop_duplicates(["cik", "exec"])
    steps["after_issuer_session_dedup"] = len(g)
    steps["expost_diagnostic_symmetric_exclusion_would_leave"] = int((~g["confounded_expost"]).sum())
    gm = g[~g["confounded_mean"]]
    steps["after_earnings_exclusion"] = len(gm)
    mean = gm[gm["mean_window_fits"]]
    steps["mean_after_window_ends_in_2021"] = len(mean)
    if "entry_ok_mean" in mean:
        steps["mean_without_entry_bar"] = int((~mean["entry_ok_mean"]).sum())
        mean = mean[mean["entry_ok_mean"]]
        steps["mean_after_entry_bar"] = len(mean)
        steps["mean_exit"] = exit_counts(mean, "exit_mean")
    gr = g[~g["confounded_reaction"]]
    steps["after_earnings_exclusion_reaction"] = len(gr)
    react = gr[gr["reaction_window_fits"]].dropna(subset=["reaction_entry"])
    steps["reaction_after_window_ends_in_2021"] = len(react)
    if "entry_ok_reaction" in react:
        steps["reaction_without_entry_bars"] = int((~react["entry_ok_reaction"]).sum())
        react = react[react["entry_ok_reaction"]]
        steps["reaction_after_entry_bars"] = len(react)
        steps["reaction_exit"] = exit_counts(react, "exit_reaction")
    return steps, mean, react


def multiplicity(mde_at_2_8: float | None) -> dict:
    if not mde_at_2_8:
        return {}
    nd = NormalDist()
    z80 = nd.inv_cdf(0.8)
    out = {}
    for k in K_TESTS:
        z = nd.inv_cdf(1 - 0.05 / (2 * k)) + z80
        out[f"k_{k}"] = {"z": round(z, 3), "mde": round(mde_at_2_8 * z / power.Z_MDE, 4)}
    return out


def gate(n: int, mde: float | None) -> bool:
    return bool(n >= GATE_N and mde is not None and mde <= GATE_MDE)


def estimand_report(mean: pd.DataFrame, react: pd.DataFrame, sessions: pd.DatetimeIndex, seed: int) -> dict:
    sess = pd.DatetimeIndex(sessions).normalize()
    m = mean.assign(session=sess.searchsorted(mean["exec"].dt.normalize().to_numpy()))
    prof = power.mean_profile(m, sigma=SIGMA, window=WINDOW, effect=EFFECT)
    mde = prof.get("written_rule_mde")
    out = {
        "mean": {
            **prof,
            "gate_passes": gate(len(m), mde),
            "multiplicity_bonferroni_bound": multiplicity(mde),
        },
        "reaction_spread": {
            "assumption": "reaction signs drawn at random (no returns read); 50/50 is the best split",
            "by_split": {},
        },
    }
    r = react.assign(session=sess.searchsorted(react["reaction_entry"].dt.normalize().to_numpy()))
    rng = np.random.default_rng(seed)
    u = rng.random(len(r))
    for share in SPLITS:
        long_ = u < share
        sp = power.spread_profile(r[long_], r[~long_], sigma=SIGMA, window=WINDOW, effect=EFFECT)
        mde_s = sp.get("written_rule_two_sample_mde")
        sp["gate_passes"] = gate(len(r), mde_s)
        sp["multiplicity_bonferroni_bound"] = multiplicity(mde_s)
        out["reaction_spread"]["by_split"][f"long_share_{share:g}"] = sp
    return out


def family_report(f: pd.DataFrame, mask: pd.Series, table, sessions, seed: int) -> dict:
    g = f[mask].copy()
    g["subtype"] = [subtype(x, table) for x in g["items"]]
    steps, mean, react = _steps(g)
    rep = {"filters": steps, "all_subtypes": estimand_report(mean, react, sessions, seed), "subtypes": {}}
    for i, (name, _rule) in enumerate(table):
        s_mean, s_react = mean[mean["subtype"] == name], react[react["subtype"] == name]
        miss = g[(g["subtype"] == name) & ~g["confounded_mean"] & g["mean_window_fits"]]
        miss = miss.dropna(subset=["exec"]).drop_duplicates(["cik", "exec"])
        rep["subtypes"][name] = {
            "mean_events": len(s_mean),
            "reaction_events": len(s_react),
            "mean_without_entry_bar": (
                int((~miss["entry_ok_mean"]).sum()) if "entry_ok_mean" in miss else None
            ),
            "mean_exit": exit_counts(s_mean, "exit_mean") if "exit_mean" in s_mean else None,
            **estimand_report(s_mean, s_react, sessions, seed + 10 * (i + 1)),
        }
    return rep


def final_mean_sample(f: pd.DataFrame, mask: pd.Series, table, name: str) -> pd.DataFrame:
    g = f[mask].copy()
    g["subtype"] = [subtype(x, table) for x in g["items"]]
    mean = _steps(g)[1]
    return mean[mean["subtype"] == name]


def overlap_report(a: pd.DataFrame, b: pd.DataFrame, sessions: pd.DatetimeIndex) -> dict:
    """Overlap of two final mean samples (H-E1 and H-N2): shared filings, shared issuer-sessions,
    and same-issuer events whose 21-session holding windows overlap. Counts only."""
    sess = pd.DatetimeIndex(sessions).normalize()
    pa = sess.get_indexer(a["exec"].dt.normalize())
    pb = sess.get_indexer(b["exec"].dt.normalize())
    b_by_cik: dict[int, np.ndarray] = {}
    for c, i in zip(b["cik"].astype("int64"), pb, strict=False):
        b_by_cik.setdefault(c, []).append(i)
    b_by_cik = {c: np.array(v) for c, v in b_by_cik.items()}
    a_overlap = 0
    for c, i in zip(a["cik"].astype("int64"), pa, strict=False):
        v = b_by_cik.get(c)
        if v is not None and (np.abs(v - i) < WINDOW).any():
            a_overlap += 1
    a_cal = pd.Series(1, index=a["exec"].dt.to_period("M")).groupby(level=0).sum()
    b_cal = pd.Series(1, index=b["exec"].dt.to_period("M")).groupby(level=0).sum()
    both = a_cal.index.intersection(b_cal.index)
    return {
        "h_e1_events": len(a),
        "h_n2_events": len(b),
        "shared_filings": len(set(a["accession"]) & set(b["accession"])),
        "shared_issuer_sessions": len(
            set(zip(a["cik"], a["exec"], strict=False)) & set(zip(b["cik"], b["exec"], strict=False))
        ),
        "issuers_in_both": len(set(a["cik"]) & set(b["cik"])),
        "h_e1_events_with_same_issuer_h_n2_window_overlap": a_overlap,
        "event_months_in_both": len(both),
        "event_month_count_correlation": round(float(np.corrcoef(a_cal[both], b_cal[both])[0, 1]), 3)
        if len(both) > 2
        else None,
        "note": "core H-E1 excludes co-filed 2.03 by definition, so shared filings should be 0; "
        "dependence comes from shared issuers, overlapping windows and common calendar months",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument(
        "--panel",
        default="latest:sp500_daily_v1",
        help="research price panel, read for bar presence only (Amendment 6); 'none' skips the filter",
    )
    a = ap.parse_args(argv)
    ctx = c0.load_context(a.facts_snapshot)
    # Calendar only (no prices): long enough to see whether a window would run into 2022.
    sessions = expected_sessions(c0.HISTORY_START, pd.Timestamp("2022-03-31"))
    closes = edgar.session_close_hours(sessions)
    snap = ctx["fman"]["snapshot_id"]
    ev, _fails, _sic, reading = c0.load_8k(ctx)
    orig = ev[~ev["is_amendment"]].copy()
    f, base = eligible_frame(orig, sessions, closes)
    panel_id = None
    if a.panel.lower() != "none":
        pman, pdata = load_snapshot(resolve_snapshot(a.panel))
        panel_id = pman["snapshot_id"]
        have = bar_index(pdata["bars"], ctx["cmap"], sessions)
        f = entry_and_exit(f, ctx["cmap"], have, sessions)
        base["price_panel"] = panel_id
        base["events_without_entry_bar_share"] = round(float((~f["entry_ok_mean"]).mean()), 4)
    print(f"{base['original_8ks_in_years']} original 8-Ks of members, 2017-2021; reading {reading['used']}")

    report = {
        "purpose": "final eligible-sample power for C-1 (no prices or returns read; not a trial)",
        "prereg": "docs/prereg/C0_EVENT_FEASIBILITY.md, Amendments 4-7",
        "facts_snapshot": snap,
        "eligible_years": list(ELIGIBLE),
        "gate": {
            "min_events": GATE_N,
            "max_written_rule_mde": GATE_MDE,
            "z": power.Z_MDE,
            "allowance": INFLATION,
            "sigma_21d": SIGMA,
        },
        "acceptance_reading": reading,
        "base": base,
        "measured_vs_assumed": {
            "measured": "counts after each filter, dates, sessions, issuers, window overlaps",
            "assumed": "sigma, rho, reaction signs and split, effect size for power",
        },
        "families": {
            "material_agreements": family_report(f, f["material_agreement"], MA_SUBTYPES, sessions, SEED),
            "new_obligations": family_report(f, f["new_obligation"], NO_SUBTYPES, sessions, SEED + 100),
        },
    }

    he1 = final_mean_sample(f, f["material_agreement"], MA_SUBTYPES, "core")
    hn2 = final_mean_sample(f, f["new_obligation"], NO_SUBTYPES, "direct_obligation_2_03")
    report["c1_family_overlap"] = overlap_report(he1, hn2, sessions)

    labels = OUT / f"item502_all_labels__{snap}.csv"
    if labels.exists():
        lab = pd.read_csv(labels)
        top = f["accession"].isin(set(lab.loc[lab["rule"] == "top_departure", "accession"]))
        report["families"]["top_officer_departures"] = {
            "note": "rule labels; admission needs the blind hand read (>= 25/30) AND this power",
            **family_report(f, top, (("all", lambda it: True),), sessions, SEED + 200),
        }

    out = Path(a.report_dir)
    out.mkdir(parents=True, exist_ok=True)
    path = out / (f"eligible_power__{snap}.json" if panel_id else f"eligible_power__{snap}__no_panel.json")
    path.write_text(json.dumps(report, indent=1, default=str))
    summary(report)
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
    return 0


def summary(rep: dict) -> None:
    print(f"H-E1 / H-N2 overlap: {rep.get('c1_family_overlap')}")
    print("family / subtype | mean n, MDE, pass, MDE at k=2 | spread 50/50 n, MDE, pass | spread 70/30 MDE")
    for fam, r in rep["families"].items():
        print(f"{fam}: filters {r['filters']}")
        rows = [("ALL", r["all_subtypes"]), *list(r["subtypes"].items())]
        for name, e in rows:
            m = e["mean"]
            s5 = e["reaction_spread"]["by_split"]["long_share_0.5"]
            s7 = e["reaction_spread"]["by_split"]["long_share_0.7"]
            n_r = s5.get("n_top", 0) + s5.get("n_bottom", 0)
            print(
                f"  {name:30s} {m.get('events', 0):5d} {m.get('written_rule_mde')} {m.get('gate_passes')}"
                f" {m.get('multiplicity_bonferroni_bound', {}).get('k_2', {}).get('mde')}"
                f" | {n_r:5d} {s5.get('written_rule_two_sample_mde')} {s5.get('gate_passes')}"
                f" | {s7.get('written_rule_two_sample_mde')}"
            )


if __name__ == "__main__":
    sys.exit(main())
