"""Deployment, contribution and rebalancing policies for Phase 4 Experiment 4.

Every policy is long-only and decides, at each close, signed dollar orders per asset for the next
open (``decide(t, ctx) -> (P, N)``). It sees only the observed market up to the close and the
account (:class:`cashflow.Ctx`); policies with ``oracle = True`` also see the hidden truth and are
upper bounds, never candidates. Policies may precompute rolling statistics of the observed prices
in ``reset``, but read them only at index ``<= t`` (the causal-invariance tests change the future
and check that decisions do not move).

Families (Experiment 4 brief, Part 4):

* 4A baselines: :class:`Immediate`, :class:`CashOnly`, :class:`FixedMix` (monthly or
  contribution-only rebalancing), :class:`PassiveHold`, :class:`Glide` (exposure-matched path).
* 4B scheduled: :class:`Schedule` (equal / front / back / geometric installments, weekly or
  monthly, hybrid with an immediate fraction), :class:`Batch` (accumulate k months of income).
* 4C conditional: :class:`WaitDip`, :class:`Tactical` (cash reserve deployed at drawdown levels),
  :class:`DelayNearHigh`, :class:`VolPace`, :class:`Gate` (trend, valuation or signal gates with
  a maximum wait), :class:`SchedAccel` (schedule plus conditional acceleration).
* 4D evidence-based scaling: :class:`Scale`.
* 4E multi-asset contribution-aware rebalancing: :class:`FixedMix` with ``mode`` and ``alloc``.

Common conventions. ``target`` is the strategic mix of the risky assets (sums to 1; one asset:
``[1.0]``). Cash is invested in the target mix unless a policy says otherwise. ``min_trade`` is the
smallest buy, in dollars, a policy sends (smaller residual cash waits for the next flow), and
``buf`` is the share of cash held back from a buy order so that costs and the overnight move rarely
make the order unaffordable (any shortfall is cut by the engine's affordability check).
"""

from __future__ import annotations

import math

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

from .cashflow import MONTH, YEAR

# ----------------------------------------------------------------------------- helpers


def _rolling_max(x: np.ndarray, L: int) -> np.ndarray:
    """Trailing max over the last L sessions including t; shorter windows at the start."""
    _P, T = x.shape
    out = np.maximum.accumulate(x, axis=1)
    if T >= L:
        out[:, L - 1 :] = sliding_window_view(x, L, axis=1).max(axis=-1)
    return out


def _rolling_mean(x: np.ndarray, L: int) -> np.ndarray:
    c = np.cumsum(x, axis=1)
    out = c / np.arange(1, x.shape[1] + 1)[None, :]
    if x.shape[1] > L:
        out[:, L:] = (c[:, L:] - c[:, :-L]) / L
    return out


def _rolling_std_ret(x: np.ndarray, L: int) -> np.ndarray:
    r = np.zeros_like(x)
    r[:, 1:] = np.diff(np.log(x), axis=1)
    m = _rolling_mean(r, L)
    m2 = _rolling_mean(r * r, L)
    return np.sqrt(np.maximum(m2 - m * m, 0.0) * YEAR)


def index_price(close: np.ndarray, target: np.ndarray) -> np.ndarray:
    """(P, T) reference price: the asset itself (N = 1) or a geometric target-weighted index."""
    if close.shape[1] == 1:
        return close[:, 0, :]
    lc = np.log(close / close[:, :, :1])
    return np.exp(np.einsum("i,pit->pt", target, lc))


class Policy:
    name = "policy"
    oracle = False

    def __init__(self, target=None, min_trade: float = 25.0, buf: float = 0.002):
        self._target = None if target is None else np.asarray(target, float)
        self.min_trade = float(min_trade)
        self.buf = float(buf)
        self.diag: dict = {}

    # engine hooks ---------------------------------------------------------------------------
    def reset(self, mk, flows, ex, P):
        self.P, self.N, self.T = P, mk.N, mk.T
        self.t0 = ex.warmup - 1
        tg = self._target if self._target is not None else np.ones(self.N) / self.N
        if len(tg) != self.N:
            raise ValueError(f"{self.name}: target has {len(tg)} weights for {self.N} assets")
        self.target = tg / tg.sum()
        self.rf_d = mk.rf_d
        self.diag = {}
        self._reset(mk, flows, ex)

    def _reset(self, mk, flows, ex):
        pass

    def decide(self, t, ctx):  # pragma: no cover - abstract
        raise NotImplementedError

    # building blocks ------------------------------------------------------------------------
    def zeros(self):
        return np.zeros((self.P, self.N))

    def risky(self, ctx) -> np.ndarray:
        return (ctx.sh * ctx.px).sum(1)

    def invest(self, ctx, amount, alloc: str = "prop") -> np.ndarray:
        """Buy ``amount`` dollars (P,) spread over the assets; capped by cash net of ``buf``."""
        amt = np.minimum(np.maximum(amount, 0.0), ctx.cash * (1.0 - self.buf))
        amt = np.where(amt >= self.min_trade, amt, 0.0)
        if self.N == 1:
            out = amt[:, None]
        else:
            out = allocate(ctx, amt, self.target, alloc)
        # orders are sent even on a closed session; the engine lets them lapse if the asset is
        # still closed at the next open
        return np.where(out >= self.min_trade / max(self.N, 1), out, 0.0)

    def invest_all(self, ctx, alloc: str = "prop", keep: np.ndarray | float = 0.0):
        return self.invest(ctx, ctx.cash - keep, alloc)


