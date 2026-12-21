"""Exercise live class cards with a disposable profile, stop before creation."""
import os,sys,time,cProfile,pstats
from pathlib import Path
os.environ.update(EX3_LIVE='play',EX3_TEST_MUTE='1')
__file__=str(Path(__file__).with_name('ex3host.py'))
s=Path(__file__).read_text().replace('  menu_key(render(),16)','  window.present(render())')
i=s.index('  def choose_class()')
s=s[:i]+'''  print('class ready',time.monotonic()-started)
  profile_speed=cProfile.Profile()
  profile_speed.enable()
  times=[]
  for k in range(90):
   t0=time.perf_counter()
   window.pollKeys()
   if k%15==0:
    tap(1)
    print('switch',read(0x25109c8)[0],time.perf_counter()-t0)
   call(0x43bfc0)
   shot=render(True)
   window.present(shot)
   if k==0:first_shot=shot
   times.append((time.perf_counter()-t0)*1000)
  profile_speed.disable()
  os.environ['EX3_LIVE']='test'
  png(first_shot,work/'class-fast.png')
  print('ms median p95 max',*[sorted(times)[j] for j in (45,85,89)])
  pstats.Stats(profile_speed).sort_stats("cumtime").print_stats(15)
  raise SystemExit
'''+s[i:]
if '--paced' in sys.argv:
 s=Path(__file__).read_text().replace('  menu_key(render(),16)','  window.present(render())')
 s=s.replace("  choose_class()\n  print('Chosen class'","""  times=[]
  base_window=window
  class ClassInput:
   def __getattr__(self,item):return getattr(base_window,item)
   def pollKeys(self):
    if base_window.pollKeys()<0:raise RuntimeError('window closed')
    n=len(times)
    if n>=240:return 16
    return (1 if n<120 else 2) if n%20<8 else 0
   def present(self,pixels):
    n=len(times)
    assert n<240 and read(0x25109c8)[0]==(3+n//20 if n<120 else 7-(n-120)//20)
    base_window.present(pixels)
    times.append(time.perf_counter())
  window=ClassInput()
  choose_class()
  intervals=sorted(1000*(b-a) for a,b in zip(times,times[1:]))
  print('PASS held arrows, both directions, confirm',len(times),'frames',239/(times[-1]-times[0]),'fps, p95 ms',intervals[227])
  raise SystemExit
  print('Chosen class'""")
started=time.monotonic()
exec(compile(s,__file__,'exec'))
