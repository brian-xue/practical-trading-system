"""Tests for the fixed-capital selection study (pts.selection.capital)."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from pts.selection.capital import CapitalSpec, _port_vol, draw_returns, portfolio_metrics, run, weights
from pts.selection.model import Quality, Research, Setting, draw

ST = Setting(
    "t",
    n=30,
    quality=Quality("gaussian", n_clusters=5, within_corr=0.5),
    research=Research(),
    trade_cost=0.25,
    k=5,
    n_paths=400,
    seed=11,
)


def test_modes_are_long_only_and_unlevered():
    c = draw(ST)
    cs = CapitalSpec()
    _, sig = draw_returns(ST, cs, c)
    sel = c.x > 0.5
    for mode in ("per_opportunity", "fixed_total", "risk_budget", "max_positions", "driver_cap"):
        w = weights(mode, sel, c.x, sig, c.cluster, cs)
        assert (w >= 0).all() and (w.sum(axis=1) <= 1 + 1e-12).all()
        assert (w[~sel] == 0).all()


def test_mode_specific_rules():
    c = draw(ST)
    cs = CapitalSpec(unit=0.1, target_vol=0.12, m_max=3, driver_cap=0.3)
    _, sig = draw_returns(ST, cs, c)
    sel = np.zeros_like(c.x, bool)
    sel[:, :4] = True  # four selected on every path
    assert np.allclose(weights("per_opportunity", sel, c.x, sig, c.cluster, cs).sum(axis=1), 0.4)
    assert np.allclose(weights("fixed_total", sel, c.x, sig, c.cluster, cs).sum(axis=1), 1.0)
    w = weights("max_positions", sel, c.x, sig, c.cluster, cs)
    assert ((w > 0).sum(axis=1) == 3).all() and np.allclose(w[w > 0], 1 / 3)
    w = weights("risk_budget", sel, c.x, sig, c.cluster, cs)
    v = _port_vol(w, sig, c.cluster, cs)
    assert np.all((np.abs(v - 0.12) < 1e-9) | (w.sum(axis=1) > 1 - 1e-9))
    w = weights("driver_cap", sel, c.x, sig, c.cluster, cs)
    wd = w @ np.eye(5)[c.cluster]
    assert wd.max() <= 0.3 + 1e-12


def test_lognormal_returns_mean_and_no_single_name_ruin():
    st = replace(ST, quality=Quality("homogeneous", mean=1.0), n_paths=20000)
    cs = CapitalSpec()
    c = draw(st)
    r, _ = draw_returns(st, cs, c)
    assert (r > -1).all()
    assert abs(r.mean() - np.expm1(cs.edge_scale)) < 4 * r.std() / np.sqrt(r.size) * 3  # clustered draws


def test_crn_nested_in_universe_size():
    a = draw_returns(ST, CapitalSpec(), draw(ST))[0]
    big = replace(ST, n=60)
    b = draw_returns(big, CapitalSpec(), draw(big))[0]
    # the cluster assignment is round-robin over 5 tags in both, so the first 30 names match
    assert np.allclose(a, b[:, :30])


def test_costs_and_cash():
    c = draw(ST)
    cs = CapitalSpec()
    r, sig = draw_returns(ST, cs, c)
    w = np.zeros_like(r)
    m = portfolio_metrics(w, r, c.theta, c.cluster, ST, cs)
    assert (m["log_growth"] == 0).all() and (m["cash"] == 1).all()
    with pytest.raises(ValueError):
        weights("nope", w > 0, c.x, sig, c.cluster, cs)


def test_run_has_reference_and_rows():
    out = run(replace(ST, n_paths=200), CapitalSpec(), ["cash", "topk", "eb_topk"])
    assert len(out["rows"]) == 15 and out["reference"] == ["eb_topk", "fixed_total"]
    ref = next(r for r in out["rows"] if r["policy"] == "eb_topk" and r["mode"] == "fixed_total")
    assert ref["paired_log_growth_vs_ref"] == 0
