# Uncapped confirmed strength

**Status:** A separate book. The equal-weight files, the strength-weighted files, and the confirmed-strength files are unchanged.

**Sample:** NSE monthly bars, March 2006–November 2026. First fill 1 March 2006. Last completed entry 1 October 2026. The November 2026 signal is not in the returns.

**Book:** Up to five liquid stocks, or cash. No short. No margin. Delivery only. A name must sit above its own 10-month average. Its share of the account is its 12-month rank divided by the sum of the five ranks. There is no 40% ceiling.

---

## What changes

Confirmed strength uses this same list and then cuts any share above 40% back to 40%. This book does not cut it. If one rank is half of the five ranks added together, that name is half the account.

The rest of the rule is confirmed strength. Same Nifty ETF gate. Same liquid 200, same ₹20 screen, same bad-print screen, same 12-month rank that skips the month just closed, same requirement that the stock’s own close is at or above its own 10-month average, same next-open fill, same absence of a stop.

---

## The gate

After month T closes, average the last 12 month-end closes of NIFTYBEES.

**On** when the close is at or above that average. **Off** otherwise: sell everything at the next open and stay in cash. The trailing year does not have to be positive. A loss in the account does not turn the book off.

November 2026 closed at **294.07**. The average is **275.01**. The gate is on. It stays on for January only if the December close is at or above **273.17**.

---

## The list and the weights

When the gate is on, walk the 12-month rank. Keep a name only if its month-T close is at or above the average of its own last 10 month-end closes. Take the first five. A name under ₹20, outside the liquid 200, or with a single month beyond +150% or −75% in the last 13 months is already gone before the rank.

Weight = that name’s positive rank / the sum of the five positive ranks. A negative rank is not bought. Round shares down at the next open. Sell what left, resize what stayed, buy what joined.

November 2026, for the December open. All five leaders are above their own averages, so the list matches confirmed strength. The weights do not, because CUPID is no longer cut back from 47.6% to 40%.

| Name | Rank | Own 10-month average | November close | Weight | On ₹20 lakh |
|------|-----:|---------------------:|---------------:|-------:|------------:|
| CUPID | +595% | 211.66 | 366.35 | 47.6% | ₹9.52 lakh |
| AEROFLEX | +187% | 415.42 | 468.95 | 14.9% | ₹2.98 lakh |
| SBC | +177% | 45.38 | 68.27 | 14.1% | ₹2.82 lakh |
| LAURUSLABS | +152% | 1,662.55 | 2,460.00 | 12.2% | ₹2.44 lakh |
| RATNAVEER | +141% | 237.21 | 404.55 | 11.3% | ₹2.26 lakh |

The largest weight averages **33%** and the median month is **29%**. It was above 50% in **15** of the 191 invested months, and above 60% in **11**. Most months are not a one-stock account. The months that are, are the ones this rule refuses to trim.

Check the November NIFTYBEES close against 294.07 before using the list.

---

## Result

A fresh ₹1 in each window. Confirmed strength is the same book with the 40% ceiling.

| Window | This book | Decline | Confirmed strength | Its decline |
|--------|----------:|--------:|-------------------:|------------:|
| 2006–2010 | 59.7% a year | −44.1% | 53.6% | −44.1% |
| 2011–2015 | 31.1% | −15.6% | 31.1% | −15.6% |
| 2016–2019 | 43.5% | −30.4% | 42.1% | −30.7% |
| 2020–2022 | 51.3% | −16.3% | 47.1% | −16.3% |
| 2023–2026 | 26.8% | −23.4% | 25.9% | −23.4% |
| **Full** | **40.9%** | **−44.1%** | **38.7%** | **−44.1%** |

The full-sample multiple is **1,169×**. The 2020–2026 stretch is **36.4%** a year with the same **−27.1%** decline as confirmed strength. The declines did not get deeper. The extra return is the part of a leader that the ceiling used to shave off.

₹20 lakh from 1 March 2006 is **₹233.8 crore** at the 1 November 2026 mark. Confirmed strength on the same deposit is ₹168.1 crore.

Monte Carlo, 10,000 paths, 12-month blocks, seed 7. The historical **1,169×** is the median. A bad path finishes at **75×** and falls **59%**. About **23%** of paths fall further than 50%.

Setting 2017’s monthly returns to zero leaves **32.6%** a year. The search that kept this rule is `research/reports/average_only_uncapped_confirmed.md`. The month-end orders are in `strategies/average_only_uncapped_confirmed_execution.md`.

---

## Limits

The extra two points a year come from letting one name go past 40%. That is the name most exposed to the panel having no delistings. The 41% is an upper bound, and it is a looser one than the capped book.

The deepest decline is still **44%**, in 2006–2010. 2023–2026 is **27%** a year, not 41%. Size from the later window and from a 40% decline.

There is no stop. A name above 60% of the account is sold only at the next month’s open, when it leaves the five or the gate turns off.
