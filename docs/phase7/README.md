# Phase 7: options as information (E7-1), independent round, 2027-01-01

Question: can option prices improve decisions for someone who buys shares and never trades options?

| File | What it holds |
|---|---|
| [DECISION_MEMO_2027-01-01](DECISION_MEMO_2027-01-01.md) | Start here: the answer and a decision for each use |
| [01_RESEARCH_REPORT](01_RESEARCH_REPORT.md) | Evidence by topic, including negative results |
| [02_METHODOLOGY_AUDIT](02_METHODOLOGY_AUDIT.md) | Flaws in the E7-1 and E7-2 designs, ranked, with measured size |
| [03_DATA_SOURCE_MATRIX](03_DATA_SOURCE_MATRIX.md) | What each data source offers, allows and leaves open |
| [04_USE_CASES](04_USE_CASES.md) | Each practical use: benchmark, decision, cost, when to stop |
| [05_E7_1_DATA_VERIFICATION](05_E7_1_DATA_VERIFICATION.md) | Proposed data check, not going ahead for now |
| [06_SOURCES](06_SOURCES.md) | Sources, and how far each one was checked |
| [07_BROKER_READING_GUIDE](07_BROKER_READING_GUIDE.md) | Ready to use: what to note from the broker's screen, when, and how to get a share limit |
| [results/e71_audit_sims.json](results/e71_audit_sims.json) | All simulation output |

## Evidence tags

[E] published fact with a source; [C] our calculation; [A] assumption; [I] our interpretation;
[S] speculation. Simulations are [C] on top of [A]: they show what would happen if the stated
assumptions held, and say nothing by themselves about real markets.

## Code

- `src/pts/research/options_info/`: research prototype (pricing, chain checks, forward and
  volatility, event move, snapshot record, saved-file reader) and `audit_sims.py`.
- `scripts/p7_e71_audit.py`: reruns every simulation in about two and a half minutes on four cores.
- `scripts/p7_check_saved_chain.py`: checks files already saved on the computer. It never connects.
- `scripts/p7_earnings_card.py`: turns prices read by hand into a share limit. It never connects.
- `tests/test_p7_options_info.py`: 86 tests. `tests/test_p7_hand_card.py`: 45 tests.

```
PYTHONPATH=src python scripts/p7_e71_audit.py --out docs/phase7/results/e71_audit_sims.json
python -m pytest tests/test_p7_options_info.py tests/test_p7_hand_card.py
```

The code needs numpy, scipy and pandas only.

## Limits of this round

- Branch `research/phase7-options-information`, cut from `503bae3`. Only new files were added. No
  existing document, threshold, frozen protocol, Phase 6 file or deployed configuration changed.
- Nothing was collected, traded, bought or signed up for. 2022-2026 prices were not opened.
- Private X1 labels and model responses were not opened. Examples use invented tickers, and there
  are no views on the Track A companies.
- No data source could be tested from here, because the services are out of reach.
