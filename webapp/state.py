"""Live-first thread-safe scan state store, OHLCV chart cache, and TradingView verifier."""

from __future__ import annotations

from datetime import date, datetime, timezone
import json
from pathlib import Path
import sys
import threading
import time
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from indicators import (  # noqa: E402
    Bar,
    analyze_mtf,
    bollinger_bands,
    ema,
    resample_bars,
    rsi_wilder,
)
from run_scan import _fetch_with_retry, _generate_synthetic_bars, run_scan  # noqa: E402
from universe import CONFIG_PATH, UNIVERSE_PATH, load_json  # noqa: E402

TV_INDEX_MAP = {
    "^NSEI": "NSE:NIFTY",
    "^BSESN": "BSE:SENSEX",
    "^NSEBANK": "NSE:BANKNIFTY",
    "^NSEMDCP50": "NSE:NIFTYMIDCAP50",
    "^CRSLDX": "NSE:CNX500",
    "NIFTY_MIDCAP_100.NS": "NSE:CNXMIDCAP",
    "^CNXMID": "NSE:CNXMIDCAP",
    "^CNXSC": "NSE:CNXSMALLCAP",
    "^INDIAVIX": "NSE:INDIAVIX",
    "^CNXIT": "NSE:CNXIT",
    "^CNXAUTO": "NSE:CNXAUTO",
    "^CNXPHARMA": "NSE:CNXPHARMA",
    "^CNXFMCG": "NSE:CNXFMCG",
    "^CNXMETAL": "NSE:CNXMETAL",
    "^CNXENERGY": "NSE:CNXENERGY",
    "^CNXREALTY": "NSE:CNXREALTY",
    "^CNXINFRA": "NSE:CNXINFRA",
    "^CNXPSUBANK": "NSE:CNXPSUBANK",
    "^CNXMEDIA": "NSE:CNXMEDIA",
    "^CNXFIN": "NSE:CNXFINANCE",
    "^GSPC": "SP:SPX",
    "^IXIC": "NASDAQ:IXIC",
    "^DJI": "DJ:DJI",
    "^N225": "INDEX:NKY",
    "^HSI": "HSI:HSI",
    "^GDAXI": "XETR:DAX",
    "DX-Y.NYB": "TVC:DXY",
    "^TNX": "TVC:US10Y",
    "BZ=F": "TVC:UKOIL",
}

LIVE_TTL_SECONDS = 90.0
VERIFY_FILE = ROOT / "reports" / "cup_verifications.json"


def to_tradingview_symbol(symbol_or_ticker: str) -> str:
    raw = symbol_or_ticker.strip().upper()
    if raw in TV_INDEX_MAP:
        return TV_INDEX_MAP[raw]
    clean = raw.replace(".NS", "").replace("NSE:", "")
    return f"NSE:{clean}"


def is_index_ticker(symbol_or_ticker: str) -> bool:
    raw = symbol_or_ticker.strip().upper()
    return raw.startswith("^") or raw in TV_INDEX_MAP


def to_yahoo_ticker(symbol_or_ticker: str) -> str:
    raw = symbol_or_ticker.strip().upper()
    if is_index_ticker(raw) or raw.endswith(".NS") or "=" in raw:
        return raw
    return f"{raw}.NS"


