"""A-3: S&P 500 fundamentals composite (Stage 2, Track A), discovery checks and the one
pre-registered locked look.

The composite (src/pts/features/composite.py) weights two economic families equally: the
profitability family (gross profitability, operating profitability and ROA, which share one
family weight) and negative net share issuance. Universe: point-in-time S&P 500 members that
are non-financial by as-of SIC code. Small-cap A-2 findings stay exploratory and are not used.

Two modes:

``discovery`` (2017-01-31 to 2021-12-31, purpose research). Everything that the pre-registration
needs before the locked window opens: signal correlations, overlapping coverage, missing-data
counts under both missing-data rules, the power of the confirmation (smallest detectable
active return), and a dress rehearsal of every confirmation analysis below.

``confirm`` (first decision 2022-01-31, to 2026-12-31, purpose locked_validation). Refuses to
run unless docs/prereg/A3_CONFIRMATION.md is committed and unchanged and ``--confirm-locked``
is given. The primary run goes first; every secondary is a counted reuse of the same look.

Both modes run, through the full execution and cost simulator (next-open fills, half spread
plus square-root impact, delisting returns), monthly rebalancing:

- the primary: composite tilt (weight proportional to composite rank) against the scored
  universe at equal weight (every stock with a composite, the same names, the same costs);
- secondaries: top fifth; sector-neutral composite (demeaned within SIC division); no rows
  whose SIC is today's code (fallback); 10 bps half spread; severe delisting returns; the
  other missing-data rule;
- executable ETF benchmarks (SPY, RSP, QUAL, SPHQ, buy and hold);
- factor exposures (Fama-French five factors plus momentum) of the portfolio and of its
  active return;
- holdings stability (turnover, name overlap).

Predictive information is reported separately from economics: composite rank IC, partial
rank IC given the eight E-1 price features (the information statistic), sector-neutral IC,
Fama-MacBeth slope and decile spreads.

Usage:
  uv run python scripts/a3_run.py discovery
  uv run python scripts/a3_run.py confirm --confirm-locked      # only after the review
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from pts import evaluate as ev
from pts import experiment, ledger
from pts import locked as locked_period
from pts.data.store import load_snapshot, pivot_field, resolve_snapshot
from pts.features import composite as cp
from pts.features import fundamentals as fu
from pts.ml.features import rank_normalize

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


a2 = _load("a2_run")
e1 = _load("e1_run")

PREREG = "docs/prereg/A3_CONFIRMATION.md"
OUT = ROOT / "reports" / "a3"
SIGNAL_ID = "a3_sp500_fundamentals_composite"
BENCH_SNAPSHOT = "latest:a3_benchmarks_v1"
ETFS = ["SPY", "RSP", "QUAL", "SPHQ"]
FACTORS = ["mkt_rf", "smb", "hml", "rmw", "cma", "mom"]
SIGNALS = ["gross_profitability", "operating_profitability", "roa", "net_share_issuance"]

# ---- the frozen design (docs/prereg/A3_CONFIRMATION.md fixes these values before the look)
PRIMARY_RULE = "any_family"  # missing-data rule: at least one family score
CONSTRUCTION = "tilt"
HALF_SPREAD_BPS = 3.0
STRESS_SPREAD_BPS = 10.0
ECONOMIC_MARGIN = 0.0010  # +-0.10% a month: equivalence margin for "no meaningful edge"
ALPHA = 0.05  # one-sided level for both decision rules
CONFIRM_MONTHS = 58  # holding months from 2022-01-31 to the last full month of 2026
# the locked look uses exactly the snapshots the discovery run used (pre-registration, section 3)
CONFIRM_SNAPSHOTS = {
    "facts": "20261216-5cad21be81a9",
    "aux": "20261216-68454a05e4e7",
    "prices": "20261212-8e232d919190",
    "bench": "20261217-ff24f0bcbaf4",
}
APPROVAL_PREFIX = "Status: approved"

WINDOWS = {
    "discovery": {"start": "2016-01-01", "first_decision": "2017-01-31", "end": "2021-12-31"},
    "confirm": {"start": "2020-06-01", "first_decision": "2022-01-31", "end": "2026-12-31"},
}


def prereg_approved(path: str = PREREG) -> bool:
    """The draft pre-registration says ``Status: DRAFT``; the look needs Brian's approval line."""
    f = ROOT / path
    return f.exists() and any(ln.strip().startswith(APPROVAL_PREFIX) for ln in f.read_text().splitlines())


