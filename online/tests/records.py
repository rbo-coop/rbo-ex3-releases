"""Exercise the game's native save codec on both guest slots without real saves."""
from types import SimpleNamespace
from online.players import Choice, Profiles

def verify(g,job):
    choices=[Choice.parse(dict(owner=k*48,job=job,name='Guest'+str(i))) for i,k in enumerate('ab')]
    room=SimpleNamespace(seats=[SimpleNamespace(),SimpleNamespace()],freeze=lambda:choices)
    profiles=Profiles(room,True)
    g.update(job=job,guest_jobs=[None,None],decoded=g['gate']+0xd000,
             scratch=g['save_root']/'chr_data30.sv4')
    mem=g['u']
    leader=bytes(mem.mem_read(0x25109c8,0x660))
    profiles.begin(g)
    for i in (1,2):
        initial=profiles.active[i][1]
        assert initial[0:4]==leader[0:4] and initial[0x18:0x508]==leader[0x18:0x508], [
          (hex(off),a,b) for off,(a,b) in enumerate(zip(initial,leader)) if off>=24 and a!=b][:10]
        addr=g['call'](0x4562e0,i)
        mem.mem_write(addr,initial)
    profiles.checkpoint(g)
    assert len(profiles.last)==2
    saved=dict(profiles.last)
    assert saved[1]!=saved[2]
    profiles.end(g['guest_jobs'])
    profiles.begin(g)
    for i in (1,2):assert profiles.active[i][1]==saved[i]
    assert bytes(mem.mem_read(0x25109c8,0x660))==leader
    print('PASS guest save/reload',job)
    profiles.temp.cleanup()
