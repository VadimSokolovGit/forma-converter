/** One selected file tile. All user-provided names and messages are escaped. */
import { escape, extension, fileClass, icon, size } from './ui.js';

export function fileCard(item, index, count, rotatable) {
  const name = escape(item.file.name);
  const ext = extension(item.file.name);
  const preview = item.rotatedPreview || item.previewData;
  const dimensions = preview?.kind === 'pdf' ? ` · ${preview.page_count} стр.` :
    preview?.pages[0] ? ` · ${preview.pages[0].width} × ${preview.pages[0].height} px` : '';
  return `<div class="file-row" role="listitem" draggable="true" data-file-index="${index}">
    <button type="button" class="file-thumbnail ${fileClass(ext)}" data-preview-input="${index}"
      ${item.preview ? '' : 'disabled'} aria-label="Предпросмотр ${name}">
      ${item.preview ? `<img src="${preview?.pages[0]?.image || item.preview}" alt="" draggable="false">` : icon('document')}
    </button>
    <div class="file-info">
      <strong title="${name}">${name}</strong>
      <small title="${ext.toUpperCase()} · ${size(item.file.size)}${dimensions}">${ext.toUpperCase()} · ${size(item.file.size)}${dimensions}</small>
      ${item.previewLoading ? '<small role="status">Готовим миниатюру…</small>' : ''}
      ${item.previewError ? `<small class="preview-unavailable" title="${escape(item.previewError)}">Предпросмотр недоступен</small>` : ''}
      <div class="input-state" data-input-state="${index}"></div>
    </div>
    ${item.rotation ? `<span class="file-rotation-badge">${item.rotation}°</span>` : ''}
    <div class="file-actions">
      ${rotatable ? `<button type="button" class="icon-button file-rotate" data-rotate="${index}" aria-label="Повернуть ${name} на 90°" title="Повернуть на 90°">${icon('rotate')}</button>` : ''}
      <button type="button" class="icon-button" data-move="${index}" data-direction="-1" ${index === 0 ? 'disabled' : ''} aria-label="Переместить раньше" title="Переместить раньше">${icon('up')}</button>
      <button type="button" class="icon-button" data-move="${index}" data-direction="1" ${index === count - 1 ? 'disabled' : ''} aria-label="Переместить позже" title="Переместить позже">${icon('down')}</button>
      <button type="button" class="icon-button" data-remove="${index}" aria-label="Убрать файл ${name}" title="Убрать файл">${icon('close')}</button>
    </div>
  </div>`;
}
