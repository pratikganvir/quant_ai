# Confirmed strength

**Status:** A separate book. The equal-weight average-only files and the strength-weighted files are unchanged.

**Sample:** NSE monthly bars, March 2006–November 2026. First fill 1 March 2006. Last completed entry 1 October 2026. The November 2026 signal is not in the returns.

**Book:** Up to five liquid stocks, or cash. No short. No margin. Delivery only. A name is held only while it is above its own 10-month average. The stronger 12-month rank gets the larger share, and no name is above 40%.

---

## What this adds

The strength-weighted book buys the five strongest liquid names whenever the Nifty ETF is above its 12-month average. This book walks down that same ranking and skips a name whose own close has fallen below its own 10-month average. The next name on the list takes the slot. The five that remain are then sized by their 12-month rank, with the same 40% cap.

September 2025 is a month they differ. BSE ranked in the raw top five, up 122% over the formation year, but its close was 2,040 against its own 10-month average of 2,104. It was skipped. LAURUSLABS, the next name that was still above its own average, took the slot.

---

## When you act

| Step | When | Prices used |
|------|------|-------------|
| Decide | After the last session of month T | Month-end data through T |
| Trade | Open of the first session of month T+1 | That open |
| Hold | Until the next open | No mid-month order |

If that open has passed, wait for the next month-end. Do not buy later in the month.

---

## The market gate

Average the last 12 month-end closes of NIFTYBEES, from T−11 through T.

**On** when the month-T close is at or above that average. **Off** otherwise. Sell everything at the next open and stay in cash. The trailing year does not have to be positive. A loss in the account does not turn the book off. NIFTYBEES is never a holding.

November 2026 closed at **294.07**. The average is **275.01**. The gate is on. It stays on for the January open only if the December close is at or above **273.17**.

---

## The five names

When the gate is on:

1. Drop anything under ₹20, and anything outside the top 200 by median monthly volume over T−11 through T.
2. Drop a name if any one monthly return in the last 13 months is above +150% or below −75%.
3. Rank the rest by `Close(end of T−1) / Close(end of T−13) − 1`. For a November decision that is October this year over October last year, minus one.
4. Walk down that rank. Keep a name only if its month-T close is at or above the average of its own last **10** month-end closes.
5. Stop at five names. Use fewer only if fewer pass and have a positive open at T+1. If none do, stay in cash.

In this sample the gate-on months always still had five names. The filter changed who they were. It did not leave a slot empty.

---

## The weights

Raw share = the name’s positive 12-month rank divided by the sum of the five ranks. A negative rank counts as zero and that name is not bought.

Cut any raw share above **40%** back to 40%. Give the amount you cut to the names still under 40%, in proportion to their raw shares. Repeat until nothing is above 40%.

At the next open, equity is cash plus the open-price value of the shares you hold. Target shares = weight × equity ÷ open, rounded down. Sell names that left. Resize names that stayed. Buy names that joined. The tested fill is the open.

November 2026 happens to match the strength-weighted list, because all five leaders were still above their own averages.

| Name | Rank | Own 10-month average | November close | Weight | On ₹20 lakh |
|------|-----:|---------------------:|---------------:|-------:|------------:|
| CUPID | +595% | 211.66 | 366.35 | 40.0% | ₹8.00 lakh |
| AEROFLEX | +187% | 415.42 | 468.95 | 17.1% | ₹3.42 lakh |
| SBC | +177% | 45.38 | 68.27 | 16.1% | ₹3.22 lakh |
| LAURUSLABS | +152% | 1,662.55 | 2,460.00 | 13.9% | ₹2.78 lakh |
| RATNAVEER | +141% | 237.21 | 404.55 | 12.9% | ₹2.58 lakh |

Check the November NIFTYBEES close against 294.07 before using this. A different print means a different list.

There is no stop. A name is sold at the next open when it falls out of these five, or when the market gate turns off.

---

## Result

A fresh ₹1 at the start of each window. Strength-weighted is the same book without the stock’s own 10-month average.

| Window | This book | Decline | Strength-weighted | Its decline |
|--------|----------:|--------:|------------------:|------------:|
| 2006–2010 | 53.6% a year | −44.1% | 53.0% | −42.4% |
| 2011–2015 | 31.1% | −15.6% | 30.0% | −15.6% |
| 2016–2019 | 42.1% | −30.7% | 37.9% | −34.5% |
| 2020–2022 | 47.1% | −16.3% | 44.5% | −24.5% |
| 2023–2026 | 25.9% | −23.4% | 26.4% | −21.8% |
| **Full** | **38.7%** | **−44.1%** | **37.2%** | **−42.4%** |

The full-sample multiple is **841×**. The 2020–2026 window, kept as one stretch, is **34.2%** a year with a **−27.1%** decline. The strength-weighted book over that same stretch is 33.5% with a −38.4% decline. The most recent window, 2023–2026, is the one place this book is behind: 25.9% against 26.4%, and a slightly deeper decline.

₹20 lakh left alone from 1 March 2006 is **₹168.1 crore** at the 1 November 2026 mark. The strength-weighted account on the same deposit is ₹135.2 crore.

Monte Carlo, 10,000 paths, 12-month blocks, seed 7. The historical **841×** is the median. A bad path finishes at **61×** and falls **59%**. About **23%** of paths fall further than 50%.

The comparison that kept this rule and dropped the others is `research/reports/average_only_confirmed_strength.md`.

---

## Limits

The deepest full-sample decline is **−44%**, a little worse than the strength-weighted book’s −42%, and it sits in 2006–2010. The improvement in the decline shows up from 2016 on, and it is large in 2020–2022. It is not there in 2023–2026.

The panel still has no delistings. Skipping a leader that has broken its own average removes some of those names. It does not put a dead stock back into the data. The 39% a year remains an upper bound.

Removing 2017’s gains and leaving the clock unchanged leaves **30.5%** a year. 2017 itself was +207% on the December-to-December marks.
