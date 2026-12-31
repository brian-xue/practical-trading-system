# X1 pilot | SEC preflight summary

**Provisional.** No owner verification, XBRL self-score, paid inference or adoption decision.
Latest filing retrieval 2026-12-31. Seed 20270115. Filing window July 2025 through June 2026.
14 issuers, 4/4/4 routine plus two pinned filings, 12 releases. 6 routine divisions and 4 non-December year ends.
88 selection exclusions, 2 build omissions and 117 unparsed search hits.

## Coverage

Tagged and eligible counts use seven numeric fields per document. Release references come from the associated periodic filing and may be unavailable at release time. Regex attempts include manual fields. The last column scores only provisionally supported amounts. A missing number spelling cannot establish absence.

| Group | Tagged/slots | Eligible | Only in full text | Regex found/all | Abstain | Parse error | Correct/scored |
|---|---:|---:|---:|---:|---:|---:|---:|
| All | 153/182 | 120 | 13 | 4/248 | 244 | 0 | 0/16 |
| form · 10-K | 4/7 | 1 | 3 | 0/10 | 10 | 0 | n/a |
| form · 10-Q | 77/91 | 67 | 10 | 3/130 | 127 | 0 | 0/10 |
| form · 8-K | 72/84 | 52 | 0 | 1/108 | 107 | 0 | 0/6 |
| non_december · True | 54/56 | 51 | 0 | 2/76 | 74 | 0 | 0/9 |
| non_december · False | 99/126 | 69 | 13 | 2/172 | 170 | 0 | 0/7 |
| field_id · revenue | 22/26 | 19 | 2 | 1/26 | 25 | 0 | n/a |
| field_id · net_income | 26/26 | 24 | 1 | 0/26 | 26 | 0 | n/a |
| field_id · diluted_eps | 26/26 | 23 | 2 | 0/26 | 26 | 0 | n/a |
| field_id · operating_cash_flow | 25/26 | 17 | 2 | 3/26 | 23 | 0 | 0/4 |
| field_id · cash_and_equivalents | 20/26 | 16 | 2 | 0/26 | 26 | 0 | 0/12 |
| field_id · total_debt_long_term | 8/26 | 6 | 0 | 0/26 | 26 | 0 | n/a |
| field_id · shares_outstanding | 26/26 | 15 | 4 | 0/26 | 26 | 0 | n/a |
| field_id · largest_customer_share | 0/0 | 0 | 0 | 0/14 | 14 | 0 | n/a |
| field_id · going_concern_language | 0/0 | 0 | 0 | 0/14 | 14 | 0 | n/a |
| field_id · revenue_guidance_next_period | 0/0 | 0 | 0 | 0/12 | 12 | 0 | n/a |
| field_id · guidance_revision | 0/0 | 0 | 0 | 0/12 | 12 | 0 | n/a |
| field_id · fiscal_period | 0/0 | 0 | 0 | 0/14 | 14 | 0 | n/a |
| periodic · revenue | 12/14 | 10 | 2 | 1/14 | 13 | 0 | n/a |
| periodic · net_income | 14/14 | 13 | 1 | 0/14 | 14 | 0 | n/a |
| periodic · diluted_eps | 14/14 | 12 | 2 | 0/14 | 14 | 0 | n/a |
| periodic · operating_cash_flow | 13/14 | 11 | 2 | 2/14 | 12 | 0 | 0/3 |
| periodic · cash_and_equivalents | 10/14 | 8 | 2 | 0/14 | 14 | 0 | 0/7 |
| periodic · total_debt_long_term | 4/14 | 4 | 0 | 0/14 | 14 | 0 | n/a |
| periodic · shares_outstanding | 14/14 | 10 | 4 | 0/14 | 14 | 0 | n/a |
| release · revenue | 10/12 | 9 | 0 | 0/12 | 12 | 0 | n/a |
| release · net_income | 12/12 | 11 | 0 | 0/12 | 12 | 0 | n/a |
| release · diluted_eps | 12/12 | 11 | 0 | 0/12 | 12 | 0 | n/a |
| release · operating_cash_flow | 12/12 | 6 | 0 | 1/12 | 11 | 0 | 0/1 |
| release · cash_and_equivalents | 10/12 | 8 | 0 | 0/12 | 12 | 0 | 0/5 |
| release · total_debt_long_term | 4/12 | 2 | 0 | 0/12 | 12 | 0 | n/a |
| release · shares_outstanding | 12/12 | 5 | 0 | 0/12 | 12 | 0 | n/a |

