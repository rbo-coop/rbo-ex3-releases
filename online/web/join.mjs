import {remote} from './remote.mjs';
let audio;
import {bindKeyboard} from './keyboard.mjs';
const el=id=>document.getElementById(id);
const video=document.querySelector('video'),audioEl=el('remoteAudio'),unmutePill=el('unmutePill'),join=el('join'),sound=el('sound'),rate=el('fps');
// Input acknowledgements update the pad, not the page layout.
const label=(node,text)=>{if(node.textContent!==text)node.textContent=text;};
const show=text=>{label(el('status'),text);if(el('hudStatus'))label(el('hudStatus'),text);};
// Updating this readout should never reflow the header or video.
const meter=rate.getContext('2d');
let lastRate='',lastFps='',lastRtt=null,lastBufMs=null,prevRtcStats=null,transportMode='';
function displayRate(text){
  if(text===lastRate)return;
  lastRate=text;
  meter.clearRect(0,0,350,40);
  meter.fillStyle='#9ae1c6';meter.font='22px system-ui';
  meter.textAlign='center';meter.textBaseline='middle';
  meter.fillText(text,175,20);
}
function refreshMeter(){
  if(!pc){displayRate('');return;}
  const parts=[];
  if(lastFps)parts.push(lastFps);
  if(lastRtt!==null)parts.push(lastRtt+' ms');
  if(lastBufMs!==null)parts.push(lastBufMs+'ms buf');
  else if(transportMode)parts.push(transportMode);
  displayRate(parts.join(' · '));
}
const BASE=location.pathname.replace(/\/+$/,'');
const rawHash=location.hash.slice(1);
let hashKey='';
const keyMatch=rawHash.match(/(?:^|&)key=([0-9a-f]{48})(?:&|$)/);
if(keyMatch)hashKey=keyMatch[1];
let token=rawHash;
if(!/^[A-Za-z0-9_-]{24}$/.test(token))token=new URLSearchParams(location.search).get('room')||'';
history.replaceState(null,'',BASE+'/');
const classes=['Swordsman','Archer','Magician','Merchant','Acolyte','Thief'];
for(let id=2;id<14;id++){
  el('job').add(new Option(classes[(id>>1)-1]+' · '+(id%2?'Female':'Male'),String(id)));
}
el('job').add(new Option('Doppelganger · Secret','14'));
el('job').add(new Option('Kafra · Secret','15'));
let cheatCharsUnlocked=false;
function unlockCheatChars(){
  if(cheatCharsUnlocked)return;
  cheatCharsUnlocked=true;
  el('job').add(new Option('Bongun · Secret','16'));
  el('job').add(new Option('Munak · Secret','17'));
  el('job').value='16';
  try{save('job','16');pick();}catch{}
  show('Secret characters unlocked: Bongun & Munak!');
}
function read(key){try{return localStorage.getItem('ex3.'+key);}catch{return null;}}
function save(key,value){try{localStorage.setItem('ex3.'+key,value);}catch{el('hint').textContent='Enable browser storage to resume on a later visit.';}}
let owner=hashKey||read('profile');
if(!owner||!/^[0-9a-f]{48}$/.test(owner)){
  owner=Array.from(crypto.getRandomValues(new Uint8Array(24)),n=>n.toString(16).padStart(2,'0')).join('');
}
save('profile',owner);
const online=location.protocol==='https:'||location.hostname==='127.0.0.1'&&location.port!=='8765';
if(online){
  el('resume').hidden=false;
  el('secret').inputMode='url';
  el('secret').placeholder='https://…';
  el('invite').querySelector('label').textContent='Paste the complete room link';
  el('secret').style.letterSpacing='normal';
  el('profileKey').value=owner;
  el('profileKey').onfocus=e=>e.target.select();
  el('profileKey').oninput=()=>{el('name').disabled=false;};
  el('copyKey').onclick=async()=>{
    try{await navigator.clipboard.writeText(el('profileKey').value.trim());el('copyKey').textContent='Copied!';setTimeout(()=>el('copyKey').textContent='Copy key',1500);}
    catch{el('profileKey').select();document.execCommand?.('copy');}
  };
  const applyPass=async()=>{
    const phrase=el('passphrase').value;
    if(phrase.length<4)return show('Passphrase must be at least 4 characters');
    const buf=await crypto.subtle.digest('SHA-256',new TextEncoder().encode('rbo-ex3-profile:'+phrase));
    const derived=Array.from(new Uint8Array(buf)).map(b=>b.toString(16).padStart(2,'0')).join('').slice(0,48);
    owner=derived;el('profileKey').value=derived;save('profile',derived);
    el('passphrase').value='';el('name').disabled=false;
    show('Profile key updated from passphrase');
    changeField();
  };
  el('usePass').onclick=applyPass;
  el('passphrase').onkeydown=e=>{if(e.key==='Enter'){e.preventDefault();applyPass();}};
  if(hashKey)show(token?'Profile loaded · Ready to join':'Profile loaded · Paste your invitation');
}
const savedJob=read('job')||'2';
el('job').value=(savedJob==='16'||savedJob==='17')?'2':savedJob;
function pick(){
  const name=read(savedKey());
  el('name').value=name||read('name')||'Guest';
  el('hint').textContent=name?'Continue '+name+' on this host. Your saved character keeps its original name.':'One save per variant on the host. Use this browser and the same address to continue.';
  if(online)el('hint').textContent=hashKey?'Profile key carried over automatically from the lobby browser.':'Set a passphrase or copy your key above (or join via the lobby browser) to keep saves across new links.';
  el('name').disabled=!!name;
}

