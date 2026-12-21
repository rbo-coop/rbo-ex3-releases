"""From the project root run PYTHONPATH=work/cpu /opt/homebrew/bin/python3 -P -u "outputs/Native Source/test-rider.py".
Drive the area test to enemy 181. HP assistance ends on arrival. Use
the production renderer, two updates per swap, muted audio and no saves.
GROUP is reported on the frame after enemy HP decreased. Cost columns
end with wall time between present calls in ms. Ignore window startup.
"""
from pathlib import Path
import os,sys
source=Path('outputs/Native Source')
sys.path.insert(0,str(source.resolve()))
__file__=str(source/'ex3host.py')
os.environ.update(EX3_AREA='1',EX3_NEXT='1',EX3_LIVE='test',EX3_TEST_MUTE='1')
s=Path(__file__).read_text().replace("if os.getenv('EX3_LIVE')=='play':\n for pc","if True:\n for pc")
s=s.replace('    for n in range(limit):','''    assert job==2
    print('Swordsman',job)
    window=c.CDLL(str(work/'ex3window.dylib'))
    window.present.argtypes=[c.c_void_p]
    fight=False
    health={};captures={}
    maxhit=0;multi=0
    for n in range(65000):''')
a=s.index('      if abs(delta)<115 and n%36')
b=s.index('    if testing_live:\n     assert n',a)
s=s[:a]+'''      if n>500 and not fight:
       hp=read(actor+0x814)[0]+24
       if 0<read(hp)[0]<750:put(hp,1000)
      if n%3000==0:print("approach",n,encountered)
      if abs(delta)<115 and n%36 in (3,14):key|=16 if n>33000 else 32
      if not fight and 181 in encountered and len(dx)>=6:
       fight=True
       window.openWindow()
       print("music",cues.get((True,5,1)))
       data=archive_bytes(cues[True,5,1])[0]
       window.playCue(-1,data,len(data),1)
       window.caption(b"Swordsman | Rider timing test")
       print("RIDER",n,read(actor+52),x,len(dx))
       start=deadline=prev=time.perf_counter()
      if not fight:
       result=update_battle(key)
       if audio_pending:audio_pending=False;call(0x467130)
       if n%600==0:buf,count=battle_frame()
       continue
      if shown%30==0:print("population",shown,len(dx))
      t=time.perf_counter()
      if window.pollKeys()<0:raise SystemExit
      key=1 if delta>=0 else 2
      if abs(delta)<175 and shown%15 in (0,6):key|=32 if shown%45==0 else 16
      t0=time.perf_counter()
      for _ in range(2):
       if update_battle(key)!=1:raise RuntimeError("battle ended early")
      if audio_pending:audio_pending=False;call(0x467130)
      t1=time.perf_counter()
      submit_passes()
      t2=time.perf_counter()
      scale=window.battleScale()
      buf,count=draw_queue(scale=scale)
      t3=time.perf_counter()
      if shown==30:
       start=deadline=t
       completed=window.framesCompleted();missed=window.framesMissed()
      window.presentSized(buf,scale)
      t4=time.perf_counter()
      print("cost",shown,len(dx),x,read(actor+96)[0]&255,read(0x4b7e48)[0],*[round(1000*(b-a),3) for a,b in [(t,t0),(t0,t1),(t1,t2),(t2,t3),(t3,t4),(t,t4),(prev,t4)]])
      prev=t4
      if shown in (100,400,800):captures[shown]=buf.raw
      if hits>=2:
       multi+=1
       print("GROUP",shown,hits,round(1000*(t4-t),2))
       if hits>maxhit:
        maxhit=hits;captures["group"]=buf.raw
      shown+=1
      if shown==2100:
       print("Metal GPU completions",window.framesCompleted()-completed,"missed",window.framesMissed()-missed)
       print("FPS",(shown-30)/(t4-start),"multi",multi,"maxhit",maxhit)
       for k,data in captures.items():png(data,work/f"hd{k}.png")
       raise SystemExit
      deadline=max(deadline+1/60,t4-.1)
      time.sleep(max(0,deadline-time.perf_counter()))
    raise SystemExit(1)
'''+s[b:]

s=s.replace("      while enemy:", """      hits=0
      while enemy:
       if fight and read(enemy+52)[0]==25:
        hpnow=read(read(enemy+0x814)[0]+24)[0]
        if hpnow<health.get(enemy,0):hits+=1
        health[enemy]=hpnow""")
exec(compile(s,__file__,'exec'))
