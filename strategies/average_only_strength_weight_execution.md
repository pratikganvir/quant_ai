# Strength-weighted average only — trade execution

Trade this once a month, at the next open, or not at all. The account is delivery equity. No short, no margin, no stop, and no order during the month.

The research record is `strategies/average_only_strength_weight_trade_rules.md`. This note is the procedure.

---

## When you act

| Step | When | What you are allowed to use |
|------|------|------------------------------|
| Decide | After the last session of month T | Month-end closes and volumes through T |
| Send the orders | The open of the first session of month T+1 | That open |
| Hold | Until the next month’s open | Nothing new |

A touch of the average during the month does not count. A close on some other day does not count. If the open has already passed, the fill is gone. Do not buy later in the month to catch up. Wait for the next month-end and run the list again.

Today’s live decision was the November 2026 close, filled at the December open. That open is not in the completed trade list. If it was missed, the next action is after the December close, not a purchase on a later December day.

---

## What has to be on the sheet

| Figure | Used for |
|--------|----------|
| NIFTYBEES month-end close, 13 months | The gate. NIFTYBEES is never a holding |
| Month-end close, every other symbol | The ₹20 screen and the rank |
| Monthly volume, 12 months | The liquid 200 |
| The next open | The fill and the share count |
| Account equity at that open | Cash plus the open-price value of what you already hold |

Use one vendor and stay with it. Closes are split-adjusted, and the volume belongs to the same series. Do not rank a name until every month the formulas ask for is present. Other ETFs are allowed. Silver ETFs were holdings in early 2026 because they ranked.

---

## 1. The gate

Average the last 12 month-end closes of NIFTYBEES, from T−11 through T.

- Close at or above that average: the book may be invested. Go to the list.
- Close below the average: sell every share at the next open. Stay in cash until a later month passes. Stop here.

The trailing year does not have to be positive. A loss in the account does not turn the book off. There is no second switch.

November 2026 closed at **294.07**. The average of December 2025 through November 2026 is **275.01**. The gate is on. It stays on for the January open only if the December close is at or above **273.17**. That is the sum of the January–November 2026 closes, 3,004.82, divided by 11. At 273.16 or below, sell all five at the first January open.

---

## 2. The five names

Run these in order. A name has to pass every step.

1. Drop NIFTYBEES.
2. Drop a month-T close under **₹20**.
3. Take the median monthly volume over T−11 through T. Keep the **200** highest. This is the liquid 200.
4. Drop a name if any one monthly return in the last 13 months, T−12 through T, is above **+150%** or below **−75%**. One wild month is enough. A large gain spread across ordinary months stays in.
5. Rank what remains:

```
rank = Close(end of T−1) / Close(end of T−13) − 1
```

For a November decision, that is the October close divided by the October close of the year before, minus one. November itself is left out.

6. Sort high to low. If two ranks match, keep the higher median volume.
7. Take the top five. At the next open, drop any of them whose open is missing or not positive. Weight whatever remains. If none remain, stay in cash.

---

## 3. The weights

Use the rank from step 5. A negative rank counts as zero. If every remaining rank is zero, split the account evenly.

Otherwise:

1. Raw share = that name’s rank / the sum of the ranks.
2. Any raw share above **40%** is cut to 40%.
3. The amount cut off is given to the names still under 40%, in proportion to their raw shares.
4. Repeat until nothing is above 40%.

A zero rank is not bought. The others share the whole account, and the cap still applies. Do not leave an empty slot in cash.

The November 2026 ranks, and the weights for the December open:

| Name | Rank through October | Raw share | Weight | On ₹20 lakh |
|------|---------------------:|----------:|-------:|------------:|
| CUPID | +595% | 47.6% | 40.0% | ₹8.00 lakh |
| AEROFLEX | +187% | 14.9% | 17.1% | ₹3.42 lakh |
| SBC | +177% | 14.1% | 16.1% | ₹3.22 lakh |
| LAURUSLABS | +152% | 12.2% | 13.9% | ₹2.78 lakh |
| RATNAVEER | +141% | 11.3% | 12.9% | ₹2.58 lakh |

