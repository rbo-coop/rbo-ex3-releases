"""Capture the same EX3 draw list at both resolutions without touching saves."""
from pathlib import Path
import os,sys
source=Path(__file__).resolve().parent
sys.path.insert(0,str(source))
__file__=str(source/'ex3host.py')
os.environ.update(EX3_LIVE='test',EX3_NEXT='1',EX3_AREA='1',EX3_TEST_MUTE='1')
s=Path(__file__).read_text()
i=s.index('    for n in range(limit):')
s=s[:i]+'''    for tick in range(1380):
     key=1 if 700<tick<990 else 16 if tick==1010 else 0
     assert update_battle(key)==1
     if tick%20==0: battle_frame()
     if tick in (820,1034,1220):
      submit_passes()
      for scale in (1,2):
       image,num=draw_queue(scale=scale)
       assert num and len(image)==640*480*4*scale*scale
       png(image.raw,work/f'compare-{tick}-{scale}.png')
    print("PASS: paired original and HD captures")
    raise SystemExit
'''+s[i:]
exec(compile(s,__file__,'exec'))
