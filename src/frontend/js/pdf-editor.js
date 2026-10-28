/** Page editor owns its draft; conversion controls and original files remain independent. */
import { api } from './api.js';
import { desktop } from './desktop.js';
import { escape } from './ui.js';

export function createPdfEditor() {
  const $ = id => document.getElementById(id);
  let source = null, choices = [], pages = [], original = [], undo = [], version = 0, jobId = null, busy = false;
  let readyJob = null;
  const thumbnails = new Map();
  $('pdf-editor-ready-open').onclick = async () => {
    if (busy || !readyJob) return;
    const file = readyJob.outputs.find(f => f.id === $('pdf-editor-ready').value);
    if (!file) return;
    if (file.size > 100 * 1024 * 1024) { status('Редактор с миниатюрами поддерживает PDF до 100 МБ.'); return; }
    try {
      status('Открываем результат…');
      const response = await fetch(`/api/jobs/${encodeURIComponent(readyJob.id)}/files/${encodeURIComponent(file.id)}`);
      if (!response.ok) throw Error('Результат больше недоступен. Скачайте или загрузите PDF заново.');
      const pdf = new File([await response.blob()], file.name, {type:'application/pdf'});
      choices = [pdf]; renderSources(); await load(pdf);
    } catch (e) { status(e.message); }
  };
  const status = text => { $('pdf-editor-status').textContent = text; };
  const selected = () => pages.filter(page => page.selected);
  const snapshot = () => { undo.push(pages.map(p => ({...p}))); if (undo.length > 30) undo.shift(); };
  const identity = file => file.nativeId || `${file.name}:${file.size}:${file.lastModified}`;
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      observer.unobserve(entry.target);
      loadThumbnail(Number(entry.target.dataset.page), version);
    }
  }, {rootMargin: '150px'});
  let pending = Promise.resolve();
  function loadThumbnail(index, generation) {
    const file = source;
    pending = pending.catch(() => {}).then(async () => {
      if (generation !== version || !file) return;
      try {
        if (!thumbnails.has(index)) {
          const preview = await api.preview(file, undefined, index);
          if (generation !== version) return;
          thumbnails.set(index, preview.pages[0].image);
        }
        const image = document.querySelector(`#pdf-editor-pages img[data-image="${index}"]`);
        if (image) { image.src = thumbnails.get(index); image.hidden = false; }
      } catch (e) { if (generation === version) status(`Миниатюра недоступна: ${e.message}`); }
    });
  }
  function editorInView() {
    const rect = $('pdf-editor').getBoundingClientRect();
    document.body.classList.toggle('pdf-editor-active', !$('converter-view').hidden && !$('pdf-editor').hidden && pages.length > 0 && rect.top < innerHeight * .65 && rect.bottom > 100);
  }
  window.addEventListener('scroll', editorInView, {passive:true});
  function render() {
    editorInView();
    observer.disconnect();
    $('pdf-editor-count').textContent = `В документе: ${pages.length} · выбрано: ${selected().length}`;
    $('pdf-undo').disabled = busy || !undo.length;
    for (const id of ['pdf-delete', 'pdf-rotate', 'pdf-extract']) $(id).disabled = busy || !selected().length;
    for (const id of ['pdf-save', 'pdf-quick-save', 'pdf-split']) $(id).disabled = busy || !pages.length;
    $('pdf-editor-pages').innerHTML = pages.map((p, position) => `<article class="pdf-page" data-page="${p.index}">
      <label><input type="checkbox" data-select="${p.index}" ${p.selected ? 'checked' : ''} ${busy ? 'disabled' : ''} /> Страница ${p.index + 1}
      <div class="pdf-page-image"><img data-image="${p.index}" alt="Страница ${p.index + 1}" ${thumbnails.has(p.index) ? `src="${thumbnails.get(p.index)}"` : 'hidden'} /></div></label>
      <p>Позиция ${position + 1} · поворот +${p.rotation}°</p><div class="pdf-page-buttons">
      <button type="button" data-move="${position}" data-step="-1" aria-label="Переместить страницу ${p.index + 1} раньше" ${busy || !position ? 'disabled' : ''}>←</button>
      <button type="button" data-turn="${p.index}" aria-label="Повернуть страницу ${p.index + 1}" ${busy ? 'disabled' : ''}>↻</button>
      <button type="button" data-move="${position}" data-step="1" aria-label="Переместить страницу ${p.index + 1} позже" ${busy || position === pages.length - 1 ? 'disabled' : ''}>→</button></div></article>`).join('');
    // Rotation is set through the DOM API to respect the app's CSP.
    for (const p of pages) {
      const card = document.querySelector(`#pdf-editor-pages [data-page="${p.index}"]`);
      card.querySelector('img').style.transform = `rotate(${p.rotation}deg)`;
      observer.observe(card);
    }
  }
  async function load(file) {
    if (busy) return;
    source = file; const generation = ++version;
    pages = []; undo = []; thumbnails.clear(); observer.disconnect();
    $('pdf-editor-controls').hidden = true; $('pdf-editor-pages').replaceChildren();
    $('pdf-editor-result').replaceChildren(); status('Загружаем страницы…');
    try {
      const preview = await api.preview(file);
      if (generation !== version) return;
      original = Array.from({length: preview.page_count}, (_, index) => ({index, rotation: 0, selected: false}));
      pages = original.map(p => ({...p}));
      preview.pages.forEach(p => thumbnails.set(p.number - 1, p.image));
      $('pdf-editor-controls').hidden = false; status(`${file.name} · ${pages.length} страниц`); render();
    } catch (e) { if (generation === version) status(e.message); }
  }
  $('pdf-editor-jump').onclick = () => { $('pdf-editor').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'}); $('pdf-editor-heading').focus({preventScroll:true}); };
  $('pdf-editor-pick').onclick = async () => {
    if (busy) return;
    if (desktop.enabled) {
      try {
        const result = await desktop.call('choose_files');
        const file = result.files.find(f => f.name.toLowerCase().endsWith('.pdf'));
        if (!file) { status('Выберите PDF.'); return; }
        choices = [file]; renderSources(); await load(file);
      } catch (e) { status(e.message); }
    } else $('pdf-editor-file').click();
  };
  $('pdf-editor-file').onchange = () => { const file = $('pdf-editor-file').files[0]; if (file) { choices = [file]; renderSources(); load(file); } };
  $('pdf-editor-source').onchange = () => { const file = choices[Number($('pdf-editor-source').value)]; if (file) load(file); };
  function renderSources() {
    $('pdf-editor-source').innerHTML = choices.map((f, i) => `<option value="${i}">${escape(f.name)}</option>`).join('');
    const index = choices.findIndex(f => source && identity(f) === identity(source));
    if (index >= 0) $('pdf-editor-source').value = String(index);
  }
  $('pdf-editor-pages').onchange = event => {
    if (busy || !event.target.matches('[data-select]')) return;
    pages.find(p => p.index === Number(event.target.dataset.select)).selected = event.target.checked;
    $('pdf-editor-count').textContent = `В документе: ${pages.length} · выбрано: ${selected().length}`;
    for (const id of ['pdf-delete','pdf-rotate','pdf-extract']) $(id).disabled = !selected().length;
  };
  $('pdf-editor-pages').onclick = event => {
    const button = event.target.closest('button'); if (!button || busy) return;
    snapshot();
    if (button.dataset.turn !== undefined) pages.find(p => p.index === Number(button.dataset.turn)).rotation = (pages.find(p => p.index === Number(button.dataset.turn)).rotation + 90) % 360;
    else { const i = Number(button.dataset.move), j = i + Number(button.dataset.step); [pages[i],pages[j]] = [pages[j],pages[i]]; }
    const moved = button.dataset.move !== undefined ? Number(button.dataset.move) + Number(button.dataset.step) : null;
    const turned = button.dataset.turn;
    render();
    const replacement = moved !== null ? document.querySelector(`#pdf-editor-pages [data-move="${moved}"]:not(:disabled)`) : document.querySelector(`#pdf-editor-pages [data-turn="${turned}"]`);
    replacement?.focus({preventScroll:true});
  };
  $('pdf-select-all').onclick = () => { if (!busy) { pages.forEach(p => p.selected = true); render(); } };
  $('pdf-select-none').onclick = () => { if (!busy) { pages.forEach(p => p.selected = false); render(); } };
  $('pdf-rotate').onclick = () => { if (!busy) { snapshot(); selected().forEach(p => p.rotation = (p.rotation + 90) % 360); render(); } };
  $('pdf-delete').onclick = () => {
    if (busy) return;
    if (selected().length === pages.length) { status('Оставьте хотя бы одну страницу. Для сохранения выбранных используйте «Извлечь».'); return; }
    snapshot(); pages = pages.filter(p => !p.selected); render();
  };
  $('pdf-undo').onclick = () => { if (!busy && undo.length) { pages = undo.pop(); render(); } };
  $('pdf-reset').onclick = () => { if (!busy) { snapshot(); pages = original.map(p => ({...p})); render(); } };
  $('pdf-range-apply').onclick = () => {
    if (busy) return;
    const numbers = new Set();
    try {
      for (const token of $('pdf-page-range').value.replace(/[–—]/g, '-').split(',')) {
        const match = token.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/); if (!match) throw Error('Используйте номера: 1, 3–5.');
        const start = Number(match[1]), end = Number(match[2] || match[1]);
        if (start < 1 || end > original.length || end < start) throw Error('Диапазон выходит за пределы оригинала.');
        for (let n = start; n <= end; n++) numbers.add(n - 1);
      }
      pages.forEach(p => p.selected = numbers.has(p.index)); render();
    } catch (e) { status(e.message); }
  };
  async function save(action) {
    if (busy || !source) return;
    const chosen = action === 'extract' ? selected() : pages;
    if (!chosen.length) { status('Выберите хотя бы одну страницу.'); return; }
    busy = true; render(); $('pdf-editor-pick').disabled = true; $('pdf-editor-source').disabled = true;
    $('pdf-editor-result').replaceChildren();
    try {
      let job = await api.convert([source], 'pdf', {operation:'pdfedit', pdf_pages:chosen.map(({index,rotation}) => ({index,rotation})), pdf_split:action === 'split', pdf_searchable:$('pdf-searchable').checked});
      jobId = job.id; $('pdf-cancel').hidden = false;
      while (['queued','running','cancelling'].includes(job.status)) {
        status(`${job.message} · ${job.progress}%`); await new Promise(r => setTimeout(r,700)); job = await api.job(jobId);
      }
      status(['done','partial'].includes(job.status) ? `Готово · файлов: ${job.outputs.length}. Исходник сохранён.` : job.error || job.message);
      $('pdf-editor-result').innerHTML = job.outputs.map(f => `<p><a href="/api/jobs/${encodeURIComponent(job.id)}/files/${encodeURIComponent(f.id)}" download>${escape(f.name)}</a></p>`).join('') + (job.warnings || []).map(w => `<p>${escape(w)}</p>`).join('');
    } catch (e) { status(e.message); }
    finally { busy = false; jobId = null; $('pdf-cancel').hidden = true; $('pdf-editor-pick').disabled = false; $('pdf-editor-source').disabled = false; render(); }
  }
  $('pdf-quick-save').onclick = () => save('save'); $('pdf-save').onclick = () => save('save'); $('pdf-extract').onclick = () => save('extract'); $('pdf-split').onclick = () => save('split');
  $('pdf-cancel').onclick = async () => { try { if (jobId) await api.cancel(jobId); } catch(e) { status(e.message); } };
  return {update(files, target, job, pdfChosen = false) {
    if (job && ['done','partial'].includes(job.status) && job.outputs.some(f => f.name.toLowerCase().endsWith('.pdf')) && readyJob?.id !== job.id) {
      readyJob = job;
      $('pdf-editor-ready-row').hidden = false;
      $('pdf-editor-ready').innerHTML = job.outputs.filter(f => f.name.toLowerCase().endsWith('.pdf')).map(f => `<option value="${escape(f.id)}">${escape(f.name)}</option>`).join('');
    }
    const pdfs = files.filter(f => f.name.toLowerCase().endsWith('.pdf'));
    const visible = pdfs.length > 0 || (target === 'pdf' && pdfChosen) || busy;
    $('pdf-editor').hidden = !visible; $('pdf-editor-jump').hidden = !visible;
    editorInView();
    if (busy) return;
    if (pdfs.length && choices.map(identity).join('|') !== pdfs.map(identity).join('|')) { choices = pdfs; renderSources(); if (!source || !pdfs.some(f => identity(f) === identity(source))) load(pdfs[0]); }
  }};
}
