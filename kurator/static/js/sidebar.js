// Left sidebar: Pinned folders, Library tree, Tags, and a file-system browser for any folder.

import { api } from './api.js';
import { ask } from './dialog.js';
import { pickFolder } from './folderpick.js';
import { el, fmtNum, prefs } from './util.js';

function section(key, title, ...extra) {
  const body = el('div', { class: 'sec-body' });
  const head = el('div', { class: 'side-title' }, el('span', { class: 'chev' }), el('span', { text: title }), ...extra);
  const box = el('div', { class: 'side-sec' }, head, body);
  const collapsed = prefs.get('side.collapsed', {});
  box.classList.toggle('collapsed', !!collapsed[key]);
  head.addEventListener('click', (e) => {
    if (e.target.closest('button')) return;
    box.classList.toggle('collapsed');
    const c = prefs.get('side.collapsed', {});
    c[key] = box.classList.contains('collapsed');
    prefs.set('side.collapsed', c);
  });
  return { box, body };
}

export class Sidebar {
  constructor(root, app) {
    this.root = root;
    this.app = app;
    this.expanded = new Set(prefs.get('tree.expanded', []));
    this.pins = [];
    this.nodes = [];
    this.roots = [];

    this.pinSec = section('pins', 'Pinned');
    this.viewSec = section('views', 'Saved views');
    this.views = [];
    this.libSec = section('lib', 'Library');
    this.tagSec = section('tags', 'Tags', el('button', { class: 'mini', title: 'New tag', text: '+', onclick: () => app.tags.editDialog(null) }));
    this.fsSec = section('fs', 'Browse');

    // Add / Open: a typed or pasted path is used at once; with the field empty the button opens the
    // folder picker ("Add…", "Open…").
    this.input = el('input', { type: 'text', placeholder: 'Paste a path, or Add…', spellcheck: 'false' });
    this.msg = el('div', { class: 'side-msg' });
    this.libTree = el('div', { class: 'tree' });
    this.addBtn = el('button', { class: 'btn', type: 'submit' });
    this.libSec.body.append(this.libTree,
      el('form', { class: 'add-root', onsubmit: async (e) => {
        e.preventDefault();
        if (this.input.value.trim()) { this.addRoot(); return; }
        const p = await pickFolder(app, { title: 'Add a folder to the library (with its subfolders)', use: 'Add to library' });
        if (p) this.addRoot(p);
      } }, this.input, this.addBtn), this.msg);

    this.fsTree = el('div', { class: 'tree' });
    this.fsInput = el('input', { type: 'text', placeholder: 'Paste a path, or Open…', spellcheck: 'false' });
    this.openBtn = el('button', { class: 'btn', type: 'submit' });
    this.fsSec.body.append(
      el('form', { class: 'add-root', onsubmit: async (e) => {
        e.preventDefault();
        const typed = this.fsInput.value.trim();
        const p = typed || await pickFolder(app, { start: app.query.folder || '', title: 'Open a folder (it is browsed, not added to the library)', use: 'Open' });
        if (p) { app.openPath(p); this.fsInput.value = ''; this.paintFieldButtons(); }
      } }, this.fsInput, this.openBtn),
      this.fsTree);
    this.input.addEventListener('input', () => this.paintFieldButtons());
    this.fsInput.addEventListener('input', () => this.paintFieldButtons());
    this.paintFieldButtons();
    this.fsChildren = new Map();   // path -> [{name, path}]
    this.fsOpen = new Set();

    this.root.append(this.pinSec.box, this.viewSec.box, this.libSec.box, this.tagSec.box, this.fsSec.box);
    this.loadPins();
    this.loadViews();
    this.loadPlaces();
  }

  get tagContainer() { return this.tagSec.body; }

  /** "Add" / "Open" with a path in the field; "Add…" / "Open…" (the folder picker) when it is empty. */
  paintFieldButtons() {
    const paint = (input, btn, verb, what) => {
      const p = input.value.trim();
      btn.textContent = p ? verb : `${verb}…`;
      btn.title = p ? `${verb} ${p}` : `Browse for a folder to ${what} - or type / paste its path in the field`;
    };
    paint(this.input, this.addBtn, 'Add', 'add to the library (with its subfolders)');
    paint(this.fsInput, this.openBtn, 'Open', 'open without adding it to the library');
  }

  // ------------------------------------------------------------ saved views
  async loadViews(list) {
    try { this.views = list || await api.views(); } catch { return; }
    this.renderViews();
  }

  renderViews() {
    const rows = this.views.map((v) => el('div', { class: 'node' + (this.app.activeView === v.id ? ' active' : ''), title: this.describeView(v.query),
      onclick: () => this.app.openSavedView(v) },
    el('span', { class: 'tw', text: '⌕' }), el('span', { class: 'nm fit', text: v.name }),
    el('span', { class: 'rm', title: 'Delete this saved view', text: '×', onclick: async (e) => { e.stopPropagation(); this.loadViews(await api.deleteView(v.id)); } })));
    if (!rows.length) rows.push(el('div', { class: 'p-hint small', text: 'Set up filters, then ☆ Save view in the path bar.' }));
    this.viewSec.body.replaceChildren(...rows);
  }

