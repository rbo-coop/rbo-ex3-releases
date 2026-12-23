"""Status tree: stat columns, threshold rows, unlock nodes."""
from collections import namedtuple

from . import data, font
from .canvas import Rect
from .common import TREE_HINTS, header
from .theme import (BLACK, BLUE, TEAL, DIM, FAINT, FOCUS, FOCUS_FILL, GOLD, GOLD_DARK, INK, OK,
                    PANEL, PANEL_HI, PANEL_LO, Scene, hint_bar, window)

StatusView = namedtuple('StatusView', 'job name values points focus skill_levels bonus',
                        defaults=((0, 0, 0, 0, 0, 0),))
# values: six base stat values; points: unspent status points;
# focus: focused stat index; skill_levels: sid -> level (for skill-gated nodes);
# bonus: six job-level bonus stats (from save +0x3c..+0x50).


def effective(view):
    """Return effective stat values (base + job-level bonus)."""
    bonus = view.bonus if len(view.bonus) == 6 else (0, 0, 0, 0, 0, 0)
    return tuple(v + b for v, b in zip(view.values, bonus))

GRID = Rect(8, 46, 624, 306)
LABEL_W = 64
COL_X0 = GRID.x + LABEL_W + 6
COL_W = (GRID.right - 8 - COL_X0) // 6
HEAD_Y = GRID.y + 8
ROW_TOP = GRID.y + 44
JOINT_Y = GRID.bottom - 50
NODE_W = COL_W - 6
NODE_H = 14
SHORT_NAMES = {
    'shoulder':'Shoulder', 'airshot':'Air Shot', 'antiair':'Anti-Air',
    'dagger':'Dagger Spin', 'upper':'Uppercut', 'dive':'Staff Dive',
    'airhip':'Air Hip', 'finish':'Finisher', 'palm':'Palm Strike',
    'flurry':'Air Flurry', 'lariat':'Lariat',
    'd_secbash':'2nd Bash', 'd_thrust':'Grd Thrust', 'd_counter':'Counter',
    'k_hammer':'Hammer', 'k_corp':'Kafra CORP',
    'b_airdrop':'Air Drop', 'b_airvault':'Air Vault', 'm_airpounce':'Air Pounce',
}
DETAIL = Rect(8, 356, 624, 96)


def col_center(i):
    return COL_X0 + i * COL_W + COL_W // 2


def grid_steps(job):
    steps = {0, 10, 20, 30, 40}
    steps.update(u.stats[0][1] for u in data.unlocks(job) if len(u.stats) == 1)
    steps.update(range(50, max(steps), 10))
    return sorted(steps)


def row_height(job):
    end = JOINT_Y if any(len(u.stats) > 1 for u in data.unlocks(job)) else GRID.bottom - 8
    return (end - ROW_TOP) // len(grid_steps(job))


def row_center(threshold, job):
    steps = grid_steps(job)
    h = row_height(job)
    return ROW_TOP + (len(steps) - 1 - steps.index(threshold)) * h + h // 2


def value_y(value, job):
    steps = grid_steps(job)
    for a, b in zip(steps, steps[1:]):
        if value <= b:
            return row_center(a, job) - row_height(job) * (max(0, value)-a) // (b-a)
    return row_center(steps[-1], job)


def unlocked(unlock, view):
    eff = effective(view)
    ok = all(eff[s] >= t for s, t in unlock.stats)
    if unlock.skill:
        sid, lv = unlock.skill
        ok = ok and view.skill_levels.get(sid, 0) >= lv
    return ok


def requirement_text(unlock, job=None):
    need = ' + '.join(f'{data.STATS[s]} {t}' for s, t in unlock.stats)
    if unlock.skill:
        need += (' + ' if need else '') + f'{data.skill(job, unlock.skill[0]).name} Lv {unlock.skill[1]}'
    return need


