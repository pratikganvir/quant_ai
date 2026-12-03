# Strength-weighted average only

**Status:** A separate book. The equal-weight average-only rules are unchanged. This version uses the same gate and the same five names, and sizes them by how strong the 12-month rank is.

**Sample:** NSE monthly bars, March 2006–November 2026. First fill 1 March 2006. Last completed entry 1 October 2026. The November 2026 signal is live and is not in the returns.

**Book:** The same five liquid stocks, or cash. No short. No margin. Delivery only. The strongest name can be up to 40% of the account. The others share the rest.

---

## What changes

The equal-weight book gives each of the five names 20%. This book gives more of the account to the name with the larger 12-month rank, because that is where the equal-weight book’s gains were concentrated.

Everything else is the equal-weight rule. Same month-end decision. Same NIFTYBEES average. Same liquid 200, same ₹20 screen, same bad-print screen, same 12-month rank that skips the month just closed, same next-open fill, same absence of a stop. Those steps are written out in `strategies/average_only_top5_trade_rules.md`. This note states them only far enough to trade this book without flipping back and forth.

---

## Gate

After month T closes, average the last 12 month-end closes of NIFTYBEES, from T−11 through T.

**On** when the month-T close is at or above that average. **Off** otherwise. The trailing year does not have to be positive. A loss in the account does not turn the book off.

If the gate is off, sell everything at the next open and stay in cash.

---

## The five names

When the gate is on:

1. Drop NIFTYBEES, anything under ₹20, and anything outside the top 200 by median monthly volume over T−11 through T.
2. Drop a name if any one monthly return in the last 13 months is above +150% or below −75%.
3. Rank the rest by `Close(end of T−1) / Close(end of T−13) − 1`.
4. Take the top five that have a positive open at T+1. If fewer than five do, use those. If none do, stay in cash.

---

## Weights

Write down each name’s 12-month rank from the step above. A negative rank counts as zero. If every rank is zero, split the account equally.

Otherwise the raw share is that rank divided by the sum of the five ranks. Then apply the cap:

1. Any raw share above **40%** is cut to 40%.
2. The amount you cut is handed to the names that are still under 40%, in proportion to their raw shares.
3. Repeat until no name is above 40%.

A name whose rank is zero is not bought. The others share the whole account, still subject to the 40% cap.

Round shares down. Leftover rupees stay as cash.

On the morning of T+1, trade the difference between last month’s weights and these weights. A name that stays on the list is resized. A name that leaves is sold. A name that joins is bought.

---

## A month, worked

Signal month: **November 2026**. Fill: the first session of December, at the open. That open is not in the completed result. The account was in cash through November, because the October close was under the average, so December is a fresh entry.

NIFTYBEES closed November at **294.07**. The 12-month average is **275.01**. The gate is on. The five names and their ranks through October 2026:

| Name | 12-month rank | Raw share | Weight after the 40% cap | Per ₹20 lakh |
|------|--------------:|----------:|-------------------------:|-------------:|
| CUPID | +595% | 47.6% | **40.0%** | ₹8.00 lakh |
| AEROFLEX | +187% | 14.9% | **17.1%** | ₹3.42 lakh |
| SBC | +177% | 14.1% | **16.1%** | ₹3.22 lakh |
| LAURUSLABS | +152% | 12.2% | **13.9%** | ₹2.78 lakh |
| RATNAVEER | +141% | 11.3% | **12.9%** | ₹2.58 lakh |

CUPID’s raw share is 47.6%, so 7.6 points are taken off it and spread across the other four in proportion to their ranks. The tested cost of a fresh entry is 25 bps, ₹5,000 on ₹20 lakh.

The gate for January is the same number as the equal-weight book. The December close has to be at or above **273.17**. At or below 273.16, sell all five at the first January open.

Check the November NIFTYBEES close against 294.07 before using this list. If the close does not match, the average, the rank, and the weights will not match either.

---

## Costs already in the result

**25 bps** on each side, charged on the weight that actually moves.

Add up the absolute change in every name’s weight. That sum counts a sale and a buy separately, so divide by two and you have the share of the account that was turned over. The charge is that share times 50 bps, which is the same as the absolute-change sum times 25 bps.

| Event | Charge |
|-------|--------|
| Enter from cash | 25 bps |
| Exit to cash | 25 bps |
| Same five names, weights unchanged | Nothing |
| Weights move, names stay | 25 bps times the absolute weight change, summed |

