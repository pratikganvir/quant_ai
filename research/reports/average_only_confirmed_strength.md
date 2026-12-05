# Confirmed strength — why this version was kept

**Parent book, not modified:** strength-weighted average only, `strategies/average_only_strength_weight_trade_rules.md`.

**This book:** `strategies/average_only_confirmed_strength_trade_rules.md`. Same gate, same liquid 200, same 12-month rank, same 40% cap. A name is skipped when its own close is below its own 10-month average, and the next qualifying name fills the slot.

**Numbers:** `research/reports/average_only_confirmed_strength.json`.

---

## The bar, set before the results

Each variant was one change from the strength-weighted book. It had to beat that book on the annualized return in all four of these:

- Through 2015
- 2016–2019
- 2020 through the October 2026 entry
- The full March 2006–October 2026 sample

The 2020–2026 decline could not be more than five points worse than the strength-weighted book’s −38.4%.

When more than one change passed, the one with the higher 2020–2026 return per unit of decline was kept. That is the later-window return divided by the absolute value of the later-window decline.

| Name | The one change |
|------|----------------|
| Slot weights | Same five names, fixed weights 5, 4, 3, 2, 1 |
| Uncapped | Strength weights with the 40% cap removed |
| Frozen weights | Recompute the weights only when the set of names changes |
| Own average | Skip a name below its own 10-month average and fill from the next rank, then strength-weight |
| Top four | Four names instead of five, still strength-weighted with the cap |

The cost on every variant, including the control, is 25 bps times the sum of absolute weight changes. The control matches the published strength-weighted result: **675.98×**, **37.24%** a year, decline **−42.42%**.

---

## What each change did

| Variant | Full | Through 2015 | 2016–2019 | 2020–2026 | 2020–2026 decline | 2023–2026 | Verdict |
|---------|-----:|-------------:|----------:|----------:|------------------:|----------:|---------|
| Strength-weighted | 37.24% | 40.39% | 37.88% | 33.50% | −38.4% | 26.38% | Control |
| Slot weights | 36.68% | 43.63% | 34.41% | 29.49% | −42.0% | 25.5% | Dropped |
| Uncapped | 39.66% | 43.69% | 38.81% | 35.64% | −38.4% | 27.2% | Passed, not kept |
| Frozen weights | 37.24% | 40.22% | 37.81% | 33.79% | −38.4% | 26.4% | Dropped |
| Own average | 38.70% | 41.29% | 42.12% | 34.24% | −27.1% | 25.87% | Kept |
| Top four | 38.10% | 45.22% | 36.77% | 30.20% | −43.7% | 27.0% | Dropped |

Slot weights and the top-four book raise the early years and give it back later. Freezing the weights until the names change does almost nothing, because the ranks move enough that the set changes often. The full-sample rate is the same 37.24% to two decimals.

Two changes passed. Uncapped is the higher return: 39.66% for the full sample, 35.64% for 2020–2026, and 27.2% for 2023–2026, with the later decline unchanged at −38.4%. Own average is 38.70% and 34.24%, and its later decline is −27.1%.

Later-window return per unit of decline:

- Uncapped: 35.64 / 38.4 = 0.93
- Own average: 34.24 / 27.1 = 1.26

Own average is the one the tie-break keeps. It gives up about one point a year against the uncapped book, and about half a point against the strength-weighted book in 2023–2026, and it cuts the 2020–2026 decline by eleven points.

---

## The kept book, by era

A fresh ₹1 in each window.

| Window | Own average | Decline | Strength-weighted | Decline |
|--------|------------:|--------:|------------------:|--------:|
| 2006–2010 | 53.64% | −44.13% | 52.95% | −42.42% |
| 2011–2015 | 31.07% | −15.58% | 29.98% | −15.58% |
| 2016–2019 | 42.12% | −30.71% | 37.88% | −34.45% |
| 2020–2022 | 47.07% | −16.26% | 44.47% | −24.53% |
| 2023–2026 | 25.87% | −23.39% | 26.38% | −21.80% |

Every restarted window finishes above the strength-weighted book except 2023–2026. The full-sample decline, −44.13%, is the 2006–2010 decline. It is deeper than the strength-weighted book’s −42.42%. From 2016 through 2022 the declines are shallower. In the latest window they are not.

The gate was on for 191 months, the same count as the strength-weighted book. None of those months ran out of names that were above their own 10-month average. The filter changes the five. It does not shrink the book to cash while the market gate is on.

With every 2017 monthly return set to zero, the rate is **30.53%**.

---

## Monte Carlo

Ten thousand paths. Blocks of 12 months. Seed 7. The historical months of this book are redrawn.

| | 5th percentile | Median | 95th percentile | Historical |
|--|---------------:|-------:|----------------:|-----------:|
| Ending multiple | 61.29× | 838.47× | 12,713× | 840.71× |
| Deepest decline | −58.76% | −44.13% | | −44.13% |

The historical ending multiple is the 50.1st percentile. **22.7%** of paths fall further than 50%. All 10,000 paths finished above 1. The bad decline is a little shallower than the strength-weighted book’s 5th percentile of −61%. The ordinary decline is the same size as the one that happened.

---

## How to read it

The stock’s own 10-month average keeps the large weight off a leader that has already broken. September 2025 dropped BSE, up 122% over the formation year, because 2,040 was below its own average of 2,104, and put LAURUSLABS in the slot instead.

That is a smaller change than it sounds. The full-sample rate moves from 37.2% to 38.7%. The part that moves more is the 2020–2026 decline, from −38% to −27%. The part that does not improve is 2023–2026, which is half a point a year behind the strength-weighted book and a point and a half behind the uncapped book.

The uncapped book is the higher-return alternative that also passed. It was not kept, because the tie-break was the later decline as well as the later return, and removing the cap did not change that decline. It remains the version that makes more if the only goal is the annualized rate, and it puts still more of the account on the single most extreme leader.
