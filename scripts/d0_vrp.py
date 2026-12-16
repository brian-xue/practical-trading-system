"""Track D-0: Cboe data and the refined VRP tests (plan rev 4; docs/prereg/D0_VRP.md).

Two steps, both on Brian's Mac (Cboe and Tiingo are reachable only there):

  uv run python scripts/d0_vrp.py download
      Cboe VIX, VIX9D, VIX3M, VVIX, SKEW and put/call files (free CSVs), the whole SPY
      history from Tiingo (TIINGO_API_KEY in .env), and the bars and Ken French factors of
      the newest etf_daily_tiingo_v1 snapshot, written as one local snapshot (etf_cboe_v1).
      Writes reports/d0/cboe_quality__<snapshot>.json (dates and counts only).

  uv run python scripts/d0_vrp.py run [--no-log]
      The 14 pre-registered trials (configs/experiments/d0_vrp.yaml), each logged to the
      ledger, then the predictive regressions, incremental tests, overlay economics and
      equivalence tests. Writes reports/d0/vrp__<snapshot>.json (statistics only).

Discovery window only (decisions 2008-2021); the locked check refuses later data.
Read-only data; nothing is ordered, bought or traded.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import UTC, date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np
import pandas as pd
import requests
from _env import deep_merge, load_env, read_yaml, redact

from pts import evaluate as ev
from pts.data import cboe
from pts.data.checks import expected_sessions
from pts.data.retry import call_with_retry
from pts.data.store import DEFAULT_ROOT, load_snapshot, resolve_snapshot, write_snapshot
from pts.experiment import run
from pts.strategies import trend, vrp

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "cboe"
OUT = ROOT / "reports" / "d0"
CONFIG = ROOT / "configs" / "experiments" / "d0_vrp.yaml"
MARGIN = 0.0025  # pre-registered: 0.25% a month
OOS_MIN = 60  # months before the first out-of-sample forecast


# ----------------------------------------------------------------------------- download


def _get_text(url: str, name: str) -> str:
    path = RAW / name
    if path.exists() and (datetime.now(UTC).timestamp() - path.stat().st_mtime) < 12 * 3600:
        return path.read_text()

    def op() -> str:
        r = requests.get(url, timeout=60, headers={"User-Agent": "pts-research/1.0"})
        r.raise_for_status()
        return r.text

    text = call_with_retry(op)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return text


def download(args) -> int:
    from pts.data.tiingo import fetch_daily_bars_tiingo

    load_env()
    token = os.getenv("TIINGO_API_KEY")
    if not token:
        print("Set TIINGO_API_KEY in .env (free Tiingo account token).")
        return 2
    manifest, ds = load_snapshot(resolve_snapshot(args.etf_snapshot))
    indices, failures = [], []
    for sym in cboe.INDICES:
        try:
            indices.append(cboe.parse_index(_get_text(cboe.INDEX_URL.format(sym=sym), f"{sym}.csv"), sym))
        except Exception as exc:
            failures.append(f"{sym}: {type(exc).__name__}: {redact(str(exc))[:120]}")
    pcs = []
    for kind, name in cboe.PUT_CALL.items():
        try:
            pcs.append(
                cboe.parse_put_call(_get_text(cboe.PUT_CALL_URL.format(name=name), f"{name}.csv"), kind)
            )
        except Exception as exc:
            failures.append(f"put/call {kind}: {type(exc).__name__}: {redact(str(exc))[:120]}")
    if not indices:
        print("no Cboe index file could be read:", failures)
        return 1
    cboe_indices = pd.concat(indices, ignore_index=True)
    put_call = (
        pd.concat(pcs, ignore_index=True)
        if pcs
        else pd.DataFrame(columns=["session", "kind", "calls", "puts", "total", "ratio"])
    )
    end = ds["bars"]["session"].max().date()
    spy = fetch_daily_bars_tiingo(["SPY"], date(1993, 1, 29), end, token, fetched_at=datetime.now(UTC))
    datasets = {
        "bars": ds["bars"],
        "spy_history": spy,
        "cboe_indices": cboe_indices,
        "cboe_put_call": put_call,
    }
    if "factors" in ds:
        datasets["factors"] = ds["factors"]
    path = write_snapshot(
        datasets,
        {
            "name": "etf_cboe_v1",
            "source": "bars and factors from " + manifest["snapshot_id"] + "; SPY history from Tiingo; "
            "Cboe daily index and put/call files",
            "feed_used": manifest.get("feed_used") or "tiingo_eod",
            "terms": "Cboe site terms and Tiingo free account: personal, non-commercial use; never committed",
            "download_failures": failures,
        },
    )
    snap = path.name
    sessions = expected_sessions(pd.Timestamp("1990-01-01"), pd.Timestamp(end))
    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_snapshot": snap,
        "etf_snapshot": manifest["snapshot_id"],
        "failures": failures,
        "indices": cboe.quality(cboe_indices, sessions),
        "put_call": cboe.quality(put_call, sessions, key="kind") if len(put_call) else {},
        "spy_history": {
            "first": str(spy["session"].min().date()),
            "last": str(spy["session"].max().date()),
            "rows": len(spy),
        },
        "vix_close_range": [
            float(cboe_indices.loc[cboe_indices.symbol == "VIX", "close"].min()),
            float(cboe_indices.loc[cboe_indices.symbol == "VIX", "close"].max()),
        ]
        if (cboe_indices.symbol == "VIX").any()
        else None,
    }
    OUT.mkdir(parents=True, exist_ok=True)
    out = OUT / f"cboe_quality__{snap}.json"
    out.write_text(json.dumps(report, indent=1))
    print(json.dumps({k: report[k] for k in ("data_snapshot", "failures", "indices", "put_call")}, indent=1))
    print(f"snapshot {snap}; wrote {out.relative_to(ROOT)}")
    return 0


# ----------------------------------------------------------------------------- configs


def expand(cfg_path: Path = CONFIG) -> list[dict]:
    cfg = read_yaml(cfg_path)
    base = deep_merge(read_yaml(ROOT / cfg["base"]), cfg.get("common", {}))
    base.pop("benchmarks", None)
    out = []
    for sname, sleeve in cfg["sleeves"].items():
        arms = [("none", None)] + [(s, h) for h in cfg["horizons"] for s in cfg["signals"]]
        for sig, h in arms:
            c = json.loads(json.dumps(base))
            c["universe"] = sleeve["universe"]
            c["strategy"] = json.loads(json.dumps(sleeve["strategy"]))
            c["strategy"]["params"].update(cfg.get("fixed_params", {}))
            c["strategy"]["params"].update({"signal": sig, "horizon_months": h or 1})
            c["name"] = f"{cfg['name']}__{sname}__{sig}" + (f"_h{h}" if h else "")
            c["d0"] = {"sleeve": sname, "signal": sig, "horizon_months": h}
            out.append(c)
    return out


# ----------------------------------------------------------------------------- statistics


def monthly(equity: pd.Series) -> pd.Series:
    m = equity.resample("ME").last()
    return m.pct_change().dropna()


def ols_nw(y: pd.Series, X: pd.DataFrame, lag: int) -> dict:
    fa = ev.factor_alpha(y, X, lag=lag, periods_per_year=12)
    return {"betas": fa["betas"], "t": fa["beta_t"], "r2": fa["r2"], "n": fa["n"], "lag": lag}


def oos_r2(y: pd.Series, x: pd.Series, h: int, start: pd.Timestamp, min_obs: int = OOS_MIN) -> dict:
    """Campbell-Thompson out-of-sample R² of an expanding regression of y(t->t+h) on x(t)
    against the expanding mean, using only pairs whose target was known at the forecast date."""
    df = pd.concat([y.rename("y"), x.rename("x")], axis=1, sort=True).dropna()
    errs_m, errs_x = [], []
    for i in range(len(df)):
        train = df.iloc[: max(i - h + 1, 0)]
        if len(train) < min_obs or df.index[i] < start:
            continue
        b = np.polyfit(train["x"], train["y"], 1)
        f_x = b[0] * df["x"].iloc[i] + b[1]
        f_m = train["y"].mean()
        errs_x.append((df["y"].iloc[i] - f_x) ** 2)
        errs_m.append((df["y"].iloc[i] - f_m) ** 2)
    if not errs_m:
        return {"r2_oos": None, "n": 0}
    return {"r2_oos": float(1 - np.sum(errs_x) / np.sum(errs_m)), "n": len(errs_m)}


def predictive(spy_excess_m: pd.Series, sig: pd.DataFrame, h: int, start: pd.Timestamp) -> dict:
    """Next-h-month SPY excess return on each signal (signal at month end t, return t+1..t+h)."""
    fwd = (1 + spy_excess_m).rolling(h).apply(np.prod, raw=True).shift(-h) - 1
    fwd = fwd.rename("fwd")
    s = sig.copy()
    s.index = s.index.to_period("M").to_timestamp("M")
    f = fwd.copy()
    f.index = f.index.to_period("M").to_timestamp("M")
    out = {}
    window = lambda x: x[x.index >= start]  # noqa: E731
    for name in ("vrp_har", "vrp_trailing", "har_vol"):
        z = (s[name] - s[name].mean()) / s[name].std()
        out[name] = {
            "in_sample": ols_nw(window(f), window(z).to_frame(name), lag=h),
            "out_of_sample": oos_r2(f, s[name], h, start),
        }
    zs = (s - s.mean()) / s.std()
    out["incremental_vs_har"] = ols_nw(window(f), window(zs[["vrp_har", "har_var"]]), lag=h)
    out["incremental_vs_trailing"] = ols_nw(window(f), window(zs[["vrp_har", "vrp_trailing"]]), lag=h)
    return out


def arm_stats(r: pd.Series, rf: pd.Series) -> dict:
    x = (r - rf.reindex(r.index).fillna(0.0)).dropna()
    eq = (1 + r).cumprod()
    return {
        "months": len(r),
        "mean_ann": float(r.mean() * 12),
        "vol_ann": float(r.std() * np.sqrt(12)),
        "sharpe": float(x.mean() / x.std() * np.sqrt(12)) if x.std() > 0 else None,
        "max_drawdown": float((eq / eq.cummax() - 1).min()),
    }


def compare(a: pd.Series, b: pd.Series, rf: pd.Series) -> dict:
    """Alpha of a on b (monthly excess returns), and a TOST on a minus b with b scaled to a's vol."""
    ra, rb = (s - rf.reindex(s.index).fillna(0.0) for s in (a, b))
    df = pd.concat([ra.rename("a"), rb.rename("b")], axis=1).dropna()
    fa = ev.factor_alpha(df["a"], df[["b"]], periods_per_year=12)
    scaled = df["b"] * (df["a"].std() / df["b"].std()) if df["b"].std() > 0 else df["b"]
    return {
        "alpha_ann": fa["alpha_ann"],
        "alpha_t": fa["alpha_t"],
        "beta": fa["betas"]["b"],
        "tost_vol_matched": ev.tost(df["a"] - scaled, MARGIN),
    }


