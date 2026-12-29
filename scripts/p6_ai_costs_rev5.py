"""Revision 5 AI cost comparison (2026-12-29): identical workloads across tiers, a step-by-step
savings decomposition, cache writes and minimum cacheable lengths, the Gemini price change of
2027-01-01, recurring versus one-time costs, and a $10-a-month experiment schedule.

Prices are USD per million tokens from the providers' official pricing pages, read on
2026-12-29 (``PRICE_SOURCES``). Volumes, token sizes, pass rates and hit rates are assumptions and
are marked [A] in doc ai/06. Nothing here is a measured bill. The revision 4 script
``p6_ai_costs.py`` and its JSON are left unchanged.

Run: uv run --frozen python scripts/p6_ai_costs_rev5.py
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from pathlib import Path

from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6_ai_costs_rev5.json"

PRICE_SOURCES = {
    "anthropic": "https://platform.claude.com/docs/en/about-claude/pricing",
    "anthropic_caching": "https://platform.claude.com/docs/en/build-with-claude/prompt-caching",
    "anthropic_plan_credits": "https://support.claude.com (API credits included with Max, Ultra, Team)",
    "openai": "https://developers.openai.com/api/docs/pricing",
    "google": "https://aistudio.google.com/docs/pricing",
    "google_deprecations": "https://ai.google.dev/gemini-api/docs/deprecations",
    "checked": "2026-12-29",
    "unverified": [
        "Third-party reports that Gemini 2.5 Pro routes to 3.8 Flash and 2.5 Flash to 3.5 Flash-Lite "
        "from 2026-12-01; the official changelog copies read end 2026-10-30.",
        "OpenAI minimum cacheable prompt length (not stated on the pricing page; 1,024 assumed).",
        "Minimum prepaid purchase outside Anthropic ($5 assumed for OpenAI; Google bills in arrears).",
    ],
}


@dataclass(frozen=True)
class Model:
    name: str
    provider: str
    tier: str  # small, flash, mid, flagship
    p_in: float
    p_out: float
    p_cache_read: float
    cache_write_mult: float  # cache write price as a multiple of input (0 = no write charge)
    min_cache: int  # minimum cacheable prefix, tokens
    batch: bool = True
    free_tier: bool = False  # a free tier exists (Google: data may be used to improve products)
    note: str = ""


# Prices in force on 2027-01-01 or later (the experiments cannot start before then).
MODELS = {
    m.name: m
    for m in (
        Model("claude-haiku-5-5", "anthropic", "small", 0.10, 0.50, 0.01, 1.25, 1024, note="<=100K prompt"),
        Model("claude-sonnet-5-6", "anthropic", "mid", 2.00, 10.00, 0.10, 1.25, 1024),
        Model("claude-opus-5-6", "anthropic", "flagship", 4.00, 20.00, 0.20, 1.25, 1024),
        Model(
            "claude-fable-5-2", "anthropic", "flagship", 8.00, 40.00, 0.20, 1.25, 1024, note="reference only"
        ),
        Model("gpt-6-luna", "openai", "small", 0.10, 0.50, 0.01, 0.0, 1024),
        Model("gpt-6.1-terra", "openai", "mid", 1.00, 5.00, 0.05, 0.0, 1024),
        Model("gpt-6.2-sol", "openai", "mid", 2.00, 10.00, 0.10, 0.0, 1024),
        Model("gpt-6.3-astra", "openai", "flagship", 8.00, 40.00, 0.40, 0.0, 1024),
        Model("gemini-3.5-flash-lite", "google", "small", 0.30, 2.50, 0.03, 0.0, 1024),
        Model(
            "gemini-3.1-flash-lite",
            "google",
            "small",
            0.25,
            1.50,
            0.025,
            0.0,
            1024,
            note="shutdown 2027-05-07",
        ),
        Model(
            "gemini-3.8-flash",
            "google",
            "flash",
            1.50,
            7.50,
            0.15,
            0.0,
            1024,
            free_tier=True,
            note="0.75/3.75 until 2026-12-31; 3.7 Flash routes here",
        ),
        Model("gemini-4-hydrogen", "google", "flash", 1.50, 7.50, 0.15, 1.25, 1024, free_tier=True),
        Model("gemini-4-carbon", "google", "flagship", 4.00, 20.00, 0.40, 1.25, 1024),
    )
}
GEMINI_FLASH_2026 = {"p_in": 0.75, "p_out": 3.75, "p_cache_read": 0.075}

STACKS = {
    "anthropic": {"small": "claude-haiku-5-5", "mid": "claude-sonnet-5-6", "flagship": "claude-opus-5-6"},
    "openai": {"small": "gpt-6-luna", "mid": "gpt-6.1-terra", "flagship": "gpt-6.3-astra"},
    "google": {"small": "gemini-3.5-flash-lite", "mid": "gemini-3.8-flash", "flagship": "gemini-4-carbon"},
}


# ----------------------------------------------------------------------------- one fixed workload


@dataclass(frozen=True)
class Stage:
    label: str
    items: float  # items a month at full coverage
    doc_tok: float  # variable input per item (the document or headline)
    prefix_tok: float  # fixed instructions, schema and examples, the same on every call
    out_tok: float
    reasoning_mult: float = 1.0  # billed thinking tokens per visible output token
    need: str = "small"  # cheapest tier [A] adequate for the stage, used by "model selection"
    det_filter_pass: float = 1.0  # share left after deterministic rules (item codes, watchlist, dedup)
    local_filter_pass: float = 1.0  # share left after a local classifier (on the Mac)
    coverage_keep: float = 1.0  # share kept under the reduced-coverage option
    run_len: float = 50.0  # calls sharing one cache write (calls within the cache lifetime)
    batchable: bool = True


@dataclass(frozen=True)
class Workload:
    watch: int = 60
    discovery_filings: float = 4_500.0

    def stages(self) -> list[Stage]:
        w = self.watch
        return [
            Stage(
                "news_triage",
                w * 20,
                450,
                1_500,
                80,
                need="small",
                det_filter_pass=0.30,
                local_filter_pass=0.25,
                coverage_keep=1.0,
                run_len=200,
            ),
            Stage(
                "filing_extract",
                w * 1.5,
                15_000,
                2_000,
                800,
                2.0,
                need="small",
                coverage_keep=1.0,
                run_len=10,
            ),
            Stage("transcript_extract", 20, 12_000, 2_000, 800, 2.0, need="small", run_len=10),
            Stage(
                "discovery_triage",
                self.discovery_filings,
                2_500,
                1_500,
                120,
                need="small",
                det_filter_pass=0.10,
                local_filter_pass=0.20,
                coverage_keep=0.33,
                run_len=100,
            ),
            Stage("escalated_analysis", 35, 8_000, 3_000, 800, 2.0, need="mid", run_len=5),
            Stage("deep_dives", 4, 80_000, 3_000, 4_000, 4.0, need="flagship", run_len=1, batchable=False),
        ]


TIER_ORDER = ("small", "flash", "mid", "flagship")


@dataclass(frozen=True)
class Levers:
    model_selection: bool = False  # route each stage to its cheapest adequate tier, else flagship
    deterministic_filter: bool = False
    local_filter: bool = False
    batch: bool = False
    cache: bool = False
    reduced_coverage: bool = False


LOCAL_POWER_USD = 40.0 * 2.0 * 30 / 1000 * 0.17  # 40 W, 2 h a day, $0.17/kWh [A]


def stage_bill(s: Stage, m: Model, lv: Levers) -> dict:
    n = s.items
    if lv.deterministic_filter:
        n *= s.det_filter_pass
    if lv.local_filter:
        n *= s.local_filter_pass
    if lv.reduced_coverage:
        n *= s.coverage_keep
    cacheable = lv.cache and s.prefix_tok >= m.min_cache and n >= 2
    if cacheable:
        writes = max(1.0, n / s.run_len)
        reads = n - writes
        write_price = m.p_in * (m.cache_write_mult if m.cache_write_mult else 1.0)
        prefix_usd = (writes * write_price + reads * m.p_cache_read) * s.prefix_tok / 1e6
    else:
        prefix_usd = n * s.prefix_tok * m.p_in / 1e6
    doc_usd = n * s.doc_tok * m.p_in / 1e6
    out_usd = n * s.out_tok * s.reasoning_mult * m.p_out / 1e6
    total = prefix_usd + doc_usd + out_usd
    if lv.batch and s.batchable and m.batch:
        total *= 0.5  # batch discount stacks with caching on all three providers
    return {"stage": s.label, "model": m.name, "calls": round(n, 1), "cache_applied": cacheable, "usd": total}


def bill(provider: str, lv: Levers, w: Workload = Workload(), *, tier: str | None = None) -> dict:
    """Monthly bill. ``tier`` forces one tier on every stage (the identical-workload tier
    comparison); otherwise model selection decides."""
    stack = STACKS[provider]
    lines = []
    for s in w.stages():
        if tier is not None:
            t = tier
        elif lv.model_selection:
            t = s.need
        else:
            t = "flagship"
        lines.append(stage_bill(s, MODELS[stack[t]], lv))
    tokens = sum(x["usd"] for x in lines)
    local = LOCAL_POWER_USD if lv.local_filter else 0.0
    return {
        "usd": round(tokens + local, 2),
        "tokens_usd": round(tokens, 2),
        "local_usd": round(local, 2),
        "stages": [{**x, "usd": round(x["usd"], 3)} for x in lines],
    }


STEPS = ("model_selection", "deterministic_filter", "local_filter", "batch", "cache", "reduced_coverage")


def decomposition(provider: str) -> dict:
    """Savings of each lever: added one at a time in a fixed order, and each alone from the
    baseline (flagship on everything, full coverage, no batch, no cache)."""
    base = bill(provider, Levers())["usd"]
    seq, lv, prev = [], Levers(), base
    for step in STEPS:
        lv = replace(lv, **{step: True})
        cur = bill(provider, lv)["usd"]
        seq.append({"lever": step, "usd_after": cur, "saving_usd": round(prev - cur, 2)})
        prev = cur
    alone = {s: round(base - bill(provider, replace(Levers(), **{s: True}))["usd"], 2) for s in STEPS}
    return {"baseline_usd": base, "sequential": seq, "each_alone_from_baseline": alone, "final_usd": prev}


def tier_comparison() -> dict:
    """Identical workload, coverage, stages and tokens; only the model tier changes."""
    out = {}
    for prov in STACKS:
        out[prov] = {}
        for t in ("small", "mid", "flagship"):
            row = {}
            for label, lv in (
                ("no batch, no cache", Levers(deterministic_filter=True)),
                ("batch", Levers(deterministic_filter=True, batch=True)),
                ("batch and cache", Levers(deterministic_filter=True, batch=True, cache=True)),
            ):
                row[label] = bill(prov, lv, tier=t)["usd"]
            out[prov][t] = row
    return out


def monthly_options() -> list[dict]:
    rows = []
    for prov in STACKS:
        for label, lv in (
            ("routed, rules filter, no batch, no cache", Levers(True, True)),
            ("routed, rules filter, batch", Levers(True, True, batch=True)),
            ("routed, rules filter, batch, cache", Levers(True, True, batch=True, cache=True)),
            ("routed, rules + local filter, batch, cache", Levers(True, True, True, True, True)),
            ("as above, discovery coverage cut to a third", Levers(True, True, True, True, True, True)),
        ):
            b = bill(prov, lv)
            rows.append(
                {"provider": prov, "option": label, "usd_month": b["usd"], "local_usd": b["local_usd"]}
            )
    return rows


def gemini_price_change() -> dict:
    lv = Levers(True, True, batch=True, cache=True)
    after = bill("google", lv)["usd"]
    old = {k: v for k, v in MODELS.items()}
    MODELS["gemini-3.8-flash"] = replace(MODELS["gemini-3.8-flash"], **GEMINI_FLASH_2026)
    try:
        before = bill("google", lv)["usd"]
    finally:
        MODELS.clear()
        MODELS.update(old)
    return {"routed_google_stack_usd_dec_2026_prices": before, "from_2027_01_01": after}


# ----------------------------------------------------------------------------- experiments (one-time)


@dataclass(frozen=True)
class Experiment:
    label: str
    items: int
    doc_tok: float
    prefix_tok: float
    out_tok: float
    reasoning_mult: float
    models: tuple[str, ...]
    repeats: int = 1  # runs per item (X1 runs twice on a 20% subset to measure run-to-run agreement)


EXPERIMENTS = (
    Experiment(
        "X1_extraction",
        48,
        18_000,
        2_500,
        1_200,
        2.0,
        (
            "claude-haiku-5-5",
            "gpt-6-luna",
            "gemini-3.5-flash-lite",
            "gemini-3.8-flash",
            "claude-sonnet-5-6",
            "gpt-6.1-terra",
            "claude-opus-5-6",
        ),
    ),
    Experiment(
        "X2_triage",
        700,  # 600 stream items plus about 100 price-anchored ones
        1_500,  # 8-K text capped at 6,000 characters
        2_000,
        120,
        1.0,
        ("claude-haiku-5-5", "gpt-6-luna", "gemini-3.5-flash-lite", "gemini-3.8-flash", "claude-sonnet-5-6"),
    ),
    Experiment(
        "X6_summaries", 8, 7_000, 1_500, 700, 2.0, ("claude-sonnet-5-6",)
    ),  # AI-condition documents only
    # The quiz is written by a model from another provider, so the summariser does not set the test.
    Experiment("X6_quiz", 16, 7_000, 1_500, 1_500, 2.0, ("gpt-6.1-terra",)),
)


def experiment_cost(e: Experiment, *, batch=True, cache=True, free_gemini=False) -> dict:
    per = {}
    for name in e.models:
        m = MODELS[name]
        if free_gemini and m.free_tier:
            per[name] = 0.0
            continue
        s = Stage(
            e.label,
            e.items * e.repeats,
            e.doc_tok,
            e.prefix_tok,
            e.out_tok,
            e.reasoning_mult,
            run_len=e.items,
        )
        per[name] = stage_bill(s, m, Levers(batch=batch, cache=cache))["usd"]
    by_prov = {}
    for name, v in per.items():
        by_prov[MODELS[name].provider] = by_prov.get(MODELS[name].provider, 0.0) + v
    return {
        "experiment": e.label,
        "items": e.items,
        "per_model_usd": {k: round(v, 3) for k, v in per.items()},
        "per_provider_usd": {k: round(v, 3) for k, v in by_prov.items()},
        "total_usd": round(sum(per.values()), 2),
    }


X1_REPEAT_SHARE = 0.2  # a fifth of X1 items run twice for run-to-run agreement
X1_JUDGE_SHARE = 0.0  # scoring is deterministic: no model judge


PREPAY_MIN = {"anthropic": 5.0, "openai": 5.0, "google": 0.0}  # google bills after use [A for openai]
MARGIN = 1.5  # retries, longer documents, thinking beyond the estimate


def _cost(e: Experiment, models, *, share=1.0, repeat=1.0, free_gemini=False) -> dict:
    sub = replace(e, models=tuple(models), items=max(1, round(e.items * share)))
    c = experiment_cost(sub, free_gemini=free_gemini)["per_provider_usd"]
    return {k: v * repeat * MARGIN for k, v in c.items()}


def schedule_10(free_gemini: bool = False) -> dict:
    """A schedule that keeps both token spend and cash paid out under $10 in every month (a proposal,
    not spending approval). Cash counts prepaid credit when it is bought, not when it is used."""
    x1, x2, x6, x6q = EXPERIMENTS
    four = ("claude-haiku-5-5", "gemini-3.5-flash-lite", "gemini-3.8-flash", "claude-sonnet-5-6")
    months = [
        (
            "M1",
            "X1 on Haiku, Gemini Flash-Lite, Gemini Flash and Sonnet (a fifth of items twice)",
            [_cost(x1, four, repeat=1 + X1_REPEAT_SHARE, free_gemini=free_gemini)],
        ),
        (
            "M2",
            "X2 on the same four models",
            [_cost(x2, four, free_gemini=free_gemini)],
        ),
        (
            "M3",
            "X1 Opus reference (once) and OpenAI models; X2 on gpt-6-luna; X6 summaries and quiz",
            [
                _cost(x1, ("claude-opus-5-6",)),
                _cost(x1, ("gpt-6-luna", "gpt-6.1-terra"), repeat=1 + X1_REPEAT_SHARE),
                _cost(x2, ("gpt-6-luna",)),
                _cost(x6, x6.models),
                _cost(x6q, x6q.models),
            ],
        ),
    ]
    credit = {k: 0.0 for k in PREPAY_MIN}
    rows = []
    for label, work, parts in months:
        spend = {k: sum(p.get(k, 0.0) for p in parts) for k in PREPAY_MIN}
        cash = 0.0
        for prov, need in spend.items():
            if PREPAY_MIN[prov] == 0.0:
                cash += need
                continue
            while credit[prov] < need - 1e-9:
                credit[prov] += PREPAY_MIN[prov]
                cash += PREPAY_MIN[prov]
            credit[prov] -= need
        rows.append(
            {
                "month": label,
                "work": work,
                "token_usd": round(sum(spend.values()), 2),
                "by_provider_usd": {k: round(v, 2) for k, v in spend.items()},
                "cash_paid_usd": round(cash, 2),
                "unused_prepaid_after_usd": {k: round(v, 2) for k, v in credit.items() if PREPAY_MIN[k]},
            }
        )
    return {
        "margin": MARGIN,
        "gemini_free_tier": free_gemini,
        "months": rows,
        "max_month_cash_usd": max(r["cash_paid_usd"] for r in rows),
        "total_cash_usd": round(sum(r["cash_paid_usd"] for r in rows), 2),
        "total_token_usd": round(sum(r["token_usd"] for r in rows), 2),
        "fits_10_every_month": all(r["cash_paid_usd"] <= 10.0 and r["token_usd"] <= 10.0 for r in rows),
        "note": "Prepaid minimums: Anthropic $5 (official); OpenAI $5 assumed. With a Claude Max or Ultra "
        "plan the Anthropic part is covered by the plan's monthly API credit instead.",
    }


def recurring_vs_one_time() -> dict:
    lv = Levers(True, True, batch=True, cache=True)
    return {
        "one_time_experiments_token_usd": schedule_10()["total_token_usd"],
        "one_time_experiments_cash_usd": schedule_10()["total_cash_usd"],
        "recurring_monthly_usd_routed_batch_cache": {p: bill(p, lv)["usd"] for p in STACKS},
        "recurring_is_not_approved": True,
    }


def main() -> None:
    out = {
        "prices_checked": PRICE_SOURCES,
        "models": {k: asdict(v) for k, v in MODELS.items()},
        "workload": {"watch_names": Workload().watch, "stages": [asdict(s) for s in Workload().stages()]},
        "tier_comparison_identical_workload": tier_comparison(),
        "savings_decomposition": {p: decomposition(p) for p in STACKS},
        "monthly_options": monthly_options(),
        "gemini_price_change": gemini_price_change(),
        "experiments": [experiment_cost(e) for e in EXPERIMENTS],
        "experiments_no_batch": [experiment_cost(e, batch=False) for e in EXPERIMENTS],
        "schedule_10_usd": schedule_10(),
        "schedule_10_usd_gemini_free_tier": schedule_10(free_gemini=True),
        "recurring_vs_one_time": recurring_vs_one_time(),
    }
    OUT.write_text(dumps_strict(out, indent=1) + "\n")
    for p, d in out["savings_decomposition"].items():
        print(p, d["baseline_usd"], [(s["lever"], s["usd_after"]) for s in d["sequential"]])
    print(out["tier_comparison_identical_workload"])
    print(out["schedule_10_usd"])
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
