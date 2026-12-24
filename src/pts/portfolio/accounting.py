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
  shortfall is recorded. Optional ``round_shares`` works in whole shares throughout:
  target holdings are floored, external capacity is floored, and buys scaled down for
  cash or risk are floored and then topped up one share at a time while the plan stays
  feasible (revised 2026-12-23b: no safety factor on whole-share quantities).
- Risk headroom (2026-12-23b): purchases never take a sleeve above its capital, nor the
  portfolio above an execution limit, unless the position was already there after the
  session's realized sales. A sale that cannot fill leaves the old exposure in place
  (recorded); it does not free capacity for new purchases. Sales are never blocked.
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
from pts.portfolio.types import (
    CASH,
    ConstraintSet,
    PortfolioState,
    PortfolioTargets,
    SleeveState,
    Tolerances,
)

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
    # Gross exposure (fraction of equity) at each stage: "pre" before trading, "target"
    # as requested, "executed" after the fills (fill prices / reference marks, post-cost
    # equity); the engine adds "realized" at the valuation close. Per sleeve and total.
    exposure: dict[str, dict[str, float]] = field(default_factory=dict)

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


# Whole-share snapping. A share count computed as weight x capital / price carries a few
# ulps of floating-point error (each operation <= 1.1e-16 relative), so an intended 30
# can arrive as 29.999999999999996. Treating anything within 1e-12 relative of the next
# integer as that integer recovers the intended count with ~1e3 margin over the error,
# and overstates a genuinely fractional count by at most 1e-12 of itself (far below one
# share for any realistic position). Affordability and limits are never decided here:
# they are checked exactly on the resulting whole quantities.
_SNAP = 1e-12


