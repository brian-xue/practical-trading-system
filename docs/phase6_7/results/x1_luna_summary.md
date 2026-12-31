# X1 pilot | Luna on the original 26 inputs

Exploratory Codex run, gpt-6-luna at low effort as attested by the local coordinator. One pass per document. Original [preflight](x1_preflight_summary.md) at 062d8dc. No provider API runner, owner labels or confirmed accuracy. The release comparison uses later periodic references only after extraction.

## Numeric extraction

All seven numeric questions were asked on every document. Regex found uses the same rows. A quote hit requires the span in the input and the signed number in that span. With header also requires a supplied header span in the input. Neither establishes accounting scope, scale or column alignment.

The last column additionally requires an eligible XBRL candidate with compatible amount, units, fiscal label and explicit time basis. This is a review lead, not a verified answer.

| Group | Rows | Regex found | Luna found | Abstain | Invalid | Quote hit | With header | Also consistent with candidate |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| All | 182 | 4 | 131 | 51 | 0 | 130 | 130 | 111 |
| periodic | 98 | 3 | 74 | 24 | 0 | 73 | 73 | 64 |
| release | 84 | 1 | 57 | 27 | 0 | 57 | 57 | 47 |
| revenue | 26 | 1 | 20 | 6 | 0 | 20 | 20 | 17 |
| net_income | 26 | 0 | 23 | 3 | 0 | 23 | 23 | 22 |
| diluted_eps | 26 | 0 | 23 | 3 | 0 | 23 | 23 | 23 |
| operating_cash_flow | 26 | 3 | 17 | 9 | 0 | 17 | 17 | 16 |
| cash_and_equivalents | 26 | 0 | 20 | 6 | 0 | 19 | 19 | 15 |
| total_debt_long_term | 26 | 0 | 14 | 12 | 0 | 14 | 14 | 6 |
| shares_outstanding | 26 | 0 | 14 | 12 | 0 | 14 | 14 | 12 |
| Eligible spelling | 120 | 4 | 114 | 6 | 0 | 114 | 114 | 111 |
| Missing or unclear table row | 101 | 2 | 95 | 6 | 0 | 95 | 95 | 92 |
| no_table_row | 65 | 1 | 59 | 6 | 0 | 59 | 59 | 58 |
| unclear_table | 36 | 1 | 36 | 0 | 0 | 36 | 36 | 34 |
| truncation | 13 | 0 | 1 | 12 | 0 | 1 | 1 | 0 |
| table_lost_despite_number_hit | 2 | 0 | 2 | 0 | 0 | 2 | 2 | 2 |
| no_recognized_rendering | 20 | 0 | 4 | 16 | 0 | 4 | 4 | 0 |
| no_tag_for_accession | 20 | 0 | 5 | 15 | 0 | 4 | 4 | 0 |
| multiple_current_values | 9 | 0 | 7 | 2 | 0 | 7 | 7 | 0 |
| table_disagreement | 1 | 0 | 1 | 0 | 0 | 1 | 1 | 1 |
| provisional_match | 16 | 2 | 16 | 0 | 0 | 16 | 16 | 16 |

## Fixed provisional comparison

Only 16 of 182 numeric rows have a provisional reference. Keep abstentions and invalid responses in the denominator. No scoring of the other numeric rows, 14 period labels or 52 owner questions. Counts below use the original X1 numeric, fiscal-label and quote checks.

| Method / subset | N | correct | false_abstention | wrong_value | wrong_unit | wrong_period | unsupported | schema_failure | extraction_failure | gold_invalid |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Regex | 16 | 0 | 14 | 0 | 0 | 2 | 0 | 0 | 0 | 0 |
| Luna | 16 | 16 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| periodic | 10 | 10 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| release | 6 | 6 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| operating_cash_flow | 4 | 4 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |
| cash_and_equivalents | 12 | 12 | 0 | 0 | 0 | 0 | 0 | 0 | 0 | 0 |

### Additional checks

Violation counts may overlap. A period error includes a missing required label. The separate duration check does not change the original outcome.

- unit violations on scored Luna rows: 0
- scale violations on scored Luna rows: 0
- period violations on scored Luna rows: 0
- value violations on scored Luna rows: 0
- Scored periodic operating cash-flow rows: 3. Found with explicit YTD basis: 3.
- Invalid responses outside numeric fields: 1.

The fields and issue groups overlap. No row-level answers, private quotes, owner notes or identity data are included. No model selection or protocol change.
