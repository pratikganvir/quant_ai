# Average only — five-stock monthly book

**Status:** Frozen rule. Same definition in every window below. Nothing here was refit to make a later window look better. The filter was kept after comparing it with the stricter version on this same history, so the windows are a check that the frozen rule kept paying, not a blind test.

**Sample:** NSE monthly bars, March 2006–November 2026. First fill 1 March 2006. Last completed month is the October 2026 signal, filled 1 November 2026. The November 2026 signal is live and is not in the returns.

**Book:** Up to five liquid stocks, equal weight, or cash. No short. No margin. Delivery only.

---

## Idea

Once a month, own the five liquid stocks that have led over the past year, and only while the Nifty ETF is at or above its own 12-month average. The leaders are the return. The average is there to step aside after the index has already broken down.

This is not the Nifty 10-month futures rule, and it is not the regime-momentum engine. Those use a different gate, different weights, and a drawdown fuse. None of that is part of this book.

---

## What you need

| Item | Use |
|------|-----|
| NIFTYBEES month-end close | The gate. Never a holding |
| Month-end close, every other symbol | Rank and the ₹20 screen |
| Monthly volume | Liquidity screen |
| Next month's open | The fill |

Use one vendor and keep it. Closes should be split-adjusted. Volume has to belong to the same series. A split-adjusted close divided by an unadjusted close produces a fake momentum number. Do not rank a name until it has a month-end close for every month the formula below asks for.

The backtest universe is the monthly panel at `data/cache/full_universe_monthly.parquet`. Every symbol except NIFTYBEES is eligible, including other ETFs. Silver ETFs were holdings in early 2026 because they ranked. That is the rule, not a special case.

---

## Calendar

| Step | When | Prices used |
|------|------|-------------|
| Decide | After the last session of month T | Month-end data through T only |
| Trade | Open of the first session of month T+1 | That open |
| Hold | Until the next decision | No mid-month order |

A close during the month does not count. A touch of the average during the month does not count. If you miss the open, you have missed the fill. Do not buy later in the month to catch up. Wait for the next month-end.

---

## The gate

After month T closes, take the last 12 month-end closes of NIFTYBEES, from T−11 through T.

**On** when the month-T close is greater than or equal to the average of those 12 closes.

**Off** otherwise.

The trailing 12-month return is not part of the test. A close back above the average is enough, even when the last year is still negative. Those months are the early part of a recovery. Requiring the year to be positive as well was the stricter rule. It earned less in the training window, the middle window, and the later window.

There is no second gate. A loss in the account does not turn the book off. A pause-after-a-drawdown was tested. It sat out the rebound and cut the later window to a low single-digit annual return.

---

## The list, when the gate is on

Build the list in this order. A name has to pass every step.

### 1. Price

Month-T close is at least ₹20.

### 2. Liquidity

Median monthly volume over the same 12 months used for the average, T−11 through T. Keep the 200 names with the highest median. This is the liquid 200.

### 3. Bad prints

Drop a name if any one monthly return in the last 13 months, the returns of months T−12 through T, is above **+150%** or below **−75%**. One wild month is enough. A large gain spread across many ordinary months stays in. The point is a bad print, not a strong trend.

### 4. The 12-month rank, skipping the month that just closed

For each name still in:

```
momentum = Close(end of T−1) / Close(end of T−13) − 1
```

That is the change from the month-end twelve steps before last month, to last month's close. Month T itself is left out. Last month's jump is the part most likely to reverse, so it is not allowed to pick the stock.

Sort descending. Take the top five. A negative number is allowed if it is still in the top five. In practice the top five have been positive. If two numbers match, keep the one with the higher median volume.

### 5. A usable open

At the next open, drop any of the five whose open is missing or not positive. Hold however many remain. Split the whole account across them. An empty slot is not left in cash. If none of the five has a usable open, treat the month as off.

---

## Orders

The whole account is invested when the gate is on. Each name is one share of that account. Five names means 20% each. Three names means one-third each.

Round shares down. The leftover rupees stay as cash. The backtest used fractional shares, so a live account will differ by the rounding.

On the morning of T+1:

| Case | Action |
|------|--------|
| Gate off, and you hold stocks | Sell all of them at the open. Stay in cash until a later month turns the gate on |
| Gate off, and you are already in cash | Do nothing |
| Gate on, coming from cash | Buy the list at the open, equal weight |
| Gate on, and a name is still on the list | Keep it. Resize it back to an equal share of today's equity |
| Gate on, and a name has left the list | Sell it at the open |
| Gate on, and a name is new | Buy it at the open |

