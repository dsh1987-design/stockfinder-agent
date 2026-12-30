"""Multi-page FastAPI web dashboard for stockfinder-agent (Light Theme + Live Realtime Quotes + TradingView Verify)."""

from __future__ import annotations

import calendar
import csv
import io
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import unquote

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from webapp.state import ROOT, is_index_ticker, store, to_tradingview_symbol

WEBAPP_DIR = Path(__file__).resolve().parent
TEMPLATES_DIR = WEBAPP_DIR / "templates"
STATIC_DIR = WEBAPP_DIR / "static"

app = FastAPI(
    title="stockfinder-agent Dashboard",
    description="Light-theme multi-page NSE equity scanner with live Yahoo Finance quotes & TradingView cup verification",
    version="2.0.0",
)

app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))


def _load_scanner_config() -> dict[str, Any]:
    return json.loads((ROOT / "config" / "scanner_config.json").read_text(encoding="utf-8"))


def _parse_chartink_sections() -> list[dict[str, str]]:
    md = (ROOT / "references" / "chartink_queries.md").read_text(encoding="utf-8")
    sections: list[dict[str, str]] = []
    parts = re.split(r"\n##\s+", md)
    for part in parts[1:]:
        lines = part.splitlines()
        title = lines[0].strip()
        body = "\n".join(lines[1:]).strip()
        code_blocks = re.findall(r"```text\n(.*?)```", body, flags=re.DOTALL)
        sections.append(
            {
                "title": title,
                "clause": code_blocks[0].strip() if code_blocks else "",
                "notes": re.sub(r"```.*?```", "", body, flags=re.DOTALL).strip(),
            }
        )
    return sections


def _summary_counts(report: dict[str, Any]) -> dict[str, int]:
    secs = report.get("sections", {})
    all_rows = []
    for k in ("short_term_breakout", "long_term_breakout", "short_term_value_buy", "long_term_value_buy", "cup_breakout"):
        all_rows.extend(secs.get(k, []))
    unique_syms = {r["symbol"]: r["badge"]["code"] for r in all_rows}
    cup_rows = secs.get("cup_breakout", [])
    return {
        "st_bo": len(secs.get("short_term_breakout", [])),
        "lt_bo": len(secs.get("long_term_breakout", [])),
        "st_vb": len(secs.get("short_term_value_buy", [])),
        "lt_vb": len(secs.get("long_term_value_buy", [])),
        "cup": len(cup_rows),
        "cup_verified": sum(1 for r in cup_rows if store.get_cup_status(r["symbol"]) == "verified"),
        "unique_picks": len(unique_syms),
        "fno_count": sum(1 for v in unique_syms.values() if v == "fno"),
        "cash_count": sum(1 for v in unique_syms.values() if v == "cash"),
        "ban_count": sum(1 for v in unique_syms.values() if v == "fno_ban"),
    }


