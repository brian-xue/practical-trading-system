"""Compare two logged runs of the same strategy head to head (no new trial): paired Sharpe
test on daily excess returns over the common dates, vol-target tracking, max drawdown.

Usage:  python scripts/compare_strategies.py H-3-0004:H-1-0013 [A:B ...]
        python scripts/compare_strategies.py --auto H-3 H-1
        add --ledger ledger/trials_synthetic.jsonl to compare synthetic pipeline checks
--auto pairs the newest locally available trial of each experiment variant of the first hypothesis with the
newest trial of the second hypothesis that has the same variant suffix, data snapshot and
window (for H-3 vs H-1: v1_full with v1_full, and so on).
Writes reports/compare/<A>_vs_<B>.json (not for synthetic data) and prints a table.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import pandas as pd

from pts.analysis import max_drawdown, sharpe_difference, vol_tracking
from pts.data.store import load_snapshot, resolve_snapshot
from pts.ledger import DEFAULT_LEDGER, read_trials

ROOT = Path(__file__).resolve().parents[1]


def load_run(trial: dict) -> dict:
    run_dir = Path("runs") / trial["run_id"]
    if not run_dir.exists():
        raise SystemExit(f"{trial['trial_id']}: run folder {run_dir} not found on this machine")
    equity = pd.read_parquet(run_dir / "equity.parquet")["strategy"]
    decisions = pd.read_parquet(run_dir / "decisions.parquet")
    _, data = load_snapshot(resolve_snapshot(trial["data_snapshot"]))
    rf = pd.Series(0.0, index=equity.index)
    if "factors" in data and trial.get("config", {}).get("cash_rate") == "ff_rf":
        rf = data["factors"].set_index("session")["rf"].reindex(equity.index).fillna(0.0)
    returns = equity.pct_change()
    params = trial["config"]["strategy"]["params"]
    return {
        "trial": trial,
        "equity": equity,
        "excess": returns.sub(rf).dropna(),
        "tracking": vol_tracking(
            returns, decisions, params["target_vol"], max_gross=params.get("max_gross", 1.0)
        ),
    }


def compare(ta: dict, tb: dict) -> dict:
    a, b = load_run(ta), load_run(tb)
    common = a["equity"].index.intersection(b["equity"].index)
    side = {}
    for k, r in (("a", a), ("b", b)):
        p = r["trial"]["config"]["strategy"]["params"]
        side[k] = {
            "trial_id": r["trial"]["trial_id"],
            "experiment": r["trial"]["experiment"],
            "vol_estimator": p.get("vol_estimator", "sample"),
            "sizing": p.get("sizing", "per_asset"),
            "vol_tracking": r["tracking"],
            "max_drawdown": max_drawdown(r["equity"].loc[common]),
        }
    return {
        "a": side["a"],
        "b": side["b"],
        "data_snapshot": ta["data_snapshot"],
        "window": ta["window"],
        "same_data_and_window": ta["data_snapshot"] == tb["data_snapshot"] and ta["window"] == tb["window"],
        "sharpe_difference_a_minus_b": sharpe_difference(a["excess"], b["excess"]),  # aligns, drops NaN
        "synthetic_data": bool(ta.get("synthetic_data") or tb.get("synthetic_data")),
    }


def auto_pairs(trials: list[dict], hyp_a: str, hyp_b: str) -> list[tuple[dict, dict]]:
    def suffix(t: dict) -> str:
        return t["experiment"].split("__")[-1]

    def newest(hyp: str) -> dict:
        out: dict = {}
        for t in trials:
            # only runs whose folder is on this machine (cloud reproductions may not be)
            if (
                t.get("hypothesis") == hyp
                and "__" in t["experiment"]
                and (Path("runs") / t["run_id"]).exists()
            ):
                out[t["experiment"]] = t  # ledger is in run order; later wins
        return out

    bs = list(newest(hyp_b).values())
    pairs = []
    for ta in newest(hyp_a).values():
        match = [
            tb
            for tb in bs
            if suffix(tb) == suffix(ta)
            and tb["data_snapshot"] == ta["data_snapshot"]
            and tb["window"] == ta["window"]
        ]
        if match:
            pairs.append((ta, match[-1]))
        else:
            print(
                f"{ta['trial_id']} {ta['experiment']}: no {hyp_b} run with the same variant, data and window"
            )
    return pairs


def main(args: list[str]) -> int:
    ledger = DEFAULT_LEDGER
    if "--ledger" in args:
        i = args.index("--ledger")
        ledger = Path(args[i + 1])
        args = args[:i] + args[i + 2 :]
    trials = read_trials(ledger)
    by_id = {t["trial_id"]: t for t in trials}
    if args[:1] == ["--auto"]:
        pairs = auto_pairs(trials, args[1], args[2])
    else:
        pairs = [tuple(by_id[x] for x in arg.split(":")) for arg in args]
    out_dir = ROOT / "reports" / "compare"
    out_dir.mkdir(parents=True, exist_ok=True)
    print(
        "| A | B | window | Sharpe A | Sharpe B | diff | boot p | track RMS A | track RMS B "
        "| realised/target A | B | maxDD A | B |"
    )
    print("|" + "---|" * 13)
    for ta, tb in pairs:
        rep = compare(ta, tb)
        if not rep["same_data_and_window"]:
            print(f"warning: {ta['trial_id']} and {tb['trial_id']} differ in data or window")
        if not rep.pop("synthetic_data"):
            (out_dir / f"{ta['trial_id']}_vs_{tb['trial_id']}.json").write_text(json.dumps(rep, indent=2))
        s, a, b = rep["sharpe_difference_a_minus_b"], rep["a"], rep["b"]
        w = f"{rep['window']['start'][:4]}-{rep['window']['end'][:4]}"
        print(
            f"| {a['trial_id']} | {b['trial_id']} | {w} | {s['sharpe_a']:.2f} | {s['sharpe_b']:.2f} "
            f"| {s['difference']:+.2f} | {s['bootstrap_p']:.2f} "
            f"| {a['vol_tracking']['rms_log_ratio']:.3f} (n={a['vol_tracking']['decisions_scored']}) "
            f"| {b['vol_tracking']['rms_log_ratio']:.3f} (n={b['vol_tracking']['decisions_scored']}) "
            f"| {a['vol_tracking']['median_realised_over_target']:.2f} "
            f"| {b['vol_tracking']['median_realised_over_target']:.2f} "
            f"| {a['max_drawdown']:.1%} | {b['max_drawdown']:.1%} |"
        )
    print(f"\nreports: {out_dir.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
