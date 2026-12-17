"""A-2: screen of ten pre-registered fundamentals signals, discovery period only (to 2021-12-31).

Pre-registration: docs/prereg/A2_FUNDAMENTALS.md (written and committed before any A-2
return was computed; the script refuses to run otherwise). The 2022-2026 window stays locked
for these signals: every price panel ends on 2021-12-31 and pts.locked checks each run.

For each signal and universe (S&P 500 from 2017; S&P 400 and Russell 2000 from late 2019, when
the free point-in-time holdings start), on non-financial members (point-in-time SIC), monthly:

- coverage: share of eligible non-financial members with a value;
- rank IC with next-month return, and the same within SIC divisions (sector-neutral);
- incremental information beyond the eight E-1 price features: partial rank IC (the signal's
  rank after removing what the price-feature ranks explain; the primary statistic) and the
  Fama-MacBeth slope with the price features as controls;
- sector exposure of the top fifth;
- economics: top-minus-bottom decile spread (equal and value weighted) with factor alpha
  (market, size, value, momentum), and the top fifth at equal weight, net of trading costs,
  against all eligible non-financial members at equal weight;
- multiple testing over the 30 signal-universe tests: Holm and Benjamini-Hochberg on the
  one-sided p of the primary statistic, and the deflated Sharpe ratio of the top-fifth active
  return over the 30 trials.

Each signal-universe test is logged as one A-2 trial in ledger/trials.jsonl.
Writes reports/a2/a2_screen__<facts snapshot>.json (statistics only).

Usage:  uv run python scripts/a2_run.py
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import itertools

import numpy as np
import pandas as pd

from pts import evaluate as ev
from pts import ledger
from pts import locked as locked_period
from pts.data import sic, xbrl
from pts.data.store import load_snapshot, resolve_snapshot
from pts.experiment import rule_panel
from pts.features import fundamentals as fu
from pts.ml.features import build_dataset, rank_normalize
from pts.strategies.cross_section import _decision_dates

ROOT = Path(__file__).resolve().parents[1]
PREREG = "docs/prereg/A2_FUNDAMENTALS.md"
OUT = ROOT / "reports" / "a2"
DISCOVERY_END = "2021-12-31"
PRICE_FEATURES = [
    "mom_12_1",
    "mom_6_1",
    "rev_1m",
    "vol_252",
    "vol_63",
    "max_ret_21",
    "high_52w",
    "dollar_vol_63",
]
SMALLCAP = "20261213-352eb2bc9910"
_SMALL_RULE = {
    "exclude_file": f"reports/h7/excluded_keys__{SMALLCAP}.json",
    "mode": "point_in_time",
    "min_history": 252,
    "history_slack": 21,
    "gap_sessions": 20,
    "availability": "filing_date",
    "filing_dates_file": "reports/audit/nport_filing_dates.json",
    "delisting_scenario": "primary",
    "delisting_resolution_file": f"reports/s2_0/delisting_sec__{SMALLCAP}.json",
    "corporate_actions_file": "configs/data/corporate_actions.yaml",
    "price_corrections_file": "configs/data/price_corrections.yaml",
}
UNIVERSES = {
    "sp500": {
        "snapshot": "latest:sp500_daily_v1",
        "start": "2016-01-01",
        "first_decision": "2017-01-31",
        "cik_universe": "sp500",
        "half_spread_bps": 3.0,
        "rule": {
            "dataset": "membership",
            "mode": "point_in_time",
            "min_history": 252,
            "history_slack": 21,
            "gap_sessions": 20,
            "delisting_scenario": "primary",
            "corporate_actions_file": "configs/data/corporate_actions.yaml",
            "price_corrections_file": "configs/data/price_corrections.yaml",
        },
    },
    "sp400": {
        "snapshot": SMALLCAP,
        "start": "2018-06-01",
        "first_decision": "2019-10-31",
        "cik_universe": "sp400_ijh",
        "half_spread_bps": 5.0,
        "rule": {"dataset": "membership_ijh", **_SMALL_RULE},
    },
    "r2000": {
        "snapshot": SMALLCAP,
        "start": "2018-06-01",
        "first_decision": "2019-10-31",
        "cik_universe": "r2000_iwm",
        "half_spread_bps": 10.0,
        "rule": {"dataset": "membership_iwm", **_SMALL_RULE},
    },
}
SCREEN_Q = 0.10  # Benjamini-Hochberg level for "passes the screen"
TOP, DECILES = 0.2, 10


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout


def prereg_committed(path: str = PREREG) -> bool:
    tracked = _git("ls-files", "--error-unmatch", path).strip() == path
    clean = _git("status", "--porcelain", "--", path).strip() == ""
    return tracked and clean


def universe_config(name: str, spec: dict, facts_snap: str, aux_snap: str) -> dict:
    return {
        "name": f"a2_screen__{name}",
        "hypothesis": "A-2",
        "stage": 2,
        "purpose": "research",
        "idea_source": "stage2_plan_track_a",
        "prereg": PREREG,
        "data": {
            "snapshot": spec["snapshot"],
            "start": spec["start"],
            "end": DISCOVERY_END,
            "first_decision": spec["first_decision"],
            "facts_snapshot": facts_snap,
            "aux_snapshot": aux_snap,
        },
        "membership_universe": spec["rule"],
        "costs": {"half_spread_bps": spec["half_spread_bps"]},
    }


# ----------------------------------------------------------------------------- mapping


def cik_lookup(cmap: pd.DataFrame, universe: str, symbols, d: pd.Timestamp, tol_days: int = 92) -> pd.Series:
    """CIK of each symbol on d from the A-1 map's spells for this universe (a spell containing d
    first, else the nearest within ``tol_days``, which covers the holdings filing lag)."""
    m = cmap[(cmap["universe"] == universe) & cmap["symbol"].isin(symbols)].dropna(subset=["cik"])
    if m.empty:
        return pd.Series(dtype="Int64")
    end = m["end"].fillna(pd.Timestamp("2100-01-01"))
    dist = np.maximum((m["start"] - d).dt.days, (d - end).dt.days).clip(lower=0)
    m = m.assign(_dist=dist)[dist <= tol_days].sort_values(["_dist", "start"], ascending=[True, False])
    return m.drop_duplicates("symbol").set_index("symbol")["cik"].astype(int)


def market_value(panel, symbols, ciks: pd.Series, vals: pd.DataFrame, d: pd.Timestamp) -> pd.Series:
    """Shares (latest count dated on or before d) x the raw close on the count's date, carried
    to d by the adjusted price change (so splits between the two dates cancel). By symbol."""
    out = {}
    raw, adj = panel.close_raw, panel.close
    for s in symbols:
        c = ciks.get(s)
        if c is None or c not in vals.index:
            continue
        sh, sd = vals.at[c, "shares_out"], vals.at[c, "shares_date"]
        if not np.isfinite(sh) or pd.isna(sd) or (d - sd).days > fu.MAX_AGE_DAYS:
            continue
        col = raw[s].loc[:sd].dropna()
        if col.empty:
            continue
        s0 = col.index[-1]
        if (sd - s0).days > 10 or not np.isfinite(adj.at[s0, s]) or adj.at[s0, s] <= 0:
            continue
        out[s] = sh * col.iloc[-1] * adj.at[d, s] / adj.at[s0, s]
    return pd.Series(out, dtype=float)


# ----------------------------------------------------------------------------- statistics


def _ols_resid(y: np.ndarray, X: np.ndarray) -> np.ndarray:
    X1 = np.column_stack([np.ones(len(y)), X])
    b, *_ = np.linalg.lstsq(X1, y, rcond=None)
    return y - X1 @ b


def partial_and_fm(df: pd.DataFrame, col: str) -> tuple[pd.Series, pd.Series]:
    """Per date: rank IC of the signal rank's residual on the price-feature ranks, and the
    Fama-MacBeth slope of the return rank on the signal rank with the features as controls."""
    pic, slope = {}, {}
    for d, g in df.dropna(subset=[col, "label"]).groupby(level=0):
        if len(g) < 30:
            continue
        x, y, F = g[col].to_numpy(float), g["label"].to_numpy(float), g[PRICE_FEATURES].to_numpy(float)
        r = _ols_resid(x, F)
        pic[d] = pd.Series(r).corr(pd.Series(y), method="spearman")
        X = np.column_stack([np.ones(len(y)), x, F])
        b, *_ = np.linalg.lstsq(X, y, rcond=None)
        slope[d] = b[1]
    return pd.Series(pic), pd.Series(slope)


def sector_neutral_ic(df: pd.DataFrame, col: str) -> pd.Series:
    g = df.dropna(subset=[col, "label"])
    keys = [g.index.get_level_values(0), g["division"]]
    s = g[col] - g.groupby(keys)[col].transform("mean")
    y = g["label"] - g.groupby(keys)["label"].transform("mean")
    return ev.rank_ic(s, y)


def sector_exposure(df: pd.DataFrame, col: str) -> dict:
    rows = []
    for _, g in df.dropna(subset=[col]).groupby(level=0):
        top = g[g[col] >= g[col].quantile(1 - TOP)]
        rows.append(top["division"].value_counts(normalize=True) - g["division"].value_counts(normalize=True))
    if not rows:
        return {}
    over = pd.concat(rows, axis=1).fillna(0.0).mean(axis=1).sort_values()
    return {
        "top_fifth_minus_universe_share": {k: round(float(v), 4) for k, v in over.items()},
        "largest_overweight": [over.index[-1], float(over.iloc[-1])],
        "largest_underweight": [over.index[0], float(over.iloc[0])],
    }


def monthly_factors(factors: pd.DataFrame, dates: pd.DatetimeIndex) -> pd.DataFrame:
    """Factor returns compounded from each decision date's close to the next one's."""
    f = factors.copy()
    rows = {}
    for a, b in itertools.pairwise(dates):
        w = f[(f.index > a) & (f.index <= b)]
        if len(w):
            rows[a] = (1 + w).prod() - 1
    return pd.DataFrame(rows).T


def economics(df: pd.DataFrame, col: str, half_spread: float, fac: pd.DataFrame | None) -> dict:
    g = df.dropna(subset=["fwd"])
    spread_ew = ev.decile_table(g[col], g["fwd"], DECILES)
    vw = []
    for d, x in g.dropna(subset=[col, "mcap"]).groupby(level=0):
        if len(x) < DECILES * 2:
            continue
        b = pd.qcut(x[col].rank(method="first"), DECILES, labels=False)
        hi, lo = x[b == DECILES - 1], x[b == 0]
        vw.append((d, np.average(hi["fwd"], weights=hi["mcap"]) - np.average(lo["fwd"], weights=lo["mcap"])))
    vw = pd.Series(dict(vw), dtype=float)
    ew_spread = pd.Series(dtype=float)
    rows = []
    for d, x in g.dropna(subset=[col]).groupby(level=0):
        if len(x) < DECILES * 2:
            continue
        b = pd.qcut(x[col].rank(method="first"), DECILES, labels=False)
        rows.append((d, x.loc[b == DECILES - 1, "fwd"].mean() - x.loc[b == 0, "fwd"].mean()))
    ew_spread = pd.Series(dict(rows), dtype=float)
    alpha = {}
    if fac is not None:
        for name, s in (("ew", ew_spread), ("vw", vw)):
            try:
                alpha[name] = ev.factor_alpha(s, fac.drop(columns="rf"), periods_per_year=12)
            except (ValueError, np.linalg.LinAlgError):
                alpha[name] = None
    # top fifth at equal weight, net of costs, against all eligible non-financial members
    w_prev, act, net, turn = pd.Series(dtype=float), {}, {}, {}
    for d, x in g.groupby(level=0):
        x = x.droplevel(0)
        have = x.dropna(subset=[col])
        if len(have) < 20:
            continue
        top = have[have[col] >= have[col].quantile(1 - TOP)]
        w = pd.Series(1.0 / len(top), index=top.index)
        t = 0.5 * w.sub(w_prev, fill_value=0.0).abs().sum() if len(w_prev) else 1.0
        cost = 2 * t * half_spread / 1e4
        net[d] = float((w * top["fwd"]).sum() - cost)
        act[d] = net[d] - float(x["fwd"].mean())
        turn[d] = t
        w_prev = w
    act, net = pd.Series(act), pd.Series(net)
    return {
        "decile_spread_ew": spread_ew["spread"],
        "decile_monotonicity": spread_ew["monotonicity"],
        "decile_spread_vw": ev.nw_mean(vw),
        "factor_alpha": {
            k: (None if v is None else {"alpha_monthly": v["alpha"], "alpha_t": v["alpha_t"], "r2": v["r2"]})
            for k, v in alpha.items()
        },
        "top_fifth_net": {
            "monthly_mean": float(net.mean()) if len(net) else None,
            "sharpe_ann": float(net.mean() / net.std(ddof=1) * np.sqrt(12)) if len(net) > 2 else None,
            "turnover_one_way_ann": float(pd.Series(turn).iloc[1:].mean() * 12) if len(turn) > 1 else None,
            "cost_drag_ann": float(pd.Series(turn).iloc[1:].mean() * 12 * 2 * half_spread / 1e4)
            if len(turn) > 1
            else None,
        },
        "active_vs_members": ev.nw_mean(act),
        "_active_series": act,
    }


# ----------------------------------------------------------------------------- panels


def universe_rows(name, spec, cmap, aux, prepared, known_cache, log, end: str = DISCOVERY_END, ds=None):
    """``end`` defaults to the end of discovery (A-2); A-3's locked run passes a later end.
    ``ds`` reuses an already loaded (manifest, datasets) pair."""
    manifest, ds = ds if ds is not None else load_snapshot(resolve_snapshot(spec["snapshot"]))
    end = pd.Timestamp(end)
    panel = rule_panel(ds, spec["rule"], pd.Timestamp(spec["start"]), end)
    data_end = panel.close_raw.index.max()
    dates = _decision_dates(panel.eligible, "ME")
    dates = dates[(dates >= pd.Timestamp(spec["first_decision"])) & (dates <= end)]
    log(f"{name}: {manifest['snapshot_id']}, {len(dates)} month ends {dates[0].date()} to {dates[-1].date()}")
    data = build_dataset(
        panel.close,
        close_raw=panel.close_raw,
        eligible=panel.eligible,
        member=panel.member,
        dates=dates,
        volume=panel.volume,
        features=PRICE_FEATURES,
        include_endings=True,
    )
    hist, cur, first = aux["sic_history"], aux["current_sic"], aux["first_revenue"]
    cur = cur.dropna().set_index("cik")["sic"]
    first = first.set_index("cik")
    rows = []
    for d in dates[:-1]:  # the last date only ends the previous label
        g = data.loc[d]
        syms = list(g.index)
        ciks = cik_lookup(cmap, spec["cik_universe"], syms, d)
        g = g.assign(cik=pd.Series(ciks).reindex(syms).to_numpy())
        g = g.dropna(subset=["cik"]).astype({"cik": int})
        pairs = pd.DataFrame({"cik": g["cik"].to_numpy(), "date": d})
        pit = sic.pit_sic(hist, pairs).to_numpy()
        g["sic_pit_known"] = pd.notna(pit)
        g["sic"] = np.where(pd.notna(pit), pit, g["cik"].map(cur).to_numpy())
        g["financial"] = g["sic"].map(sic.is_financial)
        g["division"] = g["sic"].map(sic.division)
        fr = first.reindex(g["cik"])
        has_x = (fr["first_xbrl_filed"] < d).to_numpy()
        rev = (fr["first_revenue_filed"] < d).to_numpy()
        g["pre_revenue"] = has_x & ~rev
        if d not in known_cache:
            known_cache[d] = fu.annual_values(xbrl.as_known(prepared, d), d)
        vals = known_cache[d]
        nf = g[g["financial"] == False]  # noqa: E712
        mcap = market_value(panel, list(nf.index), nf["cik"], vals, d)
        pre = pd.Series(nf["pre_revenue"].to_numpy(), index=nf["cik"].to_numpy())
        pre = pre[~pre.index.duplicated()]
        mc_by_cik = pd.Series(mcap.reindex(nf.index).to_numpy(), index=nf["cik"].to_numpy())
        mc_by_cik = mc_by_cik[~mc_by_cik.index.duplicated()]
        sig = fu.signals(vals.reindex(vals.index.intersection(nf["cik"].unique())), mc_by_cik, pre)
        raw = sig.reindex(nf["cik"].to_numpy())
        raw.index = nf.index
        nf = pd.concat([nf, raw.add_prefix("raw_")], axis=1)
        nf["mcap"] = mcap.reindex(nf.index)
        nf["date"] = d
        rows.append(nf)
        g_fin = g[g["financial"] != False]  # noqa: E712
        rows.append(g_fin.assign(date=d, excluded="financial_or_unknown_sic"))
    out = pd.concat(rows).reset_index(names="symbol").set_index(["date", "symbol"])
    return manifest, panel, data_end, out


def rank_signals(df: pd.DataFrame) -> pd.DataFrame:
    """Each signal ranked among the date's eligible non-financial members with a value, scaled
    to [-0.5, 0.5] and oriented so that the pre-registered direction is high."""
    nf = df[df.get("excluded").isna()] if "excluded" in df else df
    for s, sign in fu.SIGNALS.items():
        wide = nf[f"raw_{s}"].unstack("symbol")
        r = rank_normalize(sign * wide, wide.notna())
        nf[s] = r.stack().reindex(nf.index)
    return nf


def evaluate_signal(df, s, half_spread, fac) -> dict:
    cov = df.groupby(level=0)[s].apply(lambda x: x.notna().mean())
    ic = ev.ic_summary(df[s], df["label"])
    pic, slope = partial_and_fm(df, s)
    eco = economics(df, s, half_spread, fac)
    return {
        "coverage_mean": float(cov.mean()),
        "coverage_min": float(cov.min()),
        "coverage_by_year": {str(y): round(float(v.mean()), 3) for y, v in cov.groupby(cov.index.year)},
        "rank_ic": {k: v for k, v in ic.items()},
        "sector_neutral_ic": ev.nw_mean(sector_neutral_ic(df, s)),
        "partial_ic": ev.nw_mean(pic),
        "fama_macbeth_slope": ev.nw_mean(slope),
        "sector_exposure": sector_exposure(df, s),
        **eco,
    }


# ----------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facts-snapshot", default="latest:xbrl_fundamentals_v1")
    ap.add_argument("--aux-snapshot", default="latest:xbrl_pit_aux_v1")
    ap.add_argument("--universes", nargs="*", default=list(UNIVERSES))
    ap.add_argument("--ledger", default=str(ROOT / ledger.DEFAULT_LEDGER))
    ap.add_argument("--report-dir", default=str(OUT))
    ap.add_argument("--skip-git-check", action="store_true", help="tests only")
    a = ap.parse_args(argv)
    if not a.skip_git_check and not prereg_committed():
        print(f"{PREREG} must be committed and unchanged before A-2 runs.")
        return 2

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
    log(f"facts {fman['snapshot_id']}: {len(prepared):,} rows used; aux {aman['snapshot_id']}")

    ledger_paths = [Path(a.ledger), Path(a.ledger).parent / "shards"]
    git = ledger.git_info(ROOT)
    known_cache: dict = {}
    locked_blocks: dict = {}
    results, series, sharpes = {}, {}, {}
    fac_snap = None
    for name in a.universes:
        spec = UNIVERSES[name]
        cfg = universe_config(name, spec, fman["snapshot_id"], aman["snapshot_id"])
        manifest, _panel, data_end, df = universe_rows(name, spec, cmap, aux, prepared, known_cache, log)
        locked_blocks[name] = locked_period.check(cfg, data_end, ledger_paths, ROOT)
        if fac_snap is None:
            fds_small = load_snapshot(resolve_snapshot(SMALLCAP))[1]
            f = fds_small["factors"].set_index("session")[["mkt_rf", "smb", "hml", "rf"]]
            f = f.join(fds_small["momentum_factor"].set_index("session")[["mom"]], how="inner")
            f.index = pd.to_datetime(f.index)
            fac_snap = f[f.index <= pd.Timestamp(DISCOVERY_END)]
        nf = rank_signals(df[df["excluded"].isna()].copy() if "excluded" in df else df.copy())
        dates = pd.DatetimeIndex([*sorted(set(nf.index.get_level_values(0))), data_end])
        fac = monthly_factors(fac_snap, dates)
        sample = {
            "decision_months": int(nf.index.get_level_values(0).nunique()),
            "first": str(nf.index.get_level_values(0).min().date()),
            "last": str(nf.index.get_level_values(0).max().date()),
            "non_financial_member_months": len(nf),
            "financial_or_unknown_excluded": int(df["excluded"].notna().sum()) if "excluded" in df else 0,
            "sic_from_today_fallback_share": float((~nf["sic_pit_known"].astype(bool)).mean()),
            "pre_revenue_share": float(nf["pre_revenue"].mean()),
            "mcap_coverage": float(nf["mcap"].notna().mean()),
        }
        log(f"  {sample['non_financial_member_months']:,} non-financial member-months; evaluating ...")
        results[name] = {"snapshot": manifest["snapshot_id"], "sample": sample, "signals": {}}
        for s in fu.SIGNALS:
            r = evaluate_signal(nf, s, spec["half_spread_bps"], fac)
            act = r.pop("_active_series")
            series[(name, s)] = act
            sharpes[(name, s)] = (
                float(act.mean() / act.std(ddof=1)) if len(act) > 2 and act.std(ddof=1) > 0 else None
            )
            results[name]["signals"][s] = r

    # multiple testing over every signal x universe test
    p = {f"{u}:{s}": ev.one_sided_p(results[u]["signals"][s]["partial_ic"]["t"]) for (u, s) in series}
    holm, bh = ev.holm(p), ev.benjamini_hochberg(p)
    trial_srs = [v for v in sharpes.values() if v is not None]
    for (u, s), act in series.items():
        k = f"{u}:{s}"
        r = results[u]["signals"][s]
        r["primary"] = {
            "statistic": "partial rank IC given the eight price features, NW t",
            "t": r["partial_ic"]["t"],
            "p_one_sided": p[k],
            "holm": holm[k],
            "bh_q": bh[k],
            "passes_screen": bool(
                bh[k] is not None and bh[k] <= SCREEN_Q and (r["partial_ic"]["mean"] or 0) > 0
            ),
        }
        r["deflated_sharpe_top_fifth_active"] = ev.deflated_sharpe(act, trial_srs)

    # one ledger trial per signal x universe
    trials = {}
    for u in results:
        cfg_u = universe_config(u, UNIVERSES[u], fman["snapshot_id"], aman["snapshot_id"])
        for s, r in results[u]["signals"].items():
            cfg = {**cfg_u, "name": f"a2_screen__{u}__{s}", "signal": s, "sign": fu.SIGNALS[s]}
            rec = {
                "hypothesis": "A-2",
                "experiment": cfg["name"],
                "purpose": "research",
                "role": "screen",
                "config": cfg,
                "config_hash": ledger.config_hash(cfg),
                "experiment_hash": ledger.experiment_hash(cfg),
                "data_snapshot": results[u]["snapshot"],
                "window": {"first_decision": results[u]["sample"]["first"], "end": DISCOVERY_END},
                "git": git,
                "locked": locked_blocks.get(u),
                "results": {
                    "partial_ic": r["partial_ic"]["mean"],
                    "partial_ic_t": r["partial_ic"]["t"],
                    "rank_ic": r["rank_ic"]["mean"],
                    "bh_q": r["primary"]["bh_q"],
                    "passes_screen": r["primary"]["passes_screen"],
                    "top_fifth_net_sharpe": r["top_fifth_net"]["sharpe_ann"],
                    "active_monthly": r["active_vs_members"]["mean"],
                },
            }
            trials[f"{u}:{s}"] = ledger.append_trial(rec, Path(a.ledger))["trial_id"]

    report = {
        "facts_snapshot": fman["snapshot_id"],
        "aux_snapshot": aman["snapshot_id"],
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "prereg": PREREG,
        "screen_rule": f"BH q <= {SCREEN_Q} on the one-sided partial-IC p, with positive partial IC",
        "trials": trials,
        "universes": results,
    }
    rep = Path(a.report_dir)
    rep.mkdir(parents=True, exist_ok=True)
    out = rep / f"a2_screen__{fman['snapshot_id']}.json"
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")

    log(
        "\nuniverse  signal                  cover | IC (t)        | partial IC (t) | BH q  "
        "| top fifth net Sharpe | active/mo (t)"
    )
    for u in results:
        for s, r in results[u]["signals"].items():
            ic, pic, act = r["rank_ic"], r["partial_ic"], r["active_vs_members"]
            fmt = lambda v, f="+.3f": "  -  " if v is None else format(v, f)  # noqa: E731
            log(
                f"{u:8s}  {s:23s} {r['coverage_mean']:.2f} | {fmt(ic['mean'])} ({fmt(ic['t'], '+.2f')}) | "
                f"{fmt(pic['mean'])} ({fmt(pic['t'], '+.2f')}) | {fmt(r['primary']['bh_q'], '.2f')} | "
                f"{fmt(r['top_fifth_net']['sharpe_ann'], '+.2f')} | "
                f"{fmt(act['mean'], '+.4f')} ({fmt(act['t'], '+.2f')})"
            )
    passed = [
        k for k in p if results[k.split(":")[0]]["signals"][k.split(":")[1]]["primary"]["passes_screen"]
    ]
    log(f"passes the screen (BH q <= {SCREEN_Q}): {passed or 'none'}")
    log(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
