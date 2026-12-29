# P6 Part 2, doc 01: Literature review on AI-assisted investment research

Phase 6, AI-assisted research direction. Written 2026-12-29. Desk research only: no model was
called for benchmarking and nothing was run against a market. Every claim below is the authors'
claim unless it says otherwise; where we checked a number ourselves it says so.

## 1. What we wanted to learn

1. Is there credible evidence that LLM agents produce investment returns after costs?
2. How well do LLMs forecast compared with people, and does extra machinery help?
3. Can historical (backtest) evaluations of LLMs be trusted?
4. What do multi-agent designs add over one model?
5. How cheaply can routine work be done (routing, cascades)?
6. What biases do LLMs bring to financial advice?

## 2. Evidence table

| Source | What it tested | Main finding (authors) | Weaknesses we see | Weight |
|---|---|---|---|---|
| TradingAgents (arXiv 2412.20138) | 7-role multi-agent trader, 3 stocks, Q1 2024 backtest | Beats buy-and-hold and rule baselines; Sharpe 5.6-8.2 | 3 stocks, 3 months, inside model training window; authors call their own Sharpe implausible; about 11 LLM calls and 20+ tool calls per stock per day, no dollar cost; no lookahead control | Very low |
| AI-Trader (HKUDS, arXiv 2512.10971) | Live, uncontaminated benchmark of LLM trading agents | Most agents had poor returns and weak risk control; "general intelligence does not automatically translate to effective trading capability" | Short live window; small number of agent configurations | Moderate (the one live test) |
| FinRobot equity research (arXiv 2411.08804) | Multi-agent equity report on one company (Waste Management) | Reports rated well by 7 reviewers and a GPT-4 judge | One company; no forecast scored against outcomes; no returns; a reviewer said news-driven analysis is "still best left to humans" | Low |
| Qlib (Microsoft) and RD-Agent | ML quant platform; example LightGBM on Alpha158 | Sample information ratio 1.44 after costs (example only) | Official dataset disabled; community data "might not be perfect"; China A-share example; RD-Agent claims not independently evaluated | Tooling, not evidence |
| Lopez-Lira and Tang (arXiv 2304.07619) | LLM sentiment of headlines after the model's cutoff, next-day returns | Positive predictability, strongest in small stocks and on negative news; returns fall as LLM adoption rises | Effect is concentrated where trading costs are highest; decays with adoption | Moderate, short-horizon only |
| Gao, Jiang and Yan lookahead test (arXiv 2512.23847) | How much of LLM "predictive power" is memorised future | Lookahead explains about 37% of a headline-return effect and about 19% of an earnings-call/capex effect; masking names does not remove it | One family of tasks | High, as a warning |
| ChronoGPT (arXiv 2502.21206) | Models trained only on data up to each date | Lookahead bias exists but is modest and task-specific | Small models; few tasks | Moderate |
| Kim, Muhn and Nikolaev (arXiv 2407.17866) | LLM financial statement analysis vs analysts | Paper is WITHDRAWN on arXiv | Do not cite as evidence | None |
| FinanceBench (arXiv 2311.11944) | Questions on public company filings | GPT-4-Turbo with retrieval failed or refused 81% of 150 cases (2023 models) | Old models; retrieval setup matters a great deal | Moderate, as a warning on retrieval |
| FinAgentBench (arXiv 2508.14052) | Agentic retrieval over filings | Found; not read in detail | Not assessed | Not used |
| ForecastBench (arXiv 2409.19839) | Forecasting questions resolved after model cutoffs | Superforecasters Brier 0.096, public 0.121, best LLM (Claude 3.5 Sonnet) 0.122 | Models of 2024; gap may have narrowed | High for calibration questions |
| Metaculus pros vs LLMs (arXiv 2507.04562) | Bot tournament vs professional forecasters | o3 median Brier 0.135 vs pros 0.0225 on the same questions (about 6x worse) | Question mix; small professional sample | High |
| Halawi et al. (arXiv 2402.18563) | Retrieval-augmented forecasting system | System 0.179 vs crowd 0.149; system and crowd averaged 0.146; beats the crowd only on subsets selected after the fact | Crowd aggregation is a strong baseline | High |
| Multi-agent debate study (arXiv 2502.08788) | 5 debate methods, 9 benchmarks, 4 models | Debate often fails to beat chain-of-thought or self-consistency at the same or lower compute; mixing different models helps more than adding rounds | General benchmarks, not finance | High for architecture |
| RouteLLM (arXiv 2406.18665); FrugalGPT | Learned routing between a cheap and a strong model; cascades | More than 2x cost cut without quality loss on general benchmarks; router quality varies by domain | Not tested on finance tasks | High for cost design |
| "Biased echoes" (PMC12204588) | LLM portfolio advice | Over 93% US allocation vs 59% benchmark; trend chasing up to 27.9% vs 9%; more active, higher-fee picks; debiasing prompts help only partly | Advice prompts, not agents | Moderate |
| "Price of Agreement" (ICLR 2026) | Sycophancy in financial agents | Most models fail when the user's stated preference contradicts the correct answer; filtering user framing from the input is one mitigation | Lab tasks | Moderate |