def other_rule(rule: str) -> str:
    return next(r for r in cp.MISSING_RULES if r != rule)


# Each portfolio: (score column, construction, half spread, delisting scenario, its benchmark)
def variants(rule: str) -> dict[str, dict]:
    alt = other_rule(rule)
    v = {
        "primary": dict(score=f"comp_{rule}", construction=CONSTRUCTION, bench="ew_scored"),
        "ew_scored": dict(score=f"comp_{rule}", construction="equal", bench=None),
        "top_fifth": dict(score=f"comp_{rule}", construction="top", bench="ew_scored"),
        "sector_neutral": dict(score=f"comp_sn_{rule}", construction=CONSTRUCTION, bench="ew_scored"),
        "no_sic_fallback": dict(
            score=f"comp_pit_{rule}", construction=CONSTRUCTION, bench="ew_no_sic_fallback"
        ),
        "ew_no_sic_fallback": dict(score=f"comp_pit_{rule}", construction="equal", bench=None),
        "cost10": dict(
            score=f"comp_{rule}", construction=CONSTRUCTION, spread=STRESS_SPREAD_BPS, bench="ew_cost10"
        ),
        "ew_cost10": dict(score=f"comp_{rule}", construction="equal", spread=STRESS_SPREAD_BPS, bench=None),
        "delist_severe": dict(
            score=f"comp_{rule}", construction=CONSTRUCTION, delisting="severe", bench="ew_delist_severe"
        ),
        "ew_delist_severe": dict(score=f"comp_{rule}", construction="equal", delisting="severe", bench=None),
        "alt_rule": dict(score=f"comp_{alt}", construction=CONSTRUCTION, bench="ew_alt_rule"),
        "ew_alt_rule": dict(score=f"comp_{alt}", construction="equal", bench=None),
    }
    for x in v.values():
        x.setdefault("spread", HALF_SPREAD_BPS)
        x.setdefault("delisting", "primary")
    return v


# ----------------------------------------------------------------------------- scores


def add_composites(nf: pd.DataFrame) -> pd.DataFrame:
    """Composite columns for both missing-data rules: plain, sector-neutral (demeaned within SIC
    division, then re-ranked) and point-in-time SIC only (rows on today's code dropped)."""
    fam = cp.family_scores(nf)
    nf["fam_profitability"], nf["fam_issuance"] = fam["profitability"], fam["issuance"]
    pit = nf["sic_pit_known"].astype(bool)
    for rule in cp.MISSING_RULES:
        raw = cp.composite_raw(nf, rule)
        nf[f"comp_{rule}"] = cp.composite(nf, rule)
        keys = [nf.index.get_level_values(0), nf["division"]]
        sn = (raw - raw.groupby(keys).transform("mean")).where(raw.notna())
        nf[f"comp_sn_{rule}"] = _rerank(sn)
        nf[f"comp_pit_{rule}"] = _rerank(raw.where(pit))
    return nf


def _rerank(s: pd.Series) -> pd.Series:
    wide = s.unstack("symbol")
    return rank_normalize(wide, wide.notna()).stack().reindex(s.index)


def score_panel(nf: pd.DataFrame, col: str) -> pd.DataFrame:
    return nf[col].dropna().unstack("symbol").sort_index()


