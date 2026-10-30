import {t, onLocaleChange, setMessage, setErrorMessage} from '../../shared/i18n.js';
/** Profile controls and option snapshots; application state is provided explicitly. */
import { builtins, defaults, presetAvailable, sameSettings } from './data.js';
import { api } from '../../shared/api.js';
import { escape, extension, toastMessage, toastError } from '../../shared/ui.js';
const $ = (selector) => document.querySelector(selector);
export function createPresetControls(state, renderTargets, scope) {
  const optionFields = {
    color_profile: 'color-profile', photo_metadata: 'photo-metadata', photo_background: 'photo-background',
    quality: 'quality', dpi: 'dpi', max_side: 'max-side', merge: 'merge',
    ocr_language: 'ocr-language', ocr_mode: 'ocr-mode', ocr_profile: 'ocr-profile',
    video_mode: 'video-mode', video_speed: 'video-speed', video_encoder: 'video-encoder',
    audio_bitrate: 'audio-bitrate', video_max_height: 'video-max-height', video_fps: 'video-fps',
    sheet_mode: 'sheet-mode', sheet_name: 'sheet-name',
    csv_delimiter: 'csv-delimiter', csv_encoding: 'csv-encoding',
  };
  function currentOptions() {
    const result = {};
    for (const [key, id] of Object.entries(optionFields)) {
      const field = $(`#${id}`);
      result[key] = key === 'merge' ? state.target === 'pdf' && field.checked :
        ['quality', 'dpi', 'audio_bitrate'].includes(key) ? Number(field.value) :
          ['max_side', 'video_max_height', 'video_fps'].includes(key) ? (field.value ? Number(field.value) : null) :
            key === 'sheet_name' ? field.value || null :
              key === 'csv_delimiter' && field.value === 'tab' ? '\t' : field.value;
    }
    return result;
  }
  function setOptions(options) {
    for (const [key, id] of Object.entries(optionFields)) {
      const value = options[key] ?? defaults[key];
      const field = $(`#${id}`);
      if (key === 'merge') field.checked = value;
      else field.value = key === 'csv_delimiter' && value === '\t' ? 'tab' : String(value ?? '');
    }
    $('#quality-value').value = `${options.quality ?? defaults.quality}%`;
  }
  function allPresets() { return [...builtins, ...state.presets]; }
  function renderPresets() {
    if (!state.catalog) return;
    const sources = state.files.map((item) => extension(item.file.name));
    const chosen = allPresets().find((item) => item.id === state.preset);
    const available = chosen && presetAvailable(chosen, state.catalog, sources);
    const changed = chosen && !sameSettings(chosen, state.target, currentOptions());
    $('#task-preset').innerHTML = `<option value="">${t('profiles.manual')}</option>` +
      [[t('profiles.builtins'), builtins], [t('profiles.custom'), state.presets]].map(([label, presets]) =>
        `<optgroup label="${label}">${presets.map((item) => {
          const compatible = presetAvailable(item, state.catalog, sources);
          return `<option value="${escape(item.id)}" ${compatible ? '' : 'disabled'}>${escape(item.name)}${compatible ? '' : t('profiles.unavailableSuffix')}${item.id === state.preset && changed ? t('profiles.changedSuffix') : ''}</option>`;
        }).join('')}</optgroup>`).join('');
    $('#task-preset').value = state.preset;
    $('#delete-preset').hidden = !state.presets.some((item) => item.id === state.preset);
    $('#save-preset').disabled = !state.target || state.busy || state.adding;
    $('#preset-hint').hidden = !chosen || (available && !changed);
    $('#preset-hint').textContent = chosen
      ? (!available ? t('profiles.unavailable')
        : changed ? t('profiles.changed') : t('profiles.applied'))
      : t('profiles.choose');
    $('#preset-description').hidden = !chosen?.description;
    $('#preset-description').textContent = chosen?.description || '';
  }
  scope.listen($('#task-preset'), 'change', (event) => {
    const preset = allPresets().find((item) => item.id === event.target.value);
    state.preset = preset?.id || '';
    if (preset) {
      state.target = preset.target;
      setOptions(preset.options);
      renderTargets();
      // Sheet lists and conditional controls are now ready.
      setOptions(preset.options);
      renderTargets();
      $('#advanced-options').open = false;
      if (state.target === 'pdf') $('#merge').checked = preset.options.merge;
    }
    renderPresets();
  });
  for (const id of Object.values(optionFields)) {
    scope.listen($(`#${id}`), 'change', renderTargets);
  }
  scope.listen($('#quality'), 'input', renderTargets);
  scope.listen($('#save-preset'), 'click', () => {
    $('#preset-snapshot').textContent = t('profiles.snapshot', {format:state.target.toUpperCase()});
    $('#preset-dialog').showModal();
    $('#preset-error').hidden = true;
    $('#preset-name').focus();
  });
  scope.listen($('#cancel-preset'), 'click', () => {
    $('#preset-dialog').close();
    $('#save-preset').focus();
  });
  scope.listen($('#preset-form'), 'submit', async (event) => {
    event.preventDefault();
    event.stopPropagation();
    if (!$('#preset-name').value.trim()) {
      setMessage($('#preset-error'), 'profiles.nameRequired');
      $('#preset-error').hidden = false;
      $('#preset-name').focus();
      return;
    }
    $('#confirm-preset').disabled = true;
    $('#preset-error').hidden = true;
    try {
      const preset = await api.savePreset({ name: $('#preset-name').value.trim(), target: state.target,
        options: currentOptions() });
      state.presets.push(preset);
      state.preset = preset.id;
      $('#preset-dialog').close();
      $('#preset-name').value = '';
      renderPresets();
      toastMessage('profiles.saved');
    } catch (error) {
      setErrorMessage($('#preset-error'), error);
      $('#preset-error').hidden = false;
    } finally { $('#confirm-preset').disabled = false; }
  });
  scope.listen($('#delete-preset'), 'click', async () => {
    const id = state.preset;
    $('#delete-preset').disabled = true;
    try {
      await api.deletePreset(id);
      state.presets = state.presets.filter((item) => item.id !== id);
      state.preset = '';
      renderPresets();
      toastMessage('profiles.deleted');
    } catch (error) { toastError(error); }
    finally { $('#delete-preset').disabled = false; }
  });

  onLocaleChange(() => {
    renderPresets();
    if ($('#preset-dialog').open) {
      $('#preset-snapshot').textContent = t('profiles.snapshot', {format:state.target.toUpperCase()});
    }
  }, scope);
  return { allPresets, currentOptions, renderPresets };
}
