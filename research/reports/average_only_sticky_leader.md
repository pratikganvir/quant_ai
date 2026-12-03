# Sticky leader — why a name is allowed to stay

**Parent book, not modified:** uncapped confirmed strength, `strategies/average_only_uncapped_confirmed_trade_rules.md`. That book rebuilds five names every month from the rank, keeps only names above their own 10-month average, and does not cut a weight back to 40%.

**This book:** `strategies/average_only_sticky_leader_trade_rules.md`. A name already held stays while it remains eligible, even after it leaves the top five. A freed slot is filled from the rank.

**Numbers:** `research/reports/average_only_sticky_leader.json`.

---

## The bar

One change from the uncapped book. Higher annualized return through 2015, in 2016–2019, in 2020–2026, and on the full sample. The 2020–2026 decline could not be more than five points worse than −27.1%.

| Name | The one change |
|------|----------------|
| Sticky | Keep a current holding that is still above its own 10-month average. Fill only the open slots |
| Prior average | The stock’s close has to beat the average of the previous 10 months, with the current month left out of that average |
| Two months | The stock has to be above its own 10-month average this month and last month |
| Drop the fifth | After the confirmed five are chosen, drop the lowest rank and use the other four |
| Distance weights | Same five names, but the weight is how far the close sits above its own average, not the 12-month rank |

The control matches the uncapped result: **1,168.8×**, **40.94%** a year, full-sample decline **−44.1%**, 2020–2026 decline **−27.05%**.

---

## What each change did

| Variant | Full | Through 2015 | 2016–2019 | 2020–2026 | 2020–2026 decline | 2023–2026 | Verdict |
|---------|-----:|-------------:|----------:|----------:|------------------:|----------:|---------|
| Uncapped | 40.94% | 43.96% | 43.48% | 36.44% | −27.1% | 26.8% | Control |
| Sticky | 44.96% | 45.73% | 45.53% | 44.86% | −25.3% | 37.7% | Kept |
| Prior average | 40.89% | 43.81% | 43.25% | 36.64% | −29.2% | 27.5% | Dropped |
| Two months | 40.84% | 44.58% | 41.87% | 36.21% | −27.1% | 26.8% | Dropped |
| Drop the fifth | 41.35% | 47.46% | 43.91% | 32.72% | −27.2% | 29.3% | Dropped |
| Distance weights | 33.98% | 40.44% | 27.48% | 29.77% | −32.0% | 25.6% | Dropped |

Sticky is the only change that cleared every window in the bar. The 2020–2026 rate is 8.4 points higher, and that decline is 1.8 points shallower. 2023–2026 is 37.7% against 26.8%.

The other four do not clear the middle or the full sample. Dropping the fifth name raises the early years and 2023–2026, then cuts 2020–2022 by about 13 points. Weighting by the distance above the stock’s own average drops the middle window from 43% to 27%.

---

## The kept book

| Window | Sticky | Decline | Uncapped | Decline |
|--------|-------:|--------:|---------:|--------:|
| 2006–2010 | 56.89% | −45.95% | 59.66% | −44.13% |
| 2011–2015 | 36.58% | −12.82% | 31.07% | −15.58% |
| 2016–2019 | 45.53% | −28.42% | 43.48% | −30.38% |
| 2020–2022 | 56.23% | −16.14% | 51.30% | −16.26% |
| 2023–2026 | 37.74% | −25.25% | 26.78% | −23.38% |

2006–2010 is behind, on both the compound and the decline. The bar used the years through 2015 as one stretch, and that stretch is ahead, 45.73% against 43.96%, because 2011–2015 is 36.58% against 31.07%. The full-sample decline is the 2006–2010 decline, **−45.95%**, against **−44.13%** for the uncapped book.

Of the months a name was held, **28.9%** were months in which that name was no longer in the new top five. The long holds are measured in years: CGPOWER 26 months, AJANTPHARM 24, VEDL 22. A held name still has to pass the liquid screen and the bad-print screen every month. The sticky rule does not waive those.

With 2017 set to a zero return, the rate is **37.33%**.

Monte Carlo, 10,000 paths, blocks of 12, seed 7. The historical **2,085.66×** is the 49.8th percentile. The 5th percentile finishes at **132.63×** and falls **59.01%**. **24.1%** of paths fall further than 50%.

---

## How to read it

The uncapped book’s edge was letting the strongest rank take a large weight. This book adds the other half of that idea: do not sell the name the month a hotter rank appears, if its own average has not broken. The weight still follows the rank, so a name that has faded to a small rank gets a small share. What stays large is a leader that is no longer first and is still far ahead of a flat market.

That is also why the upper bound is looser than on the uncapped book. The names held the longest are the ones a panel with no delistings is most sure to contain. The 45% a year includes them.
