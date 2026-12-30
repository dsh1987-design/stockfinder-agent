# stockfinder-agent

Modular **Indian Stock Finder Agent** for discovering high-probability **Breakout** and **Value Buy** stocks in the **NSE NIFTY 500** universe across **Short-Term (1–4 weeks)** and **Long-Term (3–18+ months)** horizons.

Powered by Antigravity skills (`.agents/skills/`), Chartink query clauses, a central config (`config/scanner_config.json`), and reusable Python scripts for **Multi-Timeframe (`1M`, `1W`, `1D`)** technical analysis, **10-year monthly seasonality**, **100-point scoring**, **Hybrid Structure + ATR Stop-Loss / Target calculation**, and **Markdown + HTML dashboard reporting**.

---

## Features

- **Top-Down Analysis**: Global Indices → Indian Indices → Sectoral Performance → Stock Setup (with Caution scoring reduction in bearish regimes).
- **5 Categorized Sections**:
  1. Short-Term Breakout (1–4 weeks)
  2. Long-Term Breakout (3–18+ months)
  3. Short-Term Value Buy (1–4 weeks)
  4. Long-Term Value Buy (3–18+ months)
  5. **Cup Breakout (≥ 1 year)** — shows exact breakout years (e.g., `5 yrs`), cup depth, and measured move
- **Cash / F&O Color Badges**: `🔵 F&O` | `🟠 Cash` | `⚠️ F&O Ban`
- **Multi-Timeframe Technicals (`1M`, `1W`, `1D`)**: Every indicator (Price Action, RSI(14), Bollinger Bands(20, 2), 20/50/200 EMA, ADX(14), Volume) is computed and compared across **Monthly, Weekly, and Daily** timeframes.
- **10-Year Same-Month Seasonality**: Measures win rate, median return, average return, and best/worst returns for the current/target month over the last 10 years.
- **News & Catalysts**: Incorporates stock-specific news, earnings, order wins, bulk deals, and risk flags.
- **Chartink Pre-Filter Library**: Ready-to-paste Chartink clauses in [`references/chartink_queries.md`](references/chartink_queries.md).
- **Interactive Setup via `grill-me`**: Structured interview skill to tune thresholds, weights, or add new scanners.

---

## 100-Point Technical-Heavy Scoring Rubric

| Component | Max Points | Basis |
| :--- | :---: | :--- |
| Global Indices | **5** | S&P 500, Nasdaq, Dow, Nikkei, Hang Seng, DXY, US 10Y, Brent Crude, Gift/SGX context |
| Indian Indices | **10** | NIFTY 50, NIFTY Bank, NIFTY Midcap 100, NIFTY Smallcap 100, India VIX |
| Sector Performance | **15** | Sector index trend, relative strength vs. NIFTY 50, breadth |
| 10Y Monthly Seasonality | **10** | Last 10 years' same-month win rate, median return, downside containment |
| News & Catalysts | **10** | Earnings, order wins, management/analyst actions, absence of adverse flags |
| Stock Setup (Tech / Optional Fund.) | **50** | MTF (`1M`/`1W`/`1D`) Price Action, RSI, BB, 20/50/200 EMA, ADX, Volume (+ optional GARP/Quality bonus for Value Buy; Cup duration/depth for Cup Breakout) |
| **Total** | **100** | **A+ (80–100) · A (68–79) · B (55–67) · Watchlist (<55)** |

---

## Skills Directory (`.agents/skills/`)

| Skill | Purpose |
| :--- | :--- |
| [`grill-me`](.agents/skills/grill-me/SKILL.md) | Interactive multi-round interview to configure or tune scanners |
| [`top-down-macro`](.agents/skills/top-down-macro/SKILL.md) | Global → Indian → Sectoral analysis, regime tagging, macro points (30 pts max) |
| [`breakout-scanner`](.agents/skills/breakout-scanner/SKILL.md) | ST & LT Balanced Breakout scanner across `1M`/`1W`/`1D` + Chartink + Target/SL |
| [`value-buy-scanner`](.agents/skills/value-buy-scanner/SKILL.md) | ST & LT Value Buy scanner (RSI 60/40 MTF logic + optional fundamentals) + Target/SL |
| [`cup-breakout-scanner`](.agents/skills/cup-breakout-scanner/SKILL.md) | Multi-year Cup Breakout scanner (min 1 year; reports exact years since prior high) |
| [`supertrend-backtest`](.agents/skills/supertrend-backtest/SKILL.md) | 5Y multi-asset Supertrend(10,3) & (10,4) backtester for BTC, ETH, Natgas, XAU |
| [`seasonality-news`](.agents/skills/seasonality-news/SKILL.md) | 10-year same-month seasonality analysis + stock news & catalyst scoring |
| [`stockfinder-orchestrator`](.agents/skills/stockfinder-orchestrator/SKILL.md) | End-to-end master workflow producing the 5-section Markdown & HTML reports |

