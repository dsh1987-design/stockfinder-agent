#!/usr/bin/env python3
"""Multi-asset Supertrend(10,3) & Supertrend(10,4) backtesting engine.

Fetches real historical OHLCV data from Yahoo Finance v8 Chart API for:
  - BTC/USD    (BTC-USD)
  - ETH/USD    (ETH-USD)
  - Natgas/USD (NG=F)
  - XAU/USD    (GC=F, Gold Futures proxy — XAUUSD=X is 404 on Yahoo)

Evaluates all 96 combinations:
  4 instruments × 2 parameter sets ((10,3), (10,4)) × 3 modes (sar, long_only, short_only)
  × 4 timeframes (1D 5Y, 1W 5Y, 4H 2Y, 1W+1D MTF 5Y)

Outputs compact, chart-ready JSON to reports/supertrend_backtest.json for the
interactive /supertrend-backtest dashboard page.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
from typing import Any
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_JSON = ROOT / "reports" / "supertrend_backtest.json"

ASSETS = [
    {
        "id": "BTCUSD",
        "label": "BTC/USD",
        "ticker": "BTC-USD",
        "asset_class": "Crypto",
        "fee_per_side_pct": 0.05,  # 0.10% round-trip
        "bars_per_year": {"1D": 365.0, "1W": 52.0, "4H": 2190.0, "1H": 8760.0, "1W+1D": 365.0},
        "note": "24/7 spot crypto on Yahoo Finance",
    },
    {
        "id": "ETHUSD",
        "label": "ETH/USD",
        "ticker": "ETH-USD",
        "asset_class": "Crypto",
        "fee_per_side_pct": 0.05,
        "bars_per_year": {"1D": 365.0, "1W": 52.0, "4H": 2190.0, "1H": 8760.0, "1W+1D": 365.0},
        "note": "24/7 spot crypto on Yahoo Finance",
    },
    {
        "id": "NATGAS",
        "label": "Natgas/USD",
        "ticker": "NG=F",
        "asset_class": "Commodity",
        "fee_per_side_pct": 0.025,  # 0.05% round-trip
        "bars_per_year": {"1D": 252.0, "1W": 52.0, "4H": 1512.0, "1H": 5796.0, "1W+1D": 252.0},
        "note": "Henry Hub Natural Gas Futures (NG=F); includes contract roll gaps",
    },
    {
        "id": "XAUUSD",
        "label": "XAU/USD",
        "ticker": "GC=F",
        "asset_class": "Commodity",
        "fee_per_side_pct": 0.025,
        "bars_per_year": {"1D": 252.0, "1W": 52.0, "4H": 1512.0, "1H": 5796.0, "1W+1D": 252.0},
        "note": "COMEX Gold Futures proxy (GC=F); spot XAUUSD=X unavailable (404) on Yahoo",
    },
]

PARAMS = [(10, 3.0), (10, 4.0)]
MODES = [
    ("sar", "Long + Short (SAR)"),
    ("long_only", "Long Only"),
    ("short_only", "Short Only"),
]
INITIAL_CAPITAL = 10000.0


@dataclass(frozen=True)
class Candle:
    ts: int
    label: str
    year: int
    month: int
    week_key: tuple[int, int]
    open: float
    high: float
    low: float
    close: float
    volume: float


def fetch_yahoo_candles(ticker: str, rng: str, interval: str) -> tuple[list[Candle], float | None]:
    import requests  # type: ignore

    url = (
        f"https://query1.finance.yahoo.com/v8/finance/chart/{quote(ticker, safe='^=')}"
        f"?range={rng}&interval={interval}&events=div%2Csplits"
    )
    resp = requests.get(
        url,
        headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "application/json"},
        timeout=15,
    )
    if resp.status_code != 200:
        return [], None
    data = resp.json()
    results = (data.get("chart") or {}).get("result") or []
    if not results:
        return [], None
    res = results[0]
    meta = res.get("meta") or {}
    timestamps = res.get("timestamp") or []
    q = ((res.get("indicators") or {}).get("quote") or [{}])[0]
    opens = q.get("open") or []
    highs = q.get("high") or []
    lows = q.get("low") or []
    closes = q.get("close") or []
    vols = q.get("volume") or []

    dedup: dict[int, Candle] = {}
    for i, ts in enumerate(timestamps):
        if ts is None:
            continue
        o = opens[i] if i < len(opens) else None
        h = highs[i] if i < len(highs) else None
        l = lows[i] if i < len(lows) else None
        c = closes[i] if i < len(closes) else None
        v = vols[i] if i < len(vols) else 0.0
        if o is None or h is None or l is None or c is None or float(c) <= 0:
            continue
        dt = datetime.fromtimestamp(int(ts), tz=timezone.utc)
        lbl = dt.strftime("%Y-%m-%d") if interval == "1d" else dt.strftime("%Y-%m-%d %H:%M")
        iso = dt.isocalendar()
        dedup[int(ts)] = Candle(
            ts=int(ts),
            label=lbl,
            year=dt.year,
            month=dt.month,
            week_key=(iso.year, iso.week),
            open=float(o),
            high=float(h),
            low=float(l),
            close=float(c),
            volume=float(v or 0.0),
        )
    candles = [dedup[k] for k in sorted(dedup.keys())]
    rmp = meta.get("regularMarketPrice")
    return candles, (round(float(rmp), 4) if rmp is not None else None)


def resample_weekly(daily: list[Candle]) -> list[Candle]:
    buckets: dict[tuple[int, int], list[Candle]] = {}
    for c in daily:
        buckets.setdefault(c.week_key, []).append(c)
    out: list[Candle] = []
    for key in sorted(buckets.keys()):
        grp = buckets[key]
        out.append(
            Candle(
                ts=grp[-1].ts,
                label=grp[-1].label,
                year=grp[-1].year,
                month=grp[-1].month,
                week_key=key,
                open=grp[0].open,
                high=max(x.high for x in grp),
                low=min(x.low for x in grp),
                close=grp[-1].close,
                volume=sum(x.volume for x in grp),
            )
        )
    return out


def resample_4h(hourly: list[Candle]) -> list[Candle]:
    buckets: dict[tuple[str, int], list[Candle]] = {}
    for c in hourly:
        dt = datetime.fromtimestamp(c.ts, tz=timezone.utc)
        b_key = (dt.strftime("%Y-%m-%d"), dt.hour // 4)
        buckets.setdefault(b_key, []).append(c)
    out: list[Candle] = []
    for key in sorted(buckets.keys()):
        grp = buckets[key]
        last = grp[-1]
        out.append(
            Candle(
                ts=last.ts,
                label=last.label,
                year=last.year,
                month=last.month,
                week_key=last.week_key,
                open=grp[0].open,
                high=max(x.high for x in grp),
                low=min(x.low for x in grp),
                close=last.close,
                volume=sum(x.volume for x in grp),
            )
        )
    return out


def compute_supertrend(
    candles: list[Candle], period: int = 10, multiplier: float = 3.0
) -> tuple[list[float | None], list[int]]:
    """Standard TradingView-aligned Supertrend using Wilder's ATR.

    Returns (supertrend_line, direction) where direction is +1 (bullish) or -1 (bearish).
    """
    n = len(candles)
    st_line: list[float | None] = [None] * n
    direction: list[int] = [0] * n
    if n <= period:
        return st_line, direction

    trs: list[float] = [0.0]
    for i in range(1, n):
        trs.append(
            max(
                candles[i].high - candles[i].low,
                abs(candles[i].high - candles[i - 1].close),
                abs(candles[i].low - candles[i - 1].close),
            )
        )

    atr: list[float | None] = [None] * n
    first_atr = sum(trs[1 : period + 1]) / period
    atr[period] = first_atr
    prev_atr = first_atr
    for i in range(period + 1, n):
        prev_atr = ((prev_atr * (period - 1)) + trs[i]) / period
        atr[i] = prev_atr

    final_upper: list[float] = [0.0] * n
    final_lower: list[float] = [0.0] * n

    for i in range(period, n):
        hl2 = (candles[i].high + candles[i].low) / 2.0
        a = atr[i] or 0.0
        basic_upper = hl2 + multiplier * a
        basic_lower = hl2 - multiplier * a

        if i == period:
            final_upper[i] = basic_upper
            final_lower[i] = basic_lower
            direction[i] = 1 if candles[i].close >= hl2 else -1
        else:
            prev_u = final_upper[i - 1]
            prev_l = final_lower[i - 1]
            prev_c = candles[i - 1].close

            final_upper[i] = (
                basic_upper if (basic_upper < prev_u or prev_c > prev_u) else prev_u
            )
            final_lower[i] = (
                basic_lower if (basic_lower > prev_l or prev_c < prev_l) else prev_l
            )

            prev_dir = direction[i - 1]
            if prev_dir == -1 and candles[i].close > final_upper[i]:
                direction[i] = 1
            elif prev_dir == 1 and candles[i].close < final_lower[i]:
                direction[i] = -1
            else:
                direction[i] = prev_dir

        st_line[i] = final_lower[i] if direction[i] == 1 else final_upper[i]

    return st_line, direction


def _downsample_series(items: list[dict[str, Any]], max_points: int = 160) -> list[dict[str, Any]]:
    n = len(items)
    if n <= max_points:
        return items
    step = (n - 1) / float(max_points - 1)
    idxs = sorted({int(round(i * step)) for i in range(max_points - 1)} | {n - 1})
    return [items[i] for i in idxs]


def simulate_supertrend(
    candles: list[Candle],
    period: int,
    multiplier: float,
    mode: str,
    timeframe: str,
    fee_per_side_pct: float,
    bars_per_year: float,
    weekly_filter_dirs: dict[tuple[int, int], int] | None = None,
) -> dict[str, Any]:
    st_line, dirs = compute_supertrend(candles, period, multiplier)
    n = len(candles)
    fee_rate = fee_per_side_pct / 100.0
    start_idx = period + 1
    if n <= start_idx + 5:
        return {}

    # Map each daily bar to strictly PRIOR completed week's Supertrend direction (zero look-ahead)
    prior_week_dir: list[int] = [0] * n
    if weekly_filter_dirs is not None:
        ordered_weeks = sorted(weekly_filter_dirs.keys())
        week_to_prev: dict[tuple[int, int], int] = {}
        for wi in range(1, len(ordered_weeks)):
            week_to_prev[ordered_weeks[wi]] = weekly_filter_dirs[ordered_weeks[wi - 1]]
        for i, c in enumerate(candles):
            prior_week_dir[i] = week_to_prev.get(c.week_key, 0)

    equity = INITIAL_CAPITAL
    bh_start = candles[start_idx].close
    pos = 0  # +1 long, -1 short, 0 flat
    entry_price = 0.0
    entry_idx = 0
    entry_label = ""
    trades: list[dict[str, Any]] = []
    eq_curve: list[dict[str, Any]] = []
    bar_returns: list[float] = []
    prev_total_eq = equity
    peak_eq = equity
    max_dd = 0.0
    dd_samples: list[float] = []
    monthly_pnl: dict[str, float] = {}  # "YYYY-MM" -> additive compounded factor pct
    month_eq_start: dict[str, float] = {}
    month_eq_end: dict[str, float] = {}

    def _close_position(idx: int, reason: str) -> None:
        nonlocal equity, pos, entry_price, entry_idx, entry_label
        if pos == 0:
            return
        exit_p = candles[idx].close
        raw_ret = ((exit_p - entry_price) / entry_price) * pos
        net_factor = (1.0 + raw_ret) * ((1.0 - fee_rate) ** 2)
        net_ret_pct = (net_factor - 1.0) * 100.0
        pnl_usd = equity * (net_factor - 1.0)
        equity *= net_factor
        hold_days = max(0.0, (candles[idx].ts - candles[entry_idx].ts) / 86400.0)
        trades.append(
            {
                "side": "LONG" if pos == 1 else "SHORT",
                "entry_date": entry_label,
                "exit_date": candles[idx].label,
                "entry_price": round(entry_price, 4),
                "exit_price": round(exit_p, 4),
                "gross_pct": round(raw_ret * 100.0, 2),
                "net_pct": round(net_ret_pct, 2),
                "pnl_usd": round(pnl_usd, 2),
                "equity_after": round(equity, 2),
                "hold_days": round(hold_days, 1),
                "bars": idx - entry_idx,
                "reason": reason,
                "exit_year": candles[idx].year,
            }
        )
        pos = 0

    for i in range(start_idx, n):
        c = candles[i]
        d_now = dirs[i]
        d_prev = dirs[i - 1]
        bull_flip = d_prev == -1 and d_now == 1
        bear_flip = d_prev == 1 and d_now == -1
        wf = prior_week_dir[i] if weekly_filter_dirs is not None else 0

        # Exits
        if pos == 1 and bear_flip:
            _close_position(i, "ST_BEAR_FLIP")
        elif pos == -1 and bull_flip:
            _close_position(i, "ST_BULL_FLIP")

        # Entries
        if mode == "sar":
            if bull_flip and (weekly_filter_dirs is None or wf == 1):
                pos, entry_price, entry_idx, entry_label = 1, c.close, i, c.label
            elif bear_flip and (weekly_filter_dirs is None or wf == -1):
                pos, entry_price, entry_idx, entry_label = -1, c.close, i, c.label
        elif mode == "long_only":
            if bull_flip and pos == 0 and (weekly_filter_dirs is None or wf == 1):
                pos, entry_price, entry_idx, entry_label = 1, c.close, i, c.label
        elif mode == "short_only":
            if bear_flip and pos == 0 and (weekly_filter_dirs is None or wf == -1):
                pos, entry_price, entry_idx, entry_label = -1, c.close, i, c.label

        # Mark-to-market equity
        if pos != 0:
            mtm = equity * (1.0 + ((c.close - entry_price) / entry_price) * pos)
        else:
            mtm = equity

        if prev_total_eq > 0:
            bar_returns.append((mtm - prev_total_eq) / prev_total_eq)
        prev_total_eq = mtm

        if mtm > peak_eq:
            peak_eq = mtm
        dd = ((mtm - peak_eq) / peak_eq * 100.0) if peak_eq > 0 else 0.0
        if dd < max_dd:
            max_dd = dd
        dd_samples.append(dd)

        ym = f"{c.year}-{c.month:02d}"
        if ym not in month_eq_start:
            month_eq_start[ym] = prev_total_eq if i == start_idx else month_eq_end.get(
                sorted(month_eq_end.keys())[-1], INITIAL_CAPITAL
            ) if month_eq_end else INITIAL_CAPITAL
        month_eq_end[ym] = mtm

        bh_eq = INITIAL_CAPITAL * (c.close / bh_start) if bh_start > 0 else INITIAL_CAPITAL
        eq_curve.append(
            {
                "date": c.label[:10],
                "eq": round(mtm, 2),
                "bh": round(bh_eq, 2),
                "dd": round(dd, 2),
            }
        )

    # Close open trade at end of window for clean mark-to-market accounting
    if pos != 0:
        _close_position(n - 1, "OPEN_MTM_END")
        eq_curve[-1]["eq"] = round(equity, 2)

    years = max(0.05, (candles[-1].ts - candles[start_idx].ts) / (365.25 * 86400.0))
    net_return_pct = (equity / INITIAL_CAPITAL - 1.0) * 100.0
    bh_return_pct = (candles[-1].close / bh_start - 1.0) * 100.0
    cagr_pct = ((max(equity, 1.0) / INITIAL_CAPITAL) ** (1.0 / years) - 1.0) * 100.0

    # Gross return (compounding gross_pct without fees)
    gross_eq = INITIAL_CAPITAL
    for tr in trades:
        gross_eq *= 1.0 + tr["gross_pct"] / 100.0
    gross_return_pct = (gross_eq / INITIAL_CAPITAL - 1.0) * 100.0

    # Risk-adjusted metrics
    mean_r = sum(bar_returns) / len(bar_returns) if bar_returns else 0.0
    var_r = sum((x - mean_r) ** 2 for x in bar_returns) / max(1, len(bar_returns) - 1)
    std_r = math.sqrt(var_r)
    neg_r = [x for x in bar_returns if x < 0]
    down_std = math.sqrt(sum(x * x for x in neg_r) / len(neg_r)) if neg_r else 0.0
    sharpe = (mean_r / std_r * math.sqrt(bars_per_year)) if std_r > 0 else 0.0
    sortino = (mean_r / down_std * math.sqrt(bars_per_year)) if down_std > 0 else 0.0
    calmar = (cagr_pct / abs(max_dd)) if max_dd < -0.01 else 0.0

    wins = [t for t in trades if t["net_pct"] > 0]
    losses = [t for t in trades if t["net_pct"] <= 0]
    win_rate = (len(wins) / len(trades) * 100.0) if trades else 0.0
    avg_win = (sum(t["net_pct"] for t in wins) / len(wins)) if wins else 0.0
    avg_loss = (sum(t["net_pct"] for t in losses) / len(losses)) if losses else 0.0
    sum_win_usd = sum(t["pnl_usd"] for t in wins)
    sum_loss_usd = abs(sum(t["pnl_usd"] for t in losses))
    profit_factor = (sum_win_usd / sum_loss_usd) if sum_loss_usd > 0 else (99.0 if sum_win_usd > 0 else 0.0)
    expectancy = (sum(t["net_pct"] for t in trades) / len(trades)) if trades else 0.0
    avg_hold = (sum(t["hold_days"] for t in trades) / len(trades)) if trades else 0.0

    # Max consecutive losses
    max_streak = 0
    cur_streak = 0
    for t in trades:
        if t["net_pct"] <= 0:
            cur_streak += 1
            max_streak = max(max_streak, cur_streak)
        else:
            cur_streak = 0

    # Yearly breakdown from closed trades
    yearly_map: dict[int, dict[str, Any]] = {}
    for t in trades:
        yr = t["exit_year"]
        b = yearly_map.setdefault(yr, {"year": yr, "trades": 0, "wins": 0, "pnl_usd": 0.0, "ret_factor": 1.0})
        b["trades"] += 1
        if t["net_pct"] > 0:
            b["wins"] += 1
        b["pnl_usd"] += t["pnl_usd"]
        b["ret_factor"] *= 1.0 + t["net_pct"] / 100.0

    yearly = [
        {
            "year": yr,
            "trades": b["trades"],
            "win_rate_pct": round(b["wins"] / b["trades"] * 100.0, 1) if b["trades"] else 0.0,
            "pnl_usd": round(b["pnl_usd"], 2),
            "return_pct": round((b["ret_factor"] - 1.0) * 100.0, 2),
        }
        for yr, b in sorted(yearly_map.items())
    ]

    # Monthly return heatmap (mark-to-market month-end vs month-start)
    for ym in sorted(month_eq_end.keys()):
        st_e = month_eq_start[ym]
        en_e = month_eq_end[ym]
        monthly_pnl[ym] = round(((en_e / st_e) - 1.0) * 100.0, 2) if st_e > 0 else 0.0

    return {
        "timeframe": timeframe,
        "params": f"ST({period},{multiplier:g})",
        "period": period,
        "multiplier": multiplier,
        "mode": mode,
        "mode_label": dict(MODES)[mode],
        "start_date": candles[start_idx].label[:10],
        "end_date": candles[-1].label[:10],
        "years": round(years, 2),
        "bars": n - start_idx,
        "initial_capital": INITIAL_CAPITAL,
        "final_equity": round(equity, 2),
        "net_pnl_usd": round(equity - INITIAL_CAPITAL, 2),
        "gross_return_pct": round(gross_return_pct, 2),
        "net_return_pct": round(net_return_pct, 2),
        "bh_return_pct": round(bh_return_pct, 2),
        "alpha_vs_bh_pct": round(net_return_pct - bh_return_pct, 2),
        "cagr_pct": round(cagr_pct, 2),
        "max_dd_pct": round(max_dd, 2),
        "avg_dd_pct": round(sum(dd_samples) / len(dd_samples), 2) if dd_samples else 0.0,
        "sharpe": round(sharpe, 2),
        "sortino": round(sortino, 2),
        "calmar": round(calmar, 2),
        "total_trades": len(trades),
        "long_trades": sum(1 for t in trades if t["side"] == "LONG"),
        "short_trades": sum(1 for t in trades if t["side"] == "SHORT"),
        "win_rate_pct": round(win_rate, 1),
        "avg_win_pct": round(avg_win, 2),
        "avg_loss_pct": round(avg_loss, 2),
        "profit_factor": round(min(profit_factor, 99.0), 2),
        "expectancy_pct": round(expectancy, 2),
        "avg_hold_days": round(avg_hold, 1),
        "max_losing_streak": max_streak,
        "current_signal": "BULLISH" if dirs[-1] == 1 else "BEARISH",
        "yearly": yearly,
        "monthly_heatmap": monthly_pnl,
        "equity_curve": _downsample_series(eq_curve, max_points=140),
        "trades": trades[-80:],  # most recent 80 trades for fast UI payload
    }


def _build_overlay_slice(
    candles: list[Candle], period: int, multiplier: float, limit: int = 180
) -> list[dict[str, Any]]:
    st_line, dirs = compute_supertrend(candles, period, multiplier)
    start = max(0, len(candles) - limit)
    out = []
    for i in range(start, len(candles)):
        flip = None
        if i > 0 and dirs[i - 1] != 0 and dirs[i] != dirs[i - 1]:
            flip = "BUY" if dirs[i] == 1 else "SELL"
        out.append(
            {
                "date": candles[i].label[:10],
                "close": round(candles[i].close, 4),
                "st": round(st_line[i], 4) if st_line[i] is not None else None,
                "dir": dirs[i],
                "flip": flip,
            }
        )
    return out


def run_all_backtests(save_path: Path | None = OUTPUT_JSON) -> dict[str, Any]:
    results: list[dict[str, Any]] = []
    asset_summaries: list[dict[str, Any]] = []
    overlays: dict[str, dict[str, list[dict[str, Any]]]] = {}

    for asset in ASSETS:
        daily, live_price = fetch_yahoo_candles(asset["ticker"], "5y", "1d")
        hourly, _ = fetch_yahoo_candles(asset["ticker"], "2y", "1h")
        weekly = resample_weekly(daily) if daily else []
        four_h = resample_4h(hourly) if hourly else []

        last_p = live_price or (daily[-1].close if daily else 0.0)
        asset_summaries.append(
            {
                "id": asset["id"],
                "label": asset["label"],
                "ticker": asset["ticker"],
                "asset_class": asset["asset_class"],
                "fee_rt_pct": round(asset["fee_per_side_pct"] * 2.0, 3),
                "last_price": round(last_p, 4),
                "daily_bars": len(daily),
                "weekly_bars": len(weekly),
                "four_h_bars": len(four_h),
                "hourly_bars": len(hourly),
                "note": asset["note"],
            }
        )

        overlays[asset["id"]] = {}
        for period, mult in PARAMS:
            p_key = f"ST({period},{mult:g})"
            if daily:
                overlays[asset["id"]][p_key] = _build_overlay_slice(daily, period, mult, limit=180)

            # Build Weekly Supertrend direction map for 1W+1D MTF combo
            wk_dirs_map: dict[tuple[int, int], int] = {}
            if weekly:
                _, w_dirs = compute_supertrend(weekly, period, mult)
                wk_dirs_map = {weekly[i].week_key: w_dirs[i] for i in range(len(weekly)) if w_dirs[i] != 0}

            tf_sets = [
                ("1D", daily, None),
                ("1W", weekly, None),
                ("4H", four_h, None),
                ("1H", hourly, None),
                ("1W+1D", daily, wk_dirs_map if wk_dirs_map else None),
            ]
            for tf_name, tf_candles, wf_map in tf_sets:
                if len(tf_candles) < period + 20:
                    continue
                if tf_name == "1W+1D" and not wf_map:
                    continue
                for mode_key, _ in MODES:
                    sim = simulate_supertrend(
                        candles=tf_candles,
                        period=period,
                        multiplier=mult,
                        mode=mode_key,
                        timeframe=tf_name,
                        fee_per_side_pct=asset["fee_per_side_pct"],
                        bars_per_year=asset["bars_per_year"][tf_name],
                        weekly_filter_dirs=wf_map,
                    )
                    if not sim:
                        continue
                    combo_id = f"{asset['id']}|{p_key}|{tf_name}|{mode_key}"
                    sim["id"] = combo_id
                    sim["asset_id"] = asset["id"]
                    sim["asset_label"] = asset["label"]
                    sim["ticker"] = asset["ticker"]
                    sim["asset_class"] = asset["asset_class"]
                    sim["fee_rt_pct"] = round(asset["fee_per_side_pct"] * 2.0, 3)
                    results.append(sim)

    results.sort(key=lambda r: r["net_return_pct"], reverse=True)

    payload = {
        "meta": {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
            "initial_capital_usd": INITIAL_CAPITAL,
            "total_combinations": len(results),
            "params": ["ST(10,3)", "ST(10,4)"],
            "timeframes": ["1D (5Y)", "1W (5Y)", "4H (2Y)", "1H (2Y)", "1W+1D MTF (5Y)"],
            "modes": [m[1] for m in MODES],
            "notes": [
                "Signals evaluated strictly on completed bar closes (zero look-ahead bias).",
                "1H and 4H windows cover Yahoo Finance's maximum ~2-year (730d) hourly history; 1D, 1W, and 1W+1D cover the full 5-year window.",
                "XAU/USD uses COMEX Gold Futures (GC=F) proxy because Yahoo returns HTTP 404 for spot XAUUSD=X.",
                "Fees modeled at 0.10% round-trip for Crypto (BTC/ETH) and 0.05% round-trip for Commodities (Natgas/XAU).",
            ],
        },
        "assets": asset_summaries,
        "results": results,
        "overlays": overlays,
    }

    if save_path is not None:
        save_path.parent.mkdir(parents=True, exist_ok=True)
        save_path.write_text(json.dumps(payload, separators=(",", ":")), encoding="utf-8")
    return payload


if __name__ == "__main__":
    out = run_all_backtests()
    print(
        f"Backtest complete: {out['meta']['total_combinations']} combos saved to {OUTPUT_JSON}"
    )
    print("Top 5 by Net Return %:")
    for r in out["results"][:5]:
        print(
            f"  {r['asset_label']:10s} {r['params']:8s} {r['timeframe']:5s} {r['mode']:10s} "
            f"Net={r['net_return_pct']:+.1f}% CAGR={r['cagr_pct']:+.1f}% DD={r['max_dd_pct']:.1f}% "
            f"WR={r['win_rate_pct']:.1f}% PF={r['profit_factor']:.2f} Trades={r['total_trades']}"
        )
