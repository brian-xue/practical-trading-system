"""E-RR: residual reversal execution and cost pilot (docs/prereg/E_RR_PILOT.md).

    uv run python scripts/e_rr_pilot.py

The Avellaneda-Lee daily rule on S&P 500 point-in-time members, discovery window only
(2016-2021 data), under three fill conventions with our cost model and a borrow charge. Logs
three ledger trials (hypothesis E-RR) and writes reports/e_rr/rr_pilot__<snapshot>.json
(statistics only, no prices). Refuses to run unless the pre-registration is committed.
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
from pts.data.panel import build_member_panel
from pts.data.store import DEFAULT_ROOT, load_snapshot, resolve_snapshot
from pts.features import residual

ROOT = Path(__file__).resolve().parents[1]
PREREG = "docs/prereg/E_RR_PILOT.md"
CONVENTIONS = ("same_close", "next_open", "next_close")
DECIDING = ("next_open", "next_close")
VIABLE_SHARPE = 0.5
PERIODS = 252

CONFIG = {
    "name": "e_rr_pilot",
    "hypothesis": "E-RR",
    "stage": 2,
    "purpose": "research",
    "idea_source": "literature",  # Avellaneda and Lee 2010
    "data": {"snapshot": "latest:sp500_daily_v1", "start": "2016-01-01", "end": "2021-12-31"},
    "membership_universe": {
        "mode": "point_in_time",
        "min_history": 252,
        "history_slack": 21,
        "gap_sessions": 20,
        "extra_symbols": ["SPY", "RSP"],
    },
    "strategy": {
        "name": "avellaneda_lee_pca",
        "params": {
            "factors": residual.N_FACTORS,
            "pca_window": residual.PCA_WINDOW,
            "ou_window": residual.OU_WINDOW,
            "open_long": -1.25,
            "open_short": 1.25,
            "close_long": -0.50,
            "close_short": 0.75,
            "position_weight": 0.01,
            "hedge": "SPY 60-day beta",
        },
    },
    "initial_cash": 100000,
    "costs": {
        "half_spread_bps": 3.0,
        "half_spread_bps_by_symbol": {"SPY": 1.0},
        "impact_coef": 0.1,
        "impact_window": 20,
        "borrow_bps_per_year": 50.0,
    },
    "reading": f"viable if next_open or next_close net Sharpe >= {VIABLE_SHARPE}",
}


def _git(*args: str) -> str:
    return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True, check=False).stdout


def prereg_committed(path: str = PREREG) -> bool:
    tracked = _git("ls-files", "--error-unmatch", path).strip() == path
    clean = _git("status", "--porcelain", "--", path).strip() == ""
    return tracked and clean


def rolling_beta(r: pd.DataFrame, m: pd.Series, window: int = residual.OU_WINDOW) -> pd.DataFrame:
    """OLS beta of each column on ``m`` over the last ``window`` sessions (through that day)."""
    mm = m.rolling(window, min_periods=window).mean()
    var = m.rolling(window, min_periods=window).var()
    cov = r.mul(m, axis=0).rolling(window, min_periods=window).mean().sub(
        r.rolling(window, min_periods=window).mean().mul(mm, axis=0)
    ) * (window / (window - 1))
    return cov.div(var, axis=0)


def target_weights(panel, start: pd.Timestamp, end: pd.Timestamp, hedge: str = "SPY") -> dict:
    """Decision-close target weights (fractions of capital) for stocks and the hedge."""
    extra = set(CONFIG["membership_universe"]["extra_symbols"])
    stocks = [c for c in panel.close_raw.columns if c not in extra]
    ret = panel.close_raw.pct_change(fill_method=None)
    sessions = ret.index
    pos = pd.Series(np.arange(len(sessions)), index=sessions)
    dates = sessions[(sessions >= start) & (sessions <= end) & (pos >= residual.PCA_WINDOW)]
    s = residual.s_scores(ret[stocks], panel.eligible[stocks], dates)
    p = CONFIG["strategy"]["params"]
    sign = residual.avellaneda_lee_positions(
        s,
        open_long=p["open_long"],
        open_short=p["open_short"],
        close_long=p["close_long"],
        close_short=p["close_short"],
    )
    w = sign * p["position_weight"]
    beta = rolling_beta(ret[stocks], ret[hedge]).reindex(dates).fillna(1.0)
    w[hedge] = -(w * beta).sum(axis=1)
    return {"weights": w, "scores": s, "stocks": stocks}


def _trade_cost(trade: pd.DataFrame, vol: pd.DataFrame, adv: pd.DataFrame, capital: float) -> dict:
    """Spread and impact on trades given as fractions of capital (one row per trade time)."""
    c = CONFIG["costs"]
    hs = pd.Series(c["half_spread_bps"] / 1e4, index=trade.columns)
    for k, v in c.get("half_spread_bps_by_symbol", {}).items():
        if k in hs.index:
            hs[k] = v / 1e4
    q = trade.abs()
    spread = q.mul(hs, axis=1)
    impact = c["impact_coef"] * vol * np.sqrt((q * capital) / adv) * q
    impact = impact.where(np.isfinite(impact), 0.0)
    return {"spread": spread, "impact": impact}


def simulate(panel, targets: pd.DataFrame, convention: str, capital: float) -> pd.DataFrame:
    """Daily P&L over capital for one fill convention. ``targets`` are decision-close weights."""
    cols = list(targets.columns)
    close = panel.close[cols]
    r = close.pct_change(fill_method=None).fillna(0.0)
    opn = panel.open_[cols]
    overnight = (opn / close.shift(1) - 1).where(opn.notna(), r)
    intraday = (close / opn - 1).where(opn.notna(), 0.0).fillna(0.0)
    overnight = overnight.fillna(0.0)
    w = CONFIG["costs"]["impact_window"]
    vol = panel.close_raw[cols].pct_change(fill_method=None).rolling(w, min_periods=5).std()
    adv = (panel.close_raw[cols] * panel.volume[cols]).rolling(w, min_periods=5).mean()

    days = targets.index
    if not len(days):
        return pd.DataFrame()
    sessions = r.index
    T = targets.reindex(sessions).fillna(0.0)
    if convention == "same_close":
        E = T
    elif convention == "next_close":
        E = T.shift(1).fillna(0.0)
    elif convention != "next_open":
        raise ValueError(convention)

    if convention in ("same_close", "next_close"):
        gross = (E.shift(1) * r).sum(axis=1)
        trade = E - E.shift(1).fillna(0.0) * (1 + r)
        costs = _trade_cost(trade, vol, adv, capital)
        spread, impact = costs["spread"], costs["impact"]
        held = E
    else:
        # traded at the open of t: old weights earn the overnight move, new ones the session
        old, new = T.shift(2).fillna(0.0), T.shift(1).fillna(0.0)
        gross = (old * overnight).sum(axis=1) + (new * intraday).sum(axis=1)
        trade = new - old * (1 + overnight)
        costs = _trade_cost(trade, vol.shift(1), adv.shift(1), capital)
        spread, impact = costs["spread"], costs["impact"]
        held = new
    stocks = [c for c in cols if c != "SPY"]
    borrow = (
        held[stocks].clip(upper=0).abs().sum(axis=1) * CONFIG["costs"]["borrow_bps_per_year"] / 1e4 / PERIODS
    )
    out = pd.DataFrame(
        {
            "gross": gross,
            "spread_stock": spread[stocks].sum(axis=1),
            "spread_hedge": spread.drop(columns=stocks).sum(axis=1),
            "impact": impact.sum(axis=1),
            "borrow": borrow,
            "turnover_stock": trade[stocks].abs().sum(axis=1),
            "n_long": (held[stocks] > 0).sum(axis=1),
            "n_short": (held[stocks] < 0).sum(axis=1),
        }
    )
    out["net"] = out["gross"] - out["spread_stock"] - out["spread_hedge"] - out["impact"] - out["borrow"]
    # P&L runs from the session after the first decision to the last decision session
    after = sessions[sessions > days[0]]
    return out.loc[after[0] : days[-1]] if len(after) else out.iloc[0:0]


def _sharpe(x: pd.Series) -> float | None:
    sd = x.std(ddof=1)
    return float(x.mean() / sd * np.sqrt(PERIODS)) if sd and sd > 0 else None


def measures(d: pd.DataFrame, spy: pd.Series) -> dict:
    net, gross = d["net"], d["gross"]
    nw = ev.nw_mean(net, 5)
    other = d["spread_hedge"] + d["impact"] + d["borrow"]
    to = d["turnover_stock"].mean()
    be = (gross.mean() - other.mean()) / to * 1e4 if to > 0 else None
    by_year = {int(y): _sharpe(g) for y, g in net.groupby(net.index.year) if len(g) >= 60}
    return {
        "days": len(d),
        "first": str(d.index.min().date()) if len(d) else None,
        "last": str(d.index.max().date()) if len(d) else None,
        "gross_annual": float(gross.mean() * PERIODS),
        "net_annual": float(net.mean() * PERIODS),
        "vol_annual": float(net.std(ddof=1) * np.sqrt(PERIODS)),
        "gross_sharpe": _sharpe(gross),
        "net_sharpe": _sharpe(net),
        "net_nw_t": nw["t"],
        "turnover_stock_annual": float(to * PERIODS),
        "spread_drag_annual": float((d["spread_stock"] + d["spread_hedge"]).mean() * PERIODS),
        "impact_drag_annual": float(d["impact"].mean() * PERIODS),
        "borrow_drag_annual": float(d["borrow"].mean() * PERIODS),
        "breakeven_half_spread_bps": None if be is None else float(be),
        "avg_long": float(d["n_long"].mean()),
        "avg_short": float(d["n_short"].mean()),
        "net_sharpe_by_year": by_year,
        "corr_with_spy": float(net.corr(spy.reindex(net.index))),
    }


def run(panel, start: pd.Timestamp, end: pd.Timestamp, capital: float) -> dict:
    tw = target_weights(panel, start, end)
    spy = panel.close["SPY"].pct_change(fill_method=None)
    res = {c: measures(simulate(panel, tw["weights"], c, capital), spy) for c in CONVENTIONS}
    sc = tw["scores"]
    g0 = res["same_close"]["gross_annual"]
    res_all = {
        "conventions": res,
        "scored_per_day_median": float(sc.notna().sum(axis=1).median()),
        "delay_survival_gross": None if not g0 else res["next_close"]["gross_annual"] / g0,
    }
    viable = any((res[c]["net_sharpe"] or -1e9) >= VIABLE_SHARPE for c in DECIDING)
    res_all["reading"] = "viable" if viable else "not viable at our costs"
    return res_all


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=None)
    ap.add_argument("--data-root", default=str(DEFAULT_ROOT))
    ap.add_argument("--ledger", default=str(ROOT / ledger.DEFAULT_LEDGER))
    ap.add_argument("--report-dir", default=str(ROOT / "reports" / "e_rr"))
    ap.add_argument("--skip-git-check", action="store_true", help="tests only")
    a = ap.parse_args(argv)
    if not a.skip_git_check and not prereg_committed():
        print(f"{PREREG} must be committed and unchanged before the pilot runs.")
        return 2

    config = json.loads(json.dumps(CONFIG))
    if a.snapshot:
        config["data"]["snapshot"] = a.snapshot
    manifest, ds = load_snapshot(resolve_snapshot(config["data"]["snapshot"], Path(a.data_root)))
    start, end = pd.Timestamp(config["data"]["start"]), pd.Timestamp(config["data"]["end"])
    mu = config["membership_universe"]
    bars = ds["bars"]
    bars = bars[pd.to_datetime(bars["session"]) <= end]
    panel = build_member_panel(
        bars,
        ds["membership"],
        start=start,
        end=end,
        extra_symbols=mu["extra_symbols"],
        mode=mu["mode"],
        min_history=mu["min_history"],
        history_slack=mu["history_slack"],
        gap_sessions=mu["gap_sessions"],
    )
    data_end = panel.close_raw.index.max()
    ledger_paths = [Path(a.ledger), Path(a.ledger).parent / "shards"]
    locked_period.check(config, data_end, ledger_paths, ROOT)

    print(f"snapshot {manifest['snapshot_id']}: scoring {start.date()} to {data_end.date()} ...")
    res = run(panel, start, end, float(config["initial_cash"]))
    git = ledger.git_info(ROOT)
    trials = {}
    for conv in CONVENTIONS:
        cfg = {**config, "name": f"{config['name']}__{conv}", "fill": conv}
        m = res["conventions"][conv]
        record = {
            "hypothesis": "E-RR",
            "experiment": cfg["name"],
            "purpose": cfg["purpose"],
            "role": "reference" if conv == "same_close" else "pilot",
            "config": cfg,
            "config_hash": ledger.config_hash(cfg),
            "experiment_hash": ledger.experiment_hash(cfg),
            "data_snapshot": manifest["snapshot_id"],
            "window": {"first_decision": m["first"], "end": m["last"]},
            "git": git,
            "locked": None,
            "results": {
                k: m[k]
                for k in ("net_sharpe", "gross_sharpe", "net_annual", "net_nw_t", "turnover_stock_annual")
            },
        }
        entry = ledger.append_trial(record, Path(a.ledger))
        trials[conv] = entry["trial_id"]
    res["trials"] = trials
    res["data_snapshot"] = manifest["snapshot_id"]
    res["generated_at"] = datetime.now(UTC).isoformat()
    res["synthetic"] = bool((bars.get("source") == "synthetic").any()) if "source" in bars else False
    rep = Path(a.report_dir)
    rep.mkdir(parents=True, exist_ok=True)
    out = rep / f"rr_pilot__{manifest['snapshot_id']}.json"
    out.write_text(json.dumps(res, indent=1, default=str))

    print(f"median stocks scored per day {res['scored_per_day_median']:.0f}")
    print("convention | gross Sharpe | net Sharpe (NW t) | net/yr | turnover/yr | break-even half-spread")
    for conv in CONVENTIONS:
        m = res["conventions"][conv]
        print(
            f"  {trials[conv]} {conv:<11} {m['gross_sharpe'] or 0:+.2f} | {m['net_sharpe'] or 0:+.2f} "
            f"({m['net_nw_t'] or 0:+.2f}) | {m['net_annual']:+.2%} | {m['turnover_stock_annual']:.0f}x | "
            f"{m['breakeven_half_spread_bps'] or 0:.1f} bps"
        )
        by_year = {k: round(v, 2) if v else v for k, v in m["net_sharpe_by_year"].items()}
        print(f"      net Sharpe by year {json.dumps(by_year)}")
    print(f"gross kept after one session of delay: {res['delay_survival_gross']}")
    print(f"reading: {res['reading']}")
    print(f"wrote reports/e_rr/{out.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
