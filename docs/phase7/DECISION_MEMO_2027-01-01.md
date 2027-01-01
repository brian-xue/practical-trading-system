# Decision memo: can options information help someone who only buys shares?

Phase 7, E7-1 independent round, 2027-01-01. Two pages. Details are in documents 01 to 06.

## Answer

**Yes, for how big a move to expect. No, for which way.** Option prices help estimate the size of an
earnings move, and they give a reasonable estimate of the chance of a large fall. That can change
how many shares to hold through a report. They do not give a small investor a dependable buy or
sell signal, and we found no study showing that they improve a fundamental investor's stock picks.

The useful part is small and cheap: one number per holding per report, from one saved file. It does
not need a daily collector, a paid feed or any options trading.

## Decisions

| Candidate | Decision | Why, in one line | What would change it |
|---|---|---|---|
| **1. Earnings-move size on each holding's card, used for position size** | **Proceed**, data check first | Best-supported use; adds to past moves rather than replacing them | Data check fails |
| 2. Market-implied range beside our own scenarios (research prompt) | **Revise**: add one line to the same card, claim no benefit | Free by-product of 1; stops a scenario range that is far too narrow | Ignored on 10 cards in a row |
| 3. Chance of a 20% fall (Martin-Shi bound) | **Defer** | Good published evidence, but needs index options too, and a small account can't test it locally | Item 1 in use for two seasons |
| 4. Implied volatility added to the HAR volatility model | **Defer** | Adds a little to realized volatility, loses to it when used alone | A decision that needs a better one-month volatility number |
| 5. High option-implied borrow cost as a warning flag | **Defer** | Explains much of the old "skew predicts returns" result; few of our names would trigger it | A free borrow-fee source |
| 6. Market timing from VIX or the variance premium | **Abandon** as new work | Failed our own locked check; the premium has faded since about 2010 | The frozen D-0 forward record only |
| 7. Direction from skew, put-call spread, unusual volume, open interest, dealer gamma | **Abandon** | Largely a short-selling cost, or needs data we can't get, or has faded; one 2026 study still finds two of the signals significant, with no costs reported | New evidence after costs in large stocks |
| 8. Entry and exit timing from term structure | **Abandon** | No evidence found; stops do not limit an overnight earnings gap | None expected |
| **E7-1 as written in doc 12** | **Revise** | Its two gates can't give a useful answer (audit items 5a, 5b) | Use document 05 instead |
| **E7-2 as written in doc 12** | **Defer** | Its skill test can reward a better reading of the same quotes (audit item 2) | The changes in document 02 |

## What we would do next, in order

1. Brian reads the data check (document 05) and says yes or no. It takes about three
   hours of his time in all, by hand, with no scheduled job. He creates the free account himself.
2. If it passes, each holding's card gets one line before its report: implied move, past moves, a
   blend of the two, and the share count that keeps the loss inside his chosen cap.
3. After two earnings seasons, keep it only if it changed a position size or stopped one being too
   large. This is a usefulness check, not proof of skill.

## The strongest arguments against proceeding

- The gain over a simple average of past moves is modest. In our model, losses beyond the cap fall
  from 4.5-4.9% of reports to 4.2-4.4% when the blend replaces a well-shrunk history [C, on assumed
  inputs].
- We found no clean published test of implied move, past moves and their blend side by side.
- If Brian holds a few names at 2-3% each, no earnings move makes a dangerous loss, and he can skip
  all of this. It matters for positions above roughly 5% of the account [I].

## Not decided here

Nothing is frozen, no threshold in docs 07 or 12 has been changed, and no data was collected. All
source claims about data come from published documentation. None was tested, because this research
environment can't reach those services.
