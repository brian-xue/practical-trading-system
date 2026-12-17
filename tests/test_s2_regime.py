import importlib.util
import json
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("s2_regime_check", ROOT / "scripts/s2_regime_check.py")
rc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rc)


def _bench():
    s = pd.bdate_range("2016-01-04", "2026-12-15")
    rng = np.random.default_rng(1)
    f5 = pd.DataFrame(
        {"session": s, **{c: rng.normal(0.0002, 0.005, len(s)) for c in rc.FACTORS[:-1]}, "rf": 0.0001}
    )
    mom = pd.DataFrame({"session": s, "mom": rng.normal(0, 0.005, len(s))})
    bars = pd.concat(
        [
            pd.DataFrame(
                {"session": s, "symbol": sym, "close": 100 * np.cumprod(1 + rng.normal(0, 0.01, len(s)))}
            )
            for sym in ("SPY", "QUAL", "SPHQ", "RSP")
        ]
    )
    return {"factors5": f5, "momentum_factor": mom, "bars": bars}


def test_monthly_and_spreads():
    b = _bench()
    f = rc.monthly_factors(b)
    assert list(f.columns) == rc.FACTORS
    sp = rc.etf_spreads(b)
    assert {"QUAL_minus_SPY", "SPHQ_minus_SPY", "RSP_minus_SPY"} <= set(sp)
    st = rc.stat(f.loc["2017":"2021", "rmw"])
    assert st["n"] == 60 and np.isfinite(st["t"])


def test_main_writes_split(tmp_path, monkeypatch):
    b = _bench()
    monkeypatch.setattr(rc, "load_snapshot", lambda p: ({}, b))
    monkeypatch.setattr(rc, "resolve_snapshot", lambda s: s)
    rep = {
        "portfolios": {
            "primary": {
                "active_vs_benchmark": {"mean": 0.001},
                "active_factor_exposure": {"alpha": 1e-5, "betas": {"rmw": 0.1, "hml": -0.03}},
            }
        }
    }
    for w in ("discovery", "locked"):
        p = tmp_path / f"{w}.json"
        p.write_text(json.dumps(rep))
        rc.A3[w] = p
    monkeypatch.setattr(rc, "ROOT", tmp_path)
    assert rc.main() == 0
    out = json.loads((tmp_path / "reports/s2_review/regime_check.json").read_text())
    sp = out["windows"]["locked"]["a3_active_split_per_month"]
    assert abs(sp["alpha_monthly"] - 21e-5) < 1e-12
    assert set(sp["factor_contributions"]) == {"rmw", "hml"}


def test_attribution_adds_up():
    disc = {
        "active_mean": 0.0017,
        "alpha_monthly": 0.0010,
        "alpha_t": 1.8,
        "betas": {"rmw": 0.12, "hml": -0.03},
    }
    lock = {
        "active_mean": -0.0002,
        "alpha_monthly": 0.0,
        "alpha_t": 0.01,
        "betas": {"rmw": 0.10, "hml": -0.04},
    }
    fd = {"rmw": {"mean": 0.004, "t": 2.0}, "hml": {"mean": -0.002, "t": -1.0}}
    fl = {"rmw": {"mean": 0.002, "t": 1.0}, "hml": {"mean": 0.003, "t": 1.0}}
    a = rc.attribution(disc, lock, fd, fl)
    total = a["alpha"] + a["premium"] + a["exposure"] + a["unexplained"]
    assert abs(total - a["change_in_active"]) < 1e-12
    assert abs(a["premium_by_factor"]["rmw"] - 0.12 * (0.002 - 0.004)) < 1e-12
    assert abs(a["exposure_by_factor"]["hml"] - (-0.01) * 0.003) < 1e-12
    assert rc.diff_t({"mean": 0.004, "t": 2.0}, {"mean": 0.002, "t": 1.0}) < 0
