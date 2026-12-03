# Walk-forward and Monte Carlo — average-only five-stock book

**Rule under test:** After the month closes, invest only if the NIFTYBEES close is at or above its 12-month average. Hold the top five names in the liquid 200, ranked by 12-month momentum that skips the month just closed. Equal weight. Fill at the next month’s open. Charge 25 bps a side on the fraction of the list that changes. Cash earns nothing.

**Sample:** 248 monthly returns. First entry 1 March 2006. Last entry 1 October 2026, marked at the 1 November 2026 open. The November 2026 signal is not in this test.

**Machine-readable result:** `research/reports/average_only_walkforward_montecarlo.json`. Execution rules: `strategies/average_only_top5_trade_rules.md`.

The rule was not changed inside any window, and it was not changed to improve a Monte Carlo percentile. Both tests use the one return series the trade rules describe.

---

## What the two tests ask

They ask different questions.

The walk-forward asks whether the frozen rule made money in each era when an account is started from ₹1 at the beginning of that era. A full-sample compound can be carried by 2006–07 and 2017. Restarting the account throws that carry away.

The Monte Carlo asks how much the ending wealth and the deepest decline depend on the order of these 248 months. It redraws the same months. It does not invent a future in which the leaders stop leading, and it does not put delisted stocks back into the panel.

Neither test chooses the rule. The average-only gate was kept because it beat the stricter gate (average and a positive trailing year) on the training years, the middle years, and the later years of this same panel. These windows are a stability check of a rule that has already seen the sample.

---

## The monthly return

Each row is one decision.

At month-end index `i`:

1. The gate is on when the NIFTYBEES close is at least the mean of closes `i−11` through `i`.
2. If it is on, the liquid 200 are the names with price at least ₹20 and the highest median volume over those same 12 months. NIFTYBEES itself is not eligible.
3. A name is dropped if any monthly return in the 13 months ending at `i` is above +150% or below −75%.
4. Momentum is `close[i−1] / close[i−13] − 1`. The top five with a positive open at `i+1` are the book.
5. The month’s gross return is the equal-weight open-to-open change from `i+1` to `i+2`.
6. Cost is 25 bps when entering from cash or exiting to cash. If the book was already invested, cost is 50 bps times `1 − (names kept) / (names held)`.

If the gate is off, the month earns −25 bps when a book is being sold, and zero when the account was already in cash. Fewer than five usable names are held at equal weight across the whole account. The loop starts at `i = 16`, so the first fill is March 2006.

The benchmark on the same row is the NIFTYBEES open-to-open change, with no cost. It is a price series. Dividends are not in either number.

The full series compounds to **260.12×**. The annualized rate over the span used below is **31.02%**. The deepest decline is **−42.12%**. The account was invested in 191 of the 248 months.

---

## Walk-forward

### Design

Five windows. They share borders and do not overlap. Equity is reset to 1 on the first entry date inside the window. The names, the average length, and the cost are the same in every window. Nothing is estimated on a training slice and then applied forward. There is no parameter to estimate.

| Window | Entries | First entry | Last entry |
|--------|--------:|-------------|------------|
| 2006–2010 | 58 | 1 Mar 2006 | 1 Dec 2010 |
| 2011–2015 | 60 | 1 Jan 2011 | 1 Dec 2015 |
| 2016–2019 | 48 | 1 Jan 2016 | 1 Dec 2019 |
| 2020–2022 | 36 | 1 Jan 2020 | 1 Dec 2022 |
| 2023–2026 | 46 | 1 Jan 2023 | 1 Oct 2026 |

A separate path keeps 2006–2010 out and compounds the remaining 190 months as one account. That path is the continuous record from 2011. It is not five restarted accounts multiplied together. The restarted figures and this held-out path answer different questions: the first shows each era alone, the second shows whether the years after 2010 still compound when they are joined.

### How the annualized rate is computed

Inside a window, wealth is the product of `1 + monthly return`. The number of years is the number of days from the first entry date in the window to the last entry date, divided by 365.25. The annualized rate is `wealth ^ (1 / years) − 1`.

The last month’s return is inside the product, and the clock stops on that month’s entry date rather than on its exit a month later. Over the full sample that shortens the clock by about one month in twenty years, and it lifts the reported rate by a fraction of a point. The ₹20 lakh account in the companion note uses the exit date of the last month and reports **30.9%**. Both use the same monthly returns. The difference is the clock.

The decline is the lowest value of `wealth / running peak − 1` inside the window. A window that starts at 1 cannot inherit an earlier peak.

### Result

