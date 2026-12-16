"""E-2: decision-date residual features (point in time) and the with/without ablation runner."""

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic, make_synthetic_members
from pts.features import residual
from pts.ml.features import build_dataset

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _prices(n_days=400, n=40, seed=0):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n_days)
    mkt = rng.normal(0, 0.01, (n_days, 1))
    r = mkt + rng.normal(0, 0.02, (n_days, n))
    close = pd.DataFrame(20 * np.exp(np.cumsum(r, 0)), index=idx, columns=[f"S{i}" for i in range(n)])
    return close, pd.DataFrame(True, index=idx, columns=close.columns)


def test_residual_features_use_no_later_prices():
    close, elig = _prices()
    d = close.index[300]
    dates = pd.DatetimeIndex([d])
    a = residual.decision_features(close, elig, dates)
    later = close.copy()
    later.iloc[301:] *= 1.5  # change only prices after d
    b = residual.decision_features(later, elig, dates)
    for f in residual.DECISION_FEATURES:
        assert a[f].notna().any(axis=None)
        pd.testing.assert_frame_equal(a[f], b[f])
    assert a["res_21d"].loc[d].notna().sum() == close.shape[1]


def test_residual_features_only_for_names_eligible_on_the_date():
    close, elig = _prices()
    d = close.index[300]
    elig.loc[d, "S0"] = False
    out = residual.decision_features(close, elig, pd.DatetimeIndex([d]))
    assert np.isnan(out["res_1d"].loc[d, "S0"]) and np.isfinite(out["res_1d"].loc[d, "S1"])


def test_build_dataset_ranks_residual_features():
    close, elig = _prices()
    dates = pd.DatetimeIndex(close.index[[280, 300, 320]])
    data = build_dataset(
        close,
        close_raw=close,
        eligible=elig,
        member=elig,
        dates=dates,
        features=["mom_6_1", "res_s", "res_5d"],
    )
    assert set(["mom_6_1", "res_s", "res_5d"]) <= set(data.columns)
    assert data["res_5d"].between(-0.5, 0.5).all()
    assert data["res_5d"].abs().sum() > 0


def test_repo_e2_config_pairs_differ_only_in_features():
    mod = _load("e2_run")
    configs, sens = mod.e1.expand(ROOT / "configs" / "experiments" / "e2_residual.yaml")
    by = {c["name"].split("__", 1)[1]: c for c in configs}
    for k in mod.PAIRS:
        b, r = by[f"{k}__base"], by[f"{k}__res"]
        pb, pr = dict(b["strategy"]["params"]), dict(r["strategy"]["params"])
        fb, fr = pb.pop("features"), pr.pop("features")
        assert pb == pr
        assert fr[: len(fb)] == fb and set(fr) - set(fb) == set(residual.DECISION_FEATURES)
        assert b["costs"] == r["costs"] and b["membership_universe"] == r["membership_universe"]
    for c in configs:
        assert c["purpose"] == "exploratory_reuse" and c["locked"]["seen_in"]
        assert c["data"]["first_decision"] == "2022-01-31"
    assert set(sens) == {"cost25"}
    assert sum(c["role"] == "benchmark" for c in configs) == 2


def test_e2_runner_refuses_without_committed_prereg(monkeypatch):
    mod = _load("e2_run")
    monkeypatch.setattr(mod, "prereg_committed", lambda path=mod.PREREG: False)
    assert mod.main([]) == 2


def test_e2_script_end_to_end_on_synthetic_data(tmp_path):
    sessions = pd.bdate_range("2019-01-01", "2026-06-30")
    bars, spells = make_synthetic_members(sessions, n_stocks=120)
    _, factors = make_synthetic(sessions, seed=3)
    factors = factors.assign(mom=0.0001)
    snap = write_snapshot(
        {
            "bars": bars,
            "membership_iwm": spells,
            "factors": factors.drop(columns=["mom"]),
            "momentum_factor": factors[["session", "mom", "source", "fetched_at"]],
        },
        {"config": {"name": "t"}},
        root=tmp_path / "snaps",
    )
    cfg = yaml.safe_load((ROOT / "configs" / "experiments" / "e2_residual.yaml").read_text())
    cfg["common"]["data"]["snapshot"] = snap.name
    cfg["common"]["data"]["start"] = "2019-01-01"
    cfg["common"]["membership_universe"] = {
        "dataset": "membership_iwm",
        "availability": "period_end",
        "delisting_scenario": "primary",
        "price_corrections_file": "configs/data/price_corrections.yaml",
        "extra_symbols": ["SPY"],
        "exclude_file": None,
    }
    for v in cfg["variants"].values():
        prm = v["strategy"]["params"]
        if "min_train_periods" in prm:
            prm["min_train_periods"] = 12
        if "min_samples_leaf" in prm.get("model_params", {}):
            prm["model_params"] = {**prm["model_params"], "min_samples_leaf": 20, "max_iter": 20}
    p = tmp_path / "e2.yaml"
    p.write_text(yaml.safe_dump(cfg))
    mod = _load("e2_run")
    rc = mod.main(
        [
            "--config",
            str(p),
            "--data-root",
            str(tmp_path / "snaps"),
            "--no-log",
            "--skip-git-check",
            "--report-dir",
            str(tmp_path / "rep"),
        ]
    )
    assert rc == 0
    rep = json.loads(next((tmp_path / "rep").glob("e2_residual__*.json")).read_text())
    assert rep["exploratory"] is True and rep["reading"]["confirmatory"] is False
    assert set(rep["pairs"]) == {"main", "cost25"}
    assert set(rep["pairs"]["main"]) == set(mod.PAIRS)
    pr = rep["pairs"]["main"]["gbm_rank_tilt"]
    assert pr["weight_overlap_base_vs_res"] < 1.0  # the features change the holdings
    assert pr["turnover_monthly"]["res"] is not None
    assert rep["pooled"]["main"]["months"] > 12
    for k in ("gbm_rank", "gbm_raw", "ridge"):
        assert rep["scores"][k]["ic_diff_res_minus_base"]["n"] > 12
    assert set(rep["scores"]["residual_features"]) == set(residual.DECISION_FEATURES)
