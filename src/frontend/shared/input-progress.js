import {serverText} from './server-errors.js';
/** Presentation uses explicit input indices, never file names (names may be duplicated). */
import {t} from './i18n.js';
const statuses = new Set(['queued','running','converted','done','failed','cancelled','skipped']);
export function durationText(seconds, clock = false) {
  const value = Math.max(0, Math.floor(seconds || 0));
  if (clock) {
    const hours = Math.floor(value / 3600), minutes = Math.floor(value / 60) % 60;
    return `${hours ? hours + ':' + String(minutes).padStart(2, '0') : minutes}:${String(value % 60).padStart(2, '0')}`;
  }
  if (value < 1) return t('time.lessSecond');
  return [value >= 3600 ? t('time.hours', {value:Math.floor(value / 3600)}) : '',
    value >= 60 ? t('time.minutes', {value:Math.floor(value / 60) % 60}) : '',
    value % 60 ? t('time.seconds', {value:value % 60}) : ''].filter(Boolean).join(' ');
}

export function progressPresentation(item, now = Date.now() / 1000) {
  if (!item) return {status:'selected', label:t('input.selected'), description:'', percent:null};
  const parts = [];
  if (item.status === 'running' && item.media_elapsed != null) {
    parts.push(t(item.media_duration ? 'input.processedOf' : 'input.processed', {
      elapsed:durationText(item.media_elapsed, true), duration:durationText(item.media_duration, true)}));
    if (Number.isFinite(item.eta_seconds) && item.eta_seconds >= 0) {
      parts.push(item.eta_seconds < 60 ? t('input.etaLessMinute') : t('input.etaMinutes', {minutes:Math.ceil(item.eta_seconds / 60)}));
    }
  } else if (item.status === 'running' && item.message) parts.push(serverText(item.message_info, item.message));
  if (item.started_at && ['done','failed','cancelled','converted'].includes(item.status)) {
    parts.push(t('time.took', {duration:durationText((item.finished_at || now) - item.started_at)}));
  }
  return {status:item.status, label:t(statuses.has(item.status) ? `input.${item.status}` : 'input.queued'), description:parts.join(' · '),
    percent:item.status === 'running' ? item.progress : null};
}

export function inputRecords(job) {
  if (job.input_progress?.length) return job.input_progress;
  return job.names.map((_, index) => ({index, status: job.failures?.some((item) => item.index === index) ? 'failed'
    : ['done','partial'].includes(job.status) ? 'done' : job.status === 'cancelled' ? 'cancelled'
      : job.status === 'failed' ? 'skipped' : 'queued'}));
}
