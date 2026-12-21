"""Exercise our actual AppKit window with deterministic game input, without controlling other apps."""
import ctypes as c,os,runpy
from pathlib import Path
os.environ['EX3_LIVE']='play'
os.environ["EX3_TEST_MUTE"]="1"
real=c.CDLL
class TestWindow:
 def __init__(self,lib):
  self.returning=bool(os.getenv("EX3_SECOND"))
  self.nameEntry=lib.nameEntry;self.typingName=lib.typingName
  self.typed=list(b"ViX\x08t42\r")
  self.pageFrames=0
  self.lib=lib;self.round=0
  self.playCue=lib.playCue;self.stopCue=lib.stopCue;self.followCue=lib.followCue
  self.present=lib.present
  self.presentSized=lib.presentSized;self.battleScale=lib.battleScale
  self.cueFadeBind=lib.cueFadeBind;self.cueFadeSet=lib.cueFadeSet;self.cueFadeArm=lib.cueFadeArm
  self.openWindow=lib.openWindow
 def guestPad(self,slot):
  if 335<self.i<385:return 1 if slot==1 else 2
  return (16 if slot==1 else 32) if self.i==396 else 0
 def nextNameKey(self):
  return self.typed.pop(0) if self.typed else 0
 def testClear(self,n,call,read,decoded):
  if os.getenv("EX3_PARTY_TEST") and n in (310,390,405):
   actors=read(0xadff5c,3)
   assert all(actors) and len(set(actors))==3
   coords=[read(a+152)[0] for a in actors]
   moves=[read(a+96)[0]&255 for a in actors]
   print("party",n,coords,moves)
   if n==310:self.spawn=coords
   if n==390:assert coords[1]>self.spawn[1] and coords[2]<self.spawn[2]
   if n==405:
    assert moves[1:]==[1,2]
    print("PASS: EX3 guest movement and independent attacks")
    os.environ["PARTY_PASS"]="1"
  if os.getenv("EX3_SAVE_TEST") and n==220:
   if not os.getenv("EX3_SECOND"):
    call(0x456900,0,250)
    call(0x456950,0,130)
    call(0x456360,0,decoded+32)
    os.environ["EX3_SECOND"]="1"
   else:
    assert read(0x2510ed0,2)==(250,130)
    assert read(0x25109e8,6)==(2,)*6
    actor=read(0xadff5c)[0]
    assert read(read(actor+0x818)[0]+0x3c,6)==(2,)*6
    print("PASS: XP and actor stats restored in battle")
    os.environ["EX3_VERIFIED"]="1"

  if os.getenv('EX3_TAVERN_TEST') and self.round==1:return n==350
  if self.round!=1 or not os.getenv("EX3_CHAIN"):return False
  if self.lib.cuePlaying(-2):
   assert self.lib.cuePlaying(-1)
   if not getattr(self,"birds",False):print("PASS: concurrent music and ambient playback");self.birds=True
  return n==2700
 def caption(self,text):
  if text.startswith(b"RBO EX3"):self.round+=1;os.environ['TEST_ROUND']=str(self.round)
  self.lib.caption(text)
  self.name=text;self.i=0
  if text.startswith(b"RBO EX3"):os.environ["EX3_TEST_REACHED_BATTLE"]="1"
  print('caption',text)
 def pollKeys(self):
  physical=self.lib.pollKeys()
  if os.getenv("EX3_PACING") and self.name.startswith(b"RBO EX3"):
   if physical<0:raise RuntimeError("test window closed")
   if physical&0x40000:self.unfocused=getattr(self,'unfocused',0)+1
  self.i+=1
  if self.name.startswith((b'Character ',b'Lobby ')):
   self.pageFrames+=1
   assert self.pageFrames<1500
   return 16 if self.pageFrames%60==0 else 0
  if self.name.startswith(b'Opening character'):return 0
  if self.name.startswith(b'EX3 '):return 16
  if self.name.startswith(b'Choose class'):
   if os.getenv('EX3_PACING'):return 1 if self.i in (1,4,7,10) else 0 if self.i<13 else 16
   if os.getenv('EX3_CHAIN') or os.getenv('EX3_SWORD'):return 16
   return 1 if self.i in (1,4,7) else 0 if self.i<10 else 16
  if self.name.startswith(b'Tavern'):return 16 if self.i%45==30 else 0
  if self.name.startswith(b'Choose stage'):
   if os.getenv("EX3_SAVE_TEST") and os.getenv("EX3_SECOND"):return 16 if self.i==90 else 0
   assert self.i<300
   if os.getenv('EX3_PARTY_TEST'):
    self.mapTicks=getattr(self,'mapTicks',0)+1
    return {3:1,100:0x80000,106:0x100000,135:16}.get(self.mapTicks,0)
   if os.getenv("EX3_RESUME_TEST"):return 1 if self.i in (4,95) else 16 if self.i==195 else 0
   if self.round:return 1 if self.i==4 else 16 if self.i==130 else 0
   return 1 if self.i==2 else 32 if self.i==100 else 16 if self.i==180 else 0
  if os.getenv('EX3_PACING'):
   n=self.i
   if n in (360,840,1320,1800):
    stats=[getattr(self.lib,f)() for f in ('framesCompleted','framesMissed','framesVisible','framesWithoutTimestamp','gapsOver25ms')]
    import time
    now=time.monotonic()
    if n>360:
     print('PACE gpu missed timestamped unstamped long',*[a-b for a,b in zip(stats,self.prior)],'fps',round(480/(now-self.intervalStart),2),'unfocused',getattr(self,'unfocused',0))
    self.unfocused=0
    self.intervalStart=now
    self.prior=stats
    if n==1800:return -1
    self.lib.selectDisplayMode({360:0,840:1,1320:2}[n])
   return (1|(16 if n%40<3 else 0)) if n>350 else 0
  if os.getenv("EX3_PARTY_TEST"):return 0 if self.i<450 else -1
  if os.getenv("EX3_RESUME_TEST"):return 1 if self.i<350 else -1
  if os.getenv("EX3_SAVE_TEST"):
   if getattr(self,"returning",False):return -1 if self.i>250 else 0
   if self.i>600:return -1
   return {320:256,380:16,400:8,420:16,440:2,460:16}.get(self.i,0)
  if self.round==2:return 1 if self.i<450 else -1
  if os.getenv("EX3_SWORD"):
   if self.i>810:return -1
   if self.i in (440,587):return 32
   if 351<=self.i<435:return 1
   if 555<=self.i<580:return 2
   return 0
  if os.getenv("EX3_CHAIN") and self.i<2750:return 1 if self.i>350 else 0
  if self.i>1080:return -1
  if self.i>650 and self.i%40==1:return 33
  return 1 if self.i>350 else 0
def openlib(path,*args,**kw):
 lib=real(path,*args,**kw)
 return TestWindow(lib) if str(path).endswith('ex3window.dylib') else lib
c.CDLL=openlib
try:runpy.run_path(str(Path(__file__).with_name('ex3host.py')),run_name='__main__')
except SystemExit as e:
 if e.code!=0:raise
 if os.getenv("EX3_PARTY_TEST"):assert os.getenv("PARTY_PASS")
 if os.getenv("EX3_SAVE_TEST"):assert os.getenv("EX3_VERIFIED")
 assert os.environ.get("EX3_TEST_REACHED_BATTLE")=="1"
 if os.getenv('EX3_CHAIN'):assert os.environ.get('TEST_ROUND')=='2'
 print('PASS: window smoke reached normal exit')
