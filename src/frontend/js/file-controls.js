/** File selection, reorder/removal and asynchronous previews. */
import { api } from './api.js';
import { desktop } from './desktop.js';
import { showPreview } from './previews.js';
import { prepareFile } from './file-inspection.js';
import { PreviewQueue } from './preview-queue.js';
import { inputRecords, progressPresentation } from './input-progress.js';
import { escape, extension, fileClass, icon, size, toast } from './ui.js';
const $ = (selector) => document.querySelector(selector);
export function createFilesController(state, renderTargets, setAccept) {
  const pendingFiles = [];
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
    renderFiles();
  }, (item) => state.files.includes(item));
  function renderFiles() {
    $('#file-counter').textContent = state.files.length
      ? `${state.files.length} / 20 · ${size(state.files.reduce((sum, item) => sum + item.file.size, 0))}`
      : 'До 20 файлов';
    $('#clear-files').hidden = !state.files.length;
    $('#drop-zone').classList.toggle('compact', Boolean(state.files.length));
    $('#file-list').innerHTML = state.files
      .map(
        (item, index) =>
          `<div class="file-row"><button type="button" class="file-thumbnail ${fileClass(extension(item.file.name))}" data-preview-input="${index}" ${item.preview ? '' : 'disabled'} aria-label="Предпросмотр ${escape(item.file.name)}">${item.preview ? `<img src="${item.preview}" alt="">` : icon('document')}</button><div class="file-info"><strong title="${escape(item.file.name)}">${escape(item.file.name)}</strong><small>${extension(item.file.name).toUpperCase()} · ${size(item.file.size)}${item.previewData?.kind === 'pdf' ? ` · ${item.previewData.page_count} стр.` : item.previewData ? ` · ${item.previewData.pages[0].width} × ${item.previewData.pages[0].height} px` : ''}</small>${item.previewLoading ? '<small role="status">Готовим миниатюру…</small>' : ''}${item.previewError ? `<small class="preview-unavailable" title="${escape(item.previewError)}">Предпросмотр недоступен</small>` : ''}<div class="input-state" data-input-state="${index}"></div></div><div class="file-actions"><button class="icon-button" data-move="${index}" data-direction="-1" ${index === 0 ? 'disabled' : ''} aria-label="Переместить выше">${icon('up')}</button><button class="icon-button" data-move="${index}" data-direction="1" ${index === state.files.length - 1 ? 'disabled' : ''} aria-label="Переместить ниже">${icon('down')}</button><button class="icon-button" data-remove="${index}" aria-label="Убрать файл ${escape(item.file.name)}">${icon('close')}</button></div></div>`
      )
      .join('');
    $('#file-list').querySelectorAll('[data-preview-input]').forEach((button) =>
      button.addEventListener('click', () => {
        const item = state.files[Number(button.dataset.previewInput)];
        if (item?.previewData) showPreview(item.file.name, item.previewData,
          (page, zoom) => api.preview(item.file, undefined, page, zoom));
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
  $('#sheet-mode').addEventListener('change', renderTargets);
  $('#ocr-mode').addEventListener('change', renderTargets);
  $('#video-mode').addEventListener('change', renderTargets);
  $('#file-input').addEventListener('change', (event) => {
    addFiles([...event.target.files]);
    event.target.value = '';
    setAccept();
  });
  const dropZone = $('#drop-zone');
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
