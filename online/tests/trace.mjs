import {Sender} from '../web/pad.mjs';
import assert from 'node:assert/strict';
const sender=new Sender(1);
sender.seq=6;sender.id=8;sender.set(64);
assert.equal(Buffer.from(sender.packet(1000)).toString('hex'),'010100400000000100000007000003e80000000900400100');
assert.throws(()=>sender.set(256));
sender.ack(1,9);assert.equal(sender.packet().byteLength,16);
sender.reset(2);
for(let i=1;i<=450;i++){
  sender.set(i>335&&i<385?1:i===396?16:i===420?64:0);
  const packet=sender.packet(i*1000/60);
  console.log(Buffer.from(packet).toString('hex'));
  if(i%4===0 && i!==420)sender.ack(2,sender.id);
}
