"""Opportunity selection under uncertainty: a lightweight standalone model.

The model is deliberately smaller than the M3.0 portfolio harness. Each candidate i has
a hidden true edge ``theta_i`` (expected net return per unit of capital, before trading
costs) and the researcher observes ``x_i = theta_i + e_i`` with a stated standard error
``s_i``. A selection policy sees only ``(x, s)`` (and, for two-stage policies, a second
measurement of the shortlisted candidates). Every selected candidate receives one unit of
capital, so selection quality is isolated from sizing.

See docs/phase3/selection/SELECTION_THEORY.md for the derivations that the simulations are
checked against.
"""

from pts.selection.analytics import (
    expected_max_normal,
    gaussian_threshold,
    gaussian_top1,
    optimal_breadth_fixed_budget,
)
from pts.selection.model import (
    POLICIES,
    Candidates,
    Quality,
    Research,
    Setting,
    draw,
    evaluate,
    run_setting,
)

__all__ = [
    "POLICIES",
    "Candidates",
    "Quality",
    "Research",
    "Setting",
    "draw",
    "evaluate",
    "expected_max_normal",
    "gaussian_threshold",
    "gaussian_top1",
    "optimal_breadth_fixed_budget",
    "run_setting",
]
