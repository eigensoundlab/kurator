// The HDR view (E in the viewer) for OpenEXR and Radiance HDR: the float data itself, tone-mapped in
// the browser with the exposure you choose (in stops), false colour by stops around middle grey,
// values under the mouse, and 2:1 panoramas (HDRIs) to look around in. EXR passes keep their own
// display: depth and data from lowest to highest, vectors around grey.

import { el, prefs, setKids } from './util.js';

const VS = `#version 300 es
in vec2 p; out vec2 uv;
void main() { uv = vec2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5); gl_Position = vec4(p, 0.0, 1.0); }`;

const FS = `#version 300 es
precision highp float;
uniform sampler2D tex; uniform float expo; uniform int tone, fc, kind, pano;
uniform float lo, hi, vmax, yaw, pitch, fov; uniform vec2 res;
in vec2 uv; out vec4 o;
const float PI = 3.14159265;
vec3 srgb(vec3 c) { c = clamp(c, 0.0, 1.0); return mix(12.92 * c, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c)); }
vec3 aces(vec3 x) { return clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0); }
vec3 falsecol(float s) {          // stops from middle grey: -6 .. +6
  vec3 k[7] = vec3[7](vec3(0.15, 0.0, 0.35), vec3(0.0, 0.25, 1.0), vec3(0.0, 0.8, 0.9), vec3(0.5, 0.5, 0.5),
                      vec3(0.2, 0.85, 0.2), vec3(1.0, 0.85, 0.0), vec3(1.0, 0.15, 0.1));
  float t = clamp((s + 6.0) / 2.0, 0.0, 5.999);
  int i = int(floor(t));
  vec3 c = mix(k[i], k[i + 1], fract(t));
  return s > 6.0 ? vec3(1.0) : (s < -6.0 ? vec3(0.0) : c);
}
void main() {
  vec2 t = uv;
  if (pano == 1) {
    vec2 q = (gl_FragCoord.xy / res) * 2.0 - 1.0;
    q.x *= res.x / res.y;
    float f = tan(fov * 0.5);
    vec3 d = normalize(vec3(q.x * f, q.y * f, -1.0));
    float cp = cos(pitch), sp = sin(pitch);
    d = vec3(d.x, d.y * cp + d.z * sp, -d.y * sp + d.z * cp);
    float cy = cos(yaw), sy = sin(yaw);
    d = vec3(d.x * cy - d.z * sy, d.y, d.x * sy + d.z * cy);
    t = vec2(atan(d.x, -d.z) / (2.0 * PI) + 0.5, 0.5 - asin(clamp(d.y, -1.0, 1.0)) / PI);
  }
  vec3 v = texture(tex, t).rgb;
  vec3 c;
  if (kind == 0) {
    v *= exp2(expo);
    float L = dot(v, vec3(0.2126, 0.7152, 0.0722));
    if (fc == 1) c = falsecol(log2(max(L, 1e-9) / 0.18));
    else if (tone == 0) c = srgb(aces(max(v, 0.0) * 0.6));
    else if (tone == 1) c = pow(max(v, 0.0) / (1.0 + max(v, 0.0)), vec3(1.0 / 2.2));
    else c = srgb(v);
  } else if (kind == 1) {
    c = vec3(clamp((v.r - lo) / (hi - lo), 0.0, 1.0));
    if (fc == 1) c = falsecol(mix(-6.0, 6.0, c.r));
  } else {
    c = clamp(0.5 + 0.5 * v / vmax, 0.0, 1.0);
  }
  o = vec4(c, 1.0);
}`;

function half(h) {               // IEEE half -> number
  const s = h & 0x8000 ? -1 : 1, e = (h >> 10) & 31, m = h & 1023;
  if (e === 0) return s * m * 2 ** -24;
  if (e === 31) return m ? NaN : s * Infinity;
  return s * (1 + m / 1024) * 2 ** (e - 15);
}
const fmt = (v) => (Math.abs(v) >= 1000 || (Math.abs(v) < 0.001 && v !== 0) ? v.toExponential(2) : v.toPrecision(4).replace(/\.?0+$/, ''));
const TONES = [['ACES (filmic)', 0], ['Reinhard (as the thumbnails)', 1], ['None (clipped)', 2]];

