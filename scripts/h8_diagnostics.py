"""H-8 diagnostics (secondary; not trials, not checks): the gross next-month return of the
names each H-8 score would exclude (lowest fifth), and of the names it keeps, in excess of the
equal-weight mean of all eligible names. Reported overall and by year, for the volatility
score (from the first H-8 decision) and the H-7 gbm score (from its first out-of-sample month).

The H-7 checks already passed on this snapshot; this script reuses its exclusion file.

    uv run python scripts/h8_diagnostics.py
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import pandas as pd
from _env import read_yaml
from h6_checks import _round

from pts.data.panel import build_member_panel
from pts.data.store import load_snapshot, resolve_snapshot
from pts.ml.features import build_dataset
from pts.ml.walkforward import mean_t, walk_forward_predict
from pts.strategies.cross_section import _decision_dates, low_vol_scores

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "experiments" / "h8_base.yaml"
VARIANTS = ROOT / "configs" / "experiments" / "h8_loser_filter.yaml"


def group_excess(data: pd.DataFrame, score: pd.Series, q: float = 0.2) -> dict:
    """Mean monthly gross excess (vs eligible equal weight) of the lowest-q and the rest."""
    df = pd.DataFrame({"s": score, "y": data["fwd_excess"]}).dropna()
    low, rest = {}, {}
    for d, g in df.groupby(level="date"):
        k = max(1, round(q * len(g)))
        cut = g.nsmallest(k, "s")
        low[d] = cut["y"].mean()
        rest[d] = g.drop(cut.index)["y"].mean()
    low_s, rest_s = pd.Series(low, dtype=float), pd.Series(rest, dtype=float)
    by_year = {str(y): mean_t(v) for y, v in low_s.groupby(low_s.index.year)}
    return {"excluded": mean_t(low_s), "kept": mean_t(rest_s), "excluded_by_year": by_year}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=None)
    args = ap.parse_args()
    base = read_yaml(BASE)
    variants = read_yaml(VARIANTS)["variants"]
    snap_path = resolve_snapshot(args.snapshot or base["data"]["snapshot"])
    manifest, ds = load_snapshot(snap_path)
    snap = manifest["snapshot_id"]
    rule = base["membership_universe"]
    exclude = set(json.loads((ROOT / rule["exclude_file"]).read_text())["exclude"])
    spells = ds[rule["dataset"]]
    spells = spells[~spells["symbol"].isin(exclude)]
    start = pd.Timestamp(base["data"]["start"])
    panel = build_member_panel(
        ds["bars"],
        spells,
        start=start,
        end=ds["bars"]["session"].max(),
        extra_symbols=list(rule.get("extra_symbols", [])),
        min_history=int(rule["min_history"]),
        history_slack=int(rule["history_slack"]),
        gap_sessions=int(rule["gap_sessions"]),
    )
    dates = _decision_dates(panel.eligible, "ME")
    p = variants["filter_gbm"]["strategy"]["params"]
    feats = list(p["features"])
    data = build_dataset(
        panel.close,
        close_raw=panel.close_raw,
        eligible=panel.eligible,
        member=panel.member,
        dates=dates,
        volume=panel.volume,
        features=feats,
    )
    report: dict = {"data_snapshot": snap}

    first = pd.Timestamp(base["data"]["first_decision"])
    vol = low_vol_scores(panel.close_raw, 252, 200).loc[dates].stack()
    vol.index = vol.index.set_names(["date", "symbol"])
    d_vol = data[data.index.get_level_values("date") >= first]
    report["filter_vol"] = group_excess(d_vol, vol.reindex(d_vol.index))

    first_oos = pd.Timestamp(p["first_oos"])
    wf = dict(first_oos=first_oos, min_train_periods=int(p["min_train_periods"]), refit=p["refit"])
    pred = walk_forward_predict(data, feats, model="gbm", model_params=p.get("model_params"), **wf)
    d_gbm = data[data.index.get_level_values("date") >= first_oos]
    report["filter_gbm"] = group_excess(d_gbm, pred.reindex(d_gbm.index))

    out = ROOT / "reports" / "h8"
    out.mkdir(parents=True, exist_ok=True)
    path = out / f"diagnostics__{snap}.json"
    path.write_text(json.dumps(_round(report), indent=2, default=str))
    for name in ("filter_vol", "filter_gbm"):
        r = report[name]
        print(
            f"{name}: excluded fifth {r['excluded']['mean']} per month (t {r['excluded']['t']}), "
            f"kept {r['kept']['mean']} (t {r['kept']['t']}), {r['excluded']['n']} months, gross"
        )
    print(f"report: reports/h8/{path.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
