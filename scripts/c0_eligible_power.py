"""Final eligible-sample power for the C-1 candidates (C-0 Amendment 4, Brian 2026-12-17 15:44Z).

No price or return is read: counts, dates, a trading calendar and assumed variances only, so
nothing here is a trial. The binding sample is 2017-2021 (the only eligible stock-level block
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
REACTION_SESSIONS = 2  # [-1, +1] around the first tradable session; entry at the next open
SEED = 20261219
SPLITS = (0.5, 0.7)
K_TESTS = (1, 2, 3, 4)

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
    exe = edgar.executable_session(orig["acceptance_local"], sessions, PROCESSING_MINUTES)
    fts = edgar.first_tradable_session(orig["acceptance_local"], sessions, close_hours=closes)
    f = orig.assign(
        exec=exe,
        fts=fts,
        reaction_entry=edgar.shift_sessions(fts, sessions, REACTION_SESSIONS),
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


def _steps(g: pd.DataFrame) -> tuple[dict, pd.DataFrame, pd.DataFrame]:
    steps = {"family_filings": len(g)}
    g = g.dropna(subset=["exec"]).drop_duplicates(["cik", "exec"])
    steps["after_issuer_session_dedup"] = len(g)
    steps["expost_diagnostic_symmetric_exclusion_would_leave"] = int((~g["confounded_expost"]).sum())
    gm = g[~g["confounded_mean"]]
    steps["after_earnings_exclusion"] = len(gm)
    mean = gm[gm["mean_window_fits"]]
    steps["mean_after_window_ends_in_2021"] = len(mean)
    gr = g[~g["confounded_reaction"]]
    steps["after_earnings_exclusion_reaction"] = len(gr)
    react = gr[gr["reaction_window_fits"]].dropna(subset=["reaction_entry"])
    steps["reaction_after_window_ends_in_2021"] = len(react)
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
        rep["subtypes"][name] = {
            "mean_events": len(s_mean),
            "reaction_events": len(s_react),
            **estimand_report(s_mean, s_react, sessions, seed + 10 * (i + 1)),
        }
    return rep


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--report-dir", default=str(OUT))
    a = ap.parse_args(argv)
    ctx = c0.load_context(a.facts_snapshot)
    # Calendar only (no prices): long enough to see whether a window would run into 2022.
    sessions = expected_sessions(c0.HISTORY_START, pd.Timestamp("2022-03-31"))
    closes = edgar.session_close_hours(sessions)
    snap = ctx["fman"]["snapshot_id"]
    ev, _fails, _sic, reading = c0.load_8k(ctx)
    orig = ev[~ev["is_amendment"]].copy()
    f, base = eligible_frame(orig, sessions, closes)
    print(f"{base['original_8ks_in_years']} original 8-Ks of members, 2017-2021; reading {reading['used']}")

    report = {
        "purpose": "final eligible-sample power for C-1 (no prices or returns read; not a trial)",
        "prereg": "docs/prereg/C0_EVENT_FEASIBILITY.md, Amendment 4",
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
    path = out / f"eligible_power__{snap}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    summary(report)
    print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path.name}")
    return 0


def summary(rep: dict) -> None:
    print("family / subtype | mean n, MDE, pass | spread 50/50 n, MDE, pass | spread 70/30 MDE")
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
                f" | {n_r:5d} {s5.get('written_rule_two_sample_mde')} {s5.get('gate_passes')}"
                f" | {s7.get('written_rule_two_sample_mde')}"
            )


if __name__ == "__main__":
    sys.exit(main())
