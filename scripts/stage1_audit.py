"""Stage 1 audit on the H-7/H-8 small-cap snapshot (issues P0-1..P0-3, P1-4, P1-5, P1-7, P1-8
of the independent review). Diagnostics only: nothing here is a trial and nothing goes in the
ledger. The corrected runs that are trials live in configs/experiments/audit/ and run through
scripts/run_experiment.py as usual.

Sections (all by default; pick with --sections):

  timing       P0-1  report date vs filing date for every IWM, IJH and IJR report; how many
                     additions and deletions the period-end rule used before they were public
  endings      P0-2  every member stock whose price series ends: likely cause, and where it
                     sat in the volatility / gbm / liquidity ranking the month before
  extremes     P0-3  every one-day move over 50%: identity status, likely cause of the
                     unverified ones, and their share of the H-8 excluded fifth's return
  predictors   P1-4  gbm against single factors, composites, ridge and feature-group
                     ablations on the same out-of-sample months; partial ICs; turnover
  deciles      P1-5  return distribution by prediction decile (mean, median, skew, tails,
                     contribution of the largest returns), by year, liquidity, volatility regime
  scenarios    P0-1..P0-3  the same five Stage 1 primaries and their checks rerun under:
                     filing-date membership, a 60-day lag, three delisting-return
                     assumptions, without unresolved extreme moves, and all fixes together
  permutation  P1-7  empirical null distributions for the gbm IC t-statistic
  overlap      P1-8  Russell 2000 (IWM) vs S&P 600 (IJR) member overlap by month

Usage (on the machine that holds the snapshot and the cached SEC files):
  uv run python scripts/fetch_nport_filing_dates.py   # once: public filing dates
  uv run python scripts/stage1_audit.py [--snapshot ID] [--permutations 30] [--sections ...]
Writes reports/audit/stage1_audit__<snapshot>.json and
reports/audit/unresolved_keys__<snapshot>.json (tickers and statistics only, no prices).
"""

from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
from _env import deep_merge, read_yaml
from h6_checks import _round, shuffled
from h7_checks import FTD_DIR, classify_universe_jumps
from h8_diagnostics import group_excess

from pts.analysis import sharpe_difference
from pts.data.availability import load_filing_dates, shift_spells
from pts.data.delisting import classify_endings
from pts.data.panel import member_mask
from pts.data.splice_audit import split_like
from pts.data.store import load_snapshot, resolve_snapshot
from pts.experiment import rule_panel, run
from pts.ml.features import build_dataset
from pts.ml.walkforward import information_coefficients, mean_t, walk_forward_predict
from pts.strategies.cross_section import _decision_dates, low_vol_scores

ROOT = Path(__file__).resolve().parents[1]
EXP = ROOT / "configs" / "experiments"
OUT = ROOT / "reports" / "audit"
FILING_FILE = "reports/audit/nport_filing_dates.json"
SECTIONS = ("timing", "endings", "extremes", "predictors", "deciles", "scenarios", "permutation", "overlap")
COMMON_FIRST = "2019-11-29"  # first month-end on which every availability rule has members
VOL_FEATS = ["vol_252", "vol_63", "max_ret_21"]
# literature signs for the eight H-7 price features (+1: higher value expected to earn more)
SIGNS = {
    "mom_12_1": 1.0,
    "mom_6_1": 1.0,
    "rev_1m": -1.0,
    "vol_252": -1.0,
    "vol_63": -1.0,
    "max_ret_21": -1.0,
    "high_52w": 1.0,
    "dollar_vol_63": -1.0,
}


# ----------------------------------------------------------------------------- helpers
def nw_t(x: pd.Series, lags: int = 3) -> float | None:
    """Mean / Newey-West standard error (Bartlett weights)."""
    x = x.dropna().to_numpy(dtype=float)
    n = len(x)
    if n < lags + 3:
        return None
    e = x - x.mean()
    s = e @ e / n
    for k in range(1, lags + 1):
        s += 2 * (1 - k / (lags + 1)) * (e[k:] @ e[:-k]) / n
    return float(x.mean() / np.sqrt(s / n)) if s > 0 else None


def ic_stats(data: pd.DataFrame, score: pd.Series) -> dict:
    ic = information_coefficients(data, score)
    out = mean_t(ic)
    out["t_nw3"] = nw_t(ic)
    out["ac1"] = float(ic.autocorr(1)) if len(ic) > 3 else None
    out["by_year"] = {str(y): round(float(v.mean()), 4) for y, v in ic.groupby(ic.index.year)}
    return out


def quintile_econ(data: pd.DataFrame, score: pd.Series, q: float = 0.2) -> dict:
    """Gross mean monthly excess of the top and bottom fifth; top-fifth monthly turnover."""
    df = pd.DataFrame({"s": score, "y": data["fwd_excess"]}).dropna()
    top, bot, sets = {}, {}, {}
    for d, g in df.groupby(level="date"):
        k = max(1, round(q * len(g)))
        t = g.nlargest(k, "s")
        top[d], bot[d] = t["y"].mean(), g.nsmallest(k, "s")["y"].mean()
        sets[d] = set(t.index.get_level_values("symbol"))
    keys = sorted(sets)
    turn = [1 - len(sets[a] & sets[b]) / max(1, len(sets[b])) for a, b in itertools.pairwise(keys)]
    return {
        "top": mean_t(pd.Series(top, dtype=float)),
        "bottom": mean_t(pd.Series(bot, dtype=float)),
        "top_turnover_monthly": float(np.mean(turn)) if turn else None,
    }


