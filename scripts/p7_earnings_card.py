"""Turn prices read by hand on a broker's screen into a share limit for one earnings report.

python scripts/p7_earnings_card.py --new ZZZ       # writes a blank card (and settings.toml once)
python scripts/p7_earnings_card.py --new ZZZ --advanced   # the same, with room for several strikes
python scripts/p7_earnings_card.py ZZZ.toml        # reads the filled card and prints the limit

Reads and writes files in one private folder (default data/options_cards, which git ignores). It never
connects to anything and never places an order. Guide: docs/phase7/07_BROKER_READING_GUIDE.md
"""

from __future__ import annotations

import argparse
import re
import sys
import tomllib
from pathlib import Path

from pts.research.options_info.hand_card import (
    SETTINGS_TEMPLATE,
    CardError,
    blank_card,
    evaluate,
    render,
)


def load(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except FileNotFoundError:
        raise CardError(f"{path} not found") from None
    except tomllib.TOMLDecodeError as e:
        raise CardError(f"{path.name}: {e}") from None


def create(folder: Path, symbol: str, advanced: bool = False) -> list[Path]:
    """Write a blank card, and blank settings if there are none. Never overwrites."""
    if not re.fullmatch(r"[A-Za-z0-9.\-]{1,12}", symbol):
        raise CardError("symbol should be a ticker like ZZZ")
    folder.mkdir(parents=True, exist_ok=True)
    made = []
    if not (folder / "settings.toml").exists():
        (folder / "settings.toml").write_text(SETTINGS_TEMPLATE)
        made.append(folder / "settings.toml")
    n, card = 1, folder / f"{symbol.upper()}.toml"
    while card.exists():
        n += 1
        card = folder / f"{symbol.upper()}_{n}.toml"
    card.write_text(blank_card(symbol.upper(), advanced))
    return [*made, card]


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("cards", nargs="*", help="filled card files")
    p.add_argument("--new", metavar="SYMBOL")
    p.add_argument("--advanced", action="store_true", help="with --new: several strikes and a second reading")
    p.add_argument("--folder", type=Path, default=Path("data/options_cards"))
    a = p.parse_args(argv)
    if bool(a.cards) == bool(a.new):
        p.error("give a filled card, or --new SYMBOL")
    if a.advanced and not a.new:
        p.error("--advanced goes with --new; a filled card shows its own mode")
    try:
        if a.new:
            for f in create(a.folder, a.new, a.advanced):
                print(f"Created {f}")
            return 0
        settings = load(a.folder / "settings.toml")
    except CardError as e:
        print(f"Fix first: {e}", file=sys.stderr)
        return 1
    bad = 0
    for c in a.cards:
        path = Path(c) if Path(c).exists() else a.folder / c
        try:
            print(render(evaluate(load(path), settings)))
        except CardError as e:
            bad += 1
            print(f"{path.stem}\n  Fix first: {e}", file=sys.stderr)
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
