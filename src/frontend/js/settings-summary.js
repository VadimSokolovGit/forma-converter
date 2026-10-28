/** Describe only controls that apply to the selected input/output combination. */
export function settingsSummary(target, options, visible) {
  const parts = [target === 'jpg' ? 'JPEG' : target.toUpperCase() || 'Выберите формат'];
  if (visible.includes('quality')) parts.push(`${options.quality}%`);
  if (visible.includes('resize')) parts.push(options.max_side ? `до ${options.max_side} px` : 'исходный размер');
  if (visible.includes('dpi')) parts.push(`${options.dpi} DPI`);
  if (visible.includes('photo')) {
    parts.push({preserve:'исходный ICC', srgb:'sRGB', remove:'без ICC'}[options.color_profile]);
    parts.push({preserve:'EXIF с GPS', no_gps:'без GPS', remove:'без EXIF'}[options.photo_metadata]);
  }
  if (visible.includes('ocr')) {
    parts.push({off: 'без OCR', auto: 'OCR авто', always: 'OCR всего документа'}[options.ocr_mode]);
    if (options.ocr_mode !== 'off') parts.push({rus: 'русский', eng: 'английский', 'rus+eng': 'русский + английский'}[options.ocr_language]);
  }
  if (visible.includes('video')) parts.push({copy: 'без перекодирования', auto: 'авто', encode: 'перекодирование'}[options.video_mode]);
  if (visible.includes('video-dimensions')) {
    if (options.video_max_height) parts.push(`до ${options.video_max_height} px по высоте`);
    if (options.video_fps) parts.push(`${options.video_fps} кадров/с`);
  }
  if (visible.includes('media') && visible.includes('audio-bitrate')) parts.push(`${options.audio_bitrate} кбит/с`);
  if (visible.includes('sheet')) parts.push(options.sheet_mode === 'all' ? 'все листы' : options.sheet_name || 'первый лист');
  if (visible.includes('csv')) parts.push(options.csv_encoding.toUpperCase());
  if (options.merge && target === 'pdf') parts.push('объединить');
  return parts.filter(Boolean).join(' · ');
}
