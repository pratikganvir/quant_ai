# Nifty ITM call sell in a downtrend

**Status:** Both halves of Feb–Oct 2026 were profitable on the **29 Dec 2026** monthly. Chosen from a 27,378-rule grid because it made money in each half after the best trade in that half was removed. **261** rules cleared that bar. They cluster on this same idea. The neighborhood median is about **₹67k** per lot, not the **₹179k** of this exact setting.

**Chain tested:** Nifty monthly, expiry **2026-12-29**. Entries **2026-02-01** through **2026-10-12**. Days to expiry on those entries: **78–331**.

**Book:** One short call. One lot (**65**). One position at a time.

---

## Idea

While the December future is below its 20-session average, sell a call that is about **2% in the money**. Take the profit when the premium has fallen **35%**. The November 2026 rally never closed back under that average, so the rule was flat for the whole month.

---

## Signal and fill

| Step | Rule |
|------|------|
| Future | Put-call parity on the same expiry. Median of the five most liquid near-the-money strikes. Rate **6.5%**. |
| Signal, at the close | Future **below** its **20-session** average. |
| Strike | Call nearest to **2% below** the future (`future × 0.98`). |
| Liquidity | Signal-day volume at least **3,000** contracts. Premium between **₹20** and **₹5,000**. |
| Entry | **Next session open**, sell. Slippage **1 point**. |
| Position | Do not open a second short while one is open. |

---

## Exit

Whichever comes first:

| Exit | Level |
|------|--------|
| Profit | Premium falls **35%** from the entry open. A gap through the level is filled at the open. |
| Stop | Premium rises **60%** from the entry open. **Did not trigger** on this sample. A gap through it fills at the open. |
| Time | Close of the **12th** session, counting the entry day. |

Same bar, if profit and stop are both touched, the stop is taken.

---

## Costs already in the result

STT on the premium, seller only: **0.10%** before 1 Apr 2026, **0.15%** from that date. NSE charge **0.03553%** each side, stamp **0.003%** on buys, SEBI **0.0001%** each side, GST **18%** on brokerage, exchange and SEBI, brokerage **₹20** per order. Slippage **1 point** per side.

---

## Result, one lot

| Window | Trades | Net | Without the best trade | Worst trade |
|--------|-------:|----:|-----------------------:|------------:|
| Through 30 Jun 2026 | 8 | +₹98,814 | +₹60,216 | −₹23,544 |
| Jul–Oct 2026 | 7 | +₹80,292 | +₹54,585 | −₹13,428 |
| November 2026 | 0 | 0 | — | — |
| **Total** | **15** | **+₹179,106** | **+₹140,508** | **−₹23,544** |

Profit factor **4.29**. About **93%** on a margin of roughly **12%** of futures notional (about **₹1.93 lakh**) from 1 Feb to 28 Oct 2026.

The same frozen rule on the **28 Dec 2027** monthly made **+₹45,342** over 8 trades. Only two of those were before July.

---

## Before trading it

- Sell the **next open**. Waiting one extra session cut this book from ₹179k to about **₹16k**.
- **20 points** of slippage per side still left both halves positive (**+₹142k**).
- Worst open loss was ₹23,544. Worst mark while a trade was open was about **₹52,000** (1 Feb, premium from 1,625 to 2,430). Size for that, not only the closed loss.
- Do not use an expiry inside **~80 days**. This sample never traded inside that window. On 1 Dec 2026 the 29 Dec 2026 call has 28 days left, so it is not the contract these numbers describe.
- Nearby settings (10/20/40-day average, 0–4% in the money, holds of 8/12/20) were positive in both halves in **48 of 54** cases. Treat **₹67k** per lot as the more ordinary outcome of the cluster.

---

## Run

```bash
PYTHONPATH=scripts .venv/bin/python scripts/run_nifty_itm_call_sell.py
```

Trades: `research/reports/nifty_ce_2026_both_halves.json`
