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
    await page.locator('#task-preset').selectOption('print');
    await page.evaluate(() => {
      const quality = document.querySelector('#quality');
      quality.value = '73'; quality.dispatchEvent(new Event('input', {bubbles: true}));
    });
    await page.locator('#save-preset').click();
    await page.locator('#preset-name').fill('Мой PDF');
    await page.locator('#confirm-preset').click();
    await page.waitForFunction(() => !document.querySelector('#preset-dialog').open);
    const id = await page.locator('#task-preset').inputValue();
    assert.ok(id && id !== 'print');
    assert.equal(await page.evaluate(async () => (await (await fetch('/api/presets')).json())[0].options.quality), 73);
    assert.equal(await page.evaluate(async () => (await (await fetch('/api/jobs')).json()).length), 0);
    await page.reload();
    await page.waitForFunction((id) => !!document.querySelector(`#task-preset option[value="${id}"]`), id);
    await page.locator('#task-preset').selectOption('jpeg');
    await page.locator('#task-preset').selectOption(id);
    assert.equal(await page.locator('#target-format').inputValue(), 'pdf');
    assert.equal(await page.locator('#quality').inputValue(), '73');
    assert.equal(await page.locator('#dpi').inputValue(), '300');
    await page.locator('#save-preset').click();
    await page.locator('#preset-name').fill('Мой PDF');
    await page.locator('#confirm-preset').click();
    await page.locator('#preset-error').waitFor({state: 'visible'});
    assert.match(await page.locator('#preset-error').innerText(), /уже есть/);
    await page.evaluate(()=>{const language=document.querySelector('#interface-language');language.value='en';language.dispatchEvent(new Event('change'));});
    assert.equal(await page.locator('#preset-error').innerText(),'A profile with this name already exists. Enter another name.');
    assert.equal(await page.locator('#preset-name').inputValue(),'Мой PDF');
    await page.evaluate(()=>{const language=document.querySelector('#interface-language');language.value='ru';language.dispatchEvent(new Event('change'));});
    assert.match(await page.locator('#preset-error').innerText(), /уже есть/);
    await page.locator('#cancel-preset').click();
    await page.locator('#delete-preset').click();
    await page.waitForFunction(() => document.querySelector('#task-preset').value === '');
    await page.reload();
    await page.waitForFunction(() => document.querySelector('#task-preset').options.length > 4);
    assert.equal(await page.locator(`#task-preset option[value="${id}"]`).count(), 0);
    assert.deepEqual(errors, []);
    console.log('Profiles UI passed: creation, persistence, exact settings restored, duplicate error, cancel, deletion; no conversion started.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch((error) => {console.error(error); process.exitCode = 1;});
