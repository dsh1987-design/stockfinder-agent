"""10-year same-month seasonality calculator."""

from __future__ import annotations

import calendar
import statistics
from typing import Any, Sequence

from indicators import Bar, normalize_bars, resample_bars


def compute_monthly_seasonality(
    bars: Sequence[Bar | dict[str, Any]],
    target_month: int,
    lookback_years: int = 10,
    min_years_for_full_score: int = 6,
    is_monthly_bars: bool = False,
) -> dict[str, Any]:
    """Compute historical same-month return metrics over the last `lookback_years`."""
    if not (1 <= target_month <= 12):
        raise ValueError(f"target_month must be 1..12, got {target_month}")

    month_name = calendar.month_abbr[target_month]
    norm = normalize_bars(bars)
    monthly = norm if is_monthly_bars else resample_bars(norm, "1M")

    if len(monthly) < 2:
        return {
            "month": target_month,
            "month_name": month_name,
            "sample_years": 0,
            "up_years": 0,
            "win_rate_pct": 0.0,
            "median_return_pct": 0.0,
            "avg_return_pct": 0.0,
            "best_return_pct": 0.0,
            "worst_return_pct": 0.0,
            "yearly_returns": [],
            "score": 5.0,
            "low_sample": True,
            "summary": f"{month_name}: N/A (insufficient history)",
        }

    # Close-to-close monthly returns grouped by calendar month
    matches: list[tuple[int, float]] = []
    for i in range(1, len(monthly)):
        curr = monthly[i]
        prev = monthly[i - 1]
        if curr.date.month == target_month and prev.close > 0:
            ret_pct = (curr.close - prev.close) / prev.close * 100.0
            matches.append((curr.date.year, round(ret_pct, 2)))

    matches = matches[-lookback_years:]
    if not matches:
        return {
            "month": target_month,
            "month_name": month_name,
            "sample_years": 0,
            "up_years": 0,
            "win_rate_pct": 0.0,
            "median_return_pct": 0.0,
            "avg_return_pct": 0.0,
            "best_return_pct": 0.0,
            "worst_return_pct": 0.0,
            "yearly_returns": [],
            "score": 5.0,
            "low_sample": True,
            "summary": f"{month_name}: N/A (no {month_name} bars)",
        }

    rets = [r for _, r in matches]
    n = len(rets)
    up = sum(1 for r in rets if r > 0)
    win_rate = up / n * 100.0
    med = statistics.median(rets)
    avg = sum(rets) / n
    best = max(rets)
    worst = min(rets)
    low_sample = n < min_years_for_full_score

    # Score out of 10
    if win_rate >= 70.0 and med >= 3.0 and worst > -12.0:
        score = 10.0 if (win_rate >= 80.0 and med >= 4.0) else 9.0
    elif win_rate >= 60.0 and med >= 1.5:
        score = 8.0 if win_rate >= 65.0 else 7.0
    elif win_rate >= 50.0 or med >= 0.0:
        score = 6.0 if med >= 0.5 else 5.0
    elif win_rate >= 35.0 or med >= -2.0:
        score = 3.5 if med >= -1.0 else 2.5
    else:
        score = 1.0

    # Pull low-sample scores gently toward neutral 5.0
    if low_sample:
        weight = n / float(min_years_for_full_score)
        score = 5.0 + (score - 5.0) * weight

    score = round(max(0.0, min(10.0, score)), 1)
    sample_tag = " (Low-Sample)" if low_sample else ""
    summary = (
        f"{month_name}: {up}/{n} up ({win_rate:.0f}%), "
        f"med {med:+.1f}%, worst {worst:+.1f}%{sample_tag}"
    )

    return {
        "month": target_month,
        "month_name": month_name,
        "sample_years": n,
        "up_years": up,
        "win_rate_pct": round(win_rate, 1),
        "median_return_pct": round(med, 2),
        "avg_return_pct": round(avg, 2),
        "best_return_pct": round(best, 2),
        "worst_return_pct": round(worst, 2),
        "yearly_returns": [{"year": y, "return_pct": r} for y, r in matches],
        "score": score,
        "low_sample": low_sample,
        "summary": summary,
    }
