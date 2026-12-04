import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import test from 'node:test';
const code = await readFile(new URL('../../src/frontend/shared/comparison-utils.js', import.meta.url), 'utf8');
const { overlayCompatible, linkedScroll } = await import(`data:text/javascript,${encodeURIComponent(code)}`);
const image = (width, height, page_count = 1) => ({kind:'image', page_count, pages:[{width,height}]});
test('overlay requires static images with matching proportions, including resized output', () => {
  assert.ok(overlayCompatible(image(1200,900), image(800,600)));
  assert.ok(!overlayCompatible(image(1200,900), image(900,1200)));
  assert.ok(!overlayCompatible(image(1200,900,10), image(1200,900)));
  assert.ok(!overlayCompatible({kind:'pdf'}, image(1200,900)));
  assert.ok(!overlayCompatible(null,null));
});
test('scroll synchronization uses normalized offsets and handles non-scrollable panes', () => {
  const from = {scrollTop:250,scrollLeft:50,scrollHeight:1000,clientHeight:500,scrollWidth:300,clientWidth:200};
  const to = {scrollHeight:1500,clientHeight:500,scrollWidth:600,clientWidth:200};
  assert.deepEqual(linkedScroll(from,to), {top:500,left:200});
  assert.deepEqual(linkedScroll({...from,scrollHeight:500,scrollWidth:200},to), {top:0,left:0});
});
