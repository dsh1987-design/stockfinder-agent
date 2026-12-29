"""Markdown and self-contained HTML dashboard renderer for scan reports."""

from __future__ import annotations

import html
from typing import Any


def _esc(val: Any) -> str:
    return html.escape(str(val))


def _fmt_price(val: Any) -> str:
    if val is None:
        return "-"
    return f"₹{float(val):,.2f}"


def _section_md_table(rows: list[dict[str, Any]], include_fund: bool = False) -> str:
    if not rows:
        return "_No qualified candidates in this scan run._\n"

    if include_fund:
        header = (
            "| Badge | Symbol | Sector | Price | MTF (1M/1W/1D) | RSI (M/W/D) | "
            "Setup Highlights | 10Y Seasonality | News | Score & Tier | "
            "Entry | SL (Risk%) | T1 / T2 / T3 | Trail |\n"
            "| :--- | :--- | :--- | ---: | :--- | :--- | :--- | :--- | ---: | :--- | "
            "---: | ---: | :--- | :--- |\n"
        )
    else:
        header = (
            "| Badge | Symbol | Sector | Price | MTF (1M/1W/1D) | RSI (M/W/D) | "
            "BB / ADX / Vol | 10Y Seasonality | News | Score & Tier | "
            "Entry | SL (Risk%) | T1 / T2 / T3 | Trail |\n"
            "| :--- | :--- | :--- | ---: | :--- | :--- | :--- | :--- | ---: | :--- | "
            "---: | ---: | :--- | :--- |\n"
        )

    lines = [header]
    for r in rows:
        d = r["mtf"]["1D"]
        badge = r["badge"]["display"]
        t = r["trade"]
        if include_fund:
            highlights = ", ".join(r.get("tags", [])[:4]) or "-"
        else:
            bb_tag = "Squeeze" if d.get("bb_squeeze") else ("Up-Brk" if d.get("bb_upper_breakout") else f"%B {d.get('bb_pct_b', '-')}")
            highlights = f"{bb_tag} / ADX {d.get('adx', '-')} / {d.get('vol_ratio', '-')}x"

        score_cell = f"**{r['score']['total_score']:.1f}** ({r['score']['tier']})"
        targets = f"{_fmt_price(t['t1'])} / {_fmt_price(t['t2'])} / {_fmt_price(t['t3'])}"
        news_cell = f"{r['score']['components']['news']:.0f}/10"
        lines.append(
            f"| {badge} | **{r['symbol']}** | {r['sector']} | {_fmt_price(d['close'])} | "
            f"`{r['mtf']['summary_badge']}` | `{r['mtf']['rsi_mtf']}` | "
            f"{highlights} | {r['seasonality']['summary']} | {news_cell} | {score_cell} | "
            f"{_fmt_price(t['entry'])} | {_fmt_price(t['sl'])} ({t['risk_pct']:.1f}%) | "
            f"{targets} | {t['trail']} |\n"
        )
    return "".join(lines)


