"""Technical-heavy 100-point scoring rubric & Hybrid Structure+ATR trade planner.

Weights (from config/scanner_config.json):
  - Global Indices:              5 pts
  - Indian Indices:             10 pts
  - Sector Performance:         15 pts
  - 10Y Monthly Seasonality:    10 pts
  - News & Catalysts:           10 pts
  - Technical / Opt. Fund Setup:50 pts
  Total:                       100 pts
"""

from __future__ import annotations

from typing import Any


def _clamp(val: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, val))


def classify_tier(score: float, cfg: dict[str, Any]) -> dict[str, str]:
    for row in cfg.get("rating_tiers", []):
        if score >= float(row["min_score"]):
            return {"tier": row["tier"], "action": row["action"]}
    return {"tier": "Watchlist", "action": "Monitor for trigger"}


def score_macro_regime(
    global_rows: list[dict[str, Any]],
    india_rows: list[dict[str, Any]],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Compute Global (/5), India (/10), Regime label, and score penalty."""
    if global_rows:
        fav = sum(1 for r in global_rows if r.get("favorable", False))
        g_ratio = fav / len(global_rows)
    else:
        g_ratio = 0.5
    global_pts = round(g_ratio * float(cfg["scoring_weights"]["global_indices"]), 1)

    if india_rows:
        total_w = sum(float(r.get("weight", 1.0)) for r in india_rows)
        fav_w = sum(
            float(r.get("weight", 1.0)) * float(r.get("health", 0.5))
            for r in india_rows
        )
        i_ratio = fav_w / total_w if total_w > 0 else 0.5
    else:
        i_ratio = 0.5
    india_pts = round(i_ratio * float(cfg["scoring_weights"]["indian_indices"]), 1)

    max_macro = float(cfg["scoring_weights"]["global_indices"]) + float(
        cfg["scoring_weights"]["indian_indices"]
    )
    combined_ratio = (global_pts + india_pts) / max_macro if max_macro > 0 else 0.5

    reg_cfg = cfg["regime_adjustment"]
    if combined_ratio < float(reg_cfg["bearish_threshold_pct"]):
        regime = "BEARISH"
        penalty = float(reg_cfg["bearish_penalty_points"])
    elif combined_ratio < float(reg_cfg["caution_threshold_pct"]):
        regime = "CAUTION"
        penalty = float(reg_cfg["caution_penalty_points"])
    else:
        regime = "BULLISH"
        penalty = 0.0

    return {
        "global_points": global_pts,
        "india_points": india_pts,
        "combined_ratio": round(combined_ratio, 2),
        "regime": regime,
        "penalty_points": penalty,
    }


def score_breakout_setup(
    mtf: dict[str, Any], horizon: str, cfg: dict[str, Any]
) -> dict[str, Any]:
    """Score a Short-Term or Long-Term Breakout candidate out of 50 points."""
    b_cfg = cfg["breakout_criteria"][horizon]
    m, w, d = mtf["1M"], mtf["1W"], mtf["1D"]
    notes: list[str] = []

    # 1) MTF Trend & Price Action (max 15 pts)
    trend_pts = 0.0
    if d.get("above_ema20"):
        trend_pts += 4.0
    if w.get("above_ema20"):
        trend_pts += 3.0
    if m.get("above_ema20"):
        trend_pts += 3.0
    if d.get("above_ema50"):
        trend_pts += 1.5
    if d.get("above_ema200"):
        trend_pts += 1.5

    if horizon == "short_term":
        prox = float(d.get("pct_from_20_high", 99.0))
        if prox <= float(b_cfg.get("max_pct_below_20d_high", 3.0)):
            trend_pts += 2.0
            notes.append("Near 20D high")
    else:
        prox = float(d.get("pct_from_52w_high", 99.0))
        if prox <= float(b_cfg.get("max_pct_below_52w_high", 8.0)):
            trend_pts += 2.0
            notes.append("Near 52W high")
    trend_pts = _clamp(trend_pts, 0.0, 15.0)

    # 2) RSI Alignment across 1M / 1W / 1D (max 10 pts)
    d_rsi = float(d.get("rsi") or 50.0)
    w_rsi = float(w.get("rsi") or 50.0)
    m_rsi = float(m.get("rsi") or 50.0)
    rsi_pts = 0.0
    if float(b_cfg["rsi_daily_min"]) <= d_rsi <= float(b_cfg["rsi_daily_max"]):
        rsi_pts += 4.0
    elif d_rsi > float(b_cfg["rsi_daily_max"]):
        rsi_pts += 2.0  # strong but slightly overbought
        notes.append("Daily RSI hot")
    if w_rsi >= float(b_cfg["rsi_weekly_min"]):
        rsi_pts += 3.0
    if m_rsi >= float(b_cfg["rsi_monthly_min"]):
        rsi_pts += 2.0
    if d.get("rsi_rising"):
        rsi_pts += 1.0
    rsi_pts = _clamp(rsi_pts, 0.0, 10.0)

    # 3) Bollinger Band Setup (max 8 pts)
    bb_pts = 0.0
    if d.get("bb_upper_breakout") or w.get("bb_upper_breakout"):
        bb_pts += 5.0
        notes.append("BB upper breakout")
    elif (d.get("bb_pct_b") or 0) >= 0.7:
        bb_pts += 3.0
    if d.get("bb_squeeze") or w.get("bb_squeeze"):
        bb_pts += 3.0 if not d.get("bb_expanding") else 3.0
        notes.append("BB squeeze")
    elif d.get("bb_expanding") and d.get("above_ema20"):
        bb_pts += 2.0
    bb_pts = _clamp(bb_pts, 0.0, 8.0)

    # 4) ADX Strength & Slope (max 8 pts)
    d_adx = float(d.get("adx") or 0.0)
    w_adx = float(w.get("adx") or 0.0)
    adx_min = float(b_cfg["adx_min"])
    adx_pts = 0.0
    if d_adx >= 25.0:
        adx_pts += 5.0
    elif d_adx >= adx_min:
        adx_pts += 3.5
    elif d_adx >= 16.0:
        adx_pts += 1.5
    if d.get("adx_rising"):
        adx_pts += 2.0
        notes.append("ADX rising")
    if w_adx >= 20.0:
        adx_pts += 1.0
    adx_pts = _clamp(adx_pts, 0.0, 8.0)

    # 5) Volume Expansion (max 9 pts)
    vr = float(d.get("vol_ratio") or 1.0)
    vr_min = float(b_cfg["volume_ratio_min"])
    vol_pts = 0.0
    if vr >= 2.0:
        vol_pts = 9.0
        notes.append(f"Vol {vr:.1f}x")
    elif vr >= vr_min:
        vol_pts = 7.0
        notes.append(f"Vol {vr:.1f}x")
    elif vr >= 1.2:
        vol_pts = 4.0
    elif vr >= 0.9:
        vol_pts = 2.0
    if d.get("candle_strength", 0.5) < 0.4:
        vol_pts = max(0.0, vol_pts - 2.0)

    total = round(trend_pts + rsi_pts + bb_pts + adx_pts + vol_pts, 1)

    if horizon == "short_term":
        qualified = bool(
            d.get("above_ema20")
            and d_rsi >= float(b_cfg["rsi_daily_min"]) - 3.0
            and d_adx >= adx_min - 2.0
            and vr >= 1.15
        )
    else:
        qualified = bool(
            d.get("above_ema20")
            and d.get("above_ema50")
            and w.get("above_ema20")
            and m.get("above_ema20")
            and m_rsi >= float(b_cfg["rsi_monthly_min"]) - 3.0
            and d_adx >= adx_min - 2.0
        )

    return {
        "setup_points": total,
        "qualified": qualified,
        "breakdown": {
            "mtf_trend_pa": round(trend_pts, 1),
            "rsi_mtf": round(rsi_pts, 1),
            "bollinger": round(bb_pts, 1),
            "adx": round(adx_pts, 1),
            "volume": round(vol_pts, 1),
        },
        "tags": notes,
    }


def _score_optional_fundamentals(
    fundamentals: dict[str, Any] | None, cfg: dict[str, Any]
) -> tuple[float, list[str]]:
    """Score optional GARP/Quality fundamentals up to max bonus points (non-blocking)."""
    vb_cfg = cfg["value_buy_criteria"]
    max_pts = float(vb_cfg.get("optional_fundamentals_bonus_max_pts", 8))
    if not fundamentals or not vb_cfg.get("optional_fundamentals_enabled", True):
        # Neutral baseline (half credit) when optional fundamentals are omitted
        return round(max_pts * 0.5, 1), ["Fund: optional (N/A)"]

    th = vb_cfg["optional_fundamentals_thresholds"]
    pts = 0.0
    hits: list[str] = []

    pe_ratio = fundamentals.get("pe_vs_sector_ratio")
    peg = fundamentals.get("peg")
    if (pe_ratio is not None and pe_ratio <= th["pe_vs_sector_max_ratio"]) or (
        peg is not None and peg <= th["peg_max"]
    ):
        pts += 2.0
        hits.append("Val OK")

    roce = fundamentals.get("roce_pct")
    roe = fundamentals.get("roe_pct")
    if (roce is not None and roce >= th["roce_min_pct"]) and (
        roe is None or roe >= th["roe_min_pct"]
    ):
        pts += 2.0
        hits.append(f"ROCE {roce:.0f}%")

    de = fundamentals.get("debt_to_equity")
    if de is not None and de <= th["debt_to_equity_max"]:
        pts += 2.0
        hits.append("Low D/E")

    eps_g = fundamentals.get("eps_growth_3y_pct")
    sales_g = fundamentals.get("sales_growth_3y_pct")
    if (eps_g is not None and eps_g >= th["eps_growth_3y_min_pct"]) or (
        sales_g is not None and sales_g >= th["sales_growth_3y_min_pct"]
    ):
        pts += 2.0
        hits.append("3Y Growth+")

    return round(_clamp(pts, 0.0, max_pts), 1), hits


def score_value_buy_setup(
    mtf: dict[str, Any],
    horizon: str,
    cfg: dict[str, Any],
    fundamentals: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Score a Short-Term or Long-Term Value Buy candidate out of 50 points.

    Honors user rule:
      - Monthly RSI > 60
      - Compare all indicators across 1M, 1W, 1D
      - Daily RSI reversing at ~40 zone (35–48 hooking up), or optional Daily > 60
      - Optional fundamentals bonus (max 8 pts), never blocking
    """
    vb_cfg = cfg["value_buy_criteria"]
    m, w, d = mtf["1M"], mtf["1W"], mtf["1D"]
    notes: list[str] = []

    m_rsi = float(m.get("rsi") or 0.0)
    w_rsi = float(w.get("rsi") or 0.0)
    d_rsi = float(d.get("rsi") or 0.0)
    d_rsi_min_recent = float(d.get("rsi_min_recent") or d_rsi)

    z_min = float(vb_cfg["daily_reversal_zone_min"])
    z_max = float(vb_cfg["daily_reversal_zone_max"])
    require_d_gt_60 = bool(vb_cfg.get("require_daily_rsi_above_60", False))

    # 1) MTF RSI Range-Shift (max 16 pts)
    rsi_pts = 0.0
    if m_rsi >= float(vb_cfg["monthly_rsi_min"]):
        rsi_pts += 7.0
        notes.append(f"1M RSI {m_rsi:.0f}>60")
    elif m_rsi >= 55.0:
        rsi_pts += 3.5

    if w_rsi >= float(vb_cfg.get("weekly_rsi_strong_threshold", 60.0)):
        rsi_pts += 4.0
        notes.append(f"1W RSI {w_rsi:.0f}")
    elif w_rsi >= float(vb_cfg.get("weekly_rsi_min", 45.0)):
        rsi_pts += 2.5

    d_reversal = (
        z_min <= d_rsi_min_recent <= z_max
        and (d.get("rsi_rising") or not vb_cfg.get("daily_rsi_hook_up_required", True))
    )
    if require_d_gt_60:
        if d_rsi >= 60.0 and d_reversal:
            rsi_pts += 5.0
            notes.append("1D >60 after 40 rev")
        elif d_rsi >= 60.0:
            rsi_pts += 3.0
    else:
        if d_reversal:
            rsi_pts += 5.0
            notes.append("1D RSI~40 rev")
        elif d_rsi_min_recent <= 50.0 and d.get("rsi_rising"):
            rsi_pts += 2.5
    rsi_pts = _clamp(rsi_pts, 0.0, 16.0)

    # 2) Price Action & EMA Support (max 12 pts)
    pa_pts = 0.0
    if m.get("above_ema20"):
        pa_pts += 4.0
    if d.get("above_ema200") or w.get("above_ema50"):
        pa_pts += 3.0
        notes.append("Major EMA hold")
    if d.get("bullish_reversal"):
        pa_pts += 3.0
        notes.append("Reversal candle")
    if horizon == "short_term" and d.get("candle_strength", 0.5) >= 0.55:
        pa_pts += 2.0
    elif horizon == "long_term" and w.get("above_ema20"):
        pa_pts += 2.0
    pa_pts = _clamp(pa_pts, 0.0, 12.0)

    # 3) Bollinger Band Value Zone (max 6 pts)
    bb_pts = 0.0
    if d.get("bb_lower_touch"):
        bb_pts += 4.0
        notes.append("BB lower zone")
    elif (d.get("bb_pct_b") or 0.5) <= 0.45:
        bb_pts += 2.5
    if (m.get("bb_pct_b") or 0.5) >= 0.5:
        bb_pts += 2.0
    bb_pts = _clamp(bb_pts, 0.0, 6.0)

    # 4) ADX & Volume Stabilization (max 8 pts)
    vol_pts = 0.0
    d_adx = float(d.get("adx") or 0.0)
    if d_adx <= 32.0:
        vol_pts += 3.0
    if d.get("vol_ratio", 1.0) >= 1.1 and d.get("candle_strength", 0.5) >= 0.5:
        vol_pts += 3.0
        notes.append("Rev volume")
    elif d.get("vol_ratio", 1.0) >= 0.85:
        vol_pts += 1.5
    if w.get("rsi_rising") or d.get("rsi_rising"):
        vol_pts += 2.0
    vol_pts = _clamp(vol_pts, 0.0, 8.0)

    # 5) Optional GARP / Quality Fundamentals (max 8 pts, non-blocking)
    fund_pts, fund_tags = _score_optional_fundamentals(fundamentals, cfg)
    notes.extend(fund_tags)

    total = round(rsi_pts + pa_pts + bb_pts + vol_pts + fund_pts, 1)

    if require_d_gt_60:
        daily_ok = d_rsi >= 60.0 and d_rsi_min_recent <= 52.0
    else:
        daily_ok = d_reversal or (z_min - 2 <= d_rsi <= z_max + 4 and d.get("rsi_rising"))

    qualified = bool(
        m_rsi >= float(vb_cfg["monthly_rsi_min"])
        and daily_ok
        and (m.get("above_ema20") or d.get("above_ema200"))
    )

    return {
        "setup_points": total,
        "qualified": qualified,
        "breakdown": {
            "rsi_range_shift": round(rsi_pts, 1),
            "pa_ema_support": round(pa_pts, 1),
            "bollinger_value": round(bb_pts, 1),
            "adx_volume_stab": round(vol_pts, 1),
            "optional_fundamentals": round(fund_pts, 1),
        },
        "tags": notes,
    }


def score_cup_breakout_setup(
    mtf: dict[str, Any],
    cup: dict[str, Any],
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Score a multi-year (>= 1 year) Cup Breakout setup out of 50 points."""
    c_cfg = cfg["cup_breakout_criteria"]
    if not cup.get("cup_found"):
        return {
            "setup_points": 0.0,
            "qualified": False,
            "breakdown": {},
            "tags": [],
        }

    m, w, d = mtf["1M"], mtf["1W"], mtf["1D"]
    notes: list[str] = [cup["breakout_label"], cup["status"]]
    years = float(cup["years"])

    # 1) Cup Duration (max 15 pts)
    if years >= 5.0:
        dur_pts = 15.0
    elif years >= 3.0:
        dur_pts = 12.0
    elif years >= 2.0:
        dur_pts = 9.0
    else:
        dur_pts = 6.0
    if cup.get("is_ath"):
        dur_pts = _clamp(dur_pts + 1.0, 0.0, 15.0)

    # 2) Cup Quality & Rim Proximity (max 10 pts)
    depth = float(cup["cup_depth_pct"])
    pct_rim = float(cup["pct_from_rim"])
    qual_pts = 0.0
    if 20.0 <= depth <= 55.0:
        qual_pts += 5.0
        notes.append(f"Depth {depth:.0f}%")
    else:
        qual_pts += 3.0
    if 0.0 <= pct_rim <= 8.0:
        qual_pts += 5.0
    elif -2.0 <= pct_rim < 0.0:
        qual_pts += 3.5
    else:
        qual_pts += 2.5

    # 3) MTF Trend & RSI (max 12 pts)
    mtf_pts = 0.0
    if m.get("above_ema20"):
        mtf_pts += 4.0
    if w.get("above_ema20"):
        mtf_pts += 3.0
    if d.get("above_ema20"):
        mtf_pts += 2.0
    if float(m.get("rsi") or 0.0) >= float(c_cfg.get("rsi_monthly_min", 55.0)):
        mtf_pts += 3.0
    mtf_pts = _clamp(mtf_pts, 0.0, 12.0)

    # 4) Bollinger Band & ADX (max 6 pts)
    bb_adx_pts = 0.0
    if d.get("bb_upper_breakout") or w.get("bb_upper_breakout") or d.get("bb_squeeze"):
        bb_adx_pts += 3.0
    elif (d.get("bb_pct_b") or 0.0) >= 0.7:
        bb_adx_pts += 2.0
    d_adx = float(d.get("adx") or 0.0)
    if d_adx >= 20.0 and d.get("adx_rising"):
        bb_adx_pts += 3.0
    elif d_adx >= 20.0:
        bb_adx_pts += 2.0
    bb_adx_pts = _clamp(bb_adx_pts, 0.0, 6.0)

    # 5) Volume Confirmation (max 7 pts)
    vr = float(d.get("vol_ratio") or 1.0)
    if vr >= 2.0:
        vol_pts = 7.0
        notes.append(f"Vol {vr:.1f}x")
    elif vr >= 1.5:
        vol_pts = 5.5
        notes.append(f"Vol {vr:.1f}x")
    elif vr >= float(c_cfg.get("volume_ratio_min", 1.25)):
        vol_pts = 4.0
    else:
        vol_pts = 1.5

    total = round(dur_pts + qual_pts + mtf_pts + bb_adx_pts + vol_pts, 1)
    qualified = bool(
        years >= float(c_cfg.get("min_years", 1.0))
        and (not c_cfg.get("require_above_ema20_monthly", True) or m.get("above_ema20"))
        and (not c_cfg.get("require_above_ema20_weekly", True) or w.get("above_ema20"))
    )

    return {
        "setup_points": total,
        "qualified": qualified,
        "breakdown": {
            "cup_duration": round(dur_pts, 1),
            "cup_quality_rim": round(qual_pts, 1),
            "mtf_trend_rsi": round(mtf_pts, 1),
            "bb_adx": round(bb_adx_pts, 1),
            "volume": round(vol_pts, 1),
        },
        "tags": notes,
    }


def compute_trade_levels(
    entry: float,
    atr: float | None,
    swing_low: float | None,
    ema20: float | None,
    ema50: float | None,
    horizon: str,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    """Hybrid Structure + ATR Stop-Loss and R:R Targets."""
    h_cfg = cfg["horizons"][horizon]
    atr_val = float(atr) if (atr and atr > 0) else entry * 0.025
    atr_cap = atr_val * float(h_cfg["atr_sl_cap_multiplier"])

    # Choose clean structural invalidation below entry
    candidates: list[float] = []
    if swing_low and swing_low < entry:
        candidates.append(swing_low * 0.995)
    if ema20 and ema20 < entry and horizon == "short_term":
        candidates.append(ema20 * 0.99)
    if ema50 and ema50 < entry and horizon == "long_term":
        candidates.append(ema50 * 0.985)

    struct_sl = max(candidates) if candidates else (entry - atr_cap)
    # Apply ATR risk cap so SL is never excessively wide or micro-tight
    raw_risk = entry - struct_sl
    min_risk = atr_val * 0.75
    risk = _clamp(raw_risk, min_risk, atr_cap)
    sl = round(entry - risk, 2)

    rr_mults = h_cfg["target_rr_multiples"]
    t1 = round(entry + risk * float(rr_mults[0]), 2)
    t2 = round(entry + risk * float(rr_mults[1]), 2)
    t3 = round(entry + risk * float(rr_mults[2]), 2)
    trail_ema = int(h_cfg["trailing_ema"])

    return {
        "entry": round(entry, 2),
        "sl": sl,
        "risk_pct": round((risk / entry * 100.0) if entry > 0 else 0.0, 2),
        "t1": t1,
        "t2": t2,
        "t3": t3,
        "rr_label": f"1:{rr_mults[0]} / 1:{rr_mults[1]} / 1:{rr_mults[2]}",
        "trail": f"{trail_ema} EMA",
    }


def score_total(
    global_pts: float,
    india_pts: float,
    sector_pts: float,
    seasonality_pts: float,
    news_pts: float,
    setup_pts: float,
    regime_penalty: float,
    cfg: dict[str, Any],
) -> dict[str, Any]:
    raw_total = (
        global_pts + india_pts + sector_pts + seasonality_pts + news_pts + setup_pts
    )
    final = round(_clamp(raw_total - regime_penalty, 0.0, 100.0), 1)
    tier_info = classify_tier(final, cfg)
    return {
        "raw_total": round(raw_total, 1),
        "penalty": round(regime_penalty, 1),
        "total_score": final,
        "tier": tier_info["tier"],
        "action": tier_info["action"],
        "components": {
            "global": round(global_pts, 1),
            "india": round(india_pts, 1),
            "sector": round(sector_pts, 1),
            "seasonality_10y": round(seasonality_pts, 1),
            "news": round(news_pts, 1),
            "setup": round(setup_pts, 1),
        },
    }
