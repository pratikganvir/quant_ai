# 1-Minute Panel Data Quality Report

- Symbols: **13**
- Total bars: **~1,093,000** (Jan–Nov 2026 main panel; RELIANCE from Dec 2025)
- Range: **2026-01-01** → **2026-11-30** (per symbol)

## Per symbol

| Symbol | Bars | Sessions | Dup ts | Zero vol | Notes |
|--------|------|----------|--------|----------|--------|
| BHARTIARTL–LT (12) | 84,070 | ~225 | 0 | 0 | Uniform coverage |
| RELIANCE | 91,195 | ~245 | 0 | 0 | Longer tail |

## Session structure

- Clock: **Asia/Kolkata** · Regular session **09:15–15:30**
- **1 bar/minute** expected per session; max within-session gaps observed via QA routine
- **No bid/ask, no order book** — microstructure claims are **proxies only**

## Limitations for research

- Cannot verify spread, adverse selection, or queue position
- Same-bar stop/target resolved **conservatively** (stop first)
- Survivorship: liquid Nifty names only

## Sufficiency

Adequate for **exploratory** pattern mining and **session** strategies; **marginal** for deep ML (high noise, ~1y panel).