const {startServer, serverReady, stopServer, launchBrowser} = require('./ui-test-runtime.cjs');
/** Locale changes must preserve user data and localize newly rendered cards/results. */
const {readFile} = require('node:fs/promises');
const path = require('node:path');
const assert = require('node:assert/strict');

(async () => {
  const server = startServer();
  server.stderr.on('data', data => process.stderr.write(data));
  let browser;
  try {
    const [line] = await serverReady(server);
    const {url,fixtures} = JSON.parse(line);
    browser = await launchBrowser();
    const page = await browser.newPage();
    page.setDefaultTimeout(20000);
    const errors = [];
    page.on('pageerror', error => errors.push(error.message));
    await page.goto(url);
    await page.waitForFunction(() => document.querySelector('#formats-list').children.length > 0);
    // A real preparation rejection retains its code through rendering and locale changes.
    await page.evaluate(async () => {
      const {request}=await import('/js/shared/api.js');
      const {setErrorMessage}=await import('/js/shared/i18n.js');
      const body=new FormData();
      body.append('files',new File(['x'],'Настройки.png',{type:'image/png'}));
      body.append('target','../pdf');
      const element=document.createElement('p'); element.id='coded-error-test';
      document.body.append(element);
      try {await request('/jobs',{method:'POST',body}); throw new Error('Expected rejection');}
      catch(error) {
        if(error.messageKey!=='server.unknownTarget') throw error;
        setErrorMessage(element,error);
      }
    });
    assert.equal(await page.locator('#coded-error-test').innerText(),'Неизвестный выходной формат.');
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#coded-error-test').innerText(),'Unknown output format.');
    await page.locator('#interface-language').selectOption('ru');
    assert.equal(await page.locator('#coded-error-test').innerText(),'Неизвестный выходной формат.');
    await page.locator('#coded-error-test').evaluate(element=>element.remove());
    await page.evaluate(async()=>{
      const {request}=await import('/js/shared/api.js');
      const {setErrorMessage}=await import('/js/shared/i18n.js');
      const body=new FormData();body.append('file',new File(['invalid image'],'Настройки.png',{type:'image/png'}));
      const element=document.createElement('p');element.id='coded-scan-error-test';document.body.append(element);
      try {await request('/editor/scan',{method:'POST',body});throw new Error('Expected scan rejection');}
      catch(error) {if(error.messageKey!=='server.scanFailed') throw error;setErrorMessage(element,error);}
    });
    assert.equal(await page.locator('#coded-scan-error-test').innerText(),'Не удалось обработать скан. Проверьте изображение.');
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#coded-scan-error-test').innerText(),'Could not process the scan. Check the image.');
    await page.locator('#interface-language').selectOption('ru');
    await page.locator('#coded-scan-error-test').evaluate(element=>element.remove());
    await page.locator('#interface-language').selectOption('en');
    await page.locator('[data-view="history"]').click();
    assert.equal(await page.locator('#history-list h2').innerText(),'Your files will appear here');
    await page.locator('#interface-language').selectOption('ru');
    assert.equal(await page.locator('#history-list h2').innerText(),'Здесь появятся ваши файлы');
    await page.locator('#back-to-converter').click();
    const image = await readFile(path.join(fixtures,'photo.png'));
    await page.locator('#file-input').setInputFiles(['Настройки.png','Готово.png'].map(name =>
      ({name,mimeType:'image/png',buffer:image})));
    await page.waitForFunction(() => document.querySelectorAll('#file-list .file-row').length === 2 &&
      !document.querySelector('#file-list [role="status"]'));
    await page.locator('#file-list [data-rotate="0"]').click({force:true});
    await page.locator('#file-list [data-move="1"][data-direction="-1"]').click({force:true});
    await page.locator('#task-preset').selectOption('photo');
    await page.evaluate(() => {
      const field = document.querySelector('#quality'); field.value='73';
      field.dispatchEvent(new Event('input',{bubbles:true}));
    });
    await page.locator('#save-preset').click();
    await page.locator('#preset-name').fill('Настройки');
    await page.locator('#confirm-preset').click();
    await page.waitForFunction(() => !document.querySelector('#preset-dialog').open);
    const id = await page.locator('#task-preset').inputValue();
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#task-preset').inputValue(),id);
    assert.equal(await page.locator(`#task-preset option[value="${id}"]`).innerText(),'Настройки');
    assert.equal(await page.locator('#task-preset option[value="photo"]').innerText(),'Photos for sharing');
    assert.equal(await page.locator('#quality').inputValue(),'73');
    assert.match(await page.locator('#settings-summary').innerText(), /original ICC · no GPS/);
    assert.equal(await page.locator('#convert-caption').innerText(), 'Files are ready to convert.');
    await page.locator('#warning-details > summary').click();
    assert.match(await page.locator('#warning-brief').innerText(), /Lossy compression/);
    await page.evaluate(() => {
      const field = document.querySelector('#interface-language'); field.value='ru';
      field.dispatchEvent(new Event('change',{bubbles:true}));
    });
    assert.equal(await page.locator('#warning-details').getAttribute('open'),'');
    assert.match(await page.locator('#warning-brief').innerText(), /Сжатие с потерями/);
    await page.evaluate(() => {
      const field = document.querySelector('#interface-language'); field.value='en';
      field.dispatchEvent(new Event('change',{bubbles:true}));
    });
    assert.equal(await page.locator('#warning-details').getAttribute('open'),'');
    assert.deepEqual(await page.locator('#file-list .file-info > strong').allTextContents(),['Готово.png','Настройки.png']);
    assert.equal(await page.locator('#file-list [data-file-index="1"] .file-rotation-badge').innerText(),'90°');
    assert.equal(await page.locator('#file-list [data-preview-input="1"]').getAttribute('aria-label'),'Preview Настройки.png');
    assert.match(await page.locator('#toast').innerText(), /^Profile saved/);
    await page.locator('#save-preset').click();
    await page.locator('#preset-name').fill('Черновик профиля');
    await page.evaluate(() => {
      const field = document.querySelector('#interface-language'); field.value='ru';
      field.dispatchEvent(new Event('change',{bubbles:true}));
    });
    assert.equal(await page.locator('#preset-name').inputValue(),'Черновик профиля');
    assert.equal(await page.locator('#preset-dialog-title').innerText(),'Новый профиль');
    assert.match(await page.locator('#preset-snapshot').innerText(), /формат JPG/);
    await page.locator('#cancel-preset').click();
    await page.locator('#interface-language').selectOption('en');
    await page.locator('#convert-button').click();
    await page.locator('#active-job .job-status.done').waitFor();
    assert.equal(await page.locator('#active-job .completion-title').innerText(),'Done');
    assert.match(await page.locator('#file-list [data-input-state="0"]').innerText(), /Done/);
    assert.match(await page.locator('#active-job .size-comparison').innerText(), /Before:.*After:/);
    assert.match(await page.locator('#active-job .size-comparison').innerText(), /Took/);
    await page.waitForFunction(() => document.querySelector('#convert-caption').textContent === 'Results are available for one hour.');
    await page.locator('#active-job .result-more > summary').click();
    assert.equal(await page.locator('#active-job .download-zip').innerText(),'Download ZIP');
    // Programmatic locale change avoids an unrelated outside click closing the native menu.
    await page.evaluate(() => {
      const field = document.querySelector('#interface-language'); field.value='ru';
      field.dispatchEvent(new Event('change',{bubbles:true}));
    });
    assert.equal(await page.locator('#active-job .result-more').getAttribute('open'),'');
    assert.equal(await page.locator('#active-job .completion-title').innerText(),'Готово');
    assert.equal(await page.locator('#active-job .download-zip').innerText(),'Скачать ZIP');
    assert.equal(await page.locator('#convert-caption').innerText(),'Результаты доступны в течение часа.');
    assert.equal(await page.locator('#quality').inputValue(),'73');
    assert.deepEqual(await page.locator('#file-list .file-info > strong').allTextContents(),['Готово.png','Настройки.png']);
    await page.locator('#file-input').setInputFiles({name:'Настройки.png',mimeType:'image/png',buffer:Buffer.alloc(0)});
    assert.match(await page.locator('#upload-error').innerText(), /«Настройки.png»: нужен непустой/);
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#upload-error').innerText(),'“Настройки.png”: choose a non-empty file up to 100 MB.');
    await page.locator('[data-view="compression"]').click();
    await page.locator('#compression-files').setInputFiles({name:'Настройки.png',mimeType:'image/png',buffer:image});
    await page.waitForFunction(() => document.querySelector('#compression-selection .file-thumbnail img'));
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#compression-selection [data-preview-input="0"]').getAttribute('aria-label'),'Preview Настройки.png');
    assert.equal(await page.locator('#compression-selection .file-info > strong').innerText(),'Настройки.png');
    await page.locator('#compression-files').setInputFiles({name:'Готово.png',mimeType:'image/png',buffer:Buffer.alloc(0)});
    assert.match(await page.locator('#compression-error').innerText(), /“Готово.png”: choose a non-empty/);
    await page.locator('#interface-language').selectOption('ru');
    assert.equal(await page.locator('#compression-selection [data-preview-input="0"]').getAttribute('aria-label'),'Предпросмотр Настройки.png');
    assert.equal(await page.locator('#compression-error').innerText(),'«Готово.png»: нужен непустой файл до 100 МБ.');
    await page.locator('[data-view="converter"]').click();
    await page.locator('#clear-files').click();
    await page.locator('#file-input').setInputFiles(path.join(fixtures,'worksheets.xlsx'));
    await page.waitForFunction(()=>[...document.querySelector('#sheet-name').options].some(option=>option.value==='Настройки'));
    await page.evaluate(()=>{const target=document.querySelector('#target-format');target.value='csv';target.dispatchEvent(new Event('change',{bubbles:true}));});
    if(!await page.locator('#advanced-options').evaluate(element=>element.open)) await page.locator('#advanced-options > summary').click();
    await page.locator('#sheet-name').selectOption('Настройки');
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#sheet-name').inputValue(),'Настройки');
    assert.equal(await page.locator('#sheet-name option').first().innerText(),'First worksheet of each workbook');
    assert.match(await page.locator('#sheet-help').innerText(),/^Common worksheet names/);
    await page.locator('#interface-language').selectOption('ru');
    assert.equal(await page.locator('#sheet-name').inputValue(),'Настройки');
    await page.locator('#clear-files').click();
    await page.locator('#file-input').setInputFiles({name:'Настройки.xlsx',mimeType:'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',buffer:Buffer.from('invalid workbook')});
    await page.waitForFunction(()=>document.querySelector('#sheet-help').textContent.startsWith('Не удалось прочитать листы XLSX'));
    await page.evaluate(()=>{const target=document.querySelector('#target-format');target.value='csv';target.dispatchEvent(new Event('change',{bubbles:true}));});
    if(!await page.locator('#advanced-options').evaluate(element=>element.open)) await page.locator('#advanced-options > summary').click();
    await page.locator('#interface-language').selectOption('en');
    assert.equal(await page.locator('#sheet-help').innerText(),'Could not read XLSX worksheets. Check the file and make sure it is not password-protected.');
    assert.deepEqual(errors,[]);
    console.log('Localized state passed: user names, profile drafts/options, order/rotation, real conversion, file progress and open result menus survive RU/EN changes.');
  } finally {
    if (browser) await browser.close();
    await stopServer(server);
  }
})().catch(error => {console.error(error);process.exitCode=1;});
