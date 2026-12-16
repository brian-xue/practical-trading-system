"""E-1, the controlled 2x2 (Stage 2, Track E): runs, sensitivities and diagnostics.

Pre-registration: docs/prereg/E1_2X2.md. Config: configs/experiments/e1_2x2.yaml.

1. Writes the "no unresolved moves" exclusion list (stocks with an unverified one-day move
   over 100% log in the Stage 1 audit, minus those S2-0 verified or corrected).
2. Runs the four trials and the four benchmark variants on the frozen snapshot, then every
   variant again under each sensitivity. Every run is logged to the ledger as an
   exploratory_reuse access (role trial, benchmark or sensitivity); none is a confirmation.
3. Computes the pre-registered diagnostics and writes reports/e1/e1_2x2__<snapshot>.json
   (statistics only, no prices).

    uv run python scripts/e1_run.py                 # everything (about 30-60 minutes)
    uv run python scripts/e1_run.py --skip-done     # after an interruption: reuse logged runs
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _env import deep_merge, read_yaml

from pts import evaluate as ev
from pts import ledger
from pts.data.store import DEFAULT_ROOT, load_snapshot, resolve_snapshot
from pts.experiment import rule_panel, run
from pts.strategies import ml_rank

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "configs" / "experiments" / "e1_2x2.yaml"
CELLS = ["gbm_rank_top", "gbm_rank_tilt", "gbm_raw_top", "gbm_raw_tilt"]
MARGIN = 0.0025  # pre-registered equivalence margin: 0.25% a month of net return
TAIL_Q = 0.99  # "right tail": a name in the top 1% of that month's eligible returns


# ----------------------------------------------------------------------------- configs


def expand(cfg_path: Path) -> tuple[list[dict], dict]:
    cfg = read_yaml(cfg_path)
    base = deep_merge(read_yaml(ROOT / cfg["base"]), cfg.get("common", {}))
    prefix = cfg.get("name", base["name"])
    configs = [deep_merge(base, {**v, "name": f"{prefix}__{k}"}) for k, v in cfg["variants"].items()]
    return configs, cfg.get("sensitivities", {})


def sensitivity_config(c: dict, name: str, override: dict) -> dict:
    out = deep_merge(c, override)
    out["name"] = f"{c['name']}__{name}"
    out["role"] = "sensitivity"
    out["sensitivity"] = {"name": name, "of": c["name"], "override": override}
    return out


def write_unresolved_exclude(snapshot: str) -> Path:
    """Unverified >100% (log) movers from the Stage 1 audit, minus stocks S2-0 checked."""
    src = json.loads((ROOT / "reports" / "audit" / f"unresolved_keys__{snapshot}.json").read_text())
    checked: set[str] = set()
    em = ROOT / "reports" / "s2_0" / f"extreme_moves__{snapshot}.json"
    if em.exists():
        checked |= {m["key"] for m in json.loads(em.read_text())["moves"]}
    import yaml

    fixes = yaml.safe_load((ROOT / "configs" / "data" / "price_corrections.yaml").read_text()) or {}
    checked |= {f["symbol"] for f in fixes.get("corrections", []) if f.get("status") == "verified"}
    keep = sorted(set(src["exclude"]) - checked)
    out = ROOT / "reports" / "e1" / f"unresolved_exclude__{snapshot}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps(
            {
                "snapshot": snapshot,
                "rule": "Stage 1 audit unverified moves with |log return| > 1, minus stocks checked "
                "or corrected in S2-0",
                "removed_as_checked": sorted(set(src["exclude"]) & checked),
                "exclude": keep,
            },
            indent=1,
        )
        + "\n"
    )
    return out


# ----------------------------------------------------------------------------- runs


def run_or_load(c: dict, datasets: dict, skip_done: bool, log: bool) -> dict:
    if skip_done:
        commit = ledger.git_info()["commit"]
        shards = sorted(ledger.SHARD_DIR.glob("*.jsonl"))
        done = ledger.find_done(
            ledger.experiment_hash(c),
            datasets["_manifest"]["snapshot_id"],
            commit,
            [ledger.DEFAULT_LEDGER, *shards],
        )
        if done:
            d = ROOT / "runs" / done["run_id"]
            if (d / "equity.parquet").exists():
                done["_curves"] = pd.read_parquet(d / "equity.parquet")
                done["_weights"] = pd.read_parquet(d / "decisions.parquet")
                print(f"  reuse {done['trial_id']} {c['name']}")
                return done
    rec = run(c, datasets=datasets, keep_curves=True, log=log)
    if isinstance(rec.get("_curves"), dict):
        rec["_curves"] = pd.DataFrame(rec["_curves"])
    print(
        f"  {rec.get('trial_id', '(not logged)')} {c['name']}  "
        f"sharpe {rec['results']['strategy']['sharpe']:.2f}"
    )
    return rec


def monthly(eq: pd.Series) -> pd.Series:
    return eq.resample("ME").last().pct_change().dropna()


def turnover_overlap(w: pd.DataFrame) -> dict:
    w = w.fillna(0.0)
    d = 0.5 * w.diff().abs().sum(axis=1).iloc[1:]
    held = (w > 0).astype(int)
    jac = []
    for a, b in zip(held.index[:-1], held.index[1:], strict=True):
        x, y = held.loc[a].to_numpy(bool), held.loc[b].to_numpy(bool)
        u = (x | y).sum()
        jac.append((x & y).sum() / u if u else np.nan)
    return {
        "monthly_one_way_turnover": float(d.mean()) if len(d) else None,
        "monthly_name_overlap": float(np.nanmean(jac)) if jac else None,
        "names_held_median": float((w > 0).sum(axis=1).median()),
    }


def weight_overlap(a: pd.DataFrame, b: pd.DataFrame) -> float | None:
    """1 - half the absolute weight difference, averaged over common decision dates."""
    idx = a.index.intersection(b.index)
    if not len(idx):
        return None
    cols = a.columns.union(b.columns)
    x = a.reindex(index=idx, columns=cols).fillna(0.0)
    y = b.reindex(index=idx, columns=cols).fillna(0.0)
    return float((1 - 0.5 * (x - y).abs().sum(axis=1)).mean())


def economics(rec: dict, factors: pd.DataFrame | None) -> dict:
    cur = rec["_curves"]
    s, ew = monthly(cur["strategy"]), monthly(cur["equal_weight_members"])
    active = (s - ew).dropna()
    out = {
        "net": {k: rec["results"]["strategy"].get(k) for k in ("cagr", "ann_vol", "sharpe", "max_drawdown")},
        "costs": {k: rec["results"]["strategy"].get(k) for k in ("turnover_ann_one_way", "cost_drag_ann")},
        "ew_members_sharpe": rec["results"]["equal_weight_members"].get("sharpe"),
        "active_vs_ew_monthly": ev.nw_mean(active),
        "active_equivalence": ev.tost(active, MARGIN),
        "tracking_error_ann": float(active.std(ddof=1) * np.sqrt(12)) if len(active) > 2 else None,
    }
    if factors is not None:
        daily = cur["strategy"].pct_change().dropna()
        f = factors.reindex(daily.index).dropna()
        if len(f) > 60:
            y = daily.reindex(f.index) - f["rf"]
            out["factor_alpha"] = ev.factor_alpha(y, f.drop(columns="rf"))
    out["holdings"] = turnover_overlap(rec["_weights"])
    return out


def factor_frame(datasets: dict) -> pd.DataFrame | None:
    if "factors" not in datasets:
        return None
    f = datasets["factors"].set_index("session")[["mkt_rf", "smb", "hml", "rf"]]
    if "momentum_factor" in datasets:
        f = f.join(datasets["momentum_factor"].set_index("session")[["mom"]], how="inner")
    return f


# ----------------------------------------------------------------------------- diagnostics


def partial_ic(score: pd.Series, control: pd.Series, target: pd.Series) -> dict:
    """Rank IC of the part of the score's cross-sectional rank not explained by the control's."""
    df = pd.DataFrame({"s": score, "c": control, "y": target}).dropna()
    res = []
    for _, g in df.groupby(level=0):
        if len(g) < 30:
            continue
        s, c = g["s"].rank(pct=True), g["c"].rank(pct=True)
        b = np.polyfit(c, s, 1)
        res.append(s - np.polyval(b, c))
    if not res:
        return ev.nw_mean([])
    return ev.ic_summary(pd.concat(res), df["y"])


def right_tail_test(score: pd.Series, target: pd.Series) -> dict:
    """Does a fat right tail among low-ranked names explain H-8? Per month: bottom-fifth vs
    the other four fifths on mean, median, and mean without names in that month's top 1%."""
    df = pd.DataFrame({"s": score, "y": target}).dropna()
    rows = []
    for d, g in df.groupby(level=0):
        if len(g) < 100:
            continue
        q = pd.qcut(g["s"].rank(method="first"), 5, labels=False)
        cut = g["y"].quantile(TAIL_Q)
        bot, rest = g[q == 0]["y"], g[q > 0]["y"]
        tail = bot > cut
        rows.append(
            {
                "date": d,
                "mean_diff": bot.mean() - rest.mean(),
                "median_diff": bot.median() - rest.median(),
                "mean_diff_ex_tail": bot[~tail].mean() - rest[rest <= cut].mean(),
                "bottom_tail_share_of_names": float(tail.mean()),
                "bottom_tail_contribution": float(bot[tail].sum() / len(bot)),
                "bottom_skew": float(bot.skew()),
                "rest_skew": float(rest.skew()),
            }
        )
    if not rows:
        return {"months": 0, "reading": {"right_tail_explains_h8": None}}
    t = pd.DataFrame(rows).set_index("date")
    out = {c: ev.nw_mean(t[c]) for c in t.columns}
    out["months"] = len(t)
    md, med, ex = out["mean_diff"], out["median_diff"], out["mean_diff_ex_tail"]
    out["reading"] = {
        "h8_pattern_mean_not_lower": bool(md["t"] is not None and md["t"] > -2),
        "median_lower": bool(med["t"] is not None and med["t"] < -2),
        "lower_without_tail": bool(ex["t"] is not None and ex["t"] < -2),
    }
    out["reading"]["right_tail_explains_h8"] = all(out["reading"].values())
    return out


