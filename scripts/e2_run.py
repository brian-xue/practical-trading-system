"""E-2, residual features as a bounded feature ablation (Stage 2, Track E).

Pre-registration: docs/prereg/E2_RESIDUAL_ABLATION.md (the runner refuses to start unless it is
committed and unchanged). Config: configs/experiments/e2_residual.yaml.

Runs six pairs of identical monthly models, without and with the four residual features, plus
the composite benchmark, on the frozen E-1 snapshot, then every variant again at 25 bps half
spread. Every run is logged as an exploratory_reuse access of the already-seen 2022-2026
small-cap window; none is a confirmation. Writes reports/e2/e2_residual__<snapshot>.json
(statistics only).

    uv run python scripts/e2_run.py
    uv run python scripts/e2_run.py --skip-done     # after an interruption
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pts import evaluate as ev
from pts.data.store import DEFAULT_ROOT, load_snapshot, resolve_snapshot
from pts.experiment import rule_panel
from pts.features import residual
from pts.strategies import ml_rank

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "experiments" / "e2_residual.yaml"
PREREG = "docs/prereg/E2_RESIDUAL_ABLATION.md"
PAIRS = ["gbm_rank_top", "gbm_rank_tilt", "gbm_raw_top", "gbm_raw_tilt", "ridge_top", "ridge_tilt"]
MODELS = {"gbm_rank": ("gbm", "rank"), "gbm_raw": ("gbm", "raw_excess"), "ridge": ("ridge", "rank")}
T_BAR = 2.0

_spec = importlib.util.spec_from_file_location("e1_run", Path(__file__).resolve().parent / "e1_run.py")
e1 = importlib.util.module_from_spec(_spec)
sys.modules["e1_run"] = e1
_spec.loader.exec_module(e1)
MARGIN = e1.MARGIN


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout


def prereg_committed(path: str = PREREG) -> bool:
    tracked = _git("ls-files", "--error-unmatch", path).strip() == path
    clean = _git("status", "--porcelain", "--", path).strip() == ""
    return tracked and clean


# ----------------------------------------------------------------------------- pairs


def pair_stats(base: dict, res: dict) -> dict:
    """Paired comparison of two runs that differ only in their feature list."""
    mb, mr = e1.monthly(base["_curves"]["strategy"]), e1.monthly(res["_curves"]["strategy"])
    diff = (mr - mb).dropna()
    hb, hr = e1.turnover_overlap(base["_weights"]), e1.turnover_overlap(res["_weights"])
    return {
        "net_sharpe": {
            "base": base["results"]["strategy"].get("sharpe"),
            "res": res["results"]["strategy"].get("sharpe"),
        },
        "net_monthly_diff_res_minus_base": ev.nw_mean(diff),
        "equivalence": ev.tost(diff, MARGIN),
        "turnover_monthly": {"base": hb["monthly_one_way_turnover"], "res": hr["monthly_one_way_turnover"]},
        "name_overlap_month_to_month": {
            "base": hb["monthly_name_overlap"],
            "res": hr["monthly_name_overlap"],
        },
        "cost_drag_ann": {
            "base": base["results"]["strategy"].get("cost_drag_ann"),
            "res": res["results"]["strategy"].get("cost_drag_ann"),
        },
        "weight_overlap_base_vs_res": e1.weight_overlap(base["_weights"], res["_weights"]),
        "_diff": diff,
    }


def pooled(pairs: dict) -> dict:
    """Primary economic statistic: the mean over the six pairs of the monthly net difference."""
    df = pd.DataFrame({k: v["_diff"] for k, v in pairs.items()}).dropna()
    m = df.mean(axis=1)
    return {**ev.nw_mean(m), "equivalence": ev.tost(m, MARGIN), "months": len(df), "pairs": list(df.columns)}


# ----------------------------------------------------------------------------- scores


def _stacked(frame: pd.DataFrame, index) -> pd.Series:
    s = frame.stack()
    s.index = s.index.set_names(["date", "symbol"])
    return s.reindex(index)


def score_diagnostics(panel, cfgs: dict) -> dict:
    """Out-of-sample rank IC of each model's score without and with the residual features, the
    paired monthly IC difference, the partial IC of the with-score given the without-score, and
    the residual features' own ICs and partial ICs given the eight price features."""
    p0 = cfgs["gbm_rank_top__base"]["strategy"]["params"]
    base_f, res_f = list(p0["features"]), list(cfgs["gbm_rank_top__res"]["strategy"]["params"]["features"])
    common = {k: p0[k] for k in ("first_oos", "min_train_periods", "refit", "rebalance")}
    kw = dict(eligible=panel.eligible, close_raw=panel.close_raw, member=panel.member, volume=panel.volume)
    data = ml_rank._dataset(
        panel.close, panel.eligible, panel.close_raw, panel.member, panel.volume, None, None,
        common["rebalance"], res_f, True,
    )  # fmt: skip
    oos = data[data.index.get_level_values("date") >= pd.Timestamp(common["first_oos"])]
    y = oos["fwd_excess"]
    out: dict = {"months": int(oos.index.get_level_values(0).nunique()), "label_rows": int(y.notna().sum())}
    gbm_params = p0["model_params"]
    ridge_params = cfgs["ridge_top__base"]["strategy"]["params"]["model_params"]
    for name, (model, target) in MODELS.items():
        mp = gbm_params if model == "gbm" else ridge_params
        s = {}
        for tag, feats in (("base", base_f), ("res", res_f)):
            s[tag] = _stacked(
                ml_rank.ml_scores(
                    panel.close, **kw, model=model, model_params=mp, target=target, features=feats,
                    include_endings=True, **common,
                ),
                oos.index,
            )  # fmt: skip
        ic_b, ic_r = ev.rank_ic(s["base"], y), ev.rank_ic(s["res"], y)
        d = (ic_r - ic_b).dropna()
        out[name] = {
            "rank_ic_base": ev.ic_summary(s["base"], y),
            "rank_ic_res": ev.ic_summary(s["res"], y),
            "ic_diff_res_minus_base": ev.nw_mean(d),
            "partial_ic_res_given_base": e1.partial_ic(s["res"], s["base"], y),
            "score_rank_corr_base_res": _mean_rank_corr(s["base"], s["res"]),
        }
    # the residual features themselves (ranked as the models see them)
    feats = {}
    for f in residual.DECISION_FEATURES:
        x = oos[f]
        feats[f] = {
            "rank_ic": ev.ic_summary(x, y),
            "partial_ic_given_price_features": _partial_given(oos, f, base_f, y),
            "coverage": float((x != 0).groupby(level=0).mean().mean()),
        }
    out["residual_features"] = feats
    return out


