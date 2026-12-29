#!/usr/bin/env python3
"""Main CLI runner for stockfinder-agent.

Supports:
  - Live mode (requires yfinance): python3 scripts/run_scan.py --universe nifty500 --html
  - Targeted symbols:            python3 scripts/run_scan.py --symbols RELIANCE,TCS,INFY --html
  - Offline demo/smoke mode:     python3 scripts/run_scan.py --demo --html
"""

from __future__ import annotations

import argparse
import calendar
from datetime import date, timedelta
import json
import math
from pathlib import Path
import random
import sys
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from indicators import Bar, analyze_mtf, detect_cup_breakout
from render_report import render_html, render_markdown
from scoring import (
    compute_trade_levels,
    score_breakout_setup,
    score_cup_breakout_setup,
    score_macro_regime,
    score_total,
    score_value_buy_setup,
)
from seasonality import compute_monthly_seasonality
from universe import CONFIG_PATH, ROOT, UNIVERSE_PATH, format_badge, load_json, load_universe


def _default_target_month(today: date) -> int:
    # In the final week of a month, default to the upcoming trading month
    return ((today.month % 12) + 1) if today.day >= 24 else today.month


def _generate_synthetic_bars(
    pattern: str,
    seed: int,
    base_price: float = 500.0,
    end_date: date | None = None,
    years: int = 10,
    boost_month: int | None = None,
) -> list[Bar]:
    """Generate realistic multi-year daily OHLCV bars for offline demo & tests."""
    rng = random.Random(seed)
    end_dt = end_date or date.today()
    cur = end_dt - timedelta(days=int(years * 365.25))
    trading_days: list[date] = []
    while cur <= end_dt:
        if cur.weekday() < 5:
            trading_days.append(cur)
        cur += timedelta(days=1)

    n = len(trading_days)
    if pattern in ("cup_5yr", "cup_2yr", "cup_short_6m"):
        cup_days = {"cup_5yr": 1300, "cup_2yr": 520, "cup_short_6m": 130}[pattern]
        rim_target = base_price * 2.0
        depth_mult = 0.62 if pattern == "cup_5yr" else (0.70 if pattern == "cup_2yr" else 0.78)
        cup_bottom = rim_target * depth_mult
        bars_cup: list[Bar] = []
        for i, dt in enumerate(trading_days):
            rem = n - 1 - i
            vol_mult = 1.0
            if rem > cup_days:
                # Uptrend leading into the prior peak
                progress = i / max(1, n - 1 - cup_days)
                ideal = base_price + (rim_target - base_price) * (progress ** 0.9)
            elif rem >= 15:
                # Smooth U-shaped rounding cup base staying below rim_target
                t = (cup_days - rem) / max(1, cup_days - 15)  # 0 at peak -> 1 near breakout
                ideal = rim_target - (rim_target - cup_bottom) * math.sin(math.pi * t)
                if t > 0.92:
                    ideal = min(ideal, rim_target * 0.985)
            else:
                # Fresh breakout above prior peak
                t = (15 - rem) / 15.0
                ideal = rim_target * (0.985 + 0.055 * t)
                vol_mult = 1.85 if rem <= 2 else 1.4
            noise = rng.gauss(0.0, 0.008)
            close_p = max(10.0, ideal * (1.0 + noise))
            # Enforce exact rim peak and never prematurely cross during cup interior
            if rem == cup_days:
                close_p = rim_target
                high_p = rim_target * 1.005
                open_p = rim_target * 0.992
                low_p = rim_target * 0.985
            else:
                if 15 <= rem < cup_days:
                    close_p = min(close_p, rim_target * 0.982)
                open_p = close_p * (1.0 + rng.gauss(0.0, 0.003))
                high_p = max(open_p, close_p) * (1.0 + rng.uniform(0.002, 0.007))
                if 15 <= rem < cup_days:
                    high_p = min(high_p, rim_target * 0.988)
                low_p = max(5.0, min(open_p, close_p) * (1.0 - rng.uniform(0.002, 0.007)))
            base_vol = 1_100_000.0 * rng.uniform(0.75, 1.25)
            bars_cup.append(
                Bar(
                    date=dt,
                    open=round(open_p, 2),
                    high=round(high_p, 2),
                    low=round(low_p, 2),
                    close=round(close_p, 2),
                    volume=round(base_vol * vol_mult, 0),
                )
            )
        return bars_cup

    price = base_price
    bars: list[Bar] = []

    for i, dt in enumerate(trading_days):
        rem = n - 1 - i
        drift = 0.00045
        vol_mult = 1.0
        vol_sigma = 0.011

        if boost_month and dt.month == boost_month:
            drift += 0.0018

        if pattern == "breakout_st":
            if 22 <= rem <= 65:
                drift = 0.0001
                vol_sigma = 0.006  # tight BB squeeze base
            elif rem < 22:
                drift = 0.0065
                vol_mult = 1.9 if rem <= 2 else 1.25
        elif pattern == "breakout_lt":
            drift = 0.00075
            if rem < 30:
                drift = 0.0042
                vol_mult = 1.65 if rem <= 2 else 1.2
        elif pattern == "value_pullback":
            # Strong long-term uptrend (Monthly RSI > 60) -> pullback -> reversal hook at ~40 daily RSI
            drift = 0.00095
            if 3 <= rem <= 16:
                drift = -0.0105
                vol_mult = 0.8
            elif rem < 3:
                drift = 0.0125
                vol_mult = 1.45
        elif pattern == "neutral":
            drift = 0.00025 + 0.0006 * math.sin(i / 45.0)
        elif pattern == "weak":
            drift = -0.00035

        ret = drift + rng.gauss(0.0, vol_sigma)
        open_p = price * (1.0 + rng.gauss(0.0, 0.002))
        close_p = max(10.0, price * (1.0 + ret))
        spread = abs(close_p - open_p) + price * rng.uniform(0.003, 0.009)
        high_p = max(open_p, close_p) + spread * 0.45
        low_p = max(5.0, min(open_p, close_p) - spread * 0.45)

        if pattern == "value_pullback" and rem == 0:
            # Crisp bullish reversal close near high
            open_p = price * 0.992
            low_p = open_p * 0.985
            close_p = price * 1.022
            high_p = close_p * 1.004

        base_vol = 1_200_000.0 * rng.uniform(0.75, 1.25)
        bars.append(
            Bar(
                date=dt,
                open=round(open_p, 2),
                high=round(high_p, 2),
                low=round(low_p, 2),
                close=round(close_p, 2),
                volume=round(base_vol * vol_mult, 0),
            )
        )
        price = close_p
    return bars


