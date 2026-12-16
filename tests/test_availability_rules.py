import importlib.util
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from pts.data import availability as av
from pts.data.store import write_snapshot
from pts.data.synthetic import make_synthetic_members

ROOT = Path(__file__).resolve().parents[1]


def _load(name):
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_every_dataset_needs_a_rule():
    for name in ["bars", "factors", "membership", "membership_iwm", "holdings", "earnings_events"]:
        assert av.availability_rule(name)["status"] in {"exact", "date_only", "assumed", "effective"}
    with pytest.raises(KeyError):
        av.availability_rule("options_quotes")


def test_factor_rule_is_month_after_end():
    f = pd.DataFrame({"session": pd.to_datetime(["2020-01-02", "2020-01-31", "2020-02-03"])})
    pub = av.public_from("factors", f).dt.tz_convert(av.NY)
    assert [str(d.date()) for d in pub] == ["2020-02-29", "2020-02-29", "2020-03-31"]
    assert all(d.hour == 16 for d in pub)


def test_date_only_is_end_of_day_and_lookahead_check():
    ins = pd.DataFrame({"filing_date": pd.to_datetime(["2021-05-03"])})
    pub = av.public_from("insider_purchases", ins)
    same_close = pd.Series([pd.Timestamp("2021-05-03 16:00", tz=av.NY)])
    next_close = pd.Series([pd.Timestamp("2021-05-04 16:00", tz=av.NY)])
    assert av.lookahead_violations(pub, same_close).all()
    assert not av.lookahead_violations(pub, next_close).any()
    assert av.lookahead_violations(pd.Series([pd.NaT]), next_close).all()


def test_fund_spells_use_filing_dates():
    fd = {
        pd.Timestamp("2020-03-31"): pd.Timestamp("2020-05-28"),
        pd.Timestamp("2020-06-30"): pd.Timestamp("2020-08-27"),
    }
    spells = pd.DataFrame(
        {
            "symbol": ["A", "B"],
            "start": pd.to_datetime(["2020-03-31", "2020-06-30"]),
            "end": [pd.Timestamp("2020-06-30"), pd.NaT],
        }
    )
    out = av.spell_public_from(spells, fd)
    assert str(out["start_public"].dt.tz_convert(av.NY)[0].date()) == "2020-05-28"
    assert str(out["end_public"].dt.tz_convert(av.NY)[0].date()) == "2020-08-27"
    assert out["end_public"].isna()[1]
    with pytest.raises(ValueError):
        av.spell_public_from(spells, None)


def test_availability_script(tmp_path):
    sessions = pd.bdate_range("2019-01-01", periods=900)
    bars, spells = make_synthetic_members(sessions, n_stocks=6)
    extra = pd.DataFrame({"session": sessions[:5], "x": range(5)})
    snap = write_snapshot(
        {"bars": bars, "membership": spells, "factors": extra, "mystery": extra},
        {"config": {"name": "t"}},
        root=tmp_path / "snaps",
    )
    mod = _load("s2_0_availability")
    assert (
        mod.main(
            [
                "--root",
                str(tmp_path / "snaps"),
                "--out",
                str(tmp_path / "out"),
                "--filing-dates",
                str(tmp_path / "none.json"),
            ]
        )
        == 0
    )
    rep = json.loads((tmp_path / "out" / f"availability__{snap.name}.json").read_text())
    assert rep["missing_rule"] == ["mystery"]
    assert rep["datasets"]["bars"]["status"] == "exact"
    assert rep["datasets"]["bars"]["lag_days"]["max"] == 0
    assert rep["datasets"]["factors"]["lag_days"]["min"] >= 28
