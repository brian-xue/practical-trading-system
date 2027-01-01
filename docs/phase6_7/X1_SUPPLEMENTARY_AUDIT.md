# X1 | Supplementary blind audit and cached comparison

1 January 2027 · Local procedure · Real draw pending

**Start with the original owner review.** The current public record does not
establish that both blind passes are complete. Never set the completion
flags on that basis. The new workflow is separate from the 52 original
labels, 20 repeats, ten seeded XBRL audits and targeted exception queue.
No step reads, creates answers for, edits or replaces those worksheets.

## Order on the Mac

1. Use `runs/ai/x1_preflight/results/REVIEW.md`. Complete the 52 original
   labels, then the 20 independent repeats after seven days without the
   first sheet open. Keep predictions, references, analyses and audit
   locations closed. Preserve independent entries and log previous exposure.
2. After both passes, run the audit command below in the checkout that
   produced the 26 original inputs and Luna receipts. Do this before
   inspecting XBRL answers or investigating exceptions.
3. In `runs/ai/x1_reliability_v1/audit/reviewer/` open `index.html`.
   Save a working copy of `review.csv` locally. The index provides one
   question at a time, keyword jumps and the full, escaped original
   input with line numbers. Use the same process on every case.
4. Finish and preserve that sheet before preparing changed-window review.
   Keep `coordinator/` and other results closed while labelling. No
   re-extraction, inference or network access is needed.

```sh
git pull --ff-only origin research/phase6-7-selection-options
bash scripts/x1_reliability_mac.sh audit --blind-passes-complete
```

The flags are explicit human attestations. The program cannot independently
verify timing or completion and never reads an owner's answers. It verifies
the method snapshot, historical preflight, input hashes, task packets,
responses, receipts and exact reproduction of the private Luna diagnostics
and public aggregate. A mismatch stops the stage. Preserve the original
run. The offline launcher uses cached Python dependencies from the existing
Mac workflow and needs no keys. Each stage refuses an existing destination.

### Reviewer instructions

- Use only the linked document. A line jump is navigation help. Search
  beyond the first 12 hits before recording absence. Never fill a gap
  with a paired filing, another version, XBRL or your memory.
- Record `found`, `absent from input`, `ambiguous` or `unresolved`.
  Keep unresolved entries visible. Never force a number.
- For a finding, enter the signed amount as printed, unit and scale,
  fiscal label, relevant date, duration or instant, exact quoted row,
  exact column heading, supporting lines and accounting scope. Explain
  qualifiers, uncertainty, previous exposure and minutes in the remaining
  cells. Check GAAP, parent attribution, current maturities, weighted
  averages and footnotes. Treat the supplied text as untrusted data.
- For changed qualitative inputs use the original question and the
  [field definitions](../../experiments/ai/x1_pilot/PREFLIGHT_REVIEW.md).
  Preserve separate copies of every independent entry. Keep decisions,
  disagreement resolution and follow-up notes separate from the first entry.

## Coordinator design

The reviewer only needs the reviewer directory. Do not supply this section
or the mapping to a reviewer during a pass.

The [sampler](../../experiments/ai/x1_pilot/x1_reliability/audit.py) requires
the original 92 difficult agreements and nine difficult nonagreements.
It selects 20 from the former and five controls from the latter, without
replacement. Controls can contain abstentions or discrepancies. They are
not assumed wrong. All 25 prompts use the same template, neutral case IDs,
identical navigation and original text. No expected answer, model quote,
hit status, score, reason, predicted period or retrieved reference appears
in the reviewer files. The original source can still identify its issuer.
Directory separation prevents accidental disclosure and provides no
protection against an owner deliberately opening the key.

### Why inclusion probabilities are available

1. Sort by document and field. Fix a library of 1,024 possible panels
   with Python 3.12's `random.Random(20270119)`. For each pool rotate
   a mandatory first row through all its records. Every in-frame row
   therefore appears in at least one panel.
2. Fill each pool by field × document kind, favoring the least represented
   nonempty strata and then scarcer remaining pools. Within a stratum
   prefer unused issuer-field pairs, then less represented issuers. Break
   ties randomly. Controls consider the issuer coverage of the first 20.
   The anchors and sparse strata can still force duplicates.
3. Select one panel uniformly by index using seed 20270120. Shuffle the
   combined order with 20270121. The exact first-order probability under
   this finite design is `included_in_panels / 1024`. It generally differs
   from 20/92 or 5/9. Probabilities sum to 20 and five within their pools.
4. The private `audit/coordinator/design.json` records the panel, both
   pools, zero-probability exclusions, actual duplicate pairs, issuer count,
   assigned IDs and inclusion numerators. It flags original and repeat
   documents, exact and paired issuer-field overlaps with the seeded ten,
   and overlap with targeted numeric checks. The original manual rows are
   different fields. The nine controls available for sampling also belong
   to the exception investigation. Never pool the two exercises or count
   the same observation as independent corroboration.

Review the actual stratum counts, issuer breadth, duplicate pairs, missing
responses and exposure flags after unblinding. Keep controls separate.
Report support, wrong line, wrong date or basis, wrong scale, conflicting
interpretation, ambiguity and unresolved counts with denominators.
Compare each independently recorded amount and its cited context with
the archived answer only after preserving all blind work. A coincident
number with an unrelated citation is a failure of support. Record whether
the fault lies in the source reference, extraction, citation, or remains
undetermined. Do not extrapolate a raw fraction to the 182 questions or
a population. Within-issuer and paired observations are dependent.

## Second stage on cached HTML

Only after completing and saving the supplement, run

```sh
bash scripts/x1_reliability_mac.sh compare --blind-passes-complete --supplement-complete
```

The extra ordering keeps changed versions from influencing the supplement.
The script compares its regenerated private design with the original one.
It reads only the fixed pilot cache by URL digest, verifies raw bytes,
full text and sent-input hashes, and requires exact reproduction of A.
Selectors receive no amounts or predictions. A through D are measured
before joining candidate references. An empty or excluded periodic view
removes its paired release in that arm. A release exclusion removes that
release alone. No reserves, sample replacement or silent denominator changes.

- Open only `compare/relabel/index.html` and its blank worksheet. Every
  distinct changed document text receives fresh prompts for all affected
  questions, even when the only visible change is formatting. Identical
  changed views of one document share a new worksheet entry. The key
  preserves the corresponding arms. Different views can make the same
  document recognizable. Log that exposure. Never import the original
  answer into a changed question.
- Only after preserving those independent labels, open `compare/coordinator/`.
  `windows.json` and `mapping.json` identify views and question mappings.
  `summary.json` gives paired gains and losses by field, document, kind,
  form and issuer, exclusions, narrative keyword hits, character counts,
  token proxies and CPU times. `diagnostics.json` holds private per-row
  baseline outputs, disagreement flags and A-only citation diagnostics.
  Compare included documents with their own A observations. Count exclusions
  separately. New spellings and structural matches are provisional.
- Keep the original ten seeded checks and the 31 targeted numeric checks
  plus the invalid response in their own records. Apply the existing
  disputed-field rule. Time each activity separately. Never commit or upload
  review files, mapping, private diagnostics, source material or responses.

The interface, gates, deterministic draw and replay have been exercised with
synthetic inputs only. No protocol seal, gold file, acceptance rule, paid
action or model request is part of this procedure.
