"""Real-engine snapshots of party setup, status tree and skill tree per class.

Each class runs the host once (a child process): pick the class in party
setup, name it, raise stats, raise and bind a skill, then quit. Checks node
legibility on the real frames, that the live tavern keeps 60 fps behind the
overlays, and writes work/ui-verify/engine-<class>-*.png.

  EX3_MUTE=1 PYTHONPATH=work/cpu /opt/homebrew/bin/python3 "outputs/Native Source/test-ui-engine.py" [job ...]"""
import json, os, shutil, statistics, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import ex3ui  # noqa: E402
from ex3ui import data, skills, status  # noqa: E402

DEFAULT_JOBS = (2, 4, 7, 10, 13)   # Swordman M, Archer M, Magician F, Acolyte M, Thief F


def legible(buf, rect):
    lum = []
    for y in range(rect.y + 1, rect.bottom - 1):
        row = buf[(y * 640 + rect.x + 1) * 4:(y * 640 + rect.right - 1) * 4]
        lum += [(299 * row[i + 2] + 587 * row[i + 1] + 114 * row[i]) // 1000 for i in range(0, len(row), 4)]
    lum.sort()
    fill = lum[len(lum) // 2]
    return sum(1 for v in lum if v >= fill + 80), lum[-1] - fill


def child(job):
    import flowtest
    from flowtest import RIGHT, S, UP, Z
    tag = data.class_label(job).lower().replace(' ', '-')
    steps = data.JOBS.index(job) - data.JOBS.index(2)
    # The skill page opens on the lowest starting skill; walk to the first
    # starting skill that can be bound, learn it and bind it to S.
    base, order = data.tree(job)[0], skills.layout(job)[1]
    target = next((sid for sid in order if sid in base and data.bindable(sid)), None)
    walk = (order.index(target) - order.index(min(base))) % len(order) if target else 0
    scripts = {
        b'Party setup': [{**{30 + 8 * n: RIGHT for n in range(steps)}, 220: Z}],
        b'Status tree': [{40: UP, 46: UP, 52: RIGHT, 58: UP, 160: Z}],
        b'Skill tree': [{**{40 + 6 * n: RIGHT for n in range(walk)}, 100: UP, 110: S, 200: -1}],
    }
    flowtest.profile()
    log, window = flowtest.run(scripts, {b'Name entry': [b'SNAP\r']}, prefix=f'engine-{tag}', shot_frames=(45, 150))
    problems = []
    if 'Traceback' in log:
        problems.append('host raised an exception')
    if f'Chosen class {job} slot 1' not in log:
        problems.append('party setup did not start the chosen class')
    if b'Skill tree' not in window.visits:
        problems.append('never reached the skill tree')
    pacing = {}
    for phase in (b'Status tree', b'Skill tree'):
        stamps = window.frames.get(phase, [])
        gaps = [(b - a) * 1000 for a, b in zip(stamps, stamps[1:])]
        if gaps:
            pacing[phase.decode()] = round(statistics.median(gaps), 2)
            if statistics.median(gaps) > 20:
                problems.append(f'{phase.decode()} runs below 50 fps ({statistics.median(gaps):.1f} ms/frame)')
    tree = window.shots.get(f'engine-{tag}-skill-tree1-150.png')
    if tree:
        for sid in data.class_skills(job):
            ink, contrast = legible(tree, skills.node_rect(job, sid))
            if ink < 40 or contrast < 120:
                problems.append(f'{data.SKILLS[sid].name} node hard to read ({ink} px, contrast {contrast})')
    else:
        problems.append('no skill tree snapshot')
    grid = window.shots.get(f'engine-{tag}-status-tree1-150.png')
    if grid:
        for key, r in status.node_rects(job).items():
            ink, contrast = legible(grid, r)
            if ink < 25 or contrast < 120:
                problems.append(f'status node {key} hard to read ({ink} px, contrast {contrast})')
    else:
        problems.append('no status tree snapshot')
    bound = [line for line in log.splitlines() if line.startswith('hotkey S bound')]
    if target and f'hotkey S bound {target} ' not in log:
        problems.append(f'could not learn and bind {data.SKILLS[target].name}')
    print('RESULT', json.dumps({'job': job, 'class': data.class_label(job), 'ms_per_frame': pacing,
                                'bound': bound, 'shots': sorted(window.shots), 'problems': problems}))


def main(jobs):
    env = dict(os.environ, EX3_MUTE='1')
    env['PYTHONPATH'] = str(here.parents[1] / 'work' / 'cpu')
    failed = []
    try:
        for job in jobs:
            out = subprocess.run([sys.executable, '-u', __file__, '--child', str(job)], env=env,
                                 capture_output=True, text=True, cwd=here.parents[1])
            lines = [line for line in out.stdout.splitlines() if line.startswith('RESULT ')]
            if not lines:
                print(out.stdout[-3000:], out.stderr[-3000:])
                failed.append(f'job {job}: no result (exit {out.returncode})')
                continue
            r = json.loads(lines[-1][7:])
            ok = not r['problems']
            print(('PASS: ' if ok else 'FAIL: ') + f"{r['class']}: {r['ms_per_frame']} ms/frame, "
                  f"{len(r['shots'])} snapshots, {r['bound'] or 'no active skill open to bind'}")
            for p in r['problems']:
                print('   ', p)
            if not ok:
                failed.append(r['class'])
    finally:
        shutil.rmtree(here.parents[1] / 'work' / f'test-characters-{os.getpid()}', ignore_errors=True)
    if failed:
        raise SystemExit('FAILED: ' + ', '.join(failed))
    print('PASS: real-engine snapshots for', ', '.join(data.class_label(j) for j in jobs))


if __name__ == '__main__':
    if sys.argv[1:2] == ['--child']:
        child(int(sys.argv[2]))
    else:
        main([int(a) for a in sys.argv[1:]] or DEFAULT_JOBS)
