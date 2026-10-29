/** Profile controls and option snapshots; application state is provided explicitly. */
import { builtins, defaults, presetAvailable, sameSettings } from './presets.js';
import { api } from './api.js';
import { escape, extension, toast } from './ui.js';
const $ = (selector) => document.querySelector(selector);
export function createPresetControls(state, renderTargets) {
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
    $('#task-preset').innerHTML = '<option value="">Вручную</option>' +
      [['Готовые задачи', builtins], ['Мои профили', state.presets]].map(([label, presets]) =>
        `<optgroup label="${label}">${presets.map((item) => {
          const compatible = presetAvailable(item, state.catalog, sources);
          return `<option value="${escape(item.id)}" ${compatible ? '' : 'disabled'}>${escape(item.name)}${compatible ? '' : ' · недоступно'}${item.id === state.preset && changed ? ' · изменён' : ''}</option>`;
        }).join('')}</optgroup>`).join('');
    $('#task-preset').value = state.preset;
    $('#delete-preset').hidden = !state.presets.some((item) => item.id === state.preset);
    $('#save-preset').disabled = !state.target || state.busy || state.adding;
    $('#preset-hint').hidden = !chosen || (available && !changed);
    $('#preset-hint').textContent = chosen
      ? (!available ? 'Профиль не подходит к выбранным файлам или нужен дополнительный движок. Выберите другой профиль. '
        : changed ? 'Параметры изменены. Можно сохранить новый профиль.' : 'Настройки профиля применены.')
      : 'Выберите готовую задачу или настройте параметры.';
    $('#preset-description').hidden = !chosen?.description;
    $('#preset-description').textContent = chosen?.description || '';
  }
  $('#task-preset').addEventListener('change', (event) => {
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
    $(`#${id}`).addEventListener('change', renderTargets);
  }
  $('#quality').addEventListener('input', renderTargets);
  $('#save-preset').addEventListener('click', () => {
    $('#preset-form').hidden = false;
    $('#preset-error').hidden = true;
    $('#preset-name').focus();
  });
  $('#cancel-preset').addEventListener('click', () => {
    $('#preset-form').hidden = true;
    $('#save-preset').focus();
  });
  $('#preset-form').addEventListener('submit', async (event) => {
    event.preventDefault();
    $('#confirm-preset').disabled = true;
    $('#preset-error').hidden = true;
    try {
      const preset = await api.savePreset({ name: $('#preset-name').value.trim(), target: state.target,
        options: currentOptions() });
      state.presets.push(preset);
      state.preset = preset.id;
      $('#preset-form').hidden = true;
      $('#preset-name').value = '';
      renderPresets();
      toast('Профиль сохранён. Он будет доступен после перезапуска.');
    } catch (error) {
      $('#preset-error').textContent = error.message;
      $('#preset-error').hidden = false;
    } finally { $('#confirm-preset').disabled = false; }
  });
  $('#delete-preset').addEventListener('click', async () => {
    const id = state.preset;
    $('#delete-preset').disabled = true;
    try {
      await api.deletePreset(id);
      state.presets = state.presets.filter((item) => item.id !== id);
      state.preset = '';
      renderPresets();
      toast('Профиль удалён. Текущие параметры сохранены в форме.');
    } catch (error) { toast(error.message); }
    finally { $('#delete-preset').disabled = false; }
  });

  return { allPresets, currentOptions, renderPresets };
}