def _mean_rank_corr(a: pd.Series, b: pd.Series) -> float | None:
    df = pd.concat([a.rename("a"), b.rename("b")], axis=1).dropna()
    c = [g["a"].rank().corr(g["b"].rank()) for _, g in df.groupby(level=0) if len(g) > 10]
    return float(np.nanmean(c)) if c else None


def _partial_given(df: pd.DataFrame, col: str, controls: list[str], y: pd.Series) -> dict:
    pic = {}
    for d, g in df.groupby(level=0):
        g = g.join(y.rename("_y")).dropna(subset=[col, "_y", *controls])
        if len(g) < 30:
            continue
        X = np.column_stack([np.ones(len(g)), g[controls].to_numpy(float)])
        x = g[col].to_numpy(float)
        b, *_ = np.linalg.lstsq(X, x, rcond=None)
        r = x - X @ b
        pic[d] = pd.Series(r).corr(pd.Series(g["_y"].to_numpy()), method="spearman")
    return ev.nw_mean(pd.Series(pic))


# ----------------------------------------------------------------------------- reading


def reading(scores: dict, pooled_main: dict) -> dict:
    """Pre-registered reading (docs/prereg/E2_RESIDUAL_ABLATION.md, section 5)."""
    icd = scores["gbm_rank"]["ic_diff_res_minus_base"]
    adds_info = bool(icd["t"] is not None and icd["mean"] > 0 and icd["t"] >= T_BAR)
    m = pooled_main
    adds_money = bool(m["t"] is not None and m["mean"] > 0 and m["t"] >= T_BAR)
    equivalent = bool(m["equivalence"].get("equivalent"))
    if adds_money:
        money = "residual features add net return (exploratory; needs a confirmation sample)"
    elif equivalent:
        money = "no economically meaningful change in net return (within 0.25%/month)"
    elif m["t"] is not None and m["t"] <= -T_BAR:
        money = "residual features lower net return"
    else:
        money = "inconclusive: neither a gain nor equivalence shown"
    return {
        "adds_information_gbm_rank": adds_info,
        "adds_net_return_pooled": adds_money,
        "equivalent_net_return_pooled": equivalent,
        "summary": money,
        "confirmatory": False,
    }