def _resid(y: np.ndarray, x: np.ndarray) -> np.ndarray:
    x1 = np.column_stack([np.ones(len(x)), x])
    beta, *_ = np.linalg.lstsq(x1, y, rcond=None)
    return y - x1 @ beta


def partial_ic(data: pd.DataFrame, score: pd.Series, controls: pd.DataFrame) -> dict:
    """Per date: Spearman correlation of score and label after both are residualised on the
    controls' ranks."""
    df = pd.concat([score.rename("s"), data["fwd_excess"].rename("y"), controls], axis=1).dropna()
    out = {}
    for d, g in df.groupby(level="date"):
        if len(g) < 30:
            continue
        r = g.rank()
        c = r[list(controls.columns)].to_numpy()
        a, b = _resid(r["s"].to_numpy(), c), _resid(r["y"].to_numpy(), c)
        if a.std() > 0 and b.std() > 0:
            out[d] = float(np.corrcoef(a, b)[0, 1])
    s = pd.Series(out, dtype=float)
    return {**mean_t(s), "t_nw3": nw_t(s)}


def fama_macbeth(data: pd.DataFrame, cols: dict[str, pd.Series]) -> dict:
    """Monthly cross-sectional OLS of raw excess return on the regressors' ranks (scaled to
    [-0.5, 0.5]); mean slope = the top-minus-bottom return the regressor earns holding the
    others fixed."""
    df = pd.concat([data["fwd_excess"].rename("y"), *[v.rename(k) for k, v in cols.items()]], axis=1).dropna()
    slopes = []
    for d, g in df.groupby(level="date"):
        if len(g) < 30:
            continue
        x = g[list(cols)].rank(pct=True).to_numpy() - 0.5
        x1 = np.column_stack([np.ones(len(g)), x])
        beta, *_ = np.linalg.lstsq(x1, g["y"].to_numpy(), rcond=None)
        slopes.append(pd.Series(beta[1:], index=list(cols), name=d))
    sl = pd.DataFrame(slopes)
    return {k: {**mean_t(sl[k]), "t_nw3": nw_t(sl[k])} for k in cols}


def assign_bins(score: pd.Series, n: int) -> pd.Series:
    """1..n within each date (1 = lowest score)."""
    s = score.dropna()
    return (
        s.groupby(level="date")
        .transform(lambda v: np.ceil(v.rank(method="first") / len(v) * n).clip(1, n))
        .astype(int)
    )


def dist_stats(y: pd.Series) -> dict:
    y = y.dropna().sort_values()
    n = len(y)
    if n < 20:
        return {"n": n}
    q = y.quantile([0.01, 0.05, 0.25, 0.5, 0.75, 0.95, 0.99])
    k1, k5 = max(1, int(0.01 * n)), max(1, int(0.05 * n))
    return {
        "n": n,
        "mean": float(y.mean()),
        "median": float(q[0.5]),
        "skew": float(y.skew()),
        "q": {str(k): float(v) for k, v in q.items()},
        "p_positive": float((y > 0).mean()),
        "p_loss_50": float((y <= -0.5).mean()),
        "p_gain_100": float((y >= 1.0).mean()),
        "mean_without_top_1pct": float(y.iloc[:-k1].mean()),
        "mean_without_top_5pct": float(y.iloc[:-k5].mean()),
    }


def decile_table(data: pd.DataFrame, score: pd.Series, regime: pd.Series | None = None, n: int = 10) -> dict:
    """Pooled stock-month distribution of the raw next-month return per score decile, plus
    the monthly equal-weight decile excess return (what a portfolio earns)."""
    dec = assign_bins(score, n).rename("dec")
    df = pd.concat([dec, data["fwd"], data["fwd_excess"], data["dollar_vol_63"]], axis=1).dropna(
        subset=["dec", "fwd"]
    )
    df["liq"] = pd.cut(df["dollar_vol_63"], [-1, -1 / 6, 1 / 6, 1], labels=["low", "mid", "high"])
    dates = df.index.get_level_values("date")
    out: dict = {}
    for k, g in df.groupby("dec"):
        gd = g.index.get_level_values("date")
        monthly = g["fwd_excess"].groupby(gd).mean()
        rec = {
            "raw": dist_stats(g["fwd"]),
            "excess_monthly_ew": {**mean_t(monthly), "t_nw3": nw_t(monthly)},
            "excess_by_year": {
                str(y): round(float(v.mean()), 4) for y, v in monthly.groupby(monthly.index.year)
            },
            "median_excess_by_year": {
                str(y): round(float(v.median()), 4)
                for y, v in g["fwd_excess"].groupby(pd.DatetimeIndex(gd).year)
            },
            "by_liquidity": {
                str(liq): {"mean": float(v["fwd"].mean()), "median": float(v["fwd"].median()), "n": len(v)}
                for liq, v in g.groupby("liq", observed=True)
            },
        }
        if regime is not None:
            hi = regime.reindex(gd).to_numpy()
            rec["by_vol_regime"] = {
                "high": float(g.loc[hi == 1, "fwd_excess"].mean()) if (hi == 1).any() else None,
                "low": float(g.loc[hi == 0, "fwd_excess"].mean()) if (hi == 0).any() else None,
            }
        out[str(int(k))] = rec
    top, bot = df[df["dec"] == n], df[df["dec"] == 1]
    spread_mean = (
        top["fwd_excess"].groupby(top.index.get_level_values("date")).mean()
        - bot["fwd_excess"].groupby(bot.index.get_level_values("date")).mean()
    )
    value_ic = {}
    for d, g in df.groupby(dates):
        if len(g) >= 30:
            value_ic[d] = float(np.corrcoef(g["dec"], g["fwd_excess"])[0, 1])
    summary = {
        "top_minus_bottom_mean_excess": mean_t(spread_mean),
        "top_minus_bottom_median_raw": float(top["fwd"].median() - bot["fwd"].median()),
        "bottom_mean_minus_median_raw": float(bot["fwd"].mean() - bot["fwd"].median()),
        "value_ic_decile_vs_excess": mean_t(pd.Series(value_ic, dtype=float)),
    }
    return {"deciles": out, "summary": summary}


