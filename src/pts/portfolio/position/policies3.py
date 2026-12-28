"""Policies for Phase 4 Experiment 3 (inventory engine in ``inventory.py``).

Every implementable policy decides at the close of t from closes up to t and its own book. Causal
features are computed incrementally (state updated once per call, in order). Policies marked
``oracle = True`` also read the hidden truth and exist only as theoretical upper benchmarks.

Families: 4A baselines (Hold, ConstMix, DCA), 4B dip buying (DipBuy), 4C grids (Grid),
4D core + tactical (Grid / DipBuy with a held core), 4E continuous (DevTarget, OracleKelly).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .env3 import YEAR
from .inventory import Ctx, Orders


def _target_shares(ctx: Ctx, w):
    c = ctx.close[:, -1]
    return w * ctx.wealth / c - ctx.sh


class _Ewma:
    """Causal EWMA of daily log returns' square (vol) and of log price (fair value)."""

    def __init__(self, P, hl_vol=63, hl_fair=126):
        self.lv = 0.5 ** (1 / hl_vol)
        self.lf = 0.5 ** (1 / hl_fair)
        self.var = None
        self.fair = None
        self.last = None

    def update(self, ctx: Ctx):
        c = ctx.close
        if self.var is None:  # initialise from the warm-up history (causal: data up to t only)
            lr = np.diff(np.log(c), axis=1)
            self.var = np.mean(lr[:, -126:] ** 2, axis=1)
            self.fair = np.log(c[:, -126:]).mean(1)
            self.last = np.log(c[:, -1])
            return
        x = np.log(c[:, -1])
        r = x - self.last
        self.var = self.lv * self.var + (1 - self.lv) * r * r
        self.fair = self.lf * self.fair + (1 - self.lf) * x
        self.last = x

    @property
    def vol(self):
        return np.sqrt(self.var * YEAR)


# ------------------------------------------------------------------ 4A baselines
@dataclass
class Hold:
    """Buy ``w`` of capital at the first open and never trade again (w=1 buy-and-hold, 0 cash)."""

    w: float = 1.0
    name: str = "bh"

    def reset(self, mk, ex, P):
        self.done = False

    def decide(self, t, ctx):
        if self.done:
            return None
        self.done = True
        return Orders(market=_target_shares(ctx, self.w) if self.w > 0 else None)


@dataclass
class ConstMix:
    """Constant weight ``w``: rebalance every ``every`` sessions, or when the weight drifts more
    than ``band`` (absolute) if ``band`` > 0 (checked daily, trade back to w)."""

    w: float = 0.6
    every: int = 21
    band: float = 0.0
    name: str = "const"

    def reset(self, mk, ex, P):
        self.k = 0

    def decide(self, t, ctx):
        c = ctx.close[:, -1]
        cur = ctx.sh * c / np.maximum(ctx.wealth, 1e-9)
        first = self.k == 0
        self.k += 1
        if self.band > 0 and not first:
            go = np.abs(cur - self.w) > self.band
        elif first or (self.k - 1) % self.every == 0:
            go = np.ones_like(cur, dtype=bool)
        else:
            return None
        q = np.where(go, _target_shares(ctx, self.w), 0.0)
        return Orders(market=q)


@dataclass
class DCA:
    """Invest ``w`` of capital in ``n`` equal monthly tranches, then hold."""

    w: float = 1.0
    n: int = 12
    name: str = "dca12"

    def reset(self, mk, ex, P):
        self.k = 0

    def decide(self, t, ctx):
        i = self.k
        self.k += 1
        if i % 21 != 0 or i // 21 >= self.n:
            return None
        amt = self.w * ctx.capital / self.n
        return Orders(market=np.full(ctx.sh.shape, amt) / ctx.close[:, -1])