def _fetch_yfinance_bars(ticker: str, period: str = "10y") -> list[Bar]:
    import yfinance as yf  # type: ignore

    df = yf.download(ticker, period=period, interval="1d", progress=False, auto_adjust=True)
    if df is None or df.empty:
        return []
    bars: list[Bar] = []
    for idx, row in df.iterrows():
        dt = idx.date() if hasattr(idx, "date") else date.fromisoformat(str(idx)[:10])

        def _val(col: str) -> float:
            v = row[col]
            if hasattr(v, "iloc"):
                v = v.iloc[0]
            return float(v)

        bars.append(
            Bar(
                date=dt,
                open=_val("Open"),
                high=_val("High"),
                low=_val("Low"),
                close=_val("Close"),
                volume=_val("Volume"),
            )
        )
    return bars


def _build_macro_snapshot(
    uni_cfg: dict[str, Any], cfg: dict[str, Any], demo: bool, today: date
) -> tuple[dict[str, Any], dict[str, float]]:
    ind_cfg = cfg["indicators"]
    global_rows: list[dict[str, Any]] = []
    india_rows: list[dict[str, Any]] = []
    sector_rows: list[dict[str, Any]] = []
    sector_pts_map: dict[str, float] = {}

    if demo:
        for i, g in enumerate(uni_cfg["global_indices"]):
            pct_1w = -0.35 if g["inverse"] else (0.95 if i % 4 != 3 else -0.4)
            above = (not g["inverse"]) if i % 4 != 3 else False
            favorable = (pct_1w <= 0.5 and not above) if g["inverse"] else (pct_1w >= 0 and above)
            global_rows.append(
                {
                    "name": g["name"],
                    "region": g["region"],
                    "pct_1w": pct_1w,
                    "above_ema20": above,
                    "favorable": favorable,
                }
            )
        for i, idx in enumerate(uni_cfg["indian_indices"]):
            is_vix = bool(idx.get("inverse", False))
            close_v = 13.8 if is_vix else (24650 - i * 1800)
            mtf_sum = "M:BEAR · W:NEUTRAL · D:BEAR" if is_vix else "M:BULL · W:BULL · D:BULL"
            rsi_s = "44 / 42 / 39" if is_vix else "66 / 62 / 59"
            health = 0.85 if is_vix else 0.82
            india_rows.append(
                {
                    "name": idx["name"],
                    "close": close_v,
                    "weight": idx["weight"],
                    "mtf_summary": mtf_sum,
                    "rsi_mtf": rsi_s,
                    "health": health,
                }
            )
        demo_sector_rs = {
            "IT": 5.4,
            "PHARMA": 4.2,
            "INFRA": 3.6,
            "BANK": 2.9,
            "FIN_SERVICE": 2.5,
            "AUTO": 1.8,
            "ENERGY": 1.1,
            "PSU_BANK": 0.6,
            "REALTY": -0.4,
            "METAL": -1.2,
            "FMCG": -1.8,
            "MEDIA": -3.1,
        }
        sorted_secs = sorted(demo_sector_rs.items(), key=lambda x: x[1], reverse=True)
        for rank, (sec, rs_pct) in enumerate(sorted_secs):
            pts = round(max(2.0, 15.0 - rank * 1.1), 1)
            mtf_sum = (
                "M:BULL · W:BULL · D:BULL"
                if rs_pct >= 2.0
                else ("M:BULL · W:NEUTRAL · D:NEUTRAL" if rs_pct >= 0 else "M:NEUTRAL · W:BEAR · D:BEAR")
            )
            sector_rows.append(
                {
                    "sector": sec,
                    "rs_1m_pct": rs_pct,
                    "mtf_summary": mtf_sum,
                    "points": pts,
                }
            )
            sector_pts_map[sec] = pts
    else:
        for g in uni_cfg["global_indices"]:
            try:
                bars = _fetch_yfinance_bars(g["ticker"], period="6mo")
                if len(bars) >= 25:
                    snap = analyze_mtf(bars, ind_cfg)["1D"]
                    c5 = bars[-6].close if len(bars) >= 6 else bars[0].close
                    pct_1w = (bars[-1].close - c5) / c5 * 100.0 if c5 else 0.0
                    above = bool(snap["above_ema20"])
                    favorable = (not above) if g["inverse"] else (above or pct_1w > 0)
                    global_rows.append(
                        {
                            "name": g["name"],
                            "region": g["region"],
                            "pct_1w": round(pct_1w, 2),
                            "above_ema20": above,
                            "favorable": favorable,
                        }
                    )
            except Exception:
                continue

        nifty_1m_ret = 0.0
        for idx in uni_cfg["indian_indices"]:
            try:
                bars = _fetch_yfinance_bars(idx["ticker"], period="2y")
                if len(bars) >= 30:
                    mtf = analyze_mtf(bars, ind_cfg)
                    d = mtf["1D"]
                    if idx["ticker"] == "^NSEI" and len(bars) >= 22:
                        nifty_1m_ret = (bars[-1].close - bars[-22].close) / bars[-22].close * 100.0
                    if idx.get("inverse"):
                        health = 0.9 if d["close"] < 15 else (0.6 if d["close"] < 19 else 0.2)
                    else:
                        bull_n = sum(1 for tf in ("1M", "1W", "1D") if mtf[tf]["above_ema20"])
                        health = bull_n / 3.0
                    india_rows.append(
                        {
                            "name": idx["name"],
                            "close": d["close"],
                            "weight": idx["weight"],
                            "mtf_summary": mtf["summary_badge"],
                            "rsi_mtf": mtf["rsi_mtf"],
                            "health": health,
                        }
                    )
            except Exception:
                continue

        raw_sectors: list[dict[str, Any]] = []
        for sec, ticker in uni_cfg["sector_indices"].items():
            try:
                bars = _fetch_yfinance_bars(ticker, period="2y")
                if len(bars) >= 25:
                    mtf = analyze_mtf(bars, ind_cfg)
                    ret_1m = (bars[-1].close - bars[-22].close) / bars[-22].close * 100.0
                    raw_sectors.append(
                        {
                            "sector": sec,
                            "rs_1m_pct": round(ret_1m - nifty_1m_ret, 2),
                            "mtf_summary": mtf["summary_badge"],
                            "bull_tfs": sum(1 for tf in ("1M", "1W", "1D") if mtf[tf]["above_ema20"]),
                        }
                    )
            except Exception:
                continue
        raw_sectors.sort(key=lambda x: x["rs_1m_pct"], reverse=True)
        n_sec = max(len(raw_sectors), 1)
        for rank, s in enumerate(raw_sectors):
            rank_pts = (n_sec - rank) / n_sec * 10.0
            trend_pts = (s["bull_tfs"] / 3.0) * 5.0
            pts = round(min(15.0, rank_pts + trend_pts), 1)
            sector_rows.append(
                {
                    "sector": s["sector"],
                    "rs_1m_pct": s["rs_1m_pct"],
                    "mtf_summary": s["mtf_summary"],
                    "points": pts,
                }
            )
            sector_pts_map[s["sector"]] = pts

    regime = score_macro_regime(global_rows, india_rows, cfg)
    macro = {
        **regime,
        "global_rows": global_rows,
        "india_rows": india_rows,
        "sector_rows": sector_rows,
    }
    return macro, sector_pts_map


