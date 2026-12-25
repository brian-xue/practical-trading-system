"""Corporate actions that become known after the session they belong to.

The forward record keeps what was known when each decision was made, so a bar that arrives late
(after its session's final data attempt) is never written into that session's ``data`` record.
If the late bar, or a later revision of a recorded bar, carries a split or a dividend that
differs from what the books applied, the books are wrong from that ex-date on. This module
computes the accounting correction:

- ``ca_correction:{symbol}:{ex_session}:{n}`` is a separate, immutable event, recorded in the
  session ``S`` in which the difference is first seen, before that session's data is validated.
  ``n`` counts corrections for the same symbol and ex-date, so a provider that changes the record
  again produces another correction relative to the last one, never a second copy of the same.
- It holds, per portfolio, the change to shares and cash that turns what was applied at the
  ex-date (by the book or earlier corrections) into what the corrected action gives, for the
  shares held at the close before the ex-date, and the ratio by which a mark taken before the
  ex-date must be divided.
- The book of session ``S`` applies it first, before ``S``'s own corporate actions, fills and
  marks. Decisions before ``S`` are not changed, and no decision is made again: the correction
  affects only what later decisions see.

The formulas match ``Book.apply_corporate_action``: shares ``floor(held x split)``, the fractional
remainder paid as cash at the ex-date close, and the dividend paid on the shares after the split.
"""

from __future__ import annotations

import math
from datetime import date

from pts.ops.calendar import MarketCalendar

EPS = 1e-9


def ca_of(bar: dict | None) -> tuple[float, float]:
    if bar is None:
        return 1.0, 0.0
    return float(bar.get("split_factor") or 1.0), float(bar.get("div_cash") or 0.0)


def same_ca(a: tuple[float, float], b: tuple[float, float]) -> bool:
    return abs(a[0] - b[0]) <= 1e-9 * max(1.0, abs(a[0])) and abs(a[1] - b[1]) <= 1e-9 * max(1.0, abs(a[1]))


def entitlement(held: int, split: float, div: float, close: float) -> tuple[int, float]:
    """(shares after the ex-date, cash paid at the ex-date) for ``held`` shares."""
    if held == 0:
        return 0, 0.0
    new = held * split
    whole = math.floor(new + EPS)
    frac = new - whole
    cash = (frac * close if frac > EPS else 0.0) + div * whole
    return whole, cash


def corrections_for(ledger, symbol: str, ex: str, before_seq: int | None = None) -> list[dict]:
    out = []
    for rec in ledger.of_kind("ca_correction"):
        if before_seq is not None and rec["seq"] >= before_seq:
            continue
        p = rec["payload"]
        if p["symbol"] == symbol and p["ex_session"] == ex:
            out.append(p)
    return out


def effective_ca(ledger, symbol: str, ex: str, before_seq: int | None = None) -> tuple[float, float]:
    prior = corrections_for(ledger, symbol, ex, before_seq)
    if prior:
        c = prior[-1]["corrected"]
        return float(c["split_factor"]), float(c["div_cash"])
    data = ledger.payload(f"data:{ex}")
    return ca_of(data["bars"].get(symbol) if data else None)


def mark_session(cal: MarketCalendar, s_prev: date, age: int) -> date:
    d = s_prev
    for _ in range(age):
        d = cal.prev_session(d)
    return d


def build_correction(
    ledger,
    cal: MarketCalendar,
    portfolios: list[str],
    start: date,
    symbol: str,
    ex: str,
    served: dict,
    apply_session: date,
    source_revision: str,
    before_seq: int | None = None,
) -> dict | None:
    """The correction for a served bar whose corporate action differs from the effective one, or
    None when nothing differs or the books it depends on are not recorded yet."""
    new = ca_of(served)
    old = effective_ca(ledger, symbol, ex, before_seq)
    if same_ca(new, old):
        return None
    ex_d = date.fromisoformat(ex)
    prev_s = cal.prev_session(apply_session)
    prior = corrections_for(ledger, symbol, ex, before_seq)
    ratio = new[0] / old[0]
    out = {}
    for name in sorted(portfolios):
        book_ex = ledger.payload(f"book:{name}:{ex}")
        book_prev = ledger.payload(f"book:{name}:{prev_s}")
        if book_ex is None or book_prev is None:
            return None
        if ex_d == start:
            held = 0
        else:
            before = ledger.payload(f"book:{name}:{cal.prev_session(ex_d)}")
            if before is None:
                return None
            held = int(before["book"]["shares"].get(symbol, 0))
        shares_applied, cash_applied = 0, 0.0
        for ca in book_ex["corporate_actions"]:
            if ca["symbol"] == symbol:
                shares_applied += int(ca.get("shares_after", ca["shares_before"])) - int(ca["shares_before"])
                cash_applied += float(ca.get("cash_in_lieu", 0.0)) + float(ca.get("dividend_cash", 0.0))
        for p in prior:
            e = p["portfolios"][name]
            shares_applied += int(e["shares_delta"])
            cash_applied += float(e["cash_delta"])
        whole, cash = entitlement(held, new[0], new[1], float(served["close"]))
        mark_ratio = 1.0
        b = book_prev["book"]
        if symbol in b["marks"] and abs(ratio - 1.0) > EPS:
            if mark_session(cal, prev_s, int(b["mark_age"].get(symbol, 0))) < ex_d:
                mark_ratio = ratio
        out[name] = {
            "held_before_ex": held,
            "shares_delta": (whole - held) - shares_applied,
            "cash_delta": round(cash - cash_applied, 6),
            "mark_ratio": mark_ratio,
        }
    return {
        "symbol": symbol,
        "ex_session": ex,
        "previous": {"split_factor": old[0], "div_cash": old[1]},
        "corrected": {"split_factor": new[0], "div_cash": new[1], "close_on_ex": float(served["close"])},
        "apply_session": apply_session.isoformat(),
        "source_revision": source_revision,
        "portfolios": out,
    }


def apply_corrections(book, orders: list[dict], entries: list[dict]) -> list[dict]:
    """Apply recorded corrections to a book (in place) before the session's own events."""
    applied = []
    for e in entries:
        sym, d = e["symbol"], e["portfolio_entry"]
        q = book.shares.get(sym, 0) + int(d["shares_delta"])
        if q < 0:
            raise ValueError(f"{book.portfolio}: correction {e['key']} leaves {q} {sym}; needs manual review")
        book.shares[sym] = q
        book.cash += float(d["cash_delta"])
        r = float(d["mark_ratio"])
        if r != 1.0:
            if sym in book.marks:
                book.marks[sym] = book.marks[sym] / r
            for o in orders:
                if o["symbol"] == sym:
                    o["qty"] = int(o["qty"] * r + EPS)
                    o["ref_close"] = o["ref_close"] / r
        applied.append(
            {
                "key": e["key"],
                "symbol": sym,
                **{k: d[k] for k in ("shares_delta", "cash_delta", "mark_ratio")},
            }
        )
    return applied
