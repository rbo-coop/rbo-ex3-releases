"""Palette, window frames and small widgets in an old-school RPG style.

A Scene is the unit of caching: `shades` darken the live tavern every frame,
and everything else is drawn once into a transparent layer that becomes one
run-length sprite. Rebuild a Scene only when the screen state changes."""
from . import font
from .canvas import Canvas, Rect, dim_lut, layer, to_sprite


def rgb(r, g, b):
    return bytes((b, g, r, 255))


BLACK = rgb(18, 25, 38)
INK = rgb(246, 248, 252)
DIM = rgb(192, 204, 222)
FAINT = rgb(138, 152, 174)
PANEL = rgb(38, 50, 70)
PANEL_HI = rgb(58, 74, 100)
PANEL_LO = rgb(28, 39, 56)
GOLD = rgb(240, 208, 128)
GOLD_DARK = rgb(128, 148, 176)
FOCUS = rgb(252, 224, 142)
FOCUS_FILL = rgb(70, 86, 114)
OK = rgb(138, 222, 134)
LOCK = rgb(228, 112, 104)
BLUE = rgb(134, 192, 255)
BLUE_DARK = rgb(44, 68, 108)
TEAL = rgb(112, 218, 208)

SHADE = 0.44


class Scene:
    def __init__(self, strict=False):
        self.c = layer(strict)
        self.shades = []
        self.sprite = None

    @property
    def marks(self):
        return self.c.marks

    def shade(self, rect, mul=SHADE):
        self.shades.append((Rect(*rect), mul))

    def finish(self):
        self.sprite = to_sprite(self.c)
        return self

    def apply(self, frame):
        """frame is a Canvas over the presented buffer."""
        for rect, mul in self.shades:
            frame.shade(*rect, mul=mul)
        frame.blit(self.sprite, 0, 0)

    def apply_scaled(self, buf, scale):
        """Composite this 640x480 scene cleanly onto a (640*scale)x(480*scale) BGRA bytearray."""
        if scale == 1:
            self.apply(Canvas(buf))
            return
        w, h = 640 * scale, 480 * scale
        stride = w * 4
        for rect, mul in self.shades:
            x0 = max(0, rect.x * scale)
            y0 = max(0, rect.y * scale)
            x1 = min(w, (rect.x + rect.w) * scale)
            y1 = min(h, (rect.y + rect.h) * scale)
            if x1 <= x0 or y1 <= y0:
                continue
            lut = dim_lut(round(mul, 3), 0)
            if x0 == 0 and x1 == w:
                a, b = y0 * stride, y1 * stride
                buf[a:b] = buf[a:b].translate(lut)
            else:
                n = (x1 - x0) * 4
                o = y0 * stride + x0 * 4
                for _ in range(y1 - y0):
                    buf[o:o + n] = buf[o:o + n].translate(lut)
                    o += stride
        cached = getattr(self, '_runs_scaled', None)
        if cached is None or cached[0] != scale:
            out = []
            for dy, dx, data in self.sprite.runs:
                if scale == 2:
                    mv = memoryview(data).cast('I')
                    doubled = bytearray(len(data) * 2)
                    dmv = memoryview(doubled).cast('I')
                    dmv[0::2] = mv
                    dmv[1::2] = mv
                    bdata = bytes(doubled)
                else:
                    bdata = b''.join(data[i:i + 4] * scale for i in range(0, len(data), 4))
                o0 = (dy * scale) * stride + (dx * scale) * 4
                out.append((o0, len(bdata), bdata))
            cached = (scale, out)
            self._runs_scaled = cached
        for o0, n, bdata in cached[1]:
            for sy in range(scale):
                o = o0 + sy * stride
                buf[o:o + n] = bdata


def window(scene, rect, group, name, opaque=False, focus=False, fill=PANEL, title=None):
    """Bevelled frame with corner studs. Translucent windows dim the tavern."""
    r = scene.c.mark(group, name, rect)
    c = scene.c
    if opaque:
        c.fill(*r.inset(2), fill)
    else:
        scene.shade(r.inset(2))
    edge = FOCUS if focus else GOLD_DARK
    c.frame(*r, BLACK)
    c.frame(*r.inset(1), edge)
    c.frame(*r.inset(2), BLACK)
    for cx, cy in ((r.x + 1, r.y + 1), (r.right - 3, r.y + 1), (r.x + 1, r.bottom - 3), (r.right - 3, r.bottom - 3)):
        c.fill(cx, cy, 2, 2, FOCUS if focus else GOLD)
    if title:
        tw = font.measure(title) + 12
        c.fill(r.x + 8, r.y, tw, 3, BLACK)
        c.text(r.x + 14, r.y - 3 if r.y >= 3 else r.y + 3, title, GOLD, group=group)
    return r


def keycap(c, x, y, label):
    """Small key cap. Returns its width."""
    w = max(11, font.measure(label) + 6)
    c.fill(x, y, w, 11, PANEL_HI)
    c.frame(x, y, w, 11, GOLD_DARK)
    c.hline(x + 1, y + 10, w - 2, BLACK)
    c.text(x + (w - font.measure(label)) // 2, y + 1, label, INK, shadow=None)
    return w


def hint_bar(scene, items, group='footer', y=456):
    """Translucent frosted footer legend of (keys, action) pairs, e.g. [('Z', 'Next')]."""
    r = window(scene, (0, y, 640, 480 - y), group, 'hints', opaque=False)
    c = scene.c
    x = 12
    cy = y + (r.h - 11) // 2
    for keys, action in items:
        need = sum(max(11, font.measure(k) + 6) + 2 for k in keys.split()) + font.measure(action) + 18
        if x + need > 628:
            c._issue(f'{group}: hint "{action}" does not fit')
            break
        for k in keys.split():
            x += keycap(c, x, cy, k) + 2
        x = c.text(x + 3, cy + 1, action, INK, group=group) + 14
    return r


def bar(c, x, y, w, h, frac, color, back=PANEL_LO):
    c.fill(x, y, w, h, back)
    n = max(0, min(w, int(round(w * frac))))
    if n:
        c.fill(x, y, n, h, color)
    c.frame(x - 1, y - 1, w + 2, h + 2, BLACK)


def chip(c, x, y, text, fg=BLACK, bg=GOLD):
    w = font.measure(text) + 6
    c.fill(x, y, w, 11, bg)
    c.text(x + 3, y + 1, text, fg, shadow=None)
    return w
