// OpenEXR files: the passes inside (render passes, AOVs, layers, views) in the side panel. Click one,
// or [ ] in the viewer, to see it: colour tone-mapped, depth and data with automatic contrast,
// vectors around grey, IDs as flat colours.

import { showPage } from './psdui.js';
import { el, setKids } from './util.js';

const KIND = { colour: 'colour', luminance: 'luminance', alpha: 'alpha', depth: 'depth', vector: 'vector', id: 'IDs', data: 'data' };

export function passesSection(app, d) {
  const box = el('div', { class: 'p-layers' }, el('div', { class: 'muted small', text: 'Reading the passes…' }));
  fetch(`/api/items/${d.id}/pages`).then((r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(new Error(e.detail))))).then((p) => {
    setKids(box, el('div', { class: 'layer-list' }, p.labels.map((label, i) => el('div', { class: 'layer has-px', title: `${label} - click: see it in the viewer`,
      onclick: () => showPage(app, d.id, i) },
    el('span', { class: 'eye', text: i === 0 ? '●' : '○' }),
    el('span', { class: 'nm', text: label }),
    el('span', { class: 'muted small', text: [KIND[p.kinds[i]] || p.kinds[i], p.channels[i].map((c) => c.split('.').pop()).join(' ')].join(' · ') })))));
  }).catch((e) => setKids(box, el('div', { class: 'muted small', text: e.message })));
  return el('details', { class: 'sec', open: true }, el('summary', { text: `Passes (${d.meta.passes})` }), box);
}

/** HDRIs (2:1 panoramas in OpenEXR or Radiance HDR): a chrome and a grey ball lit by it, where the
 * brightest light is, the dynamic range, and Look around. */
export function hdriSection(app, d) {
  const h = d.meta.hdri, sun = h.sun;
  const img = el('img', { class: 'hdri-balls', alt: 'Chrome and grey ball lit by this HDRI', src: `/api/items/${d.id}/balls?s=200` });
  img.onerror = () => img.remove();
  const where = sun ? `${Math.round(sun.elevation)}° up, ${Math.round(Math.abs(sun.azimuth))}° ${sun.azimuth >= 0 ? 'right' : 'left'} of the centre` : '';
  return el('details', { class: 'sec', open: true }, el('summary', { text: 'HDRI' }),
    img,
    el('table', { class: 'kv' },
      h.stops != null ? el('tr', {}, el('th', { text: 'Range', title: 'Dynamic range in stops: the brightest pixel over the darkest 1 %' }), el('td', { text: `${h.stops} stops` })) : null,
      sun ? el('tr', {}, el('th', { text: 'Brightest', title: 'The brightest light (the sun, a lamp) and its share of all the light' }),
        el('td', { text: `${where} · ${Math.round(sun.share * 100)} % of the light · peak ${sun.peak}` })) : null),
    el('div', { class: 'dlg-inline-buttons left' },
      el('button', { class: 'btn small', type: 'button', text: 'Look around', title: 'Open it in the viewer as a panorama (drag to turn)',
        onclick: () => {
          const i = app.indexOf(d.id), v = app.viewer;
          if (i < 0) return;
          if (v.isOpen && v.hdrOn && v.hdr?.id === d.id) { v.hdr.setPano(true); return; }
          v.wantPano = true;
          app.openViewer(i);
          if (!v.hdrOn) v.setHdr(true);
        } })),
    el('div', { class: 'muted small', text: 'Seen from the middle of the panorama. The grey ball is 18 % grey.' }));
}