def month_of(sessions: pd.Series, dates: pd.DatetimeIndex) -> pd.Series:
    """The decision date whose holding month contains each session (d_i < s <= d_i+1)."""
    pos = dates.searchsorted(pd.DatetimeIndex(sessions), side="left") - 1
    vals = np.where((pos >= 0) & (pos < len(dates) - 1), dates[np.clip(pos, 0, len(dates) - 1)], pd.NaT)
    return pd.Series(pd.DatetimeIndex(vals), index=sessions.index)


# ----------------------------------------------------------------------------- setup
class Ctx:
    def __init__(self, snapshot: str | None):
        self.base = read_yaml(EXP / "h7_base.yaml")
        self.h7 = read_yaml(EXP / "h7_small_cap.yaml")["variants"]
        self.h8 = read_yaml(EXP / "h8_loser_filter.yaml")["variants"]
        path = resolve_snapshot(snapshot or self.base["data"]["snapshot"])
        self.manifest, self.ds = load_snapshot(path)
        self.ds["_manifest"] = self.manifest
        self.snap = self.manifest["snapshot_id"]
        self.start = pd.Timestamp(self.base["data"]["start"])
        self.end = self.ds["bars"]["session"].max()
        self.first = pd.Timestamp(self.base["data"]["first_decision"])
        self.gbm = self.h7["ml_gbm"]["strategy"]["params"]
        self.feats = list(self.gbm["features"])
        self.first_oos = pd.Timestamp(self.gbm["first_oos"])
        self.wf = dict(
            first_oos=self.first_oos,
            min_train_periods=int(self.gbm["min_train_periods"]),
            refit=self.gbm["refit"],
            model_params=self.gbm.get("model_params"),
        )
        self.filing_ok = (ROOT / FILING_FILE).exists()
        self.cache: dict = {}

    def rule(self, extra: dict | None = None) -> dict:
        return deep_merge(self.base["membership_universe"], extra or {})

    def panel(self, name: str, extra: dict):
        if name not in self.cache:
            p = rule_panel(self.ds, self.rule(extra), self.start, self.end)
            dates = _decision_dates(p.eligible, "ME")
            data = build_dataset(
                p.close,
                close_raw=p.close_raw,
                eligible=p.eligible,
                member=p.member,
                dates=dates,
                volume=p.volume,
                features=self.feats,
            )
            self.cache[name] = (p, dates, data)
        return self.cache[name]

    def gbm_pred(self, data: pd.DataFrame, feats: list[str] | None = None, model: str = "gbm") -> pd.Series:
        wf = dict(self.wf)
        mp = wf.pop("model_params")
        if model != "gbm":
            mp = None
        return walk_forward_predict(data, feats or self.feats, model=model, model_params=mp, **wf)

    def vol_score(self, panel, dates) -> pd.Series:
        v = low_vol_scores(panel.close_raw, 252, 200).loc[dates].stack()
        v.index = v.index.set_names(["date", "symbol"])
        return v


def _since(data: pd.DataFrame, d: pd.Timestamp) -> pd.DataFrame:
    return data[data.index.get_level_values("date") >= d]