| Window | Book, per year | Book, ending multiple | Book decline | Nifty, per year | Nifty decline |
|--------|---------------:|----------------------:|-------------:|----------------:|--------------:|
| 2006–2010 | 39.04% | 4.79× | −42.12% | 15.67% | −56.24% |
| 2011–2015 | 25.49% | 3.05× | −15.62% | 5.35% | −19.42% |
| 2016–2019 | 30.54% | 2.84× | −34.09% | 12.90% | −11.35% |
| 2020–2022 | 40.94% | 2.72× | −23.09% | 16.44% | −27.81% |
| 2023–2026 | 24.95% | 2.30× | −23.34% | 7.65% | −13.10% |

All five restarted accounts finished above 1, and all five annualized faster than the ETF over the same months. The weakest window is 2023–2026, at 24.95% a year and 2.30×. The deepest restarted decline is the 2006–2010 window, −42.12%, which is the full-sample decline. That loss sits entirely inside the first window. Later windows do not re-experience it.

Two windows fell harder than the ETF. From 2016 through 2019 the book fell 34.09% while the ETF fell 11.35%. From 2023 through October 2026 the book fell 23.34% while the ETF fell 13.10%. In both, the book still compounded faster. Beating the ETF on the way down was not the claim of this test. Beating it on the compound was.

Holding out 2006–2010 and compounding from January 2011 gives **54.31×**, **28.87%** a year, and a decline of **−36.90%** over 190 months. The full-sample 31% does not require the first window. Removing that window costs about two points a year and leaves the decline in the same region, because 2016–2019 contains a 34% fall of its own.

### What a pass looks like here

The pre-declared reading, written before looking at a new cut of this series, is:

- Every restarted window finishes above 1.
- Every restarted window annualizes above the ETF on the same months.
- The path that starts in 2011 stays above 20% a year. It did, at 28.87%.

There is no pass condition on drawdown versus the ETF. The two windows that fell harder than the ETF are reported as they are. A test that required a shallower decline than the ETF in every window would fail on 2016–2019 and on 2023–2026.

---

## Monte Carlo

### Design

The input is the same 248 monthly returns, in their historical order. One path is one new order of those returns, of the same length. Ten thousand paths. Seed 7, NumPy’s Generator.

Two redraws are stored.

**Block redraw, the primary one.** Months are taken in blocks of 12, so a year stays in its own order. The number of blocks is `ceil(248 / 12) = 21`, which is 252 months. The last four are dropped. Each block begins at a month drawn uniformly from the 248, with replacement. The block then takes the next 12 months, wrapping from the last month of the sample back to the first when a start falls near the end. Wrapping can place a 2008 month next to a 2026 month at the seam of a block. Inside the block, the historical sequence is kept. The block length was taken from the existing validation for the base-and-thrust book (`BLOCK = 12` in `scripts/validate_base_and_thrust.py`). It was not chosen by scanning lengths for this strategy.

**Independent redraw, the check.** Each of the 248 slots draws one historical month with replacement, ignoring neighbours. A crash month is no longer followed by the next crash month. This uses the next draws from the same generator, after the block starts have been drawn, so the two clouds are not the same random numbers.

For each path, wealth starts at 1 and multiplies by `1 + return` each month. The decline is the lowest `wealth / running peak − 1` on that path. The reported percentiles are the 5th, 50th, and 95th of the 10,000 ending wealth numbers, and the 50th and 5th of the 10,000 declines. Because declines are negative, the 5th percentile is the worse one.

The historical ending multiple is then located in that cloud. The stored percentile is the share of paths whose ending multiple is less than or equal to the historical 260.12×.

### Why a block of a year

The strategy is off for runs of months, and the large gains also arrive in runs. Drawing one month at a time breaks those runs and makes the path smoother than the strategy has actually been. Keeping twelve months together leaves a bad year bad. Shuffling the years asks whether one particular sequence of years is what produced the result.

### Result, one rupee compounded

| | 5th percentile | Median | 95th percentile | Historical |
|--|---------------:|-------:|----------------:|-----------:|
| Ending multiple, 12-month blocks | 21.13× | 257.79× | 3,787.78× | 260.12× |
| Deepest decline, 12-month blocks | −61.99% | −44.25% | | −42.12% |
| Ending multiple, months drawn alone | 28.06× | 257.63× | 2,430.24× | 260.12× |
| Deepest decline, months drawn alone | −61.72% | −41.94% | | −42.12% |

On the block redraw:

- 9,999 of 10,000 paths finished above 1. One path finished at or below 1.
- 29.49% of paths fell further than 50% at some point.
- The historical 260× sits at the 50.3rd percentile of ending wealth. The order of the months did not give the historical account a lucky ending. It ended where a typical reshuffle of its own months ends.
- The historical −42% decline is a little shallower than the median path’s −44%. It is not a mild path. The bad tenth of the way, the 5th percentile, is a 62% decline.

