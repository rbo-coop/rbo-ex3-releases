"""Test-only Stage 1 approach. Let original EX3 create the rider and followers."""
def enemies(read):
    node=read(0x22e84ec+0x974)[0]
    rows={}
    while node and node not in rows:
        rows[node]=(read(node+52)[0],read(node+152)[0],read(read(node+0x814)[0]+24)[0])
        node=read(node+4)[0]
    return rows

def steer(read,who,rows,t,fight):
    x=read(who+152)[0]
    dx=min((xx-x for _,xx,_ in rows.values()),key=abs,default=999)
    key=1 if dx>=0 else 2
    if fight:
        if abs(dx)<175 and t%15 in (0,6):key|=32 if t%45==0 else 16
    elif abs(dx)<115 and t%36 in (3,14):key|=16 if t>33000 else 32
    return key

def approach(g):
    read=g['read']
    assert g['job']==2 and len(g['party'])==2
    for tick in range(65000):
        rows=enemies(read)
        actors=read(0xadff5c,3)
        kinds=set(k for k,x,h in rows.values())
        if tick%1500==0:print('approach',tick,kinds,[read(a+152)[0] for a in actors])
        if 181 in kinds and len(rows)>=6:
            print('RIDER',tick,len(rows),kinds)
            g['pads'][:]=[0,0]
            return
        if tick>500:
            for a in actors:
                hp=read(a+0x814)[0]+24
                if 0<read(hp)[0]<750:g['put'](hp,1000)
        bits=[steer(read,a,rows,tick,False) for a in actors]
        g['pads'][:]=bits[1:]
        assert g['update_battle'](bits[0])==1
        if g['audio_pending']:
            g['audio_pending']=False
            g['call'](0x467130)
        if tick%120==0:
            if g['window'].lib.pollKeys()<0:raise SystemExit(1)
            g['window'].present(g['battle_frame']()[0])
    raise AssertionError('Rider not reached')

previous={}
def fight(read,actor,n):
    rows=enemies(read)
    hits=sum(1 for node,(k,x,h) in rows.items() if k==25 and h<previous.get(node,0))
    previous.clear()
    previous.update({node:h for node,(k,x,h) in rows.items()})
    if hits>=2:print('GROUP',n,hits)
    if n%60==0:print('population',n,len(rows),sum(k==181 for k,x,h in rows.values()))
    return steer(read,actor,rows,n,True)
