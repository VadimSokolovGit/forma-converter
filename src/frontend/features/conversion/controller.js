import {t, getLocale, setMessage, setErrorMessage, clearMessage} from '../../shared/i18n.js';
import {createCatalogView} from '../settings/catalog.js';
import { createShellIntake } from '../../shared/shell-intake.js';
import { createPdfEditor } from '../pdf/editor.js';
import { conversionWarnings, warningSummary } from './warnings.js';
import { createFormatPicker } from './format-picker.js';
import { presetAvailable } from '../profiles/data.js';
import { createPresetControls } from '../profiles/controls.js';
import { createFilesController } from './files.js';
import { createHistoryController } from '../history/controller.js';
import { api } from '../../shared/api.js';
import { desktop } from '../../shared/desktop.js';
import { targetOptions } from './format-options.js';
import { settingsSummary } from './settings-summary.js';
import { escape, extension, fileClass, icon, mountIcons, toastMessage, toastError } from '../../shared/ui.js';

export function initializeConverter(scope, {receiveCompressionRequest}) {

  const $ = (selector) => document.querySelector(selector);
  const catalogView = createCatalogView(scope);
  const state = {
    catalog: null,
    presets: [],
    preset: '',
    files: [],
    target: 'pdf',
    pdfFormatChosen: false,
    active: null,
    activeJob: null,
    jobs: [],
    busy: false,
    adding: false,
  };
  const labels = {
    pdf: 'conversion.kind.pdf',
    jpg: 'conversion.kind.jpg',
    png: 'conversion.kind.png',
    webp: 'conversion.kind.webp',
    docx: 'conversion.kind.docx',
    xlsx: 'conversion.kind.xlsx',
    mp3: 'conversion.kind.mp3',
    mp4: 'conversion.kind.mp4',
    json: 'conversion.kind.json',
    svg: 'conversion.kind.svg',
    epub: 'conversion.kind.epub',
    fb2: 'conversion.kind.fb2',
    mobi: 'conversion.kind.mobi',
    azw3: 'conversion.kind.azw3',
    zip: 'conversion.kind.zip',
    '7z': 'conversion.kind.7z',
    gz: 'conversion.kind.gz',
    bz2: 'conversion.kind.bz2',
    xz: 'conversion.kind.xz',
  };

  mountIcons();
  const pdfEditor = createPdfEditor(scope);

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
    .forEach((el) => scope.listen(el, 'click', () => showView(el.dataset.view)));

  function setAccept(extensions) {
    if (!state.catalog) return;
    const accepted = extensions || Object.keys(state.catalog.conversions);
    $('#file-input').accept = accepted.map((ext) => `.${ext}`).join(',');
    $('#upload-heading').textContent = t('conversion.files');
  }

  const { renderFiles, addFiles, trackJob, updateProgress } = createFilesController(state, renderTargets, setAccept, scope);
  scope.listen($('#target-format'), 'change', () => {
    state.pdfFormatChosen = $('#target-format').value === 'pdf';
  }, {capture: true});
  const formatPicker = createFormatPicker((extension) => {
    $('#target-format').value = extension;
    $('#target-format').dispatchEvent(new Event('change'));
  }, scope);

  function renderTargets() {
    if (!scope.active) return;
    document.querySelector('#edit-input-files').disabled = state.busy || state.adding || !state.files.some(item => ['png','jpg','jpeg','webp','bmp','tif','tiff','heic','heif','avif','ico'].includes(extension(item.file.name)));
    if (!state.catalog) return;
    const sources = state.files.map((item) => extension(item.file.name));
    const selectedPreset = allPresets().find((item) => item.id === state.preset);
    const targets = targetOptions(state.catalog, sources);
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
        sources.length && sources.every((source) => video.includes(source))
          ? ['mp4', 'webm', 'mov', 'mkv', 'mp3']
          : sources.length && sources.every((source) => audio.includes(source))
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
              `<option value="${item.extension}" ${item.extension === state.target ? 'selected' : ''} ${!item.available ? 'disabled' : ''}>${item.extension.toUpperCase()}${labels[item.extension] ? ` — ${t(labels[item.extension])}` : ''}${item.available ? '' : t('picker.engineRequired')}</option>`
          )
          .join('')
      : `<option value="">${t('conversion.noCommon')}</option>`;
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
    $('#sheet-name').innerHTML = `<option value="" data-i18n="sheets.first">${t('sheets.first')}</option>` +
      common.map((name) => `<option value="${escape(name)}">${escape(name)}</option>`).join('');
    $('#sheet-name').value = common.includes(previousSheet) ? previousSheet : '';
    $('#sheet-name').disabled = $('#sheet-mode').value === 'all' || xlsx.some((item) => item.sheetsLoading);
    if (xlsx.some(item => item.sheetsLoading)) setMessage($('#sheet-help'), 'sheets.loading');
    else if (xlsx.some(item => item.sheetsError)) setErrorMessage($('#sheet-help'), xlsx.find(item => item.sheetsError).sheetsError);
    else setMessage($('#sheet-help'), 'sheets.common');
    $('#csv-control').hidden = !['csv', 'tsv'].includes(state.target) || !sources.length ||
      !sources.every((source) => ['xlsx', 'csv', 'tsv', 'json'].includes(source));
    $('#csv-delimiter-control').hidden = state.target === 'tsv';
    const extraControls = ['sheet', 'csv', 'video', 'media', 'ocr', 'quality', 'dpi', 'resize', 'photo'].filter(
      (name) => !document.querySelector(`#${name}-control`).hidden
    );
    const advanced = $('#advanced-options');
    advanced.hidden = extraControls.length === 0;
    if (advanced.hidden) advanced.open = false;
    const summaryControls = [...extraControls];
    if (!$('#audio-bitrate-control').hidden) summaryControls.push('audio-bitrate');
    if (!$('#video-dimensions-control').hidden) summaryControls.push('video-dimensions');
    $('#settings-summary').textContent = settingsSummary(state.target, currentOptions(), summaryControls);
    const selection = JSON.stringify([state.target, state.files.map((item) => [item.file.name, item.file.size])]);
    if (!state.busy && selection !== state.barSelection) {
      setMessage($('#convert-caption'), sources.length ? 'conversion.ready' : 'conversion.addFiles');
    }
    state.barSelection = selection;
    let hint = '';
    if (state.adding) {
      hint = t('conversion.checking');
    } else if (!sources.length) {
      hint = '';
    } else if (!targets.length) {
      hint = t('conversion.noCommonHint');
    } else if (!targets.some((item) => item.available)) {
      hint = t('conversion.engineHint');
    } else if (recognizesText && $('#ocr-mode').value === 'always') {
      hint = t('conversion.ocrAllHint');
    } else if (pdfSource && state.target === 'docx') {
      hint = t('conversion.pdfWordHint');
      hint += $('#ocr-mode').value === 'off' ? t('conversion.ocrOffSuffix') : t('conversion.ocrAutoSuffix');
    } else if (recognizesText) {
      hint = t('conversion.ocrHint');
    } else if (state.target === 'pdf') {
      hint = '';
    }
    clearMessage($('#format-hint'), hint);
    $('#format-hint').hidden = !hint;
    renderPresets();
    const warnings = conversionWarnings(sources, state.target, currentOptions());
    $('#conversion-warnings').hidden = !warnings.length;
    $('#warning-brief').textContent = warningSummary(sources, state.target, currentOptions());
    const warningKey = JSON.stringify([sources, state.target, warnings]);
    if (warningKey !== state.warningKey && state.warningLocale === getLocale()) $('#warning-details').open = false;
    state.warningLocale = getLocale();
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
    setMessage($('#convert-button > span:first-child'), state.busy ? 'conversion.processing' : 'conversion.submit');
    pdfEditor.update(state.files.map(item => item.file), state.target, state.activeJob, state.pdfFormatChosen || Boolean(state.preset));
  }

  scope.listen($('#advanced-options'), 'toggle', (event) => {
    setMessage(event.currentTarget.querySelector('.settings-edit'), event.currentTarget.open ? 'conversion.collapse' : 'conversion.edit');
  });
  scope.listen($('#warning-details'), 'keydown', (event) => {
    if (event.key === 'Escape' && event.currentTarget.open) {
      event.currentTarget.open = false; event.currentTarget.querySelector('summary').focus(); event.preventDefault();
    }
  });
  scope.listen(document, 'click', (event) => {
    if (!$('#warning-details').contains(event.target)) $('#warning-details').open = false;
  });

  function imageExtsForDpi() {
    return state.catalog.groups.find((group) => group.id === 'images').extensions;
  }

  const { allPresets, currentOptions, renderPresets } = createPresetControls(state, renderTargets, scope);

  const { refreshHistory, renderActive, pollJob } = createHistoryController(state, renderTargets, showView, currentOptions, trackJob, updateProgress, scope);

  createShellIntake({scope, receiveCompressionRequest, state, addFiles, renderTargets, showView, resetCategory: () => setAccept()});

  async function initialize() {
    try {
      state.catalog = await api.formats();
      if (!scope.active) return;
      setAccept();
      renderTargets();
      catalogView.update(state.catalog);
      window.dispatchEvent(new Event('forma:catalogready'));
      try { state.presets = await api.presets(); if (scope.active) renderPresets(); } catch (error) { toastError(error); }
      await refreshHistory();
      if (!scope.active) return;
      const running = state.jobs.find((job) => ['running', 'queued', 'cancelling'].includes(job.status));
      if (running) {
        state.active = running.id;
        state.busy = true;
        renderTargets();
        pollJob(running.id);
      }
    } catch (error) {
      if (!scope.active) return;
      toastMessage('conversion.serverError', {message:error});
      $('#format-hint').hidden = false;
      setMessage($('#format-hint'), 'conversion.serverUnavailable');
    }
  }
  renderFiles();
  initialize();



}
