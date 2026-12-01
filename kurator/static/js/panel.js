// Right-hand panel: preview + metadata of the focused item, and a summary of the selection.

import { hdriSection, passesSection } from './exrui.js';
import { inspectSection } from './inspectui.js';
import { isPsd, layersSection } from './psdui.js';
import { api, originalUrl, thumbUrl } from './api.js';
import { AUDIO, el, extOf, setKids, fmtBytes, fmtDate, fmtDuration, fmtNum, prefs, SOURCE_LABEL, VIEWABLE } from './util.js';
import { PH_PAPER, phCached, phDoc, phEnabled, phOnDoc, phOnSetting, phSummary } from './playhead.js';
import { openPhMarkersDialog } from './phmarkers.js';
import { openUnityDialog } from './unitydlg.js';
import { WaveView } from './waveview.js';

const MAX_PRE = 20000;

function pre(text) {
  const t = String(text);
  return el('pre', {}, t.length > MAX_PRE ? t.slice(0, MAX_PRE) + `\n… (${fmtNum(t.length - MAX_PRE)} more characters)` : t);
}

function kvTable(obj) {
  const rows = Object.entries(obj).map(([k, v]) =>
    el('tr', {}, el('th', { text: k }), el('td', { text: Array.isArray(v) ? v.join(', ') : String(v) })));
  return el('table', { class: 'kv' }, rows);
}

function section(title, body, open = false) {
  return el('details', { class: 'sec', open }, el('summary', { text: title }), body);
}

const WAVE_H = 300, WAVE_MIN = 90;   // the sound preview's normal and smallest height (CSS px)

export class Panel {
  constructor(root, app) {
    this.root = root;
    this.app = app;
    this.selBox = el('div', { class: 'p-selection' });
    this.preview = el('img', { class: 'p-preview', alt: '', draggable: 'false' });
    this.previewBox = el('div', { class: 'p-preview-box', title: 'Open viewer (Enter)', onclick: () => app.openViewer() }, this.preview);
    // sounds: drag the bottom edge to make the waveform taller or shorter (remembered)
    this.grip = el('div', { class: 'p-grip', title: 'Drag to make the waveform taller or shorter (double-click: back to normal)' });
    this.previewBox.append(this.grip);
    this.bindGrip();
    this.body = el('div', { class: 'p-body' });
    this.root.append(this.selBox, this.previewBox, this.body);
    this.ctrl = null;
    this.timer = 0;
    this.shownId = null;
    // Playhead section: refresh when an analysis of the shown sound arrives (e.g. from the waveform view)
    phOnDoc((e) => { if (this.phShown && e.detail.id === this.phShown.id) this.phShown.paint(e.detail.doc); });
    phOnSetting(() => { if (this.shownIndex != null && this.shownId != null) this.show(this.shownIndex); });
  }

  /** Called whenever focus changes; fetch is debounced so arrow-key browsing stays smooth. */
  show(i) {
    const it = this.app.items;
    clearTimeout(this.timer);
    if (!it || i < 0 || i >= it.ids.length) {
      this.shownId = null;
      this.preview.removeAttribute('src');
      this.previewBox.classList.add('empty');
      this.previewBox.classList.remove('sound');
      this.previewBox.style.height = '';
      if (this.wave?.root.isConnected) { this.wave.root.remove(); this.wave.id = null; }
      this.body.replaceChildren(el('div', { class: 'p-hint', text: 'Nothing focused. Click an image, or use the arrow keys.' }));
      return;
    }
    this.previewBox.classList.remove('empty');
    // sounds: an interactive waveform with a playhead instead of the picture
    const sound = AUDIO.has(extOf(it.n[i]));
    this.previewBox.classList.toggle('sound', sound);
    if (sound) this.setWaveHeight(prefs.get('panel.waveH', 0) || WAVE_H);
    else this.previewBox.style.height = '';
    if (sound) {
      if (!this.wave) { this.wave = new WaveView(this.app, { bins: 1200 }); }
      if (!this.wave.root.isConnected) this.previewBox.append(this.wave.root);
      if (this.wave.id !== it.ids[i]) this.wave.load(it.ids[i], 0);
    } else if (this.wave?.root.isConnected) this.wave.root.remove();
    this.previewBox.classList.toggle('alpha', !!it.a[i]);
    const c = it.c[i];
    this.previewBox.style.backgroundColor = c >= 0 && !it.a[i] ? `#${c.toString(16).padStart(6, '0')}` : '';
    // The picture gets its final size right away, so swapping the 256 thumbnail for the 512 one
    // (or the scrollbar appearing) never makes it jump.
    this.sizePreview(it.w[i], it.h[i]);
    // Show the grid thumbnail instantly (already cached), then upgrade to 512.
    const small = thumbUrl(it, i, 256);
    if (this.preview.getAttribute('src') !== small) this.preview.src = small;
    const id = it.ids[i];
    this.timer = setTimeout(() => this.load(id, i), 90);
  }

  /** The sound preview's height (CSS px), kept between WAVE_MIN and most of the window. */
  setWaveHeight(h) {
    const max = Math.max(WAVE_MIN, Math.round(window.innerHeight * 0.8));
    h = Math.round(Math.min(max, Math.max(WAVE_MIN, h)));
    if (this.previewBox.style.height !== `${h}px`) this.previewBox.style.height = `${h}px`;
    return h;
  }

