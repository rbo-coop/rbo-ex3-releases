"""640x480 BGRA frame drawing. All work is slice assignment or bytes.translate."""
from functools import lru_cache

from . import font
from .sprite import Sprite

W, H = 640, 480
STRIDE = W * 4


class LayoutError(AssertionError):
    pass


@lru_cache(maxsize=64)
def dim_lut(mul, add=0):
    return bytes(min(255, int(v * mul + add)) for v in range(256))


class Rect(tuple):
    __slots__ = ()

    def __new__(cls, x, y, w, h):
        return tuple.__new__(cls, (int(x), int(y), int(w), int(h)))

    x = property(lambda s: s[0])
    y = property(lambda s: s[1])
    w = property(lambda s: s[2])
    h = property(lambda s: s[3])
    right = property(lambda s: s[0] + s[2])
    bottom = property(lambda s: s[1] + s[3])

    def inset(self, dx, dy=None):
        dy = dx if dy is None else dy
        return Rect(self.x + dx, self.y + dy, self.w - 2 * dx, self.h - 2 * dy)

    def contains(self, other):
        return (self.x <= other.x and self.y <= other.y
                and other.right <= self.right and other.bottom <= self.bottom)

    def overlaps(self, other):
        return (self.x < other.right and other.x < self.right
                and self.y < other.bottom and other.y < self.bottom)


SCREEN = Rect(0, 0, W, H)