# ----------------------------------------------------------------------------- sections
def sec_timing(c: Ctx) -> dict:
    if not c.filing_ok:
        return {"skipped": f"{FILING_FILE} missing: run scripts/fetch_nport_filing_dates.py"}
    h = c.ds["holdings"].dropna(subset=["key"])
    out = {}
    for fund in sorted(h["fund"].unique()):
        fd = load_filing_dates(ROOT / FILING_FILE, fund)
        q = h[h["fund"] == fund]
        dates = sorted(q["report_date"].unique())
        held = {d: set(q.loc[q["report_date"] == d, "key"]) for d in dates}
        rows = []
        for i, d in enumerate(dates):
            d = pd.Timestamp(d)
            prev = held[dates[i - 1]] if i else set()
            f = fd.get(d)
            rows.append(
                {
                    "report_date": str(d.date()),
                    "filing_date": str(f.date()) if f is not None else None,
                    "days_to_public": (f - d).days if f is not None else None,
                    "names": len(held[dates[i]]),
                    "added": len(held[dates[i]] - prev) if i else None,
                    "dropped": len(prev - held[dates[i]]) if i else None,
                }
            )
        lags = [r["days_to_public"] for r in rows if r["days_to_public"] is not None]
        spells = c.ds[f"membership_{fund.lower()}"]
        sessions = pd.DatetimeIndex(sorted(c.ds["bars"]["session"].unique()))
        sessions = sessions[sessions >= c.first]
        m0 = member_mask(spells, sessions)
        try:
            m1 = member_mask(shift_spells(spells, "filing_date", filing_dates=fd), sessions).reindex(
                columns=m0.columns, fill_value=False
            )
            early = int((m0 & ~m1).to_numpy().sum())  # member-days only under period end
            late = int((~m0 & m1).to_numpy().sum())  # member-days only under filing date
            total = int(m0.to_numpy().sum())
            diff = {"member_days_period_end": total, "only_period_end": early, "only_filing_date": late}
        except ValueError as e:
            diff = {"error": str(e)}
        out[fund] = {
            "reports": rows,
            "days_to_public": (
                {"min": min(lags), "median": float(np.median(lags)), "max": max(lags)} if lags else None
            ),
            "member_days_from": str(c.first.date()),
            **diff,
        }
    return out


def sec_endings(c: Ctx) -> dict:
    p, dates, data = c.panel("baseline", {})
    spells = c.ds[c.base["membership_universe"]["dataset"]]
    e = classify_endings(p.close_raw, spells, c.ds.get("holdings"))
    e = e[(e["last_session"] > c.first) & (e["cls"] != "still_trading")].copy()
    vol = c.vol_score(p, dates)
    gbm = c.gbm_pred(data)
    bins = pd.DataFrame(
        {
            "vol_q": assign_bins(vol.reindex(data.index), 5),  # 1 = most volatile
            "gbm_q": assign_bins(gbm, 5),  # 1 = lowest predicted
            "liq_t": assign_bins(data["dollar_vol_63"], 3),  # 1 = least liquid
        }
    )
    e["decision"] = month_of(e["last_session"], dates).to_numpy()
    e = e.dropna(subset=["decision"])
    idx = pd.MultiIndex.from_arrays([pd.DatetimeIndex(e["decision"]), e["symbol"]], names=["date", "symbol"])
    for col in bins.columns:
        e[col] = bins[col].reindex(idx).to_numpy()
    e = e.dropna(subset=["vol_q"])  # eligible at the decision before its series ended
    stock_months = bins["vol_q"].value_counts().sort_index()

    def tab(col):
        t = pd.crosstab(e["cls"], e[col]).astype(int)
        return {str(k): {str(int(j)): int(v) for j, v in row.items()} for k, row in t.iterrows()}

    bad = e[e["cls"].isin(["distress_like", "unclassified"])]
    rate = (bad["vol_q"].value_counts().sort_index() / stock_months).dropna()
    return {
        "endings_in_window": len(e),
        "by_class": {k: int(v) for k, v in e["cls"].value_counts().items()},
        "by_class_and_vol_quintile": tab("vol_q"),
        "by_class_and_gbm_quintile": tab("gbm_q"),
        "by_class_and_liquidity_tercile": tab("liq_t"),
        "distress_or_unclassified_per_1000_stock_months_by_vol_quintile": {
            str(int(k)): round(1000 * float(v), 2) for k, v in rate.items()
        },
        "examples": {
            cls: [
                {"symbol": r.symbol, "last_session": str(r.last_session.date()), "ret_21": round(r.ret_21, 3)}
                for r in g.sort_values("last_session").head(15).itertuples()
            ]
            for cls, g in e.groupby("cls")
        },
    }


