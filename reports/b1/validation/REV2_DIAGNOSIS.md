# Why revision 2 over-rejected in the 200-world check: follow-up diagnosis

Development seeds 1101-1300 (the same worlds as `reports/b1/synthetic/NULL_SIZE_CHECK.md`), B-1a
null (no planted effect). Synthetic data only. Scripts and per-seed rows in `rev2_diagnosis/`.
These seeds are not used by the independent validation.

## Measured

1. **The issuer effect is not the cause.** Same 200 worlds, label issuer sd varied:

   | issuer sd | sd of mean IC across worlds | mean Newey-West SE | sd of NW t | NW t > 2.0 | sd of pooled issuer-clustered t | clustered t > 1.96 |
   |---|---|---|---|---|---|---|
   | 0 | 0.00909 | 0.00738 | 1.263 | 5.5% | 1.156 | 4.5% |
   | 0.004 (baseline) | 0.00912 | 0.00740 | 1.269 | 6.0% | 1.157 | 4.5% |
   | 0.012 | 0.00914 | 0.00746 | 1.267 | 6.0% | 1.148 | 5.0% |

   The t spread (about 1.26 instead of about 1.02 for t with 59 degrees of freedom) is there with no
   issuer effect at all. The signal is not persistent within a firm (rank autocorrelation 0.09 at 3
   months, 0.00 at 12).
2. **Conditional on the signal the test is calibrated.** Seed 1101: no duplicate firm-months, 60
   months, 300 names a month. Redrawing the labels 300 times with the signal fixed gives sd(mean IC)
   0.0080, equal to sd(IC_t)/sqrt(T) = 0.0079.
3. **The excess comes with one particular set of draws.** Same 200 worlds and signals, sd of the
   mean IC across worlds: 0.00909 with the original return stream, 0.00805 with fresh independent
   labels, 0.00781 with returns generated from an unrelated seed. A dependence structure in the
   generator would show in all three.
4. **The harness reused random streams.** Replication i's returns used `default_rng(seed + 1)`,
   which is replication i+1's filing stream; each replication's bootstrap used its own filing
   stream. Each world is still correctly distributed, but replications are less independent than
   assumed.

## Interpretation (not established)

The 10% family-wise rate (20 of 200; binomial 95% interval 6.2% to 15.0%) is most plausibly Monte
Carlo variation in a small sample, made a little worse by the downward bias of a Newey-West SE with
about 60 months (mean SE 0.0074 against 0.0078-0.0080 for the conditional sd). The explanation
written into the revision 3 drafts, NULL_SIZE_CHECK.md and the SP-36 blog note (a constant
per-world offset from persistent issuer effects) is not supported by these measurements and is
corrected. The independent validation (`docs/prereg/B1_VALIDATION_DESIGN.md`) reports revision 2's
rule on 1,000 new worlds and settles whether it over-rejects.
