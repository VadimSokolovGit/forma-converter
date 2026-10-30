import assert from 'node:assert/strict';
import test from 'node:test';
import {request} from '../src/frontend/js/shared/api.js';
import {MessageError, errorText, setLocale} from '../src/frontend/js/shared/i18n.js';
import {serverError, messageError, serverText, serverWarnings, warningErrors, intakeError, intakeMessages} from '../src/frontend/js/shared/server-errors.js';
import {desktop} from '../src/frontend/js/shared/desktop.js';

test('HTTP and native coded errors keep identity across locale switches', async context => {
  const info={code:'unsupported_conversion',parameters:{source:'.png',target:'xlsx'}};
  context.mock.method(globalThis,'fetch',async()=>({ok:false,status:400,json:async()=>({detail:'legacy',error_info:info})}));
  const original=Object.getOwnPropertyDescriptor(globalThis,'window');
  Object.defineProperty(globalThis,'window',{configurable:true,value:{pywebview:{api:{convert_local:async()=>({ok:false,error:'legacy',error_info:info})}}}});
  context.after(()=>{if(original) Object.defineProperty(globalThis,'window',original); else delete globalThis.window;});
  const errors=await Promise.all([request('/jobs').catch(e=>e),desktop.call('convert_local').catch(e=>e)]);
  for(const error of errors) {
    assert.ok(error instanceof MessageError);
    assert.equal(errorText(error,'en'),'Conversion from .png to xlsx is not supported.');
    assert.equal(errorText(error,'ru'),'Преобразование .png → xlsx не поддерживается.');
  }
});

test('unknown, inherited and malformed server codes preserve raw detail without interpreting text',()=>{
  for(const info of [{code:'toString',parameters:{}},{code:'future_code',parameters:{}},
    {code:'unsupported_conversion',parameters:{}},{code:'unknown_target',parameters:[]},
    {code:'preparation_engine_missing',parameters:{hint:'incomplete'}},
    {code:'hint_component_mac',parameters:{component_info:{code:'component_media',parameters:{}}}}]) {
    const error=serverError({detail:'Настройки.png: raw detail',error_info:info});
    assert.equal(error instanceof MessageError,false);
    assert.equal(errorText(error,'en'),'Настройки.png: raw detail');
  }
});

test('nested file progress keeps translated detail and raw fallback as separate data',()=>{
  const info={code:'job_file_progress',parameters:{current:2,total:3,detail:'legacy detail',
    detail_info:{code:'input_reading',parameters:{}}}};
  assert.equal(serverText(info,'legacy status','en'),'File 2/3 · Reading the source file');
  assert.equal(serverText(info,'legacy status','ru'),'Файл 2/3 · Читаем исходный файл');
  const error=messageError(info,'legacy status');
  assert.equal(errorText(error,'en'),'File 2/3 · Reading the source file');
  info.parameters.detail_info.code='future';
  assert.equal(serverText(info,'legacy status','en'),'File 2/3 · legacy detail');
});

test('converter progress formats page, attempt, encoder and media parameters in both languages',()=>{
  for(const [code,parameters,ru,en] of [
    ['progress_pdf_page',{page:6,total:9},'Страница 6/9','Page 6/9'],
    ['progress_bitrate_trial',{attempt:2,total:3},'Подбираем битрейт · попытка 2 из 3','Finding the bitrate · attempt 2 of 3'],
    ['progress_video_encode',{encoder:'<GPU>'},'Кодируем видео · <GPU>','Encoding video · <GPU>'],
    ['progress_media_processed',{elapsed:'12.5',duration:'60.0'},'Обработано 12.5 из 60.0 с','Processed 12.5 of 60.0 s'],
  ]) {
    assert.equal(serverText({code,parameters},'legacy','ru'),ru);
    assert.equal(serverText({code,parameters},'legacy','en'),en);
  }
});

test('warning rows localize coded records and retain unknown, mismatched and old text',()=>{
  const job={warnings:['old coded text','Настройки.png','raw unknown','stale row'],warning_details:[
    {warning_index:0,index:0,message:'old coded text',message_info:{code:'warning_image_target',parameters:{}}},
    {warning_index:0,index:1,message:'old coded text',message_info:{code:'warning_image_target',parameters:{}}},
    {warning_index:2,message:'raw unknown',message_info:{code:'future_warning',parameters:{}}},
    {warning_index:3,message:'different row',message_info:{code:'warning_image_target',parameters:{}}},
  ]};
  setLocale('en');
  try {
    assert.deepEqual(serverWarnings(job),['JPEG/WebP: quality may decrease to reach the target size.','Настройки.png','raw unknown','stale row']);
    assert.match(errorText(warningErrors(job)[0],'ru'),/для достижения целевого размера/);
    assert.deepEqual(serverWarnings({warnings:['legacy only']}),['legacy only']);
    assert.equal(job.warnings[0],'old coded text');
  } finally {setLocale('ru');}
});

test('nested engine hint follows the current locale while preserving the installer option label',()=>{
  const hint={code:'hint_component_windows',parameters:{name:'Аудио и видео — FFmpeg',component:'legacy name',
    component_info:{code:'component_media',parameters:{}}}};
  const error=messageError({code:'preparation_engine_missing',parameters:{engine:'FFmpeg',hint:'legacy hint',hint_info:hint}});
  assert.match(errorText(error,'en'),/^The FFmpeg engine is not installed\. Install the Forma Audio and video — FFmpeg component:/);
  assert.match(errorText(error,'en'),/“Аудио и видео — FFmpeg”/);
  assert.match(errorText(error,'ru'),/^Не установлен движок FFmpeg\. Установите компонент Forma Аудио и видео — FFmpeg:/);
  const mac={...hint,code:'hint_component_mac'};
  assert.match(serverText(mac,'legacy','en'),/Install the full Mac version of Forma from the DMG/);
});

