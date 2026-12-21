"""Check all variants, partial requirements, and both entrances in a real game."""
import sys
from ex3ui import data, guide, status

for job in data.JOBS:
    moves=data.MOVES[job]
    assert len({u.key for u in moves})==len(moves)
    ordered = guide.ordered_moves(job)
    assert set(ordered) == set(moves)
    ranks = [(len(u.stats)+int(bool(u.skill)), sum(t for _, t in u.stats)+(u.skill or (0,0))[1]) for u in ordered]
    assert ranks == sorted(ranks)
    if job == 9:
        assert [u.key for u in ordered[-2:]] == ['drop', 'finish']
    assert len(moves)<=10
    for u in moves:
        values=[1]*6
        for i,t in u.stats:values[i]=t
        levels=dict([u.skill]) if u.skill else {}
        view=status.StatusView(job,'PLAYER1',values,0,0,levels)
        assert status.unlocked(u,view)
        for i,t in u.stats:
            values[i]=t-1
            assert not status.unlocked(u,view)
            values[i]=t
        if u.skill:
            assert u.skill[0] in data.class_skills(job)
            assert not status.unlocked(u,view._replace(skill_levels={}))
    for step in (1,2):
        for value in (1,60):
            view=status.StatusView(job,'PLAYER1',[value]*6,0,0,{s:10 for s in data.class_skills(job)} if value>1 else {})
            scene = guide.paint(view,step,strict=True)
            assert any(r.w >= 610 and r.h >= 400 for r, _ in scene.shades)
            status.paint(view,strict=True)
print('PASS move requirements and layout for all 12 variants')
if '--live' in sys.argv:
    import flowtest
    from flowtest import RIGHT, UP, X, Z
    flowtest.profile()
    scripts={
        b'Party setup':[{**{30+8*n:RIGHT for n in range(5)},120:Z}],
        b'Status tree':[{30:UP,45:128},{40:Z}],
        b'Move guide':[{30:UP,35:Z,50:X},{50:128}],
        b'Skill tree':[{35:UP,50:128},{55:-1}],
    }
    log,w=flowtest.run(scripts,{b'Name entry':[b'MAGE\r']},prefix='guide',shot_frames=(25,))
    assert 'Chosen class 7 slot 1' in log
    assert all(w.visits[k]==2 for k in (b'Move guide',b'Status tree',b'Skill tree')),w.visits
    print('PASS Magician F guide from both trees')
