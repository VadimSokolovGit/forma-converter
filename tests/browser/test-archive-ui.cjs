const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const path = require('node:path');
const assert = require('node:assert/strict');
const {readFile} = require('node:fs/promises');

(async () => {
  const server = startServer();
  server.stderr.on('data', (data) => process.stderr.write(data));
  let browser;
  try {
    const [line] = await serverReady(server);
    const {url, fixtures} = JSON.parse(line);
    browser = await launchBrowser();
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#formats-list').children.length > 0);
    await page.locator('[data-view="compression"]').click();
    const archive = await readFile(path.join(fixtures,'archive.zip'));
    await page.locator('#compression-files').setInputFiles([0,1].map(() =>
      ({name:'Настройки.zip',mimeType:'application/zip',buffer:archive})));
    async function language(value) {
      await page.evaluate(value => {
        const select = document.querySelector('#interface-language'); select.value=value;
        select.dispatchEvent(new Event('change',{bubbles:true}));
      },value);
    }
    await page.locator('#compression-selection .archive-open').first().click();
    await page.locator('[data-archive-path="docs/a.txt"]').waitFor();
    await page.locator('#archive-preview-none').click();
    assert.equal(await page.locator('#archive-preview-apply').isDisabled(), true);
    await page.locator('[data-archive-path="docs"]').check();
    assert.equal(await page.locator('#archive-preview-count').innerText(), '2 / 3 · 9 Б');
    await language('en');
    assert.equal(await page.locator('#archive-preview-title').innerText(),'Archive contents');
    assert.equal(await page.locator('#archive-preview-name').innerText(),'Настройки.zip');
    assert.equal(await page.locator('#archive-preview-count').innerText(),'2 / 3 · 9 B');
    assert.equal(await page.locator('[data-archive-path="docs"]').isChecked(),true);
    assert.equal(await page.locator('.archive-member.directory small').first().innerText(),'Folder');
    await language('ru');
    await page.screenshot({path:'storage/test-results/archive-preview.png',animations:'disabled'});
    await page.locator('#archive-preview-apply').click();
    assert.equal(await page.locator('#compression-action').inputValue(), 'extract');
    await page.locator('#compression-selection .archive-open').nth(1).click();
    await page.locator('[data-archive-path="other.txt"]').waitFor();
    await page.locator('#archive-preview-none').click();
    await page.locator('#archive-preview-search').fill('other');
    assert.equal(await page.locator('.archive-member').count(), 1);
    await page.locator('[data-archive-path="other.txt"]').check();
    await language('en');
    assert.equal(await page.locator('#archive-preview-search').inputValue(),'other');
    assert.equal(await page.locator('[data-archive-path="other.txt"]').isChecked(),true);
    assert.equal(await page.locator('.archive-member').count(),1);
    await language('ru');
    assert.equal(await page.locator('#archive-preview-count').innerText(),'1 / 3 · 5 Б');
    await page.locator('#archive-preview-apply').click();
    await page.locator('#compression-submit').click();
    await page.waitForFunction(() => document.querySelector('#compression-status').textContent.startsWith('Готово'));
    const jobs = await page.evaluate(async () => (await (await fetch('/api/jobs')).json()));
    assert.equal(jobs[0].outputs.length, 3);
    assert.deepEqual(jobs[0].options.archive_selections, [['docs/a.txt','docs/b.txt'],['other.txt']]);
    const results = await page.evaluate(async id => {
      const job = await (await fetch('/api/jobs/'+id)).json();
      return Promise.all(job.outputs.map(async file => (await fetch('/api/jobs/'+id+'/files/'+file.id)).text()));
    }, jobs[0].id);
    assert.deepEqual(results.sort(), ['alpha','beta','other']);
    await page.locator('#compression-clear').click();
    await page.locator('#compression-files').setInputFiles({name:'Настройки.zip',mimeType:'application/zip',buffer:Buffer.from('invalid archive')});
    await page.locator('#compression-selection .archive-open').click();
    await page.waitForFunction(()=>document.querySelector('#archive-preview-message').textContent.includes('Не удалось прочитать архив'));
    await language('en');
    assert.equal(await page.locator('#archive-preview-message').innerText(),'Could not read the archive. Check its integrity and make sure it is not password-protected.');
    assert.equal(await page.locator('#archive-preview-name').innerText(),'Настройки.zip');
    await language('ru');
    assert.match(await page.locator('#archive-preview-message').innerText(),/Не удалось прочитать архив/);
    assert.deepEqual(errors, []);
    console.log('Archive UI passed: folder selection, search, independent choices in two archives and actual extraction of selected contents only.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
