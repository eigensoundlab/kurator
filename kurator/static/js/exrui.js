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
