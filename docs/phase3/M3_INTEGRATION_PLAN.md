# M3 integration plan (proposal; no merge, no pull request)

Date: 2026-12-24. Prepared at the Phase 3 closeout. **Merging needs Brian's explicit approval.**

## 1. Current state

| Ref | Commit | Content |
|---|---|---|
| `main` (local and `origin/main`) | `c66023b` | M1–M2 (merge `d1d4cc3` of `integrate/phase3-m1-m2` at `70f00d1`) + integration record |
| `feat/phase3-portfolio-core` | closeout head (see §5) | M1–M2 base `222250f` + M3.0, M3.1, M3.2, selection, fusion, closeout |
| merge base of the two | `222250f` | the reviewed M1–M2 boundary |

`70f00d1` (test-only import fix on `main`) is not an ancestor of the branch; the branch carries an
identical edit to `tests/test_portfolio_constrained.py`, so the file is byte-identical on both sides.

## 2. What the merge would add

About 98 files (counted before the closeout documents): all **added** except
`docs/phase3/INTERFACES.md` and `docs/phase3/VALIDATION.md` (extended). No stable module from M1–M2
(`accounting`, `engine`, `types`, `constraints`, `allocation`, `pricing`, `synthetic`, `__init__`)
differs from `main`. No file outside `src/pts/portfolio/`, `src/pts/selection/`, `src/pts/fusion/`,
`scripts/` (new `m3*`, `m32_*`, `selection_*`, `fusion_*` files), `tests/` (new files) and
`docs/phase3/` is touched. Legacy simulator, data pipelines, frozen preregistrations, ledgers and
forward records: unchanged.

| Layer | Files | Role |
|---|---|---|
| Stable portfolio and risk | `src/pts/portfolio/scenario.py`, `tests/test_m3_scenario.py` | scenario-loss reporting (reporting only, no sizing) |
| Research infrastructure | `src/pts/portfolio/harness/` (8 modules), `src/pts/selection/`, `src/pts/fusion/` | synthetic markets, policies, sizers, `g·q` framework, selection and fusion models |
| Experiments | 15 scripts, 10 test files | reproducible studies and their tests |
| Results and reports | `docs/phase3/**` | reports, frozen protocol, machine-readable results (about 4.7 MB of JSON) |

Layering check: no stable module imports from `harness`, `pts.selection` or `pts.fusion`;
`selection` and `fusion` import only `harness.rng`. Research code cannot be reached from the
execution path.

## 3. Whole branch or split?

| Option | For | Against |
|---|---|---|
| **A. One `--no-ff` merge of the whole branch** (recommended) | history stays as reviewed; every result stays reproducible from `main` at one commit; one rollback | brings research code and 4.7 MB of results into `main` |
| B. Split stable / research / studies | `main` gets only `scenario.py` first | commits mix layers (e.g. `a1c2ce2` fixes harness and reporting together), so a split needs rewritten or cherry-picked commits; results would point at code that is not on `main`; three rollbacks; no maintenance benefit because the research code is already isolated in its own packages |
| C. Stable only, research stays on the branch | smallest `main` | the branch must be kept alive indefinitely for reproducibility, and future paper-trading work would have to choose between the two |

**Recommendation: A.** The research packages are namespaced and not imported by stable code, so
merging them costs nothing at run time and keeps every published number reproducible from `main`.
The JSON results are summary outputs (largest 1.1 MB), not market data; if Brian prefers a lighter
`main`, the two stage JSONs (`kelly_decomp_stage1/2.json`, 1.8 MB together) can be moved to Drive in a
follow-up commit, keeping their hashes in the report.

## 4. Verification done (2026-12-24)

- Trial merge of the branch into `origin/main` in a scratch worktree: **no conflicts**; the merged tree
  differs from `main` only by the added files and the two extended docs.
- Full suite in the locked environment on the branch: **1,029 passed**, 0 failed (7 min 21 s), same
  legacy warnings as before (`panel.py:80`, `evaluate.py:94`). `main` alone: 842 passed (integration
  record). Difference: 187 tests, all new M3 / selection / fusion / closeout tests.
- `ruff check src tests scripts` and `ruff format --check` on all new files: clean (the pre-existing
  `scripts/profitability_calcs.py` format warning on `main` is untouched).
- Fresh reproduction from configuration: the reviewer's 200-path follow-up (`m32_support_followup.py`,
  seed 48719) and the M3.2 matched-exposure check (`m32_kelly_decomp.py repro`, seed 8741) reproduce the
  committed outputs (see VALIDATION.md closeout entry).

## 5. Proposed procedure (when approved)

```bash
git fetch origin
git switch integrate/phase3-m3 && git pull --ff-only                # pushed at the closeout
uv run --frozen pytest -q                                            # expect 1,029 passed
git switch main && git pull --ff-only
git merge --no-ff integrate/phase3-m3 -m "Merge integrate/phase3-m3: Phase 3 M3 research and closeout"
uv run --frozen pytest -q                                            # expect 1,029 passed on main
git push origin main                                                 # ordinary push, no force
```

Commit boundary: the closeout head of `feat/phase3-portfolio-core` as pushed at the end of this round
`integrate/phase3-m3` is created at that commit and pushed now as the integration-ready branch, so
the reviewed boundary cannot move (a file cannot name the hash of the commit that contains it; the
closeout completion report and the task record give it). Before merging, check that
`git rev-parse origin/integrate/phase3-m3` still equals that hash.

## 6. Rollback

`git revert -m 1 <merge commit>` on `main`, ordinary push. Because the merge only adds files (plus two
docs), the revert removes them without touching M1–M2. The branch and `integrate/phase3-m3` stay as
they are.

## 7. After the merge

New work (paper-trading pilot) branches from `main`. `feat/phase3-portfolio-core` is kept, not
deleted, until Brian decides otherwise.
