"""Skill tree: lanes laid out from the engine prerequisite graph."""
from collections import namedtuple
from functools import lru_cache

from . import data, font, hotkeys, icons
from .canvas import Rect
from .common import TREE_HINTS, header
from .sprite import Sprite
from .theme import (BLACK, BLUE, BLUE_DARK, DIM, FAINT, FOCUS, FOCUS_FILL, GOLD, GOLD_DARK, INK,
                    LOCK, OK, PANEL, PANEL_HI, PANEL_LO, TEAL, Scene, bar, chip, hint_bar, window)

KIND_COLOR = {'active': TEAL, 'passive': GOLD, 'followup': BLUE}

SkillView = namedtuple('SkillView', 'job name levels base selected points bindings')
# levels / base: sid -> current level / level that cannot be refunded.
# selected: focused sid; points: unspent skill points; bindings: hotkeys.Bindings.

TREE = Rect(8, 46, 624, 248)
DETAIL = Rect(8, 298, 624, 122)
KEYBAR = Rect(8, 424, 624, 28)
NODE_H = 30


@lru_cache(maxsize=None)
def layout(job):
    """sid -> (column, row), plus the navigation order (lane by lane)."""
    base, rules = data.tree(job)
    depth = {}

    def d(sid):
        if sid not in depth:
            reqs = rules[sid][1]
            depth[sid] = 0 if not reqs else 1 + max(d(r) for r, _ in reqs)
        return depth[sid]

    for sid in rules:
        d(sid)
    primary = {}
    for sid, (_, reqs) in rules.items():
        if reqs:
            primary[sid] = max(reqs, key=lambda r: (depth[r[0]], -reqs.index(r)))[0]
    children = {}
    for sid in sorted(rules):
        if sid in primary:
            children.setdefault(primary[sid], []).append(sid)
    roots = [s for s in base if s in rules] + sorted(s for s in rules if s not in primary and s not in base)
    pos, order = {}, []
    next_row = [0]

    def place(sid):
        kids = children.get(sid, [])
        row = next_row[0]
        pos[sid] = (depth[sid], row)
        order.append(sid)
        if not kids:
            next_row[0] += 1
        for kid in kids:
            place(kid)

    for root in roots:
        place(root)
    return pos, tuple(order), next_row[0]


