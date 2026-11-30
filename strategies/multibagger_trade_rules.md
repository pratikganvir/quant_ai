# Multibagger — Trade Rules v1.0

**Objective:** Hold a small book of **launch-phase** NSE names shaped like historical **5×** paths (MarketSense monthly panel), with exits sized for **deep peak givebacks**, not tight swing stops.

**Primary engine (runner book):** `conviction_peak_portfolio.py`  
**Tighter risk alternate:** `launch_base_portfolio.py` (v1.3)

```bash
# Runner book (recommended for multibagger objective)
python scripts/simulate_conviction_peak_book_100k.py

# Capital-guard book (tighter entries + −20% leg cap)
python scripts/simulate_launch_base_book_100k.py

# Refresh MCP pattern + panel
python scripts/analyze_multibagger_monthly_mcp.py
```

**Data:** Monthly OHLCV → `GET https://mcp.marketsenseanalytics.com/api/monthly/{symbol}`  
**Key ratios (rank overlay):** `GET .../api/key-ratios/{symbol}` (current snapshot; sync via `./scripts/sync_upstox_key_ratios.sh` on server cache)

**Human checklist:** [`multibagger_1x_checklist.md`](multibagger_1x_checklist.md)

---

## Edge thesis (MCP research, not a forecast)

On **liquid** monthly bars, months that later delivered **≥5×** (24m high MFE or 36m close) looked like:

| Dimension | Multibagger vs control | Trade implication |
|-----------|------------------------|-------------------|
| **3m / 6m return** | Higher thrust | Require **recent** acceleration |
| **12m return** | *Lower* (not blow-off) | Cap 12m extension; avoid chasing vertical years |
| **vs 12m high** | **Deeper** below peak (~−25% med.) | Buy **base + kick**, not new highs only |
| **Vol ratio 6/24** | Higher (~0.94) | Volatility **waking** off compression |
| **Fundamentals** (cross-section) | Higher **ROCE/ROE/ROA**, higher **P/E** | Rank toward **quality growth**, not deep value alone |

Two entry **paths** implement this: **thrust off base** and **12m breakout with rel momentum** (`multibagger_signals.py` / `launch_base_signals.py`).

---

## When

| Step | Timing |
|------|--------|
| Measure signals | Last **month-end** close (**T**) |
| Orders | **First session open**, month **T+1** |
| Bar type | **Monthly** (one decision per month per name) |

---

## Book structure

| Parameter | Runner (v1.0) | Guard (Launch Base v1.3) |
|-----------|--------------:|-------------------------:|
| Max names | **7** | **3** |
| Gross cap | **95%** | **80%** |
| Max per name | **~14%** of equity | **~16%** |
| Initial book | **₹1,00,000** (backtest convention) | same |

Use **one** profile per account; do not mix exit rules on the same positions.

---

## Regime (new buys only)

**Benchmark:** `NIFTYBEES` monthly close.

**Regime ON** when **both**:

1. Close ≥ **SMA₁₂**
2. 12m return ≥ **+2%** (Conviction Peak default; use **+5%** for Guard)

Regime **OFF** → **no new** entries. Open positions follow **stock exits** only (do not force-flat on regime unless your book fuse fires).

---

## Universe

On month **T** close, among all EQ with MCP monthly history:

1. **Price** ≥ **₹20**
2. **≥ 36** monthly bars
3. **Liquidity:** rank by median **Volume** over last **12** months; keep top **300** symbols

---

## Entry — Path A (thrust off base) — primary

All conditions at **T** close:

| Filter | Value |
|--------|------:|
| Distance from 12m high | **−45%** to **−12%** |
| 3m return | ≥ **+5%** |
| 6m return | ≥ **+2%** |
| 12m return | **−15%** to **+60%** |
| Vol ratio (6m stdev / 24m stdev) | ≥ **0.88** |
| Above SMA₁₂ | **Yes** |
| 12m rel momentum vs Nifty | ≥ **+2%** (≥ **+8%** for Guard) |

---

## Entry — Path B (breakout)

At least one of Path A **or** Path B may qualify:

| Filter | Value |
|--------|------:|
| Close **breaks** prior month’s 12m high | Yes |
| Above SMA₁₂ | Yes |
| 12m rel momentum vs Nifty | ≥ **+10%** |
| 12m return | **−15%** to **+60%** |

---

## Quality overlay (key ratios via MCP)

Ratios are **current** fundamentals, not historical at entry. Use for **ranking and exclusions** at rebalance, not as a hard timing signal.

**Exclude** (if data present):

