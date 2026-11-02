/** Capture approved rendering before reorganizing the stylesheet cascade. */
const fs=require('node:fs/promises'),path=require('node:path');
const {spawn}=require('node:child_process');
const {once}=require('node:events');
const {createInterface}=require('node:readline');
const {chromium}=require('playwright');
const target=path.resolve(process.env.FORMA_CSS_CAPTURE || 'storage/css-current');

(async()=>{
  await fs.mkdir(target,{recursive:true});
  const server=spawn(path.resolve('.venv/Scripts/python.exe'),['tests/browser/support/ui_test_server.py'],{
    windowsHide:true,env:{...process.env,PYTHONUTF8:'1'},
  });
  server.stderr.on('data',data=>process.stderr.write(data));
  let browser;
  try {
    const [line]=await once(createInterface({input:server.stdout}),'line');
    const ready=JSON.parse(line);
    browser=await chromium.launch({headless:true,channel:'msedge'});
    const reference=process.env.FORMA_CSS_REFERENCE==='1';
    const originalSheets=reference?JSON.parse(await fs.readFile('storage/css-baseline/rules.json','utf8')):[];
    const prepare=async page=>{
      if(!reference)return;
      await page.route(ready.url+'/',async route=>{
        const response=await route.fetch();
        const html=(await response.text()).replace(/<link rel="stylesheet" href="\/shared\/styles\/app\.css"\s*\/?>/,
          originalSheets.map(sheet=>`<link rel="stylesheet" href="${sheet.url}" />`).join('\n'));
        await route.fulfill({response,body:html});
      });
      await page.route(/\/(?:shared\/)?styles\//,async route=>{
        const file=path.join('storage/css-baseline/styles',path.basename(new URL(route.request().url()).pathname));
        try{await route.fulfill({body:await fs.readFile(file),contentType:'text/css'});}
        catch{await route.continue();}
      });
    };
    const first=await browser.newPage();await prepare(first);await first.goto(ready.url);
    await first.waitForFunction(()=>document.querySelector('#target-format').options.length>4);
    const rules=await first.evaluate(()=>{
      const parse=rules=>[...rules].map(rule=>{
        if(rule.type===1)return {selector:rule.selectorText,css:rule.style.cssText};
        if(rule.cssRules)return {header:rule.cssText.slice(0,rule.cssText.indexOf('{')).trim(),rules:parse(rule.cssRules)};
        return {raw:rule.cssText};
      });
      return [...document.styleSheets].map(sheet=>({url:new URL(sheet.href).pathname,rules:parse(sheet.cssRules)}));
    });
    if(!reference){
      await fs.mkdir(path.join(target,'styles'),{recursive:true});
      for(const sheet of rules)await fs.writeFile(path.join(target,'styles',path.basename(sheet.url)),await fs.readFile(path.join('src/frontend',sheet.url)));
      await fs.writeFile(path.join(target,'rules.json'),JSON.stringify(rules,null,2));
    }
    const tokens={};
    for(const system of ['light','dark']){
      await first.emulateMedia({colorScheme:system});
      for(const mode of ['light','dark','auto']){
        await first.evaluate(mode=>{
          if(mode==='auto')document.documentElement.removeAttribute('data-theme');
          else document.documentElement.dataset.theme=mode;
        },mode);
        tokens[`${mode}-${system}`]=await first.evaluate(()=>{
          const style=getComputedStyle(document.documentElement);
          return Object.fromEntries([...style].filter(name=>name.startsWith('--')).map(name=>[name,style.getPropertyValue(name).trim()]));
        });
      }
    }
    await fs.writeFile(path.join(target,'tokens.json'),JSON.stringify(tokens,null,2));await first.close();
    const props=['display','position','width','height','min-width','min-height','max-width','max-height',
      'padding','margin','gap','grid-template-columns','flex-direction','align-items','justify-content',
      'font-family','font-size','font-weight','line-height','color','background-color','background-image',
      'border','border-radius','box-shadow','opacity','overflow','text-align'];
    for(const [label,width,height] of [['wide',1920,1080],['window',1120,800],['mobile',390,844]]){
      for(const theme of ['light','dark']){
        const page=await browser.newPage({viewport:{width,height},colorScheme:theme,reducedMotion:'reduce'});
        await prepare(page);
        await page.addInitScript(theme=>localStorage.setItem('forma-theme',theme),theme);
        await page.goto(ready.url);
        await page.waitForFunction(()=>document.querySelector('#target-format').options.length>4);
        const capture=async name=>{
          await page.evaluate(()=>document.activeElement?.blur());
          await page.waitForTimeout(100);
          const snapshot=await page.evaluate(props=>[...document.querySelectorAll('body *')].flatMap(element=>{
            const rect=element.getBoundingClientRect();
            if(!rect.width||!rect.height||getComputedStyle(element).visibility==='hidden')return [];
            const css=getComputedStyle(element);
            return [{tag:element.tagName,id:element.id,classes:element.getAttribute('class'),
              rect:[rect.x,rect.y,rect.width,rect.height].map(value=>Math.round(value*100)/100),
              css:Object.fromEntries(props.map(name=>[name,css.getPropertyValue(name)]))}];
          }),props);
          const stem=`${label}-${theme}-${name}`;
          await fs.writeFile(path.join(target,stem+'.json'),JSON.stringify(snapshot));
          await page.screenshot({path:path.join(target,stem+'.png'),fullPage:true});
        };
        await capture('empty');
        await page.locator('#file-input').setInputFiles(['photo.png','detail.png'].map(name=>path.join(ready.fixtures,name)));
        await page.waitForFunction(()=>document.querySelectorAll('#file-list .file-thumbnail img').length===2);
        await capture('files');
        await page.locator('#format-trigger').click();await capture('picker');await page.locator('#close-format-picker').click();
        await page.locator('#edit-input-files').click();
        await page.locator('#image-editor-stage canvas.lower-canvas').waitFor();
        await capture('image-editor');await page.locator('#image-editor-close').click();
        await page.locator('[data-view="settings"]').click();
        await page.locator('#settings-formats-tab').click();await capture('formats');
        await page.locator('#settings-tools-tab').click();await capture('tools');
        await page.locator('[data-view="compression"]').click();
        await page.locator('#compression-files').setInputFiles(path.join(ready.fixtures,'photo.png'));
        await page.waitForFunction(()=>document.querySelector('#compression-selection .file-thumbnail img'));
        await capture('compression');
        await page.close();
      }
    }
    console.log('CSS baseline saved: tokens, ordered rules, computed styles and 42 screenshots.');
  } finally {await browser?.close();server.kill();}
})().catch(error=>{console.error(error);process.exitCode=1;});