el('invite').hidden=token.length===24;
if(!el('invite').hidden)el('secret').focus();
show(token?'Ready to join':online?'Paste your invitation':'Join by code');
let pc,control,input,binding,epoch,previous,session='',attempt=0,sequence=0,retryTimer,timeout,disconnect;
let muted=false,userMuted=false,audioBlocked=false,profile,wantSd=read('quality')==='sd',smoothBuf=read('smooth')==='1',forceWs=false;
function syncAudioUi(){
  sound.textContent=(muted||audioBlocked)?'Sound on':'Mute';
  if(unmutePill)unmutePill.hidden=!pc||userMuted||(!muted&&!audioBlocked);
}
function unlockAudio(){
  if(userMuted)return;
  if(audio&&audio.state!=='running'){
    audio.resume().then(()=>{if(audio.state==='running'){audioBlocked=false;muted=false;syncAudioUi();}}).catch(()=>{});
  }
  if(audioEl&&audioEl.srcObject){
    audioEl.muted=false;audioEl.volume=1;
    audioEl.play().then(()=>{audioBlocked=false;muted=false;syncAudioUi();}).catch(()=>{audioBlocked=true;syncAudioUi();});
  }
}
if(unmutePill)unmutePill.onclick=()=>{userMuted=false;muted=false;audioBlocked=false;unlockAudio();unmutePill.blur();};
for(const ev of ['pointerdown','keydown','touchstart']){
  window.addEventListener(ev,()=>{if(pc&&!userMuted&&(audioBlocked||(audio&&audio.state!=='running')||(audioEl&&audioEl.srcObject&&(audioEl.paused||audioEl.muted))))unlockAudio();},{passive:true});
}
const ACTIONS=[[4,'Up'],[8,'Down'],[2,'Left'],[1,'Right'],[16,'Light'],[32,'Strong'],[64,'Guard'],[128,'Action']];
const DEFAULT_BIND={ArrowRight:1,ArrowLeft:2,ArrowUp:4,ArrowDown:8,KeyZ:16,KeyX:32,KeyC:64,KeyV:128};
const WASD_BIND={KeyD:1,KeyA:2,KeyW:4,KeyS:8,KeyJ:16,KeyK:32,KeyL:64,KeyI:128};
function loadBinds(){
  try{const v=JSON.parse(read('keymap')||'');if(v&&typeof v==='object')return v;}catch{}
  return {...DEFAULT_BIND};
}
let keyBinds=loadBinds(),rebindingBit=null;
const keysDialog=el('keysDialog'),keysList=el('keysList'),keysBtn=el('keysBtn'),qualBtn=el('quality'),latBtn=el('latency');
function codeForBit(bit){return Object.keys(keyBinds).find(k=>keyBinds[k]===bit)||'—';}
function renderKeys(){
  keysList.textContent='';
  for(const [bit,name] of ACTIONS){
    const lbl=document.createElement('span');lbl.textContent=name;
    const btn=document.createElement('button');btn.type='button';
    btn.textContent=rebindingBit===bit?'Press a key…':codeForBit(bit).replace(/^Key|^Arrow/,'');
    if(rebindingBit===bit)btn.className='listening';
    btn.onclick=()=>{rebindingBit=bit;renderKeys();};
    keysList.append(lbl,btn);
  }
}
function saveBinds(map){
  keyBinds=map;save('keymap',JSON.stringify(map));rebindingBit=null;renderKeys();
  if(binding&&input?.readyState==='open'&&epoch!==null){
    const ep=epoch;stop();
    if(focused())binding=bindKeyboard(input,ep,()=>{},window,keyBinds,m=>send(m));
  }
}
keysBtn.onclick=()=>{rebindingBit=null;renderKeys();keysDialog.showModal();focus();};
let cheatHoldTimer=null;
function startCheatHold(){
  if(cheatCharsUnlocked||cheatHoldTimer||el('setup').hidden)return;
  cheatHoldTimer=setTimeout(()=>{cheatHoldTimer=null;if(!el('setup').hidden)unlockCheatChars();},5000);
}
function cancelCheatHold(){
  if(cheatHoldTimer){clearTimeout(cheatHoldTimer);cheatHoldTimer=null;}
}
window.addEventListener('keydown',e=>{
  if(cheatCharsUnlocked||el('setup').hidden||e.repeat||rebindingBit!==null)return;
  const tag=(e.target&&e.target.tagName)||'';
  if(tag==='INPUT'||tag==='TEXTAREA')return;
  if(keyBinds[e.code]===128)startCheatHold();
});
window.addEventListener('keyup',e=>{if(keyBinds[e.code]===128)cancelCheatHold();});
window.addEventListener('blur',cancelCheatHold);
el('keysWasd').onclick=()=>saveBinds({...WASD_BIND});
el('keysReset').onclick=()=>saveBinds({...DEFAULT_BIND});
el('keysDone').onclick=()=>{rebindingBit=null;keysDialog.close();focus();};
keysDialog.onclose=()=>{rebindingBit=null;focus();};
qualBtn.onclick=()=>{
  wantSd=!wantSd;save('quality',wantSd?'sd':'hd');
  qualBtn.textContent=wantSd?'Quality: SD':'Quality: HD';
  if(pc)send(wantSd?'qual:sd':'qual:hd');
  qualBtn.blur();
};
latBtn.onclick=()=>{
  smoothBuf=!smoothBuf;save('smooth',smoothBuf?'1':'0');
  latBtn.textContent=smoothBuf?'Buffer: Smooth':'Buffer: Low lag';
  latBtn.blur();
};
const hudLeft=el('hudLeft'),hudRight=el('hudRight'),menuBtn=el('menuBtn'),gameMenu=el('gameMenu');
menuBtn.onclick=()=>{gameMenu.hidden=!gameMenu.hidden;menuBtn.blur();};
document.addEventListener('click',e=>{
  if(!gameMenu.hidden&&!gameMenu.contains(e.target)&&e.target!==menuBtn)gameMenu.hidden=true;
});
const send=msg=>{if(control?.readyState==='open')control.send(msg);};
const chatBox=el('chat'),chatLog=el('chatLog'),chatForm=el('chatForm'),chatInput=el('chatInput');
function chatting(){return document.activeElement===chatInput;}
function appendChat(slot,name,text){
  const row=document.createElement('div');
  const tag=document.createElement('span');
  if(slot===0){
    tag.className='p0';
    tag.textContent='★ '+text;
    row.append(tag);
  }else{
    tag.className='p'+(slot>=1&&slot<=3?slot:1);
    tag.textContent=name+': ';
    row.append(tag,document.createTextNode(text));
  }
  chatLog.append(row);
  while(chatLog.children.length>40)chatLog.firstChild.remove();
  chatLog.scrollTop=chatLog.scrollHeight;
}
const partyBar=el('partyBar'),partySeats=el('partySeats'),partyStage=el('partyStage'),readyBtn=el('readyBtn'),switchBtn=el('switchBtn');
const resultBanner=el('resultBanner'),loadingPill=el('loadingPill');
let mySeatNum=0,isLobbyReady=false,lastRoomState=null,shownResultKey='',switchingChar=false;
const SHORT_CLASS=['','Swordsman','Archer','Magician','Merchant','Acolyte','Thief'];
function shortClassName(job){
  if(job===14)return 'Doppelganger';
  if(job===15)return 'Kafra';
  if(job===16)return 'Bongun';
  if(job===17)return 'Munak';
  return SHORT_CLASS[job>>1]||'';
}
function renderRoom(room){
  lastRoomState=room;
  const inBattle=room.phase==='Playing';
  partyBar.hidden=!pc||inBattle||room.phase==='Loading stage'||switchingChar;
  loadingPill.hidden=!pc||room.phase!=='Loading stage';
  if(room.phase==='Loading stage'){
    loadingPill.textContent=room.stage?('Starting '+room.stage+'…'):'Loading stage…';
  }
  partySeats.textContent='';
  let me=null;
  for(const p of room.party||[]){
    const pill=document.createElement('span');
    pill.className='seatPill '+(p.status||'open');
    const dot=document.createElement('span');dot.className='dot';
    const txt=document.createElement('span');
    if(!p.name)txt.textContent='P'+p.slot+' Open';
    else{
      const cls=shortClassName(p.job);
      const st=p.status==='editing'?' · Editing':p.status==='ready'?' · Ready':p.status==='disconnected'?' · Off':'';
      txt.textContent='P'+p.slot+' '+p.name+(p.lv?' Lv.'+p.lv:'')+(cls?' '+cls:'')+st;
    }
    pill.append(dot,txt);
    partySeats.append(pill);
    if(p.slot===mySeatNum)me=p;
  }
  partyStage.textContent=room.stage?('Next: '+room.stage):room.phase;
  isLobbyReady=!!(me&&me.status==='ready');
  readyBtn.classList.toggle('on',isLobbyReady);
  readyBtn.textContent=isLobbyReady?'Ready ✓':'Ready';
  readyBtn.hidden=inBattle||!me;
  switchBtn.hidden=inBattle||!!room.locked||!me;
  // Unspent points badge on Check Status button
  const pts=me?.pts||0, sp=me?.sp||0;
  if(pts>0||sp>0){
    const bits=[];if(pts)bits.push('+'+pts+' stat');if(sp)bits.push('+'+sp+' SP');
    buildButton.textContent='Check Status ('+bits.join(', ')+')';
    buildButton.classList.add('pulse');
  }else{
    buildButton.textContent='Check Status';
    buildButton.classList.remove('pulse');
  }
  // Post-battle summary banner (once per return to Tavern/Stage map/Arena list)
  const rkey=room.result?room.result+':'+room.phase+':'+(me?.lv||0)+':'+pts+':'+sp:'';
  if(room.result&&['Tavern','Stage map','Arena list'].includes(room.phase)&&rkey!==shownResultKey){
    shownResultKey=rkey;
    el('resultTitle').textContent=room.result==='clear'?'Stage Clear!':room.result==='defeat'?'Party Defeated':'Arena Finished';
    el('resultSub').textContent=(pts||sp)?`You have ${pts} stat and ${sp} skill points to spend.`:'Review your build or click Ready for the next stage.';
    el('resSpend').hidden=!(pts||sp);
    resultBanner.hidden=false;
  }else if(!room.result||inBattle||room.phase==='Loading stage'){
    resultBanner.hidden=true;
    if(inBattle)shownResultKey='';
  }
}
readyBtn.onclick=()=>{
  if(!pc)return;
  isLobbyReady=!isLobbyReady;
  send(isLobbyReady?'ready:1':'ready:0');
  readyBtn.blur();
};
switchBtn.onclick=()=>{
  if(!pc||lastRoomState?.locked)return;
  switchingChar=true;
  el('setup').classList.add('overlay');
  el('setup').hidden=false;
  el('invite').hidden=true;
  el('buttons').append(join);
  join.textContent='Apply';
  partyBar.hidden=true;
  pick();redraw();
};
el('resSpend').onclick=()=>{resultBanner.hidden=true;buildButton.click();};
el('resReady').onclick=()=>{resultBanner.hidden=true;if(pc&&!isLobbyReady){isLobbyReady=true;send('ready:1');}};
el('resClose').onclick=()=>{resultBanner.hidden=true;};
function stop(){binding?.stop();binding=null;}
function focused(){return document.hasFocus()&&!document.hidden&&!chatting()&&!keysDialog.open&&!switchingChar;}
function focus(){
  if(!focused()){stop();send('blur');if(pc)show(chatting()?'Chatting':'Click here to resume');}
  else if(input?.readyState==='open'&&control?.readyState==='open')send('ready');
}
chatInput.addEventListener('focus',focus);
chatInput.addEventListener('blur',focus);
chatInput.addEventListener('keydown',e=>{
  if(e.key==='Escape'){e.preventDefault();chatInput.blur();}
});
chatForm.addEventListener('submit',e=>{
  e.preventDefault();
  const text=chatInput.value.trim();
  chatInput.value='';
  if(text&&pc)send('chat:'+text.slice(0,160));
  chatInput.blur();
});
window.addEventListener('focus',focus);
window.addEventListener('blur',focus);
document.addEventListener('visibilitychange',focus);
window.addEventListener('pagehide',()=>{++sequence;teardown(true);});
const fullscreenButton=el('fullscreen');
fullscreenButton.onclick=async()=>{
  try{
    if(document.fullscreenElement)await document.exitFullscreen();
    else await document.documentElement.requestFullscreen();
    fullscreenButton.blur();
  }catch{show('Fullscreen unavailable in this browser');}
};
document.addEventListener('fullscreenchange',()=>{
  fullscreenButton.textContent=document.fullscreenElement?'Exit fullscreen':'Fullscreen';
});
function layout(connected){
  document.body.classList.toggle('connected',connected);
  hudLeft.hidden=!connected;hudRight.hidden=!connected;gameMenu.hidden=true;
  fullscreenButton.hidden=!connected||!document.fullscreenEnabled;
  qualBtn.textContent=wantSd?'Quality: SD':'Quality: HD';
  latBtn.hidden=!connected||transportMode==='UDP';latBtn.textContent=smoothBuf?'Buffer: Smooth':'Buffer: Low lag';
  chatBox.hidden=!connected;
  if(!connected){
    switchingChar=false;el('setup').classList.remove('overlay');
    partyBar.hidden=true;resultBanner.hidden=true;loadingPill.hidden=true;
    lastRoomState=null;shownResultKey='';mySeatNum=0;isLobbyReady=false;
    chatLog.textContent='';chatInput.value='';if(document.fullscreenElement)document.exitFullscreen().catch(()=>{});
  }
  el('setup').hidden=connected;
  sound.hidden=!connected;
  if(connected)el('actions').append(join);else el('buttons').append(join);
  join.disabled=false;
  join.textContent=connected?'Leave':'Join';
}
function teardown(leave=false){
  buildPhase(null);
  clearTimeout(timeout);clearTimeout(disconnect);clearTimeout(retryTimer);
  stop();
  if(leave)send('leave');
  const old=pc;pc=control=input=null;old?.close();
  video.srcObject=null;if(audioEl){audioEl.pause();audioEl.srcObject=null;}audioBlocked=false;syncAudioUi();
  epoch=previous=null;lastFps='';lastRtt=null;lastBufMs=null;prevRtcStats=null;transportMode='';displayRate('');
}
function finish(message){
  ++sequence;forceWs=false;
  teardown(true);session='';attempt=0;
  layout(false);resetBuild();pick();redraw();el('seat').textContent='EX3 · Multiplayer';el('save').textContent='';
  el('invite').hidden=online&&token.length===24&&!message.includes('Wrong code');show(message);
}
function recover(id){
  if(id!==sequence)return;
  if(attempt>=4)return finish('Could not reconnect. Join again.');
  ++sequence;teardown();
  show('Reconnecting…');retryTimer=setTimeout(connect,500*2**attempt++);
}
async function post(path,body='',Session=''){
  const r=await fetch(BASE+path,{method:'POST',headers:{Authorization:token,Session},body,signal:AbortSignal.timeout(online?30000:9000)});
  if(!r.ok){
    const err=new Error(r.status===403?'Wrong code or expired link':await r.text());
    err.status=r.status;throw err;
  }
  return r;
}
let uploadedSaveB64=null,latestSyncedSaveB64=null;
const saveFileInput=el('saveFile'),importSaveBtn=el('importSaveBtn'),clearSaveBtn=el('clearSaveBtn'),saveFileName=el('saveFileName'),downloadSaveBtn=el('downloadSave');
if(importSaveBtn&&saveFileInput){
  importSaveBtn.onclick=()=>saveFileInput.click();
  saveFileInput.onchange=async()=>{
    const f=saveFileInput.files?.[0];
    if(!f)return;
    const buf=new Uint8Array(await f.arrayBuffer());
    if(buf.length!==0x66c){show('Invalid .sv4 file (expected 1644 bytes).');saveFileInput.value='';return;}
    let bin='';for(let i=0;i<buf.length;i++)bin+=String.fromCharCode(buf[i]);
    uploadedSaveB64=btoa(bin);
    const m=f.name.match(/^class-(\d+)(?:-s([123]))?\.sv4$/i);
    if(m){
      const jv=Number(m[1]),sv=m[2]?Number(m[2]):1;
      if(Array.from(el('job').options).some(o=>Number(o.value)===jv))el('job').value=String(jv);
      slot.value=String(sv);
      changeField();
    }
    if(saveFileName)saveFileName.textContent='Using '+f.name;
    if(clearSaveBtn)clearSaveBtn.hidden=false;
    show('Local save ready — select matching class if needed and join');
  };
}
if(clearSaveBtn){
  clearSaveBtn.onclick=()=>{
    uploadedSaveB64=null;
    if(saveFileInput)saveFileInput.value='';
    if(saveFileName)saveFileName.textContent='';
    clearSaveBtn.hidden=true;
  };
}
if(downloadSaveBtn){
  downloadSaveBtn.onclick=()=>{
    if(!latestSyncedSaveB64)return;
    const bin=atob(latestSyncedSaveB64);
    const bytes=new Uint8Array(bin.length);
    for(let i=0;i<bin.length;i++)bytes[i]=bin.charCodeAt(i);
    const a=document.createElement('a');
    a.href=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
    a.download=`class-${profile?.job||2}-s${profile?.slot||1}.sv4`;
    a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  };
}
function state(c,peer){
  c.onmessage=e=>{
    if(peer!==pc)return;
    const data=JSON.parse(e.data);
    if(data&&!Array.isArray(data)){
      if(data.chat)appendChat(...data.chat);
      else if(data.room)renderRoom(data.room);
      else if(typeof data.save==='string'){
        latestSyncedSaveB64=data.save;
        if(downloadSaveBtn)downloadSaveBtn.hidden=false;
      }
      else if(data.pong!==undefined){
        const rtt=Math.round(performance.now()-Number(data.pong));
        if(rtt>=0&&rtt<10000){lastRtt=rtt;refreshMeter();}
      }
      return;
    }
    const [id,enabled,ack,seat,phase,notice]=data;
    mySeatNum=seat;
    buildPhase(phase);
    label(el('seat'),'EX3 · P'+seat);
    if(el('hudSeat'))label(el('hudSeat'),'P'+seat);
    label(el('save'),notice);
    if(notice==='Saved on Mac'&&!profile.confirmed){profile.confirmed=true;save(savedKey(),profile.name);}
    if(id!==epoch||!enabled){stop();epoch=id;}
    if(enabled&&input?.readyState==='open'&&focused()){
      binding??=bindKeyboard(input,id,()=>{},window,keyBinds,m=>send(m));
      binding.ack(id,ack);show('Playing');
    }else show(focused()?'Waiting · '+phase:'Click here to resume');
  };
}
let _wsCodec=null;
async function preferredWsCodec(){
  if(_wsCodec)return _wsCodec;
  if(window.VideoDecoder&&typeof VideoDecoder.isConfigSupported==='function'){
    try{
      const r=await VideoDecoder.isConfigSupported({codec:'avc1.42E02A',optimizeForLatency:true});
      if(r?.supported){_wsCodec='h264';return _wsCodec;}
    }catch{}
  }
  _wsCodec='vp8';
  return _wsCodec;
}
async function connect(){
  const id=++sequence;
  const tryWebRtc=!online||!forceWs;
  const wsCodec=await preferredWsCodec();
  if(id!==sequence)return;
  timeout=setTimeout(()=>{
    if(id!==sequence)return;
    if(online&&tryWebRtc){forceWs=true;teardown();show('Switching to relay…');connect();return;}
    recover(id);
  },online?(tryWebRtc?7000:40000):16000);
  try{
    const offer=await (await post('/offer',JSON.stringify({...profile,resume:session,transport:tryWebRtc?'webrtc':'ws',codec:wsCodec}))).json();
    if(id!==sequence)return;
    delete profile.save_b64;
    uploadedSaveB64=null;
    if(saveFileInput)saveFileInput.value='';
    if(saveFileName)saveFileName.textContent='';
    if(clearSaveBtn)clearSaveBtn.hidden=true;
    session=offer.session;
    if(online)save('profile',owner);
    save('slot',String(profile.slot));save('job',String(profile.job));save('name',profile.name);
    if(offer.ticket){
      if(!window.VideoDecoder)throw Error('Use current desktop Chrome with the HTTPS link');
      audio??=new AudioContext({latencyHint:'interactive'});
      audio.resume().then(()=>{audioBlocked=(audio.state!=='running');syncAudioUi();}).catch(()=>{audioBlocked=true;syncAudioUi();});
      transportMode='Relay';
      const peer=pc=input=control=remote(offer.ticket,audio,()=>muted,()=>{
        if(id!==sequence)return;
        clearTimeout(timeout);attempt=0;layout(true);focus();
        if(wantSd)send('qual:sd');
        syncAudioUi();
      },()=>recover(id),()=>smoothBuf,wsCodec);
      state(peer,peer);
      return;
    }
    transportMode='UDP';
    const peer=pc=new RTCPeerConnection({
      iceServers:offer.ice||[],
      iceTransportPolicy:offer.iceTransportPolicy||'all',
    });
    const vStream=video.srcObject=new MediaStream();
    video.muted=true;
    syncAudioUi();
    peer.ontrack=e=>{
      if(peer!==pc)return;
      if('playoutDelayHint' in e.receiver){
        try{e.receiver.playoutDelayHint=0;}catch{}
      }
      if('jitterBufferTarget' in e.receiver){
        try{e.receiver.jitterBufferTarget=0;}catch{}
      }
      if(e.track.kind==='video'){
        vStream.addTrack(e.track);
        video.muted=true;
        video.play().catch(()=>{});
      }else if(e.track.kind==='audio'){
        if(audioEl){
          audioEl.srcObject=new MediaStream([e.track]);
          audioEl.muted=muted||userMuted;
          audioEl.volume=1;
          if(!muted&&!userMuted){
            audioEl.play().then(()=>{audioBlocked=false;syncAudioUi();}).catch(()=>{
              if(pc!==peer)return;
              audioBlocked=true;syncAudioUi();
            });
          }
        }
      }
    };
    peer.onconnectionstatechange=()=>{
      if(pc!==peer)return;
      clearTimeout(disconnect);
      if(['closed','failed'].includes(peer.connectionState)){
        if(online&&!forceWs&&attempt===0){forceWs=true;teardown();show('Switching to relay…');connect();return;}
        return recover(id);
      }
      if(peer.connectionState==='disconnected'){
        stop();send('blur');show('Restoring connection…');
        disconnect=setTimeout(()=>recover(id),2000);
      }
      if(peer.connectionState==='connected'){
        clearTimeout(timeout);attempt=0;layout(true);if(!binding)show('Waiting for host');focus();
        if(wantSd)send('qual:sd');
      }
    };
    peer.ondatachannel=({channel:c})=>{
      if(peer!==pc)return;
      if(c.label==='input')input=c;
      else if(c.label==='control'){control=c;state(c,peer);}
      c.onclose=()=>recover(id);
      c.onopen=()=>{if(peer===pc)focus();};
      if(c.readyState==='open')focus();
    };
    await peer.setRemoteDescription({type:'offer',sdp:offer.sdp});
    await peer.setLocalDescription(await peer.createAnswer());
    if(peer.iceGatheringState!=='complete')await Promise.race([
      new Promise(resolve=>{peer.onicegatheringstatechange=()=>{if(peer.iceGatheringState==='complete')resolve();};}),
      new Promise(resolve=>setTimeout(resolve,2500))
    ]);
    if(id===sequence)await post('/answer',peer.localDescription.sdp,session);
  }catch(e){
    if(id!==sequence)return;
    if(attempt&&!e.status)return recover(id);
    finish(e.message);el('secret').focus();
  }
}
join.onclick=async()=>{
  if(switchingChar){
    const nextProf=selection();
    if(uploadedSaveB64)nextProf.save_b64=uploadedSaveB64;
    if(!/^[A-Za-z0-9]{1,7}$/.test(nextProf.name))return show('Use 1–7 letters or digits');
    join.disabled=true;
    try{
      await post('/switch',JSON.stringify(nextProf),session);
      profile=nextProf;uploadedSaveB64=null;
      if(saveFileInput)saveFileInput.value='';
      if(saveFileName)saveFileName.textContent='';
      if(clearSaveBtn)clearSaveBtn.hidden=true;
      save('slot',String(profile.slot));save('job',String(profile.job));save('name',profile.name);
      switchingChar=false;el('setup').classList.remove('overlay');el('setup').hidden=true;
      el('actions').append(join);join.textContent='Leave';
      if(lastRoomState)renderRoom(lastRoomState);
    }catch(e){show(e.message);}
    join.disabled=false;
    return;
  }
  if(el('setup').hidden)return finish('Left room');
  const pasted=el('secret').value.trim();
  if(pasted){
    const room=pasted.match(/[?&]room=([A-Za-z0-9_-]{24})/);
    token=room?room[1]:pasted.split('#').pop().replace(/\s/g,'');
  }
  if(!/^(?:[0-9]{6}|[a-zA-Z0-9_-]{24})$/.test(token))return show(online?'Paste the full invitation, including ?room=':'Enter all six digits');
  if(online){
    const key=el('profileKey').value.trim();
    if(!/^[a-f0-9]{48}$/.test(key))return show('Check the private character key');
    owner=key;
  }
  profile=selection();
  if(uploadedSaveB64)profile.save_b64=uploadedSaveB64;
  if(panel==='confirm')profile.build=draft;
  else if(panel!=='party')return;
  if(!/^[A-Za-z0-9]{1,7}$/.test(profile.name))return show('Use 1–7 letters or digits');
  try{audio??=new AudioContext({latencyHint:'interactive'});audio.resume().catch(()=>{});}catch{}
  if(audioEl){audioEl.muted=false;audioEl.volume=1;}
  el('secret').value='';join.disabled=true;show('Joining…');connect();
};
sound.onclick=async()=>{
  const wantUnmute=muted||audioBlocked;
  muted=!wantUnmute;
  userMuted=muted;
  if(audio){
    if(!muted){
      try{await audio.resume();audioBlocked=(audio.state!=='running');}catch{audioBlocked=true;}
    }else audioBlocked=false;
  }
  if(audioEl&&audioEl.srcObject){
    audioEl.muted=muted;audioEl.volume=1;
    if(!muted){
      try{await audioEl.play();audioBlocked=false;}catch{audioBlocked=true;muted=true;}
    }else audioBlocked=false;
  }
  syncAudioUi();
};
for(const id of ['name','secret'])el(id).addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!pc){if(id==='name')navigate('KeyZ');else join.click();}
});
setInterval(()=>{
  if(pc&&control?.readyState==='open')send('ping:'+performance.now().toFixed(1));
  if(pc?.frames!==undefined){
    const now=performance.now(),frames=pc.frames;
    if(previous){lastFps=Math.round((frames-previous.frames)*1000/(now-previous.now))+' fps';refreshMeter();}
    previous={now,frames};return;
  }
  if(!pc||!video.videoWidth||!video.getVideoPlaybackQuality)return;
  const q=video.getVideoPlaybackQuality(),now=performance.now(),frames=q.totalVideoFrames-q.droppedVideoFrames;
  if(previous&&frames>=previous.frames){lastFps=Math.round((frames-previous.frames)*1000/(now-previous.now))+' fps';refreshMeter();}
  previous={now,frames};
  if(typeof pc.getStats==='function'){
    const cur=pc;
    cur.getStats().then(stats=>{
      if(cur!==pc)return;
      for(const s of stats.values()){
        if(s.type==='inbound-rtp'&&s.kind==='video'&&typeof s.jitterBufferDelay==='number'&&typeof s.jitterBufferEmittedCount==='number'){
          if(prevRtcStats&&s.jitterBufferEmittedCount>prevRtcStats.jbc){
            const ms=Math.round(((s.jitterBufferDelay-prevRtcStats.jbd)/(s.jitterBufferEmittedCount-prevRtcStats.jbc))*1000);
            if(ms>=0&&ms<5000){lastBufMs=ms;refreshMeter();}
          }
          prevRtcStats={jbd:s.jitterBufferDelay,jbc:s.jitterBufferEmittedCount};
          break;
        }
      }
    }).catch(()=>{});
  }
},2000);

