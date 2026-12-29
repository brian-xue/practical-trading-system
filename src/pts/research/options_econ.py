"""Option and valuation economics for the Phase 6/7 research round (2026-12-29).

Everything here is analytical or Monte Carlo on stated assumptions. Nothing reads market data,
nothing is fitted to historical returns, and nothing places or simulates orders.

Contents
- Black-Scholes-Merton prices and Greeks (continuous dividend yield ``q``).
- ``reverse_dcf_growth``: the constant growth rate a price implies (two-stage FCF model).
- ``ThesisWorld``: a differentiated business forecast turned into a price distribution, with a
  re-rating jump at an uncertain catalyst date. Used to compare instruments.
- ``evaluate_instruments``: stock, sector ETF, calls, call spread, protective put, collar, cash.
- ``straddle_edge``: event straddle value when our forecast of the move differs from the
  implied move.
- ``short_put_tail``: monthly cash-secured index put writing under a jump model (win rate
  versus tail).
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import numpy as np

SQRT2 = math.sqrt(2.0)


def norm_cdf(x):
    """Standard normal CDF for scalars or numpy arrays."""
    x = np.asarray(x, dtype=float)
    return 0.5 * (1.0 + _erf(x / SQRT2))


def _erf(x):
    v = np.vectorize(math.erf, otypes=[float])
    return v(x) if np.ndim(x) else np.float64(math.erf(float(x)))


def norm_pdf(x):
    x = np.asarray(x, dtype=float)
    return np.exp(-0.5 * x * x) / math.sqrt(2.0 * math.pi)


def _d1d2(S, K, T, r, sigma, q):
    S = np.asarray(S, dtype=float)
    vol_t = sigma * math.sqrt(T)
    d1 = (np.log(S / K) + (r - q + 0.5 * sigma * sigma) * T) / vol_t
    return d1, d1 - vol_t


def bs_price(S, K, T, r, sigma, q=0.0, kind="call"):
    """Black-Scholes-Merton price. ``T`` in years; at ``T <= 0`` returns intrinsic value."""
    S = np.asarray(S, dtype=float)
    if T <= 0 or sigma <= 0:
        fwd_intr = S - K if kind == "call" else K - S
        return np.maximum(fwd_intr, 0.0)
    d1, d2 = _d1d2(S, K, T, r, sigma, q)
    dq, dr = math.exp(-q * T), math.exp(-r * T)
    if kind == "call":
        return S * dq * norm_cdf(d1) - K * dr * norm_cdf(d2)
    if kind == "put":
        return K * dr * norm_cdf(-d2) - S * dq * norm_cdf(-d1)
    raise ValueError(kind)


def bs_delta(S, K, T, r, sigma, q=0.0, kind="call"):
    d1, _ = _d1d2(S, K, T, r, sigma, q)
    dq = math.exp(-q * T)
    return dq * norm_cdf(d1) if kind == "call" else dq * (norm_cdf(d1) - 1.0)


def bs_vega(S, K, T, r, sigma, q=0.0):
    d1, _ = _d1d2(S, K, T, r, sigma, q)
    return np.asarray(S) * math.exp(-q * T) * norm_pdf(d1) * math.sqrt(T)


def bs_implied_vol(price, S, K, T, r, q=0.0, kind="call", lo=1e-4, hi=5.0) -> float:
    """Black-Scholes implied volatility of ``price`` by bisection (``nan`` if outside bounds)."""
    f = lambda v: float(bs_price(S, K, T, r, v, q, kind)) - price  # noqa: E731
    if f(lo) > 0 or f(hi) < 0:
        return float("nan")
    for _ in range(100):
        mid = 0.5 * (lo + hi)
        if f(mid) < 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def bs_theta_per_day(S, K, T, r, sigma, q=0.0, kind="call"):
    """Calendar-day theta by finite difference (price change over one day, other inputs fixed)."""
    dt = 1.0 / 365.0
    return float(bs_price(S, K, max(T - dt, 0.0), r, sigma, q, kind) - bs_price(S, K, T, r, sigma, q, kind))


# --------------------------------------------------------------------------- valuation


def dcf_value_multiple(g: float, r: float, years: int = 10, g_term: float = 0.025) -> float:
    """Value / current FCF when FCF grows at ``g`` for ``years`` then ``g_term`` forever."""
    if r <= g_term:
        raise ValueError("discount rate must exceed terminal growth")
    pv, f = 0.0, 1.0
    for t in range(1, years + 1):
        f *= 1.0 + g
        pv += f / (1.0 + r) ** t
    term = f * (1.0 + g_term) / (r - g_term) / (1.0 + r) ** years
    return pv + term


def reverse_dcf_growth(multiple: float, r: float, years: int = 10, g_term: float = 0.025) -> float:
    """Constant ``years``-year FCF growth that a price/FCF ``multiple`` implies (bisection)."""
    lo, hi = -0.5, 1.5
    if dcf_value_multiple(lo, r, years, g_term) > multiple:
        return lo
    for _ in range(200):
        mid = 0.5 * (lo + hi)
        if dcf_value_multiple(mid, r, years, g_term) < multiple:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------- thesis world


@dataclass(frozen=True)
class ThesisWorld:
    """A differentiated forecast as a price process.

    log S_t = log S_0 + (mu - sigma^2/2) t + sigma W_t + J * 1{t >= tau}

    ``J`` is the re-rating when the market learns the outcome: ``jump_right`` with probability
    ``p_right`` (our thesis), else ``jump_wrong``. ``tau`` ~ Uniform(``tau_lo``, ``tau_hi``)
    years. ``mu`` is the market's expected return (physical). The market-consistent case has
    ``p_right * e^{jump_right} + (1 - p_right) * e^{jump_wrong} = 1`` under the market's own
    probability; a differentiated view is a different ``p_right``.
    """

    p_right: float = 0.6
    jump_right: float = math.log(1.35)
    jump_wrong: float = math.log(0.75)
    tau_lo: float = 0.25
    tau_hi: float = 1.0
    sigma: float = 0.35
    mu: float = 0.08
    r: float = 0.04
    etf_weight: float = 0.06  # stock's weight in its sector ETF
    etf_sigma: float = 0.22
    etf_mu: float = 0.08

    def market_p(self) -> float:
        """The p at which the jump has zero expected value (what the price already 'expects')."""
        a, b = math.exp(self.jump_right), math.exp(self.jump_wrong)
        return (1.0 - b) / (a - b)


def fair_implied_vol(w: ThesisWorld, T: float) -> float:
    """Variance-matched vol: the total vol of log S_T when the jump is priced at the market's own
    probability (``market_p``): diffusion variance plus jump variance times P(catalyst before T).

    This is one number for all strikes. Because the jump is not lognormal, Black-Scholes at this
    vol is not the model price: it is close at the money but misprices other strikes (it slightly
    underprices the 120 call in the 0.25-0.75 window). ``model_fair_iv`` gives the model's own
    price per strike and is what the revision-2 sweep uses as "fair"."""
    pm = w.market_p()
    m1 = pm * w.jump_right + (1 - pm) * w.jump_wrong
    m2 = pm * w.jump_right**2 + (1 - pm) * w.jump_wrong**2
    p_hit = min(max((T - w.tau_lo) / (w.tau_hi - w.tau_lo), 0.0), 1.0)
    var_j = p_hit * m2 - (p_hit * m1) ** 2
    return math.sqrt(w.sigma**2 + var_j / T)


def model_option_price(
    w: ThesisWorld,
    T: float,
    K: float,
    kind: str = "call",
    S0: float = 100.0,
    n: int = 1_000_000,
    seed: int = 11,
) -> tuple[float, float]:
    """Risk-neutral price of a European option in the thesis world, by Monte Carlo.

    The pricing measure keeps the jump at the market's own probability (``market_p``, where the
    jump has zero expected value) and sets the diffusion drift to ``r``, so S_t e^{-rt} is a
    martingale. This is the model-consistent "fair" price; ``fair_implied_vol`` only matches the
    variance of log S_T and misprices strikes away from the money (review finding, 2026-12-29).
    Returns (price, Monte Carlo standard error).
    """
    q = replace(w, p_right=w.market_p(), mu=w.r)
    s, _, _, _ = simulate_world(q, T, n, np.random.default_rng(seed))
    ST = S0 * s
    pay = np.maximum(ST - K, 0.0) if kind == "call" else np.maximum(K - ST, 0.0)
    disc = math.exp(-w.r * T)
    return float(disc * pay.mean()), float(disc * pay.std() / math.sqrt(n))


def model_fair_iv(w: ThesisWorld, T: float, K: float, kind: str = "call", S0: float = 100.0, **kw) -> float:
    """Black-Scholes implied vol of ``model_option_price`` at strike ``K`` (the model's smile)."""
    price, _ = model_option_price(w, T, K, kind, S0, **kw)
    return bs_implied_vol(price, S0, K, T, w.r, 0.0, kind)


def simulate_world(w: ThesisWorld, T: float, n: int, rng: np.random.Generator):
    """Terminal stock and ETF price ratios (S_T/S_0) at horizon ``T`` plus diagnostics."""
    z = rng.standard_normal(n)
    z_etf = rng.standard_normal(n)
    right = rng.random(n) < w.p_right
    tau = rng.uniform(w.tau_lo, w.tau_hi, n)
    hit = tau <= T
    jump = np.where(right, w.jump_right, w.jump_wrong) * hit
    corr = 0.6  # stock vs ETF diffusion correlation
    z_e = corr * z + math.sqrt(1 - corr * corr) * z_etf
    log_s = (w.mu - 0.5 * w.sigma**2) * T + w.sigma * math.sqrt(T) * z + jump
    # the ETF sees the stock's jump only through the stock's weight
    etf_jump = np.log1p(w.etf_weight * (np.exp(jump) - 1.0))
    log_e = (w.etf_mu - 0.5 * w.etf_sigma**2) * T + w.etf_sigma * math.sqrt(T) * z_e + etf_jump
    return np.exp(log_s), np.exp(log_e), right, hit


@dataclass(frozen=True)
class Costs:
    option_half_spread_pct: float = 0.03  # of premium, per side
    stock_half_spread_bp: float = 2.0
    commission_per_contract: float = 0.65
    contract_mult: int = 100


@dataclass
class InstrumentResult:
    name: str
    mean_ret: float
    median_ret: float
    p_loss: float
    p_lose_90pct: float
    cvar5: float
    mean_log_account: float
    cost_pct: float
    extra: dict = field(default_factory=dict)


RISK_BUDGET_CVAR = 0.01  # account loss allowed in the position's worst 5% of outcomes


def _summ(name, ret, alloc, cost_pct, extra=None):
    """Summary of position returns ``ret`` (per $ committed) when ``alloc`` of the account is
    committed and the rest earns nothing extra (excess-of-cash framing).

    ``extra['risk_budget_alloc']`` sizes the position so that its 5% CVaR costs the account
    ``RISK_BUDGET_CVAR``; ``extra['mean_log_account_risk_budget']`` is the account's expected log
    growth at that size. This compares instruments at equal tail risk, not equal dollars."""
    ret = np.asarray(ret)
    q5 = np.quantile(ret, 0.05)
    acct = np.maximum(1.0 + alloc * ret, 1e-12)
    cv = float(ret[ret <= q5].mean())
    extra = dict(extra or {})
    if cv < 0:
        a_rb = min(1.0, RISK_BUDGET_CVAR / abs(cv))
        extra["risk_budget_alloc"] = a_rb
        extra["mean_log_account_risk_budget"] = float(np.log(np.maximum(1.0 + a_rb * ret, 1e-12)).mean())
    else:
        extra["risk_budget_alloc"] = None
        extra["mean_log_account_risk_budget"] = None
    return InstrumentResult(
        name=name,
        mean_ret=float(ret.mean()),
        median_ret=float(np.median(ret)),
        p_loss=float((ret < 0).mean()),
        p_lose_90pct=float((ret <= -0.9).mean()),
        cvar5=cv,
        mean_log_account=float(np.log(acct).mean()),
        cost_pct=float(cost_pct),
        extra=extra,
    )


def evaluate_instruments(
    w: ThesisWorld,
    T: float,
    implied_vol: float | Callable[[float, str], float],
    costs: Costs = Costs(),
    alloc: float = 0.05,
    n: int = 200_000,
    seed: int = 20261229,
    S0: float = 100.0,
    paths: dict | None = None,
):
    """Return per-instrument results for one world, all held to ``T`` (option expiry).

    Returns are per dollar committed, in excess of the cash rate over ``T`` (so cash = 0).
    Option premium is the Black-Scholes price at ``implied_vol`` plus a half-spread and a
    commission on entry. ``implied_vol`` is one number for every strike, or a function
    ``(strike, kind) -> vol`` (for example the model's own smile from ``model_fair_iv``).
    At expiry an option that is worthless costs nothing more; one with value is closed at
    intrinsic value less the half-spread and the commission (so a long option does pay an exit
    spread when it finishes in the money). ``alloc`` = share of the account committed, used for
    the account-level log growth.

    ``paths`` (revision 4, optional): if a dict is passed, it is filled with, per instrument,
    ``{"ret": per-path return array, "unit_cost": dollars for one tradable unit}``. A unit is one
    share for the stock (price ``S0``) and the ETF (price taken as 100), and one contract
    (``costs.contract_mult`` shares) for every option position, including the 100 shares held
    with a protective put or collar. Results returned are unchanged by this argument.
    """
    vol_at = implied_vol if callable(implied_vol) else (lambda K, kind: implied_vol)
    rng = np.random.default_rng(seed)
    s_ratio, e_ratio, right, hit = simulate_world(w, T, n, rng)
    ST = S0 * s_ratio
    cash_growth = math.exp(w.r * T)
    hs = costs.option_half_spread_pct
    sb = costs.stock_half_spread_bp / 1e4
    comm = costs.commission_per_contract / costs.contract_mult  # per share of underlying
    mult = costs.contract_mult
    out = {}

    def keep(name, ret, unit_cost):
        if paths is not None:
            paths[name] = {"ret": ret, "unit_cost": float(unit_cost)}
        return ret

    def stock_ret():
        return (ST * (1 - sb)) / (S0 * (1 + sb)) - cash_growth

    out["stock"] = _summ("stock", keep("stock", stock_ret(), S0 * (1 + sb)), alloc, 2 * sb)
    out["sector_etf"] = _summ(
        "sector_etf",
        keep("sector_etf", e_ratio * (1 - sb) / (1 + sb) - cash_growth, 100.0 * (1 + sb)),
        alloc,
        2 * sb,
    )

    def opt_buy(K, kind):
        prem_mid = float(bs_price(S0, K, T, w.r, vol_at(K, kind), 0.0, kind))
        paid = prem_mid * (1 + hs) + comm
        payoff = np.maximum(ST - K, 0.0) if kind == "call" else np.maximum(K - ST, 0.0)
        recv = np.where(payoff > 0, payoff * (1 - hs) - comm, 0.0)
        return recv / paid - cash_growth, prem_mid, paid

    for label, K in (("call_atm", S0), ("call_otm_120", 1.2 * S0)):
        ret, mid, paid = opt_buy(K, "call")
        delta = float(bs_delta(S0, K, T, w.r, vol_at(K, "call")))
        out[label] = _summ(
            label,
            keep(label, ret, paid * mult),
            alloc,
            (paid - mid) / paid,
            {"premium_pct_spot": mid / S0, "delta": delta, "p_expire_worthless": float((ST <= K).mean())},
        )

    # call spread S0 / 1.3 S0
    k1, k2 = S0, 1.3 * S0
    c1 = float(bs_price(S0, k1, T, w.r, vol_at(k1, "call")))
    c2 = float(bs_price(S0, k2, T, w.r, vol_at(k2, "call")))
    paid = c1 * (1 + hs) - c2 * (1 - hs) + 2 * comm
    pay = np.clip(ST - k1, 0, k2 - k1)
    recv = np.where(pay > 0, pay - hs * (np.maximum(ST - k1, 0) + np.maximum(ST - k2, 0)) - 2 * comm, 0.0)
    recv = np.maximum(recv, 0.0)
    out["call_spread_100_130"] = _summ(
        "call_spread_100_130",
        keep("call_spread_100_130", recv / paid - cash_growth, paid * mult),
        alloc,
        (paid - (c1 - c2)) / paid,
        {"net_debit_pct_spot": (c1 - c2) / S0},
    )

    # protective put: stock + 90 put
    kp = 0.9 * S0
    p_mid = float(bs_price(S0, kp, T, w.r, vol_at(kp, "put"), 0.0, "put"))
    cost0 = S0 * (1 + sb) + p_mid * (1 + hs) + comm
    put_pay = np.maximum(kp - ST, 0.0)
    val = ST * (1 - sb) + np.where(put_pay > 0, put_pay * (1 - hs) - comm, 0.0)
    out["protective_put_90"] = _summ(
        "protective_put_90",
        keep("protective_put_90", val / cost0 - cash_growth, cost0 * mult),
        alloc,
        (cost0 - S0 - p_mid) / cost0,
        {"put_pct_spot": p_mid / S0},
    )

    # collar: stock + 90 put - 120 call
    kc = 1.2 * S0
    c_mid = float(bs_price(S0, kc, T, w.r, vol_at(kc, "call")))
    cost0 = S0 * (1 + sb) + p_mid * (1 + hs) - c_mid * (1 - hs) + 2 * comm
    call_owed = np.maximum(ST - kc, 0.0)
    val = ST * (1 - sb) + np.where(put_pay > 0, put_pay * (1 - hs), 0.0) - call_owed * (1 + hs)
    out["collar_90_120"] = _summ(
        "collar_90_120",
        keep("collar_90_120", val / cost0 - cash_growth, cost0 * mult),
        alloc,
        (cost0 - (S0 + p_mid - c_mid)) / cost0,
    )

    out["cash"] = _summ("cash", np.zeros(n), alloc, 0.0)
    diag = {
        "p_right": w.p_right,
        "market_p": w.market_p(),
        "p_catalyst_before_expiry": float(hit.mean()),
        "stock_up_share": float((s_ratio > cash_growth).mean()),
        "stock_up_given_right": float((s_ratio[right] > cash_growth).mean()),
    }
    # correct-forecast-but-losing: thesis right, stock above start at T, yet the ATM call lost
    ret_call, _, _ = opt_buy(S0, "call")
    mask = right & (ST > S0)
    diag["atm_call_loses_given_right_and_up"] = float((ret_call[mask] < 0).mean()) if mask.any() else None
    ret_otm, _, _ = opt_buy(1.2 * S0, "call")
    diag["otm_call_loses_given_right_and_up"] = float((ret_otm[mask] < 0).mean()) if mask.any() else None
    return out, diag


# --------------------------------------------------------------------------- events


def straddle_edge(
    implied_move: float,
    forecast_move: float,
    days_to_expiry: int = 3,
    base_vol: float = 0.0,
    half_spread_pct: float = 0.05,
    n: int = 400_000,
    seed: int = 1,
    tail_df: float | None = 4.0,
):
    """Expected return of a long ATM straddle bought just before one event, sold just after.

    Market convention: the *implied move* is the straddle price as a fraction of spot (about the
    expected absolute move). The straddle is priced so that its mid equals ``implied_move``.
    Our forecast is an expected absolute event move of ``forecast_move``, Student-t shaped
    (``tail_df``) or normal; ``forecast_move`` is the total absolute move to exit (the event plus
    ordinary drift), so ``base_vol`` (extra diffusion, default 0) is only for sensitivity checks.
    Entry pays and exit gives up ``half_spread_pct`` of value. Exit is at intrinsic (the remaining
    time value of a near-expiry option after the event is ignored, which slightly favours the seller).
    """
    rng = np.random.default_rng(seed)
    S0 = 100.0
    prem = implied_move * S0
    if tail_df:
        t = rng.standard_t(tail_df, n)
    else:
        t = rng.standard_normal(n)
    t = t / np.abs(t).mean()  # unit expected absolute move
    T = days_to_expiry / 365.0
    move = forecast_move * t + base_vol * math.sqrt(T) * rng.standard_normal(n)
    payoff = np.abs(S0 * move)
    ret = payoff * (1 - half_spread_pct) / (prem * (1 + half_spread_pct)) - 1.0
    return {
        "implied_move": implied_move,
        "forecast_abs_move": forecast_move,
        "mean_ret": float(ret.mean()),
        "median_ret": float(np.median(ret)),
        "p_loss": float((ret < 0).mean()),
        "p_lose_half": float((ret < -0.5).mean()),
    }


def straddle_breakeven_ratio(half_spread_pct: float, **kw) -> float:
    """Forecast/implied move ratio at which the straddle's expected return is zero (bisection)."""
    lo, hi = 0.5, 3.0
    for _ in range(40):
        mid = 0.5 * (lo + hi)
        r = straddle_edge(0.06, 0.06 * mid, half_spread_pct=half_spread_pct, n=120_000, **kw)["mean_ret"]
        if r < 0:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


# --------------------------------------------------------------------------- short premium tails


def jump_index_put_price(
    realized_vol: float = 0.15,
    jump_prob_month: float = 0.02,
    jump_mean: float = -0.15,
    jump_sd: float = 0.07,
    r: float = 0.04,
    moneyness: float = 1.0,
    n: int = 4_000_000,
    seed: int = 13,
) -> dict:
    """Model-consistent one-month put price in the ``short_put_tail`` index model.

    Same monthly return model with the drift set to ``r`` (risk-neutral under the model's own
    jump law). Returns the price, its Monte Carlo standard error, the Black-Scholes implied vol of
    that price and, for comparison, the variance-matched vol (which overprices an ATM put here).
    """
    rng = np.random.default_rng(seed)
    dt = 1.0 / 12.0
    lam_comp = jump_prob_month * (math.exp(jump_mean + 0.5 * jump_sd**2) - 1.0)
    z = rng.standard_normal(n)
    jumps = (rng.random(n) < jump_prob_month) * rng.normal(jump_mean, jump_sd, n)
    S = np.exp((r - 0.5 * realized_vol**2) * dt - lam_comp + realized_vol * math.sqrt(dt) * z + jumps)
    pay = np.maximum(moneyness - S, 0.0) * math.exp(-r * dt)
    price = float(pay.mean())
    var_matched = math.sqrt(realized_vol**2 + 12 * jump_prob_month * (jump_mean**2 + jump_sd**2))
    return {
        "price": price,
        "mc_se": float(pay.std() / math.sqrt(n)),
        "implied_vol": bs_implied_vol(price, 1.0, moneyness, dt, r, 0.0, "put"),
        "variance_matched_vol": var_matched,
        "price_at_variance_matched_vol": float(bs_price(1.0, moneyness, dt, r, var_matched, 0.0, "put")),
    }


def short_put_tail(
    months: int = 240,
    paths: int = 4000,
    implied_vol: float = 0.18,
    realized_vol: float = 0.15,
    jump_prob_month: float = 0.02,
    jump_mean: float = -0.15,
    jump_sd: float = 0.07,
    mu: float = 0.07,
    r: float = 0.04,
    moneyness: float = 1.0,
    half_spread_pct: float = 0.03,
    seed: int = 7,
):
    """Monthly cash-secured index put writing (collateral earns ``r``) versus holding the index.

    Index monthly log return: diffusion at ``realized_vol`` plus a Merton jump with monthly
    probability ``jump_prob_month``. The put is priced at ``implied_vol`` (Black-Scholes, no
    jump in pricing; the gap between implied and realized vol is the premium sold). Strike =
    ``moneyness`` x spot. Returns monthly-return arrays summarised.
    """
    rng = np.random.default_rng(seed)
    dt = 1.0 / 12.0
    lam_comp = jump_prob_month * (math.exp(jump_mean + 0.5 * jump_sd**2) - 1.0)
    z = rng.standard_normal((paths, months))
    jumps = (rng.random((paths, months)) < jump_prob_month) * rng.normal(jump_mean, jump_sd, (paths, months))
    log_r = (mu - 0.5 * realized_vol**2) * dt - lam_comp + realized_vol * math.sqrt(dt) * z + jumps
    gross = np.exp(log_r)
    K = moneyness
    prem = float(bs_price(1.0, K, dt, r, implied_vol, 0.0, "put")) * (1 - half_spread_pct)
    # collateral K at t0 earns r; seller keeps premium; pays max(K - S_T, 0)
    put_ret = (prem + K * (math.exp(r * dt) - 1.0) - np.maximum(K - gross, 0.0)) / K
    idx_ret = gross - 1.0

    def summ(x):
        flat = x.ravel()
        wealth = np.prod(1.0 + x, axis=1)
        cagr = wealth ** (1.0 / (months / 12.0)) - 1.0
        q1 = np.quantile(flat, 0.01)
        return {
            "win_rate_month": float((flat > 0).mean()),
            "mean_month": float(flat.mean()),
            "worst_month": float(flat.min()),
            "cvar1_month": float(flat[flat <= q1].mean()),
            "median_cagr": float(np.median(cagr)),
            "p_cagr_below_cash": float((cagr < math.exp(r) - 1).mean()),
            "skew_month": float(((flat - flat.mean()) ** 3).mean() / flat.std() ** 3),
        }

    delta = float(-bs_delta(1.0, K, dt, r, implied_vol, 0.0, "put"))
    # beta-matched index: hold `delta` in the index, rest cash
    matched = delta * idx_ret + (1 - delta) * (math.exp(r * dt) - 1.0)
    return {
        "inputs": {
            "implied_vol": implied_vol,
            "realized_vol": realized_vol,
            "jump_prob_month": jump_prob_month,
            "jump_mean": jump_mean,
            "moneyness": moneyness,
            "half_spread_pct": half_spread_pct,
        },
        "premium_pct_notional": prem / K,
        "put_delta": delta,
        "short_put": summ(put_ret),
        "index_full": summ(idx_ret),
        "index_delta_matched": summ(matched),
    }
