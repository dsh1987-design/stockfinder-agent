---
name: supertrend-backtest
description: >-
  Standalone workflow to fetch 5-year daily (and 2-year hourly resampled to 4H) OHLCV
  candles from Yahoo Finance v8 Chart API and backtest Supertrend(10,3) and Supertrend(10,4)
  across BTC/USD, ETH/USD, Natgas/USD (NG=F), and XAU/USD (GC=F) for all strategy
  combinations (Long+Short Stop-and-Reverse, Long Only, Short Only) and timeframes
  (1D 5Y, 1W 5Y, 4H 2Y, and 1W-Filter + 1D-Entry MTF). Generates rich JSON metrics,
  equity/drawdown curves, yearly/monthly heatmaps, trade logs, and serves the
  interactive /supertrend-backtest dashboard page.
---

# Supertrend Multi-Asset Backtest Skill (`BTC/USD`, `ETH/USD`, `Natgas/USD`, `XAU/USD`)

Use this skill whenever running, updating, comparing, or extending the **Supertrend(10, 3)**
and **Supertrend(10, 4)** crossover backtests for Crypto & Commodities.

## 1. Instruments & Authoritative Data Feeds

Fetched via the Yahoo Finance v8 Chart API (`requests`, zero auth required):

| Label | Yahoo Ticker | Asset Class | 5Y Daily Window | 2Y 4H Window | Fee Model (per side) |
| :--- | :--- | :--- | :--- | :--- | :---: |
| **BTC/USD** | `BTC-USD` | Crypto (24/7) | `5y / 1d` (~1,826 bars) | `2y / 1h → 4H` | `0.05%` (`0.10%` RT) |
| **ETH/USD** | `ETH-USD` | Crypto (24/7) | `5y / 1d` (~1,826 bars) | `2y / 1h → 4H` | `0.05%` (`0.10%` RT) |
| **Natgas/USD** | `NG=F` | Commodity Futures | `5y / 1d` (~1,260 bars) | `2y / 1h → 4H` | `0.025%` (`0.05%` RT) |
| **XAU/USD** | `GC=F` | Gold Futures proxy* | `5y / 1d` (~1,260 bars) | `2y / 1h → 4H` | `0.025%` (`0.05%` RT) |

*\*Yahoo returns HTTP 404 for spot `XAUUSD=X`; `GC=F` (COMEX Gold Futures) is used as the authoritative proxy and explicitly disclosed in reports.*

## 2. Exact Supertrend Formula (Zero Look-Ahead Bias)

Standard TradingView-aligned Supertrend `(period, multiplier)` on completed bars:

1. `TR_t = max(High_t - Low_t, |High_t - Close_{t-1}|, |Low_t - Close_{t-1}|)`
2. `ATR_t` = Wilder's smoothed ATR of length `period` (default `10`).
3. `HL2_t = (High_t + Low_t) / 2`
4. `BasicUpper_t = HL2_t + multiplier * ATR_t`
   `BasicLower_t = HL2_t - multiplier * ATR_t`
5. Final bands ratchet monotonically within trends:
   - `FinalUpper_t = BasicUpper_t` if `(BasicUpper_t < FinalUpper_{t-1} OR Close_{t-1} > FinalUpper_{t-1})` else `FinalUpper_{t-1}`
   - `FinalLower_t = BasicLower_t` if `(BasicLower_t > FinalLower_{t-1} OR Close_{t-1} < FinalLower_{t-1})` else `FinalLower_{t-1}`
6. Direction flip (`+1` Bullish, `-1` Bearish):
   - From Bearish (`-1`) → Bullish (`+1`) when `Close_t > FinalUpper_t` (using prior bar's trailing resistance).
   - From Bullish (`+1`) → Bearish (`-1`) when `Close_t < FinalLower_t`.
7. **Zero Look-Ahead**: Signals are evaluated strictly on **completed bar closes**. For the `1W Filter + 1D Entry` MTF combo, daily bar `t` reads only the **last completed prior week**'s Supertrend direction.

## 3. All Combinations Tested (120 Total Combos)

- **Parameters**: `Supertrend(10, 3)` and `Supertrend(10, 4)`
- **Modes** (per user instruction: bullish crossover buy, bearish crossover sell/exit):
  - **`sar` (Long + Short Stop-and-Reverse)**: Buy Long on Bullish flip; close Long & Sell Short on Bearish flip; cover Short & Buy Long on Bullish flip.
  - **`long_only`**: Buy Long on Bullish flip; exit to cash on Bearish flip.
  - **`short_only`**: Sell Short on Bearish flip; cover to cash on Bullish flip.
- **Timeframes**:
  - `1D` (Daily, full **5 years**)
  - `1W` (Weekly, full **5 years** resampled from daily)
  - `4H` (4-Hour, **~2 years** resampled from Yahoo `2y/1h` max limit)
  - `1H` (Hourly, **~2 years** max Yahoo `2y/1h` limit)
  - `1W+1D` (MTF: Weekly Supertrend trend filter + Daily Supertrend crossover entry/exit, **5 years**)

## 4. Required Insights & Metrics

For every combination (starting equity `$10,000`, compounded):
- Gross Return %, **Net Return %** (after RT fees), Buy & Hold %, Alpha vs B&H %
- **CAGR %**, Annualized Volatility %, **Sharpe Ratio**, **Sortino Ratio**, **Calmar Ratio**
- **Max Drawdown %**, Average Drawdown %, Max Losing Streak, Avg Holding Bars / Days
- Total Trades, Long vs Short Trades, **Win Rate %**, Avg Win %, Avg Loss %, **Profit Factor**, Expectancy %
- **Equity Curve** vs Buy & Hold, **Underwater Drawdown Curve**, **Yearly Return Table**, **Monthly Return Heatmap (`Year × Jan–Dec`)**, **Price + Supertrend Overlay Chart**, and **Trade-by-Trade Log**

## 5. Reproducible Command

```bash
python3 scripts/backtest_supertrend.py
```

Writes `reports/supertrend_backtest.json`, which immediately powers the `/supertrend-backtest` page on the hosted web dashboard.
