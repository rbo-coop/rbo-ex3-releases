"""Exercise custom builds through the EX3 save codec in isolated storage."""
import os,sys,struct
from pathlib import Path
from types import SimpleNamespace
from online.players import Profiles, Choice
from online.select_ui import data,preview,cost
from online.lan import Room

def verify(g):
    room=Room(None,'127.0.0.1',True)
    profiles=Profiles(room,True)
    g.update(job=2,guest_jobs=[None,None],decoded=g['gate']+0xd000,scratch=g['save_root']/'chr_data30.sv4')
    mem=g['u']
    for job in data.JOBS:
        sid=next(s for s in data.tree(job)[0] if data.bindable(s))
        for i,seat in enumerate(room.seats):
            seat.choice=Choice.parse(dict(owner='ab'[i]*48,job=job,name=f'User{i}',slot=i+2,
                build=dict(stats=[5,10,1,3,1,1],skills=[sid,sid],keys=[sid,0,0])))
        profiles.begin(g)
        for i in (1,2):
            choice,record=profiles.active[i]
            assert struct.unpack_from('<7I',record,0x20)==(*choice.build[0],100-cost(choice.build[0]))
            assert struct.unpack_from('<I',record,0x54+sid*4)[0]==2
            mem.mem_write(g['call'](0x4562e0,i),record)
        profiles.checkpoint(g)
        saved=dict(profiles.last)
        assert len(saved)==2
        profiles.end(g['guest_jobs'])
        profiles.begin(g)
        for i in (1,2):
            choice,record=profiles.active[i]
            assert record==saved[i] and profiles.runners[i][1].map[512]==sid
            assert preview(choice,{},profiles.root)['name']==choice.name
            assert not choice.path(profiles.root).with_name(f'class-{job}.sv4').exists()
        profiles.end(g['guest_jobs'])
    profiles.temp.cleanup()
    print('PASS two guest saves per variant with custom stats, skills and hotkeys')

os.environ.pop('EX3_LIVE',None)
src=Path('outputs/Native Source/ex3host.py').resolve()
mark=' if read(0xb07958)[0]==0:assert call(0x435ae0)==1\n'
code=src.read_text()
assert code.count(mark)==1
exec(compile(code.replace(mark,mark+' verify(globals())\n raise SystemExit\n'),str(src),'exec'),
     dict(__file__=str(src),__name__='__main__',verify=verify))
