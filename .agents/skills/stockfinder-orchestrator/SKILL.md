---
name: stockfinder-orchestrator
description: >-
  End-to-end master workflow for stockfinder-agent. Coordinates top-down macro analysis,
  NIFTY 500 universe & Cash/F&O/Ban tagging, Chartink pre-filtering, Breakout & Value
  Buy scanners across Monthly/Weekly/Daily timeframes, 10-year monthly seasonality,
  news/catalyst checks, 100-point scoring, Hybrid Structure + ATR SL/Targets, and
  generates the 4-section Markdown + optional self-contained HTML report.
---

# Stock Finder Master Orchestrator

Follow this runbook whenever the user asks to **"find stocks"**, **"run the stock scanner"**,
**"scan NIFTY 500"**, or **"give me today's breakout and value buy picks"**.

## Execution Workflow

1. **Confirm Parameters (if ambiguous)**
   - Default universe: **NIFTY 500** (`min_price >= ₹50`, `min_avg_daily_turnover >= ₹5 Cr`).
   - Target seasonality month: current or upcoming month (e.g., `January` when scanning in late December).
   - If the user wants to customize criteria or weights first, invoke [`grill-me`](../grill-me/SKILL.md).

2. **Step 1 — Top-Down Macro Analysis**
   - Execute [`top-down-macro`](../top-down-macro/SKILL.md).
   - Score Global Indices (`/5`), Indian Indices (`/10`), and Sector RS (`/15`).
   - Determine Regime: `BULLISH` (0 penalty), `CAUTION` (−4 pts), or `BEARISH` (−8 pts).

3. **Step 2 — Universe & Cash/F&O Tagging**
   - Load NIFTY 500 constituents + active F&O list + F&O Ban list via `scripts/universe.py`
     (falling back to `config/universe.json` seed symbols when NSE endpoints are blocked).
   - Badge every stock: `🔵 F&O` | `🟠 Cash` | `⚠️ F&O Ban`.

4. **Step 3 — Optional Chartink Pre-Filter**
   - When web/browser access is available and the user wants broad fast screening across
     all 500 names, use the clauses in [`references/chartink_queries.md`](../../../references/chartink_queries.md)
     on Chartink (or pass the narrowed ticker list via `--symbols`).

5. **Step 4 — Run Scanner Engine (MTF `1M`/`1W`/`1D` + 10Y Seasonality + Scoring)**
   - Run:
     ```bash
     python3 scripts/run_scan.py --universe nifty500 --month <M> --html
     ```
     *(Use `--demo --html` for an offline synthetic verification run, or `--symbols ...` for targeted watchlists.)*
   - Internally this runs:
     - [`scripts/indicators.py`](../../../scripts/indicators.py): `1M`, `1W`, `1D` Price Action, RSI(14), BB(20, 2), EMA(20/50/200), ADX(14), ATR(14), Volume Ratio
     - [`scripts/seasonality.py`](../../../scripts/seasonality.py): 10-year same-month statistics
     - [`scripts/scoring.py`](../../../scripts/scoring.py): 100-pt rubric + Hybrid Structure/ATR Entry, SL, T1/T2/T3, Trail EMA

6. **Step 5 — Enrich Top Candidates with News & Optional Fundamentals**
   - Apply [`seasonality-news`](../seasonality-news/SKILL.md) to the top candidates in
     each of the 4 sections (web search for 14–30 day news, corporate actions, Screener.in
     optional fundamentals).
   - Re-rank final picks once News (`/10`) and optional Fundamental bonus (up to `8` pts
     inside Value Buy's `50` setup pts) are populated.

7. **Step 6 — Deliver Categorized 4-Section Report**
   - Save Markdown report (`reports/scan_<YYYY-MM-DD>.md`), JSON data (`reports/scan_<YYYY-MM-DD>.json`),
     and optional self-contained HTML dashboard (`reports/scan_<YYYY-MM-DD>.html`).
   - Present these exact sections:
     1. **Top-Down Macro Banner** (Global, Indian MTF, Sector Heatmap, Regime Tag)
     2. **Short-Term Breakout** (1–4 weeks)
     3. **Long-Term Breakout** (3–18+ months)
     4. **Short-Term Value Buy** (1–4 weeks)
     5. **Long-Term Value Buy** (3–18+ months)
     6. **Cup Breakout** (≥ 1 year — shows exact breakout years, cup depth & measured move)
   - Include disclaimer that output is for research/screening only (not SEBI-registered advice).
