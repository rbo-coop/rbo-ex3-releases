"""Read-only move reference shared by both creation trees."""
from . import data, status
from .common import header
from .theme import Scene, window, hint_bar, GOLD, DIM, OK, INK, TEAL

def ordered_moves(job):
    def requirements(move):
        levels = [level for _, level in move.stats]
        if move.skill:
            levels.append(move.skill[1])
        return len(levels), sum(levels)
    return sorted(data.MOVES[job], key=requirements)


def pause_footer():
    scene = Scene()
    hint_bar(scene, (('V','Move List'), ('Z','Select'), ('X','Back'), ('Esc','Resume')))
    return scene.finish()


def all_entries(view):
    """Return list of (name, cmd_text, req_text, desc, status_text, is_ok) for moves + active skills."""
    out = [
        ('Sit / Rest', 'Hold \u2193', 'Universal',
         'Crouch and stay still to rapidly accelerate HP and SP recovery (moving or acting resets speed).',
         'Ready', True),
    ]
    seen = {'sit / rest'}
    for u in ordered_moves(view.job):
        key = u.name.lower()
        if key in seen:
            continue
        seen.add(key)
        ok = status.unlocked(u, view)
        out.append((u.name, data.notation_text(u.command), status.requirement_text(u) or 'Starting move',
                    u.desc, 'Ready' if ok else 'Locked', ok))
    if not data.is_secret(view.job):
        for sid in data.class_skills(view.job):
            sk = data.SKILLS[sid]
            if sk.kind == 'passive' or sk.name.lower() in seen:
                continue
            seen.add(sk.name.lower())
            lv_map = getattr(view, 'skill_levels', None) or getattr(view, 'skills', None) or getattr(view, 'levels', None) or {}
            lv = lv_map.get(sid, 0)
            mx = data.max_level(view.job, sid)
            cmd = data.command_text(view.job, sid)
            reqs = data.requirements(view.job, sid)
            req_txt = ', '.join(f'{data.SKILLS[r].name} Lv{n}' for r, n in reqs) if reqs else 'Class skill'
            out.append((sk.name, cmd, req_txt, sk.desc, f'Lv {lv}/{mx}' if lv > 0 else 'Locked', lv > 0))
    return out


PAGE_SIZE = 9


def paint(view, step, strict=False, party_size=1, editing=False, scroll=0, show_all=False):
    scene = Scene(strict)
    c = scene.c
    full = all_entries(view)
    ready = [e for e in full if e[5]]
    locked_n = len(full) - len(ready)
    entries = full if show_all else ready
    max_scroll = max(0, len(entries) - PAGE_SIZE)
    scroll = max(0, min(scroll, max_scroll))
    visible = entries[scroll:scroll + PAGE_SIZE]
    if len(entries) > PAGE_SIZE:
        pg_tag = f'{scroll + 1}-{scroll + len(visible)}/{len(entries)}'
    else:
        pg_tag = f'{len(entries)} all' if show_all else f'{len(entries)} ready'
    header(scene, 'MOVE GUIDE', view.job, view.name, step, pg_tag, editing=editing)
    window(scene, (8,46,624,406), 'guide', 'panel')
    def line(x,y,w,text,color):
        c.text(x,y,text,color,box=(x,y,w,11),group='guide')
    line(18,55,600,data.tip_text(view.job),INK)
    line(18,71,600,'Level bonuses (+1)   ' + data.bonuses_text(view.job),GOLD)
    for x,title in ((18,'MOVE / SKILL'),(190,'INPUT'),(355,'REQUIREMENTS'),(560,'STATE')):
        line(x,94,140,title,TEAL)
    stride = 32
    for i,(name,cmd,req,desc,st_txt,ok) in enumerate(visible):
        y=108+i*stride
        if i%2==0:scene.shade((14,y,612,stride-1), 0.65)
        line(18,y+3,170,name,INK)
        line(190,y+3,162,cmd,GOLD)
        line(355,y+3,200,req,INK)
        line(560,y+3,62,st_txt,OK if ok else DIM)
        line(18,y+17,600,desc,DIM)
    hp,sp=data.base_rates(view.job)
    scene.shade((14,401,612,29), 0.55)
    bonus=view.bonus if len(view.bonus)==6 else (0,0,0,0,0,0)
    stats='  '.join(f'{key} {n}+{b}' if b>0 else f'{key} {n}' for key,n,b in zip(data.STATS,view.values,bonus))
    line(18,403,600,f'Class base   HP {hp}%   SP {sp}%      {stats}',GOLD)
    line(18,417,600,data.resource_text(view.job),INK)
    line(18,435,600,'Facing right   Z light   X strong   C guard   V special   /   Hold \u2193 still to Sit & recover HP/SP fast',DIM)
    scroll_hint = (('▲ ▼','Scroll'),) if max_scroll > 0 else ()
    toggle_hint = (('C', 'Ready only' if show_all else f'All ({locked_n} locked)'),) if locked_n > 0 else ()
    if step is None:
        hints = scroll_hint + toggle_hint + (('V X Esc','Back'),)
        if party_size > 1:
            hints += (('◄ ►','Player'),)
        hint_bar(scene,hints)
    else:
        hint_bar(scene, scroll_hint + toggle_hint + (('V X','Return to tree'),))
    return scene.finish()
