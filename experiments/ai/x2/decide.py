"""X2 decision across models (revision 5.4): reads the per-model summaries that ``run.py`` wrote
(``x2_<adapter>_<model>.summary.json`` or any paths given) and applies the protocol's decision
rules with ``pts.ai_eval.scoring.x2_decision``. Models are ranked cheapest first by list price for
one typical item (2,000 tokens in, 300 out). Free: it reads files only.

    uv run python experiments/ai/x2/decide.py runs/ai/out/x2_*.summary.json
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))

from pts.ai_eval.prices import PRICES, call_cost
from pts.ai_eval.scoring import x2_decision


def model_of(path: Path) -> str:
    stem = path.name.removesuffix(".summary.json")
    for m in sorted(PRICES, key=len, reverse=True):
        if re.search(rf"(^|_){re.escape(m)}$", stem):
            return m
    raise SystemExit(f"cannot tell the model from {path.name}")


def main(argv=None) -> dict:
    ap = argparse.ArgumentParser()
    ap.add_argument("summaries", nargs="+", type=Path)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args(argv)
    sums = {model_of(p): json.loads(p.read_text()) for p in a.summaries}
    order = sorted(sums, key=lambda m: call_cost(m, 2000, 300))
    res = {"cost_order": order, **x2_decision(sums, order)}
    text = json.dumps(res, indent=1)
    if a.out:
        a.out.write_text(text)
    print(text)
    return res


if __name__ == "__main__":
    main()
