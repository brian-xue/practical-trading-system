"""Earnings-move card from prices read by hand on a broker's screen.

Input is a handful of typed numbers; output is a move size and the most shares whose *planned* bad case
stays inside a loss budget the user sets. It gives a limit on size, never a direction and never a
reason to buy more. The budget is a target quantile, not a maximum loss: see ``sizing_rule``.

Rule (docs/phase7/04_USE_CASES.md, use 1; working assumptions, not tuned and not frozen):
largest position = budget / (1.65 x move SD), where the SD is the equal-weight log blend of the
option-implied move and the name's past moves, shrunk toward the average of all holdings.

Two ways to fill in an expiry:

- **simple**: one strike. It catches typing errors that break the link to the share price. It can't
  show that the call and the put are both old, or both too low.
- **advanced**: three or more neighbouring strikes. Each strike is checked against the others. Prices
  that are all old in the same way still pass, so only the quote time or a second reading shows that.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

import numpy as np
import pandas as pd

from . import sizing_rule as rule
from .chain import NY, flag_quotes, monotonicity_violations, normalize, trading_days
from .events import DAY, two_expiry
from .pricing import implied_vol
from .surface import Slice, build_slice

# NYSE calendar, read 2027-01-01. Add a year here before using dates outside it.
CALENDAR_YEARS = (2027, 2028)
HOLIDAYS = tuple(
    date.fromisoformat(d)
    for d in (
        "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18",
        "2027-07-05", "2027-09-06", "2027-11-25", "2027-12-24",
        "2028-01-17", "2028-02-21", "2028-04-14", "2028-05-29", "2028-06-19", "2028-07-04",
        "2028-09-04", "2028-11-23", "2028-12-25",
    )
)  # fmt: skip
EARLY_CLOSE = tuple(date.fromisoformat(d) for d in ("2027-11-26", "2028-07-03", "2028-11-24"))

T4_ABS = rule.T4_ABS
TAIL = rule.MULT
# Error of the extracted move besides quote width (log SD), from the audit simulations (doc 02, item 3).
MODEL_ERR = {"weekly": 0.045, "monthly": 0.175}
MONTHLY_GAP = 11  # trading days between the two expiries above which the name has no weekly pair
MIN_HUMP = 1.5  # an earnings move below this many ordinary days is more likely a wrong date or price
MAX_SPOT_GAP = 0.01  # parity forward against share price, interest and dividend: beyond this, refuse
NOTE_SPOT_GAP = 0.0025  # beyond this plus the quote width, ask for a recheck
MAX_AGE_MINUTES = 15
SMILE_TOL = 0.12  # a strike's volatility against its neighbours; earnings weeks bend the curve a little
MIN_STRIKES = 3
RECHECK_MOVE = 0.003  # a share move large enough that live option prices must have moved too

BAD_QUOTE = {
    "q_wide": "bid and ask too far apart", "q_zero_bid": "no bid", "q_sub_tick": "price near zero",
    "q_stale": f"more than {MAX_AGE_MINUTES} minutes old",
    "q_after_reference": "quote time after the reading",
}  # fmt: skip
QUOTES = ("call_bid", "call_ask", "put_bid", "put_ask")
LEG_KEYS = {"date", "quote_time", "strike", "strikes", *QUOTES}
RECHECK_KEYS = {"read_at", "share_price", *QUOTES}
CARD_KEYS = {
    "symbol", "read_at", "report_date", "report_when", "date_confirmed", "share_price", "shares_held",
    "past_moves_pct", "other_event_date", "other_event_name", "other_events", "dividend_date",
    "dividend_amount", "expiry_1", "expiry_2", "recheck",
    "decision_shares", "actual_move_pct",
}  # fmt: skip
# loss_cap_pct is the older name of loss_budget_pct and still works
SETTING_KEYS = {
    "account_value", "loss_budget_pct", "loss_cap_pct", "typical_move_pct", "interest_rate_pct",
}  # fmt: skip


class CardError(ValueError):
    """The card can't be used as typed. The message says what to fix."""


