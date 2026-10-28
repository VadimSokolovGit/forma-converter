import { createShellIntake } from './shell-intake.js';
import { createPdfEditor } from './pdf-editor.js';
import './compression-controls.js';
import { conversionWarnings, warningSummary } from './conversion-warnings.js';
import { createFormatPicker } from './format-picker.js';
import { presetAvailable } from './presets.js';
import { createPresetControls } from './preset-controls.js';
import { createFilesController } from './file-controls.js';
import { createHistoryController } from './history-controls.js';
import { api } from './api.js';
import { desktop } from './desktop.js';
import { targetOptions } from './format-options.js';
import { settingsSummary } from './settings-summary.js';
import { escape, extension, fileClass, fileCount, icon, mountIcons, toast } from './ui.js';

const $ = (selector) => document.querySelector(selector);
const state = {
  catalog: null,
  presets: [],
  preset: '',
  files: [],
  category: 'all',
  target: 'pdf',
  pdfFormatChosen: false,
  active: null,
  activeJob: null,
  jobs: [],
  busy: false,
  adding: false,
  poll: null,
};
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
const labels = {
  pdf: 'документ',
  jpg: 'изображение',
  png: 'изображение',
  webp: 'изображение',
  docx: 'Word',
  xlsx: 'Excel',
  mp3: 'аудио',
  mp4: 'видео',
  json: 'данные',
  svg: 'векторное изображение',
  epub: 'электронная книга',
  fb2: 'электронная книга',
  mobi: 'Kindle',
  azw3: 'Kindle',
  zip: 'архив',
  '7z': 'архив',
  gz: 'TAR.GZ — архив',
  bz2: 'TAR.BZ2 — архив',
  xz: 'TAR.XZ — архив',
};

mountIcons();
const pdfEditor = createPdfEditor();

function showView(view) {
  document.body.classList.toggle('converter-open', view === 'converter');
  document.querySelectorAll('.view').forEach((el) => {
    el.hidden = el.id !== `${view}-view`;
  });
  document
    .querySelectorAll('[data-view]')
    .forEach((el) => el.classList.toggle('active', el.dataset.view === view));
  if (view === 'history') refreshHistory();
}
document
  .querySelectorAll('[data-view]')
  .forEach((el) => el.addEventListener('click', () => showView(el.dataset.view)));

function renderCategories() {
  $('#categories').innerHTML = [{ id: 'all', name: 'Все файлы' }, ...state.catalog.groups]
    .map(
      (group) =>
        `<button type="button" data-category="${group.id}" aria-pressed="${group.id === state.category}" title="Тип файлов: ${group.name}" class="category ${group.id === state.category ? 'selected' : ''}">${icon(categoryIcons[group.id])}${group.name}</button>`
    )
    .join('');
  $('#categories')
    .querySelectorAll('button')
    .forEach((button) =>
      button.addEventListener('click', () => {
        state.category = button.dataset.category;
        state.pdfFormatChosen = false;
        renderCategories();
        setAccept();
        renderTargets();
      })
    );
}

function setAccept(extensions) {
  if (!state.catalog) return;
  const group = state.catalog.groups.find((group) => group.id === state.category);
  const accepted = extensions || (group ? group.extensions : Object.keys(state.catalog.conversions));
  $('#file-input').accept = accepted.map((ext) => `.${ext}`).join(',');
  $('#upload-heading').textContent = group?.name || 'Файлы';
  $('#accepted-formats').textContent = group
    ? `${accepted
        .slice(0, 5)
        .map((ext) => ext.toUpperCase())
        .join(' · ')}${accepted.length > 5 ? ' и другие' : ''}`
    : `${accepted.length} поддерживаемых расширений`;
}

const { renderFiles, addFiles, trackJob, updateProgress } = createFilesController(state, renderTargets, setAccept);
$('#target-format').addEventListener('change', () => {
  state.pdfFormatChosen = $('#target-format').value === 'pdf';
}, {capture: true});
const formatPicker = createFormatPicker((extension) => {
  $('#target-format').value = extension;
  $('#target-format').dispatchEvent(new Event('change'));
});

