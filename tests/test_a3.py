"""A-3: the family-weighted fundamentals composite, the score-panel strategy, the five-factor
parser and the runner's refusals before the locked look."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from pts.data.free_sources import parse_ff5_daily_csv
from pts.features import composite as cp
from pts.strategies.fundamental import score_weights

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


a3 = _load("a3_run")


def _ranked(rows: dict) -> pd.DataFrame:
    idx = pd.MultiIndex.from_tuples([(pd.Timestamp("2020-01-31"), s) for s in rows], names=["date", "symbol"])
    return pd.DataFrame(list(rows.values()), index=idx, columns=a3.SIGNALS)


def test_profitability_family_shares_one_weight():
    # A is top on all three profitability ranks and bottom on issuance; B the reverse on one
    # profitability rank only. Equal family weights: each family counts one half.
    r = _ranked(
        {
            "A": [0.5, 0.5, 0.5, -0.5],
            "B": [-0.5, -0.5, -0.5, 0.5],
            "C": [0.0, 0.0, 0.0, 0.0],
        }
    )
    fam = cp.family_scores(r)
    assert fam.loc[(slice(None), "A"), "profitability"].item() == pytest.approx(0.5)
    raw = cp.composite_raw(r, "any_family")
    # all three equal 0: the three correlated measures do not outvote issuance
    assert raw.to_numpy() == pytest.approx([0.0, 0.0, 0.0])


def test_missing_rules_and_no_filling():
    r = _ranked(
        {
            "A": [0.4, np.nan, np.nan, np.nan],  # profitability only
            "B": [np.nan, np.nan, np.nan, 0.2],  # issuance only
            "C": [0.1, 0.3, np.nan, -0.1],  # both families
            "D": [np.nan] * 4,  # nothing
        }
    )
    anyf = cp.composite_raw(r, "any_family")
    allf = cp.composite_raw(r, "all_families")
    assert anyf.notna().tolist() == [True, True, True, False]
    assert allf.notna().tolist() == [False, False, True, False]
    # the family score is the mean of the members a stock has, never a filled zero
    assert anyf.iloc[0] == pytest.approx(0.4)
    assert anyf.iloc[2] == pytest.approx(((0.1 + 0.3) / 2 - 0.1) / 2)
    comp = cp.composite(r, "any_family")
    assert comp.dropna().between(-0.5, 0.5).all()
    assert comp.iloc[3] != comp.iloc[3]  # NaN stays NaN
    with pytest.raises(ValueError):
        cp.composite_raw(r, "zero_fill")


def test_coverage_patterns():
    r = _ranked({"A": [0.1, 0.1, 0.1, 0.1], "B": [np.nan, np.nan, 0.1, np.nan], "C": [np.nan] * 4})
    p = cp.coverage_patterns(r)
    assert p["gp op roa nsi"] == pytest.approx(1 / 3)
    assert p["roa"] == pytest.approx(1 / 3)
    assert p["none"] == pytest.approx(1 / 3)


def _close(n_days=80, syms=("A", "B", "C", "D", "E")):
    idx = pd.bdate_range("2020-01-01", periods=n_days)
    return pd.DataFrame(100.0, index=idx, columns=list(syms))


def test_score_weights_equal_tilt_and_unscored_names():
    close = _close()
    dates = close.resample("ME").last().index
    dates = close.index[close.index.isin([close.loc[:d].index[-1] for d in dates])]
    scores = pd.DataFrame(
        {"A": 0.5, "B": 0.25, "C": -0.5, "D": np.nan}, index=dates
    )  # E is not in the panel, D is not scored
    elig = pd.DataFrame(True, index=close.index, columns=close.columns)
    eq = score_weights(close, eligible=elig, fundamental_scores=scores, construction="equal")
    assert eq.sum(axis=1).to_numpy() == pytest.approx(1.0)
    assert (eq[["D", "E"]].fillna(0) == 0).all().all()
    assert eq["A"].iloc[0] == pytest.approx(1 / 3)
    tilt = score_weights(close, eligible=elig, fundamental_scores=scores, construction="tilt")
    assert (tilt.reindex(columns=["D", "E"]).fillna(0) == 0).all().all()
    assert tilt["A"].iloc[0] > tilt["B"].iloc[0] >= tilt["C"].iloc[0]
    # an ineligible name is not held even with a score
    elig2 = elig.copy()
    elig2["A"] = False
    eq2 = score_weights(close, eligible=elig2, fundamental_scores=scores, construction="equal")
    assert (eq2["A"].fillna(0) == 0).all()


def test_parse_ff5_daily_csv():
    text = "header line\n,Mkt-RF,SMB,HML,RMW,CMA,RF\n20200102,  0.86, -0.97, -0.37, 0.20, -0.10, 0.006\n"
    text += "20200103,-0.67,0.30,0.00,-0.12,0.10,0.006\n\n Copyright 2026\n"
    f = parse_ff5_daily_csv(text)
    assert list(f.columns[:7]) == ["session", "mkt_rf", "smb", "hml", "rmw", "cma", "rf"]
    assert len(f) == 2
    assert f["mkt_rf"].iloc[0] == pytest.approx(0.0086)
    assert f["rf"].iloc[1] == pytest.approx(0.00006)
    with pytest.raises(ValueError):
        parse_ff5_daily_csv("no rows here")


def test_variants_pair_every_portfolio_with_a_matching_benchmark():
    v = a3.variants(a3.PRIMARY_RULE)
    assert next(iter(v)) == "primary"  # the primary is logged first in the locked look
    for name, x in v.items():
        if x["bench"] is None:
            assert x["construction"] == "equal"
            continue
        b = v[x["bench"]]
        assert b["construction"] == "equal"
        # same costs, same delisting returns and the same scored names as its benchmark
        assert (b["spread"], b["delisting"]) == (x["spread"], x["delisting"])
        if name != "sector_neutral":
            assert b["score"] == x["score"]
    assert v["alt_rule"]["score"] == f"comp_{a3.other_rule(a3.PRIMARY_RULE)}"


def test_confirm_refuses_without_the_flag(capsys):
    assert a3.main(["confirm"]) == 2
    assert "--confirm-locked" in capsys.readouterr().out


def test_confirm_refuses_without_committed_prereg(monkeypatch, capsys):
    monkeypatch.setattr(a3.a2, "prereg_committed", lambda path: False)
    assert a3.main(["confirm", "--confirm-locked"]) == 2
    assert a3.PREREG in capsys.readouterr().out


def test_confirm_refuses_a_draft_prereg(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(a3.a2, "prereg_committed", lambda path: True)
    monkeypatch.setattr(a3, "ROOT", tmp_path)
    (tmp_path / "p.md").write_text("# A-3\nStatus: DRAFT for review\n")
    monkeypatch.setattr(a3, "PREREG", "p.md")
    assert a3.main(["confirm", "--confirm-locked"]) == 2
    assert "draft" in capsys.readouterr().out
    (tmp_path / "p.md").write_text("# A-3\nStatus: approved by Brian on 2026-12-17\n")
    assert a3.prereg_approved("p.md")


def test_decision_rule():
    rng = np.random.default_rng(1)
    pos = pd.Series(rng.normal(0.004, 0.002, 60))
    d = a3.decide(3.0, 0.02, pos)
    assert d["information"]["confirmed"] is True
    assert d["economic"]["reading"] == "confirmed"
    flat = pd.Series(rng.normal(0.0, 0.0005, 60))
    d = a3.decide(0.5, 0.002, flat)
    assert d["information"]["confirmed"] is False
    assert d["economic"]["reading"] == "no_meaningful_edge"
    noisy = pd.Series(rng.normal(0.0, 0.02, 60))
    assert a3.decide(None, None, noisy)["economic"]["reading"] == "inconclusive"
