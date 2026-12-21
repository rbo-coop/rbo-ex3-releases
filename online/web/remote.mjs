export function remote(ticket, audio, muted, opened, lost, isSmooth=()=>false){
  const base=location.pathname.replace(/\/+$/,'');
  const ws=new WebSocket(location.origin.replace(/^http/,'ws')+base+'/stream',ticket);
  ws.binaryType='arraybuffer';
  const canvas=document.createElement('canvas');
  canvas.width=640;canvas.height=480;canvas.id='remote';
  const ctx=canvas.getContext('2d',{alpha:false});
  const video=document.querySelector('video');
  video.hidden=true;video.after(canvas);
  let frames=0,next=0,closed=false;
  const fail=()=>{if(!closed)lost();};
  // WebSockets can deliver several VP8 packets in one burst. Decode all
  // references but present at most one new picture per 60 Hz display tick.
  const pending=[];
  let deadline=0,animation=0;
  function paint(now){
    animation=requestAnimationFrame(paint);
    const targetBuf=isSmooth()?5:2;
    if(!deadline){
      if(pending.length<targetBuf)return;
      deadline=now;
    }
    if(now<deadline-2)return;
    // Keep the phase after a late refresh. Re-anchor only after a full
    // missed interval so a fractional delay can't skip the next refresh.
    deadline=now-deadline>15 ? now+1000/60 : deadline+1000/60;
    if(!pending.length)return;
    const frame=pending.shift();
    if(canvas.width!==frame.displayWidth||canvas.height!==frame.displayHeight){
      canvas.width=frame.displayWidth;
      canvas.height=frame.displayHeight;
    }
    ctx.drawImage(frame,0,0);frame.close();
    if(!frames++)canvas.dataset.decoded="yes";
  }
  animation=requestAnimationFrame(paint);
  const decoder=new VideoDecoder({
    output(frame){
      if(closed){frame.close();return;}
      pending.push(frame);
      const maxBuf=isSmooth()?9:4, targetBuf=isSmooth()?5:2;
      if(pending.length>maxBuf){
        while(pending.length>targetBuf)pending.shift().close();
      }
    },
    error:fail
  });
  decoder.configure({codec:'vp8',optimizeForLatency:true});
  const channel={
    addEventListener:ws.addEventListener.bind(ws),
    get readyState(){return ws.readyState===1?'open':'closed';},
    get bufferedAmount(){return ws.bufferedAmount;},
    get frames(){return frames;},
    send(data){if(ws.readyState===1)ws.send(data);},
    close(){
      closed=true;cancelAnimationFrame(animation);
      while(pending.length)pending.shift().close();
      ws.close();canvas.remove();video.hidden=false;
      if(decoder.state!=='closed')decoder.close();
    }
  };
  ws.onopen=opened;ws.onclose=fail;
  ws.onmessage=({data})=>{
    if(closed)return;
    if(typeof data==='string')return channel.onmessage?.({data});
    const bytes=new Uint8Array(data);
    if(bytes[0]===2){
      const lead=isSmooth()?.08:.04, maxLead=isSmooth()?.15:.10;
      if(muted()||audio.state!=='running'||next>audio.currentTime+maxLead)return;
      const buf=audio.createBuffer(1,441,22050),out=buf.getChannelData(0);
      const pcm=new Int16Array(data.slice(1));
      for(let i=0;i<441;i++)out[i]=pcm[i]/32768;
      const src=audio.createBufferSource();src.buffer=buf;src.connect(audio.destination);
      if(next<audio.currentTime)next=audio.currentTime+lead;
      src.start(next);next+=.02;
      if(!canvas.dataset.audio)canvas.dataset.audio='scheduled';
    }else decoder.decode(new EncodedVideoChunk({type:bytes[0]?'key':'delta',timestamp:Math.round(performance.now()*1000),data:bytes.subarray(1)}));
  };
  return channel;
}
