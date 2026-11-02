const {startServer, serverReady, stopServer, launchBrowser} = require('./support/ui-test-runtime.cjs');
/** Real browser UI regression suite. All app data and fixtures are isolated. */
const assert = require('node:assert/strict');
const { mkdir, writeFile } = require('node:fs/promises');
const path = require('node:path');
const { testFormatPreview } = require('./test-format-preview.cjs');
const { testWideLayout } = require('./test-wide-layout.cjs');

async function chooseFormat(page, extension) {
  await page.locator('#format-trigger').click();
  await page.locator('#format-query').fill(extension);
  await page.locator(`#format-results [data-format="${extension}"]`).click();
}

async function main() {
  const root = path.resolve(__dirname, '../..');
  const report = path.join(root, 'storage/ui-tests');
  await mkdir(report, { recursive: true });
  const python = process.env.FORMA_TEST_PYTHON || path.join(root, '.venv/Scripts/python.exe');
  const server = startServer();
  let browser, passed = false;
  const checks = [], errors = [], serverLogs = [];
  const deadline = setTimeout(() => server.kill(), 180000);
  server.stderr.on('data', (data) => serverLogs.push(String(data)));
  try {
    const [line] = await serverReady(server);
    const ready = JSON.parse(line);
    browser = await launchBrowser();
    if (process.env.FORMA_UI_SUITE === 'format-preview') {
      await testFormatPreview(browser, ready, report, checks, errors);
      assert.equal(errors.length, 0, errors.join('\n')); passed = true; return;
    }
    const page = await browser.newPage({ viewport: { width: 1280, height: 900 }, colorScheme: 'dark' });
    page.setDefaultTimeout(20000);
    page.on('pageerror', (error) => errors.push(error.message));
    await page.goto(ready.url);
    await page.waitForFunction(() => document.querySelector('#target-format').options.length > 4);
    assert.equal(await page.locator('#categories').count(), 0);
    checks.push('Input categories removed; actual files determine compatible formats');

    await page.locator('#file-input').setInputFiles(path.join(ready.fixtures, 'six.pdf'));
    await chooseFormat(page, 'png');
    await page.locator('#convert-button').click();
    await page.locator('#active-job .job-status.done').waitFor();
    await page.locator('#active-job [data-preview-file="0005"]').click();
    const original = page.locator('.comparison-pane').nth(0);
    const result = page.locator('.comparison-pane').nth(1);
    await original.locator('img').waitFor();
    await result.locator('img').waitFor();
    assert.equal(await original.locator('[role="status"]').textContent(), '6 / 6');
    await original.locator('select').selectOption('3');
    await page.waitForFunction(() => document.querySelector('.comparison-pane img')?.naturalWidth === 2400);
    await original.getByRole('button', { name: 'Оригинал: предыдущая страница', exact: true }).click();
    await page.waitForFunction(() => document.querySelector('.comparison-pane [role="status"]').textContent === '5 / 6');
    await page.screenshot({ path: path.join(report, 'comparison.png') });
    await page.setViewportSize({ width: 760, height: 800 });
    const sourceBox = await original.boundingBox(), resultBox = await result.boundingBox();
    assert.equal(Math.round(sourceBox.x), Math.round(resultBox.x));
    assert.ok(resultBox.y > sourceBox.y);
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    await page.screenshot({ path: path.join(report, 'comparison-narrow.png') });
    await page.setViewportSize({ width: 1280, height: 900 });
    await page.locator('#close-preview').click();
    checks.push('Real PDF conversion, original/result comparison, sixth page, navigation, 300% rendering and narrow layout');

    await page.locator('#clear-files').click();
    await page.locator('#file-input').setInputFiles([
      path.join(ready.fixtures, 'photo.png'), path.join(ready.fixtures, 'broken.png'),
    ]);
    await page.locator('#task-preset').selectOption('photo');
    assert.equal(await page.locator('#quality').inputValue(), '80');
    assert.equal(await page.locator('#target-format').inputValue(), 'jpg');
    assert.equal(await page.locator('#advanced-options').getAttribute('open'), null);
    assert.equal(await page.locator('#settings-summary').textContent(), 'JPEG · 80% · до 1920 px · исходный ICC · без GPS');
    assert.match(await page.locator('#file-counter').textContent(), /2 \/ 20/);
    assert.equal(await page.locator('.settings-panel #convert-button').count(), 1);
    await page.locator('#advanced-options > summary').click();
    await page.locator('#quality').fill('75');
    await page.locator('#quality').dispatchEvent('input');
    assert.match(await page.locator('#settings-summary').textContent(), /75%/);
    await page.locator('#task-preset').selectOption('photo');
    assert.equal(await page.locator('#advanced-options').getAttribute('open'), null);
    await page.screenshot({path: path.join(report, 'compact-profile.png')});
    for (const viewport of [{width: 1140, height: 600}, {width: 760, height: 600}, {width: 390, height: 720}]) {
      await page.setViewportSize(viewport);
      await page.locator('#advanced-options').evaluate((element) => { element.open = true; });
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
      await page.locator('#convert-button').scrollIntoViewIfNeeded();
      const button = await page.locator('#convert-button').boundingBox();
      assert.ok(button.y >= 0 && button.y + button.height <= viewport.height + 1);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
      await page.locator('#format-trigger').click();
      assert.ok(await page.locator('#format-query').evaluate((element) => document.activeElement === element));
      await page.keyboard.press('Escape');
      await page.evaluate(() => window.scrollTo(0, document.documentElement.scrollHeight));
    }
    await page.screenshot({path: path.join(report, 'bar-narrow.png')});
    await page.setViewportSize({width: 1280, height: 900});
    await page.locator('#advanced-options').evaluate((element) => { element.open = false; });
    checks.push('Profile stays collapsed, summary updates, convert button inside settings with expanded settings at 1140/760/390px');
    await page.locator('#convert-button').click();
    await page.locator('#active-job .job-status.partial').waitFor();
    assert.equal(await page.locator('#active-job .download-result').count(), 1);
    assert.match(await page.locator('#active-job .failure-details').textContent(), /broken.png/);
    assert.equal(await page.locator('#active-job .completion-title').textContent(), 'Готово 1 из 2');
    assert.equal(await page.locator('#active-job .job-symbol.partial').count(), 1);
    assert.equal(await page.locator('#active-job .job-symbol.done').count(), 0);
    await page.locator('#interface-language').selectOption('en');
    assert.match(await page.locator('#active-job .job-title small').textContent(), /Completed: 1 of 2; failed: 1/);
    assert.match(await page.locator('#active-job .failure-details').textContent(), /broken.png.*Could not read the source/s);
    assert.match(await page.locator('#active-job .failure-details').textContent(), /Open the source in its usual application/);
    await page.locator('#interface-language').selectOption('ru');
    assert.match(await page.locator('#active-job .failure-details').textContent(), /Не удалось прочитать исходник/);
    assert.match(await page.locator('#file-list [data-input-state="0"]').textContent(), /Готов/);
    assert.match(await page.locator('#file-list [data-input-state="1"]').textContent(), /Ошибка/);
    assert.match(await page.locator('#active-job .size-comparison').textContent(), /Заняло/);
    assert.ok(await page.locator('#active-job').evaluate((element) => element.getBoundingClientRect().top >= 0));
    assert.equal(await page.locator('#active-job .download-zip').isVisible(), false);
    await page.locator('#active-job .result-more > summary').click();
    assert.ok(await page.locator('#active-job .download-zip').isVisible());
    await page.keyboard.press('Escape');
    assert.equal(await page.locator('#active-job .result-more').getAttribute('open'), null);
    await page.screenshot({ path: path.join(report, 'partial.png') });
    await page.locator('#active-job [data-job-action="retry"]').click();
    await page.locator('#active-job .job-status.failed').waitFor();
    assert.match(await page.locator('#active-job .job-title').textContent(), /broken.png/);
    assert.doesNotMatch(await page.locator('#active-job .job-title').textContent(), /photo.png/);
    await page.locator('#interface-language').selectOption('en');
    assert.match(await page.locator('#active-job .failure-details').textContent(), /Could not read the source/);
    await page.locator('#interface-language').selectOption('ru');
    checks.push('Photo preset, partial success with usable output, per-file error and retry of failed input only');

    await page.locator('#clear-files').click();
    await page.locator('#file-input').setInputFiles([
      {name:'clip.mp4',mimeType:'video/mp4',buffer:Buffer.from('media fixture')},
      {name:'clip.mp4',mimeType:'video/mp4',buffer:Buffer.from('media fixture')},
    ]);
    await page.locator('#task-preset').selectOption('video');
    await page.locator('#advanced-options > summary').click();
    await page.locator('#audio-bitrate').selectOption('128');
    await page.locator('#video-max-height').selectOption('720');
    await page.locator('#video-fps').selectOption('24');
    const fake = { id: 'f'.repeat(32), status: 'running', progress: 25, target: 'mp4', names: ['clip.mp4','clip.mp4'],
      created_at: Date.now() / 1000, message: 'UI cancellation fixture', outputs: [], warnings: [], failures: [],
      input_progress:[{index:0,status:'running',progress:25,media_elapsed:30,media_duration:120,eta_seconds:95},
        {index:1,status:'queued',progress:0}] };
    await page.route('**/api/jobs', async (route) => {
      if (route.request().method() !== 'POST') return route.continue();
      const body = route.request().postDataBuffer().toString('utf8');
      assert.match(body, /"audio_bitrate":128/);
      assert.match(body, /"video_max_height":720/);
      assert.match(body, /"video_fps":24/);
      await route.fulfill({ status: 202, json: fake });
    });
    await page.route(`**/api/jobs/${fake.id}`, (route) => route.fulfill({ json: fake }));
    let cancelled = false;
    await page.route(`**/api/jobs/${fake.id}/cancel`, async (route) => {
      cancelled = true; fake.status = 'cancelled';
      fake.input_progress.forEach((item)=>{item.status='cancelled';item.eta_seconds=null;});
      await route.fulfill({ json: fake });
    });
    await page.locator('#convert-button').click();
    await page.locator('#active-job [data-progress-index="0"]').filter({hasText:'Осталось ≈ 2 мин'}).waitFor();
    await page.locator('#file-list [data-move="0"][data-direction="1"]').click();
    assert.match(await page.locator('#file-list [data-input-state="0"]').textContent(),/Ожидает/);
    assert.match(await page.locator('#file-list [data-input-state="1"]').textContent(),/Обработано 0:30 из 2:00.*Осталось ≈ 2 мин/);
    await page.screenshot({path:path.join(report,'per-file-progress.png')});
    await page.locator('#active-job [data-job-action="cancel"]').click();
    await page.locator('#active-job .job-status.cancelled').waitFor();
    assert.ok(cancelled);
    assert.ok(!(await page.locator('#file-list').textContent()).includes('Осталось'));
    checks.push('Media controls, per-file waiting/running/ETA, duplicate-name reordering and cancel state (mocked job); real partial-result file states');

    // Native result actions use a bridge stub so the test never opens user programs or Explorer.
    const native = await browser.newPage({viewport: {width: 1140, height: 800}, colorScheme: 'dark'});
    native.on('pageerror', (error) => errors.push(error.message));
    await native.addInitScript(() => {
      window.bridgeCalls = [];
      window.pywebview = {api: {
        settings: async () => ({ok: true, value: {folder: 'C:\\Results\\Forma', auto_save: false}}),
        saved_jobs: async (ids) => ({ok: true, value: Object.fromEntries(ids.map((id) => [id, {files: {}, error: null}]))}),
        open_file: async (...args) => { window.bridgeCalls.push(['open_file', ...args]); return {ok: true, value: null}; },
        show_file: async (...args) => { window.bridgeCalls.push(['show_file', ...args]); return {ok: true, value: null}; },
      }};
    });
    await native.goto(ready.url);
    await native.waitForFunction(() => document.querySelector('#target-format').options.length > 4);
    await native.locator('#file-input').setInputFiles(path.join(ready.fixtures, 'photo.png'));
    await chooseFormat(native, 'pdf');
    await native.locator('#convert-button').click();
    await native.locator('#active-job .completion-title').filter({hasText: /^Готово$/}).waitFor();
    await native.locator('#active-job .result-main-actions [data-desktop-action="open_file"]').click();
    await native.waitForFunction(() => window.bridgeCalls.some((call) => call[0] === 'open_file'));
    await native.locator('#active-job .result-main-actions [data-desktop-action="show_file"]').click();
    await native.waitForFunction(() => window.bridgeCalls.some((call) => call[0] === 'show_file'));
    assert.equal(await native.locator('#active-job [data-delete-job]').isVisible(), false);
    await native.screenshot({path: path.join(report, 'desktop-result.png')});
    await native.locator('#active-job .result-more > summary').focus();
    await native.keyboard.press('Enter');
    assert.ok(await native.locator('#active-job .download-zip').isVisible());
    await native.keyboard.press('Escape');
    assert.equal(await native.locator('#active-job .result-more').getAttribute('open'), null);
    await native.emulateMedia({colorScheme: 'light'});
    await native.waitForTimeout(300); // Let existing theme transitions settle before visual capture.
    await native.screenshot({path: path.join(report, 'desktop-result-light.png')});
    await native.setViewportSize({width: 760, height: 600});
    await native.locator('#active-job').scrollIntoViewIfNeeded();
    const openBox = await native.locator('#active-job .result-main-actions [data-desktop-action="open_file"]').boundingBox();
    const bottomBar = await native.locator('#conversion-bar').boundingBox();
    assert.ok(openBox.y >= 0 && openBox.y + openBox.height <= bottomBar.y);
    await native.screenshot({path: path.join(report, 'desktop-result-narrow.png')});
    await native.setViewportSize({width: 1140, height: 800});
    await native.locator('#active-job .result-more > summary').click();
    assert.ok(await native.locator('#active-job [data-delete-job]').isVisible());
    assert.ok(await native.locator('#active-job [data-desktop-action="save_job"]').isVisible());
    await native.locator('#active-job [data-delete-job]').click();
    await native.locator('#active-job').waitFor({state: 'hidden'});
    await native.getByRole('button', {name: /История/}).click();
    assert.equal(await native.locator('#conversion-bar').isVisible(), false);
    await native.close();
    checks.push('Desktop primary Open/Show actions call bridge (stub), More holds ZIP/save/delete; deletion works and bar hides outside converter');
    await testWideLayout(browser, ready, report, checks, errors);
    await testFormatPreview(browser, ready, report, checks, errors);
    assert.equal(errors.length, 0, errors.join('\n'));
    passed = true;
  } finally {
    clearTimeout(deadline);
    await browser?.close();
    await stopServer(server);
    await writeFile(path.join(report, 'result.json'), JSON.stringify({ passed, checks, errors, serverLogs }, null, 2));
    console.log(JSON.stringify({ passed, checks, report }, null, 2));
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1; });
