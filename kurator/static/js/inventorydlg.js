// "List of files…" (CSV / JSON of the selection or the whole view, optionally with SHA-256 checksums
// and a .sha256 file) and the checksum checks: record now, verify later (unchanged, changed, missing).
// Both run in the background with progress; nothing in the library is changed.

import { api } from './api.js';
import { openDialog } from './dialog.js';
import { destField } from './folderpick.js';
import { el, fmtBytes, fmtNum, projPrefs, setKids } from './util.js';

const plural = (n, w) => `${fmtNum(n)} ${w}${n === 1 ? '' : 's'}`;
const dirOf = (p) => p.replace(/[\\/][^\\/]*$/, '');

/** Polls the job until it ends; paint(state) on every tick, done(state) at the end. */
function follow(paint, done) {
  const tick = async () => {
    let st;
    try { st = await api.inventoryJob(); } catch { setTimeout(tick, 800); return; }
    paint(st);
    if (st.running) { setTimeout(tick, 300); return; }
    done(st);
  };
  tick();
}

function progress(st) {
  const share = st.bytes_total ? st.bytes / st.bytes_total : (st.total ? st.done / st.total : 1);
  const bar = el('div', { class: 'pbar' }, el('span', { style: { width: `${Math.round(100 * Math.min(1, share))}%` } }));
  const read = st.bytes_total ? ` · ${fmtBytes(st.bytes)} of ${fmtBytes(st.bytes_total)}` : '';
  return [bar, el('div', { class: 'small', text: `${fmtNum(st.done)} / ${plural(st.total, 'file')}${read}${st.current ? ` · ${st.current}` : ''}` })];
}

