"""Multi-sleeve portfolio accounting (Phase 3, M1).

One rebalance turns ``PortfolioTargets`` into trades. Several sleeves may trade the same
asset; their orders are **netted**: only the net quantity goes to the market, the rest is
crossed between sleeves at an internal transfer price. Each sleeve keeps a virtual book
(cash and shares); the portfolio keeps an independent external book that changes only
through market fills, costs and cash interest. ``check_invariants`` compares the two.

Conventions (shared with ``pts.backtest.simulator`` where they overlap):

- Decisions use data up to the close of day t; fills happen at the next session's open
  (or close). The fill price of the day is also the **internal transfer price**, so a
  cross moves value between sleeves without creating profit or loss.
- Execution uses realized money only (revised 2026-12-23): fills are planned first,
  crosses and market capacity included; each sleeve's cash after those fills must be
  fundable from residual cash and from other sleeves' cash above target, else its buys
  are scaled down and the plan is rebuilt. Cash moves between sleeves only after the
  fills. No purchase is funded by a sale that did not fill. See ``rebalance``.
- External transaction costs are charged once, to the sleeves on the net side of each
  asset, in proportion to their share of the external quantity. Crosses cost nothing.
- The no-trade band applies per sleeve, on sleeve weights.
- Positions without a valid fill price are not traded. For sizing they are valued at
  ``ref_marks`` when given (the engine passes the last valid close within its stale
  limit), else at 0 as in the legacy simulator.
- Optional ``participation``: the external quantity per asset is capped at that fraction
  of the trailing average daily dollar volume; unknown or zero ADV means zero capacity
  (no external trade). The unfilled part is not carried over;
  the sleeves on the net side simply hold fewer (buy) or more (sell) shares, and the
  shortfall is recorded. Optional ``round_shares`` truncates sleeve deltas and external
  quantities toward zero to whole shares.
- A sleeve trade smaller than ``dust`` x the sleeve's capital is skipped. This removes the
  1e-12-sized trades that the buy-scaling safety factor would otherwise create when the
  same targets are repeated (the simulator does make those trades; they change equity by
  less than 1e-9 relative).
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field

import pandas as pd

from pts.backtest.costs import CostModel
from pts.portfolio.types import CASH, PortfolioState, PortfolioTargets, SleeveState, Tolerances

_EPS = 1e-12


class AccountingError(AssertionError):
    """An accounting invariant failed."""


@dataclass
class ExternalBook:
    """What the broker would see: one cash balance and one position per asset."""

    cash: float
    shares: dict[str, float] = field(default_factory=dict)


@dataclass
class StepReport:
    session: pd.Timestamp
    fills: list[dict] = field(default_factory=list)  # external fills (simulator columns)
    crosses: list[dict] = field(default_factory=list)  # internal transfers of shares
    transfers: list[dict] = field(default_factory=list)  # cash moved between accounts
    sleeve_costs: dict[str, float] = field(default_factory=dict)
    shortfalls: list[dict] = field(default_factory=list)  # unfilled quantity, with reason
    residual: list[dict] = field(default_factory=list)  # sleeve weights left off target
    notes: list[str] = field(default_factory=list)

    @property
    def external_cost(self) -> float:
        return float(sum(f["cost"] for f in self.fills))


def _valid(p: float | None) -> bool:
    return p is not None and math.isfinite(p) and p > 0


def _unit_cost(cm: CostModel, a: str, qty: float, px: float, is_sell: bool, dvol: float, adv: float) -> float:
    """Cost per share when trading ``qty`` shares (0 if qty is 0)."""
    if qty <= _EPS:
        return 0.0
    return cm.cost(a, qty * px, px, is_sell=is_sell, daily_vol=dvol, adv_dollars=adv) / qty


def _trunc(x: float) -> float:
    return float(math.trunc(x))


def _split(total: float, wants: Mapping[str, float], whole: bool) -> dict[str, float]:
    """Split ``total`` over ``wants`` pro rata (each part <= its want).

    With ``whole`` the parts are whole shares: floors first, then the remaining shares go
    to the largest fractional parts (ties broken by sleeve name), so the parts still sum
    to ``total`` when ``total`` is whole.
    """
    W = sum(wants.values())
    if W <= _EPS or total <= _EPS:
        return dict.fromkeys(wants, 0.0)
    raw = {s: total * q / W for s, q in wants.items()}
    if not whole:
        return raw
    out = {s: math.floor(v + 1e-9) for s, v in raw.items()}
    left = round(total - sum(out.values()))
    for s in sorted(raw, key=lambda s: (-(raw[s] - out[s]), s))[: max(left, 0)]:
        out[s] += 1
    return {s: float(v) for s, v in out.items()}


@dataclass
class _Plan:
    """The fills one feasibility pass would produce; nothing is applied yet."""

    sell_fill: dict[str, dict[str, float]]  # sleeve -> asset -> shares sold
    buy_fill: dict[str, dict[str, float]]  # sleeve -> asset -> shares bought
    ext: dict[str, tuple[str, float, float]]  # asset -> (side, shares, cost)
    sleeve_cost: dict[str, float]
    crossed: dict[str, float]
    sides: dict[str, tuple[list[str], list[str]]]  # asset -> (sellers, buyers)
    cash_post: dict[str, float]  # sleeve cash after the fills, before settlement
    buy_spend: dict[str, float]  # notional + cost of each sleeve's buys
    held_post: dict[str, float]  # sleeve holdings value after the fills
    market_short: list[dict]  # per sleeve and asset: quantity the market could not take


def rebalance(
    state: PortfolioState,
    book: ExternalBook,
    targets: PortfolioTargets,
    px: Mapping[str, float],
    *,
    session: pd.Timestamp,
    cost_model: CostModel,
    daily_vol: Mapping[str, float] | None = None,
    adv: Mapping[str, float] | None = None,
    band: float = 0.0,
    participation: float | None = None,
    round_shares: bool = False,
    assets: list[str] | None = None,
    dust: float = 1e-9,
    ref_marks: Mapping[str, float] | None = None,
    max_passes: int = 60,
) -> StepReport:
    """Apply ``targets`` at fill prices ``px``; mutate ``state`` and ``book`` in place.

    Execution sequence (revised 2026-12-23 after the partial-fill review):

    1. Size. Each listed sleeve gets capital ``budget x equity`` (scaled down if unchanged
       sleeves hold more than their share). Desired share changes come from that capital.
       No cash moves yet.
    2. Plan fills. Per asset, sells and buys across sleeves are crossed internally; only
       the net goes to the market, capped by ``participation`` x ADV (zero capacity when ADV
       is unknown or not positive). The side that goes to the market is filled pro rata.
    3. Check cash with realized quantities only. Each sleeve's cash after the planned fills
       (own cash + proceeds actually filled - purchases - its share of costs) must be
       fundable from residual cash and from other sleeves' cash above their target. If
       not, the short sleeves' buys are scaled down and the plan is rebuilt (fewer buys can
       mean fewer crosses and so fewer realized sells for others; the loop repeats). After
       ``max_passes`` a sleeve still short buys nothing, and if a cost larger than its sale
       proceeds still leaves it short (minimum commission), its external sells are dropped
       too. A sleeve with no orders keeps its cash, so the loop always ends feasible.
    4. Apply the final plan to the sleeve books and the external book.
    5. Settle cash with realized money only: fund any sleeve below zero (residual cash
       first, then other sleeves' cash above target, pro rata), return each sleeve's cash
       above its target cash (``capital - holdings``) to residual cash, then top up sleeves
       below their target cash from residual cash.

    ``ref_marks`` values positions that cannot trade this session (no valid fill price);
    without it they count as 0 for sizing, as in the legacy simulator.

    Unfilled quantities are recorded in ``StepReport.shortfalls`` with a reason
    (``participation``, ``adv_unavailable``, ``cash``, ``cost_exceeds_proceeds``,
    ``no_execution_price``). Sleeve weights left away from their targets because of those
    shortfalls are recorded in ``StepReport.residual``.
    """
    rep = StepReport(session=session)
    assets = list(assets) if assets is not None else sorted(set(px) | set(book.shares))
    dvol = {}
    for a in assets:
        v = float((daily_vol or {}).get(a, 0.0) or 0.0)
        dvol[a] = v if math.isfinite(v) else 0.0
    advd = {a: float((adv or {}).get(a, float("nan"))) for a in assets}
    valid = {a: _valid(px.get(a)) for a in assets}
    p = {a: (float(px[a]) if valid[a] else 0.0) for a in assets}
    refm = {}
    for a in assets:
        if valid[a]:
            refm[a] = p[a]
        elif ref_marks is not None and _valid(ref_marks.get(a)):
            refm[a] = float(ref_marks[a])
        else:
            refm[a] = 0.0

    for s in targets.budgets:
        state.sleeves.setdefault(s, SleeveState())
    present = sorted(targets.budgets)
    absent = sorted(set(state.sleeves) - set(present))

    def held(shares: Mapping[str, float]) -> float:
        return sum(q * refm.get(a, 0.0) for a, q in shares.items())

    equity = state.cash + sum(held(st.shares) for st in state.sleeves.values())
    absent_eq = sum(state.sleeves[s].cash + held(state.sleeves[s].shares) for s in absent)
    feas_tol = 1e-12 * max(1.0, abs(equity))

    # 1) sizing capital (no cash moves)
    cap = {s: max(0.0, targets.budgets[s] * equity) for s in present}
    room = max(0.0, equity - absent_eq)
    if sum(cap.values()) > room + 1e-9 * max(1.0, equity):
        k = room / sum(cap.values())
        rep.notes.append(f"budgets scaled by {k:.6f}: unchanged sleeves hold more than their share")
        cap = {s: c * k for s, c in cap.items()}

    desired: dict[str, dict[str, float]] = {}
    for s in present:
        st = state.sleeves[s]
        tw = targets.sleeve_weights(s) if cap[s] > 0 else {}
        unknown = set(tw) - set(assets)
        if unknown:
            raise ValueError(f"sleeve {s}: targets for unknown assets {sorted(unknown)}")
        d: dict[str, float] = {}
        for a in assets:
            q = st.shares.get(a, 0.0)
            want_w = tw.get(a, 0.0)
            if not valid[a]:
                cur_w = q * refm[a] / cap[s] if cap[s] > 0 else 0.0
                moves = abs(want_w - cur_w) > max(band, 1e-9) if cap[s] > 0 else q > _EPS
                if moves and (q > _EPS or want_w > 0):
                    rep.shortfalls.append(
                        {
                            "sleeve": s,
                            "symbol": a,
                            "side": "sell" if want_w < cur_w else "buy",
                            "wanted": float("nan"),
                            "filled": 0.0,
                            "reason": "no_execution_price",
                        }
                    )
                continue
            cur_w = q * p[a] / cap[s] if cap[s] > 0 else 0.0
            if cap[s] > 0 and abs(want_w - cur_w) <= band:
                continue
            x = (want_w * cap[s] / p[a]) - q if cap[s] > 0 else -q
            x = max(x, -q)  # never sell more than held (long-only)
            if round_shares:
                x = _trunc(x)
            if abs(x) > _EPS and abs(x) * p[a] > dust * max(cap[s], 1.0):
                d[a] = x
        desired[s] = d

    # market capacity per asset in shares (None = unlimited)
    capq: dict[str, float | None] = {}
    no_adv = {a: not (math.isfinite(advd[a]) and advd[a] > 0) for a in assets}
    for a in assets:
        if participation is None or not valid[a]:
            capq[a] = None
        elif no_adv[a]:
            capq[a] = 0.0
        else:
            c = participation * advd[a] / p[a]
            capq[a] = _trunc(c) if round_shares else c

    def plan(lam: Mapping[str, float], no_sell: set[str]) -> _Plan:
        sells = {
            s: ({} if s in no_sell else {a: -x for a, x in desired[s].items() if x < 0}) for s in present
        }
        buys: dict[str, dict[str, float]] = {}
        for s in present:
            b = {}
            for a, x in desired[s].items():
                if x > 0:
                    y = _trunc(x * lam[s]) if round_shares else x * lam[s]
                    if y > _EPS:
                        b[a] = y
            buys[s] = b
        sf: dict[str, dict[str, float]] = {s: {} for s in present}
        bf: dict[str, dict[str, float]] = {s: {} for s in present}
        ext: dict[str, tuple[str, float, float]] = {}
        scost = dict.fromkeys(present, 0.0)
        buy_cost = dict.fromkeys(present, 0.0)
        crossed: dict[str, float] = {}
        sides: dict[str, tuple[list[str], list[str]]] = {}
        short: list[dict] = []
        for a in assets:
            if not valid[a]:
                continue
            sellers = {s: v[a] for s, v in sells.items() if a in v}
            buyers = {s: v[a] for s, v in buys.items() if a in v}
            S, B = sum(sellers.values()), sum(buyers.values())
            if S <= _EPS and B <= _EPS:
                continue
            x = min(S, B)
            net = B - S
            if abs(net) <= 1e-9 * max(S, B):  # safety-factor dust: cross only, no market order
                net = 0.0
            want = abs(net)
            got = want if capq[a] is None else min(want, capq[a])
            if round_shares:
                got = _trunc(got)
            crossed[a] = x
            sides[a] = (sorted(sellers), sorted(buyers))
            if net > 0:
                for s, q in sellers.items():
                    sf[s][a] = q
                side, wants = "buy", buyers
                fills = _split(x + got, buyers, round_shares)
                for s, f in fills.items():
                    bf[s][a] = f
            elif net < 0:
                for s, q in buyers.items():
                    bf[s][a] = q
                side, wants = "sell", sellers
                fills = _split(x + got, sellers, round_shares)
                for s, f in fills.items():
                    sf[s][a] = f
            else:
                for s, f in _split(x, sellers, round_shares).items():
                    sf[s][a] = f
                for s, f in _split(x, buyers, round_shares).items():
                    bf[s][a] = f
                side, wants, fills, got = "none", {}, {}, 0.0
            for s, q in wants.items():
                if q - fills[s] > _EPS:
                    short.append(
                        {
                            "sleeve": s,
                            "symbol": a,
                            "side": side,
                            "wanted": q,
                            "filled": fills[s],
                            "reason": "adv_unavailable" if no_adv[a] else "participation",
                        }
                    )
            if got > _EPS:
                cost = cost_model.cost(
                    a, got * p[a], p[a], is_sell=side == "sell", daily_vol=dvol[a], adv_dollars=advd[a]
                )
                ext[a] = (side, got, cost)
                tot_fill = sum(fills.values())
                for s in wants:  # cost follows the shares each sleeve actually got
                    c = cost * fills[s] / tot_fill if tot_fill > 0 else cost / len(wants)
                    scost[s] += c
                    if side == "buy":
                        buy_cost[s] += c
        cash_post, spend, hpost = {}, {}, {}
        for s in present:
            st = state.sleeves[s]
            proceeds = sum(q * p[a] for a, q in sf[s].items())
            bought = sum(q * p[a] for a, q in bf[s].items())
            cash_post[s] = st.cash + proceeds - bought - scost[s]
            spend[s] = bought + buy_cost[s]
            sh = dict(st.shares)
            for a, q in sf[s].items():
                sh[a] = sh.get(a, 0.0) - q
            for a, q in bf[s].items():
                sh[a] = sh.get(a, 0.0) + q
            hpost[s] = held(sh)
        return _Plan(sf, bf, ext, scost, crossed, sides, cash_post, spend, hpost, short)

    def target_cash(pl: _Plan, s: str) -> float:
        return max(0.0, cap[s] - pl.held_post[s])

    # Buy scale per sleeve. Like the legacy simulator, every buy carries a (1 - 1e-12) safety
    # factor, and the first scaling uses min(1, available / need) with need = notional +
    # cost of the unscaled buys; with one sleeve this reproduces the simulator exactly.
    lam = dict.fromkeys(present, 1.0)
    no_sell: set[str] = set()
    cash_limited: set[str] = set()
    pl = plan(lam, no_sell)
    for k in range(max_passes + 2 * len(present) + 2):
        need = {s: -c for s, c in pl.cash_post.items() if c < -feas_tol}
        surplus = sum(max(0.0, c - target_cash(pl, s)) for s, c in pl.cash_post.items() if s not in need)
        fund = max(0.0, state.residual_cash) + surplus
        total = sum(need.values())
        short = bool(need) and total > fund
        if k > 0 and not short:
            break
        for s, n in need.items() if short else ():
            gap = n - fund * n / total
            cash_limited.add(s)
            if pl.buy_spend[s] > _EPS and k < max_passes:
                f = max(0.0, (pl.buy_spend[s] - gap) / pl.buy_spend[s])
                lam[s] *= f if k == 0 else f * (1.0 - 1e-9)
            elif pl.buy_spend[s] > _EPS:
                lam[s] = 0.0
            else:
                no_sell.add(s)
        if k == 0:
            lam = {s: v * (1.0 - 1e-12) for s, v in lam.items()}
        pl = plan(lam, no_sell)
    else:
        raise AccountingError(f"{session.date()}: execution plan did not reach a feasible state")

    for s in present:
        if s in cash_limited and s not in no_sell:
            rep.notes.append(f"sleeve {s}: buys scaled to {lam[s]:.6f} by realized cash")
            for a, x in desired[s].items():
                got = pl.buy_fill[s].get(a, 0.0)
                if x > 0 and x - got > 1e-9 * max(1.0, x):
                    rep.shortfalls.append(
                        {
                            "sleeve": s,
                            "symbol": a,
                            "side": "buy",
                            "wanted": x,
                            "filled": got,
                            "reason": "cash",
                        }
                    )
        if s in no_sell:
            rep.notes.append(f"sleeve {s}: no buys, external sells dropped (costs exceed proceeds)")
            for a, x in desired[s].items():
                if x < 0:
                    rep.shortfalls.append(
                        {
                            "sleeve": s,
                            "symbol": a,
                            "side": "sell",
                            "wanted": -x,
                            "filled": pl.sell_fill[s].get(a, 0.0),
                            "reason": "cost_exceeds_proceeds",
                        }
                    )
    rep.shortfalls.extend(pl.market_short)

    # 4) apply the plan (fills listed sells first, then buys, in asset order)
    for want_side in ("sell", "buy"):
        for a in assets:
            if a in pl.ext and pl.ext[a][0] == want_side:
                side, q, cost = pl.ext[a]
                signed = -q if side == "sell" else q
                book.cash -= signed * p[a] + cost
                book.shares[a] = book.shares.get(a, 0.0) + signed
                rep.fills.append(
                    {
                        "session": session,
                        "symbol": a,
                        "side": side,
                        "shares": q,
                        "price": p[a],
                        "notional": q * p[a],
                        "cost": cost,
                    }
                )
    for a in assets:
        if pl.crossed.get(a, 0.0) > _EPS:
            sellers, buyers = pl.sides[a]
            rep.crosses.append(
                {"symbol": a, "shares": pl.crossed[a], "price": p[a], "sellers": sellers, "buyers": buyers}
            )
    for s in present:
        st = state.sleeves[s]
        for a, q in pl.sell_fill[s].items():
            st.shares[a] = st.shares.get(a, 0.0) - q
            st.cash += q * p[a]
        for a, q in pl.buy_fill[s].items():
            st.shares[a] = st.shares.get(a, 0.0) + q
            st.cash -= q * p[a]
        st.cash -= pl.sleeve_cost[s]
        if pl.sleeve_cost[s]:
            rep.sleeve_costs[s] = pl.sleeve_cost[s]
        for a in list(st.shares):
            if abs(st.shares[a]) <= _EPS:
                st.shares[a] = 0.0

    # 5) settle cash with realized money only
    def move(src: str, dst: str, amt: float, reason: str) -> None:
        if amt <= 0:
            return
        if src == CASH:
            state.residual_cash -= amt
        else:
            state.sleeves[src].cash -= amt
        if dst == CASH:
            state.residual_cash += amt
        else:
            state.sleeves[dst].cash += amt
        rep.transfers.append({"from": src, "to": dst, "amount": amt, "reason": reason})

    tc = {s: target_cash(pl, s) for s in present}
    for s in present:  # a) deficits: residual first, then other sleeves above target
        st = state.sleeves[s]
        if st.cash >= 0:
            continue
        move(CASH, s, min(-st.cash, max(0.0, state.residual_cash)), "deficit")
        if st.cash < 0:
            donors = {d: max(0.0, state.sleeves[d].cash - tc[d]) for d in present if d != s}
            tot = sum(donors.values())
            gap = -st.cash
            for d, v in donors.items():
                if tot > 0:
                    move(d, s, min(v, gap * v / tot), "deficit")
    for s in present:  # b) cash above target goes back to residual
        excess = state.sleeves[s].cash - tc[s]
        if excess > 0:
            move(s, CASH, excess, "budget")
    want = {s: tc[s] - state.sleeves[s].cash for s in present if tc[s] - state.sleeves[s].cash > 0}
    avail = max(0.0, state.residual_cash)
    tot = sum(want.values())
    for s, w in want.items():  # c) top up from residual, pro rata when short
        move(CASH, s, w if tot <= avail else avail * w / tot, "budget")
    if tot > avail + 1e-9 * max(1.0, equity):
        rep.notes.append(
            f"sleeves below target cash by {tot - avail:.2f}: residual cash is short "
            "(restricted sales left other sleeves overweight)"
        )

    # residual exposure left by recorded shortfalls
    flagged = {(r.get("sleeve"), r["symbol"]) for r in rep.shortfalls}
    for s in present:
        if cap[s] <= 0:
            tw: dict[str, float] = {}
        else:
            tw = targets.sleeve_weights(s)
        st = state.sleeves[s]
        for a in sorted(set(tw) | {a for a, q in st.shares.items() if q > _EPS}):
            if (s, a) not in flagged:
                continue
            value = st.shares.get(a, 0.0) * refm.get(a, 0.0)
            act = value / cap[s] if cap[s] > 0 else float("inf") if value > 0 else 0.0
            if abs(act - tw.get(a, 0.0)) > max(band, 1e-6):
                rep.residual.append(
                    {"sleeve": s, "symbol": a, "target": tw.get(a, 0.0), "actual": act, "value": value}
                )
    return rep


def accrue_interest(state: PortfolioState, book: ExternalBook, rate: float) -> None:
    """Idle cash in every account earns ``rate`` (simple, for one day)."""
    if not rate:
        return
    state.residual_cash *= 1.0 + rate
    for st in state.sleeves.values():
        st.cash *= 1.0 + rate
    book.cash *= 1.0 + rate


def check_invariants(
    state: PortfolioState,
    book: ExternalBook,
    marks: Mapping[str, float],
    *,
    cost_charged: float = 0.0,
    cost_allocated: float = 0.0,
    tol: Tolerances | None = None,
) -> list[str]:
    """Return a list of violated invariants (empty when everything reconciles).

    ``marks`` are the prices used to value positions (unpriced assets count as zero, as in
    the simulator's close-of-day equity).
    """
    tol = tol or Tolerances()
    problems: list[str] = []

    def m(a: str) -> float:
        v = marks.get(a)
        return float(v) if _valid(v) else 0.0

    eq_ext = book.cash + sum(q * m(a) for a, q in book.shares.items())
    t_money = tol.money(eq_ext)
    pos = state.positions()
    for a in sorted(set(pos) | set(book.shares)):
        if abs(pos.get(a, 0.0) - book.shares.get(a, 0.0)) > tol.shares * max(
            1.0, abs(book.shares.get(a, 0.0))
        ):
            problems.append(
                f"sleeve shares of {a} sum to {pos.get(a, 0.0):.12g}, book has {book.shares.get(a, 0.0):.12g}"
            )
    if abs(state.cash - book.cash) > t_money:
        problems.append(f"sleeve + residual cash {state.cash:.10g} != book cash {book.cash:.10g}")
    eq_sleeves = state.residual_cash + sum(
        st.value({a: m(a) for a in st.shares}) for st in state.sleeves.values()
    )
    if abs(eq_sleeves - eq_ext) > t_money:
        problems.append(f"sum of sleeve equity {eq_sleeves:.10g} != portfolio equity {eq_ext:.10g}")
    if abs(cost_charged - cost_allocated) > t_money:
        problems.append(f"costs charged {cost_charged:.10g} != costs allocated {cost_allocated:.10g}")
    if state.residual_cash < -t_money:
        problems.append(f"residual cash negative: {state.residual_cash:.10g}")
    if book.cash < -t_money:
        problems.append(f"portfolio cash negative: {book.cash:.10g}")
    for s, st in sorted(state.sleeves.items()):
        if st.cash < -t_money:
            problems.append(f"sleeve {s} cash negative: {st.cash:.10g}")
        for a, q in st.shares.items():
            if q < -tol.shares * max(1.0, abs(q)):
                problems.append(f"sleeve {s} short {a}: {q:.12g}")
    return problems