## 3. What the evidence supports

1. **No credible evidence that LLM agents earn excess returns after costs.** The only live,
   uncontaminated test (AI-Trader) found mostly poor results. Every strong backtest we read runs
   inside the model's training period, on few names and a short window, and does not price the
   inference.
2. **LLMs forecast worse than skilled people and roughly like the public.** On post-cutoff
   questions the best systems match the average public forecaster, not experts. Combining the
   machine with the crowd helps a little. This is the key number for P6-F: the realistic gain
   from AI is speed and coverage, not better judgement.
3. **Historical evaluation of LLMs is contaminated by default.** A model trained after the
   decision date "remembers" outcomes. Masking company names does not fix it. Only forward
   evaluation, or a model whose training cutoff precedes the decision, is clean (doc 03 §5).
4. **More agents and more reasoning do not reliably help.** Debate often loses to simpler
   self-consistency at equal compute. Diversity of models matters more than the number of
   rounds. Our own simulation (doc 04 §4) shows why: correlated agents add little.
5. **Routine work can be done far more cheaply than with a flagship model.** Routing and
   cascades cut cost by half or more on general tasks. Whether that holds on financial extraction
   is untested, which is the first cheap experiment we propose (doc 07).
6. **LLMs bring systematic tilts:** home bias, trend chasing, agreeing with the user. A research
   system must be built to resist them, not just prompted.
7. **Retrieval quality decides document tasks.** FinanceBench's failures were mostly retrieval;
   newer models do better, but the lesson is to test extraction against ground truth.

## 4. What it does not tell us

- Whether a current flagship model, used as Brian's research assistant, improves his business
  forecasts. Nobody has measured that for a part-time individual investor.
- Whether cheap models are good enough for filing extraction and news triage on our watch list.
- How much human time AI saves, net of checking its work.

These are the questions the experiments in doc 07 are built to answer cheaply.

## 5. Practitioner and open-source notes

- **TradingAgents** is the most cited open-source multi-agent trader. Its design (analyst roles,
  bull and bear researchers, a trader, a risk team) is useful as a checklist of perspectives. Its
  cost profile is the opposite of what an individual needs: daily calls per stock regardless of
  news. We price it as architecture A5 in doc 06.
- **AI-Trader** is the right kind of evaluation: live, after the model cutoff, with fixed rules.
  We copy its principle (forward only) rather than its system.
- **FinRobot** shows how to structure an equity report with agents; it offers no performance
  evidence.
- **Qlib** is solid infrastructure for factor research. Our historical alpha work already closed
  without an edge (Stage 2), so it adds little now.

## 6. Sources checked

All arXiv identifiers above were opened on 2026-12-29 to read the abstract and, where cited,
the evaluation section. The withdrawn status of 2407.17866 was seen on its arXiv page. Prices
are in doc 06 with their URLs.
