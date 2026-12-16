"""D-0 locked validation: one pre-registered look at the 3-month VRP forecast of SPY on
2022-2026 (docs/prereg/D0_VRP_LOCKED.md).

    uv run python scripts/d0_vrp_locked.py

Refuses to run unless the pre-registration is committed and unchanged, and unless the locked
check (pts.locked) allows the look. Logs one ledger trial (purpose locked_validation) and
writes the full result under runs/locked/ (local, not committed) plus a short summary in
reports/locked/. Uses the existing D-0 snapshot; downloads nothing.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import numpy as np
import pandas as pd

from pts import evaluate as ev
from pts import ledger
from pts import locked as locked_period
from pts.data.store import DEFAULT_ROOT, load_snapshot, resolve_snapshot
from pts.strategies import trend, vrp

ROOT = Path(__file__).resolve().parents[1]
PREREG = "docs/prereg/D0_VRP_LOCKED.md"
SIGNAL_ID = "d0_vrp_har_h3_spy_forecast"
FIT_START = pd.Timestamp("2009-09-30")
H = 3

CONFIG = {
    "name": "d0_vrp_locked__vrp_har_h3_forecast",
    "hypothesis": "D-0",
    "stage": 2,
    "purpose": locked_period.PURPOSE,
    "universe": ["SPY"],
    "data": {
        "snapshot": "20261216-6b6023884906",
        "first_decision": "2022-01-31",
        "end": "2026-12-31",
    },
    "locked": {"signal_id": SIGNAL_ID, "prereg_file": PREREG},
    "test": {
        "signal": "vrp_har",
        "horizon_months": H,
        "fit_start": str(FIT_START.date()),
        "primary": "clark_west_one_sided_nw3 >= 1.645 and oos_r2 > 0",
    },
}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout


def prereg_committed(path: str = PREREG) -> bool:
    tracked = _git("ls-files", "--error-unmatch", path).strip() == path
    clean = _git("status", "--porcelain", "--", path).strip() == ""
    return tracked and clean


def oos_r2(f: pd.DataFrame, col: str = "f_vrp") -> float | None:
    f = f.dropna(subset=["y"])
    if f.empty:
        return None
    return float(1 - ((f["y"] - f[col]) ** 2).sum() / ((f["y"] - f["f_mean"]) ** 2).sum())


def clark_west(f: pd.DataFrame, lag: int = H) -> dict:
    f = f.dropna(subset=["y"])
    adj = (f["y"] - f["f_mean"]) ** 2 - ((f["y"] - f["f_vrp"]) ** 2 - (f["f_mean"] - f["f_vrp"]) ** 2)
    nw = ev.nw_mean(adj, lag=lag)
    return {"mean": float(nw["mean"]), "se": float(nw["se"]), "t": nw["t"], "n": len(adj), "lag": lag}


def evaluate(signal: pd.Series, y: pd.Series, eval_start: pd.Timestamp, eval_end: pd.Timestamp) -> dict:
    f = vrp.expanding_forecasts(y, signal, eval_start, eval_end, H, FIT_START)
    used = f.dropna(subset=["y"])
    cw = clark_west(used)
    r2 = oos_r2(used)
    confirmed = bool(cw["t"] is not None and cw["t"] >= 1.645 and r2 is not None and r2 > 0)
    # secondary: frozen 2021 coefficients
    pre = pd.concat([y.rename("y"), signal.rename("x")], axis=1).dropna()
    pre = pre[
        (pre.index >= FIT_START)
        & (pre.index <= (pd.Timestamp("2021-12-31").to_period("M") - H).to_timestamp("M"))
    ]
    b = np.polyfit(pre["x"], pre["y"], 1)
    frozen = used.assign(f_vrp=b[0] * used["x"] + b[1], f_mean=pre["y"].mean())
    slope = ev.factor_alpha(used["y"], used[["x"]], lag=H, periods_per_year=12)
    by_q = {}
    for k in range(H):
        s = used.iloc[k::H]
        by_q[f"sample_{k}"] = {"n": len(s), "oos_r2": oos_r2(s)}
    by_year = {
        str(yr): {
            "n": len(g),
            "mean_forecast_vrp": float(g["f_vrp"].mean()),
            "mean_forecast_mean": float(g["f_mean"].mean()),
            "mean_realized": float(g["y"].mean()),
        }
        for yr, g in used.groupby(used.index.year)
    }
    return {
        "forecasts": {
            "first": str(used.index.min().date()) if len(used) else None,
            "last": str(used.index.max().date()) if len(used) else None,
            "n": len(used),
            "dropped_incomplete_target": int(f["y"].isna().sum()),
        },
        "primary": {"oos_r2": r2, "clark_west": cw, "confirmed": confirmed},
        "secondary": {
            "oos_r2_frozen_2021": oos_r2(frozen),
            "frozen_coefficients": {"slope": float(b[0]), "intercept": float(b[1]), "n": len(pre)},
            "slope_2022_2026": {"beta": slope["betas"]["x"], "t": slope["beta_t"]["x"], "n": slope["n"]},
            "non_overlapping_oos_r2": by_q,
            "by_year": by_year,
        },
        "reading": "confirmed" if confirmed else "not confirmed",
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-root", default=str(DEFAULT_ROOT))
    ap.add_argument("--ledger", default=str(ROOT / ledger.DEFAULT_LEDGER))
    ap.add_argument("--runs-dir", default=str(ROOT / "runs" / "locked"))
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "locked"))
    ap.add_argument("--skip-git-check", action="store_true", help="tests only")
    a = ap.parse_args(argv)

    if not a.skip_git_check and not prereg_committed():
        print(f"{PREREG} must be committed and unchanged before the locked run.")
        return 2
    config = json.loads(json.dumps(CONFIG))
    manifest, ds = load_snapshot(resolve_snapshot(config["data"]["snapshot"], Path(a.data_root)))
    spy = vrp.spy_close(ds["spy_history"])
    end = pd.Timestamp(config["data"]["end"])
    spy = spy[spy.index <= end]
    data_end = spy.index.max()
    ledger_paths = [Path(a.ledger), Path(a.ledger).parent / "shards"]
    info = locked_period.check(config, data_end, ledger_paths, ROOT)

    rf_d = ds["factors"].set_index("session")["rf"].sort_index()
    rf_d = rf_d[rf_d.index <= end]
    y = vrp.excess_targets(vrp.monthly_excess(spy, rf_d), H)
    month_ends = trend.rebalance_dates(spy.index, "ME")
    sig = vrp.signals(spy, ds["cboe_indices"], month_ends, H)["vrp_har"]
    sig.index = sig.index.to_period("M").to_timestamp("M")
    y.index = y.index.to_period("M").to_timestamp("M")
    res = evaluate(sig, y, pd.Timestamp(config["data"]["first_decision"]), end)

    record = {
        "hypothesis": "D-0",
        "experiment": config["name"],
        "purpose": config["purpose"],
        "role": "locked_validation",
        "config": config,
        "config_hash": ledger.config_hash(config),
        "experiment_hash": ledger.experiment_hash(config),
        "data_snapshot": manifest["snapshot_id"],
        "window": {"first_decision": config["data"]["first_decision"], "end": str(end.date())},
        "git": ledger.git_info(ROOT),
        "locked": info,
        "results": {"reading": res["reading"], **res["primary"]},
    }
    entry = ledger.append_trial(record, Path(a.ledger))
    out_dir = Path(a.runs_dir) / f"{entry['trial_id']}__{config['name']}"
    out_dir.mkdir(parents=True, exist_ok=True)
    full = {
        "trial_id": entry["trial_id"],
        "generated_at": datetime.now(UTC).isoformat(),
        **res,
        "locked": info,
    }
    (out_dir / "result.json").write_text(json.dumps(full, indent=1, default=str))
    rep = Path(a.report_dir)
    rep.mkdir(parents=True, exist_ok=True)
    (rep / f"d0_vrp_locked__{manifest['snapshot_id']}.json").write_text(
        json.dumps(full, indent=1, default=str)
    )

    p, s = res["primary"], res["secondary"]
    print(f"{entry['trial_id']}  {config['name']}  confirmatory={info['confirmatory']}")
    print(
        f"forecasts {res['forecasts']['first']} to {res['forecasts']['last']} "
        f"(n {res['forecasts']['n']}, dropped {res['forecasts']['dropped_incomplete_target']})"
    )
    print(f"PRIMARY: OOS R2 {p['oos_r2']:.4f}, Clark-West t {p['clark_west']['t']:.2f} -> {res['reading']}")
    print(
        f"secondary: frozen-2021 OOS R2 {s['oos_r2_frozen_2021']:.4f}; slope t "
        f"{s['slope_2022_2026']['t']:.2f}; non-overlapping OOS R2 "
        + ", ".join(f"{v['oos_r2']:.3f}" for v in s["non_overlapping_oos_r2"].values())
    )
    for yr, v in s["by_year"].items():
        print(
            f"  {yr}: n {v['n']}, forecast {v['mean_forecast_vrp']:+.3f} vs mean "
            f"{v['mean_forecast_mean']:+.3f}, realized {v['mean_realized']:+.3f}"
        )
    print(f"wrote reports/locked/d0_vrp_locked__{manifest['snapshot_id']}.json")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