def panel_hash(w: pd.DataFrame) -> str:
    h = pd.util.hash_pandas_object(w.stack(), index=True).to_numpy().tobytes()
    return hashlib.sha256(h).hexdigest()[:16]


# ----------------------------------------------------------------------------- statistics


def mean_corr(nf: pd.DataFrame, cols: list[str]) -> dict:
    mats = [g[cols].corr(method="spearman") for _, g in nf.groupby(level=0) if len(g) >= 30]
    m = sum(mats) / len(mats)
    return {a: {b: round(float(m.at[a, b]), 3) for b in cols} for a in cols}


def predictive(nf: pd.DataFrame, col: str) -> dict:
    pic, slope = a2.partial_and_fm(nf, col)
    return {
        "rank_ic": {k: v for k, v in ev.ic_summary(nf[col], nf["label"]).items()},
        "partial_ic": ev.nw_mean(pic),
        "fama_macbeth_slope": ev.nw_mean(slope),
        "sector_neutral_ic": ev.nw_mean(a2.sector_neutral_ic(nf, col)),
        "deciles": ev.decile_table(nf[col], nf["fwd"]),
    }


def daily_factors(bench: dict) -> pd.DataFrame | None:
    if "factors5" not in bench:
        return None
    f = bench["factors5"].set_index("session")[[*FACTORS[:-1], "rf"]]
    if "momentum_factor" in bench:
        f = f.join(bench["momentum_factor"].set_index("session")[["mom"]], how="inner")
    f.index = pd.to_datetime(f.index)
    return f


def exposures(daily: pd.Series, fac: pd.DataFrame | None, excess: bool) -> dict | None:
    if fac is None:
        return None
    f = fac.reindex(daily.index).dropna()
    if len(f) < 120:
        return None
    y = daily.reindex(f.index) - (f["rf"] if excess else 0.0)
    cols = [c for c in FACTORS if c in f]
    try:
        r = ev.factor_alpha(y, f[cols])
    except (ValueError, np.linalg.LinAlgError):
        return None
    return {k: r[k] for k in ("alpha", "alpha_t", "alpha_ann", "betas", "beta_t", "r2", "n")}


def etf_monthly(bench: dict) -> pd.DataFrame:
    bars = bench["bars"]
    close = pivot_field(bars[bars["symbol"].isin(ETFS)], "close")
    close.index = pd.to_datetime(close.index)
    return close.resample("ME").last().pct_change()


def decide(info_t, info_mean, active: pd.Series) -> dict:
    p_info = ev.one_sided_p(info_t)
    s = ev.nw_mean(active)
    p_econ = ev.one_sided_p(s["t"])
    eq = ev.tost(active, ECONOMIC_MARGIN) if s["t"] is not None else {"equivalent": None}
    info = bool(info_mean is not None and info_mean > 0 and p_info is not None and p_info <= ALPHA)
    if s["mean"] is not None and s["mean"] > 0 and p_econ is not None and p_econ <= ALPHA:
        econ = "confirmed"
    elif eq.get("equivalent"):
        econ = "no_meaningful_edge"
    else:
        econ = "inconclusive"
    return {
        "information": {"partial_ic_p_one_sided": p_info, "confirmed": info},
        "economic": {"active_p_one_sided": p_econ, "equivalence": eq, "reading": econ},
    }


# ----------------------------------------------------------------------------- runs