def _enrich_cups(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        copy = dict(r)
        copy["tv_status"] = store.get_cup_status(r["symbol"])
        copy["tv_symbol"] = to_tradingview_symbol(r["symbol"])
        out.append(copy)
    return out


def _base_ctx(request: Request, active_page: str) -> dict[str, Any]:
    report = store.get_report()
    secs = dict(report.get("sections", {}))
    secs["cup_breakout"] = _enrich_cups(secs.get("cup_breakout", []))
    return {
        "request": request,
        "active_page": active_page,
        "report": report,
        "meta": report.get("meta", {}),
        "macro": report.get("macro", {}),
        "sections": secs,
        "counts": _summary_counts(report),
        "months": [(m, calendar.month_name[m]) for m in range(1, 13)],
        "is_running": store.is_running,
        "last_error": store.last_error,
    }


@app.get("/healthz")
def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/", response_class=HTMLResponse)
def page_overview(request: Request) -> HTMLResponse:
    ctx = _base_ctx(request, "overview")
    secs = ctx["sections"]
    ctx["top_st_bo"] = secs.get("short_term_breakout", [])[:5]
    ctx["top_lt_bo"] = secs.get("long_term_breakout", [])[:5]
    ctx["top_vb"] = secs.get("short_term_value_buy", [])[:5] or secs.get("long_term_value_buy", [])[:5]
    ctx["top_cup"] = secs.get("cup_breakout", [])[:5]
    return templates.TemplateResponse(request, "overview.html", ctx)


@app.get("/breakouts", response_class=HTMLResponse)
def page_breakouts(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "breakouts.html", _base_ctx(request, "breakouts"))


@app.get("/value-buy", response_class=HTMLResponse)
def page_value_buy(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "value_buy.html", _base_ctx(request, "value_buy"))


@app.get("/cup-breakouts", response_class=HTMLResponse)
def page_cup_breakouts(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "cup_breakouts.html", _base_ctx(request, "cup_breakouts"))


@app.get("/insights", response_class=HTMLResponse)
def page_insights(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(request, "insights.html", _base_ctx(request, "insights"))


@app.get("/stock/{symbol:path}", response_class=HTMLResponse)
def page_stock_detail(request: Request, symbol: str) -> HTMLResponse:
    raw = unquote(symbol).strip().upper()
    ctx = _base_ctx(request, "stock_detail")
    if is_index_ticker(raw):
        prof = store.build_live_index_profile(raw)
        ctx["is_index"] = True
        ctx["symbol"] = raw
        ctx["tv_symbol"] = prof["tv_symbol"]
        ctx["index_profile"] = prof
        ctx["entries"] = []
        ctx["primary"] = None
        ctx["cup_entry"] = None
        return templates.TemplateResponse(request, "stock_detail.html", ctx)

    entries = store.find_symbol_entries(raw)
    if not entries:
        # Still allow live deep-dive for ANY arbitrary NSE stock symbol!
        prof = store.build_live_index_profile(raw, label=raw)
        ctx["is_index"] = True
        ctx["symbol"] = raw
        ctx["tv_symbol"] = to_tradingview_symbol(raw)
        ctx["index_profile"] = prof
        ctx["entries"] = []
        ctx["primary"] = None
        ctx["cup_entry"] = None
        return templates.TemplateResponse(request, "stock_detail.html", ctx)

    ctx["is_index"] = False
    ctx["symbol"] = raw
    ctx["tv_symbol"] = to_tradingview_symbol(raw)
    ctx["entries"] = entries
    ctx["primary"] = entries[0]
    ctx["cup_entry"] = next((e for e in entries if e.get("cup")), None)
    return templates.TemplateResponse(request, "stock_detail.html", ctx)


@app.get("/chartink", response_class=HTMLResponse)
def page_chartink(request: Request) -> HTMLResponse:
    ctx = _base_ctx(request, "chartink")
    ctx["chartink_sections"] = _parse_chartink_sections()
    ctx["scanner_config"] = _load_scanner_config()
    return templates.TemplateResponse(request, "chartink.html", ctx)


def _load_supertrend_data(force_run: bool = False) -> dict[str, Any]:
    bt_path = ROOT / "reports" / "supertrend_backtest.json"
    if force_run or not bt_path.exists():
        import sys
        scripts_dir = str(ROOT / "scripts")
        if scripts_dir not in sys.path:
            sys.path.insert(0, scripts_dir)
        from backtest_supertrend import run_all_backtests

        return run_all_backtests(save_path=bt_path)
    return json.loads(bt_path.read_text(encoding="utf-8"))


@app.get("/supertrend-backtest", response_class=HTMLResponse)
def page_supertrend_backtest(request: Request) -> HTMLResponse:
    ctx = _base_ctx(request, "supertrend_backtest")
    ctx["bt_meta"] = _load_supertrend_data().get("meta", {})
    return templates.TemplateResponse(request, "supertrend_backtest.html", ctx)


@app.get("/api/supertrend")
def api_supertrend() -> JSONResponse:
    return JSONResponse(_load_supertrend_data())


@app.post("/api/supertrend/run")
def api_supertrend_run() -> JSONResponse:
    try:
        data = _load_supertrend_data(force_run=True)
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return JSONResponse({"ok": True, "meta": data["meta"]})


@app.get("/api/supertrend/export.csv", response_class=PlainTextResponse)
def api_supertrend_csv() -> PlainTextResponse:
    data = _load_supertrend_data()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Asset", "Ticker", "Params", "Timeframe", "Mode", "Signal_Now",
        "Start", "End", "Years", "Bars", "Gross_Ret_Pct", "Net_Ret_Pct",
        "BuyHold_Pct", "Alpha_Pct", "CAGR_Pct", "Max_DD_Pct", "Sharpe",
        "Sortino", "Calmar", "Win_Rate_Pct", "Profit_Factor", "Expectancy_Pct",
        "Trades", "Longs", "Shorts", "Avg_Hold_Days", "Max_Losing_Streak", "Final_Equity_USD",
    ])
    for r in data.get("results", []):
        writer.writerow([
            r["asset_label"], r["ticker"], r["params"], r["timeframe"], r["mode_label"],
            r["current_signal"], r["start_date"], r["end_date"], r["years"], r["bars"],
            r["gross_return_pct"], r["net_return_pct"], r["bh_return_pct"], r["alpha_vs_bh_pct"],
            r["cagr_pct"], r["max_dd_pct"], r["sharpe"], r["sortino"], r["calmar"],
            r["win_rate_pct"], r["profit_factor"], r["expectancy_pct"], r["total_trades"],
            r["long_trades"], r["short_trades"], r["avg_hold_days"], r["max_losing_streak"],
            r["final_equity"],
        ])
    return PlainTextResponse(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="supertrend_backtest_all_combos.csv"'},
    )


