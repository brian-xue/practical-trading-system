"""Single-asset inventory engine for Phase 4 Experiment 3 (dip buying, grids, core + tactical).

Self-financing, long-only, no leverage, finite capital, cash earns the cash rate. Each session t:

1. at the open of t, market orders decided at the close of t-1 fill at the open plus or minus
   the half-spread (times the session's spread multiplier), plus commission (with an optional
   minimum fee and whole shares). Buys are cut to the cash available; sells to the shares held.
2. during t, resting limit orders are checked against a synthetic intraday path: a Brownian
   bridge from the open to the close with the session's intraday volatility, drawn from a seed
   that depends only on (market seed, t), so every policy sees the same intraday paths. A buy
   limit fills at the open if the open is at or below the limit (gap through; filled at the
   open), otherwise at the limit only if the path trades *through* it by ``penetration_bps``.
   A touch is not a fill. Limit fills pay commission but no spread.
   ``intraday_mode``: ``conservative`` lets at most one limit order per path fill per session
   (the first one reached); ``path`` lets each resting order fill once, in path order, with the
   cash and share constraints applied in that order. No order is re-armed inside a session, so
   no unit can make a round trip within one bar in either mode.
3. at the close, cash accrues one session of interest; a delisted asset is converted to cash at
   its last price; metrics are updated.
4. the policy sees everything up to the close of t (prices, its own book and fills) and returns
   orders for t+1. Suspended sessions fill nothing (orders lapse).

Accounting (average cost): realized P&L on sells, unrealized = shares x close - cost basis, so
``wealth = capital + realized + unrealized + interest`` exactly; fees and spread are inside the
buy basis and the sell proceeds. ``liquidation`` = wealth minus the cost of selling everything at
the final close (half-spread, commission, minimum fee).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .env3 import YEAR, Market

_ULP_TOL = 8 * np.finfo(float).eps  # v3 affordability tolerance, relative (about 1.8e-15)


@dataclass(frozen=True)
class ExecConfig:
    capital: float = 100_000.0
    warmup: int = 252
    commission_bps: float = 2.0
    half_spread_bps: float = 3.0
    fee_min: float = 0.0
    integer_shares: bool = False
    min_notional: float = 0.0
    penetration_bps: float = 10.0
    intraday_steps: int = 8
    intraday_mode: str = "conservative"
    record_paths: tuple[int, ...] = ()
    cost_mult: float = 1.0  # scales commission and spread (0 = gross run)

    def __post_init__(self) -> None:
        if self.intraday_mode not in ("conservative", "path"):
            raise ValueError("intraday_mode must be conservative or path")
        if self.capital <= 0 or self.warmup < 2:
            raise ValueError("bad settings")

    @property
    def comm(self) -> float:
        return self.commission_bps * self.cost_mult / 1e4

    @property
    def hs(self) -> float:
        return self.half_spread_bps * self.cost_mult / 1e4

    @property
    def fmin(self) -> float:
        return self.fee_min * (1.0 if self.cost_mult > 0 else 0.0)


@dataclass
class Orders:
    market: np.ndarray | None = None  # (P,) signed shares for the next open
    lim_px: np.ndarray | None = None  # (P, L) limit prices (nan = none)
    lim_qty: np.ndarray | None = None  # (P, L) signed shares (+ buy)


@dataclass
class Ctx:
    t: int
    close: np.ndarray  # (P, t+1) observed closes up to t
    open: np.ndarray  # (P, t+1)
    tradable: np.ndarray  # (P,) tradable at t
    cash: np.ndarray
    sh: np.ndarray
    wealth: np.ndarray
    basis: np.ndarray
    mk_fill: np.ndarray  # (P,) signed shares filled at the open of t
    lim_fill: np.ndarray | None  # (P, L) signed shares filled during t
    capital: float
    delisted: np.ndarray
    truth: object | None = None  # only for policies with oracle = True


@dataclass
class Result:
    name: str
    wealth: np.ndarray  # terminal MTM
    liquidation: np.ndarray
    realized: np.ndarray
    unrealized: np.ndarray
    interest: np.ndarray
    commission: np.ndarray
    spread: np.ndarray
    turnover: np.ndarray  # sum traded notional / wealth, per year
    fills: np.ndarray  # fills per year
    log_growth: np.ndarray  # annualised
    arith: np.ndarray  # annualised mean daily simple return
    vol: np.ndarray  # annualised
    maxdd: np.ndarray
    uw_frac: np.ndarray  # share of sessions more than 5% below the running peak
    uw_max: np.ndarray  # longest spell below the running peak (sessions)
    exp_mean: np.ndarray  # mean exposure (risky value / wealth)
    exp_max: np.ndarray
    cash_low: np.ndarray  # share of sessions with cash < 1% of wealth
    worst_12m: np.ndarray  # worst rolling 12-month return (monthly samples)
    cash_out_years: np.ndarray  # years from the start until cash first fell below 1% of wealth
    monthly: np.ndarray  # (P, M) wealth every 21 sessions
    years: float
    traj: dict = field(default_factory=dict)

    def summary(self, cap: float) -> dict:
        def m(x):
            return float(np.mean(x))

        q5 = np.quantile(self.wealth, 0.05)
        return {
            "mean_W": m(self.wealth) / cap,
            "median_W": float(np.median(self.wealth)) / cap,
            "mean_liq": m(self.liquidation) / cap,
            "log_growth": m(self.log_growth),
            "arith": m(self.arith),
            "vol": m(self.vol),
            "maxdd": m(self.maxdd),
            "es5_W": float(np.mean(self.wealth[self.wealth <= q5])) / cap,
            "p_loss": float(np.mean(self.liquidation < cap)),
            "uw_frac": m(self.uw_frac),
            "uw_max": m(self.uw_max),
            "exp_mean": m(self.exp_mean),
            "exp_max": m(self.exp_max),
            "cash_low": m(self.cash_low),
            "p_cash_exhausted": float(np.mean(self.cash_low > 0)),
            "turnover": m(self.turnover),
            "fills": m(self.fills),
            "cost_drag": m(self.commission + self.spread) / cap / self.years,
            "realized": m(self.realized) / cap,
            "unrealized": m(self.unrealized) / cap,
            "interest": m(self.interest) / cap,
            "p_realized_pos": float(np.mean(self.realized > 0)),
            "worst_12m": m(self.worst_12m),
        }


def _bridge(mk: Market, t: int, K: int) -> np.ndarray:
    """(P, K+1) log intraday path from log open to log close of session t."""
    rng = np.random.default_rng([mk.seed, int(t), 777])
    P = mk.close.shape[0]
    lo, lc = np.log(mk.open[:, t]), np.log(mk.close[:, t])
    sd = mk.sig_id[:, t] / math.sqrt(K)
    W = np.concatenate([np.zeros((P, 1)), np.cumsum(rng.standard_normal((P, K)), axis=1)], axis=1)
    frac = np.arange(K + 1)[None, :] / K
    B = (W - frac * W[:, -1:]) * sd[:, None]
    return lo[:, None] + frac * (lc - lo)[:, None] + B


class Book:
    def __init__(self, P: int, ex: ExecConfig):
        self.ex = ex
        # v3: always float, so integer capital (e.g. 1000) cannot make an int64 cash array
        self.cash = np.full(P, float(ex.capital), dtype=float)
        self.sh = np.zeros(P)
        self.basis = np.zeros(P)
        self.realized = np.zeros(P)
        self.commission = np.zeros(P)
        self.spread = np.zeros(P)
        self.interest = np.zeros(P)
        self.traded = np.zeros(P)  # sum of notional / wealth at the time
        self.nfills = np.zeros(P)

    def _qty(self, q):
        return np.floor(q + 1e-9) if self.ex.integer_shares else q

    def buy(self, mask, q, px, spread_px, wealth):
        """Buy q (>0) at price px (already including any spread); spread_px = cost per share."""
        ex = self.ex
        q = np.where(mask, np.maximum(q, 0.0), 0.0)
        # v2 (2026-12-28): total cost q*px + max(c*q*px, fmin) is increasing in q and is the
        # maximum of q*px*(1+c) and q*px + fmin, so the largest affordable q is the minimum of
        # the two inverses. v1 used (cash - fmin) / (px (1+c)), which charged both the minimum and
        # the proportional fee and could fill one share too few.
        safe_px = np.maximum(px, 1e-12)
        qmax = np.minimum(self.cash / (safe_px * (1 + ex.comm)), (self.cash - ex.fmin) / safe_px)
        q = self._qty(np.minimum(q, np.maximum(qmax, 0.0)))

        def _fee(qq):
            n = qq * px
            return n, np.where(qq > 0, np.maximum(ex.comm * n, ex.fmin), 0.0)

        def _fits(qq):
            # v3 (2026-12-28): the mathematically exact cost of an exactly funded order can come
            # out a few ulps above the cash in floating point (1000.30 at 99.93 gives
            # 1000.3000000000001). Accept a total within 8 ulps of the larger of cash and cost:
            # about 2e-12 on $1,000, far below a cent, so it cannot fund a real overspend.
            n, fee = _fee(qq)
            cost = n + fee
            return cost <= self.cash + _ULP_TOL * np.maximum(np.abs(self.cash), np.abs(cost))

        # rounding (floor with a 1e-9 tolerance, or float error) can leave the order above the
        # cash: shrink the order, never the fee (v1 set the fee to zero and kept q)
        for _ in range(3):
            over = (q > 0) & ~_fits(q)
            if not over.any():
                break
            if ex.integer_shares:
                q = np.where(over, np.maximum(q - 1.0, 0.0), q)
            else:
                q = np.where(over, q * (1.0 - 1e-12) - 1e-12, q)
        q = np.where((q > 0) & ~_fits(q), 0.0, q)
        q = np.where(q * px < max(ex.min_notional, 1e-9), 0.0, q)
        notional, fee = _fee(q)
        # the debit is the full cost, except that an accepted order whose float cost is a few ulps
        # above the cash takes exactly the cash, so cash never goes negative; the fee is recorded
        # in full either way
        debit = np.minimum(notional + fee, self.cash)
        debit = np.where(q > 0, debit, 0.0)
        self.cash -= debit
        self.basis += debit
        self.sh += q
        self.commission += fee
        self.spread += q * spread_px
        self.traded += np.where(q > 0, notional / np.maximum(wealth, 1e-9), 0.0)
        self.nfills += q > 0
        return q

    def sell(self, mask, q, px, spread_px, wealth, force_all=None):
        ex = self.ex
        q = np.where(mask, np.maximum(q, 0.0), 0.0)
        q = np.minimum(q, self.sh)
        q = self._qty(q) if not ex.integer_shares else np.minimum(np.floor(q + 1e-9), self.sh)
        notional = q * px
        small = notional < max(ex.min_notional, 1e-9)
        if force_all is not None:
            small &= ~force_all
        q = np.where(small & (q < self.sh - 1e-12), 0.0, q)
        q = np.where(notional < 1e-9, 0.0, q)
        notional = q * px
        fee = np.where(q > 0, np.maximum(ex.comm * notional, ex.fmin), 0.0)
        fee = np.minimum(fee, notional)
        frac = np.where(self.sh > 0, q / np.maximum(self.sh, 1e-12), 0.0)
        cost = self.basis * frac
        proceeds = notional - fee
        self.cash += proceeds
        self.realized += proceeds - cost
        self.basis -= cost
        self.sh -= q
        self.sh = np.where(self.sh < 1e-10, 0.0, self.sh)
        self.basis = np.where(self.sh == 0.0, 0.0, self.basis)
        self.commission += fee
        self.spread += q * spread_px
        self.traded += np.where(q > 0, notional / np.maximum(wealth, 1e-9), 0.0)
        self.nfills += q > 0
        return q


def run(policy, mk: Market, ex: ExecConfig) -> Result:
    P, T = mk.close.shape
    start = ex.warmup
    book = Book(P, ex)
    policy.reset(mk, ex, P)
    pass_truth = getattr(policy, "oracle", False)
    K = ex.intraday_steps
    years = (T - start) / YEAR

    W_prev = np.full(P, float(ex.capital), dtype=float)
    peak = W_prev.copy()
    maxdd = np.zeros(P)
    uw5 = np.zeros(P)
    spell = np.zeros(P)
    uw_max = np.zeros(P)
    sum_lr = np.zeros(P)
    sum_r = np.zeros(P)
    sum_r2 = np.zeros(P)
    exp_sum = np.zeros(P)
    exp_max = np.zeros(P)
    cash_low = np.zeros(P)
    cash_out = np.full(P, np.nan)
    months = []
    delisted = np.zeros(P, dtype=bool)
    rec = list(ex.record_paths)
    traj = {k: [] for k in ("W", "sh", "cash", "close", "exp")} if rec else {}

    mk_fill = np.zeros(P)
    lim_fill = None
    orders = Orders()
    # first decision at the close of start-1 (sees warm-up history only)
    ctx = Ctx(
        t=start - 1,
        close=mk.close[:, :start],
        open=mk.open[:, :start],
        tradable=mk.tradable[:, start - 1],
        cash=book.cash,
        sh=book.sh,
        wealth=book.cash.copy(),
        basis=book.basis,
        mk_fill=mk_fill,
        lim_fill=None,
        capital=ex.capital,
        delisted=delisted,
        truth=mk.truth if pass_truth else None,
    )
    orders = policy.decide(start - 1, ctx) or Orders()

    for t in range(start, T):
        o, c = mk.open[:, t], mk.close[:, t]
        trd = mk.tradable[:, t] & ~delisted
        hs = ex.hs * mk.spread_mult[:, t]
        W_open = book.cash + book.sh * o
        mk_fill = np.zeros(P)
        if orders.market is not None:
            q = np.nan_to_num(orders.market)
            b = book.buy(trd & (q > 0), q, o * (1 + hs), o * hs, W_open)
            s = book.sell(trd & (q < 0), -q, o * (1 - hs), o * hs, W_open)
            mk_fill = b - s
        lim_fill = None
        if orders.lim_px is not None:
            lp = np.asarray(orders.lim_px, float)
            lq = np.asarray(orders.lim_qty, float)
            L = lp.shape[1]
            lim_fill = np.zeros((P, L))
            path = _bridge(mk, t, K)
            pen = ex.penetration_bps / 1e4
            ftime = np.full((P, L), np.inf)
            fpx = np.full((P, L), np.nan)
            valid = np.isfinite(lp) & (lq != 0) & trd[:, None]
            buy = lq > 0
            with np.errstate(invalid="ignore", divide="ignore"):
                llp = np.log(lp)
                gap_b = valid & buy & (o[:, None] <= lp)
                gap_s = valid & ~buy & (o[:, None] >= lp)
                thr_b = llp + math.log(1 - pen)
                thr_s = llp + math.log(1 + pen)
            for k in range(1, K + 1):
                xk = path[:, k][:, None]
                hit = valid & np.isinf(ftime) & ((buy & (xk <= thr_b)) | (~buy & (xk >= thr_s)))
                ftime = np.where(hit, k, ftime)
                fpx = np.where(hit, lp, fpx)
            ftime = np.where(gap_b | gap_s, 0, ftime)
            fpx = np.where(gap_b | gap_s, o[:, None], fpx)
            order = np.argsort(ftime, axis=1, kind="stable")
            ncols = 1 if ex.intraday_mode == "conservative" else L
            rows = np.arange(P)
            for j in range(ncols):
                col = order[:, j]
                ft = ftime[rows, col]
                ok = np.isfinite(ft)
                if not ok.any():
                    break
                q = lq[rows, col]
                px = fpx[rows, col]
                Wn = book.cash + book.sh * np.where(ok, px, o)
                b = book.buy(ok & (q > 0), q, np.nan_to_num(px), 0.0, Wn)
                s = book.sell(ok & (q < 0), -q, np.nan_to_num(px), 0.0, Wn)
                lim_fill[rows, col] = b - s
        # close: interest, delisting
        book.interest += book.cash * mk.rf_d
        book.cash *= 1 + mk.rf_d
        dl = mk.delist_t == t
        if dl.any():
            Wd = book.cash + book.sh * c
            book.sell(dl & (book.sh > 0), book.sh.copy(), c, 0.0, Wd, force_all=dl)
            delisted |= dl
        W = book.cash + book.sh * c
        r = W / W_prev - 1.0
        sum_lr += np.log(np.maximum(W, 1e-12) / np.maximum(W_prev, 1e-12))
        sum_r += r
        sum_r2 += r * r
        peak = np.maximum(peak, W)
        dd = 1 - W / peak
        maxdd = np.maximum(maxdd, dd)
        uw5 += dd > 0.05
        spell = np.where(dd > 1e-12, spell + 1, 0)
        uw_max = np.maximum(uw_max, spell)
        ex_now = book.sh * c / np.maximum(W, 1e-12)
        exp_sum += ex_now
        exp_max = np.maximum(exp_max, ex_now)
        low = book.cash < 0.01 * W
        cash_low += low
        cash_out = np.where(np.isnan(cash_out) & low, (t - start + 1) / YEAR, cash_out)
        if (t - start) % 21 == 0:
            months.append(W.copy())
        if rec:
            traj["W"].append(W[rec].copy())
            traj["sh"].append(book.sh[rec].copy())
            traj["cash"].append(book.cash[rec].copy())
            traj["close"].append(c[rec].copy())
            traj["exp"].append(ex_now[rec].copy())
        W_prev = W
        if t < T - 1:
            ctx = Ctx(
                t=t,
                close=mk.close[:, : t + 1],
                open=mk.open[:, : t + 1],
                tradable=mk.tradable[:, t] & ~delisted,
                cash=book.cash,
                sh=book.sh,
                wealth=W,
                basis=book.basis,
                mk_fill=mk_fill,
                lim_fill=lim_fill,
                capital=ex.capital,
                delisted=delisted,
                truth=mk.truth if pass_truth else None,
            )
            orders = policy.decide(t, ctx) or Orders()

    n = T - start
    c = mk.close[:, -1]
    sc = mk.spread_close if mk.spread_close is not None else mk.spread_mult
    hsT = ex.hs * sc[:, -1]
    notional = book.sh * c * (1 - hsT)
    fee = np.where(book.sh > 0, np.maximum(ex.comm * notional, ex.fmin), 0.0)
    liq = book.cash + np.where(delisted, 0.0, notional - np.minimum(fee, notional))
    liq = np.where(delisted, book.cash + book.sh * c, liq)
    Wt = book.cash + book.sh * c
    mon = np.array(months).T if months else np.zeros((P, 0))
    if mon.shape[1] > 12:
        w12 = mon[:, 12:] / mon[:, :-12] - 1
        worst = w12.min(1)
    else:
        worst = np.zeros(P)
    mean_r = sum_r / n
    var_r = np.maximum(sum_r2 / n - mean_r**2, 0.0)
    out = Result(
        name=getattr(policy, "name", type(policy).__name__),
        wealth=Wt,
        liquidation=liq,
        realized=book.realized,
        unrealized=book.sh * c - book.basis,
        interest=book.interest,
        commission=book.commission,
        spread=book.spread,
        turnover=book.traded / years,
        fills=book.nfills / years,
        log_growth=sum_lr / years,
        arith=mean_r * YEAR,
        vol=np.sqrt(var_r * YEAR),
        maxdd=maxdd,
        uw_frac=uw5 / n,
        uw_max=uw_max,
        exp_mean=exp_sum / n,
        exp_max=exp_max,
        cash_low=cash_low / n,
        cash_out_years=cash_out,
        worst_12m=worst,
        monthly=mon,
        years=years,
    )
    if rec:
        out.traj = {k: np.array(v).T for k, v in traj.items()}
    return out
