/** Job progress, history and result actions. */
import { api } from './api.js';
import { desktop } from './desktop.js';
import { icon, jobHtml, toast } from './ui.js';
const $ = (selector) => document.querySelector(selector);
export function createHistoryController(state, renderTargets, showView, currentOptions, trackJob, updateProgress) {
  function bindDelete(root) {
    root.querySelectorAll('[data-delete-job]').forEach((button) =>
      button.addEventListener('click', async () => {
        try {
          await api.remove(button.dataset.deleteJob);
          if (state.active === button.dataset.deleteJob) {
            state.active = null;
            state.activeJob = null;
            $('#active-job').hidden = true;
          }
          await refreshHistory();
        } catch (error) {
          toast(error.message);
        }
      })
    );
  }

  function renderActive(job) {
    updateProgress(job);
    const announcement = `${job.id}:${job.status}:${job.input_progress?.map((item) => item.status).join(',')}`;
    if (state.announcement !== announcement) {
      state.announcement = announcement;
      $('#job-announcement').textContent = job.message;
    }
    const focused = $('#active-job').contains(document.activeElement) ? document.activeElement : null;
    const action = focused?.dataset.desktopAction;
    const file = focused?.dataset.file;
    state.activeJob = job;
    $('#active-job').hidden = false;
    $('#active-job').classList.toggle('result-complete', ['done', 'partial'].includes(job.status));
    $('#active-job').classList.toggle('result-partial', job.status === 'partial');
    $('#active-job').innerHTML = jobHtml(job, desktop, true);
    bindDelete($('#active-job'));
    if (action) {
      const replacement = [...$('#active-job').querySelectorAll('[data-desktop-action]')].find((button) =>
        button.dataset.desktopAction === action && button.dataset.file === file);
      replacement?.focus({preventScroll: true});
    }
  }

  async function pollJob(id, failures = 0) {
    if (state.active !== id) return;
    try {
      const job = await api.job(id);
      if (['done', 'partial'].includes(job.status)) await desktop.refresh([id]);
      renderActive(job);
      if (['queued', 'running', 'cancelling'].includes(job.status)) state.poll = setTimeout(() => pollJob(id), 500);
      else {
        state.busy = false;
        $('#convert-caption').textContent = job.status === 'cancelled'
          ? 'Задание отменено. Его можно повторить, пока доступны исходники.'
          : job.status === 'partial' ? 'Готовые файлы доступны. Повторить можно только файлы с ошибками.'
          : job.status === 'failed' ? 'Проверьте причину ошибки и повторите задание.'
          : desktop.enabled ? desktop.settings?.auto_save
            ? 'Сохранённые файлы остаются в вашей папке.' : 'Результат готов. Откройте или сохраните файл.'
          : 'Результаты доступны в течение часа.';
        renderTargets();
        if (!$('#converter-view').hidden) {
          $('#active-job').scrollIntoView({block: 'start'});
          $('#active-job').focus({preventScroll: true});
        }
        await refreshHistory();
      }
    } catch (error) {
      if (failures < 4) {
        state.poll = setTimeout(() => pollJob(id, failures + 1), 2000);
        return;
      }
      state.busy = false;
      renderTargets();
      toast(`${error.message} Обновите страницу, чтобы восстановить состояние задания.`);
    }
  }

  $('#convert-button').addEventListener('click', async () => {
    const submitted = state.files.slice();
    state.busy = true;
    renderTargets();
    $('#convert-caption').textContent = state.files.every((item) => item.file.nativeId)
      ? 'Запускаем обработку с диска…' : 'Передаём файлы локальному движку…';
    try {
      const job = await api.convert(
        submitted.map((item) => item.file),
        state.target,
          { ...currentOptions(), input_rotations: submitted.map((item) => item.rotation || 0) }
      );
      state.active = job.id;
      trackJob(job, submitted);
      $('#convert-caption').textContent = 'Задание обрабатывается. Прогресс — ниже.';
      clearTimeout(state.poll);
      renderActive(job);
      pollJob(job.id);
      refreshHistory();
    } catch (error) {
      state.busy = false;
      renderTargets();
      $('#convert-caption').textContent = 'Попробуйте ещё раз после проверки файлов.';
      toast(error.message);
    }
  });

  async function refreshHistory() {
    try {
      state.jobs = await api.jobs();
      state.jobs.forEach(updateProgress);
      await desktop.refresh(state.jobs.filter((job) => ['done', 'partial'].includes(job.status)).map((job) => job.id));
      $('#history-count').textContent = state.jobs.length;
      $('#history-list').innerHTML = state.jobs.length
        ? state.jobs.map((job) => `<article class="history-job panel">${jobHtml(job, desktop)}</article>`).join('')
        : `<div class="empty-state panel">${icon('history')}<h2>Здесь появятся ваши файлы</h2><p>Первое преобразование — хорошее начало.</p><button id="back-to-converter" class="primary-button">Открыть конвертер ${icon('arrow')}</button></div>`;
      bindDelete($('#history-list'));
      $('#back-to-converter')?.addEventListener('click', () => showView('converter'));
    } catch (error) {
      toast(error.message);
    }
  }

  window.addEventListener('forma:desktopchanged', async () => {
    if (desktop.enabled) $('#upload-limits').textContent = 'С диска: аудио и видео до 32 ГБ · остальные типы — по памяти';
    if (state.active && state.activeJob) {
      await desktop.refresh([state.active]);
      renderActive(state.activeJob);
    }
    if (state.catalog) refreshHistory();
  });

  document.addEventListener('click', async (event) => {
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
        const indices = previous?.failures?.length ? previous.failures.map((item) => item.index) : previous?.names.map((_, index) => index) || [];
        const retried = indices.map((index) => state.files.find((item) => item.conversion?.jobId === identifier && item.conversion.index === index));
        const job = await api.retry(identifier);
        trackJob(job, retried);
        state.active = job.id;
        state.busy = true;
        clearTimeout(state.poll);
        renderActive(job);
        renderTargets();
        $('#convert-caption').textContent = 'Задание обрабатывается. Прогресс — ниже.';
        showView('converter');
        pollJob(job.id);
      }
      await refreshHistory();
    } catch (error) {
      toast(error.message);
    } finally {
      button.disabled = false;
    }
  });
  return { refreshHistory, renderActive, pollJob };
}
