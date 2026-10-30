import assert from 'node:assert/strict';
import test from 'node:test';
import {progressPresentation, durationText, inputRecords} from '../src/frontend/js/shared/input-progress.js';
import {setLocale} from '../src/frontend/js/shared/i18n.js';
test('per-file states distinguish prepared output from published result',()=>{
  assert.equal(progressPresentation({status:'queued'}).label,'Ожидает');
  assert.equal(progressPresentation({status:'converted'}).label,'Обработан · сохраняем');
  assert.equal(progressPresentation({status:'done'}).label,'Готов');
  assert.equal(progressPresentation({status:'failed'}).label,'Ошибка');
});
test('media processed time is shown while unknown ETA is omitted',()=>{
  assert.equal(progressPresentation({status:'running',media_elapsed:30,media_duration:120,eta_seconds:null}).description,'Обработано 0:30 из 2:00');
  assert.match(progressPresentation({status:'running',media_elapsed:30,media_duration:120,eta_seconds:95}).description,/Осталось ≈ 2 мин/);
  assert.doesNotMatch(progressPresentation({status:'done',eta_seconds:95}).description,/Осталось/);
  assert.equal(durationText(3661),'1 ч 1 мин 1 с');
  assert.equal(durationText(.3),'менее 1 с');
});
test('old jobs use explicit failures without guessing which file is running',()=>{
  const job={names:['same','same'],status:'partial',failures:[{index:1}]};
  assert.deepEqual(inputRecords(job).map((item)=>item.status),['done','failed']);
  assert.ok(inputRecords({...job,status:'running',failures:[]}).every((item)=>item.status==='queued'));
});

test('English time and per-file state use keys while unknown states remain safe', () => {
  setLocale('en');
  try {
    assert.equal(durationText(3661), '1 h 1 min 1 s');
    assert.equal(progressPresentation({status:'converted'}).label, 'Processed · saving');
    assert.equal(progressPresentation({status:'running',media_elapsed:30,media_duration:120,eta_seconds:95}).description,
      'Processed 0:30 of 2:00 · Remaining ≈ 2 min');
    assert.equal(progressPresentation({status:'processed'}).label, 'Waiting');
  } finally { setLocale('ru'); }
});