class ScanStore:
    """Holds live scan report, 90s TTL OHLCV bar cache, and Cup TV verification flags."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.report: dict[str, Any] = {}
        self.bars_cache: dict[str, tuple[float, list[Bar]]] = {}
        self.demo_patterns_map: dict[str, str] = {}
        self.cup_verifications: dict[str, str] = {}
        self.last_error: str | None = None
        self.is_running: bool = False
        self._load_verifications()
        self._bootstrap()

    def _load_verifications(self) -> None:
        if VERIFY_FILE.exists():
            try:
                data = json.loads(VERIFY_FILE.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    self.cup_verifications = {str(k).upper(): str(v) for k, v in data.items()}
            except Exception:
                self.cup_verifications = {}

    def set_cup_verification(self, symbol: str, status: str) -> dict[str, str]:
        sym = symbol.strip().upper()
        norm_status = status if status in ("verified", "rejected", "pending") else "pending"
        with self._lock:
            self.cup_verifications[sym] = norm_status
            try:
                VERIFY_FILE.parent.mkdir(parents=True, exist_ok=True)
                VERIFY_FILE.write_text(json.dumps(self.cup_verifications, indent=2), encoding="utf-8")
            except Exception:
                pass
            return {"symbol": sym, "status": norm_status}

    def get_cup_status(self, symbol: str) -> str:
        with self._lock:
            return self.cup_verifications.get(symbol.strip().upper(), "pending")

    def _bootstrap(self) -> None:
        reports_dir = ROOT / "reports"
        # Prefer newest saved live_yfinance report from today for instant boot
        if reports_dir.exists():
            live_candidates = sorted(
                [p for p in reports_dir.glob("scan_*.json") if "_demo" not in p.name],
                reverse=True,
            )
            for path in live_candidates[:3]:
                try:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    if (
                        data.get("meta", {}).get("mode") == "live_yfinance"
                        and "sections" in data
                        and "cup_breakout" in data["sections"]
                    ):
                        self.report = data
                        return
                except Exception:
                    continue

        # Otherwise run a real live Yahoo Finance scan on the 40-stock seed universe
        try:
            self.execute_scan(mode="live", target_month=None, max_stocks=40)
            return
        except Exception as exc:
            self.last_error = str(exc)

        # Final fallback only if live network/yfinance is unavailable
        self.execute_scan(mode="demo", target_month=None)

    def _seed_demo_pattern_map(self) -> None:
        uni_cfg = load_json(UNIVERSE_PATH)
        demo_patterns = [
            "breakout_st",
            "breakout_lt",
            "value_pullback",
            "cup_5yr",
            "cup_2yr",
            "neutral",
            "weak",
        ]
        for i, s in enumerate(uni_cfg.get("seed_stocks", [])):
            self.demo_patterns_map[s["symbol"].upper()] = demo_patterns[
                i % len(demo_patterns)
            ]

    def get_report(self) -> dict[str, Any]:
        with self._lock:
            return self.report

    def get_all_section_rows(self) -> list[dict[str, Any]]:
        with self._lock:
            secs = self.report.get("sections", {})
            rows: list[dict[str, Any]] = []
            for key, label in (
                ("short_term_breakout", "ST Breakout"),
                ("long_term_breakout", "LT Breakout"),
                ("short_term_value_buy", "ST Value Buy"),
                ("long_term_value_buy", "LT Value Buy"),
                ("cup_breakout", "Cup Breakout"),
            ):
                for r in secs.get(key, []):
                    copy = dict(r)
                    copy["section_key"] = key
                    copy["section_label"] = label
                    if key == "cup_breakout":
                        copy["tv_status"] = self.cup_verifications.get(r["symbol"].upper(), "pending")
                    rows.append(copy)
            return rows

    def find_symbol_entries(self, symbol: str) -> list[dict[str, Any]]:
        sym = symbol.strip().upper()
        return [r for r in self.get_all_section_rows() if r["symbol"].upper() == sym]

    def execute_scan(
        self,
        mode: str = "live",
        target_month: int | None = None,
        symbols: list[str] | None = None,
        max_stocks: int | None = None,
    ) -> dict[str, Any]:
        with self._lock:
            self.is_running = True
            self.last_error = None
        try:
            is_demo = mode == "demo"
            if not is_demo:
                try:
                    import requests  # noqa: F401
                except ImportError as exc:
                    raise RuntimeError(
                        "requests is not installed on this server. "
                        "Install requirements.txt or run Demo mode."
                    ) from exc

            sink: dict[str, list[Bar]] = {}
            report = run_scan(
                demo=is_demo,
                custom_symbols=symbols,
                target_month=target_month,
                max_stocks=max_stocks,
                write_html=True,
                bars_sink=sink,
            )
            if not is_demo and report["meta"]["stocks_scanned"] == 0:
                raise RuntimeError(
                    "Live Yahoo Finance scan returned 0 stocks (temporary network/DNS issue). Please retry."
                )
            report["meta"]["fetched_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
            now = time.time()
            with self._lock:
                self.report = report
                self.bars_cache.clear()
                for k, v in sink.items():
                    self.bars_cache[k.upper()] = (now, v)
                if is_demo:
                    self._seed_demo_pattern_map()
            return report
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            raise
        finally:
            with self._lock:
                self.is_running = False

    def get_symbol_bars(self, symbol_or_ticker: str, force_live: bool = False) -> tuple[list[Bar], str]:
        """Return (bars, data_source) for any NSE stock OR index ticker."""
        key = symbol_or_ticker.strip().upper()
        now = time.time()
        with self._lock:
            cached = self.bars_cache.get(key)
            mode = self.report.get("meta", {}).get("mode", "live_yfinance")
            if cached and (now - cached[0] <= LIVE_TTL_SECONDS) and not force_live:
                return cached[1], ("demo_synthetic" if mode == "demo_synthetic" else "live_yfinance")

        # Always try real Yahoo Finance first for exact matching prices & candles!
        yahoo_tkr = to_yahoo_ticker(key)
        period = "2y" if is_index_ticker(key) else "10y"
        bars = _fetch_with_retry(yahoo_tkr, period=period, fetch_live_ltp=True, retries=2)
        if bars:
            with self._lock:
                self.bars_cache[key] = (now, bars)
            return bars, "live_yfinance"

        # If cache exists (even slightly stale), prefer real cached bars over synthetic!
        if cached and cached[1]:
            return cached[1], "live_cached"

        # Last-resort demo fallback ONLY if report itself is demo_synthetic
        if mode == "demo_synthetic":
            self._seed_demo_pattern_map()
            pat = self.demo_patterns_map.get(key, "breakout_lt")
            uni_cfg = load_json(UNIVERSE_PATH)
            idx = 0
            for i, s in enumerate(uni_cfg.get("seed_stocks", [])):
                if s["symbol"].upper() == key:
                    idx = i
                    break
            bars = _generate_synthetic_bars(
                pattern=pat,
                seed=1000 + idx * 17,
                base_price=220.0 + (idx % 12) * 145.0,
                end_date=date.today(),
                years=10,
            )
            return bars, "demo_synthetic"

        return [], "unavailable"

    def build_live_index_profile(self, ticker: str, label: str | None = None) -> dict[str, Any]:
        cfg = load_json(CONFIG_PATH)
        bars, src = self.get_symbol_bars(ticker)
        mtf = analyze_mtf(bars, cfg["indicators"]) if bars else {
            "1M": {"trend": "N/A", "close": 0, "pct_change": 0},
            "1W": {"trend": "N/A"},
            "1D": {"trend": "N/A", "close": 0, "pct_change": 0},
            "alignment": "N/A",
            "rsi_mtf": "- / - / -",
        }
        return {
            "ticker": ticker.upper(),
            "label": label or ticker.upper(),
            "tv_symbol": to_tradingview_symbol(ticker),
            "data_source": src,
            "mtf": mtf,
        }

    def get_chart_payload(self, symbol_or_ticker: str, timeframe: str = "1D") -> dict[str, Any]:
        cfg = load_json(CONFIG_PATH)
        ind_cfg = cfg["indicators"]
        tf = timeframe.upper()
        if tf not in ("1D", "1W", "1M"):
            tf = "1D"

        key = symbol_or_ticker.strip().upper()
        daily_bars, src = self.get_symbol_bars(key)
        if not daily_bars:
            return {
                "symbol": key,
                "tv_symbol": to_tradingview_symbol(key),
                "timeframe": tf,
                "mode": src,
                "candles": [],
                "trade": None,
                "cup": None,
                "error": f"Live market data temporarily unavailable for {key}.",
            }

        bars = resample_bars(daily_bars, tf)
        closes = [b.close for b in bars]
        e20 = ema(closes, 20)
        e50 = ema(closes, 50)
        e200 = ema(closes, 200)
        rsi = rsi_wilder(closes, int(ind_cfg.get("rsi_period", 14)))
        bb = bollinger_bands(
            closes,
            int(ind_cfg.get("bb_period", 20)),
            float(ind_cfg.get("bb_std", 2.0)),
        )

        limit = {"1D": 180, "1W": 140, "1M": 120}[tf]
        start = max(0, len(bars) - limit)
        candles = []
        for i in range(start, len(bars)):
            b = bars[i]
            candles.append(
                {
                    "date": b.date.isoformat(),
                    "open": round(b.open, 2),
                    "high": round(b.high, 2),
                    "low": round(b.low, 2),
                    "close": round(b.close, 2),
                    "volume": round(b.volume, 0),
                    "ema20": round(e20[i], 2) if e20[i] is not None else None,
                    "ema50": round(e50[i], 2) if e50[i] is not None else None,
                    "ema200": round(e200[i], 2) if e200[i] is not None else None,
                    "bb_upper": round(bb["upper"][i], 2) if bb["upper"][i] is not None else None,
                    "bb_mid": round(bb["mid"][i], 2) if bb["mid"][i] is not None else None,
                    "bb_lower": round(bb["lower"][i], 2) if bb["lower"][i] is not None else None,
                    "rsi": round(rsi[i], 2) if rsi[i] is not None else None,
                }
            )

        entries = [] if is_index_ticker(key) else self.find_symbol_entries(key)
        trade = entries[0]["trade"] if entries else None
        cup = next((e["cup"] for e in entries if e.get("cup")), None)

        return {
            "symbol": key,
            "tv_symbol": to_tradingview_symbol(key),
            "timeframe": tf,
            "mode": src,
            "last_price": round(daily_bars[-1].close, 2),
            "last_date": daily_bars[-1].date.isoformat(),
            "candles": candles,
            "trade": trade,
            "cup": cup,
        }


store = ScanStore()
