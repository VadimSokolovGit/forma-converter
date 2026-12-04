const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const server = startServer();
  server.stderr.on('data', data => process.stderr.write(data));
  let browser;
  try {
    const [line] = await serverReady(server);
    const {url, fixtures} = JSON.parse(line);
    browser = await launchBrowser();
    const page = await browser.newPage();
    page.setDefaultTimeout(20000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#formats-list').children.length > 0);
    await page.locator('#file-input').setInputFiles([path.join(fixtures, 'catalog.sqlite'), path.join(fixtures, 'second.db')]);
    await page.waitForFunction(() => document.querySelectorAll('[data-database-file]').length === 2);
    const firstId = await page.locator('[data-database-file]').first().getAttribute('data-database-file');
    await page.locator('[data-database-file]').first().click();
    await page.locator('#database-apply:not(:disabled)').waitFor();
    assert.equal(await page.locator('#database-tables input').count(), 3);
    assert.match(await page.locator('#database-preview').innerText(), /<img src=x onerror=alert\(1\)>/);
    assert.equal(await page.locator('#database-preview img').count(), 0);
    await page.locator('#database-none').click();
    assert.equal(await page.locator('#database-apply').isDisabled(), true);
    await page.locator('#database-tables label').filter({hasText:'Заказы'}).click();
    const checked = page.locator('#database-tables input:checked');
    await checked.focus();
    await page.keyboard.press('Space');
    assert.equal(await page.locator('#database-apply').isDisabled(), true);
    await page.keyboard.press('Space');
    assert.equal(await page.locator('#database-apply').isEnabled(), true);
    await page.locator('.database-table-choice').filter({hasText:'Заказы'}).getByRole('button').click();
    await page.waitForFunction(() => document.querySelector('#database-preview caption')?.textContent === 'Заказы');
    assert.match(await page.locator('#database-preview').innerText(), /1152921504606846977/);
    await page.locator('#interface-language').evaluate(element => {
      element.value = 'en'; element.dispatchEvent(new Event('change'));
    });
    assert.equal(await page.locator('#database-title').innerText(), 'SQLite tables');
    assert.equal(await page.locator('#database-count').innerText(), '1 table selected');
    assert.equal(await page.locator('#database-tables input:checked').count(), 1);
    await page.screenshot({path:'storage/sqlite-feature/sqlite-dialog.png'});
    await page.setViewportSize({width:390, height:844});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
    await page.screenshot({path:'storage/sqlite-feature/sqlite-dialog-mobile.png'});
    await page.setViewportSize({width:1280, height:720});
    await page.locator('#database-apply').click();
    await page.locator('#database-dialog').waitFor({state:'hidden'});
    await page.locator('[data-move="0"][data-direction="1"]').click();
    assert.equal(await page.locator('[data-database-file]').last().getAttribute('data-database-file'), firstId);
    await page.locator('[data-database-file]').last().click();
    await page.locator('#database-apply:not(:disabled)').waitFor();
    assert.equal(await page.locator('#database-tables input:checked').count(), 1);
    await page.locator('#database-all').click();
    await page.keyboard.press('Escape'); // Cancel never commits the changed selection.
    await page.locator('[data-database-file]').last().click();
    await page.locator('#database-apply:not(:disabled)').waitFor();
    assert.equal(await page.locator('#database-tables input:checked').count(), 1);
    await page.locator('#database-cancel').click();
    await page.locator('#target-format').evaluate(element => {
      element.value = 'json'; element.dispatchEvent(new Event('change'));
    });
    await page.locator('#convert-button:not(:disabled)').click();
    await page.locator('#active-job .job-status.done').waitFor({state:'attached', timeout:60000});
    const job = await page.evaluate(async () => (await (await fetch('/api/jobs')).json())[0]);
    assert.equal(job.outputs.length, 4);
    assert.equal(job.inputs[1].id, firstId);
    assert.deepEqual(job.inputs[1].database_tables, ['Заказы']);
    assert.equal(job.outputs.filter(output => output.source_id === firstId).length, 1);
    await page.locator('#clear-files').click();
    await page.locator('#file-input').setInputFiles(path.join(fixtures, 'worksheets.xlsx'));
    await page.locator('#target-format').evaluate(element => {
      element.value = 'sqlite'; element.dispatchEvent(new Event('change'));
    });
    assert.equal(await page.locator('#sheet-mode option[value="all"]').textContent(), 'All worksheets — tables in one database');
    await page.locator('#advanced-options').evaluate(element => { element.open = true; });
    await page.locator('#sheet-mode').selectOption('all');
    const [createdResponse] = await Promise.all([
      page.waitForResponse(response => response.url().endsWith('/api/jobs') && response.request().method() === 'POST'),
      page.locator('#convert-button:not(:disabled)').click(),
    ]);
    assert.equal(createdResponse.status(), 202);
    const created = await createdResponse.json();
    assert.equal(created.target, 'sqlite');
    let completed;
    const deadline = Date.now() + 60000;
    while (Date.now() < deadline) {
      completed = await page.evaluate(async id => (await fetch(`/api/jobs/${id}`)).json(), created.id);
      if (['done','partial','failed','cancelled'].includes(completed.status)) break;
      await page.waitForTimeout(100);
    }
    assert.equal(completed.status, 'done', JSON.stringify(completed));
    assert.equal(completed.outputs.length, 1);
    const imported = await page.evaluate(async id => {
      const latest = await (await fetch(`/api/jobs/${id}`)).json();
      const download = await fetch(`/api/jobs/${latest.id}/files/${latest.outputs[0].id}`);
      const bytes = await download.blob();
      const form = new FormData(); form.append('file', bytes, 'result.sqlite');
      const response = await fetch('/api/database', {method:'POST', body:form});
      return {status:response.status, ...(await response.json()), debug:{target:latest.target,
        output:latest.outputs[0].name, downloadStatus:download.status, bytes:bytes.size,
        prefix:await bytes.slice(0,100).text()}};
    }, created.id);
    assert.equal(imported.status, 200, JSON.stringify(imported));
    assert.deepEqual(imported.tables, ['Готово','Настройки']);
    assert.deepEqual(errors, []);
    console.log('SQLite UI passed: preview/XSS, multi-selection, keyboard, locale, cancel, stable IDs and real export.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch(error => {console.error(error); process.exitCode = 1;});
