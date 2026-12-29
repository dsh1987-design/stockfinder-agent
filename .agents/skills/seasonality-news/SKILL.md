---
name: seasonality-news
description: >-
  Evaluates a stock's 10-year same-month historical seasonality (win rate, median
  return, average return, best/worst year) and checks recent stock-specific news and
  catalysts (earnings, order wins, bulk deals, SEBI/governance flags). Contributes
  20 of 100 conviction points (10 Seasonality + 10 News).
---

# Seasonality (10Y) & News Catalyst Skill

Use this skill to score **monthly historical edge** and **current catalyst/event risk**
for every shortlisted Breakout and Value Buy candidate.

## Part A — 10-Year Same-Month Seasonality (Max **10 / 100 Points**)

Run [`scripts/seasonality.py`](../../../scripts/seasonality.py) on monthly OHLCV history
(via `yfinance` `.NS` or Zerodha Kite CLI) for the target calendar month (default:
current/upcoming trading month, up to the last **10 completed years**).

Metrics to report for every stock:
- **Sample size (`N` years)**: How many of the last 10 years have complete data (flag `< 6` years as *limited history*).
- **Win Rate (%)**: Percentage of years with a positive close-to-close return in that month.
- **Median Return (%)** & **Average Return (%)**
- **Best Year (%)** & **Worst Year (%)**

### Scoring Rubric (/10 pts)

- **9–10 pts**: Win rate ≥ 70%, median return ≥ +3.0%, no catastrophic tail risk (worst > −12%) and `N >= 6`
- **7–8 pts**: Win rate 60–69% with positive median return ≥ +1.5%
- **5–6 pts**: Win rate 50–59% or mixed median (0% to +1.5%)
- **2–4 pts**: Win rate 35–49% or negative median
- **0–1 pts**: Chronically weak month (win rate < 35% and median < −2%)

*(When `N < 6`, cap positive score proportionally and add a `Low-Sample` tag.)*

## Part B — Stock News & Catalyst Check (Max **10 / 100 Points**)

Search recent news (last **14 days** for Short-Term; last **30 days** for Long-Term)
using web search (plus NSE corporate announcements if reachable). Check:

- **Positive Catalysts**: Strong quarterly earnings / guidance raise, major order wins,
  capacity expansion / product launches, FII/DII/promoter buying, analyst upgrades,
  sector PLI/policy tailwinds.
- **Risk / Red Flags**: Pending earnings within 2–3 sessions (gap risk), SEBI/ED/tax
  notices, promoter pledging/selling, auditor resignation, weak guidance, block-deal
  overhang, or **NSE F&O Ban (`⚠️ F&O Ban`)**.

### Scoring Rubric (/10 pts)

- **9–10 pts**: High-impact confirmed positive catalyst(s) + zero red flags
- **7–8 pts**: Mildly positive news / upgrades / clean operational updates
- **5–6 pts**: Neutral / no material news (baseline clean stock)
- **2–4 pts**: Mixed news or near-term event uncertainty (e.g., results tomorrow)
- **0–1 pts**: Material negative news, governance flag, or earnings miss

## Output Rule

For every stock, attach a concise one-line summary:
- `10Y [Month]: 7/10 up (70%), med +3.8%, avg +4.1% (worst -5.2%) -> 9/10`
- `News: Won ₹1,200 Cr order; Q3 due next month -> 8/10`
