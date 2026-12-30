"""Run X1 or X2 with one adapter and score it (revision 5.1).

Offline (free, default):
  uv run python experiments/ai/run.py --exp x1 --synthetic --adapter mock-noisy
  uv run python experiments/ai/run.py --exp x2 --synthetic --adapter mock-noisy
  uv run python experiments/ai/run.py --exp x1 --data runs/ai/x1 --adapter mock-perfect  # real data, no calls
  uv run python experiments/ai/run.py --exp x2 --data runs/ai/x2 --adapter regex          # the rule baseline
Replay a saved run:  --adapter recorded --recorded runs/ai/out/x1_claude-haiku-5-5.jsonl
Paid (needs the owner's approval, PTS_AI_EVAL_ALLOW_PAID=1, the provider's key variable set in the
owner's own shell, a sealed protocol and a monthly cap):
  uv run python experiments/ai/run.py --exp x1 --data runs/ai/x1 --adapter anthropic \
      --model claude-haiku-5-5 --batch --month-cap-usd 10 --cap-usd 2.00 --live

Resend only answers cut off by the answer cap (revision 5.3; paid, the same approvals apply; nothing
is sent if more than --resend-truncated items qualify; each resend doubles the item's cap once):
  uv run python experiments/ai/run.py --exp x1 --data runs/ai/x1 --adapter anthropic \
      --model claude-haiku-5-5 --resend-truncated 5 --month-cap-usd 10 --cap-usd 0.50 --live

Every paid call is written to one ledger shared by all runs (runs/ai/spend_ledger.jsonl), and
--month-cap-usd caps that ledger's total for the calendar month (UTC) across X1, X2 and any other
run. --cap-usd caps this run alone. Outputs are appended; an item already in the output file is
scored from the recording and never paid for twice.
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

from pts.ai_eval.adapters import (  # noqa: E402
    ADAPTERS,
    AnthropicBatch,
    BatchNotCollected,
    MockAdapter,
    RecordedAdapter,
    Response,
    provider_adapter,
)
from pts.ai_eval.baselines import regex_x1  # noqa: E402
from pts.ai_eval.budget import Budget, BudgetExceeded, default_ledger  # noqa: E402
from pts.ai_eval.datasets import load_x1, load_x2  # noqa: E402
from pts.ai_eval.prices import PRICES  # noqa: E402
from pts.ai_eval.runner import (  # noqa: E402
    load_prompt,
    prefill_batch,
    resend_truncated,
    run_x1,
    run_x2,
    x1_requests,
    x2_request,
)
from pts.ai_eval.scoring import GOOD, GoldField, quote_supports  # noqa: E402
from pts.ai_eval.synthetic import x1_filing, x2_items  # noqa: E402


def run_to_run(first: list[dict], second: list[dict]) -> dict:
    """Run-to-run agreement on repeated fields (revision 5.4).

    A pair is eligible only when neither answer was cut off by the cap and neither gold field is
    incomplete; cut-off answers are counted, never compared. Agreement is on the answer itself
    (status, value, unit and period, normalised: ``answer_key``), not on the outcome label, and it
    is split so a reproducible error is not read as reliability:
    - same_answer_correct: both answers identical and correct;
    - same_answer_error: both identical and wrong (a consistent error);
    - same_outcome_different_answers: both scored the same way (say, wrong_value) but with
      different answers (a consistently classified error, not a consistent answer);
    - different_outcome: the two runs were scored differently."""
    skip = {"truncated", "gold_invalid"}
    a = {(r["item_id"], r["field_id"]): r for r in first}
    pairs, n_cut = [], 0
    for r in second:
        x = a.get((r["item_id"][:-3], r["field_id"]))
        if x is None:
            continue
        if x["outcome"] in skip or r["outcome"] in skip:
            n_cut += 1
            continue
        pairs.append((x, r))

    def key(r):
        return r.get("answer_key", r["outcome"])

    same_ans = [(x, y) for x, y in pairs if key(x) == key(y)]
    good = [(x, y) for x, y in same_ans if x["outcome"] in GOOD]
    n = len(pairs)
    return {
        "eligible_pairs": n,
        "excluded_cut_off_or_invalid": n_cut,
        "same_answer": len(same_ans),
        "same_answer_correct": len(good),
        "same_answer_error": len(same_ans) - len(good),
        "same_outcome_different_answers": sum(
            x["outcome"] == y["outcome"] and key(x) != key(y) for x, y in pairs
        ),
        "different_outcome": sum(x["outcome"] != y["outcome"] for x, y in pairs),
        "agreement": len(same_ans) / n if n else None,
        "agreement_correct": len(good) / n if n else None,
    }


def _x1_answer(gold: list[GoldField], doc: str, rng: random.Random, noisy: bool) -> str:
    """Mock model: copies gold, and when noisy injects the error types X1 must catch."""
    fields = {}
    for g in gold:
        lines = [ln for ln in doc.splitlines() if ln.strip()]
        probe = {"status": "found", "value": g.value, "unit": g.unit, "period": g.period}
        quote = next(
            (
                ln
                for ln in lines
                if (not g.quote_contains or g.quote_contains in ln)
                and quote_supports(g, {**probe, "quote": ln})[0]
            ),
            lines[min(3, len(lines) - 1)],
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


def _prefill(reqs, a, budget, path, state_path) -> int:
    """One batch (or the collection of an earlier one); a batch that cannot be collected now stops
    the run with the rerun instruction instead of a traceback."""
    try:
        return prefill_batch(reqs, AnthropicBatch(a.model, live=a.live), budget, path, state_path)
    except BatchNotCollected as exc:
        raise SystemExit(f"not collected yet: {exc}") from None


class _ReplayOnly:
    """After a batch run: answers come only from the recording; a missing one scores as a schema
    failure instead of triggering a second, unbatched paid call."""

    records = False  # never write a placeholder: a missing answer stays missing (revision 5.2)

    def __init__(self, model: str, effort: str = "low"):
        # the effort is part of each record's binding (revision 5.4); "low" is what the paid
        # adapters and the batch use here, so the batch answers match
        self.model, self.effort, self.missing = model, effort, []

    def call(self, req, budget=None):
        self.missing.append(req.item_id)
        return Response("", 0, 0, model=f"missing:{self.model}")


def main(argv=None):
    """A run that reaches its cap stops with one line, not a traceback (the smoke runs are meant to
    stop there). Every answer recorded before the stop is kept, so a rerun does not pay for it again."""
    try:
        return _main(argv)
    except BudgetExceeded as e:
        raise SystemExit(f"stopped at the cap: {e}; answers recorded so far are kept") from None


def _main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--exp", choices=["x1", "x2"], required=True)
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--data")
    ap.add_argument("--split", default="heldout", help="X2 only: heldout (default), dev or all")
    ap.add_argument(
        "--adapter",
        choices=["mock-perfect", "mock-noisy", "regex", "recorded", *ADAPTERS],
        default="mock-noisy",
    )
    ap.add_argument("--model", default="claude-haiku-5-5")
    ap.add_argument("--recorded")
    ap.add_argument("--batch", action="store_true", help="Anthropic only: Message Batches, half price")
    ap.add_argument("--month-cap-usd", type=float, help="cap on the shared ledger this month (paid runs)")
    ap.add_argument("--cap-usd", type=float, help="cap on this run (paid runs)")
    ap.add_argument("--live", action="store_true")
    ap.add_argument(
        "--retry-uncertain",
        action="store_true",
        help="resend calls that failed with unknown billing (their worst case stays counted)",
    )
    ap.add_argument(
        "--repeat-share",
        type=float,
        default=0.0,
        help="X1: run this seeded share of documents a second time (id#r2) for run-to-run agreement",
    )
    ap.add_argument(
        "--resend-truncated",
        type=int,
        metavar="MAX_ITEMS",
        help="paid: resend only answers cut off by the cap, at most MAX_ITEMS (else nothing is sent)",
    )
    ap.add_argument("--out", default="runs/ai/out")
    ap.add_argument("--n", type=int, default=24)
    a = ap.parse_args(argv)
    out = Path(a.out)
    rng = random.Random(7)
    paid = a.adapter in ADAPTERS
    if a.model not in PRICES:
        raise SystemExit(f"unknown model {a.model}; priced models: {sorted(PRICES)}")
    if paid and PRICES[a.model].provider != a.adapter:
        raise SystemExit(f"{a.model} is a {PRICES[a.model].provider} model, not {a.adapter}")
    if a.batch and a.adapter != "anthropic":
        raise SystemExit("--batch is implemented for Anthropic only; OpenAI and Google run at standard price")
    if a.synthetic == bool(a.data):
        raise SystemExit("give exactly one of --synthetic or --data")

    cluster = None
    if a.exp == "x1":
        if a.synthetic:
            items = [x1_filing(i) for i in range(a.n)]
        else:
            items, cluster = load_x1(Path(a.data))
        by_id = {it[0]: (it[1], it[2]) for it in items}
    else:
        items = x2_items(max(a.n, 56)) if a.synthetic else load_x2(Path(a.data), a.split)
        by_id = {it["item_id"]: it for it in items}

    def responder(req):
        if a.exp == "x1":
            doc, gold = by_id[req.item_id]
            if a.adapter == "regex":
                return regex_x1(doc, [g.field_id for g in gold])
            return _x1_answer(gold, doc, rng, a.adapter == "mock-noisy")
        it = by_id[req.item_id]
        if a.adapter == "regex":  # the frozen rule as a method: flag = severity 2
            return json.dumps(
                {"severity": 2 if it["rule_flag"] else 0, "category": "rule", "reason": "rule", "quote": None}
            )
        return _x2_answer(it, rng, a.adapter == "mock-noisy")

    sysmsg, tmpl = load_prompt(a.exp, "system.txt"), load_prompt(a.exp, "user.txt")
    if paid:
        if a.synthetic:
            raise SystemExit("paid runs use real, sealed data only")
        if a.month_cap_usd is None:
            raise SystemExit("paid runs need --month-cap-usd (the owner's monthly limit)")
        bad = verify(a.exp, Path(a.data))
        if bad:
            raise SystemExit(f"sealed protocol changed or missing: {bad}")
        budget = Budget(
            cap_usd=a.month_cap_usd,
            log_path=default_ledger(),
            run_cap_usd=a.cap_usd,
            retry_uncertain=a.retry_uncertain,
        )
        path = out / f"{a.exp}_{a.model}.jsonl"
        if a.resend_truncated is not None:
            if a.batch:
                raise SystemExit("--resend-truncated sends single calls; leave out --batch")
            reqs = (
                x1_requests(items, system=sysmsg, template=tmpl)
                if a.exp == "x1"
                else [x2_request(it, system=sysmsg, template=tmpl) for it in items]
            )
            rs = resend_truncated(
                reqs, provider_adapter(a.model, live=a.live), budget, path, max_items=a.resend_truncated
            )
            print(json.dumps({"resend_truncated": rs}, indent=1))
            if rs.get("refused"):
                raise SystemExit(rs["refused"])
            adapter = _ReplayOnly(a.model)  # score from the recording; never pay for anything else
        elif a.batch:
            reqs = (
                x1_requests(items, system=sysmsg, template=tmpl)
                if a.exp == "x1"
                else [x2_request(it, system=sysmsg, template=tmpl) for it in items]
            )
            sent = _prefill(reqs, a, budget, path, out / f"{a.exp}_{a.model}_batch.json")
            print(
                f"batch: sent {sent} requests not already recorded"
                if sent
                else "batch: nothing new sent (an earlier batch was collected, or all were recorded)"
            )
            adapter = _ReplayOnly(a.model)
        else:
            adapter = provider_adapter(a.model, live=a.live)
    else:
        budget = Budget(cap_usd=a.cap_usd or 0.0, log_path=out / f"{a.exp}_cost_log.jsonl")
        path = out / f"{a.exp}_{a.adapter}_{a.model}.jsonl"
        if a.adapter == "recorded":
            adapter = RecordedAdapter(a.recorded, a.model)
        else:
            adapter = MockAdapter(responder, as_model=a.model)

    if a.exp == "x1" and a.repeat_share > 0:
        pick = random.Random(20270104).sample(range(len(items)), max(1, round(len(items) * a.repeat_share)))
        reps = [(f"{items[i][0]}#r2", *items[i][1:]) for i in sorted(pick)]
        cluster = {**(cluster or {}), **{r[0]: (cluster or {}).get(r[0][:-3], r[0][:-3]) for r in reps}}
        by_id.update({r[0]: (r[1], r[2]) for r in reps})
        if paid and a.batch:
            _prefill(
                x1_requests(reps, system=sysmsg, template=tmpl),
                a,
                budget,
                path,
                out / f"{a.exp}_{a.model}_batch_r2.json",
            )
    else:
        reps = []
    if a.exp == "x1":
        res = run_x1(items, adapter, budget, path, system=sysmsg, template=tmpl, cluster=cluster)
        if reps:
            rep = run_x1(reps, adapter, budget, path, system=sysmsg, template=tmpl, cluster=cluster)
            res["summary"]["run_to_run"] = run_to_run(res["rows"], rep["rows"])
    else:
        res = run_x2(items, adapter, budget, path, system=sysmsg, template=tmpl)
    if isinstance(adapter, _ReplayOnly) and adapter.missing:
        res["summary"]["missing_batch_results"] = sorted(adapter.missing)
    out.mkdir(parents=True, exist_ok=True)
    (path.with_suffix(".summary.json")).write_text(json.dumps(res["summary"], indent=1, default=str))
    print(json.dumps(res["summary"], indent=1, default=str))
    print(
        f"this run ${budget.run_spent_usd:.4f}; ledger this month ${budget.spent_usd:.4f} of "
        f"${budget.cap_usd:.2f}; ledger {budget.log_path}"
    )
    return res


if __name__ == "__main__":
    main()
