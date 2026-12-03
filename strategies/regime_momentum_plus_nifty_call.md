# Regime momentum plus one Nifty call — steps

Two jobs. They do not share orders.

The stock book is the growth profile in `regime_momentum_trade_rules.md` (about 22% a year on the tested liquid book). The call is the frozen rule in `nifty_itm_call_sell_trade_rules.md`. Run the stocks once a month. Check the call every session.

Do not sell calls on the five stocks. Do not buy Nifty calls to add leverage.

---

## Once a month, after the last close

Use only completed month *T*. Trade at the next month’s open.

**1. Mark the book.** Equity = cash + stock positions at the month’s close. Peak = the highest equity so far. Drawdown = equity / peak − 1.

**2. If drawdown is −12% or worse,** sell every stock at the next open. Buy nothing. Check again next month. The call, if you have one, keeps its own exit.

**3. Check Nifty BeES.** Regime is on only when both are true:

- Close is at or above its 12-month average.
- Close is at or above the close from 12 months ago.

If the regime is off, sell every stock at the next open and hold cash. Skip to the daily call check.

**4. Build the list.** NSE stocks with at least 36 months of history and a close of at least ₹20. Rank by median monthly volume over the last 12 months. Keep the top 200. Never pick Nifty BeES.

**5. Rank momentum.** For each name, last month’s close divided by the close 12 months before that, minus 1. The latest month is skipped on purpose. Take the top 5.

**6. Size.**

- Weight each name by 1 / its volatility (standard deviation of the last 12 monthly returns, annualized). Floor volatility at 8%. Cap any name at 22% of the sleeve, then renormalize so the five weights sum to 1.
- Portfolio volatility = standard deviation of an equal-weight mix of those five, annualized.
- Invest `equity × clip(18% / portfolio volatility, 25%, 125%)`, and never more than 100% of equity.
- Set aside the Nifty call margin first (about ₹1.9 lakh per lot). The stock percentage applies to what remains.

**7. Trade the open.** Sell whatever is not in the new five. Buy the new five at that open. Hold until the next monthly open.

---

## Every session, after the close

**1. Skip** if a short call is already open.

**2. Use a Nifty monthly expiry with at least 80 days left.** On 2 Dec 2026 the 29 Dec 2026 contract is too close. Use the next December or June monthly that still has 80 days.

**3. Future level.** From the liquid strikes that day, future ≈ strike + (call price − put price), adjusted for about 6.5% interest and the days left. Use the median of the five busiest strikes near the money.

**4. Sell only if** that future is below its average of the last 20 sessions.

**5. Strike.** The call nearest to 2% below the future (`future × 0.98`). Volume that day at least 3,000. Premium between ₹20 and ₹5,000.

**6. How many lots.** One lot loses about ₹52,000 at the worst mark seen in the test. Lots = equity × 1.5% / ₹52,000, rounded down. Below about ₹35 lakh that is zero lots, so skip the call. Do not round up to 1 unless you accept a larger loss than 1.5%.

**7. Sell at the next session’s open.** One position at a time.

**8. Exit at the first of these**, on that session’s price. If the open has already gone through the level, use the open. If profit and stop hit on the same bar, take the stop.

- Premium is down 35% from the entry open.
- Premium is up 60% from the entry open.
- 12 sessions have passed, counting the entry day.

---

## What to expect

The stock book is invested about half the months and in cash the other half. The call is there for the weak stretches, not to juice a month when the five stocks are already long.

Planning add from the call, at the 1.5% loss budget, is about **1.5 to 2.5 percentage points** of return a year. A choppy cash year can be closer to 4 points. A year the index trends up can be about zero. This add is an estimate from 2026 option prices, not a 14-year backtest.