Drawing months alone moves the same conclusions by a small amount. The median ending multiple is 258× either way. The bad decline is −62% either way. The independent redraw has a thinner right tail (2,430× at the 95th percentile against 3,788×) because it cannot stack several strong years that the block redraw sometimes keeps intact. The share of paths that fall more than 50% drops from 29.49% to 23.46%, which is what breaking up the crash runs should do. The finding does not depend on the block.

### Result, ₹1 lakh added each month

This uses the block redraw only. The account starts at zero. Each month it adds ₹1,00,000 and then earns that path’s return for the month. Across 248 months the cash put in is ₹2.48 crore on every path. Only the order of the returns changes.

| | 5th percentile | Median | 95th percentile | Historical |
|--|---------------:|-------:|----------------:|-----------:|
| Value at 1 Nov 2026 | ₹15.90 cr | ₹127.00 cr | ₹1,313.60 cr | ₹96.34 cr |
| Deepest decline | −57.97% | −41.82% | | −36.74% |

The historical account is at the 42.0th percentile of ending value. A typical reshuffle of these months finishes higher, at ₹127 crore. The actual order was slightly unfavourable for a contribution account, because a contribution account makes more rupees from a large year when that year arrives after the balance is already large. The historical path was not helped by having 2017 and 2023 where they fell.

Two of the 10,000 paths finished below the ₹2.48 crore that had been paid in. The other 9,998 finished above it. The median decline along the way is −42%, and the 5th percentile decline is −58%. The historical contribution account’s −37% decline is shallower than the median of the reshuffles.

The right tail, ₹1,314 crore at the 95th percentile, is what happens when several of the best years land next to each other late in the contribution schedule. It is a property of compounding this particular set of months. It is not a forecast.

### What the Monte Carlo cannot say

A path can only contain months that already happened. The +240% year is in the deck every time, somewhere. So is the −42% year. The cloud is wide because the order changes how those years stack, not because the test has considered a world without them.

That is why almost every path finishes above the starting wealth, and why almost every contribution path finishes above the cash put in. Over 248 months, a set of months whose average is about +2.6% when flat months are included will compound upward in nearly every order. The test confirms that the result is in the months themselves. It does not confirm that the next 248 months will look like these.

The useful spread is the decline. Half the block paths fall at least 44%. About three in ten fall more than 50%. One in twenty falls about 62%. An account sized so that a 42% decline is the worst imagined case is sized inside the historical path, and inside the left half of this cloud.

---

## Reading the two tests together

The restarted windows say the rule paid in 2006–2010, in 2011–2015, in 2016–2019, in 2020–2022, and in 2023–2026, and that dropping the first window leaves 29% a year. The compound is not one era.

The Monte Carlo says the historical ending multiple is the ordinary one for this set of months, and that the ordinary decline is a bit worse than the decline that happened. The surprise in the cloud is not a small ending. The surprise is a 60% decline, and it shows up often enough to plan for.

Together they do not raise the 31% figure. They locate it. It survives being cut into eras. It sits in the middle of its own reshuffles. It still depends on this panel containing the years it contains, and on the names that led those years still being in the data.

---

## Limits that apply to both tests

**The rule saw this sample before the test was frozen.** The comparison that dropped the positive-year clause used the same three eras the trade rules quote (through 2015, 2016–2019, and 2020 onward). The walk-forward windows are a finer cut of that same history. They are not an untouched selection.

**No delistings.** Every symbol present in 2008 is still present in 2024. A liquid leader that later died cannot appear in a later month, and its absence raises the historical months that the Monte Carlo then redraws. Both tests inherit that upper bound. Redrawing the months does not repair it.

**Costs are the membership charge only.** Resizing a name that stays on the list is free in the return series. A name inside the liquid 200 can still cost more than 25 bps to enter. A worse fill changes the months, and these tests would then be tests of a different series.

**The benchmark is the price ETF.** NIFTYBEES dividends are in neither the book nor the comparison.

**One clock convention.** Rates in the JSON use the entry-date span described above. A clock that runs to the last exit date prints about 30.9% on the full sample instead of 31.0%.

---

## Reproduce

The JSON was written by one pass over `data/cache/full_universe_monthly.parquet` with the rule above. Walk-forward slices are `loc` on the entry date. The Monte Carlo is 10,000 paths, block length 12, `numpy.random.default_rng(7)`, block draws first, independent draws from the same generator immediately after. The contribution paths reuse the block matrix. Ending wealth is a cumulative product. The decline is the minimum of wealth over its running peak, minus one.

```bash
PYTHONPATH=src python -c "import json; print(json.load(open('research/reports/average_only_walkforward_montecarlo.json'))['monte_carlo']['block'])"
```

Re-running the pass with that seed reproduces the percentiles in this note. Changing the seed moves the cloud. It should not move the historical column, and it should not move the conclusions in the last section unless the new cloud puts the historical multiple in the tail or puts a 50% decline into only a thin slice of paths.
