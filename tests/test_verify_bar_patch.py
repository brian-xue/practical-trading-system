import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import patch_missing_bars as pm
import verify_bar_patch as vb

DAYS = pd.bdate_range("2019-01-02", periods=8)


def _bars(sym, days, close, fetched="2026-12-12"):
    return pd.DataFrame(
        {
            "symbol": sym,
            "session": days,
            "open": close,
            "high": close,
            "low": close,
            "close": close,
            "volume": 1.0,
            "adjustment": "all",
            "feed": "sip",
            "source": "alpaca",
            "fetched_at": pd.Timestamp(fetched, tz="UTC"),
        }
    )


def _patched():
    parent = pd.concat(
        [
            _bars("KO", DAYS, np.linspace(50, 51, 8)),
            _bars("IP", DAYS[:4], [np.nan] * 4),
            _bars("IP", DAYS[4:], [40.0, 40.4, 40.1, 40.6]),
        ],
        ignore_index=True,
    )
    spells = pd.DataFrame({"symbol": ["IP"], "start": [DAYS[0]], "end": [pd.NaT]})

    def fetch(sym, start, end, asof):
        return _bars(sym, DAYS, [39.0, 39.5, 39.2, 40.2, 99.0, 99.0, 99.0, 99.0], fetched="2026-12-18")

    out, _, prov = pm.patch_bars(parent, spells, ["IP"], {}, fetch, DAYS[0], DAYS[-1])
    return parent, out, prov, spells


def test_patch_passes_immutability_and_provenance():
    parent, out, prov, _ = _patched()
    im = vb.immutability(parent, out, prov)
    assert im["pass"] and im["rows_new_or_different"] == 4 and im["provenance_rows"] == 4


def test_a_changed_usable_row_fails_immutability():
    parent, out, prov, _ = _patched()
    bad = out.copy()
    bad.loc[(bad["symbol"] == "KO") & (bad["session"] == DAYS[2]), "close"] = 1.0
    im = vb.immutability(parent, bad, prov)
    assert not im["pass"] and im["usable_parent_rows_changed"] == 1


def test_boundary_between_original_and_patched_rows_is_measured():
    _, out, prov, _spells = _patched()
    b = vb.boundaries(out, prov)["IP"]
    assert len(b["boundaries"]) == 1 and b["boundaries"][0]["into"] == "original"
    assert abs(b["boundaries"][0]["move"] - np.log(40.0 / 40.2)) < 1e-4 and not b["flagged"]
    assert vb.conventions(out, prov)["pass"]


def test_jump_flag_catches_a_wrong_company_level():
    rows = _bars("XYZ", DAYS, [10, 10.1, 10.2, 30, 30.2, 30.1, 30, 30.3])
    spells = pd.DataFrame({"symbol": ["XYZ"], "start": [DAYS[0]], "end": [pd.NaT]})
    j = vb.jumps(rows, spells, ["XYZ"])["XYZ"]
    assert j["flagged"] and j["flagged"][0]["session"] == str(DAYS[3].date())


def test_adjustment_check_accepts_a_constant_ratio_and_rejects_drift():
    parent = _bars("KO", pd.bdate_range("2019-01-02", periods=5), [50.0, 51, 52, 53, 54])

    def same_scale(sym, start, end):
        return parent.assign(close=parent["close"] * 0.98)

    def drift(sym, start, end):
        return parent.assign(close=parent["close"] * np.linspace(0.9, 1.0, 5))

    assert vb.adjustment_check(parent, same_scale, ("KO",))["pass"]
    assert not vb.adjustment_check(parent, drift, ("KO",))["pass"]
