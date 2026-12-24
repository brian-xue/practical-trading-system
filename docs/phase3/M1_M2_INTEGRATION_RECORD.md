# M1-M2 integration record (2026-12-24)

Merged on the owner's explicit authorization of 2026-12-24 (brief 03:03Z). This file records what was
merged and how it was checked. The plan that preceded it, and all M3 work, stay on
`feat/phase3-portfolio-core`, which was not merged.

## What was merged

| item | value |
|---|---|
| merge commit on `main` | `d1d4cc3` ("Merge M1-M2 portfolio core (integrate/phase3-m1-m2) into main"), `--no-ff` |
| first parent (previous `main`) | `51caa7e` |
| second parent | `integrate/phase3-m1-m2` at `70f00d1` = `222250f` + one test-only import fix |
| push | ordinary fast-forward of `origin/main`, `51caa7e..d1d4cc3`; no force push, no history rewritten |
| branches kept | `integrate/phase3-m1-m2` (`70f00d1`) and `feat/phase3-portfolio-core`, local and remote |

Added to `main` (19 files, all new; no existing file modified):

- `src/pts/portfolio/`: `__init__`, `accounting`, `allocation`, `constraints`, `engine`, `pricing`,
  `synthetic`, `types`
- `tests/test_portfolio_accounting.py`, `test_portfolio_allocation.py`, `test_portfolio_constrained.py`,
  `test_portfolio_execution.py`, `test_portfolio_synthetic.py`
- `docs/phase3/`: `CORRECTNESS_AUDIT_2026-12-23.md`, `DESIGN_AMENDMENT.md`, `INTERFACES.md`,
  `M3_EXPERIMENTAL_DESIGN.md` (design text only, no M3 code), `REVIEW_MEMO_2026-12-23.md`,
  `VALIDATION.md` (as of the M1-M2 rounds)

Not merged: the M3.0 harness, M3.1 scenario reporting, M3.2 sizing, the Opportunity Selection and
Information Fusion research, and their scripts, tests and reports. Because no existing file changed,
the legacy simulator, the data pipelines, frozen historical research and existing experiments on
`main` are untouched.

## Checks

Environment: `uv sync --frozen --all-extras` (from `uv.lock`), Python 3.13.18, Linux, 4 cores.

| check | before merge (`integrate/phase3-m1-m2`) | after merge (fresh clone of `origin/main` at `d1d4cc3`) |
|---|---|---|
| `uv run pytest -q` | 842 passed, 0 failed, 4,826 warnings, 270 s | 842 passed, 0 failed, 4,826 warnings, 258 s |
| `uv run ruff check src tests scripts` | all checks passed | all checks passed |
| `uv run ruff format --check src tests` | 164 files already formatted | not rerun (tree identical) |
| tree of `d1d4cc3` vs `70f00d1` | n/a | identical |
| remote | n/a | `refs/heads/main` = `d1d4cc3`; GitHub compare `51caa7e...main`: 17 commits ahead, 0 behind, 19 files added |

The previous estimate of 842 tests matched: `main` had 541 tests before the merge and the five
portfolio test files add 301. The warnings come from the pre-existing `pts/data/panel.py:80` and
`pts/evaluate.py:94` and are the same on both sides.

## Rollback

`git revert -m 1 d1d4cc3` on `main` removes the integration in one commit without rewriting history.
