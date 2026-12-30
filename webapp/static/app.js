/* Shared client-side interactivity: filters, sorting, tabs, scan modal, TradingView verifier, and light-theme charts */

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
    btn.textContent = 'Scanning live data...';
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
        if (typeof btn.dataset.callback === 'string' && window[btn.dataset.callback]) {
          window[btn.dataset.callback]();
        }
      });
    });
  }

  function initTableTools(scopeId) {
    const scope = document.getElementById(scopeId);
    if (!scope) return;
    const search = scope.querySelector('[data-role="search"]');
    const secSel = scope.querySelector('[data-role="sector"]');
    const tvSel = scope.querySelector('[data-role="tvfilter"]');
    const badgeBtns = scope.querySelectorAll('[data-filter-badge]');
    let activeBadge = 'all';

    function apply() {
      const q = (search ? search.value : '').trim().toLowerCase();
      const sec = secSel ? secSel.value : 'all';
      const tvf = tvSel ? tvSel.value : 'all';
      scope.querySelectorAll('tbody tr[data-badge]').forEach(tr => {
        const okBadge = activeBadge === 'all' || tr.dataset.badge === activeBadge;
        const okSec = sec === 'all' || tr.dataset.sector === sec;
        const okTv = tvf === 'all' || (tr.dataset.tv || 'pending') === tvf;
        const okText = !q || tr.innerText.toLowerCase().includes(q);
        tr.style.display = (okBadge && okSec && okTv && okText) ? '' : 'none';
      });
    }

    if (search) search.addEventListener('input', apply);
    if (secSel) secSel.addEventListener('change', apply);
    if (tvSel) tvSel.addEventListener('change', apply);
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

  function renderTradingViewWidget(containerId, tvSymbol, interval) {
    const el = document.getElementById(containerId);
    if (!el) return;
    el.innerHTML = '';
    const inner = document.createElement('div');
    inner.className = 'tradingview-widget-container__widget';
    inner.style.height = '100%';
    inner.style.width = '100%';
    el.appendChild(inner);

    const script = document.createElement('script');
    script.type = 'text/javascript';
    script.src = 'https://s3.tradingview.com/external-embedding/embed-widget-advanced-chart.js';
    script.async = true;
    script.innerHTML = JSON.stringify({
      autosize: true,
      symbol: tvSymbol,
      interval: interval || 'W',
      timezone: 'Asia/Kolkata',
      theme: 'light',
      style: '1',
      locale: 'en',
      allow_symbol_change: true,
      calendar: false,
      studies: ['STD;EMA', 'STD;RSI'],
      support_host: 'https://www.tradingview.com'
    });
    el.appendChild(script);
  }

  function openTvVerifyModal(symbol, label) {
    const modal = document.getElementById('tvModal');
    if (!modal) return;
    document.getElementById('tvModalTitle').textContent = `TradingView Cup Verification — ${symbol} (${label || ''})`;
    const ext = document.getElementById('tvModalExt');
    ext.href = `https://www.tradingview.com/chart/?symbol=NSE%3A${encodeURIComponent(symbol)}`;
    modal.dataset.symbol = symbol;
    modal.classList.add('open');
    renderTradingViewWidget('tvModalWidget', `NSE:${symbol}`, 'W');
  }

  function closeTvVerifyModal() {
    const modal = document.getElementById('tvModal');
    if (modal) modal.classList.remove('open');
    const w = document.getElementById('tvModalWidget');
    if (w) w.innerHTML = '';
  }

  async function setCupVerification(symbol, status) {
    const res = await fetch('/api/cup/verify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ symbol, status }),
    });
    if (!res.ok) return;
    const row = document.querySelector(`tr[data-cup-sym="${symbol}"]`);
    if (row) {
      row.dataset.tv = status;
      const pill = row.querySelector('[data-role="tv-pill"]');
      if (pill) {
        pill.className = 'pill ' + (status === 'verified' ? 'tv-ok' : (status === 'rejected' ? 'tv-no' : 'tv-pend'));
        pill.textContent = status === 'verified' ? '✓ TV Verified' : (status === 'rejected' ? '✕ Rejected' : 'Pending Check');
      }
    }
    if (document.getElementById('tvModal')?.classList.contains('open')) {
      closeTvVerifyModal();
    }
  }

  /* Custom Light-Theme HiDPI Candlestick + EMA + BB + Entry/SL/T1-T3 + Volume + RSI Canvas */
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
    const Hp = 390;
    const Hr = 155;

    priceCanvas.width = W * dpr; priceCanvas.height = Hp * dpr;
    priceCanvas.style.width = W + 'px'; priceCanvas.style.height = Hp + 'px';
    rsiCanvas.width = W * dpr; rsiCanvas.height = Hr * dpr;
    rsiCanvas.style.width = W + 'px'; rsiCanvas.style.height = Hr + 'px';

    const ctx = priceCanvas.getContext('2d');
    const rctx = rsiCanvas.getContext('2d');
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    rctx.setTransform(dpr, 0, 0, dpr, 0, 0);

    const pad = { l: 12, r: 78, t: 18, b: 26 };
    const pw = W - pad.l - pad.r;
    const ph = Hp - pad.t - pad.b - 60;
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

      ctx.fillStyle = '#ffffff';
      ctx.fillRect(0, 0, W, Hp);
      rctx.fillStyle = '#ffffff';
      rctx.fillRect(0, 0, W, Hr);

      // Grid lines (price)
      ctx.strokeStyle = '#e2e8f0'; ctx.lineWidth = 1;
      ctx.fillStyle = '#64748b'; ctx.font = '11px ui-monospace, monospace';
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
      ctx.fillStyle = 'rgba(37, 99, 235, 0.06)';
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
      drawLine('bb_upper', 'rgba(37,99,235,0.40)', 1);
      drawLine('bb_lower', 'rgba(37,99,235,0.40)', 1);
      drawLine('ema20', '#d97706', 1.5);
      drawLine('ema50', '#0284c7', 1.5);
      drawLine('ema200', '#7c3aed', 1.7);

      // Volume + Candles
      candles.forEach((c, i) => {
        const x = xOf(i);
        const up = c.close >= c.open;
        const color = up ? '#16a34a' : '#dc2626';
        const vh = (c.volume / maxV) * volH;
        ctx.fillStyle = up ? 'rgba(22,163,74,0.30)' : 'rgba(220,38,38,0.28)';
        ctx.fillRect(x - bodyW / 2, volTop + volH - vh, bodyW, vh);
        ctx.strokeStyle = color; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(x, yOf(c.high)); ctx.lineTo(x, yOf(c.low)); ctx.stroke();
        const yO = yOf(c.open), yC = yOf(c.close);
        ctx.fillStyle = color;
        ctx.fillRect(x - bodyW / 2, Math.min(yO, yC), bodyW, Math.max(1.5, Math.abs(yC - yO)));
      });

      // Trade levels
      if (trade) {
        const lvls = [
          { label: 'SL', val: trade.sl, col: '#b91c1c' },
          { label: 'Entry', val: trade.entry, col: '#1d4ed8' },
          { label: 'T1', val: trade.t1, col: '#15803d' },
          { label: 'T2', val: trade.t2, col: '#166534' },
        ];
        ctx.save(); ctx.setLineDash([4, 4]); ctx.lineWidth = 1.2; ctx.font = 'bold 10px ui-monospace, monospace';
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

      if (payload.cup && payload.cup.rim_price >= minP && payload.cup.rim_price <= maxP) {
        const ry = yOf(payload.cup.rim_price);
        ctx.save(); ctx.setLineDash([6, 3]); ctx.strokeStyle = '#7c3aed'; ctx.lineWidth = 1.3;
        ctx.beginPath(); ctx.moveTo(pad.l, ry); ctx.lineTo(W - pad.r, ry); ctx.stroke();
        ctx.fillStyle = '#6d28d9'; ctx.font = 'bold 10px ui-monospace, monospace';
        ctx.fillText('Cup Rim ₹' + payload.cup.rim_price.toFixed(0), W - pad.r - 120, ry - 4);
        ctx.restore();
      }

      ctx.fillStyle = '#64748b'; ctx.font = '10px ui-monospace, monospace';
      for (let t = 0; t < 6; t++) {
        const idx = Math.min(n - 1, Math.floor((n - 1) * (t / 5)));
        ctx.fillText(candles[idx].date, Math.max(pad.l, xOf(idx) - 28), Hp - 6);
      }

      // RSI Subchart (40–60 shaded zone)
      const rPad = { l: pad.l, r: pad.r, t: 18, b: 22 };
      const rh = Hr - rPad.t - rPad.b;
      const ryOf = v => rPad.t + (100 - v) / 100 * rh;

      rctx.fillStyle = 'rgba(37,99,235,0.07)';
      rctx.fillRect(rPad.l, ryOf(60), W - rPad.l - rPad.r, ryOf(40) - ryOf(60));

      [70, 60, 40, 30].forEach(lvl => {
        const y = ryOf(lvl);
        rctx.save();
        rctx.setLineDash(lvl === 60 || lvl === 40 ? [4, 3] : [2, 3]);
        rctx.strokeStyle = lvl === 60 ? '#16a34a' : (lvl === 40 ? '#d97706' : '#cbd5e1');
        rctx.beginPath(); rctx.moveTo(rPad.l, y); rctx.lineTo(W - rPad.r, y); rctx.stroke();
        rctx.restore();
        rctx.fillStyle = '#64748b'; rctx.font = '10px ui-monospace, monospace';
        rctx.fillText(lvl, W - rPad.r + 6, y + 3);
      });

      rctx.beginPath(); rctx.strokeStyle = '#2563eb'; rctx.lineWidth = 1.7;
      let rOk = false;
      candles.forEach((c, i) => {
        if (c.rsi == null) return;
        const x = xOf(i), y = ryOf(c.rsi);
        if (!rOk) { rctx.moveTo(x, y); rOk = true; } else rctx.lineTo(x, y);
      });
      rctx.stroke();
      rctx.fillStyle = '#334155'; rctx.font = 'bold 10.5px Inter, sans-serif';
      rctx.fillText('RSI(14) — Shaded 40–60 Value Zone (Monthly >60 / Daily ~40 rev)', rPad.l + 6, 12);

      if (hoverIdx != null && hoverIdx >= 0 && hoverIdx < n) {
        const hx = xOf(hoverIdx);
        ctx.strokeStyle = 'rgba(15,23,42,0.28)'; ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(hx, pad.t); ctx.lineTo(hx, Hp - pad.b); ctx.stroke();
        rctx.strokeStyle = 'rgba(15,23,42,0.28)'; rctx.lineWidth = 1;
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
        `<span style="color:#d97706">EMA20</span> ${c.ema20 ?? '-'} · ` +
        `<span style="color:#0284c7">EMA50</span> ${c.ema50 ?? '-'}<br>` +
        `<span style="color:#7c3aed">EMA200</span> ${c.ema200 ?? '-'} · ` +
        `<span style="color:#2563eb">RSI</span> ${c.rsi ?? '-'}<br>` +
        `Vol ${(c.volume / 1e5).toFixed(2)} L`;
      tip.style.display = 'block';
      tip.style.left = Math.min(W - 220, Math.max(12, mx + 14)) + 'px';
      tip.style.top = '18px';
    };
    priceCanvas.onmouseleave = () => { tip.style.display = 'none'; drawAll(null); };
  }

  return {
    openScanModal, closeScanModal, submitScan,
    initTabs, initTableTools, copyClause,
    renderStockCanvas, renderTradingViewWidget,
    openTvVerifyModal, closeTvVerifyModal, setCupVerification,
  };
})();
