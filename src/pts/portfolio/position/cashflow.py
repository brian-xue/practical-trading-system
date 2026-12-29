"""Cash-flow-aware multi-asset account engine for Phase 4 Experiment 4 (capital deployment).

The accounting boundary is the whole household investment account: N risky assets plus the
cash waiting to be invested. External flows (contributions in, withdrawals out) cross that
boundary; nothing else does. Long-only, no leverage, no borrowing against future income.

Time grid. ``t0 = warmup - 1`` is "time zero": the close at which the first decision is made.
Flow index ``j = 0 .. n`` (``n = T - 1 - t0``) is the close of session ``t0 + j``; ``j = 0`` is
time zero, so an initial lump sum is ``contrib[:, 0]``. Each session ``t > t0``:

1. **open**: a withdrawal requested at the close of ``t - 1`` (or still pending from earlier) is
   paid out of cash; if cash is short, tradable risky assets are sold to raise the shortfall net of
   every cost (v2: whole shares rounded up, the minimum commission included, no sale whose net
   proceeds would be zero; see :func:`_raise_cash`). What cannot be paid stays pending and is
   retried at later opens. Then the orders decided at
   the close of ``t - 1`` fill at the open (sells first, then buys in asset order), through one
   :class:`inventory.Book` per asset sharing a single cash array, so the Experiment 3 v3
   affordability rules (minimum commission, whole shares, exact-budget orders) apply unchanged.
   An asset that is closed (holiday, suspension) fills nothing; the order lapses.
2. **close**: cash earns one session of the cash rate; the contribution for this session is
   credited (it starts earning interest the next session); a withdrawal request is recorded.
3. the policy sees everything up to this close and returns signed dollar orders per asset for
   the next open (converted to shares at this close).

Returns. The time-weighted return chains subperiod returns, broken at every external flow
(v2, 2026-12-28 correction round; v1 put a withdrawal paid at the open back into the close value
and divided by the whole of yesterday's wealth, which halved the return of the half that stayed):

``1 + r_t = (O_t / W_{t-1}) * (S_t / O_t) * ((W_t - C_t) / (S_t - D_t))``

where ``O_t`` is wealth marked at the open before anything happens, ``S_t`` the wealth after any
sale made to pay a withdrawal (its costs are a loss of the account), ``D_t`` the withdrawal paid
at the open and ``C_t`` the contribution credited at the close. With no withdrawal this is
``(W_t - C_t) / W_{t-1}``, exactly as before. Deposits never appear as returns and cannot repair a
drawdown of the unitised value (``nav``); a factor whose base is (essentially) zero, as after a
full drain, is 1. The money-weighted return is the XIRR of the contributions, the withdrawals
actually paid (amount and session recorded when paid, v2) and the terminal liquidation value.

A shadow cash account receives the same flows and earns the cash rate: ``cash_only`` is the
wealth of an investor who never invests, used for contribution-adjusted wealth.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .inventory import Book, ExecConfig

YEAR = 252
MONTH = 21


@dataclass(frozen=True)
class CFExec:
    commission_bps: float = 2.0
    half_spread_bps: float = 3.0
    fee_min: float = 0.0
    integer_shares: bool = False
    min_notional: float = 0.0
    max_orders_month: int | None = None  # executed orders per path per 21-session block
    cost_mult: float = 1.0
    warmup: int = 252
    record_paths: tuple[int, ...] = ()

    def book_config(self) -> ExecConfig:
        return ExecConfig(
            capital=1.0,
            warmup=max(2, self.warmup),
            commission_bps=self.commission_bps,
            half_spread_bps=self.half_spread_bps,
            fee_min=self.fee_min,
            integer_shares=self.integer_shares,
            min_notional=self.min_notional,
            cost_mult=self.cost_mult,
        )


@dataclass
class MMarket:
    """Observed multi-asset market. ``open``/``close``: (P, N, T); ``tradable``: (P, N, T)."""

    open: np.ndarray
    close: np.ndarray
    tradable: np.ndarray
    rf_d: np.ndarray  # (T,) cash rate per session
    cpi: np.ndarray  # (T,) price index (inflation), 1.0 at t0
    names: tuple[str, ...]
    seed: int
    spec_name: str
    spread_fac: np.ndarray | None = None  # (N,) multiplies the half-spread per asset
    cov_ann: np.ndarray | None = None  # (N, N) for tracking-error reporting only
    signal: np.ndarray | None = None  # (P, T) optional observable signal (synthetic skill)
    truth: dict = field(default_factory=dict)  # hidden: never read by implementable policies

    @property
    def P(self) -> int:
        return self.close.shape[0]

    @property
    def N(self) -> int:
        return self.close.shape[1]

    @property
    def T(self) -> int:
        return self.close.shape[2]


@dataclass
class Flows:
    """External flows on the flow grid j = 0..n (close of session t0 + j)."""

    contrib: np.ndarray  # (P, n+1) >= 0; contrib[:, 0] is the cash at time zero
    withdraw: np.ndarray | None = None  # (P, n+1) >= 0, requested at the close, paid next open
    holdings0: float = 0.0  # an existing portfolio at time zero (dollars, at ``weights0``)
    weights0: np.ndarray | None = None  # (N,) composition of holdings0 (sums to 1)

    def total_in(self) -> np.ndarray:
        return self.contrib.sum(1) + self.holdings0


@dataclass
class Ctx:
    t: int
    j: int
    close: np.ndarray  # (P, N, t+1) observed closes up to t
    px: np.ndarray  # (P, N) close at t
    tradable: np.ndarray  # (P, N)
    cash: np.ndarray  # (P,)
    sh: np.ndarray  # (P, N)
    wealth: np.ndarray  # (P,)
    contrib_today: np.ndarray  # (P,)
    cum_contrib: np.ndarray  # (P,)
    pending_withdraw: np.ndarray  # (P,)
    nav: np.ndarray  # (P,) unitised value, 1 at t0
    signal: np.ndarray | None  # (P, t+1) or None
    truth: dict | None  # only for policies with ``oracle = True``


def xirr(times: np.ndarray, flows: np.ndarray, lo: float = -0.99, hi: float = 2.0, it: int = 80):
    """Annual IRR per path. ``flows`` (P, K) in investor sign (deposits < 0, receipts > 0) at
    ``times`` (K,) in years. Returns (irr, status) with status 0 = unique root bracketed,
    1 = root found but the flow sequence has more than one sign change (possibly not unique),
    2 = undefined (no sign change in NPV over [lo, hi], e.g. no deposits)."""
    flows = np.asarray(flows, float)
    times = np.asarray(times, float)

    def npv(r):
        return (flows * (1.0 + r[:, None]) ** (-times[None, :])).sum(1)

    P = flows.shape[0]
    a = np.full(P, lo)
    b = np.full(P, hi)
    fa, fb = npv(a), npv(b)
    ok = np.sign(fa) * np.sign(fb) < 0
    for _ in range(it):
        m = 0.5 * (a + b)
        fm = npv(m)
        left = np.sign(fa) * np.sign(fm) <= 0
        b = np.where(left, m, b)
        a = np.where(left, a, m)
        fa = np.where(left, fa, fm)
    irr = np.where(ok, 0.5 * (a + b), np.nan)
    nz = np.where(np.abs(flows) > 1e-9, np.sign(flows), 0.0)
    changes = np.zeros(P, dtype=int)
    last = np.zeros(P)
    for k in range(flows.shape[1]):
        s = nz[:, k]
        changes += (s != 0) & (last != 0) & (s != last)
        last = np.where(s != 0, s, last)
    status = np.where(~ok, 2, np.where(changes > 1, 1, 0))
    return irr, status


@dataclass
class CFResult:
    name: str
    wealth: np.ndarray  # terminal mark-to-market
    liquidation: np.ndarray  # after selling everything at the final close
    contrib: np.ndarray  # total external contributions (incl. time zero and holdings0)
    withdrawn: np.ndarray  # total withdrawals paid
    unpaid: np.ndarray  # withdrawal requests that could not be paid
    cash_only: np.ndarray  # terminal wealth of the never-invest shadow account (same flows)
    real_liq: np.ndarray  # liquidation / cpi_T
    twr: np.ndarray  # annualised time-weighted return (geometric)
    twr_log: np.ndarray  # annualised mean log of the unitised value
    mwr: np.ndarray  # annual XIRR
    mwr_status: np.ndarray
    nav_maxdd: np.ndarray
    nav_uw_frac: np.ndarray  # share of sessions with nav more than 5% below its peak
    nav_uw_max: np.ndarray  # longest spell below the nav peak (sessions)
    wealth_maxdd: np.ndarray  # drawdown of raw wealth (deposits included): illustration only
    exp_mean: np.ndarray  # mean risky value / wealth
    cash_mean: np.ndarray  # mean cash / wealth
    interest: np.ndarray
    commission: np.ndarray
    spread: np.ndarray
    turnover: np.ndarray  # voluntary (policy) traded notional / mean wealth, per year; excludes
    # the forced sales that pay withdrawals (v2.2 clarification), which are in ``turnover_forced``
    n_buys: np.ndarray
    n_sells: np.ndarray
    sold: np.ndarray  # notional sold (excluding forced withdrawal sales)
    forced_sold: np.ndarray  # notional sold to pay withdrawals
    realized: np.ndarray  # realized P&L (average cost), a tax diagnostic
    unrealized: np.ndarray  # terminal shares x close - cost basis
    dropped: np.ndarray  # orders dropped by the order budget
    te_dist: np.ndarray  # mean Euclidean distance of weights from target (if target given)
    te_cov: np.ndarray  # mean ex-ante tracking error sqrt(d' S d), annual (if cov given)
    drift_max: np.ndarray  # max absolute weight deviation
    monthly_W: np.ndarray  # (P, M+1) wealth at j = 0, 21, 42, ...
    monthly_nav: np.ndarray
    monthly_exp: np.ndarray  # (P, M+1) exposure at the close of j = 0, 21, ... (before that close's orders)
    years: float
    diag: dict = field(default_factory=dict)
    traj: dict = field(default_factory=dict)
    # v2: (P, M) exposure at the open of j = 21m + 1 right after that open's fills, i.e. the risky
    # share the month-m decision actually sets; the exposure-matched benchmark matches this
    monthly_exp_post: np.ndarray | None = None
    n_withdraw_sales: np.ndarray | None = None  # forced sale orders executed
    # v2.2: forced withdrawal sales / mean wealth, per year (turnover + turnover_forced = all trades)
    turnover_forced: np.ndarray | None = None
    holdings0_cash: np.ndarray | None = None  # whole-share mode: starting fraction held as cash

    def summary(self) -> dict:
        def m(x):
            return float(np.nanmean(x))

        c = np.maximum(self.contrib, 1e-9)
        rel = self.liquidation / c
        q5 = np.quantile(rel, 0.05)
        return {
            "mean_liq": m(self.liquidation),
            "median_liq": float(np.median(self.liquidation)),
            "mean_liq_over_contrib": m(rel),
            "median_liq_over_contrib": float(np.median(rel)),
            "q05_liq_over_contrib": float(q5),
            "es05_liq_over_contrib": float(np.mean(rel[rel <= q5])),
            "mean_net_gain_over_contrib": m((self.liquidation + self.withdrawn - c) / c),
            "mean_excess_vs_cash_only_over_contrib": m((self.liquidation - self.cash_only) / c),
            "mean_real_liq": m(self.real_liq),
            "twr": m(self.twr),
            "twr_log": m(self.twr_log),
            "mwr": mwr_mean(self.mwr, self.mwr_status),
            "mwr_undefined": float(np.mean(self.mwr_status == 2)),
            "mwr_nonunique": float(np.mean(self.mwr_status == 1)),
            "nav_maxdd": m(self.nav_maxdd),
            "wealth_maxdd": m(self.wealth_maxdd),
            "nav_uw_frac": m(self.nav_uw_frac),
            "nav_uw_max": m(self.nav_uw_max),
            "exp_mean": m(self.exp_mean),
            "cash_mean": m(self.cash_mean),
            "interest_over_contrib": m(self.interest / c),
            "costs_over_contrib": m((self.commission + self.spread) / c),
            "turnover": m(self.turnover),
            "turnover_forced": m(self.turnover_forced) if self.turnover_forced is not None else 0.0,
            "n_buys_per_year": m(self.n_buys) / self.years,
            "n_sells_per_year": m(self.n_sells) / self.years,
            "sold_over_contrib": m(self.sold / c),
            "realized_over_contrib": m(self.realized / c),
            "p_realized_gain": float(np.mean(self.realized > 1e-9)),
            "forced_sold_over_contrib": m(self.forced_sold / c),
            "p_unpaid": float(np.mean(self.unpaid > 1e-6)),
            "dropped_per_year": m(self.dropped) / self.years,
            "te_dist": m(self.te_dist),
            "te_cov": m(self.te_cov),
            "drift_max": m(self.drift_max),
            "p_loss_vs_contrib": float(np.mean(self.liquidation + self.withdrawn < c - 1e-9)),
        }


def _zeros(P):
    return np.zeros(P, dtype=float)


def run(
    policy,
    mk: MMarket,
    flows: Flows,
    ex: CFExec,
    target: np.ndarray | None = None,
) -> CFResult:
    """Run one policy on all paths. ``target`` (N,) weights of wealth for tracking error."""
    P, N, T = mk.close.shape
    t0 = ex.warmup - 1
    n = T - 1 - t0
    if flows.contrib.shape != (P, n + 1):
        raise ValueError(f"contrib must be (P, n+1) = {(P, n + 1)}, got {flows.contrib.shape}")
    wd = flows.withdraw if flows.withdraw is not None else np.zeros((P, n + 1))
    if np.any(flows.contrib < 0) or np.any(wd < 0):
        raise ValueError("flows must be non-negative (direction is given by the array)")
    bc = ex.book_config()
    sfac = mk.spread_fac if mk.spread_fac is not None else np.ones(N)
    cash = np.zeros(P, dtype=float)
    books = []
    for _ in range(N):
        b = Book(P, bc)
        b.cash = cash  # every book debits and credits the same array, in place
        books.append(b)

    # time zero: existing holdings (no cost), then the first contribution
    h0_cash = _zeros(P)
    if flows.holdings0 < 0:
        raise ValueError("holdings0 must be non-negative")
    if flows.holdings0 > 0:
        w0 = np.asarray(flows.weights0 if flows.weights0 is not None else np.ones(N) / N, float)
        if w0.shape != (N,) or np.any(w0 < 0) or abs(w0.sum() - 1.0) > 1e-9:
            raise ValueError(f"weights0 must be {N} non-negative weights summing to 1, got {w0}")
        for i in range(N):
            dollars = flows.holdings0 * w0[i]
            q = dollars / mk.close[:, i, t0]
            if ex.integer_shares:
                # v2.2: whole-share accounts start with whole shares. The starting position in each
                # asset is rounded down and the fraction is held as cash (cash in lieu), at no cost,
                # so wealth at time zero is exactly holdings0 and the account never holds a fraction
                # of a share it could not sell.
                q = np.floor(q + 1e-9)
                h0_cash += dollars - q * mk.close[:, i, t0]
                dollars = q * mk.close[:, i, t0]
            books[i].sh += q
            books[i].basis += dollars
    cash += h0_cash
    cash += flows.contrib[:, 0]
    shadow = flows.contrib[:, 0] + flows.holdings0
    interest = _zeros(P)
    pending = wd[:, 0].copy()
    cum_c = flows.contrib[:, 0] + flows.holdings0
    withdrawn = _zeros(P)
    unpaid = _zeros(P)
    n_buys, n_sells = _zeros(P), _zeros(P)
    sold, forced = _zeros(P), _zeros(P)
    dropped = _zeros(P)
    budget = ex.max_orders_month

    def sh_mat():
        return np.stack([b.sh for b in books], axis=1)

    def wealth_at(px):
        return cash + (sh_mat() * px).sum(1)

    W_prev = wealth_at(mk.close[:, :, t0])
    nav = np.ones(P)
    nav_peak = np.ones(P)
    nav_maxdd, uw5, spell, uw_max = _zeros(P), _zeros(P), _zeros(P), _zeros(P)
    w_peak = W_prev.copy()
    w_maxdd = _zeros(P)
    sum_lr = _zeros(P)
    exp_sum, cash_sum, te_sum, tec_sum, drift_max = _zeros(P), _zeros(P), _zeros(P), _zeros(P), _zeros(P)
    traded = _zeros(P)
    W_sum = _zeros(P)
    tgt = None if target is None else np.asarray(target, float)
    covd = None if mk.cov_ann is None else np.asarray(mk.cov_ann, float)
    mW = [W_prev.copy()]
    mN = [nav.copy()]
    risky0 = (sh_mat() * mk.close[:, :, t0]).sum(1)
    mE = [risky0 / np.maximum(W_prev, 1e-12)]
    mEp: list[np.ndarray] = []
    pay_j = np.zeros((P, n + 1))  # withdrawal paid, dated at the close before the paying open
    n_wsales = _zeros(P)
    rec = list(ex.record_paths)
    traj = {k: [] for k in ("W", "cash", "exp", "nav", "contrib")} if rec else {}
    orders_used = np.zeros(P)
    month_k = -1

    policy.reset(mk, flows, ex, P)
    pass_truth = getattr(policy, "oracle", False)

    def ctx_at(t, j, W, contrib_today):
        return Ctx(
            t=t,
            j=j,
            close=mk.close[:, :, : t + 1],
            px=mk.close[:, :, t],
            tradable=mk.tradable[:, :, t],
            cash=cash,
            sh=sh_mat(),
            wealth=W,
            contrib_today=contrib_today,
            cum_contrib=cum_c,
            pending_withdraw=pending,
            nav=nav,
            signal=None if mk.signal is None else mk.signal[:, : t + 1],
            truth=mk.truth if pass_truth else None,
        )

    dollars = np.nan_to_num(np.asarray(policy.decide(t0, ctx_at(t0, 0, W_prev, flows.contrib[:, 0])), float))
    q_ord = dollars / np.maximum(mk.close[:, :, t0], 1e-12)

    for j in range(1, n + 1):
        t = t0 + j
        mb = (j - 1) // MONTH
        if mb != month_k:
            month_k = mb
            orders_used[:] = 0.0
        o = mk.open[:, :, t]
        c = mk.close[:, :, t]
        trd = mk.tradable[:, :, t]
        hs = bc.hs * sfac[None, :] * np.ones((P, N))
        W_open = wealth_at(o)  # O_t: marked at the open, before withdrawals and fills
        W_sold = W_open
        paid = _zeros(P)
        # 1a. withdrawal requested at an earlier close (pending until paid)
        if np.any(pending > 0):
            need = pending.copy()
            short = np.maximum(need - cash, 0.0)
            if np.any(short > 1e-12):
                s_not, s_n = _raise_cash(books, cash, short, o, trd, hs, bc, W_open)
                forced += s_not
                n_sells += s_n
                n_wsales += s_n
                orders_used += s_n
                W_sold = wealth_at(o)  # S_t: after the forced sale, before the payment
            paid = np.minimum(need, cash)
            paid = np.where(paid > 1e-12, paid, 0.0)
            cash -= paid
            pending = need - paid
            pending = np.where(pending > 1e-9, pending, 0.0)
            withdrawn += paid
            shadow -= np.minimum(paid, shadow)
            # dated at the close of j - 1: no interest accrues between that close and this open
            pay_j[:, j - 1] += paid
        # 1b. policy orders: sells first, then buys
        for i in range(N):
            q = q_ord[:, i]
            m = trd[:, i] & (q < 0)
            if budget is not None:
                over = m & (orders_used >= budget)
                dropped += over
                m &= ~over
            s = books[i].sell(m, -q, o[:, i] * (1 - hs[:, i]), o[:, i] * hs[:, i], W_open)
            sold += s * o[:, i]
            n_sells += s > 0
            orders_used += s > 0
            traded += s * o[:, i]
        for i in range(N):
            q = q_ord[:, i]
            m = trd[:, i] & (q > 0)
            if budget is not None:
                over = m & (orders_used >= budget)
                dropped += over
                m &= ~over
            b = books[i].buy(m, q, o[:, i] * (1 + hs[:, i]), o[:, i] * hs[:, i], W_open)
            n_buys += b > 0
            orders_used += b > 0
            traded += b * o[:, i]
        if (j - 1) % MONTH == 0:
            # risky share right after the month's orders filled at this open (v2 EMG target)
            r_o = (sh_mat() * o).sum(1)
            mEp.append(r_o / np.maximum(cash + r_o, 1e-12))
        # 2. close: interest, contribution, withdrawal request
        it = cash * mk.rf_d[t]
        interest += it
        cash += it
        shadow *= 1.0 + mk.rf_d[t]
        cin = flows.contrib[:, j]
        cash += cin
        shadow += cin
        cum_c = cum_c + cin
        pending = pending + wd[:, j]
        if j == n:
            unpaid = pending.copy()
        S = sh_mat()
        risky = (S * c).sum(1)
        W = cash + risky
        # Subperiod returns broken at the flows (module docstring): overnight O/W_prev, the forced
        # sale S/O, then from the open after the payment to the close before the deposit. A base
        # below a millionth of the open value (a drained account) contributes a factor of 1.
        f_on = np.where(W_prev > 1e-9, W_open / np.maximum(W_prev, 1e-9), 1.0)
        f_sale = np.where(W_open > 1e-9, W_sold / np.maximum(W_open, 1e-9), 1.0)
        base = W_sold - paid
        ok = base > 1e-6 * np.maximum(W_open, 1e-9)
        f_day = np.where(ok, (W - cin) / np.maximum(base, 1e-12), 1.0)
        r = f_on * f_sale * f_day - 1.0
        sum_lr += np.log(np.maximum(1.0 + r, 1e-12))
        nav = nav * (1.0 + r)
        nav_peak = np.maximum(nav_peak, nav)
        dd = 1.0 - nav / nav_peak
        nav_maxdd = np.maximum(nav_maxdd, dd)
        uw5 += dd > 0.05
        spell = np.where(dd > 1e-12, spell + 1, 0.0)
        uw_max = np.maximum(uw_max, spell)
        w_peak = np.maximum(w_peak, W)
        w_maxdd = np.maximum(w_maxdd, 1.0 - W / np.maximum(w_peak, 1e-12))
        Wpos = np.maximum(W, 1e-12)
        e = risky / Wpos
        exp_sum += e
        cash_sum += cash / Wpos
        W_sum += W
        if tgt is not None:
            wv = S * c / Wpos[:, None]
            d = wv - tgt[None, :]
            te_sum += np.sqrt((d * d).sum(1))
            drift_max = np.maximum(drift_max, np.abs(d).max(1))
            if covd is not None:
                tec_sum += np.sqrt(np.maximum(np.einsum("pi,ij,pj->p", d, covd, d), 0.0))
        if j % MONTH == 0:
            mW.append(W.copy())
            mN.append(nav.copy())
            mE.append(e.copy())
        if rec:
            traj["W"].append(W[rec].copy())
            traj["cash"].append(cash[rec].copy())
            traj["exp"].append(e[rec].copy())
            traj["nav"].append(nav[rec].copy())
            traj["contrib"].append(cum_c[rec].copy())
        W_prev = W
        if j < n:
            dollars = np.nan_to_num(np.asarray(policy.decide(t, ctx_at(t, j, W, cin)), float))
            q_ord = dollars / np.maximum(c, 1e-12)

    if hasattr(policy, "finalize"):
        policy.finalize()
    years = n / YEAR
    cT = mk.close[:, :, -1]
    S = sh_mat()
    liq = cash.copy()
    for i in range(N):
        notional = S[:, i] * cT[:, i] * (1 - bc.hs * sfac[i])
        fee = np.where(S[:, i] > 0, np.maximum(bc.comm * notional, bc.fmin), 0.0)
        liq += notional - np.minimum(fee, notional)
    Wt = cash + (S * cT).sum(1)
    # money-weighted return: deposits negative, receipts positive. v2: withdrawals enter as the
    # amounts actually paid, at the session they were paid (v1 spread the total paid over the
    # requests in proportion, which moved money between dates when a request was paid in part)
    jj = np.flatnonzero(np.any(flows.contrib > 0, axis=0) | np.any(pay_j > 0, axis=0))
    jj = np.union1d(jj, [0, n])
    cf = -flows.contrib[:, jj].copy()
    cf[:, 0] -= flows.holdings0
    times = jj / YEAR
    cf += pay_j[:, jj]
    cf[:, -1] += liq
    mwr, mstat = xirr(times, cf)
    commission = sum(b.commission for b in books)
    spread = sum(b.spread for b in books)
    realized = sum(b.realized for b in books)
    out = CFResult(
        name=getattr(policy, "name", type(policy).__name__),
        wealth=Wt,
        liquidation=liq,
        contrib=flows.total_in(),
        withdrawn=withdrawn,
        unpaid=unpaid,
        cash_only=shadow,
        real_liq=liq / mk.cpi[-1],
        twr=np.exp(sum_lr / years) - 1.0,
        twr_log=sum_lr / years,
        mwr=mwr,
        mwr_status=mstat,
        nav_maxdd=nav_maxdd,
        nav_uw_frac=uw5 / n,
        nav_uw_max=uw_max,
        wealth_maxdd=w_maxdd,
        exp_mean=exp_sum / n,
        cash_mean=cash_sum / n,
        interest=interest,
        commission=commission,
        spread=spread,
        turnover=traded / np.maximum(W_sum / n, 1e-9) / years,
        turnover_forced=forced / np.maximum(W_sum / n, 1e-9) / years,
        holdings0_cash=h0_cash,
        n_buys=n_buys,
        n_sells=n_sells,
        sold=sold,
        forced_sold=forced,
        realized=realized,
        unrealized=(S * cT).sum(1) - sum(b.basis for b in books),
        dropped=dropped,
        te_dist=te_sum / n,
        te_cov=tec_sum / n,
        drift_max=drift_max,
        monthly_W=np.array(mW).T,
        monthly_nav=np.array(mN).T,
        monthly_exp=np.array(mE).T,
        years=years,
        diag=dict(getattr(policy, "diag", {}) or {}),
        monthly_exp_post=np.array(mEp).T if mEp else np.zeros((P, 0)),
        n_withdraw_sales=n_wsales,
    )
    if rec:
        out.traj = {k: np.array(v).T for k, v in traj.items()}
    return out


def mwr_mean(mwr: np.ndarray, status: np.ndarray) -> float:
    """Mean annual MWR over the paths whose IRR is unique (status 0), as ACCOUNTING_SPEC.md
    requires; NaN when there are none. Paths with status 1 (more than one sign change, the root
    may not be unique) or 2 (undefined) are counted separately, never averaged (v2; v1 averaged
    status 1 with the rest)."""
    ok = (np.asarray(status) == 0) & np.isfinite(mwr)
    return float(np.mean(np.asarray(mwr)[ok])) if ok.any() else float("nan")


def _sale_qty(g, px, comm, fmin, integer):
    """Shares to sell at net price ``px`` so that proceeds after commission are at least ``g``.
    Proceeds of notional N are N - max(comm N, fmin), so N >= max(g / (1 - comm), g + fmin)."""
    nreq = np.maximum(g / max(1.0 - comm, 1e-9), g + fmin)
    q = nreq / np.maximum(px, 1e-12)
    return np.ceil(q - 1e-9) if integer else q


def _net_value(gross, comm, fmin):
    """Proceeds after commission of a sale of gross notional ``gross`` (at the bid): gross less
    max(commission rate x gross, minimum commission), floored at 0; 0 where nothing is sold."""
    return np.where(gross > 0, np.maximum(gross - np.maximum(comm * gross, fmin), 0.0), 0.0)


def _raise_cash(books, cash, short, o, trd, hs, bc, W_open):
    """Sell tradable holdings at the open to raise ``short`` (P,) of cash net of costs (v2.2).

    Capacity. The net liquidation value (NLV) of a holding is what selling all of it at the open
    pays after every cost: shares x open x (1 - half-spread), less max(commission rate x notional,
    minimum commission), floored at 0. A withdrawal is feasible when it is at most the total NLV of
    the tradable holdings (plus cash), and then it is always paid in full the same session.

    Selling order. Holdings by NLV, largest first (ties keep asset order). The need is split over
    the ``k`` largest holdings in proportion to their NLV, so no holding is asked for more than it
    can pay, where ``k`` is the larger of

    * the fewest of the largest holdings whose total NLV covers the need, and
    * ``floor(need / G_min)``: how many slices of at least ``G_min`` the need can be cut into. A
      slice below ``G_min`` costs more than it saves: ``G_min = fee_min / commission`` (below it
      the minimum commission binds, so a second sale adds a whole minimum fee; infinite when the
      commission rate is zero and a minimum fee applies, 0 when there is no minimum fee), and with
      whole shares at least the largest share price among the holdings (a smaller slice rounds up
      to a whole share in every asset).

    Each asset is sold at most once per session. Before each sale the remaining need is recomputed
    and re-split over the holdings still to be sold, so rounding up in one asset reduces what the
    next sells and selling stops once the need is covered. A sale is sized so its proceeds after
    commission cover its slice (whole shares rounded up). If what would be left of the holding is
    worth no more than the minimum commission at the bid (it could never be sold for a positive
    amount: a stranded holding), or is fractional dust below 0.1% of the shares, the whole holding
    is sold instead; the extra proceeds stay in cash. A sale whose proceeds after commission would
    be zero or less is never placed, so an unpayable remainder cannot trigger a sale every session.
    When the need exceeds the total NLV every sellable holding is sold in full and the rest stays
    pending. With one asset and no minimum commission this is the v2 rule unchanged.

    v2.1 split the need by gross market value, ignored the spread, and charged only the minimum fee
    when testing coverage, so it could leave a sliver worth less than its fee and fail to pay a
    feasible withdrawal, sell the same asset twice, or sell two assets where one sufficed.
    Returns (notional sold, sale count)."""
    N = len(books)
    P = short.shape[0]
    notional = np.zeros(P)
    count = np.zeros(P)
    integer = bc.integer_shares
    comm, fmin = bc.comm, bc.fmin
    bid = o * (1 - hs)  # (P, N)
    sh0 = np.stack([books[i].sh for i in range(N)], axis=1)
    held = trd & (sh0 > 0)
    nlv = np.where(held, _net_value(sh0 * bid, comm, fmin), 0.0)
    sellable = nlv > 1e-12
    done = np.zeros((P, N), dtype=bool)  # asset already sold this session

    def sell(i, mask, g):
        px = bid[:, i]
        q = _sale_qty(g, px, comm, fmin, integer)
        sh = books[i].sh
        q = np.where(mask, np.minimum(q, sh), 0.0)
        rest = sh - q
        stranded = (rest * px <= fmin + 1e-9) | (rest <= sh * 1e-3 if not integer else rest <= 0)
        q = np.where(mask & stranded, sh, q)
        gross = q * px
        q = np.where(_net_value(gross, comm, fmin) > 1e-12, q, 0.0)  # no sale that raises nothing
        m2 = mask & (q > 0)
        if not m2.any():
            return
        s = books[i].sell(m2, q, px, o[:, i] * hs[:, i], W_open, force_all=m2)
        notional[:] += s * o[:, i]
        count[:] += s > 0
        done[:, i] |= s > 0

    cash0 = cash.copy()

    def left():
        return short - (cash - cash0)

    order = np.argsort(-nlv, axis=1, kind="stable")  # largest NLV first; ties keep asset order
    snlv = np.take_along_axis(nlv, order, axis=1)
    n_sell = sellable.sum(1)
    cover = np.cumsum(snlv, axis=1)
    ok = cover >= short[:, None] - 1e-9
    k_cover = np.where(ok.any(1), np.argmax(ok, axis=1) + 1, n_sell)
    if fmin > 0:
        g_min = np.full(P, fmin / comm if comm > 0 else np.inf)
    else:
        g_min = np.zeros(P)
    if integer:
        px_max = np.max(np.where(sellable, o, 0.0), axis=1)
        g_min = np.maximum(g_min, px_max)
    with np.errstate(divide="ignore", invalid="ignore"):
        k_cost = np.where(g_min > 0, np.floor(short / g_min), N)
    k = np.clip(np.maximum(k_cover, k_cost), 1, np.maximum(n_sell, 1)).astype(int)
    ranks = np.arange(N)[None, :]

    # pass 1: split over the k largest holdings by NLV, re-split before each sale
    for r in range(N):
        ln = left()
        go = (r < k) & (ln > 1e-9) & (snlv[:, r] > 0)
        if not go.any():
            continue
        rest = np.where((ranks >= r) & (ranks < k[:, None]), snlv, 0.0).sum(1)
        # the last holding of the set takes the whole remaining need (exactly the v2 size when
        # there is one asset; a ratio x / x times the need can differ from it in the last bit)
        g = np.where(r == k - 1, ln, ln * snlv[:, r] / np.maximum(rest, 1e-12))
        for i in range(N):
            m = go & (order[:, r] == i)
            if m.any():
                sell(i, m, g)
    # pass 2 (safety net, normally idle): anything still missing from holdings not yet sold this
    # session, largest NLV first; an asset already sold is never sold a second time
    for r in range(N):
        ln = left()
        if not (ln > 1e-9).any():
            break
        for i in range(N):
            m = (order[:, r] == i) & (ln > 1e-9) & sellable[:, i] & ~done[:, i] & (books[i].sh > 0)
            if m.any():
                sell(i, m, ln)
    return notional, count


def month_grid(n: int) -> np.ndarray:
    return np.arange(0, n + 1, MONTH)


def annual(x: float, years: float) -> float:
    return x / years if years > 0 else math.nan
