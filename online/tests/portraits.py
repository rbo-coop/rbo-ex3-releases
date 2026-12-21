"""Build the local portrait cache by cycling the normal EX3 party menu."""
from pathlib import Path
import sys
sys.path.insert(0,'outputs/Native Source')
import flowtest
from ex3ui import party,data
root=Path('work/lan60/portraits')
root.mkdir(exist_ok=True)
paint=party.paint
seen=set()
def capture(model,portraits,*args,**kwargs):
    for job,raw in portraits.items():
        if job not in seen:
            (root/f'{job}.bgra').write_bytes(raw)
            seen.add(job)
    return paint(model,portraits,*args,**kwargs)
party.paint=capture
# Wait for the slide and fade to finish before caching the rendered card.
def settled(path,run_name):
    source=Path(path).read_text()
    assert source.count('if card[1]>=20')==1
    source=source.replace('if card[1]>=20','if card[1]>=56')
    exec(compile(source,path,'exec'),dict(__file__=path,__name__=run_name))
flowtest.runpy.run_path=settled
flowtest.profile()
log,window=flowtest.run({b'Party setup':[{**{85*i:1 for i in range(1,12)},1020:-1}]},{},prefix='portrait-cache',shot_frames=())
assert seen==set(data.JOBS),seen
print('PASS 12 EX3 portraits')
