---
name: value-buy-scanner
description: >-
  Finds Short-Term (1–4 weeks) and Long-Term (3–18+ months) Value Buy pullback/reversal
  stocks in the NSE NIFTY 500 universe using Monthly/Weekly/Daily RSI range-shift
  (Monthly RSI > 60, Daily reversing near 40 RSI), full MTF indicator comparison,
  optional GARP/Quality fundamentals, Chartink clauses, and Hybrid Structure + ATR Target/SL rules.
---

# Value Buy Scanner Skill

Use this skill to discover **high-probability Value Buy setups** (strong secular
uptrend stocks pulling back to tactical value zones) across **Short-Term (1–4 weeks)**
and **Long-Term (3–18+ months)** horizons.

## Core Multi-Timeframe Rule (`1M`, `1W`, `1D`)

Always compute and **compare every indicator across Monthly, Weekly, and Daily**:
Price Action, RSI(14), Bollinger Bands(20, 2), 20/50/200 EMA, ADX(14), and Volume.

### Signature Value-Buy RSI Range-Shift Filter

> **Configured in [`config/scanner_config.json`](../../../config/scanner_config.json) (`value_buy_criteria`):**
- **Monthly (`1M`) RSI(14) > 60** — confirms strong long-term structural momentum / institutional demand (high-profitability leader, not a falling knife).
- **Weekly (`1W`) RSI(14)** — compared side-by-side (healthy pullback zone `45–60+`, strongest when staying `≥ 55–60`).
- **Daily (`1D`) RSI(14) reversing at ~40 RSI zone** — enters the `35–48` support zone and hooks **upward** (`RSI_today > RSI_yesterday`) with bullish candle/price confirmation.
  - *Note*: If the user prefers requiring Daily RSI **already > 60** as well (instead of buying the ~40 RSI reversal dip), toggle `"require_daily_rsi_above_60": true` in `config/scanner_config.json`.

### Additional MTF Technical Confluence

- **Price Action**: Bullish reversal candle (hammer, engulfing, higher-low retest) at horizontal support, 50/200 EMA, or lower Bollinger Band.
- **Bollinger Bands (20, 2)**: Price tapping or reclaiming the lower/middle band on Daily while Monthly stays above the middle band (20 EMA / BB basis).
- **20 / 50 / 200 EMA**: Price holding above Monthly 20 EMA and ideally Daily 200 EMA (for Long-Term value).
- **ADX(14)**: Weakening downside ADX / flattening base turning back up (avoid crashing stocks with spiking bearish ADX > 35).
- **Volume**: Dry-up during the pullback followed by **above-average green-candle volume** on the reversal day.

## Optional Fundamental Quality Enrichment (Bonus, Non-Blocking)

Fundamental filters are **optional** (enabled as a bonus up to **+8 pts** within the
50-pt setup score when Screener.in / `yfinance` data is available — **never block** a
strong technical Value Buy setup solely because a fundamental field is missing):

- Valuation: `P/E <= Sector Avg` or `PEG <= 1.5`
- Capital Efficiency: `ROCE >= 15%` and `ROE >= 12%`
- Balance Sheet: `Debt/Equity <= 0.8` (skip for Banks/NBFCs)
- Growth: Positive 3Y `EPS` (`>= 10%`) & `Sales` (`>= 8%`) growth

## Setup Scoring Rubric (Max **50 / 100 Points**)

| Factor | Max Pts | Full Points Criteria |
| :--- | :---: | :--- |
| MTF RSI Range-Shift (`1M`/`1W`/`1D`) | **16** | Monthly RSI > 60, Weekly holding ≥ 50 (bonus ≥ 60), Daily reversing up from 35–48 (~40) zone |
| Price Action & EMA Support (`1M`/`1W`/`1D`) | **12** | Holding Monthly 20 EMA / Daily 50–200 EMA, bullish reversal candle / higher low |
| Bollinger Band Value Zone | **6** | Daily lower-band touch/reclaim or mid-band bounce; Monthly bullish |
| ADX & Volume Stabilization | **8** | Pullback exhaustion + reversal-day volume pick-up |
| Optional GARP / Quality Fundamentals | **8** | Bonus pts from P/E, PEG, ROCE, ROE, D/E, 3Y growth (redistributed/noted as N/A if unavailable) |

## Chartink Pre-Filter

See [`references/chartink_queries.md`](../../../references/chartink_queries.md) for
ready-to-paste Value Buy (RSI 60/40 MTF pullback) Chartink clauses.

## Entry, Stop-Loss & Target Rules (Hybrid Structure + ATR)

- **Entry Zone**: Bullish reversal close near ~40 Daily RSI / support reclaim (or staggered entry: 50% on reversal, 50% on Daily 20 EMA reclaim).
- **Stop-Loss (SL)**: Below pullback swing low, capped at **`1.5× ATR(14)`** (Short-Term) or **`2.0× ATR(14)`** (Long-Term).
- **Targets** (Risk `R = Entry - SL`):
  - **Short-Term (1–4 weeks)**: `T1 = 1.5R` (often Daily BB upper / prior swing high), `T2 = 2.5R`, `T3 = 4.0R`. **Trail with 20 EMA**.
  - **Long-Term (3–18+ months)**: `T1 = 2.0R`, `T2 = 3.5R`, `T3 = 5.0R`. **Trail with 50 EMA**.

## Required Output Columns

`Badge | Symbol | Sector | Price | MTF (1M/1W/1D) | RSI (M/W/D) | Support / BB / Vol | Fundamentals (Opt.) | Seasonality 10Y | News | Score (/100) & Tier | Entry | SL | T1 / T2 / T3 | Trail`

Always separate results into **two distinct sections**:
1. **Short-Term Value Buy (1–4 weeks)**
2. **Long-Term Value Buy (3–18+ months)**
