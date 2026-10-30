import {escape, icon} from '../../shared/ui.js';
import {serverText} from '../../shared/server-errors.js';
import {t, onLocaleChange, setMessage} from '../../shared/i18n.js';

const categoryIcons = {
  all: 'grid',
  images: 'image',
  documents: 'document',
  pdf: 'document',
  spreadsheets: 'table',
  presentations: 'layers',
  audio: 'music',
  video: 'video',
  ebooks: 'document',
  archives: 'layers',
};
const purposeKeys = new Set(['images', 'pdf', 'ocr', 'data', 'media', 'markup', 'ebooks',
  'archives', 'document', 'spreadsheet', 'presentation']);
const engineNames = {
  images: 'Pillow', pdf: 'PDFium, pypdf, pdf2docx', ocr: 'Tesseract',
  markup: 'Pandoc', archives: 'py7zr, zipfile, tarfile',
};

export function createCatalogView(scope) {
  const $ = selector => document.querySelector(selector);
  let catalog;
  function renderFormats(preserveExpansion = false) {
    if (!catalog) return;
    const query = $('#format-search').value.toLowerCase().trim().replace(/^\./, '');
    const expanded = new Set([...$('#formats-list').querySelectorAll('details[open]')]
      .filter(() => preserveExpansion)
      .map(element => element.dataset.category));
    $('#formats-list').innerHTML = catalog.groups.map(group => {
      const exts = group.extensions.filter(ext => ext.includes(query) ||
        catalog.conversions[ext]?.some(target => target.extension.includes(query)));
      if (!exts.length) return '';
      const name = categoryIcons[group.id] ? t(`categories.${group.id}`) : group.name;
      return `<details class="format-group panel" data-category="${escape(group.id)}" ${query || expanded.has(group.id) ? 'open' : ''}><summary>${icon(categoryIcons[group.id])}<span>${escape(name)}</span><small>${exts.length}</small></summary>${exts.map(ext => `<div class="format-mapping"><strong>${escape(ext.toUpperCase())}</strong><span class="mapping-arrow">→</span><div>${catalog.conversions[ext].map(target => `<span class="format-tag ${target.available ? '' : 'unavailable'}" title="${t(target.available ? 'engines.available' : 'engines.required')}">${escape(target.extension.toUpperCase())}</span>`).join('')}</div></div>`).join('')}</details>`;
    }).join('') || `<p class="empty-state">${t('settings.empty')}</p>`;
  }

  function render() {
    if (!catalog) return;
    const extensions = Object.keys(catalog.conversions).length;
    const routes = Object.values(catalog.conversions).reduce((sum, targets) => sum + targets.length, 0);
    setMessage($('#format-summary'), 'settings.summary', {extensions, routes});
    const expanded = new Set([...$('#engine-list').querySelectorAll('.engine-card')]
      .filter(element => element.querySelector('details[open]')).map(element => element.dataset.engine));
    $('#engine-list').innerHTML = Object.entries(catalog.engines)
      .map(([key, engine]) => `<div class="engine-card" data-engine="${escape(key)}"><div class="engine-copy"><strong>${escape(engineNames[key] || engine.name)}</strong><p>${t(purposeKeys.has(key) ? `engines.purpose.${key}` : 'engines.fallback')}</p><span class="engine-status ${engine.available ? 'ready' : 'missing'}">${t(engine.available ? 'engines.connected' : 'engines.disconnected')}</span>${!engine.available && engine.hint ? `<details class="engine-connection" ${expanded.has(key) ? 'open' : ''}><summary>${t('engines.connect')}</summary><p>${escape(serverText(engine.hint_info, engine.hint))}</p></details>` : ''}</div></div>`)
      .join('');
    renderFormats(true);
  }

  scope.listen($('#format-search'), 'input', () => renderFormats());
  onLocaleChange(render, scope);
  return {update(value) { catalog = value; render(); }};
}
