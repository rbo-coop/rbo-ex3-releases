"""Hotseat party setup: up to three players, each with a class and a save slot.

Every row is a pair of spinner fields (CLASS, SAVE). Up/Down moves between
fields, Left/Right changes the focused value, Z starts, X removes a guest."""
from . import data, font
from .canvas import Rect
from .theme import (BLACK, LOCK, DIM, FAINT, FOCUS, FOCUS_FILL, GOLD, GOLD_DARK, INK, OK,
                    PANEL, PANEL_HI, PANEL_LO, Scene, chip, hint_bar, window)

from pathlib import Path
import struct
import zlib

_CUSTOM_PORTRAIT_DIR = Path(__file__).resolve().parent / 'portraits'
_CUSTOM_PNG_CACHE = {}

# Face area of the engine's class card, below the card's top border and inside ◄ ► arrows.
PORTRAIT = Rect(42, 8, 130, 128)
THUMB_W, THUMB_H = PORTRAIT.w // 2, PORTRAIT.h // 2
CARD_BOTTOM = 160                   # the class card covers y < 160

# Fine horizontal center tweaks (in C_CREATE02.IMG px) for classes with asymmetric poses/weapons.
_FACE_X_NUDGE = {12: -14}


def crop_portrait(raw):
    """Copy the portrait out of a rendered 640x480 BGRA frame."""
    x, y, w, h = PORTRAIT
    out = bytearray(w * h * 4)
    for row in range(h):
        o = ((y + row) * 640 + x) * 4
        out[row * w * 4:(row + 1) * w * 4] = raw[o:o + w * 4]
    return bytes(out)


def _extract_sheet_portrait(px, sheet_w, job, dw, dh):
    """Extract one crisp premultiplied-alpha portrait from C_CREATE02.IMG (1024x1024 RGBA)."""
    col, row = job // 6, job % 6
    cx0, cy0 = col * 320, row * 160
    # Center on the median alpha pixel of the head band (y+10..y+95) so weapons don't pull the crop.
    head_xs = [x for y in range(cy0 + 10, cy0 + 95, 2)
               for x in range(cx0, cx0 + 320, 2)
               if px[(y * sheet_w + x) * 4 + 3] > 64]
    hx = head_xs[len(head_xs) // 2] if head_xs else (cx0 + 160)
    hx += _FACE_X_NUDGE.get(job, 0)
    src_h = 150.0
    src_w = src_h * dw / dh
    sx0 = max(float(cx0), min(float(cx0 + 320) - src_w, hx - src_w * 0.5))
    sy0 = float(cy0 + 2)
    out = bytearray(dw * dh * 4)
    # Precompute horizontal sample coordinates & weights once for all rows.
    xs = []
    for dx in range(dw):
        sx = sx0 + (dx + 0.5) * src_w / dw - 0.5
        x0 = max(cx0, min(cx0 + 319, int(sx)))
        x1 = min(cx0 + 319, x0 + 1)
        fx = max(0.0, min(1.0, sx - x0))
        xs.append((x0 * 4, x1 * 4, 1.0 - fx, fx))
    row_stride = sheet_w * 4
    inv255 = 1.0 / 255.0
    for dy in range(dh):
        t = dy / max(1, dh - 1)
        bg_r = 28.0 + 14.0 * t
        bg_g = 34.0 + 16.0 * t
        bg_b = 48.0 + 20.0 * t
        sy = sy0 + (dy + 0.5) * src_h / dh - 0.5
        y0 = max(cy0, min(cy0 + 151, int(sy)))
        y1 = min(cy0 + 151, y0 + 1)
        fy = max(0.0, min(1.0, sy - y0))
        iy = 1.0 - fy
        r0 = y0 * row_stride
        r1 = y1 * row_stride
        do = dy * dw * 4
        for xo0, xo1, ix, fx in xs:
            w00 = ix * iy
            w10 = fx * iy
            w01 = ix * fy
            w11 = fx * fy
            o00 = r0 + xo0
            o10 = r0 + xo1
            o01 = r1 + xo0
            o11 = r1 + xo1
            a00 = px[o00 + 3] * inv255
            a10 = px[o10 + 3] * inv255
            a01 = px[o01 + 3] * inv255
            a11 = px[o11 + 3] * inv255
            a = a00 * w00 + a10 * w10 + a01 * w01 + a11 * w11
            if a > 0.001:
                aw00 = a00 * w00
                aw10 = a10 * w10
                aw01 = a01 * w01
                aw11 = a11 * w11
                ia = 1.0 - a
                fr = int(px[o00] * aw00 + px[o10] * aw10 + px[o01] * aw01 + px[o11] * aw11 + bg_r * ia)
                fg = int(px[o00 + 1] * aw00 + px[o10 + 1] * aw10 + px[o01 + 1] * aw01 + px[o11 + 1] * aw11 + bg_g * ia)
                fb = int(px[o00 + 2] * aw00 + px[o10 + 2] * aw10 + px[o01 + 2] * aw01 + px[o11 + 2] * aw11 + bg_b * ia)
                out[do] = 255 if fb > 255 else fb
                out[do + 1] = 255 if fg > 255 else fg
                out[do + 2] = 255 if fr > 255 else fr
            else:
                out[do] = int(bg_b)
                out[do + 1] = int(bg_g)
                out[do + 2] = int(bg_r)
            out[do + 3] = 255
            do += 4
    return bytes(out)


def load_sheet_portraits(img_bytes, size=(PORTRAIT.w, PORTRAIT.h), jobs=range(14)):
    """Extract crisp BGRA portraits for all jobs directly from CG.PAC:C_CREATE02.IMG."""
    if not img_bytes or len(img_bytes) < 20:
        return {}
    w, h = struct.unpack_from('<II', img_bytes, 12)
    if w < 960 or h < 960 or len(img_bytes) < 20 + w * h * 4:
        return {}
    px = memoryview(img_bytes)[20:20 + w * h * 4]
    dw, dh = size
    return {j: _extract_sheet_portrait(px, w, j, dw, dh) for j in jobs if 0 <= j < 14}


# Secret boss character portrait metadata (extracted at runtime from DATA01.PAC).
_SECRET_PORTRAIT_SPEC = {
    14: ('DOPPELGANGER.DAT', 0, 0.58, -2, -4, -80, 50),
    15: ('KAFRA.DAT', 2, 0.66, 12, -8, -120, 120),
    16: ('BONGON.DAT', 0, 0.65, 0, -4, -90, 90),
    17: ('MUNAK.DAT', 0, 0.65, 0, -4, -90, 90),
}


def _decode_png_rgba(path):
    """Minimal stdlib 8-bit RGBA/RGB PNG decoder (no Pillow required)."""
    raw_file = Path(path).read_bytes()
    if len(raw_file) < 33 or raw_file[:8] != b'\x89PNG\r\n\x1a\n':
        return None
    pos = 8
    idat = bytearray()
    w = h = bd = ct = 0
    while pos + 12 <= len(raw_file):
        ln, typ = struct.unpack_from('>I4s', raw_file, pos)
        chunk = raw_file[pos + 8:pos + 8 + ln]
        pos += 12 + ln
        if typ == b'IHDR' and len(chunk) >= 10:
            w, h, bd, ct = struct.unpack('>IIBB', chunk[:10])
        elif typ == b'IDAT':
            idat.extend(chunk)
        elif typ == b'IEND':
            break
    if bd != 8 or ct not in (2, 6) or w <= 0 or h <= 0 or not idat:
        return None
    bpp = 4 if ct == 6 else 3
    stride = w * bpp
    raw = zlib.decompress(bytes(idat))
    if len(raw) < h * (stride + 1):
        return None
    out = bytearray(h * stride)
    for y in range(h):
        ft = raw[y * (stride + 1)]
        src = raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)]
        row = y * stride
        if ft == 0:
            out[row:row + stride] = src
            continue
        prev = (y - 1) * stride
        for x in range(stride):
            a = out[row + x - bpp] if x >= bpp else 0
            b = out[prev + x] if y > 0 else 0
            v = src[x]
            if ft == 1:
                out[row + x] = (v + a) & 255
            elif ft == 2:
                out[row + x] = (v + b) & 255
            elif ft == 3:
                out[row + x] = (v + ((a + b) >> 1)) & 255
            elif ft == 4:
                c = out[prev + x - bpp] if (y > 0 and x >= bpp) else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                out[row + x] = (v + pr) & 255
            else:
                return None
    if bpp == 3:
        rgba = bytearray(w * h * 4)
        for i in range(w * h):
            rgba[i * 4:i * 4 + 3] = out[i * 3:i * 3 + 3]
            rgba[i * 4 + 3] = 255
        return w, h, bytes(rgba)
    return w, h, bytes(out)


