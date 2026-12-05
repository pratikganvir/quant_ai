# Sticky leader with a deposit in cash — why the cash yield was added

**Parent book, not modified:** sticky leader, `strategies/average_only_sticky_leader_trade_rules.md`. That book keeps a held name above its own 10-month average, fills open slots from the rank, and earns nothing while the market gate is off.

**This book:** `strategies/average_only_sticky_fd_cash_trade_rules.md`. The stock rules are the same. Each month the account is in cash, it earns a deposit at 7% a year.

**Numbers:** `research/reports/average_only_sticky_fd_cash.json`.

---

## The bar

One change from the sticky book. Higher annualized return through 2015, in 2016–2019, in 2020–2026, and on the full sample. The 2020–2026 decline could not be more than five points worse than −25.3%.

The change is the cash yield. The names, the gate, the weights, and the 25-basis-point stock cost are untouched. The control matches the sticky result: **2,085.66×**, **44.96%** a year, full-sample decline **−45.95%**, 2020–2026 decline **−25.25%**.

---

## The kept book

| Window | Deposit | Decline | Sticky | Decline |
|--------|--------:|--------:|-------:|--------:|
| Through 2015 | 48.45% | −45.51% | 45.73% | −45.95% |
| 2016–2019 | 47.22% | −27.20% | 45.53% | −28.42% |
| 2020–2026 | 46.93% | −23.78% | 44.86% | −25.25% |
| **Full** | **47.24%** | **−45.51%** | **44.96%** | **−45.95%** |

Every window in the bar is higher, and the 2020–2026 decline is 1.5 points shallower. The full-sample multiple is **2,876.75×**.

| Window | Deposit | Decline | Multiple |
|--------|--------:|--------:|---------:|
| 2006–2010 | 59.33% | −45.51% | 9.15× |
| 2011–2015 | 39.60% | −12.60% | 5.15× |
| 2016–2019 | 47.22% | −27.20% | 4.55× |
| 2020–2022 | 58.36% | −16.14% | 3.82× |
| 2023–2026 | 39.83% | −23.78% | 3.51× |

2006–2010 is ahead of the sticky book on both the compound and the decline, 59.33% against 56.89%, and −45.51% against −45.95%. The 2020–2022 decline is the same −16.14%, because that drop happened while the account was in stocks.

With 2017 set to a zero return, the rate is **39.49%** and the multiple is **945×**.

A 6% deposit, same months, is **46.92%** a year, **2,751×**, decline **−45.55%**. The result does not depend on the last point of the rate.

Monte Carlo, 10,000 paths, blocks of 12, seed 7, on the monthly returns that already include the deposit. The historical **2,876.75×** is the 49.8th percentile. The 5th percentile finishes at **191.74×** and falls **57.27%**. **20.0%** of paths fall further than 50%. The median finish is **2,895.77×**.

---

## Where the yield lands

The account is in cash for **57** of **248** months, in **14** spells. The median spell is **2** months. Four spells are a single month. The longest is **12** months.

Years that contain a cash spell move. 2008 goes from −39.5% to **−37.1%**. 2009 goes from +53.3% to **+58.6%**, because the re-entry month is still a stock month and the months before it earn the deposit. 2026, through 1 November, goes from −3.4% to **+0.4%**, because the gate was off after the April 2026 open. Years with no cash month are unchanged, including 2006, 2007, 2014, 2017, 2023, and 2024.

---

## How to read it

The extra compound is the interest on money that was already out of the market. It is about two points a year. The 2008 hole is the stocks falling while the gate was still on. The deposit is not held in that month, so the hole stays near −46%.

The rate is one number for twenty years. A bank’s card was higher in some of those years and lower in others. What the rule needs in practice is a deposit that pays out when the next open needs the cash. A locked one-year deposit does not, because the typical spell is two months.
