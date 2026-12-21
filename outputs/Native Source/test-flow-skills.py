"""End-to-end UI flow through the real window, driven like a player.

Party setup (pick SAVE 2, start) -> name entry -> Delete on the empty name
returns to party setup (reselect) -> add hotseat P2 -> start -> P2 names a new
character -> P1 name -> status tree (raise STR and DEX) -> skill tree -> back to
the status tree -> skill tree again -> raise Provoke and bind it to S ->
confirm -> lobby -> stage -> battle, where S must perform Provoke.
A second run continues that save: party setup shows it, Z loads it without
creation, and S still performs Provoke from the saved hotkeys.

  EX3_MUTE=1 PYTHONPATH=work/cpu /opt/homebrew/bin/python3 "outputs/Native Source/test-flow-skills.py"
Snapshots of every screen: work/ui-verify/flow-*.png"""
import json, os, shutil, subprocess, sys
from pathlib import Path

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here))
import ex3ui  # noqa: E402
import flowtest  # noqa: E402
from flowtest import DOWN, RIGHT, S, UP, X, Z  # noqa: E402

PROVOKE = 10
order = ex3ui.skills.layout(2)[1]
# The skill page opens on Sword Mastery; the first visit moves right twice and
# the tree keeps that focus when the player comes back.
RIGHT_TO_PROVOKE = (order.index(PROVOKE) - order.index(5) - 2) % len(order)

SCRIPTS = {
    b'Party setup': [
        {30: DOWN, 40: RIGHT, 60: Z},                 # P1: SAVE 2, start
        {30: DOWN, 36: DOWN, 44: RIGHT, 70: Z},       # P2 joins, start
    ],
    b'Status tree': [
        {40: UP, 46: UP, 52: UP, 58: RIGHT, 64: RIGHT, 70: RIGHT, 76: RIGHT, 82: UP, 88: UP, 100: Z},
        {60: Z},
    ],
    b'Skill tree': [
        {40: RIGHT, 48: RIGHT, 60: X},
        {**{40 + 6 * n: RIGHT for n in range(RIGHT_TO_PROVOKE)}, 90: UP, 100: S, 120: Z},
    ],
    b'Confirm': [{60: Z}],
    b'Lobby': [{20: Z, 50: DOWN, 80: Z, 140: Z}],
    b'Choose stage': [{30: Z, 90: Z, 150: Z}],
}
NAMES = {b'Name P2': [b'GUEST\r'], b'Name entry': [b'\x08', b'FLOW\r']}


def battle(n):
    # The hero takes control after the stage intro (about 240 frames).
    return -1 if n > 560 else S if n == 400 else 0


CONTINUE = {
    b'Party setup': [{60: Z}],
    b'Lobby': SCRIPTS[b'Lobby'],
    b'Choose stage': SCRIPTS[b'Choose stage'],
}
failures = []


def check(ok, what):
    print(('PASS: ' if ok else 'FAIL: ') + what)
    if not ok:
        failures.append(what)


def provoke_spent(log):
    result = [line for line in log.splitlines() if line.startswith('skill hotkey result')]
    print('\n'.join(result))
    if not result:
        return 0
    before, after = result[0].split('hp/sp ')[1].split(' actions')[0].split(' -> ')
    return eval(before)[2] - eval(after)[2]


def create():
    profile = flowtest.profile()
    log, _ = flowtest.run(SCRIPTS, NAMES, battle)
    check(log.count('caption Party setup') >= 2, 'name entry returned to party setup (reselect) without a crash')
    check('hotseat 2 2 GUEST slot 2' in log, 'P2 joined the hotseat party with a new character in SAVE 2')
    check('Chosen class 2 slot 1' in log, 'P1 started in SAVE 1 after reselect')
    check(log.count('caption Status tree') >= 2 and log.count('caption Skill tree') >= 2,
          'moved status tree -> skill tree -> status tree -> skill tree')
    check(f'hotkey S bound {PROVOKE} Provoke' in log, 'S bound to Provoke in the skill tree')
    hot = profile / 'class-2-s1.hotkeys'
    saved = json.loads(hot.read_text()) if hot.is_file() else None
    check(saved == {str(0x200): PROVOKE}, f'hotkeys persisted per slot ({hot.name}: {saved})')
    check((profile / 'class-2-s1.sv4').is_file(), 'P1 saved to class-2-s1.sv4')
    check((profile / 'class-2-s2.sv4').is_file(), 'P2 guest saved to class-2-s2.sv4')
    check("skill hotkeys {'S': 'Provoke'}" in log, 'battle loaded the S binding')
    check('skill hotkey Provoke' in log, 'pressing S in battle started the Provoke command')
    spent = provoke_spent(log)
    check(spent > 0, f'Provoke executed in battle (spent {spent} SP)')


def resume():
    log, _ = flowtest.run(CONTINUE, {}, battle, prefix='continue')
    check("party saves 2 [(1, 'FLOW', 1), (2, 'GUEST', 1)]" in log, 'party setup reads both saves (name and level)')
    check('Chosen class 2 slot 1' in log and 'loaded character 2' in log, 'Z on SAVE 1 loads the saved character')
    check('caption Name entry' not in log and 'caption Status tree' not in log, 'a saved character skips creation')
    check("skill hotkeys {'S': 'Provoke'}" in log, 'battle loaded the saved S binding')
    spent = provoke_spent(log)
    check(spent > 0, f'Provoke executed from the saved hotkey (spent {spent} SP)')


def main():
    env = dict(os.environ, EX3_MUTE='1')
    env['PYTHONPATH'] = str(here.parents[1] / 'work' / 'cpu')
    try:
        for phase in ('create', 'continue'):
            out = subprocess.run([sys.executable, '-u', __file__, phase], env=env, capture_output=True, text=True,
                                 cwd=here.parents[1])
            (flowtest.shots / f'flow-{phase}.log').write_text(out.stdout + out.stderr)
            print(f'== {phase}')
            print('\n'.join(line for line in out.stdout.splitlines() if line.startswith(('PASS: ', 'FAIL: ', 'skill hotkey result'))))
            if out.returncode:
                print(out.stderr[-2000:])
                raise SystemExit(f'FAILED: {phase} (exit {out.returncode}); log in work/ui-verify/flow-{phase}.log')
    finally:
        shutil.rmtree(here.parents[1] / 'work' / f'test-characters-{os.getpid()}', ignore_errors=True)
    print('PASS: full party/creation/skill-tree/hotkey/battle flow, then continue from the save')


if __name__ == '__main__':
    phase = sys.argv[1] if len(sys.argv) > 1 else None
    if phase is None:
        main()
        sys.exit()
    create() if phase == 'create' else resume()
    if failures:
        raise SystemExit('FAILED: ' + '; '.join(failures))
