const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const fs=require('node:fs/promises');const path=require('node:path');
(async()=>{
 const server = startServer();let browser;server.stderr.on('data',d=>process.stderr.write(d));
 try{
 const [line]=await serverReady(server);const ready=JSON.parse(line);const photo=(await fs.readFile(path.join(ready.fixtures,'photo.png'))).toString('base64');
 browser=await launchBrowser();const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.addInitScript(({photo})=>{
 const ok=value=>({ok:true,value});window.shellPending=[];window.quickCalls=[];
 window.pywebview={api:{settings:async()=>ok({folder:'test-results',auto_save:false}),saved_jobs:async()=>ok({}),release_inputs:async()=>ok(true),take_open_requests:async()=>ok(window.shellPending.splice(0)),preview_input:async()=>ok({kind:'image',page_count:1,pages:[{number:1,image:'data:image/png;base64,'+photo,width:96,height:64}]}),convert_local:async(ids,target,options)=>{
 window.quickCalls.push({ids,target,options});const body=new FormData();ids.forEach(id=>body.append('files',new File([Uint8Array.from(atob(photo),c=>c.charCodeAt(0))],id+'.png',{type:'image/png'})));body.append('target',target);body.append('options',JSON.stringify(options));const response=await fetch('/api/jobs',{method:'POST',body});const job=await response.json();if(!response.ok)throw Error(JSON.stringify(job));window.shellJob=job.id;return ok(job);
 }}};
 },{photo});
 await page.goto(ready.url);await page.waitForFunction(()=>document.querySelector('#target-format').options.length>4);
 await page.evaluate(()=>{window.shellPending.push({profile:'open',files:[{nativeId:'first',name:'Фото 1.png',size:200},{nativeId:'second',name:'Фото 2.png',size:200}],errors:[]});window.dispatchEvent(new Event('forma:desktopchanged'));});
 await page.waitForFunction(()=>document.querySelectorAll('#file-list .file-row').length===2);
 if(await page.evaluate(()=>window.quickCalls.length)!==0)throw Error('Open unexpectedly converted');
 await page.evaluate(()=>{window.shellPending.push({profile:'photo',files:[{nativeId:'third',name:'Фото 3.png',size:200}],errors:[]});window.dispatchEvent(new Event('forma:desktopchanged'));});
 await page.waitForFunction(()=>window.quickCalls.length===1);
 await page.waitForFunction(async()=>{const j=await(await fetch('/api/jobs/'+window.shellJob)).json();return j.status==='done';},{},{timeout:30000});
 const call=await page.evaluate(()=>window.quickCalls[0]);if(call.target!=='jpg'||call.options.quality!==80||call.options.max_side!==1920||call.ids.join()!=='third')throw Error('Incorrect quick action: '+JSON.stringify(call));

 await page.locator('#active-job .job-status.done').waitFor({state:'attached'});
 await page.evaluate(()=>{window.shellPending.push({profile:'compress',files:[{nativeId:'fourth',name:'Photo4.png',size:200},{nativeId:'fifth',name:'Photo5.png',size:200}],errors:[]});window.dispatchEvent(new Event('forma:desktopchanged'));});
 await page.waitForFunction(()=>!document.querySelector('#compression-view').hidden&&document.querySelectorAll('#compression-selection .file-row').length===2);
 if(await page.evaluate(()=>window.quickCalls.length)!==1)throw Error('Compression unexpectedly started before settings review');
 if(await page.locator('#compression-action').inputValue()!=='compress')throw Error('Wrong compression action');
 await page.locator('#compression-submit').click();
 await page.waitForFunction(()=>document.querySelector('#compression-status').textContent.startsWith('Готово'));
 const compression=await page.evaluate(()=>window.quickCalls[1]);
 if(compression.options.operation!=='compress'||compression.ids.join()!=='fourth,fifth')throw Error('Wrong Explorer compression files');
 await page.evaluate(()=>{window.shellPending.push({profile:'compress',files:[{nativeId:'arbitrary',name:'Data.custom',size:200}],errors:[]});window.dispatchEvent(new Event('forma:desktopchanged'));});
 await page.waitForFunction(()=>document.querySelector('#compression-action').value==='pack');
 if(await page.locator('#compression-selection .file-row').count()!==1)throw Error('Previous compression files mixed into new request');
 if(await page.locator('#compression-format').inputValue()!=='zip')throw Error('ZIP fallback not selected');
 await page.evaluate(()=>{
   window.nativeErrorFixture={files:[],errors:['legacy error row'],error_details:[{error_index:0,message:'legacy error row',name:'Настройки.png',
     message_info:{code:'native_file_rejected',parameters:{name:'Настройки.png',detail:'legacy cause',detail_info:{code:'native_file_missing',parameters:{}}}}}]};
   window.dispatchEvent(new CustomEvent('forma:nativefiles',{detail:window.nativeErrorFixture}));
 });
 if(!/Настройки.png.*Файл не найден/.test(await page.locator('#toast').innerText()))throw Error('Native intake RU error missing');
 await page.locator('#interface-language').selectOption('en');
 if(!/Настройки.png.*The file was not found/.test(await page.locator('#toast').innerText()))throw Error('Native intake error did not change language');
 await page.evaluate(()=>window.dispatchEvent(new CustomEvent('forma:compressionnativefiles',{detail:window.nativeErrorFixture})));
 if(!/Настройки.png.*The file was not found/.test(await page.locator('#compression-error').innerText()))throw Error('Compression intake coded error missing');
 await page.locator('#interface-language').selectOption('ru');
 if(!/Настройки.png.*Файл не найден/.test(await page.locator('#compression-error').innerText()))throw Error('Compression intake error did not change language');
 await page.evaluate(()=>{window.shellPending.push({...window.nativeErrorFixture,profile:'open'});window.dispatchEvent(new Event('forma:desktopchanged'));});
 await page.waitForFunction(()=>!document.querySelector('#converter-view').hidden&&!document.querySelector('#toast').hidden);
 await page.locator('#interface-language').selectOption('en');
 if(!/Настройки.png.*The file was not found/.test(await page.locator('#toast').innerText()))throw Error('Shell intake error did not change language');
 await page.evaluate(()=>{
   window.pywebview.api.saved_jobs=async ids=>({ok:true,value:Object.fromEntries(ids.map(id=>[id,{files:{},error:'legacy save error',error_info:{code:'result_save_failed',parameters:{}}}]))});
   window.dispatchEvent(new Event('forma:desktopchanged'));
 });
 await page.waitForFunction(()=>document.querySelector('#active-job .job-error')?.textContent.includes('Could not save the file'));
 await page.locator('#interface-language').selectOption('ru');
 if(!/Не удалось сохранить файл/.test(await page.locator('#active-job .job-error').innerText()))throw Error('Persisted native saving error did not change language');
 if(errors.length)throw Error(errors.join('\n'));console.log('Shell UI passed: conversion actions, Explorer compression, real processing, ZIP fallback and coded native intake/saving errors in RU/EN (bridge stub)');
 }finally{if(browser)await browser.close();await stopServer(server);}
})().catch(e=>{console.error(e);process.exitCode=1});
