"""Baseline policies and oracles for the M3.0 harness.

A policy maps what it may know at a decision time to target portfolio weights
(long-only, gross <= 1, cash is the residual). Returning ``None`` means "keep the current
holdings" (no trade); returning ``{}`` means "all cash".

Access levels (the runner enforces them; a policy cannot ask for more):

- ``observable``: only an ``Observation`` (data up to and including the decision close).
- ``parameter_oracle``: also the true conditional expected returns over the holding
  interval the decision can earn (fill open to exit open). It knows the DGP's parameters
  and the current latent state, not future states or realized shocks.
- ``perfect_foresight``: also the realized returns of the coming holding period. An upper
  bound on what any rule could do; never a benchmark a real rule is expected to reach.

Policies here are deliberately simple. They choose which assets to hold and spread
capital evenly or by inverse volatility; none sizes positions from an edge estimate
(that is M3.2 and is not authorized yet). ``ForecastThresholdEW`` uses a forecast only to
decide eligibility, which is an M2-level rule, so that the experiment design's false
discovery questions (amendment §3.2) can be measured.

M3.0 policies are open-loop with respect to their own holdings: they never see the
portfolio state. This keeps the decision layer separate from execution and lets the same
decisions run through the fast evaluator and the M1-M2 engine.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Literal

import numpy as np
import pandas as pd

from pts.portfolio.allocation import InverseVolConfig, inverse_vol_weights

Access = Literal["observable", "parameter_oracle", "perfect_foresight"]


class Observation:
    """What any participant could know at the close of session ``t``.

    Every accessor returns data up to and including row ``t`` only. Slices are made on
    access (cheap views), and the full frames are kept private so that a policy written in
    good faith cannot read past ``t`` by accident."""

    __slots__ = ("_o", "date", "next_session", "t")

    def __init__(self, observable, t: int):
        idx = observable.close.index
        if not (0 <= t < len(idx) - 1):
            raise ValueError("a decision needs a later session to execute in")
        self._o = observable
        self.t = t
        self.date: pd.Timestamp = idx[t]
        self.next_session: pd.Timestamp = idx[t + 1]  # the session in which the decision executes

    @property
    def first_exposed_session(self) -> pd.Timestamp | None:
        """The session whose overnight gap a position bought on this decision is first
        exposed to. The decision fills at the open of ``next_session``, after that
        session's gap, so the first gap it carries is the one into the session after.
        Only the trading calendar is read (known in advance), never prices."""
        idx = self._o.close.index
        return idx[self.t + 2] if self.t + 2 < len(idx) else None

    @property
    def assets(self) -> list[str]:
        return list(self._o.close.columns)

    @property
    def open(self) -> pd.DataFrame:
        return self._o.open.iloc[: self.t + 1]

    @property
    def close(self) -> pd.DataFrame:
        return self._o.close.iloc[: self.t + 1]

    @property
    def volume(self) -> pd.DataFrame:
        return self._o.volume.iloc[: self.t + 1]

    @property
    def cash_rate(self) -> pd.Series:
        return self._o.cash_rate.iloc[: self.t + 1]

    @property
    def forecast(self) -> pd.DataFrame | None:
        f = self._o.forecast
        return None if f is None else f.iloc[: self.t + 1]

    @property
    def forecast_now(self) -> pd.Series | None:
        """The forecast published at this close (about the next session)."""
        f = self._o.forecast
        return None if f is None else f.iloc[self.t]

    def close_array(self) -> np.ndarray:
        """Closes up to row t as a read-only array (rows x assets)."""
        a = self._o.close.to_numpy()[: self.t + 1]
        a = a.view()
        a.flags.writeable = False
        return a

    @property
    def events(self) -> pd.DataFrame:
        """The event schedule and stated probabilities (published before the run)."""
        return self._o.events


@dataclass(frozen=True)
class OracleInfo:
    """Hidden information an oracle may receive. Fields are None unless the access level
    allows them.

    Every field refers to the economically accessible holding interval of the decision:
    a decision at the close of t fills at the open of t+1 and is held to the open of the
    next fill, t+1+h (h = ``ExecutionSpec.rebalance_every``), or to the last close if the
    path ends first. The overnight gap into t+1 happens before the fill and is never part
    of it; the gap into t+1+h happens before the exit and is (runner.holding_window).

    Parameter-oracle fields are conditional expectations given the DGP's parameters and
    the state at the decision close (the current latent signal s_t, the regime and loading
    in effect at t). Future latent states enter only through their conditional
    expectation; future regime changes are not foreseen (runner.expected_hold)."""

    mu_hold: pd.Series | None = None  # E[return, entry open -> exit], parameter oracle
    mu_session: pd.Series | None = None  # E[open-to-close return of session t+1], parameter oracle
    cash_session: float | None = None  # cash return of session t+1
    realized_hold: pd.Series | None = None  # realized return, entry open -> exit, foresight
    cash_hold: float | None = None  # cash return over the holding interval (both oracles)
    hold_sessions: int | None = None  # sessions in the holding interval (both oracles)


class Policy:
    name: str = "policy"
    access: Access = "observable"

    def params(self) -> dict:
        return {}

    def reset(self, assets: Sequence[str], rng: np.random.Generator) -> None:
        """Called once per path before the first decision."""

    def decide(self, obs: Observation, oracle: OracleInfo | None) -> Mapping[str, float] | None:
        raise NotImplementedError


def _even(names: Sequence[str], gross: float) -> dict[str, float]:
    names = sorted(set(names))
    return {a: gross / len(names) for a in names} if names else {}


@dataclass
class Cash(Policy):
    name: str = "cash"

    def decide(self, obs, oracle):
        return {}


@dataclass
class EqualWeight(Policy):
    """Rebalances to equal weights over ``assets`` (all by default) at every decision."""

    name: str = "equal_weight"
    assets: tuple[str, ...] | None = None
    gross: float = 1.0

    def params(self):
        return {"assets": self.assets, "gross": self.gross}

    def decide(self, obs, oracle):
        return _even(self.assets or obs.assets, self.gross)


@dataclass
class BuyAndHold(Policy):
    """Equal weights at the first decision, then never trades."""

    name: str = "buy_and_hold"
    assets: tuple[str, ...] | None = None
    _done: bool = field(default=False, repr=False)

    def params(self):
        return {"assets": self.assets}

    def reset(self, assets, rng):
        self._done = False

    def decide(self, obs, oracle):
        if self._done:
            return None
        self._done = True
        return _even(self.assets or obs.assets, 1.0)


@dataclass
class InverseVol(Policy):
    """M2 inverse-volatility weights over all assets (no expected-return input)."""

    name: str = "inverse_vol"
    lookback: int = 63
    min_obs: int = 40
    vol_floor: float = 0.002

    def params(self):
        return {"lookback": self.lookback, "min_obs": self.min_obs, "vol_floor": self.vol_floor}

    def decide(self, obs, oracle):
        px = obs.close_array()[-(self.lookback + 1) :]
        if not np.isfinite(px).all() or (px <= 0).any():  # gaps: use the M2 allocator itself
            cfg = InverseVolConfig(lookback=self.lookback, min_obs=self.min_obs, vol_floor=self.vol_floor)
            return inverse_vol_weights(obs.close, obs.date, obs.assets, cfg)
        # Same result as allocation.inverse_vol_weights on complete data (tested), without
        # rebuilding pandas objects at every decision.
        r = px[1:] / px[:-1] - 1.0
        if len(r) < self.min_obs:
            return {}
        inv = 1.0 / np.maximum(r.std(axis=0, ddof=1), self.vol_floor)
        inv = inv / inv.sum()
        return {a: float(x) for a, x in zip(obs.assets, inv, strict=True)}


@dataclass
class ForecastThresholdEW(Policy):
    """Equal weights over assets whose latest forecast exceeds ``threshold``; cash if none.

    An eligibility rule, not a sizing rule: the forecast decides only whether an asset is
    held. ``threshold`` is in the forecast's units (expected next-session return)."""

    name: str = "forecast_threshold"
    threshold: float = 0.0
    gross: float = 1.0

    def params(self):
        return {"threshold": self.threshold, "gross": self.gross}

    def decide(self, obs, oracle):
        f = obs.forecast_now
        if f is None:
            raise ValueError(f"{self.name}: the market has no forecast (MarketSpec.signal is None)")
        return _even([a for a in obs.assets if np.isfinite(f[a]) and f[a] > self.threshold], self.gross)


