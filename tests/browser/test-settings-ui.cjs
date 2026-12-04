const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const server = startServer();
  server.stderr.on('data', (data) => process.stderr.write(data));
  let browser;
  try {
    const [line] = await serverReady(server);
    const {url} = JSON.parse(line);
    browser = await launchBrowser();
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#formats-list').children.length > 0);
    assert.equal(await page.locator('nav [data-view="formats"]').count(), 0);
    await page.locator('[data-view="settings"]').click();
    assert.equal(await page.locator('#formats-view').isVisible(), false);
    await page.locator('#settings-formats-tab').click();
    assert.equal(await page.locator('#formats-view').isVisible(), true);
    assert.equal(await page.locator('#settings-formats-tab svg').count(), 2);
    await page.locator('#settings-formats-tab svg').first().click();
    assert.equal(await page.locator('#formats-view').isVisible(), false);
    assert.equal(await page.locator('#settings-formats-tab').getAttribute('aria-expanded'), 'false');
    await page.locator('#settings-formats-tab').click();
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
    await page.keyboard.press('Home');
    assert.equal(await page.locator('#formats-view').isVisible(), true);
    await page.locator('[data-view="compression"]').click();
    assert.equal(await page.locator('#formats-view').isVisible(), false);
    await page.locator('[data-view="settings"]').click();
    assert.equal(await page.locator('#formats-view').isVisible(), true);
    await page.locator('#settings-tools-tab').click();
    assert.equal(await page.locator('#tools-settings').isVisible(), true);
    assert.equal(await page.locator('#formats-view').isVisible(), false);
    assert.ok(await page.locator('#engine-list .engine-card p').count() >= 8);
    await page.locator('#settings-tools-tab').click();
    assert.equal(await page.locator('#tools-settings').isVisible(), false);
    await page.locator('#settings-tools-tab').click();
    await page.screenshot({path: 'storage/test-results/settings-tabs.png', fullPage: true});
    for (const view of ['converter', 'history', 'compression']) {
      await page.locator(`[data-view="${view}"]`).click();
      assert.equal(await page.locator(`#${view}-view`).isVisible(), true);
    }
    assert.deepEqual(errors, []);
    console.log('Settings UI passed: web formats, search, desktop saving, keyboard tabs and main navigation.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
