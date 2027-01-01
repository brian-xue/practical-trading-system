# X1 | Which work merits a model call?

1 January 2027 · Phase 6 · Preliminary operating scenarios

**Measure reviewer minutes before buying model capacity.** At 100 issuers
per quarter the middle review scenario takes 18.67 hours. At an assumed
$30 per hour that is $560. A small-model API reading every document would
cost about $0.40 at the repository price snapshot. The actual Codex run
has no measured dollar cost or latency in the public record.

## Proposed handling by field

These are research routes. There is **no automatic acceptance**. Retain
a value for human adjudication only with its source, date, unit, line and
qualifiers. Use an accepted value downstream only after independent review
under the existing protocol. Keep disputed fields withheld. An unresolved
question remains an abstention or an explicit pending item.

The evidence column uses the [historical pilot](X1_LUNA_ANALYSIS.md).
Ratios are candidate agreements among eligible document questions. The
periodic and release members of a pair can share the same reference.

| Field | Evidence | First extraction and cross-check | Escalation or abstention |
|---|---|---|---|
| Revenue | 17/19 | Compare accession-matched XBRL to the consolidated GAAP column and dated total. | Ask a small reader for an alternate row or note. A reviewer resolves segment-only or adjusted amounts. |
| Net income | 22/24 | Compare the parent-attributable line with the concept and noncontrolling interest. | Withhold a consolidated total if attribution remains open. |
| Diluted EPS | 23/23 | Match the diluted GAAP per-share row and period. Ignore the statement's million-dollar scaling for EPS. | Abstain on basic-only or adjusted-only values. Review continuing-operations alternatives. |
| Operating cash flow | 16/17 | Check the fiscal start, end and cumulative cash-flow statement. Keep annual and quarter durations separate. | Withhold a standalone later quarter. Review uncertain fiscal calendars or derived spans. |
| Cash and equivalents | 15/16 | Compare the period-end balance sheet with the instant concept. | Review restricted cash and combined balances. Abstain if no compatible line survives. |
| Noncurrent long-term debt | 6/6, eight other answers lack eligible comparisons | Read the balance sheet together with the maturity note. Separate the current portion, leases and total debt. | Route conflicting concepts to a person. Never infer the missing split from a matching number. |
| Shares outstanding | 12/15 | Require actual common shares, a stated instant and share units. | Resolve cover date versus period end and multiple classes. Exclude weighted-average and diluted counts. |
| Fiscal period | 14 unscored | Reconcile the form, stated fiscal calendar, end date and compatible contexts. | Abstain on ambiguous years or quarters. Never infer fiscal year solely from the calendar year. |
| Largest customer share | 14 owner questions | Locate concentration notes, the single largest customer and total-revenue denominator. | A person resolves combined customers, receivables and absence. |
| Going concern | 14 owner questions | Retrieve the full substantial-doubt passage with negations and mitigation. | Human judgement remains essential for boilerplate, resolution and absence. |
| Next-period guidance | 12 owner questions | Preserve range endpoints, units, fiscal target and GAAP basis before computing a midpoint. | Refer multiple horizons, segment outlook and conditional language to a reviewer. |
| Guidance revision | 12 owner questions | Locate explicit action wording and its comparable prior outlook. | Abstain when a growth comparison is the only evidence. Require human confirmation. |

Cash, diluted EPS and revenue are the clearest candidates to test with
minimal model involvement. The cleanest EPS agreements still have zero
provisionally scored rows. No route has demonstrated verified reliability.
For a release-time use case, a later periodic filing can only be a retrospective
check. Never send that later information to a live extractor.

## Which work could be automated?

| Route | Coverage and false-acceptance risk | Cost and maintenance |
|---|---|---|
| XBRL only | 81/98 periodic issuer-field candidates. Context filters help, but concepts, dimensions and issuer tagging can be wrong. | No inference spend. Maintain concept mappings, calendar and accession logic. |
| XBRL and table reader | Independent row selection can reject wrong dates and scales. Ambiguous layouts force abstention. Real coverage pending. | No inference spend. Maintain HTML layout, labels, sign and unit handling. |
| Small reader with checks | Luna returned 131/182. A lexical or numerical agreement can still cite the wrong line. | Review unsupported answers, monitor schema drift and keep original evidence. |
| Selective stronger model | Value unknown. Test only unresolved cases with sufficient input evidence after review and separate approval. | Additional calls, provider maintenance and review. Measure net minutes saved and new consequential errors. |
| Human adjudication | Can resolve footnotes and accounting definitions. Absence, disagreement and repeatability still need tracking. | Record time, repeatability, residual errors and opportunity cost. Keep a separate sample of apparently easy cases. |