def node_rects(job):
    """Keep each move in its own stat column or in the combined row."""
    rects, groups, joint = {}, {}, []
    for u in data.unlocks(job):
        if len(u.stats) > 1:
            joint.append(u)
        else:
            groups.setdefault(u.stats[0], []).append(u)
    for (stat, threshold), items in groups.items():
        x = col_center(stat) - NODE_W // 2
        y = row_center(threshold, job) - NODE_H // 2 - 8 * (len(items)-1)
        for i, u in enumerate(items):
            rects[u.key] = Rect(x, y + 16*i, NODE_W, NODE_H)
    for i, u in enumerate(joint):
        width = COL_W * 6 // len(joint)
        rects[u.key] = Rect(COL_X0 + width*i + 2, JOINT_Y + 3, width-5, 38)
    return rects


def combined_markers(job):
    """Show each combined move on every contributing track, near its threshold."""
    cells = {}
    steps = grid_steps(job)
    singles = node_rects(job)
    for u in data.unlocks(job):
        if len(u.stats) > 1:
            for stat, level in u.stats:
                tick = min(steps, key=lambda t: abs(level-t))
                cells.setdefault((stat, tick), []).append((level, u))
    for (stat, tick), entries in cells.items():
        x = col_center(stat) - NODE_W // 2
        y = row_center(tick, job)
        occupied = [singles[u.key] for u in data.unlocks(job) if u.stats == ((stat, tick),)]
        entries.sort(key=lambda pair: -pair[0])
        above = len(entries)//2
        if occupied:
            top = min(r.y for r in occupied) - above*12
            bottom = max(r.bottom for r in occupied) + 1
        else:
            top = bottom = y - len(entries)*6
            above = 0
        for i, (level, u) in enumerate(entries):
            pos = top + i*12 if i < above else bottom + (i-above)*12
            yield u, stat, level, Rect(x, pos, NODE_W, 11)


def joint_links(job, markers):
    """Route each pair through the gutters and a clear horizontal lane."""
    obstacles = list(node_rects(job).values()) + [m[3] for m in markers]
    lanes = []
    moves = [u for u in data.unlocks(job) if len(u.stats) > 1]
    for index, move in enumerate(moves):
        left, right = sorted((box for u, _, _, box in markers if u == move), key=lambda r:r.x)
        x1, x2 = left.right + 1 + index, right.x - 2 - index
        if right.x - left.right < 24:
            x1, x2 = left.right, right.x - 1
        y1, y2 = left.y + 5, right.y + 5
        mid = (x1+x2)//2
        if any(abs(mid-col_center(i)) < 15 for i in range(6)):
            mid -= COL_W//2
        def clear(y):
            if any(abs(y-other) < 14 for other in lanes):
                return False
            line = Rect(x1, y-1, x2-x1+1, 3)
            badge = Rect(mid-12, y-6, 25, 13)
            return not any(line.overlaps(r) or badge.overlaps(r) for r in obstacles)
        y = min(filter(clear, range(ROW_TOP+7, JOINT_Y-7)),
                key=lambda n: (abs(n-y1)+abs(n-y2), abs(n-y2)))
        lanes.append(y)
        yield move, (TEAL, FOCUS, BLUE)[index], (left.right-1,y1,x1,x2,y,right.x,y2,mid)