  bindGrip() {
    const g = this.grip;
    let drag = null;
    g.addEventListener('pointerdown', (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      e.stopPropagation();
      g.setPointerCapture(e.pointerId);
      drag = { y: e.clientY, h: this.previewBox.getBoundingClientRect().height };
      g.classList.add('drag');
    });
    g.addEventListener('pointermove', (e) => { if (drag) this.setWaveHeight(drag.h + e.clientY - drag.y); });
    const end = () => {
      if (!drag) return;
      drag = null;
      g.classList.remove('drag');
      prefs.set('panel.waveH', Math.round(this.previewBox.getBoundingClientRect().height));
    };
    g.addEventListener('pointerup', end);
    g.addEventListener('pointercancel', end);
    g.addEventListener('click', (e) => e.stopPropagation());
    g.addEventListener('dblclick', (e) => { e.stopPropagation(); prefs.set('panel.waveH', 0); this.setWaveHeight(WAVE_H); });
  }

  sizePreview(w, h) {
    const st = this.preview.style;
    const bw = (this.previewBox.clientWidth || 300) - 16, bh = (this.previewBox.clientHeight || 300) - 16;
    if (!(w > 0 && h > 0) || bw <= 0) { st.width = '100%'; st.height = '100%'; return; }
    const k = Math.min(bw / w, bh / h, 1);   // never larger than the original
    st.width = `${Math.max(1, Math.round(w * k))}px`;
    st.height = `${Math.max(1, Math.round(h * k))}px`;
  }

  async load(id, i) {
    if (this.ctrl) this.ctrl.abort();
    this.ctrl = new AbortController();
    const it = this.app.items;
    const big = new Image();
    big.onload = () => { if (this.shownId === id) this.preview.src = big.src; };
    // Animated files play in the panel (original file); others get the 512px preview.
    const animated = it.f?.[i] && VIEWABLE.has(extOf(it.n[i])) && it.v[i] !== 'e';
    big.src = animated ? originalUrl(it, i) : thumbUrl(it, i, 512);
    this.shownIndex = i;
    this.shownId = id;
    let d;
    try { d = await api.item(id, this.ctrl.signal); } catch (e) { if (e.name !== 'AbortError') this.body.replaceChildren(el('div', { class: 'p-hint', text: String(e.message) })); return; }
    if (this.shownId !== id) return;
    this.render(d);
  }

