# Chartink Pre-Filter Scanner Clauses

Use these ready-to-paste [Chartink](https://chartink.com/screener/) filter definitions
to quickly narrow the **NIFTY 500** segment before running full Python MTF (`1M`, `1W`,
`1D`), 10-year seasonality, news, and 100-point scoring checks.

> **Segment**: Select `Nifty 500` in Chartink's **"Stock passes all of the following filters in"** dropdown.
> **Optional Browser/Playwright Workflow**: When web/browser access is enabled, open Chartink's screener page, apply the matching clause list below, export the resulting CSV tickers, and feed them into:
> ```bash
> python3 scripts/run_scan.py --symbols TICKER1,TICKER2,... --html
> ```

---

## 1. Short-Term Breakout (1–4 weeks)

Matches the Balanced Breakout preset in [`config/scanner_config.json`](../config/scanner_config.json):

```text
Segment: Nifty 500  (passes ALL)
- Latest Close > 50
- Latest Close > Latest EMA (close, 20)
- Latest RSI (14) >= 55
- Latest RSI (14) <= 74
- Weekly RSI (14) >= 50
- Monthly RSI (14) >= 50
- Latest ADX (14) >= 20
- Latest ADX (14) > 1 day ago ADX (14)
- Latest Volume > Latest SMA (volume, 20) * 1.5
- Latest Close >= Latest Max (20, Latest High) * 0.97
```

*(Optional BB Squeeze add-on:)*
```text
- Latest Close > Latest Upper Bollinger Band (20, 2)
  OR (Latest Upper Bollinger Band (20, 2) - Latest Lower Bollinger Band (20, 2))
     <= 1 day ago (Upper BB - Lower BB) * 1.05
```

---

## 2. Long-Term Breakout (3–18+ months)

Full **Monthly / Weekly / Daily** EMA + RSI alignment near 52-week highs:

```text
Segment: Nifty 500  (passes ALL)
- Latest Close > 50
- Latest Close > Latest EMA (close, 20)
- Latest Close > Latest EMA (close, 50)
- Latest Close > Latest EMA (close, 200)
- Weekly Close > Weekly EMA (close, 20)
- Monthly Close > Monthly EMA (close, 20)
- Monthly RSI (14) >= 55
- Weekly RSI (14) >= 52
- Weekly RSI (14) <= 72
- Latest RSI (14) >= 52
- Latest RSI (14) <= 75
- Latest ADX (14) >= 20
- Latest Volume > Latest SMA (volume, 20) * 1.3
- Latest Close >= 1 day ago Max (250, High) * 0.92
```

---

## 3. Short-Term Value Buy (MTF RSI 60 / 40 Reversal)

Strong structural trend (**Monthly RSI > 60**) pulling back into the **~40 Daily RSI**
reversal zone:

```text
Segment: Nifty 500  (passes ALL)
- Latest Close > 50
- Monthly RSI (14) > 60
- Monthly Close > Monthly EMA (close, 20)
- Weekly RSI (14) >= 45
- 1 day ago RSI (14) >= 35
- 1 day ago RSI (14) <= 48
- Latest RSI (14) > 1 day ago RSI (14)
- Latest Close > Latest Open
```

*(Optional toggle if you strictly require Daily RSI already > 60 too: replace the two `1 day ago RSI` lines with `Latest RSI (14) > 60` and `5 days ago RSI (14) <= 50`.)*

---

## 4. Long-Term Value Buy (Quality Uptrend Pullback + Optional Fundamentals)

```text
Segment: Nifty 500  (passes ALL)
- Latest Close > 50
- Monthly RSI (14) > 60
- Monthly Close > Monthly EMA (close, 20)
- Weekly Close > Weekly EMA (close, 50)
- Latest Close > Latest EMA (close, 200)
- 3 days ago Min (5, Daily RSI (14)) >= 35
- 3 days ago Min (5, Daily RSI (14)) <= 48
- Latest RSI (14) > 1 day ago RSI (14)
- Latest Low <= Latest Lower Bollinger Band (20, 2) * 1.03
```

**Optional Fundamental Overlay (Screener.in / Chartink Atlas)**:
- `P/E <= Sector Avg` or `PEG <= 1.5`
- `ROCE >= 15%`, `ROE >= 12%`
- `Debt/Equity <= 0.8` (exclude Banks/NBFCs)
- `3Y EPS Growth >= 10%`, `3Y Sales Growth >= 8%`

---

## 5. Multi-Year Cup Breakout (≥ 1 Year)

Pre-filter stocks breaking above their 52-week / multi-year highs (run Python
[`scripts/indicators.py`](../scripts/indicators.py) afterwards to compute the exact
**Breakout Years** — e.g., `2 yrs`, `5 yrs` — and reject anything `< 1.0` year):

```text
Segment: Nifty 500  (passes ALL)
- Latest Close > 50
- Latest Close >= 1 day ago Max (250, High)
- Monthly Close > Monthly EMA (close, 20)
- Weekly Close > Weekly EMA (close, 20)
- Monthly RSI (14) >= 55
- Latest Volume > Latest SMA (volume, 20) * 1.25
```

*(For 3-year / 5-year Chartink pre-screening, substitute `Max (750, High)` for ~3 years
or `Max (1250, High)` for ~5 years.)*

---

## 6. Cash / F&O Cross-Check

Chartink does not always mark active MWPL **F&O Ban** status in real time. Always let
[`scripts/universe.py`](../scripts/universe.py) (or manual NSE MWPL check) apply the
authoritative badges: `🔵 F&O` | `🟠 Cash` | `⚠️ F&O Ban`.
