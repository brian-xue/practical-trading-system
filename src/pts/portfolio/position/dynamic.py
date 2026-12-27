"""Exit and re-entry policies for one risky asset (Phase 4 Experiment 2A/2B).

A policy here is a causal map from the observable close prices up to the close of t to the
*desired weight* of the risky asset decided at that close. The Phase 4 closed-loop simulator
then executes it (orders sized at the close, filled at the next open, costs, gaps, whole
shares and minimum fees as configured): see :func:`desired_to_arrays` and :class:`Desired`.
Nothing here reads open prices, future closes or any hidden state. The decision price that a
rule uses (entry, peak, exit level) is the close at which it decided; the fill is at the next
open, so a stop is always executed after the overnight gap, never at its threshold.

State per path: ``in`` (holding the base position, possibly partly cut), ``entry`` and
``peak`` (closes since the last entry), ``ex_px`` and ``ex_t`` (close and session of the last
exit), and a rebuild ramp. Every rule is vectorised over paths and loops over sessions.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace

import numpy as np

from .arrays import MarketArrays

_EPS = 1e-12


# --------------------------------------------------------------------------- observables
def sma(C: np.ndarray, n: int) -> np.ndarray:
    """Simple moving average of closes over the last n sessions including t (NaN before)."""
    cs = np.cumsum(C, axis=1)
    out = np.full_like(C, np.nan)
    out[:, n - 1] = cs[:, n - 1] / n
    out[:, n:] = (cs[:, n:] - cs[:, :-n]) / n
    return out


def ewma_vol(C: np.ndarray, hl: float = 32.0) -> np.ndarray:
    """EWMA daily volatility of close-to-close log returns up to and including t."""
    r = np.zeros_like(C)
    r[:, 1:] = np.log(C[:, 1:] / C[:, :-1])
    lam = 0.5 ** (1.0 / hl)
    v = np.empty_like(C)
    acc = np.full(C.shape[0], (0.16**2) / 252)
    for t in range(C.shape[1]):
        acc = lam * acc + (1 - lam) * r[:, t] ** 2
        v[:, t] = acc
    return np.sqrt(v)


def rolling_max(C: np.ndarray, n: int) -> np.ndarray:
    out = np.empty_like(C)
    for t in range(C.shape[1]):
        out[:, t] = C[:, max(0, t - n + 1) : t + 1].max(1)
    return out


@dataclass
class Obs:
    """Observable features computed once per market (all causal: index t uses closes <= t)."""

    C: np.ndarray
    vol: np.ndarray
    vol_short: np.ndarray
    vol_long: np.ndarray
    sma: dict = field(default_factory=dict)
    hi252: np.ndarray | None = None

    @classmethod
    def build(cls, C: np.ndarray, sma_n=(50, 100, 200)) -> Obs:
        o = cls(C=C, vol=ewma_vol(C, 32.0), vol_short=ewma_vol(C, 10.0), vol_long=ewma_vol(C, 126.0))
        for n in sma_n:
            o.sma[n] = sma(C, n)
        o.hi252 = rolling_max(C, 252)
        return o

    def get_sma(self, n):
        if n not in self.sma:
            self.sma[n] = sma(self.C, n)
        return self.sma[n]


# --------------------------------------------------------------------------- exit rules
@dataclass(frozen=True)
class Exit:
    """``kind``: none, fixed (L below entry), trailing (L below peak since entry), voltrail
    (k x EWMA vol x sqrt(21) below peak, in log), time (still below entry after n sessions),
    trend (close below its n-session SMA). ``cut_to``: the fraction of the base position kept
    after the exit (0 = full liquidation, 0.5 = halve)."""

    kind: str = "none"
    L: float = 0.10
    k: float = 3.0
    n: int = 200
    cut_to: float = 0.0

    @property
    def label(self) -> str:
        if self.kind == "none":
            return "hold"
        p = {
            "fixed": f"{self.L:.0%}",
            "trailing": f"{self.L:.0%}",
            "voltrail": f"{self.k:g}s",
            "time": f"{self.n}d",
            "trend": f"sma{self.n}",
        }[self.kind]
        cut = "" if self.cut_to == 0 else f"_cut{self.cut_to:g}"
        return f"{self.kind}{p}{cut}"

    def fires(self, o: Obs, t: int, entry, peak, days_in) -> np.ndarray:
        c = o.C[:, t]
        if self.kind == "none":
            return np.zeros_like(c, bool)
        if self.kind == "fixed":
            return c <= entry * (1 - self.L)
        if self.kind == "trailing":
            return c <= peak * (1 - self.L)
        if self.kind == "voltrail":
            return np.log(c / peak) <= -self.k * o.vol[:, t] * math.sqrt(21)
        if self.kind == "time":
            return (days_in >= self.n) & (c < entry)
        if self.kind == "trend":
            s = o.get_sma(self.n)[:, t]
            return np.isfinite(s) & (c < s)
        raise ValueError(self.kind)


@dataclass(frozen=True)
class Reentry:
    """``kind``: immediate (next session), cooldown (n sessions out), recover (close strictly above
    the exit close x (1 + h); h > 0 is hysteresis), trend (close above its n-session SMA),
    volnorm (short EWMA vol back below the long one, at least 5 sessions out), never.
    ``ramp``: sessions over which the position is rebuilt linearly after re-entry (1 = at once)."""

    kind: str = "immediate"
    n: int = 21
    h: float = 0.0
    ramp: int = 1

    @property
    def label(self) -> str:
        p = {
            "immediate": "",
            "cooldown": f"{self.n}d",
            "recover": f"{self.h:+.0%}",
            "trend": f"sma{self.n}",
            "volnorm": "",
            "never": "",
        }[self.kind]
        r = "" if self.ramp <= 1 else f"_ramp{self.ramp}"
        return f"re_{self.kind}{p}{r}"

    def fires(self, o: Obs, t: int, ex_px, ex_t) -> np.ndarray:
        c = o.C[:, t]
        out_days = t - ex_t
        if self.kind == "immediate":
            return out_days >= 1
        if self.kind == "cooldown":
            return out_days >= self.n
        if self.kind == "recover":
            return c > ex_px * (1 + self.h)
        if self.kind == "trend":
            s = o.get_sma(self.n)[:, t]
            return np.isfinite(s) & (c > s)
        if self.kind == "volnorm":
            return (out_days >= 5) & (o.vol_short[:, t] <= o.vol_long[:, t])
        if self.kind == "never":
            return np.zeros_like(c, bool)
        raise ValueError(self.kind)


# --------------------------------------------------------------------------- policies
@dataclass
class Episode:
    """Diagnostics of exits (decision closes), filled by :meth:`StopPolicy.weights`."""

    exit_t: list = field(default_factory=list)  # (path, t, close)
    reentry_t: list = field(default_factory=list)


@dataclass(frozen=True)
class StopPolicy:
    """Exit rule plus re-entry rule on a base weight ``base`` (fraction of wealth)."""

    exit: Exit = Exit()
    reentry: Reentry = Reentry()
    base: float = 1.0

    @property
    def label(self) -> str:
        if self.exit.kind == "none":
            return f"hold{self.base:g}" if self.base != 1 else "buy_hold"
        b = "" if self.base == 1 else f"_b{self.base:g}"
        return f"{self.exit.label}+{self.reentry.label}{b}"

    def weights(self, o: Obs, start: int, log: dict | None = None) -> np.ndarray:
        C = o.C
        P, T = C.shape
        w = np.zeros((P, T))
        inn = np.ones(P, bool)
        entry = C[:, start].copy()
        peak = entry.copy()
        days_in = np.zeros(P)
        ex_px = np.zeros(P)
        ex_t = np.full(P, -(10**9))
        ramp = np.ones(P)  # current rebuild fraction
        cut = self.exit.cut_to
        level = np.ones(P)  # 1 = full base, cut_to after a partial exit
        n_exit = np.zeros(P)
        for t in range(start, T):
            c = C[:, t]
            if t > start:
                # out of the market (or cut): re-entry check first, then update the held state
                out = ~inn
                re = np.zeros(P, bool)
                if out.any():
                    re = out & self.reentry.fires(o, t, ex_px, ex_t)
                    if re.any():
                        inn = inn | re
                        entry = np.where(re, c, entry)
                        peak = np.where(re, c, peak)
                        days_in = np.where(re, 0, days_in)
                        level = np.where(re, 1.0, level)
                        ramp = np.where(re, 1.0 / max(self.reentry.ramp, 1), ramp)
                        if log is not None:
                            for p in np.flatnonzero(re):
                                log["reentry"].append((int(p), t, float(c[p])))
                held = inn & ~re
                peak = np.where(held, np.maximum(peak, c), peak)
                days_in = np.where(held, days_in + 1, days_in)
                step = 1.0 / max(self.reentry.ramp, 1)
                ramp = np.where(held & (ramp < 1), np.minimum(1.0, ramp + step), ramp)
                ex = held & self.exit.fires(o, t, entry, peak, days_in)
                if ex.any():
                    inn = inn & ~ex
                    ex_px = np.where(ex, c, ex_px)
                    ex_t = np.where(ex, t, ex_t)
                    level = np.where(ex, cut, level)
                    n_exit += ex
                    if log is not None:
                        for p in np.flatnonzero(ex):
                            log["exit"].append((int(p), t, float(c[p])))
            w[:, t] = self.base * np.where(inn, ramp, level)
        return w


@dataclass(frozen=True)
class Progressive:
    """Exposure falls linearly from the base at a drawdown ``a`` (from the 252-session high) to
    ``floor`` x base at drawdown ``b``, and rises again as the drawdown shrinks."""

    a: float = 0.05
    b: float = 0.20
    floor: float = 0.0
    base: float = 1.0

    @property
    def label(self) -> str:
        return f"progressive{self.a:.0%}-{self.b:.0%}_f{self.floor:g}"

    def weights(self, o: Obs, start: int, log=None) -> np.ndarray:
        dd = 1.0 - o.C / o.hi252
        x = np.clip((dd - self.a) / (self.b - self.a), 0.0, 1.0)
        w = self.base * (1.0 - (1.0 - self.floor) * x)
        w[:, :start] = 0.0
        return w


@dataclass(frozen=True)
class DrawdownCap:
    """Grossman-Zhou style drawdown control on the strategy's own *paper* wealth (marked at
    closes, filled at the same close, no costs): exposure = min(base, mult x (1 - alpha x max
    wealth / wealth)).

    Only in continuous time with continuous prices and no costs does this keep wealth above
    alpha x its running maximum. Here the account trades at the next open, pays costs and goes
    through overnight gaps, so the executed account can and does fall below the floor (56 of
    24,000 confirmation paths beyond 20%, worst 21.6%; correction round v2). It is a soft
    target, not a guarantee. :class:`ExecutedDrawdownCap` uses the executed account instead."""

    alpha: float = 0.80
    mult: float = 3.0
    base: float = 1.0
    rf_daily: float = 0.02 / 252

    @property
    def label(self) -> str:
        return f"ddcap{1 - self.alpha:.0%}_m{self.mult:g}"

    def weights(self, o: Obs, start: int, log=None) -> np.ndarray:
        C = o.C
        P, T = C.shape
        w = np.zeros((P, T))
        Wp = np.ones(P)
        M = np.ones(P)
        prev = np.zeros(P)
        for t in range(start, T):
            if t > start:
                r = C[:, t] / C[:, t - 1] - 1.0
                Wp = Wp * (1 + prev * r + (1 - prev) * self.rf_daily)
                M = np.maximum(M, Wp)
            e = np.clip(self.mult * (1.0 - self.alpha * M / Wp), 0.0, self.base)
            w[:, t] = e
            prev = e
        return w


@dataclass
class ExecutedDrawdownCap:
    """Trade rule (for :class:`pts.portfolio.position.managers.Policy`) that applies the
    drawdown cap to the *executed* account (v2 correction).

    At each decision close t it reads the account wealth from the simulator (holdings after the
    fills at the open of t and their fees, marked at the close of t, cash with interest), keeps
    its running maximum M since the first decision, and limits the weight to

        cap_t = clip(mult x (1 - alpha x M / W_t), 0, base).

    The target is min(desired weight, cap_t); ``inner`` (a trade rule, the experiment's band by
    default) then decides the trade, except that a holding above cap_t + ``tol`` is always cut to
    cap_t, so the band never keeps a position the cap has asked to reduce. Orders still fill at
    the next open, so an overnight gap or a fall between the close and the fill can take the
    account below alpha x M: the rule bounds the risk it takes, it does not guarantee the floor.
    """

    alpha: float = 0.80
    mult: float = 3.0
    base: float = 1.0
    tol: float = 0.005
    inner: object = None
    name: str = "exec_ddcap"

    def __post_init__(self):
        if self.inner is None:
            from .managers import Band

            self.inner = Band(b=0.02, to="target", zero_exit=True)
        self._M = None

    @property
    def label(self) -> str:
        return f"execddcap{1 - self.alpha:.0%}_m{self.mult:g}"

    def reset(self, P: int, m: int) -> None:
        self._M = None
        if hasattr(self.inner, "reset"):
            self.inner.reset(P, m)

    def cap(self, wealth: np.ndarray) -> np.ndarray:
        W = np.asarray(wealth, float)
        self._M = W.copy() if self._M is None else np.maximum(self._M, W)
        return np.clip(self.mult * (1.0 - self.alpha * self._M / np.maximum(W, _EPS)), 0.0, self.base)

    def __call__(self, st):
        c = self.cap(st.wealth)[:, None]
        tgt = np.minimum(np.nan_to_num(st.w_tgt, nan=0.0), c)
        w = np.asarray(self.inner(replace(st, w_tgt=tgt)), float)
        over = st.w_pre > c + self.tol
        return np.where(over, np.minimum(w, c), w)


@dataclass(frozen=True)
class Constant:
    """Constant desired weight (rebalanced by the trade rule)."""

    level: float = 1.0

    @property
    def label(self) -> str:
        return f"const{self.level:.2f}"

    def weights(self, o: Obs, start: int, log=None) -> np.ndarray:
        w = np.full(o.C.shape, self.level)
        w[:, :start] = 0.0
        return w


# --------------------------------------------------------------------------- execution glue
class Desired:
    """Target builder for :func:`pts.portfolio.position.sim.run` whose 'forecast' input is the
    desired weight itself (clipped to [0, cap])."""

    def __init__(self, cap: float = 1.0):
        self._cap = cap

    def __call__(self, f, var=None):
        return np.clip(np.nan_to_num(f, nan=0.0), 0.0, self._cap), np.zeros(f.shape[0])


def desired_to_arrays(arr: MarketArrays, w: np.ndarray) -> MarketArrays:
    """Copy of ``arr`` whose forecast field carries the desired weight (P, T) of asset 0."""
    return replace(arr, forecast=np.asarray(w, float)[:, :, None])


def shuffled(w: np.ndarray, shift: int = 1) -> np.ndarray:
    """The same desired-weight paths assigned to other market paths (path p gets the weights
    decided on path p + shift). Exposure, turnover and episode lengths are kept exactly; any
    information about the market path is destroyed. Used to separate timing information from
    reduced exposure and trading."""
    return np.roll(w, shift, axis=0)


def episodes_stats(C: np.ndarray, w: np.ndarray, start: int, base: float = 1.0, horizon: int = 63) -> dict:
    """Out-of-market episodes from the desired weight path (decision closes).

    An episode starts at a close where the desired weight falls below ``base`` - 1e-9 after a
    close at or above it, and ends at the first close where it is back at the base. For each:
    log(close at re-entry / close at exit) (negative: losses avoided, positive: bought back
    higher, i.e. missed recovery or whipsaw), length, and whether the exit was false (the close
    ``horizon`` sessions after the exit is at or above the exit close). Uses future closes for
    diagnostics only."""
    P, T = C.shape
    below = w < base - 1e-9
    rows = []
    for p in range(P):
        t = start + 1
        while t < T:
            if below[p, t] and not below[p, t - 1]:
                t0 = t
                while t < T and below[p, t]:
                    t += 1
                t1 = t if t < T else T - 1
                lr = math.log(C[p, t1] / C[p, t0])
                fut = C[p, min(T - 1, t0 + horizon)]
                rows.append((p, t0, t1, lr, t1 - t0, fut >= C[p, t0], t < T))
            else:
                t += 1
    years = (T - start) / 252
    if not rows:
        return {"exits_per_year": 0.0, "out_frac": float(below[:, start:].mean()), "n": 0}
    a = np.array([(r[3], r[4], r[5], r[6]) for r in rows], float)
    lr, ln, false_exit, closed = a.T
    paths = np.array([r[0] for r in rows])
    re_within = []
    for p in range(P):  # re-exits within 10 sessions of a re-entry (churn at a threshold)
        pr = [r for r in rows if r[0] == p]
        for i in range(1, len(pr)):
            re_within.append(pr[i][1] - pr[i - 1][2] <= 10)
    return {
        "n": len(rows),
        "exits_per_year": len(rows) / P / years,
        "out_frac": float(below[:, start:].mean()),
        "mean_len": float(ln.mean()),
        "whipsaw_frac": float((lr[closed == 1] > 0).mean()) if (closed == 1).any() else None,
        "missed_recovery_per_year": float(np.clip(lr, 0, None).sum() / P / years),
        "avoided_loss_per_year": float(np.clip(-lr, 0, None).sum() / P / years),
        "false_exit_frac": float(false_exit.mean()),
        "churn_frac": float(np.mean(re_within)) if re_within else 0.0,
        "paths_with_exit": float(len(set(paths.tolist())) / P),
    }