function renderTargets() {
  if (!state.catalog) return;
  const sources = state.files.map((item) => extension(item.file.name));
  const selectedPreset = allPresets().find((item) => item.id === state.preset);
  const targets = targetOptions(state.catalog, sources, selectedPreset && !sources.length ? 'all' : state.category);
  if (selectedPreset && presetAvailable(selectedPreset, state.catalog, sources) &&
      sources.length && !targets.some((item) => item.extension === selectedPreset.target) &&
      sources.every((source) => ['images', 'video'].some((id) =>
        state.catalog.groups.find((group) => group.id === id).extensions.includes(source)))) {
    targets.push({ extension: selectedPreset.target, available: true });
  }
  if (!targets.some((item) => item.extension === state.target && item.available)) {
    const video = state.catalog.groups.find((group) => group.id === 'video').extensions;
    const audio = state.catalog.groups.find((group) => group.id === 'audio').extensions;
    const preferred =
      state.category === 'video' || (sources.length && sources.every((source) => video.includes(source)))
        ? ['mp4', 'webm', 'mov', 'mkv', 'mp3']
        : state.category === 'audio' || (sources.length && sources.every((source) => audio.includes(source)))
          ? ['mp3', 'm4a', 'wav', 'flac']
          : ['pdf', 'docx', 'xlsx', 'jpg', 'png'];
    state.target =
      preferred.find((extension) => targets.some((item) => item.extension === extension && item.available)) ||
      targets.find((item) => item.available)?.extension ||
      targets[0]?.extension ||
      '';
  }
  $('#target-format').innerHTML = targets.length
    ? targets
        .map(
          (item) =>
            `<option value="${item.extension}" ${item.extension === state.target ? 'selected' : ''} ${!item.available ? 'disabled' : ''}>${item.extension.toUpperCase()}${labels[item.extension] ? ` — ${labels[item.extension]}` : ''}${item.available ? '' : ' · нужен движок'}</option>`
        )
        .join('')
    : '<option value="">Нет общего формата</option>';
  const badge = $('#target-badge');
  badge.textContent = state.target.toUpperCase() || '—';
  badge.className = `format-badge ${fileClass(state.target)}`;
  formatPicker.sync(state.catalog, targets, sources);
  $('#format-trigger').disabled = state.busy || !targets.length;
  const pdfSource = sources.includes('pdf');
  const videoOutput = state.catalog.groups.find((group) => group.id === 'video').extensions.includes(state.target);
  const videoEncode = videoOutput && $('#video-mode').value !== 'copy';
  $('#video-control').hidden = !videoOutput || !sources.length;
  $('#video-encoding-options').hidden = !videoEncode;
  $('#video-encoder-control').hidden = !['mp4', 'mov', 'mkv', 'm4v'].includes(state.target);
  $('#quality-control').hidden = !(['jpg', 'webp', 'avif'].includes(state.target) ||
    (videoEncode && state.target !== 'gif'));
  const audioSettings = ['mp3', 'aac', 'm4a', 'ogg', 'opus', 'wma'].includes(state.target) || videoEncode;
  const dimensions = videoEncode || (state.target === 'gif' && sources.some((source) => state.catalog.groups.find((group) => group.id === 'video').extensions.includes(source)));
  $('#audio-bitrate-control').hidden = !audioSettings;
  $('#video-dimensions-control').hidden = !dimensions;
  $('#media-control').hidden = !sources.length || (!audioSettings && !dimensions);
  $('#dpi-control').hidden = !((pdfSource && ['jpg', 'png', 'webp', 'tiff'].includes(state.target)) ||
    (state.target === 'pdf' && sources.some((source) => imageExtsForDpi().includes(source))));
  const imageExts = state.catalog.groups.find((group) => group.id === 'images').extensions;
  $('#photo-control').hidden = !sources.some(source => imageExts.includes(source)) || !['jpg','png','webp','avif','tiff','bmp','gif','ico','pdf'].includes(state.target);
  $('#photo-background').disabled = !['jpg','bmp','pdf'].includes(state.target);
  $('#photo-background-value').textContent = $('#photo-background').value;
  const recognizesText = ['txt', 'docx'].includes(state.target) &&
    sources.some((source) => source === 'pdf' || imageExts.includes(source));
  $('#ocr-control').hidden = !recognizesText;
  $('#ocr-profile').disabled = $('#ocr-mode').value === 'off';
  const imageOcr = recognizesText && sources.some((source) => imageExts.includes(source));
  $('#ocr-mode option[value="off"]').disabled = imageOcr;
  if (imageOcr && $('#ocr-mode').value === 'off') $('#ocr-mode').value = 'auto';
  $('#resize-control').hidden = !(
    sources.length &&
    sources.every((source) => imageExts.includes(source)) &&
    ['jpg', 'png', 'webp', 'gif', 'bmp', 'tiff', 'avif', 'pdf'].includes(state.target)
  );
  $('#merge-control').hidden = state.target !== 'pdf';
  const xlsx = state.files.filter((item) => extension(item.file.name) === 'xlsx');
  $('#sheet-control').hidden = !xlsx.length || !['csv', 'tsv', 'json'].includes(state.target);
  const previousSheet = $('#sheet-name').value;
  const common = xlsx.length && xlsx.every((item) => item.sheets)
    ? xlsx[0].sheets.filter((name) => xlsx.every((item) => item.sheets.includes(name))) : [];
  $('#sheet-name').innerHTML = '<option value="">Первый лист каждой книги</option>' +
    common.map((name) => `<option value="${escape(name)}">${escape(name)}</option>`).join('');
  $('#sheet-name').value = common.includes(previousSheet) ? previousSheet : '';
  $('#sheet-name').disabled = $('#sheet-mode').value === 'all' || xlsx.some((item) => item.sheetsLoading);
  $('#sheet-help').textContent = xlsx.some((item) => item.sheetsLoading) ? 'Читаем названия листов…'
    : xlsx.some((item) => item.sheetsError) ? xlsx.find((item) => item.sheetsError).sheetsError
      : 'Для группы книг показаны общие названия. Все листы экспортируются с именем книги и листа.';
  $('#csv-control').hidden = !['csv', 'tsv'].includes(state.target) || !sources.length ||
    !sources.every((source) => ['xlsx', 'csv', 'tsv', 'json'].includes(source));
  $('#csv-delimiter-control').hidden = state.target === 'tsv';
  const extraControls = ['sheet', 'csv', 'video', 'media', 'ocr', 'quality', 'dpi', 'resize', 'photo'].filter(
    (name) => !document.querySelector(`#${name}-control`).hidden
  );
  const advanced = $('#advanced-options');
  advanced.hidden = extraControls.length === 0 && state.target !== 'pdf';
  if (advanced.hidden) advanced.open = false;
  const summaryControls = [...extraControls];
  if (!$('#audio-bitrate-control').hidden) summaryControls.push('audio-bitrate');
  if (!$('#video-dimensions-control').hidden) summaryControls.push('video-dimensions');
  $('#settings-summary').textContent = settingsSummary(state.target, currentOptions(), summaryControls);
  $('#bar-file-count').textContent = sources.length ? fileCount(sources.length) : 'Файлы не выбраны';
  $('#bar-format').textContent = state.target === 'jpg' ? 'JPEG' : state.target.toUpperCase() || 'Выберите формат';
  $('#bar-format').disabled = state.busy;
  const selection = JSON.stringify([state.target, state.files.map((item) => [item.file.name, item.file.size])]);
  if (!state.busy && selection !== state.barSelection) {
    $('#convert-caption').textContent = sources.length ? 'Файлы готовы к конвертации.' : 'Добавьте файлы для конвертации.';
  }
  state.barSelection = selection;
  let hint = 'Отдельные файлы или один ZIP для скачивания.';
  if (state.adding) {
    hint = 'Проверяем файлы и определяем формат…';
  } else if (!sources.length) {
    hint = 'Выберите формат и добавьте файлы. Совместимость проверится после загрузки.';
  } else if (!targets.length) {
    hint = 'У этих файлов нет общего выходного формата. Конвертируйте их отдельными группами.';
  } else if (!targets.some((item) => item.available)) {
    hint = 'Нужный движок недоступен. Подробнее — во вкладке «Форматы».';
  } else if (videoOutput) {
    hint = $('#video-mode').value === 'copy'
      ? 'Исходные потоки сохраняются без потери качества. Несовместимый контейнер потребует другого режима.'
      : $('#video-mode').value === 'encode'
        ? 'Видео перекодируется с выбранными качеством и скоростью.'
        : 'Совместимые потоки копируются без перекодирования. В остальных случаях используется кодирование.';
  } else if (recognizesText && $('#ocr-mode').value === 'always') {
    hint = 'OCR всего документа сохраняет редактируемый текст. Таблицы и изображения в этом режиме не восстанавливаются.';
  } else if (pdfSource && state.target === 'docx') {
    hint = 'Восстановление текста, таблиц и изображений. Сложная вёрстка может отличаться.';
    hint += $('#ocr-mode').value === 'off' ? ' OCR выключен.' : ' Сканы распознаются автоматически.';
  } else if (recognizesText) {
    hint = 'OCR распознает русский и английский текст со сканов и фотографий.';
  } else if (state.target === 'pdf') {
    hint = 'Готовый документ для просмотра и печати.';
  }
  $('#format-hint').textContent = hint;
  renderPresets();
  const warnings = conversionWarnings(sources, state.target, currentOptions());
  $('#conversion-warnings').hidden = !warnings.length;
  $('#warning-brief').textContent = warningSummary(sources, state.target, currentOptions());
  const warningKey = JSON.stringify([sources, state.target, warnings]);
  if (warningKey !== state.warningKey) $('#warning-details').open = false;
  state.warningKey = warningKey;
  $('#warning-list').replaceChildren(...warnings.map((warning) => {
    const item = document.createElement('li'); item.textContent = warning; return item;
  }));
  $('#convert-button').disabled =
    state.busy ||
    state.adding ||
    Boolean(selectedPreset && !presetAvailable(selectedPreset, state.catalog, sources)) ||
    !sources.length ||
    !targets.some((item) => item.extension === state.target && item.available);
  $('#convert-button > span:first-child').textContent = state.busy ? 'Обработка…' : 'Конвертировать';
  pdfEditor.update(state.files.map(item => item.file), state.target, state.activeJob, state.category === "pdf" || state.pdfFormatChosen || Boolean(state.preset));
}