@dataclass
class ForecastTopKEW(Policy):
    """Equal weights over the ``k`` assets with the highest forecast, among those above
    ``threshold``; cash if none. A rank-based eligibility rule: unlike a fixed threshold, its
    selections get more extreme as the number of candidates grows, which is where the
    winner's curse and multiple-comparison effects show. Ties break by asset name."""

    name: str = "forecast_topk"
    k: int = 1
    threshold: float = 0.0
    gross: float = 1.0

    def __post_init__(self):
        if self.k < 1:
            raise ValueError(f"{self.name}: k must be >= 1")

    def params(self):
        return {"k": self.k, "threshold": self.threshold, "gross": self.gross}

    def decide(self, obs, oracle):
        f = obs.forecast_now
        if f is None:
            raise ValueError(f"{self.name}: the market has no forecast (MarketSpec.signal is None)")
        cand = sorted(
            ((float(f[a]), a) for a in obs.assets if np.isfinite(f[a]) and f[a] > self.threshold),
            key=lambda x: (-x[0], x[1]),
        )
        return _even([a for _, a in cand[: self.k]], self.gross)


@dataclass
class StatedEventEW(Policy):
    """Equal weights over assets with an event in the first overnight gap the new position
    carries (``Observation.first_exposed_session``) whose stated expected move
    p_s * up - (1 - p_s) * down exceeds ``hurdle``; cash otherwise. Meant for daily
    decisions: with a longer rebalance interval it sees only events right after a
    rebalance. (Before 2026-12-23 it looked at ``next_session``, whose gap occurs before
    the fill, so it could never capture an event.)"""

    name: str = "stated_event"
    hurdle: float = 0.0
    gross: float = 1.0
    weight_each: float | None = None  # fixed weight per selected event (capped by gross)

    def params(self):
        return {"hurdle": self.hurdle, "gross": self.gross, "weight_each": self.weight_each}

    def decide(self, obs, oracle):
        ev = obs.events
        if ev.empty:
            return {}
        target = obs.first_exposed_session
        if target is None:
            return {}
        nxt = ev[ev["session"] == target]
        edge = nxt["stated_p"] * nxt["up"] - (1 - nxt["stated_p"]) * nxt["down"]
        names = sorted(set(nxt.loc[edge > self.hurdle, "asset"]))
        if self.weight_each is None or not names:
            return _even(names, self.gross)
        w = min(self.weight_each, self.gross / len(names))  # a fixed size, not an edge-based one
        return {a: w for a in names}


