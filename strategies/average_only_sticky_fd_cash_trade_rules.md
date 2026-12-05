# Sticky leader, deposit while in cash

**Status:** A separate book. The sticky-leader files, and the books before them, are unchanged.

**Sample:** NSE monthly bars, March 2006–November 2026. First fill 1 March 2006. Last completed entry 1 October 2026. The November 2026 signal is not in the returns.

**Book:** The sticky-leader stock book. Up to five liquid stocks, or a deposit. No short. No margin. Delivery only. While the market gate is on, the names, the weights, and the sales are the sticky book. While the gate is off, the account earns a deposit instead of sitting at zero.

---

## What this adds

The sticky book sells at the next open when NIFTYBEES closes under its 12-month average, and the cash earns nothing. This book puts that cash in a deposit for the months it is out of stocks.

The deposit pays **7% a year**, credited each cash month. It is closed at the next open when the gate turns back on. The stock sale and the later repurchase still pay the sticky book’s cost, 25 basis points on the weight that changes.

The cash comes in 14 spells, 57 months in all. The typical spell is 2 months. The longest is 12. Four spells last one month. A deposit that cannot be closed at the next open does not fit these spells. The 7% is a flat rate for the whole sample, not a bank’s card rate in each year. At 6% the full sample is 46.9% a year instead of 47.2%.

---

## When you act

After the last session of month T, decide. Trade at the open of the first session of month T+1. Hold until the next open. If that open has passed, wait for the next close.

If the gate is on, place the stock orders from the list below. If the gate is off, sell the stocks and leave the money in the deposit. When the gate comes back on, close the deposit at that open and buy the new list.

---

## The gate

Same gate as the sticky book. Average the last 12 month-end closes of NIFTYBEES.

**On** when the close is at or above that average. **Off** otherwise.

November 2026 closed at **294.07**. The average is **275.01**. The gate is on, so January’s decision is still a stock list if the December close holds. The gate stays on for January only if the December close is at or above **273.17**. Below that, the January open is a sale into the deposit.

NIFTYBEES is the gate. It is never a holding. There is no stop.

---

## How the stocks are chosen

Use month-end closes and monthly volumes through T. The next open is the fill, not an input to the rank. A name is skipped until every close and volume the step asks for is present.

While the gate is off, the book holds no stocks.

While the gate is on, build the rank, then decide who stays.

**The rank**

1. Start from every name except NIFTYBEES.
2. Keep a name whose close at the end of T is **₹20 or higher**.
3. Of those, keep the **200** with the highest median monthly volume over the 12 month-ends from T−11 through T.
4. Drop a name if any monthly return in the last **13** months, ending with month T, is above **+150%** or below **−75%**.
5. Rank what remains by `Close(end of T−1) / Close(end of T−13) − 1`. A November decision is the October close this year divided by the October close last year, minus one. The month that just closed is not in the rank.
6. A name is eligible when its close at the end of T is at or above the average of its own **10** month-end closes from T−9 through T, and the next open is a positive number.

**Who is held**

1. Keep a name you already hold when it is still eligible. It does not have to be inside the new top five.
2. If more than five holdings are still eligible, keep the five with the higher rank.
3. Fill each open slot by walking down the rank and taking the next eligible name you do not already hold.
4. Stop at five. If fewer than five are eligible, hold those and leave the rest in the deposit.

A fresh list, including the month the account comes out of the deposit, has nothing to keep. The five are the first five eligible names on the rank.

**The weight**

Weight = that name’s rank, when the rank is positive, divided by the sum of the positive ranks of the names held. A negative rank is not bought. There is no 40% ceiling.

At the next open, equity is cash plus the open-price value of the shares already held. Shares = the weight times equity, divided by that open, rounded down. Sell what left. Resize what stayed. Buy what joined. The tested cost is 25 basis points on the weight that changes.

A holding is sold at the next open when its month-end close is below its own 10-month average, when it fails the ₹20, top-200, or ±150%/−75% screen, or when the gate turns off.

The same screens are the sticky-leader book in `strategies/average_only_sticky_leader_trade_rules.md`. This book changes only the cash months, which earn the deposit.

Because November was a cash month, the December open had nothing to keep. That list was:

| Name | Rank | Own 10-month average | November close | Weight | On ₹20 lakh |
|------|-----:|---------------------:|---------------:|-------:|------------:|
| CUPID | +595% | 211.66 | 366.35 | 47.6% | ₹9.52 lakh |
| AEROFLEX | +187% | 415.42 | 468.95 | 14.9% | ₹2.98 lakh |
| SBC | +177% | 45.38 | 68.27 | 14.1% | ₹2.82 lakh |
| LAURUSLABS | +152% | 1,662.55 | 2,460.00 | 12.2% | ₹2.44 lakh |
| RATNAVEER | +141% | 237.21 | 404.55 | 11.3% | ₹2.26 lakh |

---

## Result

A fresh ₹1 in each window. The sticky column earns nothing in cash.

| Window | This book | Decline | Sticky | Its decline |
|--------|----------:|--------:|-------:|------------:|
| 2006–2010 | 59.3% a year | −45.5% | 56.9% | −46.0% |
| 2011–2015 | 39.6% | −12.6% | 36.6% | −12.8% |
| 2016–2019 | 47.2% | −27.2% | 45.5% | −28.4% |
| 2020–2022 | 58.4% | −16.1% | 56.2% | −16.1% |
| 2023–2026 | 39.8% | −23.8% | 37.7% | −25.3% |
| **Full** | **47.2%** | **−45.5%** | **45.0%** | **−46.0%** |

The full-sample multiple is **2,877×**. Through 2015 the rate is **48.5%**. In 2016–2019 it is **47.2%**. In 2020–2026 it is **46.9%**, and that decline is **−23.8%** against the sticky book’s **−25.3%**.

₹20 lakh from 1 March 2006 is **₹575 crore** at the 1 November 2026 mark. The sticky account on the same deposit of ₹20 lakh is ₹417 crore.

---

## Year by year, 1 December to 1 December

2006 starts 1 March. 2026 is through 1 November.

| Year | Return | Year | Return |
|------|-------:|------|-------:|
| 2006 | +206.5% | 2017 | +185.2% |
| 2007 | +68.6% | 2018 | +38.1% |
| 2008 | −37.1% | 2019 | −19.9% |
| 2009 | +58.6% | 2020 | +128.6% |
| 2010 | +70.2% | 2021 | +68.5% |
| 2011 | +7.2% | 2022 | +26.6% |
| 2012 | +43.2% | 2023 | +66.2% |
| 2013 | +33.7% | 2024 | +96.7% |
| 2014 | +142.0% | 2025 | −9.4% |
| 2015 | +7.6% | 2026 | +0.4% |
| 2016 | +34.3% | | |

---

## Limits

The deepest decline is still the 2008 stock decline, **−45.5%**. The deposit adds a fraction of a percent in the months the account is already out of the market. It does not cut that hole in any large way.

The 7% is assumed, and it is the same in 2008 and in 2020. A deposit that cannot be closed when the gate turns on earns less than this table, because the interest stops or a penalty is charged. The stock result underneath is the sticky book, including the long holds in a panel that has no delistings.
