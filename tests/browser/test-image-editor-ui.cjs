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
    await page.locator('#file-input').setInputFiles([path.join(fixtures, 'detail.png'), path.join(fixtures, 'photo.png')]);
    await page.locator('#edit-input-files:not(:disabled)').waitFor();
    await page.locator('#edit-input-files').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor [data-edit-tool="crop"]').disabled);
    assert.equal(await page.locator('#image-editor-filmstrip button').count(), 2);
    const original = (await require('node:fs/promises').readFile(path.join(fixtures, 'detail.png'))).toString('base64');
    const identical = await page.evaluate(async (original) => {
      const expected = new Image(); expected.src = 'data:image/png;base64,' + original; await expected.decode();
      const reference = document.createElement('canvas'); reference.width = expected.naturalWidth; reference.height = expected.naturalHeight;
      reference.getContext('2d').drawImage(expected, 0, 0);
      const actual = document.querySelector('#image-editor-canvas');
      const a = actual.getContext('2d').getImageData(0,0,actual.width,actual.height).data;
      const b = reference.getContext('2d').getImageData(0,0,reference.width,reference.height).data;
      return a.length === b.length && a.every((value,index) => value === b[index]);
    }, original);
    assert.equal(identical, true, 'Editor must show the exact uploaded image pixels');

    assert.equal(await page.locator('#image-editor input[type=file], #image-editor .drop-zone').count(), 0);
    assert.match(await page.locator('#image-editor-name').innerText(), /1200 × 900 px/);
    const drag = async (tool, x1=.1, y1=.1, x2=.7, y2=.7) => {
      await page.locator(`[data-edit-tool="${tool}"]`).click();
      const box = await page.locator('#image-editor-stage .upper-canvas').boundingBox();
      await page.mouse.move(box.x+box.width*x1, box.y+box.height*y1);
      await page.mouse.down(); await page.mouse.move(box.x+box.width*x2, box.y+box.height*y2, {steps: 10}); await page.mouse.up();
      await page.waitForFunction(() => !document.querySelector('#image-editor-apply').disabled);
    };
    await drag('crop');
    await page.waitForFunction(() => document.querySelector('#image-editor-canvas').width < 1200);
    const cropped = await page.locator('#image-editor-canvas').getAttribute('width');
    await page.locator('#image-editor-undo').click();
    await page.waitForFunction(() => document.querySelector('#image-editor-canvas').width === 1200);
    await page.locator('#image-editor-redo').click();
    await page.waitForFunction((w) => String(document.querySelector('#image-editor-canvas').width) === w, cropped);
    await drag('redact', .1,.1,.4,.4);
    await page.locator('[data-editor-index="1"]').click();
    await page.waitForFunction(() => document.querySelector('#image-editor-canvas').width === 96);
    await drag('arrow');
    await drag('blur', .2,.2,.8,.8);
    await page.locator('[data-editor-index="0"]').click();
    await page.waitForFunction((w) => String(document.querySelector('#image-editor-canvas').width) === w, cropped);
    await page.screenshot({path:'storage/test-results/image-editor.png', animations:'disabled'});
    await page.locator('#image-editor-apply').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor').open);
    assert.match(await page.locator('#file-list').innerText(), /detail-edited.png/);
    assert.match(await page.locator('#file-list').innerText(), /photo-edited.png/);
    await page.locator('#edit-input-files').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor [data-edit-tool="crop"]').disabled);
    const size = await page.evaluate(() => ({w: document.querySelector('#image-editor-canvas').width,h: document.querySelector('#image-editor-canvas').height}));
    assert.ok(size.w < 1200 && size.h < 900 && size.w > 600);
    const pixel = await page.evaluate(() => [...document.querySelector('#image-editor-canvas').getContext('2d').getImageData(150,150,1,1).data]);
    assert.deepEqual(pixel, [0,0,0,255]);
    await page.evaluate(() => Object.defineProperty(navigator, 'clipboard', {configurable: true, value: {
      write: async items => { window.copiedPng = await items[0].getType('image/png'); }
    }}));
    await page.locator('#image-editor-copy').click();
    await page.waitForFunction(() => document.querySelector('#image-editor-message').textContent.includes('скопировано'));
    const copied = await page.evaluate(async () => {
      const image = await createImageBitmap(window.copiedPng);
      const canvas = document.createElement('canvas'); canvas.width = image.width; canvas.height = image.height;
      canvas.getContext('2d').drawImage(image,0,0);
      return {width:image.width,height:image.height,pixel:[...canvas.getContext('2d').getImageData(150,150,1,1).data]};
    });
    assert.deepEqual(copied.pixel, [0,0,0,255]);
    assert.equal(copied.width, size.w);
    await page.evaluate(() => { navigator.clipboard.write = async () => {throw new DOMException('denied','NotAllowedError');}; });
    await page.locator('#image-editor-copy').click();
    await page.waitForFunction(() => document.querySelector('#image-editor-message').textContent.includes('запретил копирование'));
    await page.locator('#image-editor-close').click();
    await page.evaluate(() => { const target = document.querySelector('#target-format'); target.value='jpg'; target.dispatchEvent(new Event('change')); });
    await page.locator('#convert-button').click();
    await page.locator('#active-job .job-status.done').waitFor({state: 'attached', timeout: 30000});

    assert.deepEqual(errors, []);
    console.log('Image editor passed: two originals, crop/undo/redo, redaction, arrow, blur, independent drafts, apply and reopen full-resolution edited copies.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