// Reserve the bar's actual height, including caption wrapping and system font scaling.
new ResizeObserver(([entry]) => {
  const height = Math.ceil(entry.target.getBoundingClientRect().height);
  if (height) document.documentElement.style.setProperty('--conversion-bar-height', `${height}px`);
}).observe($('#conversion-bar'));
$('#bar-format').addEventListener('click', () => {
  formatPicker.show();
});
$('#advanced-options').addEventListener('toggle', (event) => {
  event.currentTarget.querySelector('.settings-edit').textContent = event.currentTarget.open ? 'Свернуть' : 'Изменить';
});
$('#warning-details').addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && event.currentTarget.open) {
    event.currentTarget.open = false; event.currentTarget.querySelector('summary').focus(); event.preventDefault();
  }
});
document.addEventListener('click', (event) => {
  if (!$('#warning-details').contains(event.target)) $('#warning-details').open = false;
});

function imageExtsForDpi() {
  return state.catalog.groups.find((group) => group.id === 'images').extensions;
}

const { allPresets, currentOptions, renderPresets } = createPresetControls(state, renderTargets);

const { refreshHistory, renderActive, pollJob } = createHistoryController(state, renderTargets, showView, currentOptions, trackJob, updateProgress);

createShellIntake({state, addFiles, renderTargets, showView, resetCategory: () => { state.category = "all"; renderCategories(); setAccept(); }});

