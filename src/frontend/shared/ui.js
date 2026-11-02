import {serverText, serverWarnings} from './server-errors.js';
import {t, getLocale, onLocaleChange, MessageError} from './i18n.js';
import { durationText, inputRecords, progressPresentation } from './input-progress.js';
/** Небольшие функции отображения. Имена загруженных файлов всегда экранируются. */
const paths = {
  rotate: '<path d="M20 7v5h-5m5 0a8 8 0 1 0-2 6M20 3v4h-4"/>',
  convert: '<path d="M4 7h15m-4-4 4 4-4 4M20 17H5m4 4-4-4 4-4"/>',
  history: '<path d="M3 11a9 9 0 1 1 2.4 7M3 4v7h7M12 7v5l3 2"/>',
  grid: '<rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/>',
  shield: '<path d="m12 3 8 3v6c0 5-8 9-8 9s-8-4-8-9V6z"/><path d="m8 12 3 3 5-6"/>',
  code: '<path d="m8 7-5 5 5 5m8-10 5 5-5 5m-3-13-2 16"/>',
  external: '<path d="M14 3h7v7m0-7L11 13M10 3H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2v-5"/>',
  upload: '<path d="M12 16V4m-5 5 5-5 5 5M4 16v4h16v-4"/>',
  lock: '<rect x="5" y="10" width="14" height="11" rx="3"/><path d="M8 10V7a4 4 0 0 1 8 0v3m-4 5v2"/>',
  chevron: '<path d="m6 9 6 6 6-6"/>',
  arrow: '<path d="M4 12h16m-6-6 6 6-6 6"/>',
  image:
    '<rect x="3" y="3" width="18" height="18" rx="3"/><circle cx="8" cy="8" r="1.5"/><path d="m3 16 5-4 4 4 4-7 5 7"/>',
  document: '<path d="M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9zM14 3v6h6M8 13h8m-8 4h6"/>',
  music:
    '<path d="M9 18V5l11-2v13M9 8l11-2"/><ellipse cx="6" cy="18" rx="3" ry="3"/><ellipse cx="17" cy="16" rx="3" ry="3"/>',
  video: '<rect x="3" y="5" width="13" height="14" rx="3"/><path d="m16 10 5-3v10l-5-3"/>',
  table: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M3 9h18M3 15h18M9 3v18"/>',
  layers: '<path d="m12 3 10 5-10 5L2 8zm-10 9 10 5 10-5M2 16l10 5 10-5"/>',
  spark: '<path d="m12 3 2.5 6.5L21 12l-6.5 2.5L12 21l-2.5-6.5L3 12l6.5-2.5z"/>',
  search: '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/>',
  warning: '<path d="m12 3 10 18H2zM12 9v5m0 3v.1"/>',
  close: '<path d="m6 6 12 12M6 18 18 6"/>',
  up: '<path d="m6 15 6-6 6 6"/>',
  down: '<path d="m6 9 6 6 6-6"/>',
  check: '<path d="m5 12 4 4L19 6"/>',
  download: '<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',
  trash: '<path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7m4-7v7"/>',
};
export function icon(name) {
  return `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.document}</svg>`;
}
export function mountIcons(root = document) {
  root.querySelectorAll('[data-icon]').forEach((el) => {
    el.innerHTML = icon(el.dataset.icon);
  });
}
export function escape(value) {
  return String(value).replace(
    /[&<>"']/g,
    (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[char]
  );
}
export function size(bytes) {
  if (bytes >= 1024 ** 3) return `${(bytes / 1024 ** 3).toFixed(2)} ${t('units.gb')}`;
  return bytes < 1024 * 1024
    ? `${Math.max(1, Math.round(bytes / 1024))} ${t('units.kb')}`
    : `${(bytes / 1024 / 1024).toFixed(1)} ${t('units.mb')}`;
}
export function extension(name) {
  const dot = name.lastIndexOf('.');
  return dot > 0 ? name.slice(dot + 1).toLowerCase() : '';
}
export function fileCount(count) {
  return t('files.count', {count});
}
export function fileClass(ext) {
  return ext === 'pdf'
    ? 'pdf'
    : ['mp3', 'wav', 'flac', 'ogg', 'm4a', 'opus', 'aac'].includes(ext)
      ? 'audio'
      : ['docx', 'doc', 'odt', 'rtf'].includes(ext)
        ? 'doc'
        : ['xlsx', 'csv', 'tsv', 'json', 'ods', 'xls'].includes(ext)
          ? 'sheet'
          : 'image';
}
let toastTimeout, toastBinding;
export function toast(message) {
  const el = document.querySelector('#toast');
  toastBinding = null;
  delete el.dataset.noTranslate;
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => {
    el.hidden = true;
  }, 6500);
}
export function toastMessage(key, parameters = {}) {
  toast(t(key, parameters));
  toastBinding = {key, parameters};
  document.querySelector('#toast').dataset.noTranslate = '';
}

export function toastError(error) {
  if (error instanceof MessageError) toastMessage(error.messageKey, error.parameters);
  else toast(error?.message || String(error));
}

function previewButton(job, file) {
  if (!['pdf', 'jpg', 'jpeg', 'png', 'webp', 'gif', 'bmp', 'tif', 'tiff', 'ico', 'avif', 'heic', 'heif'].includes(extension(file.name))) return '';
  return `<button type="button" class="result-action" data-preview-job="${job.id}" data-preview-file="${file.id}" data-preview-name="${escape(file.name)}">${t('actions.compare')}</button>`;
}

function desktopAction(job, file, action, label, primary = false) {
  return `<button type="button" class="result-action ${primary ? 'result-primary' : ''}" data-desktop-action="${action}" data-job="${job.id}" data-file="${file.id}">${label}</button>`;
}

function resultFiles(job, desktop) {
  const saved = desktop?.jobs[job.id];
  if (!desktop?.enabled) {
    return `<div class="download-files">${job.outputs.map((file) => `<div class="download-result"><a href="/api/jobs/${job.id}/files/${file.id}" download>${icon('download')}<span data-no-translate>${escape(file.name)}</span><small>${size(file.size)}</small></a>${previewButton(job, file)}</div>`).join('')}</div>`;
  }
  return `<div class="desktop-results">${job.outputs.map((file) => {
    const path = saved?.files[file.id];
    const actions = job.outputs.length > 1 ? desktopAction(job, file, 'open_file', t('actions.open')) + desktopAction(job, file, 'show_file', t('actions.showFile')) : '';
    return `<div class="desktop-result"><div class="desktop-file-info"><strong>${escape(file.name)}</strong><small>${size(file.size)} · ${path ? t('jobs.savedFile') : t('jobs.unsavedFile')}</small>${path ? `<span class="saved-file-path" title="${escape(path)}">${escape(path)}</span>` : ''}</div><div class="desktop-file-actions">${actions}${previewButton(job, file)}</div></div>`;
  }).join('')}</div>${saved?.error ? `<p class="job-error">${escape(serverText(saved.error_info, saved.error))}</p>` : ''}`;
}

function sizeComparison(job) {
  const duration = job.started_at && job.finished_at ? t('time.took', {duration:durationText(job.finished_at - job.started_at)}) : '';
  if (!job.input_size) return duration ? `<p class="size-comparison">${duration}</p>` : '';
  const completed = job.input_progress?.filter((item) => item.status === 'done');
  const base = job.status === 'partial' ? completed?.reduce((sum, item) => sum + item.input_size, 0) : job.input_size;
  const output = job.output_size || job.outputs.reduce((sum, file) => sum + file.size, 0);
  if (!base) return `<p class="size-comparison">${duration ? duration + ' · ' : ''}${t('jobs.outputSize')} <strong>${size(output)}</strong></p>`;
  const difference = Math.round((output / base - 1) * 100);
  return `<p class="size-comparison">${duration ? `<strong>${duration}</strong> · ` : ''}${job.status === 'partial' ? t('jobs.successfulFiles') : ''}${t('jobs.before')} <strong>${size(base)}</strong> → ${t('jobs.after')} <strong>${size(output)}</strong> <span>(${difference > 0 ? '+' : ''}${difference}%)</span></p>`;
}

function inputProgressHtml(job) {
  const records = inputRecords(job);
  if (!records.length) return '';
  return `<div class="input-progress-list" aria-label="${t('jobs.inputStates')}">${records.map((item) => {
    const state = progressPresentation(item);
    return `<div class="input-progress-row" data-status="${state.status}" data-progress-index="${item.index}"><strong>${escape(job.names[item.index] || t('files.fallbackName'))}</strong><span class="input-state-label">${escape(state.label)}${state.percent != null ? ` · ${state.percent}%` : ''}</span>${state.description ? `<span class="input-state-detail">${escape(state.description)}</span>` : ''}</div>`;
  }).join('')}</div>`;
}

function moreActions(job, done, desktop, allSaved) {
  const zip = done ? `<a class="download-zip" href="/api/jobs/${job.id}/download" download>${icon('download')}${t('jobs.downloadZip')}</a>` : '';
  const save = done && desktop?.enabled && !allSaved ? `<button type="button" data-desktop-action="save_job" data-job="${job.id}">${t(job.outputs.length > 1 ? 'jobs.saveAll' : 'jobs.saveFile')}</button>` : '';
  return `<details class="result-more"><summary>${t('jobs.more')}<span class="sr-only">${t('jobs.moreDescription')}</span></summary><div class="result-more-list">${save}${zip}<button type="button" class="delete-job-action" data-delete-job="${job.id}">${icon('trash')}${t('jobs.delete')}</button></div></details>`;
}

export function jobHtml(job, desktop = null, prominent = false) {
  const partial = job.status === 'partial';
  const done = job.status === 'done' || partial, failed = job.status === 'failed', cancelled = job.status === 'cancelled';
  const active = ['queued', 'running', 'cancelling'].includes(job.status);
  const failures = job.failures || [];
  const completed = Math.max(0, job.names.length - failures.length);
  const completionTitle = partial ? t('jobs.partial', {completed,total:job.names.length}) : t('jobs.status.done');
  const labels = { done: t('jobs.status.done'), partial: completionTitle, failed: t('jobs.status.failed'), cancelled: t('jobs.status.cancelled'), cancelling: t('jobs.status.cancelling'), queued: t('jobs.status.queued'), running: t('jobs.status.running') };
  const title = job.names.length === 1 ? job.names[0] : fileCount(job.names.length);
  const date = new Intl.DateTimeFormat(getLocale(), { hour: '2-digit', minute: '2-digit' }).format(new Date(job.created_at * 1000));
  const allSaved = done && desktop?.enabled && job.outputs.every((file) => desktop.jobs[job.id]?.files[file.id]);
  const taskButton = (action, label, disabled = false) => `<button type="button" class="result-action" data-job-action="${action}" data-job="${job.id}" ${disabled ? 'disabled' : ''}>${label}</button>`;
  const controls = active ? taskButton('cancel', job.status === 'cancelling' ? t('jobs.status.cancelling') : t('jobs.cancel'), job.status === 'cancelling')
    : (failed || cancelled || partial) && job.retry_available ? taskButton('retry', failures.length ? t('jobs.retryFailed') : t('jobs.retry')) : '';
  const inputFailures = failures.map((item) => `<div class="failure-details"><p class="job-error">${escape(job.names[item.index] || t('files.fallbackName'))}: ${escape(serverText(item.message_info, item.message))}</p><p><strong>${t('jobs.advice')}</strong> ${escape(serverText(item.action_info, item.action))}</p></div>`).join('');
  const elapsed = job.started_at ? Math.max(0, Math.floor((job.finished_at || Date.now() / 1000) - job.started_at)) : 0;
  const progress = active ? `<div class="task-progress"><div><span>${job.status === 'queued' ? t('jobs.queuePosition', {position:job.queue_position || 1}) : job.progress_indeterminate ? t('jobs.stageRunning') : `${job.progress}%`}</span><span>${elapsed > 0 ? t('time.seconds', {value:elapsed}) : ''}</span></div><progress max="100" ${job.progress_indeterminate || job.status === 'queued' ? '' : `value="${job.progress}"`} aria-label="${t('jobs.progressLabel')}"></progress></div>` : '';
  const heading = prominent && done
    ? `<h2 class="completion-title">${completionTitle}</h2><strong><span data-no-translate>${escape(title)}</span> <b>→ ${escape(job.target.toUpperCase())}</b></strong>`
    : `<strong><span data-no-translate>${escape(title)}</span> <b>→ ${escape(job.target.toUpperCase())}</b></strong>`;
  const first = job.outputs[0];
  const primary = done && desktop?.enabled && first
    ? `<div class="result-main-actions">${desktopAction(job, first, 'open_file', job.outputs.length > 1 ? t('actions.openFirst') : t('actions.open'), true)}${desktopAction(job, first, 'show_file', t('actions.showFile'))}</div>` : '';
  const notice = done && desktop?.enabled && !allSaved ? `<p class="result-save-note">${t('jobs.saveOnOpen')}</p>` : '';
  const statusClass = partial ? 'partial' : failed ? 'failed' : done ? 'done' : cancelled ? 'cancelled' : 'processing';
  const symbol = partial ? 'warning' : done ? 'check' : failed || cancelled ? 'close' : 'convert';
  const error = failed && !failures.length ? `<div class="failure-details"><p class="job-error">${escape(serverText(job.error_info, job.error))}</p>${job.error_action ? `<p><strong>${t('jobs.advice')}</strong> ${escape(serverText(job.error_action_info, job.error_action))}</p>` : ''}</div>` : '';
  return `<div class="job-header"><span class="job-symbol ${statusClass}">${icon(symbol)}</span><div class="job-title">${heading}<small>${allSaved && !partial ? t('jobs.savedFolder') : escape(serverText(job.message_info, job.message))} · ${date}</small></div>${!(prominent && done) ? `<span class="job-status ${job.status}">${labels[job.status] || t('jobs.status.running')}</span>` : `<span class="job-status ${job.status} sr-only">${labels[job.status]}</span>`}<div class="job-controls">${controls}${!active ? moreActions(job, done, desktop, allSaved) : ''}</div></div>${progress}${primary}${notice}${done ? sizeComparison(job) + resultFiles(job, desktop) : ''}${!done ? inputProgressHtml(job) : ''}${inputFailures}${error}${(failed || cancelled || partial) && job.retry_available ? `<p class="retry-retention">${t('jobs.retryRetention')}</p>` : ''}${serverWarnings(job).map((warning) => `<p class="job-warning">${escape(warning)}</p>`).join('')}`;
}

// Native details keep keyboard behavior; close secondary actions outside the menu and on Escape.
export function initializeResultMenus(scope) {
  scope.add(() => { clearTimeout(toastTimeout); toastBinding = null; });
  onLocaleChange(() => {
    const element = document.querySelector('#toast');
    if (toastBinding && !element.hidden) element.textContent = t(toastBinding.key, toastBinding.parameters);
  }, scope);
  scope.listen(document, 'click', (event) => {
    document.querySelectorAll('.result-more[open]').forEach((menu) => {
      if (!menu.contains(event.target) || event.target.closest('a, button')) menu.open = false;
    });
  });
  scope.listen(document, 'keydown', (event) => {
    if (event.key !== 'Escape' || document.querySelector('dialog[open]')) return;
    const menu = document.activeElement?.closest('.result-more[open]') || document.querySelector('.result-more[open]');
    if (menu) { menu.open = false; menu.querySelector('summary').focus(); event.preventDefault(); }
  });
}
