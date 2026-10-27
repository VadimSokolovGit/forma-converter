/** Presentation uses explicit input indices, never file names (names may be duplicated). */
export function durationText(seconds, clock = false) {
  const value = Math.max(0, Math.floor(seconds || 0));
  if (clock) {
    const hours = Math.floor(value / 3600), minutes = Math.floor(value / 60) % 60;
    return `${hours ? hours + ':' + String(minutes).padStart(2, '0') : minutes}:${String(value % 60).padStart(2, '0')}`;
  }
  if (value < 1) return 'менее 1 с';
  return [value >= 3600 ? `${Math.floor(value / 3600)} ч` : '', value >= 60 ? `${Math.floor(value / 60) % 60} мин` : '', value % 60 ? `${value % 60} с` : ''].filter(Boolean).join(' ');
}

export function progressPresentation(item, now = Date.now() / 1000) {
  if (!item) return {status:'selected', label:'Готов к запуску', description:'', percent:null};
  const labels = {queued:'Ожидает', running:'Обрабатывается', converted:'Обработан · сохраняем', done:'Готов',
    failed:'Ошибка', cancelled:'Отменён', skipped:'Не обработан'};
  const parts = [];
  if (item.status === 'running' && item.media_elapsed != null) {
    parts.push(`Обработано ${durationText(item.media_elapsed, true)}${item.media_duration ? ` из ${durationText(item.media_duration, true)}` : ''}`);
    if (Number.isFinite(item.eta_seconds) && item.eta_seconds >= 0) {
      parts.push(item.eta_seconds < 60 ? 'Осталось ≈ менее минуты' : `Осталось ≈ ${Math.ceil(item.eta_seconds / 60)} мин`);
    }
  } else if (item.status === 'running' && item.message) parts.push(item.message);
  if (item.started_at && ['done','failed','cancelled','converted'].includes(item.status)) {
    parts.push(`Заняло ${durationText((item.finished_at || now) - item.started_at)}`);
  }
  return {status:item.status, label:labels[item.status] || 'Ожидает', description:parts.join(' · '),
    percent:item.status === 'running' ? item.progress : null};
}

export function inputRecords(job) {
  if (job.input_progress?.length) return job.input_progress;
  return job.names.map((_, index) => ({index, status: job.failures?.some((item) => item.index === index) ? 'failed'
    : ['done','partial'].includes(job.status) ? 'done' : job.status === 'cancelled' ? 'cancelled'
      : job.status === 'failed' ? 'skipped' : 'queued'}));
}
