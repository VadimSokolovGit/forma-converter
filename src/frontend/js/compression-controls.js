import { request, api } from './api.js';
import { desktop } from './desktop.js';
import { escape } from './ui.js';

const $ = (id) => document.getElementById(id);
let active = null;
let nativeFiles = [];
window.addEventListener('forma:desktopchanged', () => { $('compression-native').hidden = !desktop.enabled; });
$('compression-native').addEventListener('click', async () => {
  try {
    if (nativeFiles.length) await desktop.call('release_inputs', nativeFiles.map(f => f.nativeId));
    const result = await desktop.call('choose_files', true); nativeFiles = result.files;
    $('compression-files').value = '';
    $('compression-selection').innerHTML = nativeFiles.map(f => `<li>${escape(f.name)} · ${size(f.size)}</li>`).join('');
    $('compression-status').textContent = result.errors.join(' ');
  } catch (e) { $('compression-status').textContent = e.message; }
});
const size = (n) => n < 1024 ? `${n} Б` : n < 1024 * 1024 ? `${(n / 1024).toFixed(1)} КБ` : `${(n / 1024 / 1024).toFixed(2)} МБ`;
function mode() {
  const action = $('compression-action').value;
  $('compression-format-row').hidden = action !== 'pack';
  $('compression-level-row').hidden = action === 'extract';
  $('compression-submit').textContent = {compress: 'Уменьшить размер', pack: 'Создать архивы', extract: 'Распаковать'}[action];
  $('compression-help').textContent = {
    compress: 'JPEG, PNG, WebP, PDF, MP4, MKV, MOV, WebM, MP3, M4A, OGG, Opus. JPEG/WebP и медиа могут потерять качество; при перекодировании субтитры не сохраняются. Экономия зависит от исходника. Если результат больше, сохранится оригинал.',
    pack: 'Архив сохраняет содержимое без потерь. Уже сжатые фото и видео могут почти не уменьшиться. Для каждого исходника создаётся отдельный архив.',
    extract: 'ZIP, 7Z, TAR, TAR.GZ, TGZ, GZ, BZ2, XZ. До 2000 элементов и 500 МБ после распаковки. Пароли, ссылки и RAR не поддерживаются. Файлы выдаются отдельно с номером; структура папок не восстанавливается.',
  }[action];
}
$('compression-action').addEventListener('change', mode);
$('compression-files').addEventListener('change', () => {
  if (nativeFiles.length) desktop.call('release_inputs', nativeFiles.map(f => f.nativeId)).catch(() => {});
  nativeFiles = [];
  $('compression-selection').innerHTML = [...$('compression-files').files].map(f => `<li>${escape(f.name)} · ${size(f.size)}</li>`).join('');
});
$('compression-cancel').addEventListener('click', async () => {
  if (active) { try { await api.cancel(active); } catch (e) { $('compression-status').textContent = e.message; } }
});
$('compression-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const files = nativeFiles.length ? nativeFiles : [...$('compression-files').files];
  if (!files.length || files.length > 20) { $('compression-status').textContent = 'Выберите от 1 до 20 файлов.'; return; }
  $('compression-submit').disabled = true;
  $('compression-results').replaceChildren();
  try {
    const body = new FormData();
    files.filter(f => !f.nativeId).forEach(f => body.append('files', f));
    const action = $('compression-action').value;
    body.append('target', action === 'pack' ? $('compression-format').value : 'zip');
    body.append('options', JSON.stringify({operation: action, photo_metadata: 'preserve', compression_level: $('compression-level').value}));
    $('compression-status').textContent = 'Передаём файлы…';
    let job = nativeFiles.length ? await api.convert(files, body.get('target'), JSON.parse(body.get('options'))) : await request('/jobs', {method: 'POST', body});
    active = job.id;
    $('compression-cancel').hidden = false;
    while (['queued', 'running', 'cancelling'].includes(job.status)) {
      $('compression-status').textContent = `${job.message} · ${job.progress}%`;
      await new Promise(resolve => setTimeout(resolve, 700));
      job = await api.job(active);
    }
    const delta = job.input_size - job.output_size;
    $('compression-status').textContent = ['done', 'partial'].includes(job.status)
      ? `${job.status === 'partial' ? 'Готово с ошибками' : 'Готово'}. ${size(job.input_size)} → ${size(job.output_size)}${action === 'compress' && delta >= 0 ? ` · экономия ${Math.round(delta / job.input_size * 100)}%` : ''}`
      : job.error || job.message;
    $('compression-results').innerHTML = (job.outputs || []).map(f => `<p><a href="/api/jobs/${encodeURIComponent(job.id)}/files/${encodeURIComponent(f.id)}" download>${escape(f.name)}</a> · ${size(f.size)}</p>`).join('')
      + (job.warnings || []).map(w => `<p>${escape(w)}</p>`).join('')
      + (job.failures || []).map(f => `<p>Ошибка: ${escape(f.message)}</p>`).join('');
  } catch (e) { $('compression-status').textContent = e.message; }
  finally { active = null; $('compression-cancel').hidden = true; $('compression-submit').disabled = false; }
});
mode();
