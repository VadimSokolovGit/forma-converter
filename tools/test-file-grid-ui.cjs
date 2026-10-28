const assert = require('node:assert/strict');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {createInterface}=require('node:readline');
const path=require('node:path');
const {chromium}=require('playwright');
(async()=>{
 const server=spawn(path.resolve('.venv/Scripts/python.exe'),['tools/ui_test_server.py'],{windowsHide:true,env:{...process.env,PYTHONUTF8:'1'}});
 let browser; server.stderr.on('data',d=>process.stderr.write(d));
 try {
  const [line]=await once(createInterface({input:server.stdout}),'line');const ready=JSON.parse(line);
  browser=await chromium.launch({headless:true,channel:'msedge'});
  const page=await browser.newPage({viewport:{width:1600,height:1000},colorScheme:'dark'});
  const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto(ready.url);
  await page.waitForFunction(()=>document.querySelector('#target-format').options.length>4);
  await page.locator('#file-input').setInputFiles(['photo.png','detail.png','six.pdf','video.mp4'].map(n=>path.join(ready.fixtures,n)));
  await page.locator('.file-row').nth(3).waitFor();
  await page.waitForFunction(()=>document.querySelectorAll('.file-thumbnail img').length===3);
  const sizes=await page.locator('.file-row').evaluateAll(rows=>rows.map(el=>({w:el.getBoundingClientRect().width,h:el.getBoundingClientRect().height,inside:el.parentElement.parentElement.id})));
  assert(sizes.every(s=>Math.abs(s.w-s.h)<2 && s.inside==='file-area'),JSON.stringify(sizes));
  await page.screenshot({path:'storage/ui-tests/file-grid-wide.png',fullPage:true});
  let pickers=0;page.on('filechooser',()=>pickers++);
  await page.locator('[data-move="0"][data-direction="1"]').click();
  assert.equal(await page.locator('.file-row strong').first().textContent(),'detail.png');
  await page.locator('[data-remove="1"]').click();assert.equal(await page.locator('.file-row').count(),3);assert.equal(pickers,0);
  await page.locator('#file-area').dispatchEvent('drop',{dataTransfer:await page.evaluateHandle(()=>{const data=new DataTransfer();data.items.add(new File(['hello'],'note.txt',{type:'text/plain'}));return data;})});
  await page.locator('.file-row').nth(3).waitFor();
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:'storage/ui-tests/file-grid-mobile.png',fullPage:true});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  const mobile=await page.locator('.file-row').evaluateAll(rows=>rows.map(el=>{const r=el.getBoundingClientRect();return {w:r.width,h:r.height};}));
  assert(mobile.every(s=>Math.abs(s.w-s.h)<2),JSON.stringify(mobile));
  await page.locator('#clear-files').click();assert.equal(await page.locator('.file-row').count(),0);
  assert(!await page.locator('#file-area').evaluate(el=>el.classList.contains('has-files')));

  await page.setViewportSize({width:1600,height:1000});
  await page.locator('#file-input').setInputFiles(['photo.png','detail.png'].map(n=>path.join(ready.fixtures,n)));
  await page.waitForFunction(()=>document.querySelectorAll('.file-thumbnail img').length===2);
  await page.dragAndDrop('[data-file-index="1"]','[data-file-index="0"]',{sourcePosition:{x:20,y:60},targetPosition:{x:5,y:60}});
  assert.equal(await page.locator('.file-row strong').first().textContent(),'detail.png');
  await page.locator('.file-row').first().hover();
  await page.locator('[data-rotate="0"]').click();
  await page.waitForFunction(()=>document.querySelector('.file-rotation-badge')?.textContent.startsWith('90') && document.querySelector('.file-thumbnail img').naturalHeight>document.querySelector('.file-thumbnail img').naturalWidth);
  await page.locator('#format-trigger').click();await page.locator('#format-query').fill('bmp');await page.locator('[data-format="bmp"]').first().click();
  const submitted=page.waitForResponse(r=>r.url().endsWith('/api/jobs')&&r.request().method()==='POST');
  await page.locator('#convert-button').click();const job=await (await submitted).json();
  console.log('submitted',job.id,job.options.input_rotations);assert.deepEqual(job.options.input_rotations,[90,0]);assert.equal(job.names[0],'detail.png');
  await page.locator('#active-job .job-status.done').waitFor({state:'attached'});
  const dimensions=await page.evaluate(async id=>{const job=await(await fetch('/api/jobs/'+id)).json();if(!job.outputs?.length) throw Error(JSON.stringify(job));const blob=await(await fetch('/api/jobs/'+id+'/files/'+job.outputs[0].id)).blob();const image=await createImageBitmap(blob);return [image.width,image.height];},job.id);
  assert.deepEqual(dimensions,[900,1200]);
  await page.screenshot({path:'storage/ui-tests/file-grid-rotated.png',fullPage:true});
  assert.equal(errors.length,0,errors.join('\n'));

  console.log('Grid passed: square cards, previews, reorder/remove without picker, external drop, mobile, clear, real mouse drag, per-file turn and converted pixels dimensions');
 }finally{if(browser)await browser.close();server.stdin.end('\n');}
})().catch(e=>{console.error(e);process.exitCode=1});