// Print views in the viewer:
//   Output - every ink a file prints with, one plane each: the four process inks of a CMYK picture
//            (or of an RGB picture as the chosen CMYK proofing profile would separate it), spot
//            colour channels of Photoshop files and TIFFs, and Ghostscript's separations of PDF,
//            Illustrator, EPS and PostScript files with overprint as it prints. Views: Print (the
//            inks mixed, in print order, on paper or a garment - opaque inks cover, transparent
//            ones filter), Plates (one ink, as film or in its colour), Total ink with a limit,
//            Overprint (what overprinting changes), Gamut (proofing). Inks can be hidden,
//            recoloured, made opaque and reordered for screen printing, with a white underbase.
//   Boxes  - trim and bleed boxes of a PDF page drawn over the preview.

import { el, prefs, setKids } from './util.js';

const SUBSTRATES = { paper: ['Paper (white)', '#ffffff'], cream: ['Uncoated, warm', '#f4efe2'], kraft: ['Kraft / cardboard', '#b9895a'],
  white: ['White garment', '#f7f7f5'], black: ['Black garment', '#141414'], heather: ['Heather grey garment', '#9c9c9e'],
  navy: ['Navy garment', '#1d2540'], red: ['Red garment', '#a3121c'], custom: ['Custom…', null] };
