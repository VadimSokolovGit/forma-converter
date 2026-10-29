/** File cards and native/browser input for compression and archive operations. */
import { api } from './api.js';
import { desktop } from './desktop.js';
import { fileCard } from './file-card.js';
import { rotatePreview } from './file-rotation.js';
import { PreviewQueue } from './preview-queue.js';
import { showPreview } from './previews.js';
import { extension, size, toast } from './ui.js';
import { inputRecords, progressPresentation } from './input-progress.js';

const $ = (id) => document.getElementById(id);
const previewable = new Set(['pdf','jpg','jpeg','png','webp','gif','bmp','tif','tiff','ico','avif','heic','heif','svg','raw','dng','cr2','cr3','nef','nrw','arw','orf','raf','rw2','pef','srw']);
const rotatable = new Set(['pdf','jpg','jpeg','png','webp']);
const maxFile = 100 * 1024 * 1024, maxTotal = 500 * 1024 * 1024;

export function createCompressionFiles(onChange) {
  const items = [];
  const area = $('compression-file-area'), list = $('compression-selection');
  let busy = false, dragged = null;
  const previews = new PreviewQueue(api.preview, (item, data, error) => {
    item.previewLoading = false; item.previewData = data; item.preview = data?.pages[0]?.image; item.previewError = error;
    if (item.rotation) refreshRotation(item); else if (!dragged) render();
  }, (item) => items.includes(item));

  async function refreshRotation(item) {
    const data = item.previewData, angle = item.rotation || 0;
    try {
      const rotated = await rotatePreview(data, angle);
      if (!items.includes(item) || data !== item.previewData || angle !== (item.rotation || 0)) return;
      item.rotatedPreview = rotated;
      if (!dragged) render();
    } catch { toast('Не удалось повернуть миниатюру. Поворот применится при обработке.'); }
  }
  function release(item) {
    previews.cancel(item);
    if (item.file.nativeId) desktop.call('release_inputs', [item.file.nativeId]).catch(() => {});
    if (item.preview?.startsWith('blob:')) URL.revokeObjectURL(item.preview);
  }
  function paintProgress() {
    list.querySelectorAll('[data-input-state]').forEach((slot) => {
      const record = items[Number(slot.dataset.inputState)]?.record;
      slot.hidden = !record;
      if (!record) return;
      const view = progressPresentation(record); slot.dataset.status = view.status;
      slot.title = [view.label, view.description].filter(Boolean).join(' · ');
      slot.replaceChildren();
      const label = document.createElement('span'); label.className = 'input-state-label';
      label.textContent = view.label + (view.percent != null ? ` · ${view.percent}%` : ''); slot.append(label);
      if (view.description) { const detail = document.createElement('span'); detail.className = 'input-state-detail'; detail.textContent = view.description; slot.append(detail); }
    });
  }
  function render() {
    const hasFiles = items.length > 0;
    $('compression-counter').textContent = hasFiles ? `${items.length} / 20 · ${size(items.reduce((n, item) => n + item.file.size, 0))}` : 'До 20 файлов';
    $('compression-clear').hidden = !hasFiles; $('compression-clear').disabled = busy;
    area.classList.toggle('has-files', hasFiles);
    $('compression-drop-zone').classList.toggle('compact', hasFiles);
    $('compression-drop-zone').querySelector('strong').textContent = hasFiles ? 'Добавить файлы' : 'Перетащите файлы сюда';
    $('compression-drop-zone').disabled = busy || items.length >= 20;
    list.innerHTML = items.map((item, index) => fileCard(item, index, items.length,
      $('compression-action').value === 'compress' && rotatable.has(extension(item.file.name)))).join('');
    list.querySelectorAll('[data-preview-input]').forEach(button => button.addEventListener('click', async () => {
      const item = items[Number(button.dataset.previewInput)];
      if (item?.previewData) showPreview(item.file.name, await rotatePreview(item.previewData, item.rotation || 0),
        async (page, zoom) => rotatePreview(await api.preview(item.file, undefined, page, zoom), item.rotation || 0));
    }));
    list.querySelectorAll('[data-remove]').forEach(button => button.addEventListener('click', () => {
      const [item] = items.splice(Number(button.dataset.remove), 1); release(item); render();
    }));
    list.querySelectorAll('[data-move]').forEach(button => button.addEventListener('click', () => {
      const index = Number(button.dataset.move), next = index + Number(button.dataset.direction);
      [items[index], items[next]] = [items[next], items[index]]; render();
    }));
    list.querySelectorAll('[data-rotate]').forEach(button => button.addEventListener('click', () => {
      const item = items[Number(button.dataset.rotate)]; item.rotation = ((item.rotation || 0) + 90) % 360;
      item.rotatedPreview = null; render(); if (item.previewData) refreshRotation(item);
      requestAnimationFrame(() => list.querySelector(`[data-rotate="${items.indexOf(item)}"]`)?.focus({preventScroll:true}));
    }));
    if (busy) {
      list.querySelectorAll('button').forEach(button => { button.disabled = true; });
      list.querySelectorAll('[draggable]').forEach(card => { card.draggable = false; });
    }
    paintProgress(); onChange();
  }
  function add(files, incomingErrors = []) {
    if (busy) {
      const ids = files.map(file => file.nativeId).filter(Boolean);
      if (ids.length) desktop.call('release_inputs', ids).catch(() => {});
      return;
    }
    const errors = [...incomingErrors];
    for (const file of files) {
      let error = '';
      if (items.length >= 20) error = 'Можно добавить не больше 20 файлов.';
      else if (!file.size || (!file.nativeId && file.size > maxFile)) error = `«${file.name}»: нужен непустой файл до 100 МБ.`;
      else if (!file.nativeId && items.reduce((n, item) => n + item.file.size, file.size) > maxTotal) error = 'Общий размер файлов не должен превышать 500 МБ.';
      else if (items.length && Boolean(items[0].file.nativeId) !== Boolean(file.nativeId)) error = 'Файлы с диска и изображения из буфера обрабатывайте отдельными группами.';
      if (error) { errors.push(error); if (file.nativeId) desktop.call('release_inputs', [file.nativeId]).catch(() => {}); continue; }
      const item = {file, rotation:0, previewLoading:previewable.has(extension(file.name)), preview:null, previewData:null, previewError:null};
      items.push(item); render(); if (item.previewLoading) previews.add(item);
    }
    $('compression-error').textContent = errors.join('\n'); $('compression-error').hidden = !errors.length;
    render();
  }
  $('compression-drop-zone').addEventListener('click', async () => {
    if (desktop.enabled) {
      try { const result = await desktop.call('choose_files', true); add(result.files || [], result.errors || []); }
      catch (error) { $('compression-error').textContent = error.message; $('compression-error').hidden = false; }
    } else $('compression-files').click();
  });
  $('compression-files').addEventListener('change', event => { add([...event.target.files]); event.target.value = ''; });
  window.addEventListener('forma:compressionnativefiles', event => add(event.detail.files || [], event.detail.errors || []));
  window.addEventListener('forma:desktopchanged', () => {
    if (desktop.enabled) $('compression-limits').textContent = 'С диска: аудио и видео до 32 ГБ · остальные типы — по памяти';
  });
  window.addEventListener('paste', event => {
    if ($('compression-view').hidden || busy || !event.clipboardData?.files?.length) return;
    event.preventDefault(); add([...event.clipboardData.files]);
  });
  $('compression-clear').addEventListener('click', () => {
    previews.clear(); items.forEach(release); items.length = 0; $('compression-error').hidden = true; render();
  });
  ['dragenter','dragover'].forEach(type => area.addEventListener(type, event => { event.preventDefault(); area.classList.add('dragging'); }));
  ['dragleave','drop'].forEach(type => area.addEventListener(type, event => { event.preventDefault(); area.classList.remove('dragging'); }));
  area.addEventListener('drop', event => { if (!desktop.enabled && !dragged) add([...event.dataTransfer.files]); });
  list.addEventListener('dragstart', event => {
    const card = event.target.closest('[data-file-index]');
    if (busy || !card || event.target.closest('.file-actions')) { event.preventDefault(); return; }
    dragged = items[Number(card.dataset.fileIndex)]; event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('application/x-forma-file', card.dataset.fileIndex); card.classList.add('is-dragging');
  });
  list.addEventListener('dragover', event => {
    if (!dragged) return; event.preventDefault(); event.stopPropagation(); event.dataTransfer.dropEffect = 'move';
    list.querySelectorAll('.drop-before,.drop-after').forEach(card => card.classList.remove('drop-before','drop-after'));
    const card = event.target.closest('[data-file-index]');
    if (card && items[Number(card.dataset.fileIndex)] !== dragged) {
      const rect = card.getBoundingClientRect(); card.classList.add(event.clientX < rect.x + rect.width / 2 ? 'drop-before' : 'drop-after');
    }
  });
  list.addEventListener('drop', event => {
    if (!dragged) return; event.preventDefault(); event.stopPropagation();
    const card = event.target.closest('[data-file-index]');
    if (card) {
      const target = items[Number(card.dataset.fileIndex)];
      if (target !== dragged) { items.splice(items.indexOf(dragged), 1); items.splice(items.indexOf(target) + Number(card.classList.contains('drop-after')), 0, dragged); }
    }
    dragged = null; area.classList.remove('dragging'); render();
  });
  list.addEventListener('dragend', () => { dragged = null; area.classList.remove('dragging'); render(); });
  render();
  return {
    items,
    add,
    setBusy(value) { busy = value; render(); },
    update(job, submitted) {
      const records = inputRecords(job);
      submitted.forEach((item, index) => { item.record = records.find(record => record.index === index); });
      paintProgress();
    },
    resetRotation() {
      items.forEach(item => { item.rotation = 0; item.rotatedPreview = null; }); render();
    },
  };
}
