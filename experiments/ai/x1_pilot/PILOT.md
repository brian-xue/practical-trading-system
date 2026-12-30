# X1 pilot: a small, cheap feasibility check (revision 5.4, 2026-12-30)

**Status: prepared, not run.** No provider has been called. A run needs Brian's approval, his own
key and a cap.

## 1. What the pilot is for, and what it cannot show

It is a few days of work at about $1 to $3.50 of API spend. It runs the confirmatory X1 pipeline
end to end on about 14 companies, so problems show up before the five-month study spends money or
labelling time. It looks for four things:

1. **Systematic errors** that repeat across documents, such as a wrong scale, a quarter given as
   the year, or a quote that doesn't carry the value.
2. **How the models compare.** That covers the free rule and XBRL baseline, two inexpensive
   models, a mid-tier model and a flagship model on the hardest documents.
3. **Whether the infrastructure holds** with real documents: the sealed protocol, batch resume,
   resends of cut-off answers, the spending ledger and replay binding.
4. **Whether a larger study is worth running**, and which model tiers it should include.

What it cannot show:

- About 14 companies give about 50 to 90 scored fields. Every interval is wide. The report's intervals are 90%
  and clustered by company, as in the confirmatory scorer, because fields of one company are not
  independent: with 14 companies they are as wide as 14 trials, not 50 to 90.
- No field kind can reach the confirmatory floors at this size.
- With about 2 going-concern positives, recall is an anecdote and not a rate.

The report says this on its first line. Nothing from the pilot is a pass, a fail, or a sign that
a model is ready for production. The confirmatory thresholds are unchanged.

## 2. Kept apart from the confirmatory study

- **Different companies.** The pilot draws from its own pool (`pool.txt`). `select_sample.py`
  refuses a pool that shares a name with any of these:
  - the confirmatory list (`x1/sample_tickers.txt`, primary and reserve);
  - Track A (AVGO, MSFT, GOOGL, AMZN, META and the rest of `TRACK_A_EXCLUDED`);
  - the AI-infrastructure suppliers.
  `build_dataset.py` still drops any document whose text names a Track A company.
- **Different seed** (20270115, not 20270104).
- **Different folders.**
  - Pilot data: `runs/ai/x1_pilot` and `runs/ai/x1_pilot_hard`.
  - Pilot answers: `runs/ai/out_pilot`.
  - Separate seals: each folder gets its own `protocol.lock`.
- **The confirmatory sample list is never edited.** If the pilot shows that a prompt or the scorer
  needs a fix, the change is recorded in the corrections log and committed before the
  confirmatory build. The confirmatory lock then seals the fixed version before any confirmatory
  answer exists.

## 3. The sample (reproducible)

`select_sample.py` takes 12 companies from the pool and 2 going-concern filings.

**The 12 pool companies.** Four come from each familiarity stratum:

| Stratum | Kind of company | Examples |
|---|---|---|
| f | Networking and semiconductor companies Brian knows | Akamai, Skyworks, Viavi |
| p | Software and industrial companies he partly knows | Autodesk, PTC, Fastenal |
| u | Companies he doesn't follow | Insurers, banks, REITs, pharma, food, energy |

The picks are made in rounds from a seeded shuffle. Within each round, a company from a new SEC
industry division, or one with a non-December fiscal year, is preferred until these quotas are
met:

- at least 4 SEC industry divisions;
- at least 3 non-December fiscal years.

If a quota fails, the script stops instead of quietly taking a worse sample.

**The 2 going-concern filings.** They come from the SEC full-text search for
`"substantial doubt" "going concern"`, in 10-Qs and 10-Ks filed from July 2025 to June 2026.
Blank-cheque shells (SIC 6770) and excluded names are dropped. The draw is seeded, and each filing
is pinned by its accession number (`TICKER=ACCESSION`), so the rare case is the document sent.

**Reproducibility.** The SEC answers are cached (`meta.json`, `gc_hits.json`), so the same caches
and seed give the same sample.

**The manifest.** `sample_manifest.json` records:

- the picks;
- the pool's hash;
- the query;
- the hits' hash;
- the rules.

`freeze.py` seals the manifest with the data.

**Difficult cases.** `tag_cases.py` tags each document from the files alone, with no judgement:

| Tag | What it marks |
|---|---|
| `unit_change` | A unit change |
| `period_ambiguity` | A non-December year or a 10-K |
| `conflicting_figures` | A release with non-GAAP or adjusted figures |
| `missing_field` | An XBRL value not in the text sent, or a field labelled not stated |
| `going_concern` | A going-concern filing |
| `cut` | A document cut to the text budget |