# ------------------------------------------------------------------ 4B dip buying
@dataclass
class DipBuy:
    """Core of ``base_w`` (bought once, held), plus tactical tranches bought on declines.

    ``ref``: ``peak`` (running max since start), ``ma`` (200-session moving average) or ``fair``
    (EWMA of log price, half-life 126). The decline is d = 1 - P/ref (``fair``: 1 - exp(x - fair)).
    ``vol_adj``: thresholds are scaled by (EWMA vol / 0.18).
    ``size``: ``dollar`` (tranche x capital), ``share`` (tranche x capital / initial price shares),
    ``prop`` (continuous: extra weight = tranche x d / thresholds[0], capped at max_w).
    Tranche k is bought when d >= thresholds[k] and sold (all of it) when d <= exit_frac x
    thresholds[0] (the price has recovered toward the reference): ``sell`` = ``recover``; or
    ``none`` (never sold: pure averaging down). ``max_w`` caps total exposure; ``reserve`` is
    cash (fraction of capital) that is never spent. ``trend_gate``: no new tranche while the
    252-session return is negative. ``invalidate``: if d exceeds this, sell all tactical tranches
    and buy no new ones until the price recovers to the reference."""

    base_w: float = 0.5
    thresholds: tuple[float, ...] = (0.10, 0.20, 0.30)
    tranche: float = 0.15
    ref: str = "peak"
    size: str = "dollar"
    vol_adj: bool = False
    sell: str = "recover"
    exit_frac: float = 0.25
    max_w: float = 1.0
    reserve: float = 0.0
    trend_gate: bool = False
    invalidate: float | None = None
    name: str = "dip"

    def reset(self, mk, ex, P):
        self.K = len(self.thresholds)
        self.held = np.zeros((P, self.K))  # tactical shares per tranche
        self.started = False
        self.peak = None
        self.ew = _Ewma(P)
        self.ma_sum = None
        self.p0 = None
        self.blocked = np.zeros(P, dtype=bool)
        self.n_inval = np.zeros(P)
        self.pending = None

    def _decline(self, ctx):
        c = ctx.close[:, -1]
        if self.ref == "peak":
            self.peak = c.copy() if self.peak is None else np.maximum(self.peak, c)
            return 1 - c / self.peak
        if self.ref == "ma":
            ma = ctx.close[:, -200:].mean(1)
            return 1 - c / ma
        return 1 - np.exp(np.log(c) - self.ew.fair)

    def decide(self, t, ctx):
        self.ew.update(ctx)
        c = ctx.close[:, -1]
        P = c.shape[0]
        if not self.started:
            self.started = True
            self.p0 = c.copy()
            self._decline(ctx)
            return Orders(market=_target_shares(ctx, self.base_w) if self.base_w > 0 else None)
        # attribute the last fill to tranches (pending tranche changes)
        if self.pending is not None:
            want, ksel = self.pending
            f = ctx.mk_fill
            for k in range(self.K):
                m = ksel == k
                self.held[:, k] += np.where(m & (want > 0), np.minimum(f, want) * (f > 0), 0.0)
            # sells: reduce tranches proportionally to what was sold
            sold = np.maximum(-f, 0.0)
            tot = self.held.sum(1)
            frac = np.where(tot > 0, np.minimum(sold / np.maximum(tot, 1e-12), 1.0), 0.0)
            self.held *= (1 - frac)[:, None]
            self.pending = None
        d = self._decline(ctx)
        th = np.asarray(self.thresholds)[None, :]
        if self.vol_adj:
            th = th * (self.ew.vol / 0.18)[:, None]
        W = ctx.wealth
        q = np.zeros(P)
        ksel = np.full(P, -1)
        want = np.zeros(P)
        if self.invalidate is not None:
            newly = (d >= self.invalidate) & ~self.blocked
            self.n_inval += newly
            self.blocked |= newly
            self.blocked &= ~(d <= 0.0)
        tot = self.held.sum(1)
        # sell on recovery
        if self.sell == "recover":
            rec = (d <= self.exit_frac * th[:, 0]) & (tot > 0)
        else:
            rec = np.zeros(P, dtype=bool)
        if self.invalidate is not None:
            rec |= self.blocked & (tot > 0)
        q = np.where(rec, -tot, q)
        # buy the next tranche (one per session, the first not yet held whose threshold is hit)
        if self.size == "prop":
            extra = np.clip(self.tranche * d / th[:, 0], 0.0, None) * ctx.capital
            cur_extra = tot * c
            dq = (extra - cur_extra) / c
            buy_ok = ~rec & (d > 0)
            q = np.where(buy_ok & (dq > 0), dq, q)
            ksel = np.where(buy_ok & (dq > 0), 0, ksel)
            want = np.where(ksel == 0, dq, 0.0)
        else:
            nxt = np.argmax(self.held <= 1e-12, axis=1)
            has_free = (self.held <= 1e-12).any(1)
            hit = has_free & (d >= th[np.arange(P), nxt] if th.shape[0] > 1 else d >= th[0, nxt])
            if self.trend_gate:
                lb = min(252, ctx.close.shape[1] - 1)
                hit &= ctx.close[:, -1] >= ctx.close[:, -1 - lb]
            if self.invalidate is not None:
                hit &= ~self.blocked
            hit &= ~rec
            if self.size == "dollar":
                amt = self.tranche * ctx.capital / c
            else:
                amt = self.tranche * ctx.capital / self.p0
            q = np.where(hit, amt, q)
            ksel = np.where(hit, nxt, ksel)
            want = np.where(hit, amt, 0.0)
        # caps: max exposure and cash reserve
        risky = ctx.sh * c
        room = np.maximum(0.0, self.max_w * W - risky) / c
        cash_room = np.maximum(0.0, ctx.cash - self.reserve * ctx.capital) / c
        q = np.where(q > 0, np.minimum(q, np.minimum(room, cash_room)), q)
        want = np.where(q > 0, q, 0.0)
        self.pending = (want, ksel)
        return Orders(market=q)


