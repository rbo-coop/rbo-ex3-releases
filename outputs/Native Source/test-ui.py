"""Unit tests for the ex3ui package. No emulator needed.

  /opt/homebrew/bin/python3 "outputs/Native Source/test-ui.py"

Layout runs every screen for all 12 class/gender jobs in strict mode, where any
truncated or off-screen text raises. Snapshots go to work/ui-verify/unit-*.png."""
import random, struct, sys, tempfile, time, zlib
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import ex3ui  # noqa: E402
from ex3ui import creation, data, hotkeys, icons, party, saves, skills, status  # noqa: E402

work = here.parents[1] / 'work'
shots = work / 'ui-verify'
shots.mkdir(parents=True, exist_ok=True)
failures = []


def check(ok, what):
    if not ok:
        failures.append(what)
        print('FAIL:', what)
    return ok


def section(name):
    print(f'-- {name}')


# A busy backdrop: bright noise and stripes, the worst case for legibility.
rng = random.Random(7)
BACKDROP = bytearray(rng.getrandbits(8) for _ in range(640 * 480 * 4))
for y in range(0, 480, 16):
    BACKDROP[y * 2560:(y + 2) * 2560] = b'\xf0\xf0\xf0\xff' * 1280
BACKDROP[3::4] = b'\xff' * (640 * 480)
BACKDROP = bytes(BACKDROP)
PORTRAITS = {job: party.crop_portrait(BACKDROP) for job in data.JOBS}


def compose(scene):
    buf = bytearray(BACKDROP)
    ex3ui.present(buf, scene)
    return buf


def png(buf, path):
    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body))
    rgb = bytearray(640 * 480 * 3)
    for j in range(3):
        rgb[j::3] = buf[2 - j::4]
    lines = b''.join(b'\0' + rgb[i:i + 1920] for i in range(0, len(rgb), 1920))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 640, 480, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(lines)) + chunk(b'IEND', b''))


