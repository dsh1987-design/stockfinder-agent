"""NIFTY 500 universe loader and Cash / F&O / F&O Ban badge tagging."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parent.parent
CONFIG_PATH = ROOT / "config" / "scanner_config.json"
UNIVERSE_PATH = ROOT / "config" / "universe.json"

NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; stockfinder-agent/1.0)",
    "Accept": "text/csv,application/json,*/*",
}

INDUSTRY_TO_SECTOR = {
    "FINANCIAL SERVICES": "FIN_SERVICE",
    "INFORMATION TECHNOLOGY": "IT",
    "AUTOMOBILE": "AUTO",
    "AUTOMOBILE AND AUTO COMPONENTS": "AUTO",
    "HEALTHCARE": "PHARMA",
    "PHARMA": "PHARMA",
    "FAST MOVING CONSUMER GOODS": "FMCG",
    "CONSUMER GOODS": "FMCG",
    "METALS & MINING": "METAL",
    "OIL, GAS & CONSUMABLE FUELS": "ENERGY",
    "POWER": "ENERGY",
    "REALTY": "REALTY",
    "CONSTRUCTION": "INFRA",
    "CAPITAL GOODS": "INFRA",
    "TELECOMMUNICATION": "INFRA",
    "MEDIA": "MEDIA",
    "SERVICES": "INFRA",
}


def load_json(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _fetch_text(url: str, timeout: int = 8) -> str | None:
    try:
        import requests  # type: ignore

        resp = requests.get(url, headers=NSE_HEADERS, timeout=timeout)
        if resp.status_code == 200 and resp.text.strip():
            return resp.text
    except Exception:
        return None
    return None


def _parse_fo_symbols(csv_text: str) -> set[str]:
    symbols: set[str] = set()
    reader = csv.reader(io.StringIO(csv_text))
    for row in reader:
        if len(row) < 2:
            continue
        sym = row[1].strip().upper()
        if sym and sym != "SYMBOL" and not sym.startswith("NIFTY") and "BANKNIFTY" not in sym:
            symbols.add(sym)
    return symbols


def _parse_fo_ban(csv_text: str) -> set[str]:
    banned: set[str] = set()
    for line in csv_text.splitlines():
        line = line.strip()
        if not line or line.lower().startswith("securities in ban"):
            continue
        parts = [p.strip().upper() for p in line.split(",")]
        for part in parts:
            if part.isalpha() and len(part) >= 2:
                banned.add(part)
                break
    return banned


def format_badge(is_fno: bool, is_fno_ban: bool, cfg: dict[str, Any]) -> dict[str, str]:
    badges = cfg["badges"]
    if is_fno_ban:
        meta = badges["fno_ban"]
        code = "fno_ban"
    elif is_fno:
        meta = badges["fno"]
        code = "fno"
    else:
        meta = badges["cash"]
        code = "cash"
    return {
        "code": code,
        "dot": meta["dot"],
        "label": meta["label"],
        "color": meta["color"],
        "display": f"{meta['dot']} {meta['label']}",
    }


def load_universe(
    use_live_nse: bool = True,
    custom_symbols: list[str] | None = None,
    max_stocks: int | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Return (stocks, metadata). Falls back cleanly to config/universe.json seeds."""
    uni_cfg = load_json(UNIVERSE_PATH)
    feeds = uni_cfg.get("nse_feeds", {})
    seed_map = {s["symbol"].upper(): s for s in uni_cfg.get("seed_stocks", [])}

    fo_set: set[str] = {k for k, v in seed_map.items() if v.get("is_fno")}
    ban_set: set[str] = set()
    source = "seed_fallback"
    ban_source = "unavailable_offline"

    if use_live_nse:
        fo_text = _fetch_text(feeds.get("fo_lots_csv", ""))
        if fo_text:
            parsed = _parse_fo_symbols(fo_text)
            if parsed:
                fo_set = parsed
                source = "nse_live_fo"

        ban_text = _fetch_text(feeds.get("fo_ban_csv", ""))
        if ban_text:
            ban_set = _parse_fo_ban(ban_text)
            ban_source = "nse_live_ban"

    stocks: list[dict[str, Any]] = []
    if custom_symbols:
        for raw in custom_symbols:
            sym = raw.strip().upper().replace(".NS", "")
            if not sym:
                continue
            seed = seed_map.get(sym, {})
            stocks.append(
                {
                    "symbol": sym,
                    "sector": seed.get("sector", "INFRA"),
                    "is_fno": sym in fo_set,
                    "is_fno_ban": sym in ban_set,
                }
            )
    else:
        if use_live_nse:
            n500_text = _fetch_text(feeds.get("nifty500_csv", ""))
            if n500_text:
                reader = csv.DictReader(io.StringIO(n500_text))
                for row in reader:
                    sym = (row.get("Symbol") or "").strip().upper()
                    if not sym:
                        continue
                    ind = (row.get("Industry") or "").strip().upper()
                    sector = seed_map.get(sym, {}).get(
                        "sector", INDUSTRY_TO_SECTOR.get(ind, "INFRA")
                    )
                    stocks.append(
                        {
                            "symbol": sym,
                            "sector": sector,
                            "is_fno": sym in fo_set,
                            "is_fno_ban": sym in ban_set,
                        }
                    )
                if stocks:
                    source = "nse_live_nifty500"

        if not stocks:
            for s in uni_cfg.get("seed_stocks", []):
                sym = s["symbol"].upper()
                stocks.append(
                    {
                        "symbol": sym,
                        "sector": s.get("sector", "INFRA"),
                        "is_fno": bool(s.get("is_fno", sym in fo_set)),
                        "is_fno_ban": sym in ban_set,
                    }
                )

    if max_stocks and max_stocks > 0:
        stocks = stocks[:max_stocks]

    return stocks, {
        "source": source,
        "fo_ban_source": ban_source,
        "total_symbols": len(stocks),
        "fo_ban_count": len(ban_set),
    }