# ------------------------------------------------------------------ 4C grids
@dataclass
class Grid:
    """Grid of 2N unit levels around a centre; holding k units (0..2N), the next buy is at level
    k+1 and the next sell at level k-1 (geometric: lvl(j) = c0 (1+s)^(N-j); arithmetic:
    lvl(j) = c0 (1 + s (N-j)), floored at a cent). Starts at the centre holding N units.

    ``grid_w``: capital allotted to the grid (unit = grid_w x capital / 2N, in shares at c0).
    ``base_w``: a core bought once and never sold (4D core + tactical).
    ``exec``: ``limit`` (resting limit orders, ``depth`` levels each side, intraday fills) or
    ``close`` (target units from the close, market order at the next open).
    ``recenter``: ``none`` (fixed grid; outside it the grid is full or empty), ``exit`` (when the
    close leaves the grid range, rebuild around the close, trading back to N units), ``ema``
    (centre = EWMA of the price, half-life ``ema_hl``; close-based only).
    ``vol_scale``: spacing = vol_k x EWMA daily vol x sqrt(vol_h), set at each (re)centre.
    ``sell_s``: sell spacing if different from the buy spacing (asymmetric grid).
    ``max_units``: inventory cap (units). ``invalidate``: if the close is more than this
    fraction below the lowest level, sell all grid units and pause ``pause`` sessions, then
    recentre at the close."""

    s: float = 0.05
    N: int = 5
    grid_w: float = 1.0
    base_w: float = 0.0
    kind: str = "geometric"
    exec: str = "limit"
    depth: int = 2
    recenter: str = "none"
    ema_hl: float = 63.0
    vol_scale: bool = False
    vol_k: float = 1.0
    vol_h: int = 10
    sell_s: float | None = None
    max_units: int | None = None
    invalidate: float | None = None
    pause: int = 63
    name: str = "grid"

    def reset(self, mk, ex, P):
        self.P = P
        self.k = np.zeros(P)
        self.c0 = None
        self.sp = np.full(P, self.s)
        self.unit = np.zeros(P)
        self.base_sh = np.zeros(P)
        self.ew = _Ewma(P)
        self.paused = np.zeros(P)
        self.started = False
        self.ema = None
        self.last_lim = None
        self.integer = ex.integer_shares

    def lvl(self, j):
        if self.kind == "geometric":
            return self.c0 * (1 + self.sp) ** (self.N - j)
        return np.maximum(self.c0 * (1 + self.sp * (self.N - j)), 0.01)

    def _units_at(self, price):
        """Close-based grid with the same hysteresis as the limit grid: holding k units, buy while
        the price is at or below level k+1, sell while it is at or above level k-1. With
        j* = the (fractional) level index of the price, that is k' = clip(k, floor j*, floor j* + 1)."""
        if self.kind == "geometric":
            j = self.N - np.log(price / self.c0) / np.log(1 + self.sp)
        else:
            j = self.N - (price / self.c0 - 1) / self.sp
        fj = np.floor(j + 1e-9)
        return np.clip(np.clip(self.k, fj, fj + 1), 0, 2 * self.N)

    def _center(self, mask, ctx, c):
        if self.vol_scale:
            dv = np.sqrt(self.ew.var)
            self.sp = np.where(mask, np.clip(self.vol_k * dv * math.sqrt(self.vol_h), 0.005, 0.5), self.sp)
        self.c0 = np.where(mask, c, self.c0)
        u = self.grid_w * ctx.capital / (2 * self.N) / c
        if self.integer:
            u = np.maximum(1.0, np.floor(u))
        self.unit = np.where(mask, u, self.unit)

    def decide(self, t, ctx):
        self.ew.update(ctx)
        c = ctx.close[:, -1]
        P = self.P
        if not self.started:
            self.started = True
            self.c0 = c.copy()
            self._center(np.ones(P, bool), ctx, c)
            self.k[:] = self.N
            base = self.base_w * ctx.capital / c
            self.base_sh = np.floor(base) if self.integer else base
            q = self.base_sh + self.N * self.unit
            self.pending_init = q
            self.ema = np.log(c)
            return Orders(market=q)
        if getattr(self, "pending_init", None) is not None:
            filled = ctx.mk_fill
            ok = filled >= self.pending_init - 1e-6
            # if the first buy could not be completed (whole shares / cash), rebuild state from fills
            gsh = np.maximum(0.0, filled - self.base_sh)
            self.k = np.where(ok, self.N, np.floor(gsh / np.maximum(self.unit, 1e-12)))
            self.pending_init = None
        else:
            self._apply_fills(ctx)
        lc = math.log(2) / self.ema_hl
        self.ema = (1 - lc) * self.ema + lc * np.log(c)
        self.paused = np.maximum(0, self.paused - 1)
        q_mk = np.zeros(P)
        # invalidation
        if self.invalidate is not None:
            bottom = self.lvl(2 * self.N)
            inv = (c < bottom * (1 - self.invalidate)) & (self.paused == 0) & (self.k > 0)
            q_mk = np.where(inv, -self.k * self.unit, q_mk)
            self.k = np.where(inv, 0, self.k)
            self.paused = np.where(inv, self.pause, self.paused)
            resume = self.paused == 1
            if resume.any():
                self._center(resume, ctx, c)
                q_mk = np.where(resume, self.N * self.unit, q_mk)
                self.k = np.where(resume, self.N, self.k)
                self.paused = np.where(resume, 0, self.paused)
        if self.recenter == "exit":
            top, bottom = self.lvl(0), self.lvl(2 * self.N)
            out = ((c > top * (1 + self.sp)) | (c < bottom / (1 + self.sp))) & (self.paused == 0)
            if out.any():
                old_units = self.k * self.unit
                self._center(out, ctx, c)
                q_mk = np.where(out, self.N * self.unit - old_units, q_mk)
                self.k = np.where(out, self.N, self.k)
        active = self.paused == 0
        if self.exec == "close" or self.recenter == "ema":
            if self.recenter == "ema":
                self.c0 = np.exp(self.ema)
            tgt = self._units_at(c)
            if self.max_units is not None:
                tgt = np.minimum(tgt, self.max_units)
            dk = np.where(active, tgt - self.k, 0)
            q = q_mk + dk * self.unit
            self.k = np.where(active, tgt, self.k)  # assume fill; corrected from fills next call
            self.exp_q = q
            return Orders(market=q)
        # limit orders: buys at levels k+1..k+depth, sells at levels k-1..k-depth
        D = self.depth
        px = np.full((P, 2 * D), np.nan)
        qq = np.zeros((P, 2 * D))
        ss = self.sell_s
        for i in range(D):
            jb = self.k + 1 + i
            okb = active & (jb <= 2 * self.N)
            if self.max_units is not None:
                okb &= jb <= self.max_units
            px[:, i] = np.where(okb, self.lvl(jb), np.nan)
            qq[:, i] = np.where(okb, self.unit, 0.0)
            js = self.k - i  # unit number being sold
            oks = active & (js >= 1)
            if ss is None:
                sp_ = self.lvl(js - 1)
            else:
                sp_ = self.lvl(js) * (1 + ss)
            px[:, D + i] = np.where(oks, sp_, np.nan)
            qq[:, D + i] = np.where(oks, -self.unit, 0.0)
        self.last_lim = (px, qq)
        self.exp_mk = q_mk.copy()
        return Orders(market=q_mk if np.any(q_mk != 0) else None, lim_px=px, lim_qty=qq)

    def _apply_fills(self, ctx):
        if self.exec == "close" or self.recenter == "ema":
            exp_q = getattr(self, "exp_q", None)
            if exp_q is not None:
                short = exp_q - ctx.mk_fill  # unfilled part (cash, suspension, whole shares)
                self.k = self.k - np.where(np.abs(self.unit) > 0, short / np.maximum(self.unit, 1e-12), 0)
                self.k = np.clip(np.round(self.k, 6), 0, 2 * self.N)
            return
        exp_mk = getattr(self, "exp_mk", None)
        if exp_mk is not None:  # market part (recentre / invalidation) that did not fill
            short = exp_mk - ctx.mk_fill
            self.k = self.k - short / np.maximum(self.unit, 1e-12)
            self.exp_mk = None
        if ctx.lim_fill is not None:
            units = ctx.lim_fill / np.maximum(self.unit, 1e-12)[:, None]
            self.k = self.k + np.round(units.sum(1), 6)
        self.k = np.clip(np.round(self.k, 6), 0, 2 * self.N)