  render(d) {
    const [trust, why] = SOURCE_LABEL[d.date_source] || ['guess', d.date_source];
    const m = d.meta || {};
    const plat = navigator.userAgent;
    const revealLabel = /Windows/.test(plat) ? 'Show in Explorer' : /Mac/.test(plat) ? 'Show in Finder' : 'Open folder';
    this.tagBox = el('div', { class: 'p-tags' });
    this.detail = d;
    const parts = [
      el('div', { class: 'p-name', text: d.name }),
      el('div', { class: 'p-dir', title: d.dir, text: d.dir }),
      el('div', { class: 'p-actions' },
        el('button', { class: 'btn small', text: 'Open', title: 'Open in its application (O)', onclick: () => api.open(d.id).catch((e) => this.app.toast(e.message)) }),
        el('button', { class: 'btn small', text: revealLabel, onclick: () => api.reveal(d.id).catch((e) => this.app.toast(e.message)) }),
        el('button', { class: 'btn small', text: 'Copy path', onclick: () => navigator.clipboard?.writeText(d.path).then(() => this.app.toast('Path copied')) }),
        el('button', { class: 'btn small', text: 'Open folder here', title: 'Show this folder in the grid', onclick: () => this.app.openPath(d.dir) }),
        d.engine === 'Unity' && d.kind === 'image' ? el('button', { class: 'btn small', text: 'Unity import…', title: 'Sprite import settings (.meta) - with a selection: for all selected pictures',
          onclick: () => openUnityDialog(this.app, this.app.selected.size ? [...this.app.selected] : [d.id]) }) : null),
      m.audio ? this.player(d) : null,
      this.tagBox,
      el('table', { class: 'kv facts' },
        el('tr', {}, el('th', { text: 'Date' }), el('td', {}, fmtDate(d.date_ts), ' ',
          el('span', { class: `src src-${trust}`, title: why, text: trust === 'embedded' ? 'in file' : trust }))),
        m.audio
          ? el('tr', {}, el('th', { text: 'Length' }), el('td', { text: `${fmtDuration(m.duration)}${m.samplerate ? ` · ${(m.samplerate / 1000).toFixed(1)} kHz` : ''}${m.channels ? ` · ${m.channels === 1 ? 'mono' : m.channels === 2 ? 'stereo' : m.channels + ' ch'}` : ''}${m.bitdepth ? ` · ${m.bitdepth} bit` : ''}${m.bitrate && !m.bitdepth ? ` · ${Math.round(m.bitrate)} kbps` : ''}` }))
          : m.model?.triangles != null
            ? el('tr', {}, el('th', { text: 'Geometry' }), el('td', { text: `${fmtNum(m.model.triangles)} triangles · ${fmtNum(m.model.vertices)} vertices` }))
            : el('tr', {}, el('th', { text: 'Size' }), el('td', { text: d.width ? `${d.width} × ${d.height} px` : (m.canvas ? `${m.canvas} px` : '—') })),
        ...this.printRows(d, m),
        m.video_info?.duration ? el('tr', {}, el('th', { text: 'Length' }), el('td', { text: [fmtDuration(m.video_info.duration),
          m.video_info.fps ? `${m.video_info.fps} fps` : null, m.video_info.video_codec?.toUpperCase(),
          m.video_info.audio_codec ? `${m.video_info.audio_codec.toUpperCase()} audio` : 'no audio'].filter(Boolean).join(' · ') })) : null,
        m.preview_note ? el('tr', {}, el('th', { text: 'Preview' }), el('td', { class: 'muted', text: m.preview_note })) : null,
        m.model?.maps?.length ? el('tr', {}, el('th', { text: 'Textures', title: 'Maps the materials use. Red: not found next to the model.' }),
          el('td', { class: 'maps' }, el('div', { class: 'muted small', text: `${m.model.maps.length} map${m.model.maps.length === 1 ? '' : 's'}${m.model.missing_textures?.length ? ` · ${m.model.missing_textures.length} missing` : ''}${m.model.uv === false ? ' · no UVs' : ''}` }),
            m.model.maps.slice(0, 12).map((x) => el('div', { class: x.found ? '' : 'err', title: x.found ? (x.embedded ? 'inside the model file' : 'found') : 'not found next to the model' },
              el('span', { class: 'muted', text: `${x.role.replace('_', '/')}: ` }), x.name)))) : (m.mesh && m.model && m.model.textured === false ? el('tr', {}, el('th', { text: 'Textures' }), el('td', { class: 'muted', text: 'none assigned' })) : null),
        m.model?.dimensions?.length === 3 ? el('tr', {}, el('th', { text: 'Dimensions' }), el('td', { text: `${m.model.dimensions.join(' × ')}${m.model.unit ? ' ' + ({ millimeter: 'mm', centimeter: 'cm', meter: 'm', inch: 'in' }[m.model.unit] || m.model.unit) : ''}` })) : null,
        m.pages ? el('tr', {}, el('th', { text: 'Pages' }), el('td', { text: String(m.pages) })) : null,
        m.science ? el('tr', {}, el('th', { text: m.science.format, title: 'What the microscope / ImageJ wrote into the file' }), el('td', { text: [
          m.science.pixel_size ? `pixel ${m.science.pixel_size}` : null, m.science.z_step ? `z step ${m.science.z_step}` : null,
          m.science.interval ? `every ${m.science.interval}` : null,
          ...Object.entries(m.science.dims || { C: m.science.channels, Z: m.science.slices, T: m.science.frames })
            .filter(([, v]) => v > 1).map(([k, v]) => `${v} ${{ C: 'channels', Z: 'slices', T: 'time points' }[k]}`),
          m.science.channel_names?.filter(Boolean).join(', ') || null, m.science.objective, m.science.microscope, m.science.data].filter(Boolean).join(' · ') })) : null,
        m.geo ? el('tr', {}, el('th', { text: 'GeoTIFF', title: 'Map position written into the file' }), el('td', { text: [m.geo.crs,
          m.geo.pixel_size ? `pixel ${m.geo.pixel_size}` : null, m.geo.lat != null ? `centre ${m.geo.lat}, ${m.geo.lon}` : m.geo.centre ? `centre ${m.geo.centre.join(', ')}` : null].filter(Boolean).join(' · ') })) : null,
        m.display ? el('tr', {}, el('th', { text: 'Shown', title: 'How the data is shown - the file itself is not changed' }), el('td', { class: 'muted', text:
          m.display.contrast === 'auto' ? `with automatic contrast: ${m.display.range.join(' – ')} as black – white (data ${m.display.data.join(' – ')})`
            : m.display.contrast === 'empty' ? 'no valid values (all NaN)' : `${m.display.contrast}${m.display.data ? `, data ${m.display.data.join(' – ')}` : ''}` })) : null,
        m.level ? el('tr', {}, el('th', { text: 'Preview' }), el('td', { class: 'muted', text: `from the ${m.level.join('×')} copy stored inside (a pyramid) - fast for large files` })) : null,
        m.texture ? el('tr', {}, el('th', { text: 'Texture' }), el('td', { text: [m.texture, m.levels > 1 ? `${m.levels} mip levels` : null,
          m.channels && typeof m.channels === 'string' && m.format === 'KTX2' ? `${m.channels} channels` : null, m.cubemap ? 'cubemap' : null,
          m.layers ? `${m.layers} layers` : null, m.srgb ? 'sRGB' : null, m.alpha ? 'alpha' : null, m.hdr ? 'HDR' : null].filter(Boolean).join(' · ') })) : null,
        m.hdr && !m.texture ? el('tr', {}, el('th', { text: 'HDR', title: 'High dynamic range: shown tone-mapped' }), el('td', { text: [m.channels, m.compression ? `${m.compression} compression` : null,
          m.pixels ? `${m.pixels} float` : null, m.parts ? `${m.parts} parts` : null, m.brightest != null ? `brightest ${m.brightest}` : null, m.data, m.shown].filter(Boolean).join(' · ') })) : null,
        m.peak_dbfs != null ? el('tr', {}, el('th', { text: 'Level' }), el('td', { text: `peak ${m.peak_dbfs} dBFS · RMS ${m.rms_dbfs ?? '—'} dBFS` })) : null,
        m.lufs != null ? el('tr', {}, el('th', { text: 'Loudness', title: 'Integrated loudness, ITU-R BS.1770 / EBU R128' }),
          el('td', { text: `${m.lufs} LUFS${m.max_momentary_lufs != null ? ` · loudest moment ${m.max_momentary_lufs} LUFS` : ''}` })) : null,
        m.bpm || m.key ? el('tr', {}, el('th', { text: 'Music', title: 'Estimated from the sound - check before relying on it' }),
          el('td', { text: [m.bpm ? `${m.bpm} BPM` : null, m.key].filter(Boolean).join(' · ') + ' (estimated)' })) : null,
        m.ucs_catid ? el('tr', {}, el('th', { text: 'UCS' }), el('td', { text: m.ucs_catid, title: 'Universal Category System CatID from the file name' })) : null,
        (m.placeholder || m.preview) && !m.preview_note && !m.video ? el('tr', {}, el('th', { text: 'Preview' }), el('td', { class: 'muted', text: m.placeholder ? 'not available for this format - use Open' : m.preview === 'windows' ? 'from Windows (installed app)' : m.preview === 'rendered' ? 'rendered by Kurator - Enter for the 3D view' : 'stored in the file' })) : null,
        d.twins?.length ? el('tr', {}, el('th', { text: 'Also in', title: 'The same file (identical content) in other places' }),
          el('td', {}, d.twins.slice(0, 6).map((t) => el('div', {}, el('a', { href: '#', class: 'twin', title: t.path, text: t.path,
            onclick: (e) => { e.preventDefault(); this.app.openPath(t.path.replace(/[\\/][^\\/]*$/, '')); } }))),
          d.twins.length > 6 ? el('div', { class: 'muted small', text: `… ${d.twins.length - 6} more` }) : null)) : null,
        el('tr', {}, el('th', { text: 'File' }), el('td', { text: `${fmtBytes(d.size)} · ${(m.format || d.ext.slice(1)).toUpperCase()}${m.mode ? ' · ' + m.mode : ''}${m.frames ? ` · ${m.frames} frames` : ''}${m.compression && m.compression !== 'none' ? ` · ${m.compression}` : ''}${m.tiled ? ' · tiled' : ''}` })),
        d.checksum ? el('tr', {}, el('th', { text: 'SHA-256', title: 'Checksum recorded by Kurator (right-click → Checksums to verify it) - click to copy' }),
          el('td', { class: d.checksum.result === 'changed' || d.checksum.result === 'missing' ? 'err' : '',
            title: `${d.checksum.sha256}\nrecorded ${d.checksum.recorded}${d.checksum.verified ? `\nchecked ${d.checksum.verified}: ${d.checksum.result}` : ''}`,
            style: { cursor: 'copy' }, onclick: () => navigator.clipboard?.writeText(d.checksum.sha256).then(() => this.app.toast('SHA-256 copied')) },
          el('code', { text: `${d.checksum.sha256.slice(0, 16)}…` }),
          el('span', { class: 'muted small', text: d.checksum.result === 'changed' ? ' changed since it was recorded' : d.checksum.result === 'ok' ? ` · verified ${d.checksum.verified.slice(0, 10)}` : ` · ${d.checksum.recorded.slice(0, 10)}` }))) : null,
        m.palette?.length ? el('tr', {}, el('th', { text: 'Colours', title: 'Main colours - click one to copy its hex code' }),
          el('td', { class: 'palette' }, m.palette.map(([hex, share]) => el('span', { class: 'pal', title: `${hex} · ${Math.round(share * 100)} %`,
            style: { background: hex, flexGrow: String(Math.max(share, 0.04)) },
            onclick: () => navigator.clipboard?.writeText(hex).then(() => this.app.toast(`${hex} copied`)) })))) : null,
        d.alpha ? el('tr', {}, el('th', { text: 'Alpha' }), el('td', { text: 'transparent pixels' })) : null,
        d.status === 2 ? el('tr', {}, el('th', { text: 'Error' }), el('td', { class: 'err', text: d.error || 'cannot read' })) : null,
        d.status === 0 ? el('tr', {}, el('th', { text: 'Status' }), el('td', { text: 'waiting for indexing' })) : null),
    ];
    this.phShown = null;
    if (d.kind === 'audio' && phEnabled()) parts.push(this.phSection(d));
    parts.push(this.infoBox(d));
    if (isPsd(d.name) && d.status !== 0) parts.push(layersSection(this.app, d));
    if (/\.exr$/i.test(d.name) && m.passes > 1) parts.push(passesSection(this.app, d));
    if (m.hdri) parts.push(hdriSection(this.app, d));
    if (m.generation) {
      const g = m.generation;
      const body = el('div', {}, el('div', { class: 'p-tool', text: g.tool }));
      if (g.parameters) body.append(pre(g.parameters));
      if (g.description) body.append(pre(g.description));
      if (g.prompt) body.append(section('Prompt graph (JSON)', pre(JSON.stringify(g.prompt, null, 1))));
      if (g.workflow) body.append(section(`Workflow (${(g.workflow.nodes || []).length} nodes)`, pre(JSON.stringify(g.workflow, null, 1))));
      parts.push(section('Generation', body, true));
    }
    if (m.document) parts.push(section('Document', kvTable(m.document), true));
    if (m.video_info) {
      const vi = { ...m.video_info };
      for (const k of ['duration', 'width', 'height', 'fps', 'video_codec', 'audio_codec']) delete vi[k];
      if (vi.bitrate_kbps) { vi.bitrate = `${fmtNum(vi.bitrate_kbps)} kbps`; delete vi.bitrate_kbps; }
      if (vi.audio_rate) { vi.audio_rate = `${(vi.audio_rate / 1000).toFixed(1)} kHz`; }
      if (Object.keys(vi).length) parts.push(section('Video', kvTable(vi), true));
    }
    if (m.model) {
      const mm = { ...m.model };
      delete mm.triangles; delete mm.vertices; delete mm.dimensions; delete mm.unit;
      delete mm.maps; delete mm.textured; delete mm.missing_textures; delete mm.uv;   // shown in Textures above
      if (mm.compression) mm.compression = `${mm.compression} (compressed .blend)`;
      if (mm.backup) mm.backup = 'Blender backup file (.blend1)';
      if (Object.keys(mm).length) parts.push(section('3D model', kvTable(mm), true));
    }
    if (d.kind === 'model' && d.status === 1) parts.push(inspectSection(this.app, d));
    const info = {};
    for (const k of ['title', 'artist', 'album', 'albumartist', 'genre', 'composer', 'year', 'bpm', 'key', 'initial_key', 'comment', 'copyright', 'publisher', 'author', 'creator', 'producer', 'editor']) if (m[k]) info[k] = m[k];
    if (Object.keys(info).length) parts.push(section('Info', kvTable(info), true));
    if (m.bwf) parts.push(section('Broadcast WAV', kvTable(m.bwf), true));
    if (d.captions?.length) parts.push(section('Caption (AI)', el('div', {}, d.captions.map((c) => el('div', { class: 'caption' }, el('div', { text: c.text }), el('div', { class: 'muted small', text: c.model })))), true));
    if (m.ixml) parts.push(section('iXML', pre(m.ixml)));
    if (m.exif) parts.push(section(`EXIF (${Object.keys(m.exif).length})`, kvTable(m.exif)));
    if (m.text) {
      const t = { ...m.text };
      if (m.generation) { delete t.parameters; delete t.prompt; delete t.workflow; }
      if (Object.keys(t).length) parts.push(section('Text chunks', kvTable(t)));
    }
    if (m.xmp) parts.push(section('XMP', pre(m.xmp)));
    this.relInner = el('div');
    this.relBox = el('div', {}, this.relInner);
    if (d.stack) {   // versions: oldest -> newest
      const st = d.stack;
      this.relBox.prepend(el('div', { class: 'rel' }, el('span', { class: 'tb-group', text: `Versions (${st.members.length})` }),
        st.members.map((mb, k) => el('button', { class: 'chip small' + (mb.id === d.id ? ' full' : ''), type: 'button', title: `${mb.name}${mb.id === st.cover ? ' · shown on top' : ''}`,
          onclick: () => { const i = this.app.indexOf(mb.id); if (i >= 0) this.app.setFocus(i); else this.app.openStack(st.id, d.name); } },
        el('span', { text: `${k + 1}${mb.id === st.cover ? ' ▲' : ''}` }))),
        el('button', { class: 'chip small add', text: 'all versions', onclick: () => this.app.openStack(st.id, d.name) }),
        d.id !== st.cover ? el('button', { class: 'chip small add', text: 'put on top', onclick: () => api.stackCover(d.id).then(() => this.app.reload()) }) : null));
    }
    parts.splice(parts.indexOf(this.tagBox) + 1, 0, this.relBox);   // texture set / what a model uses, under the tags
    setKids(this.body, ...parts);
    this.loadRelated(d);
    this.renderTags();
  }

