"""Modern dark-gold Tavern Hub menu overlay over the live animated tavern room."""
from . import data
from .theme import (
    Scene, window, hint_bar,
    GOLD, GOLD_DARK, FOCUS, INK, DIM, BLACK, PANEL_LO, PANEL_HI,
)

_ACTION_LABELS = {
    0: 'Deploy to Stage',
    1: 'Check Status',
    2: 'Return to Title',
}

_ACTION_DESCS = {
    0: 'Open the world map and head out to your next battle.',
    1: 'Edit stats & skills, bind S/D/F hotkeys, and view Move Guide.',
    2: 'Save your progress and return to the Title Screen.',
}


def paint(actions, cursor, confirm=False, char_name='', job_id=2, level=1, is_arena=False, ui_style='modern', strict=False):
    """Render the Modern Tavern Hub menu & bottom dialogue panel over the live tavern."""
    scene = Scene(strict)
    c = scene.c

    # Compact top-left character nameplate (keeps center & right of the animated tavern clear)
    cls_name = data.class_label(job_id) if job_id in data.JOBS else 'Adventurer'
    hdr_w = 240
    window(scene, (14, 14, hdr_w, 52), 'tavern', 'header', opaque=False)
    c.text(26, 22, (char_name or cls_name)[:16], GOLD, scale=2, box=(24, 20, hdr_w - 22, 22), group='tavern')
    c.text(26, 46, f'{cls_name}   ·   Lv {max(1, int(level))}', INK, box=(24, 44, hdr_w - 22, 14), group='tavern')

    # Left-side Tavern command panel
    items = list(actions) if actions else [0, 1, 2]
    mw = 216
    mh = 42 + len(items) * 32
    mx, my = 14, 76
    window(scene, (mx, my, mw, mh), 'tavern', 'menu', opaque=False, focus=not confirm, title='TAVERN')
    y = my + 20
    cur_idx = max(0, min(cursor, len(items) - 1)) if items else 0
    for i, act_id in enumerate(items):
        if act_id == 0 and is_arena:
            label = 'Enter Arena'
        else:
            label = _ACTION_LABELS.get(act_id, f'Option {act_id + 1}')
        sel = (i == cur_idx) and not confirm
        if sel:
            c.fill(mx + 14, y, mw - 28, 25, GOLD)
            c.text(mx + 22, y + 6, label, BLACK, shadow=None, box=(mx + 20, y + 5, mw - 40, 14), group='tavern')
        else:
            c.fill(mx + 14, y, mw - 28, 25, PANEL_HI if (i == cur_idx) else PANEL_LO)
            c.frame(mx + 14, y, mw - 28, 25, FOCUS if (i == cur_idx) else GOLD_DARK)
            c.text(mx + 22, y + 6, label, GOLD if (i == cur_idx) else INK, box=(mx + 20, y + 5, mw - 40, 14), group='tavern')
        y += 32

    # Bottom RPG dialogue / confirmation box (translucent so the warm tavern remains visible)
    bx, by, bw, bh = 14, 384, 612, 64
    window(scene, (bx, by, bw, bh), 'tavern', 'dialog', opaque=False, focus=confirm)
    if confirm:
        c.text(bx + 18, by + 14, 'Return to the Title Screen?', GOLD, scale=2, box=(bx + 16, by + 12, bw - 32, 20), group='tavern')
        c.text(bx + 18, by + 38, 'Your character progress is saved.   Press Z to confirm or X to cancel.', INK, box=(bx + 16, by + 36, bw - 32, 16), group='tavern')
        hint_bar(scene, (('Z', 'Confirm Title'), ('X', 'Cancel')))
    else:
        cur_act = items[cur_idx] if items else 0
        title_line = ('Enter Arena' if (cur_act == 0 and is_arena) else _ACTION_LABELS.get(cur_act, 'Tavern'))
        desc = (
            'Choose an Arena trial and test your build.' if (cur_act == 0 and is_arena)
            else _ACTION_DESCS.get(cur_act, '')
        )
        c.text(bx + 18, by + 13, title_line, GOLD, box=(bx + 16, by + 11, bw - 32, 14), group='tavern')
        c.text(bx + 18, by + 33, desc, INK, box=(bx + 16, by + 31, bw - 32, 22), group='tavern')
        tag = 'Modern' if ui_style == 'modern' else 'Original'
        hint_bar(scene, (('▲ ▼', 'Move'), ('Z', 'Select'), ('C', f'UI: {tag}')))

    return scene.finish()
