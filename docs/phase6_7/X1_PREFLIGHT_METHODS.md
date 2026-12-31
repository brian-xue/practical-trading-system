# X1 preflight | Method notes and changes since Rev 5.7

## Design held fixed

This exploratory workflow reuses the pilot selector, X1 builder, built-sample
checks, scorer, tags, hard-document ranking, prompts and prices. The local
output tree is `runs/ai/x1_preflight`. Nothing populates `gold.json` or
`protocol.lock`. The real pilot, all thresholds and the confirmatory list are unchanged.

- The draw uses seed 20270115, four routine issuers from each familiarity group,
  at least four known SIC divisions and at least three non-December fiscal
  year-ends among routine issuers. Two additional going-concern cases must
  retain the pinned issuer and filing. A search hit does not establish a
  positive label in the truncated text.
- Retain the original July 2025 through June 2026 window, three search pages,
  first 200 requested metadata positions, seeded ordering, duplicate rules,
  exclusions and reserve order. The search service may change the ranking and
  the current ticker map may miss delistings. The cache makes a particular draw
  replayable. It cannot make this a population sample.
- The original substitution order can yield the wrong stratum. The build
  stops in that case. Never select a more convenient reserve or treat a partial
  build as a completed pilot. No expansion of search dates is automatic.

## Implementation corrections before collection

1. An unknown SIC division could previously satisfy the diversity requirement.
   A blank year-end and December dates other than the 31st could count as
   non-December. The selector now requires a known division and parses the month
   of a valid year-end in the initial and final checks. This can change a draw
   when metadata are irregular. The numerical quotas and seed remain fixed.
2. The original builder took the first filename containing ex99, including
   99.2. The preflight uses the 8-K filing index's EX-99.1 type and accepts a
   unique textual attachment. The standalone filename fallback now requires a
   unique 99.1 match. Missing, non-text or ambiguous exhibits are logged.
   The underlying release window and item 2.02 rule are unchanged.
3. The preflight checks excluded issuer IDs, pinned identities and filing dates
   again. It records source links, SHA-256 digests of source bytes, full converted
   text and input, timestamps, selected context histories, omissions and skips.
   A Companyfacts 404 is recorded separately from missing concepts. The client
   stores no request headers. Cache integrity failures stop the run.

## Provisional analysis, outside the acceptance test

The existing regex receives only the input and a fixed field list for each
document kind. It gets no XBRL values, selected questions, manual answers or
period hints. A failed parse is recorded separately from an abstention. The
original regex has deliberately limited labels and units. Missing support for
a field is not evidence that a company omitted it.

A separate text parser reads labelled first-column statement rows, local scales,
signs, end dates and durations without looking up the target. It rejects unclear
periods, mixed scales and apparent adjusted contexts. The visible-source pass
removes inline XBRL header and hidden blocks without changing the model input.
HTML conversion is approximate. A numeric spelling or scale match alone cannot
validate the quantity, accounting scope or fiscal year. In particular, consolidated
versus attributable income and total versus noncurrent debt need attention.

A provisional comparison requires matching text and Companyfacts amounts, a valid
period, corroboration in input and full text, and no detected paired conflict.
The comparison uses the existing unit, quote, date and tolerance rules. Count
abstentions as errors on that subset. This is a methodologically separate check
of the issuer's text, not independent economic evidence. Companyfacts and the
filing share an origin. Release and filing pairs can also share source figures.
No independent label accuracy or true absence probability is reported.

| Review bucket | Interpretation |
|---|---|
| auto_candidate | Strong provisional text support for a tagged amount. Retain the audit. |
| verify | Resolve weak evidence, accounting scope, derived periods or conflicts by hand. |
| judgement | Owner labels for customers, going concern, guidance and revision. |
| unresolved | No usable reference in the automatic checks. The owner may still find one. |

Treat flagged counts as exposure. To estimate error risk, record disagreements
in the seeded audit separately from the intentionally high-risk queue. The audit
samples only candidate rows with an input hit. It cannot measure omitted fields.
Show denominators and concrete passages before any inference about reliability.
The repeated fields, issuer clusters and 14-company limit preclude adoption claims.

## Optional public summary

`--publish` reads only the completed analysis manifest, coverage and economics
JSON files. It checks the pilot quotas and document counts, then renders fixed
fields and validated SEC identifiers in a separate Markdown file. The report
shows provisional denominators and issue counts by filing. It omits raw values,
quotes, source paths from the input, personal settings and all owner worksheets.
The SEC links are built from CIKs and accession numbers. The private manifest
remains the record of exact timestamps, exclusions and hashes.

The publisher checks the repository and research branch and restricts the push
to a single report commit directly above the remote head. It never force-pushes.
The plan, offline replay and incomplete attempts cannot be published this way.

## Verification

The offline suite reported 241 passes and eight multiprocessing deprecation
warnings. The tests include a complete fixture build and cache replay, rate-limit
refusal, sample rejection, owner-edit protection, period/scale checks, retained
digits with a lost table, paired conflicts, SEC contact loading, redaction and
header validation. Local Git tests cover publication, retries, preservation of
unrelated staged files, invalid inputs and incorrect destinations.
To rerun in the repository use

```sh
uv run --frozen --extra dev --with jsonschema==4.25.1 python -m pytest -q -ra tests/test_ai_eval*.py tests/test_x1_pilot*.py tests/test_x1_preflight.py tests/test_p6_ai_costs.py
```

The existing runner imports jsonschema, which is absent from the project dependencies.
The Mac launcher supplies it explicitly and uses the project's locked versions of
NumPy and python-dotenv. The SEC client accepts a contact email anywhere in a
printable ASCII identifier. It loads the repository setting only when the exported
value is empty or absent. It leaves other file settings out of the process environment.
No test validates live SEC layouts, live inference, provider billing or trading outcomes.
