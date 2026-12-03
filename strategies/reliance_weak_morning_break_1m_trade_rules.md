# RELIANCE weak-morning range breakdown (1m) — pre-registered rules

**Objective:** One **MIS** intraday trade on **RELIANCE** when the opening session is clearly weak and price loses the **pre-10:00** range. Rules are **fixed** (no per-month tuning). Validate with walk-forward: **H1 vs H2 2026** both slightly positive at **4×** and **3 bps/leg** slippage.

**Universe:** NSE **RELIANCE** · **1-minute** bars (Upstox / MarketSense cache)  
**Book:** Cash MIS · **1 trade/day max** · flat **15:15 IST**

---

## Economic idea (why this isn’t curve-fit)

1. Large liquid names often **auction soft** after overnight bad sentiment; shaky longs cover into the first hour range.
2. A **close below the 09:15–09:59 range** after a **weak opening** is continuation of that flow, not a random pattern fit to one month.
3. Parameters are **round numbers** (0.2% morning, 0.5% stop) chosen **before** inspecting H2; H1/H2 split is the honesty check.

---

## Indicators (session-local)

| Series | Definition |
|--------|------------|
| **Morning return** | **09:15 open** → **09:59 close** (same session) |
| **Pre-10 range** | **High / low** of all 1m bars with time **≤ 09:59** |
| **VWAP** | Optional for logs only; **not** used for entry |

---

## Entry (short only)

| Step | Rule |
|------|------|
| 1 | **Morning return ≤ −0.20%** (−0.002). Else **no trade**. |
| 2 | After **10:00**, first 1m **close &lt; pre-10 range low** → **short** at that close. |
| 3 | **Last new entry:** **13:30**. |
| 4 | **One trade per session** (first signal only). |

No longs. No afternoon sleeve. No VWAP fade.

---

## Exit

| Priority | Rule |
|----------|------|
| Stop | **+0.50%** above entry (short) |
| Time | **15:15** market exit if stop not hit |
| Target | **None** (time + stop only) |

---

## Costs and leverage (planning)

| Item | Assumption |
|------|------------|
| Leverage | **4×** MIS on posted margin (adjust to broker VAR) |
| Slippage + fees | **~3 bps/leg** on notional (~0.43% of margin per round trip at 4×) |
| Sizing | **≤ 80%** of broker allowed MIS for RELIANCE |
| Auto square | Broker **15:20–15:25** — flat **15:15** by rule |

---

## Validation snapshot (RELIANCE, research DB)

Pre-registered params · summed **net % on margin per trade** (not compounded equity):

| Window | Trades | Total margin % | Win rate |
|--------|--------|----------------|----------|
| **2026 H1** (Jan–Jun) | 32 | **+6.0** @ 4× | ~47% |
| **2026 H2** (Jul–Nov) | 26 | **+5.6** @ 4× | ~50% |
| **2026 full** | 58 | **+11.6** @ 4× · **+2.3** @ 5 bps stress | ~48% |
| **2025-12** (extra holdout) | 7 | small sample | — |

**Pass criteria for production paper:** H2 positive with **same** rules as H1 (met at 3 bps/leg). **Fail** if forward month equity curve drops **&gt; 6% on margin** from peak.

---

## Checklist (1× intraday)

- [ ] 1m data loaded for session; clock **IST**
- [ ] Morning return computed at **09:59** bar
- [ ] If weak: arm for **range-low** break after **10:00**
- [ ] Stop **0.5%**; alarm **15:10** to flatten
- [ ] Log: morning_ret, range_lo, entry, exit_reason

---

## Runbook

```bash
# Walk-forward compare (templates)
PYTHONPATH=src python scripts/walkforward_reliance_1m_robust.py --leverage 4 --slip-bps 3

# Monthly PnL (legacy dual-sleeve — prefer this doc’s rules in code)
PYTHONPATH=src python scripts/backtest_reliance_session_vwap_1m.py --year 2026 --sleeve A --leverage 4
```

Implementation: `quant.research.reliance_intraday_robust.run_weak_morning_break` with  
`morning_thresh=-0.002`, `stop_pct=0.005`, `side_mode='short_only'`.

---

## What we rejected (anti-overfit)

| Idea | Why dropped |
|------|-------------|
| Dual-sleeve + Oct-tuned VWAP fade | Sleeve B bleeds; Oct not representative |
| Grid-tuned 0.35% VWAP stretch | Fails most months |
| Neural / many-parameter ORB search | H1 winner fails H2 or vice versa |
| `orb_gap_aligned` | H2 green / H1 red → unstable |

---

## Limits

- **One name**, **~12 months** of 1m history — **not** proof of permanent alpha.
- **~48%** win rate · **thin** edge; scale slowly.
- Re-run H1/H2 split **quarterly**; **stop trading** if rolling 3-month OOS total on margin is negative.

Past performance ≠ future results.