def reading(res: dict) -> str:
    a = (res["vs_unmodified"]["alpha_t"] or 0) >= 2
    b_har = (res["vs_controls"]["har_vol"]["alpha_t"] or 0) >= 2
    b_tr = (res["vs_controls"]["vrp_trailing"]["alpha_t"] or 0) >= 2
    c = (res["incremental_t"] or 0) >= 2
    if a and b_har and b_tr and c:
        return "adds information (discovery evidence only)"
    if a and not b_har:
        return "improves the sleeve, but no more than HAR sizing: no gain from options data"
    if all(res["vs_controls"][k]["tost_vol_matched"].get("equivalent") for k in ("har_vol", "vrp_trailing")):
        return "equivalent to the controls at the 0.25%/month margin"
    return "no evidence that implied volatility adds information"


def run_all(args) -> int:
    configs = expand(Path(args.config))
    if args.snapshot:
        for c in configs:
            c["data"]["snapshot"] = args.snapshot
    data_root = Path(args.data_root)
    manifest, ds = load_snapshot(resolve_snapshot(configs[0]["data"]["snapshot"], data_root))
    datasets = {**ds, "_manifest": manifest}
    snap = manifest["snapshot_id"]
    rets, recs = {}, {}
    for c in configs:
        rec = run(c, datasets=datasets, log=not args.no_log, keep_curves=True)
        key = (c["d0"]["sleeve"], c["d0"]["signal"], c["d0"]["horizon_months"])
        rets[key] = monthly(rec["_curves"]["strategy"])
        recs[key] = rec
        s = rec["results"]["strategy"]
        print(
            f"{rec.get('trial_id', '(not logged)'):>10}  {c['name']:<40} sharpe {s.get('sharpe')}", flush=True
        )

    rf_d = ds["factors"].set_index("session")["rf"] if "factors" in ds else None
    rf = (1 + rf_d).resample("ME").prod() - 1 if rf_d is not None else pd.Series(dtype=float)
    first = pd.Timestamp(configs[0]["data"]["first_decision"])
    end = pd.Timestamp(configs[0]["data"]["end"])

    spy = vrp.spy_close(ds["spy_history"])
    spy = spy[spy.index <= end]
    spy_m = spy.resample("ME").last().pct_change().dropna()
    spy_ex = spy_m - rf.reindex(spy_m.index).fillna(0.0)
    month_ends = trend.rebalance_dates(spy.index, "ME")

    report = {
        "generated_at": datetime.now(UTC).isoformat(),
        "data_snapshot": snap,
        "prereg": "docs/prereg/D0_VRP.md",
        "window": {"first_decision": str(first.date()), "end": str(end.date())},
        "trials": {
            "/".join(str(x) for x in k): {"trial_id": r.get("trial_id"), "name": r["experiment"]}
            for k, r in recs.items()
        },
        "predictive": {},
        "signal_summary": {},
        "overlays": {},
    }
    common: dict[int, pd.Timestamp] = {}
    for h in (1, 3):
        sig = vrp.signals(spy, ds["cboe_indices"], month_ends, h)
        report["signal_summary"][f"h{h}"] = {
            "first_month": str(sig["vrp_har"].first_valid_index().date())
            if sig["vrp_har"].notna().any()
            else None,
            "corr": sig[["vrp_har", "vrp_trailing", "har_vol"]].corr().round(3).to_dict(),
            "share_negative_vrp_har": float((sig["vrp_har"] < 0).mean()),
        }
        report["predictive"][f"h{h}"] = predictive(spy_ex, sig, h, first)
        defined = [
            vrp.exposure(sig[k], h).first_valid_index() for k in ("vrp_har", "vrp_trailing", "har_vol")
        ]
        common[h] = max([first, *[d for d in defined if d is not None]])

    for sleeve in ("equity", "crisis"):
        base = rets[(sleeve, "none", None)]
        base = base[base.index > first]
        out = {"unmodified": arm_stats(base, rf)}
        for h in (1, 3):
            arms = {s: rets[(sleeve, s, h)] for s in ("vrp_har", "vrp_trailing", "har_vol")}
            arms = {k: v[v.index > common[h]] for k, v in arms.items()}
            base_h = base[base.index > common[h]]
            res = {
                "stats": {k: arm_stats(v, rf) for k, v in arms.items()},
                "costs": {
                    k: {
                        "cost_drag_ann": recs[(sleeve, k, h)]["results"]["strategy"].get("cost_drag_ann"),
                        "turnover_ann_one_way": recs[(sleeve, k, h)]["results"]["strategy"].get(
                            "turnover_ann_one_way"
                        ),
                    }
                    for k in arms
                },
                "window_start": str(common[h].date()),
                "unmodified_same_window": arm_stats(base_h, rf),
                "vs_unmodified": compare(arms["vrp_har"], base_h, rf),
                "controls_vs_unmodified": {
                    k: compare(arms[k], base_h, rf) for k in ("vrp_trailing", "har_vol")
                },
                "vs_controls": {
                    k: compare(arms["vrp_har"], arms[k], rf) for k in ("vrp_trailing", "har_vol")
                },
            }
            inc = report["predictive"][f"h{h}"]
            res["incremental_t"] = min(
                inc["incremental_vs_har"]["t"]["vrp_har"], inc["incremental_vs_trailing"]["t"]["vrp_har"]
            )
            res["reading"] = reading(res)
            out[f"h{h}"] = res
        report["overlays"][sleeve] = out

    out_dir = Path(args.report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"vrp__{snap}.json"
    path.write_text(json.dumps(report, indent=1, default=str))
    for sleeve, o in report["overlays"].items():
        for h in ("h1", "h3"):
            r = o[h]
            print(
                f"{sleeve:<7}{h}: alpha t vs sleeve {r['vs_unmodified']['alpha_t']:.2f}, "
                f"vs HAR {r['vs_controls']['har_vol']['alpha_t']:.2f}, "
                f"vs trailing {r['vs_controls']['vrp_trailing']['alpha_t']:.2f}, "
                f"incremental t {r['incremental_t']:.2f} -> {r['reading']}"
            )
    for h in ("h1", "h3"):
        p = report["predictive"][h]
        print(
            f"SPY {h}: vrp_har t {p['vrp_har']['in_sample']['t']['vrp_har']:.2f} "
            f"(OOS R2 {p['vrp_har']['out_of_sample']['r2_oos']}), trailing t "
            f"{p['vrp_trailing']['in_sample']['t']['vrp_trailing']:.2f}, "
            f"har t {p['har_vol']['in_sample']['t']['har_vol']:.2f}"
        )
    print(f"wrote reports/d0/{path.name}")
    return 0


def _quarter_samples(f: pd.Series, z: pd.DataFrame, h: int) -> list[tuple[pd.Series, pd.DataFrame]]:
    """The h non-overlapping samples of an h-month regression, one per starting month."""
    idx = f.dropna().index.intersection(z.dropna().index)
    return [(f.loc[idx[k::h]], z.loc[idx[k::h]]) for k in range(h)]


def diagnose(args) -> int:
    """Post-hoc robustness of the 3-month predictive regression (not pre-registered, no trials):
    non-overlapping samples, forecasts made in 2020 left out, and each year left out in turn.
    The pre-registered D-0 reading is unchanged by anything here."""
    cfg = expand(Path(args.config))[0]
    data_root = Path(args.data_root)
    manifest, ds = load_snapshot(resolve_snapshot(args.snapshot or cfg["data"]["snapshot"], data_root))
    snap = manifest["snapshot_id"]
    first = pd.Timestamp(cfg["data"]["first_decision"])
    end = pd.Timestamp(cfg["data"]["end"])
    rf_d = ds["factors"].set_index("session")["rf"]
    rf = (1 + rf_d).resample("ME").prod() - 1
    spy = vrp.spy_close(ds["spy_history"])
    spy = spy[spy.index <= end]
    spy_m = spy.resample("ME").last().pct_change().dropna()
    spy_ex = spy_m - rf.reindex(spy_m.index).fillna(0.0)
    month_ends = trend.rebalance_dates(spy.index, "ME")
    out: dict = {"post_hoc": True, "data_snapshot": snap, "prereg_reading_unchanged": True}
    for h in (1, 3):
        sig = vrp.signals(spy, ds["cboe_indices"], month_ends, h)
        sig.index = sig.index.to_period("M").to_timestamp("M")
        fwd = (1 + spy_ex).rolling(h).apply(np.prod, raw=True).shift(-h) - 1
        fwd.index = fwd.index.to_period("M").to_timestamp("M")
        fwd = fwd[fwd.index >= first]
        zs = (sig - sig.mean()) / sig.std()
        res: dict = {}
        for label, cols in (("vrp_har", ["vrp_har"]), ("vrp_har_with_har_var", ["vrp_har", "har_var"])):
            X = zs[cols][zs.index >= first]
            res[label] = {
                "overlapping": ols_nw(fwd, X, lag=h),
                "non_overlapping": [ols_nw(y, x, lag=1) for y, x in _quarter_samples(fwd, X, h)],
                "without_2020_forecasts": ols_nw(fwd[fwd.index.year != 2020], X[X.index.year != 2020], lag=h),
            }
            years = sorted(set(X.dropna().index.year))
            loo = {
                str(y): ols_nw(fwd[fwd.index.year != y], X[X.index.year != y], lag=h)["t"]["vrp_har"]
                for y in years
            }
            res[label]["leave_one_year_out_t"] = {
                "min": float(min(loo.values())),
                "min_year": min(loo, key=loo.get),
                "max": float(max(loo.values())),
            }
        out[f"h{h}"] = res
        for label, r in res.items():
            no = ", ".join(f"{x['t']['vrp_har']:.2f}" for x in r["non_overlapping"])
            print(
                f"h{h} {label:<22} overlapping t {r['overlapping']['t']['vrp_har']:.2f} | "
                f"non-overlapping t [{no}] | without 2020 t "
                f"{r['without_2020_forecasts']['t']['vrp_har']:.2f} | leave-one-year-out t "
                f"{r['leave_one_year_out_t']['min']:.2f} ({r['leave_one_year_out_t']['min_year']}) "
                f"to {r['leave_one_year_out_t']['max']:.2f}"
            )
    out_dir = Path(args.report_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"vrp_diagnostic__{snap}.json"
    path.write_text(json.dumps(out, indent=1, default=str))
    print(f"wrote reports/d0/{path.name}")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download")
    d.add_argument("--etf-snapshot", default="latest:etf_daily_tiingo_v1")
    r = sub.add_parser("run")
    r.add_argument("--config", default=str(CONFIG))
    r.add_argument("--snapshot", default=None)
    r.add_argument("--data-root", default=str(DEFAULT_ROOT))
    r.add_argument("--no-log", action="store_true")
    r.add_argument("--report-dir", default=str(OUT))
    g = sub.add_parser("diagnose", help="post-hoc robustness of the predictive regressions")
    g.add_argument("--config", default=str(CONFIG))
    g.add_argument("--snapshot", default=None)
    g.add_argument("--data-root", default=str(DEFAULT_ROOT))
    g.add_argument("--report-dir", default=str(OUT))
    a = ap.parse_args(argv)
    return {"download": download, "run": run_all, "diagnose": diagnose}[a.cmd](a)


if __name__ == "__main__":
    raise SystemExit(main())
