# 07 Reading option prices by hand before an earnings report

2027-01-01. Brian chose hand readings over the data check in document 05. This page says what to note,
when, and what to do with the answer. The result is a limit on shares for one report. It gives no view
on direction, and it never means "buy more".

**Skip this for small positions.** At 2-3% of the account an earnings move rarely does real damage.
It matters from roughly 5% upward [I].

## When to read

| The company reports | Read the prices | First expiry to use |
|---|---|---|
| After the close on day D | Day D, in the last half hour (about 15:30 to 15:55 New York time) | The first one after day D |
| Before the open on day D | The trading day before D, in the last half hour | The first one on or after day D |

A reading taken after the report is useless and the calculator refuses it. Check the report date on the
company's own site first. Treat a midday report as "before the open".

## What to note

1. The share price.
2. For the first expiry in the table: the strike nearest the share price, then bid and ask for the
   call and for the put at that strike.
3. The same five numbers for the next expiry at least a week later. If the stock has monthly expiries
   only, use the next month.
4. Once per stock: its last eight one-day moves after reports, in percent, from the close before to
   the close after. Add the newest one each quarter.
5. Any other big event before the second expiry, such as a court ruling or a drug decision.

The prices take about three minutes [A]. Looking up eight past moves takes longer the first time.

## Set it up once

A separate folder keeps this apart from other work in the repository. Run these from inside it:

```bash
git fetch origin
git worktree add ../p7-options research/phase7-options-information
cd ../p7-options
uv run python scripts/p7_earnings_card.py --new ZZZ
```

Replace ZZZ with the ticker. This writes `settings.toml` and a blank card in `data/options_cards/`,
which git ignores. Keep that folder private. Fill in `settings.toml` once:

- **account_value** and **loss_cap_pct** are yours to choose, and have no default. The cap is the most
  you accept losing on one report, as a percentage of the account.
- **typical_move_pct** is the average past earnings move across all your holdings. It steadies a stock
  with an odd history. Leave it as `""` if you don't have it.

## For each report

Fill in the card, then run `uv run python scripts/p7_earnings_card.py ZZZ.toml`. It works offline and
can't place an order. An invented example, with a $100,000 account, a 1% cap and a 4% typical move:

```toml
symbol = "ZZZ"
read_at = "2027-02-03 15:50"
report_date = "2027-02-03"
report_when = "after"
date_confirmed = true
share_price = 100.00
shares_held = 120
past_moves_pct = [3, -5, 4, 6, -2, 4, 5, -3]

[expiry_1]
date = "2027-02-05"
strike = 100
call_bid = 3.03
call_ask = 3.09
put_bid = 3.01
put_ask = 3.07

[expiry_2]
date = "2027-02-12"
strike = 100
call_bid = 3.34
call_ask = 3.41
put_bid = 3.25
put_ask = 3.31
```

```text
ZZZ
  Your 120 shares could lose more than your cap. The limit is 87 shares.
  Average move, options:      6.0%
  Average move, past reports: 4.0%
  Move SD used (both): 6.9%
  Largest position inside the cap: 8.8% of the account
  Bad-case loss at your present size: 1.37% of the account
  Past reports alone would allow 107 shares
```

## How to read the answer

- **The limit** is the size at which a bad report costs about your cap. Roughly one report in 20 to 25
  would still cost more [A]. It is not a maximum loss.
- **A range** means the stock has monthly expiries only, so the reading is less exact.
- **No size** means another big event comes before the first expiry, and the prices mix the two.
- **Past reports only** means the option prices were unusable. The reason is in the notes.
- Selling before a report has its own costs, tax included. The card doesn't count them.

## What it rests on

The rule is use 1 in [04_USE_CASES](04_USE_CASES.md): the option-implied move and past moves are
averaged with equal weight in logs, then position = cap / (1.65 x SD). These are working assumptions,
not fitted or frozen. Published studies support option prices as a guide to the size of earnings moves.
Our own simulation does not test that: it assumes it. Nobody has shown that this card improves
your results.

## Review

After each report, write `decision_shares` and `actual_move_pct` at the top of the card, above
`[expiry_1]`. After two earnings seasons, keep the routine only if it changed a position size or
stopped one being too large. A few reports can't prove that the forecast is better.

Leave out the Track A companies until Brian's forecasts are in, so that market-implied numbers don't
reach them. The past moves on a card fall partly in the locked 2022-2026 period. They are inputs to a
live decision and must not be used to test or tune anything.
