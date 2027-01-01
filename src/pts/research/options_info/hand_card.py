"""Earnings-move card from prices read by hand on a broker's screen.

Input is a handful of typed numbers; output is a move size and the most shares that fit inside a loss
cap the user sets. It gives a limit on size, never a direction and never a reason to buy more.

Rule (docs/phase7/04_USE_CASES.md, use 1; working assumptions, not tuned and not frozen):
largest position = cap / (1.65 x move SD), where the SD is the equal-weight log blend of the
option-implied move and the name's past moves, shrunk toward the average of all holdings.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

import pandas as pd

from .chain import NY, flag_quotes, normalize, trading_days
from .events import DAY, two_expiry
from .surface import build_slice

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

T4_ABS = 1.0 / math.sqrt(2.0)  # E|x| / SD for a Student-t with 4 degrees of freedom
TAIL = 1.65
# Error of the extracted move besides quote width (log SD), from the audit simulations (doc 02, item 3).
MODEL_ERR = {"weekly": 0.045, "monthly": 0.175}
MONTHLY_GAP = 11  # trading days between the two expiries above which the name has no weekly pair
MIN_HUMP = 1.5  # an earnings move below this many ordinary days is more likely a wrong date or price
MAX_SPOT_GAP = 0.01  # parity forward against share price plus interest

BAD_QUOTE = {"q_wide": "bid and ask too far apart", "q_zero_bid": "no bid", "q_sub_tick": "price near zero"}
QUOTES = ("call_bid", "call_ask", "put_bid", "put_ask")
LEG_KEYS = {"date", "strike", *QUOTES}
CARD_KEYS = {
    "symbol", "read_at", "report_date", "report_when", "date_confirmed", "share_price", "shares_held",
    "past_moves_pct", "other_event_date", "other_event_name", "expiry_1", "expiry_2",
    "decision_shares", "actual_move_pct",
}  # fmt: skip
SETTING_KEYS = {"account_value", "loss_cap_pct", "typical_move_pct", "interest_rate_pct"}


class CardError(ValueError):
    """The card can't be used as typed. The message says what to fix."""


@dataclass(frozen=True)
class Result:
    symbol: str
    implied_abs: float  # average move options imply; NaN when unusable
    past_abs: float  # average past move after shrinking; NaN without past moves
    sd: float  # SD used for the size; NaN when no size is given
    max_weight: float
    shares: int | None  # most shares inside the cap; None when no size is given
    shares_low: int | None  # range from the error of the reading
    shares_high: int | None
    shares_past_only: int | None
    shares_held: float
    loss_at_held: float  # share of the account lost in a 1.65 SD fall at the present size
    kind: str  # weekly | monthly
    basis: str  # blend | past_only | options_only | none
    notes: tuple = ()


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


def _read_time(card: dict) -> datetime:
    v = card.get("read_at", "")
    try:
        t = v if isinstance(v, datetime) else datetime.strptime(str(v).strip(), "%Y-%m-%d %H:%M")
    except ValueError:
        raise CardError('read_at must be New York time like "2027-02-03 15:50"') from None
    t = t.replace(tzinfo=NY) if t.tzinfo is None else t.astimezone(NY)
    if t.year not in CALENDAR_YEARS:
        raise CardError(f"read_at is outside the built-in market calendar {CALENDAR_YEARS}")
    if not is_session(t.date()):
        raise CardError("read_at is not a trading day")
    close = time(13, 0) if t.date() in EARLY_CLOSE else time(16, 0)
    if not time(9, 30) <= t.time() < close:
        raise CardError(f"read_at must be while the market is open (9:30 to {close:%H:%M} New York time)")
    return t


def _leg_rows(card: dict, name: str, symbol: str, t: datetime, spot: float) -> tuple[date, list[dict]]:
    leg = card.get(name)
    if not isinstance(leg, dict):
        raise CardError(f"{name} is missing")
    _keys(leg, LEG_KEYS, name)
    e, k = _date(leg, "date", name), _num(leg, "strike", name)
    if not is_session(e):
        raise CardError(f"{name}: {e} is not a trading day")
    if abs(k / spot - 1) > 0.05:
        raise CardError(f"{name}: strike {k:g} is more than 5% from the share price; use the nearest one")
    q = {x: _num(leg, x, name, strict=False) for x in QUOTES}
    for side in ("call", "put"):
        b, a = q[f"{side}_bid"], q[f"{side}_ask"]
        if b > a:
            raise CardError(f"{name}: {side} bid {b:g} is above the ask {a:g}")
    rows = [
        {
            "symbol": symbol, "session": t.date(), "expiry": e, "strike": k, "right": side,
            "bid": q[f"{side}_bid"], "ask": q[f"{side}_ask"], "underlying": spot, "quote_time": t,
        }
        for side in ("call", "put")
    ]  # fmt: skip
    return e, rows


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
    w = n / (n + 8)
    return math.exp(w * math.log(mean) + (1 - w) * math.log(typical))


