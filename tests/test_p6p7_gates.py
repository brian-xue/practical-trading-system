"""Revision 3 checks for the E7-2 gate and the instrument claim counts in scripts/p6p7_calcs.py."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("p6p7_calcs", ROOT / "scripts" / "p6p7_calcs.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_company_clustering_fails_with_shared_season_shock():
    g = _load().e7_2_season_gate(reps=6_000)
    fp = g["rev2_company_clustered_81_events_false_pass"]
    assert 0.03 < fp["0.0"] < 0.07
    assert fp["0.1"] > 0.15 and fp["0.2"] > fp["0.1"]


def test_season_mean_test_keeps_false_pass_near_5pct():
    g = _load().e7_2_season_gate(reps=6_000)
    for by_rho in g["rev3_false_pass"].values():
        for v in by_rho.values():
            assert 0.035 < v < 0.068


def test_season_mde_grows_with_rho_and_shrinks_with_seasons():
    g = _load().e7_2_season_gate(reps=1_000)["rev3_mde_sd_units"]
    for by_rho in g.values():
        vals = [by_rho[r] for r in ("0.0", "0.05", "0.1", "0.2")]
        assert vals == sorted(vals)
    assert g["16"]["0.1"] < g["12"]["0.1"] < g["8"]["0.1"] < g["4"]["0.1"]


def _row(ratio, p, window, expiry, vals):
    return {
        "iv_ratio_to_fair": ratio,
        "p_right": p,
        "catalyst_window": window,
        "expiry": expiry,
        "instruments": {n: {"mean_log_acct_risk_budget": v} for n, v in vals.items()},
    }


def test_instrument_claim_counts_separates_beats_stock_from_best():
    rows = [
        _row(1.0, 0.4167, [0.25, 0.75], 2.0, {"stock": 1.0, "sector_etf": 3.0, "call_atm": 2.0}),
        _row(1.0, 0.4167, [0.25, 0.75], 0.5, {"stock": 1.0, "sector_etf": 3.0, "call_atm": 0.5}),
        _row(1.0, 0.6, [0.25, 0.75], 1.0, {"stock": 1.0, "sector_etf": 2.0, "call_atm": 4.0, "cash": None}),
    ]
    out = _load().instrument_claim_counts({"rows": rows})
    nv = out["ratio_1.0_no_view"]
    assert nv["cells"] == 2 and nv["best_instrument_counts"] == {"sector_etf": 2}
    assert nv["cells_where_a_call_beats_stock"] == 1
    assert out["ratio_1.0_view"]["best_instrument_counts"] == {"call_atm": 1}
