// Photoshop files (PSD / PSB): the Layers section of the side panel, "Export layers…", and building
// the merged picture for files saved without one. The viewer pages through the layers ([ ]).

import { api } from './api.js';
import { openDialog } from './dialog.js';
import { destField } from './folderpick.js';
import { el, fmtNum, setKids } from './util.js';

const KIND = { group: 'group', type: 'text', shape: 'shape', smartobject: 'smart object', solidcolorfill: 'fill',
  gradientfill: 'fill', patternfill: 'fill' };
const isPsd = (name) => /\.(psd|psb)$/i.test(name || '');
export { isPsd };

/** Open the viewer on one page of a file: a Photoshop layer (0 is the whole picture), an EXR pass. */
export function showPage(app, id, page) {
  const v = app.viewer;
  if (v?.isOpen && v.items?.ids[v.i] === id && v.pdf) { v.gotoPage(page); return; }
  const i = app.indexOf(id);
  if (i < 0) return;
  if (v) v.pendingPage = page;
  app.openViewer(i);
}

export function layersSection(app, d) {
  const box = el('div', { class: 'p-layers' }, el('div', { class: 'muted small', text: 'Reading the layers…' }));
  const m = d.meta || {};
  const buttons = el('div', { class: 'dlg-inline-buttons left' },
    el('button', { class: 'btn small', type: 'button', text: 'Export layers…', title: 'Each layer as a PNG, or all as one OpenRaster file (Krita, GIMP, MyPaint)',
      onclick: () => openLayersExport(app, d) }),
    m.merged === false ? el('button', { class: 'btn small', type: 'button', text: 'Build the full picture',
      title: 'Photoshop saved this file without a merged picture (Maximize Compatibility off). Kurator can put the layers together - this takes a while for big files; the file is not changed.',
      onclick: (e) => buildMerged(app, d, e.currentTarget) }) : null);
  const load = async () => {
    let r;
    try { r = await api.psdLayers(d.id); } catch (e) { setKids(box, el('div', { class: 'muted small', text: e.message })); return; }
    if (!r.count) { setKids(box, el('div', { class: 'muted small', text: 'No layers - only the merged picture' })); return; }
    const pages = r.layers.filter((x) => x.pixels).map((x) => x.id);
    setKids(box, el('div', { class: 'layer-list' }, r.layers.map((x) => {
      const page = pages.indexOf(x.id) + 1;
      const bits = [KIND[x.kind] || (x.kind !== 'pixel' ? x.kind : ''), x.opacity < 100 ? `${x.opacity} %` : '',
        x.blend && !['normal', 'pass through'].includes(x.blend) ? x.blend : '', x.mask ? 'mask' : '', x.clipping ? 'clipped' : ''].filter(Boolean);
      return el('div', { class: 'layer' + (x.visible ? '' : ' hidden') + (page ? ' has-px' : ''), style: { paddingLeft: `${4 + x.depth * 14}px` },
        title: page ? `${x.name} - click: see it alone in the viewer${x.text ? `\n“${x.text}”` : ''}` : x.name,
        onclick: page ? () => showPage(app, d.id, page) : null },
      el('span', { class: 'eye', text: x.visible ? '●' : '○', title: x.visible ? 'visible' : 'hidden' }),
      el('span', { class: 'nm', text: x.name }),
      bits.length ? el('span', { class: 'muted small', text: bits.join(' · ') }) : null);
    })), r.truncated ? el('div', { class: 'muted small', text: 'Only the first 2000 layers are listed' }) : null);
  };
  const sec = el('details', { class: 'sec', open: true }, el('summary', { text: 'Layers' }), box, buttons);
  load();
  return sec;
}

async function buildMerged(app, d, btn) {
  btn.disabled = true;
  btn.textContent = 'Putting the layers together…';
  try { await api.psdBuild(d.id); } catch (e) { btn.disabled = false; btn.textContent = 'Build the full picture'; app.toast(e.message, 4000); return; }
  const tick = async () => {
    let st;
    try { st = await api.psdBuildState(); } catch { setTimeout(tick, 1000); return; }
    if (st.running) { setTimeout(tick, 700); return; }
    if (st.error) { btn.disabled = false; btn.textContent = 'Build the full picture'; app.toast(st.error, 5000); return; }
    btn.textContent = 'Built - the preview is being made again';
    app.toast(`${d.name}: the full picture is ready (the Photoshop file is unchanged)`, 3500);
    setTimeout(() => app.reload(), 1500);
  };
  tick();
}

export function openLayersExport(app, d) {
  const stem = d.name.replace(/\.[^.]+$/, '');
  const folder = el('input', { type: 'text', spellcheck: 'false', value: `${d.path.replace(/[\\/][^\\/]*$/, '')}${d.path.includes('\\') ? '\\' : '/'}${stem} layers` });
  const how = el('select', {}, [['trimmed', 'PNG per layer, cut to its pixels'], ['canvas', 'PNG per layer, the whole canvas (in place)'],
    ['ora', 'One OpenRaster file (.ora) - Krita, GIMP, MyPaint']].map(([k, t]) => el('option', { value: k, text: t })));
  const visible = el('input', { type: 'checkbox' });
  const out = el('div', { class: 'move-preview' });
  const run = async () => {
    d2.buttons.go.disabled = true;
    setKids(out, el('div', { class: 'small', text: 'Saving the layers…' }));
    let r;
    try { r = await api.psdExport(d.id, { folder: folder.value.trim(), how: how.value, visible: visible.checked }); } catch (e) {
      d2.buttons.go.disabled = false;
      setKids(out, el('div', { class: 'err', text: e.message }));
      return;
    }
    d2.buttons.Cancel.textContent = 'Close';
    setKids(out, el('div', { class: 'ok', text: `Saved ${fmtNum(r.files.length)} file${r.files.length === 1 ? '' : 's'}` }),
      r.skipped?.length ? el('div', { class: 'muted small', text: `Without pixels: ${r.skipped.join(', ')}` }) : null,
      el('div', { class: 'move-list' }, r.files.slice(0, 200).map((f) => el('div', { class: 'mv' }, el('span', { class: 'to', text: f.split(/[\\/]/).pop() })))),
      el('button', { class: 'btn small', type: 'button', text: 'Show them', onclick: () => api.revealFolder(folder.value.trim()).catch((e) => app.toast(e.message)) }));
  };
  const d2 = openDialog({
    title: `Export the layers of ${d.name}`,
    width: 600,
    body: el('div', { class: 'form' },
      el('div', { class: 'row bottom' }, el('label', {}, 'Save in', destField(app, folder, { title: 'Save the layers in…' }))),
      el('label', {}, 'As', how),
      el('label', { class: 'chk' }, visible, 'Only visible layers'),
      el('div', { class: 'p-hint small', text: 'PNG files are numbered from the bottom layer up, so sorting by name gives the stacking order. '
        + 'Layer masks are applied; opacity, blend modes and effects are not (OpenRaster keeps opacity, blend modes, groups and positions). '
        + 'The Photoshop file is not changed; an existing file is never overwritten.' }),
      out),
    buttons: [{ label: 'Cancel' }, { label: 'Export', id: 'go', primary: true, onClick: run }],
  });
}
