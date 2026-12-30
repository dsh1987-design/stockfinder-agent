"""Pure-Python multi-timeframe (1M, 1W, 1D) technical indicator engine.

Uses only the Python standard library so smoke tests and offline runs work
without C extensions or TA-Lib. Accepts daily OHLCV bars as Bar objects or
dicts containing date, open, high, low, close, volume.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime
import math
from typing import Any, Iterable, Sequence


@dataclass(frozen=True)
class Bar:
    date: date
    open: float
    high: float
    low: float
    close: float
    volume: float = 0.0


def normalize_bars(raw_bars: Iterable[Bar | dict[str, Any]]) -> list[Bar]:
    """Convert iterable of Bar/dict rows into date-sorted Bar list."""
    out: list[Bar] = []
    for row in raw_bars:
        if isinstance(row, Bar):
            out.append(row)
            continue
        raw_date = row["date"]
        if isinstance(raw_date, datetime):
            dt = raw_date.date()
        elif isinstance(raw_date, date):
            dt = raw_date
        else:
            dt = date.fromisoformat(str(raw_date)[:10])
        out.append(
            Bar(
                date=dt,
                open=float(row["open"]),
                high=float(row["high"]),
                low=float(row["low"]),
                close=float(row["close"]),
                volume=float(row.get("volume", 0.0) or 0.0),
            )
        )
    out.sort(key=lambda b: b.date)
    return out


def resample_bars(daily_bars: Sequence[Bar], timeframe: str) -> list[Bar]:
    """Resample daily bars into 1D, 1W (ISO week), or 1M (calendar month)."""
    bars = normalize_bars(daily_bars)
    tf = timeframe.upper()
    if tf in ("1D", "D", "DAILY"):
        return bars
    if tf not in ("1W", "W", "WEEKLY", "1M", "M", "MONTHLY"):
        raise ValueError(f"Unsupported timeframe: {timeframe}")

    buckets: dict[tuple[int, int], list[Bar]] = {}
    for b in bars:
        if tf in ("1W", "W", "WEEKLY"):
            iso = b.date.isocalendar()
            key = (iso.year, iso.week)
        else:
            key = (b.date.year, b.date.month)
        buckets.setdefault(key, []).append(b)

    aggregated: list[Bar] = []
    for key in sorted(buckets.keys()):
        group = buckets[key]
        aggregated.append(
            Bar(
                date=group[-1].date,
                open=group[0].open,
                high=max(x.high for x in group),
                low=min(x.low for x in group),
                close=group[-1].close,
                volume=sum(x.volume for x in group),
            )
        )
    return aggregated


def ema(values: Sequence[float], period: int) -> list[float | None]:
    """Exponential moving average seeded by simple mean of first `period` values."""
    n = len(values)
    result: list[float | None] = [None] * n
    if n < period or period <= 0:
        return result
    seed = sum(values[:period]) / period
    result[period - 1] = seed
    mult = 2.0 / (period + 1)
    prev = seed
    for i in range(period, n):
        curr = (values[i] - prev) * mult + prev
        result[i] = curr
        prev = curr
    return result


def rsi_wilder(closes: Sequence[float], period: int = 14) -> list[float | None]:
    """Wilder's Relative Strength Index (RSI)."""
    n = len(closes)
    result: list[float | None] = [None] * n
    if n <= period:
        return result

    gains: list[float] = []
    losses: list[float] = []
    for i in range(1, period + 1):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0.0))
        losses.append(max(-delta, 0.0))

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    def _to_rsi(ag: float, al: float) -> float:
        if al == 0.0:
            return 100.0 if ag > 0.0 else 50.0
        rs = ag / al
        return 100.0 - (100.0 / (1.0 + rs))

    result[period] = _to_rsi(avg_gain, avg_loss)
    for i in range(period + 1, n):
        delta = closes[i] - closes[i - 1]
        gain = max(delta, 0.0)
        loss = max(-delta, 0.0)
        avg_gain = ((avg_gain * (period - 1)) + gain) / period
        avg_loss = ((avg_loss * (period - 1)) + loss) / period
        result[i] = _to_rsi(avg_gain, avg_loss)
    return result