def score_diagnostics(panel, gbm_params: dict, ridge_params: dict, n_perm: int) -> dict:
    kw = dict(eligible=panel.eligible, close_raw=panel.close_raw, member=panel.member, volume=panel.volume)
    common = {k: gbm_params[k] for k in ("first_oos", "min_train_periods", "refit", "rebalance", "features")}
    data = ml_rank._dataset(
        panel.close,
        panel.eligible,
        panel.close_raw,
        panel.member,
        panel.volume,
        None,
        None,
        common["rebalance"],
        list(common["features"]),
        True,
    )
    oos = data[data.index.get_level_values("date") >= pd.Timestamp(common["first_oos"])]
    y = oos["fwd_excess"]

    def stacked(frame: pd.DataFrame) -> pd.Series:
        s = frame.stack()
        s.index = s.index.set_names(["date", "symbol"])
        return s.reindex(oos.index)

    scores = {
        "gbm_rank": stacked(
            ml_rank.ml_scores(
                panel.close,
                **kw,
                model="gbm",
                model_params=gbm_params["model_params"],
                target="rank",
                include_endings=True,
                **common,
            )
        ),
        "gbm_raw": stacked(
            ml_rank.ml_scores(
                panel.close,
                **kw,
                model="gbm",
                model_params=gbm_params["model_params"],
                target="raw_excess",
                include_endings=True,
                **common,
            )
        ),
        "ridge": stacked(
            ml_rank.ml_scores(
                panel.close,
                **kw,
                model="ridge",
                model_params=ridge_params["model_params"],
                target="rank",
                include_endings=True,
                **common,
            )
        ),
        "composite": ml_rank.vol_high_scores(oos),
    }
    out = {}
    for name, s in scores.items():
        spread5 = lambda a, b: float(ev.decile_table(a, b, n_bins=5)["spread"]["mean"] or 0.0)  # noqa: E731
        out[name] = {
            "rank_ic": ev.ic_summary(s, y),
            "partial_ic_given_composite": None
            if name == "composite"
            else partial_ic(s, scores["composite"], y),
            "deciles": ev.decile_table(s, y, 10),
            "quintiles": ev.decile_table(s, y, 5),
            "permutation_rank_ic": ev.permutation_test(s, y, n=n_perm),
            "permutation_quintile_spread": ev.permutation_test(s, y, stat=spread5, n=n_perm, seed=1),
        }
    out["right_tail_h8"] = {
        "gbm_rank": right_tail_test(scores["gbm_rank"], y),
        "composite": right_tail_test(scores["composite"], y),
    }
    out["label_rows"] = int(y.notna().sum())
    out["months"] = int(y.index.get_level_values(0).nunique())
    return out


