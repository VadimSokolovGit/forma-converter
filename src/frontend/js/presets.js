/** Complete snapshots avoid inheriting unrelated settings from a previous task. */
export const defaults = {
  color_profile: 'preserve', photo_metadata: 'no_gps', photo_background: '#ffffff',
  quality: 90, dpi: 150, max_side: null, merge: false,
  ocr_language: 'rus+eng', ocr_mode: 'auto', ocr_profile: 'quality',
  video_mode: 'auto', video_speed: 'balanced', video_encoder: 'cpu',
  audio_bitrate: 192, video_max_height: null, video_fps: null,
  sheet_mode: 'single', sheet_name: null, csv_delimiter: ',', csv_encoding: 'utf-8-sig',
};

export const builtins = [
  { id: 'jpeg', name: 'В JPEG', target: 'jpg',
    description: 'JPEG · качество 90% · исходный размер.', options: {...defaults} },
  { id: 'photo', name: 'Фото для отправки', target: 'jpg', family: 'images',
    description: 'JPEG · качество 80% · длинная сторона до 1920 px. Размер зависит от оригинала.',
    options: { ...defaults, quality: 80, max_side: 1920 } },
  { id: 'print', name: 'PDF для печати', target: 'pdf',
    description: 'PDF · без уменьшения фото · размещение изображений 300 DPI. Размер страницы зависит от числа пикселей; это не подготовка PDF/X.',
    options: { ...defaults, quality: 100, dpi: 300 } },
  { id: 'video', name: 'Видео меньшего размера', target: 'mp4', family: 'video',
    description: 'MP4 · перекодирование · качество 60% · сбалансированная скорость. Размер может оказаться больше исходного.',
    options: { ...defaults, quality: 60, video_mode: 'encode', video_speed: 'balanced' } },
  { id: 'ocr', name: 'Распознать документ', target: 'docx', family: 'ocr',
    description: 'Word · OCR всего документа · русский и английский · точный режим. Нужен компонент OCR; вёрстка сканов не восстанавливается.',
    options: { ...defaults, ocr_mode: 'always', ocr_language: 'rus+eng', ocr_profile: 'quality' } },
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