class Canvas:
    """Draws into a bytearray. With strict=True, layout marks are recorded and
    any text that would be truncated or drawn off-screen raises LayoutError."""

    def __init__(self, buf=None, strict=False):
        self.buf = buf if buf is not None else bytearray(W * H * 4)
        self.strict = strict
        self.marks = []    # (group, name, Rect)
        self.issues = []

    # Layout bookkeeping -------------------------------------------------
    def mark(self, group, name, rect):
        rect = Rect(*rect)
        if self.strict:
            self.marks.append((group, name, rect))
        if not SCREEN.contains(rect):
            self._issue(f'{group}/{name} {tuple(rect)} leaves the 640x480 screen')
        return rect

    def _issue(self, text):
        """strict=True raises; strict='collect' only records."""
        self.issues.append(text)
        if self.strict is True:
            raise LayoutError(text)

    # Primitives ---------------------------------------------------------
    @staticmethod
    def _clip(x, y, w, h):
        x0, y0 = max(0, x), max(0, y)
        x1, y1 = min(W, x + w), min(H, y + h)
        return x0, y0, x1, y1

    def fill(self, x, y, w, h, color):
        x0, y0, x1, y1 = self._clip(x, y, w, h)
        if x1 <= x0 or y1 <= y0:
            return
        buf = self.buf
        if x0 == 0 and x1 == W:
            buf[y0 * STRIDE:y1 * STRIDE] = color * (W * (y1 - y0))
            return
        row = color * (x1 - x0)
        n = len(row)
        o = y0 * STRIDE + x0 * 4
        for _ in range(y1 - y0):
            buf[o:o + n] = row
            o += STRIDE

    def shade(self, x, y, w, h, mul=0.35, add=0):
        """Darken what is already in the frame (the live tavern) in place."""
        x0, y0, x1, y1 = self._clip(x, y, w, h)
        if x1 <= x0 or y1 <= y0:
            return
        lut = dim_lut(round(mul, 3), add)
        buf = self.buf
        if x0 == 0 and x1 == W:
            a, b = y0 * STRIDE, y1 * STRIDE
            buf[a:b] = buf[a:b].translate(lut)
            return
        n = (x1 - x0) * 4
        o = y0 * STRIDE + x0 * 4
        for _ in range(y1 - y0):
            buf[o:o + n] = buf[o:o + n].translate(lut)
            o += STRIDE

    def hline(self, x, y, w, color):
        self.fill(x, y, w, 1, color)

    def vline(self, x, y, h, color):
        self.fill(x, y, 1, h, color)

    def frame(self, x, y, w, h, color, t=1):
        self.fill(x, y, w, t, color)
        self.fill(x, y + h - t, w, t, color)
        self.fill(x, y + t, t, h - 2 * t, color)
        self.fill(x + w - t, y + t, t, h - 2 * t, color)

    def line(self, x0, y0, x1, y1, color, t=1):
        """Straight or diagonal connector lines (integer Bresenham)."""
        if y0 == y1:
            a, b = sorted((x0, x1))
            self.fill(a, y0, b - a + t, t, color)
            return
        if x0 == x1:
            a, b = sorted((y0, y1))
            self.fill(x0, a, t, b - a + t, color)
            return
        dx, dy = abs(x1 - x0), -abs(y1 - y0)
        sx, sy = (1 if x0 < x1 else -1), (1 if y0 < y1 else -1)
        err = dx + dy
        while True:
            self.fill(x0, y0, t, t, color)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def blit(self, sprite, x, y):
        buf = self.buf
        if 0 <= x and 0 <= y and x + sprite.w <= W and y + sprite.h <= H:
            base = y * STRIDE + x * 4
            for dy, dx, run in sprite.runs:
                o = base + dy * STRIDE + dx * 4
                buf[o:o + len(run)] = run
            return
        for dy, dx, run in sprite.runs:
            py = y + dy
            if not 0 <= py < H:
                continue
            px = x + dx
            n = len(run) // 4
            a, b = max(0, -px), min(n, W - px)
            if a >= b:
                continue
            o = py * STRIDE + (px + a) * 4
            buf[o:o + (b - a) * 4] = run[a * 4:b * 4]

    def blit_bgra(self, data, w, h, x, y):
        """Opaque copy of a w x h BGRA block (portraits, cached panels)."""
        x0, y0, x1, y1 = self._clip(x, y, w, h)
        if x1 <= x0 or y1 <= y0:
            return
        n = (x1 - x0) * 4
        src = ((y0 - y) * w + (x0 - x)) * 4
        o = y0 * STRIDE + x0 * 4
        for _ in range(y1 - y0):
            self.buf[o:o + n] = data[src:src + n]
            o += STRIDE
            src += w * 4

    # Text ---------------------------------------------------------------
    def text(self, x, y, text, color, scale=1, shadow=b'\x00\x00\x00\xff',
             box=None, align='left', group='text'):
        """Draw one line. With box=(x,y,w,h) the text must fit inside it:
        non-strict canvases truncate with an ellipsis; strict ones raise."""
        if box is not None:
            box = Rect(*box)
            width = box.w
            if font.measure(text, scale) > width:
                self._issue(f'{group}: "{text}" is wider than {width}px')
                text = font.fit(text, width, scale)
            if y < box.y or y + font.height(scale) > box.bottom:
                self._issue(f'{group}: "{text}" is outside its box vertically')
        sprite = font.render(text, color, scale, shadow)
        if align == 'center' and box is not None:
            x = box.x + (box.w - font.measure(text, scale)) // 2
        elif align == 'right' and box is not None:
            x = box.right - font.measure(text, scale)
        if x < 0 or y < 0 or x + sprite.w > W or y + sprite.h > H:
            self._issue(f'{group}: "{text}" leaves the screen at {x},{y}')
        self.blit(sprite, x, y)
        return x + font.measure(text, scale)

    def paragraph(self, box, text, color, scale=1, max_lines=None, line=None,
                  group='paragraph'):
        box = Rect(*box)
        line = line or font.LINE * scale
        lines = font.wrap(text, box.w, scale)
        limit = max_lines or max(1, box.h // line)
        if len(lines) > limit:
            self._issue(f'{group}: {len(lines)} lines do not fit {limit}')
            lines = lines[:limit]
            lines[-1] = font.fit(lines[-1] + '\u2026', box.w, scale)
        for i, ln in enumerate(lines):
            self.text(box.x, box.y + i * line, ln, color, scale, group=group)
        return len(lines)

    def sprite(self, sprite_obj, x, y):
        self.blit(sprite_obj, x, y)


def layer(strict=False):
    """A transparent full-screen canvas. Everything drawn with an opaque color
    becomes part of the sprite returned by to_sprite()."""
    return Canvas(bytearray(W * H * 4), strict=strict)


def to_sprite(layer_canvas):
    return Sprite.from_bgra(W, H, layer_canvas.buf)
