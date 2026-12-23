"""In-game tavern-styled Online Mode, Waiting Room, and Lobby Browser UI."""
from .theme import Scene, window, hint_bar, GOLD, GOLD_DARK, DIM, INK, OK, BLACK, PANEL_LO

JOB_NAMES = {
    2: 'Swordman', 3: 'Swordman', 4: 'Archer', 5: 'Archer',
    6: 'Magician', 7: 'Magician', 8: 'Merchant', 9: 'Merchant',
    10: 'Acolyte', 11: 'Acolyte', 12: 'Thief', 13: 'Thief',
    14: 'Doppelganger', 15: 'Kafra', 16: 'Bongun', 17: 'Munak',
}


def title_hint(online_mode='', code='', mod='Cmd'):
    scene = Scene()
    c = scene.c
    if online_mode:
        tag = 'ONLINE' if online_mode == 'online' else 'LAN'
        label = f'{tag} · {code} · {mod}+I: Invite · C: Controls' if code else f'{tag} · {mod}+I: Invite · C: Controls'
    else:
        label = 'C / F2: Controls · Utility: UI Style'
    w = min(500, max(108, len(label) * 7 + 24))
    window(scene, (10, 446, w, 24), 'mp_hint', 'pill', opaque=False)
    c.text(20, 453, label, GOLD, box=(18, 452, w - 16, 12), group='mp_hint')
    return scene.finish()


def paint_menu(items, cursor, online_mode='', status_msg='', clipboard_preview='', title_override=''):
    scene = Scene()
    c = scene.c
    scene.shade((0, 0, 640, 480), 0.72)
    bw = 276
    bh = 74 + len(items) * 32 + (18 if status_msg else 0)
    bx = (640 - bw) // 2
    by = (460 - bh) // 2
    window(scene, (bx, by, bw, bh), 'mp', 'panel', opaque=False, focus=True)
    title = title_override or ('ONLINE MODE' if not online_mode else ('ONLINE ROOM' if online_mode == 'online' else 'LAN ROOM'))
    c.text(0, by + 16, title, GOLD, scale=2, box=(bx + 12, by + 14, bw - 24, 22), align='center', group='mp')
    y = by + 50
    for i, label in enumerate(items):
        if isinstance(label, tuple):
            label = label[0]
        sel = (i == cursor)
        if sel:
            c.fill(bx + 18, y, bw - 36, 24, GOLD)
            c.text(0, y + 6, label, BLACK, shadow=None, box=(bx + 20, y + 5, bw - 40, 14), align='center', group='mp')
        else:
            c.frame(bx + 18, y, bw - 36, 24, GOLD_DARK)
            c.text(0, y + 6, label, INK, box=(bx + 20, y + 5, bw - 40, 14), align='center', group='mp')
        y += 32
    if status_msg:
        col = OK if status_msg.startswith(('Opening', 'Copied', 'Connected', 'Left')) else GOLD
        c.text(0, by + bh - 20, status_msg[:44], col, box=(bx + 10, by + bh - 21, bw - 20, 12), align='center', group='mp')
    hint_bar(scene, (('Up/Down', 'Move'), ('Z', 'Select'), ('X / Esc', 'Back')))
    return scene.finish()


def paint_text_prompt(title, value, mask=False, status_msg=''):
    scene = Scene()
    c = scene.c
    scene.shade((0, 0, 640, 480), 0.65)
    bw, bh = 300, 134 + (18 if status_msg else 0)
    bx, by = (640 - bw) // 2, (460 - bh) // 2
    window(scene, (bx, by, bw, bh), 'mp', 'panel', opaque=True, fill=PANEL_LO)
    c.text(0, by + 16, title, GOLD, scale=2, box=(bx + 12, by + 14, bw - 24, 22), align='center', group='mp')
    c.fill(bx + 20, by + 54, bw - 40, 28, BLACK)
    c.frame(bx + 20, by + 54, bw - 40, 28, GOLD)
    shown = ('*' * len(value) if mask else value) + '_'
    c.text(bx + 30, by + 62, shown[:30], INK, box=(bx + 28, by + 60, bw - 56, 16), group='mp')
    if status_msg:
        c.text(0, by + bh - 34, status_msg[:44], GOLD, box=(bx + 12, by + bh - 35, bw - 24, 12), align='center', group='mp')
    c.text(0, by + bh - 18, 'Enter: OK   Esc: Cancel', DIM, box=(bx + 12, by + bh - 19, bw - 24, 12), align='center', group='mp')
    return scene.finish()