CUPID’s raw share is 47.6%, so 7.6 points come off it. Those points are spread across the other four in proportion to 187, 177, 152, and 141. Check your own November print of NIFTYBEES against 294.07 before using the list. A different close means a different average, a different rank, and different weights.

---

## 4. The orders, at the open

1. Equity = cash + the value of current shares at this open. Include any cash you have chosen to add this morning. Do not add again later in the month.
2. Target rupees for a name = its weight × equity.
3. Target shares = target rupees ÷ the open, rounded **down**. The leftover rupees stay as cash.
4. A name that is not on the new list: sell all of it at the open.
5. A name that stays: buy or sell the difference between the shares you hold and the target.
6. A name that is new: buy the target at the open.

Send the orders at the open. The tested fill is that price. A limit that does not fill is a different strategy. If the open has gapped, take it or skip the month. Do not work the order through the day.

There is no stop and no target. A name is sold only at a later month’s open, when it leaves the five or the gate turns off.

---

## 5. What to write down

One row per name, in the same columns as `research/reports/average_only_strength_weight_trades.csv`.

| Column | What goes in it |
|--------|-----------------|
| stock | The symbol |
| entry_date | The open where the shares were bought |
| exit_date | The open where the shares were sold. Blank while the name is still held |
| entry_price | That entry open |
| exit_price | That exit open |
| return_pct | Exit price ÷ entry price − 1, in percent. This is the stock. It does not include brokerage |
| cumulative_return_pct | The whole account at that exit, from the first rupee, in percent. Names sold on the same morning share this number |

Also keep, for the month, the NIFTYBEES close, the 12-month average, the five ranks, the five weights, the share counts, and the fills. A name that stays on the list and is only resized is still the same holding. Do not close its row and open a new one. A name that leaves and comes back later is a new row.

The completed list, March 2006 through the April 2026 sales, is that CSV. 377 holdings. The account ends at **+67,498%**, which is **₹675.98** for each ₹1 started on 1 March 2006. The December 2026 orders are not in it.

---

## 6. Checklist

After the close:

1. Write the NIFTYBEES close and the average of the last 12 month-end closes.
2. If the close is below the average, the only order is to sell what you hold, at the next open. Stop.
3. Build the liquid 200. Drop bad prints. Rank by last month’s close over the close thirteen months before the signal month.
4. Write the top five, the raw shares, and the shares after the 40% cap. The weights must add to 100%.
5. At the next open, value the account, set the share counts, sell what left, resize what stayed, buy what joined.
6. Log the fills. Close a trade row only when the name is sold.

---

## Account path, 1 December to 1 December

These are the strength-weighted account’s changes between December marks. 2006 starts 1 March, so that year is nine months. 2026 is through 1 November, and the book has been in cash since the April sales.

| Year | Return | Year | Return |
|------|-------:|------|-------:|
| 2006 | +187.0% | 2017 | +206.9% |
| 2007 | +69.6% | 2018 | +36.8% |
| 2008 | −32.2% | 2019 | −25.5% |
| 2009 | +50.6% | 2020 | +103.3% |
| 2010 | +48.2% | 2021 | +69.4% |
| 2011 | −7.4% | 2022 | +7.5% |
| 2012 | +58.3% | 2023 | +75.1% |
| 2013 | +8.9% | 2024 | +24.2% |
| 2014 | +95.2% | 2025 | +4.1% |
| 2015 | +19.1% | 2026 | −9.5% |
| 2016 | +4.2% | | |

The full path is **37.2%** a year, with one decline of **42%** in 2008. From 2023 to 2026 the restarted window is **26%** a year. The monthly panel has no delistings, and this book puts the largest weight on the most extreme leader, so the long-run figure is an upper bound. Size the account from the later years and from a decline of about 40%, not from 2006.

The windows, the redraws, and the rules that were tried and dropped are in `research/reports/average_only_strength_weight_walkforward_montecarlo.md`.
