"""Hard target constraints (Phase 3, M2).

Units and timing: every limit is a portfolio weight measured on **targets** at the
decision close (equity and ADV known at that close). Post-execution weights drift with
prices and costs; they are reported by the engine, not constrained here.

Resolution policy: every constraint only **scales weights down**. Capital that a limit
removes stays in cash; it is never moved to another asset or sleeve. Because nothing is
ever scaled up, satisfying one limit can never break another, and the result satisfies
all limits whatever the order. The order still decides *which* weights are cut when
several limits bind, so it is fixed and logged:

1. long-only (inputs are validated non-negative);
2. single-name cap (per asset, summed over sleeves);
3. liquidity cap (target value <= ``max_adv_fraction`` x ADV dollars; unknown ADV -> 0);
4. driver caps (binary tags, overlapping allowed), repeated until all hold;
5. sleeve budgets (already true by construction; checked);
6. gross exposure cap.

``fixed`` holds portfolio weights of sleeves that are unchanged on this date. They count
toward every limit but are never cut (they will not trade); if a fixed exposure alone
breaks a limit, the adjustable weights in that group go to zero and the log says the
limit is breached by drift.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

from pts.portfolio.types import ConstraintSet, PortfolioTargets

_MAX_PASSES = 1000


@dataclass
class ConstraintLog:
    original: dict[str, dict[str, float]]
    final: dict[str, dict[str, float]] = field(default_factory=dict)
    adjustments: list[dict] = field(default_factory=list)  # {step, constraint, scope, factor, reason}
    binding: dict[tuple[str, str], list[str]] = field(default_factory=dict)
    drift_breaches: list[str] = field(default_factory=list)

    @property
    def unallocated(self) -> float:
        """Portfolio weight removed by constraints (left in cash)."""
        o = sum(sum(v.values()) for v in self.original.values())
        f = sum(sum(v.values()) for v in self.final.values())
        return o - f

    def rows(self) -> list[dict]:
        out = []
        for s in sorted(self.original):
            for a in sorted(self.original[s]):
                out.append(
                    {
                        "sleeve": s,
                        "asset": a,
                        "original": self.original[s][a],
                        "final": self.final.get(s, {}).get(a, 0.0),
                        "binding": ",".join(self.binding.get((s, a), [])),
                    }
                )
        return out


def _total(w: Mapping[str, Mapping[str, float]], fixed: Mapping[str, float], assets) -> tuple[float, float]:
    adj = sum(w[s].get(a, 0.0) for s in w for a in assets)
    fx = sum(fixed.get(a, 0.0) for a in assets)
    return adj, fx


def apply_constraints(
    targets: PortfolioTargets,
    cs: ConstraintSet,
    *,
    fixed: Mapping[str, float] | None = None,
    equity: float | None = None,
    adv: Mapping[str, float] | None = None,
    tol: float = 1e-12,
) -> tuple[PortfolioTargets, ConstraintLog]:
    fixed = dict(fixed or {})
    w = {s: dict(v) for s, v in targets.weights.items()}
    log = ConstraintLog(original={s: dict(v) for s, v in w.items()})
    assets_all = sorted({a for v in w.values() for a in v} | set(fixed))

    def scale(group: list[str], limit: float, name: str, step: int) -> bool:
        adj, fx = _total(w, fixed, group)
        if adj + fx <= limit + tol or adj <= 0:
            if fx > limit + tol:
                log.drift_breaches.append(f"{name}: unchanged sleeves hold {fx:.6g} > {limit:.6g}")
            return False
        k = max(0.0, (limit - fx) / adj)
        if fx > limit + tol:
            log.drift_breaches.append(f"{name}: unchanged sleeves hold {fx:.6g} > {limit:.6g}")
        for s in w:
            for a in group:
                if a in w[s] and w[s][a] > 0:
                    w[s][a] *= k
                    log.binding.setdefault((s, a), [])
                    if name not in log.binding[(s, a)]:
                        log.binding[(s, a)].append(name)
        log.adjustments.append(
            {
                "step": step,
                "constraint": name,
                "scope": group,
                "factor": k,
                "reason": f"exposure {adj + fx:.6g} > limit {limit:.6g}",
            }
        )
        return True

    # 2) single name
    if cs.max_single_name is not None:
        for a in assets_all:
            scale([a], cs.max_single_name, f"single_name:{a}", 2)
    # 3) liquidity
    if cs.max_adv_fraction is not None:
        if equity is None or equity <= 0:
            raise ValueError("liquidity limit needs decision-time equity")
        for a in assets_all:
            d = (adv or {}).get(a)
            limit = cs.max_adv_fraction * d / equity if d is not None and math.isfinite(d) and d > 0 else 0.0
            scale([a], limit, f"liquidity:{a}", 3)
    # 4) drivers (overlapping), repeat until none binds
    if cs.driver_limits:
        groups = {
            dl.driver: (
                sorted(a for a in assets_all if dl.driver in cs.drivers.get(a, frozenset())),
                dl.max_weight,
            )
            for dl in cs.driver_limits
        }
        for _ in range(_MAX_PASSES):
            changed = False
            for name in sorted(groups):
                g, lim = groups[name]
                if g and scale(g, lim, f"driver:{name}", 4):
                    changed = True
            if not changed:
                break
        else:
            raise RuntimeError("driver constraints did not converge")
    # 5) sleeve budgets
    for s in sorted(w):
        tot = sum(w[s].values())
        b = targets.budgets[s]
        if tot > b + tol:
            k = b / tot
            for a in w[s]:
                w[s][a] *= k
            log.adjustments.append(
                {
                    "step": 5,
                    "constraint": f"sleeve_budget:{s}",
                    "scope": [s],
                    "factor": k,
                    "reason": f"sleeve weights {tot:.6g} > budget {b:.6g}",
                }
            )
    # 6) gross
    if cs.max_gross is not None:
        scale(assets_all, cs.max_gross, "gross", 6)

    w = {s: {a: x for a, x in v.items() if x > 0} for s, v in w.items()}
    log.final = {s: dict(v) for s, v in w.items()}
    out = PortfolioTargets(date=targets.date, weights=w, budgets=dict(targets.budgets))
    breached = {d.split(": unchanged")[0] for d in log.drift_breaches}
    bad = [
        b
        for b in violations(out, cs, fixed=fixed, equity=equity, adv=adv, tol=1e-9)
        if b.split(" ")[0] not in breached
    ]
    if bad:
        raise RuntimeError("constraints violated after resolution: " + "; ".join(bad))
    return out, log


def violations(
    targets: PortfolioTargets,
    cs: ConstraintSet,
    *,
    fixed: Mapping[str, float] | None = None,
    equity: float | None = None,
    adv: Mapping[str, float] | None = None,
    tol: float = 1e-9,
) -> list[str]:
    """Independent check of every limit on final targets (fixed exposures included)."""
    fixed = dict(fixed or {})
    tot = targets.asset_totals()
    for a, x in fixed.items():
        tot[a] = tot.get(a, 0.0) + x
    out: list[str] = []
    for s, v in targets.weights.items():
        if any(x < -tol for x in v.values()):
            out.append(f"long_only:{s}")
        if sum(v.values()) > targets.budgets[s] + tol:
            out.append(f"sleeve_budget:{s}")
    if cs.max_single_name is not None:
        out += [f"single_name:{a} {x:.6g}" for a, x in tot.items() if x > cs.max_single_name + tol]
    if cs.max_adv_fraction is not None and equity:
        for a, x in tot.items():
            d = (adv or {}).get(a)
            lim = cs.max_adv_fraction * d / equity if d is not None and math.isfinite(d) and d > 0 else 0.0
            if x > lim + tol:
                out.append(f"liquidity:{a} {x:.6g}")
    for dl in cs.driver_limits:
        x = sum(v for a, v in tot.items() if dl.driver in cs.drivers.get(a, frozenset()))
        if x > dl.max_weight + tol:
            out.append(f"driver:{dl.driver} {x:.6g}")
    if cs.max_gross is not None and sum(tot.values()) > cs.max_gross + tol:
        out.append(f"gross {sum(tot.values()):.6g}")
    return out
