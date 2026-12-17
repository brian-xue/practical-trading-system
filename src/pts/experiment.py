"""Run one configured experiment end to end: load snapshot, build weights, simulate the
strategy and its benchmarks over the same window, summarise, log to the ledger."""

from __future__ import annotations

import inspect
import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from pts import ledger
from pts import locked as locked_period
from pts.backtest.costs import CostModel
from pts.backtest.metrics import summarize
from pts.backtest.simulator import simulate
from pts.data import corrections
from pts.data.availability import load_filing_dates, shift_spells
from pts.data.delisting import SCENARIOS, apply_delisting_returns, classify_endings, scenario_returns
from pts.data.panel import MemberPanel, build_member_panel
from pts.data.sec_events import resolve_returns
from pts.data.store import DEFAULT_ROOT, load_snapshot, pivot_field, resolve_snapshot
from pts.strategies import cross_section, events, fundamental, ml_rank, trend, vrp

STRATEGIES = {
    "trend_vol_target": trend.trend_vol_target_weights,
    "cross_section_momentum": cross_section.momentum_weights,
    "cross_section_low_vol": cross_section.low_vol_weights,
    "earnings_drift": events.earnings_drift_weights,
    "insider_purchases": events.insider_purchase_weights,
    "ml_rank": ml_rank.ml_rank_weights,
    "composite_rank": ml_rank.composite_rank_weights,
    "composite_vol_high": ml_rank.composite_vh_weights,
    "low_vol_filter": cross_section.low_vol_filter_weights,
    "ml_filter": ml_rank.ml_filter_weights,
    "vrp_overlay": vrp.vrp_overlay_weights,
    "fundamental_score": fundamental.score_weights,
}


def _fixed_universe_frames(bars: pd.DataFrame, config: dict):
    """A fixed list of always-trading assets (ETFs): the common window where all trade."""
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
    return close, open_, volume, high, low


def _member_panel(datasets: dict, config: dict) -> MemberPanel:
    """A point-in-time stock universe from the snapshot's membership spells."""
    bars = datasets["bars"]
    start = pd.Timestamp(config["data"].get("start", bars["session"].min()))
    end = pd.Timestamp(config["data"].get("end", bars["session"].max()))
    return rule_panel(datasets, config["membership_universe"], start, end)


def rule_panel(datasets: dict, rule: dict, start: pd.Timestamp, end: pd.Timestamp) -> MemberPanel:
    """Build the member panel a ``membership_universe`` rule describes. Optional keys (Stage 1
    audit; absent = the Stage 1 behaviour):

    availability            period_end | filing_date | lag_days (src/pts/data/availability.py)
    availability_lag_days   days, for lag_days
    filing_dates_file       for filing_date: the file scripts/fetch_nport_filing_dates.py writes
    fund                    fund ticker for the filing dates (default: from the dataset name)
    delisting_scenario      none | primary | severe | uniform_minus30 (src/pts/data/delisting.py)
    exclude_keys_file       a second exclusion list (audit sensitivity runs)
    delisting_resolution_file   S2-0: reports/s2_0/delisting_sec__<snapshot>.json; with a
                            delisting_scenario, returns follow verified > SEC cash > flagged
                            heuristics (pts.data.sec_events.resolve_returns)
    corporate_actions_file  verified proceeds (configs/data/corporate_actions.yaml)
    price_corrections_file  verified price fixes (configs/data/price_corrections.yaml)
    """
    name = rule.get("dataset", "membership")  # e.g. membership_iwm in the small-cap snapshot
    if name not in datasets:
        raise ValueError(f"membership_universe needs a snapshot with a {name} dataset")
    bars = datasets["bars"]
    spells = datasets[name]
    drop: set = set()
    for key in ("exclude_file", "exclude_keys_file"):  # price series that failed an identity audit (H-7)
        if rule.get(key):
            drop |= set(json.loads(_repo_path(rule[key]).read_text())["exclude"])
    if drop:
        spells = spells[~spells["symbol"].isin(drop)]
    avail = rule.get("availability", "period_end")
    filing = None
    if avail == "filing_date":
        fund = rule.get("fund") or name.split("_", 1)[-1]
        filing = load_filing_dates(_repo_path(rule["filing_dates_file"]), fund)
    spells = shift_spells(spells, avail, lag_days=rule.get("availability_lag_days"), filing_dates=filing)
    panel = build_member_panel(
        bars,
        spells,
        start=start,
        end=end,
        extra_symbols=list(rule.get("extra_symbols", [])),
        mode=rule.get("mode", "point_in_time"),
        min_history=int(rule.get("min_history", 252)),
        history_slack=int(rule.get("history_slack", 21)),
        gap_sessions=int(rule.get("gap_sessions", 20)),
    )
    panel.info["availability"] = {"mode": avail, "lag_days": rule.get("availability_lag_days")}
    if rule.get("price_corrections_file"):
        fixes = corrections.load_price_corrections(_repo_path(rule["price_corrections_file"]))
        panel.close, applied = corrections.apply_price_corrections(panel.close, fixes)
        panel.info["price_corrections"] = applied
    scenario = rule.get("delisting_scenario", "none")
    if scenario != "none":
        endings = classify_endings(panel.close_raw, spells, datasets.get("holdings"))
        info = {
            "scenario": scenario,
            "endings_by_class": {k: int(v) for k, v in endings["cls"].value_counts().items()},
        }
        if rule.get("delisting_resolution_file"):
            rep = json.loads(_repo_path(rule["delisting_resolution_file"]).read_text())
            snap_id = datasets.get("_manifest", {}).get("snapshot_id")
            if snap_id and rep.get("snapshot") and rep["snapshot"] != snap_id:
                raise ValueError(f"delisting resolution is for {rep['snapshot']}, not {snap_id}")
            verified = (
                corrections.load_corporate_actions(_repo_path(rule["corporate_actions_file"]))
                if rule.get("corporate_actions_file")
                else {}
            )
            table = SCENARIOS[scenario] if isinstance(scenario, str) else dict(scenario)
            res = resolve_returns(endings, pd.DataFrame(rep["rows"]), table, panel.close_raw, verified)
            rets = {
                r["symbol"]: float(r["return"])
                for _, r in res.iterrows()
                if r["basis"] != "none" and r["return"] != 0.0
            }
            moved = res[res["basis"] != "none"]
            info["by_basis"] = {k: int(v) for k, v in moved["basis"].value_counts().items()}
            info["imputed_share"] = float(moved["imputed"].mean()) if len(moved) else 0.0
        else:
            rets = scenario_returns(endings, scenario)
        panel.close = apply_delisting_returns(panel.close, panel.close_raw, rets)
        info["adjusted"] = len(rets)
        panel.info["delisting"] = info
    return panel


