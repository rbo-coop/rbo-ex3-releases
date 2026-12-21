"""Render each guest's creation UI with the native host's EX3 scene builders."""
import base64, json, struct, sys, zlib
from pathlib import Path
from functools import lru_cache
from types import SimpleNamespace
from dataclasses import replace
src=str(Path('outputs/Native Source').resolve())
if src not in sys.path:sys.path.insert(0,src)
from ex3ui import data, guide, creation, skills, status, party, hotkeys, saves, theme, present

def validate(job,raw):
    if not isinstance(raw,dict):raise ValueError('Invalid character')
    stats=raw.get('stats',[1]*6)
    ids=raw.get('skills',[])
    keys=raw.get('keys',[0]*3)
    if not isinstance(stats,list) or len(stats)!=6 or any(type(x)!=int or not 1<=x<=60 for x in stats):
        raise ValueError('Invalid stats')
    if cost(stats)>100:raise ValueError('Too many stat points')
    if not isinstance(ids,list) or len(ids)>2:raise ValueError('Too many skills')
    levels={}
    for sid in ids:
        if type(sid)!=int or sid not in data.class_skills(job) or levels.get(sid,0)>=data.max_level(job,sid):
            raise ValueError('Invalid skill')
        if any(levels.get(r,0)<n for r,n in data.requirements(job,sid)):raise ValueError('Locked skill')
        levels[sid]=levels.get(sid,0)+1
    if not isinstance(keys,list) or len(keys)!=3 or any(type(s)!=int or (s and (s not in ids or not data.bindable(s, job))) for s in keys):
        raise ValueError('Invalid hotkeys')
    if len(set(keys)-{0})!=sum(bool(k) for k in keys):raise ValueError('Duplicate hotkey')
    return tuple(stats),tuple(ids),tuple(keys)

def cost(values):
    return sum(data.stat_cost(i) for v in values for i in range(1,v))

@lru_cache(maxsize=16)
def portrait(job):
    path=Path('work/lan60/portraits')/f'{job}.bgra'
    if path.exists():return path.read_bytes()
    custom=party.load_custom_portrait(job,(party.PORTRAIT.w,party.PORTRAIT.h))
    if custom:return custom
    if data.is_secret(job):
        for cand in (Path('work/game/DATA/DATA01.PAC'), Path.home()/'Downloads/RAGNAROK BATTLE OFFLINE/DATA/DATA01.PAC'):
            if cand.is_file():
                raw=party.load_dat_portrait(cand,job,(party.PORTRAIT.w,party.PORTRAIT.h))
                if raw:return raw
    return None

_BG=b'\x16\x11\x21\xff'*(640*480)
def png(scene):
    raw=present(bytearray(_BG),scene)
    rgb=bytearray(640*480*3)
    for i in range(3):rgb[i::3]=raw[2-i::4]
    def chunk(t,b):
        return struct.pack('>I',len(b))+t+b+struct.pack('>I',zlib.crc32(t+b))
    rows=b''.join(b'\0'+rgb[i:i+1920] for i in range(0,len(rgb),1920))
    blob=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',640,480,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(rows,1))+chunk(b'IEND',b'')
    return base64.b64encode(blob).decode('ascii')

def roster(choice,root):
    def info(job,slot):
        path=replace(choice,slot=slot).path(root)
        summary={}
        if path.is_file():
            try:summary=json.loads(path.with_suffix('.info').read_text())
            except (OSError,ValueError):pass
        return saves.SlotInfo(job,slot,path.is_file(),summary.get('name','Saved'),summary.get('level'),summary.get('stats'),False)
    model=SimpleNamespace(focused=(0,'class'),rows=[dict(job=choice.job,slot=choice.slot)],
                          slots=SimpleNamespace(info=info),remote=True)
    scene=theme.Scene(True)
    faces={j:portrait(j) for j in data.JOBS if portrait(j)}
    party._hero(scene,model,faces)
    c=scene.c
    cols=7 if len(data.JOBS)>12 else 6
    cw,step_x=(86,90) if cols==7 else (100,104)
    ox=8 if cols==7 else 9
    for i,j in enumerate(data.JOBS):
        x,y=ox+i%cols*step_x,173+i//cols*100
        on=j==choice.job
        c.fill(x,y,cw,94,theme.FOCUS_FILL if on else theme.PANEL_LO)
        c.frame(x,y,cw,94,theme.GOLD if on else theme.GOLD_DARK)
        if j in faces:c.blit_bgra(party.thumbnail(faces[j]),65,64,x+(cw-65)//2,y+5)
        c.text(0,y+76,data.class_label(j),theme.GOLD if on else theme.INK,box=(x,y+75,cw,12),align='center')
    for slot in data.SLOTS:
        x=9+(slot-1)*208
        row=info(choice.job,slot)
        c.fill(x,378,204,63,theme.PANEL_LO)
        c.frame(x,378,204,63,theme.FOCUS if choice.slot==slot else theme.GOLD_DARK)
        c.text(x+10,389,f'SAVE {slot}',theme.GOLD)
        c.text(x+10,412,(row.name+(f'   Lv {row.level}' if row.level else '')) if row.exists else 'Empty',theme.INK)
    theme.hint_bar(scene,[('◄ ►','Class'),('▲ ▼','Save slot'),('Z','Select')])
    return scene.finish(),info(choice.job,choice.slot)

def preview(choice,fields,root):
    job=choice.job
    page=fields.get('page','party')
    catalog=dict(order=skills.layout(job)[1],base=data.tree(job)[0],
                 bindable=[s for s in data.class_skills(job) if data.bindable(s, job)])
    if page=='party':
        scene,info=roster(choice,root)
        return dict(image=png(scene),exists=info.exists,name=info.name,**catalog)
    stats,ids,keys=validate(job,fields.get('build',{}))
    levels={s:ids.count(s) for s in set(ids)}
    binds=hotkeys.Bindings({bit:s for (_,bit),s in zip(hotkeys.KEYS,keys) if s})
    stat=fields.get('stat',0)
    sid=fields.get('sid') or skills.layout(job)[1][0]
    if type(stat)!=int or stat not in range(6) or type(sid)!=int or sid not in data.class_skills(job):
        raise ValueError('Invalid focus')
    view=status.StatusView(job,choice.name,stats,100-cost(stats),stat,levels)
    if page=='status':scene=status.paint(view)
    elif page=='skills':scene=skills.paint(skills.SkillView(job,choice.name,levels,{},sid,2-len(ids),binds))
    elif page=='moves':scene=guide.paint(view,fields.get('step',1))
    elif page=='confirm':scene=creation.paint_confirm(job,choice.name,stats,levels,binds)
    else:raise ValueError('Unknown page')
    return dict(image=png(scene),**catalog)
