"""H-7 validity checks (not trials; nothing goes in the ledger). Run before the experiment:
the price-identity audit writes the list of stocks the experiment leaves out.

1. Identity audit: every one-day move over 50% in a universe stock's prices is compared with
   the unadjusted price SEC fails-to-deliver files give for that stock's CUSIP on either
   side (src/pts/data/splice_audit.py). Stocks with a move the fails prices contradict are
   written to reports/h7/excluded_keys__<snapshot>.json. Pass: < 5% of universe stocks.
2. Coverage: median eligible Russell 2000 names per month >= 1,200.
3. Momentum check: our top-minus-bottom-quintile 12-1 momentum return correlates >= 0.5
   monthly with Ken French UMD.
4. Shuffled-label control: the gbm model, refitted walk-forward on labels shuffled within
   each month, shows no skill (|t| of mean monthly rank IC < 2).
5. Diagnostics (secondary outcomes): gbm and single-feature out-of-sample rank ICs.

Usage:  python scripts/h7_checks.py [--snapshot ID]
Needs the fails-to-deliver files download_smallcap.py cached in data/raw/holdings/ftd/.
Writes reports/h7/checks__<snapshot>.json and reports/h7/excluded_keys__<snapshot>.json
(statistics and tickers only; no prices).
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
from h6_checks import _round, ic_summary, shuffled, top_quintile_excess

from pts.data.fund_holdings import parse_ftd
from pts.data.panel import build_member_panel
from pts.data.splice_audit import classify_jumps, find_jumps
from pts.data.store import load_snapshot, resolve_snapshot
from pts.ml.features import build_dataset
from pts.ml.walkforward import information_coefficients, mean_t, walk_forward_predict
from pts.strategies.cross_section import _decision_dates, long_short_spread, momentum_scores

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs" / "experiments" / "h7_base.yaml"
VARIANTS = ROOT / "configs" / "experiments" / "h7_small_cap.yaml"
FTD_DIR = ROOT / "data" / "raw" / "holdings" / "ftd"
MAX_SUSPECT_SHARE = 0.05
MIN_MEDIAN_NAMES = 1200
UMD_MIN_CORRELATION = 0.5
SHUFFLE_MAX_ABS_T = 2.0


def classify_universe_jumps(
    ds: dict, start: pd.Timestamp, ftd_dir: Path = FTD_DIR
) -> tuple[pd.DataFrame, list]:
    """Every one-day move over 50% in a universe stock, with its identity-audit status."""
    universe = sorted(set().union(*(set(v["symbol"]) for k, v in ds.items() if k.startswith("membership_"))))
    bars = ds["bars"][ds["bars"]["symbol"].isin(universe)]
    close = bars.pivot(index="session", columns="symbol", values="close").sort_index()
    close = close.loc[start - pd.Timedelta(days=400) :]
    files = sorted(Path(ftd_dir).glob("cnsfails*.zip"))
    if not files:
        raise SystemExit("no fails-to-deliver files in data/raw/holdings/ftd; run download_smallcap.py")
    ftd = pd.concat([parse_ftd(f.read_bytes()) for f in files], ignore_index=True)
    ck = ds["holdings"][["cusip", "key"]].dropna().drop_duplicates()
    jumps = find_jumps(close, 0.5)
    return classify_jumps(jumps, close, ftd, ck), universe


def audit(ds: dict, start: pd.Timestamp, ftd_dir: Path = FTD_DIR) -> tuple[dict, list[str]]:
    cls, universe = classify_universe_jumps(ds, start, ftd_dir)
    suspect = cls[cls["status"] == "suspect"]
    exclude = sorted(set(suspect["key"]))
    big_unverified = cls[(cls["status"] == "unverified") & (cls["logret"].abs() > 1.0)]
    rep = {
        "universe_stocks": len(universe),
        "ftd_files": len(list(Path(ftd_dir).glob("cnsfails*.zip"))),
        "jumps_over_50pct": len(cls),
        "by_status": {k: int(v) for k, v in cls["status"].value_counts().items()},
        "unverified_over_100pct_log": len(big_unverified),
        "excluded_stocks": len(exclude),
        "excluded_share": round(len(exclude) / len(universe), 4) if universe else None,
        "threshold": MAX_SUSPECT_SHARE,
        "pass": bool(universe and len(exclude) / len(universe) < MAX_SUSPECT_SHARE),
        "suspect_examples": [
            {
                "key": r["key"],
                "session": str(r["session"].date()),
                "bars_logret": round(r["bars_logret"], 3),
                "fails_logret": round(r["ftd_logret"], 3),
            }
            for r in suspect.sort_values("session").head(80).to_dict("records")
        ],
    }
    return rep, exclude


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", default=None)
    ap.add_argument("--ftd-dir", default=str(FTD_DIR), help="cached fails-to-deliver zips")
    args = ap.parse_args()
    base = read_yaml(BASE)
    variants = read_yaml(VARIANTS)["variants"]
    snap_path = resolve_snapshot(args.snapshot or base["data"]["snapshot"])
    manifest, ds = load_snapshot(snap_path)
    snap = manifest["snapshot_id"]
    start = pd.Timestamp(base["data"]["start"])
    out = ROOT / "reports" / "h7"
    out.mkdir(parents=True, exist_ok=True)
    report: dict = {"data_snapshot": snap}

    print("1/4 price-identity audit ...")
    report["identity"], exclude = audit(ds, start, Path(args.ftd_dir))
    excl_path = out / f"excluded_keys__{snap}.json"
    excl_path.write_text(
        json.dumps(
            {"snapshot": snap, "rule": "suspect in h7_checks identity audit", "exclude": exclude}, indent=1
        )
    )
    print(f"   {json.dumps({k: v for k, v in report['identity'].items() if k != 'suspect_examples'})}")

    rule = base["membership_universe"]
    spells = ds[rule["dataset"]]
    spells = spells[~spells["symbol"].isin(set(exclude))]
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
    print("2/4 coverage and momentum check ...")
    dates = _decision_dates(panel.eligible, "ME")
    n = panel.eligible.loc[dates].sum(axis=1)
    report["coverage"] = {
        "months": len(n),
        "median_names": float(n.median()),
        "min_names": int(n.min()),
        "by_year_median": {str(y): float(v) for y, v in n.groupby(n.index.year).median().items()},
        "threshold": MIN_MEDIAN_NAMES,
        "pass": bool(n.median() >= MIN_MEDIAN_NAMES),
    }
    first = pd.Timestamp(base["data"]["first_decision"])
    spread = long_short_spread(panel.close, momentum_scores(panel.close, 252, 21), panel.eligible, q=0.2)
    spread = spread[spread.index > first]
    mom = ds["momentum_factor"].set_index("session")["mom"]
    monthly = (1 + mom).groupby(mom.index.to_period("M")).prod() - 1
    ours = pd.Series(spread.to_numpy(), index=spread.index.to_period("M"))
    both = pd.concat([ours, monthly], axis=1, keys=["ours", "umd"]).dropna()
    corr = float(both["ours"].corr(both["umd"])) if len(both) > 2 else float("nan")
    report["momentum_vs_ken_french_umd"] = {
        "months": len(both),
        "correlation": corr,
        "threshold": UMD_MIN_CORRELATION,
        "pass": bool(corr >= UMD_MIN_CORRELATION),
        "ours_mean_monthly": float(both["ours"].mean()),
        "umd_mean_monthly": float(both["umd"].mean()),
    }

    print("3/4 shuffled-label control and model diagnostics ...")
    p = variants["ml_gbm"]["strategy"]["params"]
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
    first_oos = pd.Timestamp(p["first_oos"])
    oos = data[data.index.get_level_values("date") >= first_oos]
    wf = dict(first_oos=first_oos, min_train_periods=int(p["min_train_periods"]), refit=p["refit"])
    sh = walk_forward_predict(shuffled(data), feats, model="gbm", model_params=p.get("model_params"), **wf)
    sh_ic = mean_t(information_coefficients(oos, sh))
    report["shuffled_control"] = {
        **sh_ic,
        "threshold_abs_t": SHUFFLE_MAX_ABS_T,
        "pass": bool(sh_ic["t"] is not None and abs(sh_ic["t"]) < SHUFFLE_MAX_ABS_T),
    }
    pred = walk_forward_predict(data, feats, model="gbm", model_params=p.get("model_params"), **wf)
    report["ml_gbm_diagnostics"] = {
        "ic": ic_summary(oos, pred),
        "top_quintile_excess_gross": top_quintile_excess(oos, pred),
        "fits": pred.attrs["fits"],
        "single_feature_ic_oos": {f: mean_t(information_coefficients(oos, oos[f])) for f in feats},
        "single_feature_ic_all": {f: mean_t(information_coefficients(data, data[f])) for f in feats},
    }

    checks = ("identity", "coverage", "momentum_vs_ken_french_umd", "shuffled_control")
    report["all_pass"] = all(report[c]["pass"] for c in checks)
    path = out / f"checks__{snap}.json"
    path.write_text(json.dumps(_round(report), indent=2, default=str))
    print("4/4 summary")
    idn = report["identity"]
    print(
        f"identity: {idn['jumps_over_50pct']} moves over 50% {idn['by_status']}; "
        f"excluded {idn['excluded_stocks']} of {idn['universe_stocks']} stocks "
        f"({'PASS' if idn['pass'] else 'FAIL'})"
    )
    c = report["coverage"]
    print(
        f"coverage: median {c['median_names']:.0f} names/month, min {c['min_names']} "
        f"({'PASS' if c['pass'] else 'FAIL'})"
    )
    u = report["momentum_vs_ken_french_umd"]
    print(
        f"momentum vs UMD: corr {u['correlation']:.2f} over {u['months']} months "
        f"({'PASS' if u['pass'] else 'FAIL'})"
    )
    s = report["shuffled_control"]
    print(f"shuffled control: IC {s['mean']}, t {s['t']} ({'PASS' if s['pass'] else 'FAIL'})")
    ic = report["ml_gbm_diagnostics"]["ic"]
    print(f"gbm out-of-sample rank IC {ic['mean']}, t {ic['t']} (secondary)")
    print(f"{'ALL CHECKS PASS' if report['all_pass'] else 'A CHECK FAILED: stop before the experiment'}")
    print(f"report: reports/h7/{path.name}; exclusions: reports/h7/{excl_path.name}")
    return 0 if report["all_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
