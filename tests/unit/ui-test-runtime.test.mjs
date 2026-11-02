import test from 'node:test';
import assert from 'node:assert/strict';
import {EventEmitter} from 'node:events';
import {PassThrough} from 'node:stream';
import {readFileSync, readdirSync, existsSync} from 'node:fs';
import runtime from '../browser/support/ui-test-runtime.cjs';

test('test catalog registers every browser entrypoint and valid unit paths', () => {
  const catalog = JSON.parse(readFileSync(new URL('../../config/test-suites.json', import.meta.url)));
  for (const name of catalog.unit) assert.ok(existsSync(new URL('../../'+name, import.meta.url)), name);
  const tools = new URL('../browser/', import.meta.url);
  const entrypoints = readdirSync(tools).filter(name => name.endsWith('ui.cjs') &&
    readFileSync(new URL(name, tools), 'utf8').includes('startServer()'));
  const registered = [...catalog.browser, ...catalog['browser-extended']];
  assert.equal(new Set(registered).size, registered.length);
  assert.deepEqual(registered.map(name=>name.replace('tests/browser/','')).sort(), entrypoints.sort());
});

test('UI readiness reports an early process exit instead of hanging', async () => {
  const server = new EventEmitter();
  server.stdout = new PassThrough();
  const ready = runtime.serverReady(server);
  server.emit('exit', 7);
  await assert.rejects(ready, /exited before readiness: 7/);
});

test('UI readiness reports a missing interpreter; cleanup needs no child PID', async () => {
  const server = new EventEmitter();
  server.stdout = new PassThrough();
  const ready = runtime.serverReady(server);
  server.emit('error', new Error('spawn ENOENT'));
  await assert.rejects(ready, /ENOENT/);
  await runtime.stopServer(server);
});

test('UI readiness releases listeners after the first complete ready record', async () => {
  const server = new EventEmitter();
  server.stdout = new PassThrough();
  const ready = runtime.serverReady(server);
  server.stdout.write('{"url":"http://127.0.0.1:1"}\n');
  assert.deepEqual(await ready, ['{"url":"http://127.0.0.1:1"}']);
  assert.equal(server.listenerCount('exit'), 0);
  assert.equal(server.listenerCount('error'), 0);
});
