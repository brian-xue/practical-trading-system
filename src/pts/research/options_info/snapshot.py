"""One auditable record per name and session: what options imply, with reasons for every gap."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime

import pandas as pd

from .chain import (
    Availability,
    QualityRules,
    available_at_decision,
    flag_quotes,
    monotonicity_violations,
    trading_days,
    usable_before_event,
)
from .events import DAY, EventMove, two_expiry
from .surface import Slice, build_slice, risk_neutral_prob_below

DEFAULT_RULES = QualityRules()


@dataclass(frozen=True)
class EventSpec:
    """A scheduled report. ``window_end`` is the first session that closes after it."""

    name: str
    announcement: datetime
    window_end: date
    time_confirmed: bool = True


def choose_expiries(
    expiries, session: date, window_end: date, *, next_event: date | None, holidays=(), gap=5
):
    """(E1, E2, reason). E1 = first expiry on or after the window end; E2 at least ``gap`` trading
    days later and before the next report. Same rule as doc 12."""
    ex = sorted(e for e in expiries if e >= window_end and e > session)
    if not ex:
        return None, None, "no_expiry_after_event"
    e1 = ex[0]
    later = [e for e in ex if trading_days(e1, e, holidays) >= gap and (next_event is None or e < next_event)]
    return e1, (later[0] if later else None), ("ok" if later else "no_second_expiry")


def snapshot(
    chain: pd.DataFrame,
    *,
    discount: Callable[[date], float],
    event: EventSpec | None = None,
    next_event: date | None = None,
    carry_forward: Callable[[date], float] | None = None,
    reference_time: datetime | None = None,
    decision_time: datetime | None = None,
    holidays=(),
    other_events: tuple = (),
    rules: QualityRules = DEFAULT_RULES,
) -> dict:
    """Summary of one name on one session. Raises if the chain mixes names or sessions.

    ``other_events`` lists (name, date) of other scheduled events (central bank, ex-dividend,
    investor day); each is placed before the first expiry or between the two.
    """
    if chain["symbol"].nunique() != 1 or chain["session"].nunique() != 1:
        raise ValueError("one symbol and one session per snapshot")
    session = chain["session"].iloc[0]
    q = flag_quotes(chain, rules, reference_time=reference_time)
    near = q if q["underlying"].isna().all() else q[(q["strike"] / q["underlying"]).between(0.9, 1.1)]
    counts = {c: int(near[c].sum()) for c in q.columns if c.startswith("q_")}
    reasons: list[str] = []
    slices: dict[date, Slice] = {}

    def get(e: date) -> Slice:
        if e not in slices:
            T = trading_days(session, e, holidays) * DAY
            cf = carry_forward(e) if carry_forward else None
            slices[e] = build_slice(q[q["expiry"] == e], T, discount(e), carry_forward=cf)
        return slices[e]

    move: EventMove | None = None
    e1 = e2 = None
    pit: Availability | None = None
    if event is not None:
        stamp, basis = q["quote_time"].max(), q["time_basis"].iloc[0]
        pit = usable_before_event(stamp, basis, event.announcement)
        if not pit.ok:
            reasons.append(f"point_in_time:{pit.reason}")
        if not event.time_confirmed:
            reasons.append("event_time_unconfirmed")
        e1, e2, why = choose_expiries(
            q["expiry"].unique(), session, event.window_end, next_event=next_event, holidays=holidays
        )
        if why != "ok":
            reasons.append(why)
        if e1 and e2:
            s1, s2 = get(e1), get(e2)
            placed = tuple(
                (n, "before_T1" if d <= e1 else "between") for n, d in other_events if session < d <= e2
            )
            move = two_expiry(
                s1.atm_vol,
                s1.T,
                s2.atm_vol,
                s2.T,
                err1=s1.atm_vol_err,
                err2=s2.atm_vol_err,
                other_events=placed,
            )
            if move.status != "ok":
                reasons.append(f"event_move:{move.status}")
            reasons += list(move.flags)
    for e in sorted(q["expiry"].unique()):
        if e > session and trading_days(session, e, holidays) <= 65:
            get(e)
    for e, s in slices.items():
        for f in s.flags:
            if f in ("parity_residual", "no_forward", "no_atm_vol", "unverified"):
                reasons.append(f"{f}:{e}")
    mono = monotonicity_violations(q)
    if mono:
        reasons.append(f"strike_order_violations:{mono}")
    have = (
        available_at_decision(q["available_at"].max(), decision_time) if decision_time is not None else None
    )
    if have is not None and not have.ok:
        reasons.append(have.reason)
    fatal = ("point_in_time", "not_yet_available", "availability_unknown", "event_move:invalid",
             "no_expiry_after_event")  # fmt: skip
    grade = "A" if not reasons else ("F" if any(r.startswith(fatal) for r in reasons) else "B")
    term = [
        {
            "expiry": str(e),
            "trading_days": round(s.T / DAY),
            "atm_vol": s.atm_vol,
            "atm_vol_err": s.atm_vol_err,
            "forward": s.forward.forward,
            "forward_method": s.forward.method,
            "forward_strikes": s.forward.n_strikes,
            "skew25": s.skew25,
            "rn_prob_down_20": risk_neutral_prob_below(s, 0.8),
        }
        for e, s in sorted(slices.items())
    ]
    return {
        "symbol": chain["symbol"].iloc[0], "session": str(session), "source": chain["source"].iloc[0],
        "grade": grade, "reasons": reasons, "rows": len(q), "usable_rows": int(q["usable"].sum()),
        "near_money_flags": counts, "expiry_1": str(e1) if e1 else None, "expiry_2": str(e2) if e2 else None,
        "event_move": asdict(move) if move else None, "term_structure": term,
        "point_in_time": pit.reason if pit else None, "have_at_decision": have.reason if have else None,
    }  # fmt: skip


def carry(spot: float, rate: float, session: date, dividends: dict[date, float] | None = None):
    """(discount, forward) functions from spot, one flat rate and known cash dividends."""

    def disc(e: date) -> float:
        return math.exp(-rate * (e - session).days / 365.0)

    def fwd(e: date) -> float:
        pv = sum(d * disc(x) for x, d in (dividends or {}).items() if session < x <= e)
        return (spot - pv) / disc(e)

    return disc, fwd
