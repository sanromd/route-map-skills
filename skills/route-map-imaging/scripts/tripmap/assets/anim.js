// tripmap timeline driver, injected into a layer-tagged map page. window.CFG is set before this runs.
// Contract with the page: elements carry data-layer (base-map, borders, furniture, leg-<id>, city-<id>, title, legend, trip-info, credits, inset);
// route lines are SVG groups (halo groups have data-part="halo"); labels are HTML divs. setFrame(t) is a pure function of t.
// setFrame(t) renders the state at time t (seconds). One continuous scene: the legs draw at near-constant speed while the
// camera holds a wide view, then glides into the destination without a stop. The panel is hidden; a bottom bar outside the
// camera carries destination, transport mode, leg distance, and distance travelled in China.
(async function () {
  const C = window.CFG, NS = 'http://www.w3.org/2000/svg';
  const W = 3840, H = 2160, BAR = 230, VH = H - BAR;
  const clamp = x => Math.min(1, Math.max(0, x));
  const lin = (t, a, b) => clamp((t - a) / (b - a));
  const smoother = x => { x = clamp(x); return x * x * x * (x * (x * 6 - 15) + 10); };
  // travel: constant speed with short ramps (trapezoid velocity), so nothing lurches
  const travel = x => { x = clamp(x); const r = 0.14, v = 1 / (1 - r); return x < r ? v * x * x / (2 * r) : x > 1 - r ? 1 - v * (1 - x) * (1 - x) / (2 * r) : v * (x - r / 2); };
  const root = document.querySelector('[data-layer="paper"]');
  root.style.transformOrigin = '0 0'; root.style.overflow = 'visible';
  document.body.style.cssText += ';background:#f8f4ec;overflow:hidden;margin:0;width:3840px;height:2160px';
  const all = sel => [...document.querySelectorAll(sel)];
  const L = id => all(`[data-layer="${id}"]`);
  for (const id of C.hide) L(id).forEach(e => e.style.visibility = 'hidden');
  const card = all('div[data-layer="inset"]').sort((x, y) => y.getBoundingClientRect().width - x.getBoundingClientRect().width)[0];
  if (card && C.cardShrink) { card.style.transformOrigin = '100% 0'; card.style.transform = `scale(${C.cardShrink})`; }
  // Home–China clips (v4): one map filling the frame. Video-only: the painting extended west (same renderer, same N),
  // the Gulf close-up card removed, Home, BAH, and DOH marked on the main map, borders added for the extension.
  const X = C.homeExt;
  if (X) {
    if (card && X.removeCard !== false) card.remove();
    L('inset').forEach(e => e.style.visibility = 'hidden');                      // blue frame and its 'Home' label
    const img = L('base-map')[0];
    Object.assign(img.style, { inset: 'auto', left: X.img.left + 'px', top: X.img.top + 'px', width: X.img.width + 'px', height: X.img.height + 'px' });
    if (X.img.src) { img.src = X.img.src; await img.decode(); }
    const bp = L('borders')[0];
    if (X.borders && bp) { const b2 = bp.cloneNode(); b2.setAttribute('d', X.borders); bp.after(b2); }
    // short Gulf flights on the main map, styled as the long-haul flight lines
    for (const [leg, d] of Object.entries(X.flights || {})) for (const src of all('g[data-layer="leg-qr872"]')) {
      const c = src.cloneNode(true); c.setAttribute('data-layer', leg); c.style.visibility = '';
      c.querySelectorAll('path').forEach(p => { p.setAttribute('d', d); p.removeAttribute('mask'); }); src.after(c); }
    const svg = (bp || L('furniture')[0]).ownerSVGElement, box = img.parentElement, u = X.u;
    const add = (html) => { const g = document.createElementNS(NS, 'g'); g.innerHTML = html; svg.appendChild(g.firstChild); };
    if (X.marks) {
    const [hx, hy] = X.marks.home, [bx, by] = X.marks.bah, [ox, oy] = X.marks.doh;
    add(`<g data-layer="city-home"><path d="M${hx - 30},${hy + 27} L${hx - 30},${hy - 6} L${hx},${hy - 36} L${hx + 30},${hy - 6} L${hx + 30},${hy + 27} Z" fill="#2f2a26" stroke="#fffaf0" stroke-width="8.9" stroke-linejoin="round"></path></g>`);
    add(`<circle data-layer="city-bah" cx="${bx}" cy="${by}" r="18.3" fill="#fffaf0" stroke="#2f2a26" stroke-width="8.1"></circle>`);
    add(`<circle data-layer="city-doh" cx="${ox}" cy="${oy}" r="18.3" fill="#fffaf0" stroke="#2f2a26" stroke-width="8.1"></circle>`);
    const lab = (layer, cls, txt, x, y, tr) => { const d = document.createElement('div'); d.setAttribute('data-layer', layer); d.className = cls;
      d.style.cssText = `left:${x}px;top:${y}px;transform:${tr}`; d.textContent = txt; box.appendChild(d); };
    lab('city-home', 'lb-city', 'Home · Dhahran', hx / u - 13, hy / u - 2, 'translate(-100%, -50%)');
    lab('city-bah', 'lb-ap', 'BAH', bx / u + 8, by / u - 13, 'translate(0, -50%)');
    lab('city-doh', 'lb-ap', 'DOH', ox / u + 9, oy / u + 4, 'translate(0, -50%)');
    }
  }
  // the map's own scale bar: measure it (page px per km), then hide it; an overlay outside the camera replaces it
  const sbG = all('[data-layer="furniture"]').find(g => g.querySelector('rect') && /km/.test(g.textContent));
  const sbSegKm = parseFloat(sbG.querySelectorAll('text')[1].textContent.replace(/\s/g, ''));
  const pxPerKm = sbG.querySelector('rect').getBoundingClientRect().width / sbSegKm;
  if (!C.debugScale) sbG.style.visibility = 'hidden';
  if (X) all('[data-layer="furniture"]').filter(g => /°N/.test(g.textContent)).forEach(g => g.style.visibility = 'hidden');   // ticks would sit on the extension
  // masks for drawing legs: one per path
  let mid = 0; const masks = {};
  for (const leg of C.draw.map(d => d.legs).flat()) {
    masks[leg] = [];
    for (const g of L(leg)) {
      const paths = g.tagName === 'path' ? [g] : [...g.querySelectorAll('path')];
      for (const p of paths) {
        const svg = p.ownerSVGElement; let defs = svg.querySelector('defs');
        if (!defs) { defs = document.createElementNS(NS, 'defs'); svg.prepend(defs); }
        const len = p.getTotalLength();
        const m = document.createElementNS(NS, 'mask');
        m.id = 'drawmask' + (mid++); m.setAttribute('maskUnits', 'userSpaceOnUse');
        const vb = svg.viewBox.baseVal; m.setAttribute('x', -vb.width); m.setAttribute('y', -vb.height); m.setAttribute('width', vb.width * 3); m.setAttribute('height', vb.height * 3);
        const mp = document.createElementNS(NS, 'path');
        mp.setAttribute('d', p.getAttribute('d')); mp.setAttribute('fill', 'none'); mp.setAttribute('stroke', '#fff');
        mp.setAttribute('stroke-width', Math.max(40, parseFloat(getComputedStyle(p).strokeWidth || 10) * 6)); mp.setAttribute('stroke-linecap', 'round');
        mp.setAttribute('stroke-dasharray', `${len} ${len + 10}`);
        m.appendChild(mp); defs.appendChild(m); p.setAttribute('mask', `url(#${m.id})`);
        masks[leg].push({ mp, len, p, halo: !!g.closest('[data-part="halo"]') || g.getAttribute('data-part') === 'halo' });
      }
    }
  }
  const ICON = {
    air: { col: '#3c5a86', d: 'M21.5 12c0-.8-.7-1.3-1.5-1.3h-4.6L10.6 3.2H8.7l2.4 7.5H6.4L4.6 8.3H3.1l1.2 3.7-1.2 3.7h1.5l1.8-2.4h4.7l-2.4 7.5h1.9l4.8-7.5H20c.8 0 1.5-.5 1.5-1.3z', rotate: true },
    rail: { col: '#9a3a26', d: 'M2.5 15.5V10c0-1.1.9-2 2-2h9.2c3.3 0 6.4 1.9 7.8 4.9l.4.9c.3.9-.3 1.7-1.2 1.7H2.5zM5 10v2.5h3V10H5zm4.5 0v2.5h3V10h-3zm4.5 0v2.5h3.6c-.7-1.4-2-2.5-3.6-2.5zM2.5 17h19v1.4h-19z', rotate: false },
    car: { col: '#8a6418', d: 'M3 15.2v-2.4c0-.8.5-1.5 1.3-1.8l2.1-.7 2.3-2.6c.4-.5 1-.7 1.6-.7h4.4c.7 0 1.3.3 1.7.9l1.8 2.5 1.9.5c.9.2 1.4 1 1.4 1.9v2.4H19.6a2.4 2.4 0 0 0-4.8 0H9.2a2.4 2.4 0 0 0-4.8 0H3zm6.2-5.6h3.1V8.4h-2l-1.1 1.2zm4.4 0h3.3l-.9-1.2h-2.4v1.2zM6.8 14.3a1.6 1.6 0 1 1 0 3.2 1.6 1.6 0 0 1 0-3.2zm10.4 0a1.6 1.6 0 1 1 0 3.2 1.6 1.6 0 0 1 0-3.2z', rotate: false }
  };
  // riders: a cream badge with a mode-coloured ring rides the tip of each drawing line, at constant size on screen
  const riders = [];
  for (const d of C.draw) for (const leg of d.legs) {
    const lines = masks[leg].filter(m => !m.halo);
    lines.forEach((m, idx) => {
      if (d.only && !d.only.includes(idx)) return;
      if (lines.length > 1 && !d.only && m.p.ownerSVGElement.closest('[data-layer="inset"]')) return;
      const svg = m.p.ownerSVGElement, rr = svg.getBoundingClientRect();
      const u = svg.viewBox.baseVal.width / rr.width;           // svg units per page px
      const inset = !!svg.closest('[data-layer="inset"]');
      const ic = ICON[d.mode];
      const g = document.createElementNS(NS, 'g'); g.style.opacity = '0';
      g.innerHTML = `<g class="sz"><circle r="12" fill="#fffaf0" stroke="${ic.col}" stroke-width="1.7"></circle>`
        + `<g class="ic"><path d="${ic.d}" fill="${ic.col}" transform="scale(0.62) translate(-12 -12)"></path></g></g>`;
      svg.appendChild(g);
      riders.push({ d, m, g, ic, u, px: inset ? 58 : (C.iconPx || 86) });
    });
  }
  const legLabels = leg => L(leg).filter(e => !(e instanceof SVGElement));
  const legLines = leg => L(leg).filter(e => e instanceof SVGElement);
  // ---------- camera ----------
  const rectOf = ids => { let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
    for (const id of ids) for (const e of L(id)) { const r = e.getBoundingClientRect(); if (r.width < 1) continue; x0 = Math.min(x0, r.x); y0 = Math.min(y0, r.y); x1 = Math.max(x1, r.right); y1 = Math.max(y1, r.bottom); }
    return [x0, y0, x1, y1]; };
  const mapR0 = L('base-map')[0].getBoundingClientRect(), fi = C.fillInset || [0, 0, 0, 0];   // fill clips: keep the deckled fade out of frame
  const mapR = { x: mapR0.x + fi[0], y: mapR0.y + fi[1], right: mapR0.right - fi[2], bottom: mapR0.bottom - fi[3], width: mapR0.width - fi[0] - fi[2], height: mapR0.height - fi[1] - fi[3] };
  let wide;
  if (C.wide === 'page' || C.track) wide = { cx: W / 2, cy: VH / 2, s: 1 };
  else {                                           // fit everything shown in this clip; fill the frame where the map allows
    const [x0, y0, x1, y1] = rectOf(C.wide), mg = 60;
    const bw = x1 - x0 + 2 * mg, bh = y1 - y0 + 2 * mg;
    let s = Math.min(W / bw, VH / bh, C.wideMax || 2.0);
    if (C.fill) s = Math.max(s, W / mapR.width, VH / mapR.height);              // fill the frame: no paper at the sides
    const vw = W / s, vh = VH / s;
    const fit = (c, v, a, b) => v >= b - a ? (a + b) / 2 : Math.min(b - v / 2, Math.max(a + v / 2, c));
    wide = { cx: fit((x0 + x1) / 2, vw, mapR.x, mapR.right), cy: fit((y0 + y1) / 2, vh, mapR.y, mapR.bottom), s };
  }
  const pin = C.track ? L('base-map')[0] : C.destSel ? all(C.destSel).sort((x, y) => { const a = x.getBoundingClientRect(), b = y.getBoundingClientRect(); return b.width * b.height - a.width * a.height; })[0] : (L(C.dest).find(e => e instanceof SVGElement) || L(C.dest)[0]);
  const pr = pin.getBoundingClientRect(), px = pr.x + pr.width / 2, py = pr.y + pr.height / 2;
  const close = { s: C.scale, cx: px - (C.focus[0] - 0.5) * W / C.scale, cy: py - (C.focus[1] - 0.5) * VH / C.scale };
  if (!C.destSel) { const vw = W / close.s, vh = VH / close.s, cl = (c, v, a, b) => v >= b - a ? (a + b) / 2 : Math.min(b - v / 2, Math.max(a + v / 2, c));
    close.cx = cl(close.cx, vw, mapR.x, mapR.right); close.cy = cl(close.cy, vh, mapR.y, mapR.bottom); }
  let track = null;
  if (C.track) {
    const T = C.track, E = (X && X.edges) || C.edges, FPS = C.fps || 30, n = Math.ceil(C.dur * FPS) + 1;
    const [OX, OY] = C.mapOffset || [100, 64];                                  // map container's position on the page
    const x0 = E.x0 + OX, x1 = E.x1 + OX;
    const colAt = x => Math.min(E.top.length - 1, Math.max(0, Math.floor((x - OX - E.cleft) / E.colw)));
    const bounds = (a, b) => { let tp = -1e9, bt = 1e9; for (let i = colAt(a); i <= colAt(b); i++) { if (E.top[i] == null) continue; tp = Math.max(tp, E.top[i] + OY); bt = Math.min(bt, E.bot[i] + OY); } return [tp, bt]; };
    const clampV = v => { let { cx, cy, s } = v;
      for (let k = 0; k < 8; k++) { s = Math.max(s, W / (x1 - x0)); const vw = W / s; cx = Math.min(x1 - vw / 2, Math.max(x0 + vw / 2, cx));
        const [tp, bt] = bounds(cx - vw / 2, cx + vw / 2); if (VH / s > bt - tp) { s = VH / (bt - tp) * 1.0005; continue; }
        cy = Math.min(bt - VH / s / 2, Math.max(tp + VH / s / 2, cy)); break; }
      return { cx, cy, s }; };
    const ctr = id => { const e = L(id).find(e => e instanceof SVGElement) || L(id)[0]; const r = e.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; };
    const pose = k => { const [ex, ey] = ctr(k.at); return { cx: ex + (0.5 - k.fx) * W / k.s, cy: ey + (0.5 - k.fy) * VH / k.s, s: k.s }; };
    const A = pose(T.start), B = pose(T.end);
    const fl = C.draw.find(d => d.legs.includes(T.leg)), fm = masks[T.leg].filter(m => !m.halo)[0], ctm = fm.p.getScreenCTM();
    const tip = p => { const q = fm.p.getPointAtLength(fm.len * Math.min(1, Math.max(0, p))); const r = new DOMPoint(q.x, q.y).matrixTransform(ctm); return [r.x, r.y]; };
    const raw = [];
    for (let i = 0; i < n; i++) { const t = i / FPS; let v;
      if (t <= fl.t0) v = A; else if (t >= fl.t1) v = B;
      else { const p = travel(lin(t, fl.t0, fl.t1)), [tx, ty] = tip(p + T.lead);
        const a = smoother(p / T.out), b = smoother((p - (1 - T.in)) / T.in);
        let ls = Math.log(A.s) + (Math.log(T.sMid) - Math.log(A.s)) * a; ls += (Math.log(B.s) - ls) * b;
        v = { cx: (A.cx + (tx - A.cx) * a) * (1 - b) + B.cx * b, cy: (A.cy + (ty - A.cy) * a) * (1 - b) + B.cy * b, s: Math.exp(ls) }; }
      raw.push(clampV(v)); }
    // smooth the view rectangle (centre and width) with a Gaussian in time, then clamp once more
    const sig = T.sigma * FPS, R = Math.ceil(3 * sig), wts = []; for (let k = -R; k <= R; k++) wts.push(Math.exp(-k * k / (2 * sig * sig)));
    track = raw.map((_, i) => { let cx = 0, cy = 0, vw = 0, ws = 0;
      for (let k = -R; k <= R; k++) { const r = raw[Math.min(n - 1, Math.max(0, i + k))], w = wts[k + R]; cx += r.cx * w; cy += r.cy * w; vw += W / r.s * w; ws += w; }
      return clampV({ cx: cx / ws, cy: cy / ws, s: W / (vw / ws) }); });
    window.TRACKDBG = { A, B, n };
  }
  const cam0 = t => {
    const u = smoother(lin(t, C.zoom[0], C.zoom[1]));
    const s = Math.exp(Math.log(wide.s) + (Math.log(close.s) - Math.log(wide.s)) * u);
    const k = Math.abs(close.s - wide.s) < 1e-6 ? u : (1 - wide.s / s) / (1 - wide.s / close.s);   // zoom towards a fixed point
    return { s, cx: wide.cx + (close.cx - wide.cx) * k, cy: wide.cy + (close.cy - wide.cy) * k, u };
  };
  const cam = t => { if (!track) return cam0(t); const f = Math.min(track.length - 1, Math.max(0, t * (C.fps || 30))), i = Math.floor(f), j = Math.min(track.length - 1, i + 1), w = f - i;
    const a = track[i], b = track[j]; return { cx: a.cx + (b.cx - a.cx) * w, cy: a.cy + (b.cy - a.cy) * w, s: W / (W / a.s + (W / b.s - W / a.s) * w), u: 0 }; };
  // ---------- bottom bar (outside the camera) ----------
  const nb = ' ', th = ' ';
  const fmt = (v, approx) => { const n = approx ? Math.round(v / 10) * 10 : Math.round(v); return (approx ? '≈' + nb : '') + String(n).replace(/\B(?=(\d{3})+(?!\d))/g, th) + nb + 'km'; };
  const bar = document.createElement('div');
  bar.style.cssText = `position:fixed;left:0;top:${VH}px;width:${W}px;height:${BAR}px;background:#f8f4ec;border-top:3px solid #4a3626;box-shadow:0 -8px 30px rgba(60,40,20,.16);z-index:99;display:flex;align-items:center;box-sizing:border-box;padding:0 100px;color:#231b15`;
  const sc = `font:600 28px/1 'Source Sans 3',sans-serif;letter-spacing:.18em;text-transform:uppercase;color:#6a5646`;
  const div = `<div style="width:2px;height:136px;background:#cbbfae;margin:0 50px;flex:none"></div>`;
  bar.innerHTML = `<div style="flex:none"><div style="${sc}">${C.caption[0]}</div>`
    + `<div style="margin-top:16px;white-space:nowrap"><span style="font:600 84px/1 'Map Serif','Cormorant Garamond',serif">${C.caption[1]}</span>`
    + `<span style="font:italic 500 44px/1 'Map Serif','Cormorant Garamond',serif;color:#4a3c32;margin-left:30px">${C.caption[2]}</span></div></div>`
    + `<div style="flex:1"></div>${div}`
    + `<div id="bmode" style="flex:none;display:flex;align-items:center;min-width:900px"><svg id="bicon" width="124" height="124" viewBox="-13 -13 26 26" style="flex:none;margin-right:30px"></svg>`
    + `<div><div id="bm1" style="${sc}"></div><div id="bm2" style="font:600 56px/1 'Map Serif','Cormorant Garamond',serif;margin-top:18px;white-space:nowrap"></div></div></div>${div}`
    + `<div style="flex:none;width:380px;text-align:right"><div style="${sc}">This leg</div><div id="bleg" style="font:600 64px/1 'Source Sans 3',sans-serif;font-variant-numeric:tabular-nums;margin-top:16px;white-space:nowrap"></div></div>${div}`
    + `<div style="flex:none;width:470px;text-align:right"><div style="${sc}">${C.cumLabel || 'Travelled in China'}</div><div id="bcum" style="font:600 64px/1 'Source Sans 3',sans-serif;font-variant-numeric:tabular-nums;margin-top:16px;white-space:nowrap;color:#4a3626"></div></div>`;
  document.body.appendChild(bar);
  const mkScale = (km, note) => { const e = document.createElement('div');
    e.style.cssText = `position:fixed;bottom:${BAR + 26}px;z-index:98;padding:14px 34px 12px 34px;right:66px;background:rgba(248,244,236,.9);border-radius:18px;box-shadow:0 0 28px 16px rgba(248,244,236,.9);font:400 34px/1 'Source Sans 3',sans-serif;color:#2f2a26`;
    e.innerHTML = `<div class="w" style="position:relative;height:40px;font-variant-numeric:tabular-nums"><span style="position:absolute;left:0;transform:translateX(-50%)">0</span><span style="position:absolute;left:50%;transform:translateX(-50%)">${fmt(km / 2).replace(nb + 'km', '')}</span><span style="position:absolute;right:0;transform:translateX(50%);white-space:nowrap">${fmt(km)}</span></div>`
      + `<div class="w" style="display:flex;height:14px;border:2.5px solid #2f2a26;box-sizing:border-box"><div style="flex:1;background:#2f2a26"></div><div style="flex:1;background:#fffaf0"></div></div>`
      + `<div style="font:italic 500 30px/1 'Map Serif','Cormorant Garamond',serif;color:#3f362f;margin-top:9px;text-align:right;white-space:nowrap">${note}</div>`;
    document.body.appendChild(e); return { e, km, set(px, a) { e.style.opacity = String(a); e.querySelectorAll('.w').forEach(w => w.style.width = px + 'px'); } }; };
  const sbMain = mkScale(C.scaleKm, 'E–W scale at 30°N (oblique view)');
  const sb2 = C.scaleKm2 ? mkScale(C.scaleKm2, 'E–W scale at 30°N (oblique view)') : null;
  // Gulf close-up has its own scale: measured from the Bahrain and Doha airport markers (0.9745° of longitude, 100.2 km per degree at 25.8°N)
  let sbCard = null, cardPxPerKm = 0;
  if (C.cardScaleKm) { const cc = id => { const r = L(id).find(e => e instanceof SVGElement).getBoundingClientRect(); return r.x + r.width / 2; };
    cardPxPerKm = Math.abs(cc('city-doh') - cc('city-bah')) / (0.9745 * 100.2); sbCard = mkScale(C.cardScaleKm, 'E–W scale at 26°N (Gulf close-up)'); }
  window.SCALEDBG = { pxPerKm, sbSegKm, cardPxPerKm };
  const $ = id => document.getElementById(id);
  let shown = -1;
  const setMode = i => { if (i === shown) return; shown = i; const d = C.draw[i], ic = ICON[d.mode];
    $('bicon').innerHTML = `<circle r="12" fill="#fffaf0" stroke="${ic.col}" stroke-width="1.5"></circle><path d="${ic.d}" fill="${ic.col}" transform="scale(0.62) translate(-12 -12)"></path>`;
    $('bm1').textContent = d.bar[0]; $('bm2').textContent = d.bar[1]; };
  window.setFrame = function (t) {
    const c = cam(t);
    root.style.transform = `translate(${W / 2 - c.cx * c.s}px, ${VH / 2 - c.cy * c.s}px) scale(${c.s})`;
    const xf = sbCard ? [1 - lin(c.u, 0.35, 0.6), lin(c.u, 0.6, 0.85)] : [1, 0];
    if (sb2) { const q = smoother(lin(c.s, C.scaleSwitch[0], C.scaleSwitch[1])); xf[0] = 1 - q; sb2.set(sb2.km * pxPerKm * c.s, q); }
    sbMain.set(sbMain.km * pxPerKm * c.s, xf[0]); if (sbCard) sbCard.set(sbCard.km * cardPxPerKm * c.s, xf[1]);
    for (const id of C.fadeOnZoom || []) L(id).forEach(e => e.style.opacity = String(1 - c.u));
    for (const leg of C.done) L(leg).forEach(e => e.style.opacity = String(C.dim));
    // drawing legs
    for (const d of C.draw) {
      const p = travel(lin(t, d.t0, d.t1));
      for (const leg of d.legs) {
        const lines = masks[leg].filter(m => !m.halo), halos = masks[leg].filter(m => m.halo);
        masks[leg].forEach(m => { const idx = (m.halo ? halos : lines).indexOf(m); const on = !d.only || d.only.includes(idx);
          const q = on ? p : 0;
          if (d.reverse) { m.mp.setAttribute('stroke-dasharray', `0 ${m.len * (1 - q)} ${m.len * q + 0.01} ${m.len * 2}`); m.mp.setAttribute('stroke-dashoffset', '0'); }
          else m.mp.setAttribute('stroke-dashoffset', String(m.len * (1 - q))); });
        legLines(leg).forEach(e => e.style.visibility = p > 0 ? 'visible' : 'hidden');
        const a = lin(t, d.t1 - 0.1, d.t1 + 0.6);
        legLabels(leg).forEach(e => { e.style.visibility = a > 0 ? 'visible' : 'hidden'; e.style.opacity = String(a); });
      }
    }
    // riders
    for (const r of riders) {
      const p = travel(lin(t, r.d.t0, r.d.t1));
      const a = Math.min(lin(t, r.d.t0 - 0.25, r.d.t0 + 0.1), 1 - lin(t, r.d.t1 + 0.2, r.d.t1 + 0.9));
      r.g.style.opacity = String(Math.max(0, a));
      if (a <= 0) continue;
      const pp = r.d.reverse ? 1 - p : p;
      const L0 = r.m.len * Math.max(0.0005, Math.min(0.9995, pp));
      const pt = r.m.p.getPointAtLength(L0), q = r.m.p.getPointAtLength(Math.min(r.m.len, L0 + 2)), q0 = r.m.p.getPointAtLength(Math.max(0, L0 - 2));
      let ang = Math.atan2(q.y - q0.y, q.x - q0.x) * 180 / Math.PI; if (r.d.reverse) ang = ang > 0 ? ang - 180 : ang + 180;
      r.g.setAttribute('transform', `translate(${pt.x} ${pt.y})`);
      r.g.querySelector('.sz').setAttribute('transform', `scale(${r.px / 24 * r.u / c.s})`);
      const ic = r.g.querySelector('.ic');
      if (r.ic.rotate) ic.setAttribute('transform', `rotate(${ang})`);
      else ic.setAttribute('transform', Math.abs(ang) > 90 ? 'scale(-1 1)' : '');
    }
    // pins pop in
    for (const [id, t0] of C.pins) { const a = lin(t, t0, t0 + 0.5);
      L(id).forEach(e => { e.style.visibility = a > 0 ? 'visible' : 'hidden'; e.style.opacity = String(a); }); }
    // bar: mode of the current segment, leg distance, cumulative distance in China
    let i = 0; for (let j = 1; j < C.draw.length; j++) if (t >= C.draw[j].t0 - 0.15) i = j;
    setMode(i);
    const d = C.draw[i], p = travel(lin(t, d.t0, d.t1));
    $('bmode').style.opacity = i > 0 ? String(clamp(Math.abs(t - (d.t0 - 0.15)) / 0.15)) : '1';
    $('bleg').textContent = fmt(d.km * p, d.approx);
    let cum = C.cum0; for (const e of C.draw) if (e.china) cum += e.km * travel(lin(t, e.t0, e.t1));
    $('bcum').textContent = cum < 5 ? '0' + nb + 'km' : fmt(cum, true);
  };
  window.ANIM_READY = true;
})();
