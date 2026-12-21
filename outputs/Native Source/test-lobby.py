"""Capture real EX3 creation pages without writing a save."""
import os,sys
from pathlib import Path
source=Path(__file__).resolve().parent
sys.path.insert(0,str(source))
__file__=str(source/'ex3host.py')
os.environ.update(EX3_LIVE='test',EX3_TEST_MUTE='1')
os.environ.setdefault('EX3_CLASS_NEXT','4')
s=Path(__file__).read_text()
a=s.index('  assert field(0x44)[0]==5 and name_bytes()')
b=s.index('  actor=read(0xadff5c)',a)
s=s[:a]+'''  for page in (5,6,7):
   assert field(0x44)[0]==page
   for i in range(80):
    step(0);call(0x43bfc0)
    image=render(True)
   print('state',read(0x48fb10,6),read(0x2569a4c,5),read(0x25699d0),name_bytes())
   print('page',page,'camera',read(0xadd7e0,3),read(0xadd800,3),'actors',hex(read(0xadff5c)[0]),hex(read(0x22e84ec)[0]))
   png(image,work/f'clock-menu{page}.png')
   pulse(16)
  raise SystemExit
'''+s[b:]
s=s.replace('  if not manual:prepare_graphics()',"""  if not manual:prepare_graphics()
  png(render(True),work/'clock-menu4.png')""")
exec(compile(s,__file__,'exec'))
