# Skill: trial logging

1. Every run goes through `pts.experiment.run`, which appends to `ledger/trials.jsonl`.
   Never edit or delete ledger rows; corrections are new rows.
2. Set `idea_source` (paper, review, agent, own); agent-generated features use `agent`.
3. A frozen hypothesis gets a one-line kill reason in a new ledger row.
4. Real-data runs happen on Brian's Mac or the GCP workers; synthetic runs go to
   `ledger/trials_synthetic.jsonl` automatically.
5. Forward predictions from 2027 use `pts.forward.write_record`; only hashes go to
   `ledger/forward_hashes.jsonl`.
