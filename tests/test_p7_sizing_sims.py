"""The sizing simulations must use the calculator's own rule, and must not reward holding less."""

from __future__ import annotations

import json
import math
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from pts.research.options_info import hand_card as hc
from pts.research.options_info import sizing_rule as rule
from pts.research.options_info import sizing_sims as s

RESULTS = Path(__file__).resolve().parents[1] / "docs/phase7/results/sizing_recheck.json"
CALIB = {"uniform": 0.777, "cap": 0.0954}


def test_vector_rule_returns_the_calculator_share_count():
    """300 random cards, good and bad, through both code paths."""
    rng = np.random.default_rng(4)
    now, e1, e2 = date(2027, 2, 3), date(2027, 2, 5), date(2027, 2, 12)
    bases = set()
    for i in range(300):
        spot = float(np.round(np.exp(rng.normal(4.6, 0.6)), 2))
        strike = max(round(spot / 2.5), 1) * 2.5
        jump, daily = np.exp(rng.normal(math.log(0.05), 0.6)), np.exp(rng.normal(math.log(0.017), 0.3))
        half = 0.2 if i % 10 == 0 else float(np.exp(rng.normal(math.log(0.02), 0.5)))
        past = np.round(rng.standard_t(4, 8) * 4, 1)
        past = np.where(past == 0, 0.1, past)
        legs, card_legs = [], {}
        for name, e, n in (("expiry_1", e1, 2), ("expiry_2", e2, 7)):
            yrs = (e - now).days / 365
            quoted = s.quotes(spot, strike, yrs, daily * math.sqrt(n - 1), jump, half)
            q = [float(np.squeeze(x)) for x in quoted]
            if i % 15 == 0 and n == 2:
                q[:2] = [x + 0.03 * spot for x in q[:2]]
            legs.append((np.array([strike]), np.array([n]), np.array([yrs]), *(np.array([x]) for x in q)))
            card_legs[name] = {"date": e, "strike": strike, **dict(zip(hc.QUOTES, q, strict=True))}
        card = {"symbol": "ZZZ", "read_at": "2027-02-03 15:50", "report_date": now, "report_when": "after",
                "date_confirmed": True, "share_price": spot, "shares_held": 0,
                "past_moves_pct": [float(x) for x in past], **card_legs}  # fmt: skip
        settings = {"account_value": 100_000, "loss_budget_pct": 1.0, "typical_move_pct": 4.5,
                    "interest_rate_pct": 4.0}  # fmt: skip
        r = hc.evaluate(card, settings)
        imp = s.read_implied_abs(np.array([spot]), legs)
        lim = s.card_limits(np.array([spot]), imp, np.array([np.abs(past).mean() / 100]), 8, 0.045)
        bases.add(r.basis)
        assert (r.basis == "blend") == bool(np.isfinite(imp[0])), (i, r.notes)
        assert r.shares == pytest.approx(lim["both"][0][0], abs=1e-9), i
    assert bases == {"blend", "past_only"}


def test_same_seed_same_paths_and_matched_rules_match():
    a = s.simulate(s.WORLDS["strong"], seed=9, paths=200)
    b = s.simulate(s.WORLDS["strong"], seed=9, paths=200)
    assert np.array_equal(a.x, b.x) and np.array_equal(a.limits["both"][0], b.limits["both"][0])
    pos = s.positions(a, CALIB, 1)
    target = pos["calculator (fixed 50/50)"].mean()
    for k, v in pos.items():
        assert (v <= pos["no adjustment"] + 1e-12).all(), k  # the calculator never says "buy more"
        if "matched" in k:
            assert v.mean() == pytest.approx(target, rel=1e-6)


def test_limits_do_not_see_the_report():
    """Changing what happens at the last report can't change any limit set before it."""
    w = s.with_(s.WORLDS["strong"], nu=4.0)
    e = s.simulate(w, seed=3, paths=50, seasons=4)
    f = s.simulate(s.with_(w, drift=0.002), seed=3, paths=50, seasons=4)
    f.x[:, -1] = -0.5
    assert np.array_equal(s.positions(e, CALIB, 1)["calculator (fixed 50/50)"],
                          s.positions(f, CALIB, 1)["calculator (fixed 50/50)"])  # fmt: skip


def test_matched_comparison_separates_information_from_holding_less():
    good = s.compare(s.WORLDS["strong"], CALIB, seed=77, paths=600)
    bad = s.compare(s.WORLDS["misleading"], CALIB, seed=78, paths=600)
    k, f = "calculator minus matched past reports", "loss beyond budget per report, bp"
    g, b = good["pairs"][k][f], bad["pairs"][k][f]
    assert g["mean"] < -5 * g["se"] and b["mean"] > 3 * b["se"]
    raw = bad["pairs"]["calculator minus past reports only"][f]
    assert raw["mean"] < 0  # looks helpful until the exposure is matched


@pytest.mark.parametrize("kind", s.SHAPES)
def test_unit_moves_have_sd_one(kind):
    x = s.unit_moves(kind, np.random.default_rng(1), 2_000_000)
    assert abs(x.mean()) < 0.01 and x.std() == pytest.approx(1, abs=0.05)


def test_conversions_recover_average_moves():
    for k, r in s.conversions().items():
        assert r["calculator average / true"] == pytest.approx(1, abs=0.015), k
        expect = 1.128 if k.startswith("normal") else 1.0
        assert r["calculator SD / true"] == pytest.approx(expect, abs=0.025), k


def test_saved_results_support_the_published_claims():
    d = json.loads(RESULTS.read_text())
    w = d["worlds"]
    parts = {k: v["share of the reduction in loss beyond budget"] for k, v in w.items()}
    for v in parts.values():
        assert sum(v.values()) == pytest.approx(1)
        assert 0.55 < v["holding less, evenly"] < 0.8
    assert 0.1 < parts["strong"]["option prices"] < 0.2
    assert parts["misleading"]["option prices"] < 0 and parts["noise"]["option prices"] < 0
    old = [
        v["fitted weights, rescaled (old)"]["reports for 80% power"]
        for v in d["sample sizes, old table"].values()
    ]
    assert old == [153, 213, 375, 616]
    m = d["size threshold"]["multiples of the budget"]
    assert m["3 x budget"]["chance over budget, unknown stock"] < 0.004
    assert rule.max_weight(0.01, 0.2) == pytest.approx(0.0303, abs=1e-4)
