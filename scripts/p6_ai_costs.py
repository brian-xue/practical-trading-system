"""Phase 6 Part 2: offline cost and decision-economics model for AI-assisted research (2026-12-29).

No model is called and nothing is billed. Every price below was read from the provider's own
pricing page on 2026-12-29 (see ``PRICE_SOURCES``); every workload size is an assumption stated
next to it. The script answers four questions:

1. ``architectures``: what each research architecture would cost per month for a stated workload.
2. ``hurdles``: the extra annual return each monthly budget needs, for the whole account and for an
   active sleeve, across the five account sizes, with and without human time.
3. ``value_of_information``: when one more expensive model call is worth making for one decision.
4. ``audit`` and ``correlated_agents``: how many rejected items must be audited to bound a cheap
   filter's miss rate, and how much a vote of agents that share a model actually adds.

Quality is not measured here. A quality axis needs the benchmark in
docs/phase6_7/ai/07_BENCHMARK_EVALUATION_DESIGN.md, which has not been run, so this script reports
cost frontiers and break-even conditions only.

Run: uv run --frozen python scripts/p6_ai_costs.py
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field, replace
from pathlib import Path

import numpy as np
from scipy.stats import binom, norm

from pts.strict_json import dumps_strict

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "phase6_7" / "results" / "p6_ai_costs.json"

ACCOUNTS = (5_000, 10_000, 25_000, 50_000, 100_000)
BUDGETS = (0, 5, 10, 25, 50, 100)
SLEEVE_SHARES = (1.0, 0.25)
HUMAN_HOURLY = (0.0, 25.0, 50.0)  # illustrative values of an hour; the real value is Brian's call

# ----------------------------------------------------------------------------- prices (USD / 1M)

PRICE_SOURCES = {
    "anthropic": "https://platform.claude.com/docs/about-claude/pricing",
    "openai": "https://developers.openai.com/api/docs/pricing",
    "google": "https://ai.google.dev/gemini-api/docs/pricing",
    "deepseek": "https://api-docs.deepseek.com/quick_start/pricing",
    "brave": "https://api-dashboard.search.brave.com/documentation/pricing",
    "gcp_free_tier": "https://docs.cloud.google.com/free/docs/free-cloud-features",
    "anthropic_plans_vs_api": "https://support.claude.com/en/articles/9876003",
    "checked": "2026-12-29",
}


@dataclass(frozen=True)
class Model:
    name: str
    provider: str
    tier: str  # L2 cheap, L3 intermediate, L4 flagship
    p_in: float
    p_out: float
    p_cache: float
    batch: bool = True  # 50% batch discount offered


MODELS = {
    m.name: m
    for m in (
        Model("claude-haiku-5-5", "anthropic", "L2", 0.10, 0.50, 0.01),
        Model("claude-sonnet-5-6", "anthropic", "L3", 2.00, 10.00, 0.10),
        Model("claude-opus-5-6", "anthropic", "L4", 4.00, 20.00, 0.20),
        Model("claude-fable-5-2", "anthropic", "L4", 8.00, 40.00, 0.20),
        Model("gpt-6-luna", "openai", "L2", 0.10, 0.50, 0.01),
        Model("gpt-6.1-terra", "openai", "L3", 1.00, 5.00, 0.05),
        Model("gpt-6.3-astra", "openai", "L4", 8.00, 40.00, 0.40),
        Model("gemini-3.1-flash-lite", "google", "L2", 0.25, 1.50, 0.025),
        Model("gemini-3.5-flash", "google", "L3", 1.50, 9.00, 0.15),
        Model("gemini-3.1-pro", "google", "L4", 2.00, 12.00, 0.20),
        # DeepSeek lists peak prices and half-price off-peak hours; it lists no batch API.
        Model("deepseek-flash-peak", "deepseek", "L2", 0.30, 1.20, 0.006, batch=False),
        Model("deepseek-flash-offpeak", "deepseek", "L2", 0.15, 0.60, 0.003, batch=False),
    )
}

SEARCH_PER_1K = {"brave": 5.0, "claude_web_search": 10.0, "openai_web_search": 10.0}
BRAVE_FREE_CREDIT = 5.0  # USD per month
GCP_E2_SMALL_MONTH = 12.84  # estimate from the published E2 per-vCPU and per-GiB rates, 730 h
MAC_WATTS, MAC_HOURS_DAY, KWH_PRICE = 40.0, 2.0, 0.17  # assumptions for local inference


# ----------------------------------------------------------------------------- workload


@dataclass(frozen=True)
class Stage:
    """One processing stage: how many calls a month and how big each call is."""

    label: str
    calls: float
    tok_in: float
    tok_out: float
    cached_share: float = 0.0  # share of input served from the prompt cache
    batchable: bool = True
    reasoning_mult: float = 1.0  # billed thinking tokens as a multiple of visible output


@dataclass(frozen=True)
class Workload:
    """Monthly volumes, stated as assumptions (see doc 06 for the reasoning)."""

    watch_names: int = 60
    discovery_names: int = 3_000
    news_per_watch_name: float = 20.0  # headlines a month that mention a watched name
    filings_per_watch_name: float = 1.5  # 8-K, 10-Q, 10-K, proxy, averaged
    transcripts_per_month: float = 20.0  # 60 names x 4 a year / 12
    discovery_filings: float = 4_500.0  # 8-Ks and periodic reports across the discovery universe
    deep_dives: float = 4.0  # decision-level reviews a month
    searches: float = 200.0
    # filters
    l0_pass_news: float = 0.30  # watchlist, source and duplicate rules
    l1_pass_news: float = 0.25  # local relevance classifier, of what L0 passed
    l0_pass_discovery: float = 0.10  # item types and screens
    l1_pass_discovery: float = 0.20
    l3_share_of_l2: float = 0.10  # L2 findings escalated to L3


def stages(w: Workload, arch: str) -> list[tuple[Stage, str]]:
    """Stages and the tier each runs on, per architecture."""
    news = w.watch_names * w.news_per_watch_name
    filings = w.watch_names * w.filings_per_watch_name
    if arch == "A0_rules_and_human":
        return []
    if arch == "A1_flagship_everything":
        return [
            (Stage("news", news, 600, 150, batchable=False), "L4"),
            (Stage("filings", filings, 15_000, 800, batchable=False, reasoning_mult=3.0), "L4"),
            (Stage("transcripts", w.transcripts_per_month, 12_000, 800, reasoning_mult=3.0), "L4"),
            (Stage("discovery", w.discovery_filings, 3_000, 200, batchable=False), "L4"),
            (Stage("deep_dives", w.deep_dives, 80_000, 4_000, reasoning_mult=4.0), "L4"),
        ]
    if arch == "A2_one_mid_model_watchlist":
        return [
            (Stage("news", news * w.l0_pass_news, 600, 150), "L3"),
            (Stage("filings", filings, 15_000, 800, reasoning_mult=2.0), "L3"),
            (Stage("transcripts", w.transcripts_per_month, 12_000, 800, reasoning_mult=2.0), "L3"),
            (Stage("deep_dives", w.deep_dives, 80_000, 4_000, reasoning_mult=3.0), "L3"),
        ]
    if arch in ("A3_cascade", "A4_cascade_local_filter"):
        local = arch == "A4_cascade_local_filter"
        news_l2 = news * w.l0_pass_news * (w.l1_pass_news if local else 1.0)
        disc_l2 = w.discovery_filings * w.l0_pass_discovery * (w.l1_pass_discovery if local else 1.0)
        l2_items = news_l2 + filings + w.transcripts_per_month + disc_l2
        return [
            (Stage("news_triage", news_l2, 600, 80, cached_share=0.5), "L2"),
            (Stage("filing_extract", filings, 15_000, 600, cached_share=0.2), "L2"),
            (Stage("transcript_extract", w.transcripts_per_month, 12_000, 600, 0.2), "L2"),
            (Stage("discovery_triage", disc_l2, 3_000, 120, cached_share=0.5), "L2"),
            (
                Stage("escalated_analysis", l2_items * w.l3_share_of_l2, 8_000, 800, 0.5, reasoning_mult=2.0),
                "L3",
            ),
            (Stage("deep_dives", w.deep_dives, 80_000, 4_000, 0.5, reasoning_mult=4.0), "L4"),
        ]
    if arch.startswith("A5_multi_agent_daily"):
        # TradingAgents-style: about 11 LLM calls and 20+ tool calls per stock per trading day.
        calls = w.watch_names * 21 * 11
        return [(Stage("agent_calls", calls, 4_000, 800, 0.3, batchable=False, reasoning_mult=2.0), "L3")]
    raise ValueError(arch)


ARCHS = (
    "A0_rules_and_human",
    "A1_flagship_everything",
    "A2_one_mid_model_watchlist",
    "A3_cascade",
    "A4_cascade_local_filter",
    "A5_multi_agent_daily",
)

PROVIDER_STACKS = {
    "anthropic": {"L2": "claude-haiku-5-5", "L3": "claude-sonnet-5-6", "L4": "claude-opus-5-6"},
    "openai": {"L2": "gpt-6-luna", "L3": "gpt-6.1-terra", "L4": "gpt-6.3-astra"},
    "google": {"L2": "gemini-3.1-flash-lite", "L3": "gemini-3.5-flash", "L4": "gemini-3.1-pro"},
}


def stage_cost(s: Stage, m: Model, use_batch: bool, use_cache: bool) -> float:
    cache = s.cached_share if use_cache else 0.0
    p_in = (1 - cache) * m.p_in + cache * m.p_cache
    cost = s.calls * (s.tok_in * p_in + s.tok_out * s.reasoning_mult * m.p_out) / 1e6
    if use_batch and s.batchable and m.batch:
        cost *= 0.5
    return cost


def arch_cost(arch: str, stack: dict[str, str], w: Workload, *, batch=True, cache=True) -> dict:
    lines, total = [], 0.0
    for s, tier in stages(w, arch):
        m = MODELS[stack[tier]]
        c = stage_cost(s, m, batch, cache)
        total += c
        lines.append(
            {"stage": s.label, "tier": tier, "model": m.name, "calls": round(s.calls, 1), "usd": round(c, 3)}
        )
    search = (
        0.0
        if arch == "A0_rules_and_human"
        else max(0.0, w.searches * SEARCH_PER_1K["brave"] / 1000 - BRAVE_FREE_CREDIT)
    )
    local = 0.0
    if arch == "A4_cascade_local_filter":
        local = MAC_WATTS * MAC_HOURS_DAY * 30 / 1000 * KWH_PRICE
    return {
        "tokens_usd": round(total, 2),
        "search_usd": round(search, 2),
        "local_power_usd": round(local, 2),
        "total_usd": round(total + search + local, 2),
        "stages": lines,
    }


# ----------------------------------------------------------------------------- hurdles


def required_return(monthly_usd: float, capital: float) -> float:
    """Extra annual return (fraction of capital) that just pays a monthly cost."""
    return 12.0 * monthly_usd / capital


def hurdle_table(human_hours_week: float = 3.0) -> list[dict]:
    rows = []
    for acct in ACCOUNTS:
        for share in SLEEVE_SHARES:
            cap = acct * share
            for b in BUDGETS:
                row = {
                    "account": acct,
                    "sleeve_share": share,
                    "budget_month": b,
                    "required_pct_cash_only": round(100 * required_return(b, cap), 3),
                }
                for h in HUMAN_HOURLY:
                    human = h * human_hours_week * 52 / 12
                    row[f"required_pct_with_human_{int(h)}"] = round(100 * required_return(b + human, cap), 2)
                rows.append(row)
    return rows


# ----------------------------------------------------------------------------- value of information


def voi_break_even(position_usd: float, avoided_loss_frac: float, call_usd: float) -> float:
    """Probability that an extra call must change a decision for the call to pay for itself."""
    return call_usd / (position_usd * avoided_loss_frac)


def voi_table() -> list[dict]:
    deep = Stage("deep", 1, 80_000, 4_000, 0.5, reasoning_mult=4.0)
    rows = []
    for name in ("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "claude-fable-5-2"):
        c = stage_cost(deep, MODELS[name], use_batch=False, use_cache=True)
        for pos in (500, 2_000, 10_000):
            rows.append(
                {
                    "model": name,
                    "call_usd": round(c, 3),
                    "position_usd": pos,
                    "break_even_change_prob_pct": round(100 * voi_break_even(pos, 0.10, c), 4),
                }
            )
    return rows


# ----------------------------------------------------------------------------- audits


def audits_needed(base_rate: float, miss_rate: float, reject_share: float, power: float = 0.8) -> float:
    """Audits of rejected items needed to see at least one missed critical item with ``power``.

    A share ``base_rate`` of all items is critical; the filter misses ``miss_rate`` of those and
    rejects ``reject_share`` of all items, so a rejected item is a missed critical one with
    probability base_rate * miss_rate / reject_share.
    """
    p = base_rate * miss_rate / reject_share
    return math.log(1 - power) / math.log(1 - p)


def audit_table() -> list[dict]:
    rows = []
    for base in (0.002, 0.005, 0.02):
        for miss in (0.05, 0.10, 0.25):
            n = audits_needed(base, miss, reject_share=0.9)
            rows.append(
                {
                    "critical_base_rate": base,
                    "miss_rate": miss,
                    "reject_share": 0.9,
                    "audits_for_80pct_chance_of_one_hit": math.ceil(n),
                }
            )
    return rows


def recall_ci_upper_zero_misses(n_critical: int, conf: float = 0.95) -> float:
    """Upper bound on the miss rate when ``n_critical`` labelled critical items were all caught."""
    return 1 - (1 - conf) ** (1 / n_critical)


# ----------------------------------------------------------------------------- correlated agents


def majority_accuracy(n: int, p: float, rho: float, reps: int, rng) -> float:
    """Majority-vote accuracy of n agents each right with probability p and error correlation rho.

    Gaussian copula: agent i is right when sqrt(rho) Z + sqrt(1-rho) e_i < Phi^-1(p).
    """
    thr = norm.ppf(p)
    z = rng.standard_normal((reps, 1))
    e = rng.standard_normal((reps, n))
    right = (math.sqrt(rho) * z + math.sqrt(1 - rho) * e) < thr
    return float((right.sum(axis=1) > n / 2).mean())


def correlated_agents_table(seed: int = 20261229) -> list[dict]:
    rng = np.random.default_rng(seed)
    rows = []
    for p in (0.6, 0.7):
        for rho in (0.0, 0.3, 0.6, 0.9):
            row = {"single_accuracy": p, "error_corr": rho}
            for n in (3, 5, 9):
                row[f"vote_of_{n}"] = round(majority_accuracy(n, p, rho, 200_000, rng), 4)
            rows.append(row)
    return rows


# ----------------------------------------------------------------------------- sample sizes


def n_paired_brier(
    diff: float, sd: float, alpha: float = 0.05, power: float = 0.8, design_effect: float = 1.0
) -> int:
    """Questions needed for a one-sided paired test of a Brier difference."""
    z = norm.ppf(1 - alpha) + norm.ppf(power)
    return math.ceil(design_effect * (z * sd / diff) ** 2)


def n_two_props(p1: float, p2: float, alpha: float = 0.05, power: float = 0.8) -> int:
    """Items per arm to tell two accuracies apart (two-sided, unpaired; pairing needs fewer)."""
    pbar = (p1 + p2) / 2
    za, zb = norm.ppf(1 - alpha / 2), norm.ppf(power)
    num = za * math.sqrt(2 * pbar * (1 - pbar)) + zb * math.sqrt(p1 * (1 - p1) + p2 * (1 - p2))
    return math.ceil((num / abs(p1 - p2)) ** 2)


def sample_size_table() -> dict:
    brier = [
        {
            "brier_gain": d,
            "paired_sd": sd,
            "design_effect": de,
            "questions": n_paired_brier(d, sd, design_effect=de),
        }
        for d in (0.01, 0.02, 0.03)
        for sd in (0.08, 0.12)
        for de in (1.0, 2.0)
    ]
    acc = [
        {"p_cheap": p1, "p_expensive": p2, "items_per_arm": n_two_props(p1, p2)}
        for p1, p2 in ((0.90, 0.95), (0.95, 0.98), (0.80, 0.90))
    ]
    # a forecaster with hit rate p over n binary calls: chance to pass "> 60%" when p = 0.5
    fp = [
        {
            "n": n,
            "pass_at": math.ceil(0.6 * n),
            "false_pass_pct": round(100 * binom.sf(math.ceil(0.6 * n) - 1, n, 0.5), 2),
        }
        for n in (20, 50, 100, 200)
    ]
    return {"paired_brier": brier, "accuracy_two_arms": acc, "hit_rate_false_pass": fp}


# ----------------------------------------------------------------------------- main


@dataclass
class Report:
    prices_checked: dict = field(default_factory=lambda: PRICE_SOURCES)
    models: dict = field(default_factory=dict)
    architectures: dict = field(default_factory=dict)
    no_batch_no_cache: dict = field(default_factory=dict)
    budget_fit: list = field(default_factory=list)
    hurdles: list = field(default_factory=list)
    value_of_information: list = field(default_factory=list)
    audit: dict = field(default_factory=dict)
    correlated_agents: list = field(default_factory=list)
    sample_sizes: dict = field(default_factory=dict)
    scale_sensitivity: list = field(default_factory=list)
    experiment_costs: list = field(default_factory=list)


# Later offline-to-paid experiments (doc 07). Each: items, input and output tokens per item,
# reasoning multiple, and the models compared. Costs use batch prices; none is run now.
EXPERIMENTS = (
    (
        "X1_filing_extraction",
        50,
        15_000,
        600,
        2.0,
        ("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6", "gpt-6-luna", "gemini-3.1-flash-lite"),
    ),
    (
        "X2_news_triage_recall",
        1_000,
        600,
        80,
        1.0,
        ("claude-haiku-5-5", "claude-sonnet-5-6", "gpt-6-luna", "gemini-3.1-flash-lite"),
    ),
    (
        "X4_agent_diversity",
        300,
        3_000,
        200,
        1.0,
        ("claude-haiku-5-5", "claude-haiku-5-5", "claude-haiku-5-5", "gpt-6-luna", "gemini-3.1-flash-lite"),
    ),
    ("X5_mid_vs_flagship_reasoning", 100, 8_000, 800, 4.0, ("claude-sonnet-5-6", "claude-opus-5-6")),
    ("X3_forward_cards_per_card", 1, 80_000, 4_000, 4.0, ("claude-sonnet-5-6", "claude-opus-5-6")),
)


def experiment_costs() -> list[dict]:
    rows = []
    for label, n, t_in, t_out, mult, models in EXPERIMENTS:
        per_model = {}
        for name in models:
            st = Stage(label, n, t_in, t_out, reasoning_mult=mult)
            per_model[name] = per_model.get(name, 0.0) + stage_cost(st, MODELS[name], True, False)
        rows.append(
            {
                "experiment": label,
                "items": n,
                "per_model_usd": {k: round(v, 3) for k, v in per_model.items()},
                "total_usd": round(sum(per_model.values()), 2),
            }
        )
    return rows


def build() -> dict:
    w = Workload()
    r = Report()
    r.models = {k: vars(v) for k, v in MODELS.items()}
    for prov, stack in PROVIDER_STACKS.items():
        r.architectures[prov] = {a: arch_cost(a, stack, w) for a in ARCHS}
        r.no_batch_no_cache[prov] = {
            a: arch_cost(a, stack, w, batch=False, cache=False)["total_usd"] for a in ARCHS
        }
    cheap = {"L2": "deepseek-flash-offpeak", "L3": "gpt-6.1-terra", "L4": "claude-opus-5-6"}
    r.architectures["mixed_cheapest"] = {a: arch_cost(a, cheap, w) for a in ARCHS}
    for prov, archs in r.architectures.items():
        for a, res in archs.items():
            fits = [b for b in BUDGETS if res["total_usd"] <= b]
            r.budget_fit.append(
                {
                    "stack": prov,
                    "arch": a,
                    "usd_month": res["total_usd"],
                    "smallest_budget_that_fits": fits[0] if fits else None,
                }
            )
    for k in (1, 3, 10):
        wk = replace(
            w,
            watch_names=w.watch_names * k,
            discovery_filings=w.discovery_filings * k,
            transcripts_per_month=w.transcripts_per_month * k,
            deep_dives=w.deep_dives * k,
            searches=w.searches * k,
        )
        for a in ("A1_flagship_everything", "A3_cascade", "A5_multi_agent_daily"):
            r.scale_sensitivity.append(
                {
                    "scale": k,
                    "arch": a,
                    "anthropic_usd": arch_cost(a, PROVIDER_STACKS["anthropic"], wk)["total_usd"],
                    "all_haiku_usd": arch_cost(
                        a, {"L2": "claude-haiku-5-5", "L3": "claude-haiku-5-5", "L4": "claude-haiku-5-5"}, wk
                    )["total_usd"],
                }
            )
    r.hurdles = hurdle_table()
    r.value_of_information = voi_table()
    r.audit = {
        "audits": audit_table(),
        "miss_rate_upper95_zero_misses": {
            n: round(recall_ci_upper_zero_misses(n), 4) for n in (20, 50, 100, 300)
        },
    }
    r.correlated_agents = correlated_agents_table()
    r.sample_sizes = sample_size_table()
    r.experiment_costs = experiment_costs()
    return vars(r)


def main() -> None:
    out = build()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(dumps_strict(out, indent=1) + "\n")
    for row in out["budget_fit"]:
        print(
            f"{row['stack']:15s} {row['arch']:28s} ${row['usd_month']:>9.2f}  "
            f"fits ${row['smallest_budget_that_fits']}"
        )
    print("wrote", OUT.relative_to(ROOT))


if __name__ == "__main__":
    main()
