import assert from 'node:assert/strict';
import test from 'node:test';
import {compressionStatus, compressionResults} from '../../src/frontend/features/compression/presentation.js';
import {setLocale} from '../../src/frontend/shared/i18n.js';

const job = {id:'a'.repeat(32),status:'done',input_size:4096,output_size:2048,message:'technical progress',progress:50,
  outputs:[{id:'0000',name:'Настройки"<.png',size:2048}],warnings:['<warning>'],failures:[]};

test('cached submission context determines savings after the selected form action changes', () => {
  assert.equal(compressionStatus(job,'compress',true),'Готово. 4 КБ → 2 КБ · экономия 50%');
  assert.equal(compressionStatus(job,'pack',true),'Готово. 4 КБ → 2 КБ');
  setLocale('en');
  try {
    assert.equal(compressionStatus(job,'compress',true),'Done. 4 KB → 2 KB · saved 50%');
    assert.equal(compressionStatus(job,'compress',false),'technical progress · 50%');
    assert.equal(compressionStatus({...job,input_size:0,output_size:0},'compress',true),'Done. 1 KB → 1 KB');
  } finally { setLocale('ru'); }
});

test('total limits distinguish partial output from a fully met goal in both languages', () => {
  const options = {ceiling:3072,totalCeiling:4096};
  const snapshot = JSON.stringify(job);
  assert.match(compressionResults(job,options),/Суммарный лимит соблюдён/);
  setLocale('en');
  try {
    const html = compressionResults({...job,status:'partial'},options);
    assert.match(html,/compression-goal missed/);
    assert.match(html,/Some files were not processed/);
    assert.match(html,/Target reached · ≤ 3 KB/);
    assert.match(html,/Настройки&quot;&lt;.png/);
    assert.match(html,/&lt;warning&gt;/);
    assert.doesNotMatch(html,/<warning>|Total size limit met/);
    assert.match(compressionResults(job,{ceiling:1024,totalCeiling:1024}),/Total size limit exceeded/);
    assert.match(compressionResults(job,{ceiling:1024,totalCeiling:1024}),/Target not reached/);
  } finally { setLocale('ru'); }
  assert.equal(JSON.stringify(job),snapshot);
});