def run_scan(
    demo: bool = False,
    custom_symbols: list[str] | None = None,
    target_month: int | None = None,
    max_stocks: int | None = None,
    write_html: bool = False,
    output_dir: Path | None = None,
) -> dict[str, Any]:
    cfg = load_json(CONFIG_PATH)
    uni_cfg = load_json(UNIVERSE_PATH)
    today = date.today()
    month = target_month or _default_target_month(today)
    month_name = calendar.month_abbr[month]

    stocks, uni_meta = load_universe(
        use_live_nse=(not demo),
        custom_symbols=custom_symbols,
        max_stocks=max_stocks,
    )
    if demo and not custom_symbols:
        # Mark one demo symbol in F&O ban so all three color badges are demonstrated
        for s in stocks:
            if s["symbol"] == "TATASTEEL":
                s["is_fno_ban"] = True

    macro, sector_pts_map = _build_macro_snapshot(uni_cfg, cfg, demo=demo, today=today)

    st_breakout: list[dict[str, Any]] = []
    lt_breakout: list[dict[str, Any]] = []
    st_value: list[dict[str, Any]] = []
    lt_value: list[dict[str, Any]] = []
    cup_breakout: list[dict[str, Any]] = []

    demo_patterns = [
        "breakout_st",
        "breakout_lt",
        "value_pullback",
        "cup_5yr",
        "cup_2yr",
        "neutral",
        "weak",
    ]
    demo_fundamentals = {
        "TCS": {"pe_vs_sector_ratio": 0.96, "peg": 1.4, "roce_pct": 58.0, "roe_pct": 48.0, "debt_to_equity": 0.05, "eps_growth_3y_pct": 12.0, "sales_growth_3y_pct": 11.0},
        "ICICIBANK": {"pe_vs_sector_ratio": 0.95, "peg": 1.1, "roce_pct": 17.0, "roe_pct": 17.5, "debt_to_equity": 0.5, "eps_growth_3y_pct": 22.0, "sales_growth_3y_pct": 16.0},
        "SUNPHARMA": {"pe_vs_sector_ratio": 0.98, "peg": 1.3, "roce_pct": 19.0, "roe_pct": 16.0, "debt_to_equity": 0.1, "eps_growth_3y_pct": 18.0, "sales_growth_3y_pct": 12.0},
        "BEL": {"pe_vs_sector_ratio": 1.05, "peg": 1.45, "roce_pct": 31.0, "roe_pct": 24.0, "debt_to_equity": 0.0, "eps_growth_3y_pct": 20.0, "sales_growth_3y_pct": 14.0},
    }

    min_price = float(cfg["universe"]["min_price_inr"])
    scanned = 0

    for i, stock in enumerate(stocks):
        sym = stock["symbol"]
        sec = stock["sector"]
        if demo:
            pat = demo_patterns[i % len(demo_patterns)]
            bars = _generate_synthetic_bars(
                pattern=pat,
                seed=1000 + i * 17,
                base_price=220.0 + (i % 12) * 145.0,
                end_date=today,
                years=10,
                boost_month=month if pat != "weak" else None,
            )
            news_pts = 8.0 if pat in ("breakout_st", "breakout_lt", "cup_5yr", "cup_2yr") else (7.0 if pat == "value_pullback" else 5.0)
            fundamentals = demo_fundamentals.get(sym)
        else:
            try:
                bars = _fetch_yfinance_bars(f"{sym}.NS", period="10y")
            except Exception:
                bars = []
            news_pts = 5.0  # Neutral baseline until enriched by seasonality-news skill
            fundamentals = None

        if len(bars) < 60:
            continue

        mtf = analyze_mtf(bars, cfg["indicators"])
        d = mtf["1D"]
        if d["close"] < min_price:
            continue
        scanned += 1

        seas = compute_monthly_seasonality(
            bars,
            target_month=month,
            lookback_years=int(cfg["seasonality"]["lookback_years"]),
            min_years_for_full_score=int(cfg["seasonality"]["min_years_for_full_score"]),
            is_monthly_bars=False,
        )
        sec_pts = float(sector_pts_map.get(sec, 7.5))
        badge = format_badge(stock["is_fno"], stock.get("is_fno_ban", False), cfg)

        def _make_entry(
            setup_res: dict[str, Any],
            horizon: str,
            extra: dict[str, Any] | None = None,
        ) -> dict[str, Any]:
            tot = score_total(
                global_pts=macro["global_points"],
                india_pts=macro["india_points"],
                sector_pts=sec_pts,
                seasonality_pts=seas["score"],
                news_pts=news_pts,
                setup_pts=setup_res["setup_points"],
                regime_penalty=macro["penalty_points"],
                cfg=cfg,
            )
            trade = compute_trade_levels(
                entry=d["close"],
                atr=d["atr"],
                swing_low=d["swing_low_10"],
                ema20=d["ema20"],
                ema50=d["ema50"],
                horizon=horizon,
                cfg=cfg,
            )
            row = {
                "symbol": sym,
                "sector": sec,
                "badge": badge,
                "mtf": mtf,
                "seasonality": seas,
                "score": tot,
                "setup_breakdown": setup_res["breakdown"],
                "tags": setup_res["tags"],
                "trade": trade,
            }
            if extra:
                row.update(extra)
            return row

        bo_st = score_breakout_setup(mtf, "short_term", cfg)
        if bo_st["qualified"]:
            st_breakout.append(_make_entry(bo_st, "short_term"))

        bo_lt = score_breakout_setup(mtf, "long_term", cfg)
        if bo_lt["qualified"]:
            lt_breakout.append(_make_entry(bo_lt, "long_term"))

        vb_st = score_value_buy_setup(mtf, "short_term", cfg, fundamentals=fundamentals)
        if vb_st["qualified"]:
            st_value.append(_make_entry(vb_st, "short_term"))

        vb_lt = score_value_buy_setup(mtf, "long_term", cfg, fundamentals=fundamentals)
        if vb_lt["qualified"]:
            lt_value.append(_make_entry(vb_lt, "long_term"))

        cup = detect_cup_breakout(bars, cfg.get("cup_breakout_criteria"))
        if cup.get("cup_found"):
            cup_res = score_cup_breakout_setup(mtf, cup, cfg)
            if cup_res["qualified"]:
                cup_breakout.append(_make_entry(cup_res, "long_term", extra={"cup": cup}))

    for bucket in (st_breakout, lt_breakout, st_value, lt_value):
        bucket.sort(key=lambda x: x["score"]["total_score"], reverse=True)
    # Sort Cup Breakouts by longest base years first, then highest score
    cup_breakout.sort(
        key=lambda x: (float(x["cup"]["years"]), x["score"]["total_score"]),
        reverse=True,
    )

    report = {
        "meta": {
            "scan_date": today.isoformat(),
            "universe": cfg["universe"]["name"],
            "universe_source": "demo_synthetic" if demo else uni_meta["source"],
            "fo_ban_source": "demo_synthetic" if demo else uni_meta["fo_ban_source"],
            "stocks_scanned": scanned,
            "target_month": month,
            "target_month_name": month_name,
            "mode": "demo_synthetic" if demo else "live_yfinance",
        },
        "macro": macro,
        "sections": {
            "short_term_breakout": st_breakout,
            "long_term_breakout": lt_breakout,
            "short_term_value_buy": st_value,
            "long_term_value_buy": lt_value,
            "cup_breakout": cup_breakout,
        },
    }

    out_dir = output_dir or (ROOT / "reports")
    out_dir.mkdir(parents=True, exist_ok=True)
    stem = f"scan_{today.isoformat()}" + ("_demo" if demo else "")
    md_path = out_dir / f"{stem}.md"
    json_path = out_dir / f"{stem}.json"

    md_path.write_text(render_markdown(report), encoding="utf-8")
    json_path.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    written = {"markdown": str(md_path), "json": str(json_path)}

    if write_html:
        html_path = out_dir / f"{stem}.html"
        html_path.write_text(render_html(report), encoding="utf-8")
        written["html"] = str(html_path)

    report["output_files"] = written
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Run stockfinder-agent scanner")
    parser.add_argument("--demo", action="store_true", help="Run offline synthetic demo scan")
    parser.add_argument("--universe", default="nifty500", help="Universe name (default: nifty500)")
    parser.add_argument("--symbols", default="", help="Comma-separated NSE symbols override")
    parser.add_argument("--month", type=int, default=0, help="Target seasonality month 1..12")
    parser.add_argument("--max-stocks", type=int, default=0, help="Limit number of stocks scanned")
    parser.add_argument("--html", action="store_true", help="Also emit self-contained HTML dashboard")
    parser.add_argument("--output-dir", default="", help="Custom output directory")
    args = parser.parse_args()

    symbols = [s.strip() for s in args.symbols.split(",") if s.strip()] if args.symbols else None
    month = args.month if (1 <= args.month <= 12) else None
    out_dir = Path(args.output_dir) if args.output_dir else None

    if not args.demo:
        try:
            import yfinance  # noqa: F401
        except ImportError:
            print(
                "yfinance is not installed. Run `pip install -r requirements.txt` "
                "or pass `--demo` for an offline smoke scan.",
                file=sys.stderr,
            )
            return 2

    report = run_scan(
        demo=args.demo,
        custom_symbols=symbols,
        target_month=month,
        max_stocks=(args.max_stocks if args.max_stocks > 0 else None),
        write_html=args.html,
        output_dir=out_dir,
    )
    secs = report["sections"]
    print(
        f"Scan complete ({report['meta']['mode']}): {report['meta']['stocks_scanned']} stocks | "
        f"Regime: {report['macro']['regime']} | "
        f"ST-BO={len(secs['short_term_breakout'])} LT-BO={len(secs['long_term_breakout'])} "
        f"ST-VB={len(secs['short_term_value_buy'])} LT-VB={len(secs['long_term_value_buy'])} "
        f"CUP={len(secs['cup_breakout'])}"
    )
    for k, p in report["output_files"].items():
        print(f"  {k}: {p}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
