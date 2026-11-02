const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const assert=require('node:assert/strict');
const path=require('node:path');
(async()=>{
  const server = startServer();
  server.stderr.on('data',data=>process.stderr.write(data));
  let browser;
  try {
    const [line]=await serverReady(server);
    const ready=JSON.parse(line);
    browser=await launchBrowser();
    const page=await browser.newPage();
    const errors=[], submitted=[];
    page.on('pageerror',error=>errors.push(error.message));
    page.on('request',request=>{
      if(request.method()==='POST'&&new URL(request.url()).pathname==='/api/jobs')submitted.push(request);
    });
    await page.goto(ready.url);
    await page.waitForFunction(()=>document.querySelector('#target-format').options.length>4);
    await page.locator('#interface-language').selectOption('en');
    const formats=page.waitForResponse(response=>new URL(response.url()).pathname==='/api/formats');
    assert.equal(await page.evaluate(async()=>{
      const app=await import('/app.js');
      const first=app.startApp();
      if(first!==app.startApp())return false;
      app.stopApp();
      return !first.active && app.startApp()!==first;
    }),true);
    await formats;
    await page.locator('#interface-language').selectOption('ru');
    await page.waitForFunction(()=>document.documentElement.lang==='ru');
    assert.match(await page.locator('#settings-view h1').innerText(), /Настройки/);
    await page.locator('#file-input').setInputFiles(path.join(ready.fixtures,'photo.png'));
    await page.locator('#file-list .file-row').waitFor();
    await page.locator('#convert-button').click();
    await page.waitForFunction(()=>document.querySelector('#active-job').classList.contains('result-complete'));
    assert.equal(submitted.length,1,'remount must not duplicate the conversion handler');
    assert.deepEqual(errors,[]);
    console.log('Frontend lifecycle passed: explicit mount, idempotent startup, cleanup, remount and one conversion.');
  } finally {
    await browser?.close();await stopServer(server);
  }
})().catch(error=>{console.error(error);process.exitCode=1;});
