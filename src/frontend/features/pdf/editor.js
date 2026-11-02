import {messageError, serverError, warningErrors} from '../../shared/server-errors.js';
import {t, onLocaleChange, setMessage, setErrorMessage, MessageError} from '../../shared/i18n.js';
import {createJobWatcher} from '../../shared/job-watcher.js';
/** Page editor owns its draft; conversion controls and original files remain independent. */
import { api } from '../../shared/api.js';
import { desktop } from '../../shared/desktop.js';
import { escape } from '../../shared/ui.js';

export function createPdfEditor(scope) {
  const watcher = createJobWatcher({load:api.job, scope, interval:700});
  const $ = id => document.getElementById(id);
  let source = null, choices = [], pages = [], original = [], undo = [], version = 0, jobId = null, busy = false;
  let readyJob = null;
  const thumbnails = new Map();
  scope.listen($('pdf-editor-ready-open'), 'click', async () => {
    if (busy || !readyJob) return;
    const file = readyJob.outputs.find(f => f.id === $('pdf-editor-ready').value);
    if (!file) return;
    if (file.size > 100 * 1024 * 1024) { status('pdf.sizeLimit'); return; }
    try {
      status('pdf.opening');
      const response = await fetch(`/api/jobs/${encodeURIComponent(readyJob.id)}/files/${encodeURIComponent(file.id)}`);
      if (!response.ok) {
        let error = new MessageError('pdf.resultUnavailable');
        try {
          const body = await response.json();
          if (body.error_info || typeof body.detail === 'string') error = serverError(body);
        } catch { /* A non-JSON response retains the existing download fallback. */ }
        throw error;
      }
      const pdf = new File([await response.blob()], file.name, {type:'application/pdf'});
      choices = [pdf]; renderSources(); await load(pdf);
    } catch (e) { statusError(e); }
  });
  const status = (key, parameters) => { if (scope.active) setMessage($('pdf-editor-status'), key, parameters); };
  const statusError = error => { if (scope.active) setErrorMessage($('pdf-editor-status'), error); };
  const selected = () => pages.filter(page => page.selected);
  const snapshot = () => { undo.push(pages.map(p => ({...p}))); if (undo.length > 30) undo.shift(); };
  const identity = file => file.nativeId || `${file.name}:${file.size}:${file.lastModified}`;
  const observer = new IntersectionObserver(entries => {
    for (const entry of entries) if (entry.isIntersecting) {
      observer.unobserve(entry.target);
      loadThumbnail(Number(entry.target.dataset.page), version);
    }
  }, {rootMargin: '150px'});
  scope.add(() => { version += 1; observer.disconnect(); thumbnails.clear(); });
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
      } catch (e) { if (generation === version) status('pdf.thumbnailError', {message:e.message}); }
    });
  }
  function editorInView() {
    const rect = $('pdf-editor').getBoundingClientRect();
    document.body.classList.toggle('pdf-editor-active', !$('converter-view').hidden && !$('pdf-editor').hidden && pages.length > 0 && rect.top < innerHeight * .65 && rect.bottom > 100);
  }
  scope.listen(window, 'scroll', editorInView, {passive:true});
  function render() {
    if (!scope.active) return;
    editorInView();
    observer.disconnect();
    setMessage($('pdf-editor-count'), 'pdf.count', {total:pages.length,selected:selected().length});
    $('pdf-undo').disabled = busy || !undo.length;
    for (const id of ['pdf-delete', 'pdf-rotate', 'pdf-extract']) $(id).disabled = busy || !selected().length;
    for (const id of ['pdf-save', 'pdf-quick-save', 'pdf-split']) $(id).disabled = busy || !pages.length;
    $('pdf-editor-pages').innerHTML = pages.map((p, position) => `<article class="pdf-page" data-page="${p.index}">
      <label><input type="checkbox" data-select="${p.index}" ${p.selected ? 'checked' : ''} ${busy ? 'disabled' : ''} /> ${t('pdf.page', {number:p.index+1})}
      <div class="pdf-page-image"><img data-image="${p.index}" alt="${t('pdf.page', {number:p.index+1})}" ${thumbnails.has(p.index) ? `src="${thumbnails.get(p.index)}"` : 'hidden'} /></div></label>
      <p>${t('pdf.position', {position:position+1,rotation:p.rotation})}</p><div class="pdf-page-buttons">
      <button type="button" data-move="${position}" data-step="-1" aria-label="${t('pdf.moveEarlier', {number:p.index+1})}" ${busy || !position ? 'disabled' : ''}>←</button>
      <button type="button" data-turn="${p.index}" aria-label="${t('pdf.turn', {number:p.index+1})}" ${busy ? 'disabled' : ''}>↻</button>
      <button type="button" data-move="${position}" data-step="1" aria-label="${t('pdf.moveLater', {number:p.index+1})}" ${busy || position === pages.length - 1 ? 'disabled' : ''}>→</button></div></article>`).join('');
    // Rotation is set through the DOM API to respect the app's CSP.
    for (const p of pages) {
      const card = document.querySelector(`#pdf-editor-pages [data-page="${p.index}"]`);
      card.querySelector('img').style.transform = `rotate(${p.rotation}deg)`;
      observer.observe(card);
    }
  }
  async function load(file) {
    if (!scope.active || busy) return;
    source = file; const generation = ++version;
    pages = []; undo = []; thumbnails.clear(); observer.disconnect();
    $('pdf-editor-controls').hidden = true; $('pdf-editor-pages').replaceChildren();
    $('pdf-editor-result').replaceChildren(); status('pdf.loading');
    try {
      const preview = await api.preview(file);
      if (generation !== version) return;
      original = Array.from({length: preview.page_count}, (_, index) => ({index, rotation: 0, selected: false}));
      pages = original.map(p => ({...p}));
      preview.pages.forEach(p => thumbnails.set(p.number - 1, p.image));
      $('pdf-editor-controls').hidden = false; status('pdf.loaded', {name:file.name,count:pages.length}); render();
    } catch (e) { if (generation === version) statusError(e); }
  }
  scope.listen($('pdf-editor-jump'), 'click', () => { $('pdf-editor').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'instant' : 'smooth'}); $('pdf-editor-heading').focus({preventScroll:true}); });
  scope.listen($('pdf-editor-pick'), 'click', async () => {
    if (busy) return;
    if (desktop.enabled) {
      try {
        const result = await desktop.call('choose_files');
        const file = result.files.find(f => f.name.toLowerCase().endsWith('.pdf'));
        if (!file) { status('pdf.choose'); return; }
        choices = [file]; renderSources(); await load(file);
      } catch (e) { statusError(e); }
    } else $('pdf-editor-file').click();
  });
  scope.listen($('pdf-editor-file'), 'change', () => { const file = $('pdf-editor-file').files[0]; if (file) { choices = [file]; renderSources(); load(file); } });
  scope.listen($('pdf-editor-source'), 'change', () => { const file = choices[Number($('pdf-editor-source').value)]; if (file) load(file); });
  function renderSources() {
    $('pdf-editor-source').innerHTML = choices.map((f, i) => `<option value="${i}">${escape(f.name)}</option>`).join('');
    const index = choices.findIndex(f => source && identity(f) === identity(source));
    if (index >= 0) $('pdf-editor-source').value = String(index);
  }
  scope.listen($('pdf-editor-pages'), 'change', event => {
    if (busy || !event.target.matches('[data-select]')) return;
    pages.find(p => p.index === Number(event.target.dataset.select)).selected = event.target.checked;
    setMessage($('pdf-editor-count'), 'pdf.count', {total:pages.length,selected:selected().length});
    for (const id of ['pdf-delete','pdf-rotate','pdf-extract']) $(id).disabled = !selected().length;
  });
  scope.listen($('pdf-editor-pages'), 'click', event => {
    const button = event.target.closest('button'); if (!button || busy) return;
    snapshot();
    if (button.dataset.turn !== undefined) pages.find(p => p.index === Number(button.dataset.turn)).rotation = (pages.find(p => p.index === Number(button.dataset.turn)).rotation + 90) % 360;
    else { const i = Number(button.dataset.move), j = i + Number(button.dataset.step); [pages[i],pages[j]] = [pages[j],pages[i]]; }
    const moved = button.dataset.move !== undefined ? Number(button.dataset.move) + Number(button.dataset.step) : null;
    const turned = button.dataset.turn;
    render();
    const replacement = moved !== null ? document.querySelector(`#pdf-editor-pages [data-move="${moved}"]:not(:disabled)`) : document.querySelector(`#pdf-editor-pages [data-turn="${turned}"]`);
    replacement?.focus({preventScroll:true});
  });
  scope.listen($('pdf-select-all'), 'click', () => { if (!busy) { pages.forEach(p => p.selected = true); render(); } });
  scope.listen($('pdf-select-none'), 'click', () => { if (!busy) { pages.forEach(p => p.selected = false); render(); } });
  scope.listen($('pdf-rotate'), 'click', () => { if (!busy) { snapshot(); selected().forEach(p => p.rotation = (p.rotation + 90) % 360); render(); } });
  scope.listen($('pdf-delete'), 'click', () => {
    if (busy) return;
    if (selected().length === pages.length) { status('pdf.keepPage'); return; }
    snapshot(); pages = pages.filter(p => !p.selected); render();
  });
  scope.listen($('pdf-undo'), 'click', () => { if (!busy && undo.length) { pages = undo.pop(); render(); } });
  scope.listen($('pdf-reset'), 'click', () => { if (!busy) { snapshot(); pages = original.map(p => ({...p})); render(); } });
  scope.listen($('pdf-range-apply'), 'click', () => {
    if (busy) return;
    const numbers = new Set();
    try {
      for (const token of $('pdf-page-range').value.replace(/[–—]/g, '-').split(',')) {
        const match = token.trim().match(/^(\d+)(?:\s*-\s*(\d+))?$/); if (!match) throw new MessageError('pdf.rangeFormat');
        const start = Number(match[1]), end = Number(match[2] || match[1]);
        if (start < 1 || end > original.length || end < start) throw new MessageError('pdf.rangeBounds');
        for (let n = start; n <= end; n++) numbers.add(n - 1);
      }
      pages.forEach(p => p.selected = numbers.has(p.index)); render();
    } catch (e) { statusError(e); }
  });
  async function save(action) {
    if (busy || !source) return;
    const chosen = action === 'extract' ? selected() : pages;
    if (!chosen.length) { status('pdf.selectPage'); return; }
    busy = true; render(); $('pdf-editor-pick').disabled = true; $('pdf-editor-source').disabled = true;
    $('pdf-editor-result').replaceChildren();
    try {
      let job = await api.convert([source], 'pdf', {operation:'pdfedit', pdf_pages:chosen.map(({index,rotation}) => ({index,rotation})), pdf_split:action === 'split', pdf_searchable:$('pdf-searchable').checked});
      if (!scope.active) return;
      jobId = job.id; $('pdf-cancel').hidden = false;
      job = await watcher.follow(job, current => status('pdf.progress', {message:messageError(current.message_info, current.message),percent:current.progress}));
      if (!scope.active) return;
      if (['done','partial'].includes(job.status)) status('pdf.completed', {count:job.outputs.length});
      else statusError(messageError(job.error ? job.error_info : job.message_info, job.error || job.message));
      $('pdf-editor-result').innerHTML = job.outputs.map(f => `<p><a href="/api/jobs/${encodeURIComponent(job.id)}/files/${encodeURIComponent(f.id)}" download>${escape(f.name)}</a></p>`).join('');
      for (const warning of warningErrors(job)) {
        const paragraph = document.createElement('p');
        setErrorMessage(paragraph, warning); $('pdf-editor-result').append(paragraph);
      }
    } catch (e) { if (scope.active && e.name !== 'AbortError') statusError(e); }
    finally { if (!scope.active) return; busy = false; jobId = null; $('pdf-cancel').hidden = true; $('pdf-editor-pick').disabled = false; $('pdf-editor-source').disabled = false; render(); }
  }
  onLocaleChange(render, scope);
  scope.listen($('pdf-quick-save'), 'click', () => save('save')); scope.listen($('pdf-save'), 'click', () => save('save')); scope.listen($('pdf-extract'), 'click', () => save('extract')); scope.listen($('pdf-split'), 'click', () => save('split'));
  scope.listen($('pdf-cancel'), 'click', async () => { try { if (jobId) await api.cancel(jobId); } catch(e) { statusError(e); } });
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
