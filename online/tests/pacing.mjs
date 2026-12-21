// Exercise the actual display loop with deterministic WebSocket bursts.
import assert from 'node:assert/strict';
import {remote} from '../web/remote.mjs';
let draw,render,decode,closed;
globalThis.WebSocket=class{addEventListener(){}close(){}};
globalThis.location={origin:'https://localhost'};
globalThis.document={createElement:()=>({dataset:{},getContext:()=>({drawImage(){draw++}}),remove(){}}),querySelector:()=>({after(){}})};
globalThis.VideoDecoder=class{constructor(o){decode=o.output}configure(){}close(){}};
globalThis.requestAnimationFrame=f=>render=f;
globalThis.cancelAnimationFrame=()=>{};
for(const hz of [60,120]){
  draw=closed=0;
  const link=remote('test');
  for(let i=0;i<hz*10;i++){
    if(i%(hz/60*3)===0)for(let j=0;j<3;j++)decode({close(){closed++}});
    const before=draw;
    render(i*1000/hz);
    assert.ok(draw-before<=1);
  }
  assert.ok(draw>=594&&draw<=600);
  // A background tab must not keep accumulating decoded frames.
  for(let j=0;j<200;j++)decode({close(){closed++}});
  assert.ok(800-closed<=10);
  link.close();
  assert.equal(closed,800);
  console.log('PASS',hz,'Hz display, painted',draw,'in ten seconds including startup');
}
// A gap should never impose a second cold start.
draw=closed=0;
const stream=remote('resume');
for(let i=0;i<5;i++)decode({close(){closed++}});
for(let i=0;i<10;i++)render(i*1000/60);
assert.equal(draw,5);
decode({close(){closed++}});
render(10*1000/60);
assert.equal(draw,6);
stream.close();
assert.equal(closed,6);
console.log('PASS immediate recovery after starvation');
