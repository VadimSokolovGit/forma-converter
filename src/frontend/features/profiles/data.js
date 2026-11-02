import {t} from '../../shared/i18n.js';
/** Complete snapshots avoid inheriting unrelated settings from a previous task. */
export const defaults = {
  color_profile: 'preserve', photo_metadata: 'no_gps', photo_background: '#ffffff',
  quality: 90, dpi: 150, max_side: null, merge: false,
  ocr_language: 'rus+eng', ocr_mode: 'auto', ocr_profile: 'quality',
  video_mode: 'auto', video_speed: 'balanced', video_encoder: 'cpu',
  audio_bitrate: 192, video_max_height: null, video_fps: null,
  sheet_mode: 'single', sheet_name: null, csv_delimiter: ',', csv_encoding: 'utf-8-sig',
};

function builtin(id, target, options = {}, family) {
  return {id, target, ...(family ? {family} : {}), options: {...defaults, ...options},
    get name() { return t(`profiles.builtin.${id}.name`); },
    get description() { return t(`profiles.builtin.${id}.description`); }};
}

export const builtins = [
  builtin('jpeg', 'jpg'),
  builtin('photo', 'jpg', {quality: 80, max_side: 1920}, 'images'),
  builtin('print', 'pdf', {quality: 100, dpi: 300}),
  builtin('video', 'mp4', {quality: 60, video_mode: 'encode', video_speed: 'balanced'}, 'video'),
  builtin('ocr', 'docx', {ocr_mode: 'always', ocr_language: 'rus+eng', ocr_profile: 'quality'}, 'ocr'),
];

export function presetAvailable(preset, catalog, sources) {
  if (!catalog) return false;
  if (preset.family === 'ocr' && !catalog.engines.ocr.available) return false;
  if (preset.options.ocr_mode === 'always' && ['docx', 'txt'].includes(preset.target) &&
      !catalog.engines.ocr.available && (!sources.length || sources.some((source) =>
        source === 'pdf' || catalog.groups.find((group) => group.id === 'images')?.extensions.includes(source)))) {
    return false;
  }
  const group = (id) => catalog.groups.find((item) => item.id === id)?.extensions || [];
  const accepts = (source) => {
    if (preset.family === 'images' && !group('images').includes(source)) return false;
    if (preset.family === 'video' && !group('video').includes(source)) return false;
    if (preset.family === 'ocr' && source !== 'pdf' && !group('images').includes(source)) return false;
    // JPEG can be recompressed by the photo task, even though the format menu omits JPG → JPG.
    if (source === preset.target && [...group('images'), ...group('video')].includes(source)) return true;
    return catalog.conversions[source]?.some((item) => item.extension === preset.target && item.available);
  };
  return sources.length ? sources.every(accepts) : Object.keys(catalog.conversions).some(accepts);
}

export function sameSettings(preset, target, options) {
  return preset.target === target && Object.keys(defaults).every((key) =>
    (preset.options[key] ?? defaults[key]) === (options[key] ?? defaults[key]));
}
