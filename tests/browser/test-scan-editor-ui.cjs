const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const server = startServer();
  server.stderr.on('data', (data) => process.stderr.write(data));
  let browser;
  try {
    const [line] = await serverReady(server);
    const {url, fixtures} = JSON.parse(line);
    browser = await launchBrowser();
    const page = await browser.newPage();
    page.setDefaultTimeout(15000); page.setDefaultNavigationTimeout(15000);
    const errors = [];
    page.on('console', msg => { if(msg.type()==='error') console.error(msg.text()); });
    page.on('response', async res => { if(res.status()>=400) console.error(res.url(), await res.text()); });
    page.on('pageerror', (error) => errors.push(error.message));
    if (process.env.FORMA_TEST_OLD_SERVER) await page.route('**/api/editor/source', route => route.fulfill({status:405,contentType:'application/json',body:JSON.stringify({detail:'Method Not Allowed'})}));
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#formats-list').children.length > 0);
    await page.locator('#file-input').setInputFiles([path.join(fixtures, 'scan.png'), path.join(fixtures, 'photo.png')]);
    await page.locator('#edit-input-files:not(:disabled)').waitFor();
    await page.locator('#edit-input-files').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor [data-edit-tool="crop"]').disabled);
    assert.equal(await page.locator('#image-editor-filmstrip button').count(), 2);
    assert.equal(await page.locator('#image-editor input[type=file], #image-editor .drop-zone').count(), 0);
    assert.match(await page.locator('#image-editor-name').innerText(), /1054 × 868 px/);
    const imageData = () => page.evaluate(() => document.querySelector('#image-editor-canvas').toDataURL());
    const original = await imageData();
    await page.locator('#image-editor-scan summary').click();
    assert.equal(await page.locator('#scan-angle').isDisabled(), true);
    await page.locator('#scan-preview').click();
    await page.locator('#scan-apply').waitFor({state:'visible'});
    assert.equal(await page.locator('#image-editor-apply').isDisabled(), true);
    assert.equal(await page.locator('#image-editor-copy').isDisabled(), true);
    await page.locator('#scan-compare').click();
    await page.waitForFunction(() => !document.querySelector('#scan-compare').disabled);
    assert.equal(await imageData(), original);
    await page.locator('#scan-cancel').click();
    await page.locator('#scan-apply').waitFor({state:'hidden'});
    assert.equal(await imageData(), original);
    await page.locator('#scan-crop').check();
    await page.locator('#scan-mode').selectOption('bw');
    await page.locator('#scan-preview').click();
    await page.locator('#scan-apply').waitFor({state:'visible'});
    const processed = await imageData(); assert.notEqual(processed, original);
    await page.evaluate(() => {
      const select=document.querySelector('#interface-language');select.value='en';select.dispatchEvent(new Event('change'));
    });
    assert.equal(await imageData(),processed);
    assert.equal(await page.locator('#scan-mode').inputValue(),'bw');
    assert.equal(await page.locator('#scan-crop').isChecked(),true);
    assert.equal(await page.locator('#image-editor-apply').isDisabled(),true);
    assert.match(await page.locator('#image-editor-message').innerText(),/^Cleanup preview/);
    assert.equal(await page.locator('#scan-compare').innerText(),'Show original');
    await page.evaluate(() => {
      const select=document.querySelector('#interface-language');select.value='ru';select.dispatchEvent(new Event('change'));
    });
    assert.equal(await imageData(),processed);
    assert.match(await page.locator('#image-editor-message').innerText(),/^Предпросмотр обработки/);
    await page.screenshot({path:'storage/test-results/scan-editor.png', animations:'disabled'});
    await page.locator('#scan-preview').click();
    await page.waitForFunction(() => !document.querySelector('#scan-preview').disabled);
    assert.equal(await imageData(), processed, 'Repeated preview must start from the same original draft');
    await page.locator('#scan-apply').click();
    await page.locator('#scan-apply').waitFor({state:'hidden'});
    await page.locator('#image-editor-undo').click();
    // Undo is disabled during asynchronous restore as well as at history start.
    // Redo becomes enabled only after the original bitmap has finished loading.
    await page.waitForFunction(() => document.querySelector('#image-editor-undo').disabled && !document.querySelector('#image-editor-redo').disabled);
    assert.equal(await imageData(), original);
    await page.locator('#image-editor-redo').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor-undo').disabled);
    assert.equal(await imageData(), processed);
    await page.locator('[data-editor-index="1"]').click();
    await page.waitForFunction(() => document.querySelector('#image-editor-canvas').width === 96);
    await page.waitForFunction(() => !document.querySelector('#image-editor [data-edit-tool="crop"]').disabled);
    await page.locator('[data-editor-index="0"]').click();
    await page.waitForFunction(() => document.querySelector('#image-editor-canvas').width > 100);
    await page.waitForFunction(() => !document.querySelector('#image-editor [data-edit-tool="crop"]').disabled);
    assert.equal(await imageData(), processed);
    await page.locator('#image-editor-apply').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor').open);
    assert.match(await page.locator('#file-list').innerText(), /scan-edited.png/);
    const ocr = await page.evaluate(async () => (await (await fetch('/api/formats')).json()).engines.ocr.available);
    if (ocr) {
      await page.locator('#file-list [data-remove="1"]').click();
      await page.evaluate(() => { const field = document.querySelector('#target-format'); field.value='txt'; field.dispatchEvent(new Event('change')); });
      await page.locator('#convert-button').click();
      await page.locator('#active-job .job-status.done').waitFor({state:'attached',timeout:60000});
      const text = await page.evaluate(async () => {
        const jobs = await (await fetch('/api/jobs')).json();
        return (await fetch('/api/jobs/'+jobs[0].id+'/files/'+jobs[0].outputs[0].id)).text();
      });
      assert.match(text, /DOCUMENT|Invoice|Readable/i);
      console.log('Real OCR of cleaned scan passed.');
    }
    await page.locator('#clear-files').click();
    const blank=await page.evaluate(()=>{
      const canvas=document.createElement('canvas');canvas.width=96;canvas.height=64;
      const context=canvas.getContext('2d');context.fillStyle='white';context.fillRect(0,0,96,64);
      return Array.from(atob(canvas.toDataURL('image/png').split(',')[1]),character=>character.charCodeAt(0));
    });
    await page.locator('#file-input').setInputFiles({name:'Настройки.png',mimeType:'image/png',buffer:Buffer.from(blank)});
    await page.locator('#edit-input-files:not(:disabled)').waitFor();
    await page.locator('#edit-input-files').click();
    await page.waitForFunction(()=>!document.querySelector('#image-editor [data-edit-tool="crop"]').disabled);
    if(!await page.locator('#scan-preview').isVisible()) await page.locator('#image-editor-scan summary').click();
    await page.locator('#scan-auto').check();await page.locator('#scan-crop').check();
    await page.locator('#scan-preview').click();
    await page.locator('#scan-apply').waitFor({state:'visible'});
    const blankPixels=await imageData();
    assert.match(await page.locator('#image-editor-message').innerText(),/Наклон не определён.*Область с текстом не найдена/);
    await page.evaluate(()=>{const language=document.querySelector('#interface-language');language.value='en';language.dispatchEvent(new Event('change'));});
    assert.match(await page.locator('#image-editor-message').innerText(),/tilt could not be determined.*No text area was found/);
    assert.equal(await imageData(),blankPixels);
    assert.equal(await page.locator('#image-editor-apply').isDisabled(),true);
    await page.evaluate(()=>{const language=document.querySelector('#interface-language');language.value='ru';language.dispatchEvent(new Event('change'));});
    assert.match(await page.locator('#image-editor-message').innerText(),/Наклон не определён.*Область с текстом не найдена/);
    assert.equal(await imageData(),blankPixels);
    assert.deepEqual(errors, []);
    console.log('Scan UI passed: preview, original comparison, cancel, repeat without cumulative damage, accept, undo/redo and independent files.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
