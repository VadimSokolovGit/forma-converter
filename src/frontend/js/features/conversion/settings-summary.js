import {t} from '../../shared/i18n.js';
/** Describe only controls that apply to the selected input/output combination. */
export function settingsSummary(target, options, visible) {
  const parts = [target === 'jpg' ? 'JPEG' : target.toUpperCase() || t('summary.choose')];
  if (visible.includes('quality')) parts.push(`${options.quality}%`);
  if (visible.includes('resize')) parts.push(options.max_side ? t('summary.maxSide', {value:options.max_side}) : t('summary.originalSize'));
  if (visible.includes('dpi')) parts.push(`${options.dpi} DPI`);
  if (visible.includes('photo')) {
    parts.push({preserve:t('summary.originalIcc'), srgb:'sRGB', remove:t('summary.noIcc')}[options.color_profile]);
    parts.push({preserve:t('summary.exifGps'), no_gps:t('summary.noGps'), remove:t('summary.noExif')}[options.photo_metadata]);
  }
  if (visible.includes('ocr')) {
    parts.push({off: t('summary.noOcr'), auto: t('summary.ocrAuto'), always: t('summary.ocrAll')}[options.ocr_mode]);
    if (options.ocr_mode !== 'off') parts.push({rus: t('summary.russian'), eng: t('summary.english'), 'rus+eng': t('summary.bothLanguages')}[options.ocr_language]);
  }
  if (visible.includes('video')) parts.push({copy: t('summary.copy'), auto: t('summary.auto'), encode: t('summary.encode')}[options.video_mode]);
  if (visible.includes('video-dimensions')) {
    if (options.video_max_height) parts.push(t('summary.maxHeight', {value:options.video_max_height}));
    if (options.video_fps) parts.push(t('summary.fps', {value:options.video_fps}));
  }
  if (visible.includes('media') && visible.includes('audio-bitrate')) parts.push(t('summary.audioBitrate', {value:options.audio_bitrate}));
  if (visible.includes('sheet')) parts.push(options.sheet_mode === 'all' ? t('summary.allSheets') : options.sheet_name || t('summary.firstSheet'));
  if (visible.includes('csv')) parts.push(options.csv_encoding.toUpperCase());
  if (options.merge && target === 'pdf') parts.push(t('summary.merge'));
  return parts.filter(Boolean).join(' · ');
}
