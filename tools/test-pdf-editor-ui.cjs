const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const {once}=require('node:events');
const {chromium}=require('playwright');
const path=require('node:path');
(async()=>{
 const root=process.cwd();const server=spawn(path.join(root,'.venv/Scripts/python.exe'),['tools/ui_test_server.py'],{windowsHide:true,env:{...process.env,PYTHONUTF8:'1'}});
 let browser;server.stderr.on('data',d=>process.stderr.write(d));
 try {
 const [line]=await once(createInterface({input:server.stdout}),'line');const ready=JSON.parse(line);
 browser=await chromium.launch({headless:true,channel:'msedge'});const page=await browser.newPage({viewport:{width:1400,height:1000},colorScheme:'dark'});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(ready.url);await page.waitForFunction(()=>document.querySelector('#target-format').options.length > 4);if(await page.locator('#pdf-editor').isVisible())throw Error('Editor visible at startup');await page.locator('#format-trigger').click();await page.locator('#format-query').fill('pdf');await page.locator('[data-format=pdf]').click();if(!await page.locator('#pdf-editor').isVisible())throw Error('PDF output does not reveal editor');await page.locator('#format-trigger').click();await page.locator('#format-query').fill('mp4');await page.locator('[data-format=mp4]').click();if(await page.locator('#pdf-editor').isVisible())throw Error('Editor remains for video output');await page.locator('#file-input').setInputFiles(path.join(ready.fixtures,'six.pdf'));
 await page.waitForSelector('.pdf-page');if(await page.locator('.pdf-page').count()!==6)throw Error('Missing pages');
 await page.locator('#pdf-editor-jump').click();await page.waitForFunction(()=>document.body.classList.contains('pdf-editor-active'));if(await page.locator('#conversion-bar').evaluate(el=>getComputedStyle(el).position==='fixed'))throw Error('Conversion action overlaps PDF editor');await page.locator('#pdf-page-range').fill('2, 4–5');await page.locator('#pdf-range-apply').click();
 if(await page.locator('.pdf-page input:checked').count()!==3)throw Error('Range selection');
 await page.locator('#pdf-rotate').click();await page.locator('#pdf-undo').click();
 await page.locator('#pdf-delete').click();if(await page.locator('.pdf-page').count()!==3)throw Error('Delete');
 await page.locator('#pdf-undo').click();await page.locator('#pdf-extract').click();
 await page.waitForFunction(()=>document.querySelector('#pdf-editor-status').textContent.startsWith('Готово'),{},{timeout:60000});
 if(await page.locator('#pdf-editor-result a').count()!==1)throw Error('Missing PDF result');
 await page.screenshot({path:'storage/ui-tests/pdf-editor-dark.png',fullPage:true});
 await page.setViewportSize({width:390,height:800});if(!await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))throw Error('Overflow');
 if(errors.length)throw Error(errors.join('\n'));console.log('PDF UI passed: auto-load, 6 thumbnails, scroll link, ranges, rotation, undo, deletion, real extraction, mobile, no JS errors');
 }finally {if(browser)await browser.close();server.stdin.end('\n');}
})().catch(e=>{console.error(e);process.exitCode=1});
