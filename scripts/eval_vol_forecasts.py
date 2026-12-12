"""H-3 part 1: score volatility forecasts against realised variance (no ledger trial).

Usage: python scripts/eval_vol_forecasts.py configs/experiments/h3_vol_forecast_eval.yaml
       [--snapshot <id>]
Writes reports/h3/vol_forecast_eval__<window>.json and prints a table per window.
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

from pts.data.store import load_snapshot, pivot_field, resolve_snapshot
from pts.forecast.evaluate import diebold_mariano, mse, qlike
from pts.forecast.vol import forecast_vol, realized_vol_forward
from pts.ledger import git_info
from pts.strategies.trend import rebalance_dates


def evaluate(cfg: dict, window: dict, snapshot: str) -> dict:
    manifest, data = load_snapshot(resolve_snapshot(snapshot))
    bars = data["bars"]
    bars = bars[bars["symbol"].isin(cfg["universe"])]
    fields = {f: pivot_field(bars, f)[cfg["universe"]] for f in ("open", "high", "low", "close")}
    start = pd.Timestamp(window.get("start", fields["close"].index[0]))
    end = pd.Timestamp(window.get("end", fields["close"].index[-1]))
    close = fields["close"].loc[start:end].dropna(how="any")
    ohlc = {f: fields[f].reindex(close.index) for f in ("open", "high", "low")}
    h = int(cfg["horizon"])
    dates = rebalance_dates(close.index, "ME")
    realized = realized_vol_forward(close, dates, h) ** 2
    forecasts = {
        name: forecast_vol(
            close,
            dates,
            spec["estimator"],
            window=spec.get("window", 63),
            proxy=spec.get("proxy", "squared_return"),
            ohlc=ohlc,
            horizon=h,
            min_obs=int(cfg.get("har_min_obs", 252)),
        )
        ** 2
        for name, spec in cfg["estimators"].items()
    }
    # score only dates where every forecast and the realised value exist (same sample for all)
    ok = realized.notna().all(axis=1)
    for f in forecasts.values():
        ok &= f.notna().all(axis=1)
    dates_ok = realized.index[ok]
    if len(dates_ok) == 0:
        raise SystemExit(f"no month in {start.date()}..{end.date()} has every forecast: window too short")
    realized = realized.loc[dates_ok]
    base = cfg["baseline"]
    losses = {
        n: {"qlike": qlike(realized, f.loc[dates_ok]), "mse": mse(realized, f.loc[dates_ok])}
        for n, f in forecasts.items()
    }
    out = {
        "window": {"start": str(dates_ok[0].date()), "end": str(dates_ok[-1].date())},
        "n_months": len(dates_ok),
        "baseline": base,
        "estimators": {},
    }
    for n, ls in losses.items():
        row = {"pooled": {}, "by_asset": {}}
        for metric in ("qlike", "mse"):
            pooled = ls[metric].mean(axis=1)  # equal-weight average across assets each month
            base_pooled = losses[base][metric].mean(axis=1)
            row["pooled"][metric] = float(pooled.mean())
            row["pooled"][f"{metric}_ratio_vs_baseline"] = float(pooled.mean() / base_pooled.mean())
            if n != base:
                row["pooled"][f"dm_{metric}"] = diebold_mariano(pooled, base_pooled)
        for a in cfg["universe"]:
            q, qb = ls["qlike"][a], losses[base]["qlike"][a]
            row["by_asset"][a] = {
                "qlike": float(q.mean()),
                "qlike_ratio_vs_baseline": float(q.mean() / qb.mean()),
                "dm_qlike_p": None if n == base else diebold_mariano(q, qb)["p_value"],
            }
        out["estimators"][n] = row
    out["data_snapshot"] = manifest["snapshot_id"]
    out["synthetic_data"] = bool((bars["source"] == "synthetic").any())
    return out


def table(res: dict, universe: list[str]) -> str:
    head = "| estimator | QLIKE | vs base | DM p | MSE vs base | " + " | ".join(universe) + " |"
    lines = [head, "|" + "---|" * (5 + len(universe))]
    for n, r in res["estimators"].items():
        p = r["pooled"]
        dm = p.get("dm_qlike", {}).get("p_value")
        assets = " | ".join(f"{r['by_asset'][a]['qlike_ratio_vs_baseline']:.2f}" for a in universe)
        lines.append(
            f"| {n} | {p['qlike']:.3f} | {p['qlike_ratio_vs_baseline']:.2f} | "
            f"{'' if dm is None else f'{dm:.3f}'} | {p['mse_ratio_vs_baseline']:.2f} | {assets} |"
        )
    return "\n".join(lines)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("config")
    ap.add_argument("--snapshot")
    ap.add_argument("--out", type=Path, default=Path("reports/h3"))
    a = ap.parse_args()
    cfg = read_yaml(a.config)
    snapshot = a.snapshot or cfg["data"]["snapshot"]
    a.out.mkdir(parents=True, exist_ok=True)
    for wname, window in cfg["windows"].items():
        res = evaluate(cfg, window or {}, snapshot)
        res.update(name=cfg["name"], window_name=wname, git=git_info(), config=cfg)
        path = a.out / f"vol_forecast_eval__{wname}.json"
        if res["synthetic_data"]:
            print("[SYNTHETIC DATA: pipeline check only, no report written]")
        else:
            path.write_text(json.dumps(res, indent=2, default=str))
        print(
            f"\n{cfg['name']} [{wname}] {res['window']['start']} .. {res['window']['end']}, "
            f"{res['n_months']} months, data={res['data_snapshot']}"
        )
        print("QLIKE ratios below 1 beat the baseline; asset columns are QLIKE ratios vs baseline.")
        print(table(res, cfg["universe"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
