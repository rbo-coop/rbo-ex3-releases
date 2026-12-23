"""Three save slots per class and gender.

Files live in one directory (work/characters for play):
  class-{job}-s{slot}.sv4      character record (EX3 save format)
  class-{job}-s{slot}.stage    last stage cursor
  class-{job}-s{slot}.hotkeys  skill hotkey bindings (JSON)
The original single-slot files class-{job}.sv4/.stage/.hotkeys are read as
slot 1 until slot 1 is saved; they are never modified or deleted."""
import json
import os
import tempfile
from collections import namedtuple
from pathlib import Path

from .data import SLOTS

RECORD_SIZE = 0x66c

SlotInfo = namedtuple('SlotInfo', 'job slot exists name level stats legacy')


class SaveSlots:
    def __init__(self, directory, decode=None):
        """decode(path, job) -> (name, level, stats) or None. The host
        supplies it because decoding uses the game's own save routine."""
        self.dir = Path(directory)
        self.decode = decode
        self._cache = {}

    # Paths -------------------------------------------------------------
    def path(self, job, slot, ext='sv4'):
        return self.dir / f'class-{job}-s{slot}.{ext}'

    def legacy_path(self, job, ext='sv4'):
        return self.dir / f'class-{job}.{ext}'

    def source(self, job, slot, ext='sv4'):
        """The file to read for this slot, or None if the slot is empty."""
        modern = self.path(job, slot, ext)
        if modern.is_file():
            return modern
        legacy = self.legacy_path(job, ext)
        if slot == 1 and legacy.is_file():
            return legacy
        return None

    def exists(self, job, slot):
        return self.source(job, slot) is not None

    def first_used(self, job):
        return next((s for s in SLOTS if self.exists(job, s)), None)

    # Summaries ----------------------------------------------------------
    def info(self, job, slot):
        src = self.source(job, slot)
        if src is None:
            return SlotInfo(job, slot, False, '', 0, None, False)
        try:
            stamp = src.stat().st_mtime_ns
        except OSError:
            return SlotInfo(job, slot, False, '', 0, None, False)
        key = (job, slot, str(src), stamp)
        hit = self._cache.get(key)
        if hit is None:
            name, level, stats = '', 0, None
            if self.decode is not None:
                try:
                    decoded = self.decode(src, job)
                except (OSError, ValueError):
                    decoded = None
                if decoded:
                    name, level, stats = decoded
            hit = SlotInfo(job, slot, True, name or 'Saved hero', level, stats,
                           src.name == self.legacy_path(job).name)
            self._cache[key] = hit
        return hit

    def invalidate(self):
        self._cache.clear()

    def delete(self, job, slot):
        """Delete a saved character slot (record, stage cursor, hotkeys, and slot-1 legacy files)."""
        removed = False
        for ext in ('sv4', 'stage', 'hotkeys'):
            for p in (self.path(job, slot, ext), *(
                (self.legacy_path(job, ext),) if slot == 1 else ()
            )):
                try:
                    if p.is_file():
                        p.unlink()
                        removed = True
                except OSError:
                    pass
        self.invalidate()
        return removed

    # Writing ------------------------------------------------------------
    def write_atomic(self, path, data):
        self.dir.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=self.dir, delete=False) as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, path)
        self.invalidate()

    def read_record(self, job, slot):
        src = self.source(job, slot)
        if src is None:
            return None
        blob = src.read_bytes()
        if len(blob) != RECORD_SIZE:
            raise ValueError(f'{src.name}: unexpected save length {len(blob)}')
        return blob

    # Hotkeys -------------------------------------------------------------
    def load_hotkeys(self, job, slot):
        src = self.source(job, slot, 'hotkeys')
        if src is None:
            return {}
        try:
            raw = json.loads(src.read_text())
            return {int(k): int(v) for k, v in raw.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def save_hotkeys(self, job, slot, mapping, legacy=False):
        """legacy=True writes class-{job}.hotkeys, for hosts running without slots."""
        path = self.legacy_path(job, 'hotkeys') if legacy else self.path(job, slot, 'hotkeys')
        text = json.dumps({str(k): v for k, v in sorted(mapping.items())})
        self.write_atomic(path, text.encode())