def node_rect(job, sid):
    pos, _, rows = layout(job)
    cols = 1 + max(c for c, _ in pos.values())
    pitch_x = (TREE.w - 16) // cols
    w = min(176, pitch_x - 22)
    pitch_y = min(NODE_H + 8, (TREE.h - 14) // rows)
    col, row = pos[sid]
    top = TREE.y + 7 + (TREE.h - 14 - rows * pitch_y) // 2
    x = TREE.x + 8 + col * pitch_x + (pitch_x - w - 22) // 2
    y = top + row * pitch_y + (pitch_y - NODE_H) // 2
    return Rect(x, y, w, NODE_H)


def state(view, sid):
    """'learned', 'open' (can be raised) or 'locked'."""
    if view.levels.get(sid, 0) > 0:
        return 'learned'
    reqs = data.requirements(view.job, sid)
    if all(view.levels.get(r, 0) >= lv for r, lv in reqs):
        return 'open'
    return 'locked'


def _name_lines(name, width):
    lines = font.wrap(name, width)
    return lines if len(lines) <= 2 else [lines[0], font.fit(' '.join(lines[1:]), width)]


def _connectors(scene, view):
    c = scene.c
    for sid in data.class_skills(view.job):
        child = node_rect(view.job, sid)
        for req, lv in data.requirements(view.job, sid):
            parent = node_rect(view.job, req)
            met = view.levels.get(req, 0) >= lv
            color = GOLD if met else GOLD_DARK
            x0, y0 = parent.right, parent.y + parent.h // 2
            x1, y1 = child.x - 1, child.y + child.h // 2
            mid = x1 - 10
            c.line(x0, y0, mid, y0, color)
            c.line(mid, y0, mid, y1, color)
            c.line(mid, y1, x1, y1, color)
            tag = f'Lv{lv}'
            c.text(mid - font.measure(tag) - 2, y1 - 10 if y1 <= y0 else y1 + 1, tag,
                   GOLD if met else FAINT, shadow=None, group='tree')


def _node(scene, view, sid):
    c = scene.c
    group = 'tree'
    r = c.mark(group, f'node:{sid}', node_rect(view.job, sid))
    st = state(view, sid)
    selected = sid == view.selected
    skill = data.skill(view.job, sid)
    fill = FOCUS_FILL if selected else (PANEL_HI if st == 'learned' else PANEL_LO)
    c.fill(*r, fill)
    edge = FOCUS if selected else (GOLD if st == 'learned' else OK if st == 'open' else GOLD_DARK)
    c.frame(*r, edge)
    if selected:
        c.frame(*r.inset(-2), BLACK)
        c.frame(*r.inset(-1), FOCUS)
    c.blit(icons.icon(sid, skill.kind != 'active', st == 'locked', job=view.job), r.x + 4, r.y + 4)
    tx = r.x + 32
    key = view.bindings.key_for(sid)
    tw = r.right - tx - (16 if key else 4)
    lines = _name_lines(skill.name, tw)
    color = INK if st != 'locked' or selected else DIM
    for i, line in enumerate(lines):
        c.text(tx, r.y + 3 + i * 10, line, color, shadow=None, box=(tx, r.y + 2 + i * 10, tw, 11), group=group)
    lv = view.levels.get(sid, 0)
    mx = data.max_level(view.job, sid)
    level_y = r.y + 21 if len(lines) > 1 else r.y + 15
    label = f'{lv}/{mx}'
    c.text(tx, level_y, label, GOLD if lv else FAINT, shadow=None, box=(tx, level_y - 1, 30, 11), group=group)
    pips = r.right - 4 - (tx + 30)
    if pips > 20 and level_y + 4 < r.bottom:
        bar(c, tx + 30, level_y + 3, pips, 3, lv / mx, GOLD if st != 'locked' else FAINT)
    if key:
        kx = r.right - 13
        c.fill(kx, r.y + 2, 11, 11, BLUE)
        c.text(kx + (11 - font.measure(key)) // 2, r.y + 3, key, BLACK, shadow=None, group=group)


@lru_cache(maxsize=64)
def _plate_sprite(plates_id, sheet, cell):
    plates = _PLATES.get(plates_id)
    if not plates or sheet >= len(plates) or plates[sheet] is None:
        return None
    raw, w, h = plates[sheet]
    x0, y0 = (cell // 16) * 256, (cell % 16) * 32
    pw, ph = 168, 28
    out = bytearray(pw * ph * 4)
    for row in range(ph):
        o = ((y0 + 2 + row) * w + x0) * 4
        out[row * pw * 4:(row + 1) * pw * 4] = raw[o:o + pw * 4]
    out[3::4] = b'\xff' * (pw * ph)
    return Sprite.from_bgra(pw, ph, out)


_PLATES = {}

# Cells on SKILL_NAME01..03.IMG that are not in data.SKILLS (Novice / unused EX3 slots).
_EXTRA_PLATE_NAMES = {
    (0, 0): 'First Aid',
    (0, 1): 'Play Dead',
    (0, 7): '2H Sword Mastery',
    (1, 6): 'Sight',
    (1, 17): 'Change Cart',
    (1, 20): 'Discount',
    (1, 21): 'Overcharge',
    (1, 23): 'Item Appraisal',
    (2, 2): 'Find Stone',
    (2, 20): 'Cure',
    (2, 23): 'Signum Crucis',
    (2, 27): 'Aqua Benedicta',
    (2, 28): 'Ruwach',
    (2, 30): 'Warp Portal',
}


@lru_cache(maxsize=4)
def render_plate_sheet(sheet):
    """Synthesize a 512x512 English BGRA SKILL_NAME sheet when game files are unpatched JP."""
    w, h = 512, 512
    buf = bytearray(w * h * 4)
    names = {cell: name for (s, cell), name in _EXTRA_PLATE_NAMES.items() if s == sheet}
    for skill in data.SKILLS.values():
        if skill.plate is not None and skill.plate[0] == sheet:
            names[skill.plate[1]] = skill.name
    white = b'\xf2\xf2\xf8\xff'
    shadow = b'\x10\x10\x18\xff'
    for cell, text in names.items():
        x0, y0 = (cell // 16) * 256, (cell % 16) * 32
        scale = 2 if font.measure(text, 2) <= 156 else 1
        label = font.fit(text, 156, scale)
        sp = font.render(label, white, scale=scale, shadow=shadow)
        px = x0 + 6
        py = y0 + 2 + max(0, (28 - sp.h) // 2)
        for ry, rx, run in sp.runs:
            dy = py + ry
            dx = px + rx
            if 0 <= dy < h and 0 <= dx < w:
                n = min(len(run), (w - dx) * 4)
                off = (dy * w + dx) * 4
                buf[off:off + n] = run[:n]
    return bytes(buf)


def set_plates(images):
    """images: three (BGRA bytes, w, h) for SKILL_NAME01..03.IMG, or None."""
    _PLATES[0] = images
    _plate_sprite.cache_clear()


@lru_cache(maxsize=64)
def _custom_plate(name):
    """Synthesize a crisp 168x28 skill plate for secret boss skills without a SKILL_NAME cell."""
    pw, ph = 168, 28
    out = bytearray(pw * ph * 4)
    out[3::4] = b'\xff' * (pw * ph)
    scale = 2 if font.measure(name, 2) <= pw - 12 else 1
    label = font.fit(name, pw - 12, scale)
    sp = font.render(label, b'\xf2\xf2\xf8\xff', scale=scale, shadow=b'\x10\x10\x18\xff')
    px = max(4, (pw - sp.w) // 2)
    py = max(0, (ph - sp.h) // 2)
    for ry, rx, run in sp.runs:
        dy = py + ry
        dx = px + rx
        if 0 <= dy < ph and 0 <= dx < pw:
            n = min(len(run), (pw - dx) * 4)
            off = (dy * pw + dx) * 4
            out[off:off + n] = run[:n]
    return Sprite.from_bgra(pw, ph, out)


def _detail(scene, view):
    c = scene.c
    group = 'detail'
    window(scene, DETAIL, group, 'panel', opaque=True, fill=PANEL)
    sid = view.selected
    skill = data.skill(view.job, sid)
    st = state(view, sid)
    x, y = DETAIL.x + 10, DETAIL.y + 7
    c.blit(icons.icon(sid, skill.kind != 'active', st == 'locked', job=view.job), x, y)
    c.text(x + 32, y + 4, skill.name, GOLD, scale=2, box=(x + 32, y + 2, 330, 20), group=group)
    plate = _plate_sprite(0, *skill.plate) if skill.plate is not None else _custom_plate(skill.name)
    if plate is not None:
        px = DETAIL.right - 10 - plate.w
        c.frame(px - 1, y - 1, plate.w + 2, plate.h + 2, GOLD_DARK)
        c.blit(plate, px, y)
    lv = view.levels.get(sid, 0)
    mx = data.max_level(view.job, sid)
    y += 27
    kind = {'active': 'ACTIVE', 'passive': 'PASSIVE', 'followup': 'FOLLOW-UP'}[skill.kind]
    w = chip(c, x, y, kind, BLACK, KIND_COLOR[skill.kind])
    c.text(x + w + 6, y + 1, f'Lv {lv} / {mx}', INK, box=(x + w + 6, y, 70, 10), group=group)
    bar(c, x + w + 76, y + 4, 120, 4, lv / mx, GOLD)
    cmd = data.command_text(view.job, sid)
    c.text(x + w + 206, y + 1, font.fit(cmd, DETAIL.right - (x + w + 216)), INK,
           box=(x + w + 206, y, DETAIL.right - (x + w + 216), 10), group=group)
    y += 14
    desc = skill.desc
    if (view.job, sid) in ((12, 49), (13, 51), (3, 8)):
        desc += ' Also usable in the air.'
    c.text(x, y, font.fit(desc, DETAIL.w - 20), INK, box=(x, y, DETAIL.w - 20, 10), group=group)
    y += font.LINE + 2
    cur_line, per_lv = data.skill_upgrade_lines(view.job, sid, lv)
    strip = Rect(x - 4, y - 2, DETAIL.w - 12, 26)
    c.fill(*strip, PANEL_LO)
    c.fill(strip.x, strip.y, 2, strip.h, GOLD_DARK)
    c.text(x + 2, y, font.fit(cur_line, DETAIL.w - 24), GOLD, box=(x + 2, y, DETAIL.w - 24, 10), group=group)
    y += font.LINE + 1
    c.text(x + 2, y, font.fit(per_lv, DETAIL.w - 24), TEAL, box=(x + 2, y, DETAIL.w - 24, 10), group=group)
    y += font.LINE + 5
    reqs = data.requirements(view.job, sid)
    if reqs:
        parts = []
        for r, need in reqs:
            have = view.levels.get(r, 0)
            mark = '\u2714' if have >= need else f'now {have}'
            parts.append(f'{data.skill(view.job, r).name} Lv {need} ({mark})')
        text = 'Requires ' + ' and '.join(parts)
        met = all(view.levels.get(r, 0) >= need for r, need in reqs)
    else:
        text, met = 'No prerequisite skills', True
    c.text(x, y, font.fit(text, DETAIL.w - 20), OK if met else LOCK, box=(x, y, DETAIL.w - 20, 10), group=group)
    y += font.LINE + 1
    if st == 'locked':
        status = 'Locked: raise the required skills first.'
    elif lv >= mx:
        status = 'Mastered.'
    elif view.points <= 0:
        status = 'No skill points left.'
    else:
        status = f'Press \u25b2 to learn. {view.points} skill point{"s" if view.points != 1 else ""} left.'
    if lv > view.base.get(sid, 0):
        status += ' \u25bc gives a point back.'
    c.text(x, y, font.fit(status, DETAIL.w - 20), DIM, box=(x, y, DETAIL.w - 20, 10), group=group)


def _keybar(scene, view):
    c = scene.c
    group = 'keys'
    window(scene, KEYBAR, group, 'panel', opaque=True, fill=PANEL_LO)
    x = KEYBAR.x + 10
    c.text(x, KEYBAR.y + 9, 'HOTKEYS', GOLD, box=(x, KEYBAR.y + 8, 52, 11), group=group)
    x += 58
    slot_w = (KEYBAR.right - 10 - x) // len(hotkeys.KEYS)
    for name, bit, sid in view.bindings.items():
        cell = c.mark(group, f'key{name}', (x, KEYBAR.y + 4, slot_w - 6, 20))
        c.fill(*cell, BLUE_DARK if sid else PANEL)
        c.frame(*cell, BLUE if sid else GOLD_DARK)
        c.fill(cell.x + 3, cell.y + 4, 12, 12, BLUE if sid else PANEL_HI)
        c.text(cell.x + 3 + (12 - font.measure(name)) // 2, cell.y + 6, name, BLACK if sid else DIM,
               shadow=None, group=group)
        label = data.skill(view.job, sid).name if sid else 'Empty'
        c.text(cell.x + 20, cell.y + 6, font.fit(label, cell.w - 24), INK if sid else FAINT,
               box=(cell.x + 20, cell.y + 5, cell.w - 24, 10), group=group)
        x += slot_w


def paint(view, strict=False, editing=False, notice=""):
    scene = Scene(strict)
    header(scene, 'SKILL TREE', view.job, view.name, 2, f'{view.points} skill pts', editing=editing)
    group = 'tree'
    window(scene, TREE, group, 'panel')
    _connectors(scene, view)
    for sid in data.class_skills(view.job):
        _node(scene, view, sid)
    _detail(scene, view)
    _keybar(scene, view)
    if notice:
        scene.c.text(255, 28, notice, GOLD, group='header')
    sel = view.selected
    hints = list(TREE_HINTS)
    if data.bindable(sel, view.job) and view.levels.get(sel, 0) > 0:
        hints.append(('S D F', 'Bind hotkey'))
    hints += [('Z', 'Confirm'), ('X', 'Status')]
    hint_bar(scene, hints)
    return scene.finish()


def navigate(job, selected, step):
    order = layout(job)[1]
    i = order.index(selected) if selected in order else 0
    return order[(i + step) % len(order)]
