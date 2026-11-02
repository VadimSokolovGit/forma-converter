const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const assert = require('node:assert/strict');
const path = require('node:path');
(async () => {
  const server = startServer();
  let browser;
  server.stderr.on('data', data => process.stderr.write(data));
  try {
    const [line] = await serverReady(server);
    const ready = JSON.parse(line);
    browser = await launchBrowser();
    const page = await browser.newPage({viewport:{width:1400,height:950},colorScheme:'dark'});
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    await page.goto(ready.url);
    await page.waitForFunction(() => document.querySelector('#target-format').options.length > 4);
    for (const view of ['compression','history','settings','converter','compression']) {
      await page.locator(`[data-view="${view}"]`).click();
      assert(await page.locator(`#${view}-view`).isVisible());
      if (view === 'settings') {
        assert.equal(await page.locator('#formats-view').isVisible(), false);
        await page.locator('#settings-formats-tab').click();
        assert(await page.locator('#formats-view').isVisible());
        await page.locator('#settings-formats-tab').click();
        assert.equal(await page.locator('#formats-view').isVisible(), false);
      }
    }
    await page.locator('#compression-files').setInputFiles(['photo.png','detail.png'].map(name => path.join(ready.fixtures,name)));
    await page.waitForFunction(() => document.querySelectorAll('#compression-selection .file-thumbnail img').length === 2);
    const cards = await page.locator('#compression-selection .file-row').evaluateAll(elements => elements.map(el => {
      const box = el.getBoundingClientRect(); return {width:box.width,height:box.height};
    }));
    assert(cards.every(box => Math.abs(box.width-box.height) < 2));
    await page.dragAndDrop('#compression-selection [data-file-index="1"]','#compression-selection [data-file-index="0"]', {sourcePosition:{x:20,y:60},targetPosition:{x:5,y:60}});
    assert.equal(await page.locator('#compression-selection strong').first().textContent(),'detail.png');
    await page.locator('#compression-selection .file-row').first().hover();
    await page.locator('#compression-selection [data-rotate="0"]').click();
    await page.waitForFunction(() => document.querySelector('#compression-selection .file-rotation-badge')?.textContent.startsWith('90'));
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#compression-submit').innerText(),'Reduce size');
    assert.match(await page.locator('#compression-help').innerText(), /^JPEG\/WebP and media/);
    assert.equal(await page.locator('#compression-selection .file-rotation-badge').innerText(),'90°');
    await page.locator('#interface-language').selectOption('ru');
    async function submit() {
      const response = page.waitForResponse(r => r.url().endsWith('/api/jobs') && r.request().method() === 'POST');
      await page.locator('#compression-submit').click();
      const job = await (await response).json();
      await page.waitForFunction(() => document.querySelector('#compression-status').textContent.startsWith('Готово'), null, {timeout:60000});
      return (await page.request.get(`${ready.url}/api/jobs/${job.id}`)).json();
    }
    const compressed = await submit();
    assert.deepEqual(compressed.options.input_rotations,[90,0]);
    assert.equal(compressed.outputs.length,2);
    const dimensions = await page.evaluate(async ({url,id,file}) => {
      const image = await createImageBitmap(await (await fetch(`${url}/api/jobs/${id}/files/${file}`)).blob());
      return [image.width,image.height];
    }, {url:ready.url,id:compressed.id,file:compressed.outputs[0].id});
    assert.deepEqual(dimensions,[900,1200]);
    const links = await page.locator('#compression-results a').evaluateAll(elements=>elements.map(element=>element.href));
    const count = (await (await page.request.get(`${ready.url}/api/jobs`)).json()).length;
    await page.locator('#interface-language').selectOption('en');
    assert.match(await page.locator('#compression-status').innerText(),/^Done\..*saved/);
    assert.deepEqual(await page.locator('#compression-results a').evaluateAll(elements=>elements.map(element=>element.href)),links);
    assert.equal((await (await page.request.get(`${ready.url}/api/jobs`)).json()).length,count);
    await page.locator('#interface-language').selectOption('ru');
    await page.screenshot({path:'storage/ui-tests/compression.png',fullPage:true});
    await page.locator('#compression-action').selectOption('pack');
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#compression-submit').innerText(),'Create archives');
    // Earlier compression results retain the submitted action, not the new form action.
    assert.match(await page.locator('#compression-status').innerText(),/saved/);
    await page.locator('#interface-language').selectOption('ru');
    assert.equal(await page.locator('#compression-selection [data-rotate]').count(),0);
    assert.equal(await page.locator('#compression-selection .file-rotation-badge').count(),0);
    const packed = await submit(); assert.equal(packed.outputs.length,2);
    const archive = await (await page.request.get(`${ready.url}/api/jobs/${packed.id}/files/${packed.outputs[0].id}`)).body();
    await page.locator('#compression-clear').click();
    await page.locator('#compression-action').selectOption('extract');
    await page.locator('#compression-files').setInputFiles({name:'sample.zip',mimeType:'application/zip',buffer:archive});
    const extracted = await submit(); assert.equal(extracted.outputs.length,1);
    await page.setViewportSize({width:390,height:800});
    assert(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({path:'storage/ui-tests/compression-mobile.png',fullPage:true});
    await page.locator('#compression-clear').click();
    assert.equal(await page.locator('#compression-selection .file-row').count(),0);
    await page.locator('#compression-action').selectOption('compress');
    const jpeg = await page.evaluate(() => {
      const canvas=document.createElement('canvas'); canvas.width=96; canvas.height=64;
      const context=canvas.getContext('2d'); context.fillStyle='red'; context.fillRect(0,0,96,64);
      return Array.from(atob(canvas.toDataURL('image/jpeg').split(',')[1]), character=>character.charCodeAt(0));
    });
    await page.locator('#compression-files').setInputFiles({name:'Настройки.jpg',mimeType:'image/jpeg',buffer:Buffer.from(jpeg)});
    const warned=await submit();
    assert(warned.warning_details.some(entry=>entry.message_info?.code==='warning_image_compression'));
    assert.match(await page.locator('#compression-results').innerText(),/возможно снижение качества/);
    const warnedLink=await page.locator('#compression-results a').getAttribute('href');
    await page.locator('#interface-language').selectOption('en');
    assert.match(await page.locator('#compression-results').innerText(),/JPEG\/WebP: quality may decrease\. PNG is optimized without losing pixels\./);
    assert.match(await page.locator('#compression-results').innerText(),/Настройки/);
    assert.equal(await page.locator('#compression-results a').getAttribute('href'),warnedLink);
    await page.locator('#interface-language').selectOption('ru');
    assert.match(await page.locator('#compression-results').innerText(),/возможно снижение качества/);
    assert.equal(errors.length,0,errors.join('\n'));
    console.log('Compression UI passed: all tabs, square previews, mouse reorder, rotation, real compression, packing and extraction, clear and mobile');
  } finally { if (browser) await browser.close(); await stopServer(server); }
})().catch(error => { console.error(error); process.exitCode=1; });
