"""Swordsman guard timing regression with real EX3 attacks, no save writes."""
from pathlib import Path
import os, sys
source = Path("outputs/Native Source")
sys.path.insert(0, str(source.resolve()))
__file__ = str(source / "ex3host.py")
os.environ.update(EX3_NEXT="1", EX3_LIVE="test", EX3_AREA="1", EX3_TEST_MUTE="1")
s = Path(__file__).read_text()
import re
mark = re.search(r"\n([ ]*)for n in range\(limit\):", s)
if not mark: raise SystemExit("battle loop not found")
indent = mark.group(1)
a = mark.start() + 1
tail = re.search(r"\n" + indent + r"if testing_live:\n" + indent + r" assert n", s[mark.end():])
if not tail: raise SystemExit("battle loop end not found")
b = mark.end() + tail.start() + 1
payload="""    assert job==2 and actor==read(0xadff5c)[0]
    for tick in range(750):assert update_battle(0)==1
    recovery={}
    for mode in ('hold','tap','expired','no-buffer'):
     for button,attack,late in ((16,1,46),(32,2,74)):
      states=[]
      for tick in range(150):
       guard=(14<=tick<118 if mode=='hold' else
              12<=tick<14 if mode=='expired' else late<=tick<late+2)
       key=button if tick<2 else 64 if guard else 0
       if mode=='no-buffer':guard_ticks[0]=0
       assert update_battle(key)==1
       states.append(read(actor+96)[0]&255)
      assert attack in states and states[-1]==0,(button,states)
      first=states.index(44) if 44 in states else None
      print('Guard',mode,button,first)
      if mode=='hold':recovery[button]=first
      elif mode=='tap':assert first and abs(first-recovery[button])<=2
      else:assert first is None
    print('PASS: late C taps guard at normal recovery, early taps expire')
    raise SystemExit
"""
exec(compile(s[:a]+payload+s[b:],__file__,'exec'))
