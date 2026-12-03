# Uncapped confirmed strength — trade execution

Trade this once a month, at the next open, or not at all. The account is delivery equity. No short, no margin, no stop, and no order during the month.

The research record is `strategies/average_only_uncapped_confirmed_trade_rules.md`. This note is the procedure.

---

## When you act

| Step | When | What you are allowed to use |
|------|------|------------------------------|
| Decide | After the last session of month T | Month-end closes and volumes through T |
| Send the orders | The open of the first session of month T+1 | That open |
| Hold | Until the next month’s open | Nothing new |

A touch of an average during the month does not count. If the open has already passed, the fill is gone. Do not buy later in the month. Wait for the next close and run the list again.

The live decision was the November 2026 close, filled at the December open. If that open was missed, the next action is after the December close.

---

## What has to be on the sheet

| Figure | Used for |
|--------|----------|
| NIFTYBEES month-end close, 13 months | The gate. Never a holding |
| Month-end close, every other symbol | The ₹20 screen, the rank, and each stock’s own average |
| Monthly volume, 12 months | The liquid 200 |
| The next open | The fill and the share count |
| Account equity at that open | Cash plus the open-price value of what you already hold |

Use one vendor. Closes are split-adjusted, and the volume belongs to the same series. Other ETFs are allowed.

---

## 1. The gate

Average the last 12 month-end closes of NIFTYBEES, from T−11 through T.

- Close at or above that average: go to the list.
- Close below the average: sell every share at the next open. Stay in cash. Stop here.

The trailing year does not have to be positive. A loss in the account does not turn the book off.

November 2026 closed at **294.07**. The average of December 2025 through November 2026 is **275.01**. The gate is on. It stays on for the January open only if the December close is at or above **273.17**, which is 3,004.82 divided by 11. At 273.16 or below, sell all five at the first January open.

---

## 2. The five names

1. Drop NIFTYBEES, a month-T close under **₹20**, and anything outside the **200** names with the highest median volume over T−11 through T.
2. Drop a name if any one monthly return in the last 13 months is above **+150%** or below **−75%**.
3. Rank the rest:

```
rank = Close(end of T−1) / Close(end of T−13) − 1
```

For a November decision that is the October close divided by the October close of the year before, minus one.

4. Walk down the rank. Keep a name only if its month-T close is at or above the average of its own last **10** month-end closes.
5. Stop at five. If fewer than five pass and have a positive open, weight those. If none do, stay in cash.

There is no 40% ceiling and no empty slot left on purpose. The five that pass share the whole account.

---

## 3. The weights

A negative rank counts as zero and that name is not bought. If every remaining rank is zero, split the account evenly.

Otherwise:

```
weight = rank / sum of the five ranks
```

Do not cut a large weight back. A name whose rank is half the total is half the account.

November 2026 ranks, all of them still above their own 10-month averages:

| Name | Rank | Own average | November close | Weight | On ₹20 lakh |
|------|-----:|------------:|---------------:|-------:|------------:|
| CUPID | +595% | 211.66 | 366.35 | 47.6% | ₹9.52 lakh |
| AEROFLEX | +187% | 415.42 | 468.95 | 14.9% | ₹2.98 lakh |
| SBC | +177% | 45.38 | 68.27 | 14.1% | ₹2.82 lakh |
| LAURUSLABS | +152% | 1,662.55 | 2,460.00 | 12.2% | ₹2.44 lakh |
| RATNAVEER | +141% | 237.21 | 404.55 | 11.3% | ₹2.26 lakh |

595 is 47.6% of 595 + 187 + 177 + 152 + 141. Confirmed strength would have cut CUPID to 40% and handed the extra to the other four. This book does not.

Check the November NIFTYBEES close against 294.07 before using the list.

Across the sample the largest weight averages 33%. It was above half the account in 15 of 191 invested months, and above 60% in 11. A weight that large is still held until the next open.

---

## 4. The orders, at the open

1. Equity = cash + shares at this open. Include cash you chose to add this morning. Do not add again later in the month.
2. Target rupees = weight × equity.
3. Target shares = target rupees ÷ the open, rounded down. The leftover stays as cash.
4. Sell a name that is not on the list.
5. Resize a name that stays.
6. Buy a name that is new.

The tested fill is the open. A limit that does not fill is a different book. There is no stop. A name is sold only at a later open, when it leaves the five or the gate turns off.

---

## 5. Checklist

1. Write the NIFTYBEES close and the 12-month average. If the close is below it, sell at the next open and stop.
2. Build the liquid 200. Drop bad prints. Rank by last month’s close over the close thirteen months before the signal month.
3. Keep a name only while its close is at or above its own 10-month average. Write five names.
4. Divide each rank by the sum of the five. The weights must add to 100%. Do not cap them.
5. At the next open, set the share counts, sell what left, resize what stayed, and buy what joined.
6. Log the symbol, the open, the weight, the shares, and the fill. Close a holding’s row only when the name is sold.

---

## Account path, 1 December to 1 December

2006 starts 1 March. 2026 is through 1 November, and the book has been in cash since April.

| Year | Return | Year | Return |
|------|-------:|------|-------:|
| 2006 | +241.4% | 2017 | +206.9% |
| 2007 | +80.2% | 2018 | +38.2% |
| 2008 | −34.2% | 2019 | −20.7% |
| 2009 | +50.6% | 2020 | +121.5% |
| 2010 | +48.2% | 2021 | +55.6% |
| 2011 | +1.4% | 2022 | +22.9% |
| 2012 | +58.3% | 2023 | +87.1% |
| 2013 | +3.6% | 2024 | +27.5% |
| 2014 | +95.2% | 2025 | −4.1% |
| 2015 | +19.1% | 2026 | −9.3% |
| 2016 | +13.2% | | |

The full path is **40.9%** a year. The deepest decline is **44%**, in 2006–2010. From 2023 the restarted window is **27%** a year. The panel has no delistings, and this book is the one that puts the most money on a single leader, so the long-run figure is an upper bound. Size from the later years and from a decline of about 40%.
