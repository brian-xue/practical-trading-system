# X1 | Can a correct number cite the wrong evidence?

1 January 2027 · Phase 6 · Exploratory follow-up to [the Luna run](X1_LUNA_ANALYSIS.md)

**Yes.** A number in the comparative column can equal the current target.
A valid header elsewhere in the input can then satisfy the existing checks.
The new diagnostic ties a citation to one row and one dated column. In a
constructed stress test it flagged 14 of 15 misleading examples. It also
flagged two of nine valid examples and missed a scope-changing footnote.
Use these flags to assign review work. No field is authorized for unattended use.

[Decision](X1_PREFLIGHT_DECISION.md) · [Blind workflow](X1_SUPPLEMENTARY_AUDIT.md) · [Routing and economics](X1_ROUTING.md) · [Machine-readable development results](results/x1_reliability_synthetic.json)

## Evidence available now

The public [preflight](results/x1_preflight_summary.md) and
[Luna summary](results/x1_luna_summary.md) still reproduce the original
counts. The same 14 issuers supplied 14 periodic filings and 12 releases.
Luna returned 131 of 182 numeric answers. Of 120 opportunities with an
eligible reference and input spelling, 111 agreed. Of the 101 missing or
unclear table rows, 92 agreed. Of 16 provisionally scorable items, all 16
passed. Those 16 concern just cash and operating cash flow. They do not
overlap the 92. No human accuracy estimate exists for the difficult cases.

**At least 77 of the 92 difficult agreements (83.7%) concern fields
with zero provisional scores.** The five fields outside cash and operating
cash flow contribute 17 + 22 + 23 + 6 + 12 = 80 of the 111 agreements.
Exactly 19 agreements fall outside the difficult set. Sixteen are the
provisional rows in the two scored fields. This leaves at most three
others to subtract from those 80. The public margins imply 77–80 such
agreements, without identifying a single sampled answer.

| Field without scores | Agreements | Possible difficult agreements |
|---|---:|---:|
| Revenue | 17 | 14–17 |
| Net income | 22 | 19–22 |
| Diluted EPS | 23 | 20–23 |
| Noncurrent debt | 6 | 3–6 |
| Shares outstanding | 12 | 9–12 |

The individual lower bounds cannot all occur together. The fields share
the same three uncertain exclusions. This is a count of document questions,
including paired issuers. It explains why the supplement spans fields
even if all 16 original provisional outcomes survive review.

The original 72,000-character cap removed 2,376,181 of 3,384,181 periodic
characters. Thirteen target spellings appeared only in longer inputs, and
two matching tables disappeared despite a surviving numeric hit. Both
lost-table cases and a prior table disagreement passed Luna's candidate
screen. Their three outcomes remain unresolved. A future table reader could
reject an answer even when another identical copy of the amount exists.
All reference comparisons for releases use later periodic facts retrospectively.