def load_custom_portrait(job, size=(PORTRAIT.w, PORTRAIT.h)):
    """Load a custom RGBA PNG portrait from ex3ui/portraits/<job>.png composited onto the card backdrop."""
    cached = _CUSTOM_PNG_CACHE.get(job)
    if cached is None:
        png_path = _CUSTOM_PORTRAIT_DIR / f'{job}.png'
        if not png_path.is_file():
            _CUSTOM_PNG_CACHE[job] = False
            return None
        try:
            decoded = _decode_png_rgba(png_path)
        except Exception:
            decoded = None
        _CUSTOM_PNG_CACHE[job] = decoded if decoded else False
        cached = _CUSTOM_PNG_CACHE[job]
    if not cached:
        return None
    sw, sh, px = cached
    dw, dh = size
    out = bytearray(dw * dh * 4)
    inv255 = 1.0 / 255.0
    if sw == dw and sh == dh:
        do = 0
        for dy in range(dh):
            t = dy / max(1, dh - 1)
            bg_r = 28.0 + 14.0 * t
            bg_g = 34.0 + 16.0 * t
            bg_b = 48.0 + 20.0 * t
            for dx in range(dw):
                a = px[do + 3] * inv255
                if a > 0.001:
                    ia = 1.0 - a
                    fb = int(px[do + 2] * a + bg_b * ia + 0.5)
                    fg = int(px[do + 1] * a + bg_g * ia + 0.5)
                    fr = int(px[do] * a + bg_r * ia + 0.5)
                    out[do] = 255 if fb > 255 else fb
                    out[do + 1] = 255 if fg > 255 else fg
                    out[do + 2] = 255 if fr > 255 else fr
                else:
                    out[do] = int(bg_b)
                    out[do + 1] = int(bg_g)
                    out[do + 2] = int(bg_r)
                out[do + 3] = 255
                do += 4
        return bytes(out)
    if sw == dw * 2 and sh == dh * 2:
        stride = sw * 4
        do = 0
        for dy in range(dh):
            t = dy / max(1, dh - 1)
            bg_r = 28.0 + 14.0 * t
            bg_g = 34.0 + 16.0 * t
            bg_b = 48.0 + 20.0 * t
            r0 = (dy * 2) * stride
            r1 = r0 + stride
            for dx in range(dw):
                o00, o10 = r0 + dx * 8, r0 + dx * 8 + 4
                o01, o11 = r1 + dx * 8, r1 + dx * 8 + 4
                a00, a10 = px[o00 + 3] * inv255, px[o10 + 3] * inv255
                a01, a11 = px[o01 + 3] * inv255, px[o11 + 3] * inv255
                a = 0.25 * (a00 + a10 + a01 + a11)
                if a > 0.001:
                    ia = 1.0 - a
                    fr = int(0.25 * (px[o00] * a00 + px[o10] * a10 + px[o01] * a01 + px[o11] * a11) + bg_r * ia + 0.5)
                    fg = int(0.25 * (px[o00 + 1] * a00 + px[o10 + 1] * a10 + px[o01 + 1] * a01 + px[o11 + 1] * a11) + bg_g * ia + 0.5)
                    fb = int(0.25 * (px[o00 + 2] * a00 + px[o10 + 2] * a10 + px[o01 + 2] * a01 + px[o11 + 2] * a11) + bg_b * ia + 0.5)
                    out[do] = 255 if fb > 255 else fb
                    out[do + 1] = 255 if fg > 255 else fg
                    out[do + 2] = 255 if fr > 255 else fr
                else:
                    out[do] = int(bg_b)
                    out[do + 1] = int(bg_g)
                    out[do + 2] = int(bg_r)
                out[do + 3] = 255
                do += 4
        return bytes(out)
    xs = []
    for dx in range(dw):
        sx = (dx + 0.5) * sw / dw - 0.5
        x0 = max(0, min(sw - 1, int(sx)))
        x1 = min(sw - 1, x0 + 1)
        fx = max(0.0, min(1.0, sx - x0))
        xs.append((x0 * 4, x1 * 4, 1.0 - fx, fx))
    stride = sw * 4
    do = 0
    for dy in range(dh):
        t = dy / max(1, dh - 1)
        bg_r = 28.0 + 14.0 * t
        bg_g = 34.0 + 16.0 * t
        bg_b = 48.0 + 20.0 * t
        sy = (dy + 0.5) * sh / dh - 0.5
        y0 = max(0, min(sh - 1, int(sy)))
        y1 = min(sh - 1, y0 + 1)
        fy = max(0.0, min(1.0, sy - y0))
        iy = 1.0 - fy
        r0, r1 = y0 * stride, y1 * stride
        for xo0, xo1, ix, fx in xs:
            w00, w10, w01, w11 = ix * iy, fx * iy, ix * fy, fx * fy
            o00, o10, o01, o11 = r0 + xo0, r0 + xo1, r1 + xo0, r1 + xo1
            a00, a10 = px[o00 + 3] * inv255, px[o10 + 3] * inv255
            a01, a11 = px[o01 + 3] * inv255, px[o11 + 3] * inv255
            a = a00 * w00 + a10 * w10 + a01 * w01 + a11 * w11
            if a > 0.001:
                aw00, aw10, aw01, aw11 = a00 * w00, a10 * w10, a01 * w01, a11 * w11
                ia = 1.0 - a
                fr = int(px[o00] * aw00 + px[o10] * aw10 + px[o01] * aw01 + px[o11] * aw11 + bg_r * ia + 0.5)
                fg = int(px[o00 + 1] * aw00 + px[o10 + 1] * aw10 + px[o01 + 1] * aw01 + px[o11 + 1] * aw11 + bg_g * ia + 0.5)
                fb = int(px[o00 + 2] * aw00 + px[o10 + 2] * aw10 + px[o01 + 2] * aw01 + px[o11 + 2] * aw11 + bg_b * ia + 0.5)
                out[do] = 255 if fb > 255 else fb
                out[do + 1] = 255 if fg > 255 else fg
                out[do + 2] = 255 if fr > 255 else fr
            else:
                out[do] = int(bg_b)
                out[do + 1] = int(bg_g)
                out[do + 2] = int(bg_r)
            out[do + 3] = 255
            do += 4
    return bytes(out)