def run_config(mode, name, v, manifest, fman, aman, wind, score_hash, reuse_reason=None) -> dict:
    rule = {**a2.UNIVERSES["sp500"]["rule"], "delisting_scenario": v["delisting"]}
    cfg = {
        "name": f"a3_{mode}__{name}",
        "hypothesis": "A-3",
        "stage": 2,
        "purpose": "research" if mode == "discovery" else locked_period.PURPOSE,
        "role": "primary" if name == "primary" else "secondary",
        "idea_source": "stage2_plan_track_a",
        "prereg": PREREG if mode == "confirm" else a2.PREREG,
        "data": {
            "snapshot": manifest["snapshot_id"],
            "start": wind["start"],
            "end": wind["end"],
            "first_decision": wind["first_decision"],
            "facts_snapshot": fman["snapshot_id"],
            "aux_snapshot": aman["snapshot_id"],
            "score_panel_hash": score_hash,
        },
        "membership_universe": rule,
        "strategy": {"name": "fundamental_score", "params": {"construction": v["construction"]}},
        "costs": {"half_spread_bps": v["spread"]},
        "fill": "next_open",
        "cash_rate": "ff_rf",
        "benchmarks": {"equal_weight_members": {"kind": "equal_weight_eligible"}},
        "a3": {"score": v["score"], "variant": name},
    }
    if mode == "confirm":
        cfg["locked"] = {"signal_id": SIGNAL_ID, "prereg_file": PREREG}
        if reuse_reason:
            cfg["locked"]["reuse_reason"] = reuse_reason
    return cfg


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["discovery", "confirm"])
    ap.add_argument("--confirm-locked", action="store_true", help="required for the one locked look")
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--aux-snapshot", default="latest:xbrl_pit_aux_v1")
    ap.add_argument("--bench-snapshot", default=BENCH_SNAPSHOT)
    ap.add_argument("--reuse-reason", default=None, help="only if a confirm run must be repeated")
    ap.add_argument("--only", nargs="*", default=None, help="variants to run (tests only)")
    ap.add_argument("--ledger", default=str(ROOT / ledger.DEFAULT_LEDGER))
    ap.add_argument("--runs-dir", default=str(ROOT / "runs"))
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--skip-git-check", action="store_true", help="tests only")
    a = ap.parse_args(argv)
    mode = a.mode
    if mode == "confirm":
        if not a.confirm_locked:
            print("confirm opens the locked 2022-2026 window once; add --confirm-locked after the review.")
            return 2
        if not a.skip_git_check and not a2.prereg_committed(PREREG):
            print(f"{PREREG} must be committed and unchanged before the locked look.")
            return 2
        if not a.skip_git_check and not prereg_approved(PREREG):
            print(f"{PREREG} is still a draft; the look needs a line starting '{APPROVAL_PREFIX}'.")
            return 2
    wind = WINDOWS[mode]

    def log(msg: str) -> None:
        print(msg, flush=True)

    fman, fds = load_snapshot(resolve_snapshot(a.facts_snapshot))
    aman, aux = load_snapshot(resolve_snapshot(a.aux_snapshot))
    if aman.get("facts_snapshot") and aman["facts_snapshot"] != fman["snapshot_id"]:
        raise ValueError(f"aux snapshot {aman['snapshot_id']} was built from {aman['facts_snapshot']}")
    cmap = fds["xbrl_cik_map"]
    for c in ("start", "end"):
        cmap[c] = pd.to_datetime(cmap[c])
    for k in ("first_xbrl_filed", "first_revenue_filed"):
        aux["first_revenue"][k] = pd.to_datetime(aux["first_revenue"][k])
    aux["sic_history"]["filed"] = pd.to_datetime(aux["sic_history"]["filed"])
    prepared = fu.prepare(fds["xbrl_facts"])
    try:
        bman, bench = load_snapshot(resolve_snapshot(a.bench_snapshot))
    except FileNotFoundError:
        bman, bench = None, {}
        log(f"no {a.bench_snapshot} snapshot: ETF benchmarks and five-factor exposures skipped")

    spec = {**a2.UNIVERSES["sp500"], **{k: wind[k] for k in ("start", "first_decision")}}
    if mode == "confirm":
        spec["snapshot"] = CONFIRM_SNAPSHOTS["prices"]
    manifest, sds = load_snapshot(resolve_snapshot(spec["snapshot"]))
    if mode == "confirm" and not a.skip_git_check:
        got = {
            "facts": fman["snapshot_id"],
            "aux": aman["snapshot_id"],
            "prices": manifest["snapshot_id"],
            "bench": bman["snapshot_id"] if bman else None,
        }
        if got != CONFIRM_SNAPSHOTS:
            print(f"the locked look must use the pre-registered snapshots {CONFIRM_SNAPSHOTS}; got {got}")
            return 2
    if mode == "confirm":
        # refuse before any locked-period price is read, not only when the first run is logged
        probe = run_config(
            mode, "primary", variants(PRIMARY_RULE)["primary"], manifest, fman, aman, wind, "-"
        )
        if a.reuse_reason:
            probe["locked"]["reuse_reason"] = a.reuse_reason
        lp = Path(a.ledger)
        locked_period.check(probe, pd.Timestamp(wind["end"]), [lp, lp.parent / "shards"], ROOT)
    _m, _panel, data_end, df = a2.universe_rows(
        "sp500", spec, cmap, aux, prepared, {}, log, end=wind["end"], ds=(manifest, sds)
    )
    nf = a2.rank_signals(df[df["excluded"].isna()].copy())
    nf = add_composites(nf)
    log(f"  {len(nf):,} non-financial member-months, {nf.index.get_level_values(0).nunique()} months")

    # ---------------------------------------------------------------- data checks (discovery)
    checks: dict = {}
    corr_cols = [*SIGNALS, "fam_profitability", "fam_issuance", f"comp_{PRIMARY_RULE}", *a2.PRICE_FEATURES]
    n_prof = nf[cp.FAMILIES["profitability"]].notna().sum(axis=1)
    checks = {
        "correlations_mean_monthly_spearman": mean_corr(nf, corr_cols),
        "coverage": {
            s: float(nf[s].notna().mean()) for s in [*SIGNALS, *(f"comp_{r}" for r in cp.MISSING_RULES)]
        },
        "coverage_patterns": {k: round(float(v), 4) for k, v in cp.coverage_patterns(nf).items()},
        "profitability_members_present": {
            str(k): round(float(v), 4) for k, v in n_prof.value_counts(normalize=True).sort_index().items()
        },
        "missing_composite_by_division": {
            r: {
                k: int(v)
                for k, v in nf.loc[nf[f"comp_{r}"].isna(), "division"]
                .fillna("unknown")
                .value_counts()
                .items()
            }
            for r in cp.MISSING_RULES
        },
        "sic_fallback_share": float((~nf["sic_pit_known"].astype(bool)).mean()),
        "pre_revenue_share": float(nf["pre_revenue"].mean()),
    }

    # ---------------------------------------------------------------- predictive information
    pred = {c: predictive(nf, c) for c in [f"comp_{PRIMARY_RULE}", f"comp_sn_{PRIMARY_RULE}"]}
    for c in ["fam_profitability", "fam_issuance", f"comp_{other_rule(PRIMARY_RULE)}"]:
        pic, _ = a2.partial_and_fm(nf, c)
        pred[c] = {"rank_ic": ev.nw_mean(ev.rank_ic(nf[c], nf["label"])), "partial_ic": ev.nw_mean(pic)}
    pred[f"comp_{PRIMARY_RULE}"]["sector_exposure"] = a2.sector_exposure(nf, f"comp_{PRIMARY_RULE}")

    # ---------------------------------------------------------------- portfolios
    ledger_path = Path(a.ledger)
    fac = daily_factors(bench)
    etf = etf_monthly(bench) if bench else None
    vs = variants(PRIMARY_RULE)
    order = list(vs) if a.only is None else [k for k in vs if k in a.only]
    recs, port = {}, {}
    for i, name in enumerate(order):
        v = vs[name]
        w = score_panel(nf, v["score"])
        reuse = None
        if mode == "confirm" and (i > 0 or a.reuse_reason):
            reuse = a.reuse_reason or "pre-registered secondary analysis of the same A-3 look"
        cfg = run_config(mode, name, v, manifest, fman, aman, wind, panel_hash(w), reuse)
        ds = {**sds, "_manifest": manifest, "fundamental_scores": w}
        rec = experiment.run(
            cfg, ledger_path=ledger_path, runs_root=Path(a.runs_dir), keep_curves=True, datasets=ds
        )
        recs[name] = rec
        log(f"  {rec['trial_id']} {cfg['name']}  net Sharpe {rec['results']['strategy']['sharpe']:+.2f}")

    for name, rec in recs.items():
        v = vs[name]
        eq = rec["_curves"]["strategy"]
        r = {
            "trial_id": rec["trial_id"],
            "net": {
                k: rec["results"]["strategy"].get(k) for k in ("cagr", "ann_vol", "sharpe", "max_drawdown")
            },
            "costs": {
                k: rec["results"]["strategy"].get(k) for k in ("turnover_ann_one_way", "cost_drag_ann")
            },
            "ew_all_members_sharpe": rec["results"]["equal_weight_members"].get("sharpe"),
            "holdings": e1.turnover_overlap(rec["_weights"]),
            "factor_exposure": exposures(eq.pct_change().dropna(), fac, excess=True),
        }
        if v["bench"] and v["bench"] in recs:
            beq = recs[v["bench"]]["_curves"]["strategy"]
            active = (e1.monthly(eq) - e1.monthly(beq)).dropna()
            r["active_vs_benchmark"] = {"benchmark": v["bench"], **ev.nw_mean(active)}
            r["tracking_error_ann"] = float(active.std(ddof=1) * np.sqrt(12)) if len(active) > 2 else None
            r["active_equivalence"] = ev.tost(active, ECONOMIC_MARGIN) if len(active) > 2 else None
            r["active_factor_exposure"] = exposures(
                (eq.pct_change() - beq.pct_change()).dropna(), fac, excess=False
            )
            r["weight_overlap_with_benchmark"] = e1.weight_overlap(
                rec["_weights"], recs[v["bench"]]["_weights"]
            )
            sd = float(active.std(ddof=1)) if len(active) > 2 else None
            r["min_detectable_active_monthly"] = (
                None if sd is None else float((1.645 + 0.842) * sd / np.sqrt(CONFIRM_MONTHS))
            )
            r["_active"] = active
        if etf is not None:
            m = e1.monthly(eq)
            r["vs_etfs"] = {}
            for t in ETFS:
                if t in etf:
                    d = (m - etf[t].reindex(m.index)).dropna()
                    r["vs_etfs"][t] = {
                        **ev.nw_mean(d),
                        "etf_sharpe_ann_excess_free": _sharpe(etf[t], m.index),
                    }
        port[name] = r

    prim = port.get("primary", {})
    decision = None
    if "_active" in prim:
        pic = pred[f"comp_{PRIMARY_RULE}"]["partial_ic"]
        decision = decide(pic["t"], pic["mean"], prim["_active"])
    for r in port.values():
        r.pop("_active", None)

    report = {
        "mode": mode,
        "confirmatory_look": mode == "confirm",
        "facts_snapshot": fman["snapshot_id"],
        "aux_snapshot": aman["snapshot_id"],
        "price_snapshot": manifest["snapshot_id"],
        "bench_snapshot": bman["snapshot_id"] if bman else None,
        "window": {**wind, "data_end": str(pd.Timestamp(data_end).date())},
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "design": {
            "families": cp.FAMILIES,
            "primary_missing_rule": PRIMARY_RULE,
            "construction": CONSTRUCTION,
            "benchmark": "scored universe at equal weight (same names, same costs)",
            "half_spread_bps": HALF_SPREAD_BPS,
            "economic_margin_monthly": ECONOMIC_MARGIN,
            "alpha_one_sided": ALPHA,
        },
        "sample": {
            "member_months": len(nf),
            "months": int(nf.index.get_level_values(0).nunique()),
            "scored_share": float(nf[f"comp_{PRIMARY_RULE}"].notna().mean()),
        },
        "data_checks": checks
        if mode == "discovery"
        else {k: checks[k] for k in ("coverage", "sic_fallback_share")},
        "predictive": pred,
        "portfolios": port,
        "decision": decision,
        "decision_note": (
            "dress rehearsal on discovery data; not a test"
            if mode == "discovery"
            else "pre-registered decision on the one locked look"
        ),
    }
    rep = Path(a.report_dir)
    rep.mkdir(parents=True, exist_ok=True)
    out = rep / f"a3_{mode}__{fman['snapshot_id']}.json"
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print_summary(report, log)
    log(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out.name}")
    return 0