  /** Playhead analysis of a sound (optional): what it found, or a button to analyse. Opening the panel never
   *  starts an analysis by itself. */
  phSection(d) {
    const id = d.id;
    const duration = d.meta?.duration || 0;
    const box = el('div', { class: 'p-ph' }, el('div', { class: 'muted small', text: '…' }));
    const about = () => el('a', { href: PH_PAPER, target: '_blank', rel: 'noopener noreferrer', text: 'About Playhead analysis' });
    const paint = (doc) => {
      if (this.shownId !== id) return;
      if (!doc) {
        setKids(box,
          el('div', { class: 'dlg-inline-buttons' }, el('button', { class: 'btn small', text: 'Analyse with Playhead', onclick: analyse })),
          el('div', { class: 'muted small' }, 'Events and their types, decay and material, time arrow; tempo and sections for music. Runs in this browser (a few seconds per minute of sound). ', about()));
        return;
      }
      const rows = phSummary(doc, duration);
      setKids(box,
        rows.length ? el('table', { class: 'kv' }, rows.map(([k, v, t]) => el('tr', {}, el('th', { text: k, title: t || '' }), el('td', { text: v })))) : null,
        el('div', { class: 'dlg-inline-buttons left' }, el('button', { class: 'btn small', text: 'Markers…',
          title: 'Sections, sound events, bar lines as markers for REAPER or Audacity', onclick: () => openPhMarkersDialog(this.app, doc, d.name) })),
        el('div', { class: 'muted small' }, `Playhead ${doc.generator?.version || ''} · ${doc.profile || ''} profile · `, about()));
    };
    const analyse = () => {
      const line = el('div', { class: 'small', text: 'Playhead analysis…' });
      setKids(box, line);
      phDoc(id, { owner: this, duration, onProgress: (p) => {
        line.textContent = p < 0 ? 'Playhead analysis: reading the sound…' : `Playhead analysis ${Math.round(p * 100)}%…`;
      } }).then(paint).catch((e) => {
        if (this.shownId === id && !e.replaced) setKids(box, el('div', { class: 'err small', text: `Playhead analysis failed: ${e.message}` }));
      });
    };
    this.phShown = { id, paint };
    phCached(id).then(paint).catch(() => paint(null));
    return section('Playhead', box, true);
  }