export function openListDialog(app, only = null) {
  const sel = app.selected.size ? app.items.ids.filter((id) => app.selected.has(id)) : [];
  const view = app.items.ids.slice();
  if (!(only || sel.length || view.length)) { app.toast('Nothing to list here'); return; }
  const pp = projPrefs(app);
  const P = pp.get('list', {});
  const label = app.sidebar.describeView(app.query) || 'Kurator list';
  const chk = (v) => { const c = el('input', { type: 'checkbox' }); c.checked = !!v; return c; };
  const radio = (v, on) => { const r = el('input', { type: 'radio', name: 'list-which', value: v }); r.checked = on; return r; };
  const which = only ? null : [radio('sel', sel.length > 0), radio('view', !sel.length)];
  if (which && !sel.length) which[0].disabled = true;
  const ids = () => only || (which[0].checked ? sel : view);
  const folder = el('input', { type: 'text', spellcheck: 'false', value: P.folder || '', placeholder: 'Folder for the list, e.g. D:\\Research\\Lists' });
  const folderBox = destField(app, folder, { title: 'Save the list in…' });
  const name = el('input', { type: 'text', spellcheck: 'false', value: label.slice(0, 80), style: { width: '100%' } });
  const fmt = el('select', {}, [['csv', 'CSV (spreadsheets: Excel, LibreOffice, R, pandas)'], ['json', 'JSON (scripts, databases)']].map(([k, t]) => el('option', { value: k, text: t })));
  fmt.value = P.format || 'csv';
  const sums = chk(P.checksums);
  const sumsFile = chk(P.sums !== false);
  const keep = chk(P.keep !== false);
  const cost = el('small', { class: 'muted' });
  const sumsBox = el('div', { class: 'indent' },
    el('label', { class: 'chk' }, sumsFile, 'Also a .sha256 file next to the list (check it anywhere with sha256sum -c or shasum -a 256 -c)'),
    el('label', { class: 'chk' }, keep, 'Keep the checksums in Kurator, to verify the files later'));
  const out = el('div', { class: 'move-preview' });
  let running = false;

  const paint = () => {
    sumsBox.style.display = sums.checked ? '' : 'none';
    const n = ids().length;
    d.buttons.go.textContent = `Save the list of ${plural(n, 'file')}`;
    cost.textContent = '';
    if (sums.checked) {
      api.inventorySize(ids()).then((r) => {
        const toRead = r.files - r.recorded;
        cost.textContent = ` reads ${fmtBytes(r.bytes)}${r.recorded ? ` (${fmtNum(r.recorded)} recorded already: read only if they changed)` : ''}`;
        if (!toRead) cost.textContent = ' - all recorded already, unchanged files are not read again';
      }).catch(() => {});
    }
  };
  const run = async () => {
    if (running) return;
    const body = { ids: ids(), folder: folder.value.trim(), name: name.value.trim() || 'Kurator list', format: fmt.value,
      checksums: sums.checked, sums: sumsFile.checked, keep: keep.checked, label };
    if (!body.folder) { setKids(out, el('div', { class: 'err', text: 'Choose a folder for the list' })); folder.focus(); return; }
    pp.set('list', { folder: body.folder, format: body.format, checksums: body.checksums, sums: body.sums, keep: body.keep });
    try { await api.listExport(body); } catch (e) { setKids(out, el('div', { class: 'err', text: e.message })); return; }
    running = true;
    d.buttons.go.disabled = true;
    d.buttons.Cancel.textContent = 'Stop';
    follow((st) => setKids(out, ...progress(st)), (st) => {
      running = false;
      d.buttons.Cancel.textContent = 'Close';
      d.buttons.go.disabled = false;
      const r = st.result || {};
      if (st.error) { setKids(out, el('div', { class: 'err', text: st.error })); return; }
      if (r.cancelled) { setKids(out, el('div', { class: 'muted', text: 'Stopped - no list was saved' })); return; }
      setKids(out,
        el('div', { class: 'ok', text: `Saved: ${plural(r.files, 'file')}${r.checksums ? ` with ${fmtNum(r.checksums)} checksums` : ''}` }),
        el('div', { class: 'move-list' }, [r.file, r.sums].filter(Boolean).map((f) => el('div', { class: 'mv' }, el('span', { class: 'to', text: f })))),
        r.sums && r.base ? el('div', { class: 'muted small', text: `Paths in the .sha256 file are relative to ${r.base}` }) : null,
        r.errors?.length ? el('div', { class: 'err small', text: `Could not read ${plural(r.errors.length, 'file')}: ${r.errors.slice(0, 3).map((x) => `${x.path} (${x.error})`).join(' · ')}` }) : null,
        el('button', { class: 'btn small', type: 'button', text: 'Show the list', onclick: () => api.revealFolder(dirOf(r.file)).catch((e) => app.toast(e.message)) }));
      app.panel?.show(app.focusIndex);
    });
  };

  for (const x of [sums, ...(which || [])]) x.addEventListener('change', paint);
  const d = openDialog({
    title: 'List of files',
    width: 640,
    body: el('div', { class: 'form' },
      which ? el('div', { class: 'row' },
        el('label', { class: 'chk' }, which[0], `The selected ${plural(sel.length, 'file')}`),
        el('label', { class: 'chk' }, which[1], `Everything in this view (${plural(view.length, 'file')})`)) : null,
      el('label', {}, 'Name', name),
      el('div', { class: 'row bottom' }, el('label', {}, 'Save in', folderBox)),
      el('label', {}, 'Format', fmt),
      el('label', { class: 'chk' }, sums, 'SHA-256 checksum of each file', cost),
      sumsBox,
      el('div', { class: 'p-hint small', text: 'One row per file: path, size, dates (and where the date came from), picture and sound facts, camera and GPS position, '
        + 'tags by group, source, author and licence. Tags with several values are joined with "; ". An existing list is never overwritten.' }),
      out),
    buttons: [
      { label: 'Cancel', onClick: (close) => { if (running) api.inventoryCancel(); else close(); } },
      { label: 'Save the list', id: 'go', primary: true, onClick: run },
    ],
  });
  paint();
}

