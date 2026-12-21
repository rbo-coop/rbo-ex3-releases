"""Runs ex3host.py in this process with a scripted window, for UI tests.

Scripts are keyed by window-caption prefix and hold one {frame: keys} dict per
visit to that screen; frames count from the caption change. Name screens take
typed text per visit instead. Every screen visit is snapshotted at the given
frames. Run muted (EX3_MUTE=1); the harness also sets EX3_TEST_MUTE."""
import ctypes as c, io, os, runpy, struct, sys, time, zlib
from pathlib import Path

here = Path(__file__).resolve().parent
work = here.parents[1] / 'work'
shots = work / 'ui-verify'
RIGHT, LEFT, UP, DOWN, Z, X, S = 1, 2, 4, 8, 16, 32, 0x200


def png(data, path):
    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body))
    rgb = bytearray(640 * 480 * 3)
    for j in range(3):
        rgb[j::3] = data[2 - j::4]
    lines = b''.join(b'\0' + rgb[i:i + 1920] for i in range(0, len(rgb), 1920))
    path.write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 640, 480, 8, 2, 0, 0, 0))
                     + chunk(b'IDAT', zlib.compress(lines)) + chunk(b'IEND', b''))


def profile():
    """The isolated save folder ex3host uses under EX3_TEST_MUTE, emptied."""
    path = work / ('test-characters-' + str(os.getppid()))
    path.mkdir(parents=True, exist_ok=True)
    for p in path.glob('class-*'):
        p.unlink()
    return path


class Hook:
    """Scripted stand-in for a window function; ctypes signatures still reach the real one."""
    def __init__(self, real, fn):
        object.__setattr__(self, 'real', real)
        object.__setattr__(self, 'fn', fn)

    def __call__(self, *args):
        return self.fn(*args)

    def __setattr__(self, name, value):
        setattr(self.real, name, value)


class ScriptedWindow:
    HOOKED = ('caption', 'present', 'presentSized', 'nextNameKey', 'pollKeys', 'guestPad')

    def __init__(self, lib, scripts, names, battle, prefix, shot_frames, watchdog):
        self.lib, self.scripts, self.names, self.battle = lib, scripts, names, battle
        self.prefix, self.shot_frames, self.watchdog = prefix, shot_frames, watchdog
        self.text = b''
        self.i = 0
        self.visits = {}
        self.typed = []
        self.battle_frames = 0
        self.frames = {}     # caption prefix -> present timestamps
        self.shots = {}      # file name -> raw frame
        for name in self.HOOKED:
            setattr(self, name, Hook(getattr(lib, name), getattr(self, '_' + name)))

    def __getattr__(self, name):
        return getattr(self.lib, name)

    def phase(self):
        return next((p for p in list(self.scripts) + list(self.names) if self.text.startswith(p)), None)

    def _guestPad(self, slot):
        return 0

    def _caption(self, text):
        self.lib.caption(text)
        if text != self.text:
            self.text = text
            self.i = 0
            p = self.phase()
            if p is not None:
                self.visits[p] = self.visits.get(p, 0) + 1
                if p in self.names:
                    queue = self.names[p]
                    self.typed = list(queue[min(self.visits[p], len(queue)) - 1])
            print('caption', text.decode(errors='replace'))

    def _record_frame(self, buf, scale=1):
        p = self.phase()
        if p is None:
            return
        self.frames.setdefault(p, []).append(time.monotonic())
        if self.i in self.shot_frames:
            tag = '-'.join(p.decode().split('|')[0].lower().split()) + str(self.visits[p])
            name = f'{self.prefix}-{tag}' + ('' if self.i == self.shot_frames[0] else f'-{self.i}') + '.png'
            if name not in self.shots:
                if scale == 2:
                    hd = memoryview(bytes(buf)[:1280 * 960 * 4]).cast('I')
                    sd = bytearray(640 * 480 * 4)
                    dv = memoryview(sd).cast('I')
                    for y in range(480):
                        dv[y * 640:(y + 1) * 640] = hd[y * 2 * 1280:(y * 2 + 1) * 1280:2]
                    raw = bytes(sd)
                else:
                    raw = bytes(buf)[:640 * 480 * 4]
                self.shots[name] = raw
                png(raw, shots / name)

    def _present(self, buf):
        self.lib.present(buf)
        self._record_frame(buf, 1)

    def _presentSized(self, buf, scale):
        self.lib.presentSized(buf, scale)
        self._record_frame(buf, scale)

    def _nextNameKey(self):
        return self.typed.pop(0) if self.typed and self.i > 50 else 0

    def _pollKeys(self):
        if self.lib.pollKeys() < 0:
            raise RuntimeError('window closed')
        self.i += 1
        if self.text.startswith(b'RBO EX3') and self.battle:
            self.battle_frames += 1
            if os.getenv('EX3_FPS', '120') != '60':
                if self.battle_frames & 1:
                    self._last_battle_key = self.battle((self.battle_frames + 1) >> 1)
                return self._last_battle_key
            return self.battle(self.battle_frames)
        if self.i > self.watchdog:
            print('watchdog: stuck on', self.text.decode(errors='replace'))
            return -1
        p = self.phase()
        if p in self.scripts:
            visit = self.visits[p]
            script = self.scripts[p][min(visit, len(self.scripts[p])) - 1]
            return script.get(self.i, 0)
        return 0


class Tee(io.TextIOBase):
    def __init__(self, out):
        self.out, self.lines = out, []

    def write(self, s):
        self.out.write(s)
        self.lines.append(s)
        return len(s)

    def flush(self):
        self.out.flush()


TITLE = {b'EX3   |': [{30: Z, 90: Z, 150: Z}]}


def run(scripts, names, battle=None, prefix='flow', shot_frames=(45,), watchdog=2400, env=()):
    """Runs the host to completion. Returns (log text, window)."""
    os.environ.update(EX3_LIVE='play', EX3_TEST_MUTE='1', EX3_MANUAL_TEST='1', EX3_SAVE_TEST='1',
                      EX3_ROSTER_TEST='1', EX3_MUTE='1', **dict(env))
    shots.mkdir(exist_ok=True)
    for p in shots.glob(prefix + '-*.png'):
        p.unlink()
    holder = []
    real = c.CDLL

    def openlib(path, *args, **kw):
        lib = real(path, *args, **kw)
        if str(path).endswith('ex3window.dylib'):
            lib = ScriptedWindow(lib, {**TITLE, **scripts}, names, battle, prefix, shot_frames, watchdog)
            holder.append(lib)
        return lib
    c.CDLL = openlib
    tee = Tee(sys.stdout)
    sys.stdout = tee
    try:
        runpy.run_path(str(here / 'ex3host.py'), run_name='__main__')
    except SystemExit as e:
        if e.code not in (0, None):
            raise
    finally:
        sys.stdout = tee.out
        c.CDLL = real
    return ''.join(tee.lines), holder[0] if holder else None
