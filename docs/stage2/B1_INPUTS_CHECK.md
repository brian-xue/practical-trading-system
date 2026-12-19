# B-1 inputs check and pinning (non-return steps)

Status: prepared 2026-12-19. Nothing here reads a return, a forward return or a realized-volatility
target: `inputs` runs `real_inputs(read_outcomes=False)`, and `pin` only edits the config.

## When

After the full corpus build (`scripts/b1_corpus.py`) has finished on the Mac. Do not `git pull`
while that build is still running: it imports code lazily, and a pull mid-run could mix versions.
The pull brings no change to the corpus code, Parser v3, the snapshot schema or the corpus output.

## Commands (Mac, repository root)

```
git pull
uv run python scripts/b1_run.py inputs
uv run python scripts/b1_run.py pin --inputs-report reports/b1/inputs__<corpus snapshot id>.json
uv run python scripts/b1_run.py inputs
git add reports/b1/corpus_readiness__*.json reports/b1/corpus_readiness__*.md \
        reports/b1/inputs__*.json configs/experiments/b1_primary.yaml
git commit -m "B-1 corpus readiness, inputs check, pinned config"
git push
```

`pin` writes the exact corpus and facts snapshot ids in place of the two `latest:` aliases, and the
four binding hashes (signal set, event set, price corrections, corporate actions), keeping every
comment. It refuses an inputs report with any problem, or one that used a different fixed snapshot
than the config names.

## Expected output

First `inputs` run (exit status 0):

- `checks.ok: true` and `problems: []`.
- `pending` lists exactly six items: the two mutable aliases (`text_corpus`, `facts`) and the four
  `binding.* not set (now <hash>)` lines. Pending items are expected before pinning; real mode
  treats them as refusals.
- `b1b.last_session: 2021-12-31`. The last eligible origin is 2021-10-01 (63 XNYS sessions before
  the last session); later events show the reason `window_past_discovery_end`.
- `b1b.eligible`: on the order of 2,000 (planning assumption: about 400 members x 5 annual
  10-Ks). `origin_months` at most 58 (January 2017 to October 2021); `events_by_year` should be
  roughly even, 2017 to 2021, with 2021 lower because origins stop at October 1.
- `b1a.formation_months: 59` (2017-01-31 to 2021-11-30; the December 2021 month end only closes
  the last label). The median number of names per month should be in the 400s, and the mean
  coverage close to the corpus readiness figure (about 0.86).

The `pin` run prints the new config SHA-256.

Second `inputs` run (exit status 0): `pending: []` and `problems: []`, with the same counts and
hashes as the first run.

## What a problem means

| Problem text | Meaning | Action |
|---|---|---|
| `was not built with the frozen parser v3` | corpus manifest parser hash differs from `reports/b0/parser_v3_freeze.json` | stop and tell me |
| `was built with --limit` | a quick-check corpus, not the full one | rebuild without `--limit` |
| `built with facts snapshot X but the run uses Y` | the facts alias moved after the corpus build | stop and tell me (pin the corpus's own facts id) |
| `signals use a filing not yet usable` | a point-in-time failure | stop and tell me |
| `target window ends after the last discovery session` | the 2021 boundary is breached | stop and tell me |
| `does not hash to its id` | a snapshot changed on disk | stop and tell me |

## After this

The freeze itself (pre-registration SHA-256s and the config SHA-256 in the ledger) and the single
real run are separate approvals. Neither happens in these commands.
