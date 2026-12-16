# Track A: rule for banks, other financials and companies without revenue

Fixed 2026-12-16, after the A-1 sector check (reports/a1/sector_check__20261216-5cad21be81a9.json)
and before any Track A signal has been computed against returns. It binds every A-2 signal.

## What the check found

At the latest date, 275 Russell 2000 members with a CIK had no canonical revenue for a period
ending in the last 15 months: 177 financials (149 banks, 19 REITs, 6 other finance, 3 real
estate) and 98 others (73 biotech and pharma, 23 other, 1 utility, 1 unknown SIC). 142 of the
149 banks report InterestAndDividendIncomeOperating and NoninterestIncome. 50 of the 98
non-financials have never reported any revenue-like tag. The S&P 500, 400 and 600 gaps are
small (10, 22 and 43 companies) and mostly banks. The pattern is the same in 2012-2026.

## Rule

1. **Sector.** A company is financial if its SEC SIC code is 6000-6799 (banks, savings
   institutions, insurance, brokers and other finance, real estate, REITs, blank checks). The
   SIC is today's code from the SEC submissions file, not point in time; this is a stated limit.
2. **Main cross-sections exclude financials.** Every A-2 signal is tested on non-financial
   companies. This follows the usual practice for profitability, accrual, investment and value
   signals, whose accounting does not carry over to banks and insurers.
3. **Financials are reported separately, never pooled.** Where a signal is defined for
   financials (for example book-to-market or earnings yield), it may be reported on financials
   as its own cross-section, labelled descriptive. Bank revenue for that purpose is
   InterestAndDividendIncomeOperating + NoninterestIncome, both from the same filing and period.
4. **Missing revenue stays missing.** It is never set to zero. A non-financial company that has
   never reported a revenue-like tag is flagged `pre_revenue`. Signals with revenue in a ratio
   skip it; signals that do not use revenue keep it. Every report gives the count skipped.
5. **No further revenue tags.** The canonical revenue list is not extended again for A-2. The
   remaining non-financial gaps (about 48 Russell 2000 companies at the latest date) are reported,
   not filled, so tag choices cannot be tuned against results.
6. **Coverage is reported both ways:** all members, and non-financial members only.

Any change to this rule is a new dated version of this file, made before the affected signal is
run, and noted in the ledger rows that use it.

## Version 2 (2026-12-16, before any A-2 return was computed)

Brian asked for two point-in-time checks before A-2 (2026-12-16 22:57Z). Version 2 changes two
definitions. It was fixed before the checks were run (`scripts/a2_pit_checks.py`) and it holds
whatever they show; the checks report how much the change matters, they do not choose the rule.

1. **Sector, point in time.** A company's SIC on a decision date d is the code on its latest
   filing filed strictly before d in the SEC Financial Statement Data Sets (`sub.txt`, one SIC
   per filing, 2009 onwards). Financial means that code is 6000-6799. Where the company has no
   such filing before d, today's code from the SEC submissions file is used and the member-month
   is flagged; the A-2 report gives the flagged share. Companies with no code either way are
   excluded from the non-financial cross-sections and counted.
2. **Pre-revenue, as of d.** A non-financial company is `pre_revenue` on d if it had filed XBRL
   before d and no positive value of any revenue-like tag (the canonical revenue tags plus the
   alternative tags of the A-1 sector check, `xbrl.REVENUE_LIKE_TAGS`) had been filed before d.
   Version 1 looked at whether the company had ever reported revenue up to today, which used
   later information. A company with no XBRL filed before d is not flagged; its signals are
   simply missing.

Rules 2 to 6 of version 1 are unchanged.