def bollinger_bands(
    closes: Sequence[float], period: int = 20, num_std: float = 2.0
) -> dict[str, list[float | None]]:
    """Bollinger Bands (middle, upper, lower, bandwidth %, %B)."""
    n = len(closes)
    mid: list[float | None] = [None] * n
    upper: list[float | None] = [None] * n
    lower: list[float | None] = [None] * n
    bandwidth: list[float | None] = [None] * n
    pct_b: list[float | None] = [None] * n

    if n < period:
        return {
            "mid": mid,
            "upper": upper,
            "lower": lower,
            "bandwidth": bandwidth,
            "pct_b": pct_b,
        }

    for i in range(period - 1, n):
        window = closes[i - period + 1 : i + 1]
        mean = sum(window) / period
        var = sum((x - mean) ** 2 for x in window) / period
        std = math.sqrt(var)
        up = mean + num_std * std
        lo = mean - num_std * std
        mid[i] = mean
        upper[i] = up
        lower[i] = lo
        bandwidth[i] = ((up - lo) / mean * 100.0) if mean else 0.0
        span = up - lo
        pct_b[i] = ((closes[i] - lo) / span) if span > 0 else 0.5

    return {
        "mid": mid,
        "upper": upper,
        "lower": lower,
        "bandwidth": bandwidth,
        "pct_b": pct_b,
    }


def atr_wilder(bars: Sequence[Bar], period: int = 14) -> list[float | None]:
    """Wilder's Average True Range (ATR)."""
    n = len(bars)
    result: list[float | None] = [None] * n
    if n <= period:
        return result

    trs: list[float] = [0.0]
    for i in range(1, n):
        h_l = bars[i].high - bars[i].low
        h_pc = abs(bars[i].high - bars[i - 1].close)
        l_pc = abs(bars[i].low - bars[i - 1].close)
        trs.append(max(h_l, h_pc, l_pc))

    atr = sum(trs[1 : period + 1]) / period
    result[period] = atr
    for i in range(period + 1, n):
        atr = ((atr * (period - 1)) + trs[i]) / period
        result[i] = atr
    return result


def adx_wilder(
    bars: Sequence[Bar], period: int = 14
) -> dict[str, list[float | None]]:
    """Wilder's ADX, +DI, and -DI."""
    n = len(bars)
    adx_out: list[float | None] = [None] * n
    pdi_out: list[float | None] = [None] * n
    mdi_out: list[float | None] = [None] * n
    if n <= period * 2:
        return {"adx": adx_out, "plus_di": pdi_out, "minus_di": mdi_out}

    tr_list: list[float] = [0.0]
    pdm_list: list[float] = [0.0]
    mdm_list: list[float] = [0.0]

    for i in range(1, n):
        up_move = bars[i].high - bars[i - 1].high
        down_move = bars[i - 1].low - bars[i].low
        pdm_list.append(up_move if (up_move > down_move and up_move > 0) else 0.0)
        mdm_list.append(down_move if (down_move > up_move and down_move > 0) else 0.0)
        tr_list.append(
            max(
                bars[i].high - bars[i].low,
                abs(bars[i].high - bars[i - 1].close),
                abs(bars[i].low - bars[i - 1].close),
            )
        )

    tr_s = sum(tr_list[1 : period + 1])
    pdm_s = sum(pdm_list[1 : period + 1])
    mdm_s = sum(mdm_list[1 : period + 1])

    dx_vals: list[float] = []
    for i in range(period, n):
        if i > period:
            tr_s = tr_s - (tr_s / period) + tr_list[i]
            pdm_s = pdm_s - (pdm_s / period) + pdm_list[i]
            mdm_s = mdm_s - (mdm_s / period) + mdm_list[i]

        pdi = (100.0 * pdm_s / tr_s) if tr_s > 0 else 0.0
        mdi = (100.0 * mdm_s / tr_s) if tr_s > 0 else 0.0
        pdi_out[i] = pdi
        mdi_out[i] = mdi
        denom = pdi + mdi
        dx = (100.0 * abs(pdi - mdi) / denom) if denom > 0 else 0.0
        dx_vals.append(dx)

        if len(dx_vals) == period:
            adx_out[i] = sum(dx_vals) / period
        elif len(dx_vals) > period and adx_out[i - 1] is not None:
            adx_out[i] = ((adx_out[i - 1] * (period - 1)) + dx) / period

    return {"adx": adx_out, "plus_di": pdi_out, "minus_di": mdi_out}


def _round_or_none(val: float | None, digits: int = 2) -> float | None:
    return round(val, digits) if val is not None else None


