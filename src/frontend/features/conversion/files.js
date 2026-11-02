import {intakeError} from '../../shared/server-errors.js';
import { editableImage, openImageEditor } from '../images/editor.js';
/** File selection, reorder/removal and asynchronous previews. */
import { api } from '../../shared/api.js';
import { desktop } from '../../shared/desktop.js';
import { showPreview } from '../../shared/previews.js';
import { prepareFile } from '../../shared/file-inspection.js';
import { PreviewQueue } from '../../shared/preview-queue.js';
import { rotatePreview } from '../../shared/file-rotation.js';
import { inputRecords, progressPresentation } from '../../shared/input-progress.js';
import { extension, size, toastMessage, toastError } from '../../shared/ui.js';
import { fileCard } from '../../shared/file-card.js';
import {t, getLocale, onLocaleChange, setMessage, setMessages} from '../../shared/i18n.js';
const $ = (selector) => document.querySelector(selector);
export function createFilesController(state, renderTargets, setAccept, scope) {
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
    } catch { toastMessage('files.rotationConversionFailed'); }
  }
  scope.listen(window, 'forma:catalogready', () => {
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
  const previewQueue = new PreviewQueue(api.preview, (item, data, error, reason) => {
    item.previewLoading = false;
    item.previewData = data;
    item.preview = data?.pages[0]?.image;
    item.previewError = reason || error;
    if (item.rotation) refreshRotation(item);
    else if (!draggingItem) renderFiles();
  }, (item) => state.files.includes(item));
  function canRotate(item) {
    const ext = extension(item.file.name);
    return ext === 'pdf' || state.catalog?.groups.find((group) => group.id === 'images').extensions.includes(ext);
  }
  scope.listen($('#edit-input-files'), 'click', () => {
    if (state.busy || state.adding) return;
    openImageEditor(state.files, async (replacements) => {
      for (const {item, file} of replacements) {
        if (!state.files.includes(item)) continue;
        previewQueue.cancel(item);
        if (item.file.nativeId) desktop.call('release_inputs', [item.file.nativeId]).catch(() => {});
        Object.assign(item, {file, rotation: 0, rotatedPreview: null, preview: null, previewData: null,
          previewLoading: true, previewError: null, conversion: null, edited: true});
        previewQueue.add(item);
      }
      renderFiles();
    });
  });
  function renderFiles() {
    if (!scope.active) return;
    setMessage($('#file-counter'), state.files.length ? 'files.selectionSummary' : 'files.limit', {
      count:state.files.length, size:size(state.files.reduce((sum, item) => sum + item.file.size, 0)),
    });
    $('#clear-files').hidden = !state.files.length;
    $('#edit-input-files').disabled = state.busy || state.adding || !state.files.some(editableImage);
    $('#drop-zone').classList.toggle('compact', Boolean(state.files.length));
    $('#file-area').classList.toggle('has-files', Boolean(state.files.length));
    setMessage($('#drop-zone strong'), state.files.length ? 'files.add' : 'files.drop');
    $('#drop-zone').disabled = state.files.length >= 20;
    $('#file-list').innerHTML = state.files.map((item, index) => fileCard(item, index, state.files.length, canRotate(item))).join('');
    $('#file-list').querySelectorAll('[data-preview-input]').forEach((button) =>
      scope.listen(button, 'click', async () => {
        const item = state.files[Number(button.dataset.previewInput)];
        if (item?.previewData) showPreview(item.file.name, await rotatePreview(item.previewData, item.rotation || 0),
          async (page, zoom) => rotatePreview(await api.preview(item.file, undefined, page, zoom), item.rotation || 0));
      })
    );
    $('#file-list')
      .querySelectorAll('[data-remove]')
      .forEach((button) =>
        scope.listen(button, 'click', () => {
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
        scope.listen(button, 'click', () => {
          const index = Number(button.dataset.move),
            next = index + Number(button.dataset.direction);
          [state.files[index], state.files[next]] = [state.files[next], state.files[index]];
          renderFiles();
        })
      );
    $('#file-list').querySelectorAll('[data-rotate]').forEach((button) => scope.listen(button, 'click', () => {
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

  onLocaleChange(() => { if (!draggingItem) renderFiles(); }, scope);

  async function addFiles(files) {
    if (!state.catalog) { pendingFiles.push(...files); return; }
    if (state.adding) {
      toastMessage('files.waitPrevious');
      return;
    }
    state.adding = true;
    renderTargets();
    const errors = [];
    $('#upload-error').hidden = true;
    try {
      for (let file of files) {
        if (state.files.length >= 20) {
          errors.push({key:'files.tooMany'});
          break;
        }
        if (!file.size || (!file.nativeId && file.size > 100 * 1024 * 1024)) {
          errors.push({key:'files.invalidSize', parameters:{name:file.name}});
          continue;
        }
        if (!file.nativeId && state.files.reduce((sum, item) => sum + item.file.size, file.size) > 500 * 1024 * 1024) {
          errors.push({key:'files.totalExceeded'});
          continue;
        }
        if (state.files.length && Boolean(state.files[0].file.nativeId) !== Boolean(file.nativeId)) {
          errors.push({key:'files.mixedConversion'});
          if (file.nativeId) desktop.call('release_inputs', [file.nativeId]).catch(() => {});
          continue;
        }
        try {
          if (!file.nativeId) file = await prepareFile(file, state.catalog.conversions, api.inspect);
        } catch (error) {
          errors.push({key:'files.namedError', parameters:{name:file.name,message:error}});
          continue;
        }
        if (!scope.active) return;
        const imageFormats = state.catalog.groups.find((group) => group.id === 'images').extensions;
        const previewLoading = extension(file.name) === 'pdf' || imageFormats.includes(extension(file.name));
        const item = { id: crypto.randomUUID(), file, previewLoading, preview: null, previewData: null, previewError: null };
        state.files.push(item);
        renderFiles();
        if (previewLoading) previewQueue.add(item);
        if (extension(file.name) === 'xlsx') {
          item.sheetsLoading = true;
          api.sheets(file).then((result) => { item.sheets = result.sheets; })
            .catch((error) => { item.sheetsError = error; })
            .finally(() => { item.sheetsLoading = false; if (state.files.includes(item)) renderTargets(); });
        }
      }
    } finally {
      const unused = files.filter((file) => file.nativeId && !state.files.some((item) => item.file.nativeId === file.nativeId));
      if (unused.length) desktop.call('release_inputs', unused.map((file) => file.nativeId)).catch(() => {});
      state.adding = false;
      setMessages($('#upload-error'), errors);
      $('#upload-error').hidden = !errors.length;
      renderFiles();
    }
  }

  async function chooseFiles() {
    if (!state.catalog) return;
    if (desktop.enabled) {
      try { receiveNative(await desktop.call('choose_files')); } catch (error) { toastError(error); }
    } else $('#file-input').click();
  }
  function receiveNative(result) {
    if (result.errors?.length) toastError(intakeError(result));
    if (result.files?.length) addFiles(result.files);
  }
  scope.listen(window, 'forma:nativefiles', (event) => receiveNative(event.detail));
  scope.listen($('#drop-zone'), 'click', chooseFiles);
  const fileList = $('#file-list');
  scope.listen(fileList, 'dragstart', (event) => {
    const card = event.target.closest('[data-file-index]');
    if (!card || event.target.closest('.file-actions')) { event.preventDefault(); return; }
    draggingItem = state.files[Number(card.dataset.fileIndex)];
    event.dataTransfer.effectAllowed = 'move';
    event.dataTransfer.setData('application/x-forma-file', card.dataset.fileIndex);
    card.classList.add('is-dragging');
  });
  scope.listen(fileList, 'dragover', (event) => {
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
  scope.listen(fileList, 'drop', (event) => {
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
  scope.listen(fileList, 'dragend', () => {
    draggingItem = null;
    $('#file-area').classList.remove('dragging');
    renderFiles();
  });
  scope.listen($('#sheet-mode'), 'change', renderTargets);
  scope.listen($('#ocr-mode'), 'change', renderTargets);
  scope.listen($('#video-mode'), 'change', renderTargets);
  scope.listen($('#file-input'), 'change', (event) => {
    addFiles([...event.target.files]);
    event.target.value = '';
    setAccept();
  });
  const dropZone = $('#file-area');
  ['dragenter', 'dragover'].forEach((event) =>
    scope.listen(dropZone, event, (e) => {
      e.preventDefault();
      dropZone.classList.add('dragging');
    })
  );
  ['dragleave', 'drop'].forEach((event) =>
    scope.listen(dropZone, event, (e) => {
      e.preventDefault();
      dropZone.classList.remove('dragging');
    })
  );
  scope.listen(dropZone, 'drop', (event) => {
    if (state.catalog && !desktop.enabled) addFiles([...event.dataTransfer.files]);
  });
  scope.listen(window, 'paste', (event) => {
    if ($('#converter-view').hidden) return;
    const pasted = [...(event.clipboardData?.files || [])];
    if (!state.catalog || !pasted.length) return;
    event.preventDefault();
    addFiles(
      pasted.map((file, index) =>
        file.name && file.name !== 'image.png'
          ? file
          : new File([file], t('files.screenshotName', {time:new Date().toLocaleTimeString(getLocale(), {hour12:false}).replaceAll(':', '-'), index:index+1, extension:(file.type.split('/')[1] || 'png').replace('jpeg', 'jpg')}), { type: file.type })
      )
    );
  });
  scope.listen(window, 'dragover', (event) => event.preventDefault());
  scope.listen(window, 'drop', (event) => event.preventDefault());
  scope.listen($('#clear-files'), 'click', () => {
    previewQueue.clear();
    state.files.forEach((item) => {
      if (item.preview) URL.revokeObjectURL(item.preview);
    });
    const ids = state.files.map((item) => item.file.nativeId).filter(Boolean);
    if (ids.length) desktop.call('release_inputs', ids).catch(() => {});
    state.files = [];
    renderFiles();
  });
  scope.listen($('#target-format'), 'change', (event) => {
    state.target = event.target.value;
    renderTargets();
  });
  scope.listen($('#quality'), 'input', (event) => {
    $('#quality-value').value = `${event.target.value}%`;
  });
  document.querySelectorAll('[data-source]').forEach((button) =>
    scope.listen(button, 'click', () => {
      if (!state.catalog) return;
      state.target = button.dataset.target;
      setAccept(button.dataset.source.split(','));
      chooseFiles();
    })
  );

  scope.add(() => {
    previewQueue.clear();
    const ids = state.files.map(item => item.file.nativeId).filter(Boolean);
    if (ids.length) desktop.call('release_inputs', ids).catch(() => {});
    state.files = [];
    $('#file-list').replaceChildren();
  });
  return { renderFiles, addFiles, trackJob, updateProgress };
}