@dataclass
class ParameterOracleThresholdEW(Policy):
    """The ``ForecastThresholdEW`` rule applied to true expected excess returns over the
    holding interval the decision can actually earn (entry open to exit open). With
    ``horizon="session"`` it uses only the open-to-close return of the fill session, a
    myopic variant kept for comparison. Before 2026-12-24 it used the total return of
    session t+1, including the overnight gap that occurs before the fill."""

    name: str = "oracle_threshold"
    access: Access = "parameter_oracle"
    threshold: float = 0.0  # per session of the holding interval (expected excess / sessions)
    gross: float = 1.0
    horizon: Literal["hold", "session"] = "hold"

    def __post_init__(self):
        if self.horizon not in ("hold", "session"):
            raise ValueError(f"{self.name}: horizon must be 'hold' or 'session'")

    def params(self):
        return {"threshold": self.threshold, "gross": self.gross, "horizon": self.horizon}

    def decide(self, obs, oracle):
        if self.horizon == "hold":
            ex = (oracle.mu_hold - oracle.cash_hold) / oracle.hold_sessions
        else:  # one session only: what the 2026-12-23 version approximated
            ex = oracle.mu_session - oracle.cash_session
        return _even([a for a in obs.assets if ex[a] > self.threshold], self.gross)


@dataclass
class PerfectForesightBest(Policy):
    """All capital in the asset with the best realized return over the holding interval
    (fill open to exit open, the same interval as the parameter oracle), or cash if none
    beats cash. An upper bound for one-asset-at-a-time rules, not a benchmark, and not the
    best possible path: it does not trade inside the interval."""

    name: str = "perfect_foresight"
    access: Access = "perfect_foresight"

    def decide(self, obs, oracle):
        r = oracle.realized_hold
        best = r.idxmax()
        return {best: 1.0} if r[best] > (oracle.cash_hold or 0.0) else {}


BASELINES = ("cash", "equal_weight", "buy_and_hold", "inverse_vol")


def default_baselines() -> list[Policy]:
    return [Cash(), EqualWeight(), BuyAndHold(), InverseVol()]