A name you still hold is sold only at a later month's open, when it drops out of the five or the gate turns off. There is no stop, no target, and no add during the month. A 15% stop and a 20% stop were both tested. They sold ordinary pullbacks in names that went on to be the big winners, and the annual return fell to the mid-teens.

Cash earns nothing in the tested numbers. Leaving the flat months in a liquid fund would be extra income on top of this result. It is not included.

---

## A month, worked

Signal month: **November 2026**. Fill: the first session of December, at the open. That open is not in the completed backtest.

NIFTYBEES closed November at **294.07**. The average of the December 2025 through November 2026 closes is **275.01**. 294.07 is above 275.01, so the gate is **on**. The trailing year is still −0.8%. The stricter rule would have stayed in cash. This rule does not.

Momentum uses the October 2026 close divided by the October 2025 close, minus one. The five names, with their November closes:

| Name | 12-month rank, through October | November close |
|------|-------------------------------:|---------------:|
| CUPID | +595% | 366.35 |
| AEROFLEX | +187% | 468.95 |
| SBC | +177% | 68.27 |
| LAURUSLABS | +152% | 2,460.00 |
| RATNAVEER | +141% | 404.55 |

CUPID's worst single month in the glitch window was +57%, so the bad-print screen did not remove it. The +595% is a year of ordinary months stacked.

The account was in cash through November, because the October close was under the average. December is a fresh entry. On a ₹10 lakh account, each name is ₹2 lakh at the December open. The tested cost for a fresh entry is 25 bps, ₹2,500 on ₹10 lakh, paid on the way in.

Check your own November print of NIFTYBEES against 294.07 before using this list. If the close does not match, the average and the rank will not match either.

The gate stays on for January only if the December month-end close is at or above **273.17**. That is the sum of the January–November 2026 closes, 3,004.82, divided by 11. It is the current average rolled forward one month. It is not a new parameter. At or below 273.16, sell all five at the first January open.

---

## Costs already in the result

Charged on the account, not on each share as a separate brokerage bill. The rate is **25 bps per side**, and only on the part of the account that changes membership.

| Event | Charge on the account |
|-------|----------------------:|
| Enter from cash | 25 bps |
| Exit to cash | 25 bps |
| Some names change | 50 bps × the fraction of the list that is new |

The fraction that is new is `1 − (names kept) / (names held this month)`. Three of five kept means 40% of the list is new, and the charge is 20 bps. A name that stays on the list is resized back to an equal weight for free in these numbers. Live, that resize is a real trade. It is small next to a name that enters or leaves. The result is slightly generous on it.

Fifty bps a side, double this charge, still left the full-sample result near 30% a year on the earlier pass of the same book. Impact on a thin name can be worse than 25 bps even when the median volume is inside the liquid 200. That is the main way live fills can miss the backtest.

---

## How much to put in

The tested return is a percentage of whatever is in the account at the open. Decide the account size before the open. Split it. Do not add because a name has been strong, and do not fund the positions with margin. The declines below are declines of the whole account.

Two ways the same return series was measured:

| Funding | What happened, Mar 2006–Nov 2026 |
|---------|----------------------------------|
| A lump sum, left to compound | About **31%** a year. Deepest decline **−42%** |
| ₹1 lakh added at each month's open, then the whole account split across that month's list | **₹2.48 crore** contributed, ending value **₹96.3 crore**. Annualized return on the contributions **29.4%**. Deepest decline **−37%**, in April 2023 |

The ₹1 lakh is for the whole account, once a month. It is not ₹1 lakh per stock. The new money goes in at the open, and then the entire balance, old and new, earns that month's return. In a cash month the new lakh sits in cash.

---

## Checklist, after the close

1. Write down the NIFTYBEES month-end close and the average of the last 12 month-end closes.
2. If the close is below the average, the only order is to sell whatever you hold, at the next open. Stop here.
3. Drop names under ₹20, outside the top 200 by median volume, or with a single month beyond +150% or −75% in the last 13 months.
4. Rank the rest by last month's close over the close thirteen months before the signal month. Write down the top five.
5. Split today's account by the number of names that will actually trade. Write the rupee amount and the share count from the expected open.
6. Next open: sell the names that left, buy the names that joined, resize the names that stayed.
7. Log the date, the close, the average, the five symbols, the share counts, and the fills.

---

## Result

Costs on. Cash yield zero. Equity restarted is not required for this table. The first three rows are one continuous account, cut at the dates.

| Window | CAGR | Deepest decline | Invested |
|--------|-----:|----------------:|---------:|
| Through 2015 | 31.7% | −42% | |
| 2016–2019 | 30.5% | −34% | |
| 2020–Nov 2026 | 31.3% | −37% | |
| **Full, Mar 2006–Nov 2026** | **31.0%** | **−42%** | **77% of months** |

