// The panel with the seven CMIP7 pathways: a chart of warming or sea level that also moves the clock, and the list to choose from.
export const ORDER = ['H', 'HL', 'M', 'ML', 'L', 'VL', 'LN'];
const RAMP = [[-1, [70, 120, 190]], [0, [190, 214, 230]], [1.2, [250, 214, 160]], [2, [240, 150, 80]], [3, [212, 74, 48]], [4.5, [150, 20, 38]], [7, [74, 6, 34]]];
export function warmth(t) {                                           // a warming stripe's colour
  let i = 1; while (i < RAMP.length - 1 && t > RAMP[i][0]) i++; const [a, p] = RAMP[i - 1], [b, q] = RAMP[i], f = Math.min(Math.max((t - a) / (b - a), 0), 1); return `rgb(${p.map((v, j) => Math.round(v + (q[j] - v) * f)).join(',')})`;
}
const sg = (v, n) => { const r = Math.abs(v).toFixed(n); return `${+r === 0 ? '' : v < 0 ? '−' : '+'}${r}`; };

export function futurePanel(P) {
  const { $, FU, Y0, Y1, futAt, seaSince } = P, seen = FU.seen, last = seen.from + seen.t.length - 1, FROM = 1940, W = 330, HT = 210, L = 26, R = 6, T = 10, B = 20;
  const ten = y => { const i = y - seen.from; return seen.t.slice(i - 9, i + 1).reduce((a, b) => a + b, 0) / 10; }, now = ten(last);
  const antarctica = q => `${sg(seaSince(q, 1, P.path, 'ais'), 1)} to ${sg(seaSince(q, 2, P.path, 'ais'), 1)} m`;
  let tab = 't', year = 2100, hover = null;
  const val = (p, y, i = 0) => tab === 't' ? futAt('t', y, i, p) : seaSince(y, i, p), lim = () => tab === 't' ? [-1, 7.5] : [0, 5];
  const x0 = () => tab === 't' ? FROM : Y0, x = y => L + (y - x0()) / (Y1 - x0()) * (W - L - R), y = v => { const [a, b] = lim(); return HT - B - (Math.min(Math.max(v, a), b) - a) / (b - a) * (HT - T - B); };
  const line = f => { let d = ''; for (let q = Y0; q <= Y1; q += 2) d += `${d ? 'L' : 'M'}${x(q).toFixed(1)} ${y(f(q)).toFixed(1)}`; return d; };
  const sv = $('fChart');
  $('fNow').innerHTML = `<b>${sg(now, 1)} °C</b><span>so far: the average of ${last - 9}–${last}, measured, against 1850–1900. ${last} alone was ${sg(seen.t[seen.t.length - 1], 1)} °C.</span>`;

  function chart() {
    const p = P.path, [a, b] = lim(), hi = q => val(p, q, 2), lo = q => val(p, q, 1); let g = '';
    for (const v of tab === 't' ? [0, 2, 4, 6] : [0, 1, 2, 3, 4, 5]) g += `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${L - 5}" y="${y(v) + 3.5}" text-anchor="end">${v && tab === 't' ? '+' : ''}${v}${v === (tab === 't' ? 6 : 5) ? (tab === 't' ? '°' : ' m') : ''}</text>`;
    for (const q of tab === 't' ? [1950, 2000, 2100, 2200, 2300] : [2050, 2100, 2150, 2200, 2250, 2300]) g += `<text x="${x(q)}" y="${HT - 5}" text-anchor="${q === 2300 ? 'end' : 'middle'}">${q}</text>`;
    if (tab === 't') {
      g += `<rect x="${L}" width="${W - L - R}" y="${y(2)}" height="${y(1.5) - y(2)}" class="paris"/><text x="${L + 4}" y="${y(2) - 4}">Paris goals</text>`;
      g += `<rect x="${x(Y0)}" width="${x(Y1) - x(Y0)}" y="${T}" height="${HT - T - B}" class="ahead"/><text x="${x(Y0) + 5}" y="${T + 10}">projected</text><text x="${x(Y0) - 5}" y="${T + 10}" text-anchor="end">measured</text>`;
      let d = '', e = ''; for (let q = FROM; q <= last; q++) { d += `${d ? 'L' : 'M'}${x(q).toFixed(1)} ${y(seen.t[q - seen.from]).toFixed(1)}`; e += `${e ? 'L' : 'M'}${x(q).toFixed(1)} ${y(ten(q)).toFixed(1)}`; } g += `<path d="${d}" class="yearly"/><path d="${e}" class="ten"/>`;
    }
    let up = '', dn = ''; for (let q = Y0; q <= Y1; q += 5) { up += `${up ? 'L' : 'M'}${x(q).toFixed(1)} ${y(hi(q)).toFixed(1)}`; dn = `L${x(q).toFixed(1)} ${y(lo(q)).toFixed(1)}` + dn; } up += `L${x(Y1).toFixed(1)} ${y(hi(Y1)).toFixed(1)}`; dn = `L${x(Y1).toFixed(1)} ${y(lo(Y1)).toFixed(1)}` + dn;
    g += `<path d="${up}${dn}Z" class="span"/>`;
    for (const k of ORDER) if (k !== p) g += `<path d="${line(q => val(k, q))}" class="other${k === hover ? ' lit' : ''}"/>`;
    g += `<path d="${line(q => val(p, q))}" class="mine"/>`;
    if (tab === 't') { let c = null; for (let q = Y0; q <= Y1; q++) if (val(p, q) >= 2) { c = q; break; } if (c) g += `<circle cx="${x(c)}" cy="${y(2)}" r="4" class="cross"/><text x="${x(c) + 7}" y="${y(2) + 14}" class="ink">2 °C in ${c}</text>`; }
    g += `<g id="fMark"><line y1="${T}" y2="${HT - B}" class="mark"/><circle r="4.5" class="dot"/></g>`; sv.innerHTML = g; sv.setAttribute('class', tab === 't' ? 'warm' : 'rise'); mark();
    const top = val(p, Y1, 2); $('fNote').textContent = (tab === 't' ? 'Green band: the Paris goals, 1.5 to 2 °C. Shaded: the middle two thirds of 600 climate model runs.' : `Shaded: the range over all sea level emulators, from the lowest 17th to the highest 83rd percentile.${top > b ? ` In ${Y1} it reaches ${top.toFixed(0)} m, beyond this chart.` : ''}`) + ' Grey: the other pathways. Drag in the chart to move through time.';
  }
  function mark() { const m = $('fMark'); if (!m) return; const q = Math.max(year, Y0); m.setAttribute('transform', `translate(${x(q).toFixed(1)} 0)`); m.lastChild.setAttribute('cy', y(val(P.path, q)).toFixed(1)); }
  function list() {
    const u = tab === 't' ? 1 : 2, s = v => sg(v, u);
    $('fList').className = tab === 't' ? 'three' : ''; $('fList').innerHTML = `<div class="f-head"><span></span>${tab === 't' ? '<span>peak</span>' : ''}<span>2100</span><span>${Y1}</span></div>` + ORDER.map(k => `<button type="button" role="radio" aria-checked="${k === P.path}" data-k="${k}"><i></i><span>${FU.paths[k].name}</span>${tab === 't' ? `<b>${s(peak(k).m)}</b>` : ''}<b>${s(val(k, 2100))}</b><b>${s(val(k, Y1))}</b></button>`).join('');
    $('fList').querySelectorAll('button').forEach(b => { b.onclick = () => { P.setPath(b.dataset.k); all(); $('fList').querySelector(`[data-k=${b.dataset.k}]`).focus({ preventScroll: true }); }; b.onpointerenter = () => { hover = b.dataset.k; chart(); }; b.onpointerleave = () => { hover = null; chart(); }; });
  }
  function read() {                                                   // the numbers of this year
    const q = Math.max(year, Y0 + 1), p = P.path, m = (k, i) => sg(seaSince(q, i, p, k), 2);
    $('fRead').innerHTML = `<h3>${q}, ${FU.paths[p].name} pathway</h3><p>Warming <b>${sg(futAt('t', q), 1)} °C</b> (${sg(futAt('t', q, 1), 1)} to ${sg(futAt('t', q, 2), 1)}). ${peakText(p)}</p><p>Sea level <b>${m('sea')} m</b> since today (${Math.max(seaSince(q, 1), 0).toFixed(1)} to ${seaSince(q, 2).toFixed(1)})</p><dl><dt>Antarctica<small>models: ${antarctica(q)}</small></dt><dd>${m('ais')}</dd><dt>Greenland</dt><dd>${m('gis')}</dd><dt>Mountain glaciers</dt><dd>${m('gl')}</dd><dt>Warmer, larger ocean</dt><dd>${m('th')}</dd><dt>Water from the land</dt><dd>${m('lw')}</dd></dl><p class="fine">Middle estimates each, so the parts do not add up exactly.</p>${seaSince(q, 2, p, 'ais') > 3 ? '<p class="fine">The highest values for Antarctica come from one ice model, in which tall ice cliffs collapse. Whether they would is disputed.</p>' : ''}`;
  }
  const peak = p => { let m = -9, at = Y0, over = 0; for (let q = Y0; q <= Y1; q++) { const v = futAt('t', q, 0, p); if (v > m) { m = v; at = q; } if (v > 2) over++; } return { m, at, over }; };
  const peakText = p => { const { m, at, over } = peak(p), r5 = v => Math.round(v / 5) * 5; return at >= Y1 - 5 ? `Still warming in ${Y1}.` : `Peaks at <b>${sg(m, 1)} °C</b> around ${r5(at)}, ${over ? `with about ${r5(over)} years above 2 °C` : 'staying below 2 °C'}, in the middle estimate.`; };
  const all = () => { chart(); list(); read(); };
  $('fTabs').querySelectorAll('button').forEach((b, i) => { b.onclick = () => { tab = i ? 's' : 't'; $('fTabs').querySelectorAll('button').forEach((c, j) => c.setAttribute('aria-pressed', String(i === j))); all(); }; });
  { let on = false; const at = e => { const r = sv.getBoundingClientRect(), u = (e.clientX - r.left) / r.width * W; P.go(Math.min(Math.max(Math.round(x0() + (u - L) / (W - L - R) * (Y1 - x0())), Y0 + 1), Y1)); };
    sv.addEventListener('pointerdown', e => { on = true; try { sv.setPointerCapture(e.pointerId); } catch (_) { /* gone */ } at(e); }); sv.addEventListener('pointermove', e => { if (on) at(e); }); for (const t of ['pointerup', 'pointercancel']) sv.addEventListener(t, () => { on = false; }); }
  all(); let was = P.path;
  return { now, antarctica, draw(ka) { const q = P.yearOf(ka); if (ka >= 0 && year === Y0) return; year = ka < 0 ? q : Y0; if ($('future').hidden) return; if (was !== P.path) { was = P.path; all(); } else { mark(); read(); } }, open() { all(); } };
}
