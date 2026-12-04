import assert from 'node:assert/strict';
import test from 'node:test';
import { PreviewQueue } from '../../src/frontend/shared/preview-queue.js';
import {MessageError, errorText, setLocale} from '../../src/frontend/shared/i18n.js';

const tick = () => new Promise((resolve) => setImmediate(resolve));

test('enqueue returns immediately and only two previews start at once', async () => {
  const items = Array.from({ length: 5 }, (_, index) => ({ file: index }));
  const releases = [], published = [];
  let active = 0, peak = 0;
  const queue = new PreviewQueue(() => {
    active++; peak = Math.max(peak, active);
    return new Promise((resolve) => releases.push(() => { active--; resolve('preview'); }));
  }, (item) => published.push(item), (item) => items.includes(item));
  items.forEach((item) => queue.add(item));
  assert.equal(published.length, 0);
  await tick();
  assert.equal(releases.length, 2);
  for (let index = 0; index < 5; index++) { releases[index](); await tick(); }
  assert.equal(peak, 2);
  assert.equal(published.length, 5);
});

test('late results cannot restore deleted files or attach to a reordered row', async () => {
  const first = { file: 'first' }, second = { file: 'second' };
  const items = [first, second], releases = new Map(), published = [];
  const queue = new PreviewQueue((file) => new Promise((resolve) => releases.set(file, resolve)),
    (item, data) => published.push([item, data]), (item) => items.includes(item));
  items.forEach((item) => queue.add(item));
  await tick();
  items.reverse();
  items.splice(items.indexOf(first), 1);
  queue.cancel(first);
  releases.get('first')('stale');
  releases.get('second')('correct');
  await tick();
  assert.deepEqual(published, [[second, 'correct']]);
});

test('clear aborts requests and discards queued files', async () => {
  const items = [{ file: 'first' }, { file: 'second' }], signals = [], published = [];
  const queue = new PreviewQueue((_, signal) => {
    signals.push(signal);
    return new Promise((resolve) => signal.addEventListener('abort', () => resolve('stale')));
  }, (item) => published.push(item), () => true, 1);
  items.forEach((item) => queue.add(item));
  await tick();
  queue.clear();
  await tick();
  assert.equal(signals.length, 1);
  assert.equal(signals[0].aborted, true);
  assert.deepEqual(published, []);
  assert.equal(queue.active, 0);
});

test('one failed preview does not block the remaining files', async () => {
  const values = [];
  const queue = new PreviewQueue(async (file) => {
    if (file === 'bad') throw new Error('Unavailable');
    return file;
  }, (item, data, error) => values.push([item.file, data, error]), () => true, 1);
  queue.add({ file: 'bad' }); queue.add({ file: 'good' });
  await tick(); await tick();
  assert.deepEqual(values, [['bad', null, 'Unavailable'], ['good', 'good', null]]);
});

test('preview failure keeps its typed reason while preserving the legacy string callback', async () => {
  const reason = new MessageError('files.unsupported'), results=[];
  const queue = new PreviewQueue(async()=>{throw reason;},(_,data,text,error)=>results.push({data,text,error}),()=>true);
  queue.add({file:'unsupported'}); await tick(); await tick();
  assert.equal(results[0].text,'Формат файла пока не поддерживается.');
  assert.equal(results[0].error,reason);
  setLocale('en');
  try { assert.equal(errorText(results[0].error),'This file format is not supported yet.'); }
  finally {setLocale('ru');}
});