The stricter gate, average and a positive trailing year, was 27.5% a year on the same names and the same costs, with the same −42% decline.

Restarted walk-forward. A fresh ₹1 at the start of each window, so an early gain cannot carry a later loss. Nifty is NIFTYBEES, open to open, over the same months.

| Window | Book | Decline | Nifty ETF |
|--------|-----:|--------:|----------:|
| 2006–2010 | 39% a year | −42% | 16% |
| 2011–2015 | 26% | −16% | 5% |
| 2016–2019 | 31% | −34% | 13% |
| 2020–2022 | 41% | −23% | 16% |
| 2023–2026 | 25% | −23% | 8% |

Chaining 2011 onward, with 2006–2010 held out, is **29%** a year and a **37%** decline. Every window made money. Two of them fell harder than the ETF: 2016–2019 (−34% against −11%) and 2023–2026 (−23% against −13%).

Monte Carlo redraws the historical months in 12-month blocks, 10,000 times. The historical ending wealth is the middle of that cloud. A bad path, the 5th percentile, still finishes at **21×** and falls **62%** on the way. The median path falls **44%**. About **30%** of paths fall further than 50%. On the ₹1 lakh monthly contributions, the 5th percentile ends at **₹15.9 crore** against **₹2.48 crore** put in. Two of the 10,000 paths finished below the contributions. The other 9,998 finished above, because the winning months stay in the deck and only their order changes. The risk that moves is the decline along the way. The method, the windows, and the full distribution are in `research/reports/average_only_walkforward_montecarlo.md`.

---

## Where the money came from

While the book was invested it gained **3.5%** in an average month. The ETF gained **1.1%** in those same months. That gap is the strategy. About half the round trips make money. A few of them are very large, and they carry the compound. Ten months account for **42%** of the growth. Twenty-four months account for **82%**. 2017 was **+240%**. Remove it and the long-run rate is about **23%** a year.

The average does not find better ordinary months for the index. Its job is the waterfall, and it arrives late. It was flat for six of the fifteen worst ETF months, including October 2008 (−25%) and March 2020 (−25%). In 2008 it was invested for four months, finished **−42%** against **−52%** for the ETF, and still lost **27%** in January, worse than the index, because the average had not broken yet. It saves the second half of a bear market and takes the first leg.

The twelve months that this rule takes and the stricter rule skips averaged **+4.9%**, and nine of the twelve were up. That is the early recovery, after the close is back above the average and before the trailing year has turned positive.

---

## Leave these out

Each of these was tried, one change at a time, and failed the requirement that both post-2015 windows improve.

| Change | What happened |
|--------|----------------|
| Sell if a name falls 15% or 20% within the month | Annual return fell to about 15–18%. The stops sold winners |
| Pause the whole book after a deep decline, and wait for the gate to cycle off and on | The later window fell to a few percent. The pause missed the rebound |
| Require the trailing year to be positive as well | 27.5% instead of 31%, same decline |
| Rank on 6-month or 9-month momentum | The middle window fell apart |
| Hold only names within 15% of their own 12-month high, or require last month to be up | One window looked better and the other collapsed |
| Rebalance once a quarter | Full-sample result fell to about 25% |
| Eight names, or three | One window improved and the other did not |
| Only names above ₹100, or only the liquid 100 | Lower return |
| Inverse-volatility weights | About one point less per year on the full sample, and a shallower later decline (−29% against −37%). Optional. It is not this rule |

---

## Limits

The monthly panel has no delistings. Every name present in 2008 is still present in 2024. A leader that was liquid, ranked in the top five, and later died is missing. The 31% is an upper bound for that reason.

The result needs years of the size of 2006, 2007, 2014, 2017, 2021, and 2023. A stretch without one of those looks closer to the 23% that remains after removing 2017.

The account still loses money for a year at a time. 2008 was −42%, 2011 was −14%, 2022 was −16%, and 2026 through November was −23%. The rule does not soften those years beyond what the gate already did.

---

## Files

| File | What it is |
|------|------------|
| `research/reports/average_only_top5_trades.csv` | 375 round trips. One row is a continuous hold. A later re-entry is a new row. `return_pct` is the open-to-open price change, before the 25 bps |
| `research/reports/average_only_sip_1lakh_monthly.csv` | The ₹1 lakh monthly account, month by month |
| `research/reports/average_only_walkforward_montecarlo.md` | How the walk-forward and the Monte Carlo were run, and how to read them |
| `research/reports/average_only_walkforward_montecarlo.json` | The five restarted windows and the 10,000 paths |

Columns in the trade list: `stock`, `entry_date`, `entry_price`, `exit_date`, `exit_price`, `return_pct`. The entry price is that month's open. The exit price is the open of the month the name left the list.
