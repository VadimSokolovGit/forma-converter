const {spawn}=require('node:child_process');
const {createInterface}=require('node:readline');
const {once}=require('node:events');
const {chromium}=require('playwright');
const path=require('node:path');
(async()=>{
 const root=process.cwd(); const server=spawn(path.join(root,'.venv/Scripts/python.exe'),['tools/ui_test_server.py'],{windowsHide:true,env:{...process.env,PYTHONUTF8:'1'}});
 let browser;server.stderr.on('data',d=>process.stderr.write(d));
 try {
 const [line]=await once(createInterface({input:server.stdout}),'line');const ready=JSON.parse(line);
 browser=await chromium.launch({headless:true,channel:"msedge"});const page=await browser.newPage({viewport:{width:1400,height:900}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
 await page.goto(ready.url);await page.locator('[data-view=compression]').click();
 await page.locator('#compression-files').setInputFiles(path.join(ready.fixtures,'photo.png'));
 await page.locator('#compression-submit').click();await page.waitForFunction(()=>document.querySelector('#compression-status').textContent.startsWith('Готово'),{},{timeout:60000});
 if(await page.locator('#compression-results a').count()!==1)throw Error('Missing result');
 await page.screenshot({path:'storage/ui-tests/compression.png',fullPage:true});
 await page.setViewportSize({width:390,height:800});if(!await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth))throw Error('Overflow');
 await page.locator('#compression-action').selectOption('pack');if(!await page.locator('#compression-format').isVisible())throw Error('Format hidden');
 await page.locator('[data-view=converter]').click();if(!await page.locator('#converter-view').isVisible())throw Error('Navigation');
 if(errors.length)throw Error(errors.join('\n'));console.log('Compression UI passed: navigation, upload, real result, modes, mobile, no JS errors');
 } finally {if(browser)await browser.close();server.stdin.end('\n');}
})().catch(e=>{console.error(e);process.exitCode=1});

