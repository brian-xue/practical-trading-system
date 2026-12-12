import math

from pts.backtest.costs import CostModel


def test_spread_only():
    m = CostModel(half_spread_bps=2.0, impact_coef=0.0)
    assert math.isclose(m.cost("SPY", 10_000, 500.0, is_sell=False), 2.0)


def test_symbol_override_and_sell_fee():
    m = CostModel(
        half_spread_bps=2.0,
        half_spread_bps_by_symbol={"DBC": 5.0},
        impact_coef=0.0,
        sell_fee_bps=0.3,
    )
    assert math.isclose(m.cost("DBC", 10_000, 20.0, is_sell=True), 5.0 + 0.3)


def test_sqrt_impact_hand_calc():
    m = CostModel(half_spread_bps=0.0, impact_coef=0.1)
    # 0.1 * 1% vol * sqrt(1e5 / 1e8) * 1e5 = 0.1 * 0.01 * 0.0316228 * 1e5 = 3.16228
    c = m.cost("X", 100_000, 10.0, is_sell=False, daily_vol=0.01, adv_dollars=1e8)
    assert math.isclose(c, 0.1 * 0.01 * math.sqrt(1e-3) * 1e5)


def test_commission_minimum():
    m = CostModel(half_spread_bps=0.0, impact_coef=0.0, commission_per_share=0.005, min_commission=1.0)
    assert math.isclose(m.cost("X", 1_000, 100.0, is_sell=False), 1.0)  # 10 sh * .005 < 1
    assert math.isclose(m.cost("X", 100_000, 100.0, is_sell=False), 5.0)
