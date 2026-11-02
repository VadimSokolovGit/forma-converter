import assert from 'node:assert/strict';
import test from 'node:test';

import {builtins, defaults, presetAvailable, sameSettings} from '../../src/frontend/features/profiles/data.js';
import {setLocale} from '../../src/frontend/shared/i18n.js';
const catalog = {
  groups: [{id: 'images', extensions: ['png', 'jpg']}, {id: 'video', extensions: ['mov', 'mp4']}],
  engines: {ocr: {available: true}},
  conversions: {
    png: [{extension: 'jpg', available: true}, {extension: 'docx', available: true}, {extension: 'pdf', available: true}],
    jpg: [{extension: 'pdf', available: true}],
    mov: [{extension: 'mp4', available: true}],
    docx: [{extension: 'pdf', available: false}],
    pdf: [{extension: 'docx', available: true}],
  },
};

test('built-in names follow locale without changing profile IDs, snapshots or custom names', () => {
  const photo = builtins.find(preset => preset.id === 'photo');
  const options = JSON.stringify(photo.options), custom = {name:'Фото для отправки', options:{...photo.options}};
  setLocale('en');
  try {
    assert.equal(photo.name, 'Photos for sharing');
    assert.match(photo.description, /80% quality/);
    assert.equal(photo.id, 'photo');
    assert.equal(JSON.stringify(photo.options), options);
    assert.equal(custom.name, 'Фото для отправки');
  } finally { setLocale('ru'); }
  assert.equal(photo.name, 'Фото для отправки');
});

test('built-in tasks carry complete settings and explicit encoding/OCR modes', () => {
  assert.equal(builtins.length, 5);
  for (const preset of builtins) assert.deepEqual(Object.keys(preset.options), Object.keys(defaults));
  assert.equal(builtins.find((p) => p.id === 'video').options.video_mode, 'encode');
  assert.equal(builtins.find((p) => p.id === 'ocr').options.ocr_mode, 'always');
  assert.equal(builtins.find((p) => p.id === 'print').options.dpi, 300);
});

test('profiles require all selected inputs and the actual engine', () => {
  const photo = builtins.find((p) => p.id === 'photo');
  assert.ok(presetAvailable(photo, catalog, ['jpg']));
  assert.ok(presetAvailable(photo, catalog, ['png', 'jpg']));
  assert.ok(presetAvailable(builtins.find((p) => p.id === 'video'), catalog, ['mp4']));
  assert.ok(!presetAvailable(photo, catalog, ['mov', 'png']));
  assert.ok(!presetAvailable(builtins.find((p) => p.id === 'print'), catalog, ['docx']));
  assert.ok(!presetAvailable(builtins.find((p) => p.id === 'ocr'),
    {...catalog, engines: {ocr: {available: false}}}, ['pdf']));
});

test('manual changes are recognized, while profile options remain unchanged', () => {
  const photo = builtins.find(preset => preset.id === 'photo');
  assert.ok(sameSettings(photo, 'jpg', {...photo.options}));
  assert.ok(!sameSettings(photo, 'jpg', {...photo.options, quality: 90}));
  assert.ok(!sameSettings(photo, 'png', photo.options));
  assert.equal(photo.options.quality, 80);
});
