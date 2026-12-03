# Intraday 1-minute research

Modular package: `src/quant/research/intraday_1m/`

## Run

**1-minute panel (32 hypotheses):**

```bash
PYTHONPATH=src python scripts/run_intraday_1m_discovery.py --leverage 4 --slip-bps 3
```

Reports: `research/reports/intraday_1m_*.md`

**Daily panel (30 hypotheses, 2011–2026):**

```bash
PYTHONPATH=src python scripts/run_daily_discovery.py --slip-bps 5
```

Report: `research/reports/daily_discovery_research_log.md`  
Candidate playbook: `strategies/daily_sma200_bounce_trade_rules.md`

## Splits (chrono)

| Split | Period |
|-------|--------|
| Train | 2026-01-01 … 2026-06-30 |
| Val | 2026-07-01 … 2026-09-15 |
| Test | 2026-09-16 … 2026-11-30 |

## Integrity

- 32 hypotheses pre-specified in `hypotheses.py` (not tuned on test).
- Signal at bar close; fill next open; same-bar stop/target → stop first.
- India MIS costs via `explosive_research.transaction_cost`.