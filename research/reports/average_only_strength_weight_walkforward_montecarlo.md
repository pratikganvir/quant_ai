# Walk-forward and Monte Carlo — strength-weighted average only

**Rule under test:** The average-only gate and the same five liquid names as the equal-weight book. Weights are proportional to the positive 12-month rank, and no name is above 40%. Cost is 25 bps times the sum of the absolute weight changes, so a resize is charged even when the five names stay.

**Sample:** 248 monthly returns. First entry 1 March 2006. Last entry 1 October 2026, marked at the 1 November 2026 open. The November 2026 signal is not in this test.

**Machine-readable result:** `research/reports/average_only_strength_weight_walkforward_montecarlo.json`. Execution rules: `strategies/average_only_strength_weight_trade_rules.md`. The equal-weight test is a different file and was not rewritten.

The weights are frozen. The 40% cap was not moved after these windows were seen. Nothing in a later window was used to pick the rule. The rule itself was the one change, out of four, that had already beaten equal weight on the through-2015, 2016–2019, and 2020–2026 slices of this same panel. These windows are a finer cut of that history, not an untouched selection.

---

## What the two tests ask

The walk-forward asks whether the frozen weights made money in each era when an account is started from ₹1 at the beginning of that era. The full-sample 37% can be carried by 2006 and 2017. Restarting the account throws that carry away.

The Monte Carlo asks how much the ending wealth and the deepest decline depend on the order of these 248 months. It redraws the same months. It does not invent a future in which the strongest name stops outrunning the other four, and it does not put delisted stocks back into the panel.

---

## The monthly return

The gate, the liquid 200, the bad-print screen, and the 12-month rank are the equal-weight book’s. The month’s gross return is the weighted open-to-open change of the five names. The weight is the name’s positive 12-month rank divided by the sum of the five, after the 40% cap has been applied and the excess spread over the names still under the cap.

The charge is 25 bps times the sum of absolute weight changes. Entering from cash is 25 bps. Leaving for cash is 25 bps. A month that keeps the same weights pays nothing.

The benchmark on the same row is the NIFTYBEES open-to-open change, with no cost.

The full series compounds to **675.98×**. The annualized rate on the entry-date clock is **37.24%**. The deepest decline is **−42.42%**. A clock that runs to the 1 November 2026 exit, used for the ₹20 lakh account, prints **37.06%**. The difference is the one month the entry-date clock leaves off the end.

---

## Walk-forward

### Design

Five windows. They share borders and do not overlap. Equity is reset to 1 on the first entry date inside the window. The cap, the rank, and the cost are the same in every window. There is no parameter estimated on a training slice.

| Window | Entries | First entry | Last entry |
|--------|--------:|-------------|------------|
| 2006–2010 | 58 | 1 Mar 2006 | 1 Dec 2010 |
| 2011–2015 | 60 | 1 Jan 2011 | 1 Dec 2015 |
| 2016–2019 | 48 | 1 Jan 2016 | 1 Dec 2019 |
| 2020–2022 | 36 | 1 Jan 2020 | 1 Dec 2022 |
| 2023–2026 | 46 | 1 Jan 2023 | 1 Oct 2026 |

A separate path keeps 2006–2010 out and compounds the remaining 190 months as one account. That is the continuous record from 2011, not five restarted accounts multiplied together.

The annualized rate is ending wealth raised to `1 / years`, minus 1. Years are the days from the first entry date in the window to the last, divided by 365.25. The last month’s return is in the product, and the clock stops on that month’s entry date. The decline is the lowest `wealth / running peak − 1` inside the window.

Equal weight in the table below is the same five names, charged with the same weight-change formula, restarted on the same dates.

### Result

| Window | Strength weight | Ending multiple | Decline | Equal weight | Nifty ETF |
|--------|----------------:|----------------:|--------:|-------------:|----------:|
| 2006–2010 | 52.95% | 7.54× | −42.42% | 39.04% | 15.67% |
| 2011–2015 | 29.98% | 3.63× | −15.58% | 25.49% | 5.35% |
| 2016–2019 | 37.88% | 3.52× | −34.45% | 30.57% | 12.90% |
| 2020–2022 | 44.47% | 2.92× | −24.53% | 40.94% | 16.44% |
| 2023–2026 | 26.38% | 2.40× | −21.80% | 24.95% | 7.65% |

All five restarted accounts finished above 1. All five annualized faster than equal weight, and all five annualized faster than the ETF.

The extra over equal weight shrinks as the window gets later: about 14 points a year in 2006–2010, 4.5 points in 2011–2015, 7.3 points in 2016–2019, 3.5 points in 2020–2022, and 1.4 points in 2023–2026.

Three windows fell harder than the ETF. 2016–2019 fell 34.45% against 11.35%. 2020–2022 fell 24.53% against 27.81% for the ETF, so that one was shallower. 2023–2026 fell 21.80% against 13.10%. 2006–2010 fell 42.42% against 56.24%, and 2011–2015 fell 15.58% against 19.42%. Beating the ETF on the way down was not a condition of this test.

