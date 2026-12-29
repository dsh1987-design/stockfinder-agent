/* Shared client-side interactivity: filters, sorting, tabs, scan modal, and charts */

window.SF = (function () {
  function openScanModal() {
    const el = document.getElementById('scanModal');
    if (el) el.classList.add('open');
  }
  function closeScanModal() {
    const el = document.getElementById('scanModal');
    if (el) el.classList.remove('open');
  }

  async function submitScan(ev) {
    ev.preventDefault();
    const btn = document.getElementById('scanSubmitBtn');
    const err = document.getElementById('scanError');
    err.style.display = 'none';
    btn.disabled = true;
    btn.textContent = 'Scanning...';
    try {
      const payload = {
        mode: document.getElementById('scanMode').value,
        month: parseInt(document.getElementById('scanMonth').value, 10) || 1,
        symbols: document.getElementById('scanSymbols').value.trim(),
        max_stocks: parseInt(document.getElementById('scanMax').value, 10) || 40,
      };
      const res = await fetch('/api/scan', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      });
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || 'Scan failed');
      window.location.reload();
    } catch (e) {
      err.textContent = e.message || String(e);
      err.style.display = 'block';
    } finally {
      btn.disabled = false;
      btn.textContent = 'Run Scan';
    }
  }

  function initTabs(containerId) {
    const root = document.getElementById(containerId);
    if (!root) return;
    const btns = root.querySelectorAll('.tab-btn');
    btns.forEach(btn => {
      btn.addEventListener('click', () => {
        btns.forEach(b => b.classList.remove('active'));
        btn.classList.add('active');
        const target = btn.dataset.tab;
        root.querySelectorAll('.tab-pane').forEach(p => {
          p.style.display = p.id === target ? '' : 'none';
        });
      });
    });
  }

  function initTableTools(scopeId) {
    const scope = document.getElementById(scopeId);
    if (!scope) return;
    const search = scope.querySelector('[data-role="search"]');
    const secSel = scope.querySelector('[data-role="sector"]');
    const badgeBtns = scope.querySelectorAll('[data-filter-badge]');
    let activeBadge = 'all';

    function apply() {
      const q = (search ? search.value : '').trim().toLowerCase();
      const sec = secSel ? secSel.value : 'all';
      scope.querySelectorAll('tbody tr[data-badge]').forEach(tr => {
        const okBadge = activeBadge === 'all' || tr.dataset.badge === activeBadge;
        const okSec = sec === 'all' || tr.dataset.sector === sec;
        const okText = !q || tr.innerText.toLowerCase().includes(q);
        tr.style.display = (okBadge && okSec && okText) ? '' : 'none';
      });
    }

    if (search) search.addEventListener('input', apply);
    if (secSel) secSel.addEventListener('change', apply);
    badgeBtns.forEach(b => {
      b.addEventListener('click', () => {
        badgeBtns.forEach(x => x.classList.remove('active'));
        b.classList.add('active');
        activeBadge = b.dataset.filterBadge;
        apply();
      });
    });

    scope.querySelectorAll('table').forEach(table => {
      const headers = table.querySelectorAll('th.sortable');
      headers.forEach((th, idx) => {
        let asc = false;
        th.addEventListener('click', () => {
          asc = !asc;
          const colType = th.dataset.sort || 'text';
          const tbody = table.querySelector('tbody');
          const rows = Array.from(tbody.querySelectorAll('tr[data-badge]'));
          rows.sort((a, b) => {
            const ca = a.children[idx];
            const cb = b.children[idx];
            if (colType === 'num') {
              const va = parseFloat(ca.dataset.val ?? ca.innerText.replace(/[^0-9.\-]/g, '')) || 0;
              const vb = parseFloat(cb.dataset.val ?? cb.innerText.replace(/[^0-9.\-]/g, '')) || 0;
              return asc ? va - vb : vb - va;
            }
            const ta = ca.innerText.trim().toLowerCase();
            const tb = cb.innerText.trim().toLowerCase();
            return asc ? ta.localeCompare(tb) : tb.localeCompare(ta);
          });
          rows.forEach(r => tbody.appendChild(r));
        });
      });
    });
  }

  function copyClause(btn, id) {
    const pre = document.getElementById(id);
    if (!pre) return;
    navigator.clipboard.writeText(pre.innerText).then(() => {
      const orig = btn.textContent;
      btn.textContent = 'Copied!';
      setTimeout(() => (btn.textContent = orig), 1400);
    });
  }

  /* Custom HiDPI Candlestick + EMA + BB + Entry/SL/T1-T3 + Volume + RSI Canvas */
  function renderStockCanvas(payload) {
    const priceCanvas = document.getElementById('priceCanvas');
    const rsiCanvas = document.getElementById('rsiCanvas');
    const tip = document.getElementById('tvTooltip');
    if (!priceCanvas || !rsiCanvas || !payload || !payload.candles || !payload.candles.length) return;

    const candles = payload.candles;
    const trade = payload.trade;
    const dpr = window.devicePixelRatio || 1;
    const pWrap = priceCanvas.parentElement;
    const W = Math.max(320, pWrap.clientWidth);
    const Hp = 380;
    const Hr = 150;

    priceCanvas.width = W * dpr; priceCanvas.height = Hp * dpr;
    priceCanvas.style.width = W + 'px'; priceCanvas.style.height = Hp + 'px';
    rsiCanvas.width = W * dpr; rsiCanvas.height = Hr * dpr;
    rsiCanvas.style.width = W + 'px'; rsiCanvas.style.height = Hr + 'px';

    const ctx = priceCanvas.getContext('2d');
    const rctx = rsiCanvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    rctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const pad = { l: 12, r: 74, t: 18, b: 26 };
    const pw = W - pad.l - pad.r;
    const ph = Hp - pad.t - pad.b - 60; // reserve bottom 60px for volume
    const volTop = pad.t + ph + 8;
    const volH = 52;

    let minP = Infinity, maxP = -Infinity, maxV = 1;
    candles.forEach(c => {
      minP = Math.min(minP, c.low, c.bb_lower ?? c.low);
      maxP = Math.max(maxP, c.high, c.bb_upper ?? c.high);
      maxV = Math.max(maxV, c.volume || 0);
    });
    if (trade) {
      minP = Math.min(minP, trade.sl * 0.99);
      maxP = Math.max(maxP, trade.t1 * 1.01);
    }
    const spanP = Math.max(maxP - minP, 1);
    minP -= spanP * 0.04; maxP += spanP * 0.04;

    const n = candles.length;
    const step = pw / n;
    const bodyW = Math.max(2, step * 0.62);
    const xOf = i => pad.l + i * step + step / 2;
    const yOf = p => pad.t + (maxP - p) / (maxP - minP) * ph;

    function drawAll(hoverIdx) {
      ctx.clearRect(0, 0, W, Hp);
      rctx.clearRect(0, 0, W, Hr);

      // Grid lines (price)
      ctx.strokeStyle = '#1b2847'; ctx.lineWidth = 1;
      ctx.fillStyle = '#7e91b4'; ctx.font = '11px ui-monospace, monospace';
      for (let g = 0; g <= 5; g++) {
        const py = pad.t + (ph / 5) * g;
        const val = maxP - ((maxP - minP) / 5) * g;
        ctx.beginPath(); ctx.moveTo(pad.l, py); ctx.lineTo(W - pad.r, py); ctx.stroke();
        ctx.fillText('₹' + val.toFixed(0), W - pad.r + 6, py + 4);
      }

      // Bollinger Band shaded area
      ctx.beginPath();
      let started = false;
      candles.forEach((c, i) => {
        if (c.bb_upper == null) return;
        const x = xOf(i), y = yOf(c.bb_upper);
        if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
      });
      for (let i = n - 1; i >= 0; i--) {
        if (candles[i].bb_lower == null) continue;
        ctx.lineTo(xOf(i), yOf(candles[i].bb_lower));
      }
      ctx.closePath();
      ctx.fillStyle = 'rgba(96, 165, 250, 0.08)';
      ctx.fill();

      function drawLine(key, color, width) {
        ctx.beginPath(); ctx.strokeStyle = color; ctx.lineWidth = width;
        let ok = false;
        candles.forEach((c, i) => {
          const v = c[key];
          if (v == null) return;
          const x = xOf(i), y = yOf(v);
          if (!ok) { ctx.moveTo(x, y); ok = true; } else ctx.lineTo(x, y);
        });
        ctx.stroke();
      }
      drawLine('bb_upper', 'rgba(96,165,250,0.45)', 1);
      drawLine('bb_lower', 'rgba(96,165,250,0.45)', 1);
      drawLine('ema20', '#fbbf24', 1.4);
      drawLine('ema50', '#38bdf8', 1.4);
      drawLine('ema200', '#c084fc', 1.6);

      // Volume + Candles
      candles.forEach((c, i) => {
        const x = xOf(i);
        const up = c.close >= c.open;
        const color = up ? '#22c55e' : '#ef4444';
        // Vol bar
        const vh = (c.volume / maxV) * volH;
        ctx.fillStyle = up ? 'rgba(34,197,94,0.35)' : 'rgba(239,68,68,0.35)';
        ctx.fillRect(x - bodyW / 2, volTop + volH - vh, bodyW, vh);
        // Wick
        ctx.strokeStyle = color; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, yOf(c.high)); ctx.lineTo(x, yOf(c.low)); ctx.stroke();
        // Body
        const yO = yOf(c.open), yC = yOf(c.close);
        ctx.fillStyle = color;
        ctx.fillRect(x - bodyW / 2, Math.min(yO, yC), bodyW, Math.max(1.5, Math.abs(yC - yO)));
      });

      // Trade level horizontal dashed lines
      if (trade) {
        const lvls = [
          { label: 'SL', val: trade.sl, col: '#f87171' },
          { label: 'Entry', val: trade.entry, col: '#93c5fd' },
          { label: 'T1', val: trade.t1, col: '#4ade80' },
          { label: 'T2', val: trade.t2, col: '#22c55e' },
        ];
        ctx.save(); ctx.setLineDash([4, 4]); ctx.lineWidth = 1.1; ctx.font = 'bold 10px ui-monospace, monospace';
        lvls.forEach(l => {
          if (l.val < minP || l.val > maxP) return;
          const ly = yOf(l.val);
          ctx.strokeStyle = l.col;
          ctx.beginPath(); ctx.moveTo(pad.l, ly); ctx.lineTo(W - pad.r, ly); ctx.stroke();
          ctx.fillStyle = l.col;
          ctx.fillText(l.label + ' ₹' + l.val.toFixed(0), pad.l + 6, ly - 3);
        });
        ctx.restore();
      }

      // Cup rim line if present
      if (payload.cup && payload.cup.rim_price >= minP && payload.cup.rim_price <= maxP) {
        const ry = yOf(payload.cup.rim_price);
        ctx.save(); ctx.setLineDash([6, 3]); ctx.strokeStyle = '#d8b4fe'; ctx.lineWidth = 1.2;
        ctx.beginPath(); ctx.moveTo(pad.l, ry); ctx.lineTo(W - pad.r, ry); ctx.stroke();
        ctx.fillStyle = '#d8b4fe'; ctx.font = 'bold 10px ui-monospace, monospace';
        ctx.fillText('Cup Rim ₹' + payload.cup.rim_price.toFixed(0), W - pad.r - 115, ry - 4);
        ctx.restore();
      }

      // Date ticks
      ctx.fillStyle = '#7e91b4'; ctx.font = '10px ui-monospace, monospace';
      for (let t = 0; t < 6; t++) {
        const idx = Math.min(n - 1, Math.floor((n - 1) * (t / 5)));
        ctx.fillText(candles[idx].date, Math.max(pad.l, xOf(idx) - 28), Hp - 6);
      }

      // RSI Subchart (highlight 40–60 zone)
      const rPad = { l: pad.l, r: pad.r, t: 16, b: 22 };
      const rh = Hr - rPad.t - rPad.b;
      const ryOf = v => rPad.t + (100 - v) / 100 * rh;

      rctx.fillStyle = 'rgba(59,130,246,0.08)';
      rctx.fillRect(rPad.l, ryOf(60), W - rPad.l - rPad.r, ryOf(40) - ryOf(60));

      [70, 60, 40, 30].forEach(lvl => {
        const y = ryOf(lvl);
        rctx.save();
        rctx.setLineDash(lvl === 60 || lvl === 40 ? [4, 3] : [2, 3]);
        rctx.strokeStyle = lvl === 60 ? '#4ade80' : (lvl === 40 ? '#fbbf24' : '#334155');
        rctx.beginPath(); rctx.moveTo(rPad.l, y); rctx.lineTo(W - rPad.r, y); rctx.stroke();
        rctx.restore();
        rctx.fillStyle = '#8ea1c4'; rctx.font = '10px ui-monospace, monospace';
        rctx.fillText(lvl, W - rPad.r + 6, y + 3);
      });

      rctx.beginPath(); rctx.strokeStyle = '#60a5fa'; rctx.lineWidth = 1.6;
      let rOk = false;
      candles.forEach((c, i) => {
        if (c.rsi == null) return;
        const x = xOf(i), y = ryOf(c.rsi);
        if (!rOk) { rctx.moveTo(x, y); rOk = true; } else rctx.lineTo(x, y);
      });
      rctx.stroke();
      rctx.fillStyle = '#94a3b8'; rctx.font = 'bold 10px Inter, sans-serif';
      rctx.fillText('RSI(14) — Shaded 40–60 Value Zone (Monthly >60 / Daily ~40 rev)', rPad.l + 6, 12);

      // Hover crosshair
      if (hoverIdx != null && hoverIdx >= 0 && hoverIdx < n) {
        const hx = xOf(hoverIdx);
        ctx.strokeStyle = 'rgba(255,255,255,0.28)'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(hx, pad.t); ctx.lineTo(hx, Hp - pad.b); ctx.stroke();
        rctx.strokeStyle = 'rgba(255,255,255,0.28)'; rctx.lineWidth = 1;
        rctx.beginPath(); rctx.moveTo(hx, rPad.t); rctx.lineTo(hx, Hr - rPad.b); rctx.stroke();
      }
    }

    drawAll(null);

    priceCanvas.onmousemove = ev => {
      const rect = priceCanvas.getBoundingClientRect();
      const mx = ev.clientX - rect.left;
      const idx = Math.floor((mx - pad.l) / step);
      if (idx < 0 || idx >= n) { tip.style.display = 'none'; drawAll(null); return; }
      const c = candles[idx];
      drawAll(idx);
      tip.innerHTML =
        `<b>${c.date}</b><br>` +
        `O ₹${c.open} · H ₹${c.high}<br>L ₹${c.low} · <b>C ₹${c.close}</b><br>` +
        `<span style="color:#fbbf24">EMA20</span> ${c.ema20 ?? '-'} · ` +
        `<span style="color:#38bdf8">EMA50</span> ${c.ema50 ?? '-'}<br>` +
        `<span style="color:#c084fc">EMA200</span> ${c.ema200 ?? '-'} · ` +
        `<span style="color:#60a5fa">RSI</span> ${c.rsi ?? '-'}<br>` +
        `Vol ${(c.volume / 1e5).toFixed(2)} L`;
      tip.style.display = 'block';
      tip.style.left = Math.min(W - 210, Math.max(12, mx + 14)) + 'px';
      tip.style.top = '18px';
    };
    priceCanvas.onmouseleave = () => { tip.style.display = 'none'; drawAll(null); };
  }

  return { openScanModal, closeScanModal, submitScan, initTabs, initTableTools, copyClause, renderStockCanvas };
})();