  /** Where the file came from, who made it, the licence - editable; can be copied to the selection. */
  infoBox(d) {
    const app = this.app;
    const inf = d.info || {};
    if (!app.infoOptions) {
      app.infoOptions = api.infoOptions().catch(() => ({ licences: {}, used: {} }));
    }
    const lists = {};
    for (const k of ['source', 'author', 'licence']) lists[k] = el('datalist', { id: `info-${k}-list` });
    app.infoOptions.then((o) => {
      setKids(lists.licence, [...new Set([...Object.keys(o.licences || {}), ...(o.used?.licence || [])])].map((v) => el('option', { value: v })));
      setKids(lists.author, (o.used?.author || []).map((v) => el('option', { value: v })));
      setKids(lists.source, (o.used?.source || []).map((v) => el('option', { value: v })));
    });
    const link = el('a', { class: 'small', target: '_blank', rel: 'noopener noreferrer' });
    const paintLink = (url) => { link.href = url || '#'; link.textContent = url ? 'licence text ↗' : ''; link.style.display = url ? '' : 'none'; };
    paintLink(inf.licence_url);
    const inputs = {};
    const save = async (patch) => {
      try {
        await api.setInfo({ ids: [d.id], ...patch });
        const o = await api.item(d.id);
        d.info = o.info;
        paintLink(o.info?.licence_url);
        app.infoOptions = null;      // new values show up in the suggestions next time
      } catch (e) { app.toast(e.message, 4000); }
    };
    const field = (key, label, ph) => {
      const i = el('input', { type: 'text', value: inf[key] || '', placeholder: ph, spellcheck: 'false', list: `info-${key}-list` });
      i.addEventListener('keydown', (e) => { e.stopPropagation(); if (e.key === 'Enter') i.blur(); });
      i.onchange = () => save({ [key]: i.value });
      inputs[key] = i;
      return el('tr', {}, el('th', { text: label }), el('td', {}, i, key === 'licence' ? link : null));
    };
    const n = app.selected.size;
    const toSel = n > 1 && app.selected.has(d.id)
      ? el('button', { class: 'btn small', text: `Copy to the ${fmtNum(n)} selected`, title: 'Give all selected files this source, author and licence',
        onclick: async () => {
          const patch = {};
          for (const [k, i] of Object.entries(inputs)) patch[k] = i.value;
          try { const r = await api.setInfo({ ids: [...app.selected], ...patch }); app.toast(`Source and licence set on ${fmtNum(r.changed)} files`); } catch (e) { app.toast(e.message, 4000); }
        } })
      : null;
    const any = inf.source || inf.author || inf.licence;
    const box = section('Source & licence', el('div', { class: 'p-info' },
      el('table', { class: 'kv' }, field('source', 'Source', 'where it came from: URL, shop, book…'), field('author', 'Author', 'who made it'),
        field('licence', 'Licence', 'e.g. CC BY 4.0, Own work')),
      ...Object.values(lists),
      el('div', { class: 'muted small', text: 'Search with source:… author:… licence:… (licence:none finds files without one). Written into XMP sidecars.' }),
      toSel), !!any || n > 1 || prefs.get('panel.info', false));
    box.addEventListener('toggle', () => { if (!any) prefs.set('panel.info', box.open); });   // stays open once opened
    return box;
  }

