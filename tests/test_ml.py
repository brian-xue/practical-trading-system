"""H-6: features, labels, walk-forward purge, causality and the pipeline on synthetic data."""

import itertools

import numpy as np
import pandas as pd

from pts.causality import check_causal
from pts.data.checks import expected_sessions
from pts.data.panel import build_member_panel
from pts.data.store import write_snapshot
from pts.data.synthetic import add_synthetic_edgar, make_synthetic, make_synthetic_members
from pts.experiment import run
from pts.ml.features import FEATURES, build_dataset, rank_normalize
from pts.ml.walkforward import information_coefficients, walk_forward_predict
from pts.strategies.cross_section import _decision_dates
from pts.strategies.ml_rank import composite_rank_weights, ml_rank_weights

SESSIONS = expected_sessions(pd.Timestamp("2016-01-04"), pd.Timestamp("2019-12-31"))


def _synthetic():
    _etf, factors = make_synthetic(SESSIONS, seed=5)
    bars, spells = make_synthetic_members(SESSIONS, 40, seed=5)
    bars, issuers, events, purchases = add_synthetic_edgar(bars, spells, SESSIONS, seed=5)
    return bars, spells, factors, issuers, events, purchases


def _panel():
    bars, spells, _f, _i, events, purchases = _synthetic()
    panel = build_member_panel(bars, spells, start=SESSIONS[0], end=SESSIONS[-1])
    return panel, events, purchases


def test_rank_normalize_is_centred_and_ignores_masked_names():
    idx = pd.DatetimeIndex(["2020-01-31"])
    x = pd.DataFrame([[1.0, 2.0, 3.0, 100.0]], index=idx, columns=list("ABCD"))
    mask = pd.DataFrame([[True, True, True, False]], index=idx, columns=x.columns)
    r = rank_normalize(x, mask)
    assert np.allclose(r.iloc[0, :3], [-1 / 3, 0.0, 1 / 3]) and np.isnan(r.iloc[0, 3])


def test_dataset_label_is_next_period_and_features_are_bounded():
    panel, events, purchases = _panel()
    dates = _decision_dates(panel.eligible, "ME")
    data = build_dataset(
        panel.close,
        close_raw=panel.close_raw,
        eligible=panel.eligible,
        member=panel.member,
        dates=dates,
        volume=panel.volume,
        earnings_events=events,
        insider_purchases=purchases,
    )
    assert data[FEATURES].abs().max().max() <= 0.5
    t, nxt = dates[20], dates[21]
    row = data.xs(t, level="date")
    s = row.index[0]
    expect = panel.close.at[nxt, s] / panel.close.at[t, s] - 1.0
    assert abs(row.at[s, "fwd"] - expect) < 1e-12
    assert (row["label_end"] == nxt).all()
    assert data.xs(dates[-1], level="date")["label"].isna().all()
    assert (data["ear_latest"] != 0).any() and (data["insider_n_126"] != 0).any()


def test_walk_forward_purges_rows_whose_label_is_not_yet_known_and_learns_a_planted_signal():
    rng = np.random.default_rng(0)
    dates = pd.date_range("2015-01-31", periods=72, freq="ME")
    names = [f"S{i}" for i in range(80)]
    idx = pd.MultiIndex.from_product([dates, names], names=["date", "symbol"])
    x = rng.uniform(-0.5, 0.5, size=len(idx))
    data = pd.DataFrame({"a": x, "b": rng.uniform(-0.5, 0.5, size=len(idx))}, index=idx)
    data["label"] = x + rng.normal(0, 0.2, len(idx))
    data["fwd_excess"] = data["label"]
    ends = dict(itertools.pairwise(dates))
    data["label_end"] = [ends.get(d, pd.NaT) for d in idx.get_level_values("date")]
    for model in ("gbm", "ridge"):
        pred = walk_forward_predict(
            data, ["a", "b"], model=model, first_oos="2017-01-01", min_train_periods=24
        )
        for f in pred.attrs["fits"]:
            assert f["last_label_end"] <= f["fit_date"]
        assert pred.attrs["fits"][0]["fit_date"] == "2017-01-31"
        assert (
            pred.attrs["fits"][0]["train_dates"] == 24
        )  # 2015-01..2016-12; Dec's label ends at the fit date
        ic = information_coefficients(data, pred)
        assert ic.mean() > 0.5


def test_ml_and_composite_decisions_do_not_use_future_data():
    panel, events, purchases = _panel()

    def strategy(fn, **kw):
        def f(close):
            idx = close.index
            return fn(
                close,
                eligible=panel.eligible.loc[idx],
                close_raw=panel.close_raw.loc[idx],
                member=panel.member.loc[idx],
                volume=panel.volume.loc[idx],
                earnings_events=events,
                insider_purchases=purchases,
                first_oos="2018-07-01",
                **kw,
            )

        return f

    probes = list(_decision_dates(panel.eligible, "ME")[[20, 26, 34]])
    ml = strategy(ml_rank_weights, model="ridge", min_train_periods=12)
    assert check_causal(ml, panel.close, probes) == []
    assert check_causal(strategy(composite_rank_weights), panel.close, probes) == []


def test_h6_pipeline_runs_on_synthetic_snapshot(tmp_path):
    bars, spells, factors, issuers, events, purchases = _synthetic()
    snap = write_snapshot(
        {
            "bars": bars,
            "factors": factors,
            "membership": spells,
            "issuers": issuers,
            "earnings_events": events,
            "insider_purchases": purchases,
        },
        {"synthetic": True, "config": {"name": "sp500_edgar_synthetic"}},
        root=tmp_path / "snaps",
    )
    base = {
        "name": "t",
        "hypothesis": "H-6",
        "data": {
            "snapshot": snap.name,
            "start": "2016-01-04",
            "end": "2019-12-31",
            "first_decision": "2018-07-31",
        },
        "membership_universe": {"extra_symbols": ["SPY", "RSP"]},
        "costs": {"half_spread_bps": 3.0},
        "benchmarks": {"ew": {"kind": "equal_weight_eligible"}},
    }
    for strat in (
        {"name": "ml_rank", "params": {"model": "gbm", "first_oos": "2018-07-01", "min_train_periods": 12}},
        {"name": "ml_rank", "params": {"model": "ridge", "first_oos": "2018-07-01", "min_train_periods": 12}},
        {"name": "composite_rank", "params": {"first_oos": "2018-07-01"}},
    ):
        rec = run(
            {**base, "strategy": strat},
            data_root=tmp_path / "snaps",
            ledger_path=tmp_path / "trials.jsonl",
            runs_root=tmp_path / "runs",
        )
        assert rec["synthetic_data"] and rec["window"]["start"] >= "2018-07-31"
        assert set(rec["results"]) == {"strategy", "ew"}
