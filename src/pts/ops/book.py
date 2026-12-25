"""Shadow portfolio books: cash, whole shares and last valid marks.

A book changes only through four kinds of event, each stored in the ledger:

1. corporate actions on the ex-date, applied to shares held at the previous close
   (split: shares x factor, a fractional remainder paid in cash at the session's close;
   dividend: cash += dividend per share x shares, credited on the ex-date as an
   approximation of the later payment date);
2. fills at the session's open (orders decided at the previous close);
3. external cash flows (none in the initial portfolios; all capital is present at start);
4. marks at the session's close. A missing or rejected close keeps the last valid mark and
   increases its age; nothing is ever valued at zero (Phase 3 price policy).

``Book.to_dict`` is stored in every mark record, so any session's state can be read directly,
and ``replay`` recomputes it from the events to check the stored snapshots.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field


@dataclass
class Book:
    portfolio: str
    cash: float
    shares: dict[str, int] = field(default_factory=dict)
    marks: dict[str, float] = field(default_factory=dict)
    mark_age: dict[str, int] = field(default_factory=dict)

    def value(self, sym: str) -> float:
        q = self.shares.get(sym, 0)
        if q == 0:
            return 0.0
        px = self.marks.get(sym)
        if px is None:
            raise ValueError(f"{self.portfolio}: holding {q} {sym} with no mark")
        return q * px

    def holdings_value(self) -> float:
        return sum(self.value(s) for s in self.shares)

    def equity(self) -> float:
        return self.cash + self.holdings_value()

    def weights(self) -> dict[str, float]:
        eq = self.equity()
        return {s: (self.value(s) / eq if eq > 0 else 0.0) for s in sorted(self.shares) if self.shares[s]}

    def copy(self) -> Book:
        return Book(self.portfolio, self.cash, dict(self.shares), dict(self.marks), dict(self.mark_age))

    def to_dict(self) -> dict:
        return {
            "portfolio": self.portfolio,
            "cash": round(self.cash, 6),
            "shares": {s: int(q) for s, q in sorted(self.shares.items()) if q},
            "marks": {s: round(p, 6) for s, p in sorted(self.marks.items())},
            "mark_age": {s: int(a) for s, a in sorted(self.mark_age.items())},
        }

    @classmethod
    def from_dict(cls, d: dict) -> Book:
        return cls(
            d["portfolio"],
            float(d["cash"]),
            {s: int(q) for s, q in d["shares"].items()},
            {s: float(p) for s, p in d["marks"].items()},
            {s: int(a) for s, a in d["mark_age"].items()},
        )

    # -- events ----------------------------------------------------------------------------
    def apply_corporate_action(self, sym: str, split: float, div: float, close: float) -> dict | None:
        held = self.shares.get(sym, 0)
        if held == 0 or (split == 1.0 and div == 0.0):
            return None
        out: dict = {"symbol": sym, "shares_before": held}
        if split != 1.0:
            new = held * split
            whole = math.floor(new + 1e-9)
            frac = new - whole
            self.shares[sym] = whole
            cash_in_lieu = frac * close if frac > 1e-9 else 0.0
            self.cash += cash_in_lieu
            if sym in self.marks:
                self.marks[sym] = self.marks[sym] / split
            out.update(split_factor=split, shares_after=whole, cash_in_lieu=round(cash_in_lieu, 6))
        if div:
            amount = div * self.shares.get(sym, 0)
            self.cash += amount
            out.update(dividend_per_share=div, dividend_cash=round(amount, 6))
        return out

    def apply_fill(self, fill: dict) -> None:
        sym, qty, px, fee = fill["symbol"], int(fill["qty"]), float(fill["price"]), float(fill["fee"])
        if fill["side"] == "buy":
            self.shares[sym] = self.shares.get(sym, 0) + qty
            self.cash -= qty * px + fee
        else:
            if qty > self.shares.get(sym, 0):
                raise ValueError(f"{self.portfolio}: selling {qty} {sym}, holding {self.shares.get(sym, 0)}")
            self.shares[sym] = self.shares.get(sym, 0) - qty
            self.cash += qty * px - fee
        if self.cash < -1e-6:
            raise ValueError(f"{self.portfolio}: cash {self.cash:.2f} after fill {fill}")

    def apply_marks(self, closes: dict[str, float], universe: list[str]) -> list[str]:
        """Update marks; return symbols carried (no valid close this session)."""
        carried = []
        for sym in universe:
            if sym in closes:
                self.marks[sym] = float(closes[sym])
                self.mark_age[sym] = 0
            elif sym in self.marks:
                self.mark_age[sym] = self.mark_age.get(sym, 0) + 1
                carried.append(sym)
        return carried
