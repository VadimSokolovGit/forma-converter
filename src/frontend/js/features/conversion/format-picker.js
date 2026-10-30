import {t, hasMessage, onLocaleChange, setMessage} from '../../shared/i18n.js';

function description(extension, language) {
  const key = `formats.description.${extension}`;
  return hasMessage(key) ? t(key, {}, language) : '';
}
function categoryName(group, language) {
  const key = `categories.${group?.id}`;
  return hasMessage(key) ? t(key, {}, language) : group?.name || '';
}

export function pickerGroups(catalog, targets, sources, query = '', category = 'all') {
  const needle = query.toLowerCase().trim().replace(/^\./, '');
  const candidates = targets.filter((item) => {
    const group = catalog.groups.find((group) => group.extensions.includes(item.extension));
    return (category === 'all' || group?.id === category) &&
      `${item.extension} ${description(item.extension, 'ru')} ${description(item.extension, 'en')} ${categoryName(group, 'ru')} ${categoryName(group, 'en')}`.toLowerCase().includes(needle);
  });
  const result = [], used = new Set();
  if (!needle && category === 'all') {
    const popular = ['pdf', 'jpg', 'png', 'docx', 'xlsx', 'mp4', 'mp3']
      .map((extension) => candidates.find((item) => item.extension === extension))
      .filter(Boolean);
    if (popular.length) {
      result.push({id: 'popular', name: t('categories.popular'), items: popular});
      popular.forEach((item) => used.add(item.extension));
    }
  }
  for (const group of catalog.groups) {
    const items = candidates.filter((item) => group.extensions.includes(item.extension) && !used.has(item.extension));
    if (items.length) { result.push({...group, items}); items.forEach((item) => used.add(item.extension)); }
  }
  return result;
}

export function createFormatPicker(onSelect, scope) {
  const $ = (id) => document.getElementById(id);
  const dialog = $('format-picker'), query = $('format-query'), list = $('format-results');
  let catalog, targets = [], sources = [], category = 'all', signature = '';
  function draw() {
    if (!catalog) return;
    const groups = pickerGroups(catalog, targets, sources, query.value, category);
    list.replaceChildren();
    for (const group of groups) {
      const section = document.createElement('section'), heading = document.createElement('h3');
      heading.textContent = categoryName(group); section.append(heading);
      const choices = document.createElement('div'); choices.className = 'format-choices';
      for (const item of group.items) {
        const button = document.createElement('button'); button.type = 'button';
        button.dataset.format = item.extension; button.disabled = !item.available;
        button.setAttribute('aria-pressed', String(item.extension === $('target-format').value));
        const title = document.createElement('strong'), detail = document.createElement('span');
        title.textContent = item.extension === 'jpg' ? 'JPEG' : item.extension.toUpperCase();
        detail.textContent = (description(item.extension) || categoryName(group)) + (!item.available ? t('picker.engineRequired') : '');
        button.append(title, detail);
        scope.listen(button, 'click', () => { dialog.close(); onSelect(item.extension); });
        choices.append(button);
      }
      section.append(choices); list.append(section);
    }
    $('format-picker-count').textContent = groups.length ? t('picker.count', {count: groups.reduce((sum, group) => sum + group.items.length, 0)}) : t('picker.empty');
    $('format-groups').querySelectorAll('button').forEach((button) => button.setAttribute('aria-pressed', String(button.dataset.group === category)));
  }
  function show() {
    if (!catalog) return;
    query.value = ''; category = 'all'; draw();
    if (!dialog.open) dialog.showModal();
    query.focus();
  }
  scope.listen($('format-trigger'), 'click', show);
  scope.listen($('close-format-picker'), 'click', () => dialog.close());
  scope.listen(dialog, 'click', (event) => { if (event.target === dialog) dialog.close(); });
  scope.listen(query, 'input', draw);
  scope.listen(query, 'keydown', (event) => {
    const first = list.querySelector('button:not(:disabled)');
    if (event.key === 'ArrowDown' && first) { event.preventDefault(); first.focus(); }
    if (event.key === 'Enter' && first) { event.preventDefault(); first.click(); }
  });
  onLocaleChange(() => {
    setMessage($('format-choice-label'), hasMessage(`formats.description.${$('target-format').value}`) ? `formats.description.${$('target-format').value}` : 'picker.choose');
    for (const button of $('format-groups').querySelectorAll('button')) {
      button.textContent = categoryName({id: button.dataset.group,
        name: catalog?.groups.find(group => group.id === button.dataset.group)?.name});
    }
    if (dialog.open) draw();
  }, scope);
  return {
    show,
    sync(nextCatalog, nextTargets, nextSources) {
      const first = !catalog; catalog = nextCatalog; targets = nextTargets; sources = nextSources;
      const nextSignature = JSON.stringify([targets, sources, $('target-format').value]);
      setMessage($('format-choice-label'), hasMessage(`formats.description.${$('target-format').value}`) ? `formats.description.${$('target-format').value}` : 'picker.choose');
      if (first) {
        for (const group of [{id: 'all', name: t('categories.all')}, ...catalog.groups]) {
          const button = document.createElement('button'); button.type = 'button';
          button.textContent = categoryName(group); button.dataset.group = group.id;
          scope.listen(button, 'click', () => { category = group.id; draw(); });
          $('format-groups').append(button);
        }
      }
      if (dialog.open && nextSignature !== signature) draw();
      signature = nextSignature;
    },
  };
}
