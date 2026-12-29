---
name: breakout-scanner
description: >-
  Finds Short-Term (1–4 weeks) and Long-Term (3–18+ months) Breakout stocks in the
  NSE NIFTY 500 universe using mandatory Monthly (1M), Weekly (1W), and Daily (1D)
  multi-timeframe technical comparison (Price Action, RSI, Bollinger Bands, 20/50/200
  EMA, ADX, Volume), Chartink pre-filter clauses, and Hybrid Structure + ATR Target/SL rules.
---

# Breakout Scanner Skill

Use this skill to discover **Short-Term Breakout** and **Long-Term Breakout** setups
after running [`top-down-macro`](../top-down-macro/SKILL.md).

## Universe & Badges

- **Universe**: NSE **NIFTY 500** (`min_price >= ₹50`, `min_avg_daily_turnover >= ₹5 Cr`).
- **Pre-Filter (Optional Fast Path)**: Run the ready-to-paste Breakout queries in
  [`references/chartink_queries.md`](../../../references/chartink_queries.md) via Chartink
  website (or Playwright/web fetch when enabled) to narrow the shortlist before running
  Python MTF verification.
- **Cash / F&O Badge** (mandatory on every pick):
  - `🔵 F&O` — Active NSE F&O stock
  - `🟠 Cash` — Cash equity only
  - `⚠️ F&O Ban` — In NSE MWPL F&O ban period

## Mandatory Multi-Timeframe Comparison (`1M`, `1W`, `1D`)

For every candidate, compute and **side-by-side compare** across **Monthly, Weekly, and Daily**:
1. **Price Action**: Break above 20D/52W resistance, swing high, or multi-week/month base; close in upper 30% of candle range.
2. **EMA Alignment**:
   - **Short-Term (`1–4 weeks`)**: Close > Daily **20 EMA** (Weekly/Monthly > 20 EMA adds strong confluence points).
   - **Long-Term (`3–18+ months`)**: Close > Daily **20, 50, 200 EMA** AND > Weekly **20 EMA** AND > Monthly **20 EMA** (full MTF alignment).
3. **RSI(14)**:
   - **Short-Term**: Daily RSI **55–74**, Weekly RSI **≥ 50**, Monthly RSI **≥ 50**.
   - **Long-Term**: Daily RSI **52–75**, Weekly RSI **52–72**, Monthly RSI **≥ 55**.
4. **Bollinger Bands (20, 2)**:
   - Either a **BB Squeeze expansion** (bandwidth in bottom 25th percentile over last 120 bars turning wider) OR a clean **upper-band breakout / band-walk**.
5. **ADX(14)**:
   - **ADX ≥ 20 and rising** (`ADX_now > ADX_prev`), confirming trend strength rather than choppy fakeouts.
6. **Volume Confirmation**:
   - **Short-Term**: Breakout volume **≥ 1.5×** 20-day average.
   - **Long-Term**: Volume **≥ 1.3×** 20-day average (or rising weekly accumulation volume).
7. **Proximity to Highs**:
   - **Short-Term**: Within **3%** of 20-day high (or freshly crossing it).
   - **Long-Term**: Within **8%** of 52-week / multi-year high.

## Setup Scoring Rubric (Max **50 / 100 Points**)

| Factor | Max Pts | Full Points Criteria |
| :--- | :---: | :--- |
| MTF Trend & Price Action (`1M`/`1W`/`1D`) | **15** | Higher-highs/lows, clean base breakout, close above 20 EMA across all 3 timeframes (plus 50/200 EMA for LT) |
| RSI Alignment (`1M`/`1W`/`1D`) | **10** | ST: Daily 55–74 & W/M ≥ 50; LT: M ≥ 55, W 52–72, D 52–75, rising slope |
| Bollinger Band Setup | **8** | Squeeze breakout or upper-band breakout without extreme blow-off (> 3 SD) |
| ADX Strength & Slope | **8** | ADX ≥ 20 (bonus ≥ 25) and rising across Daily/Weekly |
| Volume Expansion | **9** | ≥ 1.5× avg (≥ 2.0× gets full points) with bullish close |

Combine with Macro (30 pts), 10Y Seasonality (10 pts), and News (10 pts) via
[`scripts/scoring.py`](../../../scripts/scoring.py).

## Entry, Stop-Loss & Target Rules (Hybrid Structure + ATR)

- **Entry Zone**: Breakout close (or minor retest within 0.5–1.0× ATR). Avoid chasing > 2× ATR above 20 EMA.
- **Stop-Loss (SL)**:
  - **Structure SL**: Below recent swing low / breakout candle low / 20 EMA (whichever is cleaner).
  - **ATR Cap**: Risk per share capped at **`1.5× ATR(14)`** (Short-Term) or **`2.0× ATR(14)`** (Long-Term) so invalidation stays tight.
- **Targets** (Risk `R = Entry - SL`):
  - **Short-Term (1–4 weeks)**: `T1 = 1.5R`, `T2 = 2.5R`, `T3 = 4.0R` (or pattern measured move). **Trail with 20 EMA**.
  - **Long-Term (3–18+ months)**: `T1 = 2.0R`, `T2 = 3.5R`, `T3 = 5.0R` (or major multi-year projection). **Trail with 50 EMA**.

## Required Output Columns

`Badge | Symbol | Sector | Price | MTF (1M/1W/1D) | RSI (M/W/D) | BB / ADX / Vol | Seasonality 10Y | News | Score (/100) & Tier | Entry | SL | T1 / T2 / T3 | Trail`

Always separate results into **two distinct sections**:
1. **Short-Term Breakout (1–4 weeks)**
2. **Long-Term Breakout (3–18+ months)**
