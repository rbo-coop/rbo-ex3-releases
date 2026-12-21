"""Exercise the original EX3 party host with only P2 routed through protocol v1."""
import os,sys,subprocess
from pathlib import Path
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root))
from online.protocol.pad import GuestPad
if os.environ.get("EX3_ONLINE_TEST")!="1":raise SystemExit("Set EX3_ONLINE_TEST=1")
for k in list(os.environ):
    if k.startswith('EX3_') and k!='EX3_ONLINE_TEST':del os.environ[k]
os.environ.update(EX3_SWORD='1',EX3_PARTY_TEST='1',EX3_TEST_MUTE='1')
trace=[bytes.fromhex(line) for line in subprocess.check_output(
    ['node',root/'online/tests/trace.mjs'],text=True).splitlines()]
src=root/'outputs/Native Source'
sys.path.insert(0,str(src))
runner=src/'test-window.py'
prefix,tail=runner.read_text().split('def openlib(path,*args,**kw):')
scope=dict(__file__=str(runner),__name__='__main__')
exec(compile(prefix,str(runner),'exec'),scope)
class Loopback(scope['TestWindow']):
    def __init__(self,lib):
        super().__init__(lib)
        self.pad=GuestPad(2)
        self.log=[]
    def guestPad(self,slot):
        if slot!=1:return super().guestPad(slot)
        n=self.i
        now=n*1000/60
        # A lost movement refresh, duplicate attack, reordered stale
        # packet and lost guard press recovered from the next snapshot.
        if n not in (337,420):
            self.pad.receive(trace[n-1],now)
        if n==396:assert not self.pad.receive(trace[n-1],now)
        if n==399:assert not self.pad.receive(trace[395],now)
        bits=self.pad.sample(now)
        self.log.append(bits)
        if n==449:
            assert self.log.count(16)==1 and self.log.count(64)==1
            assert self.log.count(1)==49
            print('PASS: JS packets to EX3 P2 with loss, duplicates and reordering')
            os.environ['LOOPBACK_PASS']='1'
        return bits
scope['TestWindow']=Loopback
exec(compile('def openlib(path,*args,**kw):'+tail,str(runner),'exec'),scope)
assert os.environ.get('LOOPBACK_PASS')=='1'
