import test from 'node:test';
import assert from 'node:assert/strict';
import {rotateCrop} from '../../src/frontend/features/pdf/crop-geometry.js';

test('crop coordinates round-trip for every editor rotation', () => {
  const rect={x:.1,y:.2,width:.5,height:.6};
  for(const rotation of [0,90,180,270]) {
    const result=rotateCrop(rotateCrop(rect,rotation),-rotation);
    for(const key of Object.keys(rect))assert.ok(Math.abs(result[key]-rect[key])<1e-12,`${rotation}/${key}`);
  }
  assert.deepEqual(rotateCrop({x:0,y:0,width:.5,height:1},90),{x:0,y:0,width:1,height:.5});
  for(const rotation of [90,180,270]) {
    const edge=rotateCrop({x:.7,y:.7,width:.3,height:.3},rotation);
    assert.ok(edge.x>=0 && edge.y>=0);
  }
});
