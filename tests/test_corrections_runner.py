import json

import pandas as pd
import pytest

from pts.data import corrections
from pts.data.synthetic import make_synthetic_members
from pts.experiment import rule_panel


def test_only_verified_entries_count(tmp_path):
    p = tmp_path / "ca.yaml"
    p.write_text(
        "delistings:\n"
        "  - {symbol: A, return: 0.05, source: '8-K item 2.01', status: verified}\n"
        "  - {symbol: B, return: -0.5, source: '', status: verified}\n"
        "  - {symbol: C, return: 0.1, source: 'x', status: pending}\n"
    )
    assert corrections.load_corporate_actions(p) == {"A": {"return": 0.05, "source": "8-K item 2.01"}}
    assert corrections.load_corporate_actions(tmp_path / "missing.yaml") == {}
    p.write_text("delistings:\n  - {symbol: A, return: -1.5, source: s, status: verified}\n")
    with pytest.raises(ValueError):
        corrections.load_corporate_actions(p)


def test_price_corrections(tmp_path):
    p = tmp_path / "pc.yaml"
    p.write_text(
        "corrections:\n"
        "  - {symbol: X, before: 2021-01-04, factor: 0.5, source: 'split notice', status: verified}\n"
        "  - {symbol: Y, before: null, factor: null, source: '', status: pending}\n"
    )
    fixes = corrections.load_price_corrections(p)
    assert len(fixes) == 1
    idx = pd.bdate_range("2020-12-30", periods=5)
    close = pd.DataFrame({"X": 10.0, "Z": 1.0}, index=idx)
    out, applied = corrections.apply_price_corrections(close, fixes)
    assert out["X"].tolist() == [5.0, 5.0, 5.0, 10.0, 10.0]
    assert applied[0]["symbol"] == "X" and out["Z"].eq(1.0).all()


def test_repo_configs_load():
    assert corrections.load_corporate_actions("configs/data/corporate_actions.yaml") == {}
    fixes = corrections.load_price_corrections("configs/data/price_corrections.yaml")
    assert all(f["factor"] > 0 and f["source"] for f in fixes)
    assert "FULC" not in {f["symbol"] for f in fixes}  # pending entries are not applied


def test_rule_panel_uses_sec_resolution(tmp_path):
    sessions = pd.bdate_range("2019-01-01", periods=900)
    bars, spells = make_synthetic_members(sessions, n_stocks=20)
    datasets = {"bars": bars, "membership": spells, "_manifest": {"snapshot_id": "snap1"}}
    base = {"delisting_scenario": "primary", "min_history": 60}
    plain = rule_panel(datasets, base, sessions[100], sessions[-1])
    gone = [s for s in spells.dropna(subset=["end"])["symbol"] if s in plain.close_raw.columns]
    sym = next(s for s in gone if plain.close_raw[s].last_valid_index() < sessions[-30])
    last = plain.close_raw[sym].last_valid_index()
    last_close = float(plain.close_raw.at[last, sym])
    rows = [
        {
            "symbol": sym,
            "sec_class": "sec_merger",
            "cash_per_share": last_close * 1.1,
            "cash_unique": True,
            "stock_component": False,
        }
    ]
    rep = tmp_path / "delisting_sec__snap1.json"
    rep.write_text(json.dumps({"snapshot": "snap1", "rows": rows}))
    rule = {**base, "delisting_resolution_file": str(rep)}
    panel = rule_panel(datasets, rule, sessions[100], sessions[-1])
    after = panel.close.index > last
    assert panel.close.loc[after, sym].iloc[-1] == pytest.approx(last_close * 1.1)
    assert panel.info["delisting"]["by_basis"]["sec_cash"] == 1
    assert 0 <= panel.info["delisting"]["imputed_share"] <= 1
    rep.write_text(json.dumps({"snapshot": "other", "rows": rows}))
    with pytest.raises(ValueError, match="not snap1"):
        rule_panel(datasets, rule, sessions[100], sessions[-1])
