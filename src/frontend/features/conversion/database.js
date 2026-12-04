import {api} from '../../shared/api.js';
import {t, onLocaleChange, setMessage, setErrorMessage, clearMessage} from '../../shared/i18n.js';
import {escape} from '../../shared/ui.js';

/** Selection belongs to a stable file object, not its position in the queue. */
export function createDatabaseDialog(state, renderFiles, scope) {
  const dialog = document.querySelector('#database-dialog');
  const $ = id => document.querySelector(`#database-${id}`);
  let item = null, data = null, selected = new Set(), request = null, generation = 0, loading = false;
  function paint() {
    if (!item) return;
    const focused = $('tables').contains(document.activeElement) ? document.activeElement : null;
    const focusedId = focused?.id;
    const focusedPreview = focused?.dataset.tablePreview;
    $('name').textContent = item.file.name;
    setMessage($('count'), 'database.selected', {count:selected.size});
    $('apply').disabled = loading || !data || !selected.size || state.busy || !state.files.includes(item);
    $('all').disabled = !data || loading;
    $('none').disabled = !data || loading;
    $('retry').hidden = !$('error').textContent;
    $('tables').innerHTML = data ? data.tables.map((name, index) => `<div class="database-table-choice">
      <input type="checkbox" id="database-choice-${index}" data-table-select="${index}" ${selected.has(name) ? 'checked' : ''}>
      <label for="database-choice-${index}">${escape(name)}</label>
      <button type="button" class="text-button" data-table-preview="${index}" aria-pressed="${name === data.table}">${t('database.preview')}</button>
    </div>`).join('') : '';
    if (focusedId) document.getElementById(focusedId)?.focus();
    else if (focusedPreview !== undefined) $('tables').querySelector(`[data-table-preview="${focusedPreview}"]`)?.focus();
    setMessage($('status'), loading ? 'database.loading' : 'database.rows', {count:data?.preview_limit || 20});
    $('preview').setAttribute('aria-busy', String(loading));
    if (data && !loading) {
      $('preview').innerHTML = `<table><caption>${escape(data.table)}</caption><thead><tr>${data.columns.map(column =>
        `<th scope="col">${escape(column.name)}<small>${escape(column.type || '—')}</small></th>`).join('')}</tr></thead>
        <tbody>${data.rows.map(row => `<tr>${row.map(value => `<td>${escape(value === null ? 'NULL' : String(value))}</td>`).join('')}</tr>`).join('')}</tbody></table>`;
    } else $('preview').replaceChildren();
  }
  async function load(table = null) {
    request?.abort(); request = new AbortController();
    const version = ++generation, file = item;
    loading = true; clearMessage($('error'), ''); $('error').hidden = true; paint();
    try {
      const result = await api.database(file.file, table, request.signal);
      if (!scope.active || version !== generation || item !== file || !state.files.includes(file)) return;
      if (!data) selected = new Set(file.databaseTables ?? result.tables);
      data = result;
    } catch (error) {
      if (version !== generation || error.name === 'AbortError') return;
      setErrorMessage($('error'), error); $('error').hidden = false;
    } finally {
      if (version === generation && item) { loading = false; paint(); }
    }
  }
  function close() { dialog.close(); }
  scope.listen(document.querySelector('#file-list'), 'click', event => {
    const button = event.target.closest('[data-database-file]');
    if (!button || state.busy || state.adding) return;
    const chosen = state.files.find(file => file.id === button.dataset.databaseFile);
    if (!chosen) return;
    item = chosen; data = null; selected = new Set();
    dialog.showModal(); load();
  });
  scope.listen($('tables'), 'change', event => {
    if (!event.target.matches('[data-table-select]') || !data) return;
    const name = data.tables[Number(event.target.dataset.tableSelect)];
    if (event.target.checked) selected.add(name); else selected.delete(name);
    paint();
  });
  scope.listen($('tables'), 'click', event => {
    const button = event.target.closest('[data-table-preview]');
    if (button && data) load(data.tables[Number(button.dataset.tablePreview)]);
  });
  scope.listen($('all'), 'click', () => { selected = new Set(data.tables); paint(); });
  scope.listen($('none'), 'click', () => { selected.clear(); paint(); });
  scope.listen($('retry'), 'click', () => load(data?.table ?? null));
  scope.listen($('apply'), 'click', () => {
    if (!item || !data || !selected.size || state.busy || !state.files.includes(item)) return;
    item.databaseTables = data.tables.filter(name => selected.has(name));
    renderFiles(); close();
  });
  scope.listen($('close'), 'click', close);
  scope.listen($('cancel'), 'click', close);
  scope.listen(dialog, 'close', () => {
    request?.abort(); generation++;
    const id = item?.id; item = null; data = null;
    document.querySelector(`[data-database-file="${id}"]`)?.focus();
  });
  onLocaleChange(paint, scope);
  scope.add(() => { request?.abort(); generation++; if (dialog.open) dialog.close(); });
}
