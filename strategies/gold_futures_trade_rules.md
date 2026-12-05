# Gold futures

**Instrument:** front MCX gold future (Gold Mini 100 g, Gold Guinea 8 g, or Gold Petal 1 g, whichever lines notional up with account equity)  
**Research series:** COMEX gold × the previous session’s USDINR close, daily, 2 Dec 2003 – 3 Dec 2026  
**Code:** `src/quant/research/gold_futures.py` · `scripts/backtest_gold_futures.py`  
**Full grid:** `research/reports/gold_futures_trend.md`

The 40% CAGR gate was written down before the run. Train is through 2017, validation is 2018–2021, and the test years from 2022 are only a report. No volatility target on the pre-set grid cleared it. Train CAGR topped out near **17%**, and that setting’s drawdown was past **80%**.

---

## The book the history supports

Stay **long the front gold future at 1× account equity**, and roll before expiry.

On the INR proxy, buy and hold compounded at **13.3%** with a **−33.9%** drawdown. That is the rate to plan with. A gold future has no dividend. The cash that is not margin earns nothing in this test, and the CAGR is on the equity you post, which for this book equals contract notional.

| Window | Buy and hold | 1× trend filter |
|--------|-------------:|----------------:|
| Train, through 2017 | 11.2% / −30.8% | 6.9% / −32.0% |
| Validation, 2018–2021 | 12.6% / −21.3% | 8.3% / −15.4% |
| Test, 2022–2026 | 20.0% / −33.9% | 16.7% / −26.0% |
| Full sample | **13.3% / −33.9%** | 9.3% / −33.1% |

Figures are CAGR / max drawdown, after 4 bps of one-way cost and 4 bps to roll. Doubling both costs leaves the 1× filter at 8.4% CAGR.

---

## Where the 40% number comes from

Long-only, volatility target **40%** a year, hard cap **5×** notional:

| Window | CAGR | Max drawdown |
|--------|-----:|-------------:|
| Train, through 2017 | 15.5% | −59.8% |
| Validation, 2018–2021 | 23.0% | −38.6% |
| Test, 2022–2026 | 43.1% | −47.0% |
| Full sample | 22.5% | −62.6% |

The test window clears 40%. The sample you would have had in hand at the end of 2017 does not, and the full path compounds at 22.5% with a 63% decline. Higher targets on the same grid made the test number larger and the earlier drawdown worse (the 75% target made 16.7% in train and then fell 82%). Shorting when both horizons were down made the long/short books worse than the long-only books in every window that matters. INR gold spent most of the sample in an uptrend.

Treat 40% as a description of 2022–2026 at 5×, and plan capital off the 63% decline.

---

## Optional filter

Use this only when being flat is worth the CAGR the hold gave up. The filter was long about **60%** of sessions and flat the rest. It cut 2013 (−7.7% against −19.5% for the hold) and gave the difference back in the chop that followed.

At the close of session T, with the continuous INR gold close:

- 3-month return = `Close(T) / Close(T−63 sessions) − 1`
- 12-month return = `Close(T) / Close(T−252 sessions) − 1`
- **Long** when both are above zero
- **Flat** when they disagree, and when both are below zero

Fill at the next session’s open. While the signal stays long, hold **1× notional** and leave size alone. A new month is a roll, not a new signal. There is no short.

Lots, using the live MCX quote in rupees per 10 grams:

| Contract | Notional |
|----------|----------|
| Gold Petal (1 g) | quote / 10 |
| Gold Guinea (8 g) | quote × 0.8 |
| Gold Mini (100 g) | quote × 10 |
| Gold (1 kg) | quote × 100 |

`lots = floor(equity / notional)` when the signal is long, and `0` when it is flat. Equity is the cash you have decided this book can lose a third of. Posting only exchange margin and buying the same lots is the leveraged book in the table above, not this one.

---

## Calendar

| Step | When |
|------|------|
| Signal | Close of session T, on the continuous near-month price |
| Order | Open of session T+1 |
| Roll | About four sessions before the near contract’s expiry, into the next liquid month |

Same next-open rule as the Nifty timing book. The research fill never uses the close that generated the signal.

---

## Rerun

```bash
PYTHONPATH=src python scripts/backtest_gold_futures.py
```

Prices cache under `data/gold/`. `--refresh` redownloads COMEX gold and USDINR. The proxy lags USDINR by one session, so today’s rupee close cannot enter today’s gold price. MCX duty, the local premium, and the actual calendar-spread price are not in the series. The 4 bp roll is a stand-in for that spread.
