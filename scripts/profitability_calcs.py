"""Illustrative calculations for the profitability-first review (no market data, no backtest).

Every input is an assumption, printed with the output. Run: uv run python scripts/profitability_calcs.py
"""

from __future__ import annotations

import math

CAPITAL = [10_000, 50_000, 100_000, 500_000, 1_000_000]


def pct(x: float) -> str:
    return f"{100 * x:.2f}%"


def breakeven() -> None:
    print("## 1. Break-even extra return to cover operating cost\n")
    print("Required extra net return a year = (cash cost + hours x value of an hour) / capital.\n")
    scen = [
        ("Hobby: 50 h, time valued at $0, $0 cash", 50, 0, 0),
        ("Light upkeep: 50 h at $50/h, $300 cash", 50, 50, 300),
        ("Active research: 250 h at $50/h, $300 cash", 250, 50, 300),
        ("Active research: 250 h at $100/h, $300 cash", 250, 100, 300),
        ("Active + paid data: 250 h at $50/h, $3,000 cash", 250, 50, 3000),
    ]
    print("| Scenario | " + " | ".join(f"${c:,}" for c in CAPITAL) + " |")
    print("|---|" + "---|" * len(CAPITAL))
    for name, h, rate, cash in scen:
        cost = h * rate + cash
        cells = [pct(cost / c) if cost else "0" for c in CAPITAL]
        print(f"| {name} (${cost:,}/yr) | " + " | ".join(cells) + " |")
    print()
    print("Dollar value of a 1% a year net edge: " + ", ".join(f"${c:,} -> ${c // 100:,}" for c in CAPITAL))
    print()


def detection() -> None:
    print("## 2. Years of live record needed to tell an edge from luck\n")
    print("t = IR x sqrt(years); years for t = 2 is (2 / IR)^2 (iid annual returns assumed).\n")
    print("| Information ratio | Years for t = 2 | Years for t = 3 |")
    print("|---|---|---|")
    for ir in (0.1, 0.2, 0.3, 0.5, 0.75, 1.0):
        print(f"| {ir} | {(2 / ir) ** 2:.0f} | {(3 / ir) ** 2:.0f} |")
    print()


def growth() -> None:
    print("## 3. Leverage and long-run growth under parameter uncertainty\n")
    print("Log growth g(f) = r + f*(mu - r) - f^2 sigma^2 / 2 (continuous approximation).")
    print("Assumed: cash r = 1% real, sigma = 17%. The premium mu - r is unknown; three cases.\n")
    r, s = 0.01, 0.17
    fs = (0.5, 1.0, 1.5, 2.0)
    print("| True premium | Growth-optimal f | " + " | ".join(f"g at f = {f}" for f in fs) + " |")
    print("|---|---|" + "---|" * len(fs))
    for prem in (0.02, 0.04, 0.06):
        fstar = prem / s**2
        cells = [pct(r + f * prem - f * f * s * s / 2) for f in fs]
        print(f"| {pct(prem)} | {fstar:.2f} | " + " | ".join(cells) + " |")
    print()
    print("Borrowing is assumed at the cash rate, which is optimistic for an individual.")
    print("Reading: at a 2% premium, 2x leverage grows slower than cash; at 4%, 2x is below 1x and")
    print("1.5x adds 0.2 points. Leverage pays only if the premium is large and sigma is known.\n")


def taxes() -> None:
    print("## 4. Tax drag of turnover in a taxable account (illustration, not tax advice)\n")
    print("Assumed: 7% a year pre-tax return, 30 years, $100 start. Short-term rate 35%,")
    print("long-term rate 15% (rates are placeholders; the actual ones depend on the investor).\n")
    R, T = 0.07, 30
    hold = 100 * (1 + R) ** T
    hold_after = hold - 0.15 * (hold - 100)
    st = 100 * (1 + R * (1 - 0.35)) ** T
    lt = 100 * (1 + R * (1 - 0.15)) ** T
    print("| Approach | Ending value | Equivalent after-tax return |")
    print("|---|---|---|")
    for name, v in (
        ("Buy and hold, pay 15% once at the end", hold_after),
        ("All gains realised yearly at 15% (long-term)", lt),
        ("All gains realised yearly at 35% (short-term)", st),
    ):
        print(f"| {name} | ${v:,.0f} | {pct((v / 100) ** (1 / T) - 1)} |")
    print()
    print("A short-term trading strategy must beat buy and hold by about "
          f"{pct(((hold_after / 100) ** (1 / T) - 1) / (1 - 0.35) - R)} a year pre-tax just to tie,")
    print("under these placeholder rates. In a tax-advantaged account this gap disappears.\n")


def gap() -> None:
    print("## 5. What a measured behaviour gap costs over time\n")
    print("Morningstar (Mind the Gap 2026): investors earned 1.2 points a year less than their funds")
    print("over 2016-2025. Effect of a 1.2-point gap on a 7% return over 30 years:\n")
    a = (1.07) ** 30
    b = (1.058) ** 30
    print(f"Ending multiple 7.0%: {a:.2f}x; 5.8%: {b:.2f}x; shortfall {pct(1 - b / a)} of final wealth.\n")


if __name__ == "__main__":
    print("# Profitability review: illustrative calculations\n")
    print("All inputs are assumptions. No market data is read; nothing here is a backtest.\n")
    breakeven()
    detection()
    growth()
    taxes()
    gap()
