import {serverText, serverWarnings} from '../../shared/server-errors.js';
/** Pure rendering of a submitted job; current form values cannot change an earlier result. */
import {t} from '../../shared/i18n.js';
import {escape, size} from '../../shared/ui.js';

export function compressionStatus(job, action, complete) {
  if (!complete) return t('compression.progress', {message:serverText(job.message_info, job.message), percent:job.progress});
  if (!['done','partial'].includes(job.status)) return job.error ? serverText(job.error_info, job.error) : serverText(job.message_info, job.message);
  const delta = job.input_size - job.output_size;
  return t('compression.summary', {
    status:t(job.status === 'partial' ? 'compression.partial' : 'compression.done'),
    before:size(job.input_size), after:size(job.output_size),
    saving:action === 'compress' && delta >= 0 && job.input_size > 0
      ? t('compression.saving', {percent:Math.round(delta / job.input_size * 100)}) : '',
  });
}

export function compressionResults(job, {ceiling, totalCeiling}) {
  const totalMet = job.status === 'done' && job.output_size <= totalCeiling;
  const totalSummary = totalCeiling && job.outputs?.length && ['done','partial'].includes(job.status)
    ? `<p class="compression-goal ${totalMet ? 'met' : 'missed'}">${escape(t('compression.totalSummary', {
      size:size(job.output_size), limit:size(totalCeiling), status:t(job.status === 'partial'
        ? 'compression.totalPartial' : totalMet ? 'compression.totalMet' : 'compression.totalMissed'),
    }))}</p>` : '';
  return totalSummary + (job.outputs || []).map(file =>
    `<p><a href="/api/jobs/${encodeURIComponent(job.id)}/files/${encodeURIComponent(file.id)}" download data-no-translate>${escape(file.name)}</a> · ${size(file.size)}${ceiling
      ? ` <span class="compression-goal ${file.size <= ceiling ? 'met' : 'missed'}">${t(file.size <= ceiling ? 'compression.targetMet' : 'compression.targetMissed')} · ≤ ${size(ceiling)}</span>` : ''}</p>`).join('')
    + serverWarnings(job).map(warning => `<p>${escape(warning)}</p>`).join('')
    + (job.failures || []).map(failure => `<p>${escape(t('compression.failure', {
      message:serverText(failure.message_info, failure.message), action:failure.action ? ` ${serverText(failure.action_info, failure.action)}` : '',
    }))}</p>`).join('');
}