This round ran offline development experiments. Real sampling, source
validation, window comparisons, independent relabelling and review times are
pending. The [original decision at 503bae3](https://github.com/brian-xue/practical-trading-system/blob/503bae33d0559f5fff1d0c408b1982f261a6a19c/docs/phase6_7/X1_PREFLIGHT_DECISION.md)
and all historical scores remain available.

## 1. Stress test of citations

[Fixtures](../../experiments/ai/x1_pilot/x1_reliability/fixtures.py) provide
a synthetic candidate with the same normalized amount, dimension, fiscal
label and expected basis as each answer. Each quote carries the signed
number and each header is present. The old column below uses the actual
`luna_score.assess` candidate diagnostic. No fixture enters the 16 scored
cases or changes the Rev 5.7 scale veto. No model produced these examples.

| Constructed mismatch | Cases | Old flags | New flags | Why the citation fails |
|---|---:|---:|---:|---|
| Same end date, wrong column | 1 | 0 | 1 | Revenue 75 for the quarter and 120 YTD. Answer 120 cites the quarter header. |
| Comparative year or prior quarter | 2 | 0 | 2 | Amount belongs to a different end date. |
| Quarterly cash flow or annual revenue | 2 | 0 | 2 | Submitted period says YTD or quarter while the column has another duration. |
| Adjusted EPS or consolidated net income | 2 | 0 | 2 | Adjusted heading or absent attribution to the parent. |
| Wrong scale or dimension | 2 | 0 | 2 | The quote omits the table's thousands or share-count heading. |
| Current maturity or weighted-average shares | 2 | 0 | 2 | The row label changes the definition. |
| Unrelated expense, detached header or narrative | 3 | 0 | 3 | A number and heading occur without a linked source cell. |
| Footnote narrows the revenue definition | 1 | 0 | 0 | The statement appears consolidated but a subsequent note limits it to a segment. |
| **All misleading** | **15** | **0** | **14** | One silent failure remains. |
| **Valid controls** | **9** | **0** | **2** | Seven canonical fields cleared. Repeated values across years and a valid highlights table triggered review. |

The examples deliberately exploit weaknesses in a lexical check. The
observed 14/15 and 2/9 describe these examples only. They cannot estimate
error prevalence, precision on SEC tables or the value of replacing a model.
The parser and tests were developed together.

### How the independent check works

The [reader](../../experiments/ai/x1_pilot/x1_reliability/reader.py)
reconstructs a visible HTML grid. It expands spanning headings, retains
column coordinates and rejects uncertain layouts, incomplete header widths,
split signs, mixed scales and unsupported row labels. A row and its dated
heading must both survive in one input passage. The comparison uses the
filing's report end and periodic form. It never chooses the amount closest
to an XBRL value.

- The separate baseline returns a base-unit Decimal amount and source
  coordinates only for a single qualifying cell. Multiple qualifying cells
  cause abstention even if their values coincide. Diluted EPS keeps its
  per-share scale. Shares require explicit share units. Net income requires
  parent attribution and debt requires noncurrent wording.
- The citation check additionally requires the original quote in a unique
  row, its amount and stated dimension, a linked column header, the declared
  time basis and a compatible fiscal label. The latter uses reference metadata
  after extraction. A missing label is unresolved. A quarterly cash-flow
  statement requires a compatible cumulative span. The standalone baseline
  abstains on an unqualified three-month Q1 cash-flow row.
- Only A receives original Luna citation checks. Evaluating old answers
  against different text would silently change the experiment. For real
  B–D the recorded reference comparison requires a period label, correct end
  date, compatible duration and normalized amount within the original 0.5%
  tolerance, or 1% for diluted EPS. It remains a proxy. A cover-date share
  count after period end needs separate adjudication.

This is an independent extraction method using the same underlying source.
It cannot establish independent economic truth. In particular, ambiguous
CSS visibility, columns separated by spacer cells, footnote references,
52/53-week calendars, company-specific attribution labels, scope exceptions
and separated continuation pages can defeat or suppress a match. A missing
flag has no automatic decision consequence.

## 2. Fixed-budget input selection

The [selector](../../experiments/ai/x1_pilot/x1_reliability/windows.py)
takes raw HTML, its parsed blocks, an arm name and a character limit.
Its ranking uses no target amount, XBRL concept selection, answer or label.
All numeric and owner-field keywords are fixed in advance. Numeric syntax
helps distinguish headers from data rows. Exact duplicate blocks receive
one slot. Output returns to source order with explicit gaps. Headers, repeated
headings and separators all consume the 72,000 characters.

| Arm | Selection rule | Expected limitation |
|---|---|---|
| A · original | Call the unchanged `select_text` and check exact equality on replay. | Can lose a heading, row or qualifier at either cut. |
| B · structure | Rank complete blocks by statement heading, scale, breadth of field hits, notes and source order. Skip non-fitting blocks. | Can drop an entire oversized table. |
| C · field passages | Rotate through fixed field queues in source order. Keep a table header and one neighboring row on either side of hits, then fill unused space. | An explicit gap can separate a later row from the only header. |
| D · hybrid | Rotate through structurally ranked field queues. Prioritize adjacent notes and continuation blocks. Keep tables whole when they fit. For overflow, repeat headers before disjoint target rows. | A nearby note can still qualify a row in ways the parser misses. |

B–D strip common hidden blocks and retain visible text. They account for
rowspan and colspan where possible. A headerless continuation may be kept
for a person to inspect. The reader never assumes it inherited the previous
page's column grid. A uses the original text conversion, including its
existing limitations.

### Measured development results

Ten artificial documents for five fictitious issuers supply 70 questions.
Fifty-eight have source-supported targets. Twelve lack sufficient support
by construction, including an orphan table and a footnote-qualified segment.
An independent fixture check searches for the exact dated heading and
labelled row in order in a single selected passage. A field-keyword hit
without this evidence is a weak retrieval. Such a hit can be useful even
when no supported answer exists.

| Arm | Evidence / 58 | Gained vs A | Lost vs A | Weak retrievals | Complete contexts | Regex returned | Table returned | Correct | Wrong | Abstain |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| A | 44 | 0 | 0 | 14 | 45 | 7 | 45 | 44 | 1 | 25 |
| B | 56 | 13 | 1 | 9 | 57 | 8 | 57 | 56 | 1 | 13 |
| C | 57 | 13 | 0 | 10 | 58 | 8 | 58 | 57 | 1 | 12 |
| D | 58 | 14 | 0 | 9 | 59 | 8 | 59 | 58 | 1 | 11 |

A complete context means at least one structurally qualifying cell. The
single wrong return in each arm is the segment-only revenue example. The
table returned 59 values in D while the unchanged regex returned eight.
Regex counts measure coverage only. Comparing that baseline to a reader with
source structure and a report date does not isolate the value of AI.
All arms retained keyword hits on all 20 narrative prompts. These keywords
were deliberately present and establish no qualitative accuracy.

| Slice | Supported | A | B | C | D |
|---|---:|---:|---:|---:|---:|
| Revenue | 8 | 6 | 7 | 8 | 8 |
| Net income | 9 | 6 | 8 | 8 | 9 |
| Diluted EPS | 9 | 7 | 9 | 9 | 9 |
| Operating cash flow | 7 | 6 | 7 | 7 | 7 |
| Cash and equivalents | 9 | 7 | 9 | 9 | 9 |
| Noncurrent debt | 8 | 6 | 8 | 8 | 8 |
| Shares outstanding | 8 | 6 | 8 | 8 | 8 |
| 10-Q | 27 | 20 | 25 | 26 | 27 |
| 10-K | 7 | 0 | 7 | 7 | 7 |
| 8-K releases | 24 | 24 | 24 | 24 | 24 |
| S1 · late statements and short release | 14 | 10 | 14 | 14 | 14 |
| S2 · oversized table and omissions | 11 | 9 | 10 | 10 | 11 |
| S3 · duplicates and prior column first | 14 | 7 | 14 | 14 | 14 |
| S4 · continuation and limiting footnote | 12 | 12 | 12 | 12 | 12 |
| S5 · early oversized row and narrative | 7 | 6 | 6 | 7 | 7 |

Rows in different dimensions overlap. Seven of D's 14 gains came from one
artificial annual filing filled with duplicates. No new evidence appeared
in releases. B lost an early revenue row by dropping a non-fitting table.
C lost the link between the header and a late net-income row compared with
D. These are mechanisms worth testing, with no ranking established for
real filings.

| Arm | Total characters | Maximum document | Estimated input tokens | Dense estimate | Selection CPU ms | Reader CPU ms |
|---|---:|---:|---:|---:|---:|---:|
| A | 200,324 | 72,000 | 50,084 | 100,163 | 503 | 127 |
| B | 82,165 | 71,829 | 20,546 | 41,086 | 393 | 82 |
| C | 82,567 | 71,829 | 20,646 | 41,287 | 404 | 70 |
| D | 82,509 | 71,829 | 20,631 | 41,257 | 497 | 77 |

One offline Python 3.12 run. CPU time sums process time for ten documents
and includes a fresh structural parse per arm, including A for the reader.
It excludes reviewer interaction and model latency. Tokens use per-document
ceilings at four and two characters per token, without prompt overhead.
Artificial repetition drives much of the shortening. Use neither the
timings nor token ratios to forecast production savings.

## 3. Reproduction and remaining evidence

Run from the repository root in the existing Mac environment.

```sh
bash scripts/x1_reliability_mac.sh synthetic
```

The command reads the public aggregates and synthetic fixtures. The
[method hashes](../../experiments/ai/x1_pilot/x1_reliability/methods.json)
bind the development version before real replay. The script stops on
drift. The hashes belong only to this exploratory follow-up. They leave
the X1 protocol and acceptance rules unchanged. CPU readings vary.

The [next experiment](X1_SUPPLEMENTARY_AUDIT.md) measures independent
source support within the sampled agreements. Then compare all four
windows on the cached sources. Keep gains and losses paired on identical
eligible documents, inspect exclusions, and require new independent labels
for changed inputs. Only the unchanged A can be joined to historical model
responses. No new inference is part of this round.