export class HdrView {
  constructor(stage, viewer) {
    this.viewer = viewer;
    this.canvas = el('canvas', { class: 'hdrview' });
    stage.append(this.canvas);
    this.gl = this.canvas.getContext('webgl2', { premultipliedAlpha: false, antialias: false });
    this.ev = prefs.get('hdr.ev', 0);
    this.tone = prefs.get('hdr.tone', 0);
    this.fc = false;
    this.pano = false;
    this.yaw = 0; this.pitch = 0; this.fov = 80 * Math.PI / 180;
    this.readout = el('div', { class: 'ink-readout hdr-readout' });
    this.onChange = () => {};
    this.canvas.addEventListener('pointermove', (e) => this.hover(e));
    this.canvas.addEventListener('pointerleave', () => { this.readout.textContent = ''; });
    this.canvas.addEventListener('pointerdown', (e) => this.drag(e));
    this.canvas.addEventListener('wheel', (e) => {
      if (!this.pano) return;
      e.preventDefault(); e.stopPropagation();
      this.fov = Math.min(2.4, Math.max(0.3, this.fov * Math.exp(e.deltaY * 0.001)));
      this.render();
    }, { passive: false });
    if (this.gl) this.setup();
    addEventListener('resize', () => { if (this.pano && this.on) { this.size(); this.render(); } });
  }

  get ok() { return !!this.gl; }

