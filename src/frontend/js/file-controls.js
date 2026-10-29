/** File selection, reorder/removal and asynchronous previews. */
import { api } from './api.js';
import { desktop } from './desktop.js';
import { showPreview } from './previews.js';
import { prepareFile } from './file-inspection.js';
import { PreviewQueue } from './preview-queue.js';
import { rotatePreview } from './file-rotation.js';
import { inputRecords, progressPresentation } from './input-progress.js';
import { extension, size, toast } from './ui.js';
import { fileCard } from './file-card.js';
const $ = (selector) => document.querySelector(selector);
export function createFilesController(state, renderTargets, setAccept) {
  const pendingFiles = [];
  let draggingItem = null;
  async function refreshRotation(item) {
    const angle = item.rotation || 0;
    const data = item.previewData;
    try {
      const rotated = await rotatePreview(data, angle);
      if (!state.files.includes(item) || angle !== (item.rotation || 0) || data !== item.previewData) return;
      item.rotatedPreview = rotated;
      if (!draggingItem) renderFiles();
    } catch { toast('Не удалось повернуть миниатюру. Поворот файла сохранён для конвертации.'); }
  }
  window.addEventListener('forma:catalogready', () => {
    if (pendingFiles.length) addFiles(pendingFiles.splice(0));
  });
  function updateProgress(job) {
    const records = inputRecords(job);
    state.files.forEach((item) => {
      if (item.conversion?.jobId === job.id) item.conversion.record = records.find((record) => record.index === item.conversion.index);
    });
    paintProgress();
  }
  function trackJob(job, items) {
    items.forEach((item, index) => { if (item) item.conversion = {jobId:job.id, index}; });
    updateProgress(job);
  }
  function paintProgress() {
    $('#file-list').querySelectorAll('[data-input-state]').forEach((slot) => {
      const item = state.files[Number(slot.dataset.inputState)];
      const presentation = progressPresentation(item?.conversion?.record);
      const signature = JSON.stringify(presentation);
      if (slot.dataset.presentation === signature) return;
      slot.dataset.presentation = signature;
      slot.dataset.status = presentation.status;
      slot.hidden = presentation.status === 'selected';
      slot.title = [presentation.label, presentation.description].filter(Boolean).join(' · ');
      slot.replaceChildren();
      const label = document.createElement('span'); label.className = 'input-state-label';
      label.textContent = presentation.label + (presentation.percent != null ? ` · ${presentation.percent}%` : '');
      slot.append(label);
      if (presentation.description) {
        const description = document.createElement('span'); description.className = 'input-state-detail';
        description.textContent = presentation.description; slot.append(description);
      }
    });
  }
  const previewQueue = new PreviewQueue(api.preview, (item, data, error) => {
    item.previewLoading = false;
    item.previewData = data;
    item.preview = data?.pages[0]?.image;
    item.previewError = error;
    if (item.rotation) refreshRotation(item);
    else if (!draggingItem) renderFiles();
  }, (item) => state.files.includes(item));
  function canRotate(item) {
    const ext = extension(item.file.name);
    return ext === 'pdf' || state.catalog?.groups.find((group) => group.id === 'images').extensions.includes(ext);
  }
  function renderFiles() {
    $('#file-counter').textContent = state.files.length
      ? `${state.files.length} / 20 · ${size(state.files.reduce((sum, item) => sum + item.file.size, 0))}`
      : 'До 20 файлов';
    $('#clear-files').hidden = !state.files.length;
    $('#drop-zone').classList.toggle('compact', Boolean(state.files.length));
    $('#file-area').classList.toggle('has-files', Boolean(state.files.length));
    $('#drop-zone strong').textContent = state.files.length ? 'Добавить файлы' : 'Перетащите файлы сюда';
    $('#drop-zone').disabled = state.files.length >= 20;
    $('#file-list').innerHTML = state.files.map((item, index) => fileCard(item, index, state.files.length, canRotate(item))).join('');
    $('#file-list').querySelectorAll('[data-preview-input]').forEach((button) =>
      button.addEventListener('click', async () => {
        const item = state.files[Number(button.dataset.previewInput)];
        if (item?.previewData) showPreview(item.file.name, await rotatePreview(item.previewData, item.rotation || 0),
          async (page, zoom) => rotatePreview(await api.preview(item.file, undefined, page, zoom), item.rotation || 0));
      })
    );
    $('#file-list')
      .querySelectorAll('[data-remove]')
      .forEach((button) =>
        button.addEventListener('click', () => {
          const [removed] = state.files.splice(Number(button.dataset.remove), 1);
          previewQueue.cancel(removed);
          if (removed.file.nativeId) desktop.call('release_inputs', [removed.file.nativeId]).catch(() => {});
          if (removed.preview) URL.revokeObjectURL(removed.preview);
          renderFiles();
        })
      );
    $('#file-list')
      .querySelectorAll('[data-move]')
      .forEach((button) =>
        button.addEventListener('click', () => {
          const index = Number(button.dataset.move),
            next = index + Number(button.dataset.direction);
          [state.files[index], state.files[next]] = [state.files[next], state.files[index]];
          renderFiles();
        })
      );
    $('#file-list').querySelectorAll('[data-rotate]').forEach((button) => button.addEventListener('click', () => {
      const item = state.files[Number(button.dataset.rotate)];
      item.rotation = ((item.rotation || 0) + 90) % 360;
      item.rotatedPreview = null;
      renderFiles();
      if (item.previewData) refreshRotation(item);
      requestAnimationFrame(() => $('#file-list').querySelector(`[data-rotate="${state.files.indexOf(item)}"]`)?.focus({ preventScroll: true }));
    }));
    paintProgress();
    renderTargets();
  }

  async function addFiles(files) {
    if (!state.catalog) { pendingFiles.push(...files); return; }
    if (state.adding) {
      toast('Дождитесь проверки предыдущих файлов.');
      return;
    }
    state.adding = true;
    renderTargets();
    const errors = [];
    $('#upload-error').hidden = true;
    try {
      for (let file of files) {
        if (state.files.length >= 20) {
          errors.push('Можно добавить не больше 20 файлов.');
          break;
        }
        if (!file.size || (!file.nativeId && file.size > 100 * 1024 * 1024)) {
          errors.push(`«${file.name}»: нужен непустой файл до 100 МБ.`);
          continue;
        }
        if (!file.nativeId && state.files.reduce((sum, item) => sum + item.file.size, file.size) > 500 * 1024 * 1024) {
          errors.push('Общий размер файлов не должен превышать 500 МБ.');
          continue;
        }
        if (state.files.length && Boolean(state.files[0].file.nativeId) !== Boolean(file.nativeId)) {
          errors.push('Файлы с диска и изображения из буфера преобразуйте отдельными группами. Сначала очистите список.');
          if (file.nativeId) desktop.call('release_inputs', [file.nativeId]).catch(() => {});
          continue;
        }
        try {
          if (!file.nativeId) file = await prepareFile(file, state.catalog.conversions, api.inspect);
        } catch (error) {
          errors.push(`«${file.name}»: ${error.message}`);
          continue;
        }
        const imageFormats = state.catalog.groups.find((group) => group.id === 'images').extensions;
        const previewLoading = extension(file.name) === 'pdf' || imageFormats.includes(extension(file.name));
        const item = { file, previewLoading, preview: null, previewData: null, previewError: null };
        state.files.push(item);
        renderFiles();
        if (previewLoading) previewQueue.add(item);
        if (extension(file.name) === 'xlsx') {
          item.sheetsLoading = true;
          api.sheets(file).then((result) => { item.sheets = result.sheets; })
            .catch((error) => { item.sheetsError = error.message; })
            .finally(() => { item.sheetsLoading = false; if (state.files.includes(item)) renderTargets(); });
        }
      }
    } finally {
      const unused = files.filter((file) => file.nativeId && !state.files.some((item) => item.file.nativeId === file.nativeId));
      if (unused.length) desktop.call('release_inputs', unused.map((file) => file.nativeId)).catch(() => {});
      state.adding = false;
      $('#upload-error').textContent = errors.join('\n');
      $('#upload-error').hidden = !errors.length;
      renderFiles();
    }
  }

  async function chooseFiles() {
    if (!state.catalog) return;
    if (desktop.enabled) {
      try { receiveNative(await desktop.call('choose_files')); } catch (error) { toast(error.message); }
    } else $('#file-input').click();
  }
  function receiveNative(result) {
    if (result.errors?.length) toast(result.errors.join('\n'));
    if (result.files?.length) addFiles(result.files);
  }
  window.addEventListener('forma:nativefiles', (event) => receiveNative(event.detail));
  $('#drop-zone').addEventListener('click', chooseFiles);
  const fileList = $('#file-list');
  fileList.addEventListener('dragstart', (event) => {
    const card = event.target.closest('[data-file-index]');
    if (!card || event.target.closest('.file-actions')) { event.preventDefault(); return; }
    draggingItem = state.files[Number(card.dataset.fileIndex)];
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('application/x-forma-file', card.dataset.fileIndex);
    card.classList.add('is-dragging');
  });
  fileList.addEventListener('dragover', (event) => {
    if (!draggingItem) return;
    event.preventDefault();
    event.stopPropagation();
    event.dataTransfer.dropEffect = 'move';
    fileList.querySelectorAll('.drop-before, .drop-after').forEach((card) => card.classList.remove('drop-before', 'drop-after'));
    const card = event.target.closest('[data-file-index]');
    if (card && state.files[Number(card.dataset.fileIndex)] !== draggingItem) {
      const rect = card.getBoundingClientRect();
      card.classList.add(event.clientX < rect.x + rect.width / 2 ? 'drop-before' : 'drop-after');
    }
  });
  fileList.addEventListener('drop', (event) => {
    if (!draggingItem) return;
    event.preventDefault();
    event.stopPropagation();
    const card = event.target.closest('[data-file-index]');
    if (card) {
      const target = state.files[Number(card.dataset.fileIndex)];
      const after = card.classList.contains('drop-after');
      if (target !== draggingItem) {
        state.files.splice(state.files.indexOf(draggingItem), 1);
        state.files.splice(state.files.indexOf(target) + Number(after), 0, draggingItem);
      }
    }
    draggingItem = null;
    $('#file-area').classList.remove('dragging');
    renderFiles();
  });
  fileList.addEventListener('dragend', () => {
    draggingItem = null;
    $('#file-area').classList.remove('dragging');
    renderFiles();
  });
  $('#sheet-mode').addEventListener('change', renderTargets);
  $('#ocr-mode').addEventListener('change', renderTargets);
  $('#video-mode').addEventListener('change', renderTargets);
  $('#file-input').addEventListener('change', (event) => {
    addFiles([...event.target.files]);
    event.target.value = '';
    setAccept();
  });
  const dropZone = $('#file-area');
  ['dragenter', 'dragover'].forEach((event) =>
    dropZone.addEventListener(event, (e) => {
      e.preventDefault();
      dropZone.classList.add('dragging');
    })
  );
  ['dragleave', 'drop'].forEach((event) =>
    dropZone.addEventListener(event, (e) => {
      e.preventDefault();
      dropZone.classList.remove('dragging');
    })
  );
  dropZone.addEventListener('drop', (event) => {
    if (state.catalog && !desktop.enabled) addFiles([...event.dataTransfer.files]);
  });
  window.addEventListener('paste', (event) => {
    if ($('#converter-view').hidden) return;
    const pasted = [...(event.clipboardData?.files || [])];
    if (!state.catalog || !pasted.length) return;
    event.preventDefault();
    addFiles(
      pasted.map((file, index) =>
        file.name && file.name !== 'image.png'
          ? file
          : new File([file], `Снимок ${new Date().toLocaleTimeString('ru').replaceAll(':', '-')}-${index + 1}.${(file.type.split('/')[1] || 'png').replace('jpeg', 'jpg')}`, { type: file.type })
      )
    );
  });
  window.addEventListener('dragover', (event) => event.preventDefault());
  window.addEventListener('drop', (event) => event.preventDefault());
  $('#clear-files').addEventListener('click', () => {
    previewQueue.clear();
    state.files.forEach((item) => {
      if (item.preview) URL.revokeObjectURL(item.preview);
    });
    const ids = state.files.map((item) => item.file.nativeId).filter(Boolean);
    if (ids.length) desktop.call('release_inputs', ids).catch(() => {});
    state.files = [];
    renderFiles();
  });
  $('#target-format').addEventListener('change', (event) => {
    state.target = event.target.value;
    renderTargets();
  });
  $('#quality').addEventListener('input', (event) => {
    $('#quality-value').value = `${event.target.value}%`;
  });
  document.querySelectorAll('[data-source]').forEach((button) =>
    button.addEventListener('click', () => {
      if (!state.catalog) return;
      state.target = button.dataset.target;
      setAccept(button.dataset.source.split(','));
      chooseFiles();
    })
  );

  return { renderFiles, addFiles, trackJob, updateProgress };
}
