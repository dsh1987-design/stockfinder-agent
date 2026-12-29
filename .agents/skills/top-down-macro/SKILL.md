---
name: top-down-macro
description: >-
  Performs the mandatory Top-Down Market Analysis pipeline (Global Indices -> Indian
  Indices -> Sectoral Analysis) to compute the macro conviction points (30 of 100 pts)
  and classify the market regime (Bullish / Caution / Bearish). Use before running
  breakout or value buy stock scans.
---

# Top-Down Macro Analysis Skill

Execute this skill **first** in every stock discovery run so individual stocks are
evaluated inside the right market and sectoral tailwind.

## Scope & Point Allocation (30 / 100 Points)

All thresholds and weights are stored in [`config/scanner_config.json`](../../../config/scanner_config.json)
and benchmark tickers in [`config/universe.json`](../../../config/universe.json).

### 1. Global Indices & Macro Cues (Max **5 pts**)

Check trend vs. 20 EMA, 5-day momentum, and key macro risk indicators:
- **US Equities**: S&P 500 (`^GSPC`), Nasdaq (`^IXIC`), Dow Jones (`^DJI`)
- **Asia & Europe**: Nikkei 225 (`^N225`), Hang Seng (`^HSI`), DAX (`^GDAXI`)
- **Macro Headwinds (inverse)**: DXY (`DX-Y.NYB`), US 10Y Yield (`^TNX`), Brent Crude (`BZ=F`)

Scoring:
- **5 pts**: ≥ 70% favorable (US/Asia above 20 EMA; DXY/Yields/Crude stable or easing)
- **3–4 pts**: Mixed global cues (50–69% favorable)
- **1–2 pts**: Weak / risk-off cues (< 50% favorable)
- **0 pts**: Acute global shock / broad breakdown

### 2. Indian Indices & Volatility (Max **10 pts**)

Evaluate **Monthly (`1M`), Weekly (`1W`), and Daily (`1D`)** alignment for:
- **NIFTY 50** (`^NSEI`, weight 0.45)
- **NIFTY Bank** (`^NSEBANK`, weight 0.25)
- **NIFTY Midcap 100** (`^CNXMID`, weight 0.15)
- **NIFTY Smallcap 100** (`^CNXSC`, weight 0.05)
- **India VIX** (`^INDIAVIX`, weight 0.10, inverse: rising sharply or > 20 penalizes)

Also cross-check via web search (when live) for recent FII/DII cash flow trend.

Scoring:
- **8–10 pts**: NIFTY 50 & Bank above 20 EMA on `1D`/`1W`/`1M`, RSI > 50, India VIX calm (< 16)
- **5–7 pts**: Sideways / consolidation or mixed breadth
- **2–4 pts**: NIFTY < 20 EMA daily with weakening breadth (**Caution**)
- **0–1 pts**: NIFTY below 20/50 EMA weekly + VIX spike (**Bearish**)

### 3. Sectoral Relative Strength Analysis (Max **15 pts** per stock's sector)

Rank all 12 NSE sector indices (`IT`, `BANK`, `AUTO`, `PHARMA`, `FMCG`, `METAL`,
`ENERGY`, `REALTY`, `INFRA`, `PSU_BANK`, `MEDIA`, `FIN_SERVICE`) on:
- Price vs. 20 EMA across **`1M`, `1W`, `1D`**
- 1M & 3M **Relative Strength (RS)** vs. NIFTY 50
- Sector RSI(14) & ADX(14) momentum

Per-stock sector points:
- **13–15 pts**: Top-3 leading sector; bullish across `1M`/`1W`/`1D` and outperforming NIFTY 50
- **9–12 pts**: Constructive sector (above `1W`/`1D` 20 EMA or rising RS)
- **5–8 pts**: Neutral / range-bound sector
- **0–4 pts**: Lagging / distribution sector

## Regime Rule — Reduce & Flag (No Hard Hide)

Compute the combined macro health ratio (`(Global + India) / 15`):
- **Bullish** (`≥ 0.45` — normal): `0` penalty points.
- **Caution** (`0.30 – 0.44`): Flag `⚠️ CAUTION REGIME` in the report banner and subtract **4 pts** from total scores.
- **Bearish** (`< 0.30`): Flag `🔴 BEARISH REGIME` and subtract **8 pts** from total scores.

Even in Caution/Bearish regimes, **do not hide** high-relative-strength Breakouts or
Value Buy setups—surface them clearly with reduced scores and tighter position-sizing notes.

## Output Format

Emit a compact **Top-Down Macro Banner** before stock tables:
- Global cues table (symbol, % 1W, vs 20 EMA, status dot)
- Indian indices MTF table (`1M` / `1W` / `1D` trend, RSI, VIX)
- Ranked Sector Heatmap (Top 3 leading, Neutral, Bottom 3 lagging)
- Final Regime Tag (`BULLISH` / `CAUTION` / `BEARISH`) & Macro Penalty Applied