The report lists any case the sample didn't reach as untested.

**The flagship subset.** `make_subset.py` copies the 8 hardest documents into
`runs/ai/x1_pilot_hard`: going-concern documents first, then the documents with the most
difficult tags, with a seeded tie-break. The flagship model runs on that subset only.

## 4. Methods compared

| Method | Tier | How it runs | Repeat share |
|---|---|---|---|
| Rule baseline (regex) and XBRL coverage | Deterministic, free | Local | |
| claude-haiku-5-5 | Inexpensive | Anthropic batch | 25% of documents twice |
| gemini-3.5-flash-lite | Inexpensive (Flash class) | Google standard | 25% of documents twice |
| claude-sonnet-5-6 | Mid-tier | Anthropic batch | |
| claude-opus-5-6 | Flagship reference, 8 hard documents | Anthropic batch | |
| gemini-3.8-flash (optional) | Larger Flash model | Google standard | |

The repeated documents measure run-to-run agreement. A consistent wrong answer is counted apart
from a consistent right one.

The optional gemini-3.8-flash arm is Brian's decision. It adds up to $1.73 and takes the upper
bound to $5.06.

**OpenAI is left out.** gpt-6-luna is priced like Haiku, but it would need a third account and a
$5 prepayment for one more data point.

**The small-model question.** "Is a cheap model enough for routine work?" is answered as a screen,
not a verdict. Routine fields are the XBRL-tagged fields in periodic reports. On those fields, the
screen checks whether a cheap model makes at most one error more than the mid-tier model and no
unit or period error. If it does, the larger study is worth running with that model as the main
candidate. If it doesn't, the report shows where it fails.

## 5. Ground truth and human work

Most gold values are deterministic. Numeric fields in periodic reports come from the company's
own XBRL facts, with the period checked (revision 5.4). Two kinds of check stay with Brian:

| Check | Size | Time |
|---|---|---|
| Manual labels (largest customer and going concern per report; guidance and revision per release) | About 50 rows | About 1 h |
| Spot audit of XBRL values against the document text | 10 values | About 15 min |
| Gold review where every model that answered a row is wrong, with at least two models (the report lists these rows first, because a common error usually means the gold or the prompt is wrong; the flagship answers only the hard documents, so a row counts the models that scored it) | | About 15 min |
| Reading the report and deciding | | About 1 h |

In total that is about 2.5 to 3 hours of his time.

## 6. Cost and time

The cost script is `scripts/x1_pilot_costs.py` and writes
`docs/phase6_7/results/x1_pilot_costs.json`. It uses the same worst-case method as the five-month
plan: every call at its whole output cap, plus the permitted resends at twice the cap, plus each
batch reservation.

| Arm | Typical | Upper |
|---|---|---|
| Haiku (batch) | $0.04 | $0.09 |
| Flash-Lite | $0.27 | $0.59 |
| Sonnet (batch) | $0.56 | $1.47 |
| Opus on 8 documents (batch) | $0.37 | $1.18 |
| **Base total** | **$1.23** | **$3.33** |
| Optional gemini-3.8-flash | $0.83 | $1.73 |

**Cash.** Anthropic needs a $5 prepayment, and what the pilot doesn't use stays as credit for later
runs. Google bills after use. Together that is about $5.59 at most.

**Resend limits.** They are per run: `--resend-truncated 2` for Haiku, Flash-Lite and Sonnet, and
1 for Opus.

**Time.** About 2 to 3 days end to end:

