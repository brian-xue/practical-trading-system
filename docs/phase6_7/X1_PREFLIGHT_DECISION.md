# X1 decision | Revise the free extraction step before paid evaluation

31 December 2026 · Phase 6 · [Published run 062d8dc](https://github.com/brian-xue/practical-trading-system/commit/062d8dcd61ac2a62ab6e94019be739076d912ae6)

**Keep the 14-company sample and pause paid evaluation.** The Mac collection
succeeded. No repeat download, new draw or purchase is needed. Preserve the
original inputs and owner worksheets. This is an exploratory assessment.

## Why revise

- The 14 periodic reports yielded 81 structured candidates for 98 company-field
  opportunities. The corresponding releases reuse those references. They cannot
  show what a live system knew when earnings were announced.
- Of 182 numeric document questions, 120 passed a spelling and period screen.
  Only 16 had provisional table support. On 101 of the 120 the parser could
  not locate or interpret a table row. Enlarging the text window alone cannot
  be assumed to resolve those cases.
- The existing regex scored 0/16 on a narrow subset from seven issuers. Most
  of those questions concern a field the regex never implemented. These results
  provide no estimate of model performance or owner-verified label quality.
- The four-arm comparison projects $1.20 typical token spend. Reviewing the
  full exception list would take an estimated 5 h 44 min on top of 2 h 41 min
  for the core work. Both time estimates await measurement. No paid run has occurred.

## Next work, in order

1. **Keep the blind passes separate.** Use the Mac's
   `runs/ai/x1_preflight/results/REVIEW.md`. Label the original inputs,
   then repeat the designated rows after seven days without the first sheet.
   Keep the analysis and audit material closed until both are complete.
   Record any prior exposure to answers. Preserve all independent entries.
2. **Test the references.** Complete the ten seeded spot checks separately
   from the targeted queue. Investigate the twelve priority entries first
   within that queue. Apply the existing disputed-field rule. Track time
   and failures by cause. Reviewing every exception is a workload sensitivity.
3. **Compare extraction changes on the existing cache.** Keep the current
   72,000-character inputs as the baseline. Test table and header recovery
   on identical text before testing different windows. For any new window
   preserve both versions, repeat the exclusions and blind labels affected
   by the change, and record gains and regressions on the same issuer-fields.
   Never select a window by searching for an expected answer.
4. **Revisit model spending only after review.** Prioritize residual qualitative
   tasks with enough input evidence. Compare review minutes saved, new errors
   and abstentions against the corrected free approach. Use stronger models
   only for a demonstrated residual problem. Drop any route whose rechecking
   consumes the time it saves.

No sampling rule, acceptance threshold, label, protocol lock or confirmatory
study has changed. [Full analysis](X1_PREFLIGHT.md) and
[reconciliation](results/x1_preflight_breakdown.md) are for use after the blind passes.