# ------------------------------------------------------------------ 4E continuous / control
@dataclass
class DevTarget:
    """Target weight w = clip(w0 - k * sign(z) |z|^p, wmin, wmax), z = (log P - fair) / sd_dev,
    fair = EWMA of log price (half-life ``fair_hl``), sd_dev = EWMA sd of (log P - fair).
    Trades only when |w - current| > band (no-trade region). ``gate``: no increase in weight
    while the 252-session return is negative (purchase suspension)."""

    w0: float = 0.6
    k: float = 0.2
    p: float = 1.0
    wmin: float = 0.0
    wmax: float = 1.0
    band: float = 0.05
    fair_hl: float = 126.0
    gate: bool = False
    name: str = "dev"

    def reset(self, mk, ex, P):
        self.ew = _Ewma(P, hl_fair=self.fair_hl)
        self.dv = None

    def decide(self, t, ctx):
        self.ew.update(ctx)
        x = np.log(ctx.close[:, -1])
        dev = x - self.ew.fair
        if self.dv is None:
            lx = np.log(ctx.close[:, -252:])
            self.dv = np.var(lx - lx.mean(1, keepdims=True), axis=1) + 1e-6
        lam = 0.5 ** (1 / 252)
        self.dv = lam * self.dv + (1 - lam) * dev * dev
        z = dev / np.sqrt(self.dv)
        w = np.clip(self.w0 - self.k * np.sign(z) * np.abs(z) ** self.p, self.wmin, self.wmax)
        c = ctx.close[:, -1]
        cur = ctx.sh * c / np.maximum(ctx.wealth, 1e-9)
        if self.gate:
            lb = min(252, ctx.close.shape[1] - 1)
            down = ctx.close[:, -1] < ctx.close[:, -1 - lb]
            w = np.where(down & (w > cur), cur, w)
        go = np.abs(w - cur) > self.band
        return Orders(market=np.where(go, _target_shares(ctx, w), 0.0))


