# Sticky leader

**Status:** A separate book. The uncapped confirmed-strength files, and the books before them, are unchanged.

**Sample:** NSE monthly bars, March 2006–November 2026. First fill 1 March 2006. Last completed entry 1 October 2026. The November 2026 signal is not in the returns.

**Book:** Up to five liquid stocks, or cash. No short. No margin. Delivery only. A name you already hold stays while its own close is at or above its own 10-month average. Empty slots are filled from the top of the same rank. There is no 40% ceiling.

---

## What this adds

The uncapped book rebuilds the five names every month. A leader that slips from fifth to sixth is sold at the next open, even if its own trend is intact.

This book does not sell it for that reason. A name that is already held stays if it is still liquid, still clear of a bad print, and its month-end close is still at or above its own 10-month average. Only a slot that has been freed, because a holding broke that average or left the liquid list, is filled from the top of the rank. The five are then sized by their 12-month ranks, with no ceiling.

About **29%** of the name-months in this sample are holdings that had already fallen out of that month’s top five. The longest were CGPOWER for 26 months, AJANTPHARM for 24, and VEDL for 22.

---

## When you act

After the last session of month T, decide. Trade at the open of the first session of month T+1. Hold until the next open. If that open has passed, wait for the next close.

---

## The gate

Average the last 12 month-end closes of NIFTYBEES.

**On** when the close is at or above that average. **Off** otherwise: sell everything at the next open and stay in cash. The trailing year does not have to be positive. A loss in the account does not turn the book off. A name is not protected from this. When the gate is off, the sticky rule does not apply.

November 2026 closed at **294.07**. The average is **275.01**. The gate is on. The book was in cash through November, so nothing is carried. The December open is a fresh list. The gate stays on for January only if the December close is at or above **273.17**.

---

## The five names

Build the ranked list the same way as the uncapped book.

1. Drop NIFTYBEES, anything under ₹20, and anything outside the top 200 by median volume over the last 12 months.
2. Drop a name if any one month in the last 13 is above +150% or below −75%.
3. Rank the rest by `Close(end of T−1) / Close(end of T−13) − 1`.
4. A name is eligible to be held when its month-T close is at or above the average of its own last 10 month-end closes, and the next open is a positive number.

Then:

1. Keep every name you already hold that is still eligible. It does not have to be in the new top five.
2. If more than five holdings are still eligible, keep the five with the higher rank.
3. Fill any open slot by walking down the rank and taking the next eligible name you do not already hold.
4. Stop at five. If fewer than five are eligible, hold those.

Weight = that name’s positive rank / the sum of the ranks. Do not cut a large weight back. Round shares down at the next open. Sell what left. Resize what stayed. Buy what joined.

Because the account is in cash, the December open has no name to keep. The list is the uncapped book’s list.

| Name | Rank | Own 10-month average | November close | Weight | On ₹20 lakh |
|------|-----:|---------------------:|---------------:|-------:|------------:|
| CUPID | +595% | 211.66 | 366.35 | 47.6% | ₹9.52 lakh |
| AEROFLEX | +187% | 415.42 | 468.95 | 14.9% | ₹2.98 lakh |
| SBC | +177% | 45.38 | 68.27 | 14.1% | ₹2.82 lakh |
| LAURUSLABS | +152% | 1,662.55 | 2,460.00 | 12.2% | ₹2.44 lakh |
| RATNAVEER | +141% | 237.21 | 404.55 | 11.3% | ₹2.26 lakh |

The two books diverge the first month one of these five falls out of the new top five while its close is still above its own average. That name stays. The name that would have replaced it waits.

There is no stop. A holding is sold at the next open when its own close breaks its own 10-month average, when it fails the liquid or bad-print screens, or when the market gate turns off.

---

## Result

A fresh ₹1 in each window. The uncapped book is the same rules without the right to keep a name that has left the top five.

| Window | This book | Decline | Uncapped | Its decline |
|--------|----------:|--------:|---------:|------------:|
| 2006–2010 | 56.9% a year | −46.0% | 59.7% | −44.1% |
| 2011–2015 | 36.6% | −12.8% | 31.1% | −15.6% |
| 2016–2019 | 45.5% | −28.4% | 43.5% | −30.4% |
| 2020–2022 | 56.2% | −16.1% | 51.3% | −16.3% |
| 2023–2026 | 37.7% | −25.3% | 26.8% | −23.4% |
| **Full** | **45.0%** | **−46.0%** | **40.9%** | **−44.1%** |

The full-sample multiple is **2,086×**. The 2020–2026 stretch is **44.9%** a year with a **−25.3%** decline. The uncapped book over that stretch is 36.4% with a −27.1% decline.

2006–2010 is the window this book does not win. It compounds at 56.9% against 59.7%, and the decline is −46% against −44%. The combined years through 2015 are still ahead, 45.7% against 44.0%, because 2011–2015 is 36.6% against 31.1%.

₹20 lakh from 1 March 2006 is **₹417 crore** at the 1 November 2026 mark. The uncapped account on the same deposit is ₹234 crore.

Monte Carlo, 10,000 paths, 12-month blocks, seed 7. The historical **2,086×** is the median. A bad path finishes at **133×** and falls **59%**. About **24%** of paths fall further than 50%.

Setting 2017’s monthly returns to zero leaves **37.3%** a year. The search is in `research/reports/average_only_sticky_leader.md`.

---

## Year by year, 1 December to 1 December

2006 starts 1 March. 2026 is through 1 November.

| Year | Return | Year | Return |
|------|-------:|------|-------:|
| 2006 | +206.5% | 2017 | +185.2% |
| 2007 | +68.6% | 2018 | +37.4% |
| 2008 | −39.5% | 2019 | −20.8% |
| 2009 | +53.3% | 2020 | +122.3% |
| 2010 | +70.2% | 2021 | +68.5% |
| 2011 | +3.1% | 2022 | +25.1% |
| 2012 | +39.3% | 2023 | +66.2% |
| 2013 | +32.2% | 2024 | +96.7% |
| 2014 | +142.0% | 2025 | −11.0% |
| 2015 | +5.2% | 2026 | −3.4% |
| 2016 | +29.8% | | |

---

## Limits

The deepest decline is **46%**, two points deeper than the uncapped book, and it is in 2006–2010. From 2011 on, the restarted declines are shallower or about the same, except 2023–2026, where the decline is −25% against −23% and the compound is much higher.

Keeping a name after it leaves the top five means holding it through months when a new leader is stronger. The weight still follows the rank, so a faded name that is only modestly ahead gets a small share. The names that stay large are the ones whose 12-month rank is still high. Those are also the names a panel with no delistings is most likely to have kept. The 45% a year is an upper bound.
