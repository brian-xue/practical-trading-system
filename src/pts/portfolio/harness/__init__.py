"""M3.0 synthetic experiment harness (offline, synthetic, no sizing rules).

See docs/phase3/M3_HARNESS.md. Layers: ``dgp`` (truth and observable data), ``policies``
(baselines and oracles), ``runner`` (decisions, execution, evaluation, aggregation),
``rng`` (named independent streams), ``calibration`` (checks of generated data against the
configuration).
"""

from pts.portfolio.harness.dgp import (
    EventSpec,
    LiquiditySpec,
    MarketSpec,
    Regime,
    SignalSpec,
    StressWindow,
    World,
    generate,
)
from pts.portfolio.harness.policies import (
    BuyAndHold,
    Cash,
    EqualWeight,
    ForecastThresholdEW,
    ForecastTopKEW,
    InverseVol,
    Observation,
    OracleInfo,
    ParameterOracleThresholdEW,
    PerfectForesightBest,
    Policy,
    StatedEventEW,
    default_baselines,
)
from pts.portfolio.harness.rng import stream
from pts.portfolio.harness.runner import (
    ExecutionSpec,
    ExperimentConfig,
    ExperimentResult,
    decide_path,
    evaluate_path,
    execute,
    replay,
    run_experiment,
)

__all__ = [
    "BuyAndHold",
    "Cash",
    "EqualWeight",
    "EventSpec",
    "ExecutionSpec",
    "ExperimentConfig",
    "ExperimentResult",
    "ForecastThresholdEW",
    "ForecastTopKEW",
    "InverseVol",
    "LiquiditySpec",
    "MarketSpec",
    "Observation",
    "OracleInfo",
    "ParameterOracleThresholdEW",
    "PerfectForesightBest",
    "Policy",
    "Regime",
    "SignalSpec",
    "StatedEventEW",
    "StressWindow",
    "World",
    "decide_path",
    "default_baselines",
    "evaluate_path",
    "execute",
    "generate",
    "replay",
    "run_experiment",
    "stream",
]
