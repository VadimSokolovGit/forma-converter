import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';

let source = await readFile(new URL('../src/frontend/js/ui.js', import.meta.url), 'utf8');
const progressSource = await readFile(new URL('../src/frontend/js/input-progress.js', import.meta.url), 'utf8');
source = source.replace("'./input-progress.js'", JSON.stringify(`data:text/javascript,${encodeURIComponent(progressSource)}`));
const { jobHtml } = await import(`data:text/javascript,${encodeURIComponent(source)}`);

test('partial job exposes usable outputs, escaped per-file advice and retry errors', () => {
  const html = jobHtml({ id: 'a'.repeat(32), status: 'partial', target: 'jpg', names: ['ok.png', '<bad>.png'],
    created_at: 1, message: 'Готово: 1 из 2', outputs: [{ id: '0000', name: 'ok.jpg', size: 100 }],
    warnings: [], failures: [{ index: 1, message: '<error>', action: '<advice>' }], retry_available: true });
  assert.match(html, /Готово 1 из 2/);
  assert.match(html, /job-symbol partial/);
  assert.doesNotMatch(html, /job-symbol done/);
  assert.match(html, /Повторить ошибки/);
  assert.match(html, /files\/0000/);
  assert.match(html, /&lt;bad&gt;.png/);
  assert.match(html, /&lt;advice&gt;/);
  assert.doesNotMatch(html, /<error>|<advice>|<bad>/);
});

test('desktop completion promotes open/reveal and groups ZIP/delete under More', () => {
  const job = { id: 'b'.repeat(32), status: 'done', target: 'pdf', names: ['photo.png'], created_at: 1,
    message: 'Готово', outputs: [{ id: '0000', name: 'photo.pdf', size: 150 }], warnings: [] };
  const html = jobHtml(job, { enabled: true, jobs: {} }, true);
  assert.match(html, /completion-title">Готово/);
  assert.match(html, /result-main-actions/);
  assert.match(html, /data-desktop-action="open_file"/);
  assert.match(html, /data-desktop-action="show_file"/);
  const menu = html.match(/<details class="result-more">.*?<\/details>/s)?.[0];
  assert.match(menu, /Скачать ZIP/);
  assert.match(menu, /Удалить из истории/);
  assert.match(menu, /data-desktop-action="save_job"/);
});
