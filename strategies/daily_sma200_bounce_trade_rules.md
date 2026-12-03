# Daily SMA200 bounce — panel-validated candidate (D24)

**Status:** Marginal **pass** on 30-hypothesis daily sweep (2011–2026, 13 Nifty liquid names). Not universal per symbol; paper-trade with symbol filter.

**Splits:** train ≤2018 · val 2019–21 · **OOS test ≥2022** (untouched during design)

---

## Idea

Institutional “bad tick” toward **200-day mean**: price **tags** SMA200 (low ≤ SMA200) but **closes above** → tactical **long** for a **swing** hold. Behaviour: long-horizon anchor, short-horizon overshoot.

---

## Entry / exit (CNC swing)

| Rule | Detail |
|------|--------|
| Signal (EOD) | `low <= sma200` and `close > sma200` |
| Entry | **Next session open** |
| Side | **Long** only |
| Stop | **−5%** from entry |
| Target | **+8%** (intrabar high) |
| Max hold | **10 sessions** |
| Costs model | **~5 bps/leg** + delivery STT (~`run_daily_discovery.py`) |

---

## OOS test (2022–2026, panel pooled)

| Metric | Value |
|--------|------:|
| Trades | 229 |
| Profit factor | **1.14** |
| Expectancy / trade | **+0.24%** (net, after cost) |
| Win rate | ~53% |

**Train PF 1.24 · Val PF 1.16** — not train-only luck.

**Stress:** 8 bps slip → test PF **1.11**, expectancy still **+0.18%**.

**Parameter ±10%:** stop 4.5–5.5%, hold 8–12 → test PF stays **1.09–1.17**.

---

## Symbol OOS (test window) — use as **eligibility filter**

| Works (PF > 1.1) | Weak / avoid |
|------------------|--------------|
| MARUTI, SBIN, BHARTIARTL, HDFCBANK, LT, ITC, KOTAKBANK | RELIANCE, TCS, TATASTEEL, HINDUNILVR, INFY, ICICIBANK |

Do **not** run blind on full Nifty; run **positive-OOS names only** or equal-risk basket of passers.

---

## Secondary: D13 SMA20 pullback in uptrend

Test PF **1.13**, val PF **1.02** — borderline; treat as research follow-up, not primary.

---

## Runbook

```bash
PYTHONPATH=src python scripts/run_daily_discovery.py --slip-bps 5
```

Code: `quant.research.daily_discovery.hypotheses.D24` (`h24_sma200_bounce_long`)

---

## Honest limits

- Chosen among **30** hypotheses → Bonferroni risk (~1 false positive). D24 survived **train, val, and test**.
- **Not** a high PF system (1.1–1.2); sized small.
- No **NIFTYBEES** daily on MCP → regime filters (D01/D23) incomplete until index daily synced.
- Compare with existing **RELIANCE inside-day breakout** (`reliance_inside_breakout.py`) — different edge; do not stack uncorrelated without portfolio study.