def allocate(ctx, amt: np.ndarray, target: np.ndarray, alloc: str) -> np.ndarray:
    """Split new money ``amt`` (P,) across assets. ``prop``: in target proportions;
    ``most_under``: all to the asset furthest below target; ``waterfill``: the split that
    minimises the Euclidean distance of the post-trade weights from target (fill the most
    underweight assets up to a common level); ``min_te``: minimises the ex-ante tracking-error
    variance d'S d (projected gradient on the simplex)."""
    P, N = ctx.px.shape
    if alloc == "prop":
        return amt[:, None] * target[None, :]
    out = np.zeros((P, N))
    rows = np.flatnonzero(amt > 0)
    if rows.size == 0:
        return out
    hold = (ctx.sh * ctx.px)[rows]  # (p, N)
    out[rows] = _allocate_rows(hold, amt[rows], target, alloc, getattr(ctx, "cov", None))
    return out


def _allocate_rows(hold, amt, target, alloc, S):
    P, N = hold.shape
    R = hold.sum(1) + amt  # risky after the trade
    gap = target[None, :] * R[:, None] - hold  # dollars needed to reach target
    if alloc == "most_under":
        k = np.argmax(gap, axis=1)
        out = np.zeros((P, N))
        out[np.arange(P), k] = amt
        return out
    if alloc == "waterfill":
        return _waterfill(gap, amt)
    if alloc == "min_te":
        if S is None:
            return _waterfill(gap, amt)
        x = _waterfill(gap, amt)
        Rm = np.maximum(R, 1e-9)[:, None]
        lr = 0.5 / max(float(np.max(np.linalg.eigvalsh(S))), 1e-9)
        for _ in range(60):
            d = (hold + x) / Rm - target[None, :]
            g = d @ S
            x = _proj_simplex(x - lr * g * Rm, amt)
        return x
    raise ValueError(alloc)


def _waterfill(gap: np.ndarray, amt: np.ndarray) -> np.ndarray:
    """x >= 0, sum x = amt, minimising sum (gap - x)^2: x = max(gap - lam, 0)."""
    return _proj_simplex(gap, amt)


def _proj_simplex(v: np.ndarray, s: np.ndarray) -> np.ndarray:
    """Euclidean projection of each row of v onto {x >= 0, sum x = s}."""
    P, N = v.shape
    u = -np.sort(-v, axis=1)
    css = np.cumsum(u, axis=1) - s[:, None]
    k = np.arange(1, N + 1)[None, :]
    cond = u - css / k > 0
    rho = N - 1 - np.argmax(cond[:, ::-1], axis=1)
    lam = css[np.arange(P), rho] / (rho + 1)
    x = np.maximum(v - lam[:, None], 0.0)
    return np.where(s[:, None] > 0, x, 0.0)


# ----------------------------------------------------------------------------- 4A baselines


class CashOnly(Policy):
    name = "cash_only"

    def decide(self, t, ctx):
        return self.zeros()


class Immediate(Policy):
    """Invest all available cash at the next open (lump sum and every contribution)."""

    name = "immediate"

    def __init__(self, target=None, alloc: str = "prop", **kw):
        super().__init__(target, **kw)
        self.alloc = alloc

    def decide(self, t, ctx):
        return self.invest_all(ctx, self.alloc)


class PassiveHold(Policy):
    """Invest a fraction ``w`` of the lump sum and of every contribution, never rebalance: the
    calibrated lower-exposure buy-and-hold. The rest stays in cash forever."""

    name = "passive"

    def __init__(self, w: float, target=None, **kw):
        super().__init__(target, **kw)
        self.w = float(w)
        self.name = f"passive_{w:.2f}"

    def _reset(self, mk, flows, ex):
        self.owed = np.zeros(self.P)

    def decide(self, t, ctx):
        self.owed += self.w * ctx.contrib_today  # at j = 0 this is the time-zero cash
        o = self.invest(ctx, self.owed)
        self.owed -= o.sum(1)
        return o


