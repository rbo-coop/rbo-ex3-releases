"""Isolated creation regression. Run each variant in a new EX3 instance."""
import os,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
os.chdir(root)
src=root/'outputs/Native Source'
sys.path.insert(0,str(src))
for key in list(os.environ):
    if key.startswith('EX3_'): del os.environ[key]
os.environ.update(EX3_LIVE='play',EX3_TEST_MUTE='1',EX3_MANUAL_TEST='1')
job=int(sys.argv[1])
assert 2<=job<=13
path=src/'ex3host.py'
adapter=(root/'online/host.py').read_text()
exec(adapter[adapter.index('code=path.read_text()'):adapter.index('scope=dict(')])
class Window:
    def caption(self,msg):
        self.title=msg
        self.i=0
    def pollKeys(self):
        self.i+=1
        if self.title.startswith(b'Choose class'):
            return self.i%2 if self.i<=2*(job-2) else 16
        return 16
    def __getattr__(self,name):
        return lambda *args: 1
start=code.index('  window=c.CDLL(')
end=code.index('  def menu_music',start)
code=code[:start]+'  window=Window()\n'+code[end:]
start=code.index('  while field(0x44)[0]<8:')
code=code[:start]+'''  assert read(0x25109c8)[0]==job
  def advance(key=0,frames=12):
   for i in range(frames):
    step(key if not i else 0)
    if read(0x22e84ec+0x974)[0]:call(0x43bfc0)
   render(True)
  advance(0,75)
  call(0x407c10,player+0x14c,next(iter(cells.values())))
  call(0x4753b0,0,0,player+0x160)
  call(0x40a0d0,player)
  advance(0,80)
  def points(off):return read(0x25109c8+off)[0]
  assert field(0x44)[0]==5 and points(0x38)==100
  for row in range(6):
   assert field(0x178)[0]==row
   old=points(0x38)
   for key,delta in ((1,1),(2,0),(1,1)):
    advance(key)
    assert field(0x17c+4*row)[0]==delta and points(0x38)==old-2*delta
   advance(8)
  for _ in range(5):advance(4)
  assert field(0x178)[0]==0
  for i in range(60):
   if not points(0x38):break
   before=points(0x38)
   row=field(0x178)[0]
   advance(1,6)
   if before==points(0x38):break
   assert points(0x38)<before
   if row==5:
    for _ in range(5):advance(4,6)
   else:advance(8,6)
  final=tuple(1+x for x in field(0x17c,6))
  print('stats',final,points(0x38))
  assert points(0x38)<=2
  before=points(0x38)
  advance(1)
  assert before==points(0x38)

  advance(16,85)
  assert field(0x44)[0]==6 and points(0x504)==2
  def skill(key,expected):
   sid=field(0x1b0)[0]
   level=field(0x1c0+4*sid)[0]
   pts=points(0x504)
   advance(key)
   assert points(0x504)==pts-expected and field(0x1c0+4*sid)[0]==level+expected,(sid,level,field(0x1c0+4*sid)[0],pts,points(0x504))
   assert read(0x251fcd0)[0]
  rows=[]
  for _ in range(32):
   sid=field(0x1b0)[0]
   if sid in rows:break
   print('checking',sid,field(0x1ac)[0], 'level/max',field(0x1c0+4*sid)[0],field(0xb20+4*sid)[0])
   rows.append(sid)
   assert field(0x1b4)[0]==len(rows)-1
   capacity=field(0xb20+4*sid)[0]-field(0x1c0+4*sid)[0]
   assert capacity>=0
   for repeat in range(3):
    for i in range(min(2,capacity)):skill(1,1)
    skill(1,0)
    for i in range(min(2,capacity)):skill(2,-1)
    assert points(0x504)==2
   advance(8)
  assert rows and len(rows)<32
  for _ in range(len(rows)):
   if field(0x1b0)[0]==rows[0]:break
   advance(4)
  assert field(0x1b0)[0]==rows[0]
  skill(1,1)
  advance(8)
  skill(1,1)
  skill(1,0)
  advance(16,85)
  assert field(0x44)[0]==7
  advance(16,2)
  assert field(0x44)[0]==8 and read(0xadff5c)[0]
  assert read(0x25109c8+0x20,6)==final and points(0x504)==0
  from online.tests.records import verify
  verify(globals(),job)
  print('PASS',job,'stats',read(0x25109c8+0x20,6),'rows',rows,'points left',points(0x38),points(0x504))
'''
exec(compile(code,str(path),'exec'),dict(__file__=str(path),__name__='__main__',Window=Window,job=job,lan=Window()))