def sec_extremes(c: Ctx, ftd_dir: Path) -> tuple[dict, list[str]]:
    p, dates, data = c.panel("baseline", {})
    cls, _ = classify_universe_jumps(c.ds, c.start, ftd_dir)
    cls = cls[cls["session"] > c.first].copy()
    # likely causes of the unverified moves (heuristics, for triage)
    close_raw = p.close_raw
    first_bar = close_raw.apply(lambda s: s.first_valid_index())
    last_bar = close_raw.apply(lambda s: s.last_valid_index())

    def cause(r) -> str:
        if r.status != "unverified":
            return r.status
        if split_like(float(np.exp(r.logret))):
            return "unverified_split_ratio"
        if "~" in str(r.key):
            return "unverified_reused_ticker_key"
        fb, lb = first_bar.get(r.key), last_bar.get(r.key)
        pos = close_raw.index.get_indexer([r.session])[0]
        if fb is not None and pd.notna(fb) and pos - close_raw.index.get_indexer([fb])[0] < 5:
            return "unverified_series_start"
        if lb is not None and pd.notna(lb) and close_raw.index.get_indexer([lb])[0] - pos < 5:
            return "unverified_series_end"
        return "unverified_other"

    cls["cause"] = [cause(r) for r in cls.itertuples(index=False)]
    unresolved = cls[(cls["status"] == "unverified") & (cls["logret"].abs() > 1.0)]
    keys = sorted(set(unresolved["key"]))
    cls["decision"] = month_of(cls["session"], dates).to_numpy()
    j = cls.dropna(subset=["decision"])
    idx = pd.MultiIndex.from_arrays([pd.DatetimeIndex(j["decision"]), j["key"]], names=["date", "symbol"])
    j = j.assign(in_data=idx.isin(data.index))
    j = j[j["in_data"]]
    idx = pd.MultiIndex.from_arrays([pd.DatetimeIndex(j["decision"]), j["key"]], names=["date", "symbol"])
    flag_unres = pd.Series(False, index=data.index)
    big = (j["status"] == "unverified").to_numpy() & (j["logret"].abs() > 1.0).to_numpy()
    flag_unres.loc[idx[big]] = True
    c.cache["flag_unresolved"] = flag_unres

    vol = c.vol_score(p, dates).reindex(data.index)
    gbm = c.gbm_pred(data)
    res: dict = {
        "moves_after_first_decision": len(cls),
        "by_status": {k: int(v) for k, v in cls["status"].value_counts().items()},
        "by_cause": {k: int(v) for k, v in cls["cause"].value_counts().items()},
        "unresolved_over_100pct_log": len(unresolved),
        "unresolved_keys": len(keys),
        "stock_months_in_data_with_unresolved": int(flag_unres.sum()),
        "unresolved_by_cause": {k: int(v) for k, v in unresolved["cause"].value_counts().items()},
    }
    for name, score, d0 in (("filter_vol", vol, c.first), ("filter_gbm", gbm, c.first_oos)):
        d = _since(data, d0)
        s = score.reindex(d.index)
        keep = ~flag_unres.reindex(d.index).to_numpy()
        res[f"{name}_excluded_fifth"] = {
            "all": group_excess(d, s),
            "without_unresolved_stock_months": group_excess(d[keep], s[keep]),
        }
        low = assign_bins(s, 5) == 1
        lo = d.loc[low[low].index]
        fl = flag_unres.reindex(lo.index)
        res[f"{name}_excluded_fifth"]["unresolved_share_of_excess_sum"] = (
            float(lo.loc[fl, "fwd_excess"].sum() / lo["fwd_excess"].abs().sum()) if len(lo) else None
        )
    top = j.assign(
        fwd=data["fwd"].reindex(idx).to_numpy(),
        vol_q=assign_bins(vol, 5).reindex(idx).to_numpy(),
        gbm_q=assign_bins(gbm, 5).reindex(idx).to_numpy(),
    )
    top = top[top["status"] == "unverified"].sort_values("fwd", key=lambda s: s.abs(), ascending=False)
    res["largest_unverified_stock_months"] = [
        {
            "key": r.key,
            "session": str(r.session.date()),
            "logret": round(r.logret, 3),
            "cause": r.cause,
            "month_return": round(float(r.fwd), 3),
            "vol_quintile": None if pd.isna(r.vol_q) else int(r.vol_q),
            "gbm_quintile": None if pd.isna(r.gbm_q) else int(r.gbm_q),
        }
        for r in top.head(40).itertuples()
    ]
    return res, keys


def predictor_scores(c: Ctx, data: pd.DataFrame) -> dict[str, pd.Series]:
    oos = _since(data, c.first_oos)
    s = {
        "gbm": c.gbm_pred(data),
        "ridge": c.gbm_pred(data, model="ridge"),
        "gbm_without_vol_features": c.gbm_pred(data, [f for f in c.feats if f not in VOL_FEATS]),
        "gbm_vol_features_only": c.gbm_pred(data, VOL_FEATS),
        "gbm_without_high_52w": c.gbm_pred(data, [f for f in c.feats if f != "high_52w"]),
    }
    for f, sign in SIGNS.items():
        s[f"{'+' if sign > 0 else '-'}{f}"] = sign * oos[f]
    s["composite_8"] = sum(sign * oos[f] for f, sign in SIGNS.items()) / len(SIGNS)
    s["composite_vol_high"] = (-oos["vol_252"] + oos["high_52w"]) / 2
    return {k: v.reindex(oos.index) for k, v in s.items()}


def sec_predictors(c: Ctx) -> dict:
    _, _, data = c.panel("baseline", {})
    oos = _since(data, c.first_oos)
    scores = predictor_scores(c, data)
    c.cache["scores"] = scores
    out: dict = {"window": [str(c.first_oos.date()), str(oos.index.get_level_values("date").max().date())]}
    table = {}
    for k, s in scores.items():
        table[k] = {
            "ic": ic_stats(oos, s),
            **quintile_econ(oos, s),
            "rank_corr_with_gbm": mean_t(
                information_coefficients(oos.assign(g=scores["gbm"]), s, target="g")
            )["mean"],
        }
    out["predictors"] = table
    ctrl = pd.DataFrame({"vol_252": oos["vol_252"], "high_52w": oos["high_52w"]})
    out["partial_ic"] = {
        "gbm | vol_252, high_52w": partial_ic(oos, scores["gbm"], ctrl),
        "gbm | composite_8": partial_ic(oos, scores["gbm"], scores["composite_8"].rename("c8").to_frame()),
        "-vol_252 | gbm": partial_ic(oos, scores["-vol_252"], scores["gbm"].rename("g").to_frame()),
    }
    out["fama_macbeth_excess"] = fama_macbeth(
        oos, {"gbm": scores["gbm"], "-vol_252": scores["-vol_252"], "+high_52w": scores["+high_52w"]}
    )
    return out