  /** Colour mode, profile, print size; PDF page boxes, PDF/X, spot colours, fonts. */
  printRows(d, m) {
    const rows = [];
    const tr = (k, v, title) => el('tr', {}, el('th', { text: k, title: title || '' }), el('td', { text: v, title: title || '' }));
    const mode = m.colour?.mode || m.mode;
    if (d.kind === 'image' && (m.colour || m.icc_profile || mode === 'CMYK' || m.bits)) {
      const name = { CMYK: 'CMYK', RGB: 'RGB', RGBA: 'RGB + alpha', L: 'Grayscale', LA: 'Grayscale + alpha', P: 'Indexed', '1': 'Bitmap', LAB: 'Lab' }[mode] || mode;
      rows.push(tr('Colour', [name, m.colour?.profile || (m.icc_profile ? 'embedded profile' : null), m.bits ? `${m.bits} bit` : null].filter(Boolean).join(' · '),
        m.colour?.converted ? 'Previews are converted to sRGB through the embedded profile' : ''));
    }
    const dpi = Array.isArray(m.dpi) ? m.dpi[0] : m.dpi;
    if (d.kind === 'image' && d.width && d.height && !m.placeholder && !m.hdr && !m.science?.pixel_size && !m.geo?.pixel_size) {   // microscopy, maps: pixel sizes instead
      const cm = (px, r) => (px / r * 2.54).toFixed(1);
      const at = dpi && dpi > 1 ? `${cm(d.width, dpi)} × ${cm(d.height, dpi)} cm at ${Math.round(dpi)} ppi` : null;
      const fine = `${cm(d.width, 300)} × ${cm(d.height, 300)} cm at 300 ppi`;
      rows.push(tr('Print size', at && Math.round(dpi) !== 300 ? `${at} · ${fine}` : (at || fine), 'Largest print at full quality: 300 ppi (photos and art), 150 ppi is enough for posters seen from afar'));
    }
    const p = m.print;
    if (p) {
      const b = p.boxes_mm || {};
      const trim = b.trim || b.crop || b.media;
      if (trim) rows.push(tr('Page', `${trim[0]} × ${trim[1]} mm${b.trim ? ' (trim)' : ''}${p.bleed_mm != null ? ` · bleed ${p.bleed_mm} mm` : b.trim ? '' : ' · no trim box'}`));
      if (p.pdfx || p.pdf_version) rows.push(tr('PDF', [p.pdf_version ? `PDF ${p.pdf_version}` : null, p.pdfx, p.output_intent ? `output intent${p.output_condition ? `: ${p.output_condition}` : ''}` : null].filter(Boolean).join(' · ')));
      if (p.spot_colours?.length) rows.push(tr('Spot colours', p.spot_colours.join(', '), 'Separations besides C, M, Y, K'));
      if (p.fonts?.length) rows.push(tr('Fonts', `${p.fonts.length}${p.fonts_subset ? ' (subsets embedded)' : ''}: ${p.fonts.slice(0, 6).join(', ')}${p.fonts.length > 6 ? '…' : ''}`, p.fonts.join('\n')));
    }
    return rows;
  }

