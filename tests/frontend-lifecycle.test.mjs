import assert from 'node:assert/strict';
import test from 'node:test';
import {readdir} from 'node:fs/promises';
import {createScope} from '../src/frontend/js/shared/lifecycle.js';
import {createJobWatcher} from '../src/frontend/js/shared/job-watcher.js';

test('feature and shared modules import without DOM access or application startup', async () => {
  for (const section of ['features','shared']) {
    const root = new URL(`../src/frontend/js/${section}/`, import.meta.url);
    for (const entry of await readdir(root, {recursive:true})) {
      if (entry.endsWith('.js')) await import(new URL(entry.replaceAll('\\','/'), root));
    }
  }
});

test('disposing a scope removes listeners and cancels timers exactly once', async () => {
  const scope=createScope(), target=new EventTarget(); let calls=0, cleanup=0;
  scope.listen(target,'change',()=>calls++);
  scope.timeout(()=>calls++,20);
  scope.add(()=>cleanup++);
  target.dispatchEvent(new Event('change'));
  scope.dispose(); scope.dispose();
  target.dispatchEvent(new Event('change'));
  await new Promise(resolve=>setTimeout(resolve,30));
  assert.equal(calls,1); assert.equal(cleanup,1); assert.equal(scope.active,false);
});

test('watcher shares progress and retries transient transport failures', async () => {
  const scope=createScope(), updates=[]; let calls=0;
  const watcher=createJobWatcher({scope, interval:1, retryDelay:1, load:async()=>{
    calls++;
    if(calls===1) throw Error('temporary');
    return {id:'job',status:calls===2?'running':'done'};
  }});
  const result=await watcher.follow({id:'job',status:'queued'}, job=>updates.push(job.status));
  assert.equal(result.status,'done'); assert.deepEqual(updates,['queued','running','done']);
  assert.equal(calls,3); scope.dispose();
});

test('late response after disposal cannot publish into a new interface', async () => {
  const scope=createScope(), updates=[]; let release;
  const watcher=createJobWatcher({scope, load:()=>new Promise(resolve=>{release=resolve;})});
  const pending=watcher.follow('old',job=>updates.push(job));
  const stopped=assert.rejects(pending,{name:'AbortError'});
  scope.dispose(); release({id:'old',status:'done'});
  await stopped; assert.deepEqual(updates,[]);
});