# ---------- JSON & Export APIs ----------


@app.get("/api/report")
def api_report() -> JSONResponse:
    return JSONResponse(store.get_report())


@app.get("/api/insights")
def api_insights() -> JSONResponse:
    report = store.get_report()
    secs = report.get("sections", {})
    macro = report.get("macro", {})

    strategy_keys = [
        ("short_term_breakout", "ST Breakout"),
        ("long_term_breakout", "LT Breakout"),
        ("short_term_value_buy", "ST Value Buy"),
        ("long_term_value_buy", "LT Value Buy"),
        ("cup_breakout", "Cup Breakout"),
    ]
    strategy_stats = []
    tier_counts = {"A+": 0, "A": 0, "B": 0, "Watchlist": 0}
    mtf_align_counts = {"3/3 BULL": 0, "2/3 BULL": 0, "1/3 BULL": 0, "0/3 BEAR/MIXED": 0}

    seen_align: set[str] = set()
    seasonality_points = []
    seen_seas: set[str] = set()

    for key, label in strategy_keys:
        rows = secs.get(key, [])
        scores = [float(r["score"]["total_score"]) for r in rows]
        avg_score = round(sum(scores) / len(scores), 1) if scores else 0.0
        max_score = round(max(scores), 1) if scores else 0.0
        strategy_stats.append(
            {
                "key": key,
                "label": label,
                "count": len(rows),
                "avg_score": avg_score,
                "max_score": max_score,
            }
        )
        for r in rows:
            tier = r["score"]["tier"]
            tier_counts[tier] = tier_counts.get(tier, 0) + 1
            sym = r["symbol"]
            if sym not in seen_align:
                seen_align.add(sym)
                al = r["mtf"].get("alignment", "0/3 BEAR/MIXED")
                mtf_align_counts[al] = mtf_align_counts.get(al, 0) + 1
            if sym not in seen_seas:
                seen_seas.add(sym)
                seas = r["seasonality"]
                seasonality_points.append(
                    {
                        "symbol": sym,
                        "sector": r["sector"],
                        "badge": r["badge"]["code"],
                        "win_rate": seas["win_rate_pct"],
                        "median_return": seas["median_return_pct"],
                        "score": r["score"]["total_score"],
                    }
                )

    cup_chart = [
        {
            "symbol": r["symbol"],
            "years": r["cup"]["years"],
            "label": r["cup"]["breakout_label"],
            "depth": r["cup"]["cup_depth_pct"],
            "shape_score": r["cup"].get("cup_shape_score", 70),
            "shape_label": r["cup"].get("shape_label", "Rounding Base"),
            "tv_status": store.get_cup_status(r["symbol"]),
            "score": r["score"]["total_score"],
            "status": r["cup"]["status"],
            "badge": r["badge"]["code"],
        }
        for r in secs.get("cup_breakout", [])
    ]

    return JSONResponse(
        {
            "counts": _summary_counts(report),
            "sectors": macro.get("sector_rows", []),
            "strategy_stats": strategy_stats,
            "tier_counts": tier_counts,
            "mtf_align_counts": mtf_align_counts,
            "seasonality_points": seasonality_points,
            "cup_chart": cup_chart,
        }
    )


