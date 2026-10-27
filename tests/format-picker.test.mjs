import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
const code = await readFile(new URL('../src/frontend/js/format-picker.js', import.meta.url), 'utf8');
const { pickerGroups } = await import(`data:text/javascript,${encodeURIComponent(code)}`);
const catalog = {groups: [
  {id:'images', name:'Изображения', extensions:['png','jpg','webp']},
  {id:'pdf', name:'PDF', extensions:['pdf']},
  {id:'documents', name:'Документы', extensions:['docx']},
  {id:'audio', name:'Аудио', extensions:['mp3']},
]};
const targets = ['pdf', 'png', 'docx', 'jpg', 'webp', 'mp3'].map((extension) => ({extension, available: extension !== 'docx'}));
test('picker groups and searches by purpose, extension and category', () => {
  assert.deepEqual(pickerGroups(catalog, targets, [], 'word')[0].items.map((i) => i.extension), ['docx']);
  assert.deepEqual(pickerGroups(catalog, targets, [], '.png')[0].items.map((i) => i.extension), ['png']);
  assert.deepEqual(pickerGroups(catalog, targets, [], '', 'audio')[0].items.map((i) => i.extension), ['mp3']);
  assert.equal(pickerGroups(catalog, targets, [], 'ничего').length, 0);
});
test('recommendations only contain available targets and are not duplicated in groups', () => {
  const groups = pickerGroups(catalog, targets, ['png']);
  assert.equal(groups[0].id, 'recommended');
  assert.deepEqual(groups[0].items.map((i) => i.extension), ['jpg', 'png', 'webp', 'pdf']);
  const all = groups.flatMap((group) => group.items.map((i) => i.extension));
  assert.equal(all.length, new Set(all).size);
  assert.equal(groups.find((group) => group.id === 'documents').items[0].available, false);
});
