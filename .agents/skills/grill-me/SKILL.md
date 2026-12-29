---
name: grill-me
description: >-
  Conducts a structured, interactive multi-round interview to resolve design decisions,
  thresholds, data sources, scoring weights, and risk-management rules before creating
  or modifying stock scanner skills and repository workflows. Use when setting up a new
  scanner, tuning criteria for breakout/value/seasonal scanners, or aligning on ambiguous
  trading requirements with the user.
---

# Grill Me — Interactive Scanner Design Interview

Use this skill whenever creating, customizing, or refining a stock scanner skill or
project workflow so that every threshold, weighting, data source, and output format
reflects the user's actual trading style rather than guessed defaults.

## Interview Principles

1. **Ask in Focused Rounds (3–5 questions per round)**: Never dump 15 questions at once.
   Start with high-level architecture (universe, data sources, output format), then drill
   into domain rules (indicators, fundamentals, seasonality, news, scoring, SL/target).
2. **Offer Concrete Defaults**: Prefix your recommended option with `(Recommended)` and
   provide crisp trade-offs so the user can accept quickly or customize via write-in.
3. **Use Interactive Question Tools When Available**: Prefer `ask_question` for
   multiple-choice / multi-select decisions. Do not include an "Other" option if the UI
   already supplies a write-in field.
4. **Resolve Downstream Dependencies**: Walk down the decision tree—once a choice is
   made (e.g., data source or trading horizon), adapt the next round's questions to it
   instead of asking redundant or irrelevant questions.
5. **Confirm & Persist Decisions**: After the final round, summarize every confirmed
   decision in a compact specification table and update the target skill's `SKILL.md`
   (and any config files such as `config/scoring_weights.json` or `config/universe.json`).

## Standard Scanner Setup Interview Checklist

When setting up or modifying a stock finder scanner, ensure the following decisions
are explicitly confirmed:

### Round 1 — Foundations & Architecture
- **Market Universe & Liquidity**: Which stocks to scan (e.g., NIFTY 50, NIFTY 200,
  NIFTY 500, F&O segment, or custom watchlist) and minimum average daily turnover/price.
- **Data Sources**: Primary sources for OHLCV candles, 10-year monthly seasonality,
  global/sector indices, fundamentals, and stock news (e.g., `yfinance`, Zerodha Kite CLI,
  Screener.in / NSE feeds, web search).
- **Scanner & Implementation Style**: Prompt-only agent skills vs. hybrid skills backed
  by executable Python scripts (`scripts/`) for indicator math, seasonality, and scoring.
- **Categorization & Output Format**: How short-term vs. long-term breakout & value picks
  are sectioned, Cash vs. F&O indicator badges, and output format (Markdown report,
  interactive HTML dashboard, JSON/CSV).

### Round 2 — Strategy Criteria, Scoring & Risk Rules
- **Top-Down Gatekeepers**: How Global indices and Indian indices filter or scale
  conviction (e.g., skip longs in severe downtrends vs. reduce score only).
- **Technical Criteria (Breakout / Momentum)**: Exact rules for Price Action, RSI,
  Bollinger Bands, 20 EMA (plus optional 50/200 EMA), ADX, and volume surge.
- **Fundamental Criteria (Value Buy)**: Valuation and quality filters (P/E vs. sector,
  PEG, ROCE/ROE, Debt/Equity, EPS/sales growth, margin of safety, promoter holding).
- **Seasonality Window**: How to score last 10 years of same-month returns (win rate %,
  median return %, consistency threshold, handling younger listings with <10 years).
- **News & Catalysts**: Lookback window (e.g., 7/14/30 days) and positive/negative
  triggers (earnings, order wins, bulk deals, SEBI/governance flags).
- **Rating Rubric Weights (100-point scale)**: Relative points for Global, Indian Index,
  Sector, 10Y Seasonality, News, and Technical/Fundamental setup; tier cutoffs (e.g.,
  A+ / A / B / Watchlist).
- **Target & Stop-Loss Rules**: Method for Entry, SL, Target 1/2/3 (ATR multiples,
  swing/structure levels, pattern measured move, 20 EMA trail, min Risk:Reward),
  differentiated for Short-Term vs. Long-Term.

## Output Handoff

Once all decisions are locked:
1. Write or update the relevant skill(s) under `.agents/skills/<scanner-name>/SKILL.md`.
2. Persist shared scoring weights and indicator parameters in a central config file (or
   skill `references/`) so all scanners stay consistent.
3. Update `AGENTS.md` / `README.md` with the revised scanner matrix and usage commands.
