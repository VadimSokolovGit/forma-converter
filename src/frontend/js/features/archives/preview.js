import { desktop } from '../../shared/desktop.js';
import { escape, size, toastMessage, mountIcons, toastError } from '../../shared/ui.js';
import {t, setMessage, setErrorMessage, onLocaleChange} from '../../shared/i18n.js';
import {serverError} from '../../shared/server-errors.js';

const displaySize = bytes => bytes < 1024 ? `${bytes} ${t('units.bytes')}` : size(bytes);

export const isArchive = file => /\.(zip|7z|tar|tgz|gz|bz2|xz)$/i.test(file.name);

export async function openArchivePreview(item, changed) {
  const dialog = document.getElementById('archive-preview');
  if (dialog.open) return;
  const $ = key => document.getElementById('archive-preview-' + key);
  let alive = true, rows = [], files = [], selected = new Set(), controller = new AbortController();
  const disposers = [];
  function on(el, event, callback) { el.addEventListener(event, callback); disposers.push(() => el.removeEventListener(event, callback)); }
  function paint() {
    const query = $('search').value.trim().toLowerCase();
    $('tree').innerHTML = rows.filter(row => !query || row.path.toLowerCase().includes(query)).map(row => {
      const leaves = row.directory ? files.filter(file => file.path.startsWith(row.path + '/')) : [row];
      const count = leaves.filter(file => selected.has(file.path)).length;
      return `<label class="archive-member ${row.directory ? 'directory' : ''}" data-depth="${Math.min(row.path.split('/').length - 1, 8)}"><input type="checkbox" data-archive-path="${escape(row.path)}" ${count && count === leaves.length ? 'checked' : ''} ${!leaves.length ? 'disabled' : ''} ${count && count < leaves.length ? 'data-partial="true"' : ''}><span data-icon="${row.directory ? 'layers' : 'document'}"></span><span class="archive-member-path" data-no-translate>${escape(row.path)}</span><small>${row.directory ? t('archives.folder') : displaySize(row.size)}</small></label>`;
    }).join('');
    mountIcons($('tree'));
    for (const row of $('tree').querySelectorAll('[data-depth]')) row.style.setProperty('--depth', row.dataset.depth);
    for (const box of $('tree').querySelectorAll('[data-partial]')) box.indeterminate = true;
    $('count').textContent = `${selected.size} / ${files.length} · ${displaySize(files.filter(file => selected.has(file.path)).reduce((sum,file) => sum + file.size, 0))}`;
    $('apply').disabled = !selected.size;
    $('all').disabled = !files.length; $('none').disabled = !files.length;
  }
  $('name').textContent = item.file.name; $('search').value = ''; $('tree').replaceChildren();
  setMessage($('message'), 'archives.loading'); $('apply').disabled = true;
  disposers.push(onLocaleChange(() => { if (alive) paint(); }));
  on($('close'), 'click', () => dialog.close());
  on(dialog, 'close', () => { alive = false; controller.abort(); disposers.forEach(dispose => dispose()); });
  on($('search'), 'input', paint);
  on($('all'), 'click', () => { selected = new Set(files.map(file => file.path)); paint(); });
  on($('none'), 'click', () => { selected.clear(); paint(); });
  on($('tree'), 'change', event => {
    const path = event.target.dataset.archivePath;
    if (!path) return;
    const row = rows.find(row => row.path === path);
    for (const file of files.filter(file => row.directory ? file.path.startsWith(path + '/') : file.path === path)) {
      if (event.target.checked) selected.add(file.path); else selected.delete(file.path);
    }
    paint();
  });
  on($('apply'), 'click', () => {
    if (!selected.size) return;
    item.archiveSelection = selected.size === files.length ? null : [...selected];
    item.archiveFileCount = files.length;
    changed(); dialog.close();
  });
  dialog.showModal();
  try {
    let data = item.archiveCatalog;
    if (!data) {
      if (item.file.nativeId) data = await desktop.call('archive_contents', item.file.nativeId);
      else {
        const body = new FormData(); body.append('file', item.file);
        const response = await fetch('/api/archive/contents', {method:'POST', body, signal:controller.signal});
        if (!alive) return;
        if ([404,405].includes(response.status)) {
          setMessage($('message'), 'archives.restart'); toastMessage('archives.restart'); return;
        }
        data = await response.json();
        if (!alive) return;
        if (!response.ok) {
          if (data.detail || data.error_info) throw serverError(data);
          setMessage($('message'), 'archives.readFailed'); toastMessage('archives.readFailed'); return;
        }
      }
      item.archiveCatalog = data;
    }
    if (!alive) return;
    files = data.entries.filter(entry => !entry.directory);
    const nodes = new Map(data.entries.map(entry => [entry.path, entry]));
    for (const entry of data.entries) {
      const parts = entry.path.split('/');
      for (let count = 1; count < parts.length; count++) {
        const path = parts.slice(0, count).join('/');
        if (!nodes.has(path)) nodes.set(path, {path, directory:true, size:0});
      }
    }
    rows = [...nodes.values()].sort((a,b) => a.path.localeCompare(b.path));
    selected = new Set(item.archiveSelection || files.map(file => file.path));
    setMessage($('message'), files.length ? 'archives.loaded' : 'archives.empty');
    paint();
  } catch (error) {
    if (alive) { setErrorMessage($('message'), error); toastError(error); }
  }
}