  describeView(q) {
    const t = this.app.tags;
    const name = (id) => t.byId.get(+id)?.name || '?';
    const parts = [];
    if (q.project) parts.push(`project ${name(q.project)}`);
    if (q.folder) parts.push(`in ${q.folder}`);
    if (q.tag) parts.push(String(q.tag).split(',').map(name).join(' + '));
    if (q.exclude) parts.push('not ' + String(q.exclude).split(',').map(name).join(', '));
    if (q.missing) parts.push(`no ${q.missing}`);
    if (q.ext) parts.push(String(q.ext).split(',').slice(0, 6).join(' '));
    if (q.q) parts.push(`"${q.q}"`);
    if (q.dupes) parts.push('duplicates');
    if (q.similar) parts.push('similar images');
    if (q.guessed) parts.push('guessed dates');
    return parts.join(' · ') || 'everything';
  }

  // ---------------------------------------------------------------- pins
  async loadPins() {
    try { this.pins = await api.pins(); } catch { this.pins = []; }
    this.renderPins();
    this.app.renderPathBar();
  }

  isPinned(path) { return this.pins.includes(path); }

  /** The read-only library folder holding path (archives: Kurator changes nothing there), or null. */
  readOnlyRoot(path) {
    const sep = /\\/.test(path) ? '\\' : '/';
    return (this.roots || []).find((r) => r.readonly && (path === r.path || path.startsWith(r.path.replace(/[\\/]$/, '') + sep))) || null;
  }

  isReadOnly(path) { return !!this.readOnlyRoot(path); }

  async togglePin(path) {
    const next = this.isPinned(path) ? this.pins.filter((p) => p !== path) : [...this.pins, path];
    try { this.pins = await api.setPins(next); } catch (e) { this.app.toast(e.message); return; }
    this.renderPins();
    this.renderLibrary();
    this.app.renderPathBar();
  }

  renderPins() {
    const cur = this.app.query.folder;
    const rows = this.pins.map((p) => {
      const name = p.split(/[\\/]/).filter(Boolean).pop() || p;
      return el('div', { class: 'node' + (cur === p ? ' active' : ''), title: p, 'data-folder': p, onclick: () => this.app.openPath(p) },
        el('span', { class: 'tw', text: '★' }), el('span', { class: 'nm', text: name }),
        el('span', { class: 'rm', title: 'Unpin', text: '×', onclick: (e) => { e.stopPropagation(); this.togglePin(p); } }));
    });
    if (!rows.length) rows.push(el('div', { class: 'p-hint small', text: 'Pin folders with ☆ for quick access.' }));
    this.pinSec.body.replaceChildren(...rows);
  }

  // ------------------------------------------------------------- library
  async refresh(roots) {
    this.roots = (roots || this.roots).filter((r) => r.kind !== 'browse');
    try { this.nodes = await api.folders(this.app.query.project); } catch { return; }
    this.renderLibrary();
  }

  render() { this.renderLibrary(); this.renderPins(); }

  pinButton(path) {
    const on = this.isPinned(path);
    return el('span', { class: 'pin' + (on ? ' on' : ''), title: on ? 'Unpin' : 'Pin', text: on ? '★' : '☆',
      onclick: (e) => { e.stopPropagation(); this.togglePin(path); } });
  }