class FixedMix(Policy):
    """Strategic mix: risky share ``w_risky`` of wealth (the rest cash) in ``target`` weights.

    ``mode``:
      * ``none``: contributions invested in target proportions, never rebalanced (buy and hold);
      * ``contrib``: contributions only (never sells), allocated by ``alloc``;
      * ``contrib_first``: contributions by ``alloc``; at each calendar date, sells only if the
        largest drift still exceeds ``band`` after the contribution;
      * ``monthly`` / ``quarterly`` / ``annual``: full rebalance (buys and sells) on the date;
      * ``threshold``: full rebalance whenever the largest absolute drift exceeds ``band``
        (checked every close);
      * ``partial``: monthly, trade ``frac`` of the way to target (a cost-aware rule in the spirit
        of Experiment 1's partial rebalancing).
    Cash above the strategic cash share is invested every close (``alloc``)."""

    name = "fixed_mix"

    def __init__(
        self,
        w_risky: float = 1.0,
        target=None,
        mode: str = "monthly",
        alloc: str = "prop",
        band: float = 0.05,
        frac: float = 0.5,
        **kw,
    ):
        super().__init__(target, **kw)
        self.w = float(w_risky)
        self.mode, self.alloc, self.band, self.frac = mode, alloc, float(band), float(frac)
        self.name = f"mix_{mode}_{alloc}" + ("" if self.w == 1 else f"_{self.w:.2f}")

    def _reset(self, mk, flows, ex):
        self.cov = mk.cov_ann
        self.n_rebal = np.zeros(self.P)

    def _period(self):
        return {
            "monthly": MONTH,
            "quarterly": 3 * MONTH,
            "annual": YEAR,
            "partial": MONTH,
            "contrib_first": MONTH,
        }.get(self.mode)

    def decide(self, t, ctx):
        ctx.cov = self.cov
        W = ctx.wealth
        hold = ctx.sh * ctx.px
        want = self.w * W[:, None] * self.target[None, :]
        period = self._period()
        on_date = period is not None and ctx.j % period == 0
        drift = np.abs(hold / np.maximum(W, 1e-12)[:, None] - self.w * self.target[None, :]).max(1)
        full = np.zeros(self.P, dtype=bool)
        if self.mode in ("monthly", "quarterly", "annual") and on_date:
            full[:] = True
        elif self.mode == "threshold":
            full = drift > self.band
        elif self.mode == "contrib_first" and on_date:
            # would the cash alone fix the drift? if not, rebalance fully
            spare = np.maximum(ctx.cash - (1 - self.w) * W, 0.0)
            post = hold + allocate(ctx, spare, self.target, "waterfill")
            d2 = np.abs(post / np.maximum(W, 1e-12)[:, None] - self.w * self.target[None, :]).max(1)
            full = d2 > self.band
        out = self.zeros()
        if self.mode == "partial" and on_date:
            delta = self.frac * (want - hold)
            sells = np.minimum(delta, 0.0)
            out += np.where(ctx.tradable, sells, 0.0)
            self.n_rebal += (sells < -1e-9).any(1)
        if full.any():
            delta = want - hold
            sells = np.where(full[:, None] & ctx.tradable, np.minimum(delta, 0.0), 0.0)
            # skip tiny sells: they cost a minimum fee and do not move the weights
            sells = np.where(sells < -self.min_trade, sells, 0.0)
            out += sells
            self.n_rebal += full
        # buys: spare cash after the sells (sell proceeds net of costs, approx.)
        proceeds = -out.sum(1) * (1.0 - 0.001)
        spare = ctx.cash + proceeds - (1.0 - self.w) * W
        if self.mode == "partial" and on_date:
            buys = np.where(ctx.tradable, np.maximum(self.frac * (want - hold), 0.0), 0.0)
            tot = buys.sum(1)
            scale = np.where(tot > spare, np.maximum(spare, 0) / np.maximum(tot, 1e-9), 1.0)
            buys = buys * scale[:, None]
            rest = np.maximum(spare - buys.sum(1), 0.0)
            # contributions beyond the partial trade still go in (towards target)
            extra = self._buy(ctx, rest, hold + buys)
            return out + np.where(buys >= self.min_trade / self.N, buys, 0.0) + extra
        if full.any():
            buys_full = np.where(full[:, None], np.maximum(want - hold, 0.0), 0.0)
            tot = buys_full.sum(1)
            scale = np.where(tot > spare, np.maximum(spare, 0) / np.maximum(tot, 1e-9), 1.0)
            buys_full = buys_full * scale[:, None] * (1 - self.buf)
            buys_full = np.where(buys_full >= self.min_trade / self.N, buys_full, 0.0)
            rest = np.where(full, 0.0, spare)
            return out + np.where(ctx.tradable, buys_full, 0.0) + self._buy(ctx, rest, hold)
        return out + self._buy(ctx, spare, hold)

    def _buy(self, ctx, spare, hold):
        amt = np.minimum(np.maximum(spare, 0.0), ctx.cash * (1 - self.buf))
        amt = np.where(amt >= self.min_trade, amt, 0.0)
        if self.N == 1:
            return np.where(ctx.tradable, amt[:, None], 0.0)
        a = "prop" if self.mode == "none" else self.alloc
        sh_backup = ctx.sh
        ctx.sh = hold / np.maximum(ctx.px, 1e-12)
        x = allocate(ctx, amt, self.target, a)
        ctx.sh = sh_backup
        x = np.where(x >= self.min_trade / self.N, x, 0.0)
        return np.where(ctx.tradable, x, 0.0)


