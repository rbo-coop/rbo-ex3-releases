"""Compare original P1 Swordsman recovery against v1 held snapshots."""
import os
from pathlib import Path
import subprocess
import sys
root = Path(__file__).resolve().parents[2]
os.chdir(root)
sys.path.insert(0, str(root))
from online.protocol.pad import GuestPad, HEADER
if os.getenv('EX3_ONLINE_TEST') != '1':
    raise SystemExit('Set EX3_ONLINE_TEST=1')
for k in list(os.environ):
    if k.startswith('EX3_') and k != 'EX3_ONLINE_TEST':
        del os.environ[k]
runner = Path('outputs/Native Source/test-guard.py')
if '--receiver' in sys.argv:
    source = runner.read_text()
    anchor = '       assert update_battle(key)==1'
    assert source.count(anchor) == 1
    source = source.replace(anchor, '''       if tick%2==0:
        if tick==0: receiver=GuestPad(1)
        now=tick*1000/120
        assert receiver.receive(HEADER.pack(1,0,key,1,tick//2+1,0),now)
        sampled=receiver.sample(now)
       assert sampled==key
       assert update_battle(sampled)==1''')
    exec(compile(source,str(runner),'exec'),globals())
else:
    def results(args):
        out = subprocess.check_output([sys.executable,*args],text=True)
        rows = [line for line in out.splitlines() if line.startswith('Guard ')]
        assert len(rows)==8 and 'PASS: late C taps' in out
        return rows
    baseline=results([runner])
    replay=results([Path(__file__).resolve(),'--receiver'])
    print(*replay,sep='\n')
    assert baseline==replay,(baseline,replay)
    print('PASS: all eight P1 guard timings match')
