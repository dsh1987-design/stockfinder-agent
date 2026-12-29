"""Thread-safe scan state store and OHLCV chart series builder for the web app."""

from __future__ import annotations

from datetime import date
import json
from pathlib import Path
import sys
import threading
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = ROOT / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from indicators import (  # noqa: E402
    Bar,
    bollinger_bands,
    ema,
    resample_bars,
    rsi_wilder,
)
from run_scan import _fetch_yfinance_bars, _generate_synthetic_bars, run_scan  # noqa: E402
from universe import CONFIG_PATH, load_json  # noqa: E402


class ScanStore:
    """Holds the active scan report and cached per-symbol OHLCV histories."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.report: dict[str, Any] = {}
        self.bars_cache: dict[str, list[Bar]] = {}
        self.demo_patterns_map: dict[str, str] = {}
        self.last_error: str | None = None
        self.is_running: bool = False
        self._bootstrap()

    def _bootstrap(self) -> None:
        # Load newest saved report if available; otherwise generate a fast demo scan
        reports_dir = ROOT / "reports"
        latest_json: Path | None = None
        if reports_dir.exists():
            candidates = sorted(reports_dir.glob("scan_*.json"), reverse=True)
            if candidates:
                latest_json = candidates[0]

        if latest_json is not None:
            try:
                data = json.loads(latest_json.read_text(encoding="utf-8"))
                if "sections" in data and "cup_breakout" in data["sections"]:
                    self.report = data
                    self._seed_demo_pattern_map()
                    return
            except Exception:
                pass

        self.execute_scan(mode="demo", target_month=None)

    def _seed_demo_pattern_map(self) -> None:
        from universe import UNIVERSE_PATH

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
                    rows.append(copy)
            return rows

    def find_symbol_entries(self, symbol: str) -> list[dict[str, Any]]:
        sym = symbol.strip().upper()
        return [r for r in self.get_all_section_rows() if r["symbol"].upper() == sym]

    def execute_scan(
        self,
        mode: str = "demo",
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
                    import yfinance  # noqa: F401
                except ImportError as exc:
                    raise RuntimeError(
                        "yfinance is not installed on this server. "
                        "Install requirements.txt or run Demo mode."
                    ) from exc

            report = run_scan(
                demo=is_demo,
                custom_symbols=symbols,
                target_month=target_month,
                max_stocks=max_stocks,
                write_html=True,
            )
            with self._lock:
                self.report = report
                self.bars_cache.clear()
                self._seed_demo_pattern_map()
            return report
        except Exception as exc:
            with self._lock:
                self.last_error = str(exc)
            raise
        finally:
            with self._lock:
                self.is_running = False

    def get_symbol_bars(self, symbol: str) -> list[Bar]:
        sym = symbol.strip().upper()
        with self._lock:
            if sym in self.bars_cache:
                return self.bars_cache[sym]
            mode = self.report.get("meta", {}).get("mode", "demo_synthetic")
            scan_date_str = self.report.get("meta", {}).get("scan_date")
            target_month = self.report.get("meta", {}).get("target_month")

        end_dt = date.fromisoformat(scan_date_str) if scan_date_str else date.today()
        bars: list[Bar] = []
        if mode == "live_yfinance":
            try:
                bars = _fetch_yfinance_bars(f"{sym}.NS", period="10y")
            except Exception:
                bars = []

        if not bars:
            # Deterministic synthetic reconstruction for demo mode or offline chart preview
            pat = self.demo_patterns_map.get(sym, "breakout_lt")
            from universe import UNIVERSE_PATH

            uni_cfg = load_json(UNIVERSE_PATH)
            idx = 0
            for i, s in enumerate(uni_cfg.get("seed_stocks", [])):
                if s["symbol"].upper() == sym:
                    idx = i
                    break
            bars = _generate_synthetic_bars(
                pattern=pat,
                seed=1000 + idx * 17,
                base_price=220.0 + (idx % 12) * 145.0,
                end_date=end_dt,
                years=10,
                boost_month=target_month if pat != "weak" else None,
            )

        with self._lock:
            self.bars_cache[sym] = bars
        return bars

    def get_chart_payload(self, symbol: str, timeframe: str = "1D") -> dict[str, Any]:
        cfg = load_json(CONFIG_PATH)
        ind_cfg = cfg["indicators"]
        tf = timeframe.upper()
        if tf not in ("1D", "1W", "1M"):
            tf = "1D"

        daily_bars = self.get_symbol_bars(symbol)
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

        # Keep clean window size for responsive canvas rendering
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

        entries = self.find_symbol_entries(symbol)
        trade = entries[0]["trade"] if entries else None
        cup = next((e["cup"] for e in entries if e.get("cup")), None)

        return {
            "symbol": symbol.upper(),
            "timeframe": tf,
            "mode": self.report.get("meta", {}).get("mode", "demo_synthetic"),
            "candles": candles,
            "trade": trade,
            "cup": cup,
        }


store = ScanStore()