| Day | Work |
|---|---|
| 1 | Build and label (Brian's Mac, about 1.5 h) |
| 1 or 2 | Seal and free dry runs; the three Anthropic batches run in parallel (each finishes within 24 h, usually much sooner) |
| 2 or 3 | The Google runs finish in minutes. Then the comparison and the reading |

## 7. Failure modes to watch

| Failure | Where it shows | What to do |
|---|---|---|
| SEC rate limit or a changed page layout during the build | `build_dataset.py` stops or skips a company | Rerun; skipped names fall to the reserve list |
| Too few going-concern filings, or a quota not met | `select_sample.py` stops | Widen the date range by a quarter, never the quotas |
| A pinned filing has no earnings release | Fewer releases than costed | Expected for distressed issuers; the cost table already assumes about 0.8 releases per company |
| Answers cut off at the cap | `truncated_items` in the summary | Resend up to the limit above; above that, nothing is sent, and the cap is a decision |
| A saved answer replayed against a changed document or prompt | `StaleRecord` | Never edit sealed files; rebuild and reseal instead |
| Every model that answered a row got it wrong (at least two) | `every_model_wrong` in the report | Check the gold first |
| XBRL gold that the spot audit disputes | `unverified_gold` in the report | Left out of every share, error count and screen; fix the gold or leave the field out |
| A batch left open after a crash | The ledger shows it pending | Run the same command again; it collects the batch and charges nothing new |

## 8. How to read the result

These guides were written before any answer exists. They are suggestions for the decision, not
acceptance tests.

**Infrastructure is ready if all of these hold:**

- every run finishes;
- no `StaleRecord` and no ledger mismatch;
- the ledger agrees with the providers' consoles within $0.05;
- at most 2 cut-off answers per run after resends.

**A larger study is worth running if either holds:**

- the small-model screen flags at least one cheap model, or
- the mid-tier model finds the manual-field values (customer share, going concern, guidance) that
  the rule baseline misses.

**Don't scale up yet if either holds:**

- the mid-tier model is wrong on more than 1 in 10 routine XBRL fields after the gold has been
  checked, because then the task or the prompt needs work first;
- most errors come from one systematic cause that a prompt or scorer fix would remove; fix it and
  rerun the free baseline first.

## 9. Execution checklist (Brian's Mac; everything is free until step 9)

1. **Get the branch and set the SEC identity.** `git switch research/phase6-7-selection-options && git pull`,
   with `SEC_USER_AGENT` set in his own shell.
2. **Select the sample:**
   `uv run python experiments/ai/x1_pilot/select_sample.py --out runs/ai/x1_pilot`
3. **Build the documents:**
   `uv run python experiments/ai/x1/build_dataset.py --tickers runs/ai/x1_pilot/pilot_tickers.txt --out runs/ai/x1_pilot --target 14 --seed 20270115 --audit-n 10`
4. **Label.** Fill `runs/ai/x1_pilot/labels.csv` and `xbrl_audit.csv`, then run
   `uv run python experiments/ai/x1/make_gold.py --data runs/ai/x1_pilot` until it reports no
   problems.
5. **Tag the cases and make the flagship subset:**
   `uv run python experiments/ai/x1_pilot/tag_cases.py --data runs/ai/x1_pilot`
   `uv run python experiments/ai/x1_pilot/make_subset.py --data runs/ai/x1_pilot --out runs/ai/x1_pilot_hard --n 8`
6. **Seal both folders:**
   `uv run python experiments/ai/freeze.py --exp x1 --data runs/ai/x1_pilot`
   `uv run python experiments/ai/freeze.py --exp x1 --data runs/ai/x1_pilot_hard`
7. **Free dry runs:**
   `uv run python experiments/ai/run.py --exp x1 --data runs/ai/x1_pilot --adapter regex --out runs/ai/out_pilot`
   and `--adapter mock-noisy`.
8. **Approval point.** Brian approves the runs and a cap, for example `--month-cap-usd 5`. He puts
   the keys in his own shell only and sets `PTS_AI_EVAL_ALLOW_PAID=1`.
9. **Paid runs, each with `--live --month-cap-usd 5 --out runs/ai/out_pilot`:**
   - a smoke run per provider first: the Haiku and Flash-Lite commands below without `--batch`
     and with `--cap-usd 0.01` (Haiku) or `--cap-usd 0.06` (Flash-Lite). Each stops after one or
     two calls with one line that starts `stopped at the cap:` and exit code 1; that is the expected
     result, not a crash. Those answers are kept, so the full run doesn't pay for it again;
   - `--adapter anthropic --model claude-haiku-5-5 --batch --repeat-share 0.25 --data runs/ai/x1_pilot`
   - `--adapter anthropic --model claude-sonnet-5-6 --batch --data runs/ai/x1_pilot`
   - `--adapter anthropic --model claude-opus-5-6 --batch --data runs/ai/x1_pilot_hard`
   - `--adapter google --model gemini-3.5-flash-lite --repeat-share 0.25 --data runs/ai/x1_pilot`
   - if a summary lists cut-off answers, rerun that command without `--batch`, with
     `--resend-truncated 2` (1 for Opus).
10. **Compare:**
    `uv run python experiments/ai/x1_pilot/compare.py --data runs/ai/x1_pilot --hard-data runs/ai/x1_pilot_hard --runs runs/ai/out_pilot`,
    then read `runs/ai/out_pilot/pilot_report.md`.

The offline tests in `tests/test_x1_pilot.py` cover:

- selection, quotas and separation;
- the pinned filings;
- the tags and the subset;
- the report end to end with recorded answers;
- the refusal of a stale answer;
- the cost bound.
