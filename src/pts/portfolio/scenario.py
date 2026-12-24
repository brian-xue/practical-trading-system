"""M3.1 scenario risk reporting (reporting only).

This module measures; it never resizes a position, filters an asset or produces a target.
Nothing here reads expected returns or forecasts: every number is a function of holdings,
explicit shock assumptions, driver tags and (optionally) liquidity data.

Units and sign conventions
--------------------------
* A **holding** is a dollar value per ``(sleeve, asset)`` at a stated pricing timestamp.
  Weights are value / ``equity`` where ``equity`` is the stated denominator (cash plus
  holdings at the same marks). Cash carries no shock: in M3.1 it is the riskless asset.
* A **shock** is a simple return applied to an asset's price (``-0.25`` = price falls 25%).
  Shocks must be finite and ``>= -1``: a long position cannot lose more than its value.
* A **scenario loss** is ``L_k = -sum_i w_i * shock_ik`` as a fraction of equity
  (positive = loss). Contributions add exactly to ``L_k`` by asset and by sleeve.
* **Maximum possible loss** for a long-only, unlevered book is the invested weight (every
  position to zero). It is not a scenario and does not depend on any shock assumption.

What a scenario must say
------------------------
A scenario maps assets to shocks **exactly once**. An asset it does not mention takes the
scenario's declared ``default``; with ``default=None`` the shock is *missing*, which is not
the same as zero. A scenario that leaves a held asset missing is reported as incomplete:
its loss is ``None`` and two labelled bounds are given instead (missing at 0, missing at
-100%). Standalone scenarios are never added together: the worst case across scenarios is
a maximum, and a combined stress must be written as its own joint scenario.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field

import pandas as pd

from pts.portfolio.types import PortfolioState, PortfolioTargets, SleeveState

FLOOR_GRID: tuple[float, ...] = (0.20, 0.35, 0.50, 0.75, 1.00)
PORTFOLIO = "__portfolio__"  # sleeve label when only portfolio-level positions are known
_TOL = 1e-9

STAGES = ("pre", "target", "executed", "realized", "drifted")


# ----------------------------------------------------------------------------- holdings


def _check_weights(weights: Mapping[str, Mapping[str, float]], who: str) -> None:
    """Reject invalid weights before negligible ones are dropped: a NaN, infinite or
    negative weight is an input error, not a zero position (fixed 2026-12-24; before, such
    weights were silently filtered out by the ``w > tolerance`` test)."""
    for sl, ws in weights.items():
        for a, w in ws.items():
            if not isinstance(w, (int, float)) or not math.isfinite(w):
                raise ValueError(f"{who}: weight for ({sl}, {a}) must be finite, got {w!r}")
            if w < -_TOL:
                raise ValueError(f"{who}: weight for ({sl}, {a}) is negative ({w}); M3.1 is long-only")


@dataclass(frozen=True)
class Holdings:
    """Dollar holdings per (sleeve, asset) at one pricing timestamp, plus the denominator.

    ``stage`` names what the numbers describe (``pre``, ``target``, ``executed``,
    ``realized``, ``drifted`` or a free label); ``price_basis`` says which prices valued
    them (e.g. ``"decision close"``, ``"fill price"``, ``"valuation close"``).
    """

    stage: str
    as_of: pd.Timestamp
    price_basis: str
    equity: float
    values: Mapping[tuple[str, str], float]
    stale_assets: frozenset[str] = frozenset()  # valued with a carried (stale) mark

    def __post_init__(self) -> None:
        if not (math.isfinite(self.equity) and self.equity > 0):
            raise ValueError(f"equity must be finite and > 0, got {self.equity}")
        for k, v in self.values.items():
            if not (isinstance(k, tuple) and len(k) == 2):
                raise ValueError(f"holding keys are (sleeve, asset) pairs, got {k!r}")
            if not math.isfinite(v) or v < -_TOL:
                raise ValueError(f"holding {k} must be finite and >= 0 (long-only), got {v}")
        if self.invested_value > self.equity * (1 + 1e-9):
            raise ValueError("holdings exceed equity: leverage is outside M3.1")

    # -- constructors
    @classmethod
    def from_state(
        cls,
        state: PortfolioState,
        marks: Mapping[str, float],
        as_of: pd.Timestamp | str,
        stage: str,
        price_basis: str,
        stale_assets: Iterable[str] = (),
    ) -> Holdings:
        """Value a portfolio state's sleeve books at ``marks``. A held asset without a
        valid mark is an error: M3.1 never values a holding at zero for lack of data."""
        vals: dict[tuple[str, str], float] = {}
        for sl, st in state.sleeves.items():
            for a, q in st.shares.items():
                if abs(q) <= _TOL:
                    continue
                if q < 0:
                    raise ValueError(f"short position {sl}/{a}: outside M3.1")
                px = marks.get(a)
                if px is None or not math.isfinite(px) or px <= 0:
                    raise ValueError(f"no valid mark for held asset {a}")
                vals[(sl, a)] = q * px
        eq = state.cash + sum(vals.values())
        return cls(stage, pd.Timestamp(as_of), price_basis, eq, vals, frozenset(stale_assets))

    @classmethod
    def from_positions(
        cls,
        shares: Mapping[str, float],
        marks: Mapping[str, float],
        cash: float,
        as_of: pd.Timestamp | str,
        stage: str,
        price_basis: str,
        stale_assets: Iterable[str] = (),
    ) -> Holdings:
        """Portfolio-level positions only (e.g. ``PortfolioResult.positions`` rows)."""
        st = PortfolioState({PORTFOLIO: SleeveState(0.0, dict(shares))}, float(cash))
        return cls.from_state(st, marks, as_of, stage, price_basis, stale_assets)

    @classmethod
    def from_targets(
        cls, targets: PortfolioTargets, equity: float, price_basis: str = "decision close"
    ) -> Holdings:
        """Target holdings: portfolio weights times decision-time equity."""
        _check_weights(targets.weights, "from_targets")
        vals = {(sl, a): w * equity for sl, ws in targets.weights.items() for a, w in ws.items() if w > _TOL}
        return cls("target", pd.Timestamp(targets.date), price_basis, float(equity), vals)

    @classmethod
    def from_weights(
        cls,
        weights: Mapping[str, Mapping[str, float]],
        as_of: pd.Timestamp | str,
        stage: str = "target",
        price_basis: str = "weights",
        equity: float = 1.0,
    ) -> Holdings:
        _check_weights(weights, "from_weights")
        vals = {(sl, a): w * equity for sl, ws in weights.items() for a, w in ws.items() if w > _TOL}
        return cls(stage, pd.Timestamp(as_of), price_basis, float(equity), vals)

    # -- views
    @property
    def invested_value(self) -> float:
        return float(sum(self.values.values()))

    @property
    def cash_weight(self) -> float:
        return 1.0 - self.invested_value / self.equity

    def asset_weights(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for (_, a), v in self.values.items():
            out[a] = out.get(a, 0.0) + v / self.equity
        return out

    def sleeve_weights(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for (s, _), v in self.values.items():
            out[s] = out.get(s, 0.0) + v / self.equity
        return out

    def sleeves(self) -> list[str]:
        return sorted({s for s, _ in self.values})


# ----------------------------------------------------------------------------- scenarios
@dataclass(frozen=True)
class Scenario:
    """One stress: a shock per asset, each defined exactly once.

    ``kind`` is descriptive (``asset``, ``driver``, ``joint``, ``floor``). ``default`` is
    the shock for assets not in ``shocks``: ``0.0`` states that they do not move,
    ``None`` leaves them missing (unknown), which makes the scenario incomplete for any
    held asset it does not mention.
    """

    name: str
    shocks: Mapping[str, float]
    kind: str = "joint"
    default: float | None = None
    note: str = ""

    def __post_init__(self) -> None:
        for a, s in self.shocks.items():
            _check_shock(s, f"{self.name}/{a}")
        if self.default is not None:
            _check_shock(self.default, f"{self.name}/default")

    def shock(self, asset: str) -> float | None:
        return self.shocks.get(asset, self.default)

    # -- constructors
    @classmethod
    def single_asset(cls, asset: str, shock: float, name: str | None = None) -> Scenario:
        return cls(name or f"{asset} {shock:+.0%}", {asset: shock}, "asset", 0.0)

    @classmethod
    def driver(
        cls,
        driver: str,
        shock: float,
        tags: Mapping[str, Iterable[str]],
        name: str | None = None,
    ) -> Scenario:
        """Every asset tagged ``driver`` moves by ``shock``; untagged assets do not move
        (declared default 0). Each asset appears once, whatever its other tags."""
        members = {a: shock for a, ds in tags.items() if driver in set(ds)}
        return cls(name or f"{driver} {shock:+.0%}", members, "driver", 0.0)

    @classmethod
    def joint(
        cls,
        name: str,
        pairs: Iterable[tuple[str, float]],
        default: float | None = None,
        note: str = "",
    ) -> Scenario:
        """Explicit joint scenario from (asset, shock) pairs. Listing an asset twice is an
        error: the scenario must say what happens to each asset exactly once."""
        out: dict[str, float] = {}
        for a, s in pairs:
            if a in out:
                raise ValueError(f"scenario {name!r} gives asset {a} more than one shock")
            out[a] = s
        return cls(name, out, "joint", default, note)

    @classmethod
    def combined_drivers(
        cls,
        name: str,
        driver_shocks: Mapping[str, float],
        tags: Mapping[str, Iterable[str]],
    ) -> Scenario:
        """Several drivers stressed together. An asset tagged with more than one stressed
        driver takes the **worst** of their shocks, once (not their sum): overlapping tags
        are one exposure, not several. Untagged assets do not move."""
        out: dict[str, float] = {}
        for a, ds in tags.items():
            hit = [driver_shocks[d] for d in set(ds) if d in driver_shocks]
            if hit:
                out[a] = min(hit)
        note = "worst shock per asset across " + ", ".join(sorted(driver_shocks))
        return cls(name, out, "joint", 0.0, note)

    @classmethod
    def floor_all(cls, floor: float, assets: Iterable[str]) -> Scenario:
        """Every listed asset falls by ``floor`` at once."""
        return cls(f"all names -{floor:.0%}", dict.fromkeys(assets, -floor), "floor", 0.0)


def _check_shock(s: float, where: str) -> None:
    if not isinstance(s, (int, float)) or isinstance(s, bool) or not math.isfinite(s):
        raise ValueError(f"shock {where} must be a finite number, got {s!r}")
    if s < -1:
        raise ValueError(f"shock {where} = {s} is below -100%: a long price cannot go negative")


# ----------------------------------------------------------------------------- results
@dataclass(frozen=True)
class ScenarioResult:
    name: str
    kind: str
    complete: bool
    loss: float | None  # fraction of equity, positive = loss; None if incomplete
    by_asset: Mapping[str, float]  # contribution per asset (defined shocks only)
    by_sleeve: Mapping[str, float]
    missing_assets: tuple[str, ...]
    loss_missing_at_zero: float  # bound labels say exactly what was assumed
    loss_missing_at_total_loss: float

    def as_dict(self) -> dict:
        return {
            "name": self.name,
            "kind": self.kind,
            "complete": self.complete,
            "loss": self.loss,
            "by_asset": dict(self.by_asset),
            "by_sleeve": dict(self.by_sleeve),
            "missing_assets": list(self.missing_assets),
            "loss_missing_at_zero": self.loss_missing_at_zero,
            "loss_missing_at_total_loss": self.loss_missing_at_total_loss,
        }


def scenario_loss(h: Holdings, sc: Scenario) -> ScenarioResult:
    by_asset: dict[str, float] = {}
    by_sleeve: dict[str, float] = {}
    missing: dict[str, float] = {}
    for (sl, a), v in sorted(h.values.items()):
        w = v / h.equity
        s = sc.shock(a)
        if s is None:
            missing[a] = missing.get(a, 0.0) + w
            continue
        c = -w * s
        by_asset[a] = by_asset.get(a, 0.0) + c
        by_sleeve[sl] = by_sleeve.get(sl, 0.0) + c
    known = sum(by_asset.values())
    complete = not missing
    return ScenarioResult(
        name=sc.name,
        kind=sc.kind,
        complete=complete,
        loss=known if complete else None,
        by_asset=by_asset,
        by_sleeve=by_sleeve,
        missing_assets=tuple(sorted(missing)),
        loss_missing_at_zero=known,
        loss_missing_at_total_loss=known + sum(missing.values()),
    )


@dataclass(frozen=True)
class Liquidity:
    """Days to exit a position at ``participation`` of average daily dollar volume.
    ``adv_dollars`` is the value known at ``as_of`` (lagged), never a later observation."""

    adv_dollars: Mapping[str, float]
    participation: float = 0.10

    def __post_init__(self) -> None:
        if not (0 < self.participation <= 1):
            raise ValueError("participation must be in (0, 1]")


@dataclass
class RiskReport:
    stage: str
    as_of: pd.Timestamp
    price_basis: str
    equity: float
    invested_weight: float
    cash_weight: float
    gross_exposure: float
    max_possible_loss: float
    asset_weights: dict[str, float]
    sleeve_weights: dict[str, float]
    driver_exposure: dict[str, float]  # each driver's own total; drivers overlap, never sum these
    untagged_weight: float
    scenarios: list[ScenarioResult]
    worst_scenario: tuple[str, float] | None  # max over complete scenarios (never a sum)
    incomplete_scenarios: list[str]
    days_to_exit: dict[str, float | None] = field(default_factory=dict)
    liquidity_missing: list[str] = field(default_factory=list)
    stale_assets: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def scenario(self, name: str) -> ScenarioResult:
        for r in self.scenarios:
            if r.name == name:
                return r
        raise KeyError(name)

    def as_dict(self) -> dict:
        return {
            "stage": self.stage,
            "as_of": str(self.as_of.date()) if self.as_of is not None else None,
            "price_basis": self.price_basis,
            "denominator": "equity = cash + holdings at the same marks",
            "equity": self.equity,
            "invested_weight": self.invested_weight,
            "cash_weight": self.cash_weight,
            "gross_exposure": self.gross_exposure,
            "max_possible_loss": self.max_possible_loss,
            "asset_weights": self.asset_weights,
            "sleeve_weights": self.sleeve_weights,
            "driver_exposure": self.driver_exposure,
            "untagged_weight": self.untagged_weight,
            "scenarios": [r.as_dict() for r in self.scenarios],
            "worst_scenario": list(self.worst_scenario) if self.worst_scenario else None,
            "incomplete_scenarios": self.incomplete_scenarios,
            "days_to_exit": self.days_to_exit,
            "liquidity_missing": self.liquidity_missing,
            "stale_assets": self.stale_assets,
            "notes": self.notes,
        }


def risk_report(
    h: Holdings,
    scenarios: Iterable[Scenario] = (),
    tags: Mapping[str, Iterable[str]] | None = None,
    liquidity: Liquidity | None = None,
) -> RiskReport:
    """Measure one set of holdings. Pure function: it returns numbers and changes nothing."""
    scs = list(scenarios)
    names = [s.name for s in scs]
    if len(set(names)) != len(names):
        raise ValueError("scenario names must be unique")
    tags = {a: frozenset(ds) for a, ds in (tags or {}).items()}
    aw = h.asset_weights()
    invested = h.invested_value / h.equity

    drivers = sorted({d for ds in tags.values() for d in ds})
    dexp = {d: sum(w for a, w in aw.items() if d in tags.get(a, ())) for d in drivers}
    untagged = sum(w for a, w in aw.items() if not tags.get(a))

    res = [scenario_loss(h, s) for s in scs]
    done = [r for r in res if r.complete]
    worst = max(done, key=lambda r: (r.loss, r.name)) if done else None

    dte: dict[str, float | None] = {}
    liq_missing: list[str] = []
    if liquidity is not None:
        for a, w in sorted(aw.items()):
            adv = liquidity.adv_dollars.get(a)
            if adv is None or not math.isfinite(adv) or adv <= 0:
                dte[a] = None
                liq_missing.append(a)
            else:
                dte[a] = w * h.equity / (liquidity.participation * adv)

    notes = []
    if drivers and sum(dexp.values()) > invested + 1e-12:
        notes.append("driver exposures overlap: their sum exceeds invested weight and is not a risk figure")
    if h.stale_assets:
        notes.append("some holdings are valued with carried (stale) marks")
    return RiskReport(
        stage=h.stage,
        as_of=h.as_of,
        price_basis=h.price_basis,
        equity=h.equity,
        invested_weight=invested,
        cash_weight=h.cash_weight,
        gross_exposure=invested,  # long-only: gross = invested; kept separate for M3.2+
        max_possible_loss=invested,
        asset_weights=dict(sorted(aw.items())),
        sleeve_weights=dict(sorted(h.sleeve_weights().items())),
        driver_exposure=dexp,
        untagged_weight=untagged,
        scenarios=res,
        worst_scenario=(worst.name, worst.loss) if worst else None,  # type: ignore[arg-type]
        incomplete_scenarios=[r.name for r in res if not r.complete],
        days_to_exit=dte,
        liquidity_missing=liq_missing,
        stale_assets=sorted(h.stale_assets),
        notes=notes,
    )


# ----------------------------------------------------------------------------- stages
def compare_stages(reports: Mapping[str, RiskReport], reference: str = "target") -> pd.DataFrame:
    """One row per stage: invested weight, worst scenario and each scenario's loss, plus
    the difference from ``reference`` (residual exposure left by constrained execution or
    by drift). Stages keep their own timestamps and price bases."""
    rows = []
    ref = reports.get(reference)
    for stage, r in reports.items():
        row: dict = {
            "stage": stage,
            "as_of": r.as_of,
            "price_basis": r.price_basis,
            "invested_weight": r.invested_weight,
            "cash_weight": r.cash_weight,
            "max_single_name": max(r.asset_weights.values(), default=0.0),
            "worst_scenario_loss": r.worst_scenario[1] if r.worst_scenario else None,
        }
        for d, v in r.driver_exposure.items():
            row[f"driver:{d}"] = v
        for s in r.scenarios:
            row[f"loss:{s.name}"] = s.loss
        if ref is not None:
            row["residual_invested"] = r.invested_weight - ref.invested_weight
        rows.append(row)
    return pd.DataFrame(rows).set_index("stage")


def residual_exposure(actual: Holdings, target: Holdings, tol: float = 1e-9) -> dict[tuple[str, str], float]:
    """Per (sleeve, asset) weight left above (+) or below (-) target. Each side uses its
    own denominator (target: decision equity; actual: its own equity)."""
    keys = set(actual.values) | set(target.values)
    out = {}
    for k in sorted(keys):
        d = actual.values.get(k, 0.0) / actual.equity - target.values.get(k, 0.0) / target.equity
        if abs(d) > tol:
            out[k] = d
    return out


# ----------------------------------------------------------------------------- floors
def floor_sensitivity(
    h: Holdings,
    floors: Iterable[float] = FLOOR_GRID,
    tags: Mapping[str, Iterable[str]] | None = None,
) -> pd.DataFrame:
    """Single-name downside floor as an experimental reference (not a calibrated limit).

    For each floor ``f``: the worst standalone single-name loss (``max_i w_i f``), the
    worst single-driver loss if every tagged member falls by ``f`` (one driver at a time,
    worst driver reported, never summed), the loss if every held name falls by ``f`` at
    once (``f x invested``) and the maximum possible loss (independent of ``f``)."""
    aw = h.asset_weights()
    tags = {a: frozenset(ds) for a, ds in (tags or {}).items()}
    drivers = sorted({d for ds in tags.values() for d in ds})
    invested = h.invested_value / h.equity
    rows = []
    for f in floors:
        _check_shock(-f, f"floor {f}")
        single = max(aw.values(), default=0.0) * f
        drv = {d: f * sum(w for a, w in aw.items() if d in tags.get(a, ())) for d in drivers}
        worst_d = max(drv.items(), key=lambda kv: (kv[1], kv[0])) if drv else (None, 0.0)
        rows.append(
            {
                "floor": f,
                "worst_single_name_loss": single,
                "worst_driver": worst_d[0],
                "worst_driver_loss": worst_d[1],
                "all_names_loss": f * invested,
                "max_possible_loss": invested,
            }
        )
    return pd.DataFrame(rows).set_index("floor")


def standard_scenarios(
    h: Holdings,
    tags: Mapping[str, Iterable[str]] | None = None,
    single_name_floor: float = 0.50,
    driver_shock: float = -0.25,
) -> list[Scenario]:
    """A small default set: each held name at ``-single_name_floor`` alone, each driver at
    ``driver_shock`` alone, and total loss. These are stress assumptions for reporting,
    chosen by the caller; none is a forecast."""
    aw = h.asset_weights()
    tags = tags or {}
    out = [Scenario.single_asset(a, -single_name_floor) for a in sorted(aw)]
    for d in sorted({d for ds in tags.values() for d in ds}):
        out.append(Scenario.driver(d, driver_shock, tags))
    out.append(Scenario("total loss", {}, "floor", -1.0, "every position to zero"))
    return out
