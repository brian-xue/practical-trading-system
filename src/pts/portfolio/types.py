"""Typed inputs and outputs of the Phase 3 portfolio layer (M1).

Units used everywhere in this package:

- **Portfolio weight**: value of a holding divided by total portfolio equity, both
  marked at the same price. All constraints and ``PortfolioTargets`` use these units.
- **Sleeve weight**: value of a holding divided by that sleeve's own equity. A
  ``SleeveTarget`` uses these units, so a strategy does not need to know its budget.
- **Budget**: the fraction of portfolio equity assigned to a sleeve at a rebalance.

Terminology fixed by the 2026-12-23 design amendment: *invested weight* is the value
held; *scenario loss* is the loss under one named stress move; *maximum possible loss*
for a long-only, unlevered stock position is its whole invested value. Nothing in M1/M2
computes capital at risk; those quantities belong to M3+.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

import pandas as pd

CASH = "__cash__"  # name of the residual (unassigned) cash account


@dataclass(frozen=True)
class Tolerances:
    """Numerical tolerances for reconciliation checks (absolute dollars unless noted)."""

    dollars: float = 1e-6  # per account, for cash/equity identities
    relative: float = 1e-9  # relative to portfolio equity, for the same identities
    shares: float = 1e-9  # per position
    weight: float = 1e-9  # for constraint checks on weights

    def money(self, scale: float) -> float:
        return self.dollars + self.relative * abs(scale)


@dataclass(frozen=True)
class SleeveTarget:
    """What one sleeve wants to hold, in sleeve weights (each >= 0, sum <= 1).

    Semantics (see docs/phase3/INTERFACES.md):
    - an asset absent from ``weights`` is a target of zero (sell it);
    - ``weights={}`` means the sleeve wants to be all cash;
    - a sleeve with *no* SleeveTarget on a rebalance date is **unchanged**: it keeps its
      shares and its capital, and is not traded.
    """

    sleeve: str
    weights: Mapping[str, float]

    def __post_init__(self) -> None:
        for a, w in self.weights.items():
            if not (w >= 0):  # also catches NaN
                raise ValueError(f"sleeve {self.sleeve}: weight for {a} must be >= 0, got {w}")
        if sum(self.weights.values()) > 1 + 1e-9:
            raise ValueError(f"sleeve {self.sleeve}: sleeve weights sum above 1")


@dataclass(frozen=True)
class Opportunity:
    """Future-facing input from a signal or thesis. M2 allocators use only ``eligible``.

    ``expected_return`` and ``scenario_loss`` are carried for M3+ and are ignored by
    every M2 allocator (an inverse-volatility rule cannot infer an expected return from
    volatility; see the design amendment, section 3).
    """

    asset: str
    sleeve: str
    eligible: bool
    drivers: frozenset[str] = frozenset()
    expected_return: float | None = None  # per holding period; unused in M2
    scenario_loss: float | None = None  # loss fraction under a named stress; unused in M2
    note: str = ""


@dataclass(frozen=True)
class Budget:
    """Sleeve budgets as fractions of portfolio equity. The rest is residual cash."""

    fractions: Mapping[str, float]

    def __post_init__(self) -> None:
        for s, b in self.fractions.items():
            if not (0 <= b <= 1):
                raise ValueError(f"budget for {s} must be in [0, 1], got {b}")
        if sum(self.fractions.values()) > 1 + 1e-9:
            raise ValueError("budgets sum above 1 (no leverage)")

    @property
    def residual(self) -> float:
        return max(0.0, 1.0 - sum(self.fractions.values()))


@dataclass(frozen=True)
class DriverLimit:
    """Cap on the summed portfolio weight of all assets tagged with ``driver``."""

    driver: str
    max_weight: float


@dataclass(frozen=True)
class ConstraintSet:
    """Hard target constraints. Every limit is optional; ``None`` disables it.

    All limits are in portfolio weights, measured on targets at the decision close.
    ``max_adv_fraction`` caps a target position's value at that fraction of the asset's
    trailing average daily dollar volume (lagged one day), using decision-time equity.
    Drivers are binary tags: ``drivers[asset]`` is the set of drivers the asset belongs
    to; one asset may belong to several drivers, and drivers may overlap.
    """

    long_only: bool = True  # always enforced in M2; kept explicit for readability
    max_gross: float | None = 1.0
    max_single_name: float | None = None
    driver_limits: tuple[DriverLimit, ...] = ()
    drivers: Mapping[str, frozenset[str]] = field(default_factory=dict)
    max_adv_fraction: float | None = None

    def __post_init__(self) -> None:
        if not self.long_only:
            raise ValueError("M2 supports long-only portfolios only")
        if self.max_gross is not None and not (0 <= self.max_gross <= 1):
            raise ValueError("max_gross must be in [0, 1] (no leverage)")


@dataclass(frozen=True)
class PortfolioTargets:
    """Output of allocation + constraints for one decision date.

    ``weights[sleeve][asset]`` is a **portfolio** weight. ``budgets[sleeve]`` is the
    capital assigned to the sleeve as a fraction of portfolio equity; a sleeve's holdings
    may sum to less than its budget (the gap is cash inside the sleeve). Sleeves absent
    from both mappings are unchanged on this date.
    """

    date: pd.Timestamp
    weights: Mapping[str, Mapping[str, float]]
    budgets: Mapping[str, float]

    def __post_init__(self) -> None:
        if set(self.weights) - set(self.budgets):
            raise ValueError("every sleeve with weights needs a budget")
        for s, b in self.budgets.items():
            if not (0 <= b <= 1):  # also rejects NaN (2026-12-23 audit)
                raise ValueError(f"budget for sleeve {s} must be in [0, 1], got {b}")
        for s, ws in self.weights.items():
            if any(not (w >= -1e-12) or w == float("inf") for w in ws.values()):
                raise ValueError(f"target weights in sleeve {s} must be finite and >= 0")
            tot = sum(ws.values())
            if tot > self.budgets[s] + 1e-9:
                raise ValueError(f"sleeve {s}: weights {tot:.6g} exceed budget {self.budgets[s]:.6g}")
        if sum(self.budgets.values()) > 1 + 1e-9:
            raise ValueError("budgets sum above 1")

    def asset_totals(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for ws in self.weights.values():
            for a, w in ws.items():
                out[a] = out.get(a, 0.0) + w
        return out

    def sleeve_weights(self, sleeve: str) -> dict[str, float]:
        """Weights inside the sleeve (divided by its budget); empty if the budget is 0."""
        b = self.budgets[sleeve]
        if b <= 0:
            return {}
        return {a: w / b for a, w in self.weights.get(sleeve, {}).items()}


@dataclass
class SleeveState:
    cash: float = 0.0
    shares: dict[str, float] = field(default_factory=dict)

    def value(self, px: Mapping[str, float]) -> float:
        return self.cash + sum(q * px[a] for a, q in self.shares.items() if q)


@dataclass
class PortfolioState:
    """Virtual sleeve books plus the residual cash account. Positions in shares."""

    sleeves: dict[str, SleeveState]
    residual_cash: float

    @classmethod
    def all_cash(cls, initial_cash: float, sleeves: list[str] | tuple[str, ...] = ()) -> PortfolioState:
        return cls({s: SleeveState() for s in sleeves}, float(initial_cash))

    @property
    def cash(self) -> float:
        return self.residual_cash + sum(s.cash for s in self.sleeves.values())

    def positions(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for st in self.sleeves.values():
            for a, q in st.shares.items():
                out[a] = out.get(a, 0.0) + q
        return out

    def equity(self, px: Mapping[str, float]) -> float:
        return self.cash + sum(q * px[a] for a, q in self.positions().items() if q)

    def sleeve_equity(self, sleeve: str, px: Mapping[str, float]) -> float:
        return self.sleeves[sleeve].value(px)

    def copy(self) -> PortfolioState:
        return PortfolioState(
            {k: SleeveState(v.cash, dict(v.shares)) for k, v in self.sleeves.items()},
            self.residual_cash,
        )
