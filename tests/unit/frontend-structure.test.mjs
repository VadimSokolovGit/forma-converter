import assert from 'node:assert/strict';
import test from 'node:test';
import {readFile, readdir, stat} from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const root=path.resolve(fileURLToPath(new URL('../../src/frontend/',import.meta.url)));
const inside=target=>target.startsWith(root+path.sep);
const files=async folder=>(await readdir(folder,{recursive:true}))
  .filter(name=>name.endsWith('.js')).map(name=>path.join(folder,name));

test('canonical frontend imports resolve and shared never imports a feature',async()=>{
  const sources=[...await files(path.join(root,'features')),...await files(path.join(root,'shared')),
    ...['app.js','theme.js','docs.js'].map(name=>path.join(root,name))];
  for(const source of sources){
    const code=await readFile(source,'utf8');
    const pattern=/(?:\bfrom\s*|\bimport\s*\(\s*|\bimport\s*)['"]([^'"]+)['"]/g;
    for(const [,specifier] of code.matchAll(pattern)){
      assert.ok(specifier.startsWith('.'),`${source}: external import ${specifier}`);
      const target=path.resolve(path.dirname(source),specifier);
      assert.ok(inside(target),`${source}: import leaves frontend`);
      assert.ok((await stat(target)).isFile(),`${source}: missing ${specifier}`);
      if(source.startsWith(path.join(root,'shared')+path.sep)){
        assert.ok(target.startsWith(path.join(root,'shared')+path.sep),`${source}: shared imports ${target}`);
      }
    }
  }
  assert.equal(await stat(path.join(root,'js')).catch(()=>null),null);
  assert.equal(await stat(path.join(root,'styles')).catch(()=>null),null);
});

test('HTML loads canonical assets and applies synchronous theme before module startup',async()=>{
  for(const name of ['index.html','api.html']){
    const html=await readFile(path.join(root,name),'utf8');
    for(const [,url] of html.matchAll(/(?:src|href)=["']([^"']+)["']/g)){
      if(!url.startsWith('/')||url==='/'||url.includes('#'))continue;
      assert.ok(!url.startsWith('/js/')&&!url.startsWith('/styles/'),`${name}: stale ${url}`);
      assert.ok((await stat(path.join(root,url.slice(1)))).isFile(),`${name}: missing ${url}`);
    }
    if(name==='index.html'){
      const theme=html.match(/<script\b[^>]*src="\/theme\.js"[^>]*>/)?.[0];
      assert.ok(theme&&!/async|defer|type=/.test(theme));
      assert.ok(html.indexOf('/theme.js')<html.indexOf('/app.js'));
      assert.match(html,/<script type="module" src="\/app\.js">/);
    }else assert.match(html,/<script src="\/docs\.js" defer>/);
  }
});

test('canonical CSS imports remain local and preserve cascade order',async()=>{
  const folder=path.join(root,'shared/styles');
  const main=await readFile(path.join(folder,'app.css'),'utf8');
  const imports=[...main.matchAll(/@import url\(['"]([^'"]+)['"]\);/g)].map(match=>match[1]);
  assert.deepEqual(imports,['./tokens.css',...['base','shell','converter','controls','files','jobs',
    'settings','dialogs','compression','pdf','images','archives','database'].map(name=>`./components/${name}.css`)]);
  for(const relative of imports)assert.ok((await stat(path.join(folder,relative))).isFile());
});
