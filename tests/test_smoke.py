"""Smoke and unit tests for stockfinder-agent core scripts."""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from indicators import Bar, analyze_mtf, detect_cup_breakout, resample_bars  # noqa: E402
from run_scan import _generate_synthetic_bars, run_scan  # noqa: E402
from scoring import (  # noqa: E402
    compute_trade_levels,
    score_breakout_setup,
    score_cup_breakout_setup,
    score_macro_regime,
    score_total,
    score_value_buy_setup,
)
from seasonality import compute_monthly_seasonality  # noqa: E402
from universe import CONFIG_PATH, format_badge, load_json  # noqa: E402


class TestStockFinderSmoke(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.cfg = load_json(CONFIG_PATH)

    def test_mtf_indicators_and_resampling(self) -> None:
        bars = _generate_synthetic_bars("breakout_lt", seed=42, years=10, end_date=date(2026, 12, 29))
        w = resample_bars(bars, "1W")
        m = resample_bars(bars, "1M")
        self.assertGreater(len(bars), len(w))
        self.assertGreater(len(w), len(m))
        self.assertGreaterEqual(len(m), 110)

        mtf = analyze_mtf(bars, self.cfg["indicators"])
        for tf in ("1M", "1W", "1D"):
            snap = mtf[tf]
            self.assertIsNotNone(snap["ema20"])
            self.assertIsNotNone(snap["rsi"])
            self.assertIsNotNone(snap["bb_upper"])
            self.assertIsNotNone(snap["adx"])
            self.assertIsNotNone(snap["atr"])
            self.assertTrue(0.0 <= snap["rsi"] <= 100.0)

    def test_10y_seasonality_scoring(self) -> None:
        bars = _generate_synthetic_bars(
            "breakout_lt", seed=7, years=10, end_date=date(2026, 12, 29), boost_month=1
        )
        seas = compute_monthly_seasonality(bars, target_month=1, lookback_years=10)
        self.assertEqual(seas["sample_years"], 10)
        self.assertGreaterEqual(seas["score"], 0.0)
        self.assertLessEqual(seas["score"], 10.0)
        self.assertIn("Jan:", seas["summary"])

    def test_breakout_and_value_scoring(self) -> None:
        bo_bars = _generate_synthetic_bars("breakout_st", seed=11, years=10, end_date=date(2026, 12, 29))
        bo_mtf = analyze_mtf(bo_bars, self.cfg["indicators"])
        bo_res = score_breakout_setup(bo_mtf, "short_term", self.cfg)
        self.assertGreaterEqual(bo_res["setup_points"], 25.0)
        self.assertLessEqual(bo_res["setup_points"], 50.0)

        # Synthetic MTF dict to verify Value Buy RSI 60/40 rule explicitly
        mock_mtf = {
            "1M": {"rsi": 66.0, "above_ema20": True, "bb_pct_b": 0.72, "trend": "BULL"},
            "1W": {"rsi": 57.0, "above_ema20": True, "above_ema50": True, "rsi_rising": True, "trend": "BULL"},
            "1D": {
                "rsi": 44.0,
                "rsi_min_recent": 40.2,
                "rsi_rising": True,
                "above_ema200": True,
                "bullish_reversal": True,
                "candle_strength": 0.8,
                "bb_lower_touch": True,
                "bb_pct_b": 0.25,
                "adx": 22.0,
                "vol_ratio": 1.35,
                "trend": "NEUTRAL",
            },
        }
        vb_no_fund = score_value_buy_setup(mock_mtf, "short_term", self.cfg, fundamentals=None)
        self.assertTrue(vb_no_fund["qualified"])
        vb_with_fund = score_value_buy_setup(
            mock_mtf,
            "short_term",
            self.cfg,
            fundamentals={
                "pe_vs_sector_ratio": 0.9,
                "peg": 1.2,
                "roce_pct": 22.0,
                "roe_pct": 18.0,
                "debt_to_equity": 0.2,
                "eps_growth_3y_pct": 16.0,
                "sales_growth_3y_pct": 14.0,
            },
        )
        self.assertGreater(vb_with_fund["setup_points"], vb_no_fund["setup_points"])

    def test_cup_breakout_min_1yr_and_years_label(self) -> None:
        bars_5y = _generate_synthetic_bars("cup_5yr", seed=21, base_price=500.0, years=10, end_date=date(2026, 12, 29))
        cup_5y = detect_cup_breakout(bars_5y, self.cfg["cup_breakout_criteria"])
        self.assertTrue(cup_5y["cup_found"], msg=str(cup_5y))
        self.assertGreaterEqual(cup_5y["years"], 4.8)
        self.assertLessEqual(cup_5y["years"], 5.2)
        self.assertIn("5 years", cup_5y["breakout_label"])
        self.assertEqual(cup_5y["status"], "BREAKOUT")

        mtf_5y = analyze_mtf(bars_5y, self.cfg["indicators"])
        cup_score = score_cup_breakout_setup(mtf_5y, cup_5y, self.cfg)
        self.assertTrue(cup_score["qualified"])
        self.assertGreaterEqual(cup_score["setup_points"], 30.0)

        bars_6m = _generate_synthetic_bars("cup_short_6m", seed=22, base_price=500.0, years=10, end_date=date(2026, 12, 29))
        cup_6m = detect_cup_breakout(bars_6m, self.cfg["cup_breakout_criteria"])
        self.assertFalse(cup_6m["cup_found"])
        self.assertEqual(cup_6m["reason"], "under_min_years")

    def test_regime_penalty_and_badges_and_trade_levels(self) -> None:
        weak_global = [{"favorable": False} for _ in range(5)]
        weak_india = [{"weight": 1.0, "health": 0.1}]
        reg = score_macro_regime(weak_global, weak_india, self.cfg)
        self.assertEqual(reg["regime"], "BEARISH")
        self.assertEqual(reg["penalty_points"], 8.0)

        tot = score_total(0, 1, 12, 8, 7, 40, reg["penalty_points"], self.cfg)
        self.assertEqual(tot["total_score"], 60.0)
        self.assertEqual(tot["tier"], "B")

        levels_st = compute_trade_levels(1000.0, 20.0, 960.0, 985.0, 950.0, "short_term", self.cfg)
        self.assertLess(levels_st["sl"], 1000.0)
        self.assertGreater(levels_st["t3"], levels_st["t2"])
        self.assertGreater(levels_st["t2"], levels_st["t1"])
        self.assertEqual(levels_st["trail"], "20 EMA")

        levels_lt = compute_trade_levels(1000.0, 20.0, 950.0, 985.0, 965.0, "long_term", self.cfg)
        self.assertEqual(levels_lt["trail"], "50 EMA")

        self.assertEqual(format_badge(True, False, self.cfg)["dot"], "🔵")
        self.assertEqual(format_badge(False, False, self.cfg)["dot"], "🟠")
        self.assertEqual(format_badge(True, True, self.cfg)["dot"], "⚠️")

    def test_end_to_end_demo_scan_outputs_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp)
            report = run_scan(demo=True, target_month=1, write_html=True, output_dir=out_dir)
            self.assertGreater(report["meta"]["stocks_scanned"], 20)
            self.assertGreater(len(report["sections"]["cup_breakout"]), 0)
            for row in report["sections"]["cup_breakout"]:
                self.assertGreaterEqual(row["cup"]["years"], 1.0)
            for key in ("markdown", "json", "html"):
                p = Path(report["output_files"][key])
                self.assertTrue(p.exists(), f"Missing {key} file")
                self.assertGreater(p.stat().st_size, 500)
            md_text = Path(report["output_files"]["markdown"]).read_text(encoding="utf-8")
            self.assertIn("Short-Term Breakout", md_text)
            self.assertIn("Long-Term Breakout", md_text)
            self.assertIn("Short-Term Value Buy", md_text)
            self.assertIn("Long-Term Value Buy", md_text)
            self.assertIn("Cup Breakout (≥ 1 Year)", md_text)
            self.assertIn("🔵 F&O", md_text)
            self.assertIn("🟠 Cash", md_text)
            self.assertIn("⚠️ F&O Ban", md_text)


if __name__ == "__main__":
    unittest.main()