The equal-weight result does not charge a resize when the same names stay. This result does, because the weights move every month even when the five names do not. Doubling the charge to 50 bps a side leaves the full sample at **34.8%** a year and the 2020–2026 window at **31.1%**.

---

## Result

Same cost formula on this book and on the equal-weight control. A fresh ₹1 at the start of each window.

| Window | This book | Decline | Equal weight | Equal-weight decline |
|--------|----------:|--------:|-------------:|---------------------:|
| 2006–2010 | 53.0% a year | −42% | 39.0% | −42% |
| 2011–2015 | 30.0% | −16% | 25.5% | −16% |
| 2016–2019 | 37.9% | −34% | 30.5% | −34% |
| 2020–2022 | 44.5% | −25% | 40.9% | −23% |
| 2023–2026 | 26.4% | −22% | 25.0% | −23% |
| **Full** | **37.2%** | **−42%** | **31.0%** | **−42%** |

The full-sample ending multiple is **676×**, against **260×** for equal weight. The deepest decline is the same 2008 fall, **−42%**.

Cut the other way, one continuous account:

| Slice | This book | Decline | Equal weight |
|-------|----------:|--------:|-------------:|
| Through 2015 | 40.4% | | 31.7% |
| 2016–2019 | 37.9% | −34% | 30.6% |
| 2020–Nov 2026 | 33.5% | −38% | 31.3% |

The extra return is smaller in the later years than in 2006–2010. It is still positive in every window above. Setting 2017’s monthly returns to zero, and leaving the clock as it is, leaves **29.2%** a year. 2017 itself was **+249%**.

Monte Carlo, 10,000 paths, the historical months redrawn in 12-month blocks, seed 7. The historical **676×** is the median. A bad path, the 5th percentile, finishes at **47×** and falls **61%**. The median path falls **43%**. About **27%** of paths fall further than 50%. Every path finished above the start. That only says these months compound in almost any order.

₹20 lakh left alone from 1 March 2006 is **₹135.2 crore** at the 1 November 2026 mark. The equal-weight book on the same deposit is ₹52.0 crore. The decline on the way is still the 2008 fall of 42%.

The cap binds in **33** of the **191** invested months. The largest weight averages **30%**, so the book is not a standing 40% bet on one name. The cap is there for the months when one rank dwarfs the other four, as it does with CUPID in the live list.

---

## What was tried and not used

Each of these is one change from equal weight. A change was kept only if the annualized return was higher through 2015, in 2016–2019, in 2020–2026, and on the full sample, and the 2020–2026 decline was not more than five points worse. Strength weighting is the one that passed. The search is written up in `research/reports/average_only_strength_weight.md`.

| Change | Why it is not this book |
|--------|-------------------------|
| Three names instead of five | Later window 27% against 31% for equal weight, and a −51% decline |
| Keep a winner while it stays in the top 15 and above its own 10-month average | Full sample 32%, later window a hair under equal weight |
| Require the last six months to be positive as well | The middle window and the later window both came in under equal weight |
| Rank by the stock’s 12-month result minus the Nifty’s | Subtracting the same Nifty number from every stock does not change the order |

---

## Limits

This book puts more money on the most extreme leader. The monthly panel has no delistings, and a leader that later died is exactly the name that would have been given the large weight. The gap between 37% and 31% is the upper bound on a noisier version of the same bias. The equal-weight book carries the bias too. This one leans into it.

The 2006–2010 window is 53% a year against 39% for equal weight. From 2023 the gap is about one point, 26% against 25%. Use the later windows when you size the account, and the full-sample 37% only with that in mind.

The account still falls hard. 2008 was **−42%**. 2019 was **−13%**. 2022 was **−18%**. 2026 through the October entry was **−22%**. There is no stop.

---

## Files

| File | What it is |
|------|------------|
| `strategies/average_only_top5_trade_rules.md` | The equal-weight book this one is built on. Not modified by this rule |
| `research/reports/average_only_strength_weight.md` | The comparison that kept this weighting and dropped the others |
| `research/reports/average_only_strength_weight.json` | Full-sample, five windows, the 50 bps rerun, and the 10,000 paths |
| `strategies/average_only_strength_weight_execution.md` | Month-end checklist, weights, and the orders to place at the next open |
| `research/reports/average_only_strength_weight_walkforward_montecarlo.md` | The restarted windows and both redraws, written out |
| `research/reports/average_only_strength_weight_walkforward_montecarlo.json` | Those windows, the block redraw, the independent redraw, and the ₹1 lakh paths |
