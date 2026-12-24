"""Position managers (layer 4): how far to move from actual holdings toward a target.

A policy is a pair (target rule, trade rule):

- the **target rule** turns decision-time information into the desired weights w_tgt
  (raw target, forecast smoothing, target smoothing / moving average = tranching,
  eligibility hysteresis);
- the **trade rule** maps (actual pre-trade weights w_pre, w_tgt, state) to requested weights
  (immediate, partial adjustment, asymmetric speeds, no-trade bands to target or to the
  boundary, cost-aware bands, a minimum expected-benefit rule).

Mandatory risk reductions are not part of either rule: the simulator applies them after the
trade rule (``sim.apply_mandatory``), so a band or a slow adjustment speed can never hold a
position above a hard limit or keep an asset that must be exited.

Every input a non-oracle rule uses is observable at the close of t: actual holdings, the
published forecast, rolling estimates from past prices and forecasts, and the *estimated*
cost ``k_est`` (which may differ from the realised cost). Oracle variants are named
``oracle_*`` and are diagnostics only.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

_EPS = 1e-12


# --------------------------------------------------------------------------- state
@dataclass
class DecisionState:
    """What a manager may look at when deciding at the close of ``t`` (arrays over paths)."""

    t: int
    w_pre: np.ndarray  # (P, m) actual weights after the close-t marks (drift included)
    wealth: np.ndarray  # (P,)
    cash: np.ndarray  # (P,)
    shares: np.ndarray  # (P, m)
    price: np.ndarray  # (P, m) close-t prices used to size orders
    tradable: np.ndarray  # (P, m) bool: a close-t price exists (> 0)
    f: np.ndarray  # (P, m) forecast published at close t
    w_tgt: np.ndarray  # (P, m) desired target from the target rule
    w_raw: np.ndarray  # (P, m) unsmoothed target (for tracking diagnostics)
    var: np.ndarray  # (P, m) rolling daily variance of close-to-close returns
    tvar: np.ndarray  # (P, m) EWMA of squared daily changes of the raw target
    phi: np.ndarray  # (P,) pooled AR(1) of the forecast's own history (signal persistence)
    k_est: float | np.ndarray  # estimated one-way proportional cost
    days_since_trade: np.ndarray  # (P, m)
    unfilled: np.ndarray  # (P, m) unfilled share quantity from the previous order
    oracle_phi: float | None = None  # true signal persistence (oracle diagnostics only)


# --------------------------------------------------------------------------- target rules
class TargetRule:
    name = "raw"

    def reset(self, P: int, m: int) -> None:
        pass

    def __call__(self, f: np.ndarray, var: np.ndarray, target_fn, w_pre: np.ndarray, aux: dict) -> np.ndarray:
        w, _ = target_fn(f, var)
        return w


@dataclass
class Raw(TargetRule):
    name: str = "raw"


@dataclass
class ForecastEWMA(TargetRule):
    """Smooth the forecast (EWMA with half-life ``hl`` sessions), then build the target.

    The rule sees the forecast only at decision closes; the decay per call is
    0.5 ** (dt / hl) with dt = sessions between decisions, so the half-life is in sessions
    whatever the decision interval."""

    hl: float = 5.0
    name: str = "fcst_ewma"

    def reset(self, P, m):
        self._s = None

    def __call__(self, f, var, target_fn, w_pre, aux):
        lam = 0.5 ** (aux.get("dt", 1) / self.hl)
        self._s = f.copy() if self._s is None else lam * self._s + (1 - lam) * f
        w, _ = target_fn(self._s, var)
        return w


@dataclass
class ForecastKalman(TargetRule):
    """Filter the forecast as a noisy reading of a persistent AR(1) state, then build the target.

    If f_t = s_t + e_t with s AR(1) (coefficient phi) and e white noise, the forecast's
    autocorrelations are rho_k = c phi^k for k >= 1, c = var(s) / var(f). Both are observable:
    phi = rho_2 / rho_1 and c = rho_1^2 / rho_2, from the pooled lag-1 and lag-2 ratios the
    simulator estimates on past forecasts. The steady-state Kalman gain K then gives the update
    s_hat = phi s_hat + K (f - phi s_hat), an EWMA with decay (1 - K) phi chosen from the data
    instead of by hand. With no measurable persistence (rho_1 or rho_2 <= 0) or no measurable
    noise (c >= 1) it passes the raw forecast through. For dt > 1 sessions between decisions
    the decay is raised to the power dt (approximation: intermediate forecasts are not seen)."""

    name: str = "fcst_kalman"

    def reset(self, P, m):
        self._s = None
        self.last_gain = None

    @staticmethod
    def gain(rho1, rho2):
        rho1 = np.asarray(rho1, float)
        rho2 = np.asarray(rho2, float)
        ok = (rho1 > 1e-6) & (rho2 > 1e-6)
        phi = np.where(ok, np.clip(np.divide(rho2, rho1, out=np.zeros_like(rho1), where=ok), 0.0, 0.999), 0.0)
        c = np.where(ok, np.clip(np.divide(rho1**2, rho2, out=np.ones_like(rho1), where=ok), 0.0, 1.0), 1.0)
        q = c * (1 - phi**2)
        r = 1 - c
        bq = r * (1 - phi**2) - q
        Pp = (-bq + np.sqrt(bq**2 + 4 * q * r)) / 2.0
        K = np.where(Pp + r > 0, np.divide(Pp, Pp + r, out=np.ones_like(Pp), where=Pp + r > 0), 1.0)
        K = np.where(ok & (c < 1.0), K, 1.0)
        return K, phi

    def __call__(self, f, var, target_fn, w_pre, aux):
        K, phi = self.gain(aux["rho1"], aux["rho2"])
        self.last_gain = K
        dt = aux.get("dt", 1)
        a = ((1 - K) * phi) ** dt
        if self._s is None:
            self._s = f.copy()
        else:
            self._s = a[:, None] * self._s + (1 - a)[:, None] * f
        w, _ = target_fn(self._s, var)
        return w


@dataclass
class TargetEWMA(TargetRule):
    """Build the target from the raw forecast, then smooth the target weights (EWMA; decay per
    call 0.5 ** (dt / hl), half-life in sessions)."""

    hl: float = 5.0
    name: str = "tgt_ewma"

    def reset(self, P, m):
        self._s = None

    def __call__(self, f, var, target_fn, w_pre, aux):
        lam = 0.5 ** (aux.get("dt", 1) / self.hl)
        w, _ = target_fn(f, var)
        self._s = w.copy() if self._s is None else lam * self._s + (1 - lam) * w
        return self._s


@dataclass
class TargetMA(TargetRule):
    """Mean of the last ``n`` raw targets. At the target level this is n-way tranching: n
    sleeves, sleeve i re-targeted every n sessions at offset i, hold the last n daily targets.
    (Real sleeves drift separately between their updates; the combined book trades toward the
    same average, so the two differ only through drift inside sleeves.)"""

    n: int = 5
    name: str = "tgt_ma"

    def reset(self, P, m):
        self._buf: list[np.ndarray] = []

    def __call__(self, f, var, target_fn, w_pre, aux):
        w, _ = target_fn(f, var)
        self._buf.append(w)
        if len(self._buf) > self.n:
            self._buf.pop(0)
        return np.mean(self._buf, axis=0)


@dataclass
class Hysteresis(TargetRule):
    """Eligibility with separate entry and exit thresholds on the standardised forecast
    z = f / sd(f) (sd: rolling, pooled, observable). A name enters when z > ``z_in`` and leaves
    when z < ``z_out`` (z_out < z_in). Members with a positive forecast share the gross in
    proportion to f (capped linear); a member whose forecast is not positive is *held, not
    added to*: its target is min(current weight, cap), and the rest of the gross goes to the
    others."""

    z_in: float = 0.25
    z_out: float = -0.25
    name: str = "hysteresis"

    def reset(self, P, m):
        self._mem = np.zeros((P, m), bool)

    def __call__(self, f, var, target_fn, w_pre, aux):
        sd = aux["f_sd"][:, None]
        z = np.divide(f, sd, out=np.zeros_like(f), where=sd > 0)
        self._mem = np.where(self._mem, z >= self.z_out, z > self.z_in)
        strong = self._mem & (f > 0)
        weak = self._mem & ~strong
        g_full = getattr(target_fn, "g", 0.7)
        cap = getattr(target_fn, "cap", None)
        hold = np.where(weak, np.minimum(w_pre, cap if cap is not None else 1.0), 0.0)
        g_rest = np.maximum(g_full - hold.sum(1), 0.0)
        fs = np.where(strong, f, 0.0)
        s = fs.sum(1, keepdims=True)
        q = np.divide(fs, s, out=np.zeros_like(fs), where=s > _EPS)
        from pts.portfolio.position.targets import cap_fill_rows

        w, _ = cap_fill_rows(np.where(q.sum(1) > 0, g_rest, 0.0), q, cap)
        return w + hold


# --------------------------------------------------------------------------- trade rules
class TradeRule:
    name = "immediate"

    def reset(self, P: int, m: int) -> None:
        pass

    def __call__(self, st: DecisionState) -> np.ndarray:
        return st.w_tgt


@dataclass
class Immediate(TradeRule):
    name: str = "immediate"


@dataclass
class Partial(TradeRule):
    """w_req = w_pre + alpha (w_tgt - w_pre)."""

    alpha: float = 0.2
    name: str = "partial"

    def __call__(self, st):
        return st.w_pre + self.alpha * (st.w_tgt - st.w_pre)


@dataclass
class CostScaledPartial(TradeRule):
    """Partial adjustment whose speed falls with the estimated cost:
    alpha = clip(alpha_ref * sqrt(c_ref / k_est), lo, hi).

    The square-root scaling is the quadratic-cost result (Garleanu-Pedersen: the trade rate
    scales with 1/sqrt(cost) for a fixed signal decay), used here as a heuristic for
    proportional costs. It uses only the policy's own cost estimate. ``alpha_ref`` at
    ``c_ref_bps`` is the calibration point; with k_est = 0 the rule trades fully."""

    alpha_ref: float = 0.2
    c_ref_bps: float = 5.0
    lo: float = 0.02
    hi: float = 1.0
    name: str = "partial_cost_scaled"

    def alpha(self, k_est) -> float:
        k = float(np.max(np.asarray(k_est, float)))
        if k <= 0:
            return self.hi
        return float(np.clip(self.alpha_ref * math.sqrt(self.c_ref_bps / 1e4 / k), self.lo, self.hi))

    def __call__(self, st):
        return st.w_pre + self.alpha(st.k_est) * (st.w_tgt - st.w_pre)


@dataclass
class Asymmetric(TradeRule):
    """Separate speeds for increases (``a_buy``) and decreases (``a_sell``) of a weight."""

    a_buy: float = 0.2
    a_sell: float = 1.0
    name: str = "asym"

    def __call__(self, st):
        gap = st.w_tgt - st.w_pre
        return st.w_pre + np.where(gap > 0, self.a_buy, self.a_sell) * gap


def _band_move(w_pre, w_tgt, b, to: str, zero_exit: bool = False):
    """Band move. ``zero_exit``: a held name whose target is zero is sold in full, whatever the
    band (without it, trading to the boundary leaves a residual of size b in every name that
    drops out, and those residuals accumulate into unintended gross exposure)."""
    gap = w_tgt - w_pre
    out = np.abs(gap) > b
    if to == "target":
        new = w_tgt
    elif to == "boundary":
        new = w_tgt - np.sign(gap) * b
    else:
        raise ValueError("to must be 'target' or 'boundary'")
    res = np.where(out, new, w_pre)
    if zero_exit:
        res = np.where(w_tgt <= 0.0, 0.0, res)
    return res


@dataclass
class Band(TradeRule):
    """No trade while |w_tgt - w_pre| <= b; outside, trade to the target or to the nearest edge.

    ``kind``: ``abs`` (b in weight units), ``rel`` (b = rel * w_tgt, at least ``b_min``),
    ``dollar`` (b = dollars / wealth: a minimum trade size). A name whose target is zero and
    that is still held is sold when its weight exceeds b (``kind=rel`` uses ``b_min``)."""

    b: float = 0.02
    kind: str = "abs"
    to: str = "target"
    b_min: float = 0.005
    zero_exit: bool = False
    name: str = "band"

    def width(self, st):
        if self.kind == "abs":
            return np.full_like(st.w_tgt, self.b)
        if self.kind == "rel":
            return np.maximum(self.b * st.w_tgt, self.b_min)
        if self.kind == "dollar":
            return np.broadcast_to((self.b / np.maximum(st.wealth, _EPS))[:, None], st.w_tgt.shape)
        raise ValueError("kind must be abs, rel or dollar")

    def __call__(self, st):
        return _band_move(st.w_pre, st.w_tgt, self.width(st), self.to, self.zero_exit)


@dataclass
class CostAwareBand(TradeRule):
    """Band whose half-width follows the small-cost asymptotics of proportional-cost tracking
    (Whalley and Wilmott 1997; Rogers 2004; derivation in docs/phase4/exp1/EXPERIMENTAL_DESIGN):

        b_i = c * (k_est * V_i / var_i) ** (1/3),   V_i = tvar_i + var_i * w_i^2 (1 - w_i)^2

    V_i is the variance rate of the gap (target moves plus price drift of the weight); var_i the
    daily return variance, which sets the cost of a given deviation. ``c`` absorbs the tracking
    penalty (risk aversion); it is the only free parameter. Trades to the boundary."""

    c: float = 1.0
    b_lo: float = 0.0025
    b_hi: float = 0.15
    to: str = "boundary"
    zero_exit: bool = False
    name: str = "cost_band"

    def width(self, st):
        w = np.clip(st.w_pre, 0.0, 1.0)
        V = st.tvar + st.var * (w * (1 - w)) ** 2
        k = np.asarray(st.k_est, float)
        k = k[:, None] if k.ndim == 1 else k
        x = np.divide(k * V, st.var, out=np.zeros_like(V), where=st.var > 0)
        return np.clip(self.c * np.cbrt(x), self.b_lo, self.b_hi)

    def __call__(self, st):
        return _band_move(st.w_pre, st.w_tgt, self.width(st), self.to, self.zero_exit)


@dataclass
class BenefitRule(TradeRule):
    """Minimum expected trade benefit. Treat the target as the exposure the forecast justifies
    for its expected remaining life H = 1 / (1 - phi) sessions (phi: estimated persistence).
    Holding a deviation d costs about (gamma/2) var d^2 per session, so over H sessions closing
    the gap is worth (gamma/2) H var d^2 against a cost k |d| plus an uncertainty allowance u.
    Minimising (gamma/2) H var (w - w_tgt)^2 + k |w - w_pre| gives: trade to the boundary of the
    band b = k / (gamma H var) (+ u), else hold. ``gamma`` is the one free parameter.
    ``use_oracle_phi`` swaps in the true persistence (diagnostic only)."""

    gamma: float = 5.0
    u: float = 0.0
    b_lo: float = 0.0
    b_hi: float = 0.25
    use_oracle_phi: bool = False
    zero_exit: bool = False
    name: str = "benefit"

    def width(self, st):
        phi = st.oracle_phi if self.use_oracle_phi else st.phi
        phi = np.clip(np.broadcast_to(np.asarray(phi, float), st.wealth.shape), 0.0, 0.999)
        H = 1.0 / (1.0 - phi)
        k = np.asarray(st.k_est, float)
        k = k[:, None] if k.ndim == 1 else k
        den = self.gamma * H[:, None] * st.var
        b = np.divide(k, den, out=np.full_like(st.var, self.b_hi), where=den > 0) + self.u
        return np.clip(b, self.b_lo, self.b_hi)

    def __call__(self, st):
        return _band_move(st.w_pre, st.w_tgt, self.width(st), "boundary", self.zero_exit)


@dataclass
class BandPartial(TradeRule):
    """A band, and outside it a partial move toward the target (band then alpha)."""

    b: float = 0.02
    alpha: float = 0.5
    name: str = "band_partial"

    def __call__(self, st):
        gap = st.w_tgt - st.w_pre
        return np.where(np.abs(gap) > self.b, st.w_pre + self.alpha * gap, st.w_pre)


# --------------------------------------------------------------------------- policy
@dataclass
class Policy:
    name: str
    trade: TradeRule = field(default_factory=Immediate)
    target: TargetRule = field(default_factory=Raw)
    decide_every: int = 1  # position-management frequency (sessions)
    offset: int = 0  # decision-day offset (timing luck)

    def reset(self, P: int, m: int) -> None:
        self.trade.reset(P, m)
        self.target.reset(P, m)

    def describe(self) -> dict:
        def d(o):
            return {"class": type(o).__name__, **{k: v for k, v in vars(o).items() if not k.startswith("_")}}

        return {
            "name": self.name,
            "trade": d(self.trade),
            "target": d(self.target),
            "decide_every": self.decide_every,
            "offset": self.offset,
        }
