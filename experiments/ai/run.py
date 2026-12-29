"""Run X1 or X2 with one adapter and score it.

Offline (free, default):
  uv run python experiments/ai/run.py --exp x1 --synthetic --adapter mock-noisy
  uv run python experiments/ai/run.py --exp x2 --synthetic --adapter mock-noisy
Replay a saved run:      --adapter recorded --recorded runs/ai/x1/out/claude-haiku-5-5.jsonl
Paid (needs the owner's approval, PTS_AI_EVAL_ALLOW_PAID=1, a sealed protocol and a cap):
  uv run python experiments/ai/run.py --exp x1 --data runs/ai/x1 --adapter anthropic \
      --model claude-haiku-5-5 --cap-usd 2.00 --live
"""

from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from freeze import verify  # noqa: E402

from pts.ai_eval.adapters import AnthropicAdapter, MockAdapter, RecordedAdapter  # noqa: E402
from pts.ai_eval.baselines import regex_x1  # noqa: E402
from pts.ai_eval.budget import Budget  # noqa: E402
from pts.ai_eval.runner import load_prompt, run_x1, run_x2  # noqa: E402
from pts.ai_eval.scoring import GoldField  # noqa: E402
from pts.ai_eval.synthetic import x1_filing, x2_items  # noqa: E402


def _x1_answer(gold: list[GoldField], doc: str, rng: random.Random, noisy: bool) -> str:
    """Mock model: copies gold, and when noisy injects the error types X1 must catch."""
    fields = {}
    for g in gold:
        quote = next(
            (ln for ln in doc.splitlines() if g.quote_contains and g.quote_contains in ln),
            doc.splitlines()[3],
        )
        rec = {
            "status": g.status,
            "value": g.value,
            "unit": g.unit,
            "period": g.period,
            "quote": quote if g.status == "found" else None,
        }
        if noisy:
            u = rng.random()
            if g.status == "not_stated" and u < 0.15:
                rec = {
                    "status": "found",
                    "value": 123.0,
                    "unit": "USD_millions",
                    "period": None,
                    "quote": quote,
                }
            elif g.status == "found" and g.kind == "numeric" and u < 0.05:
                rec["unit"] = "USD"  # forgot "in thousands"
            elif g.status == "found" and u < 0.08:
                rec = {"status": "not_stated", "value": None, "unit": None, "period": None, "quote": None}
        fields[g.field_id] = rec
    return json.dumps({"fields": fields})


def _x2_answer(it: dict, rng: random.Random, noisy: bool) -> str:
    sev = it["gold_severity"]
    if noisy:
        u = rng.random()
        if sev == 3 and u < 0.2:
            sev = 1
        elif it.get("hard_negative") and u < 0.3:
            sev = 2
    return json.dumps({"severity": sev, "category": "mock", "reason": "mock", "quote": None})


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", choices=["x1", "x2"], required=True)
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--data")
    ap.add_argument(
        "--adapter",
        choices=["mock-perfect", "mock-noisy", "regex", "recorded", "anthropic"],
        default="mock-noisy",
    )
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--recorded")
    ap.add_argument("--cap-usd", type=float, default=0.0)
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--out", default="runs/ai/dry")
    ap.add_argument("--n", type=int, default=24)
    a = ap.parse_args(argv)
    out = Path(a.out)
    rng = random.Random(7)

    if a.exp == "x1":
        if not a.synthetic:
            raise SystemExit("real X1 items load from --data after build_dataset/make_gold/freeze")
        items = [x1_filing(i) for i in range(a.n)]
        by_id = {fid: (doc, gold) for fid, doc, gold in items}
    else:
        items = x2_items(max(a.n, 56))
        by_id = {it["item_id"]: it for it in items}

    def responder(req):
        if a.exp == "x1":
            doc, gold = by_id[req.item_id]
            if a.adapter == "regex":
                return regex_x1(doc, [g.field_id for g in gold])
            return _x1_answer(gold, doc, rng, a.adapter == "mock-noisy")
        return _x2_answer(by_id[req.item_id], rng, a.adapter == "mock-noisy")

    budget = Budget(cap_usd=a.cap_usd, log_path=out / f"{a.exp}_cost_log.jsonl")
    if a.adapter == "anthropic":
        if a.synthetic:
            raise SystemExit("paid runs use real, sealed data only")
        bad = verify(a.exp, Path(a.data))
        if bad:
            raise SystemExit(f"sealed protocol changed: {bad}")
        adapter = AnthropicAdapter(a.model, live=a.live)
    elif a.adapter == "recorded":
        adapter = RecordedAdapter(a.recorded, a.model)
    else:
        adapter = MockAdapter(responder, as_model=a.model)

    sysmsg, tmpl = load_prompt(a.exp, "system.txt"), load_prompt(a.exp, "user.txt")
    path = out / f"{a.exp}_{a.adapter}_{a.model}.jsonl"
    if a.exp == "x1":
        res = run_x1(items, adapter, budget, path, system=sysmsg, template=tmpl)
    else:
        res = run_x2(items, adapter, budget, path, system=sysmsg, template=tmpl)
    print(json.dumps(res["summary"], indent=1, default=str))
    print(f"spent ${budget.spent_usd:.4f} of ${budget.cap_usd:.2f}; log {budget.log_path}")


if __name__ == "__main__":
    main()
