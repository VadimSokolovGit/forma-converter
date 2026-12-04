import assert from 'node:assert/strict';
import test from 'node:test';
import { targetOptions } from '../../src/frontend/features/conversion/format-options.js';

const target = (extension, available = true) => ({ extension, available });
const catalog = {
  groups: [
    { id: 'images', extensions: ['jpg', 'png'] },
    { id: 'video', extensions: ['mp4'] },
  ],
  conversions: {
    jpg: [target('png'), target('pdf')],
    png: [target('jpg'), target('pdf')],
    docx: [target('pdf', false), target('odt', false)],
    mp4: [target('webm'), target('mp3')],
  },
};
const extensions = (options) => options.map((item) => item.extension);

test('before upload the list includes image, document, audio and video outputs', () => {
  assert.deepEqual(extensions(targetOptions(catalog, [])), ['pdf', 'jpg', 'mp3', 'odt', 'png', 'webm']);
});

test('category changes available outputs without requiring an uploaded file', () => {
  assert.deepEqual(extensions(targetOptions(catalog, [], 'images')), ['pdf', 'jpg', 'png']);
  assert.deepEqual(extensions(targetOptions(catalog, [], 'video')), ['mp3', 'webm']);
});

test('uploaded files restrict the list to their common output formats', () => {
  assert.deepEqual(extensions(targetOptions(catalog, ['jpg', 'docx'])), ['pdf']);
  assert.deepEqual(targetOptions(catalog, ['jpg', 'mp4']), []);
});

test('actual file types override the category selected for adding more files', () => {
  assert.deepEqual(extensions(targetOptions(catalog, ['mp4'], 'images')), ['mp3', 'webm']);
});

test('availability means any possible input before upload, every actual input afterwards', () => {
  assert.equal(targetOptions(catalog, []).find((item) => item.extension === 'pdf').available, true);
  assert.equal(targetOptions(catalog, ['jpg', 'docx'])[0].available, false);
  assert.equal(targetOptions(catalog, []).find((item) => item.extension === 'odt').available, false);
});