def legible(buf, rect):
    """(text pixels, contrast) of a node: pixels well above its fill, and how far above."""
    lum = []
    for y in range(rect.y + 1, rect.bottom - 1):
        row = buf[(y * 640 + rect.x + 1) * 4:(y * 640 + rect.right - 1) * 4]
        lum += [(299 * row[i + 2] + 587 * row[i + 1] + 114 * row[i]) // 1000 for i in range(0, len(row), 4)]
    lum.sort()
    fill = lum[len(lum) // 2]
    ink = sum(1 for v in lum if v >= fill + 80)
    return ink, lum[-1] - fill


def strict(build, what):
    try:
        return build()
    except AssertionError as e:
        check(False, f'{what}: {e}')


# ---------------------------------------------------------------------------
section('data integrity')
# test-ui-rules.py checks these tables against the game itself.
for job in data.JOBS:
    base, rules = data.tree(job)
    check(all(s in rules for s in base), f'job {job}: starting skills are in the tree')
    seen = set()
    for sid in data.class_skills(job):
        s = data.skill(job, sid)
        if not check(s is not None, f'job {job}: skill {sid} has data'):
            continue
        check(bool(s.name) and bool(s.desc) and (s.plate is not None or data.is_secret(job)), f'{s.name}: name, description and plate')
        icon_map = icons.SECRET_ICONS.get(job, icons.ICONS)
        check(sid in icon_map, f'{s.name}: has an icon')
        sprite = icons.icon(sid, s.kind != 'active', job=job)
        check(sprite.w == icons.SIZE and sum(len(r[2]) for r in sprite.runs) > 200, f'{s.name}: icon is drawn')
        motif = icon_map[sid][:2]
        check(motif not in seen, f'job {job}: {s.name} icon is distinct')
        seen.add(motif)
        for r, _ in data.requirements(job, sid):
            check(r in rules, f'{s.name}: requirement {r} is in the same tree')
        if data.bindable(sid, job):
            check(bool(hotkeys.macro(job, sid)), f'job {job}: {s.name} has a hotkey macro')
            check(data.command_text(job, sid), f'{s.name}: command text')
        mx = data.max_level(job, sid)
        for lv in (0, 1, mx):
            cur, per = data.skill_upgrade_lines(job, sid, lv)
            check(bool(cur) and bool(per), f'job {job}: {s.name} Lv {lv} has upgrade tooltip')
            check(ex3ui.font.measure(cur) <= skills.DETAIL.w - 24 and ex3ui.font.measure(per) <= skills.DETAIL.w - 24,
                  f'job {job}: {s.name} Lv {lv} upgrade tooltip fits width')
    pos, order, rows = skills.layout(job)
    check(sorted(order) == data.class_skills(job), f'job {job}: every skill is a navigable node')
for job in data.JOBS:
    for u in data.unlocks(job):
        check(all(0 <= s < 6 and t in data.THRESHOLDS for s, t in u.stats), f'job {job}: {u.key} on the grid')
        check(u.skill is None or u.skill[0] in data.tree(job)[1], f'job {job}: {u.key} skill in tree')
check([data.stat_cost(v) for v in (0, 9, 10, 39, 40)] == [2, 2, 3, 5, 6], 'stat cost is 2 + value // 10')

# ---------------------------------------------------------------------------
section('saves and hotkeys')
with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    blob = bytes(range(256)) * 6 + bytes(0x66c - 1536)
    decoded = []

    def decode(path, job):
        decoded.append(path.name)
        return ('HERO', 12, (5, 1, 1, 1, 9, 1))
    sl = saves.SaveSlots(tmp, decode)
    check(sl.first_used(2) is None and not sl.exists(2, 1), 'empty profile has no slots')
    (tmp / 'class-2.sv4').write_bytes(blob)
    (tmp / 'class-2.hotkeys').write_text('{"512": 10}')
    check(sl.exists(2, 1) and not sl.exists(2, 2), 'legacy class-2.sv4 reads as slot 1 only')
    info = sl.info(2, 1)
    check(info.legacy and info.name == 'HERO' and info.level == 12, 'legacy slot summary')
    sl.info(2, 1)
    check(decoded == ['class-2.sv4'], 'slot summaries are cached')
    check(sl.load_hotkeys(2, 1) == {512: 10}, 'legacy hotkeys read as slot 1')
    check(sl.read_record(2, 1) == blob, 'record read')
    sl.write_atomic(sl.path(2, 1), blob[::-1])
    check(sl.source(2, 1).name == 'class-2-s1.sv4' and not sl.info(2, 1).legacy, 'slot file takes over from legacy')
    check(sl.read_record(2, 1) == blob[::-1], 'slot write and read round trip')
    sl.write_atomic(sl.path(2, 3), blob)
    check(sl.first_used(2) == 1 and sl.exists(2, 3) and not sl.exists(2, 2), 'three independent slots')
    sl.save_hotkeys(2, 3, {0x400: 8})
    check(sl.load_hotkeys(2, 3) == {0x400: 8} and sl.load_hotkeys(2, 1) == {512: 10}, 'hotkeys persist per slot')
    sl.save_hotkeys(4, 1, {0x200: 15}, legacy=True)
    check((tmp / 'class-4.hotkeys').is_file() and sl.load_hotkeys(4, 1) == {0x200: 15}, 'slotless hosts write legacy hotkeys')
    (tmp / 'class-2-s2.hotkeys').write_text('not json')
    check(sl.load_hotkeys(2, 2) == {}, 'a corrupt hotkey file reads as empty')
    (tmp / 'class-5-s1.sv4').write_bytes(b'short')
    try:
        sl.read_record(5, 1)
        check(False, 'short save is rejected')
    except ValueError:
        pass
    check(not list(tmp.glob('tmp*')), 'atomic writes leave no temp files')

b = hotkeys.Bindings({0x200: 10, 0x400: 99, 0x1000: 8})
check(b.map == {0x200: 10}, 'bindings drop unknown keys and skills')
check(b.toggle(0x400, 10) and b.map == {0x400: 10}, 'binding a skill to a new key moves it')
check(not b.toggle(0x400, 10) and b.map == {}, 'pressing the same key again unbinds')
b.toggle(0x200, 8)
b.toggle(0x800, 10)
levels = [0] * 300
levels[10] = 1
b.prune(levels)
check(b.map == {0x800: 10}, 'unlearned skills lose their binding')

seq = hotkeys.macro(2, 8, False)   # Bash 236B
check([s[0] for s in seq] == [8, 9, 1, 33, 0], f'Bash facing right is down, down-forward, forward+X: {seq}')
mirrored = hotkeys.macro(2, 8, True)
check([s[0] for s in mirrored] == [8, 10, 2, 34, 0], 'facing left mirrors the motion')
check([s[0] for s in hotkeys.macro(2, 10)] == [8, 0, 8, 40, 0], 'repeated directions get a neutral gap')
spell = next(sid for sid in data.class_skills(6) if (data.command(6, sid) or ' ')[0] == '*')
check(hotkeys.macro(6, spell)[:2] == [(128, hotkeys.PRESS), (0, hotkeys.CHANT)], 'spells chant with V first')
check(hotkeys.macro(2, 5) == [] and hotkeys.macro(2, 3) == [], 'passives and follow-ups have no macro')

player = hotkeys.MacroPlayer()
binds = hotkeys.Bindings({0x200: 8})
out = [player.feed(0x200, binds, 2, False)] + [player.feed(0x200 | 0x100, binds, 2, False) for _ in range(20)]
check(player.fired == [8], 'S starts the bound macro once while held')
check(not any(v & hotkeys.MASK for v in out), 'hotkey bits never reach the game')
check(any(v & 0x100 for v in out), 'pause still works while a macro plays')
expect = [bits for bits, ticks in hotkeys.macro(2, 8) for _ in range(ticks)]
check(out[0] == expect[0] and [v & ~0x100 for v in out[1:len(expect)]] == expect[1:], 'the macro plays tick by tick')
player.reset()
check(player.feed(0x200, binds, 2, False, learned=lambda sid: False) == 0 and player.fired == [8],
      'unlearned skills do not fire')

# ---------------------------------------------------------------------------
section('layout: every job, every screen, strict')
LONG = 'WWWWWWW'
tmp = Path(tempfile.mkdtemp())
for job in data.JOBS:
    for slot in (1, 3):
        (tmp / f'class-{job}-s{slot}.sv4').write_bytes(bytes(0x66c))
slot_set = saves.SaveSlots(tmp, lambda path, job: (LONG, 99, (99,) * 6))
timings = {}


def timed(name, build):
    t = time.perf_counter()
    scene = build()
    built = (time.perf_counter() - t) * 1000
    frame = bytearray(BACKDROP)
    t = time.perf_counter()
    for _ in range(10):
        ex3ui.present(frame, scene)
    timings.setdefault(name, []).append((built, (time.perf_counter() - t) * 100))
    return scene


for job in data.JOBS:
    others = [j for j in data.JOBS if j != job]
    for rows in ([(job, 1)], [(job, 1), (others[0], 2)], [(job, 2), (job, 1), (others[5], 3)]):
        m = party.PartySetup(slot_set, job)
        for i, (j, s) in enumerate(rows):
            m.rows[i] = {'job': j, 'slot': s}
        for f in range(len(m.fields())):
            m.focus = f
            strict(lambda: timed('party', lambda: party.paint(m, PORTRAITS, strict=True)), f'party job {job} rows {rows} focus {f}')
        strict(lambda: party.paint_name(m, len(rows) - 1, LONG, PORTRAITS, strict=True), f'party name job {job}')
    strict(lambda: creation.paint_name(job, LONG, strict=True), f'name job {job}')

    sids = data.class_skills(job)
    maxed = {s: data.max_level(job, s) for s in sids}
    binds = hotkeys.Bindings(dict(zip((0x200, 0x400, 0x800), [s for s in sids if data.bindable(s, job)])))
    strict(lambda: creation.paint_confirm(job, LONG, (99,) * 6, maxed, binds, strict=True), f'confirm job {job}')

    for values in ((1,) * 6, (41, 1, 20, 10, 40, 99)):
        for focus in range(6):
            view = status.StatusView(job, LONG, values, 1234, focus, maxed)
            strict(lambda: timed('status', lambda: status.paint(view, strict=True)), f'status job {job} focus {focus}')
    rects = status.node_rects(job)
    grid = status.GRID.inset(4)
    for key, r in rects.items():
        check(grid.contains(r), f'status job {job}: {key} inside the grid')
        check(r.y >= status.ROW_TOP - 4, f'status job {job}: {key} below the column headers')
    keys = list(rects)
    for i, a in enumerate(keys):
        for k in keys[i + 1:]:
            check(not rects[a].overlaps(rects[k]), f'status job {job}: {a} and {k} do not overlap')

    tree = skills.TREE.inset(3)
    node = {s: skills.node_rect(job, s) for s in sids}
    for s, r in node.items():
        check(tree.contains(r), f'skills job {job}: {data.SKILLS[s].name} inside the tree')
    for i, a in enumerate(sids):
        for k in sids[i + 1:]:
            check(not node[a].overlaps(node[k]), f'skills job {job}: {a} and {k} do not overlap')
    base = {s: (1 if s in data.tree(job)[0] else 0) for s in sids}
    for levels in (base, maxed):
        for sel in sids:
            view = skills.SkillView(job, LONG, levels, base, sel, 99, binds)
            strict(lambda: timed('skills', lambda: skills.paint(view, strict=True)), f'skills job {job} {sel}')

section('status: stat ownership and combined moves')
for job in data.JOBS:
    rects = status.node_rects(job)
    markers = list(status.combined_markers(job))
    links = list(status.joint_links(job, markers))
    check([m for m, _, _ in links] == [m for m in data.unlocks(job) if len(m.stats)>1],
          f'{job}: every combined move has an AND link')
    check(len({color for _, color, _ in links}) == len(links), f'{job}: distinct links')
    for move, _, (start,y1,x1,x2,y,end,y2,mid) in links:
        left,right = sorted((box for m,_,_,box in markers if m == move), key=lambda r:r.x)
        check(start == left.right-1 and end == right.x and left.y <= y1 < left.bottom
              and right.y <= y2 < right.bottom, f'{job}: {move.key} joins both markers')
        check(x1 < mid < x2, f'{job}: AND between requirements')
    boxes = list(rects.values())
    for move, stat, level, box in markers:
        check(box.x + box.w//2 == status.col_center(stat), move.key)
        check(not any(box.overlaps(other) for other in boxes), f'{job} {move.key} marker overlap')
        boxes.append(box)
    for move in data.unlocks(job):
        if len(move.stats) > 1:
            check(sorted((s,t) for m,s,t,_ in markers if m == move) == sorted(move.stats), move.key)
    check(11 not in status.grid_steps(job), f'{job}: combined thresholds stay off axis')
    for move in data.unlocks(job):
        r = rects[move.key]
        if len(move.stats) == 1:
            check(r.x + r.w//2 == status.col_center(move.stats[0][0]), move.key)
        else:
            check(r.y >= status.JOINT_Y, move.key)
            check(ex3ui.font.measure(status.requirement_text(move, job)) <= r.w-14, move.key)
view = status.StatusView(9, 'HERO', (20, 1, 1, 1, 10, 10), 16, 2, {})
strict(lambda: status.paint(view, strict=True), 'Merchant VIT 1')
for move in data.unlocks(9):
    if move.key in ('drop', 'finish'):
        check(status.unlocked(move, view), move.key)
        for stat, threshold in move.stats:
            values = list(view.values)
            values[stat] = threshold - 1
            check(not status.unlocked(move, view._replace(values=values)), move.key)

# ---------------------------------------------------------------------------
section('snapshots and legibility')
SNAP = {2: 'swordman-m', 3: 'swordman-f', 6: 'magician-m', 7: 'magician-f', 10: 'acolyte-m', 13: 'thief-f'}
for job, tag in SNAP.items():
    sids = data.class_skills(job)
    base = {s: (1 if s in data.tree(job)[0] else 0) for s in sids}
    levels = dict(base)
    for s in sids[:3]:
        levels[s] = 3
    sel = next(s for s in skills.layout(job)[1] if data.bindable(s))
    binds = hotkeys.Bindings({0x200: sel})
    view = skills.SkillView(job, 'HERO', levels, base, sel, 5, binds)
    buf = compose(skills.paint(view))
    png(buf, shots / f'unit-skills-{tag}.png')
    for s in sids:
        ink, contrast = legible(buf, skills.node_rect(job, s))
        check(ink >= 40 and contrast >= 120, f'skills {tag}: {data.SKILLS[s].name} legible ({ink} text px, contrast {contrast})')
    sview = status.StatusView(job, 'HERO', (21, 11, 1, 1, 22, 1), 40, 0, levels)
    buf = compose(status.paint(sview))
    png(buf, shots / f'unit-status-{tag}.png')
    for key, r in status.node_rects(job).items():
        ink, contrast = legible(buf, r)
        check(ink >= 25 and contrast >= 120, f'status {tag}: {key} legible ({ink} text px, contrast {contrast})')
    m = party.PartySetup(slot_set, job)
    m.rows[1] = {'job': 7 if job != 7 else 2, 'slot': 2}
    png(compose(party.paint(m, PORTRAITS)), shots / f'unit-party-{tag}.png')

for name, samples in sorted(timings.items()):
    builds = sorted(b for b, _ in samples)
    frames = sorted(f for _, f in samples)
    med_b, med_f = builds[len(builds) // 2], frames[len(frames) // 2]
    print(f'{name}: {len(samples)} scenes; build median {med_b:.1f} ms, worst {builds[-1]:.1f} ms (on change only); '
          f'overlay per frame median {med_f:.2f} ms, worst {frames[-1]:.2f} ms')
    check(med_f < 2.5, f'{name}: overlay costs under 2.5 ms per frame')
    check(med_b < 40, f'{name}: scene builds in under 40 ms')

if failures:
    print(f'{len(failures)} FAILED')
    sys.exit(1)
print(f'PASS: ex3ui unit tests (layout for {len(data.JOBS)} jobs, data integrity, saves, hotkeys, macros, legibility, timing)')