def evaluate(card: dict, settings: dict) -> Result:
    """One card. Raises ``CardError`` for anything that must be fixed first."""
    _keys(card, CARD_KEYS, "card")
    _keys(settings, SETTING_KEYS, "settings")
    account = _num(settings, "account_value", "settings")
    cap = _num(settings, "loss_cap_pct", "settings") / 100
    if cap > 0.2:
        raise CardError("settings: loss_cap_pct above 20 looks like a typing error")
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
    t = _read_time(card)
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

    # prices
    e1, r1 = _leg_rows(card, "expiry_1", symbol, t, spot)
    e2, r2 = _leg_rows(card, "expiry_2", symbol, t, spot)
    if e1 < window_end:
        raise CardError(f"expiry_1 {e1} ends before the stock can react; use the first one from {window_end}")
    if trading_days(e1, e2, HOLIDAYS) < 4:
        raise CardError("expiry_2 must be about a week or more after expiry_1")
    gap = trading_days(e1, e2, HOLIDAYS)
    kind = "monthly" if gap >= MONTHLY_GAP else "weekly"
    q = flag_quotes(normalize(pd.DataFrame(r1 + r2), {}, source="hand", time_basis="quote"))
    vols = []
    for name, e in (("expiry_1", e1), ("expiry_2", e2)):
        part = q[q["expiry"] == e]
        if not part["usable"].all():
            why = [w for c, w in BAD_QUOTE.items() if part[c].any()] or ["see the numbers"]
            notes.append(f"{name} prices are not usable ({', '.join(why)}), so only past reports are used.")
            vols.append(None)
            continue
        years = (e - session).days / 365
        s = build_slice(part, trading_days(session, e, HOLIDAYS) * DAY, math.exp(-rate * years),
                        carry_forward=spot * math.exp(rate * years))  # fmt: skip
        if abs(s.forward.carry_gap) > MAX_SPOT_GAP:
            notes.append(
                f"{name}: the call and put imply a share price {s.forward.carry_gap:+.1%} off the one typed. "
                "Recheck the numbers; a dividend or a borrowing fee can also cause this."
            )
        vols.append(s if math.isfinite(s.atm_vol) else None)

    # second events
    blocked = False
    if card.get("other_event_date", "") != "":
        other = _date(card, "other_event_date", "card")
        label = str(card.get("other_event_name", "") or "another event")
        if session < other <= e1:
            blocked = True
            notes.append(f"{label} on {other} comes before the first expiry, so the prices cover both.")
        elif e1 < other <= e2:
            notes.append(f"{label} on {other} comes between the expiries, so the implied move may be low.")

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
        return min(1.0, cap / (TAIL * sd))

    def shares_for(sd: float) -> int:
        return math.floor(weight_for(sd) * account / spot + 1e-9)

    past_only = shares_for(past / T4_ABS) if have_p else None
    if blocked or not (have_o or have_p):
        nan = math.nan
        return Result(symbol, implied, past, nan, nan, None, None, None, past_only, held, nan, kind,
                      "none", tuple(notes))  # fmt: skip
    if have_o and have_p:
        basis, avg, rel = "blend", math.sqrt(implied * past), rel / 2
    elif have_o:
        basis, avg = "options_only", implied
    else:
        basis, avg, rel = "past_only", past, 0.0
    sd = avg / T4_ABS
    return Result(
        symbol=symbol,
        implied_abs=implied,
        past_abs=past,
        sd=sd,
        max_weight=weight_for(sd),
        shares=shares_for(sd),
        shares_low=shares_for(sd * math.exp(rel)),
        shares_high=shares_for(sd * math.exp(-rel)),
        shares_past_only=past_only,
        shares_held=held,
        loss_at_held=TAIL * sd * held * spot / account,
        kind=kind,
        basis=basis,
        notes=tuple(notes),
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
        return f"Your {r.shares_held:,g} shares fit inside your cap. Nothing to change."
    if r.shares_held <= high:
        return f"Unclear: the limit is {fit} shares and you hold {r.shares_held:,g}."
    return f"Your {r.shares_held:,g} shares could lose more than your cap. The limit is {fit} shares."


def render(r: Result) -> str:
    def pct(x: float) -> str:
        return f"{x:.1%}" if math.isfinite(x) else "not available"

    lines = [r.symbol, f"  {verdict(r)}"]
    lines.append(f"  Average move, options:      {pct(r.implied_abs)}")
    lines.append(f"  Average move, past reports: {pct(r.past_abs)}")
    if r.shares is not None:
        name = {"blend": "both", "past_only": "past reports only", "options_only": "options only"}[r.basis]
        lines.append(f"  Move SD used ({name}): {pct(r.sd)}")
        lines.append(f"  Largest position inside the cap: {pct(r.max_weight)} of the account")
        if r.shares_held:
            lines.append(f"  Bad-case loss at your present size: {r.loss_at_held:.2%} of the account")
        if r.basis == "blend":
            lines.append(f"  Past reports alone would allow {r.shares_past_only:,} shares")
        if r.kind == "monthly" and r.basis != "past_only":
            lines.append("  Monthly expiries only, so the limit is a range.")
    lines += [f"  Note: {n}" for n in r.notes]
    return "\n".join(lines)


SETTINGS_TEMPLATE = """\
# Private. Keep this folder out of the repository and shared folders.
account_value = ""        # dollars
loss_cap_pct = ""         # most you accept losing on one report, as % of the account
typical_move_pct = ""     # average past earnings move across all your holdings, in %; "" if unknown
interest_rate_pct = 4.0   # assumption; about the current Treasury bill rate
"""

CARD_TEMPLATE = """\
symbol = "{symbol}"
read_at = ""              # New York time, like "2027-02-03 15:50"
report_date = ""          # like "2027-02-03"
report_when = ""          # "after" the close, or "before" the open (use "before" for midday reports)
date_confirmed = false    # true once the company has announced the date
share_price = ""
shares_held = ""
past_moves_pct = []       # last eight one-day report moves, like [4.1, -2.0, 6.3]

# Another big event before the second expiry (court ruling, drug decision, investor day), if any
other_event_date = ""
other_event_name = ""

[expiry_1]                # first expiry after the stock can react
date = ""
strike = ""               # nearest to the share price
call_bid = ""
call_ask = ""
put_bid = ""
put_ask = ""

[expiry_2]                # next expiry at least a week later
date = ""
strike = ""
call_bid = ""
call_ask = ""
put_bid = ""
put_ask = ""
"""
