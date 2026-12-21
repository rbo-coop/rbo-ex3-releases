"""Opaque-run sprites: blitting is one slice assignment per horizontal run."""
import re

_OPAQUE = re.compile(rb'[^\x00]+')


class Sprite:
    __slots__ = ('w', 'h', 'runs')

    def __init__(self, w, h, runs):
        self.w, self.h = w, h
        self.runs = runs  # [(dy, dx, bgra_bytes)]

    @classmethod
    def from_bgra(cls, w, h, data, threshold=0):
        """Every pixel whose alpha byte exceeds threshold becomes opaque."""
        data = bytes(data)
        alpha = data[3::4]
        if threshold:
            alpha = alpha.translate(bytes(0 if v <= threshold else 255 for v in range(256)))
        runs = []
        for y in range(h):
            row = alpha[y * w:(y + 1) * w]
            base = y * w * 4
            for m in _OPAQUE.finditer(row):
                a, b = m.span()
                runs.append((y, a, data[base + a * 4:base + b * 4]))
        return cls(w, h, runs)

    @classmethod
    def from_keyed(cls, w, h, data, key_max=24):
        """Treat near-black pixels (all channels <= key_max) as transparent."""
        out = bytearray(data)
        lut = bytes(0 if v <= key_max else 1 for v in range(256))
        b, g, r = (bytes(out[i::4]).translate(lut) for i in range(3))
        alpha = bytes(255 if (x | y | z) else 0 for x, y, z in zip(b, g, r))
        out[3::4] = alpha
        return cls.from_bgra(w, h, out)

    def pixel_count(self):
        return sum(len(run) for _, _, run in self.runs) // 4
