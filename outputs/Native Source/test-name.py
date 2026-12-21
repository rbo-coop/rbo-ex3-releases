"""Exercise direct typing one edit per frame and capture name, stat and skill pages."""
from pathlib import Path
import os,sys
source=Path(__file__).resolve().parent
sys.path.insert(0,str(source))
__file__=str(source/'test-window.py')
os.environ.update(EX3_MANUAL_TEST="1")
s=Path(__file__).read_text()
s=s.replace('  return self.typed.pop(0) if self.typed else 0','''  self.canType=not getattr(self,"canType",False)
  return self.typed.pop(0) if self.canType and self.typed else 0''')
s=s.replace("   return 1 if self.i in (1,4,7) else 0 if self.i<10 else 16","   return 1 if self.i in (1,4,7,10,13) else 0 if self.i<16 else 16")
if os.getenv('TEST_ACOLYTE'):
 s=s.replace('(1,4,7,10,13) else 0 if self.i<16','(1,4,7,10,13,16,19,22) else 0 if self.i<25')
 s=s.replace('self.typed=list(b"ViX\\x08t42\\r")','self.typed=list(b"GeeHhh\\r")')
def run(path,**options):
 host=Path(path).read_text()
 host=host.replace('  window.present(render(True))\n manual=', '''  image=render(True)
  window.present(image)
  state=field(0x44)[0]
  if state==4 or (state in (5,6) and window.pageFrames%60==58):
   print('text',name_bytes(),state)
   png(image,work/f'clock-name-{state}-{len(window.typed)}.png')
   if state==6:
    assert unicodedata.normalize('NFKC',name_bytes().split(bytes(1),1)[0].decode('cp932'))==('GeeHhh' if os.getenv('TEST_ACOLYTE') else 'Vit42')
    assert read(0x2569a4c,2)==(96,12)
    print('PASS: name retained and glyph sheet initialized')
    raise SystemExit
 manual=''')
 exec(compile(host,str(path),'exec'),dict(__name__='__main__',__file__=str(path)))
import runpy
runpy.run_path=run
exec(compile(s.split('try:runpy.run_path')[0],__file__,'exec'))
run(source/'ex3host.py')