# ----------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=str(CONFIG))
    p.add_argument("--data-root", default=str(DEFAULT_ROOT))
    p.add_argument("--skip-done", action="store_true")
    p.add_argument("--no-log", action="store_true", help="pipeline check: log nothing")
    p.add_argument("--report-dir", default=str(ROOT / "reports" / "e2"))
    p.add_argument("--skip-git-check", action="store_true", help="tests only")
    a = p.parse_args(argv)
    if not a.skip_git_check and not prereg_committed():
        print(f"{PREREG} must be committed and unchanged before E-2 runs.")
        return 2

    configs, sens = e1.expand(Path(a.config))
    manifest, datasets = load_snapshot(resolve_snapshot(configs[0]["data"]["snapshot"], Path(a.data_root)))
    datasets = {**datasets, "_manifest": manifest}
    sid = manifest["snapshot_id"]
    by_name = {c["name"].split("__", 1)[1]: c for c in configs}

    recs: dict[str, dict[str, dict]] = {}
    for scen in ["main", *sens]:
        print(f"[{scen}]")
        recs[scen] = {}
        for short, c in by_name.items():
            cfg = c if scen == "main" else e1.sensitivity_config(c, scen, sens[scen])
            recs[scen][short] = e1.run_or_load(cfg, datasets, a.skip_done, not a.no_log)

    factors = e1.factor_frame(datasets)
    report: dict = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "snapshot": sid,
        "prereg": PREREG,
        "exploratory": True,
        "equivalence_margin_monthly": MARGIN,
        "trial_ids": {s: {k: r.get("trial_id") for k, r in v.items()} for s, v in recs.items()},
        "economics": {s: {k: e1.economics(r, factors) for k, r in v.items()} for s, v in recs.items()},
        "pairs": {},
        "pooled": {},
    }
    for scen, rs in recs.items():
        pairs = {k: pair_stats(rs[f"{k}__base"], rs[f"{k}__res"]) for k in PAIRS}
        report["pooled"][scen] = pooled(pairs)
        for v in pairs.values():
            v.pop("_diff")
        report["pairs"][scen] = pairs

    g = by_name["gbm_rank_top__base"]
    panel = rule_panel(
        datasets,
        g["membership_universe"],
        pd.Timestamp(g["data"]["start"]),
        pd.Timestamp(datasets["bars"]["session"].max()),
    )
    print("diagnostics: out-of-sample ICs with and without residual features")
    report["scores"] = score_diagnostics(panel, by_name)
    report["reading"] = reading(report["scores"], report["pooled"]["main"])

    out = Path(a.report_dir) / f"e2_residual__{sid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print_summary(report)
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out.name}")
    return 0


def _f(x, pct=True):
    if x is None:
        return "-"
    return f"{x:+.2%}" if pct else f"{x:+.2f}"


def print_summary(rep: dict) -> None:
    for scen, pairs in rep["pairs"].items():
        print(
            f"\n{scen}: pair | net Sharpe base -> res | diff/month (t) | turnover/month base -> res | overlap"
        )
        for k, v in pairs.items():
            d = v["net_monthly_diff_res_minus_base"]
            print(
                f"  {k:14s} {_f(v['net_sharpe']['base'], False)} -> {_f(v['net_sharpe']['res'], False)} | "
                f"{_f(d['mean'])} ({_f(d['t'], False)}) | {_f(v['turnover_monthly']['base'])} -> "
                f"{_f(v['turnover_monthly']['res'])} | {_f(v['weight_overlap_base_vs_res'], False)}"
            )
        pl = rep["pooled"][scen]
        print(
            f"  pooled diff/month {_f(pl['mean'])} (t {_f(pl['t'], False)}), "
            f"equivalent within 0.25%: {pl['equivalence'].get('equivalent')}"
        )
    print("\nscores: IC base -> res | IC diff (t) | partial IC of res given base (t)")
    for k in MODELS:
        s = rep["scores"][k]
        d, pi = s["ic_diff_res_minus_base"], s["partial_ic_res_given_base"]
        print(
            f"  {k:9s} {_f(s['rank_ic_base']['mean'], False)} -> {_f(s['rank_ic_res']['mean'], False)} | "
            f"{_f(d['mean'], False)} ({_f(d['t'], False)}) | "
            f"{_f(pi.get('mean'), False)} ({_f(pi.get('t'), False)})"
        )
    print("\nresidual features: IC (t) | partial IC given the eight price features (t)")
    for f, s in rep["scores"]["residual_features"].items():
        ic, pi = s["rank_ic"], s["partial_ic_given_price_features"]
        print(
            f"  {f:8s} {_f(ic['mean'], False)} ({_f(ic['t'], False)}) | "
            f"{_f(pi['mean'], False)} ({_f(pi['t'], False)})"
        )
    print(f"\nreading (pre-registered): {rep['reading']}")


if __name__ == "__main__":
    raise SystemExit(main())