@dataclass(frozen=True)
class Result:
    symbol: str
    implied_abs: float  # average move options imply; NaN when unusable
    past_abs: float  # average past move after shrinking; NaN without past moves
    sd: float  # SD used for the size; NaN when no size is given
    max_weight: float
    shares: int | None  # most shares whose planned bad case fits the budget; None when no size is given
    shares_low: int | None  # range from the error of the reading
    shares_high: int | None
    shares_past_only: int | None
    shares_held: float
    loss_at_held: float  # share of the account lost in a 1.65 SD fall at the present size
    kind: str  # weekly | monthly
    basis: str  # blend | past_only | options_only | none
    notes: tuple = ()
    budget: float = math.nan
    mode: str = "simple"  # simple | advanced
    quote_age: str = "unknown"  # checked | unknown | old
    checks: tuple = ()  # what was checked and passed, in words
    shares_if_move_larger: int | None = None  # with the options' move a quarter larger than read
    at_limit: rule.LossProfile | None = None
    at_held: rule.LossProfile | None = None


def _keys(d: dict, allowed: set, where: str) -> None:
    extra = sorted(set(d) - allowed)
    if extra:
        raise CardError(f"{where}: unknown entry {', '.join(extra)} (check the spelling)")


def _num(d: dict, key: str, where: str, *, low: float = 0.0, strict: bool = True) -> float:
    v = d.get(key, "")
    if isinstance(v, bool) or not isinstance(v, int | float) or not math.isfinite(v):
        raise CardError(f"{where}: fill in {key} with a number")
    if v < low or (strict and v == low):
        raise CardError(f"{where}: {key} must be {'above' if strict else 'at least'} {low:g}")
    return float(v)


def _date(d: dict, key: str, where: str) -> date:
    v = d.get(key, "")
    if isinstance(v, datetime) or not isinstance(v, date):
        try:
            v = date.fromisoformat(str(v))
        except ValueError:
            raise CardError(f"{where}: {key} must be a date like 2027-02-03") from None
    if v.year not in CALENDAR_YEARS:
        raise CardError(f"{where}: {key} is outside the built-in market calendar {CALENDAR_YEARS}")
    return v