// Native EX3 scenes come from this host. No save files leave the Mac.
let panel='party',beforeGuide='status',draft,stat=0,sid=0,order=[],roots=[],canBind=[];
let revision=0,rendering=false,existing=false,paintTimer=0,syncedRev=0;
const card=el('card'),slot=el('slot'),draftBar=el('draftBar');
const STAT_NAMES=['STR','AGI','VIT','INT','DEX','LUK'];
function statCost(v){return 2+Math.floor(v/10);}
function pointsLeft(){
  let left=100;
  for(const v of draft.stats)for(let i=1;i<v;i++)left-=statCost(i);
  return left;
}
function renderDraftBar(){
  if(panel!=='status'&&panel!=='skills'&&panel!=='confirm'){draftBar.hidden=true;return;}
  draftBar.hidden=false;
  const syncing=(rendering||paintTimer||syncedRev!==revision)?' <span class="sync">· syncing preview…</span>':'';
  if(panel==='status'){
    const chips=STAT_NAMES.map((n,i)=>`<span class="st${i===stat?' sel':''}" data-stat="${i}">${n} ${draft.stats[i]}</span>`).join('');
    draftBar.innerHTML=chips+`<span class="pts">${pointsLeft()} pts left</span>`+syncing;
  }else if(panel==='skills'){
    const left=Math.max(0,2-draft.skills.length);
    const cur=draft.skills.filter(s=>s===sid).length;
    draftBar.innerHTML=`<span>Skill slot ${Math.max(1,order.indexOf(sid)+1)}/${order.length||'?'} (Lv ${cur})</span><span class="pts">${left} skill pts left</span>`+syncing;
  }else{
    const s=selection();
    draftBar.textContent='';
    const sp=document.createElement('span');
    const st=document.createElement('strong');
    st.textContent=s.name||'Guest';
    sp.append(st,` · ${shortClassName(s.job)} · Slot ${s.slot}`);
    const pt=document.createElement('span');
    pt.className='pts';pt.textContent='Ready';
    draftBar.append(sp,pt);
    if(rendering||paintTimer||syncedRev!==revision){
      const sy=document.createElement('span');
      sy.className='sync';sy.textContent='· syncing preview…';
      draftBar.append(sy);
    }
  }
}
draftBar.onclick=e=>{
  const i=e.target.dataset?.stat;
  if(i!==undefined&&panel==='status'){stat=Number(i);redraw(true);}
};
const savedKey=()=> 'saved.'+el('job').value+(slot.value==='1'?'':'.'+slot.value);
function resetBuild(){
  draft={stats:[1,1,1,1,1,1],skills:[],keys:[0,0,0]};
  stat=sid=0;order=[];roots=[];canBind=[];existing=false;panel='party';
}
function credentials(){
  const raw=el('secret').value.trim();
  if(raw)token=raw.match(/[?&]room=([A-Za-z0-9_-]{24})/)?.[1]||raw.split('#').pop().replace(/\s/g,'');
  if(online)owner=el('profileKey').value.trim();
  return /^[a-f0-9]{48}$/.test(owner)&&/^(?:[0-9]{6}|[a-zA-Z0-9_-]{24})$/.test(token);
}
function selection(){
  return {owner,job:Number(el('job').value),slot:Number(slot.value),name:el('name').value.trim()};
}
function redraw(debounce=false){
  revision++;
  const party=panel==='party';
  el('fields').hidden=!party;
  if(el('localSaveRow'))el('localSaveRow').hidden=!party;
  el('resume').hidden=!party||!online;
  el('custom').hidden=!party||existing;
  el('controls').hidden=party;
  el('moves').hidden=!['status','skills','moves'].includes(panel);
  el('moves').textContent=panel==='moves'?'Close guide':'Move guide';
  el('next').hidden=['moves','confirm'].includes(panel);
  el('edit').hidden=!['status','skills'].includes(panel);
  el('raise5').hidden=el('lower5').hidden=panel!=='status';
  join.hidden=!party&&panel!=='confirm';
  join.textContent=existing?'Continue':party?'Quick join':'Create & join';
  el('hint').hidden=!party;
  if(!credentials()){card.hidden=true;draftBar.hidden=true;return;}
  clearTimeout(paintTimer);paintTimer=0;
  if(debounce&&(panel==='status'||panel==='skills')){
    paintTimer=setTimeout(()=>{paintTimer=0;if(!rendering&&!pc&&credentials())paintPanel();},85);
  }else if(!rendering){
    paintPanel();
  }
  renderDraftBar();
}
async function paintPanel(){
  rendering=true;
  const n=revision;
  try{
    const state={...selection(),build:draft,page:panel,stat,sid,step:beforeGuide==='status'?1:2};
    if(!/^[A-Za-z0-9]{1,7}$/.test(state.name))state.name='Guest';
    const result=await (await post('/select',JSON.stringify(state))).json();
    if(n!==revision||pc)return;
    order=result.order;roots=result.base;canBind=result.bindable;
    if(!sid)sid=order[0];
    if(panel==='party'){
      existing=result.exists;
      el('name').disabled=existing;
      if(existing)el('name').value=result.name;
      el('custom').hidden=existing;
      join.textContent=existing?'Continue':'Quick join';
    }
    syncedRev=n;
    card.src='data:image/png;base64,'+result.image;
    card.hidden=false;card.dataset.page=panel;card.dataset.job=state.job+'-'+state.slot;
    show(panel==='party'?'Choose a class and save slot':panel==='confirm'?'Review your character':'Use arrows, Z, X and V');
  }catch(e){if(n===revision){card.hidden=true;show(e.message);}}
  finally{rendering=false;renderDraftBar();if(n!==revision&&!paintTimer&&!pc&&credentials())paintPanel();}
}
function changeField(){
  resetBuild();pick();redraw();
}
function navigate(key){
  if(panel==='moves'){
    if(key==='KeyV'||key==='KeyX')panel=beforeGuide;
  }else if(panel==='party'){
    if(key==='KeyZ'){
      if(existing)return join.click();
      if(!credentials())return show('Enter your room link or code first');
      if(!order.length)return show('Wait for the character card to load');
      if(!/^[A-Za-z0-9]{1,7}$/.test(selection().name))return show('Use 1–7 letters or digits');
      panel='status';
    }else{
      const nJobs=el('job').options.length||14;
      if(key==='ArrowRight'||key==='ArrowLeft')el('job').selectedIndex=(el('job').selectedIndex+(key==='ArrowRight'?1:nJobs-1))%nJobs;
      if(key==='ArrowDown'||key==='ArrowUp')slot.selectedIndex=(slot.selectedIndex+(key==='ArrowDown'?1:2))%3;
      return changeField();
    }
  }else if(panel==='confirm'){
    if(key==='KeyZ')return join.click();
    if(key==='KeyX')panel='skills';
  }else if(key==='KeyV'){
    beforeGuide=panel;panel='moves';
  }else if(panel==='status'){
    if(key==='KeyX')panel='party';
    if(key==='KeyZ')panel='skills';
    if(key==='ArrowRight'||key==='ArrowLeft')stat=(stat+(key==='ArrowRight'?1:5))%6;
    if(key==='ArrowDown'&&draft.stats[stat]>1)draft.stats[stat]--;
    if(key==='ArrowUp'){
      const cost=v=>2+Math.floor(v/10);
      let left=100;
      for(const v of draft.stats)for(let i=1;i<v;i++)left-=cost(i);
      if(left>=cost(draft.stats[stat]))draft.stats[stat]++;
      else return show('Not enough status points');
    }
  }else{
    if(key==='KeyX')panel='status';
    if(key==='KeyZ')panel='confirm';
    if(order.length){
      if(key==='ArrowRight'||key==='ArrowLeft')sid=order[(order.indexOf(sid)+(key==='ArrowRight'?1:-1)+order.length)%order.length];
      if(key==='ArrowUp'){
        if(!roots.includes(sid))return show('Raise the prerequisite skills first');
        if(draft.skills.length>=2)return show('No skill points left');
        draft.skills.push(sid);
      }
      if(key==='ArrowDown'&&draft.skills.includes(sid)){
        draft.skills.splice(draft.skills.indexOf(sid),1);
        if(!draft.skills.includes(sid))draft.keys=draft.keys.map(s=>s===sid?0:s);
      }
      if(['KeyS','KeyD','KeyF'].includes(key)){
        if(!draft.skills.includes(sid)||!canBind.includes(sid))return show('Learn an active skill first');
        const k='SDF'.indexOf(key[3]),off=draft.keys[k]===sid;
        draft.keys=draft.keys.map(s=>s===sid?0:s);
        if(!off)draft.keys[k]=sid;
      }
    }
  }
  const samePanel=(panel==='status'||panel==='skills')&&['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','KeyS','KeyD','KeyF'].includes(key);
  redraw(samePanel);
}
el('raise5').onclick=()=>{for(let i=0;i<5;i++)navigate('ArrowUp');};
el('lower5').onclick=()=>{for(let i=0;i<5;i++)navigate('ArrowDown');};
// Stage-break controls are private to the authenticated seat. The Mac owns
// the draft, point costs, dependencies and save codec.
const buildDialog=el('buildDialog'), buildButton=el('checkStatus');
const buildBits={ArrowRight:1,ArrowLeft:2,ArrowUp:4,ArrowDown:8,KeyZ:16,KeyX:32,KeyV:128,KeyS:512,KeyD:1024,KeyF:2048,Escape:65536};
let buildEdit=null;
function endBuild(message){
  clearTimeout(buildEdit?.warning);clearTimeout(buildEdit?.expiry);clearTimeout(buildEdit?.timer);
  buildEdit=null;
  buildDialog.close();
  el('buildImage').removeAttribute('src');
  if(message)show(message);
}
function buildPhase(phase){
  buildButton.hidden=!['Lobby','Tavern','Stage map','Arena list'].includes(phase);
  if(buildButton.hidden&&buildEdit)endBuild();
}
async function updateBuild(edit){
  if(edit.busy)return;
  edit.busy=true;
  try{
    do{
      const keys=edit.keys.splice(0,32);
      const result=await (await post('/build',JSON.stringify({keys,revision:edit.revision}),session)).json();
      if(edit!==buildEdit)return;
      if(result.action){
        if(result.action==='save')save(savedKey(),profile.name);
        return endBuild(result.action==='save'?'Build saved on Mac':'Changes discarded');
      }
      edit.revision=result.revision;
      clearTimeout(edit.warning);clearTimeout(edit.expiry);
      edit.warning=setTimeout(()=>{
        if(edit===buildEdit)el('buildInfo').textContent='30 seconds left · Change a selection to keep editing';
      },90000);
      edit.expiry=setTimeout(()=>{
        if(edit===buildEdit&&!edit.busy)endBuild('Draft expired after 2 minutes of inactivity');
      },120000);
      el('buildImage').src='data:image/png;base64,'+result.image;
      buildDialog.dataset.page=result.page;
      el('buildInfo').textContent=result.points+' status pts · '+result.skills+' skill pts left · Save or discard to let the host start';
      el('buildNext').textContent=({status:'Skills',skills:'Review',confirm:'Save build'})[result.page]||'';
      el('buildNext').hidden=result.page==='moves';
      el('buildAdjust').hidden=!['status','skills'].includes(result.page);
      el('buildMoves').hidden=result.page==='confirm';
      el('buildMoves').textContent=result.page==='moves'?'Close guide':'Moves';
      el('buildBack').textContent=result.page==='status'?'Discard':'Back';
    }while(edit.keys.length);
  }catch(error){
    if(edit===buildEdit)endBuild(error.message);
  }finally{edit.busy=false;}
}
function buildKey(code){
  if(!buildEdit||!buildBits[code]||buildEdit.keys.length>=32)return;
  if(code==='Escape')buildEdit.keys.length=0;
  buildEdit.keys.push(buildBits[code]);
  clearTimeout(buildEdit.timer);buildEdit.timer=0;
  const urgent=code==='Escape'||code==='KeyZ'||code==='KeyX'||code==='KeyV';
  if(urgent){
    updateBuild(buildEdit);
  }else{
    if(!buildEdit.busy)el('buildInfo').textContent=`Updating (${buildEdit.keys.length})…`;
    buildEdit.timer=setTimeout(()=>{if(buildEdit){buildEdit.timer=0;updateBuild(buildEdit);}},75);
  }
}
buildButton.onclick=()=>{
  if(buildEdit||buildButton.hidden)return;
  stop();
  buildEdit={keys:[]};
  el('buildInfo').textContent='Loading your build…';
  delete buildDialog.dataset.page;
  buildDialog.showModal();
  updateBuild(buildEdit);
};
buildDialog.oncancel=e=>{e.preventDefault();buildKey('Escape');};
buildDialog.onclick=e=>buildKey(e.target.dataset.build);
window.addEventListener('keydown',e=>{
  if(keysDialog.open){
    if(rebindingBit!==null&&e.code!=='Escape'){
      e.preventDefault();
      const next={...keyBinds};
      for(const k of Object.keys(next))if(next[k]===rebindingBit||k===e.code)delete next[k];
      next[e.code]=rebindingBit;
      saveBinds(next);
    }
    return;
  }
  if(e.metaKey||e.ctrlKey||e.altKey)return;
  if(buildEdit){
    if(buildBits[e.code]){
      e.preventDefault();
      if(!e.repeat||e.code.startsWith('Arrow'))buildKey(e.code);
    }
    return;
  }
  if(switchingChar&&e.key==='Escape'){
    e.preventDefault();switchingChar=false;el('setup').classList.remove('overlay');el('setup').hidden=true;
    el('actions').append(join);join.textContent='Leave';if(lastRoomState)renderRoom(lastRoomState);return;
  }
  if(pc&&!switchingChar){
    if(chatting())return;
    if(!e.repeat&&(e.code==='KeyT'||e.code==='Enter')){e.preventDefault();chatInput.focus();return;}
    if(binding&&!e.repeat&&!keyBinds[e.code]&&['KeyS','KeyD','KeyF'].includes(e.code))send('key'+e.code[3]);
    return;
  }
  if(join.disabled||['INPUT','SELECT','TEXTAREA'].includes(e.target.tagName))return;
  if(!['ArrowRight','ArrowLeft','ArrowUp','ArrowDown','KeyS','KeyD','KeyF','KeyZ','KeyX','KeyV'].includes(e.code))return;
  e.preventDefault();
  if(!e.repeat||e.code.startsWith('Arrow'))navigate(e.code);
});
card.onclick=e=>{
  if(panel!=='party')return;
  const r=card.getBoundingClientRect(),x=(e.clientX-r.left)*640/r.width,y=(e.clientY-r.top)*480/r.height;
  if(y>=173&&y<373&&x>=8&&x<638){
    const cols=el('job').options.length>12?7:6, step=cols===7?90:104, ox=cols===7?8:9;
    const idx=Math.floor((x-ox)/step)+cols*Math.floor((y-173)/100);
    if(idx>=0&&idx<el('job').options.length)el('job').selectedIndex=idx;
  }
  else if(y>=378&&y<442&&x>=9&&x<633)slot.selectedIndex=Math.floor((x-9)/208);
  else return;
  changeField();
};
el('custom').onclick=()=>navigate('KeyZ');
el('controls').onclick=e=>{if(e.target.dataset.key)navigate(e.target.dataset.key);};
slot.onchange=el('job').onchange=changeField;
el('secret').addEventListener('input',changeField);
el('profileKey').addEventListener('input',changeField);
slot.value=read('slot')||'1';
resetBuild();pick();redraw();