def _is_bullish_reversal_candle(bars: Sequence[Bar]) -> bool:
    if len(bars) < 2:
        return False
    curr, prev = bars[-1], bars[-2]
    rng = max(curr.high - curr.low, 1e-9)
    body = abs(curr.close - curr.open)
    lower_wick = min(curr.open, curr.close) - curr.low
    upper_half_close = (curr.close - curr.low) / rng >= 0.55

    green_close = curr.close > curr.open
    hammer = (lower_wick >= 1.5 * max(body, rng * 0.05)) and upper_half_close
    bullish_engulf = (
        green_close
        and prev.close < prev.open
        and curr.close >= prev.open
        and curr.open <= prev.close
    )
    higher_close_turn = green_close and curr.close > prev.close and upper_half_close
    return bool(hammer or bullish_engulf or higher_close_turn)


def compute_timeframe_snapshot(
    bars: Sequence[Bar], indicator_cfg: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Compute a complete technical snapshot for one timeframe."""
    cfg = indicator_cfg or {}
    rsi_p = int(cfg.get("rsi_period", 14))
    bb_p = int(cfg.get("bb_period", 20))
    bb_std = float(cfg.get("bb_std", 2.0))
    adx_p = int(cfg.get("adx_period", 14))
    atr_p = int(cfg.get("atr_period", 14))
    vol_p = int(cfg.get("volume_avg_period", 20))
    sq_lookback = int(cfg.get("bb_squeeze_lookback_bars", 120))
    sq_pct = float(cfg.get("bb_squeeze_percentile", 25.0))

    norm = normalize_bars(bars)
    if not norm:
        return {"bars": 0, "trend": "N/A"}

    closes = [b.close for b in norm]
    volumes = [b.volume for b in norm]
    last = norm[-1]
    prev = norm[-2] if len(norm) >= 2 else last

    ema20 = ema(closes, 20)
    ema50 = ema(closes, 50)
    ema200 = ema(closes, 200)
    rsi = rsi_wilder(closes, rsi_p)
    bb = bollinger_bands(closes, bb_p, bb_std)
    atr = atr_wilder(norm, atr_p)
    adx_data = adx_wilder(norm, adx_p)

    # Volume ratio against prior `vol_p` bars (or available bars)
    prior_vols = volumes[max(0, len(volumes) - vol_p - 1) : -1]
    avg_vol = (sum(prior_vols) / len(prior_vols)) if prior_vols else 0.0
    vol_ratio = (last.volume / avg_vol) if avg_vol > 0 else 1.0

    # BB squeeze check (bandwidth percentile over recent lookback)
    bw_window = [x for x in bb["bandwidth"][-sq_lookback:] if x is not None]
    cur_bw = bb["bandwidth"][-1]
    prev_bw = bb["bandwidth"][-2] if len(bb["bandwidth"]) >= 2 else None
    bb_squeeze = False
    bb_expanding = False
    if cur_bw is not None and len(bw_window) >= 10:
        rank = sum(1 for x in bw_window if x <= cur_bw) / len(bw_window) * 100.0
        bb_squeeze = rank <= sq_pct
        if prev_bw is not None:
            bb_expanding = cur_bw > prev_bw

    # Lookback highs / lows
    high_20 = max(b.high for b in norm[-20:])
    low_20 = min(b.low for b in norm[-20:])
    high_252 = max(b.high for b in norm[-252:])
    swing_low_10 = min(b.low for b in norm[-10:])

    pct_from_20h = ((high_20 - last.close) / high_20 * 100.0) if high_20 > 0 else 0.0
    pct_from_52wh = ((high_252 - last.close) / high_252 * 100.0) if high_252 > 0 else 0.0

    candle_rng = max(last.high - last.low, 1e-9)
    candle_strength = (last.close - last.low) / candle_rng

    cur_rsi = rsi[-1]
    prev_rsi = rsi[-2] if len(rsi) >= 2 else None
    cur_adx = adx_data["adx"][-1]
    prev_adx = adx_data["adx"][-2] if len(adx_data["adx"]) >= 2 else None
    cur_pdi = adx_data["plus_di"][-1]
    cur_mdi = adx_data["minus_di"][-1]

    above_e20 = ema20[-1] is not None and last.close > ema20[-1]
    above_e50 = ema50[-1] is not None and last.close > ema50[-1]
    above_e200 = ema200[-1] is not None and last.close > ema200[-1]

    bb_up = bb["upper"][-1]
    bb_mid = bb["mid"][-1]
    bb_lo = bb["lower"][-1]
    bb_upper_breakout = bb_up is not None and last.close >= bb_up * 0.985
    recent_lows = [b.low for b in norm[-5:]]
    bb_lower_touch = bb_lo is not None and min(recent_lows) <= bb_lo * 1.02

    # Recent RSI trough (for Value Buy ~40 RSI reversal detection)
    recent_rsi = [x for x in rsi[-6:] if x is not None]
    rsi_min_recent = min(recent_rsi) if recent_rsi else cur_rsi

    if above_e20 and (cur_rsi or 0) >= 55:
        trend = "BULL"
    elif above_e20 or (cur_rsi or 0) >= 48:
        trend = "NEUTRAL"
    else:
        trend = "BEAR"

    return {
        "bars": len(norm),
        "date": last.date.isoformat(),
        "close": round(last.close, 2),
        "prev_close": round(prev.close, 2),
        "pct_change": round((last.close - prev.close) / prev.close * 100.0, 2)
        if prev.close
        else 0.0,
        "ema20": _round_or_none(ema20[-1]),
        "ema50": _round_or_none(ema50[-1]),
        "ema200": _round_or_none(ema200[-1]),
        "above_ema20": bool(above_e20),
        "above_ema50": bool(above_e50),
        "above_ema200": bool(above_e200),
        "rsi": _round_or_none(cur_rsi),
        "rsi_prev": _round_or_none(prev_rsi),
        "rsi_rising": bool(cur_rsi is not None and prev_rsi is not None and cur_rsi > prev_rsi),
        "rsi_min_recent": _round_or_none(rsi_min_recent),
        "bb_upper": _round_or_none(bb_up),
        "bb_mid": _round_or_none(bb_mid),
        "bb_lower": _round_or_none(bb_lo),
        "bb_bandwidth": _round_or_none(cur_bw),
        "bb_pct_b": _round_or_none(bb["pct_b"][-1]),
        "bb_squeeze": bool(bb_squeeze),
        "bb_expanding": bool(bb_expanding),
        "bb_upper_breakout": bool(bb_upper_breakout),
        "bb_lower_touch": bool(bb_lower_touch),
        "adx": _round_or_none(cur_adx),
        "adx_prev": _round_or_none(prev_adx),
        "adx_rising": bool(cur_adx is not None and prev_adx is not None and cur_adx > prev_adx),
        "plus_di": _round_or_none(cur_pdi),
        "minus_di": _round_or_none(cur_mdi),
        "atr": _round_or_none(atr[-1]),
        "vol_ratio": round(vol_ratio, 2),
        "avg_daily_turnover_cr": round((last.close * avg_vol) / 1e7, 2) if avg_vol > 0 else 0.0,
        "high_20": round(high_20, 2),
        "low_20": round(low_20, 2),
        "swing_low_10": round(swing_low_10, 2),
        "high_252": round(high_252, 2),
        "pct_from_20_high": round(pct_from_20h, 2),
        "pct_from_52w_high": round(pct_from_52wh, 2),
        "candle_strength": round(candle_strength, 2),
        "bullish_reversal": _is_bullish_reversal_candle(norm),
        "trend": trend,
    }


def analyze_mtf(
    daily_bars: Sequence[Bar | dict[str, Any]],
    indicator_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Run mandatory Monthly (1M), Weekly (1W), and Daily (1D) comparison."""
    norm = normalize_bars(daily_bars)
    snapshots = {
        "1M": compute_timeframe_snapshot(resample_bars(norm, "1M"), indicator_cfg),
        "1W": compute_timeframe_snapshot(resample_bars(norm, "1W"), indicator_cfg),
        "1D": compute_timeframe_snapshot(norm, indicator_cfg),
    }

    bull_count = sum(1 for tf in ("1M", "1W", "1D") if snapshots[tf]["trend"] == "BULL")
    if bull_count == 3:
        alignment = "3/3 BULL"
    elif bull_count == 2:
        alignment = "2/3 BULL"
    elif bull_count == 1:
        alignment = "1/3 BULL"
    else:
        alignment = "0/3 BEAR/MIXED"

    return {
        "1M": snapshots["1M"],
        "1W": snapshots["1W"],
        "1D": snapshots["1D"],
        "alignment": alignment,
        "summary_badge": (
            f"M:{snapshots['1M']['trend']} · "
            f"W:{snapshots['1W']['trend']} · "
            f"D:{snapshots['1D']['trend']}"
        ),
        "rsi_mtf": (
            f"{snapshots['1M'].get('rsi') or '-'} / "
            f"{snapshots['1W'].get('rsi') or '-'} / "
            f"{snapshots['1D'].get('rsi') or '-'}"
        ),
    }


def _format_years_label(years: float, is_ath: bool) -> str:
    nearest = round(years)
    if abs(years - nearest) <= 0.15 and nearest >= 1:
        base = "1 year" if nearest == 1 else f"{nearest} years"
    else:
        base = f"{years:.1f} years"
    return f"{base} (ATH)" if is_ath else base


def detect_cup_breakout(
    daily_bars: Sequence[Bar | dict[str, Any]],
    cup_cfg: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Detect a multi-year Cup / rounding-base breakout (minimum `min_years`, default 1.0 yr).

    Strictly rejects breakouts shorter than `min_years`. When detected, reports exact
    years since the prior peak high (rim), cup depth %, status (BREAKOUT / NEAR RIM),
    and the classic cup measured-move target.
    """
    cfg = cup_cfg or {}
    min_years = float(cfg.get("min_years", 1.0))
    recent_bars = int(cfg.get("recent_breakout_bars", 20))
    rim_tol = float(cfg.get("rim_tolerance_pct", 1.5)) / 100.0
    min_depth = float(cfg.get("min_cup_depth_pct", 12.0))
    max_depth = float(cfg.get("max_cup_depth_pct", 75.0))
    max_below = float(cfg.get("max_pct_below_rim", 2.0))
    max_above = float(cfg.get("max_pct_above_rim", 18.0))

    norm = normalize_bars(daily_bars)
    if len(norm) < recent_bars + 200:
        return {"cup_found": False, "reason": "insufficient_history"}

    last = norm[-1]
    history = norm[:-recent_bars]
    ceiling = last.close * (1.0 + rim_tol)

    # Guard: Reject bear-market recoveries far below a major multi-year peak (e.g. -40% to -56% below ATH)
    max_below_major_high = float(cfg.get("max_pct_below_major_high", 12.0))
    major_high = max(b.high for b in history)
    pct_below_major = ((major_high - last.close) / major_high * 100.0) if major_high > 0 else 0.0
    if cfg.get("require_near_major_high", True) and pct_below_major > max_below_major_high:
        return {
            "cup_found": False,
            "reason": "far_below_major_high",
            "pct_below_major_high": round(pct_below_major, 1),
        }

    # Walk backward to find the most recent bar strictly higher than current close (with tolerance)
    first_higher_idx = -1
    for i in range(len(history) - 1, -1, -1):
        if history[i].high > ceiling:
            first_higher_idx = i
            break

    is_ath = first_higher_idx == -1
    window_start = first_higher_idx + 1
    window = history[window_start:]
    if not window:
        return {"cup_found": False, "reason": "no_cup_window"}

    # Highest peak inside the unbroken window defines the cup rim
    rim_rel_idx = max(range(len(window)), key=lambda idx: window[idx].high)
    rim_abs_idx = window_start + rim_rel_idx
    rim_bar = norm[rim_abs_idx]
    rim_price = rim_bar.high

    years = (last.date - rim_bar.date).days / 365.25
    if years < min_years:
        return {
            "cup_found": False,
            "reason": "under_min_years",
            "years": round(years, 2),
        }

    # Measure cup bottom between prior peak and the recent breakout surge
    cup_slice = norm[rim_abs_idx : len(norm) - recent_bars + 1]
    if len(cup_slice) < 40:
        return {"cup_found": False, "reason": "base_too_short"}

    cup_low_rel = min(range(len(cup_slice)), key=lambda idx: cup_slice[idx].low)
    cup_low_bar = cup_slice[cup_low_rel]
    cup_low = cup_low_bar.low
    cup_depth = rim_price - cup_low
    cup_depth_pct = (cup_depth / rim_price * 100.0) if rim_price > 0 else 0.0
    if not (min_depth <= cup_depth_pct <= max_depth):
        return {
            "cup_found": False,
            "reason": "depth_out_of_range",
            "cup_depth_pct": round(cup_depth_pct, 2),
        }

    pct_from_rim = ((last.close - rim_price) / rim_price * 100.0) if rim_price > 0 else 0.0
    if pct_from_rim < -max_below or pct_from_rim > max_above:
        return {
            "cup_found": False,
            "reason": "outside_rim_zone",
            "pct_from_rim": round(pct_from_rim, 2),
        }

    # --- Proper U-shaped Cup Geometry Checks (reject sharp V-spikes & chop) ---
    cup_len = len(cup_slice)
    bottom_pos_ratio = cup_low_rel / max(1, cup_len - 1)  # ideal U-cup: 0.20..0.80
    lower_zone_ceiling = cup_low + cup_depth * 0.45
    upper_zone_floor = cup_low + cup_depth * 0.85

    # 1) Rounded bottom width: % of cup bars spending time in lower 45% (reject tiny V-bottom)
    bottom_bars = sum(1 for b in cup_slice if b.close <= lower_zone_ceiling)
    bottom_width_pct = bottom_bars / cup_len * 100.0

    # 2) Clean interior: count premature tests of the upper rim during the middle 60% of the cup
    mid_start = int(cup_len * 0.20)
    mid_end = int(cup_len * 0.80)
    mid_slice = cup_slice[mid_start:mid_end]
    mid_high_hits = sum(1 for b in mid_slice if b.close >= upper_zone_floor)
    mid_chop_pct = (mid_high_hits / len(mid_slice) * 100.0) if mid_slice else 0.0

    # 3) Right-side curvature: average close in final 20% of cup should be rising vs middle
    q_mid = cup_slice[max(0, cup_low_rel - 5) : min(cup_len, cup_low_rel + max(10, cup_len // 10))]
    q_right = cup_slice[int(cup_len * 0.80) :]
    mid_avg = sum(b.close for b in q_mid) / len(q_mid) if q_mid else cup_low
    right_avg = sum(b.close for b in q_right) / len(q_right) if q_right else last.close
    right_recovery_ok = right_avg > mid_avg + cup_depth * 0.25

    # 4) Reject extreme lopsided spikes where the low happens right next to the rim edge
    balanced_bottom = 0.12 <= bottom_pos_ratio <= 0.88

    # 5) Optional prior uptrend check (if enough bars exist before the left rim)
    prior_uptrend_ok = True
    pre_start = max(0, rim_abs_idx - 250)
    if rim_abs_idx - pre_start >= 60:
        pre_low = min(b.low for b in norm[pre_start:rim_abs_idx])
        prior_uptrend_ok = (rim_price - pre_low) / max(pre_low, 1e-9) >= 0.10

    # Compute 0-100 cup shape quality score
    shape_score = 0
    if bottom_width_pct >= 20.0:
        shape_score += 30
    elif bottom_width_pct >= 12.0:
        shape_score += 18
    if balanced_bottom:
        shape_score += 20
    if mid_chop_pct <= 10.0:
        shape_score += 20
    elif mid_chop_pct <= 22.0:
        shape_score += 10
    if right_recovery_ok:
        shape_score += 20
    if prior_uptrend_ok:
        shape_score += 10

    require_proper = bool(cfg.get("require_proper_cup_shape", True))
    min_shape_score = int(cfg.get("min_cup_shape_score", 60))
    if require_proper and (shape_score < min_shape_score or not balanced_bottom or bottom_width_pct < 10.0):
        return {
            "cup_found": False,
            "reason": "not_proper_cup_shape",
            "cup_shape_score": shape_score,
            "bottom_width_pct": round(bottom_width_pct, 1),
        }

    if shape_score >= 85:
        shape_label = "Proper U-Cup"
    elif shape_score >= 70:
        shape_label = "Rounding Base"
    else:
        shape_label = "Wide Cup"

    status = "BREAKOUT" if last.close >= rim_price else "NEAR RIM"
    measured_move = rim_price + (rim_price - cup_low)

    return {
        "cup_found": True,
        "status": status,
        "years": round(years, 1),
        "years_exact": round(years, 2),
        "breakout_label": _format_years_label(years, is_ath),
        "is_ath": is_ath,
        "rim_price": round(rim_price, 2),
        "rim_date": rim_bar.date.isoformat(),
        "cup_low": round(cup_low, 2),
        "cup_low_date": cup_low_bar.date.isoformat(),
        "cup_depth_pct": round(cup_depth_pct, 1),
        "pct_from_rim": round(pct_from_rim, 2),
        "measured_move_target": round(measured_move, 2),
        "cup_shape_score": shape_score,
        "shape_label": shape_label,
        "bottom_width_pct": round(bottom_width_pct, 1),
        "mid_chop_pct": round(mid_chop_pct, 1),
        "prior_uptrend_ok": prior_uptrend_ok,
    }