def _grid(scene, view):
    c = scene.c
    group = 'grid'
    window(scene, GRID, group, 'panel')
    steps = grid_steps(view.job)
    eff = effective(view)
    bonus = view.bonus if len(view.bonus) == 6 else (0, 0, 0, 0, 0, 0)
    # Column focus band and headers
    for i, stat in enumerate(data.STATS):
        x = COL_X0 + i * COL_W
        head = c.mark(group, f'head{i}', (x + 2, HEAD_Y, COL_W - 4, 32))
        focus = i == view.focus
        c.fill(*head, FOCUS_FILL if focus else PANEL_LO)
        c.frame(*head, FOCUS if focus else GOLD_DARK)
        top_lbl = f'{stat} +{bonus[i]}' if bonus[i] > 0 else stat
        top_col = OK if bonus[i] > 0 and not focus else (GOLD if focus else DIM)
        c.text(0, head.y + 3, top_lbl, top_col, box=head.inset(2), align='center', group=group)
        c.text(0, head.y + 12, str(eff[i]), INK, scale=2, box=head.inset(2), align='center', group=group)
        if focus:
            c.frame(x + 1, ROW_TOP - 4, COL_W - 2, row_height(view.job) * len(steps) + 6, FOCUS)
    # Threshold rows with the cost of each point in that band
    for t in steps:
        y = row_center(t, view.job)
        lab = c.mark(group, f'row{t}', (GRID.x + 8, y - 10, LABEL_W - 6, 21))
        c.text(lab.x, lab.y, str(t), GOLD, scale=1, box=(lab.x, lab.y, 22, 10), group=group)
        c.text(lab.x, lab.y + 11, f'{data.stat_cost(t)} pts each', FAINT, shadow=None,
               box=(lab.x, lab.y + 10, lab.w, 10), group=group)
        # Opaque gaps keep the dashed guide a single sprite run.
        c.fill(COL_X0, y, COL_W * 6, 1, PANEL_LO)
        for x in range(COL_X0, COL_X0 + COL_W * 6, 4):
            c.fill(x, y, 2, 1, GOLD_DARK)
    # Value tracks
    bottom, top = row_center(0, view.job), row_center(steps[-1], view.job)
    for i in range(6):
        cx = col_center(i)
        c.fill(cx - 1, top, 3, bottom - top + 1, PANEL_HI)
        vy = value_y(eff[i], view.job)
        c.fill(cx - 1, vy, 3, bottom - vy + 1, FOCUS if i == view.focus else GOLD)
        for t in steps:
            reached = eff[i] >= t
            c.fill(cx - 4, row_center(t, view.job) - 1, 9, 3, GOLD if reached else FAINT)
        c.fill(cx - 3, vy - 3, 7, 7, BLACK)
        c.fill(cx - 2, vy - 2, 5, 5, INK)
        if eff[i] > steps[-1]:
            c.text(cx + 6, top - 6, '\u25b2', GOLD, group=group)
    markers = list(combined_markers(view.job))
    colors = {}
    for move, color, (start, y1, x1, x2, y, end, y2, mid) in joint_links(view.job, markers):
        colors[move.key] = color
        points = [(start,y1),(x1,y1),(x1,y),(x2,y),(x2,y2),(end,y2)]
        for a,b in zip(points,points[1:]):
            c.line(*a,*b,color)
        c.fill(mid-11,y-5,23,11,PANEL_LO)
        c.text(mid-9,y-4,'AND',color,shadow=None,group=group)
    for u, stat, level, box in markers:
        r = c.mark(group, f'req:{u.key}:{stat}', box)
        met = eff[stat] >= level
        c.fill(*r, PANEL_LO)
        c.frame(*r, colors[u.key])
        c.text(r.x+4, r.y+1, str(level), OK if met else GOLD, shadow=None, group=group)
        label = Rect(r.x+20, r.y+1, r.w-21, 10)
        name = u.name if font.measure(u.name) <= label.w else SHORT_NAMES.get(u.key, u.name)
        c.text(label.x, label.y, font.fit(name, label.w), INK if unlocked(u, view) else DIM,
               box=label, shadow=None, group=group)
    rects = node_rects(view.job)
    if any(len(u.stats) > 1 for u in data.unlocks(view.job)):
        c.text(GRID.x + 8, JOINT_Y + 11, 'BOTH', GOLD, group=group)
        c.text(GRID.x + 8, JOINT_Y + 23, 'REQUIRED', GOLD, group=group)
    for u in data.unlocks(view.job):
        r = c.mark(group, 'node:' + u.key, rects[u.key])
        ok = unlocked(u, view)
        c.fill(*r, PANEL_HI if ok else PANEL_LO)
        c.frame(*r, OK if ok else GOLD_DARK)
        if len(u.stats) > 1:
            if any(stat == view.focus for stat, _ in u.stats):
                c.frame(*r, FOCUS)
            x = r.x + 11
            for n, (stat, level) in enumerate(u.stats):
                if n:
                    c.text(x, r.y+14, 'AND', colors[u.key], shadow=None, group=group)
                    x += 25
                text = ('✔ ' if eff[stat] >= level else '· ') + f'{data.STATS[stat]} {level}'
                c.text(x, r.y+14, text, OK if eff[stat] >= level else GOLD,
                       box=r.inset(2), group=group)
                x += font.measure(text)+7
            desc = 'Press Z to finish Overcharge.' if u.key == 'finish' and r.w < 220 else u.desc
            c.text(r.x + 5, r.y + 26, desc, INK, box=r.inset(2), shadow=None, group=group)
        mark = '\u2714' if ok else '\u00b7'
        c.text(r.x + 3, r.y + 3, mark, OK if ok else FAINT, shadow=None, group=group)
        label = Rect(r.x + 11, r.y + 3, r.w - 14, 10)
        if u.skill:
            c.fill(r.right - 4, r.y + 2, 2, r.h - 4, BLUE)
            label = Rect(label.x, label.y, label.w - 4, label.h)
        c.text(label.x, label.y, u.name if font.measure(u.name)<=label.w else SHORT_NAMES[u.key], INK if ok else DIM, shadow=None,
               box=label, group=group)


