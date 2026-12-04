import {t} from '../../shared/i18n.js';
/** Conservative preflight notices: format guarantees, rather than guesses about file contents. */
const imageInputs = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tif', 'tiff', 'ico', 'avif', 'heic', 'heif', 'svg',
  'raw', 'dng', 'cr2', 'cr3', 'nef', 'nrw', 'arw', 'orf', 'raf', 'rw2', 'pef', 'srw'];
export function conversionWarnings(sources, target, options = {}) {
  const warnings = new Set();
  const video = ['mp4', 'mov', 'mkv', 'avi', 'webm', 'm4v', 'wmv', 'mpeg', 'mpg', '3gp'];
  const audio = ['mp3', 'wav', 'flac', 'aac', 'ogg', 'm4a', 'opus', 'aiff', 'wma'];
  if (target === 'sqlite') warnings.add(t('database.importHelp'));
  for (const source of sources) {
    if (['sqlite','sqlite3','db'].includes(source)) warnings.add(t('database.exportWarning'));
    if (video.includes(source) && target === 'gif') warnings.add(t('warnings.gifAudio'));
    if (video.includes(source) && audio.includes(target)) warnings.add(t('warnings.audioOnly'));
    if (video.includes(source) && video.includes(target) && options.video_mode !== 'copy') {
      warnings.add(t('warnings.videoTracks'));
      warnings.add(t('warnings.videoQuality'));
    }
    if (['gif', 'webp', 'tif', 'tiff', 'avif', 'heic', 'heif'].includes(source) &&
        !['gif', 'webp', 'tiff', 'pdf'].includes(target)) warnings.add(t('warnings.firstFrame'));
    if (target === 'jpg') warnings.add(t('warnings.jpegBackground', {background:options.photo_background || '#ffffff'}));
    if (source === 'svg') warnings.add(t('warnings.vector'));
    if (['xlsx', 'csv', 'tsv', 'json'].includes(source) && ['csv', 'tsv', 'json', 'sqlite'].includes(target)) {
      warnings.add(t('warnings.sheetValues'));
      if (source === 'xlsx' && options.sheet_mode !== 'all') warnings.add(t('warnings.oneSheet'));
    }
    if (source === 'pdf' && ['txt', 'docx'].includes(target)) warnings.add(t('warnings.pdfText'));
    if (['txt', 'docx'].includes(target) && options.ocr_mode === 'always') warnings.add(t('warnings.ocrLayout'));
    if (['doc', 'docx', 'odt', 'rtf', 'ppt', 'pptx', 'odp', 'html', 'htm', 'md', 'epub', 'fb2', 'mobi', 'azw3'].includes(source)) warnings.add(t('warnings.complexLayout'));
  }
  if (sources.length && sources.every((source) => imageInputs.includes(source)) && options.max_side) warnings.add(t('warnings.resize', {value:options.max_side}));
  if (sources.length && ['mp3', 'aac', 'm4a', 'ogg', 'opus', 'wma'].includes(target)) warnings.add(t('warnings.audioQuality'));
  return [...warnings];
}

/** Keep irreversible losses visible even when the explanation is collapsed. */
export function warningSummary(sources, target, options = {}) {
  if (!sources.length) return '';
  const notices = new Set();
  if (target === 'sqlite' || sources.some(source => ['sqlite','sqlite3','db'].includes(source))) notices.add(t('database.brief'));
  const videos = ['mp4', 'mov', 'mkv', 'avi', 'webm', 'm4v', 'wmv', 'mpeg', 'mpg', '3gp'];
  const audio = ['mp3', 'wav', 'flac', 'aac', 'ogg', 'm4a', 'opus', 'aiff', 'wma'];
  for (const source of sources) {
    if (videos.includes(source) && target === 'gif') notices.add(t('warnings.brief.gifAudio'));
    if (videos.includes(source) && audio.includes(target)) notices.add(t('warnings.brief.audioOnly'));
    if (videos.includes(source) && videos.includes(target) && options.video_mode !== 'copy') {
      notices.add(t('warnings.brief.videoTracks'));
      notices.add(t('warnings.brief.videoQuality'));
    }
    if (['gif', 'webp', 'tif', 'tiff', 'avif', 'heic', 'heif'].includes(source) && !['gif', 'webp', 'tiff', 'pdf'].includes(target)) {
      notices.add(t('warnings.brief.firstFrame'));
    }
    if (target === 'jpg' && !['jpg', 'jpeg'].includes(source)) notices.add(t('warnings.brief.background', {background:options.photo_background || '#ffffff'}));
    if (source === 'svg') notices.add(t('warnings.brief.vector'));
    if (['xlsx', 'csv', 'tsv', 'json'].includes(source) && ['csv', 'tsv', 'json'].includes(target)) {
      notices.add(t('warnings.brief.sheetValues'));
      if (source === 'xlsx' && options.sheet_mode !== 'all') notices.add(t('warnings.brief.oneSheet'));
    }
    if (source === 'pdf' && target === 'txt') notices.add(t('warnings.brief.txt'));
    if (source === 'pdf' && target === 'docx') notices.add(t('warnings.brief.docx'));
    if (['txt', 'docx'].includes(target) && options.ocr_mode === 'always') notices.add(t('warnings.brief.ocr'));
    if (['doc', 'docx', 'odt', 'rtf', 'ppt', 'pptx', 'odp', 'html', 'htm', 'md', 'epub', 'fb2', 'mobi', 'azw3'].includes(source)) {
      notices.add(t('warnings.brief.complexLayout'));
    }
  }
  if (['jpg', 'mp3', 'aac', 'm4a', 'ogg', 'opus', 'wma'].includes(target)) notices.add(t('warnings.brief.lossy'));
  if (!notices.size && sources.every((source) => imageInputs.includes(source)) && options.max_side) notices.add(t('warnings.brief.resize', {value:options.max_side}));
  return [...notices].join(' ') || t('warnings.brief.details');
}