  setup() {
    const gl = this.gl;
    const sh = (type, src) => {
      const s = gl.createShader(type);
      gl.shaderSource(s, src); gl.compileShader(s);
      if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s));
      return s;
    };
    const p = gl.createProgram();
    gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FS));
    gl.linkProgram(p);
    if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
    this.prog = p;
    gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 1, -1, -1, 1, 1, 1]), gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(p, 'p');
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, 2, gl.FLOAT, false, 0, 0);
    this.tex = gl.createTexture();
    this.u = {};
    for (const n of ['expo', 'tone', 'fc', 'kind', 'pano', 'lo', 'hi', 'vmax', 'yaw', 'pitch', 'fov', 'res']) this.u[n] = gl.getUniformLocation(p, n);
  }

  async load(id, page = 0) {
    this.clear();
    const token = (this.token = (this.token || 0) + 1);
    const side = Math.min(8192, Math.max(1024, Math.ceil(Math.max(innerWidth, innerHeight) * (devicePixelRatio || 1) / 256) * 256));
    const r = await fetch(`/api/items/${id}/hdr?page=${page}&s=${side}`);
    if (!r.ok) {
      let msg = r.statusText;
      try { msg = (await r.json()).detail || msg; } catch { /* binary */ }
      throw new Error(msg);
    }
    const buf = await r.arrayBuffer();
    if (token !== this.token) return;
    const dv = new DataView(buf);
    if (dv.getUint32(0, true) !== 0x5244484b) throw new Error('bad HDR data');   // 'KHDR'
    const hl = dv.getUint32(4, true);
    const head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 8, hl)));
    this.head = head;
    this.px = new Uint16Array(buf, 8 + hl, head.width * head.height * 3);
    this.id = id; this.page = page;
    if (!head.panorama) this.setPano(false, true);
    const gl = this.gl;
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.pixelStorei(gl.UNPACK_ALIGNMENT, 2);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB16F, head.width, head.height, 0, gl.RGB, gl.HALF_FLOAT, this.px);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, this.viewer.pixel ? gl.NEAREST : gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, head.panorama ? gl.REPEAT : gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    if (this.viewer.wantPano) {                 // "Look around" in the side panel
      this.viewer.wantPano = false;
      if (head.panorama) { this.pano = true; this.viewer.root.classList.add('hdr-pano'); }
    }
    this.size();
    this.render();
    this.onChange();
  }

  clear() { this.token = (this.token || 0) + 1; this.head = null; this.px = null; this.id = null; }

  set on(v) { this._on = v; this.canvas.classList.toggle('on', !!v); if (v) this.render(); }
  get on() { return !!this._on; }

  /** The canvas: the picture's own pixels (following the viewer's zoom), or the whole stage for a panorama. */
  size() {
    const h = this.head;
    if (!h) return;
    this.canvas.classList.toggle('pano', this.pano);
    if (this.pano) {
      const r = this.canvas.parentElement.getBoundingClientRect(), d = devicePixelRatio || 1;
      this.canvas.width = Math.round(r.width * d); this.canvas.height = Math.round(r.height * d);
      Object.assign(this.canvas.style, { width: '', height: '', transform: '' });
    } else {
      this.canvas.width = h.width; this.canvas.height = h.height;
      this.viewer.apply();
    }
  }

  autoExposure() {
    const k = this.head?.stats?.key;
    if (!k) return 0;
    return Math.round(Math.log2(0.18 / k) * 10) / 10;
  }

  render() {
    const h = this.head, gl = this.gl;
    if (!h || !this.on || !gl) return;
    gl.viewport(0, 0, this.canvas.width, this.canvas.height);
    gl.useProgram(this.prog);
    const st = h.stats || {};
    const kind = h.kind === 'colour' || h.kind === 'luminance' ? 0 : h.kind === 'vector' ? 2 : 1;
    const u = this.u;
    gl.uniform1f(u.expo, this.ev); gl.uniform1i(u.tone, this.tone); gl.uniform1i(u.fc, this.fc ? 1 : 0);
    gl.uniform1i(u.kind, kind); gl.uniform1i(u.pano, this.pano ? 1 : 0);
    gl.uniform1f(u.lo, st.lo ?? 0); gl.uniform1f(u.hi, st.hi ?? 1); gl.uniform1f(u.vmax, st.max || 1);
    gl.uniform1f(u.yaw, this.yaw); gl.uniform1f(u.pitch, this.pitch); gl.uniform1f(u.fov, this.fov);
    gl.uniform2f(u.res, this.canvas.width, this.canvas.height);
    gl.bindTexture(gl.TEXTURE_2D, this.tex);
    gl.drawArrays(gl.TRIANGLE_STRIP, 0, 4);
  }

  setPano(on, quiet = false) {
    this.pano = !!on && !!this.head?.panorama;
    this.viewer.root.classList.toggle('hdr-pano', this.pano);
    if (!quiet) { this.size(); this.render(); this.onChange(); }
  }

  drag(e) {
    if (!this.pano) return;
    e.preventDefault(); e.stopPropagation();
    const x0 = e.clientX, y0 = e.clientY, yaw0 = this.yaw, pitch0 = this.pitch;
    const per = this.fov / this.canvas.getBoundingClientRect().height;
    const move = (ev) => {
      this.yaw = yaw0 - (ev.clientX - x0) * per;
      this.pitch = Math.max(-1.55, Math.min(1.55, pitch0 + (ev.clientY - y0) * per));
      this.render();
      this.hover(ev);
    };
    const up = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', up); };
    addEventListener('pointermove', move);
    addEventListener('pointerup', up);
  }

  /** The texel under the mouse. */
  at(e) {
    const h = this.head;
    const r = this.canvas.getBoundingClientRect();
    if (!this.pano) {
      return [Math.floor(((e.clientX - r.left) / r.width) * h.width), Math.floor(((e.clientY - r.top) / r.height) * h.height)];
    }
    let qx = ((e.clientX - r.left) / r.width) * 2 - 1, qy = 1 - ((e.clientY - r.top) / r.height) * 2;
    qx *= r.width / r.height;
    const f = Math.tan(this.fov / 2);
    let d = [qx * f, qy * f, -1];
    const n = Math.hypot(...d); d = d.map((v) => v / n);
    const cp = Math.cos(this.pitch), sp = Math.sin(this.pitch);
    d = [d[0], d[1] * cp + d[2] * sp, -d[1] * sp + d[2] * cp];
    const cy = Math.cos(this.yaw), sy = Math.sin(this.yaw);
    d = [d[0] * cy - d[2] * sy, d[1], d[0] * sy + d[2] * cy];
    const u = Math.atan2(d[0], -d[2]) / (2 * Math.PI) + 0.5, v = 0.5 - Math.asin(Math.max(-1, Math.min(1, d[1]))) / Math.PI;
    return [Math.min(h.width - 1, Math.floor(u * h.width)), Math.min(h.height - 1, Math.floor(v * h.height)), d];
  }

  hover(e) {
    const h = this.head;
    if (!h) return;
    const [x, y, d] = this.at(e);
    if (x < 0 || y < 0 || x >= h.width || y >= h.height) { this.readout.textContent = ''; return; }
    const j = (y * h.width + x) * 3, p = this.px;
    const r = half(p[j]), g = half(p[j + 1]), b = half(p[j + 2]);
    let text;
    if (h.kind === 'colour' || h.kind === 'luminance') {
      const L = 0.2126 * r + 0.7152 * g + 0.0722 * b;
      const stops = L > 0 ? Math.log2(L * 2 ** this.ev / 0.18) : -Infinity;
      text = `R ${fmt(r)}  G ${fmt(g)}  B ${fmt(b)}  ·  L ${fmt(L)}  ·  ${Number.isFinite(stops) ? `${stops >= 0 ? '+' : ''}${stops.toFixed(1)} stops` : 'black'}`;
    } else if (h.kind === 'vector') text = h.channels.map((c, k) => `${c.split('.').pop()} ${fmt([r, g, b][k])}`).join('  ');
    else text = `${h.label} ${fmt(r)}`;
    if (d) text += `  ·  ${Math.round(Math.asin(d[1]) * 180 / Math.PI)}° up, ${Math.round(Math.atan2(d[0], -d[2]) * 180 / Math.PI)}° around`;
    this.readout.textContent = text;
  }

  controls() {
    const box = el('div', { class: 'mv-controls hdr-controls' });
    const paint = () => {
      const h = this.head;
      if (!h) { setKids(box, el('div', { class: 'mv-hint', text: 'Reading the float values…' })); return; }
      const st = h.stats || {};
      const colour = h.kind === 'colour' || h.kind === 'luminance';
      const ev = el('input', { type: 'range', min: '-12', max: '12', step: '0.1', value: String(this.ev), disabled: !colour });
      const evLbl = el('span', { text: `${this.ev >= 0 ? '+' : ''}${this.ev.toFixed(1)} EV` });
      ev.oninput = () => { this.ev = +ev.value; evLbl.textContent = `${this.ev >= 0 ? '+' : ''}${this.ev.toFixed(1)} EV`; prefs.set('hdr.ev', this.ev); this.render(); };
      const tone = el('select', { disabled: !colour }, TONES.map(([t, v]) => el('option', { value: String(v), text: t })));
      tone.value = String(this.tone);
      tone.onchange = () => { this.tone = +tone.value; prefs.set('hdr.tone', this.tone); this.render(); };
      const fc = el('input', { type: 'checkbox' });
      fc.checked = this.fc;
      fc.onchange = () => { this.fc = fc.checked; this.render(); paint(); };
      const facts = colour
        ? [st.stops != null ? `${st.stops} stops` : null, st.brightest != null ? `brightest ${fmt(st.brightest)}` : null, st.negative ? 'negative values' : null]
        : h.kind === 'vector' ? [`±${fmt(st.max)}`] : [`${fmt(st.min)} – ${fmt(st.max)}`, `shown ${fmt(st.lo)} – ${fmt(st.hi)}`];
      setKids(box,
        el('div', { class: 'mv-hint', text: `${h.label} · ${h.full[0]}×${h.full[1]}${h.width !== h.full[0] ? ` (shown ${h.width}×${h.height})` : ''}` }),
        el('div', { class: 'mv-hint', text: facts.filter(Boolean).join(' · ') }),
        colour ? el('label', { class: 'lit-slider', title: 'Exposure in stops (E: HDR view on / off)' }, el('span', { text: 'Exposure' }), ev) : null,
        colour ? el('div', { class: 'mv-hint' }, evLbl, ' ',
          el('button', { class: 'lit-tab', type: 'button', text: 'Auto', title: 'Middle grey at the scene\'s average (log-average luminance)', onclick: () => { this.ev = this.autoExposure(); prefs.set('hdr.ev', this.ev); this.render(); paint(); } }),
          el('button', { class: 'lit-tab', type: 'button', text: '0', title: 'As stored', onclick: () => { this.ev = 0; prefs.set('hdr.ev', 0); this.render(); paint(); } })) : null,
        colour ? el('label', { class: 'lit-slider' }, el('span', { text: 'Tone' }), tone) : null,
        el('label', { class: 'chk', title: colour ? 'Each colour is a range of stops from middle grey (0.18 after exposure)' : 'Lowest to highest in colour bands' }, fc, 'False colour'),
        this.fc ? el('div', { class: 'hdr-legend' }, el('div', { class: 'hdr-ramp' }),
          el('div', { class: 'hdr-ticks' }, (colour ? ['−6', '−3', '0', '+3', '+6'] : ['low', '', '', '', 'high']).map((t) => el('span', { text: t })))) : null,
        h.panorama ? el('label', { class: 'chk', title: 'A 2:1 panorama: drag to look around, wheel to zoom' },
          (() => { const c = el('input', { type: 'checkbox' }); c.checked = this.pano; c.onchange = () => this.setPano(c.checked); return c; })(), 'Look around (panorama)') : null,
        this.readout);
    };
    this.onChange = paint;
    paint();
    return box;
  }
}