## Filing references and input lengths

| SEC filing | CIK | SIC | Full chars | Input chars | Tokens¹ | Tagged | Eligible | Issues |
|---|---|---|---:|---:|---:|---:|---:|---|
| [10-Q 0001628280-26-035109](https://www.sec.gov/Archives/edgar/data/1425287/000162828026035109/0001628280-26-035109-index.html) | 0001425287 | 3711 | 130963 | 72000 | 18562 | 7 | 7 | no_table_row 3, unclear_table 3 |
| [8-K 0001628280-26-035102](https://www.sec.gov/Archives/edgar/data/1425287/000162828026035102/0001628280-26-035102-index.html) | 0001425287 | 3711 | 20292 | 20292 | 5650 | 7 | 5 | no_recognized_rendering 2, no_table_row 2, unclear_table 2 |
| [10-Q 0001641172-25-024021](https://www.sec.gov/Archives/edgar/data/890821/000164117225024021/0001641172-25-024021-index.html) | 0000890821 | 2834 | 88068 | 72000 | 18528 | 4 | 4 | no_tag_for_accession 3, no_table_row 4 |
| [8-K 0001641172-25-023724](https://www.sec.gov/Archives/edgar/data/890821/000164117225023724/0001641172-25-023724-index.html) | 0000890821 | 2834 | 10874 | 10874 | 3255 | 4 | 2 | no_recognized_rendering 2, no_tag_for_accession 3, no_table_row 2 |
| [10-Q 0001193125-25-264157](https://www.sec.gov/Archives/edgar/data/926282/000119312525264157/0001193125-25-264157-index.html) | 0000926282 | 3661 | 330602 | 72000 | 18488 | 6 | 1 | truncation 5, no_tag_for_accession 1, no_table_row 1 |
| [8-K 0001193125-25-263524](https://www.sec.gov/Archives/edgar/data/926282/000119312525263524/0001193125-25-263524-index.html) | 0000926282 | 3661 | 41207 | 41207 | 10879 | 6 | 5 | no_recognized_rendering 1, no_tag_for_accession 1, no_table_row 4, unclear_table 1 |
| [10-Q 0001628280-26-028675](https://www.sec.gov/Archives/edgar/data/1383312/000162828026028675/0001628280-26-028675-index.html) | 0001383312 | 7389 | 217397 | 72000 | 18552 | 6 | 6 | table_lost_despite_number_hit 2, multiple_current_values 1, no_table_row 3 |
| [8-K 0001383312-26-000013](https://www.sec.gov/Archives/edgar/data/1383312/000138331226000013/0001383312-26-000013-index.html) | 0001383312 | 7389 | 39111 | 39111 | 10365 | 6 | 6 | multiple_current_values 1, no_table_row 3, unclear_table 2 |
| [10-Q 0000093751-25-000575](https://www.sec.gov/Archives/edgar/data/93751/000009375125000575/0000093751-25-000575-index.html) | 0000093751 | 6022 | 452969 | 72000 | 18532 | 5 | 4 | truncation 1, no_tag_for_accession 2, no_table_row 2, unclear_table 2 |
| [10-Q 0000854775-26-000018](https://www.sec.gov/Archives/edgar/data/854775/000085477526000018/0000854775-26-000018-index.html) | 0000854775 | 3576 | 110688 | 72000 | 18562 | 7 | 7 | no_table_row 2, unclear_table 3 |
| [8-K 0000854775-26-000016](https://www.sec.gov/Archives/edgar/data/854775/000085477526000016/0000854775-26-000016-index.html) | 0000854775 | 3576 | 23852 | 23852 | 6551 | 7 | 6 | no_recognized_rendering 1, no_table_row 1, unclear_table 3 |
| [10-Q 0001193125-26-039347](https://www.sec.gov/Archives/edgar/data/857005/000119312526039347/0001193125-26-039347-index.html) | 0000857005 | 7372 | 100767 | 72000 | 18562 | 7 | 7 | no_table_row 7 |
| [8-K 0001193125-26-037588](https://www.sec.gov/Archives/edgar/data/857005/000119312526037588/0001193125-26-037588-index.html) | 0000857005 | 7372 | 26582 | 26582 | 7233 | 7 | 6 | no_recognized_rendering 1, no_table_row 5, table_disagreement 1 |
| [10-Q 0001193125-25-268574](https://www.sec.gov/Archives/edgar/data/1090012/000119312525268574/0001193125-25-268574-index.html) | 0001090012 | 1311 | 138936 | 72000 | 18511 | 5 | 3 | truncation 2, multiple_current_values 2, no_table_row 3 |
| [8-K 0001193125-25-267018](https://www.sec.gov/Archives/edgar/data/1090012/000119312525267018/0001193125-25-267018-index.html) | 0001090012 | 1311 | 13119 | 13119 | 3816 | 5 | 2 | no_recognized_rendering 3, multiple_current_values 2, no_table_row 2 |
| [10-Q 0001406666-25-000045](https://www.sec.gov/Archives/edgar/data/1406666/000140666625000045/0001406666-25-000045-index.html) | 0001406666 | 4899 | 214493 | 72000 | 18552 | 6 | 6 | no_tag_for_accession 1, no_table_row 2, unclear_table 2 |
| [8-K 0001406666-25-000043](https://www.sec.gov/Archives/edgar/data/1406666/000140666625000043/0001406666-25-000043-index.html) | 0001406666 | 4899 | 2076 | 2076 | 1025 | 6 | 0 | no_recognized_rendering 6, no_tag_for_accession 1 |
| [10-Q 0000815556-25-000119](https://www.sec.gov/Archives/edgar/data/815556/000081555625000119/0000815556-25-000119-index.html) | 0000815556 | 5200 | 112862 | 72000 | 18552 | 6 | 6 | multiple_current_values 1, no_table_row 2, unclear_table 3 |
| [8-K 0000815556-25-000116](https://www.sec.gov/Archives/edgar/data/815556/000081555625000116/0000815556-25-000116-index.html) | 0000815556 | 5200 | 32875 | 32875 | 8806 | 6 | 6 | multiple_current_values 1, no_table_row 2, unclear_table 3 |
| [10-Q 0000073124-25-000247](https://www.sec.gov/Archives/edgar/data/73124/000007312425000247/0000073124-25-000247-index.html) | 0000073124 | 6022 | 398269 | 72000 | 18525 | 5 | 4 | truncation 1, no_tag_for_accession 2, no_table_row 2, unclear_table 2 |
| [8-K 0000073124-25-000244](https://www.sec.gov/Archives/edgar/data/73124/000007312425000244/0000073124-25-000244-index.html) | 0000073124 | 6022 | 36749 | 36749 | 9747 | 5 | 4 | no_recognized_rendering 1, no_tag_for_accession 2, no_table_row 1, unclear_table 3 |
| [10-Q 0001628280-26-028926](https://www.sec.gov/Archives/edgar/data/912093/000162828026028926/0001628280-26-028926-index.html) | 0000912093 | 3674 | 265611 | 72000 | 18562 | 7 | 7 | no_table_row 3, unclear_table 2 |
| [8-K 0001628280-26-028392](https://www.sec.gov/Archives/edgar/data/912093/000162828026028392/0001628280-26-028392-index.html) | 0000912093 | 3674 | 26644 | 26644 | 7241 | 7 | 6 | no_recognized_rendering 1, no_table_row 2, unclear_table 3 |
| [10-K 0000029905-26-000009](https://www.sec.gov/Archives/edgar/data/29905/000002990526000009/0000029905-26-000009-index.html) | 0000029905 | 3530 | 412068 | 72000 | 18486 | 4 | 1 | truncation 3, multiple_current_values 1, no_tag_for_accession 2, no_table_row 1 |
| [10-Q 0001628280-26-030923](https://www.sec.gov/Archives/edgar/data/4977/000162828026030923/0001628280-26-030923-index.html) | 0000004977 | 6321 | 410488 | 72000 | 18542 | 6 | 5 | truncation 1, no_tag_for_accession 1, no_table_row 3, unclear_table 1 |
| [8-K 0001628280-26-028396](https://www.sec.gov/Archives/edgar/data/4977/000162828026028396/0001628280-26-028396-index.html) | 0000004977 | 6321 | 36552 | 36552 | 9698 | 6 | 4 | no_recognized_rendering 2, no_tag_for_accession 1, no_table_row 3, unclear_table 1 |

¹ Estimated input tokens including the prompt.

## Diagnostics

Counts can overlap. Disagreements require adjudication.

- **Documents** — count 26, cut 14, chars_full 3694114, chars_sent 1317933, chars_lost 2376181, est_input_tokens 343782, dense_input_tokens 687597, adjusted_language 16, multiple_scales 7, cash_flow_ytd 13
- **Structured** — selected 153, invalid_fiscal_label 0, no_tag_for_accession 20, other_unit 0, multiple_current_values 9, context_rejected 0
- **Number spellings** — in_input 120, cut_only 13, not_detected 20
- **Context flags** — other_end_dates 160, other_units 0, multiple_starts_at_report_end 59, nonmatching_form 0, post_period_shares 24
- **Review** — auto_candidate 16, verify 162, judgement 52, unresolved 18
- **Issues** — truncation 13, table_lost_despite_number_hit 2, rendering_search_miss 0, hidden_markup_only 0, no_recognized_rendering 20, paired_disagreement 0, multiple_current_values 9, other_unit 0, context_rejected 0, invalid_fiscal_label 0, no_tag_for_accession 20, no_table_row 65, unclear_table 36, period_mismatch 0, ambiguous_table 0, possible_scale_error 0, table_disagreement 1, full_text_no_table_row 0, full_text_unclear_table 0, full_text_period_mismatch 0, full_text_ambiguous_table 0, full_text_possible_scale_error 0, full_text_table_disagreement 0, provisional_match 16
- **Paired documents** — agree 6, different_period 0, potential_conflict 0, insufficient_evidence 78
- **Provisional regex** — correct 0, false_abstention 14, wrong_value 0, wrong_period 2, wrong_unit 0, unsupported 0, extraction_failure 0, schema_failure 0, gold_invalid 0

## Projected workload and costs

52 labels, 20 repeats, 10 audits and 172 additional checks. Estimated minutes 505.4000.
Four comparison arms USD 1.1985 typical and USD 3.3140 capped with retries. Holds are separate. The last arm is optional. Figures use repository prices and assumed token densities.

| Arm | Docs | Repeats | Typical USD | Capped USD | Retry USD | Batch holds USD | Max single hold USD |
|---|---:|---:|---:|---:|---:|---:|---:|
| claude-haiku-5-5 | 26 | 6 | 0.0359 | 0.0856 | 0.0314 | 0.0764 | 0.0117 |
| gemini-3.5-flash-lite | 26 | 6 | 0.2706 | 0.5954 | 0.1423 | 0.0000 | 0.1311 |
| claude-sonnet-5-6 | 26 | 0 | 0.5658 | 1.4923 | 0.6285 | 1.2076 | 0.2342 |
| claude-opus-5-6 | 8 | 0 | 0.3262 | 1.1407 | 0.6285 | 0.7043 | 0.4685 |
| gemini-3.8-flash | 26 | 0 | 0.8487 | 1.7670 | 0.4714 | 0.0000 | 0.4157 |

| Policy | Calls | Typical USD | Capped USD | Dense capped USD |
|---|---:|---:|---:|---:|
| A rules only | 0 | 0.0000 | 0.0000 | 0.0000 |
| B cheap on all | 26 | 0.0283 | 0.0746 | 0.0992 |
| B cheap on releases only | 12 | 0.0090 | 0.0445 | 0.0529 |
| C cheap then mid on hard | 34 | 0.1914 | 0.9591 | 1.2281 |
| C cheap then flagship on hard | 34 | 0.3545 | 1.2153 | 1.5806 |
| D flagship on all | 26 | 1.1316 | 2.3561 | 3.1922 |
