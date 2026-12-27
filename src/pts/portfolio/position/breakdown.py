"""Signal-breakdown detection and responses (Phase 4 Experiment 2C).

The strategy holds w_t = clip(w0 + kappa * zbar_t, 0, 1) in one risky asset, where z_t is the
published forecast standardised by its own causal running scale and zbar its EWMA. Detectors
watch the *skill increment*

    u_t = z_{t-1} x r_t / sigma_{t-1}

(r_t close-to-close log return, sigma an EWMA volatility up to t-1). Under an intact signal
E[u_t] equals the forecast's information coefficient; after a breakdown it falls to 0 or below.
u_t uses only the published forecast and prices, never the position, so every detector keeps
running while the strategy is suspended: the hypothetical forecast record continues and a
recovery can be seen without holding the position.

Detectors return, per session t (decided at the close of t), either an alarm flag (switch
detectors: CUSUM, rolling mean, HMM switch, drawdown of the hypothetical active P&L) or a scale
in [0, 1] (gradual detectors: discounted Bayesian slope, HMM probability, BOCPD). Responses turn
that into a desired weight: continue, fallback to w0, suspend to cash, or scale the active part.

``mu0`` is the information coefficient the trader *believes* the intact signal has (its design
value, e.g. from a backtest). Misspecification is studied by setting it to 0.5x or 2x the truth.
Thresholds of switch detectors are calibrated, on separate seeds, to a target probability of at
least one false alarm in the ten-year evaluation window of an intact signal.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .dynamic import ewma_vol


# --------------------------------------------------------------------------- inputs
def standardise(f: np.ndarray, start: int, hl: float = 126.0) -> np.ndarray:
    """z_t = f_t / running RMS of f up to t (EWMA, seeded on the warm-up sessions)."""
    _P, T = f.shape
    lam = 0.5 ** (1.0 / hl)
    v = (f[:, :start] ** 2).mean(1)
    z = np.zeros_like(f)
    for t in range(T):
        if t >= start:
            v = lam * v + (1 - lam) * f[:, t] ** 2
        z[:, t] = f[:, t] / np.sqrt(np.maximum(v, 1e-12))
    return z


def ewma(x: np.ndarray, hl: float) -> np.ndarray:
    lam = 0.5 ** (1.0 / hl)
    out = np.empty_like(x)
    acc = x[:, 0].copy()
    for t in range(x.shape[1]):
        acc = lam * acc + (1 - lam) * x[:, t]
        out[:, t] = acc
    return out


@dataclass
class SignalInputs:
    z: np.ndarray  # (P, T) standardised forecast published at close t
    zbar: np.ndarray  # (P, T) smoothed forecast used for trading
    u: np.ndarray  # (P, T) skill increment z_{t-1} r_t / sigma_{t-1} (0 at t = 0)
    r: np.ndarray  # (P, T) close-to-close log return

    @classmethod
    def build(cls, C: np.ndarray, f: np.ndarray, start: int, smooth_hl: float = 5.0) -> SignalInputs:
        z = standardise(f, start)
        r = np.zeros_like(C)
        r[:, 1:] = np.log(C[:, 1:] / C[:, :-1])
        sig = ewma_vol(C, 32.0)
        u = np.zeros_like(C)
        u[:, 1:] = z[:, :-1] * r[:, 1:] / np.maximum(sig[:, :-1], 1e-6)
        return cls(z=z, zbar=ewma(z, smooth_hl), u=u, r=r)


@dataclass(frozen=True)
class Strategy:
    w0: float = 0.5
    kappa: float = 0.25

    def active(self, si: SignalInputs) -> np.ndarray:
        return np.clip(self.w0 + self.kappa * si.zbar, 0.0, 1.0)


# --------------------------------------------------------------------------- switch detectors
@dataclass(frozen=True)
class Cusum:
    """Page CUSUM for a fall of E[u] from mu0 to 0 (reference k = mu0/2); alarm at S > h. While
    in alarm an upward CUSUM R = max(0, R + u - mu0/2) runs on the hypothetical record; resume
    at R > h (then S = 0)."""

    h: float = 5.0
    name: str = "cusum"

    def alarms(self, u: np.ndarray, start: int, mu0: float, **_) -> np.ndarray:
        P, T = u.shape
        S = np.zeros(P)
        R = np.zeros(P)
        al = np.zeros(P, bool)
        out = np.zeros((P, T), bool)
        k = mu0 / 2.0
        for t in range(start + 1, T):
            x = u[:, t]
            S = np.where(al, S, np.maximum(0.0, S + k - x))
            R = np.where(al, np.maximum(0.0, R + x - k), 0.0)
            new = ~al & (S > self.h)
            res = al & (R > self.h)
            al = (al | new) & ~res
            S = np.where(res, 0.0, S)
            out[:, t] = al
        return out


@dataclass(frozen=True)
class RollMean:
    """Rolling mean of u over n sessions: alarm when its t statistic against mu0 is below -h,
    resume when its t statistic against 0 is above h."""

    n: int = 252
    h: float = 2.0
    name: str = "rollmean"

    def alarms(self, u: np.ndarray, start: int, mu0: float, **_) -> np.ndarray:
        P, T = u.shape
        cs = np.cumsum(u, axis=1)
        out = np.zeros((P, T), bool)
        al = np.zeros(P, bool)
        for t in range(start + 1, T):
            lo = max(start, t - self.n)
            n = t - lo
            if n < 21:
                continue
            m = (cs[:, t] - cs[:, lo]) / n
            sq = math.sqrt(n)
            new = ~al & ((m - mu0) * sq < -self.h)
            res = al & (m * sq > self.h)
            al = (al | new) & ~res
            out[:, t] = al
        return out


@dataclass(frozen=True)
class ActiveDrawdown:
    """Drawdown of the hypothetical active P&L (w_active - w0) x r, in units of its own
    annualised volatility: alarm above h, resume once the drawdown is back below h / 2.

    ``init`` sets the starting value of the EWMA variance of the active return:

    * ``"causal"`` (v2, default): each path's own mean square active return over the warm-up
      sessions 1..start, all known at the close of ``start``. The alarm at t then depends only on
      that path's data up to t.
    * ``"pooled_v1"``: the frozen v1 rule, the mean over *all paths* of the squared active return
      of sessions start+1..start+63. It looks up to 63 sessions ahead and mixes paths, so an
      alarm can change when a later price or another path in the batch changes. Kept only to
      reproduce the frozen Experiment 2 results (protocol exp2-confirmation-v1); never use it
      for new work.
    """

    h: float = 1.5
    name: str = "active_dd"
    init: str = "causal"

    def alarms(self, u: np.ndarray, start: int, mu0: float, *, w_act=None, r=None, w0=0.5, **_) -> np.ndarray:
        P, T = u.shape
        a = np.zeros((P, T))
        a[:, 1:] = (w_act[:, :-1] - w0) * r[:, 1:]
        if self.init == "causal":
            v = (a[:, 1 : start + 1] ** 2).mean(1) + 1e-12
        elif self.init == "pooled_v1":
            v = None
        else:
            raise ValueError("init must be 'causal' or 'pooled_v1'")
        a[:, : start + 1] = 0.0
        if v is None:
            v = np.full(P, np.mean(a[:, start + 1 : start + 64] ** 2) + 1e-12)
        A = np.cumsum(a, axis=1)
        lam = 0.5 ** (1 / 252)
        out = np.zeros((P, T), bool)
        al = np.zeros(P, bool)
        M = np.zeros(P)
        for t in range(start + 1, T):
            v = lam * v + (1 - lam) * a[:, t] ** 2
            M = np.maximum(M, A[:, t])
            dd = (M - A[:, t]) / np.sqrt(v * 252)
            new = ~al & (dd > self.h)
            res = al & (dd < self.h / 2)
            al = (al | new) & ~res
            out[:, t] = al
        return out


@dataclass(frozen=True)
class HMMSwitch:
    """Two-state filter on u: good (mean mu0) or broken (mean 0), unit variance; break and
    repair probabilities per session p_b, p_r. Alarm when P(good) < h, resume when > 1 - h."""

    h: float = 0.2
    p_b: float = 1 / 2520
    p_r: float = 1 / 504
    name: str = "hmm_switch"

    def prob(self, u: np.ndarray, start: int, mu0: float) -> np.ndarray:
        return hmm_prob(u, start, mu0, self.p_b, self.p_r)

    def alarms(self, u: np.ndarray, start: int, mu0: float, **_) -> np.ndarray:
        pg = self.prob(u, start, mu0)
        P, T = u.shape
        out = np.zeros((P, T), bool)
        al = np.zeros(P, bool)
        for t in range(start + 1, T):
            new = ~al & (pg[:, t] < self.h)
            res = al & (pg[:, t] > 1 - self.h)
            al = (al | new) & ~res
            out[:, t] = al
        return out


def hmm_prob(u, start, mu0, p_b, p_r) -> np.ndarray:
    P, T = u.shape
    pg = np.ones((P, T))
    p = np.full(P, 1.0 - p_b)
    for t in range(start + 1, T):
        x = u[:, t]
        prior = p * (1 - p_b) + (1 - p) * p_r
        lg = np.exp(-0.5 * (x - mu0) ** 2)
        lb = np.exp(-0.5 * x**2)
        p = prior * lg / (prior * lg + (1 - prior) * lb)
        p = np.clip(p, 1e-9, 1 - 1e-9)
        pg[:, t] = p
    return pg


# --------------------------------------------------------------------------- gradual detectors
@dataclass(frozen=True)
class BayesSlope:
    """Discounted normal posterior of b in u_t = b + e_t (e ~ N(0, 1)), prior N(mu0, mu0^2),
    effective window ``window`` sessions. Scale = clip(posterior mean / mu0, 0, 1)."""

    window: int = 504
    name: str = "bayes"

    def scale(self, u: np.ndarray, start: int, mu0: float, **_) -> np.ndarray:
        P, T = u.shape
        d = 1.0 - 1.0 / self.window
        prec0 = 1.0 / mu0**2
        prec = np.full(P, prec0)
        s = np.full(P, prec0 * mu0)
        out = np.ones((P, T))
        for t in range(start + 1, T):
            # discount the data, keep the prior: precision and sum shrink toward the prior
            prec = prec0 + d * (prec - prec0) + 1.0
            s = prec0 * mu0 + d * (s - prec0 * mu0) + u[:, t]
            out[:, t] = np.clip((s / prec) / mu0, 0.0, 1.0)
        return out


@dataclass(frozen=True)
class HMMGradual:
    p_b: float = 1 / 2520
    p_r: float = 1 / 504
    name: str = "hmm_prob"

    def scale(self, u: np.ndarray, start: int, mu0: float, **_) -> np.ndarray:
        return hmm_prob(u, start, mu0, self.p_b, self.p_r)


@dataclass(frozen=True)
class BOCPD:
    """Adams-MacKay Bayesian online change-point detection on u (unit variance, segment mean
    ~ N(mu0, mu0^2), constant hazard 1/H), run length truncated at R. Scale = clip(posterior
    mean of the current segment's mean / mu0, 0, 1)."""

    H: int = 1260
    R: int = 600
    name: str = "bocpd"

    def scale(self, u: np.ndarray, start: int, mu0: float, **_) -> np.ndarray:
        P, T = u.shape
        R = self.R
        hz = 1.0 / self.H
        prec0 = 1.0 / mu0**2
        # state per run length r = 0..R-1: log weight, posterior precision and sum
        logw = np.full((P, R), -np.inf)
        logw[:, 0] = 0.0
        prec = np.full((P, R), prec0)
        sm = np.full((P, R), prec0 * mu0)
        out = np.ones((P, T))
        lh, l1h = math.log(hz), math.log(1 - hz)
        for t in range(start + 1, T):
            x = u[:, t][:, None]
            m = sm / prec
            pv = 1.0 + 1.0 / prec
            lp = -0.5 * (x - m) ** 2 / pv - 0.5 * np.log(pv)
            a = logw + lp
            grow = a + l1h
            cp = np.logaddexp.reduce(a + lh, axis=1)
            nw = np.empty_like(logw)
            nw[:, 0] = cp
            nw[:, 1:] = grow[:, :-1]
            nw[:, -1] = np.logaddexp(nw[:, -1], grow[:, -1])  # truncation: lump the tail
            nw -= np.logaddexp.reduce(nw, axis=1)[:, None]
            np_ = np.empty_like(prec)
            ns = np.empty_like(sm)
            np_[:, 0] = prec0
            ns[:, 0] = prec0 * mu0
            np_[:, 1:] = prec[:, :-1] + 1.0
            ns[:, 1:] = sm[:, :-1] + u[:, t][:, None]
            np_[:, -1] = prec[:, -1] + 1.0
            ns[:, -1] = sm[:, -1] + u[:, t]
            logw, prec, sm = nw, np_, ns
            mean = (np.exp(logw) * (sm / prec)).sum(1)
            out[:, t] = np.clip(mean / mu0, 0.0, 1.0)
        return out


# --------------------------------------------------------------------------- responses
@dataclass(frozen=True)
class Response:
    """How a detector's output becomes the desired weight.

    ``kind``: continue, fallback (w0 while in alarm), suspend (cash while in alarm), gradual
    (w0 + scale x (w_active - w0)), oracle_fallback (w0 while the true loading is below 1: a
    non-implementable reference)."""

    kind: str = "continue"


@dataclass(frozen=True)
class BreakdownPolicy:
    strategy: Strategy
    detector: object | None
    response: Response
    label: str

    def weights(
        self, si: SignalInputs, start: int, mu0: float, loading=None
    ) -> tuple[np.ndarray, np.ndarray]:
        """Returns (desired weight, state): state is the alarm flag (switch) or 1 - scale."""
        w_act = self.strategy.active(si)
        w0 = self.strategy.w0
        k = self.response.kind
        state = np.zeros_like(w_act)
        if k == "continue":
            w = w_act
        elif k == "benchmark":
            w = np.full_like(w_act, w0)
        elif k == "oracle_fallback":
            state = (loading < 1.0 - 1e-9).astype(float)
            w = np.where(state > 0, w0, w_act)
        elif k in ("fallback", "suspend"):
            al = self.detector.alarms(si.u, start, mu0, w_act=w_act, r=si.r, w0=w0)
            state = al.astype(float)
            w = np.where(al, w0 if k == "fallback" else 0.0, w_act)
        elif k == "gradual":
            sc = self.detector.scale(si.u, start, mu0)
            state = 1.0 - sc
            w = w0 + sc * (w_act - w0)
        else:
            raise ValueError(k)
        w = np.array(w, float)
        w[:, :start] = 0.0
        return w, state


def detection_stats(state: np.ndarray, tau: np.ndarray, loading: np.ndarray, start: int, thr=0.5) -> dict:
    """Detection diagnostics from a state path (alarm flag or 1 - scale; 'alarmed' = state > thr).

    false alarm: alarmed before tau (or ever, when there is no breakdown); delay: first alarmed
    session at or after tau minus tau (missed when never); missed-opportunity share: share of
    sessions with an intact loading (= 1) spent alarmed; recovery delay (temporary breaks):
    first non-alarmed session after the loading is back to 1 minus that session.

    v1, kept to reproduce the frozen results. Known defects (corrected in
    :func:`detection_stats_v2`): ``detected`` counts an alarm already running at tau and an alarm
    first raised after the signal has recovered; the recovery delay is 0 for paths not in alarm
    at the recovery, so its median mixes those paths in."""
    _P, T = state.shape
    al = state > thr
    tt = np.arange(T)
    intact = loading >= 1.0 - 1e-9
    out = {}
    has = tau >= 0
    pre = np.where(has[:, None], tt[None, :] < tau[:, None], True) & (tt[None, :] > start)
    out["false_alarm"] = float((al & pre).any(1).mean())
    if has.any():
        delays = []
        for p in np.flatnonzero(has):
            idx = np.flatnonzero(al[p, tau[p] :])
            delays.append(idx[0] if idx.size else np.nan)
        d = np.array(delays, float)
        out["detected"] = float(np.isfinite(d).mean())
        out["delay_median"] = float(np.nanmedian(d)) if np.isfinite(d).any() else None
        rec = []
        for p in np.flatnonzero(has):
            back = np.flatnonzero(intact[p, tau[p] :])
            if back.size and back[0] > 0:
                t_back = tau[p] + back[0]
                if al[p, t_back - 1] or al[p, t_back]:
                    idx = np.flatnonzero(~al[p, t_back:])
                    rec.append(idx[0] if idx.size else np.nan)
                else:
                    rec.append(0.0)
        if rec:
            r = np.array(rec, float)
            out["recovery_delay_median"] = float(np.nanmedian(r)) if np.isfinite(r).any() else None
            out["never_resumed"] = float(np.isnan(r).mean())
    live = intact & (tt[None, :] > start)
    out["alarmed_while_intact"] = float((al & live).sum() / max(live.sum(), 1))
    return out


def detection_stats_v2(
    state: np.ndarray, tau: np.ndarray, loading: np.ndarray, start: int, thr: float = 0.5
) -> dict:
    """Detection diagnostics with mutually exclusive outcomes (protocol v2).

    The failure window of a path with a breakdown is [tau, end), where end is the first session
    after tau whose loading is back to 1 (the path length when it never is). The loading
    at tau first changes the return observed at tau + 1, so an alarm *onset* (alarmed at t and
    not at t - 1) counts as a response to the breakdown only at t > tau. Each such path falls in
    exactly one class:

    * ``pre_existing``: already in alarm at tau (an earlier false alarm still running);
    * ``timely``: not pre-existing, and an onset at tau < t < end (delay = first onset - tau);
    * ``late_after_recovery``: no onset inside the window, an onset at or after end (only
      temporary failures have an end);
    * ``never``: no onset at or after tau and not pre-existing.

    ``missed`` = late_after_recovery + never. Recovery (temporary failures): among the paths in
    alarm at end - 1 or at end, the share that leave the alarm before the path ends, the median
    and 90th percentile of (first non-alarmed session at or after end) - end over those that do,
    and ``never_resumed`` = the share that do not. Paths not in alarm at the boundary are left
    out, so the delay is conditional. ``false_alarm`` is the share with any alarm at
    start < t < tau (any time when there is no breakdown), as in v1."""
    P, T = state.shape
    al = state > thr
    tt = np.arange(T)
    intact = loading >= 1.0 - 1e-9
    has = tau >= 0
    pre = np.where(has[:, None], tt[None, :] < tau[:, None], True) & (tt[None, :] > start)
    out: dict = {"paths": int(P), "false_alarm": float((al & pre).any(1).mean())}
    live = intact & (tt[None, :] > start)
    out["alarmed_while_intact"] = float((al & live).sum() / max(live.sum(), 1))
    if not has.any():
        return out
    onset = al.copy()
    onset[:, 1:] &= ~al[:, :-1]
    cls = {"pre_existing": 0, "timely": 0, "late_after_recovery": 0, "never": 0}
    delays, late_lag, rec, unres, at_boundary, temp = [], [], [], 0, 0, 0
    window_share = []
    for p in np.flatnonzero(has):
        t0 = int(tau[p])
        # the loading at tau may still be 1 (a decay starts there), so the return is searched
        # from tau + 1
        back = np.flatnonzero(intact[p, t0 + 1 :])
        end = t0 + 1 + int(back[0]) if back.size else T
        temporary = end < T
        temp += temporary
        if end > t0:
            window_share.append(float(al[p, t0:end].mean()))
        ons = np.flatnonzero(onset[p, t0 + 1 :]) + t0 + 1
        if al[p, t0]:
            cls["pre_existing"] += 1
        elif ons.size and ons[0] < end:
            cls["timely"] += 1
            delays.append(ons[0] - t0)
        elif ons.size:
            cls["late_after_recovery"] += 1
            late_lag.append(ons[0] - end)
        else:
            cls["never"] += 1
        if temporary and (al[p, end - 1] or al[p, end]):
            at_boundary += 1
            idx = np.flatnonzero(~al[p, end:])
            if idx.size:
                rec.append(idx[0])
            else:
                unres += 1
    n = int(has.sum())
    out["breakdown_paths"] = n
    for k, v in cls.items():
        out[k] = v / n
    out["missed"] = (cls["late_after_recovery"] + cls["never"]) / n
    out["delay_median"] = float(np.median(delays)) if delays else None
    out["delay_p90"] = float(np.quantile(delays, 0.9)) if delays else None
    out["late_lag_median"] = float(np.median(late_lag)) if late_lag else None
    out["alarmed_share_of_window"] = float(np.mean(window_share)) if window_share else None
    if temp:
        out["temporary_paths"] = int(temp)
        out["alarmed_at_recovery"] = at_boundary / temp
        if at_boundary:
            out["resumed_share"] = len(rec) / at_boundary
            out["never_resumed"] = unres / at_boundary
            out["recovery_delay_median"] = float(np.median(rec)) if rec else None
            out["recovery_delay_p90"] = float(np.quantile(rec, 0.9)) if rec else None
    return out


def calibrate_threshold(
    make,
    u: np.ndarray,
    start: int,
    mu0: float,
    target: float,
    lo: float,
    hi: float,
    extra: dict | None = None,
    increasing: bool = True,
    iters: int = 18,
) -> float:
    """Bisection on a switch detector's threshold so that the share of intact paths with at
    least one alarm equals ``target``. ``increasing``: a higher threshold gives fewer alarms."""
    extra = extra or {}
    for _ in range(iters):
        mid = 0.5 * (lo + hi)
        fa = make(mid).alarms(u, start, mu0, **extra).any(1).mean()
        if (fa > target) == increasing:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)
