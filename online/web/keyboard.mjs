import {Sender} from './pad.mjs';
const defaultKeys = {
  ArrowRight:1, ArrowLeft:2, ArrowUp:4, ArrowDown:8,
  KeyZ:16, KeyX:32, KeyC:64, KeyV:128
};

// Call only after host START or RESUME. A suspended binding must be replaced.
export function bindKeyboard(channel, epoch, onSuspend, win=window, keyMap=null, onHotkey=null) {
  const keys = new Map(Object.entries(keyMap || defaultKeys));
  const pad=new Sender(epoch);
  const doc=win.document;
  if(channel.readyState!=='open'||doc.hidden||!doc.hasFocus()) throw Error('not ready');
  const abort=new AbortController();
  const options={signal:abort.signal};
  let congested=0, kbHeld=0, gpHeld=0, gpHot=0, touchHeld=(win.__rboTouchMask|0)&255;
  let dtapDir=0, dtapStage=0, dtapFrames=0;
  function send(){
    if(abort.signal.aborted)return;
    if(channel.readyState!=='open')return stop('closed');
    if(channel.bufferedAmount>4096){congested++;return;}
    try {channel.send(pad.packet());} catch {stop('send failed');}
  }
  function stop(reason='pause'){
    if(abort.signal.aborted)return;
    abort.abort();
    win.clearInterval(timer);
    if(channel.readyState==='open' && channel.bufferedAmount<=4096){
      pad.edges=[];
      pad.held=0;
      try {channel.send(pad.packet());} catch { /* host timeout also clears */ }
    }
    onSuspend(reason);
  }
  function pollGamepad(){
    const list=win.navigator?.getGamepads?.();
    if(!list)return 0;
    let g=null;
    for(const item of list){if(item&&item.connected){g=item;break;}}
    if(!g)return 0;
    const b=i=>!!g.buttons[i]?.pressed;
    const ax=g.axes[0]||0, ay=g.axes[1]||0;
    let bits=0;
    if(b(15)||ax>.45)bits|=1;
    if(b(14)||ax<-.45)bits|=2;
    if(b(12)||ay<-.45)bits|=4;
    if(b(13)||ay>.45)bits|=8;
    if(b(0))bits|=16;
    if(b(1))bits|=32;
    if(b(2)||b(7))bits|=64;
    if(b(3)||b(8))bits|=128;
    if(b(9))bits|=256;
    const hot=(b(4)?1:0)|(b(5)?2:0)|(b(6)?4:0);
    const edge=hot&~gpHot;
    gpHot=hot;
    if(onHotkey&&edge){
      if(edge&1)onHotkey('keyS');
      if(edge&2)onHotkey('keyD');
      if(edge&4)onHotkey('keyF');
    }
    return bits;
  }
  function applyDtap(base){
    if(!dtapStage)return base;
    let out=base&~15;
    if(dtapStage===1||dtapStage===3)out|=dtapDir;
    return out;
  }
  function tick(){
    gpHeld=pollGamepad();
    touchHeld=(win.__rboTouchMask|0)&255;
    let combined=kbHeld|gpHeld|touchHeld;
    if(dtapStage){
      combined=applyDtap(combined);
      if(--dtapFrames<=0){
        if(dtapStage===1){dtapStage=2;dtapFrames=2;}
        else if(dtapStage===2){dtapStage=3;dtapFrames=2;}
        else {dtapStage=0;dtapFrames=0;}
      }
    }
    if(combined!==pad.held)pad.set(combined);
    send();
  }
  function onTouchMask(e){
    touchHeld=(e.detail|0)&255;
    const combined=applyDtap(kbHeld|gpHeld|touchHeld);
    if(combined!==pad.held){pad.set(combined);send();}
  }
  function onTouchDtap(e){
    const dir=(e.detail|0)&15;
    if(!dir){dtapStage=0;dtapFrames=0;return;}
    const alreadyHeld=((pad.held&15)===dir);
    dtapDir=dir;
    dtapStage=alreadyHeld?2:1;
    dtapFrames=2;
    const combined=applyDtap(kbHeld|gpHeld|touchHeld);
    if(combined!==pad.held){pad.set(combined);send();}
  }
  function onTouchHot(e){
    if(onHotkey&&e.detail)onHotkey(e.detail);
  }
  function key(e){
    const bit=keys.get(e.code);
    if(!bit||e.isComposing)return;
    if(doc.activeElement&&['INPUT','SELECT','TEXTAREA'].includes(doc.activeElement.tagName))return;
    if(e.type==='keydown'&&(e.metaKey||e.altKey||e.ctrlKey))return;
    e.preventDefault();
    const nextKb=e.type==='keydown'?kbHeld|bit:kbHeld&~bit;
    if(!e.repeat&&nextKb!==kbHeld){kbHeld=nextKb;pad.set(kbHeld|gpHeld|touchHeld);send();}
  }
  for(const event of ['keydown','keyup'])win.addEventListener(event,key,options);
  win.addEventListener('rbo-touch',onTouchMask,options);
  win.addEventListener('rbo-touch-dtap',onTouchDtap,options);
  win.addEventListener('rbo-touch-hot',onTouchHot,options);
  for(const event of ['blur','pagehide'])win.addEventListener(event,()=>stop(event),options);
  doc.addEventListener('visibilitychange',()=>{if(doc.hidden)stop('hidden');},options);
  channel.addEventListener('close',()=>stop('closed'),options);
  const timer=win.setInterval(tick,1000/60);
  send();
  return {stop,ack:(e,id)=>pad.ack(e,id),get congested(){return congested;}};
}