def _ifloor(x: float) -> float:
    """Floor to a whole number, snapping float error just below an integer."""
    return float(math.floor(x + _SNAP * max(1.0, abs(x))))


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
    held_sold: dict[str, float]  # sleeve holdings value after realized sells only
    eq_post: float  # portfolio equity after costs, at fill prices / reference marks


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
    limits: ConstraintSet | None = None,
    budget_headroom: bool = True,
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

    Risk headroom (step 3, same loop). Cash feasibility is necessary but not sufficient:
    residual cash is not risk capacity. With ``budget_headroom`` (default) a sleeve's
    holdings after the fills may not exceed ``max(capital, holdings after its realized
    sells)``. With ``limits``, gross, single-name and driver exposures after the fills may
    not exceed ``max(limit x post-trade equity, exposure after realized sells)``. Only buys
    are cut (pro rata across the external buy side of the assets in the breached group);
    sells are never blocked, so a risk-reducing trade always goes through, and a position
    trapped by illiquidity stays as an unavoidable, recorded breach that purchases do not
    add to. Cuts are reported as shortfalls with reason ``risk:<limit>``.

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
    state_pre_shares = {sl: dict(st.shares) for sl, st in state.sleeves.items()}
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
            if round_shares:
                exact = want_w * cap[s] / p[a] if cap[s] > 0 else 0.0
                tgt = _ifloor(exact)
                # whole-share band: a held whole count just above a fractional target (by
                # less than one share) is already a nearest integer, so it is not sold down
                # one share every time costs or drift nudge the target below it
                if cap[s] > 0 and q == math.floor(q) and tgt < q and exact > q - 1 + _SNAP * max(1.0, exact):
                    continue
                x = tgt - q
                if x != math.floor(x):  # fractional holding from outside: trade toward zero
                    x = _ifloor(x) if x > 0 else -_ifloor(-x)
            else:
                x = (want_w * cap[s] / p[a]) - q if cap[s] > 0 else -q
            x = max(x, -q)  # never sell more than held (long-only)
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
            capq[a] = _ifloor(c) if round_shares else c

    def plan(lam: Mapping[str, Mapping[str, float]], no_sell: set[str]) -> _Plan:
        sells = {
            s: ({} if s in no_sell else {a: -x for a, x in desired[s].items() if x < 0}) for s in present
        }
        buys: dict[str, dict[str, float]] = {}
        for s in present:
            b = {}
            for a, x in desired[s].items():
                if x > 0:
                    y = _ifloor(x * lam[s][a]) if round_shares else x * lam[s][a]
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
                got = _ifloor(got)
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
        cash_post, spend, hpost, hsold = {}, {}, {}, {}
        for s in present:
            st = state.sleeves[s]
            proceeds = sum(q * p[a] for a, q in sf[s].items())
            bought = sum(q * p[a] for a, q in bf[s].items())
            cash_post[s] = st.cash + proceeds - bought - scost[s]
            spend[s] = bought + buy_cost[s]
            sh = dict(st.shares)
            for a, q in sf[s].items():
                sh[a] = sh.get(a, 0.0) - q
            hsold[s] = held(sh)
            for a, q in bf[s].items():
                sh[a] = sh.get(a, 0.0) + q
            hpost[s] = held(sh)
        eq_post = equity - sum(scost.values())
        return _Plan(sf, bf, ext, scost, crossed, sides, cash_post, spend, hpost, short, hsold, eq_post)

    def target_cash(pl: _Plan, s: str) -> float:
        return max(0.0, cap[s] - pl.held_post[s])

    # Portfolio shares before trading (all sleeves, listed or not), for the risk groups.
    pre_q: dict[str, float] = {}
    for st in state.sleeves.values():
        for a, q in st.shares.items():
            pre_q[a] = pre_q.get(a, 0.0) + q
    risk_tol = 1e-9 * max(1.0, abs(equity))
    tags = dict(limits.drivers) if limits is not None else {}

    def buy_qty(lam: Mapping[str, Mapping[str, float]], s: str, a: str) -> float:
        x = desired[s][a]
        return _ifloor(x * lam[s][a]) if round_shares else x * lam[s][a]

    def risk_groups(pl: _Plan) -> list[tuple[str, str, list, float]]:
        """Breached headroom groups: (name, kind, members, excess dollars)."""
        out: list[tuple[str, str, list, float]] = []
        if budget_headroom:
            for s in present:
                exc = pl.held_post[s] - max(cap[s], pl.held_sold[s])
                pairs = [(s, a) for a, q in pl.buy_fill[s].items() if q > _EPS]
                if exc > risk_tol and pairs:
                    out.append((f"sleeve_budget:{s}", "sleeve", pairs, exc))
        if limits is None:
            return out
        base, post, ebuy = {}, {}, {}
        for a in assets:
            q0 = pre_q.get(a, 0.0)
            side, got, _c = pl.ext.get(a, ("none", 0.0, 0.0))
            sold = got if side == "sell" else 0.0
            bought = got if side == "buy" else 0.0
            base[a] = (q0 - sold) * refm[a]
            post[a] = (q0 - sold + bought) * refm[a]
            if bought > _EPS:
                ebuy[a] = bought * p[a]
        eq = pl.eq_post

        def group(name: str, members: list[str], lim: float) -> None:
            bought = [a for a in members if a in ebuy]
            if not bought:
                return
            exc = sum(post[a] for a in members) - max(lim * eq, sum(base[a] for a in members))
            if exc > risk_tol:
                out.append((name, "assets", bought, exc))

        if limits.max_gross is not None:
            group("gross", list(assets), limits.max_gross)
        if limits.max_single_name is not None:
            for a in assets:
                group(f"single_name:{a}", [a], limits.max_single_name)
        for dl in limits.driver_limits:
            members = [a for a in assets if dl.driver in tags.get(a, frozenset())]
            group(f"driver:{dl.driver}", members, dl.max_weight)
        return out

    def cash_need(pl: _Plan) -> tuple[dict[str, float], float]:
        need = {s: -c for s, c in pl.cash_post.items() if c < -feas_tol}
        surplus = sum(max(0.0, c - target_cash(pl, s)) for s, c in pl.cash_post.items() if s not in need)
        return need, max(0.0, state.residual_cash) + surplus

    def feasible(pl: _Plan) -> bool:
        need, fund = cash_need(pl)
        return not (need and sum(need.values()) > fund) and not risk_groups(pl)

    # Buy scale per (sleeve, asset). In fractional mode every buy carries the legacy
    # simulator's (1 - 1e-12) safety factor and the first cash scaling uses
    # min(1, available / need); with one sleeve and no limits this reproduces the
    # simulator exactly. Whole-share mode uses no safety factor: quantities are exact
    # integers and the cash check below is exact on them.
    lam = {s: {a: 1.0 for a, x in desired[s].items() if x > 0} for s in present}
    no_sell: set[str] = set()
    cash_limited: set[str] = set()
    risk_hits: dict[tuple[str, str], set[str]] = {}
    pl = plan(lam, no_sell)
    for k in range(max_passes + 2 * len(present) + 2):
        need, fund = cash_need(pl)
        total = sum(need.values())
        short = bool(need) and total > fund
        groups = risk_groups(pl)
        if not short and not groups and (k > 0 or round_shares):
            break
        final = k >= max_passes
        shrink = 1.0 if k == 0 else 1.0 - 1e-9
        # Each breached constraint proposes a factor for its buys; a buy takes the smallest
        # factor proposed for it (factors are computed on the same plan, so compounding
        # them would cut more than any single constraint requires).
        fac: dict[tuple[str, str], float] = {}

        def propose(sl: str, a: str, f: float, fac: dict = fac) -> None:
            fac[(sl, a)] = min(fac.get((sl, a), 1.0), f)

        for s, n in need.items() if short else ():
            gap = n - fund * n / total
            cash_limited.add(s)
            if pl.buy_spend[s] > _EPS and not final:
                f = max(0.0, (pl.buy_spend[s] - gap) / pl.buy_spend[s]) * shrink
                for a in lam[s]:
                    propose(s, a, f)
            elif pl.buy_spend[s] > _EPS:
                for a in lam[s]:
                    propose(s, a, 0.0)
            else:
                no_sell.add(s)
        for name, kind, members, exc in groups:
            if kind == "sleeve":
                tot = sum(pl.buy_fill[sl][a] * p[a] for sl, a in members)
                f = 0.0 if final or tot <= _EPS else max(0.0, (tot - exc) / tot) * shrink
                for sl, a in members:
                    propose(sl, a, f)
                    risk_hits.setdefault((sl, a), set()).add(name)
                continue
            tot = sum(pl.ext[a][1] * p[a] for a in members)
            for a in members:
                got = pl.ext[a][1]
                cut = exc * (got * p[a]) / tot / p[a] if tot > _EPS else got
                buyers = [sl for sl in present if a in lam[sl]]
                want_b = sum(buy_qty(lam, sl, a) for sl in buyers)
                keep = 0.0 if final else max(0.0, pl.crossed.get(a, 0.0) + got - cut)
                f = min(1.0, (keep / want_b if want_b > _EPS else 0.0) * shrink)
                for sl in buyers:
                    propose(sl, a, f)
                    risk_hits.setdefault((sl, a), set()).add(name)
        for (sl, a), f in fac.items():
            lam[sl][a] *= f
        if k == 0 and not round_shares:
            lam = {sl: {a: v * (1.0 - 1e-12) for a, v in d.items()} for sl, d in lam.items()}
        pl = plan(lam, no_sell)
    else:
        raise AccountingError(f"{session.date()}: execution plan did not reach a feasible state")

    # Whole shares: flooring a scaled quantity can drop a share the cash and limits would
    # allow. Add shares back one at a time (sleeves and assets in name order) while the
    # plan stays feasible; a share is kept only if it actually fills.
    if round_shares:
        for _ in range(8):
            added = False
            for sl in present:
                for a in sorted(lam[sl]):
                    x = desired[sl][a]
                    y = buy_qty(lam, sl, a)
                    if y >= x or lam[sl][a] >= 1.0:
                        continue
                    old = lam[sl][a]
                    lam[sl][a] = min(1.0, (y + 1.0) / x)
                    trial = plan(lam, no_sell)
                    if trial.buy_fill[sl].get(a, 0.0) > pl.buy_fill[sl].get(a, 0.0) and feasible(trial):
                        pl, added = trial, True
                    else:
                        lam[sl][a] = old
            if not added:
                break

    lam_s = {sl: (min(d.values()) if d else 1.0) for sl, d in lam.items()}
    market_keys = {(r["sleeve"], r["symbol"], r["side"]) for r in pl.market_short}
    for s in present:
        if s in cash_limited and s not in no_sell:
            rep.notes.append(f"sleeve {s}: buys scaled to {lam_s[s]:.6f} by realized cash")
        for a, x in desired[s].items():
            got = pl.buy_fill[s].get(a, 0.0)
            if x <= 0 or x - got <= 1e-9 * max(1.0, x) or (s, a, "buy") in market_keys:
                continue
            why = (["cash"] if s in cash_limited and s not in no_sell else []) + [
                f"risk:{n}" for n in sorted(risk_hits.get((s, a), ()))
            ]
            if not why:
                # never hide a missed buy: a split of scarce market capacity can leave a
                # sleeve with nothing before any limit binds
                why = ["participation"] if capq.get(a) is not None else ["unattributed"]
            rep.shortfalls.append(
                {"sleeve": s, "symbol": a, "side": "buy", "wanted": x, "filled": got, "reason": "+".join(why)}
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

    # exposure at each stage (gross, fraction of equity)
    def _gross(vals: Mapping[str, float], eq: float) -> dict[str, float]:
        out = {sl: v / eq for sl, v in vals.items()} if eq > 0 else {}
        out["total"] = sum(vals.values()) / eq if eq > 0 else 0.0
        return out

    pre_vals = {sl: held(state_pre_shares[sl]) for sl in state_pre_shares}
    tgt_vals = {
        sl: (sum(targets.sleeve_weights(sl).values()) * cap[sl] if cap[sl] > 0 else 0.0) for sl in present
    }
    for sl in absent:
        tgt_vals[sl] = pre_vals.get(sl, 0.0)
    post_vals = {sl: held(state.sleeves[sl].shares) for sl in state.sleeves}
    rep.exposure = {
        "pre": _gross(pre_vals, equity),
        "target": _gross(tgt_vals, equity),
        "executed": _gross(post_vals, pl.eq_post),
    }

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
