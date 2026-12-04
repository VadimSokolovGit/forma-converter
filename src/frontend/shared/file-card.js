/** One selected file tile. All user-provided names and messages are escaped. */
import { escape, extension, fileClass, icon, size } from './ui.js';
import {t, errorText} from './i18n.js';

export function fileCard(item, index, count, rotatable, database = false) {
  const name = escape(item.file.name);
  const ext = extension(item.file.name);
  const preview = item.rotatedPreview || item.previewData;
  const dimensions = preview?.kind === 'pdf' ? ` · ${t('files.pages', {count:preview.page_count})}` :
    preview?.pages[0] ? ` · ${preview.pages[0].width} × ${preview.pages[0].height} px` : '';
  return `<div class="file-row" data-no-translate role="listitem" draggable="true" data-file-index="${index}">
    <button type="button" class="file-thumbnail ${fileClass(ext)}" data-preview-input="${index}"
      ${item.preview ? '' : 'disabled'} aria-label="${escape(t('files.previewName', {name:item.file.name}))}">
      ${item.preview ? `<img src="${preview?.pages[0]?.image || item.preview}" alt="" draggable="false">` : icon('document')}
    </button>
    <div class="file-info">
      <strong title="${name}">${name}</strong>
      <small title="${ext.toUpperCase()} · ${size(item.file.size)}${dimensions}">${ext.toUpperCase()} · ${size(item.file.size)}${dimensions}</small>
      ${item.previewLoading ? `<small role="status">${t('files.thumbnailLoading')}</small>` : ''}
      ${item.previewError ? `<small class="preview-unavailable" title="${escape(errorText(item.previewError))}">${t('files.previewUnavailable')}</small>` : ''}
      ${database ? `<button type="button" class="text-button database-open" data-database-file="${escape(item.id)}">${t('database.open')}</button><small>${item.databaseTables ? t('database.selected', {count:item.databaseTables.length}) : t('database.allSelected')}</small>` : ''}
      <div class="input-state" data-input-state="${index}"></div>
    </div>
    ${item.rotation ? `<span class="file-rotation-badge">${item.rotation}°</span>` : ''}
    <div class="file-actions">
      ${rotatable ? `<button type="button" class="icon-button file-rotate" data-rotate="${index}" aria-label="${escape(t('files.rotateName', {name:item.file.name}))}" title="${t('files.rotate')}">${icon('rotate')}</button>` : ''}
      <button type="button" class="icon-button" data-move="${index}" data-direction="-1" ${index === 0 ? 'disabled' : ''} aria-label="${t('files.moveEarlier')}" title="${t('files.moveEarlier')}">${icon('up')}</button>
      <button type="button" class="icon-button" data-move="${index}" data-direction="1" ${index === count - 1 ? 'disabled' : ''} aria-label="${t('files.moveLater')}" title="${t('files.moveLater')}">${icon('down')}</button>
      <button type="button" class="icon-button" data-remove="${index}" aria-label="${escape(t('files.removeName', {name:item.file.name}))}" title="${t('files.remove')}">${icon('close')}</button>
    </div>
  </div>`;
}