A shared issuer error can survive XBRL, table and model agreement. A targeted
queue reveals failure mechanisms but cannot measure the false-acceptance rate
among apparently successful cases. The [supplement](X1_SUPPLEMENTARY_AUDIT.md)
collects direct evidence on a sampled subset. Report unresolved labels,
control outcomes and issuer concentration separately.

## Quarterly sensitivity

**Observed inputs.** The 14-company pilot contains 26 documents, 182 numeric
questions, 14 fiscal labels and 52 judgement questions. The union of previous
and new numeric priorities is 31. It includes 20 returned answers outside
the complete evidence check, six eligible abstentions and five additional
priority cases. The 92 difficult agreements are a separate group.

**Inference assumptions.** Scale the pilot mix linearly. The existing
preflight estimates 343,782 input tokens, or 687,597 at two characters per
token. Assume 1,800 output tokens per periodic filing and 1,600 per release,
44,400 total per pilot. Use the [repository price snapshot](../../src/pts/ai_eval/prices.py)
in USD per million tokens. The small API is gpt-6-luna at $0.10 input and
$0.50 output. The strong comparison is Opus at $4 input and $20 output with
a 50% batch discount. Selective escalation repeats 10% of representative
token volume on that batch route. This fraction is a sensitivity assumption.
Dense small uses the dense input estimate and 4,000 output tokens per
document on one attempt. It excludes retries, holds, minimum prepayment,
subscriptions, retrieval infrastructure and provider overhead.

| Companies | Expected documents | Numeric questions | Small API USD | Dense small USD | Small + 10% strong USD | All strong batch USD |
|---:|---:|---:|---:|---:|---:|---:|
| 50 | 92.9 | 650 | 0.202 | 0.431 | 0.606 | 4.041 |
| 100 | 185.7 | 1,300 | 0.404 | 0.863 | 1.212 | 8.083 |
| 500 | 928.6 | 6,500 | 2.021 | 4.313 | 6.062 | 40.413 |
| 1,000 | 1,857.1 | 13,000 | 4.041 | 8.626 | 12.124 | 80.826 |

**Review assumptions.** Targeted-only hours cover 31 numerical checks at
two minutes each per pilot. The middle scenario adds a 10% spot check of
the 92 difficult agreements at two minutes, all 52 judgement items at
1.2 minutes and 14 fiscal labels at one minute. This gives 156.8 minutes
per 14 issuers. The full scenario uses all 182 numeric questions plus the
same judgement and fiscal work. The middle case leaves many questions
unexamined. No automatic acceptance or safety claim follows from that
choice. These are recurring workload scenarios. The one-time supplementary
audit, protocol repeats, seeded audits, exceptional invalid-response handling,
reading, onboarding and engineering maintenance are separate.

| Companies | Targeted numeric hours only | Middle hours | Full hours | Middle at $30/hour |
|---:|---:|---:|---:|---:|
| 50 | 3.69 | 9.33 | 26.21 | $280 |
| 100 | 7.38 | 18.67 | 52.43 | $560 |
| 500 | 36.90 | 93.33 | 262.14 | $2,800 |
| 1,000 | 73.81 | 186.67 | 524.29 | $5,600 |

At 1,000 companies the modeled all-strong versus small API difference is
about $76.79. At $30 per hour, saving **9.2 seconds per issuer** would
cover that difference before implementation costs. No measured time saving
or quality advantage supports that substitution yet. One extra hour of
quarterly maintenance costs $30 at the same rate. This can outweigh the
token benefit of extensive custom parsing at small scale. Doubling review
times doubles the hour and opportunity-cost columns. A different document
mix, especially longer reports or overlapping issuers, changes these estimates.

For the next experiment time retrieval, reading, verification, corrections
and unresolved cases separately. Compare errors and minutes on the same
issuer-fields. Price any extra reader only after measuring the residual
problem. Reproduce the figures with `bash scripts/x1_reliability_mac.sh synthetic`
under `economics` in the [aggregate](results/x1_reliability_synthetic.json).
