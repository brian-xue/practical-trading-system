"""H-6 validity checks and prediction diagnostics (not trials; nothing goes in the ledger):

1. Coverage: eligible names with a label on each out-of-sample month (median >= 400).
2. Shuffled-label control: the gradient boosting model refitted walk-forward on labels
   shuffled across names within each month must show no skill (|t| of mean monthly rank IC
   < 2). Skill here would mean leakage in the pipeline, which stops H-6 until fixed.
3. Diagnostics (secondary outcomes): out-of-sample monthly rank IC of each model and of the
   no-learning composite (mean, t, by year), gross top-quintile excess return (no costs),
   single-feature ICs, and the paired monthly IC difference ML minus composite.

Usage:  python scripts/h6_checks.py [--snapshot latest:sp500_edgar_v1]
Writes reports/h6/checks__<snapshot>.json (statistics only; no prices).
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
from _env import read_yaml

from pts.data.panel import build_member_panel
from pts.data.store import load_snapshot, resolve_snapshot
from pts.ml.features import FEATURES, build_dataset
from pts.ml.walkforward import information_coefficients, mean_t, walk_forward_predict
from pts.strategies.cross_section import _decision_dates
from pts.strategies.ml_rank import composite_scores

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "experiments" / "h6_base.yaml"
VARIANTS = ROOT / "configs" / "experiments" / "h6_ml_ranking.yaml"
MIN_MEDIAN_NAMES = 400
SHUFFLE_MAX_ABS_T = 2.0


def _round(d):
    if isinstance(d, dict):
        return {k: _round(v) for k, v in d.items()}
    if isinstance(d, list):
        return [_round(v) for v in d]
    if isinstance(d, float):
        return round(d, 5)
    return d


def ic_summary(data: pd.DataFrame, score: pd.Series) -> dict:
    ic = information_coefficients(data, score)
    by_year = {str(y): mean_t(g) for y, g in ic.groupby(ic.index.year)}
    return {**mean_t(ic), "hit_rate": float((ic > 0).mean()) if len(ic) else None, "by_year": by_year}


def top_quintile_excess(data: pd.DataFrame, score: pd.Series, q: float = 0.2) -> dict:
    """Mean next-month excess return (vs eligible equal weight) of the top-q names; gross."""
    df = pd.DataFrame({"s": score, "y": data["fwd_excess"]}).dropna()
    out = {}
    for d, g in df.groupby(level="date"):
        k = max(1, round(q * len(g)))
        out[d] = g.nlargest(k, "s")["y"].mean()
    return mean_t(pd.Series(out, dtype=float))


def shuffled(data: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    out = data.copy()
    lab = out["label"].to_numpy().copy()
    codes = out.index.get_level_values("date")
    for d in codes.unique():
        pos = np.flatnonzero(codes == d)
        lab[pos] = lab[rng.permutation(pos)]
    out["label"] = lab
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=None)
    args = ap.parse_args()
    base = read_yaml(BASE)
    variants = read_yaml(VARIANTS)["variants"]
    params = variants["ml_gbm"]["strategy"]["params"]
    snap_path = resolve_snapshot(args.snapshot or base["data"]["snapshot"])
    manifest, ds = load_snapshot(snap_path)
    rule = base["membership_universe"]
    panel = build_member_panel(
        ds["bars"],
        ds["membership"],
        start=pd.Timestamp(base["data"]["start"]),
        end=pd.Timestamp(base["data"]["end"]),
        extra_symbols=list(rule.get("extra_symbols", [])),
        min_history=int(rule.get("min_history", 252)),
        history_slack=int(rule.get("history_slack", 21)),
        gap_sessions=int(rule.get("gap_sessions", 20)),
    )
    dates = _decision_dates(panel.eligible, params.get("rebalance", "ME"))
    data = build_dataset(
        panel.close,
        close_raw=panel.close_raw,
        eligible=panel.eligible,
        member=panel.member,
        dates=dates,
        volume=panel.volume,
        earnings_events=ds.get("earnings_events"),
        insider_purchases=ds.get("insider_purchases"),
    )
    first_oos = pd.Timestamp(params["first_oos"])
    oos = data[data.index.get_level_values("date") >= first_oos]
    names = oos["fwd"].notna().groupby(level="date").sum()
    names = names[names > 0]
    coverage = {
        "oos_months": len(names),
        "median_names": float(names.median()) if len(names) else 0.0,
        "min_names": int(names.min()) if len(names) else 0,
        "pass": bool(len(names) and names.median() >= MIN_MEDIAN_NAMES),
    }
    print(f"coverage: {coverage}")

    wf = dict(first_oos=first_oos, min_train_periods=int(params["min_train_periods"]), refit=params["refit"])
    models = {}
    preds = {}
    for vname in ("ml_gbm", "ml_ridge"):
        sp = variants[vname]["strategy"]["params"]
        p = walk_forward_predict(data, FEATURES, model=sp["model"], model_params=sp.get("model_params"), **wf)
        preds[vname] = p
        models[vname] = {
            "ic": ic_summary(oos, p),
            "top_quintile_excess_gross": top_quintile_excess(oos, p),
            "fits": p.attrs["fits"],
        }
        print(f"{vname}: IC mean {models[vname]['ic']['mean']}, t {models[vname]['ic']['t']}")
    comp = composite_scores(oos)
    models["composite_rank"] = {
        "ic": ic_summary(oos, comp),
        "top_quintile_excess_gross": top_quintile_excess(oos, comp),
    }
    ic_comp = information_coefficients(oos, comp)
    for vname in ("ml_gbm", "ml_ridge"):
        diff = (information_coefficients(oos, preds[vname]) - ic_comp).dropna()
        models[vname]["ic_minus_composite"] = mean_t(diff)

    gbm = variants["ml_gbm"]["strategy"]["params"]
    sh = walk_forward_predict(
        shuffled(data), FEATURES, model="gbm", model_params=gbm.get("model_params"), **wf
    )
    sh_ic = mean_t(information_coefficients(oos, sh))
    control = {**sh_ic, "pass": bool(sh_ic["t"] is not None and abs(sh_ic["t"]) < SHUFFLE_MAX_ABS_T)}
    print(f"shuffled-label control: {control}")

    feats = {}
    for f in FEATURES:
        feats[f] = {
            "oos": mean_t(information_coefficients(oos, oos[f])),
            "all": mean_t(information_coefficients(data, data[f])),
        }
    report = {
        "snapshot": manifest["snapshot_id"],
        "first_oos": str(first_oos.date()),
        "rows": len(data),
        "decision_months": int(data.index.get_level_values("date").nunique()),
        "coverage": coverage,
        "shuffled_label_control": control,
        "models": models,
        "feature_ic": feats,
        "checks_pass": bool(coverage["pass"] and control["pass"]),
    }
    out = ROOT / "reports" / "h6" / f"checks__{manifest['snapshot_id']}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(_round(report), indent=2) + "\n")
    print(f"checks {'PASS' if report['checks_pass'] else 'FAIL'}; wrote {out.relative_to(ROOT)}")
    return 0 if report["checks_pass"] else 3


if __name__ == "__main__":
    raise SystemExit(main())