def render_markdown(report: dict[str, Any]) -> str:
    meta = report["meta"]
    macro = report["macro"]
    reg_emoji = {"BULLISH": "🟢", "CAUTION": "⚠️", "BEARISH": "🔴"}.get(
        macro["regime"], "ℹ️"
    )

    out: list[str] = [
        f"# stockfinder-agent Scan Report — {meta['scan_date']}\n\n",
        f"- **Universe**: {meta['universe']} ({meta['stocks_scanned']} scanned, source: `{meta['universe_source']}`)\n",
        f"- **Seasonality Month**: {meta['target_month_name']} (last 10 years)\n",
        f"- **Data Mode**: `{meta['mode']}`\n",
        f"- **Badge Legend**: 🔵 F&O | 🟠 Cash | ⚠️ F&O Ban\n\n",
        "---\n\n",
        f"## Top-Down Macro Banner — {reg_emoji} {macro['regime']} REGIME\n\n",
        f"- **Global Indices**: **{macro['global_points']:.1f} / 5**\n",
        f"- **Indian Indices**: **{macro['india_points']:.1f} / 10**\n",
        f"- **Regime Penalty Applied**: **−{macro['penalty_points']:.1f} pts** _(Caution/Bearish flags reduce scores without hiding top RS or Value setups)_\n\n",
        "### Global Cues\n\n",
        "| Index / Macro | Region | 1W % | vs 20 EMA | Status |\n| :--- | :--- | ---: | :--- | :--- |\n",
    ]

    for g in macro.get("global_rows", []):
        dot = "🟢" if g.get("favorable") else "🔴"
        vs_ema = "Above" if g.get("above_ema20") else "Below"
        out.append(
            f"| {g['name']} | {g['region']} | {g['pct_1w']:+.2f}% | {vs_ema} | {dot} |\n"
        )

    out.extend(
        [
            "\n### Indian Indices (MTF)\n\n",
            "| Index | Close | 1M / 1W / 1D | RSI (M/W/D) | Health |\n| :--- | ---: | :--- | :--- | ---: |\n",
        ]
    )
    for idx in macro.get("india_rows", []):
        out.append(
            f"| {idx['name']} | {idx['close']:,.2f} | `{idx['mtf_summary']}` | "
            f"`{idx['rsi_mtf']}` | {idx['health']*100:.0f}% |\n"
        )

    out.extend(
        [
            "\n### Sector Heatmap (Ranked, Max 15 pts)\n\n",
            "| Rank | Sector | 1M RS vs NIFTY | MTF | Sector Pts |\n| :---: | :--- | ---: | :--- | ---: |\n",
        ]
    )
    for i, sec in enumerate(macro.get("sector_rows", []), start=1):
        out.append(
            f"| {i} | **{sec['sector']}** | {sec['rs_1m_pct']:+.2f}% | "
            f"`{sec['mtf_summary']}` | **{sec['points']:.1f}/15** |\n"
        )

    sections = report["sections"]
    out.extend(
        [
            "\n---\n\n",
            "## 1. Short-Term Breakout (1–4 weeks)\n\n",
            _section_md_table(sections["short_term_breakout"], include_fund=False),
            "\n## 2. Long-Term Breakout (3–18+ months)\n\n",
            _section_md_table(sections["long_term_breakout"], include_fund=False),
            "\n## 3. Short-Term Value Buy (1–4 weeks)\n\n",
            _section_md_table(sections["short_term_value_buy"], include_fund=True),
            "\n## 4. Long-Term Value Buy (3–18+ months)\n\n",
            _section_md_table(sections["long_term_value_buy"], include_fund=True),
            "\n---\n\n",
            "> **Disclaimer**: Generated strictly for research and screening purposes. Not SEBI-registered investment advice. Verify live quotes, corporate actions, news, and F&O ban status before trading.\n",
        ]
    )
    return "".join(out)