const hex = (rgb) => `#${rgb.map((v) => Math.round(v).toString(16).padStart(2, '0')).join('')}`;
const rgbOf = (h) => [1, 3, 5].map((k) => parseInt(h.slice(k, k + 2), 16));
const LIN = new Float32Array(256).map((_, i) => { const c = i / 255; return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
const OUT = new Uint8ClampedArray(4096).map((_, i) => { const c = i / 4095; return 255 * (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055); });

export class OutputView {
  constructor(stage, viewer) {
    this.viewer = viewer;
    this.canvas = el('canvas', { class: 'inkview' });
    stage.append(this.canvas);
    this.g = this.canvas.getContext('2d');
    this.view = 'print';
    this.plate = 0;
    this.limit = prefs.get('ink.limit', 300);
    this.film = prefs.get('ink.film', false);
    this.substrate = prefs.get('ink.substrate', 'paper');
    this.custom = prefs.get('ink.custom', '#e9e4d8');
    this.underbase = prefs.get('ink.underbase', false);
    this.head = null;
    this.readout = el('div', { class: 'ink-readout' });
    this.canvas.addEventListener('pointermove', (e) => this.hover(e));
    this.canvas.addEventListener('pointerleave', () => { this.readout.textContent = ''; });
    this.onChange = () => {};
  }

  async load(id, page = 0) {
    this.clear();
    const token = (this.token = (this.token || 0) + 1);
    const r = await fetch(`/api/items/${id}/output?page=${page}`);
    if (!r.ok) {
      let msg = r.statusText;
      try { msg = (await r.json()).detail || msg; } catch { /* binary */ }
      throw new Error(msg);
    }
    const buf = await r.arrayBuffer();
    if (token !== this.token) return;
    const dv = new DataView(buf);
    if (dv.getUint32(0, true) !== 0x5045534b) throw new Error('bad ink data');   // 'KSEP'
    const hl = dv.getUint32(4, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
    const n = head.width * head.height;
    this.head = head;
    this.planes = head.inks.map((_, k) => new Uint8Array(buf, 8 + hl + k * n, n));
    this.gamut = head.gamut ? new Uint8Array(buf, 8 + hl + head.inks.length * n, n) : null;
    this.overprint = null;
    this.resetInks();
    this.canvas.width = head.width;
    this.canvas.height = head.height;
    this.id = id;
    this.page = page;
    if (this.view === 'gamut' && !this.gamut) this.view = 'print';
    if (this.view === 'overprint' && !head.overprint_check) this.view = 'print';
    if (this.view === 'overprint') this.loadOverprint();
    this.render();
    this.onChange();
  }

  /** The inks as the file has them; white first (an underbase prints first), varnish and die lines hidden. */
  resetInks() {
    const h = this.head;
    this.inks = h.inks.map((ink, k) => ({ ...ink, k, colour: [...ink.rgb], op: ink.opacity, visible: ink.kind !== 'technical' }));
    this.order = [...this.inks.filter((i) => i.kind === 'white'), ...this.inks.filter((i) => i.kind !== 'white')];
    this.plate = Math.min(this.plate, this.inks.length - 1);
  }

  clear() { this.token = (this.token || 0) + 1; this.head = null; this.planes = null; this.gamut = null; this.overprint = null; this.id = null; }

  set on(v) { this._on = v; this.canvas.classList.toggle('on', !!v); if (v) this.render(); }
  get on() { return !!this._on; }

  substrateRgb() { return rgbOf(this.substrate === 'custom' ? this.custom : SUBSTRATES[this.substrate]?.[1] || '#ffffff'); }

  async loadOverprint() {
    if (this.overprint || this.overprintLoading) return;
    const id = this.id, page = this.page, token = this.token;
    this.overprintLoading = true;
    this.onChange();
    try {
      const r = await fetch(`/api/items/${id}/output/overprint?page=${page}`);
      if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || r.statusText);
      const share = +(r.headers.get('X-Overprint-Share') || 0);
      const img = await createImageBitmap(await r.blob());
      if (token !== this.token) return;
      const t = new OffscreenCanvas(this.head.width, this.head.height).getContext('2d');
      t.drawImage(img, 0, 0, this.head.width, this.head.height);
      const px = t.getImageData(0, 0, this.head.width, this.head.height).data;
      const m = new Uint8Array(this.head.width * this.head.height);
      for (let i = 0; i < m.length; i++) m[i] = px[i * 4] > 127 ? 1 : 0;
      this.overprint = { mask: m, share };
    } catch (e) {
      if (token === this.token) this.overprint = { error: e.message };
    } finally {
      this.overprintLoading = false;
    }
    this.render();
    this.onChange();
  }

  /** The visible inks mixed in print order on the substrate (linear light): each covers what is under
   * it by its amount - as a filter (opacity 0, like process inks) or covering it (opacity 1). */
  mix(o) {
    const n = this.head.width * this.head.height;
    const sub = this.substrateRgb().map((v) => LIN[v]);
    const use = this.order.filter((i) => i.visible).map((i) => ({ p: this.planes[i.k], c: i.colour.map((v) => LIN[v]), o: i.op, white: i.kind === 'white' }));
    const under = this.underbase && !this.inks.some((i) => i.kind === 'white' && i.visible) ? use.filter((u) => !u.white).map((u) => u.p) : null;
    for (let i = 0, j = 0; i < n; i++, j += 4) {
      let r = sub[0], g = sub[1], b = sub[2];
      if (under) {
        let a = 0;
        for (const p of under) if (p[i] > a) a = p[i];
        if (a) { const t = (a / 255) * 0.85; r += (1 - r) * t; g += (1 - g) * t; b += (1 - b) * t; }
      }
      for (const u of use) {
        const v = u.p[i];
        if (!v) continue;
        const a = v / 255, k = 1 - a, f = a * (1 - u.o), c = u.c, s = a * u.o;
        r = r * k + f * r * c[0] + s * c[0];
        g = g * k + f * g * c[1] + s * c[1];
        b = b * k + f * b * c[2] + s * c[2];
      }
      o[j] = OUT[(r * 4095) | 0]; o[j + 1] = OUT[(g * 4095) | 0]; o[j + 2] = OUT[(b * 4095) | 0]; o[j + 3] = 255;
    }
  }

  render() {
    const h = this.head;
    if (!h || !this.on) return;
    const W = h.width, H = h.height, n = W * H, g = this.g;
    const img = g.createImageData(W, H), o = img.data;
    if (this.view === 'plate') {
      const ink = this.inks[this.plate], p = this.planes[ink.k], c = ink.colour;
      for (let i = 0, j = 0; i < n; i++, j += 4) {
        const a = p[i] / 255;
        if (this.film) { const v = 255 - p[i]; o[j] = v; o[j + 1] = v; o[j + 2] = v; }
        else { o[j] = 255 - (255 - c[0]) * a; o[j + 1] = 255 - (255 - c[1]) * a; o[j + 2] = 255 - (255 - c[2]) * a; }
        o[j + 3] = 255;
      }
    } else if (this.view === 'total') {
      const use = this.inks.filter((i) => i.visible && i.kind !== 'technical').map((i) => this.planes[i.k]);
      const lim = (this.limit / 100) * 255;
      for (let i = 0, j = 0; i < n; i++, j += 4) {
        let t = 0;
        for (const p of use) t += p[i];
        if (t > lim) { o[j] = 255; o[j + 1] = 40; o[j + 2] = 40; } else { const v = 255 - Math.min(255, t / 4); o[j] = v; o[j + 1] = v; o[j + 2] = v; }
        o[j + 3] = 255;
      }
    } else {
      this.mix(o);
      const mark = this.view === 'gamut' ? this.gamut : this.view === 'overprint' ? this.overprint?.mask : null;
      if (mark) {
        const tint = this.view === 'gamut' ? [0, 255, 120] : [255, 40, 220];
        for (let i = 0, j = 0; i < n; i++, j += 4) {
          if (mark[i]) { o[j] = tint[0]; o[j + 1] = tint[1]; o[j + 2] = tint[2]; }
          else { const v = (o[j] + o[j + 1] + o[j + 2]) / 3 * 0.55 + 70; o[j] = v; o[j + 1] = v; o[j + 2] = v; }
        }
      }
    }
    g.putImageData(img, 0, 0);
  }

  hover(e) {
    const h = this.head;
    if (!h) return;
    const r = this.canvas.getBoundingClientRect();
    const x = Math.floor(((e.clientX - r.left) / r.width) * h.width), y = Math.floor(((e.clientY - r.top) / r.height) * h.height);
    if (x < 0 || y < 0 || x >= h.width || y >= h.height) { this.readout.textContent = ''; return; }
    const i = y * h.width + x;
    let t = 0;
    const parts = [];
    for (const ink of this.inks) {
      const v = Math.round((this.planes[ink.k][i] / 255) * 100);
      if (ink.visible && ink.kind !== 'technical') t += v;
      if (v || ink.kind === 'process') parts.push(`${ink.kind === 'process' ? ink.name[0] : ink.name} ${v}`);
    }
    this.readout.textContent = `${parts.join('  ')}  ·  total ${t} %` + (this.gamut?.[i] ? '  ·  out of gamut' : '')
      + (this.overprint?.mask?.[i] ? '  ·  overprint' : '');
    this.readout.classList.toggle('over', t > this.limit);
  }

  set(changes) {
    Object.assign(this, changes);
    for (const k of ['limit', 'film', 'substrate', 'custom', 'underbase']) if (k in changes) prefs.set(`ink.${k}`, this[k]);
    if (changes.view === 'overprint') this.loadOverprint();
    this.render();
    this.onChange();
  }

  controls() {
    const box = el('div', { class: 'mv-controls ink-controls' });
    const paint = () => {
      const h = this.head;
      if (!h) { setKids(box, el('div', { class: 'mv-hint', text: 'Reading the inks…' })); return; }
      const tab = (key, label, title) => el('button', { class: 'lit-tab' + (this.view === key ? ' on' : ''), type: 'button', text: label, title,
        onclick: () => this.set({ view: key }) });
      const spots = this.inks.filter((i) => i.kind !== 'process').length, proc = this.inks.length - spots;
      const what = [proc ? `${proc} process ink${proc > 1 ? 's' : ''}` : '', spots ? `${spots} spot colour${spots > 1 ? 's' : ''}` : ''].filter(Boolean).join(' + ');
      const rows = this.order.map((ink, pos) => {
        const vis = el('input', { type: 'checkbox', title: 'Print this ink' });
        vis.checked = ink.visible;
        vis.onchange = () => { ink.visible = vis.checked; this.render(); };
        const col = el('input', { type: 'color', value: hex(ink.colour), title: ink.guessed ? 'Colour not found in the file: set it here' : 'The ink\'s colour' });
        col.oninput = () => { ink.colour = rgbOf(col.value); this.render(); };
        const op = el('input', { type: 'range', min: '0', max: '100', value: String(Math.round(ink.op * 100)),
          title: 'Opacity: 0 filters what is under it (process inks), 100 covers it (opaque screen-print inks)' });
        op.oninput = () => { ink.op = +op.value / 100; this.render(); };
        const move = (d) => { const o = this.order, q = pos + d; if (q < 0 || q >= o.length) return; [o[pos], o[q]] = [o[q], o[pos]]; this.render(); paint(); };
        return el('div', { class: 'ink-row' + (this.view === 'plate' && this.plate === ink.k ? ' on' : '') + (ink.empty ? ' empty' : '') },
          vis, col,
          el('button', { class: 'ink-name', type: 'button', text: ink.name, title: `${ink.name}${ink.kind === 'white' ? ' (white: printed first)' : ink.kind === 'technical' ? ' (varnish or die line: not printed in the preview)' : ''}${ink.empty ? ' - no ink on this page' : ''} - click: its plate`,
            onclick: () => this.set({ view: 'plate', plate: ink.k }) }),
          el('span', { class: 'ink-cov', text: `${Math.round(ink.coverage * 100)} %`, title: 'Average coverage' }),
          op,
          el('span', { class: 'ink-move' }, el('button', { type: 'button', text: '▲', title: 'Print earlier', onclick: () => move(-1) }),
            el('button', { type: 'button', text: '▼', title: 'Print later', onclick: () => move(1) })));
      });
      const sub = el('select', {}, Object.entries(SUBSTRATES).map(([k, [t]]) => el('option', { value: k, text: t })));
      sub.value = this.substrate;
      sub.onchange = () => this.set({ substrate: sub.value });
      const custom = this.substrate === 'custom' ? el('input', { type: 'color', value: this.custom, oninput: (e) => this.set({ custom: e.target.value }) }) : null;
      const ub = el('input', { type: 'checkbox' });
      ub.checked = this.underbase;
      ub.onchange = () => this.set({ underbase: ub.checked });
      const lim = el('input', { type: 'range', min: '180', max: '400', step: '5', value: String(this.limit) });
      lim.oninput = () => this.set({ limit: +lim.value });
      const film = el('input', { type: 'checkbox' });
      film.checked = this.film;
      film.onchange = () => this.set({ film: film.checked });
      const op = this.overprint;
      setKids(box,
        el('div', { class: 'mv-hint', text: `${what} · ${h.source === 'proof' ? `separated with ${h.profile || 'the proofing profile'}` : h.source === 'ghostscript' ? `separated by ${h.profile}` : h.profile || 'from the file'}` }),
        el('div', { class: 'lit-tabs' },
          tab('print', 'Print', 'The inks mixed in print order on the paper or garment'),
          tab('plate', 'Plates', 'One ink at a time - click an ink below'),
          tab('total', 'Total ink', 'Total area coverage; red: over the limit'),
          h.overprint_check ? tab('overprint', 'Overprint', 'Pink: where overprinting changes what prints (against every ink knocking out)') : null,
          this.gamut ? tab('gamut', 'Gamut', 'Green: colours the printer can\'t reach') : null),
        this.view === 'overprint' ? el('div', { class: 'mv-hint' + (op?.error ? ' err' : ''),
          text: this.overprintLoading ? 'Rendering again with overprint off…' : op?.error ? op.error : op ? (op.share ? `Overprint changes ${(op.share * 100).toFixed(op.share < 0.01 ? 2 : 1)} % of the page.` : 'Nothing on this page overprints.') : '' }) : null,
        this.view === 'plate' ? el('label', { class: 'chk', title: 'Black where the ink goes, as on the film or screen' }, film, 'As film (black = ink)') : null,
        this.view === 'total' ? el('label', { class: 'lit-slider', title: 'Typical limits: 300 % coated, 260–280 % uncoated, 240 % newsprint' }, el('span', { text: `Limit ${this.limit} %` }), lim) : null,
        el('div', { class: 'ink-list' }, rows),
        el('div', { class: 'mv-row' }, el('span', { class: 'muted small', text: 'On' }), sub, custom),
        el('label', { class: 'chk', title: 'White under the colours, made from them - for dark garments (when the file has no white of its own)' }, ub, 'White underbase'),
        el('div', { class: 'mv-row' }, el('button', { class: 'btn small', type: 'button', text: 'Reset inks', title: 'Colours, opacity, order and visibility as in the file',
          onclick: () => { this.resetInks(); this.render(); paint(); } })),
        this.readout);
    };
    this.onChange = paint;
    paint();
    return box;
  }
}

/** Trim and bleed boxes of a PDF page, as an overlay that follows the viewer's image. */
export class BoxOverlay {
  constructor(stage) {
    this.root = el('div', { class: 'pdfboxes' });
    stage.append(this.root);
  }

  show(rel) {
    const colours = { media: '#8890a0', bleed: '#ff5a5a', trim: '#3ddc84' };
    setKids(this.root, Object.entries(rel || {}).map(([k, [x, y, w, h]]) => el('div', {
      class: `pbox pbox-${k}`, title: `${k} box`,
      style: { left: `${x * 100}%`, top: `${y * 100}%`, width: `${w * 100}%`, height: `${h * 100}%`, borderColor: colours[k] || '#fff' } },
    el('span', { text: k }))));
  }

  set on(v) { this.root.classList.toggle('on', !!v); }
}
