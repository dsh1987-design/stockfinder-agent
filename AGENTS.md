# stockfinder-agent

Instructions and workspace rules for AI agents operating inside `dsh1987-design/stockfinder-agent`.

## Mission

Identify high-probability **Breakout** and **Value Buy** Indian equities (NSE **NIFTY 500** universe with minimum liquidity filters) across **Short-Term (1–4 weeks)** and **Long-Term (3–18+ months)** horizons, using disciplined top-down analysis, multi-timeframe technical comparison (**Monthly `1M`, Weekly `1W`, Daily `1D`**), 10-year same-month seasonality, news catalysts, and structured Entry / Stop-Loss / Target plans.

## Mandatory Analysis Pipeline

Every full scan follows this sequence:

1. **Top-Down Macro Check** ([`top-down-macro`](.agents/skills/top-down-macro/SKILL.md)):
   `Global Indices -> Indian Indices -> Sectoral Analysis -> Stock Analysis`.
   In bearish regimes, **reduce conviction points and flag Caution** (never silently hide top relative-strength setups or Value Buy candidates).
2. **Multi-Timeframe Technicals (`1M`, `1W`, `1D`)**:
   Always evaluate and compare Price Action, RSI(14), Bollinger Bands(20, 2), 20 EMA (plus 50/200 EMA for LT/context), ADX(14), and Volume across **Monthly, Weekly, and Daily** timeframes.
3. **10-Year Monthly Seasonality & News** ([`seasonality-news`](.agents/skills/seasonality-news/SKILL.md)):
   Measure historical same-month return consistency over the last 10 years, and inspect stock-specific news/catalysts over the last 14–30 days.
4. **Strategy Scanners** (optional Chartink pre-filtering via [`references/chartink_queries.md`](references/chartink_queries.md)):
   - [`breakout-scanner`](.agents/skills/breakout-scanner/SKILL.md): Balanced Breakout preset across `1M`, `1W`, `1D`.
   - [`value-buy-scanner`](.agents/skills/value-buy-scanner/SKILL.md): Multi-timeframe RSI range-shift (Monthly RSI > 60, Weekly/Daily compared, Daily reversing near 40 RSI) + **optional** GARP/Quality fundamentals.
   - [`cup-breakout-scanner`](.agents/skills/cup-breakout-scanner/SKILL.md): Multi-year Cup / rounding-base breakouts (**minimum 1 year**; displays exact years since previous peak high, e.g., `5 yrs`).
5. **100-Point Rating Rubric** ([`config/scanner_config.json`](config/scanner_config.json)):
   - Global Indices: **5 pts**
   - Indian Indices: **10 pts**
   - Sector Performance: **15 pts**
   - 10Y Monthly Seasonality: **10 pts**
   - News & Catalysts: **10 pts**
   - Technicals / Optional Fundamentals Setup: **50 pts**
6. **Trade Levels (Hybrid Structure + ATR)**:
   - SL below swing low / 20 EMA, capped at `1.5×–2.0× ATR(14)`.
   - Targets `T1 / T2 / T3` at `1:1.5`, `1:2.5`, `1:4.0` R:R (or pattern measured move when tighter/clearer).
   - Trailing SL: **20 EMA** (Short-Term) / **50 EMA** (Long-Term / Cup Breakout).

## Cash / F&O Status Badges

Mark every stock row with exactly one primary indicator badge:

| Badge | Meaning |
| :--- | :--- |
| 🔵 **F&O** | Available in NSE Futures & Options segment (cash + derivatives) |
| 🟠 **Cash** | Cash-market equity only (no active F&O contract) |
| ⚠️ **F&O Ban** | F&O eligible stock currently in NSE MWPL F&O ban period (cash only until lifted) |

## Report Categorization

Always present final results with:
1. **Top-Down Macro Banner** (Global, Indian Indices, Sector Heatmap, Regime Tag)
2. **Short-Term Breakout** (1–4 weeks)
3. **Long-Term Breakout** (3–18+ months)
4. **Short-Term Value Buy** (1–4 weeks)
5. **Long-Term Value Buy** (3–18+ months)
6. **Cup Breakout** (≥ 1 year — shows exact breakout duration in years)

## Interactive Setup & Tuning

Before modifying scanner thresholds, scoring weights, or adding new strategies, use the [`grill-me`](.agents/skills/grill-me/SKILL.md) skill to align with the user in focused multi-round questions.

## Data Sources

- **Yahoo Finance (`yfinance`)**: Global/Indian/Sector indices, OHLCV candles, 10Y monthly history.
- **Zerodha Kite CLI** (optional when authenticated): Live/historical NSE candles and active F&O contract checks.
- **Chartink**: Ready-to-paste scanner clauses ([`references/chartink_queries.md`](references/chartink_queries.md)) for fast web-side pre-filtering.
- **NSE Official Feeds**: NIFTY 500 constituents CSV, F&O lot-size/security list, and F&O ban list.
- **Web Search**: Stock news, earnings dates, order wins, governance flags, and Screener.in fundamental snapshots.

## Safety & Verification Rules

- This repository is for **research and screening only** — never auto-place live orders.
- Always state data timestamps and note clearly when any feed (e.g., Kite CLI, NSE CSV, fundamentals, news) is unavailable or fallback-estimated.
- Keep `config/scanner_config.json` as the single source of truth for scoring weights and indicator thresholds.