def _detail(scene, view):
    c = scene.c
    group = 'detail'
    window(scene, DETAIL, group, 'panel', opaque=True, fill=PANEL)
    i = view.focus
    v = view.values[i]
    b = view.bonus[i] if len(view.bonus) == 6 else 0
    ev = v + b
    left = Rect(DETAIL.x + 10, DETAIL.y + 8, 170, DETAIL.h - 16)
    c.text(left.x, left.y, f'{data.STATS[i]} {ev}', GOLD, scale=2, box=(left.x, left.y, left.w, 20), group=group)
    cost = data.stat_cost(v)
    c.text(left.x, left.y + 24, f'Next +1 costs {cost} pts', INK, box=(left.x, left.y + 23, left.w, 10), group=group)
    color = OK if view.points >= cost else DIM
    c.text(left.x, left.y + 37, f'{view.points} status points left', color, box=(left.x, left.y + 36, left.w, 10), group=group)
    if b > 0:
        c.text(left.x, left.y + 50, f'Base {v} (+{b} job bonus)', OK, box=(left.x, left.y + 49, left.w, 10), group=group)
    elif view.points and view.points < cost:
        c.text(left.x, left.y + 50, 'Not enough for this stat', FAINT, box=(left.x, left.y + 49, left.w, 10), group=group)
    right = Rect(DETAIL.x + 190, DETAIL.y + 8, DETAIL.w - 200, DETAIL.h - 16)
    c.vline(right.x - 8, right.y, right.h, GOLD_DARK)
    used = c.paragraph((right.x, right.y, right.w, 22), data.stat_info(view.job,i), INK, max_lines=2, group=group)
    y = right.y + used * font.LINE + 3
    column = [u for u in data.unlocks(view.job) if any(s == i for s, _ in u.stats)]
    locked = [u for u in column if not unlocked(u,view)]
    if column:
        u = locked[0] if locked else column[-1]
        cmd = '   '+data.notation_text(u.command) if u.command else ''
        state = 'Needs' if locked else 'Ready'
        used = c.paragraph((right.x,y,right.w,22),f'{u.name}{cmd}   {state}   {requirement_text(u, view.job)}',
                           FOCUS if locked else OK,max_lines=2,group=group)
        y += used * font.LINE + 2
        c.text(right.x,y,u.desc,INK,box=(right.x,y,right.w,10),group=group)
        y += 12
        ready = [m.name for m in column if m != u and unlocked(m, view)]
        if ready and y + 10 < right.bottom - 10:
            c.text(right.x,y,font.fit('Ready   '+', '.join(ready),right.w),OK,group=group)
    else:
        c.text(right.x,y,f'No moves require {data.STATS[i]} for this class.',DIM,group=group)
        c.text(right.x,y+14,'Level bonuses (+1)   '+data.bonuses_text(view.job),GOLD,group=group)
    c.text(right.x,right.bottom-10,'V   All moves, inputs and level bonuses',GOLD,group=group)


def paint(view, strict=False, editing=False):
    scene = Scene(strict)
    header(scene, 'STATUS TREE', view.job, view.name, 1, f'{view.points} status pts', editing=editing)
    _grid(scene, view)
    _detail(scene, view)
    hint_bar(scene, TREE_HINTS + (('Z', 'Skill tree'), ('X', 'Discard changes' if editing else 'Back to name')))
    return scene.finish()
