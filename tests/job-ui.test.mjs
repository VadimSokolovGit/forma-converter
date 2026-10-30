import assert from 'node:assert/strict';
import test from 'node:test';

import {jobHtml} from '../src/frontend/js/shared/ui.js';
import {fileCard} from '../src/frontend/js/shared/file-card.js';
import {setLocale} from '../src/frontend/js/shared/i18n.js';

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

test('coded partial-job errors and advice translate without rewriting legacy user data',()=>{
  const job={id:'c'.repeat(32),status:'partial',target:'jpg',names:['Готово.png','<bad>.png'],created_at:1,
    message:'legacy status',message_info:{code:'job_partial',parameters:{completed:1,total:2,failed:1}},
    outputs:[],warnings:['legacy warning'],warning_details:[{warning_index:0,message:'legacy warning',
      message_info:{code:'warning_first_frame',parameters:{}}}],failures:[{index:1,message:'legacy error',action:'legacy advice',
      message_info:{code:'failure_invalid_file',parameters:{}},action_info:{code:'advice_invalid_file',parameters:{}}}]};
  setLocale('en');
  try {
    const html=jobHtml(job);
    assert.match(html,/Completed: 1 of 2; failed: 1/);
    assert.match(html,/Could not read the source/);
    assert.match(html,/Open the source in its usual application/);
    assert.match(html,/Only the first frame or page is preserved in a static format/);
    assert.match(html,/&lt;bad&gt;.png/);
    assert.doesNotMatch(html,/legacy status|legacy error|legacy advice|legacy warning/);
    assert.equal(job.message,'legacy status');
  } finally {setLocale('ru');}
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

test('desktop autosave failure localizes its persisted code and preserves legacy fallback',()=>{
  const job={id:'d'.repeat(32),status:'done',target:'jpg',names:['Настройки.png'],created_at:1,
    message:'done',outputs:[{id:'0000',name:'Настройки.jpg',size:10}],warnings:[]};
  const saved={files:{},error:'legacy saved error',error_info:{code:'result_save_failed',parameters:{}}};
  setLocale('en');
  try {
    assert.match(jobHtml(job,{enabled:true,jobs:{[job.id]:saved}}),/Could not save the file\. Check the folder/);
    delete saved.error_info;
    assert.match(jobHtml(job,{enabled:true,jobs:{[job.id]:saved}}),/legacy saved error/);
  } finally {setLocale('ru');}
});

test('English result and file cards keep user names verbatim and escape interpolated attributes', () => {
  setLocale('en');
  try {
    const html = jobHtml({id:'c'.repeat(32), status:'partial', target:'jpg', names:['Настройки.png','Готово.png'],
      created_at:1, message:'server detail', outputs:[{id:'0000',name:'Настройки.jpg',size:2048}],
      failures:[{index:1,message:'failure',action:'advice'}], warnings:[], retry_available:true});
    assert.match(html, /Done 1 of 2/);
    assert.match(html, /Retry failed files/);
    assert.match(html, /Download ZIP/);
    assert.match(html, /2 files/);
    assert.match(html, /Настройки.jpg/);
    const card = fileCard({file:{name:'Настройки"<.png',size:2048},previewLoading:true},0,1,true);
    assert.match(card, /Preview Настройки&quot;&lt;.png/);
    assert.match(card, /Rotate Настройки&quot;&lt;.png by 90°/);
    assert.match(card, /2 KB/);
    assert.match(card, /Preparing thumbnail/);
    assert.doesNotMatch(card, /aria-label="Preview Настройки"</);
  } finally { setLocale('ru'); }
});
