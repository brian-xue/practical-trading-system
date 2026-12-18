"""Guards and output schema of scripts/c1_primary.py (synthetic data only)."""

import json
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import c1_primary as cp  # noqa: E402

from pts.methods import c1_event as c1  # noqa: E402


def _prereg(tmp_path: Path, status: str, cfg: dict, cfg_sha: str | None = None) -> Path:
    p = tmp_path / "prereg.md"
    sha = cfg_sha or cp.config_sha256(cfg)
    p.write_text(f"# C-1\n\nStatus: {status}\n\nconfig sha256: `{sha}`\n")
    return p


def test_real_run_refused_unless_frozen_and_hashes_match(tmp_path):
    cfg = cp.load_config()
    draft = _prereg(tmp_path, "DRAFT, not frozen", cfg)
    with pytest.raises(SystemExit, match="not frozen"):
        cp.check_real_run_allowed(draft, cp.file_sha256(draft), cfg)
    frozen = _prereg(tmp_path, "FROZEN 2026-12-20", cfg)
    with pytest.raises(SystemExit, match="does not match the pre-registration"):
        cp.check_real_run_allowed(frozen, "0" * 64, cfg)
    assert cp.check_real_run_allowed(frozen, cp.file_sha256(frozen), cfg) == cp.file_sha256(frozen)
    changed = {**cfg, "inference": {**cfg["inference"], "seed": 1}}
    with pytest.raises(SystemExit, match="config hash"):
        cp.check_real_run_allowed(frozen, cp.file_sha256(frozen), changed)


def test_the_repository_prereg_is_not_frozen_yet():
    cfg = cp.load_config()
    with pytest.raises(SystemExit, match="refused"):
        cp.check_real_run_allowed(ROOT / cfg["prereg_file"], None, cfg)


def test_prices_after_discovery_are_refused():
    idx = pd.bdate_range("2021-12-01", "2022-01-05")
    df = pd.DataFrame({"A": 1.0}, index=idx)
    with pytest.raises(RuntimeError, match="locked"):
        cp.guard_discovery(c1.Prices(open=df, close=df), c1.Prices(open=df, close=df))


def test_synthetic_pipeline_schema_and_safeguards():
    cfg = cp.load_config()
    events, px, bench, scen = cp.synthetic_inputs(seed=3)
    rep = cp.run_pipeline(events, px, bench, scen, cfg, draws=300)
    json.dumps(rep)  # serialisable
    for key in (
        "events",
        "per_hypothesis",
        "inference",
        "portfolio",
        "robustness",
        "missing_exit_sensitivity",
        "dependence",
    ):
        assert key in rep
    assert set(rep["events"]) == {"H-E1", "H-N2"}
    for h in ("H-E1", "H-N2"):
        port = rep["portfolio"][h]
        assert {"long_event", "short_event", "direction_selected_in_sample"} <= set(port)
        sel = port["direction_selected_in_sample"]
        assert sel["selected_from_full_sample"] is True
        assert sel["independent_evidence_of_profitability"] is False
        assert rep["inference"]["decision"][h]["evidence_level"] != "level_3"
        assert not str(rep["inference"]["decision"][h]["evidence_level"]).startswith("level_3")
    classes = rep["missing_exit_sensitivity"]["H-E1"]["exit_classes"]
    assert classes.get("stopped_trading") == 1 and classes.get("ticker_change_followed") == 1
    assert classes.get("late_exit_gap") == 1
    # entered positions are never dropped: every event is valued
    assert rep["events"]["H-E1"] == int((events["hypothesis"] == "H-E1").sum())
    g = rep["robustness"]["H-E1"]
    assert g["g_delisting_severe"]["mean"] < g["g_delisting_none"]["mean"]


def test_bootstrap_is_reproducible_through_the_script():
    cfg = cp.load_config()
    events, px, bench, scen = cp.synthetic_inputs(seed=4)
    a = cp.run_pipeline(events, px, bench, scen, cfg, draws=200)["inference"]["bootstrap_maxt"]
    b = cp.run_pipeline(events, px, bench, scen, cfg, draws=200)["inference"]["bootstrap_maxt"]
    assert a["crit_maxt"] == b["crit_maxt"] and a["p_maxt"] == b["p_maxt"]


def test_sec_cash_used_only_for_the_same_ending():
    import c1_primary as cp

    endings = pd.DataFrame(
        {
            "symbol": ["LM", "ARNC"],
            "last_session": [pd.Timestamp("2020-07-31"), pd.Timestamp("2020-03-31")],
            "last_close": [49.99, 12.0],
        }
    )
    rows = [
        {"symbol": "LM", "last_session": "2020-07-31", "cash_unique": True, "cash_per_share": 50.0},
        # a later deal of a reused ticker must not value the 2020 ending
        {"symbol": "ARNC", "last_session": "2023-08-17", "cash_unique": True, "cash_per_share": 30.0},
    ]
    out, used = cp.sec_cash_returns(endings, rows, {"LM": 0.0, "ARNC": 0.0})
    assert set(used) == {"LM"}
    assert out["ARNC"] == 0.0
    assert abs(out["LM"] - (50.0 / 49.99 - 1)) < 1e-12


def test_wynd_spin_off_seam_is_corrected():
    from pts.data import corrections

    fixes = corrections.load_price_corrections(cp.ROOT / "configs/data/price_corrections.yaml")
    w = [c for c in fixes if c["symbol"] == "WYND"]
    assert len(w) == 1 and w[0]["before"] == pd.Timestamp("2018-06-01")
    idx = pd.to_datetime(["2018-05-31", "2018-06-01"])
    close = pd.DataFrame({"WYND": [100.0, 100.0 * 0.548537]}, index=idx)
    out, applied = corrections.apply_price_corrections(close, w)
    assert applied and abs(out["WYND"].iloc[1] / out["WYND"].iloc[0] - 1) < 1e-9
