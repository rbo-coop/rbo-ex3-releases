"""Render the live game's three initial lobby selections with disposable data."""
import os,sys
from pathlib import Path
src=Path('outputs/Native Source').resolve()
sys.path.insert(0,str(src))
path=src/'ex3host.py'
os.environ.update(EX3_LIVE='play',EX3_TEST_MUTE='1',EX3_SWORD='1')
runner=src/'test-window.py'
exec(compile(runner.read_text().split('def openlib(path,*args,**kw):')[0],str(runner),'exec'))
def load(p,*args,**kw):
    obj=real(p,*args,**kw)
    return TestWindow(obj) if str(p).endswith('ex3window.dylib') else obj
c.CDLL=load
s=path.read_text()
a=s.index('  for _ in range(20):assert frame()==1')
b=s.index(' def stage_image():',a)
s=s[:a]+'''  for row in range(3):
   if row:assert frame(8)==1
   for i in range(35):assert frame()==1
   png(render(True),work/'rider60'/f'clock-lobby-{row}.png')
  raise SystemExit
'''+s[b:]
exec(compile(s,str(path),'exec'),dict(__name__='__main__',__file__=str(path)))