  /** Texture maps of the same set, the files a model uses, models using a texture. */
  async loadRelated(d) {
    let r, g = { maps: [] };
    try {
      [r, g] = await Promise.all([api.related(d.id), d.kind === 'image' ? fetch(`/api/items/${d.id}/maps2d`).then((x) => x.json()).catch(() => ({ maps: [] })) : g]);
    } catch { return; }
    if (this.detail !== d || !this.relInner) return;
    const app = this.app;
    const go = (id, name) => {
      if (id == null) return;
      const i = app.indexOf(id);
      if (i >= 0) app.setFocus(i); else app.toast(`${name} isn't in the current view`);
    };
    const chip = (x, label) => el('button', { class: 'chip small' + (x.id === d.id ? ' full' : ''), type: 'button', title: x.name,
      disabled: x.id == null, onclick: () => go(x.id, x.name) }, el('span', { text: label }));
    const rows = [];
    if (r.set) rows.push(el('div', { class: 'rel' }, el('span', { class: 'tb-group', text: `Texture set "${r.set.base}"` }),
      r.set.maps.map((m) => chip(m, m.role))));
    if (r.uses?.length) rows.push(el('div', { class: 'rel' }, el('span', { class: 'tb-group', text: 'Uses' }),
      r.uses.map((u) => chip(u, u.role ? `${u.role}: ${u.name}` : u.name))));
    if (r.models?.length) rows.push(el('div', { class: 'rel' }, el('span', { class: 'tb-group', text: 'Used by' }),
      r.models.map((m) => chip(m, m.name))));
    if (g.maps?.length) {   // 2D companion maps: hero_normal, hero_glow, hero_depth...
      const all = [{ id: g.main.id, name: g.main.name, label: 'Base' }, ...g.maps];
      rows.push(el('div', { class: 'rel' }, el('span', { class: 'tb-group', text: '2D maps' }),
        all.map((m) => chip(m, m.label)),
        el('button', { class: 'chip small add', text: '☀ lit preview', title: 'Open the viewer with the light following the mouse (L)', onclick: () => {
          prefs.set('viewer.lit', true); const i = app.indexOf(d.id); if (i >= 0) app.openViewer(i); } }),
        el('button', { class: 'chip small add', text: '▤ stack maps', title: `Show only ${g.main.name} in the grid, with its maps stacked under it`, onclick: async () => {
          try { await api.stack(all.map((m) => m.id)); await api.stackCover(g.main.id); app.toast(`Maps stacked under ${g.main.name}`); app.reload(); } catch (e) { app.toast(e.message); } } })));
    }
    setKids(this.relInner, rows);
  }

  /** Small player for sounds: play/stop, seek, time. One shared audio element (app.audio). */
  player(d) {
    const app = this.app;
    const playable = VIEWABLE.has(extOf(d.name));
    this.pBtn = el('button', { class: 'btn small playbtn', text: '▶', title: 'Play / stop (Space)', disabled: !playable,
      onclick: () => { const i = app.indexOf(d.id); if (i >= 0) app.togglePlay(i); } });
    this.pSeek = el('input', { type: 'range', min: '0', max: '1000', value: '0', class: 'seek', disabled: !playable });
    this.pSeek.oninput = () => {
      if (app.playingId !== d.id) { const i = app.indexOf(d.id); if (i >= 0) app.togglePlay(i); }
      if (app.audio.duration) app.audio.currentTime = (this.pSeek.value / 1000) * app.audio.duration;
    };
    this.pTime = el('span', { class: 'muted small ptime', text: fmtDuration(d.meta.duration) });
    this.pId = d.id;
    this.pDur = d.meta.duration;
    this.paintPlayer();
    return el('div', { class: 'p-player' }, this.pBtn, this.pSeek, this.pTime,
      playable ? null : el('span', { class: 'muted small', text: 'plays in your audio app (Open)' }));
  }

