# Strength-weighted average only — why this version, and what was dropped

**Parent book:** equal-weight average only, `strategies/average_only_top5_trade_rules.md`. That file and its reports were not changed.

**This book:** `strategies/average_only_strength_weight_trade_rules.md`. Same gate, same five names, weights proportional to the 12-month rank, no name above 40%.

**Numbers:** `research/reports/average_only_strength_weight.json`.

The question was whether any one change to the equal-weight book raises the annualized return in the early years, the middle years, and the later years, without a meaningfully deeper decline in the later years. One change did.

---

## The bar, set before the results

A variant had to beat equal weight on all four of these, using the same cost on both:

- Through 2015
- 2016–2019
- 2020 through the October 2026 entry
- The full March 2006–October 2026 sample

And the 2020–2026 decline could not be more than five points worse than equal weight’s −36.9%.

The five variants, each one change:

| Name | The one change |
|------|----------------|
| Strength weight | Weight the same five by their positive 12-month rank. Cap a name at 40%. Spread any excess over the others in proportion to their ranks |
| Top three | Hold three names, still equal weight |
| Residual rank | Subtract the Nifty ETF’s own 12-month rank from every stock, then take the top five |
| Winner hold | Keep a name already held if it is still in the top 15 and its close is still at or above its own 10-month average. Fill empty slots from the top |
| Accelerating | Among the usual ranking, drop a name whose last six months are not positive |

The cost on every variant, including the equal-weight control, is 25 bps times the sum of the absolute weight changes. For equal weight that matches the old membership charge when five names replace five names. It also charges a resize when the number of names changes, which the published equal-weight report did not. Under this cost the control finishes at **260.3×** and **31.02%** a year. The published membership-cost figure is **260.1×** and **31.02%**. The comparison below uses the control, so both sides pay the same way.

---

## What each variant did

| Variant | Full | Through 2015 | 2016–2019 | 2020–2026 | 2020–2026 decline | Verdict |
|---------|-----:|-------------:|----------:|----------:|------------------:|---------|
| Equal weight | 31.0% | 31.7% | 30.6% | 31.3% | −36.9% | Control |
| Strength weight | 37.2% | 40.4% | 37.9% | 33.5% | −38.4% | Kept |
| Top three | 35.2% | 42.2% | 33.8% | 27.4% | −50.9% | Dropped |
| Winner hold | 32.4% | 33.0% | 34.5% | 31.2% | −33.4% | Dropped |
| Accelerating | 31.4% | 33.3% | 29.8% | 30.5% | −28.7% | Dropped |
| Residual rank | 31.0% | 31.7% | 30.6% | 31.3% | −36.9% | Not a test |

Strength weight is higher in every column that the bar cares about. The later decline is 1.5 points worse, inside the five-point allowance. The full-sample decline is −42.4% against −42.1%.

Top three raises the early years and then gives it back. The later window is 27.4% against 31.3% for equal weight, and the decline in that window is −51%. That is the failure the bar was written to catch.

Winner hold raises the full sample and the middle window, and its later decline is shallower. The later annualized return is 31.2% against 31.3%. It missed the bar by a hair. It is not a second strategy.

Requiring a positive six-month result as well lost the middle window and the later window.

Subtracting the Nifty rank from every stock subtracts a constant. The order of the stocks does not change, so the book is identical to equal weight. A residual that could change the order would have to come from a regression of each stock on the market. That was not this test, and it was not run afterwards.

---

## The kept book, by era

A fresh ₹1 at the start of each window. Equal weight in the same window is the published restarted figure.

| Window | Strength weight | Decline | Equal weight | Decline |
|--------|----------------:|--------:|-------------:|--------:|
| 2006–2010 | 52.95% | −42.42% | 39.04% | −42.12% |
| 2011–2015 | 29.98% | −15.58% | 25.49% | −15.62% |
| 2016–2019 | 37.88% | −34.45% | 30.54% | −34.09% |
| 2020–2022 | 44.47% | −24.53% | 40.94% | −23.09% |
| 2023–2026 | 26.38% | −21.80% | 24.95% | −23.34% |

Every window is ahead on the annualized return. The extra is about 14 points a year in 2006–2010, about 7 points in 2016–2019, about 3.5 points in 2020–2022, and about 1.4 points from 2023. The recent edge is real and it is small.

The full sample compounds to **675.98×**, **37.24%** a year, decline **−42.42%**. With every 2017 monthly return set to zero and the clock left unchanged, the rate is **29.16%**. The year 2017 was +249%. The result does not exist only because of that year, and the headline rate does use it.

At 50 bps a side the full sample is **34.77%** and the decline is **−43.15%**. The 2020–2026 window is **31.14%**, with a **−39.58%** decline.

The 40% cap is hit in 33 of 191 invested months. The average largest weight is 30.1%.

---

## Monte Carlo

Ten thousand paths. Block length 12 months. Seed 7. The historical months are redrawn. No new months are invented.

| | 5th percentile | Median | 95th percentile | Historical |
|--|---------------:|-------:|----------------:|-----------:|
| Ending multiple | 46.55× | 671.03× | 10,972× | 675.98× |
| Deepest decline | −61.46% | −43.41% | | −42.42% |

The historical ending multiple sits at the 50.2nd percentile. The order of the months is not what produced it. **26.8%** of paths fall further than 50%. All 10,000 paths finished above 1, which means this set of months compounds upward in every order that was drawn. It does not mean the next twenty years will look like these.

---

## How to read the improvement

The equal-weight book already showed that a few leaders produce most of the compound. Strength weighting takes that literally and puts more of the account on the stronger rank. The later windows say the stronger rank has kept outrunning the weaker ones inside the same five, by a smaller margin than in 2006–2010.

Two limits travel with the extra return.

The panel still has no delistings. The name that receives the largest weight is the most extreme leader, which is the name most exposed to that gap in the data. Part of the gap between 37% and 31% can be that bias, concentrated.

The edge shrinks toward the present. A plan that needs the full-sample 37% is a plan that needs another 2006. The 2023–2026 window is the one that looks like the recent market, and there the book is **26%** a year against **25%** for equal weight, with a slightly shallower decline.
