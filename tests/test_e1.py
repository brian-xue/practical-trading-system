import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic, make_synthetic_members
from pts.strategies.cross_section import construct, tilt_weights

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_tilt_is_long_only_rank_linear():
    d = pd.DatetimeIndex(["2022-01-31"])
    scores = pd.DataFrame([[3.0, 1.0, 2.0, np.nan]], index=d, columns=list("abcd"))
    elig = pd.DataFrame(True, index=d, columns=list("abcd"))
    w = tilt_weights(scores, elig, d)
    assert np.isclose(w.sum(axis=1).iloc[0], 1.0)
    assert list(w.iloc[0]) == [3 / 6, 1 / 6, 2 / 6, 0.0]
    top = construct(scores, elig, "top", top=0.34, keep=0.34)
    assert top.iloc[0]["a"] == 1.0


def test_repo_e1_config_expands_to_four_trials_and_four_benchmarks():
    mod = _load("e1_run")
    configs, sens = mod.expand(ROOT / "configs" / "experiments" / "e1_2x2.yaml")
    roles = [c["role"] for c in configs]
    assert roles.count("trial") == 4 and roles.count("benchmark") == 4
    fixed = [
        {k: v for k, v in c["strategy"]["params"].items() if k not in ("target", "construction")}
        for c in configs
        if c["role"] == "trial"
    ]
    assert all(f == fixed[0] for f in fixed)  # only target and construction differ
    for c in configs:
        assert c["purpose"] == "exploratory_reuse" and c["stage"] == 2
        assert c["locked"]["signal_id"].startswith("E1-") and c["locked"]["seen_in"]
        assert c["data"]["first_decision"] == "2022-01-31"
    assert set(sens) == {"delist_severe", "no_unresolved", "cost25"}


def test_e1_script_end_to_end_on_synthetic_data(tmp_path):
    sessions = pd.bdate_range("2019-01-01", "2026-06-30")
    bars, spells = make_synthetic_members(sessions, n_stocks=160)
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
    cfg = yaml.safe_load((ROOT / "configs" / "experiments" / "e1_2x2.yaml").read_text())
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
    cfg["sensitivities"] = {"cost25": {"costs": {"half_spread_bps": 25.0}}}
    for v in cfg["variants"].values():
        prm = v["strategy"]["params"]
        if "min_train_periods" in prm:
            prm["min_train_periods"] = 12
        if "min_samples_leaf" in prm.get("model_params", {}):
            prm["model_params"].update(min_samples_leaf=20, max_iter=20)
    p = tmp_path / "e1.yaml"
    p.write_text(yaml.safe_dump(cfg))
    mod = _load("e1_run")
    rc = mod.main(
        [
            "--config",
            str(p),
            "--data-root",
            str(tmp_path / "snaps"),
            "--no-log",
            "--permutations",
            "100",
            "--report-dir",
            str(tmp_path / "rep"),
        ]
    )
    assert rc == 0
    rep = json.loads(next((tmp_path / "rep").glob("e1_2x2__*.json")).read_text())
    assert rep["exploratory"] is True
    assert set(rep["economics"]) == {"main", "cost25"}
    assert set(rep["economics"]["main"]) == {
        "gbm_rank_top",
        "gbm_rank_tilt",
        "gbm_raw_top",
        "gbm_raw_tilt",
        "composite_top",
        "composite_tilt",
        "ridge_top",
        "ridge_tilt",
    }
    e = rep["economics"]["main"]["gbm_raw_tilt"]
    assert e["holdings"]["monthly_one_way_turnover"] is not None and "factor_alpha" in e
    assert rep["effects_2x2"]["months"] > 12
    assert rep["holdings_overlap_vs_main"]["cost25"]["gbm_rank_top"] > 0.99  # costs do not move scores
    for k in ("gbm_rank", "gbm_raw", "ridge", "composite"):
        assert rep["scores"][k]["permutation_rank_ic"]["n"] == 100
    assert "right_tail_explains_h8" in rep["scores"]["right_tail_h8"]["gbm_rank"]["reading"]
    # the cost sensitivity costs more than the main run
    main_c = rep["economics"]["main"]["gbm_rank_top"]["costs"]["cost_drag_ann"]
    assert rep["economics"]["cost25"]["gbm_rank_top"]["costs"]["cost_drag_ann"] > main_c
