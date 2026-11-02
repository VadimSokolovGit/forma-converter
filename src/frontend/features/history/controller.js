import {messageError} from '../../shared/server-errors.js';
import {createJobWatcher} from '../../shared/job-watcher.js';
import { fileSettings } from '../../shared/file-settings.js';
/** Job progress, history and result actions. */
import { api } from '../../shared/api.js';
import { desktop } from '../../shared/desktop.js';
import { icon, jobHtml, toastMessage, toastError } from '../../shared/ui.js';
import {t, onLocaleChange, setMessage, setErrorMessage} from '../../shared/i18n.js';
const $ = (selector) => document.querySelector(selector);
export function createHistoryController(state, renderTargets, showView, currentOptions, trackJob, updateProgress, scope) {
  const watcher = createJobWatcher({load:api.job, scope});
  const caption = key => setMessage($('#convert-caption'), key);
  function bindDelete(root) {
    root.querySelectorAll('[data-delete-job]').forEach((button) =>
      scope.listen(button, 'click', async () => {
        try {
          await api.remove(button.dataset.deleteJob);
          if (state.active === button.dataset.deleteJob) {
            state.active = null;
            state.activeJob = null;
            $('#active-job').hidden = true;
          }
          await refreshHistory();
        } catch (error) {
          toastError(error);
        }
      })
    );
  }

  function renderActive(job) {
    updateProgress(job);
    const announcement = `${job.id}:${job.status}:${job.input_progress?.map((item) => item.status).join(',')}`;
    if (state.announcement !== announcement) {
      state.announcement = announcement;
      setErrorMessage($('#job-announcement'), messageError(job.message_info, job.message));
    }
    const focused = $('#active-job').contains(document.activeElement) ? document.activeElement : null;
    const action = focused?.dataset.desktopAction;
    const file = focused?.dataset.file;
    const taskAction = focused?.dataset.jobAction;
    const expanded = Boolean($('#active-job .result-more[open]'));
    state.activeJob = job;
    $('#active-job').hidden = false;
    $('#active-job').classList.toggle('result-complete', ['done', 'partial'].includes(job.status));
    $('#active-job').classList.toggle('result-partial', job.status === 'partial');
    $('#active-job').innerHTML = jobHtml(job, desktop, true);
    const menu = $('#active-job .result-more');
    if (menu) menu.open = expanded;
    bindDelete($('#active-job'));
    if (action) {
      const replacement = [...$('#active-job').querySelectorAll('[data-desktop-action]')].find((button) =>
        button.dataset.desktopAction === action && button.dataset.file === file);
      replacement?.focus({preventScroll: true});
    }
    if (taskAction) $('#active-job').querySelector(`[data-job-action="${taskAction}"]`)?.focus({preventScroll:true});
  }

  async function pollJob(id) {
    if (!scope.active || state.active !== id) return;
    try {
      const job = await watcher.follow(id, async value => {
        if (state.active !== id) { watcher.stop(); return; }
        if (['done', 'partial'].includes(value.status)) await desktop.refresh([id]);
        if (scope.active && state.active === id) renderActive(value);
      });
      if (!scope.active || state.active !== id) return;
        state.busy = false;
        caption(job.status === 'cancelled'
          ? 'history.cancelled'
          : job.status === 'partial' ? 'history.partial'
          : job.status === 'failed' ? 'history.failed'
          : desktop.enabled ? desktop.settings?.auto_save
            ? 'history.saved' : 'history.ready'
          : 'history.retention');
        renderTargets();
        if (!$('#converter-view').hidden) {
          $('#active-job').scrollIntoView({block: 'start'});
          $('#active-job').focus({preventScroll: true});
        }
        await refreshHistory();
    } catch (error) {
      if (!scope.active || error.name === 'AbortError') return;
      state.busy = false;
      renderTargets();
      toastMessage('history.recover', {message:error});
    }
  }

  scope.listen($('#convert-button'), 'click', async () => {
    const submitted = state.files.slice();
    state.busy = true;
    renderTargets();
    caption(state.files.every((item) => item.file.nativeId)
      ? 'history.startDisk' : 'history.upload');
    try {
      const job = await api.convert(
        submitted.map((item) => item.file),
        state.target,
          { ...currentOptions(), file_settings: fileSettings(submitted) }
      );
      if (!scope.active) return;
      state.active = job.id;
      trackJob(job, submitted);
      caption('history.processing');
      watcher.stop();
      renderActive(job);
      pollJob(job.id);
      refreshHistory();
    } catch (error) {
      state.busy = false;
      renderTargets();
      caption('history.checkFiles');
      toastError(error);
    }
  });

  async function refreshHistory() {
    if (!scope.active) return;
    try {
      const jobs = await api.jobs();
    if (!scope.active) return;
    state.jobs = jobs;
      state.jobs.forEach(updateProgress);
      await desktop.refresh(state.jobs.filter((job) => ['done', 'partial'].includes(job.status)).map((job) => job.id));
      if (!scope.active) return;
      renderHistory();
    } catch (error) {
      toastError(error);
    }
  }

  function renderHistory() {
    const expanded = new Set([...$('#history-list').querySelectorAll('[data-history-job]')]
      .filter(element => element.querySelector('.result-more[open]')).map(element => element.dataset.historyJob));
    $('#history-count').textContent = state.jobs.length;
    $('#history-list').innerHTML = state.jobs.length
      ? state.jobs.map((job) => `<article class="history-job panel" data-history-job="${job.id}">${jobHtml(job, desktop)}</article>`).join('')
      : `<div class="empty-state panel">${icon('history')}<h2>${t('history.emptyTitle')}</h2><p>${t('history.emptyDescription')}</p><button id="back-to-converter" class="primary-button">${t('history.openConverter')} ${icon('arrow')}</button></div>`;
    bindDelete($('#history-list'));
    for (const element of $('#history-list').querySelectorAll('[data-history-job]')) {
      const menu = element.querySelector('.result-more');
      if (menu) menu.open = expanded.has(element.dataset.historyJob);
    }
    if ($('#back-to-converter')) scope.listen($('#back-to-converter'), 'click', () => showView('converter'));
  }

  onLocaleChange(() => {
    if (state.activeJob) renderActive(state.activeJob);
    renderHistory();
  }, scope);

  scope.listen(window, 'forma:desktopchanged', async () => {
    if (desktop.enabled) setMessage($('#upload-limits'), 'files.diskLimits');
    if (state.active && state.activeJob) {
      await desktop.refresh([state.active]);
      renderActive(state.activeJob);
    }
    if (state.catalog) refreshHistory();
  });

  scope.listen(document, 'click', async (event) => {
    const button = event.target.closest('[data-job-action]');
    if (!button || button.disabled) return;
    button.disabled = true;
    const identifier = button.dataset.job;
    try {
      if (button.dataset.jobAction === 'cancel') {
        const job = await api.cancel(identifier);
        if (state.active === identifier) renderActive(job);
      } else {
        const previous = state.jobs.find((job) => job.id === identifier) || (state.activeJob?.id === identifier ? state.activeJob : null);
        const indices = previous?.failures?.length ? previous.failures.map((item) => item.index).sort((a,b) => a-b) : previous?.names.map((_, index) => index) || [];
        let retried = indices.map((index) => state.files.find((item) => item.conversion?.jobId === identifier && item.conversion.index === index));
        const job = await api.retry(identifier);
        if (job.inputs?.length) retried = job.inputs.map(input => state.files.find(item => item.id === input.id));
        trackJob(job, retried);
        state.active = job.id;
        state.busy = true;
        watcher.stop();
        renderActive(job);
        renderTargets();
        caption('history.processing');
        showView('converter');
        pollJob(job.id);
      }
      await refreshHistory();
    } catch (error) {
      toastError(error);
    } finally {
      button.disabled = false;
    }
  });
  return { refreshHistory, renderActive, pollJob };
}
