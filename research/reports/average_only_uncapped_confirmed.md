# Uncapped confirmed strength — why the ceiling came off

**Parent book, not modified:** confirmed strength, `strategies/average_only_confirmed_strength_trade_rules.md`. That book skips a leader below its own 10-month average and then cuts any share above 40%.

**This book:** `strategies/average_only_uncapped_confirmed_trade_rules.md`. The same list. The 40% cut is not applied.

**Numbers:** `research/reports/average_only_uncapped_confirmed.json`.

---

## The bar

One change from confirmed strength. Higher annualized return through 2015, in 2016–2019, in 2020–2026, and on the full sample. The 2020–2026 decline could not be more than five points worse than −27.1%. If more than one change passed, keep the higher later-window return per unit of decline.

| Name | The one change |
|------|----------------|
| Uncapped | Do not cut a share back to 40% |
| Stock average of 12 months | The stock’s own average is 12 months instead of 10 |
| Stock average of 6 months | The stock’s own average is 6 months instead of 10 |
| No refill | Drop a top-five name that fails its own average, and leave that slot in cash |
| Both averages | The stock must be above its own 10-month average and its own 6-month average |

The control matches the confirmed-strength result: **840.71×**, **38.70%** a year, decline **−44.13%**, and a 2020–2026 decline of **−27.05%**.

---

## What each change did

| Variant | Full | Through 2015 | 2016–2019 | 2020–2026 | 2020–2026 decline | 2023–2026 | Verdict |
|---------|-----:|-------------:|----------:|----------:|------------------:|----------:|---------|
| Confirmed strength | 38.70% | 41.29% | 42.12% | 34.24% | −27.1% | 25.87% | Control |
| Uncapped | 40.94% | 43.96% | 43.48% | 36.44% | −27.1% | 26.78% | Kept |
| 12-month stock average | 37.70% | 40.02% | 38.88% | 34.82% | −29.2% | 27.4% | Dropped |
| 6-month stock average | 37.25% | 41.71% | 28.51% | 37.24% | −26.3% | 29.5% | Dropped |
| No refill | 37.35% | 40.79% | 38.46% | 32.98% | −27.6% | 30.5% | Dropped |
| Both averages | 37.95% | 41.71% | 30.45% | 38.18% | −24.7% | 31.1% | Dropped |

The two stricter stock filters raise 2023–2026 and then fail 2016–2019. A 6-month average alone drops that middle window from 42% to 29%. Requiring both averages drops it to 30%. Leaving an empty slot in cash raises the latest window to 30.5% and cuts 2020–2022 by almost 10 points. None of those clear every window.

Uncapped is higher in every window the bar names, including 2023–2026, by about one point there and about four points in 2020–2022. The 2020–2026 decline is unchanged at −27.1%. The full-sample decline is unchanged at −44.1%.

---

## The kept book

| Window | Uncapped | Decline | Confirmed strength | Decline |
|--------|---------:|--------:|-------------------:|--------:|
| 2006–2010 | 59.66% | −44.13% | 53.64% | −44.13% |
| 2011–2015 | 31.07% | −15.58% | 31.07% | −15.58% |
| 2016–2019 | 43.48% | −30.38% | 42.12% | −30.71% |
| 2020–2022 | 51.30% | −16.26% | 47.07% | −16.26% |
| 2023–2026 | 26.78% | −23.38% | 25.87% | −23.39% |

2011–2015 is the same compound to two decimals. The ceiling was not binding in a way that changed that stretch. The extra is 2006–2010, 2016–2019, and 2020 onward.

The largest weight averages 33.2%. It exceeds 50% in 15 of 191 invested months and 60% in 11. The rule is quiet in an ordinary month and large in the month when one rank dwarfs the other four.

With 2017’s monthly returns set to zero, the rate is **32.64%**.

Monte Carlo, 10,000 paths, blocks of 12, seed 7. The historical multiple **1,168.78×** sits at the 50.0th percentile. The 5th percentile finishes at **74.75×** and falls **58.84%**. **22.7%** of paths fall further than 50%. The order of these months is not what produced the result. The size of the largest weight is.

---

## How to read the extra

The ceiling existed to stop one leader from becoming the account. Taking it off adds about two points a year and does not deepen the declines already on the record. That is a real result on this panel. It is also the change that puts the most money on the single name the panel is most likely to have kept because it survived.

The filters that looked better from 2023 — a shorter stock average, or both a 6-month and a 10-month average — lost the middle window by ten points or more. They were not kept.
