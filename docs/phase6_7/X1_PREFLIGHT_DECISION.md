# X1 decision | Audit Luna's evidence before paid evaluation

31 December 2026 · Phase 6 · [Preflight 062d8dc](https://github.com/brian-xue/practical-trading-system/commit/062d8dcd61ac2a62ab6e94019be739076d912ae6) · [Luna 14e25c0](https://github.com/brian-xue/practical-trading-system/commit/14e25c0e1b108379b28f504597e75c295eb9e81c)

**Continue the 14-company pilot with Luna as the first reader and keep
paid escalation on hold.** The original documents and one local pass are
sufficient for the next audit. Preserve the inputs, responses and owner
worksheets. No repeat download, new draw or inference is needed.

## What the local run changed

- The 14 periodic reports yielded 81 structured candidates for 98 company-field
  opportunities. The corresponding releases reuse those references. They cannot
  show what a live system knew when earnings were announced.
- Luna answered 131 of 182 numeric questions, up from four for regex.
  On 101 difficult rows, 95 answers had a quote and header and 92 also
  passed the candidate checks. None of those 101 has a provisional score.
  Header placement and accounting scope still require source checks.
- Luna scored 16/16 against the same provisional references on which
  regex scored 0/16. These cover only cash and operating cash flow from
  seven issuers. Twelve rows concern cash, which the regex never implemented.
  Overall accuracy and qualitative performance remain unknown.
- Of 51 abstentions, 45 lack an eligible comparison. Of 20 answers outside
  the full evidence screen, 17 lack one too. Resolve input selection and
  reference coverage before escalating to another reader.
- The four-arm comparison projects $1.20 typical token spend. Reviewing the
  full exception list would take an estimated 5 h 44 min on top of 2 h 41 min
  for the core work. Both time estimates await measurement. No paid run has occurred.

## Next work, in order

1. **Keep the blind passes separate.** Use the Mac's
   `runs/ai/x1_preflight/results/REVIEW.md`. Label the original inputs,
   then repeat the designated rows after seven days without the first sheet.
   Keep the analysis and audit material closed until both are complete.
   Record any prior exposure to answers. Preserve all independent entries.
2. **Test the references.** Keep the ten seeded spot checks separate.
   Begin with the original twelve priority entries in the
   [targeted review](X1_LUNA_ANALYSIS.md#spending-and-next-checks).
   Also sample agreements to detect plausible but misplaced evidence.
   Apply the existing disputed-field rule. Track time and failures by cause.
3. **Compare input selection on the existing cache.** Keep the current
   72,000-character cap as the baseline. Check whether retaining intact
   tables, dates and units recovers evidence lost to truncation. For any new
   window preserve both versions, repeat the exclusions and blind labels affected
   by the change, and record gains and regressions on the same issuer-fields.
   Never select a window by searching for an expected answer.
4. **Revisit model spending only after review.** Prioritize residual qualitative
   tasks with enough input evidence. Compare review minutes saved, new errors
   and abstentions against the local workflow. Use stronger models
   only for a demonstrated residual problem. Drop any route whose rechecking
   consumes the time it saves.

No sampling rule, acceptance threshold, label, protocol lock or confirmatory
study has changed. See the [Luna analysis](X1_LUNA_ANALYSIS.md). Keep the
[original source examples](X1_PREFLIGHT.md) and
[issuer breakdown](results/x1_preflight_breakdown.md) for after the blind passes.
