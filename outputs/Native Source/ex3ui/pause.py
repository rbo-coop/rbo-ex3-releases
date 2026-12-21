"""Modern dark-gold Battle Pause Menu overlay mirroring EX3's pause state machine."""
from .theme import (
    Scene, window, hint_bar,
    GOLD, GOLD_DARK, FOCUS, INK, DIM, BLACK, PANEL_LO, PANEL_HI,
)


def original_footer(ui_style='original'):
    scene = Scene()
    tag = 'Modern' if ui_style == 'modern' else 'Original'
    hint_bar(scene, (
        ('V', 'Move List'),
        ('C', f'UI: {tag}'),
        ('Z', 'Select'),
        ('X', 'Back'),
        ('Esc', 'Resume'),
    ))
    return scene.finish()


def paint(pstate, cursor, is_arena=False, ui_style='modern', strict=False):
    """Render the Modern Battle Pause Menu for EX3 pause states 1..8.

    pstate (0xbc7af8):
      1, 2 -> PAUSED banner (Z opens menu, Esc resumes)
      3    -> 3-option menu (cursor 0xbc7b08 in 0..2)
      4..6 -> Confirmation prompt (cursor 0xbc7b08: 0=Yes, 1=No)
      7, 8 -> Closing / leaving transition
    """
    scene = Scene(strict)
    c = scene.c
    tag = 'Modern' if ui_style == 'modern' else 'Original'

    if pstate in (1, 2):
        scene.shade((0, 0, 640, 480), 0.72)
        bw, bh = 312, 112
        bx, by = (640 - bw) // 2, (456 - bh) // 2
        window(scene, (bx, by, bw, bh), 'pause', 'banner', opaque=False, focus=True)
        c.text(0, by + 18, 'PAUSED', GOLD, scale=2, box=(bx + 12, by + 16, bw - 24, 22), align='center', group='pause')
        c.hline(bx + 24, by + 46, bw - 48, GOLD_DARK)
        c.text(0, by + 58, 'Press Z to open pause menu', INK, box=(bx + 12, by + 56, bw - 24, 14), align='center', group='pause')
        c.text(0, by + 78, f'UI Style: {tag}   (C to switch)', DIM, box=(bx + 12, by + 76, bw - 24, 14), align='center', group='pause')
        hint_bar(scene, (
            ('Z', 'Menu'),
            ('V', 'Move List'),
            ('C', f'UI: {tag}'),
            ('Esc', 'Resume'),
        ))
        return scene.finish()

    if pstate == 3:
        scene.shade((0, 0, 640, 480), 0.68)
        options = (
            'Return to Arena List' if is_arena else 'Return to Tavern',
            'Return to Title',
            'Exit Game',
        )
        bw, bh = 304, 198
        bx, by = (640 - bw) // 2, (456 - bh) // 2
        window(scene, (bx, by, bw, bh), 'pause', 'menu', opaque=False, focus=True)
        c.text(0, by + 16, 'PAUSE MENU', GOLD, scale=2, box=(bx + 12, by + 14, bw - 24, 22), align='center', group='pause')
        c.hline(bx + 20, by + 44, bw - 40, GOLD_DARK)
        y = by + 56
        for i, label in enumerate(options):
            sel = (i == cursor)
            if sel:
                c.fill(bx + 20, y, bw - 40, 26, GOLD)
                c.text(0, y + 7, label, BLACK, shadow=None, box=(bx + 24, y + 6, bw - 48, 14), align='center', group='pause')
            else:
                c.fill(bx + 20, y, bw - 40, 26, PANEL_HI)
                c.frame(bx + 20, y, bw - 40, 26, GOLD_DARK)
                c.text(0, y + 7, label, INK, box=(bx + 24, y + 6, bw - 48, 14), align='center', group='pause')
            y += 34
        c.text(0, by + bh - 24, f'UI Style: {tag}   (Press C to switch)', DIM, box=(bx + 12, by + bh - 26, bw - 24, 14), align='center', group='pause')
        hint_bar(scene, (
            ('▲ ▼', 'Move'),
            ('Z', 'Select'),
            ('V', 'Move List'),
            ('C', f'UI: {tag}'),
            ('X', 'Back'),
        ))
        return scene.finish()

    if pstate in (4, 5, 6):
        scene.shade((0, 0, 640, 480), 0.66)
        prompts = {
            4: 'Return to Arena List?' if is_arena else 'Return to Tavern?',
            5: 'Return to Title Screen?',
            6: 'Exit Ragnarok Battle Offline?',
        }
        bw, bh = 324, 142
        bx, by = (640 - bw) // 2, (456 - bh) // 2
        window(scene, (bx, by, bw, bh), 'pause', 'confirm', opaque=False, focus=True)
        c.text(0, by + 16, 'CONFIRM', GOLD, scale=2, box=(bx + 12, by + 14, bw - 24, 22), align='center', group='pause')
        c.hline(bx + 20, by + 44, bw - 40, GOLD_DARK)
        c.text(0, by + 58, prompts[pstate], INK, box=(bx + 16, by + 56, bw - 32, 14), align='center', group='pause')
        btn_w, btn_h = 116, 28
        gap = 20
        x0 = bx + (bw - (btn_w * 2 + gap)) // 2
        by_btn = by + 92
        for idx, lbl in enumerate(('Yes', 'No')):
            rx = x0 + idx * (btn_w + gap)
            sel = (cursor == idx)
            if sel:
                c.fill(rx, by_btn, btn_w, btn_h, FOCUS)
                c.text(0, by_btn + 8, lbl, BLACK, shadow=None, box=(rx + 4, by_btn + 6, btn_w - 8, 16), align='center', group='pause')
            else:
                c.fill(rx, by_btn, btn_w, btn_h, PANEL_HI)
                c.frame(rx, by_btn, btn_w, btn_h, GOLD_DARK)
                c.text(0, by_btn + 8, lbl, INK, box=(rx + 4, by_btn + 6, btn_w - 8, 16), align='center', group='pause')
        hint_bar(scene, (
            ('◄ ►', 'Choose'),
            ('Z', 'Confirm'),
            ('X', 'Cancel'),
            ('Esc', 'Resume'),
        ))
        return scene.finish()

    # Transition states (7 closing / 8 leaving): keep subtle dim so there is no flash.
    scene.shade((0, 0, 640, 480), 0.78)
    return scene.finish()