Holding out 2006–2010 and compounding from January 2011 gives **89.70×**, **33.05%** a year, and a decline of **−38.38%** over 190 months. The full-sample 37% does not require the first window. Removing it costs about four points a year.

### What a pass looks like here

Read against the equal-weight book, which is the book this one is supposed to improve:

- Every restarted window finishes above 1.
- Every restarted window annualizes above equal weight.
- The path that starts in 2011 stays above the equal-weight full-sample rate of 31%. It did, at 33.05%.

There is no pass condition on drawdown versus the ETF. 2016–2019 and 2023–2026 failed that comparison, and they are reported as they are.

---

## Monte Carlo

### Design

The input is the 248 monthly returns of this book, in their historical order. One path is a new order of those returns, of the same length. Ten thousand paths. Seed 7, NumPy’s Generator.

**Block redraw, the primary one.** Months are taken in blocks of 12, so a year stays in its own order. Twenty-one blocks are drawn, 252 months, and the last four are dropped. Each block begins at a month drawn uniformly from the 248, with replacement, and wraps from the end of the sample back to the start. The block length is the same one used for the equal-weight book. It was not chosen by scanning lengths against this result.

**Independent redraw, the check.** Each of the 248 slots draws one historical month with replacement. This uses the next draws from the same generator, after the block starts have been drawn.

Wealth starts at 1. The decline is the lowest `wealth / running peak − 1` on that path. The 5th percentile of the decline is the worse one, because declines are negative.

### Result, one rupee compounded

| | 5th percentile | Median | 95th percentile | Historical |
|--|---------------:|-------:|----------------:|-----------:|
| Ending multiple, 12-month blocks | 46.55× | 671.03× | 10,972× | 675.98× |
| Deepest decline, 12-month blocks | −61.46% | −43.41% | | −42.42% |
| Ending multiple, months drawn alone | 65.45× | 666.27× | 7,238× | 675.98× |
| Deepest decline, months drawn alone | −59.64% | −40.64% | | −42.42% |

On the block redraw:

- All 10,000 paths finished above 1.
- 26.8% of paths fell further than 50% at some point.
- The historical 676× sits at the 50.2nd percentile of ending wealth. The order of the months did not give the historical account a lucky ending.
- The historical −42% decline is a little shallower than the median path’s −43%. The bad path, the 5th percentile, falls 61%.

Drawing months alone leaves the median ending multiple within 1% of the block median. The bad decline is −60% instead of −61%. The share of paths that fall more than 50% drops from 26.8% to 19.4%, because the crash runs are broken up. The finding does not depend on the block.

For comparison, the equal-weight book’s block redraw had a 5th-percentile ending multiple of 21× and a 5th-percentile decline of −62%. Strength weighting lifts the bad ending multiple. It does not lift the bad decline.

### Result, ₹1 lakh added each month

The block redraw only. The account starts at zero. Each month adds ₹1,00,000 and then earns that path’s return. Every path has ₹2.48 crore paid in. Only the order of the returns changes.

| | 5th percentile | Median | 95th percentile | Historical |
|--|---------------:|-------:|----------------:|-----------:|
| Value at 1 Nov 2026 | ₹28.66 cr | ₹286.08 cr | ₹3,453.96 cr | ₹173.22 cr |
| Deepest decline | −58.63% | −42.12% | | −38.29% |

The historical account is at the 36.8th percentile of ending value. A typical reshuffle finishes higher. The actual order was unfavourable for a contribution account, for the same reason as in the equal-weight test: a large year adds more rupees when it arrives after the balance is already large.

None of the 10,000 paths finished below the ₹2.48 crore that had been paid in. The median decline along the way is −42%, and the 5th percentile decline is −59%. The historical contribution account’s −38% decline is shallower than the median of the reshuffles.

The right tail is a property of stacking this particular set of months. It is not a forecast.

### What the Monte Carlo cannot say

A path can only contain months that already happened. The +249% year is in the deck every time. So is the −42% year. Almost every order compounds upward over 248 months because the average month is strongly positive. The test confirms that the result is in the months. It does not confirm that the next 248 months will look like these.

The useful spread is the decline. Half the block paths fall at least 43%. About one in four falls more than 50%. One in twenty falls about 61%.

---

## Reading the two tests together

The restarted windows say the weights paid in every era, and that they paid more than equal weight in every era, by a margin that is large before 2011 and about one point a year from 2023. Dropping 2006–2010 leaves 33% a year.

The Monte Carlo says the historical ending multiple is the ordinary one for this set of months, and that a 60% decline is inside the left tail of the same months. The equal-weight cloud’s bad ending was 21×. This cloud’s bad ending is 47×. The bad decline is the same size.

The panel still has no delistings. This book puts the largest weight on the most extreme leader, which is where that gap in the data bites hardest. Redrawing the months does not repair it. The 40% cap was chosen before this run and was not retuned to it.
