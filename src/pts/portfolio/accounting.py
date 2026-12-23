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
- Sells before buys. Buys are scaled per sleeve so that no sleeve's cash goes negative.
  Each sleeve's scaling uses an upper bound on the costs it can be charged (cost per unit
  is evaluated at the gross quantity bought or sold in that asset across all sleeves, which
  is at least the net external quantity). With one sleeve this reproduces the simulator's
  buy scaling exactly.
- External transaction costs are charged once, to the sleeves on the net side of each
  asset, in proportion to their share of the external quantity. Crosses cost nothing.
- The no-trade band applies per sleeve, on sleeve weights.
- Positions without a valid fill price are not traded and are left out of the equity used
  for sizing (the simulator does the same).
- Optional ``participation``: the external quantity per asset is capped at that fraction
  of the trailing average daily dollar volume. The unfilled part is not carried over;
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
    shortfalls: list[dict] = field(default_factory=list)  # unfilled external quantity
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


def _scale_buys(state, present, delta, ub_sell, ub_buy, p, round_shares, rep):
    avail, need = {}, {}
    for s in present:
        d = delta[s]
        proceeds = sum(-x * (p[a] - ub_sell[a]) for a, x in d.items() if x < 0)
        avail[s] = state.sleeves[s].cash + proceeds
        need[s] = sum(x * (p[a] + ub_buy[a]) for a, x in d.items() if x > 0)
    deficit = {s: -v for s, v in avail.items() if v < 0}
    reserve_from: dict[str, float] = {}
    if deficit:
        short = sum(deficit.values())
        from_res = min(short, max(0.0, state.residual_cash))
        reserve_from[CASH] = from_res
        left = short - from_res
        donors = {s: v for s, v in avail.items() if v > 0}
        tot = sum(donors.values())
        if left > 0 and tot > 0:
            take = min(left, tot)
            for s, v in donors.items():
                reserve_from[s] = take * v / tot
                avail[s] -= reserve_from[s]
        if left > tot + 1e-9:
            rep.notes.append("sleeve deficit exceeds available cash; portfolio overdrawn")
        rep.notes.append(f"sleeve deficits funded: {sorted(deficit)}")
    for s in present:
        n = need[s]
        if n <= 0:
            continue
        scale = min(1.0, max(0.0, avail[s]) / n) * (1 - _EPS)
        if scale < 1 - 1e-9:
            rep.notes.append(f"sleeve {s}: buys scaled to {scale:.6f} by cash")
        for a, x in list(delta[s].items()):
            if x > 0:
                y = x * scale
                if round_shares:
                    y = _trunc(y)
                delta[s][a] = y
    return reserve_from, deficit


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
) -> StepReport:
    """Apply ``targets`` at fill prices ``px``; mutate ``state`` and ``book`` in place."""
    rep = StepReport(session=session)
    assets = list(assets) if assets is not None else sorted(set(px) | set(book.shares))
    dvol = {a: float((daily_vol or {}).get(a, 0.0) or 0.0) for a in assets}
    dvol = {a: (v if math.isfinite(v) else 0.0) for a, v in dvol.items()}
    advd = {a: float((adv or {}).get(a, float("nan"))) for a in assets}
    valid = {a: _valid(px.get(a)) for a in assets}
    p = {a: (float(px[a]) if valid[a] else 0.0) for a in assets}

    for s in targets.budgets:
        state.sleeves.setdefault(s, SleeveState())
    present = sorted(targets.budgets)
    absent = sorted(set(state.sleeves) - set(present))

    def held(st: SleeveState) -> float:
        return sum(q * p[a] for a, q in st.shares.items() if valid.get(a, False))

    equity = state.cash + sum(held(st) for st in state.sleeves.values())
    absent_eq = sum(state.sleeves[s].cash + held(state.sleeves[s]) for s in absent)

    # 1) capital: present sleeves get budget * equity, scaled down if absent sleeves grew
    cap = {s: max(0.0, targets.budgets[s] * equity) for s in present}
    room = max(0.0, equity - absent_eq)
    if sum(cap.values()) > room + 1e-9 * max(1.0, equity):
        k = room / sum(cap.values())
        rep.notes.append(f"budgets scaled by {k:.6f}: unchanged sleeves hold more than their share")
        cap = {s: c * k for s, c in cap.items()}
    for s in present:
        st = state.sleeves[s]
        new_cash = cap[s] - held(st)
        amt = new_cash - st.cash
        if abs(amt) > 0:
            rep.transfers.append(
                {
                    "from": CASH if amt > 0 else s,
                    "to": s if amt > 0 else CASH,
                    "amount": abs(amt),
                    "reason": "budget",
                }
            )
        state.residual_cash -= amt
        st.cash = new_cash

    # 2) desired deltas per sleeve (shares)
    delta: dict[str, dict[str, float]] = {}
    for s in present:
        st = state.sleeves[s]
        tw = targets.sleeve_weights(s) if cap[s] > 0 else {}
        d: dict[str, float] = {}
        for a in assets:
            if not valid[a]:
                continue
            q = st.shares.get(a, 0.0)
            want_w = tw.get(a, 0.0)
            cur_w = q * p[a] / cap[s] if cap[s] > 0 else 0.0
            if cap[s] > 0 and abs(want_w - cur_w) <= band:
                continue
            x = (want_w * cap[s] / p[a]) - q if cap[s] > 0 else -q
            if round_shares:
                x = _trunc(x)
            if abs(x) > _EPS and abs(x) * p[a] > dust * cap[s]:
                d[a] = x
        unknown = set(tw) - set(assets)
        if unknown:
            raise ValueError(f"sleeve {s}: targets for unknown assets {sorted(unknown)}")
        delta[s] = d

    gross_sell = {a: sum(-d.get(a, 0.0) for d in delta.values() if d.get(a, 0.0) < 0) for a in assets}
    gross_buy = {a: sum(d.get(a, 0.0) for d in delta.values() if d.get(a, 0.0) > 0) for a in assets}

    # 3) per-sleeve buy scaling with conservative cost bounds; deficits funded by residual, then donors.
    # Sellers of an asset whose buys cover its sells pay no external cost unless buy scaling flips the
    # asset to a net sale; such assets get the full seller bound and the scaling is redone.
    # buyers pay no external cost when sells already cover all buys (scaling only shrinks buys)
    ub_buy = {
        a: (
            0.0
            if gross_sell[a] >= gross_buy[a]
            else _unit_cost(cost_model, a, gross_buy[a], p[a], False, dvol[a], advd[a])
        )
        for a in assets
    }
    desired = {s: dict(d) for s, d in delta.items()}
    seller_pays = {a: gross_sell[a] > gross_buy[a] for a in assets}
    for _ in range(len(assets) + 1):
        delta = {s: dict(d) for s, d in desired.items()}
        ub_sell = {
            a: (
                _unit_cost(cost_model, a, gross_sell[a], p[a], True, dvol[a], advd[a])
                if seller_pays[a]
                else 0.0
            )
            for a in assets
        }
        reserve_from, deficit = _scale_buys(state, present, delta, ub_sell, ub_buy, p, round_shares, rep)
        flipped = [
            a
            for a in assets
            if not seller_pays[a]
            and sum(d.get(a, 0.0) for d in delta.values()) < -1e-9 * max(gross_sell[a], 1.0)
        ]
        if not flipped:
            break
        for a in flipped:
            seller_pays[a] = True
        rep.notes = [n for n in rep.notes if not n.startswith(("sleeve ", "sleeve deficits"))]

    # 4) net per asset, cross internally, send the net to the market (sells first)
    sell_first = sorted(assets, key=lambda a: 0 if sum(d.get(a, 0.0) for d in delta.values()) < 0 else 1)
    for a in sell_first:
        if not valid[a]:
            continue
        sellers = {s: -d[a] for s, d in delta.items() if d.get(a, 0.0) < -_EPS}
        buyers = {s: d[a] for s, d in delta.items() if d.get(a, 0.0) > _EPS}
        S, B = sum(sellers.values()), sum(buyers.values())
        if S <= _EPS and B <= _EPS:
            continue
        net = B - S
        if abs(net) <= 1e-9 * max(S, B):  # dust from buy scaling: treat as fully crossed
            net = 0.0
        ext = abs(net)
        if participation is not None and math.isfinite(advd[a]) and ext > 0:
            cap_q = participation * advd[a] / p[a]
            if round_shares:
                cap_q = _trunc(cap_q)
            if ext > cap_q:
                rep.shortfalls.append(
                    {"symbol": a, "wanted": ext, "filled": cap_q, "side": "buy" if net > 0 else "sell"}
                )
                ext = max(0.0, cap_q)
        elif round_shares:
            ext = _trunc(ext)
        crossed = min(S, B)
        # allocate fills: the side with the larger quantity also takes the external fill, pro rata
        if net == 0:
            sell_fill = {s: crossed * q / S for s, q in sellers.items()}
            buy_fill = {s: crossed * q / B for s, q in buyers.items()}
            ext_side, ext_share = {}, {}
        elif net > 0:
            sell_fill = dict(sellers)
            buy_fill = {s: (crossed + ext) * q / B for s, q in buyers.items()}
            ext_side, ext_share = buyers, {s: q / B for s, q in buyers.items()}
        else:
            buy_fill = dict(buyers)
            sell_fill = {s: (crossed + ext) * q / S for s, q in sellers.items()}
            ext_side, ext_share = sellers, {s: q / S for s, q in sellers.items()}
        cost = 0.0
        if ext > _EPS and net != 0:
            is_sell = net < 0
            cost = cost_model.cost(
                a, ext * p[a], p[a], is_sell=is_sell, daily_vol=dvol[a], adv_dollars=advd[a]
            )
            signed = -ext if is_sell else ext
            book.cash -= signed * p[a] + cost
            book.shares[a] = book.shares.get(a, 0.0) + signed
            rep.fills.append(
                {
                    "session": session,
                    "symbol": a,
                    "side": "sell" if is_sell else "buy",
                    "shares": ext,
                    "price": p[a],
                    "notional": ext * p[a],
                    "cost": cost,
                }
            )
        # sleeve books: every share moved is paid at the transfer price p[a]
        for s, q in sell_fill.items():
            st = state.sleeves[s]
            st.shares[a] = st.shares.get(a, 0.0) - q
            st.cash += q * p[a]
        for s, q in buy_fill.items():
            st = state.sleeves[s]
            st.shares[a] = st.shares.get(a, 0.0) + q
            st.cash -= q * p[a]
        for s in ext_side:
            c = cost * ext_share[s]
            state.sleeves[s].cash -= c
            rep.sleeve_costs[s] = rep.sleeve_costs.get(s, 0.0) + c
        if crossed > _EPS:
            rep.crosses.append(
                {
                    "symbol": a,
                    "shares": crossed,
                    "price": p[a],
                    "sellers": sorted(sellers),
                    "buyers": sorted(buyers),
                }
            )
        for st in state.sleeves.values():  # drop exact zeros to keep books tidy
            if a in st.shares and abs(st.shares[a]) <= _EPS:
                st.shares[a] = 0.0

    # 5) settle deficits from the reserved cash
    for s in sorted(deficit):
        st = state.sleeves[s]
        if st.cash >= 0:
            continue
        gap = -st.cash
        for src in [CASH, *sorted(k for k in reserve_from if k != CASH)]:
            if gap <= 0:
                break
            have = state.residual_cash if src == CASH else state.sleeves[src].cash
            amt = min(gap, max(0.0, have), reserve_from.get(src, 0.0) + 1e-9 * max(1.0, equity))
            if amt <= 0:
                continue
            if src == CASH:
                state.residual_cash -= amt
            else:
                state.sleeves[src].cash -= amt
            st.cash += amt
            gap -= amt
            rep.transfers.append({"from": src, "to": s, "amount": amt, "reason": "deficit"})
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