def paint_create_room(name, password, is_public, cursor, status_msg=''):
    scene = Scene()
    c = scene.c
    scene.shade((0, 0, 640, 480), 0.72)
    bw, bh = 310, 244 + (16 if status_msg else 0)
    bx, by = (640 - bw) // 2, (460 - bh) // 2
    window(scene, (bx, by, bw, bh), 'mp', 'panel', opaque=False, focus=True)
    c.text(0, by + 16, 'CREATE ROOM', GOLD, scale=2, box=(bx + 12, by + 14, bw - 24, 22), align='center', group='mp')
    rows = [
        f'Name: {name or "EX3 Room"}',
        f'Password: {"*" * len(password) if password else "None"}',
        f'Visibility: {"Public" if is_public else "Private"}',
        'Create',
        'Back',
    ]
    y = by + 52
    for i, label in enumerate(rows):
        sel = (i == cursor)
        if sel:
            c.fill(bx + 18, y, bw - 36, 26, GOLD)
            c.text(bx + 28, y + 7, label[:36], BLACK, shadow=None, box=(bx + 26, y + 6, bw - 52, 14), group='mp')
        else:
            c.frame(bx + 18, y, bw - 36, 26, GOLD_DARK)
            c.text(bx + 28, y + 7, label[:36], INK, box=(bx + 26, y + 6, bw - 52, 14), group='mp')
        y += 33
    if status_msg:
        c.text(0, by + bh - 20, status_msg[:44], GOLD, box=(bx + 12, by + bh - 21, bw - 24, 12), align='center', group='mp')
    hint_bar(scene, (('Up/Down', 'Move'), ('Z', 'Edit / Select'), ('X', 'Back')))
    return scene.finish()