def _sharpe(r: pd.Series, idx: pd.DatetimeIndex) -> float | None:
    x = r.reindex(idx).dropna()
    return float(x.mean() / x.std(ddof=1) * np.sqrt(12)) if len(x) > 2 and x.std(ddof=1) > 0 else None


def print_summary(rep: dict, log) -> None:
    f = lambda v, s="+.2f": "  -  " if v is None else format(v, s)  # noqa: E731
    if rep["mode"] == "discovery":
        c = rep["data_checks"]
        log("\ncorrelations (mean monthly Spearman):")
        corr = c["correlations_mean_monthly_spearman"]
        for x in [*SIGNALS, "fam_profitability", "fam_issuance"]:
            log(
                f"  {x:24s} "
                + " ".join(f"{corr[x][y]:+.2f}" for y in [*SIGNALS, "fam_profitability", "fam_issuance"])
            )
        log("coverage: " + ", ".join(f"{k} {v:.2f}" for k, v in c["coverage"].items()))
        log(
            "coverage patterns: "
            + ", ".join(f"{k}: {v:.3f}" for k, v in list(c["coverage_patterns"].items())[:6])
        )
        log(f"SIC fallback share {c['sic_fallback_share']:.3f}; pre-revenue {c['pre_revenue_share']:.3f}")
    log("\npredictive: rank IC (t) | partial IC given price features (t) | sector-neutral IC (t)")
    for k, p in rep["predictive"].items():
        ic, pic, sn = p["rank_ic"], p["partial_ic"], p.get("sector_neutral_ic", {})
        log(
            f"  {k:26s} {f(ic.get('mean'), '+.3f')} ({f(ic.get('t'))}) | {f(pic.get('mean'), '+.3f')} "
            f"({f(pic.get('t'))}) | {f(sn.get('mean'), '+.3f')} ({f(sn.get('t'))})"
        )
    log("\nportfolios: net Sharpe | active/month vs benchmark (t) | TE/yr | turnover/yr | min detectable/mo")
    for k, r in rep["portfolios"].items():
        act = r.get("active_vs_benchmark", {})
        log(
            f"  {k:20s} {f(r['net']['sharpe'])} | {f(act.get('mean'), '+.4f')} ({f(act.get('t'))}) | "
            f"{f(r.get('tracking_error_ann'), '.3f')} | {f(r['costs']['turnover_ann_one_way'], '.2f')} | "
            f"{f(r.get('min_detectable_active_monthly'), '.4f')}"
        )
    vs = rep["portfolios"].get("primary", {}).get("vs_etfs") or {}
    if vs:
        log(
            "primary minus ETF, per month (t): "
            + ", ".join(f"{t} {f(d['mean'], '+.4f')} ({f(d['t'])})" for t, d in vs.items())
        )
    fe = rep["portfolios"].get("primary", {}).get("active_factor_exposure")
    if fe:
        log(f"primary active factor exposure: {fe}")
    log(f"decision ({rep['decision_note']}): {rep['decision']}")


if __name__ == "__main__":
    raise SystemExit(main())
