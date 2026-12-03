# Intraday 1m Research Log

**Run:** 2026 panel · 13 symbols · Jan–Nov 2026 · 32 hypotheses · 4× MIS · 3 bps/leg

## Executive summary (honest)

**No hypothesis met final acceptance** (test PF>1.3, test n≥30, positive test expectancy after costs).

Bar-level 1m pattern mining on OHLCV alone does not show a robust, transferable edge in this sample. The largest "winner" on the untouched test set (**H23 Monday weak open short**) had positive test metrics but **negative train and validation** — consistent with **selection luck**, not a durable inefficiency.

Human-designed session strategy (**weak-morning breakdown**) remains the least bad **session-scale** rule but failed cross-sectional validation on most names (see panel backtest).

## Feature predictability (train, Spearman vs 5m forward return)

| Feature | IC | Interpretation |
|---------|-----|----------------|
| mom_5 | **-0.026** | Tiny mean-reversion at 5m |
| lower_wick_pct | -0.024 | Wick shape weakly informative |
| upper_wick_pct | +0.014 | |
| range_compress | +0.010 | |
| body_pct | +0.008 | |
| vol_z, vwap_dev | ~0 | No stable linear edge |

Information coefficients are **economically negligible** after costs (target horizon needs many bps; costs ~43 bps on margin at 4×).

## ML baseline (logistic, regularized)

Single-bar features do not beat naive direction on validation/test in a tradable way (edges are sub-cost).

## Hypothesis test ranking (untouched test set)

Best **net margin totals** (still mostly negative):

| ID | Name | Test n | Test PF | Test expectancy |
|----|------|--------|---------|-----------------|
| H23 | Monday weak open short | 56 | 2.00 | +0.0025 |
| H29 | Momentum decel short | 201 | 1.07 | +0.0003 |
| H17/H18 | Opening drive | ~200 | ~0.95 | ≈0 |
| *All others* | — | high | **<1** | **negative** |

**H23 walk-forward check:** train PF=0.65, val PF=0.63, test PF=2.0 → **reject** (unstable).

## Multiple-testing note

32 hypotheses @ α=0.05 → expect ~1.6 false positives. **H23 is plausibly one.**

## What would be needed next

1. **Multi-year** 1m history (regime diversity; current sample is ~11 months).
2. **Tick / trade direction / queue** data for true microstructure signals.
3. **Lower frequency** session systems with **fewer** parameters and **symbol filters** (e.g. HDFCBANK+RELIANCE+MARUTI only — still thin).
4. **Portfolio risk layer** rather than more bar patterns on OHLCV.

## Acceptance status

**FINAL CANDIDATE: NONE** under criteria in research mandate.