def paint_waiting_room(info, actions, cursor, status_msg=''):
    """info: dict(title, code, locked, online_mode, party=[{slot,name,job,lv,status}])"""
    scene = Scene()
    c = scene.c
    scene.shade((0, 0, 640, 480), 0.72)
    bw = 380
    bh = 186 + len(actions) * 30 + (18 if status_msg else 0)
    bx = (640 - bw) // 2
    by = max(18, (460 - bh) // 2)
    window(scene, (bx, by, bw, bh), 'mp', 'panel', opaque=False, focus=True)
    title = info.get('title') or 'WAITING ROOM'
    c.text(0, by + 14, title[:22].upper(), GOLD, scale=2, box=(bx + 14, by + 12, bw - 28, 22), align='center', group='mp')
    tags = []
    if info.get('code'):
        tags.append(f'CODE: {info["code"]}')
    elif info.get('online_mode') == 'online':
        tags.append('ONLINE')
    else:
        tags.append('LAN')
    if info.get('locked'):
        tags.append('LOCKED')
    if info.get('has_password'):
        tags.append('PW')
    if info.get('code'):
        tags.append('PUBLIC' if info.get('is_public', True) else 'PRIVATE')
    c.text(0, by + 40, '   ·   '.join(tags), DIM, box=(bx + 14, by + 39, bw - 28, 12), align='center', group='mp')

    y = by + 60
    party = info.get('party') or []
    for slot_idx in (1, 2, 3):
        p = next((x for x in party if x.get('slot') == slot_idx), None)
        c.fill(bx + 18, y, bw - 36, 28, BLACK)
        c.frame(bx + 18, y, bw - 36, 28, GOLD_DARK)
        if p and p.get('name'):
            job = JOB_NAMES.get(p.get('job'), '')
            lv = f' Lv.{p["lv"]}' if p.get('lv') and slot_idx > 1 else ''
            left = f'P{slot_idx}  {p["name"]}' + (f' ({job}{lv})' if job and slot_idx > 1 else '')
            st = str(p.get('status', '')).capitalize()
            st_col = OK if st == 'Ready' else GOLD
            c.text(bx + 28, y + 8, left[:34], INK, box=(bx + 26, y + 7, 235, 14), group='mp')
            c.text(0, y + 8, st[:12], st_col, box=(bx + bw - 122, y + 7, 94, 14), align='right', group='mp')
        else:
            c.text(bx + 28, y + 8, f'P{slot_idx}  Empty', DIM, box=(bx + 26, y + 7, 200, 14), group='mp')
        y += 33

    y += 10
    for i, label in enumerate(actions):
        sel = (i == cursor)
        if sel:
            c.fill(bx + 54, y, bw - 108, 24, GOLD)
            c.text(0, y + 6, label, BLACK, shadow=None, box=(bx + 56, y + 5, bw - 112, 14), align='center', group='mp')
        else:
            c.frame(bx + 54, y, bw - 108, 24, GOLD_DARK)
            c.text(0, y + 6, label, INK, box=(bx + 56, y + 5, bw - 112, 14), align='center', group='mp')
        y += 30

    if status_msg:
        col = OK if status_msg.startswith(('Copied', 'Room')) else GOLD
        c.text(0, by + bh - 20, status_msg[:50], col, box=(bx + 12, by + bh - 21, bw - 24, 12), align='center', group='mp')
    hint_bar(scene, (('Up/Down', 'Move'), ('Z', 'Select'), ('Cmd+I', 'Invite'), ('X', 'Title')))
    return scene.finish()


def paint_lobby_browser(rooms, cursor, status_msg='', loading=False):
    scene = Scene()
    c = scene.c
    scene.shade((0, 0, 640, 480), 0.6)
    bw, bh = 468, 326
    bx, by = (640 - bw) // 2, (460 - bh) // 2
    window(scene, (bx, by, bw, bh), 'mp', 'panel', opaque=True, fill=PANEL_LO)
    c.text(0, by + 16, 'LOBBIES', GOLD, scale=2, box=(bx + 14, by + 14, bw - 28, 22), align='center', group='mp')
    # Rows: up to 6 rooms + Refresh + Enter Code + Back
    visible = rooms[:6]
    actions = [('room', r) for r in visible] + [('act', 'Enter Code'), ('act', 'Refresh'), ('act', 'Back')]
    y = by + 50
    if loading and not visible:
        c.text(0, y + 8, 'Loading...', DIM, box=(bx + 16, y + 6, bw - 32, 14), align='center', group='mp')
        y += 32
    elif not visible:
        c.text(0, y + 8, 'No open rooms.', DIM, box=(bx + 16, y + 6, bw - 32, 14), align='center', group='mp')
        y += 32
    for i, (kind, val) in enumerate(actions):
        sel = (i == cursor)
        if kind == 'room':
            name = str(val.get('name', 'Room'))[:22]
            if val.get('hasPassword'):
                name += ' [PW]'
            meta = f'{val.get("players", 1)}/{val.get("max", 3)}'
            if val.get('locked'):
                meta += ' LOCK'
            pms = val.get('ping_ms')
            if pms is None:
                ptxt, pcol = '...', DIM
            elif pms < 0:
                ptxt, pcol = '--', DIM
            else:
                ptxt = f'{pms}ms'
                pcol = OK if pms <= 100 else (GOLD if pms <= 220 else b'\x6b\x6b\xff\xff')
            if sel:
                c.fill(bx + 18, y, bw - 36, 24, GOLD)
                c.text(bx + 28, y + 6, name, BLACK, shadow=None, box=(bx + 26, y + 5, 220, 14), group='mp')
                c.text(0, y + 6, ptxt, BLACK, shadow=None, box=(bx + bw - 190, y + 5, 58, 14), align='right', group='mp')
                c.text(0, y + 6, meta, BLACK, shadow=None, box=(bx + bw - 126, y + 5, 98, 14), align='right', group='mp')
            else:
                c.frame(bx + 18, y, bw - 36, 24, GOLD_DARK)
                c.text(bx + 28, y + 6, name, INK, box=(bx + 26, y + 5, 220, 14), group='mp')
                c.text(0, y + 6, ptxt, pcol, box=(bx + bw - 190, y + 5, 58, 14), align='right', group='mp')
                c.text(0, y + 6, meta, DIM, box=(bx + bw - 126, y + 5, 98, 14), align='right', group='mp')
        else:
            if sel:
                c.fill(bx + 80, y, bw - 160, 24, GOLD)
                c.text(0, y + 6, val, BLACK, shadow=None, box=(bx + 82, y + 5, bw - 164, 14), align='center', group='mp')
            else:
                c.frame(bx + 80, y, bw - 160, 24, GOLD_DARK)
                c.text(0, y + 6, val, INK, box=(bx + 82, y + 5, bw - 164, 14), align='center', group='mp')
        y += 28
    if status_msg:
        col = OK if status_msg.startswith('Opening') else GOLD
        c.text(0, by + bh - 20, status_msg[:54], col, box=(bx + 12, by + bh - 21, bw - 24, 12), align='center', group='mp')
    hint_bar(scene, (('Up/Down', 'Move'), ('Z', 'Select'), ('X / Esc', 'Back')))
    return scene.finish()
