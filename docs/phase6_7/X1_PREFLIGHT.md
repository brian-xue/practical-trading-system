# X1 real-data preflight | 31 December 2026

**Status — collection blocked.** Start point `423e703` on
`research/phase6-7-selection-options`. The free collector and local analysis
are ready for the first authorized SEC run. Hold the paid comparison and all sealing.

The cloud host policy excludes www.sec.gov, data.sec.gov and efts.sec.gov. The request
to add them was denied by the published configuration. No SEC contact was configured.
The client stopped before sending a request. No reusable pilot cache was located.
The failed run retrieved **zero filings**. None of the rates below can be estimated
from that run. Offline fixtures exercised the code only.

## What is known

The pilot pool contains 40 distinct tickers, split 12 familiar, 12 partly familiar
and 16 unfamiliar. The ticker intersection with the confirmatory primary and reserve
list, Track A and the infrastructure exclusion list is empty. CIK separation, SIC
divisions, fiscal calendars, filing eligibility and text exclusions need the live draw.
The [design manifest and projection](results/x1_preflight_plan.json) record hashes,
queries and assumptions. No issuer has been selected or manually labelled.

| Requested evidence | Current state | Produced locally under results/analysis |
|---|---|---|
| Selected companies, exclusions, accessions, retrieval times, hashes | Waiting for SEC | manifest.json |
| Availability by issuer, SIC, division, filing, form, field and document kind | Unmeasured | coverage.json |
| Unavailable input, context, unit, scale, GAAP and cut-window issues | No observed examples | REPORT.md, provisional.json |
| Periodic versus release evidence | No observed pairs | pairs.json |
| XBRL coverage and provisional regex accuracy | No denominator | REPORT.md, coverage.json |
| Derived workload, retry risk and holds | Design projection only | economics.json |
| Exceptions and decision | Review pending | triage.csv, DECISION.md |

## Run and share the summary from the Mac

