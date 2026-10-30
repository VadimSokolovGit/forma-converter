const assert = require('node:assert/strict');
const path = require('node:path');

exports.testWideLayout = async (browser, ready, report, checks, errors) => {
  const page = await browser.newPage({ colorScheme: 'dark' });
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(ready.url);
  await page.waitForFunction(() => document.querySelector('#target-format').options.length > 4);
  for (const viewport of [
    {width: 1920, height: 1008}, {width: 2560, height: 1440},
    {width: 1280, height: 800}, {width: 1140, height: 760},
    {width: 760, height: 800}, {width: 390, height: 720},
  ]) {
    await page.setViewportSize(viewport);
    const workspace = await page.locator('#converter-view .workspace').boundingBox();
    const settings = await page.locator('#converter-view .settings-panel').boundingBox();
    await page.locator('#convert-button').scrollIntoViewIfNeeded();
    const button = await page.locator('#convert-button').boundingBox();
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
    assert.ok(button.x >= settings.x && button.x + button.width <= settings.x + settings.width);
    assert.equal(await page.locator('#converter-view .settings-panel #convert-button').count(), 1);
    assert.equal(await page.locator('#conversion-bar').evaluate(el => getComputedStyle(el).position), 'static');
    assert.ok(button.y >= 0 && button.y + button.height <= viewport.height + 1);
    if (viewport.width >= 1280) {
      assert.ok(settings.width >= 360 && settings.width <= 521);
      assert.ok(workspace.width > viewport.width * .73);
    }
    if (viewport.width === 1920) {
      assert.ok(workspace.x <= 49 && workspace.width >= 1820);
      assert.ok(workspace.height >= 650);
      await page.screenshot({path: path.join(report, 'wide-empty-dark.png')});
    }
  }
  await page.setViewportSize({width: 1920, height: 1008});
  await page.locator('#file-input').setInputFiles(path.join(ready.fixtures, 'photo.png'));
  await page.waitForFunction(() => document.querySelector('.file-thumbnail img'));
  assert.ok(await page.locator('#file-list .file-row').isVisible());
  await page.locator('#advanced-options > summary').click();
  assert.ok(await page.locator('#advanced-options[open]').isVisible());
  await page.screenshot({path: path.join(report, 'wide-files-dark.png')});
  await page.emulateMedia({colorScheme: 'light'});
  await page.waitForTimeout(300);
  await page.screenshot({path: path.join(report, 'wide-files-light.png')});
  await page.close();
  checks.push('Fluid workspace and actions inside settings at 390/760/1140/1280/1920/2560px; bounded settings; wide empty/files/expanded settings in both themes');
};
