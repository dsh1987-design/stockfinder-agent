---
name: cup-breakout-scanner
description: >-
  Finds multi-year Cup Breakout stocks (minimum 1 year base; never < 1 year) in the
  NSE NIFTY 500 universe where price is breaking above its previous multi-year peak
  high. Reports the exact breakout duration in years (e.g., 5 years, 3.2 years), cup
  depth, ATH status, MTF (1M/1W/1D) indicators, 10Y seasonality, news, and Target/SL.
---

# Cup Breakout Scanner Skill (≥ 1 Year)

Use this skill to discover high-conviction **Multi-Year Cup / Rounding-Base Breakout**
equities across the NSE **NIFTY 500** universe.

## Hard Filter Rule

- **Minimum Breakout Duration: `1.0` Year** (`years_since_peak >= 1.0`).
- **Strictly exclude** any breakout shorter than 1 year (do not include 3-month, 6-month,
  or 9-month cups in this section).
- Always display the exact duration in the **`Breakout (Years)`** column — e.g.:
  - `5 yrs` (or `5.0 yrs`) when breaking a 5-year-old high
  - `3.2 yrs (ATH)` when breaking a 3.2-year cup into all-time highs (in available 10Y data)

## Cup Pattern & Detection Rules

Configured in [`config/scanner_config.json`](../../../config/scanner_config.json) (`cup_breakout_criteria`):

1. **Prior Peak (`rim_price`, `rim_date`)**: Identify the highest unbroken prior peak
   before the recent ~1-month breakout surge (`recent_breakout_bars = 20`), ensuring no
   higher peak occurred closer than `min_years = 1.0` year ago.
2. **Cup Depth**: `(rim_price - cup_low) / rim_price` between **`12%` and `75%`** so
   shallow drift and extreme dead-cat spikes are excluded.
3. **Breakout Zone**: Current close within **`-2%` (near rim) to `+18%` (fresh breakout)**
   of `rim_price`. Tag fresh closes above `rim_price` as `BREAKOUT` and tight tests as `NEAR RIM`.
4. **MTF Confirmation (`1M`, `1W`, `1D`)**: Compare Price Action, RSI(14), Bollinger
   Bands(20, 2), 20/50/200 EMA, ADX(14), and Volume across **Monthly, Weekly, and Daily**.
   Multi-year cup breakouts score highest when **all 3 timeframes are bullish** and
   Monthly RSI ≥ 55.
5. **Rounded U-Shape Verification (Reject V-Spikes & Chop)**:
   - Minimum `bottom_width_pct >= 10%` of bars in the lower 45% of cup depth.
   - Balanced bottom position (`12%–88%` across the base), clean interior (`mid_chop_pct <= 22%`),
     rising right side toward the rim, and minimum shape score `>= 60 / 100` (`Proper U-Cup` / `Rounding Base` / `Wide Cup`).
6. **Mandatory TradingView Chart Verification Step**:
   - After generating the candidate shortlist, open each stock on TradingView
     (`https://www.tradingview.com/chart/?symbol=NSE:<SYMBOL>`, Monthly `1M` & Weekly `1W` view)
     — either via the embedded **TradingView Verify** modal on `/cup-breakouts` or using the
     browser subagent when running an agent scan — to visually confirm it is a **proper rounded cup**
     before finalizing it as verified.
   - Never fabricate a `Verified` status for charts that were not actually inspected; show
     `TV Pending` vs `TV Verified` vs `TV Rejected`.
7. **Volume Confirmation**: Breakout volume `≥ 1.25×` 20-day average (higher score at `≥ 1.5×–2.0×`).

## Setup Scoring Rubric (Max **50 / 100 Points**)

| Factor | Max Pts | Full Points Criteria |
| :--- | :---: | :--- |
| Cup Duration (Years) | **15** | `≥ 5 yrs` = 15 pts · `3–5 yrs` = 12 pts · `2–3 yrs` = 9 pts · `1–2 yrs` = 6 pts (bonus +ATH) |
| Cup Quality & Rim Proximity | **10** | Clean `20%–55%` depth, fresh breakout (`0%–8%` above rim, not overextended) |
| MTF Trend & RSI (`1M`/`1W`/`1D`) | **12** | Price > 20 EMA across `1M`/`1W`/`1D`, Monthly RSI ≥ 55, Weekly/Daily momentum aligned |
| Bollinger Band & ADX | **6** | BB upper expansion/squeeze + ADX ≥ 20 and rising |
| Volume Confirmation | **7** | `≥ 1.5×–2.0×` 20D avg volume with strong bullish close |

Combine with Macro (**30 pts**), 10Y Seasonality (**10 pts**), and News (**10 pts**),
applying the regime penalty (`CAUTION −4`, `BEARISH −8`) when triggered.

## Trade Levels (Hybrid Structure + ATR + Cup Projection)

- **Entry Zone**: Breakout close above `rim_price` (or retest of `rim_price`).
- **Stop-Loss (SL)**: Below breakout base/handle low or 50 EMA, capped at **`2.0× ATR(14)`** (Long-Term horizon).
- **Targets**: `T1 = 2.0R`, `T2 = 3.5R`, `T3 = 5.0R` (also display **Cup Measured Move** = `rim_price + (rim_price - cup_low)` as reference).
- **Trailing SL**: **50 EMA**.

## Required Output Columns

`Badge | Symbol | Sector | Breakout (Years) | Prev Peak / Cup Depth | Price | MTF (1M/1W/1D) | RSI (M/W/D) | Vol / ADX | 10Y Seasonality | News | Score & Tier | Entry | SL | T1 / T2 / T3 | Trail`
