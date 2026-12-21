"""Name entry and confirmation screens of the creation flow."""
from . import data, font, icons
from .common import header
from .theme import (BLACK, BLUE, DIM, FAINT, FOCUS, GOLD, GOLD_DARK, INK, OK, PANEL_LO,
                    Scene, hint_bar, window)


def paint_name(job, typed, strict=False):
    scene = Scene(strict)
    header(scene, 'NEW CHARACTER', job, '', 0)
    c = scene.c
    box = window(scene, (120, 150, 400, 140), 'name', 'dialog', opaque=True, focus=True)
    c.text(0, box.y + 14, data.class_label(job), GOLD, box=box.inset(10), align='center', group='name')
    c.text(0, box.y + 32, 'Name your character', INK, scale=2, box=box.inset(10), align='center', group='name')
    field = c.mark('name', 'field', (box.x + 90, box.y + 64, 220, 28))
    c.fill(*field, PANEL_LO)
    c.frame(*field, FOCUS)
    c.text(0, field.y + 5, (typed or '') + '_', INK, scale=2, box=field.inset(4), align='center', group='name')
    c.text(0, box.y + 100, 'Up to 7 letters or digits', DIM, box=box.inset(10), align='center', group='name')
    c.text(0, box.y + 116, 'Esc or Delete on empty returns to party setup', FAINT,
           box=box.inset(10), align='center', group='name')
    hint_bar(scene, [('A-Z 0-9', 'Type'), ('Delete', 'Erase'), ('Return', 'Accept'), ('Esc', 'Back')])
    return scene.finish()


def paint_confirm(job, name, values, levels, bindings, strict=False, editing=False, bonus=None):
    """values: six base stats; levels: sid -> level; bonus: optional six job-level bonus stats."""
    scene = Scene(strict)
    header(scene, 'CONFIRM', job, name, 3, editing=editing)
    c = scene.c
    group = 'confirm'
    panel = window(scene, (60, 56, 520, 330), group, 'panel', opaque=True)
    c.text(0, panel.y + 12, name or 'Your character', GOLD, scale=2, box=panel.inset(12), align='center', group=group)
    c.text(0, panel.y + 34, data.class_label(job), DIM, box=panel.inset(12), align='center', group=group)
    bvals = bonus if bonus and len(bonus) == 6 else (0, 0, 0, 0, 0, 0)
    for i, stat in enumerate(data.STATS):
        cell = c.mark(group, f'stat{i}', (panel.x + 22 + i * 80, panel.y + 52, 72, 34))
        c.fill(*cell, PANEL_LO)
        c.frame(*cell, GOLD_DARK)
        top_lbl = f'{stat} +{bvals[i]}' if bvals[i] > 0 else stat
        c.text(0, cell.y + 4, top_lbl, OK if bvals[i] > 0 else DIM, shadow=None, box=cell, align='center', group=group)
        c.text(0, cell.y + 15, str(values[i] + bvals[i]), INK, scale=2, box=cell, align='center', group=group)
    c.text(panel.x + 22, panel.y + 98, 'SKILLS', GOLD, box=(panel.x + 22, panel.y + 97, 80, 10), group=group)
    learned = [sid for sid in data.class_skills(job) if levels.get(sid, 0) > 0]
    for n, sid in enumerate(learned[:12]):
        col, row = n % 2, n // 2
        x = panel.x + 22 + col * 242
        y = panel.y + 112 + row * 30
        sk = data.skill(job, sid)
        c.blit(icons.icon(sid, sk.kind != 'active', job=job), x, y)
        label = f'{sk.name}  Lv {levels[sid]}'
        key = bindings.key_for(sid)
        c.text(x + 30, y + 8, font.fit(label, 170), INK, box=(x + 30, y + 7, 170, 10), group=group)
        if key:
            c.fill(x + 206, y + 6, 13, 13, BLUE)
            c.text(x + 209, y + 8, key, BLACK, shadow=None, group=group)
    if not learned:
        c.text(panel.x + 22, panel.y + 114, 'No skills learned yet.', FAINT, group=group)
    c.text(0, panel.bottom - 26, 'Save changes to this build?' if editing else 'Create this character?', OK, box=panel.inset(12), align='center', group=group)
    hint_bar(scene, [('Z', 'Save build' if editing else 'Create character'), ('X', 'Back to skill tree')])
    return scene.finish()
