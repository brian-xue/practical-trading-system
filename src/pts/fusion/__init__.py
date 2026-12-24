"""Information fusion under uncertainty: closed forms and a two-source research simulation.

Track B of the 2026-12-24 round. Synthetic only; nothing here touches market data.
"""

from pts.fusion.analytics import (
    common_error_passthrough,
    efficiency,
    error_cov,
    error_information,
    gls_weights,
    information_two,
    loading_cov,
    negative_weight_threshold,
    posterior,
    two_source_table,
    value_of_acting,
)
from pts.fusion.sim import ORACLES, RULES, World, simulate, summarize

__all__ = [
    "ORACLES",
    "RULES",
    "World",
    "common_error_passthrough",
    "efficiency",
    "error_cov",
    "error_information",
    "gls_weights",
    "information_two",
    "loading_cov",
    "negative_weight_threshold",
    "posterior",
    "simulate",
    "summarize",
    "two_source_table",
    "value_of_acting",
]
