"""Check allocation budgets and untouched EX3 save fields for every class."""
import struct
from ex3ui import data
from ex3ui.respec import Draft

costs = [data.stat_cost(v) for v in range(100)]
for job in data.JOBS:
    raw = bytearray(0x660)
    struct.pack_into('<I',raw,0,job)
    struct.pack_into('<9I',raw,0x18,20,82345,11,10,1,1,1,1,0)
    raw[0x508:] = bytes([37])*(len(raw)-0x508)
    struct.pack_into('<I',raw,0x504,30)
    d = Draft(bytes(raw),'PLAYER1',costs,{})
    d.input(4)
    assert d.encode()==raw
    d.input(8)
    assert d.values[0]==10 and d.points==3
    d.input(8)
    assert d.values[0]==9 and d.points==5
    d.input(4)
    d.input(4)
    assert d.encode()==raw
    for page in range(3):
        d.page=page
        d.paint(strict=True)
        if page<2:
            d.input(128)
            d.paint(strict=True)
            d.input(32)
    d.page=1
    for sid in data.class_skills(job):
        d.sid=sid
        if data.requirements(job,sid):
            d.input(4)
            assert d.levels[sid]==0
        d.paint(strict=True)
    for _ in range(5):
        for sid in data.class_skills(job):
            d.sid=sid
            if d.levels[sid]<3:d.input(4)
    assert sum(d.levels.values())+d.sp==30
    for sid in data.class_skills(job):
        d.sid=sid
        while d.levels[sid]:
            d.input(8)
            assert all(d.available(s) for s,n in d.levels.items() if n)
            assert d.sp+sum(d.levels.values())==30
            if d.notice:d.paint(strict=True)
    assert d.encode()==raw
    d.stat(-1)
    after=d.encode()
    assert after[:0x20]==raw[:0x20] and after[0x3c:]==raw[0x3c:]
print('PASS: all 12 classes, tier refunds, dependencies, unchanged XP and progress')