def _render_html_rows(rows: list[dict[str, Any]], include_fund: bool) -> str:
    if not rows:
        return '<tr><td colspan="12" class="empty">No qualified candidates found in this run.</td></tr>'
    parts: list[str] = []
    for r in rows:
        d = r["mtf"]["1D"]
        m, w = r["mtf"]["1M"], r["mtf"]["1W"]
        b = r["badge"]
        t = r["trade"]
        sc = r["score"]
        score_val = float(sc["total_score"])
        score_cls = "hi" if score_val >= 80 else ("mid" if score_val >= 68 else "lo")

        if include_fund:
            detail = ", ".join(r.get("tags", [])[:4]) or "-"
        else:
            bb_tag = "Squeeze" if d.get("bb_squeeze") else ("Upper Brk" if d.get("bb_upper_breakout") else f"%B {d.get('bb_pct_b', '-')}")
            detail = f"{bb_tag} · ADX {d.get('adx', '-')} · Vol {d.get('vol_ratio', '-')}x"

        def _pill(tf: str, snap: dict[str, Any]) -> str:
            tr = snap.get("trend", "N/A")
            cls = "bull" if tr == "BULL" else ("bear" if tr == "BEAR" else "neut")
            return f'<span class="pill {cls}">{tf}:{tr[0]}</span>'

        mtf_html = f'{_pill("1M", m)} {_pill("1W", w)} {_pill("1D", d)}'
        parts.append(
            f'<tr data-badge="{_esc(b["code"])}" data-score="{score_val:.1f}">'
            f'<td><span class="badge {_esc(b["code"])}">{_esc(b["display"])}</span></td>'
            f'<td class="sym">{_esc(r["symbol"])}</td>'
            f'<td>{_esc(r["sector"])}</td>'
            f'<td class="num">₹{float(d["close"]):,.2f}</td>'
            f'<td class="nowrap">{mtf_html}</td>'
            f'<td class="mono">{_esc(r["mtf"]["rsi_mtf"])}</td>'
            f'<td class="small">{_esc(detail)}</td>'
            f'<td class="small">{_esc(r["seasonality"]["summary"])}</td>'
            f'<td class="num"><div class="score-wrap {score_cls}">'
            f'<span class="score-num">{score_val:.1f}</span>'
            f'<span class="tier">{_esc(sc["tier"])}</span></div></td>'
            f'<td class="num">₹{float(t["entry"]):,.2f}</td>'
            f'<td class="num sl">₹{float(t["sl"]):,.2f}<br><span class="tiny">-{t["risk_pct"]:.1f}%</span></td>'
            f'<td class="small tgt">₹{float(t["t1"]):,.0f} / ₹{float(t["t2"]):,.0f} / ₹{float(t["t3"]):,.0f}<br>'
            f'<span class="tiny">Trail: {_esc(t["trail"])}</span></td>'
            f"</tr>"
        )
    return "".join(parts)


