/** Compression jobs use the same file cards and input handling as conversion. */
import { api } from './api.js';
import { escape, size } from './ui.js';
import { createCompressionFiles } from './compression-files.js';

const $ = (id) => document.getElementById(id);
let active = null, working = false, selection;
function syncSubmit() { $('compression-submit').disabled = working || !selection?.items.length; }
selection = createCompressionFiles(syncSubmit);
function mode() {
  const action = $('compression-action').value;
  $('compression-format-row').hidden = action !== 'pack';
  $('compression-level-row').hidden = action === 'extract';
  $('compression-submit').textContent = {compress: 'Уменьшить размер', pack: 'Создать архивы', extract: 'Распаковать'}[action];
  $('compression-help').textContent = {
    compress: 'JPEG/WebP и медиа могут потерять качество. При перекодировании субтитры не сохраняются. Если уменьшить размер не удастся, сохранится оригинал; выбранный поворот применяется в любом случае.',
    pack: 'Для каждого файла создаётся отдельный архив без потери содержимого. Уже сжатые фото и видео могут почти не уменьшиться.',
    extract: 'ZIP, 7Z, TAR, TAR.GZ, TGZ, GZ, BZ2, XZ. До 2000 элементов и 500 МБ после распаковки. Пароли, ссылки и RAR не поддерживаются. Файлы выдаются отдельно с номером; структура папок не восстанавливается.',
  }[action];
  if (action !== 'compress') selection.resetRotation();
  else selection.setBusy(working);
}
$('compression-action').addEventListener('change', mode);
$('compression-cancel').addEventListener('click', async () => {
  if (active) { try { await api.cancel(active); } catch (error) { $('compression-status').textContent = error.message; } }
});
$('compression-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  if (working || !selection.items.length) return;
  const submitted = selection.items.slice(), files = submitted.map(item => item.file);
  const action = $('compression-action').value;
  const target = action === 'pack' ? $('compression-format').value : 'zip';
  const options = {operation:action, photo_metadata:'preserve', compression_level:$('compression-level').value,
    input_rotations:submitted.map(item => action === 'compress' ? item.rotation || 0 : 0)};
  working = true; selection.setBusy(true);
  ['compression-action','compression-format','compression-level'].forEach(id => { $(id).disabled = true; });
  $('compression-result').hidden = false;
  $('compression-results').replaceChildren();
  $('compression-status').textContent = 'Подготавливаем файлы…';
  try {
    let job = await api.convert(files, target, options); active = job.id;
    $('compression-cancel').hidden = false; selection.update(job, submitted);
    while (['queued','running','cancelling'].includes(job.status)) {
      $('compression-status').textContent = `${job.message} · ${job.progress}%`;
      await new Promise(resolve => setTimeout(resolve, 700));
      job = await api.job(active); selection.update(job, submitted);
    }
    const delta = job.input_size - job.output_size;
    $('compression-status').textContent = ['done','partial'].includes(job.status)
      ? `${job.status === 'partial' ? 'Готово с ошибками' : 'Готово'}. ${size(job.input_size)} → ${size(job.output_size)}${action === 'compress' && delta >= 0 ? ` · экономия ${Math.round(delta / job.input_size * 100)}%` : ''}`
      : job.error || job.message;
    $('compression-results').innerHTML = (job.outputs || []).map(file => `<p><a href="/api/jobs/${encodeURIComponent(job.id)}/files/${encodeURIComponent(file.id)}" download>${escape(file.name)}</a> · ${size(file.size)}</p>`).join('')
      + (job.warnings || []).map(warning => `<p>${escape(warning)}</p>`).join('')
      + (job.failures || []).map(failure => `<p>Ошибка: ${escape(failure.message)}${failure.action ? ` ${escape(failure.action)}` : ''}</p>`).join('');
  } catch (error) { $('compression-status').textContent = error.message; }
  finally {
    active = null; working = false; $('compression-cancel').hidden = true;
    ['compression-action','compression-format','compression-level'].forEach(id => { $(id).disabled = false; });
    selection.setBusy(false);
  }
});
mode(); syncSubmit();

/** Explorer selections open the tool for review before any lossy processing. */
export function receiveCompressionRequest(request) {
  if (working) return false;
  $('compression-clear').click();
  const supported = new Set(['jpg','jpeg','png','webp','pdf','mp4','mkv','mov','webm','mp3','m4a','ogg','opus']);
  const files = request.files || [];
  const compressible = files.length && files.every(file => supported.has(file.name.split('.').pop().toLowerCase()));
  $('compression-action').value = compressible ? 'compress' : 'pack';
  $('compression-format').value = 'zip';
  $('compression-result').hidden = true;
  mode();
  selection.add(files, request.errors || []);
  return true;
}