From your existing checkout on `research/phase6-7-selection-options`, with
[uv](https://docs.astral.sh/uv/) available and GitHub push access, run

```sh
git pull --ff-only && bash scripts/x1_preflight_mac.sh --publish
```

`--publish` reuses a completed `runs/ai/x1_preflight/results/` or runs the free
collection and analysis first. It commits and pushes just
`docs/phase6_7/results/x1_preflight_summary.md` to the same research branch.
The repository is **public**. The file includes counts, filing identifiers,
links, diagnostic categories, workload and cost estimates. Normal Git author
metadata is public too. Raw filings, contact settings, individual predictions,
labels, excerpts and notes stay local. Omit `--publish` for local collection only.

The line `X1 summary on GitHub` confirms publication. Tell the analyst the
summary is ready. No archive or file transfer is needed. Leave the public
summary closed until blind review is complete. If the push fails, restore
GitHub access and rerun the same command. A matching summary is reused.
The publisher stops on unrelated local commits or edits to the report.

The launcher uses Python 3.12. A nonempty exported `SEC_USER_AGENT` takes priority.
Otherwise the preflight reads that setting from the repository's `.env` using
python-dotenv. There is no need to set `UV_ENV_FILE`. Use a single printable ASCII
line with a real contact email. The usual form is `SEC_USER_AGENT="Your Name you@example.com"`.
The parser also accepts an email alone or a contact inside a project identifier.
Only an interactive run without either setting prompts for a contact on a cache miss.

For a local check, run `bash scripts/x1_preflight_mac.sh --check-config`. It reports
the source or a configuration error without printing the value or contacting the SEC.
If a stale shell value masks the file, use `unset SEC_USER_AGENT` in that shell.
Keep the file and contact private. The contact is sent only as the SEC request identity.
The collector needs no model keys and makes no inference calls. It uses one process,
spaces fresh requests by at least 250 ms, stops on refusal or throttling, and preserves
validated responses and retrieval times. If throttled, respect SEC's wait instructions
before rerunning. A failed attempt leaves `runs/ai/x1_preflight/last_failure.json`.
Do not widen dates, redraw or edit the pool to cure a failed check.

When collection succeeds, open **`runs/ai/x1_preflight/results/REVIEW.md` first**.
Leave the analysis closed until completing the blind passes. A second invocation
preserves completed files. Add `--offline` for a separate `replay/` from the same
`cache/` without SEC requests, or `--plan` for the input-free projection.
Keep the folder local. The private working files stay under ignored `runs/`.
No action writes to the confirmatory study or a live trading system.

## Interpretation of the free baseline

The collector retains the original 72,000-character window and tests the same
number spellings in the full filing and in that window. **Failure to find a
spelling is inconclusive.** Companies round amounts, use different units and
present subtotals. An incidental number match can also survive when the relevant
statement disappears. The diagnostics separate these cases from disagreements
with a dated, scaled row. Full source examples are generated only after the draw.

Structured coverage has seven numeric opportunities per document. Periodic
Companyfacts can supply a retrospective comparator for an earlier release.
Using that later filing at the release timestamp would leak future information.
The release-time baseline reads the release text alone. The existing regex
attempts every applicable field, including unsupported fields. The report
separates found values, abstentions and parser failures. Its accuracy denominator
is limited to provisionally corroborated amounts with an unambiguous period.
No XBRL self-score or unaudited accuracy claim enters a decision.

## Economics before the first retrieval

These are projections from repository prices and the existing design of 14
periodic filings plus 11 releases. Estimated prompt sizes are 18,500 and 7,500
tokens respectively. Typical output assumptions are 1,800 and 1,600 tokens.
No provider prices were refreshed, no output was sampled and no money was spent.

| Operating policy | Calls | Typical USD | Capped USD with retries | Dense input sensitivity USD |
|---|---:|---:|---:|---:|
| A. Rules and XBRL | 0 | 0 | 0 | 0 |
| B. Haiku on all inputs | 25 | 0.028 | 0.073 | 0.098 |
| B. Haiku on releases only | 11 | 0.009 | 0.042 | 0.049 |
| C. Haiku on all, Sonnet on eight | 33 | 0.212 | 0.976 | 1.264 |
| C. Haiku on all, Opus on eight | 33 | 0.396 | 1.251 | 1.654 |
| D. Opus on every input | 25 | 1.111 | 2.311 | 3.142 |

The operating policies omit experimental repeats. Eight hard documents are a
routing assumption, five periodic and three releases. Actual ordering remains
provisional until labelling. Dense input doubles estimated input tokens. Capped
amounts assume 4,000 output tokens and both resends at 8,000 then 16,000 tokens
for the largest eligible inputs, at most two per arm or one for Opus. Excess
truncations require a decision. An output truncation probability remains unknown.

| Comparison arm | Documents + repeats | Typical USD | Capped USD | Retry component USD | Sum of batch holds USD | Largest single hold USD |
|---|---:|---:|---:|---:|---:|---:|
| Haiku | 25 + 6 | 0.034 | 0.083 | 0.031 | 0.073 | 0.012 |
| Flash-Lite | 25 + 6 | 0.258 | 0.578 | 0.142 | 0 | 0.131 |
| Sonnet | 25 | 0.556 | 1.470 | 0.628 | 1.183 | 0.234 |
| Opus | 8 | 0.368 | 1.178 | 0.628 | 0.780 | 0.468 |
| Optional Flash | 25 | 0.833 | 1.733 | 0.471 | 0 | 0.416 |

The projected four-arm comparison costs $1.22 typical and $3.31 capped.
The older $1.23 and $3.33 planning figures round repeats up separately by
document kind. Here the existing runner draws six repeats across 25 documents.
The small difference depends on input order. Retain the original budget.
The optional arm raises the capped estimate to $5.04, above the proposed $5 cap.
Batch holds reserve budget until settlement. They do not add to token spend.
Rev 5.7 still requires $10 of prepaid credit for both providers and $50 at the
five-month upper schedule starting from zero. No purchase is authorized.

**Human time dominates the uncertainty.** At 1.2 minutes per label, 50 first
labels plus 20 repeated labels take 84 minutes. Ten audits at 1.5 minutes and
60 minutes for reading bring the estimate to 159 minutes across at least a week.
Allow another two minutes per additional review row. Doubling row times gives
258 minutes before additional exceptions. The fixed-mix workload sensitivity
is 6.66 hours for 48 issuers and 12.79 hours for 100, scaling all row counts
linearly. These are planning sensitivities, independent of the confirmatory design.

Filtering periodic reports out of a cheap pass saves roughly $0.019 per pilot.
That policy loses the periodic qualitative questions unless someone handles them.
The useful measurement is minutes of correct, audited work saved after rechecking.
The monetary difference alone cannot establish incremental value.

See [method notes](X1_PREFLIGHT_METHODS.md) and [the decision memo](X1_PREFLIGHT_DECISION.md).