def sec_deciles(c: Ctx) -> dict:
    out: dict = {}
    iwm = c.ds["bars"][c.ds["bars"]["symbol"] == "IWM"].set_index("session")["close"].sort_index()
    rv = iwm.pct_change().rolling(63).std()
    for scen, extra in (("baseline", {}), ("delist_primary", {"delisting_scenario": "primary"})):
        p, dates, data = c.panel(scen, extra)
        regime = (rv.reindex(dates) > rv.reindex(dates).median()).astype(int)
        gbm = c.cache["scores"]["gbm"] if scen == "baseline" and "scores" in c.cache else c.gbm_pred(data)
        vol = c.vol_score(p, dates).reindex(data.index)
        d_all, d_oos = _since(data, c.first), _since(data, c.first_oos)
        res = {
            "gbm": decile_table(d_oos, gbm.reindex(d_oos.index), regime),
            "-vol_252": decile_table(d_all, vol.reindex(d_all.index), regime),
            "+high_52w": decile_table(d_all, d_all["high_52w"], regime),
        }
        if scen == "baseline" and "flag_unresolved" in c.cache:
            keep = ~c.cache["flag_unresolved"].reindex(d_all.index).fillna(False).to_numpy()
            keep_o = ~c.cache["flag_unresolved"].reindex(d_oos.index).fillna(False).to_numpy()
            res["gbm_without_unresolved"] = decile_table(
                d_oos[keep_o], gbm.reindex(d_oos.index)[keep_o], regime
            )
            res["-vol_252_without_unresolved"] = decile_table(
                d_all[keep], vol.reindex(d_all.index)[keep], regime
            )
        out[scen] = res
    return out


def scenario_defs(c: Ctx, unresolved_file: str | None) -> dict[str, dict]:
    filing = {"availability": "filing_date", "filing_dates_file": FILING_FILE}
    lag = {"availability": "lag_days", "availability_lag_days": 60}
    out = {
        "baseline": {},
        "lag60": lag,
        "delist_primary": {"delisting_scenario": "primary"},
        "delist_severe": {"delisting_scenario": "severe"},
        "delist_uniform30": {"delisting_scenario": "uniform_minus30"},
    }
    if c.filing_ok:
        out["filing_date"] = filing
        out["corrected"] = {**filing, "delisting_scenario": "primary"}
    else:
        out["corrected"] = {**lag, "delisting_scenario": "primary"}
    if unresolved_file:
        out["excl_unresolved"] = {"exclude_keys_file": unresolved_file}
    return out


def primaries(c: Ctx) -> dict[str, dict]:
    base7 = c.base
    base8 = read_yaml(EXP / "h8_base.yaml")
    out = {}
    for k in ("momentum", "low_vol", "ml_gbm"):
        out[f"H-7 {k}"] = deep_merge(base7, {**c.h7[k], "name": f"audit__{k}"})
    for k in ("filter_vol", "filter_gbm"):
        out[f"H-8 {k}"] = deep_merge(base8, {**c.h8[k], "name": f"audit__{k}"})
    return out


def _excess(rec: dict, rf: pd.Series) -> pd.DataFrame:
    eq = pd.DataFrame(rec["_curves"])
    return eq.pct_change().sub(rf.reindex(eq.index).fillna(0.0), axis=0).dropna()


def _held(weights: pd.DataFrame) -> dict:
    return {d: set(r[r > 0].index) for d, r in weights.iterrows()}


