# Multibagger 1× — Monthly Checklist (human)

**Default profile:** **Runner** (Conviction Peak entries + wide peak trails)  
**Full rules:** [`multibagger_trade_rules.md`](multibagger_trade_rules.md)  
**Bars:** Monthly · **NIFTYBEES** regime · up to **7** names · **95%** gross cap

---

## When

| Do this | Timing |
|---------|--------|
| Measure | Month-end **T** close |
| Trade | First session **open**, month **T+1** |

---

## Numbers to keep (Runner)

| Rule | Value |
|------|------:|
| Max names | **7** |
| Regime | `NIFTYBEES`: Close ≥ **SMA₁₂** and 12m return ≥ **+2%** |
| Universe | Top **300** liquid, close ≥ **₹20**, ≥ **36** months |
| Min launch score | **0.07** (+0.05 quality boost if ROCE/ROE ≥ 12%) |
| Book fuse | Flat all if DD ≤ **−28%** from equity peak |
| Catastrophe stop | **−30%** vs entry |
| Peak trail (pre-2×) | **−44%** from running peak |
| Peak trail (post-2×) | **−24%** from peak |

---

## Month-end worksheet (month **T**)

### Step 1 — Book fuse

- [ ] **Equity** at **T** close: ₹________  
- [ ] **Peak equity**: ₹________  
- [ ] **DD %** = (equity / peak − 1) × 100: ______%

If DD ≤ **−28%** → **exit all** at **T+1** open. **Stop.**

---

### Step 2 — Regime (NIFTYBEES)

- [ ] **SMA₁₂** at **T**: ______  
- [ ] **Close** at **T**: ______  
- [ ] **12m return**: ______%

**Regime ON** only if close ≥ SMA₁₂ **and** 12m return ≥ **+2%**.

If OFF → **no new buys** this month; still run Step 4 on open names.

---

### Step 3 — Open positions (exits only)

For each holding, at **T** close check **in order**:

- [ ] Catastrophe: low/close ≤ **−30%** vs entry → **sell T+1 open**  
- [ ] Peak &lt; 2× entry and close ≥ **44%** below running peak → **sell**  
- [ ] Peak ≥ 2× entry and close ≥ **24%** below peak → **sell**  
- [ ] **2** months below SMA₂₄ and still **&gt;8%** below entry → **sell**  
- [ ] **3** months below SMA₂₄ while in profit → **sell**

---

### Step 4 — New entries (empty slots only)

Skip if regime OFF or no empty slots.

For each candidate in liquidity top **300**:

**Path A — thrust** (all required):

- [ ] vs 12m high: **−45%** to **−12%**  
- [ ] 3m ret ≥ **+5%** · 6m ≥ **+2%**  
- [ ] 12m ret **−15%** to **+60%**  
- [ ] Vol ratio ≥ **0.88** · above SMA₁₂ · rel mom ≥ **+2%**

**Path B — breakout** (alternative):

- [ ] New 12m high break · above SMA₁₂ · rel mom ≥ **+10%** · 12m ret in band  

**Quality (MCP key ratios):**

- [ ] Exclude if ROE &lt; 0 **and** ROCE &lt; 0  
- [ ] Exclude if P/E &gt; 45 **and** ROCE &lt; 10%  
- [ ] +0.05 score if ROCE or ROE ≥ **12%**

**Score:**

```text
score = ret_3 + 0.12×rel_mom_12 + 0.08×base_depth + quality_boost
```

- [ ] Score ≥ **0.07**  
- [ ] Pick highest scores until slots full; **equal weight** within **95%** gross

---

### Step 5 — Log

- [ ] Note entries/exits and regime state  
- [ ] Optional: compare book to `multibagger_current_setups_keyratios.csv` after MCP refresh

---

## Quick profile switch

| Goal | Use | Min score | Leg / book risk |
|------|-----|----------:|-----------------|
| **Tail / 5× hunting** | Runner (this sheet) | 0.07 | −30% leg, −28% book |
| **Tighter losses** | Launch Base Guard | 0.12 | −20% leg, −12% book |

```bash
python scripts/simulate_conviction_peak_book_100k.py   # runner backtest
python scripts/simulate_launch_base_book_100k.py       # guard backtest
```