/** Record or verify checksums: the dialog only shows progress and the outcome. */
export async function openChecksumDialog(app, mode, { ids = [], folder = null } = {}) {
  const out = el('div', { class: 'move-preview' });
  let running = true;
  const what = folder ? `in ${folder}` : plural(ids.length, 'file');
  const d = openDialog({
    title: mode === 'record' ? `Record SHA-256 checksums: ${what}` : `Verify checksums: ${what}`,
    width: 640,
    body: el('div', { class: 'form' },
      el('div', { class: 'p-hint small', text: mode === 'record'
        ? 'Reads each file and keeps its SHA-256. Verify later to find files that changed or went missing (bit rot, a sync gone wrong, an accidental save). Kurator\'s own moves and renames carry the checksum along.'
        : 'Reads each file again and compares it with the checksum recorded. Nothing is changed.' }),
      out),
    buttons: [{ label: 'Stop', onClick: (close) => { if (running) api.inventoryCancel(); else close(); } }],
  });
  try {
    if (mode === 'record') await api.checksumsRecord(ids);
    else await api.checksumsVerify(ids, folder ? [folder] : []);
  } catch (e) {
    running = false;
    d.buttons.Stop.textContent = 'Close';
    setKids(out, el('div', { class: 'err', text: e.message }));
    return;
  }
  const select = (list, what2) => el('button', { class: 'btn small', type: 'button', text: `Select ${what2}`, onclick: () => {
    app.setSelection(new Set(list));
    d.close();
    app.toast(`${plural(list.length, 'file')} selected${list.some((id) => !app.idIndex.has(id)) ? ' (some are not in this view)' : ''}`);
  } });
  follow((st) => setKids(out, ...progress(st)), (st) => {
    running = false;
    d.buttons.Stop.textContent = 'Close';
    const r = st.result || {};
    if (st.error) { setKids(out, el('div', { class: 'err', text: st.error })); return; }
    if (mode === 'record') {
      setKids(out, el('div', { class: r.errors?.length ? 'err' : 'ok', text: `${r.cancelled ? 'Stopped' : 'Done'}: ${plural(r.recorded, 'checksum')} recorded${r.errors?.length ? `, ${fmtNum(r.errors.length)} files could not be read` : ''}` }),
        r.errors?.length ? el('div', { class: 'move-list' }, r.errors.slice(0, 50).map((x) => el('div', { class: 'mv' }, el('span', { class: 'from', text: x.path }), el('span', { class: 'muted small', text: ` ${x.error}` })))) : null);
      app.panel?.show(app.focusIndex);
      return;
    }
    const bad = r.changed_n + r.missing_n;
    const rows = (list, kind) => list.map((x) => el('div', { class: 'mv' }, el('span', { class: kind === 'changed' ? 'err' : 'muted', text: kind === 'changed' ? 'changed ' : 'missing ' }),
      el('span', { class: 'from', text: x.path }), el('span', { class: 'muted small', text: ` recorded ${x.recorded.slice(0, 10)}` })));
    setKids(out,
      el('div', { class: bad ? 'err' : 'ok', text: `${r.cancelled ? 'Stopped. ' : ''}${fmtNum(r.ok)} unchanged`
        + `${r.changed_n ? ` · ${fmtNum(r.changed_n)} changed` : ''}${r.missing_n ? ` · ${fmtNum(r.missing_n)} missing` : ''}`
        + `${r.unrecorded ? ` · ${plural(r.unrecorded, 'file')} without a checksum` : ''}${r.errors?.length ? ` · ${fmtNum(r.errors.length)} unreadable` : ''}` }),
      bad ? el('div', { class: 'move-list' }, rows(r.changed, 'changed'), rows(r.missing, 'missing')) : null,
      el('div', { class: 'row' },
        r.changed_ids?.length ? select(r.changed_ids, 'the changed files') : null,
        r.changed_ids?.length ? el('button', { class: 'btn small', type: 'button', text: 'Accept the changes (record again)', title: 'The changed files are as they should be: record their new checksums',
          onclick: () => { d.close(); openChecksumDialog(app, 'record', { ids: r.changed_ids }); } }) : null,
        r.unrecorded_ids?.length ? el('button', { class: 'btn small', type: 'button', text: `Record the ${plural(r.unrecorded_ids.length, 'file')} without one`,
          onclick: () => { d.close(); openChecksumDialog(app, 'record', { ids: r.unrecorded_ids }); } }) : null),
      r.missing_n ? el('div', { class: 'p-hint small', text: 'Missing files were moved, renamed or deleted outside Kurator (or their drive is not connected).' }) : null);
    app.panel?.show(app.focusIndex);
  });
}