def sec_scenarios(c: Ctx, defs: dict[str, dict], sims: bool) -> dict:
    rf = c.ds["factors"].set_index("session")["rf"] if "factors" in c.ds else pd.Series(dtype=float)
    out: dict = {}
    base_holdings: dict = {}
    for scen, extra in defs.items():
        t0 = time.time()
        p, dates, data = c.panel(scen, extra)
        vol = c.vol_score(p, dates).reindex(data.index)
        gbm = c.gbm_pred(data)
        d_all, d_oos = _since(data, pd.Timestamp(COMMON_FIRST)), _since(data, c.first_oos)
        res: dict = {
            "rule": extra,
            "panel_info": {k: v for k, v in p.info.items() if k != "reused_segments_dropped"},
            "median_eligible": float(p.eligible.loc[dates].sum(axis=1).median()),
            "gbm_ic_oos": ic_stats(d_oos, gbm.reindex(d_oos.index)),
            "neg_vol_ic": ic_stats(d_all, vol.reindex(d_all.index)),
            "h8_filter_vol_groups": group_excess(d_all, vol.reindex(d_all.index)),
            "h8_filter_gbm_groups": group_excess(d_oos, gbm.reindex(d_oos.index)),
            "gbm_top_bottom": quintile_econ(d_oos, gbm.reindex(d_oos.index)),
        }
        if scen == "baseline":
            res["eligible_sets"] = None
            c.cache["eligible_base"] = {d: set(p.eligible.columns[p.eligible.loc[d]]) for d in dates}
        else:
            eb = c.cache.get("eligible_base", {})
            jac = [
                len(eb[d] & set(p.eligible.columns[p.eligible.loc[d]]))
                / max(1, len(eb[d] | set(p.eligible.columns[p.eligible.loc[d]])))
                for d in dates
                if d in eb and d >= c.first
            ]
            res["eligible_jaccard_vs_baseline"] = float(np.mean(jac)) if jac else None
        if sims:
            runs, runs_stage1_window = {}, {}
            for name, cfg in primaries(c).items():
                fd = cfg["data"]["first_decision"]
                cfg = deep_merge(
                    cfg,
                    {
                        "membership_universe": extra,
                        "data": {"first_decision": max(fd, COMMON_FIRST)},
                    },
                )
                rec = run(cfg, log=False, keep_curves=True, datasets=c.ds)
                ex = _excess(rec, rf)
                sd = sharpe_difference(ex["strategy"], ex["equal_weight_members"])
                held = _held(rec["_weights"])
                if scen == "baseline":
                    base_holdings[name] = held
                    # the same run on the Stage 1 window, to tie these numbers to the ledger
                    orig = run(primaries(c)[name], log=False, keep_curves=True, datasets=c.ds)
                    ex0 = _excess(orig, rf)
                    sd0 = sharpe_difference(ex0["strategy"], ex0["equal_weight_members"])
                    runs_stage1_window[name] = {
                        "window": orig["window"],
                        "sharpe_difference": sd0["difference"],
                        "ci95": sd0["bootstrap_ci95"],
                    }
                bh = base_holdings.get(name, {})
                jac = [len(held[d] & bh[d]) / max(1, len(held[d] | bh[d])) for d in held if d in bh]
                r = rec["results"]
                runs[name] = {
                    "window": rec["window"],
                    "sharpe": r["strategy"]["sharpe"],
                    "sharpe_equal_weight": r["equal_weight_members"]["sharpe"],
                    "sharpe_difference": sd["difference"],
                    "ci95": sd["bootstrap_ci95"],
                    "bootstrap_p": sd["bootstrap_p"],
                    "cagr": r["strategy"]["cagr"],
                    "turnover": r["strategy"].get("turnover_ann_one_way"),
                    "cost_drag": r["strategy"].get("cost_drag_ann"),
                    "names_held_mean": float(np.mean([len(v) for v in held.values()])) if held else None,
                    "holdings_jaccard_vs_baseline": float(np.mean(jac)) if jac else None,
                }
            res["primaries"] = runs
            if runs_stage1_window:
                res["primaries_stage1_window"] = runs_stage1_window
        out[scen] = res
        print(f"   scenario {scen}: {time.time() - t0:.0f}s")
    return out


def _permute_stocks(data: pd.DataFrame, rng) -> pd.DataFrame:
    out = data.copy()
    syms = data.index.get_level_values("symbol").unique()
    mapping = dict(zip(syms, rng.permutation(syms), strict=True))
    for col in ("label", "fwd_excess"):
        w = data[col].unstack("symbol")
        w = w.rename(columns=mapping)
        out[col] = w.stack(future_stack=True).reindex(data.index).to_numpy()
    return out


def shuffle_within_date(data: pd.DataFrame, cols: list[str], seed: int) -> pd.DataFrame:
    """The same within-date permutation applied to every column in ``cols``."""
    rng = np.random.default_rng(seed)
    out = data.copy()
    codes = data.index.get_level_values("date")
    perm = np.arange(len(data))
    for d in codes.unique():
        pos = np.flatnonzero(codes == d)
        perm[pos] = pos[rng.permutation(len(pos))]
    for c in cols:
        out[c] = data[c].to_numpy()[perm]
    return out