test('joined scan notes keep nested error identity during locale changes without rewriting the image',()=>{
  const notes=new MessageError('images.scan.joinNotes',{
    first:messageError({code:'scan_angle_uncertain',parameters:{}},'legacy angle'),
    second:messageError({code:'scan_text_not_found',parameters:{}},'legacy margins'),
  });
  assert.match(errorText(notes,'en'),/tilt could not be determined.*No text area was found/);
  assert.match(errorText(notes,'ru'),/Наклон не определён.*Область с текстом не найдена/);
});

test('transport messages localize safe scan errors and interpolate a filename as data',()=>{
  assert.equal(serverText({code:'scan_failed',parameters:{}},'legacy','en'),'Could not process the scan. Check the image.');
  assert.equal(serverText({code:'native_check_parameters',parameters:{}},'legacy','en'),'Check the file and selected settings.');
  assert.equal(serverText({code:'filename_empty',parameters:{name:'Настройки.png'}},'legacy','en'),'The file “Настройки.png” is empty.');
});

test('native error lists retain names and legacy rows while coded causes follow locale',()=>{
  const result={errors:['legacy combined row','legacy raw row'],error_details:[{
    error_index:0,message:'legacy combined row',name:'Настройки.png',
    message_info:{code:'native_file_rejected',parameters:{name:'Настройки.png',detail:'private OS path',
      detail_info:{code:'native_file_missing',parameters:{}}}},
  }]};
  const error=intakeError(result);
  assert.equal(errorText(error,'en'),'“Настройки.png”: The file was not found. Add it again.\nlegacy raw row');
  assert.equal(errorText(error,'ru'),'«Настройки.png»: Файл не найден. Добавьте его заново.\nlegacy raw row');
  const messages=intakeMessages(result);
  assert.equal(messages[0].key,'server.nativeFileRejected');
  assert.equal(messages[1],'legacy raw row');
  assert.equal(result.errors[0],'legacy combined row');
  assert.equal(intakeError({errors:[]}),null);
});

test('service messages format explicit preview, queue, archive and transition codes',()=>{
  for(const [code,parameters,expected] of [
    ['preview_pdf_pages_limit',{maximum:200},'Preview supports PDF files with up to 200 pages.'],
    ['queue_full',{},'The queue is full. Wait for the current jobs to finish.'],
    ['archive_password',{},'The archive is password-protected.'],
    ['job_transition_invalid',{previous:'done',requested:'running'},'Invalid state transition: done → running.'],
  ]) assert.equal(serverText({code,parameters},'legacy','en'),expected);
});

test('data and image failures translate codes while preserving worksheet names and limits',()=>{
  const sheet='Настройки <name>';
  assert.equal(serverText({code:'data_sheet_missing',parameters:{sheet}},'legacy','en'),`The workbook has no worksheet named “${sheet}”. Select a worksheet from the list.`);
  assert.equal(serverText({code:'image_frames_limit',parameters:{maximum:42}},'legacy','en'),'Too many frames: the maximum is 42.');
  assert.equal(serverText({code:'photo_icc_invalid',parameters:{}},'legacy','en'),'The ICC profile is damaged. Choose Remove profile to export without it.');
});

test('process and media failures localize safe codes and timeout parameters',()=>{
  assert.equal(serverText({code:'engine_process_timeout',parameters:{minutes:'2.5'}},'legacy','en'),
    'The processing time limit was exceeded (2.5 min). Try less demanding settings or a smaller file.');
  assert.equal(serverText({code:'media_audio_missing',parameters:{}},'legacy','en'),
    'The file has no audio track. Choose a video format or a file with audio.');
  assert.equal(serverText({code:'ebook_drm',parameters:{}},'legacy','en'),
    'The book is DRM-protected. Use a legally obtained DRM-free copy.');
});

test('PDF/OCR and protocol errors have explicit messages with legacy fallback',()=>{
  assert.equal(serverText({code:'pdf_password',parameters:{}},'legacy','en'),'The PDF is password-protected. Save a copy without a password first.');
  assert.equal(serverText({code:'pdf_merge_limit',parameters:{maximum:120}},'legacy','en'),'A merged PDF can contain at most 120 pages.');
  assert.equal(serverText({code:'pdf_pages_limit',parameters:{maximum:120}},'legacy','en'),'The PDF has more than 120 pages. Split the document into parts.');
  assert.equal(serverText({code:'worker_input_timeout',parameters:{minutes:'30'}},'legacy','en'),'The file processing time limit was exceeded (30 min).');
  assert.equal(serverText({code:'ocr_engine_missing',parameters:{hint:'custom legacy hint'}},'legacy','en'),'OCR is unavailable. custom legacy hint');
});

test('non-JSON HTTP failures retain status parameters for later locale changes', async context => {
  context.mock.method(globalThis,'fetch',async()=>({ok:false,status:503,json:async()=>{throw new SyntaxError('not JSON');}}));
  const error=await request('/formats').catch(error=>error);
  assert.ok(error instanceof MessageError);
  assert.equal(error.messageKey,'http.status');
  assert.deepEqual(error.parameters,{status:503});
  setLocale('en');
  try { assert.equal(errorText(error),'The server returned error 503'); }
  finally {setLocale('ru');}
});

test('legacy detail remains available verbatim until the server supplies a stable error code', async context => {
  context.mock.method(globalThis,'fetch',async()=>({ok:false,status:400,json:async()=>({detail:'custom technical detail'})}));
  await assert.rejects(request('/inspect'),{message:'custom technical detail'});
});