def is_session(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def next_session(d: date) -> date:
    d += timedelta(days=1)
    while not is_session(d):
        d += timedelta(days=1)
    return d


def _market_time(v, name: str) -> datetime:
    try:
        t = v if isinstance(v, datetime) else datetime.strptime(str(v).strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise CardError(f'{name} must be New York time like "2027-02-03 15:50"') from None
    t = t.replace(tzinfo=NY) if t.tzinfo is None else t.astimezone(NY)
    if t.year not in CALENDAR_YEARS:
        raise CardError(f"{name} is outside the built-in market calendar {CALENDAR_YEARS}")
    if not is_session(t.date()):
        raise CardError(f"{name} is not a trading day")
    close = time(13, 0) if t.date() in EARLY_CLOSE else time(16, 0)
    if not time(9, 30) <= t.time() < close:
        raise CardError(f"{name} must be while the market is open (9:30 to {close:%H:%M} New York time)")
    return t


def _quote_time(leg: dict, name: str, read: datetime) -> datetime | None:
    """Time shown beside the quotes: "15:49" (same day) or a full date and time. None when not given."""
    v = leg.get("quote_time", "")
    if isinstance(v, str) and not v.strip():
        return None
    if isinstance(v, time):
        v = datetime.combine(read.date(), v)
    if isinstance(v, str):
        v = v.strip()
        for fmt in ("%H:%M", "%H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
            try:
                d = datetime.strptime(v, fmt)
            except ValueError:
                continue
            v = datetime.combine(read.date(), d.time()) if fmt.startswith("%H") else d
            break
    if not isinstance(v, datetime):
        raise CardError(f'{name}: quote_time must be like "15:49", or "" if your broker shows none')
    v = v.replace(tzinfo=NY) if v.tzinfo is None else v.astimezone(NY)
    # the reading is typed to the minute, so seconds of the same minute are not "after" it
    return read if read < v < read + timedelta(minutes=1) else v


def _quotes(d: dict, where: str) -> dict:
    q = {x: _num(d, x, where, strict=False) for x in QUOTES}
    for side in ("call", "put"):
        b, a = q[f"{side}_bid"], q[f"{side}_ask"]
        if b > a:
            raise CardError(f"{where}: {side} bid {b:g} is above the ask {a:g}")
    return q


def _leg_rows(
    card: dict, name: str, symbol: str, t: datetime, spot: float
) -> tuple[date, pd.DataFrame, bool]:
    """(expiry, flagged quotes, quote time known). One strike, or a list of strikes."""
    leg = card.get(name)
    if not isinstance(leg, dict):
        raise CardError(f"{name} is missing")
    _keys(leg, LEG_KEYS, name)
    e = _date(leg, "date", name)
    if not is_session(e):
        raise CardError(f"{name}: {e} is not a trading day")
    given = leg.get("strikes", [])
    if given:
        if not isinstance(given, list) or any(not isinstance(r, list) or len(r) != 5 for r in given):
            raise CardError(f"{name}: each line of strikes needs five numbers: strike, call bid, call ask, "
                            "put bid, put ask")  # fmt: skip
        if leg.get("strike", "") != "":
            raise CardError(f"{name}: fill in strike or strikes, not both")
        legs = [dict(zip(("strike", *QUOTES), r, strict=True)) for r in given]
    else:
        legs = [leg]
    strikes = [_num(x, "strike", name) for x in legs]
    if len(set(strikes)) != len(strikes):
        raise CardError(f"{name}: the same strike appears twice")
    near = min(strikes, key=lambda k: abs(k / spot - 1))
    if abs(near / spot - 1) > 0.05:
        raise CardError(f"{name}: strike {near:g} is more than 5% from the share price; use the nearest one")
    far = max(strikes, key=lambda k: abs(k / spot - 1))
    if abs(far / spot - 1) > 0.25:
        raise CardError(f"{name}: strike {far:g} is more than 25% from the share price")
    qt = _quote_time(leg, name, t)
    rows = []
    for k, x in zip(strikes, legs, strict=True):
        q = _quotes(x, f"{name}, strike {k:g}" if given else name)
        for side in ("call", "put"):
            rows.append(
                {
                    "symbol": symbol, "session": t.date(), "expiry": e, "strike": k, "right": side,
                    "bid": q[f"{side}_bid"], "ask": q[f"{side}_ask"], "underlying": spot,
                    "quote_time": qt if qt is not None else pd.NaT,
                }
            )  # fmt: skip
    chain = normalize(pd.DataFrame(rows), {}, source="hand", time_basis="quote")
    return e, flag_quotes(chain, reference_time=t), qt is not None


def strike_problems(q: pd.DataFrame, s: Slice, D: float, spot: float) -> list[str]:
    """Checks that one strike can't do. Each compares a strike with its neighbours.

    Order and curvature use prices someone could trade at (bid of what would be sold, ask of what would
    be bought), so an ordinary wide quote is not called an error.
    """
    bad = []
    if monotonicity_violations(q):
        bad.append("a call gets dearer, or a put cheaper, at a higher strike")
    spread = curve = False
    for right, g in q.groupby("right"):
        g = g.sort_values("strike")
        k, b, a = (g[c].to_numpy(float) for c in ("strike", "bid", "ask"))
        sell, buy = (b[:-1], a[1:]) if right == "C" else (b[1:], a[:-1])
        spread |= bool((sell - buy > D * np.diff(k) + 1e-9).any())
        w = (k[2:] - k[1:-1]) / (k[2:] - k[:-2])
        curve |= bool((b[1:-1] > w * a[:-2] + (1 - w) * a[2:] + 1e-9).any())
    if spread:
        bad.append("two strikes differ by more than the distance between them")
    if curve:
        bad.append("a middle strike costs more than its neighbours allow")
    f = s.forward
    if abs(f.residual_in_halfspreads) > 1 and abs(f.residual) > 0.001 * spot:
        bad.append("the call and put at one strike disagree with the other strikes")
    vols = []
    for k, g in q.groupby("strike"):
        v = [implied_vol(m, f.forward, k, s.T, D, 1 if r == "C" else -1)[0]
             for r, m in zip(g["right"], g["mid"], strict=True)]  # fmt: skip
        h = [implied_vol(m, f.forward, k, s.T, D, 1 if r == "C" else -1)[0]
             for r, m in zip(g["right"], g["ask"], strict=True)]  # fmt: skip
        vols.append((k, np.nanmean(v) if np.isfinite(v).any() else math.nan,
                     np.nanmean(h) if np.isfinite(h).any() else math.nan))  # fmt: skip
    for (k0, v0, h0), (k1, v1, h1), (k2, v2, h2) in zip(vols, vols[1:], vols[2:], strict=False):
        line = v0 + (v2 - v0) * (k1 - k0) / (k2 - k0)
        room = SMILE_TOL * line + (h1 - v1) + max(h0 - v0, h2 - v2)
        if math.isfinite(line) and abs(v1 - line) > room:
            bad.append(f"strike {k1:g} is out of line with its neighbours")
            break
    return bad


def _recheck(card: dict, t: datetime, spot: float) -> tuple[bool, list[str], list[str]]:
    """Second look at the first expiry's nearest strike some minutes later: (old, notes, passed)."""
    r = card.get("recheck")
    if not r:
        return False, [], []
    if not isinstance(r, dict):
        raise CardError("recheck must be a section like [recheck]")
    _keys(r, RECHECK_KEYS, "recheck")
    if all(r.get(k, "") == "" for k in RECHECK_KEYS):
        return False, [], []
    t2 = _market_time(r.get("read_at", ""), "recheck: read_at")
    if not timedelta(minutes=1) <= t2 - t <= timedelta(minutes=60):
        raise CardError("recheck: read_at must be 1 to 60 minutes after the first reading")
    spot2, q2 = _num(r, "share_price", "recheck"), _quotes(r, "recheck")
    leg = card["expiry_1"]
    if leg.get("strikes"):
        row = min(leg["strikes"], key=lambda x: abs(x[0] / spot - 1))
        q1 = dict(zip(QUOTES, row[1:], strict=True))
    else:
        q1 = {x: leg[x] for x in QUOTES}
    same = all(abs(q1[x] - q2[x]) < 1e-9 for x in QUOTES)
    if same and abs(spot2 / spot - 1) >= RECHECK_MOVE:
        return True, [], []
    m1, m2 = sum(q1.values()) / 2, sum(q2.values()) / 2
    if m1 > 0 and abs(m2 / m1 - 1) > 0.1:
        note = f"The option prices moved {m2 / m1 - 1:+.0%} by the second reading. Use the later one."
        return False, [note], []
    if same:
        note = "The second reading shows the same prices and hardly any share move, so it proves little."
        return False, [note], []
    return False, [], ["option prices moved between two readings"]


def _other_events(card: dict) -> list[tuple[date, str]]:
    out = []
    if card.get("other_event_date", "") != "":
        out.append((_date(card, "other_event_date", "card"), str(card.get("other_event_name", "") or "")))
    more = card.get("other_events", [])
    if not isinstance(more, list) or any(not isinstance(x, list) or len(x) != 2 for x in more):
        raise CardError('other_events must look like [["2027-02-10", "court ruling"]]')
    for d, name in more:
        out.append((_date({"date": d}, "date", "other_events"), str(name)))
    return [(d, n.strip() or "another event") for d, n in sorted(out)]


def past_average(card: dict, typical: float | None, notes: list[str]) -> float:
    """Mean absolute past move, pulled toward ``typical`` in logs with weight n / (n + 8) on history."""
    raw = card.get("past_moves_pct", [])
    if not isinstance(raw, list) or any(isinstance(x, bool) or not isinstance(x, int | float) for x in raw):
        raise CardError("past_moves_pct must be a list of numbers like [4.1, -2.0, 6.3]")
    moves = [abs(float(x)) / 100 for x in raw]
    if any(not math.isfinite(m) or m > 0.9 for m in moves):
        raise CardError("past_moves_pct: a move above 90% looks like a typing error")
    n = len(moves)
    if n == 0:
        notes.append("No past moves given, so the size rests on options alone.")
        return math.nan
    mean = sum(moves) / n
    if mean <= 0:
        raise CardError("past_moves_pct can't all be zero")
    if n < 4:
        notes.append(f"Only {n} past moves, so the past average is weak.")
    if typical is None:
        notes.append("No typical move in the settings, so past moves are used without shrinking.")
        return mean
    return float(rule.shrink_past(mean, n, typical))


def evaluate(card: dict, settings: dict) -> Result:
    """One card. Raises ``CardError`` for anything that must be fixed first."""
    _keys(card, CARD_KEYS, "card")
    _keys(settings, SETTING_KEYS, "settings")
    account = _num(settings, "account_value", "settings")
    old = settings.get("loss_cap_pct", "") != "" and settings.get("loss_budget_pct", "") == ""
    if settings.get("loss_cap_pct", "") != "" and not old:
        raise CardError("settings: fill in loss_budget_pct only (loss_cap_pct is its older name)")
    key = "loss_cap_pct" if old else "loss_budget_pct"
    budget = _num(settings, key, "settings") / 100
    if budget > 0.2:
        raise CardError(f"settings: {key} above 20 looks like a typing error")
    rate = _num(settings, "interest_rate_pct", "settings", strict=False) / 100
    typical = None
    if settings.get("typical_move_pct", "") != "":
        typical = _num(settings, "typical_move_pct", "settings") / 100
    symbol = str(card.get("symbol", "")).strip()
    if not symbol:
        raise CardError("card: fill in symbol")
    spot = _num(card, "share_price", "card")
    held = _num(card, "shares_held", "card", strict=False)
    notes: list[str] = []

    # timing
    t = _market_time(card.get("read_at", ""), "read_at")
    session, report = t.date(), _date(card, "report_date", "card")
    when = str(card.get("report_when", "")).strip().lower()
    if when not in ("after", "before"):
        raise CardError('card: report_when must be "after" (after the close) or "before" (before the open)')
    if not is_session(report):
        raise CardError(f"card: report_date {report} is not a trading day")
    window_end = next_session(report) if when == "after" else report
    last_good = report if when == "after" else None
    if session >= window_end or (last_good and session > last_good):
        raise CardError("the reading was taken after the report, so it can't be used")
    early = trading_days(session, window_end, HOLIDAYS) - 1
    if early:
        notes.append(f"Read {early} trading day(s) before the last possible day. A later reading is better.")
    if card.get("date_confirmed") is not True:
        notes.append("Report date not confirmed by the company. Check it before acting.")

    # dividend
    div_date, div = None, 0.0
    if card.get("dividend_date", "") != "" or card.get("dividend_amount", "") != "":
        div_date, div = _date(card, "dividend_date", "card"), _num(card, "dividend_amount", "card")
        if div > 0.1 * spot:
            raise CardError("card: dividend_amount is dollars per share; above 10% of the price looks wrong")

    # prices
    e1, q1, known1 = _leg_rows(card, "expiry_1", symbol, t, spot)
    e2, q2, known2 = _leg_rows(card, "expiry_2", symbol, t, spot)
    if e1 < window_end:
        raise CardError(f"expiry_1 {e1} ends before the stock can react; use the first one from {window_end}")
    gap = trading_days(e1, e2, HOLIDAYS)
    if gap < 4:
        raise CardError("expiry_2 must be about a week or more after expiry_1")
    kind = "monthly" if gap >= MONTHLY_GAP else "weekly"
    old_twice, more, passed = _recheck(card, t, spot)
    notes += more
    age = "checked" if (known1 and known2) or passed else "unknown"
    advanced = min(q1["strike"].nunique(), q2["strike"].nunique()) >= MIN_STRIKES
    if old_twice:
        age = "old"
        notes.append("The share price moved between your two readings but the option prices did not, so "
                     "they are old. Only past reports are used.")  # fmt: skip
    vols, agree, linked = [], advanced, True
    for name, e, part in (("expiry_1", e1, q1), ("expiry_2", e2, q2)):
        if old_twice:
            vols.append(None)
            continue
        if not part["usable"].all():
            why = [w for c, w in BAD_QUOTE.items() if part[c].any()] or ["see the numbers"]
            if part["q_stale"].any() or part["q_after_reference"].any():
                age = "old"
            notes.append(f"{name} prices are not usable ({', '.join(why)}), so only past reports are used.")
            vols.append(None)
            continue
        years = (e - session).days / 365
        D = math.exp(-rate * years)
        paid = div if div_date is not None and session < div_date <= e else 0.0
        s = build_slice(part, trading_days(session, e, HOLIDAYS) * DAY, D, carry_forward=(spot - paid) / D)
        off = abs(s.forward.carry_gap)
        half = float((part["ask"] - part["bid"]).groupby(part["strike"]).sum().min()) / 2 / spot
        if off > NOTE_SPOT_GAP + half:
            linked = False
            notes.append(
                f"{name}: the call and put imply a share price {s.forward.carry_gap:+.1%} off the one typed. "
                "Recheck the numbers, and read shares and options in the same minute; a dividend not "
                "entered or a borrowing fee can also cause this."
                + (" Only past reports are used." if off > MAX_SPOT_GAP else "")
            )
            if off > MAX_SPOT_GAP:
                vols.append(None)
                continue
        if part["strike"].nunique() > 1:
            bad = strike_problems(part, s, D, spot)
            if bad:
                agree = False
                notes.append(f"{name}: the strikes don't fit together ({'; '.join(bad)}). Recheck the "
                             "numbers. Only past reports are used.")  # fmt: skip
                vols.append(None)
                continue
        vols.append(s if math.isfinite(s.atm_vol) else None)
    if linked and all(vols):
        passed.append("call and put fit the share price")
    if agree and all(vols):
        passed.append("strikes agree with each other")
    if known1 and known2 and age == "checked":
        passed.append(f"quotes at most {MAX_AGE_MINUTES} minutes old")
    if age == "unknown":
        notes.append("No quote time given, so old option prices can't be ruled out.")

    # second events
    blocked = between = False
    for other, label in _other_events(card):
        if session < other <= e1:
            blocked = True
            notes.append(f"{label} on {other} comes before the first expiry, so the prices cover both.")
        elif e1 < other <= e2:
            between = True
            notes.append(f"{label} on {other} comes between the expiries, so the implied move may be low. "
                         "The larger of the two estimates is used.")  # fmt: skip

    implied = math.nan
    rel = 0.0
    if all(vols):
        a, b = vols
        m = two_expiry(a.atm_vol, a.T, b.atm_vol, b.T, err1=a.atm_vol_err, err2=b.atm_vol_err)
        if math.isfinite(m.sd) and m.sd >= MIN_HUMP * m.ordinary_daily_sd:
            implied = m.mean_abs
            if m.status == "noisy":
                notes.append("The bid-ask gaps are wide for this purpose, so the implied move is rough.")
            rel = math.hypot((m.sd_high - m.sd_low) / (2 * m.sd), MODEL_ERR[kind])
        else:
            notes.append(
                "These prices show no clear earnings move beyond ordinary days, so only past reports are "
                "used. Recheck the dates and prices."
            )
    past = past_average(card, typical, notes)
    have_o, have_p = math.isfinite(implied), math.isfinite(past)

    def weight_for(sd: float) -> float:
        return float(rule.max_weight(budget, sd))

    def shares_for(sd: float) -> int:
        return math.floor(weight_for(sd) * account / spot + 1e-9)

    past_only = shares_for(past / T4_ABS) if have_p else None
    if blocked or not (have_o or have_p):
        nan = math.nan
        return Result(symbol, implied, past, nan, nan, None, None, None, past_only, held, nan, kind,
                      "none", tuple(notes), budget, "advanced" if advanced else "simple", age,
                      tuple(passed))  # fmt: skip

    def average(options: float) -> float:
        both = float(rule.blend_abs(options, past))
        return max(both, past) if between else both

    if have_o and have_p:
        basis, avg, rel = "blend", average(implied), rel / 2
    elif have_o:
        basis, avg = "options_only", implied
    else:
        basis, avg, rel = "past_only", past, 0.0
    sd = float(rule.sd_from_abs(avg))
    larger = None
    if basis != "past_only":
        up = 1.25 * implied
        larger = shares_for(float(rule.sd_from_abs(average(up) if have_p else up)))
    shares = shares_for(sd)
    return Result(
        symbol=symbol,
        implied_abs=implied,
        past_abs=past,
        sd=sd,
        max_weight=weight_for(sd),
        shares=shares,
        shares_low=shares_for(sd * math.exp(rel)),
        shares_high=shares_for(sd * math.exp(-rel)),
        shares_past_only=past_only,
        shares_held=held,
        loss_at_held=TAIL * sd * held * spot / account,
        kind=kind,
        basis=basis,
        notes=tuple(notes),
        budget=budget,
        mode="advanced" if advanced else "simple",
        quote_age=age,
        checks=tuple(passed),
        shares_if_move_larger=larger,
        at_limit=rule.loss_profile(shares * spot / account, sd),
        at_held=rule.loss_profile(held * spot / account, sd),
    )


def verdict(r: Result) -> str:
    if r.shares is None:
        return "No size given. See the notes."
    ranged = r.kind == "monthly" and r.basis != "past_only"
    low, high = (r.shares_low, r.shares_high) if ranged else (r.shares, r.shares)
    fit = f"{low:,} to {high:,}" if ranged else f"{r.shares:,}"
    if r.shares_held == 0:
        return f"You hold none. The limit would be {fit} shares."
    if r.shares_held <= low:
        return f"Your {r.shares_held:,g} shares fit your loss budget. Nothing to change."
    if r.shares_held <= high:
        return f"Unclear: the limit is {fit} shares and you hold {r.shares_held:,g}."
    return f"Your {r.shares_held:,g} shares are more than your loss budget plans for. The limit is {fit}."


def render(r: Result) -> str:
    def pct(x: float) -> str:
        return f"{x:.1%}" if math.isfinite(x) else "not available"

    lines = [r.symbol, f"  {verdict(r)}"]
    lines.append(f"  Average move, options:      {pct(r.implied_abs)}")
    lines.append(f"  Average move, past reports: {pct(r.past_abs)}")
    if r.shares is not None:
        name = {"blend": "both", "past_only": "past reports only", "options_only": "options only"}[r.basis]
        lines.append(f"  Move SD used ({name}): {pct(r.sd)}")
        lines.append(f"  Largest position for a {r.budget:.1%} budget: {pct(r.max_weight)} of the account")
        if r.basis == "blend":
            lines.append(f"  Past reports alone would allow {r.shares_past_only:,} shares")
        if r.shares_if_move_larger is not None:
            lines.append(f"  If options understate the move by a fifth: {r.shares_if_move_larger:,} shares")
        if r.kind == "monthly" and r.basis != "past_only":
            lines.append("  Monthly expiries only, so the limit is a range.")
        cols = [r.at_limit] + ([r.at_held] if r.shares_held else [])
        size = "at the limit" + (f" / at your {r.shares_held:,g} shares" if r.shares_held else "")
        lines.append(f"  Loss as a share of the account, {size}:")
        for label, field, d in (
            (f"planned bad case (1 report in {round(1 / rule.TARGET_P_T4)} is worse)", "at_target", 2),
            ("average of those worse reports", "shortfall", 2),
            (f"1 report in {round(1 / rule.STRESS_P):,}", "stress", 2),
            ("most you can lose (the whole position)", "maximum", 1),
        ):
            lines.append(f"    {label}: " + " / ".join(f"{getattr(x, field):.{d}%}" for x in cols))
        lines.append(
            "  Those odds assume the move SD is right. When it is too low, big losses come more often."
        )
    lines.append(f"  Checked ({r.mode} mode): {'; '.join(r.checks) or 'nothing passed'}")
    if r.mode == "simple" and r.basis in ("blend", "options_only"):
        lines.append("  One strike can't show a call and put that are both old or both too low.")
    lines += [f"  Note: {n}" for n in r.notes]
    return "\n".join(lines)


SETTINGS_TEMPLATE = """\
# Private. Keep this folder out of the repository and shared folders.
account_value = ""        # dollars
loss_budget_pct = ""      # planned bad-case loss on one report, as % of the account; NOT a maximum
typical_move_pct = ""     # average past earnings move across all your holdings, in %; "" if unknown
interest_rate_pct = 4.0   # assumption; about the current Treasury bill rate
"""

CARD_TEMPLATE = """\
symbol = "{symbol}"
read_at = ""              # when you read the prices, New York time, like "2027-02-03 15:50"
report_date = ""          # like "2027-02-03"
report_when = ""          # "after" the close, or "before" the open (use "before" for midday reports)
date_confirmed = false    # true once the company has announced the date
share_price = ""
shares_held = ""
past_moves_pct = []       # last eight one-day report moves, like [4.1, -2.0, 6.3]

# Other big events before the second expiry, like [["2027-02-10", "court ruling"]]
other_events = []
dividend_date = ""        # only if the stock goes ex-dividend before the second expiry
dividend_amount = ""      # dollars per share

[expiry_1]                # first expiry after the stock can react
date = ""
quote_time = ""           # time shown beside the option prices, like "15:49"; "" if none is shown
{legs}
[expiry_2]                # next expiry at least a week later
date = ""
quote_time = ""
{legs}{recheck}"""

SIMPLE_LEGS = """\
strike = ""               # nearest to the share price
call_bid = ""
call_ask = ""
put_bid = ""
put_ask = ""
"""

ADVANCED_LEGS = """\
# strike, call bid, call ask, put bid, put ask: the nearest strike and at least one on each side
strikes = [
#  [95.0, 5.90, 6.10, 0.90, 0.95],
]
"""

RECHECK = """
[recheck]                 # optional: expiry_1's nearest strike again, 5 to 15 minutes later
read_at = ""
share_price = ""
call_bid = ""
call_ask = ""
put_bid = ""
put_ask = ""
"""


def blank_card(symbol: str, advanced: bool = False) -> str:
    legs = ADVANCED_LEGS if advanced else SIMPLE_LEGS
    return CARD_TEMPLATE.format(symbol=symbol, legs=legs, recheck=RECHECK if advanced else "")
