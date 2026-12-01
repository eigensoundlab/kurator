// Inspect for 3D models, in the side panel: scale, mesh checks, UV islands, overlaps and mirrored
// islands, texel density, and the UV layout over the texture (kurator/mesh3d/checks.py). Opening
// the section runs the checks (on all triangles; a large model takes a few seconds). The buttons
// colour the problems or the texel density on the model in the 3D viewer.

import { fmtDensity } from './meshview.js';
import { el, fmtNum, prefs, setKids } from './util.js';

const pct = (x) => (x == null ? '–' : x > 0 && x < 0.001 ? '< 0.1 %' : `${(x * 100).toFixed(x < 0.1 ? 1 : 0)} %`);
const num = (x) => (Math.abs(x) >= 100 ? fmtNum(Math.round(x)) : +x.toPrecision(3));

function sizeText(r) {
  const [a, b, c] = r.size || [0, 0, 0];
  const dims = `${num(a)} × ${num(b)} × ${num(c)}`;
  if (r.unit === 'units') return `${dims} (the file doesn't say in what units)`;
  return `${dims} ${r.unit}${r.unit !== 'm' && r.size_m != null ? ` (${num(r.size_m)} m across)` : ''}`;
}

/** The checks as a list: ✓ fine, ⚠ worth fixing, • worth knowing (often on purpose). */
function checks(r) {
  const out = [];
  const add = (cls, text, title = '') => out.push(el('li', { class: cls, text, title }));
  if (r.scale_note) add('warn', `Scale: ${r.scale_note}`, 'The bounding box in the units the file gives (glTF: metres).');
  if (r.open_edges == null) add('note', 'Mesh topology not checked: more than 3 million triangles.');
  else {
    if (r.closed) add('ok', 'Closed (watertight)', 'Every edge joins exactly two triangles.');
    if (r.open_edges) add('note', `${fmtNum(r.open_edges)} open edges: holes, or the border of an open surface`, 'Fine for planes, cloth and cards; 3D printing and some bakes need closed shapes.');
    if (r.nonmanifold_edges) add('warn', `${fmtNum(r.nonmanifold_edges)} non-manifold edges (more than two faces on one edge)`);
    if (r.winding_conflicts) add('warn', `${fmtNum(r.winding_conflicts)} edges between triangles that face opposite ways`, 'Inconsistent winding: one of the two is flipped. Backface culling hides it.');
  }
  if (r.normals_against) add('warn', `${fmtNum(r.normals_against)} triangles whose normals point against their winding`, 'The stored normals and the order of the corners disagree: with backface culling the inside shows, lighting looks inverted.');
  if (r.degenerate) add('warn', `${fmtNum(r.degenerate)} degenerate triangles (no area)`);
  if (r.parts > 1) add('note', `${fmtNum(r.parts)} loose parts`);
  if (!r.uv) add('note', 'No texture coordinates (UVs)');
  else {
    if (r.uv_zero_area) add('warn', `${fmtNum(r.uv_zero_area)} triangles with no UV area`, 'All three corners at (almost) the same UV: they take one texture colour.');
    if (r.uv_overlap > 0.001) add('note', `UVs overlap: ${pct(r.uv_overlap)} of the used area`, 'Fine for mirrored or stacked parts that share texture; lightmaps and baked maps need unique UVs.');
    if (r.flipped_islands) add('note', `${fmtNum(r.flipped_islands)} mirrored UV island${r.flipped_islands > 1 ? 's' : ''} (${fmtNum(r.flipped_faces)} triangles)`, 'Mirrored UVs: normal maps need tangents that follow (MikkTSpace does).');
    if (r.uv_overlap <= 0.001 && !r.flipped_islands && !r.uv_zero_area) add('ok', 'UVs: no overlaps, nothing mirrored');
  }
  return el('ul', { class: 'insp-checks' }, out);
}

function showOnModel(app, d, mode) {
  const i = app.indexOf(d.id), v = app.viewer;
  if (i < 0) return;
  if (v.mv) v.mv.set({ mode });
  else prefs.set('mesh', { ...prefs.get('mesh', {}), mode });
  if (!(v.isOpen && v.items?.ids[v.i] === d.id)) app.openViewer(i);
}

