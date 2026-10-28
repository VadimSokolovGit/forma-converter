/** Conservative preflight notices: format guarantees, rather than guesses about file contents. */
const imageInputs = ['jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tif', 'tiff', 'ico', 'avif', 'heic', 'heif', 'svg',
  'raw', 'dng', 'cr2', 'cr3', 'nef', 'nrw', 'arw', 'orf', 'raf', 'rw2', 'pef', 'srw'];
export function conversionWarnings(sources, target, options = {}) {
  const warnings = new Set();
  const video = ['mp4', 'mov', 'mkv', 'avi', 'webm', 'm4v', 'wmv', 'mpeg', 'mpg', '3gp'];
  const audio = ['mp3', 'wav', 'flac', 'aac', 'ogg', 'm4a', 'opus', 'aiff', 'wma'];
  for (const source of sources) {
    if (video.includes(source) && target === 'gif') warnings.add('GIF не содержит звук. Частота кадров и размер определяются настройками; по умолчанию — 12 кадров/с и ширина 640 px.');
    if (video.includes(source) && audio.includes(target)) warnings.add('Сохранится только первая аудиодорожка. Видео, субтитры и остальные дорожки не переносятся.');
    if (video.includes(source) && video.includes(target) && options.video_mode !== 'copy') {
      warnings.add('При перекодировании сохраняются первая видеодорожка и аудиодорожки; субтитры, вложения и дополнительные видеодорожки не переносятся. В автоматическом режиме это зависит от совместимости контейнера.');
      warnings.add('Перекодирование видео может снизить качество. Меньший размер результата не гарантируется.');
    }
    if (['gif', 'webp', 'tif', 'tiff', 'avif', 'heic', 'heif'].includes(source) &&
        !['gif', 'webp', 'tiff', 'pdf'].includes(target)) warnings.add('Если исходник содержит анимацию или несколько страниц, сохранится только первый кадр или страница.');
    if (target === 'jpg') warnings.add(`JPEG использует сжатие с потерями; прозрачные области заменятся фоном ${options.photo_background || '#ffffff'}.`);
    if (source === 'svg') warnings.add('SVG преобразуется в пиксели. Векторные объекты перестанут редактироваться как векторы.');
    if (['xlsx', 'csv', 'tsv', 'json'].includes(source) && ['csv', 'tsv', 'json'].includes(target)) {
      warnings.add('Табличный экспорт сохраняет значения. Оформление, формулы, диаграммы и объединённые ячейки не сохраняются. Для XLSX используются последние сохранённые значения формул.');
      if (source === 'xlsx' && options.sheet_mode !== 'all') warnings.add('Экспортируется один выбранный лист; остальные листы в результат не входят.');
    }
    if (source === 'pdf' && ['txt', 'docx'].includes(target)) warnings.add('PDF → текст/Word может изменить вёрстку. TXT не сохраняет таблицы и изображения как объекты.');
    if (['txt', 'docx'].includes(target) && options.ocr_mode === 'always') warnings.add('OCR всего документа восстанавливает текст без исходной вёрстки скана. Проверьте распознанные имена и числа.');
    if (['doc', 'docx', 'odt', 'rtf', 'ppt', 'pptx', 'odp', 'html', 'htm', 'md', 'epub', 'fb2', 'mobi', 'azw3'].includes(source)) warnings.add('Сложное оформление, отсутствующие шрифты, интерактивные элементы и внешние ресурсы могут не сохраниться.');
  }
  if (sources.length && sources.every((source) => imageInputs.includes(source)) && options.max_side) warnings.add(`Изображения будут уменьшены до ${options.max_side} px по длинной стороне без увеличения маленьких исходников.`);
  if (sources.length && ['mp3', 'aac', 'm4a', 'ogg', 'opus', 'wma'].includes(target)) warnings.add('Аудио кодируется с потерями. Увеличение битрейта не восстанавливает утраченные детали.');
  return [...warnings];
}

/** Keep irreversible losses visible even when the explanation is collapsed. */
export function warningSummary(sources, target, options = {}) {
  if (!sources.length) return '';
  const notices = new Set();
  const videos = ['mp4', 'mov', 'mkv', 'avi', 'webm', 'm4v', 'wmv', 'mpeg', 'mpg', '3gp'];
  const audio = ['mp3', 'wav', 'flac', 'aac', 'ogg', 'm4a', 'opus', 'aiff', 'wma'];
  for (const source of sources) {
    if (videos.includes(source) && target === 'gif') notices.add('Звук не сохранится.');
    if (videos.includes(source) && audio.includes(target)) notices.add('Только первая аудиодорожка, без видео.');
    if (videos.includes(source) && videos.includes(target) && options.video_mode !== 'copy') {
      notices.add('При перекодировании: первая видеодорожка, без субтитров и вложений.');
      notices.add('Качество может снизиться.');
    }
    if (['gif', 'webp', 'tif', 'tiff', 'avif', 'heic', 'heif'].includes(source) && !['gif', 'webp', 'tiff', 'pdf'].includes(target)) {
      notices.add('Для анимации и многостраничных изображений — только первый кадр.');
    }
    if (target === 'jpg' && !['jpg', 'jpeg'].includes(source)) notices.add(`Прозрачность, если есть, заменится фоном ${options.photo_background || '#ffffff'}.`);
    if (source === 'svg') notices.add('Векторные объекты превратятся в пиксели.');
    if (['xlsx', 'csv', 'tsv', 'json'].includes(source) && ['csv', 'tsv', 'json'].includes(target)) {
      notices.add('Сохраняются значения, без оформления и формул.');
      if (source === 'xlsx' && options.sheet_mode !== 'all') notices.add('XLSX: только выбранный лист.');
    }
    if (source === 'pdf' && target === 'txt') notices.add('TXT сохраняет только текст.');
    if (source === 'pdf' && target === 'docx') notices.add('Вёрстка Word может отличаться.');
    if (['txt', 'docx'].includes(target) && options.ocr_mode === 'always') notices.add('OCR: текст без исходной вёрстки.');
    if (['doc', 'docx', 'odt', 'rtf', 'ppt', 'pptx', 'odp', 'html', 'htm', 'md', 'epub', 'fb2', 'mobi', 'azw3'].includes(source)) {
      notices.add('Сложное оформление и интерактивные элементы могут измениться.');
    }
  }
  if (['jpg', 'mp3', 'aac', 'm4a', 'ogg', 'opus', 'wma'].includes(target)) notices.add('Сжатие с потерями качества.');
  if (!notices.size && sources.every((source) => imageInputs.includes(source)) && options.max_side) notices.add(`Изображения уменьшатся до ${options.max_side} px.`);
  return [...notices].join(' ') || 'Особенности преобразования — в подробностях.';
}