  renderLibrary() {
    const byParent = new Map();
    for (const n of this.nodes) {
      const k = n.parent ?? '';
      if (!byParent.has(k)) byParent.set(k, []);
      byParent.get(k).push(n);
    }
    const current = this.app.query.folder || null;
    const total = this.nodes.filter((n) => n.parent == null).reduce((a, n) => a + n.total, 0);
    const proj = this.app.query.project && this.app.projects?.current;
    const all = el('div', { class: 'node' + (current === null ? ' active' : ''), onclick: () => this.app.setFolder(null) },
      el('span', { class: 'tw' }), el('span', { class: 'nm', text: proj ? `All of ${proj.name}` : 'All library items' }), el('span', { class: 'ct', text: fmtNum(total) }));
    const build = (n, depth) => {
      if (proj && !n.total) return [];   // project mode: only folders that hold project files
      const kids = (byParent.get(n.path) || []).filter((k) => !proj || k.total);
      const open = this.expanded.has(n.path) || (n.parent == null && !this.expanded.has('!' + n.path));
      const isRoot = n.parent == null;
      const row = el('div', {
        class: 'node' + (current === n.path ? ' active' : '') + (isRoot ? ' rootnode' : ''),
        style: { paddingLeft: `${6 + depth * 14}px` }, title: n.path, 'data-folder': n.path,
        onclick: () => this.app.setFolder(n.path),
      },
      el('span', { class: 'tw' + (kids.length ? '' : ' none'), text: kids.length ? (open ? '▾' : '▸') : '', onclick: (e) => { e.stopPropagation(); this.toggle(n, open); } }),
      el('span', { class: 'nm', text: n.name }),
      isRoot && this.isReadOnly(n.path) ? el('span', { class: 'ro-badge', text: 'read-only', title: 'Read-only: Kurator changes nothing in this folder (right-click to change)' }) : null,
      this.pinButton(n.path),
      el('span', { class: 'ct', text: fmtNum(n.total) }),
      isRoot ? el('span', { class: 'rm', title: 'Remove from library (files on disk are not touched)', text: '×', onclick: (e) => { e.stopPropagation(); this.removeRoot(n.path); } }) : null);
      const out = [row];
      if (open) for (const k of kids) out.push(...build(k, depth + 1));
      return out;
    };
    const rows = [all];
    const dupes = this.app.tags?.duplicates || 0;
    if (dupes) rows.push(el('div', { class: 'node' + (this.app.query.dupes ? ' active' : ''), title: 'The same file in more than one folder (exact copies), shown next to each other',
      onclick: () => this.app.setDupes(!this.app.query.dupes) },
    el('span', { class: 'tw', text: '⧉' }), el('span', { class: 'nm', text: 'Duplicates' }), el('span', { class: 'ct', text: fmtNum(dupes) })));
    rows.push(el('div', { class: 'node' + (this.app.query.similar ? ' active' : ''), title: 'Pictures that look nearly the same: resized, re-saved, slightly edited, exported twice…',
      onclick: () => this.app.setSimilar(this.app.query.similar ? 0 : 8) },
    el('span', { class: 'tw', text: '≈' }), el('span', { class: 'nm', text: 'Similar images' })));
    for (const r of byParent.get('') || []) rows.push(...build(r, 0));
    if (!this.nodes.length) rows.push(el('div', { class: 'p-hint small', text: 'Add a folder with your images below, or open any folder under Browse.' }));
    this.libTree.replaceChildren(...rows);
  }

  toggle(n, open) {
    if (n.parent == null) {
      if (open) this.expanded.add('!' + n.path); else this.expanded.delete('!' + n.path);
    } else if (open) this.expanded.delete(n.path); else this.expanded.add(n.path);
    prefs.set('tree.expanded', [...this.expanded]);
    this.renderLibrary();
  }

  async addRoot(path, { create = false } = {}) {
    const p = (path ?? this.input.value).trim();
    if (!p) return;
    this.msg.textContent = '';
    try {
      const r = await api.addRoot(p, create);
      this.input.value = '';
      this.paintFieldButtons();
      await this.app.refreshState();
      this.app.toast(`Added to library: ${r.path}`);
      return r;
    } catch (e) {
      this.msg.textContent = e.message;
      this.app.toast(e.message);
    }
  }

  async removeRoot(path) {
    const r = this.roots.find((x) => x.path === path);
    if (!r) return;
    if (!(await ask(`Remove "${path}" from the library?\n\nOnly the catalog entry is removed - your files stay on disk. Tags are remembered and come back if you add the folder again.`, { ok: 'Remove' }))) return;
    await api.removeRoot(r.id);
    if (this.app.query.folder && (this.app.query.folder + '').startsWith(path)) this.app.setFolder(null);
    this.app.refreshState();
  }

  // ---------------------------------------------------------- browse fs
  async loadPlaces() {
    let p;
    try { p = await api.places(); } catch { return; }
    this.places = [...p.places, ...p.drives.map((d) => ({ ...d, drive: true }))];
    this.renderFs();
  }

  async toggleFs(path) {
    if (this.fsOpen.has(path)) { this.fsOpen.delete(path); this.renderFs(); return; }
    this.fsOpen.add(path);
    if (!this.fsChildren.has(path)) {
      try { this.fsChildren.set(path, (await api.listDir(path)).dirs); } catch (e) { this.app.toast(e.message); this.fsOpen.delete(path); }
    }
    this.renderFs();
  }

  renderFs() {
    if (!this.places) return;
    const cur = this.app.query.folder;
    const rows = [];
    const build = (n, depth, label) => {
      const open = this.fsOpen.has(n.path);
      const kids = this.fsChildren.get(n.path);
      rows.push(el('div', { class: 'node' + (cur === n.path ? ' active' : ''), style: { paddingLeft: `${6 + depth * 14}px` }, title: n.path, 'data-folder': n.path,
        onclick: () => this.app.openPath(n.path) },
      el('span', { class: 'tw' + (kids && !kids.length ? ' none' : ''), text: kids && !kids.length ? '' : (open ? '▾' : '▸'), onclick: (e) => { e.stopPropagation(); this.toggleFs(n.path); } }),
      el('span', { class: 'nm' + (n.drive ? ' drive' : ''), text: label || n.name }),
      this.pinButton(n.path)));
      if (open && kids) for (const k of kids) build(k, depth + 1);
    };
    for (const p of this.places) build(p, 0, p.name);
    this.fsTree.replaceChildren(...rows);
  }
}