---

## Quick Start

### 1. Install Dependencies

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Run a Scan

```bash
# Quick demo/offline synthetic smoke scan (generates Markdown + HTML report)
python3 scripts/run_scan.py --demo --html

# Live yfinance scan on the curated NIFTY 500 seed list (or NSE live CSV)
python3 scripts/run_scan.py --universe nifty500 --max-stocks 60 --month 1 --html

# Scan specific symbols and include manual news scores
python3 scripts/run_scan.py --symbols RELIANCE,TCS,HDFCBANK,ICICIBANK,INFY,LT --html
```

### 3. Launch the Multi-Page Web Dashboard

```bash
uvicorn webapp.app:app --host 0.0.0.0 --port 8080 --reload
```

Open `http://localhost:8080` for all 7 pages:
- `/` — Executive Overview & Top-Down Macro (Sector RS chart, heatmap, global cues, Indian MTF indices)
- `/breakouts` — Short-Term & Long-Term Breakout scanners (sortable tables, filters, CSV export)
- `/value-buy` — Short-Term & Long-Term Value Buy scanners (MTF RSI 60/40, optional fundamentals, CSV export)
- `/cup-breakouts` — Multi-Year Cup Breakout scanner (`≥ 1 year`, breakout years bar chart, depth vs score scatter)
- `/insights` — Strategy comparison, 10Y seasonality scatter, Cash/F&O/Ban donut, MTF alignment & tier charts
- `/supertrend-backtest` — **Supertrend(10,3) & (10,4)** backtest across `BTC/USD`, `ETH/USD`, `Natgas/USD`, `XAU/USD` (`1D 5Y`, `1W 5Y`, `4H 2Y`, `1H 2Y`, `1W+1D MTF` — all 120 combos, equity/drawdown/overlay charts, monthly heatmap, trade log, CSV export)
- `/stock/<SYMBOL>` — Interactive Candlestick + EMA 20/50/200 + Bollinger Bands + Entry/SL/T1–T3 + Volume + RSI(14) chart, Live TradingView tab, MTF comparison table, and 10Y seasonality bar chart
- `/chartink` — One-click copyable Chartink pre-filter clauses & active `scanner_config.json` rubric

The repository includes a production [`Dockerfile`](Dockerfile) ready for Google Cloud Run deployment.

### 4. Run Smoke Tests

```bash
python3 -m unittest discover -s tests -v
```

---

## Project Layout

```text
stockfinder-agent/
├── AGENTS.md
├── README.md
├── requirements.txt
├── config/
│   ├── scanner_config.json      # Weights, MTF thresholds, SL/Target & badge config
│   └── universe.json            # Indices, sectors, NSE URLs, fallback seed universe
├── .agents/skills/              # Antigravity agent skills
├── references/
│   └── chartink_queries.md      # Ready-to-paste Chartink scanner definitions
├── scripts/
│   ├── indicators.py            # Pure pandas/numpy MTF (1M/1W/1D) indicators
│   ├── seasonality.py           # 10-year same-month seasonal engine
│   ├── scoring.py               # 100-pt rubric + Hybrid Structure/ATR SL & Targets
│   ├── universe.py              # NIFTY 500 loader + Cash/F&O/Ban tagging
│   ├── render_report.py         # Self-contained HTML dashboard renderer
│   └── run_scan.py              # Main CLI scanner & report generator
├── reports/                     # Generated Markdown / JSON / HTML reports
└── tests/
    └── test_smoke.py            # End-to-end smoke & unit tests
```

## Disclaimer

This tool is built strictly for **educational, screening, and research purposes**. It does not constitute SEBI-registered investment advice or automated trade execution. Always verify live prices, corporate actions, F&O ban status, and risk tolerance before taking positions.
