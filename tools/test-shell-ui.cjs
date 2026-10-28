const {spawn}=require('node:child_process');const {createInterface}=require('node:readline');const {once}=require('node:events');const {chromium}=require('playwright');const fs=require('node:fs/promises');const path=require('node:path');
(async()=>{
 const server=spawn(path.join(process.cwd(),'.venv/Scripts/python.exe'),['tools/ui_test_server.py'],{windowsHide:true,env:{...process.env,PYTHONUTF8:'1'}});let browser;server.stderr.on('data',d=>process.stderr.write(d));
 try{
 const [line]=await once(createInterface({input:server.stdout}),'line');const ready=JSON.parse(line);const photo=(await fs.readFile(path.join(ready.fixtures,'photo.png'))).toString('base64');
 browser=await chromium.launch({headless:true,channel:'msedge'});const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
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
 if(errors.length)throw Error(errors.join('\n'));console.log('Shell UI passed: multiple files, no conversion on Open, isolated quick-action batch, real JPEG output and photo profile');
 }finally{if(browser)await browser.close();server.stdin.end('\n');}
})().catch(e=>{console.error(e);process.exitCode=1});