- **ROE < 0** and **ROCE < 0** (distressed ops)
- **P/E > 45** and **ROCE < 10%** (multiple without earnings power)
- **Banks / NBFC:** **Net NPA > 3%** when reported

**Rank boost** (+0.05 to launch score):

- **ROCE ≥ 12%** or **ROE ≥ 12%**
- **ROCE ≥ sector ROCE** when sector line is present

**Launch score** (price only, month **T**):

```text
score = ret_3 + 0.12 × rel_mom_12 + 0.08 × clip(−dist_hi12 − 0.12, 0, 0.35) + quality_boost
```

**Minimum score:** **0.07** (Runner) · **0.12** (Guard)

**Tie-break:** higher **rel_mom_12**, then higher **vol_ratio**, then higher **ROCE**.

---

## Portfolio construction (month **T**)

When regime ON and slots available:

1. Build eligible set = (Path A **or** Path B) ∩ universe ∩ quality exclusions
2. Compute **launch score** for each
3. Sort descending; take up to **max names** (7 or 3)
4. **Equal weight** within gross cap (subject to max single-name weight)
5. Do **not** pyramid; one slot per symbol

Rebalance rule: **add** new names only in **empty** slots. Existing winners stay until **exit** fires (not monthly rotation).

---

## Exits — Runner (multibagger objective)

Evaluated at month **T** close; exit at **T+1** open. Order matters conceptually; engine uses first hit.

| # | Rule | Detail |
|---|------|--------|
| 1 | **Book fuse** | Portfolio drawdown ≥ **−28%** from equity peak → exit **all** |
| 2 | **Catastrophe** | Month low or close ≤ **−30%** vs entry |
| 3 | **Peak trail (build)** | Close ≥ **44%** below **running peak** while peak &lt; **2×** entry |
| 4 | **Peak trail (after 2×)** | Close ≥ **24%** below peak once peak ≥ **2×** entry |
| 5 | **Underwater trend** | **2** consecutive months below SMA₂₄ while still **&gt;8%** below entry |
| 6 | **Profit trend** | **3** consecutive months below SMA₂₄ while in profit |

No calendar max hold. No profit-floor scratch.

Calibration: `results/reports/multibagger_episode_drawdown_stats.csv` · Conviction Peak: `conviction_peak_trade_rules.md`.

---

## Exits — Guard (Launch Base v1.3)

| Rule | Detail |
|------|--------|
| Leg stop | **−20%** vs entry (month low/close) |
| Book fuse | **−12%** equity from peak |
| Peak trail | **28%** (tighten to **18%** after **+60%** gain) |
| Trend | **2** closes below SMA₂₄ |

Use when you prioritize **hit ratio and leg loss cap** over catching full 5× tails.

---

## Optional satellite (not the core book)

**Regime momentum + multibagger rank boost** (`MULTIBAGGER_HYBRID_PARAMS` in `multibagger_thrust_portfolio.py`): monthly **rotation**, ~historical **~20% CAGR** context, **not** multibagger hold profile. Run separately with `simulate_multibagger_thrust_book_100k.py --mode hybrid`.

---

## Monitoring & research loop

| Cadence | Action |
|---------|--------|
| Monthly | Run checklist; pull MCP monthly for benchmark + holdings |
| Quarterly | Re-read `multibagger_monthly_pattern_summary.csv` / key-ratio lift file after `analyze_multibagger_monthly_mcp.py` |
| After major crash | Re-check regime; expect **fewer** thrust setups (deeper `dist_hi12`) |

**Reports:**

- Pattern lifts: `results/reports/multibagger_monthly_pattern_summary.csv`, `multibagger_keyratios_pattern_summary.csv`
- Current setups + ratios: `multibagger_current_setups_keyratios.csv`
- Backtest trades: `results/reports/conviction_peak_book_100k_trades.csv` (runner)

---

## Design constraints (honest)

From `launch_base_constraints.py` on the full MCP panel:

- **>50%** hit ratio, **≤20%** max leg loss, and **pure** multibagger entries **without** profit-floor exits were **not** jointly achieved (~**47%** win rate best).
- **Runner** profile accepts **wider** leg drawdowns to stay on 2×–5× paths.
- **Guard** caps leg loss but **sacrifices** tail capture.

Pick profile by whether you optimize for **tail winners** (Runner) or **loss granularity** (Guard).

---

## Version

| Field | Value |
|-------|--------|
| Version | **1.0** |
| Price fingerprint | MCP multibagger scan + `DEFAULT_SIGNAL_PARAMS` |
| Quality overlay | MCP key-ratios lift study (Nov 2026) |
| Runner exits | Conviction Peak v1.0 |
| Guard exits | Launch Base v1.3 |