"""Run one configured experiment end to end: load snapshot, build weights, simulate the
strategy and its benchmarks over the same window, summarise, log to the ledger."""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from pts import ledger
from pts.backtest.costs import CostModel
from pts.backtest.metrics import summarize
from pts.backtest.simulator import simulate
from pts.data.store import DEFAULT_ROOT, load_snapshot, pivot_field, resolve_snapshot
from pts.strategies import trend

STRATEGIES = {"trend_vol_target": trend.trend_vol_target_weights}


def _benchmark_weights(close: pd.DataFrame, spec: dict) -> pd.DataFrame:
    kind = spec["kind"]
    if kind == "buy_and_hold":
        return trend.buy_and_hold_weights(close, spec["weights"])
    if kind == "fixed_mix":
        return trend.fixed_weights(close, spec["weights"], spec.get("rebalance", "ME"))
    raise ValueError(f"unknown benchmark kind {kind}")


def run(
    config: dict,
    *,
    data_root: Path = DEFAULT_ROOT,
    ledger_path: Path = ledger.DEFAULT_LEDGER,
    runs_root: Path = Path("runs"),
    log: bool = True,
) -> dict:
    snap_path = resolve_snapshot(config["data"]["snapshot"], data_root)
    manifest, datasets = load_snapshot(snap_path)
    bars = datasets["bars"]
    universe = config["universe"]
    bars = bars[bars["symbol"].isin(universe)]
    close = pivot_field(bars, "close")[universe]
    open_ = pivot_field(bars, "open")[universe]
    volume = pivot_field(bars, "volume")[universe]
    high = pivot_field(bars, "high")[universe]
    low = pivot_field(bars, "low")[universe]
    start = pd.Timestamp(config["data"].get("start", close.index[0]))
    end = pd.Timestamp(config["data"].get("end", close.index[-1]))
    close, open_, volume, high, low = (x.loc[start:end] for x in (close, open_, volume, high, low))
    close = close.dropna(how="any")  # common window where every asset trades
    open_, volume = open_.reindex(close.index), volume.reindex(close.index)
    high, low = high.reindex(close.index), low.reindex(close.index)

    rf = None
    rf_info: dict = {"source": None}
    if config.get("cash_rate") == "ff_rf":
        if "factors" not in datasets:
            raise ValueError("cash_rate ff_rf needs a snapshot with Ken French factors")
        raw = datasets["factors"].set_index("session")["rf"].reindex(close.index)
        # Ken French daily files lag by a month or two; sessions after the last factor date
        # earn 0 on cash. The ledger records how many sessions that affects.
        rf_info = {
            "source": "ken_french_ff3_daily",
            "last_date": str(raw.last_valid_index().date()) if raw.notna().any() else None,
            "sessions_filled_with_zero": int(raw.isna().sum()),
        }
        rf = raw.fillna(0.0)

    cost_model = CostModel.from_dict(config.get("costs"))
    sim_kw = dict(
        cost_model=cost_model,
        fill=config.get("fill", "next_open"),
        initial_cash=float(config.get("initial_cash", 100_000)),
        cash_rate=rf,
        volume=volume,
    )

    strat_cfg = config["strategy"]
    strategy_fn = STRATEGIES[strat_cfg["name"]]
    extra = {}
    if "ohlc" in inspect.signature(strategy_fn).parameters:
        extra["ohlc"] = {"open": open_, "high": high, "low": low}
    weights = strategy_fn(close, **strat_cfg.get("params", {}), **extra)
    if weights.empty:
        raise ValueError("strategy produced no decisions: window too short for its lookbacks")
    first_decision = weights.index[0]
    eval_index = close.index[close.index >= first_decision]

    results = {}
    sim = simulate(
        open_.loc[eval_index],
        close.loc[eval_index],
        weights,
        band=float(strat_cfg.get("band", 0.0)),
        **sim_kw,
    )
    results["strategy"] = summarize(sim.equity, rf=rf, costs=sim.costs, trades=sim.trades)
    curves = {"strategy": sim.equity}
    for name, spec in config.get("benchmarks", {}).items():
        bw = _benchmark_weights(close.loc[eval_index], spec)
        bsim = simulate(
            open_.loc[eval_index],
            close.loc[eval_index],
            bw,
            band=float(spec.get("band", 0.0)),
            **sim_kw,
        )
        results[name] = summarize(bsim.equity, rf=rf, costs=bsim.costs, trades=bsim.trades)
        curves[name] = bsim.equity

    worker = ledger.worker_id()
    run_id = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}-{ledger.config_hash(config)[:8]}"
    if worker:
        run_id = f"{run_id}-{worker}"
    record = {
        "hypothesis": config["hypothesis"],
        "experiment": config["name"],
        "idea_source": config.get("idea_source", "unknown"),
        "purpose": config.get("purpose", "research"),
        "run_id": run_id,
        "git": ledger.git_info(),
        "config_hash": ledger.config_hash(config),
        "experiment_hash": ledger.experiment_hash(config),
        "config": config,
        "data_snapshot": manifest["snapshot_id"],
        "data_sources": sorted({d for d in bars["source"].unique()}),
        "data_feed": manifest.get("feed_used") or manifest.get("alpaca_feed_used"),
        "cash_rate": rf_info,
        "synthetic_data": bool((bars["source"] == "synthetic").any()),
        "window": {"start": str(eval_index[0].date()), "end": str(eval_index[-1].date())},
        "results": results,
    }
    if log:
        if record["synthetic_data"]:
            # pipeline checks never count as research trials
            ledger_path = Path(ledger_path).with_name("trials_synthetic.jsonl")
        if worker and not record["synthetic_data"]:
            record = ledger.append_shard_record(record, worker, Path(ledger_path).parent / "shards")
        else:
            record = ledger.append_trial(record, ledger_path)
        out = Path(runs_root) / run_id
        out.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(curves).to_parquet(out / "equity.parquet")
        sim.trades.to_parquet(out / "trades.parquet")
        weights.to_parquet(out / "decisions.parquet")
        (out / "record.json").write_text(json.dumps(record, indent=2, default=str))
    return record


def format_results(record: dict) -> str:
    keys = [
        "cagr",
        "ann_vol",
        "sharpe",
        "sharpe_se",
        "max_drawdown",
        "worst_month",
        "turnover_ann_one_way",
        "cost_drag_ann",
    ]
    head = "| series | " + " | ".join(keys) + " |"
    sep = "|" + "---|" * (len(keys) + 1)
    lines = [head, sep]
    for name, r in record["results"].items():
        cells = []
        for k in keys:
            v = r.get(k)
            cells.append(
                "" if v is None else (f"{v:.2%}" if k not in ("sharpe", "sharpe_se") else f"{v:.2f}")
            )
        lines.append(f"| {name} | " + " | ".join(cells) + " |")
    return "\n".join(lines)
