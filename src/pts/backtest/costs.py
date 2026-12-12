"""Transaction-cost model: commission + half-spread + square-root impact + sell-side fees.

Cost of trading notional |q| dollars in one name:

    commission  = max(per_share * shares, min_commission)   (Alpaca equities/ETFs: 0)
    spread      = half_spread_bps / 1e4 * |q|
    impact      = impact_coef * daily_vol * sqrt(|q| / adv_dollars) * |q|
    sell fees   = sell_fee_bps / 1e4 * |q|  on sells (regulatory fees; small)

The square-root form follows the cvxportfolio / Almgren-style model used in the
preliminary research. Defaults are deliberately conservative for liquid ETFs and are
meant to be replaced by measured fills during paper trading (Stage 5).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass(frozen=True)
class CostModel:
    half_spread_bps: float = 2.0
    half_spread_bps_by_symbol: dict[str, float] = field(default_factory=dict)
    impact_coef: float = 0.1
    commission_per_share: float = 0.0
    min_commission: float = 0.0
    sell_fee_bps: float = 0.0

    def half_spread(self, symbol: str) -> float:
        return self.half_spread_bps_by_symbol.get(symbol, self.half_spread_bps) / 1e4

    def cost(
        self,
        symbol: str,
        notional: float,
        price: float,
        *,
        is_sell: bool,
        daily_vol: float = 0.0,
        adv_dollars: float = float("nan"),
    ) -> float:
        q = abs(notional)
        if q == 0:
            return 0.0
        shares = q / price
        commission = max(self.commission_per_share * shares, self.min_commission)
        spread = self.half_spread(symbol) * q
        impact = 0.0
        if self.impact_coef and daily_vol > 0 and adv_dollars and math.isfinite(adv_dollars):
            impact = self.impact_coef * daily_vol * math.sqrt(q / adv_dollars) * q
        fees = self.sell_fee_bps / 1e4 * q if is_sell else 0.0
        return commission + spread + impact + fees

    @classmethod
    def from_dict(cls, d: dict | None) -> CostModel:
        return cls(**(d or {}))
