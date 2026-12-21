"""Skill hotkeys: bindings per save slot and the battle input macros.

EX3 skills are command moves, so a hotkey replays the move's input on the
leader's pad. V (special) and A (pause) are game buttons, so the hotkeys use
S, D and F, which the game never reads."""
from . import data

KEYS = (('S', 0x200), ('D', 0x400), ('F', 0x800))
MASK = 0xE00

RIGHT, LEFT, UP, DOWN = 1, 2, 4, 8
BUTTONS = {'A': 16, 'B': 32, 'D': 128}

STEP = 3        # ticks each direction is held (two ticks per frame)
GAP = 2         # neutral ticks between repeated directions
PRESS = 4       # ticks the button is held
CHANT = 18      # ticks after V before a spell command is accepted


def key_name(bit):
    return next(name for name, b in KEYS if b == bit)


class Bindings:
    """bit -> skill id. One skill per key and one key per skill."""

    def __init__(self, mapping=None):
        self.map = {}
        for bit, sid in (mapping or {}).items():
            if bit in dict((b, n) for n, b in KEYS) and sid in data.SKILLS:
                self.map[bit] = sid

    def key_for(self, sid):
        return next((key_name(b) for b, s in self.map.items() if s == sid), None)

    def toggle(self, bit, sid):
        """Bind sid to bit; pressing the same key again unbinds it."""
        if self.map.get(bit) == sid:
            del self.map[bit]
            return False
        self.map = {b: s for b, s in self.map.items() if s != sid}
        self.map[bit] = sid
        return True

    def prune(self, levels):
        """Drop bindings for skills that are no longer learned."""
        self.map = {b: s for b, s in self.map.items() if 0 <= s < len(levels) and levels[s] > 0}

    def items(self):
        return [(name, bit, self.map.get(bit)) for name, bit in KEYS]


def macro(job, sid, facing_left=False):
    """[(pad bits, ticks)] that performs the skill's command."""
    cmd = data.command(job, sid)
    if cmd is None or not data.bindable(sid, job):
        return []
    fwd, back = (LEFT, RIGHT) if facing_left else (RIGHT, LEFT)
    dirs = {'2': DOWN, '8': UP, '6': fwd, '4': back, '3': DOWN | fwd,
            '1': DOWN | back, '9': UP | fwd, '7': UP | back}
    seq = []
    if cmd[0] in '*~':
        seq += [(BUTTONS['D'], PRESS), (0, CHANT if cmd[0] == '*' else 6)]
        cmd = cmd[1:]
    hold = PRESS
    if '+' in cmd and all(ch in BUTTONS for ch in cmd.split('+')):
        motion, button = '', sum(BUTTONS[ch] for ch in cmd.split('+'))
        hold = 12
    else:
        motion, button = cmd[:-1], BUTTONS[cmd[-1]]
    last = None
    for ch in motion:
        bits = dirs[ch]
        if bits == last:
            seq.append((0, GAP))
        seq.append((bits, STEP))
        last = bits
    seq.append(((last or 0) | button, hold))
    seq.append((0, GAP))
    return seq


class MacroPlayer:
    """Feeds one macro step per simulation tick. While a macro runs it owns
    the leader's directions and buttons; hotkey bits never reach the game."""

    def __init__(self):
        self.queue = []
        self.previous = 0
        self.fired = []

    def reset(self):
        self.queue.clear()
        self.previous = 0

    @property
    def busy(self):
        return bool(self.queue)

    def feed(self, key, bindings, job, facing_left, learned=None):
        pressed = key & ~self.previous & MASK
        self.previous = key
        if not self.queue and pressed:
            for name, bit in KEYS:
                sid = bindings.map.get(bit) if pressed & bit else None
                if sid is None or (learned is not None and not learned(sid)):
                    continue
                steps = macro(job, sid, facing_left)
                if steps:
                    self.queue = [list(s) for s in steps]
                    self.fired.append(sid)
                break
        if self.queue:
            step = self.queue[0]
            step[1] -= 1
            if step[1] <= 0:
                self.queue.pop(0)
            # The pause button still works while a macro plays.
            return step[0] | (key & 0x100)
        return key & ~MASK