def _repo_path(p: str | Path) -> Path:
    p = Path(p)
    return p if p.is_absolute() else Path(__file__).resolve().parents[2] / p


def _benchmark_weights(close: pd.DataFrame, spec: dict, eligible: pd.DataFrame | None = None) -> pd.DataFrame:
    kind = spec["kind"]
    if kind == "equal_weight_eligible":
        if eligible is None:
            raise ValueError("equal_weight_eligible needs a membership universe")
        return cross_section.equal_weight_eligible(eligible.loc[close.index], spec.get("rebalance", "ME"))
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
    keep_curves: bool = False,
    datasets: dict | None = None,
) -> dict:
    """``keep_curves`` adds the equity curves and decision weights under ``_curves`` and
    ``_weights`` (not logged). ``datasets`` reuses an already loaded snapshot (its manifest
    must be ``datasets['_manifest']``)."""
    if datasets is None:
        snap_path = resolve_snapshot(config["data"]["snapshot"], data_root)
        manifest, datasets = load_snapshot(snap_path)
        datasets = {**datasets, "_manifest": manifest}
    else:
        manifest = datasets["_manifest"]
    bars = datasets["bars"]
    universe_info = None
    panel_extra: dict = {}
    if "universe" in config:
        close, open_, volume, high, low = _fixed_universe_frames(bars, config)
    else:
        panel = _member_panel(datasets, config)
        close, open_, volume = panel.close, panel.open_, panel.volume
        high = low = None
        panel_extra = {
            "eligible": panel.eligible,
            "close_raw": panel.close_raw,
            "member": panel.member,
            "volume": panel.volume,
        }
        universe_info = panel.info
    locked_info = locked_period.check(
        config,
        close.index[-1],
        [Path(ledger_path), Path(ledger_path).parent / "shards"],
        Path(__file__).resolve().parents[2],
    )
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
    accepted = inspect.signature(strategy_fn).parameters
    if "ohlc" in accepted:
        extra["ohlc"] = {"open": open_, "high": high, "low": low}
    extra.update({k: v for k, v in panel_extra.items() if k in accepted})
    # event datasets (H-4) go to strategies whose keyword names them
    extra.update({k: v for k, v in datasets.items() if k in accepted and k not in ("bars", "factors")})
    weights = strategy_fn(close, **strat_cfg.get("params", {}), **extra)
    if config["data"].get("first_decision"):
        # one shared first decision, so runs whose lookbacks differ cover the same window
        weights = trend.first_decision_aligned(weights, pd.Timestamp(config["data"]["first_decision"]))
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
        bw = _benchmark_weights(close.loc[eval_index], spec, panel_extra.get("eligible"))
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
        **({"role": config["role"]} if config.get("role") else {}),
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
        **({"universe": universe_info} if universe_info is not None else {}),
        **({"locked": locked_info} if locked_info is not None else {}),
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
        sealed = bool(locked_info) and locked_info.get("access") == locked_period.PURPOSE
        out = Path(runs_root) / ("locked" if sealed else "") / run_id
        out.mkdir(parents=True, exist_ok=True)
        pd.DataFrame(curves).to_parquet(out / "equity.parquet")
        sim.trades.to_parquet(out / "trades.parquet")
        weights.to_parquet(out / "decisions.parquet")
        (out / "record.json").write_text(json.dumps(record, indent=2, default=str))
    if keep_curves:
        record["_curves"] = curves
        record["_weights"] = weights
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
