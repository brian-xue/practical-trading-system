"""The earnings sizing rule and what its loss budget means.

One implementation, used by the calculator (``hand_card``) and by the simulations (``sizing_sims``),
so the two can't drift apart. Everything broadcasts over arrays.

Rule: largest weight = loss budget / (1.65 x estimated move SD).

What that is, statistically:

- **Target loss quantile.** If the SD were known, 1.65 SD is the 5% quantile of a normal move and the
  4.0% quantile of a Student-t with 4 degrees of freedom. The rule puts that quantile at the budget.
- **Actual chance of exceeding the budget.** Depends on the error in the SD and on the shape of the
  move. It is an outcome to measure, not something the rule sets.
- **Expected shortfall.** The average loss *when* the budget is exceeded. Always above the budget.
- **Stress loss.** A named bad case, here the one-in-a-thousand fall of a Student-t(4).
- **Maximum loss.** The whole position, for shares held without borrowing. The budget is not it.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from scipy.stats import t as tdist

MULT = 1.65
NU = 4.0
T4_ABS = 1.0 / math.sqrt(2.0)  # E|x| / SD for a Student-t with 4 degrees of freedom
NORMAL_ABS = math.sqrt(2.0 / math.pi)
PAST_PRIOR = 8.0  # past reports count as n / (n + 8)


def shrink_past(mean_abs, n, typical):
    """Average past move, pulled toward ``typical`` in logs with weight n / (n + 8) on the stock."""
    w = np.asarray(n, float) / (np.asarray(n, float) + PAST_PRIOR)
    return np.exp(w * np.log(mean_abs) + (1 - w) * np.log(typical))


def blend_abs(implied, past):
    """Equal weights in logs. Fixed: not fitted to anything."""
    return np.sqrt(np.asarray(implied, float) * np.asarray(past, float))


def sd_from_abs(mean_abs):
    """SD of a Student-t(4) move with this average absolute size."""
    return np.asarray(mean_abs, float) / T4_ABS


def max_weight(budget, sd):
    """Largest share of the account. Never above 1: no borrowing."""
    return np.minimum(1.0, np.asarray(budget, float) / (MULT * np.asarray(sd, float)))


def t4_tail(m):
    """P(move below -m SD) for a Student-t(4)."""
    return tdist.cdf(-np.asarray(m, float) * math.sqrt(NU / (NU - 2)), NU)


def t4_shortfall(m: float) -> float:
    """Average fall, in SDs, given a fall beyond m SDs, for a Student-t(4)."""
    c = math.sqrt(NU / (NU - 2))
    q = m * c
    return float(tdist.pdf(q, NU) * (NU + q * q) / (NU - 1) / tdist.cdf(-q, NU) / c)


def t4_quantile(p: float) -> float:
    """Fall, in SDs, exceeded with probability p, for a Student-t(4)."""
    return float(-tdist.ppf(p, NU) / math.sqrt(NU / (NU - 2)))


TARGET_P_T4 = float(t4_tail(MULT))  # 4.0%
SHORTFALL_SD = t4_shortfall(MULT)
STRESS_P = 0.001
STRESS_SD = t4_quantile(STRESS_P)


@dataclass(frozen=True)
class LossProfile:
    """Losses as shares of the account for one position, under a t(4) move with the SD used."""

    at_target: float  # 1.65 SD fall
    target_p: float  # its chance if the SD is right
    shortfall: float  # average loss beyond that
    stress: float  # fall exceeded once in 1,000 reports if the SD is right
    maximum: float  # the whole position


def loss_profile(weight: float, sd: float) -> LossProfile:
    w = float(weight)
    return LossProfile(
        at_target=w * min(MULT * sd, 1.0),
        target_p=TARGET_P_T4,
        shortfall=w * min(SHORTFALL_SD * sd, 1.0),
        stress=w * min(STRESS_SD * sd, 1.0),
        maximum=w,
    )
