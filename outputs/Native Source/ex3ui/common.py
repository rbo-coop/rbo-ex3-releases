"""Pieces shared by the creation screens."""
from . import data, font
from .theme import BLACK, DIM, FAINT, GOLD, GOLD_DARK, INK, PANEL_LO, window

STEPS = ('Name', 'Status', 'Skills', 'Confirm')

# One control scheme for both trees.
TREE_HINTS = (('\u25c4 \u25ba', 'Select'), ('\u25b2', 'Raise'), ('\u25bc', 'Lower'), ('V', 'Moves'))


def header(scene, title, job, name, step, extra='', editing=False):
    """Opaque title bar with the class, the character name and a step strip."""
    c = scene.c
    group = 'header'
    window(scene, (0, 0, 640, 40), group, 'title', opaque=True, fill=PANEL_LO)
    c.text(12, 7, title, GOLD, scale=2, box=(12, 5, 190, 20), group=group)
    who = ' \u00b7 '.join(p for p in (data.class_label(job), name, extra) if p)
    c.text(12, 27, who, DIM, box=(12, 26, 230, 11), group=group)
    if step is None:
        c.text(552, 16, 'PAUSED', GOLD, group=group)
        return
    x = 630
    steps = ('Status','Skills','Save') if editing else STEPS
    if editing:
        step -= 1
    for i in reversed(range(len(steps))):
        label = f'{i + 1} {steps[i]}'
        w = font.measure(label) + 12
        x -= w
        current = i == step
        color = BLACK if current else (INK if i < step else FAINT)
        if current:
            c.fill(x, 13, w, 15, GOLD)
        else:
            c.frame(x, 13, w, 15, GOLD_DARK)
        c.text(x + 6, 16, label, color, shadow=None, box=(x + 6, 15, w - 12, 10), group=group)
        x -= 6
        if i:
            c.text(x - 2, 16, '\u25ba', GOLD_DARK, shadow=None, group=group)
            x -= 8
    if x < 250:
        c._issue('header: step strip overlaps the title')
