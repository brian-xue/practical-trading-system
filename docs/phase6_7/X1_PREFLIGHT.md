# X1 | What survived from 26 real SEC documents

31 December 2026 · Phase 6 · [Mac summary at 062d8dc](https://github.com/brian-xue/practical-trading-system/blob/062d8dcd61ac2a62ab6e94019be739076d912ae6/docs/phase6_7/results/x1_preflight_summary.md) · [Decision](X1_PREFLIGHT_DECISION.md)

**Follow-up.** The [Luna analysis](X1_LUNA_ANALYSIS.md) covers the subsequent
local pass on all 26 original inputs. See the [updated decision](X1_PREFLIGHT_DECISION.md)
for priorities after that run. The sections below preserve the initial baseline.

**Initial recommendation.** Revise the free extraction step before comparing
models. The strongest immediate return is likely to come from retaining statement headers and
matching dates, units and rows. Of 120 numeric questions with a candidate
spelling in the input, the table reader could not find or interpret the
row in 101. Only 16 have provisional support. No human labels or paid
inference results are available in the published run.

**Owner review.** This report contains diagnostic examples. Complete both blind
passes using the local `results/REVIEW.md` before consulting the examples or
the linked tables. There is no need to repeat the collection.

## Scope and evidence

The Mac run retrieved 13 quarterly reports, one annual report and 12 earnings
releases for 14 issuers. The 12 routine issuers split 4/4/4 across familiarity
groups, span six SIC divisions and include four non-December fiscal year ends.
Two additional filings were pinned by accession. Selection used seed 20270115
and July 2025 through June 2026. The latest recorded retrieval was 31 December
2026. The log counts 88 selection exclusions, two build omissions and 117
unparsed search hits. These counts describe different stages and can overlap.
Unparsed hits limit any inference about the search population.

The [reconciliation](results/x1_preflight_breakdown.md) checks every filing
against the published totals and groups issuers by CIK and SIC. This analysis
uses the published counts and the code that produced them. The underlying
HTML, excerpts, exact timestamps, hashes and review sheets remain on the Mac.
The examples below identify what to inspect. They do not adjudicate the
accounting treatment or establish true absence in the source.

## 1. How much evidence is available?

| Unit of analysis | Opportunities | Structured candidates | Eligible input hits | Provisional matches |
|---|---:|---:|---:|---:|
| 13 quarterly reports | 91 | 77 | 67 | 10 |
| 1 annual report | 7 | 4 | 1 | 0 |
| All periodic reports | 98 | 81 | 68 | 10 |
| 12 releases, retrospective reference | 84 | 72 | 52 | 6 |
| All document questions | 182 | 153 | 120 | 16 |

**Structured coverage is 81/98 (82.7%) at issuer-field level.** The 72 release
candidates reuse associated periodic facts. Counting each place a value could
be read gives 153/182 (84.1%). Treating these as 153 distinct facts would double
count the paired issuers. The 17 unique gaps comprise 12 with no recognized
tag for that accession and five with competing current values. These become
20 and nine gaps respectively after pairing. A missing recognized tag can
reflect taxonomy coverage or an inapplicable concept.

| Numeric field | Periodic tagged / 14 | Periodic hits | Release hits / paired tags | Provisional matches P + R |
|---|---:|---:|---:|---:|
| Revenue | 12 | 10 | 9/10 | 0 + 0 |
| Net income | 14 | 13 | 11/12 | 0 + 0 |
| Diluted EPS | 14 | 12 | 11/12 | 0 + 0 |
| Operating cash flow | 13 | 11 | 6/12 | 3 + 1 |
| Cash and equivalents | 10 | 8 | 8/10 | 7 + 5 |
| Long-term debt | 4 | 4 | 2/4 | 0 + 0 |
| Shares outstanding | 14 | 10 | 5/12 | 0 + 0 |

Long-term debt accounts for 10 of the 17 issuer-level gaps. Check whether
the issuer reports noncurrent debt, total debt or a current portion before
adding concepts. Conversely, every periodic report has a net-income and EPS
candidate. Neither field has a provisionally supported table row. Giving a
model a larger role in these fields before checking the references would
make its errors hard to interpret.

Across the whole sample manufacturing supplies 9/16 provisional matches from
six issuers. Services have 13/14 periodic tags and 13 input hits, yet only one
periodic match. Finance has 16/21 tags and 13 hits. Three industry groups
contain one issuer apiece. The non-December document group has 51/56 hits
versus 69/126 in the other group. All 13 cut-only spellings fall in the
latter. These are small, differently composed groups. A single annual report
cannot establish an annual versus quarterly effect.

## 2. Where the 182 numeric questions went

| Primary diagnostic | Count | Interpretation |
|---|---:|---|
| No recognized tag for this accession | 20 | Check concept coverage and applicability |
| Multiple current values | 9 | Resolve accounting scope and contexts |
| Spelling found only in longer filing | 13 | Compare the retained text with the omitted region |
| Spelling undetected even in full text | 20 | All in releases. Check rounding, scope and omissions |
| Input hit without a recognized row | 65 | Inspect layout and row labels |
| Row found but interpretation unclear | 36 | Inspect column dates, scale, duration and heading |
| Number survived but the matching table did not | 2 | Keep the table and its context together |
| Table and tagged value disagree | 1 | Inspect the original table and periodic reference |
| Provisional match | 16 | Eligible for a limited comparison, still subject to audit |

These primary categories sum to 182. The last five sum to the 120 eligible
hits. An eligible hit requires a period label and a recognized spelling.
A hit alone cannot validate the sign, line item or period. A provisional
match requires compatible table evidence in both the input and the longer
visible text. Both views originate with the same issuer.

**Input selection.** Every periodic filing was cut to 72,000 characters.
The window removed 2,376,181 of 3,384,181 periodic characters (70.2%).
Six reports account for all 13 cut-only spellings, including eight in two
reports. None of the releases was shortened. Of 153 tagged opportunities,
33 (21.6%) lacked a recognized spelling in the input. The true fraction
whose correct value was unavailable remains unknown. A rounded value can
escape the search or an unrelated occurrence can pass it.

**Table interpretation.** The 65 missing rows and 36 unclear rows account
for 84.2% of eligible hits. Investigate these before raising the token budget.
Even if the 13 cut-only cases and two lost tables all became matches with
everything else unchanged, the count would rise only from 16 to 31 of 182.
That is a sensitivity calculation. Moving a window could also lose evidence.

**Context.** All 13 quarterly filings have a selected year-to-date cash-flow
fact. Check quarter versus cumulative spans. Across document questions,
160 have other end dates, 59 have multiple starts ending at the report date
and 24 share-count candidates are dated after the report end. Comparative
columns and cover-page dates can explain these flags. Sixteen documents
contain adjusted-language markers and seven mention multiple scales.
The run found no explicit unit mismatch or suspected scale error in its
classified rows. Sparse table support limits what that zero can establish.

## 3. Cases for source review after the blind passes

| SEC index | Observation from the published run | Specific check |
|---|---|---|
| [10-Q 0001193125-25-264157](https://www.sec.gov/Archives/edgar/data/926282/000119312525264157/0001193125-25-264157-index.html) | 330,602 characters reduced to 72,000. Only one of six selected amounts hit. Five were found only in full text. | Locate the five rows and their headers outside the original input. |
| [10-K 0000029905-26-000009](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/0000029905-26-000009-index.html) | Three cut-only spellings among four candidates. One competing-value case and two tag gaps. | Separate annual coverage loss from concept selection. |
| [10-Q 0001628280-26-028675](https://www.sec.gov/Archives/edgar/data/1383312/000162828026028675/0001628280-26-028675-index.html) | All six numbers hit. Two accompanying tables failed the input check despite matching in full text. | Compare the retained occurrence with the original dated, scaled table. |
| [10-Q 0001193125-26-039347](https://www.sec.gov/Archives/edgar/data/857005/000119312526039347/0001193125-26-039347-index.html) | Seven candidates and seven hits. The reader found no corresponding rows. | Inspect line breaks and header structure before expanding the window. |
| [8-K 0001193125-26-037588](https://www.sec.gov/Archives/edgar/data/857005/000119312526037588/0001193125-26-037588-index.html) | One table disagreement on the release paired with 10-Q 0001193125-26-039347. | Compare EX-99.1 with the periodic filing for line item, GAAP basis, duration, units and rounding. |
| [8-K 0001406666-25-000043](https://www.sec.gov/Archives/edgar/data/1406666/000140666625000043/0001406666-25-000043-index.html) | The complete 2,076-character input had no hits for six selected references. | Check what the exhibit actually discloses and whether it points to additional material. Increasing the window cannot add text here. |

**Timing matters.** For the 12 paired issuers, the same 72 candidates yield
63 periodic hits and 52 release hits. Issuer-level counts imply 43–48 hits
in common and 4–9 hits unique to the release input. The current public table
does not identify the exact overlap. Only 6 of 84 paired field comparisons
had clear matching values and periods. The other 78 had insufficient evidence.
Zero detected pair conflicts provides little reassurance. The one table
disagreement above compares a release with a tagged reference, a different
test. Never use later Companyfacts or questions derived from them as a
release-time predictor.

## 4. What the deterministic baseline measures

The original [regex](../../src/pts/ai_eval/baselines.py) returned four values
in 248 attempts (1.6%), abstained 244 times and had no parser exception.
The attempts include 182 numeric slots, 14 fiscal periods and 52 manual
questions. Among the five numeric fields with implemented patterns it
returned four values in 130 attempts, one revenue and three operating cash
flow. Coverage measures the ability to return a value. It does not establish
correctness or absence.

Only 16/182 numeric slots (8.8%) had sufficiently clear provisional references.
They came from 12 documents and seven issuers. The **0/16** score breaks down
as follows.

| Scored field | Provisional rows | Result | Explanation |
|---|---:|---|---|
| Cash and equivalents | 12 | 12 false abstentions | The baseline has no pattern for this field. |
| Operating cash flow | 4 | 2 false abstentions, 2 period errors | The two returned amounts passed the numeric tolerance but failed the fiscal-period check. A missing period also fails. |

The latter split follows from the outcome totals and the absence of a cash
pattern. The other two returned values had no scorable reference. The code
looks for a narrow fiscal label such as “Q1 FY2026”. It does not establish
whether the statement covers a quarter or year to date. The correct next
comparison is a separately recorded table-aware baseline on fixed inputs.
Preserve this original score. It cannot measure XBRL accuracy, general regex
accuracy, qualitative performance or the effect of an LLM.

## 5. Work and cost

The review allocation is 16 provisional candidates, 162 rows to verify,
52 owner judgements and 18 unresolved rows. The verification and unresolved
queues together include 14 fiscal-period questions. Eight of the 180
queue entries also appear in the ten seeded audits. That leaves 172
additional checks. The 12 priority entries comprise nine competing-value
cases, two lost tables and one disagreement. Paired entries can refer to
the same underlying fact.

| Work assumption | Minutes |
|---|---:|
| 52 labels and 20 repeats at 1.2 minutes each | 86.4 |
| Ten seeded audits at 1.5 minutes each | 15.0 |
| Reading and decision | 60.0 |
| Core subtotal | 161.4 |
| If all 172 additional entries take two minutes each | 344.0 |
| Total with exhaustive investigation | 505.4 |

The estimates imply 2.69 hours of core work or 8.42 hours with full triage.
Checking all twelve priority entries first would add at most 24 minutes
under these assumptions, less if a case is already in the seeded audit.
Doubling row times gives 15.85 hours including the same fixed reading time.
With a fixed document mix and a single hour for reading, scaling all variable
work linearly gives 26.45 hours at 48 issuers and 54.02 at 100. These are
sensitivities. Log actual minutes separately for blind labels, seeded audits
and targeted checks. Keep the seven-day interval for relabelling.

The 26 prompts imply about 343,782 input tokens at four characters per token
or 687,597 at two. Periodic reports account for 75.5% of the first estimate.
Token counts, output truncation and latency have not been measured by a
provider. The following scenarios use the repository price snapshot and
assume 1,800 output tokens per report and 1,600 per release.

| Operating policy | Initial calls | Typical USD | With output caps and retries USD | Dense input with caps USD |
|---|---:|---:|---:|---:|
| A. Rules and XBRL | 0 | 0 | 0 | 0 |
| B. Haiku on all | 26 | 0.0283 | 0.0746 | 0.0992 |
| B. Haiku on releases | 12 | 0.0090 | 0.0445 | 0.0529 |
| C. Haiku plus Sonnet on eight | 34 | 0.1914 | 0.9591 | 1.2281 |
| C. Haiku plus Opus on eight | 34 | 0.3545 | 1.2153 | 1.5806 |
| D. Opus on all | 26 | 1.1316 | 2.3561 | 3.1922 |

Running only on releases saves $0.0193 per pilot and drops the periodic
qualitative questions. Haiku plus selective Sonnet projects 83% lower
token spend than Opus everywhere. No quality equivalence has been shown.
Even at 100 issuers the two policies project about $1.37 and $8.08 at
this mix. Compare minutes saved **after** rechecking, alongside harmful errors.

**Experimental budget.** The four comparison arms include six repeats each
for Haiku and Flash-Lite, Sonnet on all and Opus on the provisional hard eight.
They project $1.1985 typical and $3.3140 with caps, including approximately
$1.4307 of retry exposure in the capped case. Adding optional Flash raises
the latter to $5.0810, beyond the proposed $5 cap. The three batch arms
have about $1.9883 of summed initial holds. The largest single hold is
$0.4685. Holds are temporary reservations. See the [arm table](results/x1_preflight_summary.md)
for individual values. Caps assume 4,000 output tokens and resends at
8,000 and 16,000 for up to two items per arm, one for Opus. Spending remains
zero. The existing $10 prepaid planning assumption is unchanged.

See [methods and reproducibility](X1_PREFLIGHT_METHODS.md) and the
[decision and next checks](X1_PREFLIGHT_DECISION.md).
