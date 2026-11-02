const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const path = require('node:path');
const assert = require('node:assert/strict');

function inspectRedPixels(expected) {
  const c = document.querySelector('#image-editor-canvas');
  const data = c.getContext('2d').getImageData(0,0,c.width,c.height).data;
  let count = 0;
  for (let i=0;i<data.length;i+=4) if (data[i]>180&&data[i+1]<90&&data[i+2]<100) count++;
  return typeof expected === 'number' ? count === expected : count;
}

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
    assert.equal(await page.locator('#image-editor input[type=file], #image-editor .drop-zone').count(), 0);
    assert.match(await page.locator('#image-editor-name').innerText(), /1200 × 900 px/);
    await page.locator('#image-editor-font-size').fill('80');
    await page.locator('[data-edit-tool="text"]').click();
    const box = await page.locator('#image-editor-stage .upper-canvas').boundingBox();
    const x = box.x + box.width * .2, y = box.y + box.height * .2;
    await page.mouse.click(x, y);
    await page.waitForFunction(() => document.activeElement?.tagName === 'TEXTAREA');
    await page.keyboard.insertText('Проверка');
    assert.equal(await page.locator('#image-editor textarea').inputValue(), 'Проверка');
    const pixelsBeforeLocale = await page.locator('#image-editor-canvas').evaluate(canvas=>canvas.toDataURL());
    await page.evaluate(() => {
      const select=document.querySelector('#interface-language');select.value='en';select.dispatchEvent(new Event('change'));
    });
    assert.equal(await page.locator('#image-editor-title').innerText(),'Image editor');
    assert.equal(await page.locator('#image-editor textarea').inputValue(),'Проверка');
    assert.equal(await page.locator('#image-editor-canvas').evaluate(canvas=>canvas.toDataURL()),pixelsBeforeLocale);
    assert.equal(await page.locator('#image-editor textarea').evaluate(element=>element===document.activeElement),true);
    assert.equal(await page.locator('#image-editor-font-size').inputValue(),'80');
    assert.equal(await page.locator('#image-editor-tools label').first().innerText(),'Color');
    await page.evaluate(() => {
      const select=document.querySelector('#interface-language');select.value='ru';select.dispatchEvent(new Event('change'));
    });
    assert.equal(await page.locator('#image-editor textarea').inputValue(),'Проверка');
    await page.locator('[data-edit-tool="select"]').click();
    const redPixels = () => page.evaluate(inspectRedPixels);
    const red = await redPixels(); assert.ok(red > 100);
    await page.mouse.move(x+5,y+12); await page.mouse.down(); await page.mouse.move(x+85,y+62,{steps:10}); await page.mouse.up();
    assert.equal(await page.locator('#image-editor-delete').isDisabled(), false);
    await page.locator('#image-editor-delete').click();
    // Fabric schedules removal painting on an animation frame; click completion is earlier.
    await page.waitForFunction(inspectRedPixels, 0);
    assert.equal(await redPixels(), 0);
    await page.locator('#image-editor-undo').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor-undo').disabled);
    assert.ok(await redPixels() > 100);
    await page.mouse.dblclick(x+85,y+62);
    await page.waitForFunction(() => document.activeElement?.tagName === 'TEXTAREA');
    await page.keyboard.press('Control+A'); await page.keyboard.insertText('Новый текст');
    assert.equal(await page.locator('#image-editor textarea').inputValue(), 'Новый текст');
    await page.locator('#image-editor-apply').click();
    await page.waitForFunction(() => !document.querySelector('#image-editor').open);
    assert.match(await page.locator('#file-list').innerText(), /detail-edited.png/);
    assert.deepEqual(errors, []);
    console.log('Text tools passed: actual keyboard entry inside modal, move/select/delete, undo, restored text double-click editing and apply while editing.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