function renderFormats() {
  const query = $('#format-search').value.toLowerCase().trim().replace(/^\./, '');
  $('#formats-list').innerHTML =
    state.catalog.groups
      .map((group) => {
        const exts = group.extensions.filter(
          (ext) =>
            ext.includes(query) ||
            state.catalog.conversions[ext]?.some((target) => target.extension.includes(query))
        );
        if (!exts.length) return '';
        return `<details class="format-group panel" ${query ? 'open' : ''}><summary>${icon(categoryIcons[group.id])}<span>${group.name}</span><small>${exts.length}</small></summary>${exts.map((ext) => `<div class="format-mapping"><strong>${ext.toUpperCase()}</strong><span class="mapping-arrow">→</span><div>${state.catalog.conversions[ext].map((target) => `<span class="format-tag ${target.available ? '' : 'unavailable'}" title="${target.available ? 'Доступно' : 'Требуется дополнительный движок'}">${target.extension.toUpperCase()}</span>`).join('')}</div></div>`).join('')}</details>`;
      })
      .join('') || '<p class="empty-state">Подходящие форматы не найдены.</p>';
}
$('#format-search').addEventListener('input', renderFormats);

async function initialize() {
  try {
    state.catalog = await api.formats();
    const extensions = Object.keys(state.catalog.conversions).length;
    const routes = Object.values(state.catalog.conversions).reduce((sum, targets) => sum + targets.length, 0);
    $('#format-summary').textContent = `Расширений: ${extensions} · Направлений конвертации: ${routes}`;
    renderCategories();
    setAccept();
    renderTargets();
    renderFormats();
    window.dispatchEvent(new Event('forma:catalogready'));
    $('#engine-list').innerHTML = Object.entries(state.catalog.engines)
      .map(
        ([key, engine]) =>
          `<div class="engine-card"><span class="status-dot ${engine.available ? '' : 'unavailable'}"></span><div><strong>${escape(engine.name)}</strong><small>${engine.available ? 'Готов к работе' : escape(engine.hint || 'Не установлен')}${['document', 'spreadsheet', 'presentation'].includes(key) ? ` · ${escape({ document: 'документы', spreadsheet: 'таблицы', presentation: 'презентации' }[key])}` : ''}</small></div></div>`
      )
      .join('');
    try { state.presets = await api.presets(); renderPresets(); } catch (error) { toast(error.message); }
    await refreshHistory();
    const running = state.jobs.find((job) => ['running', 'queued', 'cancelling'].includes(job.status));
    if (running) {
      state.active = running.id;
      state.busy = true;
      renderTargets();
      pollJob(running.id);
    }
  } catch (error) {
    toast(`Не удалось подключиться к серверу: ${error.message}`);
    $('#format-hint').textContent = 'Сервер недоступен. Запустите приложение и обновите страницу.';
  }
}
initialize();

