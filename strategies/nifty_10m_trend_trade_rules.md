# Nifty 10-month trend

**Status:** The one pre-registered index rule that stayed profitable in every window below, including both halves of 2022–2026, after futures costs. Buy-and-hold made more money in every window. What this rule changes is the loss in a bear market: the full-sample decline is **23%**, against **55%** for staying long.

**Sample:** Nifty 50 daily, 3 Jan 2005–1 Dec 2026. First trade 1 Nov 2005. Marked at the 1 Dec 2026 open. The December 2026 position is open and is not in these returns.

**Book:** Long the Nifty future, or flat. One times the contract notional. No short.

---

## Idea

After the month closes, stay long only while the index is above its 10-month average. This is the published monthly trend rule (Faber). It was written down with two other rules before the results were looked at. The other two did not clear the same bar. See the limits.

---

## Signal and fill

| Step | Rule |
|------|------|
| Signal, after the last session of the month | Close **above** the average of the last **10** month-end closes |
| Long | That is true |
| Flat | Close at or below the average |
| Fill | **First session of the next month, at the open** |
| Size | 1× notional. Do not open a second contract on top |
| Short | Never |

The average uses only closes that are already finished. The December decision waits for the December close.

---

## Where it stands

November 2026 closed at **26,150.55**. The 10-month average was **23,920.92**. The rule went **long at the 1 Dec 2026 open, 26,032.95**.

It stays long into January only if the December month-end close is **above 23,781**. At or below that, sell the first January open. That number is the current average rolled forward. It is not a new parameter.

---

## Costs already in the result

Retail Nifty future, charged on notional:

| Event | Charge |
|-------|-------:|
| Enter | 2.0 bps (slippage plus stamp, exchange, SEBI, GST) |
| Exit | 4.0 bps (that, plus 2 bps sell-side STT) |
| Each month the position stays on | 3.5 bps roll |

Cash earns nothing in these numbers. The series is the price index, so dividends are not included. STT is the post-October-2024 rate for the whole history, which overstates older years.

Doubling all three charges leaves the 2022–2026 result at **+3.7%** a year.

---

## Result

Same legs for the rule and for buy-and-hold. Buy-and-hold pays the same roll.

| Window | CAGR | Max decline | Sharpe | Buy-and-hold CAGR | Buy-and-hold decline |
|--------|-----:|------------:|-------:|------------------:|---------------------:|
| Through 2018 | 11.2% | −23.0% | 0.70 | 11.8% | −55.3% |
| 2019–2021 | 13.3% | −8.8% | 1.06 | 16.4% | −29.7% |
| 2022–1 Dec 2026 | 4.0% | −9.1% | 0.48 | 8.1% | −14.7% |
| 2022–2023 | 5.4% | −9.1% | 0.51 | 11.4% | −10.6% |
| 2024–1 Dec 2026 | 3.1% | −8.5% | 0.46 | 6.0% | −14.7% |
| **Full** | **9.8%** | **−23.0%** | **0.69** | **11.6%** | **−55.3%** |

Long about **72%** of months. **19** entries in 21 years. Profit factor **1.93** on the full monthly returns. Worst month **−16.3%** (January 2008), taken while the average had not yet rolled over.

In 2008 the rule finished **−23%** and buy-and-hold **−52%**. It was flat from April 2008 through April 2009. In 2020 it finished **+18%** against **+14%**, after being flat from March through July.

From 2022 through the 1 Dec 2026 open, one contract at today's lot of **65** made **4,340** index points, about **₹2.8 lakh**. Staying long made **8,201** points, about **₹5.3 lakh**. The lot size was not 65 for most of that window. The points are the result. The rupees are that point total times 65.

---

## Before trading it

- Fund the **notional**, not the margin. At the 1 Dec 2026 open one lot is about **₹16.9 lakh** (26,033 × 65). A 23% index decline on a 12% margin deposit wipes that deposit out and keeps going. The percentages above are on the full contract.
- Sell and buy at the **next month's open**. A close that merely touches the average during the month does not count.
- Several exits lasted one month and were bought back (2015, 2018, 2022). That is the rule working, not a reason to override it.
- Dividends of roughly 1.2% a year accrue to a holder the whole time and to this rule only while it is long. That widens buy-and-hold's lead by about **0.3%** a year. Earning 6% on the flat months would add about **1.7%** a year here and still would not pass buy-and-hold.
- The two rules that did not qualify: the stock book's regime filter (12-month average **and** a positive 12-month return) lost money from 2024 through this mark, and its 2022–2026 decline (−18%) was deeper than buy-and-hold's. The 200-day average, traded daily, made money in every window, but its 2022–2026 decline (−19%) was also deeper than buy-and-hold, on 82 entries. The stock SMA200-bounce rule lost money on the index after 2022.

---

## Run

```bash
PYTHONPATH=src python scripts/backtest_nifty_index_trend.py
```

Code: `quant.research.nifty_index_trend`. Report: `research/reports/nifty_index_trend.json`.
