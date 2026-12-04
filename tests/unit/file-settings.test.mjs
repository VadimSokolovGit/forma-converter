import assert from 'node:assert/strict';
import test from 'node:test';
import { fileSettings, legacyFileOptions } from '../../src/frontend/shared/file-settings.js';

test('SQLite selection follows stable file identity and is copied into the request', () => {
  const a = {id:'db-a',databaseTables:['Товары']}, b = {id:'db-b',databaseTables:['Заказы']};
  const records = fileSettings([b,a]);
  assert.deepEqual(records.map(record => [record.id, record.database_tables]), [['db-b',['Заказы']],['db-a',['Товары']]]);
  a.databaseTables.push('Другие');
  assert.deepEqual(records[1].database_tables, ['Товары']);
  assert.equal(Object.hasOwn(fileSettings([{id:'plain'}])[0], 'database_tables'), false);
});

test('file identity and settings survive reorder, removal and image replacement', () => {
  const a = {file: {name:'A.png'}, rotation:90};
  const b = {file: {name:'B.png'}, rotation:180};
  const c = {file: {name:'C.zip'}, rotation:270, archiveSelection:['chosen.txt']};
  const before = fileSettings([a,b,c], {archives:true});
  a.file = {name:'A-edited.png'};
  const after = fileSettings([c,a], {archives:true});
  assert.deepEqual(after, [before[2],before[0]]);
  assert.equal(new Set(before.map(item => item.id)).size, 3);
  const legacy = legacyFileOptions({quality:77,file_settings:after});
  assert.deepEqual(legacy.input_rotations, [270,90]);
  assert.deepEqual(legacy.archive_selections, [['chosen.txt'],null]);
  assert.equal(legacy.quality,77);
});
