/** Searchable output picker. The backing select remains the single format value. */
export const formatDescriptions = {
  pdf: 'Документ для просмотра и печати', jpg: 'JPEG — для фотографий', jpeg: 'JPEG — для фотографий',
  png: 'Изображение с поддержкой прозрачности', webp: 'Компактное изображение для сайта',
  gif: 'Анимация или простая графика', bmp: 'Растровое изображение без сжатия',
  tiff: 'Изображения и многостраничные сканы', ico: 'Значок приложения или сайта', avif: 'Компактное изображение',
  docx: 'Word — редактируемый документ', doc: 'Word — старый формат', odt: 'Документ LibreOffice',
  rtf: 'Текст с оформлением', txt: 'Только текст, без оформления', md: 'Markdown — текст с разметкой',
  html: 'HTML — веб-страница', xlsx: 'Excel — книга с листами', xls: 'Excel — старый формат',
  ods: 'Таблица LibreOffice', csv: 'Табличные значения с разделителем', tsv: 'Табличные значения с табуляцией',
  json: 'Структурированные данные', pptx: 'PowerPoint — презентация', ppt: 'PowerPoint — старый формат',
  odp: 'Презентация LibreOffice', mp3: 'Звук для большинства устройств', wav: 'Звук без сжатия',
  flac: 'Звук со сжатием без потерь', aac: 'Компактный звук', m4a: 'Звук для телефонов и плееров',
  ogg: 'Звук в контейнере Ogg', opus: 'Компактный звук, речь и музыка', aiff: 'Несжатый звук', wma: 'Windows Media Audio',
  mp4: 'Видео для большинства устройств', mkv: 'Видео, несколько дорожек и субтитры', mov: 'Видео QuickTime',
  webm: 'Видео для сайта', avi: 'Видео для старых программ', wmv: 'Windows Media Video',
  m4v: 'Видео MPEG-4', mpeg: 'Видео MPEG', mpg: 'Видео MPEG', '3gp': 'Видео для старых телефонов',
  epub: 'Электронная книга', fb2: 'Электронная книга FictionBook', mobi: 'Книга для старых Kindle', azw3: 'Книга Kindle',
  zip: 'Универсальный архив', '7z': 'Архив 7-Zip', tar: 'Объединение файлов в архив',
  tgz: 'Архив TAR с Gzip', gz: 'Архив TAR с Gzip', bz2: 'Архив TAR с Bzip2', xz: 'Архив TAR с XZ',
};

export function pickerGroups(catalog, targets, sources, query = '', category = 'all') {
  const needle = query.toLowerCase().trim().replace(/^\./, '');
  const candidates = targets.filter((item) => {
    const group = catalog.groups.find((group) => group.extensions.includes(item.extension));
    return (category === 'all' || group?.id === category) &&
      `${item.extension} ${formatDescriptions[item.extension] || ''} ${group?.name || ''}`.toLowerCase().includes(needle);
  });
  const result = [], used = new Set();
  if (sources.length && !needle && category === 'all') {
    const inGroup = (id) => sources.every((source) => catalog.groups.find((group) => group.id === id)?.extensions.includes(source));
    const preference = inGroup('images') ? ['jpg', 'png', 'webp', 'pdf'] : inGroup('video') ? ['mp4', 'mkv', 'webm', 'mp3']
      : inGroup('audio') ? ['mp3', 'flac', 'wav', 'm4a'] : inGroup('spreadsheets') ? ['xlsx', 'csv', 'json', 'pdf']
        : sources.every((source) => source === 'pdf') ? ['docx', 'pdf', 'png', 'txt'] : ['pdf', 'docx', 'txt', 'epub'];
    const recommended = preference.map((ext) => candidates.find((item) => item.extension === ext && item.available)).filter(Boolean);
    if (recommended.length) {
      result.push({id: 'recommended', name: 'Для выбранных файлов', items: recommended});
      recommended.forEach((item) => used.add(item.extension));
    }
  }
  for (const group of catalog.groups) {
    const items = candidates.filter((item) => group.extensions.includes(item.extension) && !used.has(item.extension));
    if (items.length) { result.push({...group, items}); items.forEach((item) => used.add(item.extension)); }
  }
  return result;
}

export function createFormatPicker(onSelect) {
  const $ = (id) => document.getElementById(id);
  const dialog = $('format-picker'), query = $('format-query'), list = $('format-results');
  let catalog, targets = [], sources = [], category = 'all', signature = '';
  function draw() {
    if (!catalog) return;
    const groups = pickerGroups(catalog, targets, sources, query.value, category);
    list.replaceChildren();
    for (const group of groups) {
      const section = document.createElement('section'), heading = document.createElement('h3');
      heading.textContent = group.name; section.append(heading);
      const choices = document.createElement('div'); choices.className = 'format-choices';
      for (const item of group.items) {
        const button = document.createElement('button'); button.type = 'button';
        button.dataset.format = item.extension; button.disabled = !item.available;
        button.setAttribute('aria-pressed', String(item.extension === $('target-format').value));
        const title = document.createElement('strong'), detail = document.createElement('span');
        title.textContent = item.extension === 'jpg' ? 'JPEG' : item.extension.toUpperCase();
        detail.textContent = (formatDescriptions[item.extension] || group.name) + (!item.available ? ' · нужен движок' : '');
        button.append(title, detail);
        button.addEventListener('click', () => { dialog.close(); onSelect(item.extension); });
        choices.append(button);
      }
      section.append(choices); list.append(section);
    }
    $('format-picker-count').textContent = groups.length ? `${groups.reduce((sum, group) => sum + group.items.length, 0)} форматов` : 'Ничего не найдено. Попробуйте другое название или группу.';
    $('format-groups').querySelectorAll('button').forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.group === category)));
  }
  function show() {
    if (!catalog) return;
    query.value = ''; category = 'all'; draw();
    if (!dialog.open) dialog.showModal();
    query.focus();
  }
  $('format-trigger').addEventListener('click', show);
  $('close-format-picker').addEventListener('click', () => dialog.close());
  dialog.addEventListener('click', (event) => { if (event.target === dialog) dialog.close(); });
  query.addEventListener('input', draw);
  query.addEventListener('keydown', (event) => {
    const first = list.querySelector('button:not(:disabled)');
    if (event.key === 'ArrowDown' && first) { event.preventDefault(); first.focus(); }
    if (event.key === 'Enter' && first) { event.preventDefault(); first.click(); }
  });
  return {
    show,
    sync(nextCatalog, nextTargets, nextSources) {
      const first = !catalog; catalog = nextCatalog; targets = nextTargets; sources = nextSources;
      const nextSignature = JSON.stringify([targets, sources, $('target-format').value]);
      $('format-choice-label').textContent = formatDescriptions[$('target-format').value] || 'Выберите выходной формат';
      if (first) {
        for (const group of [{id: 'all', name: 'Все'}, ...catalog.groups]) {
          const button = document.createElement('button'); button.type = 'button';
          button.textContent = group.name; button.dataset.group = group.id;
          button.addEventListener('click', () => { category = group.id; draw(); });
          $('format-groups').append(button);
        }
      }
      if (dialog.open && nextSignature !== signature) draw();
      signature = nextSignature;
    },
  };
}
