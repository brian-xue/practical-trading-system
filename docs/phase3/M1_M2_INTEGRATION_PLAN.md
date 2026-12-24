# M1-M2 integration plan (2026-12-24)

Status: **merged 2026-12-24** at `d1d4cc3` on `main`, on Brian's explicit authorization (brief 03:03Z),
following the procedure below with a dedicated `--no-ff` merge commit and an ordinary push. Pre- and
post-merge suites: 842 passed. The record is `docs/phase3/M1_M2_INTEGRATION_RECORD.md` on `main`
(commit `c66023b`). The rest of this plan is kept as written before the merge.

Original status line: "prepared, **not merged**. Merging into `main` waits for Brian's explicit
authorization."

## Boundary

Candidate branch: `integrate/phase3-m1-m2` = `222250f` (last commit of the M1-M2 correctness work on
`feat/phase3-portfolio-core`) plus one cherry-picked test-only fix (`6a5a0c1` -> `70f00d1`): the test
module `test_portfolio_constrained.py` imported a sibling test module in a way that plain `pytest`
(without the repo's conftest path setup) failed to collect. No production code changes in that commit.

Why `222250f`:

- It closes every M1-M2 correctness finding raised so far (partial fills and cash feasibility, missing-price
  valuation, causal timing, integer-share underfill, realized risk headroom) with regression tests.
- Every later commit on the feature branch touches only M3 code (`src/pts/portfolio/harness/`,
  `src/pts/portfolio/scenario.py`, `src/pts/selection/`), M3 scripts, M3 tests and M3 docs, except `6a5a0c1`.
  Checked with `git diff --stat 222250f..a905db1 -- src/pts/portfolio/{__init__,accounting,allocation,
  constraints,engine,pricing,synthetic,types}.py` (empty).
- The independent review's 418 tests = 301 M1-M2 tests at this boundary + 117 M3.0/M3.1/selection tests
  that stay on the feature branch.

## What the merge would add to main

19 files, +5,029 lines, no deletions, no changes to existing files:

- `src/pts/portfolio/{__init__,types,accounting,engine,pricing,allocation,constraints,synthetic}.py`
- `tests/test_portfolio_{accounting,allocation,constrained,execution,synthetic}.py`
- `docs/phase3/{INTERFACES,VALIDATION,M3_EXPERIMENTAL_DESIGN,CORRECTNESS_AUDIT_2026-12-23,
  DESIGN_AMENDMENT_2026-12-23,REVIEW_MEMO_2026-12-23}.md`

`M3_EXPERIMENTAL_DESIGN.md` is a design document only; it carries no code.

## Dependencies

- No change to `pyproject.toml` or `uv.lock`. Third-party imports in the new package: `numpy`, `pandas` only.
- No import from the legacy simulator, Stage 1/2 research modules or data loaders. The legacy simulator is
  unchanged (it still zero-values missing closes; versioning it is a separate, unapproved item).

## Verification (2026-12-24, container, `uv sync --frozen --all-extras`, Python 3.13.18)

| check | result |
|---|---|
| M1-M2 tests with `-W error` | 301 passed |
| full suite on the candidate branch | 842 passed (main alone: 541; difference = 301) |
| warnings | only the pre-existing ones from legacy `panel.py` / `evaluate.py` tests, same as main |
| `ruff check` | clean |
| `git merge-tree main integrate/phase3-m1-m2` | no conflicts; `main` is an ancestor, so a fast-forward is possible |

## Proposed procedure (once authorized)

1. `git checkout main && git merge --ff-only integrate/phase3-m1-m2` (or a merge commit if preferred).
2. Re-run the full suite on `main`; expect 842 passed.
3. `git push origin main` (ordinary push; no force push is needed or planned).
4. Rebase nothing: `feat/phase3-portfolio-core` already contains `222250f`, so it keeps working on top of the
   new `main` without history rewriting. M3 work continues there.

## Open questions for the merge decision

- Merge now, or after the legacy simulator's missing-price behaviour is versioned (audit §5)? The two are
  independent: no code path from the new package reaches the legacy simulator.
- Fast-forward (linear history) or a merge commit (one revertable unit)? A merge commit makes a later revert
  one command; either works.
