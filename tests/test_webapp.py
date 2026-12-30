"""Integration smoke tests for the multi-page FastAPI web dashboard."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

try:
    from fastapi.testclient import TestClient
    from webapp.app import app

    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False


@unittest.skipUnless(HAS_FASTAPI, "fastapi/httpx not installed")
class TestWebApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.client = TestClient(app)

    def test_all_pages_return_200(self) -> None:
        for path in (
            "/healthz",
            "/",
            "/breakouts",
            "/value-buy",
            "/cup-breakouts",
            "/insights",
            "/chartink",
        ):
            resp = self.client.get(path)
            self.assertEqual(resp.status_code, 200, f"Failed route {path}: {resp.status_code}")

    def test_apis_csv_and_stock_detail(self) -> None:
        rep = self.client.get("/api/report")
        self.assertEqual(rep.status_code, 200)
        data = rep.json()
        cup_rows = data["sections"]["cup_breakout"]
        self.assertGreater(len(cup_rows), 0)

        ins = self.client.get("/api/insights")
        self.assertEqual(ins.status_code, 200)
        self.assertIn("cup_chart", ins.json())
        self.assertIn("seasonality_points", ins.json())

        sym = cup_rows[0]["symbol"]
        detail = self.client.get(f"/stock/{sym}")
        self.assertEqual(detail.status_code, 200)
        self.assertIn(sym, detail.text)
        self.assertIn("priceCanvas", detail.text)

        chart = self.client.get(f"/api/stock/{sym}/chart?tf=1W")
        self.assertEqual(chart.status_code, 200)
        payload = chart.json()
        self.assertEqual(payload["timeframe"], "1W")
        self.assertGreater(len(payload["candles"]), 20)

        csv_resp = self.client.get("/api/export/cup_breakout.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("Breakout_Years", csv_resp.text)
        self.assertIn("TradingView_URL", csv_resp.text)

        # Verify index deep-dive chart route and TradingView symbol mapping
        idx_page = self.client.get("/stock/%5ENSEI")
        self.assertEqual(idx_page.status_code, 200)
        self.assertIn("NSE:NIFTY", idx_page.text)

        # Verify Cup TradingView status persistence endpoint
        v_resp = self.client.post("/api/cup/verify", json={"symbol": sym, "status": "verified"})
        self.assertEqual(v_resp.status_code, 200)
        self.assertEqual(v_resp.json()["status"], "verified")

        css_resp = self.client.get("/static/style.css")
        self.assertEqual(css_resp.status_code, 200)
        self.assertIn("#f4f7fb", css_resp.text)

    def test_supertrend_backtest_routes(self) -> None:
        page = self.client.get("/supertrend-backtest")
        self.assertEqual(page.status_code, 200)
        self.assertIn("Supertrend(10,3)", page.text)
        self.assertIn("Supertrend(10,4)", page.text)

        api = self.client.get("/api/supertrend")
        self.assertEqual(api.status_code, 200)
        data = api.json()
        self.assertEqual(len(data["assets"]), 4)
        self.assertEqual(len(data["results"]), 120)
        labels = {a["label"] for a in data["assets"]}
        self.assertEqual(labels, {"BTC/USD", "ETH/USD", "Natgas/USD", "XAU/USD"})
        params = {r["params"] for r in data["results"]}
        self.assertEqual(params, {"ST(10,3)", "ST(10,4)"})
        tfs = {r["timeframe"] for r in data["results"]}
        self.assertIn("1H", tfs)
        self.assertIn("4H", tfs)
        self.assertIn("1D", tfs)
        self.assertIn("1W", tfs)
        self.assertIn("1W+1D", tfs)

        csv_resp = self.client.get("/api/supertrend/export.csv")
        self.assertEqual(csv_resp.status_code, 200)
        self.assertIn("Profit_Factor", csv_resp.text)
        self.assertIn("BTC/USD", csv_resp.text)

    def test_run_demo_scan_endpoint(self) -> None:
        resp = self.client.post(
            "/api/scan",
            json={"mode": "demo", "month": 1, "symbols": "", "max_stocks": 25},
        )
        self.assertEqual(resp.status_code, 200)
        body = resp.json()
        self.assertTrue(body["ok"])
        self.assertEqual(body["meta"]["mode"], "demo_synthetic")


if __name__ == "__main__":
    unittest.main()