function uvLayout(d, r) {
  const mats = r.materials || [];
  let mat = mats.find((m) => m.texture)?.index ?? mats[0]?.index ?? null;
  let tex = true;
  const img = el('img', { class: 'insp-uv', alt: 'UV layout' });
  const paint = () => {
    img.src = `/api/items/${d.id}/inspect/uv?s=768&texture=${tex ? 1 : 0}&v=${encodeURIComponent(r.version || '')}${mat != null ? `&material=${mat}` : ''}`;
  };
  const pick = mats.length > 1 ? el('select', { onchange: (e) => { mat = +e.target.value; paint(); } },
    mats.map((m) => el('option', { value: m.index, text: `${m.name} (${fmtNum(m.triangles)} triangles)` }))) : null;
  if (pick) pick.value = mat;
  const tbox = el('input', { type: 'checkbox' });
  tbox.checked = tex;
  tbox.onchange = () => { tex = tbox.checked; paint(); };
  paint();
  return el('div', {},
    el('div', { class: 'insp-row' }, pick, el('label', { class: 'chk', title: 'The material\'s base colour texture under the layout' }, tbox, 'Texture')),
    img,
    el('div', { class: 'insp-legend' },
      [['#ff4646', 'overlapping'], ['#4682ff', 'mirrored'], ['#ffa028', 'no UV area']].map(([c, t]) => el('span', {}, el('i', { style: { background: c } }), t))));
}

function paint(app, d, box, r) {
  const rows = [['Size', sizeText(r)], ['Triangles', fmtNum(r.triangles)]];
  if (r.uv) {
    rows.push(['UV islands', fmtNum(r.islands ?? 0)]);
    if (r.uv_used != null) rows.push(['UV space used', pct(r.uv_used)]);
    if (r.uv_outside) rows.push(['Outside 0–1', `${fmtNum(r.uv_outside)} triangles${r.udim ? ` · UDIM tiles ${r.udim[0]}–${r.udim[r.udim.length - 1]} (${r.udim.length})` : ' (tiling)'}`]);
  }
  const dn = r.density;
  if (dn) {
    const per = dn.per_m != null ? 'm' : dn.per;
    const k = dn.per_m != null ? dn.per_m / dn.median : 1;          // px per unit -> px per m
    rows.push(['Texel density', fmtDensity(dn.median * k, per)]);
    rows.push(['Spread', `${fmtDensity(dn.p10 * k, per).replace(/ \(.*/, '')} to ${fmtDensity(dn.p90 * k, per).replace(/ \(.*/, '')} (10–90 % of the surface)`]);
    const sizes = [...new Set(Object.values(dn.textures || {}).map(([w, h]) => `${w}×${h}`))];
    rows.push(['Textures', sizes.length ? `${sizes.join(', ')}${dn.assumed ? '; 1024 px assumed without one' : ''}` : 'none (1024 px assumed)']);
  }
  setKids(box,
    checks(r),
    el('table', { class: 'kv' }, rows.map(([k, v]) => el('tr', {}, el('th', { text: k }), el('td', { text: v })))),
    r.uv ? uvLayout(d, r) : null,
    el('div', { class: 'dlg-inline-buttons left' },
      el('button', { class: 'btn small', type: 'button', text: 'Problems on the model', title: 'Colour the problem triangles in the 3D viewer',
        onclick: () => showOnModel(app, d, 'problems') }),
      r.uv ? el('button', { class: 'btn small', type: 'button', text: 'Texel density', title: 'Colour the texel density in the 3D viewer: blue fewer, red more pixels per length than the median',
        onclick: () => showOnModel(app, d, 'density') }) : null));
}

export function inspectSection(app, d) {
  const box = el('div', { class: 'insp' });
  const det = el('details', { class: 'sec' }, el('summary', { text: 'Inspect', title: 'UV layout, texel density, scale and mesh checks' }), box);
  let started = false;
  const load = () => {
    if (started) return;
    started = true;
    setKids(box, el('div', { class: 'muted small', text: 'Checking the model (all its triangles)…' }));
    fetch(`/api/items/${d.id}/inspect`).then((r) => (r.ok ? r.json() : r.json().then((e) => Promise.reject(new Error(e.detail || r.statusText)))))
      .then((r) => paint(app, d, box, r))
      .catch((e) => setKids(box, el('div', { class: 'muted small', text: e.message })));
  };
  det.open = !!prefs.get('inspectOpen', false);
  det.addEventListener('toggle', () => { prefs.set('inspectOpen', det.open); if (det.open) load(); });
  if (det.open) load();
  return det;
}
