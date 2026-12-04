import assert from 'node:assert/strict';
import test from 'node:test';
import { prepareFile } from '../../src/frontend/shared/file-inspection.js';
import { extension } from '../../src/frontend/shared/ui.js';

test('SQLite named DB files still verify their content before selection', async () => {
  const file = new File(['not a database'], 'example.db');
  await assert.rejects(prepareFile(file, {db:[]}, async () => { throw new Error('invalid SQLite'); }), /invalid SQLite/);
});

test('a name without a dot is not an extension', () => {
  assert.equal(extension('Без расширения'), '');
  assert.equal(extension('photo.PNG'), 'png');
});

test('recognized files do not need a second upload for inspection', async () => {
  const file = new File(['data'], 'photo.png');
  assert.equal(
    await prepareFile(file, { png: [] }, () => {
      throw new Error('not needed');
    }),
    file
  );
});

test('detected extension preserves bytes and does not rename the original file', async () => {
  const original = new File([new Uint8Array([137, 80, 78, 71])], 'Снимок');
  const prepared = await prepareFile(original, { png: [] }, async () => ({
    name: 'Снимок.png',
    extension: 'png',
    mime: 'image/png',
  }));
  assert.equal(original.name, 'Снимок');
  assert.equal(prepared.name, 'Снимок.png');
  assert.equal(prepared.type, 'image/png');
  assert.deepEqual(await prepared.arrayBuffer(), await original.arrayBuffer());
});

test('inspection errors stay visible to the caller instead of silently skipping a file', async () => {
  await assert.rejects(
    prepareFile(new File(['data'], 'Без расширения'), {}, async () => {
      throw new Error('Не удалось определить формат');
    }),
    /Не удалось определить формат/
  );
});
