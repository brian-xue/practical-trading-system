# 07 Reading option prices by hand before an earnings report

2027-01-01, second version (after the review of the same day). This page says what to note, when, and
what to do with the answer. The result is a limit on shares for one report. It gives no view on
direction, and it never means "buy more".

**Skip this for small positions.** "Small" depends on your loss budget, not on a fixed 5%. A position
under about **three times the budget** passes the budget only if the stock falls by more than a third. In
our simulated stocks that happened in 0.2% of reports [C on A]. So with a 1% budget you can skip positions
below 3% of the account, and with a 0.25% budget those below 0.75%.

## When to read

| The company reports | Read the prices | First expiry to use |
|---|---|---|
| After the close on day D | Day D, in the last half hour (about 15:30 to 15:55 New York time) | The first one after day D |
| Before the open on day D | The trading day before D, in the last half hour | The first one on or after day D |

A reading taken after the report is useless and the calculator refuses it. Check the report date on the
company's own site first. Treat a midday report as "before the open".

## What to note: simple mode (about three minutes [A])

1. The share price, and the time you read it.
2. For the first expiry in the table: the strike nearest the share price, then bid and ask for the call
   and for the put at that strike.
3. **The time shown beside the option prices**, if your broker shows one. This is not the time you read
   them. It is the only direct protection against old prices.
4. The same numbers for the next expiry at least a week later. If the stock has monthly expiries only,
   use the next month.
5. Once per stock: its last eight one-day moves after reports, in percent, from the close before to the
   close after. Add the newest one each quarter.
6. Any other big event before the second expiry, and any dividend date before it.

## Advanced mode (about six minutes [A])

Write the card with `--new ZZZ --advanced`. Note three to five neighbouring strikes for each expiry. Use
it for a large position, or when simple mode leaves a note you can't explain.

| Problem | Simple mode | Advanced mode |
|---|---|---|
| One of the four prices wrong by more than about 1% of the share price | Found | Found |
| Call **and** put at one strike both too low or too high | **Not found** | Found |
| Every option price old by the same amount | **Not found** | **Not found** |
| Same, with the quote time typed in | Found | Found |
| Same, with a second reading 5 to 15 minutes later | Found if the share moved | Found if the share moved |

With one strike, a call and a put always agree on *some* share price. The check only compares that
price with the one on the screen. Two option prices that are both 30% too low pass it, and the limit
comes out too high. More strikes don't help when all of them are old alike. Only a time does.

## Set it up once

A separate folder keeps this apart from other work in the repository. Run these from inside it:

```bash
git fetch origin
git worktree add ../p7-options research/phase7-options-information
cd ../p7-options
uv run python scripts/p7_earnings_card.py --new ZZZ
```

Replace ZZZ with the ticker. If you made the folder earlier, run `git pull` in it instead. The last
command writes `settings.toml` and a blank card in `data/options_cards/`, which git ignores. Keep that
folder private. Fill in `settings.toml` once:

- **account_value** and **loss_budget_pct** are yours to choose, and have no default. The budget is a
  *planned bad case* for one report, as a percentage of the account. About 1 report in 25 should be
  worse. It is not the most you can lose. An older file with `loss_cap_pct` still works.
- **typical_move_pct** is the average past earnings move across all your holdings. It steadies a stock
  with an odd history. Leave it as `""` if you don't have it.

## For each report

Fill in the card, then run `uv run python scripts/p7_earnings_card.py ZZZ.toml`. It works offline and
can't place an order. An invented example, with a $100,000 account, a 1% budget and a 4% typical move:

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
quote_time = "15:49"
strike = 100
call_bid = 3.03
call_ask = 3.09
put_bid = 3.01
put_ask = 3.07

[expiry_2]
date = "2027-02-12"
quote_time = "15:49"
strike = 100
call_bid = 3.34
call_ask = 3.41
put_bid = 3.25
put_ask = 3.31
```

```text
ZZZ
  Your 120 shares are more than your loss budget plans for. The limit is 87.
  Average move, options:      6.0%
  Average move, past reports: 4.0%
  Move SD used (both): 6.9%
  Largest position for a 1.0% budget: 8.8% of the account
  Past reports alone would allow 107 shares
  If options understate the move by a fifth: 78 shares
  Loss as a share of the account, at the limit / at your 120 shares:
    planned bad case (1 report in 25 is worse): 0.99% / 1.37%
    average of those worse reports: 1.47% / 2.02%
    1 report in 1,000: 3.05% / 4.21%
    most you can lose (the whole position): 8.7% / 12.0%
  Those odds assume the move SD is right. When it is too low, big losses come more often.
  Checked (simple mode): call and put fit the share price; quotes at most 15 minutes old
  One strike can't show a call and put that are both old or both too low.
```

## How to read the answer

- **Planned bad case**: if the move SD is right, about 1 report in 25 costs more than this.
- **Average of those worse reports**: about 1.5 times the budget.
- **1 report in 1,000**: about 3 times the budget.
- **The most you can lose** is the whole position. Nothing in this card prevents that.
- These odds depend on the SD being right. With a typical error in the SD, the chance of passing the
  budget is 4% to 6%, and the 1-in-1,000 loss is 2 to 5 times the budget, depending on how wild the
  stock is [C on A].
- **A range** means the stock has monthly expiries only, so the reading is less exact.
- **No size** means another big event comes before the first expiry, and the prices mix the two. An
  event between the two expiries uses the larger of the two estimates.
- **Past reports only** means the option prices were unusable. The reason is in the notes.
- Selling before a report has its own costs, tax included. The card doesn't count them.

## What it rests on

The option-implied move and past moves are averaged with equal weight in logs, then position =
budget / (1.65 x SD). These are working assumptions, not fitted or frozen. Equivalently, position =
budget / (2.33 x average move).

**Most of the benefit comes from holding less, not from the options.** In simulations of this exact
rule, 61% of the reduction in losses beyond the budget came from holding less, 16% from trimming the
largest positions, 9% from past moves and 15% from option prices. That was with informative option
prices. With misleading ones the last part turned negative. So a flat cap on position size gets you
most of the way with no reading at all. See [08_CORRECTION_MEMO](08_CORRECTION_MEMO_2027-01-01.md).

## Review

After each report, write `decision_shares` and `actual_move_pct` at the top of the card, above
`[expiry_1]`. After two earnings seasons, keep the routine only if it changed a position size or
stopped one being too large. A few reports can't prove that the forecast is better.

Leave out the Track A companies until Brian's forecasts are in, so that market-implied numbers don't
reach them. The past moves on a card fall partly in the locked 2022-2026 period. They are inputs to a
live decision and must not be used to test or tune anything.