def effects(m: dict[str, pd.Series]) -> dict:
    df = pd.DataFrame(m).dropna()
    t = ((df.gbm_raw_top - df.gbm_rank_top) + (df.gbm_raw_tilt - df.gbm_rank_tilt)) / 2
    c = ((df.gbm_rank_tilt - df.gbm_rank_top) + (df.gbm_raw_tilt - df.gbm_raw_top)) / 2
    i = (df.gbm_raw_tilt - df.gbm_rank_tilt) - (df.gbm_raw_top - df.gbm_rank_top)
    return {
        "target_raw_minus_rank": {**ev.nw_mean(t), "equivalence": ev.tost(t, MARGIN)},
        "construction_tilt_minus_top": {**ev.nw_mean(c), "equivalence": ev.tost(c, MARGIN)},
        "interaction": ev.nw_mean(i),
        "months": len(df),
    }


# ----------------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--config", default=str(CONFIG))
    p.add_argument("--data-root", default=str(DEFAULT_ROOT))
    p.add_argument("--skip-done", action="store_true")
    p.add_argument("--no-log", action="store_true", help="pipeline check: log nothing")
    p.add_argument("--permutations", type=int, default=200)
    p.add_argument("--only", default="", help="comma list of scenarios (main, or sensitivity names)")
    p.add_argument("--report-dir", default=str(ROOT / "reports" / "e1"))
    a = p.parse_args(argv)

    configs, sens = expand(Path(a.config))
    snap = configs[0]["data"]["snapshot"]
    snap_path = resolve_snapshot(snap, Path(a.data_root))
    manifest, datasets = load_snapshot(snap_path)
    datasets = {**datasets, "_manifest": manifest}
    sid = manifest["snapshot_id"]
    if "no_unresolved" in sens and (ROOT / "reports" / "audit" / f"unresolved_keys__{sid}.json").exists():
        write_unresolved_exclude(sid)
    scenarios = ["main", *sens]
    if a.only:
        scenarios = [s for s in scenarios if s in a.only.split(",")]
    factors = factor_frame(datasets)
    by_name = {c["name"].split("__", 1)[1]: c for c in configs}

    recs: dict[str, dict[str, dict]] = {}
    for scen in scenarios:
        print(f"[{scen}]")
        recs[scen] = {}
        for short, c in by_name.items():
            cfg = c if scen == "main" else sensitivity_config(c, scen, sens[scen])
            recs[scen][short] = run_or_load(cfg, datasets, a.skip_done, not a.no_log)

    report: dict = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "snapshot": sid,
        "prereg": "docs/prereg/E1_2X2.md",
        "exploratory": True,
        "equivalence_margin_monthly": MARGIN,
        "trial_ids": {s: {k: r.get("trial_id") for k, r in v.items()} for s, v in recs.items()},
    }
    report["economics"] = {s: {k: economics(r, factors) for k, r in v.items()} for s, v in recs.items()}
    if "main" in recs:
        main_m = {k: monthly(r["_curves"]["strategy"]) for k, r in recs["main"].items()}
        report["effects_2x2"] = effects({k: main_m[k] for k in CELLS})
        vs = {}
        for cell in CELLS:
            cons = cell.rsplit("_", 1)[1]
            vs[cell] = {
                b: ev.nw_mean((main_m[cell] - main_m[f"{b}_{cons}"]).dropna()) for b in ("composite", "ridge")
            }
        report["cells_vs_benchmarks_monthly"] = vs
        report["holdings_overlap_vs_main"] = {
            s: {k: weight_overlap(recs["main"][k]["_weights"], r["_weights"]) for k, r in v.items()}
            for s, v in recs.items()
            if s != "main"
        }
        report["universe"] = {
            k: recs["main"]["gbm_rank_top"].get("universe", {}).get(k)
            for k in ("availability", "delisting", "price_corrections")
        }
        g = by_name["gbm_rank_top"]
        panel = rule_panel(
            datasets,
            g["membership_universe"],
            pd.Timestamp(g["data"]["start"]),
            pd.Timestamp(datasets["bars"]["session"].max()),
        )
        print("diagnostics: scores, ICs, deciles, permutations, right-tail test")
        report["scores"] = score_diagnostics(
            panel, g["strategy"]["params"], by_name["ridge_top"]["strategy"]["params"], a.permutations
        )

    out = Path(a.report_dir) / f"e1_2x2__{sid}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=1, default=str) + "\n")
    print_summary(report)
    print(f"wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
    return 0


def _f(x, pct=True):
    if x is None:
        return "-"
    return f"{x:+.2%}" if pct else f"{x:+.2f}"


def print_summary(rep: dict) -> None:
    for scen, rows in rep["economics"].items():
        print(f"\n{scen}: variant | net Sharpe | active/month (t) | turnover/month | cost drag/yr")
        for k, e in rows.items():
            a = e["active_vs_ew_monthly"]
            print(
                f"  {k:16s} {_f(e['net']['sharpe'], False)} | {_f(a['mean'])} ({_f(a['t'], False)}) | "
                f"{_f(e['holdings']['monthly_one_way_turnover'])} | {_f(e['costs']['cost_drag_ann'])}"
            )
    if "effects_2x2" in rep:
        print("\n2x2 effects (monthly net):")
        for k, v in rep["effects_2x2"].items():
            if isinstance(v, dict):
                eq = v.get("equivalence", {}).get("equivalent")
                print(f"  {k:28s} {_f(v['mean'])} (t {_f(v['t'], False)}) equivalent within margin: {eq}")
    if "scores" in rep:
        print("\nscores: rank IC (t) | partial IC given composite (t) | top-minus-bottom quintile/month (t)")
        for k in ("gbm_rank", "gbm_raw", "ridge", "composite"):
            s = rep["scores"][k]
            pic = s["partial_ic_given_composite"] or {}
            q = s["quintiles"]["spread"]
            print(
                f"  {k:10s} {_f(s['rank_ic']['mean'], False)} ({_f(s['rank_ic']['t'], False)}) | "
                f"{_f(pic.get('mean'), False)} ({_f(pic.get('t'), False)}) | "
                f"{_f(q['mean'])} ({_f(q['t'], False)})"
            )
        rt = rep["scores"]["right_tail_h8"]["gbm_rank"]["reading"]
        print(f"\nright tail explains H-8 (pre-registered reading): {rt}")


if __name__ == "__main__":
    raise SystemExit(main())