def sec_permutation(c: Ctx, n: int) -> dict:
    """Three nulls for the gbm out-of-sample IC t-statistic:
    train_shuffled_eval_real  the Stage 1 control repeated (fit on shuffled labels, scored
                              against real returns); not a pure null, because a model fitted
                              to noise is still a function of features that predict returns
    within_date               labels and returns shuffled together within each month: no
                              feature carries information; the pure null for the model
    stock_identity            each stock's whole label series moved to another stock: keeps
                              time-series dependence and cross-month persistence"""
    _, _, data = c.panel("baseline", {})
    oos = _since(data, c.first_oos)
    real = mean_t(information_coefficients(oos, c.gbm_pred(data)))
    real["t_nw3"] = nw_t(information_coefficients(oos, c.gbm_pred(data)))
    nulls: dict[str, list] = {"train_shuffled_eval_real": [], "within_date": [], "stock_identity": []}
    rng = np.random.default_rng(12345)
    for i in range(n):
        t0 = time.time()
        pred = c.gbm_pred(shuffled(data, seed=1000 + i))
        nulls["train_shuffled_eval_real"].append(mean_t(information_coefficients(oos, pred))["t"])
        sh = shuffle_within_date(data, ["label", "fwd_excess"], seed=2000 + i)
        pred = c.gbm_pred(sh)
        nulls["within_date"].append(mean_t(information_coefficients(_since(sh, c.first_oos), pred))["t"])
        ps = _permute_stocks(data, rng)
        pred = c.gbm_pred(ps)
        nulls["stock_identity"].append(mean_t(information_coefficients(_since(ps, c.first_oos), pred))["t"])
        print(f"   permutation {i + 1}/{n}: {time.time() - t0:.0f}s")
    out = {"real_gbm_ic": real, "n": n, "stage1_shuffled_control_t": 1.77}
    for k, v in nulls.items():
        a = np.array([x for x in v if x is not None], dtype=float)
        out[k] = {
            "t_quantiles": (
                {str(q): float(np.quantile(a, q)) for q in (0.025, 0.5, 0.975)} if len(a) else None
            ),
            "mean": float(a.mean()) if len(a) else None,
            "sd": float(a.std(ddof=1)) if len(a) > 1 else None,
            "p_abs_t_ge_real": float((np.abs(a) >= abs(real["t"])).mean()) if len(a) else None,
            "p_abs_t_ge_1_77": float((np.abs(a) >= 1.77).mean()) if len(a) else None,
        }
    return out


def sec_overlap(c: Ctx) -> dict:
    if "membership_ijr" not in c.ds or "membership_iwm" not in c.ds:
        return {"skipped": "snapshot lacks IWM or IJR membership"}
    _, dates, _ = c.panel("baseline", {})
    dates = dates[dates >= c.first]
    iwm = member_mask(c.ds["membership_iwm"], dates)
    ijr = member_mask(c.ds["membership_ijr"], dates)
    rows = []
    for d in dates:
        a, b = set(iwm.columns[iwm.loc[d]]), set(ijr.columns[ijr.loc[d]])
        rows.append({"date": d, "iwm": len(a), "ijr": len(b), "both": len(a & b)})
    df = pd.DataFrame(rows).set_index("date")
    df["share_of_ijr_in_iwm"] = df["both"] / df["ijr"]
    df["share_of_iwm_in_ijr"] = df["both"] / df["iwm"]
    by_year = df.groupby(df.index.year)[["share_of_ijr_in_iwm", "share_of_iwm_in_ijr"]].mean()
    return {
        "months": len(df),
        "median": df[["iwm", "ijr", "both", "share_of_ijr_in_iwm", "share_of_iwm_in_ijr"]].median().to_dict(),
        "by_year": {str(y): r.round(3).to_dict() for y, r in by_year.iterrows()},
        "ijr_only_median_names": float((df["ijr"] - df["both"]).median()),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=None)
    ap.add_argument("--sections", nargs="+", default=list(SECTIONS), choices=SECTIONS)
    ap.add_argument("--permutations", type=int, default=30)
    ap.add_argument("--no-sims", action="store_true", help="scenarios without strategy simulations")
    ap.add_argument("--ftd-dir", default=str(FTD_DIR))
    a = ap.parse_args()
    c = Ctx(a.snapshot)
    OUT.mkdir(parents=True, exist_ok=True)
    out_path = OUT / f"stage1_audit__{c.snap}.json"
    report: dict = json.loads(out_path.read_text()) if out_path.exists() else {}  # keep other sections
    report.update({"data_snapshot": c.snap, "filing_dates_file": FILING_FILE if c.filing_ok else None})
    keys_path = OUT / f"unresolved_keys__{c.snap}.json"
    unresolved_file = str(keys_path.relative_to(ROOT)) if keys_path.exists() else None
    t_all = time.time()
    order = [s for s in SECTIONS if s in a.sections]
    for s in order:
        print(f"{s} ...")
        t0 = time.time()
        if s == "timing":
            report["timing"] = sec_timing(c)
        elif s == "endings":
            report["endings"] = sec_endings(c)
        elif s == "extremes":
            report["extremes"], keys = sec_extremes(c, Path(a.ftd_dir))
            keys_path.write_text(
                json.dumps(
                    {
                        "snapshot": c.snap,
                        "rule": "unverified one-day move with |log return| > 1 in stage1_audit extremes",
                        "exclude": keys,
                    },
                    indent=1,
                )
            )
            unresolved_file = str(keys_path.relative_to(ROOT))
        elif s == "predictors":
            report["predictors"] = sec_predictors(c)
        elif s == "deciles":
            report["deciles"] = sec_deciles(c)
        elif s == "scenarios":
            report["scenarios"] = sec_scenarios(c, scenario_defs(c, unresolved_file), sims=not a.no_sims)
        elif s == "permutation":
            report["permutation"] = sec_permutation(c, a.permutations)
        elif s == "overlap":
            report["overlap"] = sec_overlap(c)
        print(f"   {s}: {time.time() - t0:.0f}s")
        out_path.write_text(json.dumps(_round(report), indent=1, default=str))  # saved after each section
    print(f"done in {(time.time() - t_all) / 60:.1f} min; report: reports/audit/{out_path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