def load_dat_portrait(pac_path, job, size=(PORTRAIT.w, PORTRAIT.h)):
    """Extract a crisp BGRA bust portrait for a secret boss character directly from DATA01.PAC."""
    spec = _SECRET_PORTRAIT_SPEC.get(job)
    if not spec or not pac_path:
        return None
    dat_name, sp_idx, bust_ratio, nudge_x, nudge_y, min_dx, max_dx = spec
    try:
        with open(pac_path, 'rb') as f:
            n = struct.unpack('<II', f.read(8))[1] ^ 0xe3df59ac
            if n <= 0 or n >= 100000:
                return None
            offset = 8 + 68 * n
            target_off = None
            for i in range(n):
                row = f.read(68)
                if len(row) < 68:
                    return None
                name = bytes(x ^ ((61 + 3 * i * k) & 255) for k, x in enumerate(row[:59])).split(b'\0')[0]
                sz = struct.unpack_from('<I', row, 64)[0] ^ 0xe3df59ac
                if name.upper() == dat_name.encode('ascii'):
                    target_off = offset
                    break
                offset += sz
            if target_off is None:
                return None
            f.seek(target_off)
            hdr = struct.unpack('<16I', f.read(64))
            sec2_off = target_off + hdr[10]
            f.seek(sec2_off)
            sec2_hdr = f.read(0x8cbc)
            tex_off = struct.unpack_from('<I', sec2_hdr, 0x8cb8)[0]
            piece_off = struct.unpack_from('<I', sec2_hdr, 0x18 + 4 * sp_idx)[0]
            f.seek(sec2_off + piece_off)
            pbuf = f.read(40 * 0x5c)
            pieces = []
            for k in range(40):
                rec = struct.unpack_from('<23i', pbuf, k * 0x5c)
                if rec[2] <= 0 or rec[3] <= 0:
                    continue
                if rec[0] < min_dx or rec[0] > max_dx:
                    continue
                pieces.append((rec[15], k, rec[0], rec[1], rec[2], rec[3], rec[10], rec[11], rec[12], rec[13], rec[14]))
            if not pieces:
                return None
            f.seek(sec2_off + tex_off)
            tb_hdr = f.read(0xf00)
            sheets = {}
            for ti in sorted({p[6] for p in pieces if 0 <= p[6] < 50}):
                toff = struct.unpack_from('<I', tb_hdr, 0x1c + 4 * ti)[0]
                tdim = struct.unpack_from('<I', tb_hdr, 0xd64 + 4 * ti)[0]
                if toff and tdim:
                    f.seek(sec2_off + tex_off + toff)
                    sheets[ti] = (tdim, f.read(tdim * tdim * 4))
    except OSError:
        return None
    cw, ch = 320, 320
    canvas = bytearray(cw * ch * 4)
    cx, cy = 160, 260
    for z, k, dx, dy, w, h, ti, u, v, sw, sh in sorted(pieces, key=lambda x: (-x[0], -x[1])):
        if ti not in sheets or sw <= 0 or sh <= 0 or w <= 0 or h <= 0:
            continue
        tdim, sdata = sheets[ti]
        scale = max(1, tdim // 256)
        su, sv, ssw, ssh = u * scale, v * scale, sw * scale, sh * scale
        for py in range(h):
            oy = cy + dy + py
            if not (0 <= oy < ch):
                continue
            sy = min(tdim - 1, sv + (py * ssh) // h)
            for px_i in range(w):
                ox = cx + dx + px_i
                if not (0 <= ox < cw):
                    continue
                sx = min(tdim - 1, su + (px_i * ssw) // w)
                so = (sy * tdim + sx) * 4
                a = sdata[so + 3]
                if a < 8:
                    continue
                do = (oy * cw + ox) * 4
                if a >= 250 or canvas[do + 3] == 0:
                    canvas[do:do + 4] = sdata[so:so + 4]
                else:
                    ia = 255 - a
                    canvas[do] = (sdata[so] * a + canvas[do] * ia) // 255
                    canvas[do + 1] = (sdata[so + 1] * a + canvas[do + 1] * ia) // 255
                    canvas[do + 2] = (sdata[so + 2] * a + canvas[do + 2] * ia) // 255
                    canvas[do + 3] = min(255, a + (canvas[do + 3] * ia) // 255)
    ys = [y for y in range(ch) for x in range(cw) if canvas[(y * cw + x) * 4 + 3] > 32]
    xs = [x for y in range(ch) for x in range(cw) if canvas[(y * cw + x) * 4 + 3] > 32]
    if not ys or not xs:
        return None
    y0, y1 = min(ys), max(ys)
    x0, x1 = min(xs), max(xs)
    dw, dh = size
    head_xs = [x for y in range(y0, y0 + max(10, (y1 - y0) // 2), 2)
               for x in range(x0, x1 + 1, 2) if canvas[(y * cw + x) * 4 + 3] > 64]
    mx = (head_xs[len(head_xs) // 2] if head_xs else (x0 + x1) // 2) + nudge_x
    bh = max(64, int((y1 - y0) * bust_ratio))
    bw = int(bh * dw / dh)
    sx0 = max(0, min(cw - bw, mx - bw // 2))
    sy0 = max(0, min(ch - bh, y0 + nudge_y))
    out = bytearray(dw * dh * 4)
    inv255 = 1.0 / 255.0
    xs_lut = []
    for dx_i in range(dw):
        sx = sx0 + (dx_i + 0.5) * bw / dw - 0.5
        ix0 = max(0, min(cw - 1, int(sx)))
        ix1 = min(cw - 1, ix0 + 1)
        fx = max(0.0, min(1.0, sx - ix0))
        xs_lut.append((ix0 * 4, ix1 * 4, 1.0 - fx, fx))
    stride = cw * 4
    for dy_i in range(dh):
        t = dy_i / max(1, dh - 1)
        bg_r = 28.0 + 14.0 * t
        bg_g = 34.0 + 16.0 * t
        bg_b = 48.0 + 20.0 * t
        sy = sy0 + (dy_i + 0.5) * bh / dh - 0.5
        iy0 = max(0, min(ch - 1, int(sy)))
        iy1 = min(ch - 1, iy0 + 1)
        fy = max(0.0, min(1.0, sy - iy0))
        iy = 1.0 - fy
        r0 = iy0 * stride
        r1 = iy1 * stride
        do = dy_i * dw * 4
        for xo0, xo1, ix, fx in xs_lut:
            w00, w10, w01, w11 = ix * iy, fx * iy, ix * fy, fx * fy
            o00, o10, o01, o11 = r0 + xo0, r0 + xo1, r1 + xo0, r1 + xo1
            a00, a10 = canvas[o00 + 3] * inv255, canvas[o10 + 3] * inv255
            a01, a11 = canvas[o01 + 3] * inv255, canvas[o11 + 3] * inv255
            a = a00 * w00 + a10 * w10 + a01 * w01 + a11 * w11
            if a > 0.005:
                aw00, aw10, aw01, aw11 = a00 * w00, a10 * w10, a01 * w01, a11 * w11
                ia = 1.0 - a
                fb = int(canvas[o00] * aw00 + canvas[o10] * aw10 + canvas[o01] * aw01 + canvas[o11] * aw11 + bg_b * ia)
                fg = int(canvas[o00 + 1] * aw00 + canvas[o10 + 1] * aw10 + canvas[o01 + 1] * aw01 + canvas[o11 + 1] * aw11 + bg_g * ia)
                fr = int(canvas[o00 + 2] * aw00 + canvas[o10 + 2] * aw10 + canvas[o01 + 2] * aw01 + canvas[o11 + 2] * aw11 + bg_r * ia)
                out[do] = 255 if fb > 255 else fb
                out[do + 1] = 255 if fg > 255 else fg
                out[do + 2] = 255 if fr > 255 else fr
            else:
                out[do] = int(bg_b)
                out[do + 1] = int(bg_g)
                out[do + 2] = int(bg_r)
            out[do + 3] = 255
            do += 4
    return bytes(out)


def hd_portrait_blits(model, hd_big, hd_small, include_rows=True):
    """Return 2x-HD (1280x960) blit tuples (bgra, w, h, x2, y2) for hero + row portraits."""
    blits = []
    index, _ = model.focused
    row = model.rows[index]
    hero_job = row['job'] if row['job'] is not None else model.rows[0]['job']
    if hero_job in hd_big:
        blits.append((hd_big[hero_job], PORTRAIT.w * 2, PORTRAIT.h * 2, 28, 32))
    if include_rows:
        for i, r in enumerate(model.rows):
            j = r['job']
            if j is not None and j in hd_small:
                blits.append((hd_small[j], THUMB_W * 2, THUMB_H * 2, 112, (ROW_Y[i] + 12) * 2))
    return blits


def thumbnail(portrait):
    """Smooth 2x2 box-averaged thumbnail (65x64 BGRA) from a 130x128 portrait."""
    w, h = PORTRAIT.w, PORTRAIT.h
    tw, th = THUMB_W, THUMB_H
    src = memoryview(portrait)
    out = bytearray(tw * th * 4)
    stride = w * 4
    do = 0
    for ty in range(th):
        r0 = (ty * 2) * stride
        r1 = r0 + stride
        for tx in range(tw):
            o0 = r0 + tx * 8
            o1 = r1 + tx * 8
            out[do] = (src[o0] + src[o0 + 4] + src[o1] + src[o1 + 4]) >> 2
            out[do + 1] = (src[o0 + 1] + src[o0 + 5] + src[o1 + 1] + src[o1 + 5]) >> 2
            out[do + 2] = (src[o0 + 2] + src[o0 + 6] + src[o1 + 2] + src[o1 + 6]) >> 2
            out[do + 3] = 255
            do += 4
    return bytes(out)


class PartySetup:
    def __init__(self, slots, leader_job, leader_slot=None, cheat_unlocked=False):
        self.slots = slots
        self.cheat_unlocked = bool(cheat_unlocked) or (leader_job in data.CHEAT_SECRET_JOBS)
        self.banner = ''
        self.confirm_delete = None   # None or [index, job, slot, yes_focused]
        first = leader_slot or slots.first_used(leader_job) or 1
        self.rows = [{'job': leader_job, 'slot': first},
                     {'job': None, 'slot': 1}, {'job': None, 'slot': 1}]
        self.focus = 1 if slots.exists(leader_job, first) else 0
        self.names = {}       # row index -> typed name while naming a guest

    def unlock_cheat(self):
        """Reveal cheat-gated characters (Bongun & Munak) and jump the active row to Bongun."""
        if self.cheat_unlocked:
            return False
        self.cheat_unlocked = True
        self.banner = 'Bongun & Munak unlocked!'
        index, _ = self.focused
        joinable = index == 0 or self.rows[index - 1]['job'] is not None
        target = index if joinable else 0
        self._set_job(target, data.CHEAT_SECRET_JOBS[0])
        self.focus = self.fields().index((target, 'class'))
        return True

    # Model -------------------------------------------------------------
    def fields(self):
        out = [(0, 'class'), (0, 'save')]
        if self.rows[0]['job'] is not None:
            out.append((1, 'class'))
            if self.rows[1]['job'] is not None:
                out += [(1, 'save'), (2, 'class')]
                if self.rows[2]['job'] is not None:
                    out.append((2, 'save'))
        return out

    @property
    def focused(self):
        fields = self.fields()
        self.focus = min(self.focus, len(fields) - 1)
        return fields[self.focus]

    def taken(self, job, slot, index):
        return any(i != index and r['job'] == job and r['slot'] == slot
                   for i, r in enumerate(self.rows))

    def _pick_slot(self, index):
        row = self.rows[index]
        job = row['job']
        if job is None:
            return
        free = [s for s in data.SLOTS if not self.taken(job, s, index)]
        used = [s for s in free if self.slots.exists(job, s)]
        row['slot'] = (used or free)[0]

    def _set_job(self, index, job):
        self.rows[index]['job'] = job
        if job is None:
            for later in range(index + 1, 3):
                self.rows[later]['job'] = None
        else:
            self._pick_slot(index)

    def handle(self, pressed):
        """pressed: newly pressed pad bits. Returns 'start', 'changed', 'deleted', 'back', or None."""
        if self.confirm_delete is not None:
            if pressed & 3:
                self.confirm_delete[3] = not self.confirm_delete[3]
                return 'changed'
            if pressed & 32:
                self.confirm_delete = None
                return 'changed'
            if pressed & 16:
                _, job, slot, confirmed = self.confirm_delete
                self.confirm_delete = None
                if confirmed:
                    if self.slots.delete(job, slot):
                        self.banner = f'Deleted Save {slot}'
                        return 'deleted'
                return 'changed'
            return None
        index, kind = self.focused
        row = self.rows[index]
        if pressed & 16:
            return 'start'
        if pressed & 64:
            if kind == 'save' and row['job'] is not None and self.slots.exists(row['job'], row['slot']):
                self.confirm_delete = [index, row['job'], row['slot'], False]
                return 'changed'
            return None
        if pressed & 4:
            self.focus = (self.focus - 1) % len(self.fields())
            return 'changed'
        if pressed & 8:
            self.focus = (self.focus + 1) % len(self.fields())
            return 'changed'
        if pressed & 32:
            if index > 0 and row['job'] is not None:
                self._set_job(index, None)
                self.focus = self.fields().index((index, 'class'))
                return 'changed'
            return 'back'
        step = 1 if pressed & 1 else -1 if pressed & 2 else 0
        if not step:
            return None
        if kind == 'class':
            pool = list(data.visible_jobs(self.cheat_unlocked))
            if row['job'] is not None and row['job'] not in pool:
                pool.append(row['job'])
            options = pool if index == 0 else [None] + pool
            current = options.index(row['job'])
            self._set_job(index, options[(current + step) % len(options)])
        else:
            slot = row['slot']
            for _ in range(3):
                slot = (slot - 1 + step) % 3 + 1
                if not self.taken(row['job'], slot, index):
                    row['slot'] = slot
                    break
        return 'changed'

    def players(self):
        return [(i, r['job'], r['slot']) for i, r in enumerate(self.rows) if r['job'] is not None]

    def state_key(self):
        cd = tuple(self.confirm_delete) if self.confirm_delete is not None else None
        return (self.focus, tuple((r['job'], r['slot']) for r in self.rows),
                tuple(sorted(self.names.items())), self.cheat_unlocked, self.banner, cd)


# Painting -----------------------------------------------------------------
ROW_Y = (168, 264, 360)
ROW_H = 90


def _stats_lines(stats):
    pairs = [f'{data.STATS[i]} {stats[i]}' for i in range(6)]
    return [pairs[0] + '  ' + pairs[1], pairs[2] + '  ' + pairs[3], pairs[4] + '  ' + pairs[5]]


def _save_card(scene, rect, info, chosen, focus, taken_by, group):
    c = scene.c
    r = window(scene, rect, group, f'save{info.slot}', opaque=chosen, focus=chosen and focus,
               fill=FOCUS_FILL if chosen else PANEL)
    inner = r.inset(5)
    head = f'SAVE {info.slot}'
    c.text(inner.x, inner.y, head, GOLD if chosen else DIM, box=(inner.x, inner.y, 48, 10), group=group)
    if chosen:
        chip(c, inner.right - font.measure('\u2714') - 6, inner.y - 1, '\u2714', BLACK, OK)
    if taken_by is not None:
        c.text(inner.x, inner.y + 22, f'Used by P{taken_by + 1}', FAINT, box=(inner.x, inner.y + 20, inner.w, 12), group=group)
        return
    if info.exists:
        c.text(inner.x, inner.y + 13, info.name, INK, box=(inner.x, inner.y + 12, inner.w, 10), group=group)
        c.text(inner.x, inner.y + 25, f'Lv {info.level}' if info.level else 'Saved', GOLD, box=(inner.x, inner.y + 24, inner.w, 10), group=group)
        if info.stats:
            for i, line in enumerate(_stats_lines(info.stats)):
                y = inner.y + 36 + i * 9
                if y + 9 > inner.bottom:
                    break
                c.text(inner.x, y, line, DIM, shadow=None, box=(inner.x, y, inner.w, 9), group=group)
    else:
        c.text(inner.x, inner.y + 18, 'Empty', FAINT, box=(inner.x, inner.y + 17, inner.w, 11), group=group)
        c.text(inner.x, inner.y + 32, '+ New character', OK if chosen else DIM,
               box=(inner.x, inner.y + 31, inner.w, 11), group=group)


def _row(scene, model, index, portraits):
    c = scene.c
    row = model.rows[index]
    y = ROW_Y[index]
    group = f'row{index + 1}'
    fidx, fkind = model.focused
    active = fidx == index
    joinable = index == 0 or model.rows[index - 1]['job'] is not None
    r = window(scene, (6, y, 628, ROW_H), group, 'panel', focus=active)
    # Player badge
    badge = c.mark(group, 'badge', (14, y + 8, 36, ROW_H - 16))
    c.fill(*badge, GOLD if row['job'] is not None else PANEL_HI)
    c.text(0, badge.y + (badge.h - 18) // 2, f'P{index + 1}', BLACK if row['job'] is not None else FAINT,
           scale=2, shadow=None, box=badge, align='center', group=group)
    # Thumbnail
    thumb = c.mark(group, 'thumb', (56, y + 12, THUMB_W, THUMB_H))
    c.frame(thumb.x - 1, thumb.y - 1, thumb.w + 2, thumb.h + 2, GOLD_DARK)
    job = row['job']
    if job is not None and job in portraits:
        c.blit_bgra(thumbnail(portraits[job]), THUMB_W, THUMB_H, thumb.x, thumb.y)
    else:
        c.fill(*thumb, PANEL_LO)
        mark = '?' if job is not None else '-'
        c.text(0, thumb.y + (thumb.h - 18) // 2, mark, FAINT, scale=2, box=thumb, align='center', group=group)
    # Class field
    field = c.mark(group, 'class', (160, y + 8, 146, 28))
    focus_class = active and fkind == 'class'
    c.fill(*field, FOCUS_FILL if focus_class else PANEL_LO)
    c.frame(*field, FOCUS if focus_class else GOLD_DARK)
    c.text(field.x + 4, field.y + 2, 'CLASS', DIM, shadow=None, box=(field.x + 4, field.y + 2, 60, 9), group=group)
    if not joinable:
        value = 'Needs P2'
    elif job is None:
        value = 'Not playing'
    else:
        value = data.class_label(job)
    label_box = Rect(field.x + 14, field.y + 14, field.w - 28, 10)
    c.text(0, label_box.y, value, INK if job is not None else DIM, box=label_box, align='center', group=group)
    if joinable:
        arrow = FOCUS if focus_class else GOLD_DARK
        c.text(field.x + 4, label_box.y, '\u25c4', arrow, group=group)
        c.text(field.right - 8, label_box.y, '\u25ba', arrow, group=group)
    # Status line under the class field
    status = c.mark(group, 'status', (160, y + 42, 146, 40))
    if job is None:
        hint = 'Press \u25c4 \u25ba to join' if joinable else 'P2 must join first'
        c.paragraph(status, hint, FAINT, group=group)
    else:
        info = model.slots.info(job, row['slot'])
        if index in model.names:
            text = 'Name: ' + (model.names[index] or '_')
            c.paragraph(status, text, FOCUS, group=group)
        elif info.exists:
            c.paragraph(status, f'Continue {info.name}', OK, group=group)
        else:
            c.paragraph(status, 'Create a new character in this slot', DIM, group=group)
    # Save cards
    if job is not None:
        focus_save = active and fkind == 'save'
        for n, slot in enumerate(data.SLOTS):
            info = model.slots.info(job, slot)
            other = next((i for i, o in enumerate(model.rows)
                          if i != index and o['job'] == job and o['slot'] == slot), None)
            _save_card(scene, (314 + n * 106, y + 8, 100, ROW_H - 16), info,
                       slot == row['slot'], focus_save, other, group)
        if focus_save:
            c.frame(312, y + 6, 316, ROW_H - 12, FOCUS)
    return r


def _hero(scene, model, portraits):
    c = scene.c
    group = 'hero'
    window(scene, (0, 0, 640, CARD_BOTTOM + 4), group, 'panel', opaque=True, fill=PANEL_LO)
    index, kind = model.focused
    row = model.rows[index]
    job = row['job'] if row['job'] is not None else model.rows[0]['job']
    frame = c.mark(group, 'portrait', (12, 14, PORTRAIT.w + 4, PORTRAIT.h + 4))
    c.frame(*frame, GOLD)
    if job in portraits:
        c.blit_bgra(portraits[job], PORTRAIT.w, PORTRAIT.h, frame.x + 2, frame.y + 2)
    else:
        c.fill(*frame.inset(2), PANEL)
        c.text(0, frame.y + 60, 'Loading portrait', FAINT, box=frame.inset(4), align='center', group=group)
    x = frame.right + 16
    tw = 630 - x
    c.text(x, 10, 'PARTY SETUP', GOLD, scale=2, box=(x, 8, 200, 20), group=group)
    remote = getattr(model, 'remote', False)
    banner = getattr(model, 'banner', '')
    header_right = banner or ('Online guest' if remote else 'Up to 3 players, one keyboard')
    c.text(0, 13, header_right, OK if banner else DIM,
           box=(424, 12, 206, 11), align='right', group=group)
    c.hline(x, 32, 640 - x - 10, GOLD_DARK)
    who = 'Guest' if remote else f'P{index + 1}'
    if row['job'] is None:
        c.text(x, 42, f'{who} \u00b7 Not playing', INK, scale=2, box=(x, 40, tw, 20), group=group)
        c.paragraph((x, 66, tw, 40), 'Choose a class with \u25c4 \u25ba to add this player. '
                    'Guests share the stage with P1 and save their own progress.', DIM, group=group)
        return
    c.text(x, 42, f'{who} \u00b7 {data.class_label(job)}', INK, scale=2, box=(x, 40, tw, 20), group=group)
    c.paragraph((x, 66, tw, 22), data.class_blurb(job), DIM, group=group)
    info = model.slots.info(job, row['slot'])
    box = c.mark(group, 'slot', (x, 94, tw, 62))
    c.fill(*box, PANEL)
    c.frame(*box, GOLD_DARK)
    if info.exists:
        level = f'  \u00b7  Lv {info.level}' if info.level else ''
        c.text(box.x + 8, box.y + 6, f'SAVE {info.slot}  \u00b7  {info.name}{level}', GOLD,
               box=(box.x + 8, box.y + 5, box.w - 16, 10), group=group)
        if info.stats:
            for i, name in enumerate(data.STATS):
                sx = box.x + 8 + i * 66
                cell = Rect(sx, box.y + 22, 60, 30)
                c.fill(*cell, PANEL_LO)
                c.text(0, cell.y + 3, name, DIM, shadow=None, box=cell, align='center', group=group)
                c.text(0, cell.y + 15, str(info.stats[i]), INK, box=cell, align='center', group=group)
        else:
            c.paragraph((box.x + 8, box.y + 22, box.w - 16, 30), 'Saved character. Stats show after loading.', DIM, group=group)
    else:
        c.text(box.x + 8, box.y + 6, f'SAVE {info.slot}  \u00b7  Empty', GOLD,
               box=(box.x + 8, box.y + 5, box.w - 16, 10), group=group)
        c.paragraph((box.x + 8, box.y + 22, box.w - 16, 34),
                    'Start here to create a new character: name, then status and skill trees.', DIM, group=group)


def paint(model, portraits, strict=False):
    scene = Scene(strict)
    _hero(scene, model, portraits)
    for index in range(3):
        _row(scene, model, index, portraits)
    if model.confirm_delete is not None:
        _, djob, dslot, yes_sel = model.confirm_delete
        info = model.slots.info(djob, dslot)
        c = scene.c
        box = window(scene, (110, 192, 420, 118), 'del', 'dialog', opaque=True, focus=True)
        c.text(0, box.y + 12, f'DELETE SAVE {dslot}?', LOCK, scale=2, box=box.inset(10), align='center', group='del')
        lv_txt = f'Lv {info.level} ' if info.level else ''
        who = f'{info.name}  ({lv_txt}{data.class_label(djob)})'
        c.text(0, box.y + 38, who, INK, box=box.inset(10), align='center', group='del')
        c.text(0, box.y + 54, 'This permanently erases the character save.', DIM, box=box.inset(10), align='center', group='del')
        cancel_r = c.mark('del', 'cancel', (box.x + 56, box.y + 76, 134, 26))
        delete_r = c.mark('del', 'confirm', (box.x + 230, box.y + 76, 134, 26))
        c.fill(*cancel_r, FOCUS_FILL if not yes_sel else PANEL_LO)
        c.frame(*cancel_r, FOCUS if not yes_sel else GOLD_DARK)
        c.text(0, cancel_r.y + 8, 'Cancel', INK if not yes_sel else DIM, box=cancel_r, align='center', group='del')
        c.fill(*delete_r, FOCUS_FILL if yes_sel else PANEL_LO)
        c.frame(*delete_r, LOCK if yes_sel else GOLD_DARK)
        c.text(0, delete_r.y + 8, 'Delete Save', LOCK if yes_sel else DIM, box=delete_r, align='center', group='del')
        hint_bar(scene, [('\u25c4 \u25ba', 'Choose'), ('Z', 'Confirm'), ('X', 'Cancel')])
        return scene.finish()
    index, kind = model.focused
    items = [('\u25b2 \u25bc', 'Move'),
             ('\u25c4 \u25ba', 'Change class' if kind == 'class' else 'Choose save'),
             ('Z', 'Start')]
    row = model.rows[index]
    if kind == 'save' and row['job'] is not None and model.slots.exists(row['job'], row['slot']):
        items.append(('C', 'Delete save'))
    if index > 0 and row['job'] is not None:
        items.append(('X', 'Remove player'))
    else:
        items.append(('X', 'Title'))
    hint_bar(scene, items)
    return scene.finish()


def paint_name(model, index, typed, portraits, strict=False):
    """Name entry for a guest creating a new character."""
    scene = Scene(strict)
    _hero(scene, model, portraits)
    for i in range(3):
        _row(scene, model, i, portraits)
    c = scene.c
    box = window(scene, (120, 200, 400, 110), 'name', 'dialog', opaque=True, focus=True)
    job = model.rows[index]['job']
    c.text(0, box.y + 12, f'P{index + 1} \u00b7 {data.class_label(job)} \u00b7 SAVE {model.rows[index]["slot"]}',
           GOLD, box=box.inset(10), align='center', group='name')
    c.text(0, box.y + 30, 'Name your character', INK, scale=2, box=box.inset(10), align='center', group='name')
    field = c.mark('name', 'field', (box.x + 100, box.y + 60, 200, 26))
    c.fill(*field, PANEL_LO)
    c.frame(*field, FOCUS)
    c.text(0, field.y + 4, (typed or '') + '_', INK, scale=2, box=field.inset(4), align='center', group='name')
    hint_bar(scene, [('A-Z 0-9', 'Type'), ('Delete', 'Erase'), ('Return', 'Accept'), ('Esc', 'Back')])
    return scene.finish()