@dataclass
class OracleKelly:
    """Theoretical benchmark: the growth-optimal one-step weight under the TRUE model,
    w = clip(frac x E[excess r] / Var[r], 0, wmax), traded when |w - cur| > band.
    ``info``: ``oracle`` (true hidden state), ``stale`` (true deviation, but the half-life and
    drift of the state at the start of the path, i.e. outdated parameters)."""

    frac: float = 0.5
    wmax: float = 1.0
    band: float = 0.05
    info: str = "oracle"
    name: str = "oracle_kelly"
    oracle = True

    def reset(self, mk, ex, P):
        self.first = None

    def decide(self, t, ctx):
        tr = ctx.truth
        ex = tr.exp_excess[:, t]
        var = tr.var_d[:, t]
        if self.info == "stale":
            if self.first is None:
                self.first = (tr.phi[:, t].copy(), tr.exp_excess[:, t] - (tr.phi[:, t] - 1) * tr.X[:, t])
            ph0, mu0 = self.first
            ex = mu0 + (ph0 - 1) * tr.X[:, t]
        w = np.clip(self.frac * ex / np.maximum(var, 1e-12), 0.0, self.wmax)
        c = ctx.close[:, -1]
        cur = ctx.sh * c / np.maximum(ctx.wealth, 1e-9)
        go = np.abs(w - cur) > self.band
        return Orders(market=np.where(go, _target_shares(ctx, w), 0.0))


