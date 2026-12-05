# Gold futures trend

INR proxy for MCX gold (COMEX gold × previous USDINR close). Signal, vol window, 5× cap and rebalance band were fixed before this run. The volatility target is the lowest value on the pre-set grid that clears the train and validation gates. The test window was not used to choose it.

Train through 2017-12-31. Validation 2018-01-01 to 2021-12-31. Test from 2022-01-01.

Gates: train CAGR ≥ 40% and train drawdown no deeper than 40%; validation CAGR ≥ 20% and validation drawdown no deeper than 45%.

No pre-set volatility target cleared the train and validation gates. Across the grid, train CAGR stayed under 40% and topped out near 17% with a drawdown past 80%. Buy and hold compounded at 13.34% with a -33.85% drawdown. The 40% figures in the test column appear only at leverage settings the train window did not support.

## Grid

CAGR / max drawdown. Long/short first, then the long-only cousin.

| Book | Vol | Train | Val | Test | Full |
|------|----:|------:|----:|-----:|-----:|
| L/S | 0.10 | 2.46% / -35.87% | 4.11% / -13.98% | 11.06% / -15.26% | 4.63% / -38.42% |
| L/S | 0.15 | 2.57% / -50.65% | 7.35% / -20.54% | 16.48% / -22.93% | 6.40% / -53.83% |
| L/S | 0.20 | 3.03% / -62.09% | 9.54% / -28.06% | 21.43% / -29.70% | 8.08% / -65.07% |
| L/S | 0.30 | 4.18% / -77.46% | 15.06% / -40.07% | 30.33% / -41.28% | 11.53% / -80.04% |
| L/S | 0.40 | 2.93% / -87.85% | 16.00% / -48.78% | 41.83% / -49.69% | 13.01% / -90.04% |
| L/S | 0.50 | 0.02% / -93.87% | 14.28% / -58.31% | 49.06% / -57.70% | 12.03% / -95.32% |
| L/S | 0.75 | -4.78% / -98.03% | 5.85% / -71.56% | 65.82% / -68.13% | 9.89% / -98.71% |
| L/S | 1.00 | -11.04% / -99.22% | 5.18% / -74.96% | 67.42% / -80.02% | 5.64% / -99.50% |
| Long | 0.10 | 4.76% / -19.99% | 5.62% / -10.08% | 11.29% / -14.17% | 6.35% / -20.51% |
| Long | 0.15 | 6.32% / -28.67% | 9.70% / -15.02% | 16.85% / -21.44% | 9.21% / -29.98% |
| Long | 0.20 | 8.40% / -36.37% | 12.79% / -21.24% | 21.94% / -27.87% | 12.10% / -37.43% |
| Long | 0.30 | 13.01% / -49.01% | 20.32% / -31.17% | 31.18% / -38.97% | 18.18% / -49.24% |
| Long | 0.40 | 15.46% / -59.84% | 23.03% / -38.60% | 43.09% / -47.02% | 22.54% / -62.60% |
| Long | 0.50 | 16.30% / -68.61% | 23.31% / -47.02% | 50.76% / -54.85% | 24.57% / -73.22% |
| Long | 0.75 | 16.68% / -82.13% | 19.72% / -57.37% | 67.36% / -68.13% | 27.07% / -86.39% |
| Long | 1.00 | 12.01% / -89.28% | 19.93% / -61.40% | 68.73% / -80.02% | 24.29% / -92.31% |

## Buy and hold, same opens

Full-sample CAGR 13.34%, max drawdown -33.85%.

## Same signal, long-only, 1× notional (not part of the 40% grid)

| Window | CAGR | Max DD | Sharpe | Avg |leverage| | Cost / year |
|--------|-----:|-------:|-------:|---------------:|------------:|
| train | 6.86% | -32.03% | 0.49 | 0.54 | 0.82% |
| val | 8.33% | -15.36% | 0.60 | 0.60 | 0.66% |
| test | 16.72% | -25.97% | 0.99 | 0.75 | 0.85% |
| full | 9.26% | -33.14% | 0.63 | 0.60 | 0.80% |

Stress costs (8 bps trade, 8 bps roll), full sample: CAGR 8.40%, max DD -36.74%, Sharpe 0.58.

| Year | Strategy | Buy & hold |
|-----:|---------:|-----------:|
| 2004 | -4.67% | -4.67% |
| 2005 | 16.34% | 24.37% |
| 2006 | 19.75% | 19.83% |
| 2007 | 13.67% | 18.02% |
| 2008 | 23.21% | 26.59% |
| 2009 | 19.96% | 22.37% |
| 2010 | 12.09% | 21.18% |
| 2011 | 22.98% | 30.48% |
| 2012 | 3.11% | 10.08% |
| 2013 | -7.70% | -19.48% |
| 2014 | -10.51% | -0.21% |
| 2015 | -12.03% | -6.13% |
| 2016 | 7.92% | 10.97% |
| 2017 | -4.29% | 5.42% |
| 2018 | -0.67% | 7.31% |
| 2019 | 13.51% | 20.12% |
| 2020 | 29.65% | 28.28% |
| 2021 | -5.75% | -2.80% |
| 2022 | 2.47% | 10.75% |
| 2023 | 2.05% | 13.29% |
| 2024 | 27.64% | 30.68% |
| 2025 | 69.15% | 71.14% |
| 2026 | -5.33% | -12.86% |

## Reference book: long/short, 15% vol target, 5× cap

| Window | CAGR | Max DD | Sharpe | Avg |leverage| | Cost / year |
|--------|-----:|-------:|-------:|---------------:|------------:|
| train | 2.57% | -50.65% | 0.25 | 0.64 | 1.14% |
| val | 7.35% | -20.54% | 0.56 | 0.69 | 1.14% |
| test | 16.48% | -22.93% | 1.12 | 0.69 | 0.98% |
| full | 6.40% | -53.83% | 0.50 | 0.66 | 1.10% |

Stress costs (8 bps trade, 8 bps roll), full sample: CAGR 5.24%, max DD -58.02%, Sharpe 0.43.

| Year | Strategy | Buy & hold |
|-----:|---------:|-----------:|
| 2004 | -5.69% | -4.67% |
| 2005 | 9.23% | 24.37% |
| 2006 | 15.65% | 19.83% |
| 2007 | 10.63% | 18.02% |
| 2008 | 16.17% | 26.59% |
| 2009 | 23.08% | 22.37% |
| 2010 | 13.40% | 21.18% |
| 2011 | 20.91% | 30.48% |
| 2012 | 1.91% | 10.08% |
| 2013 | -3.29% | -19.48% |
| 2014 | -23.76% | -0.21% |
| 2015 | -23.11% | -6.13% |
| 2016 | 2.16% | 10.97% |
| 2017 | -8.70% | 5.42% |
| 2018 | -2.42% | 7.31% |
| 2019 | 23.06% | 20.12% |
| 2020 | 25.96% | 28.28% |
| 2021 | -12.20% | -2.80% |
| 2022 | 0.51% | 10.75% |
| 2023 | -4.58% | 13.29% |
| 2024 | 32.63% | 30.68% |
| 2025 | 66.40% | 71.14% |
| 2026 | -0.00% | -12.86% |

Costs are charged on notional. CAGR is on account equity. On the 1× book, equity matches notional while the signal is long. On a vol-targeted book at the 5× cap, equity is one fifth of notional. Exchange margin is the broker's minimum deposit. Size the book off equity.
