const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const {once} = require('node:events');
const {chromium} = require('playwright');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const server = spawn(path.join(process.cwd(), '.venv/Scripts/python.exe'), ['tools/ui_test_server.py'], {windowsHide: true, env: {...process.env, PYTHONUTF8: '1'}});
  server.stderr.on('data', (data) => process.stderr.write(data));
  let browser;
  try {
    const [line] = await once(createInterface({input: server.stdout}), 'line');
    const {url} = JSON.parse(line);
    browser = await chromium.launch({headless: true, channel: 'msedge'});
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#formats-list').children.length > 0);
    assert.equal(await page.locator('nav [data-view="formats"]').count(), 0);
    await page.locator('[data-view="settings"]').click();
    assert.equal(await page.locator('#formats-view').isVisible(), true);
    assert.equal(await page.locator('#settings-saving-tab').isVisible(), false);
    await page.locator('#format-search').fill('DOCX');
    assert.match(await page.locator('#formats-list').innerText(), /DOCX/i);
    await page.evaluate(() => {
      window.pywebview = {api: {take_open_requests: async () => ({ok: true, value: []}), settings: async () => ({ok: true, value: {folder: 'C:\\Results', auto_save: true}})}};
      window.dispatchEvent(new Event('pywebviewready'));
    });
    await page.locator('#settings-saving-tab').waitFor({state: 'visible'});
    await page.locator('#settings-saving-tab').click();
    assert.equal(await page.locator('#formats-view').isVisible(), false);
    assert.equal(await page.locator('#results-folder').inputValue(), 'C:\\Results');
    await page.keyboard.press('ArrowLeft');
    assert.equal(await page.locator('#formats-view').isVisible(), true);
    await page.locator('[data-view="compression"]').click();
    assert.equal(await page.locator('#formats-view').isVisible(), false);
    await page.locator('[data-view="settings"]').click();
    assert.equal(await page.locator('#formats-view').isVisible(), true);
    await page.locator('#format-search').fill('');
    await page.screenshot({path: 'storage/test-results/settings-tabs.png', fullPage: true});
    for (const view of ['converter', 'history', 'compression']) {
      await page.locator(`[data-view="${view}"]`).click();
      assert.equal(await page.locator(`#${view}-view`).isVisible(), true);
    }
    assert.deepEqual(errors, []);
    console.log('Settings UI passed: web formats, search, desktop saving, keyboard tabs and main navigation.');
  } finally {
    if (browser) await browser.close();
    server.stdin.end('\n');
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