  paintPlayer() {
    if (!this.pBtn || this.pId == null) return;
    const app = this.app, mine = app.playingId === this.pId, a = app.audio;
    this.pBtn.textContent = mine && !a.paused ? '■' : '▶';
    if (mine && a.duration) {
      this.pSeek.value = String(Math.round((a.currentTime / a.duration) * 1000));
      this.pTime.textContent = `${fmtDuration(a.currentTime)} / ${fmtDuration(a.duration)}`;
    } else if (!mine) {
      this.pSeek.value = '0';
      if (this.pDur != null) this.pTime.textContent = fmtDuration(this.pDur);
    }
  }

  /** Tag chips of the shown item (from the live client data, so they update instantly). */
  renderTags() {
    if (!this.tagBox || !this.detail) return;
    const app = this.app;
    const i = app.indexOf(this.detail.id);
    const ts = i >= 0 ? (app.items.t?.[i] || []) : this.detail.tags;
    const srcs = this.detail.tag_sources || {};
    const chips = app.tags.sortIds(ts || []).map((t) => {
      const tag = app.tags.byId.get(t);
      const src = srcs[String(t)];
      const isAI = src && src[0] === 'ai';
      return el('span', { class: 'chip small' + (isAI ? ' ai' : ''), style: { '--c': tag?.color || '#888' },
        title: `${app.tags.facetLabel(tag?.facet)}: ${tag?.name}${isAI ? ` · accepted AI suggestion (${Math.round((src[1] || 0) * 100)}%)` : ''}` },
        el('span', { text: tag?.name || '?' }),
        el('span', { class: 'x', title: 'Remove tag', text: '×', onclick: () => app.applyTag(t, { op: 'remove', targets: [this.detail.id] }) }));
    });
    const sg = i >= 0 ? (app.items.s?.[i] || []) : [];
    const sug = sg.map(([t, score]) => {
      const tag = app.tags.byId.get(t);
      return el('span', { class: 'chip small sugg', style: { '--c': tag?.color || '#888' }, title: 'AI suggestion' },
        el('span', { text: `${tag?.name || '?'} ${Math.round(score * 100)}%` }),
        el('span', { class: 'ok-x', text: '✓', title: 'Accept', onclick: () => api.aiAccept({ ids: [this.detail.id], tag_id: t }).then((r) => app.onAIAccepted(r)) }),
        el('span', { class: 'x', text: '✗', title: 'Reject', onclick: () => api.aiReject({ ids: [this.detail.id], tag_id: t }).then(() => app.reload()) }));
    });
    setKids(this.tagBox, ...chips,
      el('button', { class: 'chip small add', text: '+ tag', title: 'Add a tag to this image', onclick: () => app.tags.quickTag([this.detail.id]) }),
      ...(sug.length ? [el('span', { class: 'tb-group', text: 'AI suggests' }), ...sug] : []),
      this.detail.kind === 'image' && !this.detail.meta?.placeholder
        ? el('button', { class: 'chip small add', text: '≈ similar', title: 'Find similar images (S)', onclick: () => app.setAIView({ kind: 'similar', id: this.detail.id, name: this.detail.name }) })
        : null);
  }

  /** Selection summary on top of the panel. */
  showSelection() {
    const app = this.app;
    const n = app.selected.size;
    if (n < 2) { this.selBox.replaceChildren(); this.selBox.style.display = 'none'; return; }
    this.selBox.style.display = '';
    const it = app.items;
    let lo = Infinity, hi = -Infinity, visible = 0;
    for (const id of app.selected) {
      const i = app.indexOf(id);
      if (i < 0) continue;
      visible++;
      const ts = it.d[i];
      if (ts) { if (ts < lo) lo = ts; if (ts > hi) hi = ts; }
    }
    const strip = el('div', { class: 'sel-strip' });
    let k = 0;
    for (const id of app.selected) {
      const i = app.indexOf(id);
      if (i < 0) continue;
      strip.append(el('img', { src: thumbUrl(it, i, 256), alt: '', title: it.n[i], onclick: () => app.setFocus(i, { scroll: true }) }));
      if (++k >= 12) break;
    }
    setKids(this.selBox,
      el('div', { class: 'p-selhead' }, el('b', { text: `${fmtNum(n)} selected` }),
        visible < n ? el('span', { class: 'muted', text: ` · ${fmtNum(n - visible)} hidden by filter` }) : null),
      lo <= hi ? el('div', { class: 'muted', text: lo === hi ? fmtDate(lo) : `${fmtDate(lo)} – ${fmtDate(hi)}` }) : null,
      strip,
      el('div', { class: 'p-actions' },
        el('button', { class: 'btn small', text: 'Stack as versions', title: 'Show these as one item, the newest on top (Ctrl+G)', onclick: () => app.stackSelection() }),
        el('button', { class: 'btn small', text: 'Stack by name', title: 'Find versions by their names (hero_sketch, hero_lineart, hero_v2…) and stack each group', onclick: () => app.stackSelection(true) }),
        n <= 4 ? el('button', { class: 'btn small', text: 'Compare', title: 'Side by side, zoom together (C)', onclick: () => app.compare() }) : null,
        this.detail?.engine === 'Unity' ? el('button', { class: 'btn small', text: 'Unity import…', title: 'Sprite import settings for the selected pictures (.meta)', onclick: () => openUnityDialog(app, [...app.selected]) }) : null));
  }
}