@dataclass
class EstKelly:
    """Implementable counterpart of OracleKelly: AR(1) of log price on its lag, estimated on a
    rolling window (``win`` sessions, refit every 21 sessions) gives phi_hat and the long-run
    mean m_hat; expected excess = mu_prior + (phi_hat - 1)(x - m_hat); weight as OracleKelly with
    the window's return variance. phi_hat is shrunk toward 1 (no reversion) by ``shrink``."""

    frac: float = 0.5
    wmax: float = 1.0
    band: float = 0.05
    win: int = 504
    mu_prior: float = 0.04
    shrink: float = 0.5
    name: str = "est_kelly"

    def reset(self, mk, ex, P):
        self.k = 0
        self.phi = np.ones(P)
        self.m = np.zeros(P)
        self.v = np.full(P, 0.18**2 / YEAR)

    def decide(self, t, ctx):
        x = np.log(ctx.close[:, -self.win :])
        if self.k % 21 == 0:
            y, z = x[:, 1:], x[:, :-1]
            zm, ym = z.mean(1, keepdims=True), y.mean(1, keepdims=True)
            b = ((z - zm) * (y - ym)).sum(1) / np.maximum(((z - zm) ** 2).sum(1), 1e-12)
            b = np.clip(b, 0.0, 1.0)
            b = 1 - (1 - b) * (1 - self.shrink)
            a = ym[:, 0] - b * zm[:, 0]
            self.phi = b
            self.m = np.where(b < 1 - 1e-9, a / np.maximum(1 - b, 1e-9), x[:, -1])
            self.v = np.var(np.diff(x, axis=1), axis=1) + 1e-12
        self.k += 1
        xt = x[:, -1]
        ex = self.mu_prior / YEAR + (self.phi - 1) * (xt - self.m)
        w = np.clip(self.frac * ex / self.v, 0.0, self.wmax)
        c = ctx.close[:, -1]
        cur = ctx.sh * c / np.maximum(ctx.wealth, 1e-9)
        go = np.abs(w - cur) > self.band
        return Orders(market=np.where(go, _target_shares(ctx, w), 0.0))


@dataclass
class OracleDev:
    """DevTarget with the TRUE deviation: w = clip(w0 - k z), z = X / sd(X) with sd taken over the
    whole true deviation path (the oracle also knows the deviation's scale). Isolates the cost of
    estimating fair value (oracle benchmark)."""

    w0: float = 0.6
    k: float = 0.2
    band: float = 0.05
    name: str = "oracle_dev"
    oracle = True

    def reset(self, mk, ex, P):
        self.sd = None

    def decide(self, t, ctx):
        tr = ctx.truth
        if self.sd is None:  # the oracle knows the deviation's scale: its sd over the path
            self.sd = np.maximum(np.std(tr.X, axis=1), 1e-6)
        X = tr.X[:, t]
        z = np.where(tr.phi[:, t] < 1, X / self.sd, 0.0)
        w = np.clip(self.w0 - self.k * z, 0.0, 1.0)
        c = ctx.close[:, -1]
        cur = ctx.sh * c / np.maximum(ctx.wealth, 1e-9)
        go = np.abs(w - cur) > self.band
        return Orders(market=np.where(go, _target_shares(ctx, w), 0.0))


class Every:
    """Wraps a market-order policy: the inner policy sees every session (its state stays causal
    and up to date), but its orders are sent only every ``k`` sessions."""

    def __init__(self, inner, k, name=None):
        self.inner, self.k = inner, k
        self.name = name or f"{inner.name}_every{k}"
        self.oracle = getattr(inner, "oracle", False)

    def reset(self, mk, ex, P):
        self.i = 0
        self.inner.reset(mk, ex, P)

    def decide(self, t, ctx):
        o = self.inner.decide(t, ctx)
        i = self.i
        self.i += 1
        return o if i % self.k == 0 else None