class Glide(Policy):
    """Exposure-matched benchmark: risky share ``w_path[m]`` of wealth in month m (m = j // 21),
    in target weights, fully rebalanced at each month start. ``w_path`` is calibrated on
    independent paths to the mean monthly exposure of the policy it benchmarks."""

    name = "glide"

    def __init__(self, w_path, target=None, label: str = "", **kw):
        super().__init__(target, **kw)
        self.w_path = np.asarray(w_path, float)
        self.name = "glide" + (f"_{label}" if label else "")

    def decide(self, t, ctx):
        if ctx.j % MONTH != 0:
            return self.zeros()
        m = min(ctx.j // MONTH, len(self.w_path) - 1)
        w = float(np.clip(self.w_path[m], 0.0, 1.0))
        W = ctx.wealth
        hold = ctx.sh * ctx.px
        want = w * W[:, None] * self.target[None, :]
        d = want - hold
        sells = np.where(d < -self.min_trade, d, 0.0)
        proceeds = -sells.sum(1) * (1 - 0.001)
        buys = np.maximum(d, 0.0)
        tot = buys.sum(1)
        room = (ctx.cash + proceeds) * (1 - self.buf)
        buys = buys * np.where(tot > room, np.maximum(room, 0) / np.maximum(tot, 1e-9), 1.0)[:, None]
        buys = np.where(buys >= self.min_trade / self.N, buys, 0.0)
        return np.where(ctx.tradable, sells + buys, 0.0)


# ----------------------------------------------------------------------------- 4B scheduled


def installment_weights(k: int, shape: str = "equal", g: float = 0.7) -> np.ndarray:
    i = np.arange(k, dtype=float)
    if shape == "equal":
        w = np.ones(k)
    elif shape == "front":
        w = k - i  # linearly declining
    elif shape == "back":
        w = i + 1.0
    elif shape == "geom":
        w = g**i
    else:
        raise ValueError(shape)
    return w / w.sum()


class Schedule(Policy):
    """Deploy the time-zero cash (the "pool") in ``k`` installments every ``freq`` sessions over
    ``months`` (k = ceil(months * 21 / freq)); a fraction ``init_frac`` goes in at once (hybrid).
    Each installment is the remaining pool times w_k / sum_{l >= k} w_l, so the pool's interest
    is deployed too and the last installment empties it. Contributions after time zero are
    invested immediately. ``months`` = 0 is the lump sum."""

    name = "schedule"

    def __init__(
        self,
        months: float,
        freq: int = MONTH,
        shape: str = "equal",
        g: float = 0.7,
        init_frac: float = 0.0,
        target=None,
        **kw,
    ):
        super().__init__(target, **kw)
        self.months, self.freq, self.shape, self.g, self.f0 = months, int(freq), shape, g, init_frac
        tag = "w" if freq == 5 else ""
        self.name = f"sched{months:g}{tag}_{shape}" + (f"_h{init_frac:.2f}" if init_frac else "")

    def _reset(self, mk, flows, ex):
        self.k = max(1, math.ceil(self.months * MONTH / self.freq)) if self.months > 0 else 1
        self.wts = installment_weights(self.k, self.shape, self.g)
        self.tail = np.cumsum(self.wts[::-1])[::-1]
        self.pool = None
        self.done = 0

    def decide(self, t, ctx):
        if self.pool is None:  # j = 0
            self.pool = ctx.cash.copy()
            first = self.f0 * self.pool
            self.pool = self.pool - first
            amt = first + self.pool * self.wts[0] / self.tail[0]
            self.done = 1
            o = self.invest(ctx, amt)
            self.pool = np.maximum(self.pool - (o.sum(1) - first), 0.0)
            return o
        self.pool = self.pool * (1.0 + self.rf_d[t])
        self.pool = np.minimum(self.pool, ctx.cash)
        amt = np.maximum(ctx.cash - self.pool, 0.0)  # new money: immediately
        if ctx.j % self.freq == 0 and self.done < self.k:
            inst = self.pool * self.wts[self.done] / self.tail[self.done]
            self.done += 1
            if self.done == self.k:
                inst = self.pool.copy()
            amt = amt + inst
            self.pool = self.pool - inst
        return self.invest(ctx, amt)


class Batch(Policy):
    """Recurring income: hold cash and invest everything every ``k`` months."""

    name = "batch"

    def __init__(self, k_months: int, target=None, **kw):
        super().__init__(target, **kw)
        self.k = int(k_months)
        self.name = f"batch{self.k}"

    def decide(self, t, ctx):
        if ctx.j % (self.k * MONTH) == 0:
            return self.invest_all(ctx)
        return self.zeros()


# ----------------------------------------------------------------------------- 4C conditional


class _Ref(Policy):
    """Shared precomputation of the reference price and its rolling statistics."""

    def _reset(self, mk, flows, ex):
        self.ref = index_price(mk.close, self.target)
        self._prep(mk, flows, ex)

    def _prep(self, mk, flows, ex):
        pass


class WaitDip(_Ref):
    """One lump decision: hold the time-zero cash until the reference price is ``d`` below
    ``ref`` (``start``: today's price; ``peak``: the highest close since today), then invest it
    all. If ``max_wait`` months pass first, invest at that close (``None``: never, the cash stays
    in cash). Contributions after time zero are invested immediately (they are not the lump).
    Diagnostics per path: arrived, buy session, price paid relative to today's, pre-dip high."""

    name = "wait_dip"

    def __init__(self, d: float, ref: str = "start", max_wait: float | None = None, target=None, **kw):
        super().__init__(target, **kw)
        self.d, self.refk, self.mw = float(d), ref, max_wait
        mw = "inf" if max_wait is None else f"{max_wait:g}"
        self.name = f"dip{round(d * 100)}_{ref}_mw{mw}"

    def _prep(self, mk, flows, ex):
        P = self.P
        self.waiting = np.ones(P, dtype=bool)
        self.pool = np.zeros(P)
        self.p0 = self.ref[:, self.t0].copy()
        self.peak = self.p0.copy()
        self.diag = {
            "arrived": np.zeros(P, bool),
            "buy_j": np.full(P, -1.0),
            "buy_rel_p0": np.full(P, np.nan),
            "peak_rel_p0": np.full(P, np.nan),
            "forced": np.zeros(P, bool),
        }

    def decide(self, t, ctx):
        if ctx.j == 0:
            self.pool = ctx.cash.copy()
        else:
            self.pool = np.minimum(self.pool * (1 + self.rf_d[t]), ctx.cash)
        p = self.ref[:, t]
        self.peak = np.maximum(self.peak, p)
        base = self.p0 if self.refk == "start" else self.peak
        hit = self.waiting & (p <= (1 - self.d) * base) & (ctx.j > 0)
        forced = np.zeros(self.P, bool)
        if self.mw is not None:
            forced = self.waiting & ~hit & (ctx.j >= self.mw * MONTH)
        go = hit | forced
        if go.any():
            self.diag["arrived"] |= hit
            self.diag["forced"] |= forced
            self.diag["buy_j"] = np.where(go, ctx.j, self.diag["buy_j"])
            self.diag["buy_rel_p0"] = np.where(go, p / self.p0, self.diag["buy_rel_p0"])
            self.diag["peak_rel_p0"] = np.where(go, self.peak / self.p0, self.diag["peak_rel_p0"])
        self.waiting &= ~go
        keep = np.where(self.waiting, self.pool, 0.0)
        if not self.waiting.all():
            self.pool = np.where(self.waiting, self.pool, 0.0)
        return self.invest_all(ctx, keep=keep)

    def finalize(self):
        self.diag["peak_rel_p0"] = np.where(self.waiting, self.peak / self.p0, self.diag["peak_rel_p0"])


class Tactical(_Ref):
    """A tactical cash reserve of ``r`` x wealth, deployed in equal parts when the reference
    price's drawdown from its trailing ``lookback`` high first reaches each of ``levels``.

    * eligibility: cash above the reserve is invested every close (immediately);
    * amount: at level k of K, the remaining reserve / (K - k);
    * the opportunity never comes: the reserve stays in cash (it is the cost of the policy);
    * carry-forward: levels already used stay used until re-armed;
    * re-arm: when the reference makes a new ``lookback`` high, all levels re-arm and the reserve
      target returns to r x wealth;
    * replenishment (``refill``): ``contrib`` fills the reserve from new cash only (no selling);
      ``sell`` sells risky assets at the re-arm to restore it;
    * at target: with all levels used the account is fully invested until the re-arm.
    ``levels = ()`` is a permanent cash buffer (risk-management cash, never deployed)."""

    name = "tactical"

    def __init__(
        self,
        r: float,
        levels=(0.10, 0.20, 0.30),
        lookback: int = YEAR,
        refill: str = "contrib",
        target=None,
        **kw,
    ):
        super().__init__(target, **kw)
        self.r, self.levels, self.L, self.refill = float(r), tuple(levels), int(lookback), refill
        lv = "-".join(str(round(x * 100)) for x in self.levels) or "none"
        self.name = f"tact{round(r * 100)}_{lv}" + ("" if refill == "contrib" else f"_{refill}")

    def _prep(self, mk, flows, ex):
        self.hi = _rolling_max(self.ref, self.L)
        P = self.P
        self.k = np.zeros(P, dtype=int)
        self.diag = {"deploys": np.zeros(P), "rearms": np.zeros(P), "exhausted_days": np.zeros(P)}

    def decide(self, t, ctx):
        p = self.ref[:, t]
        hi = self.hi[:, t]
        dd = 1 - p / hi
        W = ctx.wealth
        K = len(self.levels)
        new_high = (p >= hi * (1 - 1e-12)) & (ctx.j > 0)
        rearm = new_high & (self.k > 0)
        self.diag["rearms"] += rearm
        self.k = np.where(new_high, 0, self.k)
        target_res = self.r * W * np.where(self.k > 0, (K - self.k) / max(K, 1), 1.0) if K else self.r * W
        out = self.zeros()
        fired = np.zeros(self.P, bool)
        if K:
            for lv_i, lv in enumerate(self.levels):
                trig = (self.k == lv_i) & (dd >= lv)
                if trig.any():
                    self.k = np.where(trig, lv_i + 1, self.k)
                    self.diag["deploys"] += trig
                    fired |= trig
            target_res = self.r * W * (K - self.k) / K
        self.diag["exhausted_days"] += (self.k == K) if K else 0
        if self.refill == "sell":
            short = np.maximum(target_res - ctx.cash, 0.0)
            sell = rearm & (short > self.min_trade)
            if sell.any():
                hold = ctx.sh * ctx.px
                tot = np.maximum(hold.sum(1), 1e-9)
                out -= np.where(sell[:, None] & ctx.tradable, short[:, None] * hold / tot[:, None], 0.0)
                return out
        # invest the excess over the reserve when new money arrives, a level fires, or the excess
        # has grown past 1% of wealth (avoids a daily trickle of small orders as wealth moves)
        excess = ctx.cash - target_res
        go = (ctx.contrib_today > 0) | fired | (excess > 0.01 * W) | (ctx.j == 0)
        return out + self.invest_all(ctx, keep=target_res) * go[:, None]


class DelayNearHigh(_Ref):
    """Hold new cash while the reference is within ``dist`` of its trailing-year high; invest
    when it is further below, or once cash has waited ``max_wait`` months."""

    name = "delay_high"

    def __init__(self, dist: float = 0.02, max_wait: float = 3.0, target=None, **kw):
        super().__init__(target, **kw)
        self.dist, self.mw = float(dist), float(max_wait)
        self.name = f"delayhigh{round(dist * 100)}_mw{max_wait:g}"

    def _prep(self, mk, flows, ex):
        self.hi = _rolling_max(self.ref, YEAR)
        self.since = np.full(self.P, -1)

    def decide(self, t, ctx):
        idle = ctx.cash >= self.min_trade
        self.since = np.where(idle & (self.since < 0), ctx.j, np.where(idle, self.since, -1))
        near = self.ref[:, t] >= (1 - self.dist) * self.hi[:, t]
        go = ~near | ((ctx.j - self.since) >= self.mw * MONTH)
        out = self.invest_all(ctx) * go[:, None]
        self.since = np.where(go, -1, self.since)
        return out


class VolPace(_Ref):
    """Deploy the time-zero pool monthly at a pace that scales with calm markets: the monthly
    share is (1 / base_months) x min(2, target_vol / realised 3-month vol); everything left is
    invested after ``max_months``. New contributions are invested immediately."""

    name = "volpace"

    def __init__(
        self, base_months: float = 6, target_vol: float = 0.16, max_months: float = 24, target=None, **kw
    ):
        super().__init__(target, **kw)
        self.base, self.tv, self.mx = float(base_months), float(target_vol), float(max_months)
        self.name = f"volpace{base_months:g}"

    def _prep(self, mk, flows, ex):
        self.rv = _rolling_std_ret(self.ref, 63)
        self.pool = None

    def decide(self, t, ctx):
        if self.pool is None:
            self.pool = ctx.cash.copy()
        else:
            self.pool = np.minimum(self.pool * (1 + self.rf_d[t]), ctx.cash)
        amt = np.maximum(ctx.cash - self.pool, 0.0)
        if ctx.j % MONTH == 0:
            sh = np.minimum(1.0, (1 / self.base) * np.minimum(2.0, self.tv / np.maximum(self.rv[:, t], 1e-6)))
            if ctx.j >= self.mx * MONTH:
                sh = np.ones(self.P)
            inst = self.pool * sh
            amt = amt + inst
            self.pool = self.pool - inst
        return self.invest(ctx, amt)


class Gate(_Ref):
    """Invest all available cash when a condition holds; otherwise hold it, but never longer than
    ``max_wait`` months (counted from when cash first became idle; ``None`` = no limit).

    ``kind``:
      * ``trend``: reference above its ``ma``-session moving average;
      * ``value``: reference at least ``thr`` below its ``ma``-session moving average in logs
        (cheap relative to the past year);
      * ``value_truth``: hidden log deviation X plus noise (``noise`` x its SD) below -``thr``
        (oracle when noise = 0; needs the market's truth);
      * ``signal``: the observable synthetic signal averaged over ``smooth`` sessions above 0;
      * ``regime_truth``: the hidden state is the good one (oracle).
    """

    name = "gate"

    def __init__(
        self,
        kind: str,
        max_wait: float | None = 12.0,
        ma: int = 200,
        thr: float = 0.0,
        smooth: int = 21,
        noise: float = 0.0,
        good: int = 0,
        target=None,
        label: str = "",
        **kw,
    ):
        super().__init__(target, **kw)
        self.kind, self.mw, self.ma, self.thr = kind, max_wait, int(ma), float(thr)
        self.smooth, self.noise, self.good = int(smooth), float(noise), int(good)
        self.oracle = kind in ("regime_truth", "value_truth")
        mw = "inf" if max_wait is None else f"{max_wait:g}"
        self.name = label or f"gate_{kind}_mw{mw}"

    def _prep(self, mk, flows, ex):
        self.since = np.full(self.P, -1)
        if self.kind in ("trend", "value"):
            self.mav = _rolling_mean(self.ref, self.ma)
        if self.kind == "signal":
            if mk.signal is None:
                raise ValueError("gate_signal needs mk.signal")
            self.sig = _rolling_mean(mk.signal, self.smooth)
        if self.kind == "value_truth":
            X = mk.truth["X"]
            sd = float(np.std(X[:, self.t0 :]))
            rng = np.random.default_rng([int(mk.seed), 4405])
            self.Xn = X + self.noise * sd * rng.standard_normal(X.shape)
            self.sdx = sd
        self.diag = {"open_frac": np.zeros(self.P), "forced": np.zeros(self.P)}

    def cond(self, t):
        if self.kind == "trend":
            return self.ref[:, t] > self.mav[:, t]
        if self.kind == "value":
            return np.log(self.ref[:, t] / self.mav[:, t]) <= -self.thr
        if self.kind == "signal":
            return self.sig[:, t] > self.thr
        if self.kind == "value_truth":
            return self.Xn[:, t] <= -self.thr * self.sdx
        if self.kind == "regime_truth":
            return self._truth_state[:, t] == self.good
        raise ValueError(self.kind)

    def decide(self, t, ctx):
        if self.kind == "regime_truth":
            self._truth_state = ctx.truth["state"]
        idle = ctx.cash >= self.min_trade
        self.since = np.where(idle & (self.since < 0), ctx.j, np.where(idle, self.since, -1))
        ok = self.cond(t)
        self.diag["open_frac"] += ok
        forced = np.zeros(self.P, bool)
        if self.mw is not None:
            forced = ~ok & idle & ((ctx.j - self.since) >= self.mw * MONTH)
        self.diag["forced"] += forced
        go = ok | forced
        out = self.invest_all(ctx) * go[:, None]
        self.since = np.where(go, -1, self.since)
        return out


class SchedAccel(_Ref):
    """Schedule the time-zero pool over ``months`` in equal monthly installments, but deploy all
    that is left as soon as the reference falls ``d`` below today's price."""

    name = "sched_accel"

    def __init__(self, months: float = 12, d: float = 0.10, target=None, **kw):
        super().__init__(target, **kw)
        self.months, self.d = months, float(d)
        self.name = f"sched{months:g}_accel{round(d * 100)}"

    def _prep(self, mk, flows, ex):
        self.k = max(1, int(self.months))
        self.pool = None
        self.done = 0
        self.p0 = self.ref[:, self.t0].copy()

    def decide(self, t, ctx):
        if self.pool is None:
            self.pool = ctx.cash.copy()
            inst = self.pool / self.k
            self.done = 1
            self.pool = self.pool - inst
            return self.invest(ctx, inst)
        self.pool = np.minimum(self.pool * (1 + self.rf_d[t]), ctx.cash)
        amt = np.maximum(ctx.cash - self.pool, 0.0)
        acc = self.ref[:, t] <= (1 - self.d) * self.p0
        inst = np.where(acc, self.pool, 0.0)
        if ctx.j % MONTH == 0 and self.done < self.k:
            left = self.k - self.done
            inst = np.where(acc, self.pool, self.pool / left)
            self.done += 1
        self.pool = self.pool - inst
        return self.invest(ctx, amt + inst)


# ----------------------------------------------------------------------------- 4D scaling


class Scale(_Ref):
    """Build a position from the time-zero cash: ``f0`` at once, the rest in ``steps`` equal
    monthly increments, each taken only when the evidence ``mode`` allows:

    * ``scheduled``: every month (= hybrid schedule);
    * ``signal``: the observable signal averaged over ``smooth`` sessions is above 0;
    * ``favorable``: the reference is at least ``x`` above today's price (confirmation by price);
    * ``adverse``: the reference is at least ``x`` below today's price (averaging down);
    * ``oracle``: the hidden state is the good one (upper bound).
    With ``max_wait`` months passed, the rest goes in regardless (``None``: it stays in cash).
    Contributions after time zero are invested immediately."""

    name = "scale"

    def __init__(
        self,
        f0: float = 0.25,
        mode: str = "scheduled",
        steps: int = 3,
        x: float = 0.05,
        smooth: int = 21,
        max_wait: float | None = 12.0,
        good: int = 0,
        target=None,
        label: str = "",
        **kw,
    ):
        super().__init__(target, **kw)
        self.f0, self.mode, self.steps, self.x = float(f0), mode, int(steps), float(x)
        self.smooth, self.mw, self.good = int(smooth), max_wait, int(good)
        self.oracle = mode == "oracle"
        mw = "inf" if max_wait is None else f"{max_wait:g}"
        self.name = label or f"scale{round(f0 * 100)}_{mode}_mw{mw}"

    def _prep(self, mk, flows, ex):
        self.pool = None
        self.left = self.steps
        self.p0 = self.ref[:, self.t0].copy()
        self.leftp = np.full(self.P, self.steps)
        if self.mode == "signal":
            if mk.signal is None:
                raise ValueError("scale_signal needs mk.signal")
            self.sig = _rolling_mean(mk.signal, self.smooth)
        self.diag = {"full_j": np.full(self.P, -1.0)}

    def decide(self, t, ctx):
        if self.pool is None:
            self.pool = ctx.cash.copy()
            first = self.f0 * self.pool
            self.pool -= first
            return self.invest(ctx, first)
        self.pool = np.minimum(self.pool * (1 + self.rf_d[t]), ctx.cash)
        amt = np.maximum(ctx.cash - self.pool, 0.0)
        if ctx.j % MONTH == 0:
            p = self.ref[:, t]
            if self.mode == "scheduled":
                ok = np.ones(self.P, bool)
            elif self.mode == "signal":
                ok = self.sig[:, t] > 0
            elif self.mode == "favorable":
                ok = p >= (1 + self.x) * self.p0
            elif self.mode == "adverse":
                ok = p <= (1 - self.x) * self.p0
            elif self.mode == "oracle":
                ok = ctx.truth["state"][:, t] == self.good
            else:
                raise ValueError(self.mode)
            ok &= self.leftp > 0
            inst = np.where(ok, self.pool / np.maximum(self.leftp, 1), 0.0)
            self.leftp = self.leftp - ok
            if self.mw is not None and ctx.j >= self.mw * MONTH:
                inst = self.pool.copy()
                self.leftp[:] = 0
            done_now = (self.pool - inst < 1e-6) & (self.diag["full_j"] < 0) & (self.pool > 0)
            self.diag["full_j"] = np.where(done_now, ctx.j, self.diag["full_j"])
            self.pool = self.pool - inst
            amt = amt + inst
        return self.invest(ctx, amt)