def render_html(report: dict[str, Any]) -> str:
    meta = report["meta"]
    macro = report["macro"]
    sections = report["sections"]
    reg = macro["regime"]
    reg_cls = "bull" if reg == "BULLISH" else ("caut" if reg == "CAUTION" else "bear")

    sector_cards = "".join(
        f'<div class="sec-card">'
        f'<div class="sec-name">{_esc(s["sector"])}</div>'
        f'<div class="sec-rs {("pos" if s["rs_1m_pct"] >= 0 else "neg")}">{s["rs_1m_pct"]:+.2f}% RS</div>'
        f'<div class="sec-pts">{s["points"]:.1f}/15 pts</div>'
        f"</div>"
        for s in macro.get("sector_rows", [])
    )

    tab_defs = [
        ("st_bo", "Short-Term Breakout", "1–4 weeks", sections["short_term_breakout"], False),
        ("lt_bo", "Long-Term Breakout", "3–18+ months", sections["long_term_breakout"], False),
        ("st_vb", "Short-Term Value Buy", "1–4 weeks", sections["short_term_value_buy"], True),
        ("lt_vb", "Long-Term Value Buy", "3–18+ months", sections["long_term_value_buy"], True),
    ]

    sec_html = []
    for key, title, horizon, rows, is_vb in tab_defs:
        col7 = "Highlights / Opt. Fund." if is_vb else "BB / ADX / Vol"
        sec_html.append(
            f'<section class="card" id="{key}">'
            f'<div class="card-head"><h2>{_esc(title)} <span class="muted">· {_esc(horizon)}</span></h2>'
            f'<span class="count">{len(rows)} picks</span></div>'
            f'<div class="tbl-wrap"><table><thead><tr>'
            f"<th>Badge</th><th>Symbol</th><th>Sector</th><th class=\"num\">Price</th>"
            f"<th>MTF (1M/1W/1D)</th><th>RSI (M/W/D)</th><th>{col7}</th>"
            f"<th>10Y Seasonality</th><th class=\"num\">Score</th>"
            f'<th class="num">Entry</th><th class="num">SL</th><th>T1 / T2 / T3</th>'
            f"</tr></thead><tbody>{_render_html_rows(rows, is_vb)}</tbody></table></div></section>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>stockfinder-agent Report — {_esc(meta['scan_date'])}</title>
<style>
  :root {{
    --bg:#0b1020; --panel:#121a2f; --panel2:#18223d; --line:#243252;
    --text:#e6edf7; --muted:#93a4c3; --pos:#22c55e; --neg:#ef4444; --warn:#f59e0b;
    --fno:#3b82f6; --cash:#f97316;
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; font-family:Inter,system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); padding:20px; }}
  .wrap {{ max-width:1440px; margin:0 auto; }}
  header {{ display:flex; flex-wrap:wrap; justify-content:space-between; align-items:center; gap:12px; margin-bottom:18px; }}
  h1 {{ font-size:22px; margin:0; }}
  h2 {{ font-size:16px; margin:0; }}
  .muted {{ color:var(--muted); font-weight:400; font-size:13px; }}
  .regime {{ padding:6px 14px; border-radius:999px; font-weight:700; font-size:13px; letter-spacing:.04em; }}
  .regime.bull {{ background:rgba(34,197,94,.16); color:#4ade80; border:1px solid rgba(34,197,94,.4); }}
  .regime.caut {{ background:rgba(245,158,11,.16); color:#fbbf24; border:1px solid rgba(245,158,11,.4); }}
  .regime.bear {{ background:rgba(239,68,68,.16); color:#f87171; border:1px solid rgba(239,68,68,.4); }}
  .kpis {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr)); gap:12px; margin-bottom:16px; }}
  .kpi {{ background:var(--panel); border:1px solid var(--line); border-radius:10px; padding:12px 14px; }}
  .kpi .lbl {{ color:var(--muted); font-size:11px; text-transform:uppercase; letter-spacing:.05em; }}
  .kpi .val {{ font-size:20px; font-weight:700; margin-top:4px; }}
  .sec-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(128px,1fr)); gap:8px; margin-bottom:18px; }}
  .sec-card {{ background:var(--panel); border:1px solid var(--line); border-radius:8px; padding:8px 10px; }}
  .sec-name {{ font-weight:700; font-size:12px; }}
  .sec-rs {{ font-size:12px; margin-top:2px; }}
  .sec-rs.pos {{ color:var(--pos); }} .sec-rs.neg {{ color:var(--neg); }}
  .sec-pts {{ color:var(--muted); font-size:11px; margin-top:2px; }}
  .filters {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin-bottom:16px; }}
  .filters input {{ background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:8px; padding:7px 10px; min-width:220px; }}
  .fbtn {{ background:var(--panel); color:var(--text); border:1px solid var(--line); border-radius:999px; padding:6px 12px; cursor:pointer; font-size:12px; }}
  .fbtn.active {{ background:var(--panel2); border-color:#60a5fa; }}
  .card {{ background:var(--panel); border:1px solid var(--line); border-radius:12px; margin-bottom:18px; overflow:hidden; }}
  .card-head {{ display:flex; justify-content:space-between; align-items:center; padding:12px 16px; border-bottom:1px solid var(--line); background:var(--panel2); }}
  .count {{ font-size:12px; color:var(--muted); }}
  .tbl-wrap {{ overflow-x:auto; }}
  table {{ width:100%; border-collapse:collapse; font-size:13px; }}
  th, td {{ padding:9px 10px; border-bottom:1px solid var(--line); text-align:left; vertical-align:middle; }}
  th {{ font-size:11px; text-transform:uppercase; color:var(--muted); letter-spacing:.04em; background:#0f172a; }}
  td.num, th.num {{ text-align:right; }}
  td.sym {{ font-weight:700; color:#f8fafc; }}
  td.mono {{ font-family:ui-monospace,SFMono-Regular,monospace; font-size:12px; white-space:nowrap; }}
  td.small {{ font-size:12px; color:#cbd5e1; max-width:210px; }}
  td.nowrap {{ white-space:nowrap; }}
  td.sl {{ color:#fca5a5; }} td.tgt {{ color:#86efac; }}
  .tiny {{ font-size:10px; color:var(--muted); }}
  .pill {{ display:inline-block; padding:2px 5px; border-radius:4px; font-size:10px; font-weight:700; }}
  .pill.bull {{ background:rgba(34,197,94,.2); color:#4ade80; }}
  .pill.bear {{ background:rgba(239,68,68,.2); color:#f87171; }}
  .pill.neut {{ background:rgba(148,163,184,.2); color:#cbd5e1; }}
  .badge {{ display:inline-block; padding:3px 7px; border-radius:999px; font-size:11px; font-weight:600; white-space:nowrap; }}
  .badge.fno {{ background:rgba(59,130,246,.18); color:#93c5fd; }}
  .badge.cash {{ background:rgba(249,115,22,.18); color:#fdba74; }}
  .badge.fno_ban {{ background:rgba(245,158,11,.22); color:#fcd34d; }}
  .score-wrap {{ display:inline-flex; gap:6px; align-items:center; justify-content:flex-end; }}
  .score-num {{ font-weight:800; font-size:14px; }}
  .score-wrap.hi .score-num {{ color:#4ade80; }}
  .score-wrap.mid .score-num {{ color:#60a5fa; }}
  .score-wrap.lo .score-num {{ color:#fbbf24; }}
  .tier {{ font-size:10px; padding:2px 5px; border-radius:4px; background:var(--panel2); color:var(--text); }}
  .empty {{ text-align:center; color:var(--muted); padding:20px; }}
  footer {{ color:var(--muted); font-size:11px; text-align:center; margin-top:16px; }}
</style>
</head>
<body>
<div class="wrap">
  <header>
    <div>
      <h1>stockfinder-agent <span class="muted">· {_esc(meta['universe'])} · {_esc(meta['scan_date'])}</span></h1>
      <div class="muted">10Y Seasonality Month: {_esc(meta['target_month_name'])} · Mode: {_esc(meta['mode'])} · Badges: 🔵 F&amp;O · 🟠 Cash · ⚠️ F&amp;O Ban</div>
    </div>
    <div class="regime {reg_cls}">REGIME: {_esc(reg)} (Penalty −{macro['penalty_points']:.1f} pts)</div>
  </header>

  <div class="kpis">
    <div class="kpi"><div class="lbl">Global Indices</div><div class="val">{macro['global_points']:.1f} / 5</div></div>
    <div class="kpi"><div class="lbl">Indian Indices</div><div class="val">{macro['india_points']:.1f} / 10</div></div>
    <div class="kpi"><div class="lbl">Stocks Scanned</div><div class="val">{meta['stocks_scanned']}</div></div>
    <div class="kpi"><div class="lbl">Breakout Picks</div><div class="val">{len(sections['short_term_breakout']) + len(sections['long_term_breakout'])}</div></div>
    <div class="kpi"><div class="lbl">Value Buy Picks</div><div class="val">{len(sections['short_term_value_buy']) + len(sections['long_term_value_buy'])}</div></div>
  </div>

  <div class="sec-grid">{sector_cards}</div>

  <div class="filters">
    <input id="searchBox" type="search" placeholder="Filter by symbol or sector..." />
    <button class="fbtn active" data-filter="all">All Badges</button>
    <button class="fbtn" data-filter="fno">🔵 F&amp;O</button>
    <button class="fbtn" data-filter="cash">🟠 Cash</button>
    <button class="fbtn" data-filter="fno_ban">⚠️ F&amp;O Ban</button>
  </div>

  {"".join(sec_html)}

  <footer>Disclaimer: Research and screening tool only — not SEBI-registered investment advice. Verify live quotes, news, and NSE F&amp;O ban list before trading.</footer>
</div>
<script>
  const searchBox = document.getElementById('searchBox');
  const btns = document.querySelectorAll('.fbtn');
  let activeBadge = 'all';
  function applyFilters() {{
    const q = (searchBox.value || '').trim().toLowerCase();
    document.querySelectorAll('tbody tr[data-badge]').forEach(tr => {{
      const matchBadge = activeBadge === 'all' || tr.dataset.badge === activeBadge;
      const matchText = !q || tr.innerText.toLowerCase().includes(q);
      tr.style.display = (matchBadge && matchText) ? '' : 'none';
    }});
  }}
  searchBox.addEventListener('input', applyFilters);
  btns.forEach(b => b.addEventListener('click', () => {{
    btns.forEach(x => x.classList.remove('active'));
    b.classList.add('active');
    activeBadge = b.dataset.filter;
    applyFilters();
  }}));
</script>
</body>
</html>
"""