@app.get("/api/stock/{symbol:path}/chart")
def api_stock_chart(symbol: str, tf: str = Query("1D")) -> JSONResponse:
    raw = unquote(symbol).strip().upper()
    return JSONResponse(store.get_chart_payload(raw, timeframe=tf))


class ScanRequest(BaseModel):
    mode: str = "live"
    month: int = 1
    symbols: str = ""
    max_stocks: int = 40


@app.post("/api/scan")
def api_run_scan(req: ScanRequest) -> JSONResponse:
    syms = [s.strip() for s in req.symbols.split(",") if s.strip()] if req.symbols else None
    month = req.month if (1 <= req.month <= 12) else None
    max_s = req.max_stocks if req.max_stocks > 0 else None
    try:
        report = store.execute_scan(
            mode=req.mode if req.mode in ("demo", "live") else "live",
            target_month=month,
            symbols=syms,
            max_stocks=max_s,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return JSONResponse({"ok": True, "meta": report["meta"], "counts": _summary_counts(report)})


class CupVerifyRequest(BaseModel):
    symbol: str
    status: str


@app.post("/api/cup/verify")
def api_cup_verify(req: CupVerifyRequest) -> JSONResponse:
    return JSONResponse(store.set_cup_verification(req.symbol, req.status))


@app.get("/api/export/{section}.csv", response_class=PlainTextResponse)
def api_export_csv(section: str) -> PlainTextResponse:
    secs = store.get_report().get("sections", {})
    if section not in secs:
        raise HTTPException(status_code=404, detail="Unknown section")
    rows = secs[section]
    buf = io.StringIO()
    writer = csv.writer(buf)
    header = [
        "Badge",
        "Symbol",
        "Sector",
        "Price",
        "MTF",
        "RSI_M",
        "RSI_W",
        "RSI_D",
        "ADX_D",
        "Vol_Ratio",
        "Seasonality",
        "Score",
        "Tier",
        "Entry",
        "SL",
        "Risk_Pct",
        "T1",
        "T2",
        "T3",
        "Trail",
    ]
    if section == "cup_breakout":
        header.extend(["Breakout_Years", "Breakout_Label", "Shape_Label", "Shape_Score", "TV_Status", "Prev_Peak", "Prev_Peak_Date", "Cup_Depth_Pct", "Measured_Move", "TradingView_URL"])
    writer.writerow(header)
    for r in rows:
        m, w, d = r["mtf"]["1M"], r["mtf"]["1W"], r["mtf"]["1D"]
        t = r["trade"]
        out = [
            r["badge"]["label"],
            r["symbol"],
            r["sector"],
            d["close"],
            r["mtf"]["summary_badge"],
            m.get("rsi"),
            w.get("rsi"),
            d.get("rsi"),
            d.get("adx"),
            d.get("vol_ratio"),
            r["seasonality"]["summary"],
            r["score"]["total_score"],
            r["score"]["tier"],
            t["entry"],
            t["sl"],
            t["risk_pct"],
            t["t1"],
            t["t2"],
            t["t3"],
            t["trail"],
        ]
        if section == "cup_breakout":
            c = r["cup"]
            out.extend([
                c["years"],
                c["breakout_label"],
                c.get("shape_label", ""),
                c.get("cup_shape_score", ""),
                store.get_cup_status(r["symbol"]),
                c["rim_price"],
                c["rim_date"],
                c["cup_depth_pct"],
                c["measured_move_target"],
                f"https://www.tradingview.com/chart/?symbol=NSE%3A{r['symbol']}",
            ])
        writer.writerow(out)
    return PlainTextResponse(
        buf.getvalue(),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{section}.csv"'},
    )
