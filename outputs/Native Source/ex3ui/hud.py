"""Crisp 2x battle HUD pill textures for cast skill names and buff timers."""
from functools import lru_cache
import re, unicodedata
from . import font

# Known compact/abbreviated skill names (case-insensitive key without spaces/punctuation)
_SKILL_NAMES = {
    # Thief
    'backslide': 'Backslide',
    'backstep': 'Backslide',
    'bckslide': 'Backslide',
    'bckslid': 'Backslide',
    'sandattack': 'Sand Attack',
    'sandatk': 'Sand Attack',
    'sprinklesand': 'Sand Attack',
    'sandspray': 'Sand Attack',
    'throwstone': 'Throw Stone',
    'thrwstone': 'Throw Stone',
    'throwstn': 'Throw Stone',
    'stonefling': 'Throw Stone',
    'stonethrow': 'Throw Stone',
    'rockthrow': 'Throw Stone',
    'findstone': 'Find Stone',
    'pickstone': 'Find Stone',
    'fndstone': 'Find Stone',
    'doubleattack': 'Double Attack',
    'dblattack': 'Double Attack',
    'dblatk': 'Double Attack',
    'doubleatk': 'Double Attack',
    'steal': 'Steal',
    'hiding': 'Hiding',
    'hide': 'Hiding',
    'envenom': 'Envenom',
    'enven': 'Envenom',
    'detoxify': 'Detoxify',
    'detox': 'Detoxify',
    'venomdust': 'Venom Dust',
    'vdust': 'Venom Dust',
    'venomknife': 'Venom Knife',
    'vknife': 'Venom Knife',
    # Archer
    'doublestrafe': 'Double Strafe',
    'doublestrafing': 'Double Strafe',
    'dblstrafe': 'Double Strafe',
    'dstrafe': 'Double Strafe',
    'dblstrf': 'Double Strafe',
    'doublestrf': 'Double Strafe',
    'arrowshower': 'Arrow Shower',
    'arwshower': 'Arrow Shower',
    'arrowshwr': 'Arrow Shower',
    'arwshwr': 'Arrow Shower',
    'ashower': 'Arrow Shower',
    'chargedarrow': 'Charged Arrow',
    'chargearrow': 'Charged Arrow',
    'chrgarrow': 'Charged Arrow',
    'chrgdarrow': 'Charged Arrow',
    'chgarrow': 'Charged Arrow',
    'carrow': 'Charged Arrow',
    'arrowcrafting': 'Arrow Crafting',
    'arrowcraft': 'Arrow Crafting',
    'arwcraft': 'Arrow Crafting',
    'crafting': 'Arrow Crafting',
    'craftingi': 'Arrow Crafting',
    'craftarrow': 'Arrow Crafting',
    'makearrow': 'Arrow Crafting',
    'makearrows': 'Arrow Crafting',
    'improveconcentration': 'Improve Concentration',
    'improveconc': 'Improve Concentration',
    'impconc': 'Improve Concentration',
    'attentionconcentrate': 'Improve Concentration',
    'concentrate': 'Improve Concentration',
    'concentration': 'Improve Concentration',
    'conc': 'Improve Concentration',
    # Swordman
    'magnumbreak': 'Magnum Break',
    'mgnmbreak': 'Magnum Break',
    'magnumbrk': 'Magnum Break',
    'mgnmbrk': 'Magnum Break',
    'magbreak': 'Magnum Break',
    'mbreak': 'Magnum Break',
    'magnum': 'Magnum Break',
    'autoberserk': 'Auto Berserk',
    'autobrsrk': 'Auto Berserk',
    'aberserk': 'Auto Berserk',
    'berserk': 'Auto Berserk',
    'brsrk': 'Auto Berserk',
    'fatalblow': 'Fatal Blow',
    'fatalblw': 'Fatal Blow',
    'fblow': 'Fatal Blow',
    'vitalblow': 'Fatal Blow',
    'bash': 'Bash',
    'provoke': 'Provoke',
    'provk': 'Provoke',
    'endure': 'Endure',
    'endr': 'Endure',
    'twohandquicken': '2H Quicken',
    'autoguard': 'Auto Guard',
    # Magician
    'firebolt': 'Fire Bolt',
    'fbolt': 'Fire Bolt',
    'fireblt': 'Fire Bolt',
    'fireball': 'Fireball',
    'fball': 'Fireball',
    'coldbolt': 'Cold Bolt',
    'cbolt': 'Cold Bolt',
    'coldblt': 'Cold Bolt',
    'icebolt': 'Cold Bolt',
    'lightningbolt': 'Lightning Bolt',
    'ltngbolt': 'Lightning Bolt',
    'lightbolt': 'Lightning Bolt',
    'lightnbolt': 'Lightning Bolt',
    'ltnbolt': 'Lightning Bolt',
    'lbolt': 'Lightning Bolt',
    'lightning': 'Lightning Bolt',
    'thunderstorm': 'Thunderstorm',
    'thndrstrm': 'Thunderstorm',
    'thundrstrm': 'Thunderstorm',
    'thdrstorm': 'Thunderstorm',
    'thdrstrm': 'Thunderstorm',
    'tstorm': 'Thunderstorm',
    'thunder': 'Thunderstorm',
    'soulstrike': 'Soul Strike',
    'soulstrk': 'Soul Strike',
    'soulstr': 'Soul Strike',
    'sstrike': 'Soul Strike',
    'napalmbeat': 'Napalm Beat',
    'napalmbt': 'Napalm Beat',
    'nbeat': 'Napalm Beat',
    'mindblast': 'Napalm Beat',
    'mblast': 'Napalm Beat',
    'napalm': 'Napalm Beat',
    'firewall': 'Fire Wall',
    'fwall': 'Fire Wall',
    'safetywall': 'Safety Wall',
    'sftywall': 'Safety Wall',
    'swall': 'Safety Wall',
    'safewall': 'Safety Wall',
    'stonecurse': 'Stone Curse',
    'stncurse': 'Stone Curse',
    'scurse': 'Stone Curse',
    'petrify': 'Stone Curse',
    'frostdiver': 'Frost Diver',
    'frstdiver': 'Frost Diver',
    'frstdivr': 'Frost Diver',
    'fdiver': 'Frost Diver',
    'icediver': 'Frost Diver',
    'energycoat': 'Energy Coat',
    'enrgycoat': 'Energy Coat',
    'ecoat': 'Energy Coat',
    'manaveil': 'Energy Coat',
    'mveil': 'Energy Coat',
    'manacoat': 'Energy Coat',
    'manashield': 'Energy Coat',
    'energyshield': 'Energy Coat',
    'sight': 'Sight',
    # Merchant
    'cartrevolution': 'Cart Revolution',
    'cartrev': 'Cart Revolution',
    'cartrevo': 'Cart Revolution',
    'crevolution': 'Cart Revolution',
    'crev': 'Cart Revolution',
    'crazyuproar': 'Crazy Uproar',
    'crzyuproar': 'Crazy Uproar',
    'cuproar': 'Crazy Uproar',
    'loudvoice': 'Crazy Uproar',
    'loudexclamation': 'Crazy Uproar',
    'uproar': 'Crazy Uproar',
    'pushcart': 'Pushcart',
    'pushcrt': 'Pushcart',
    'pcart': 'Pushcart',
    'vending': 'Vending',
    'vend': 'Vending',
    'mammonite': 'Mammonite',
    'mammon': 'Mammonite',
    'mamonite': 'Mammonite',
    'discount': 'Discount',
    'dscnt': 'Discount',
    'overcharge': 'Overcharge',
    'ovrcharge': 'Overcharge',
    'ovrchrg': 'Overcharge',
    'ocharge': 'Overcharge',
    # Acolyte
    'heal': 'Heal',
    'cure': 'Cure',
    'holylight': 'Holy Light',
    'holylgt': 'Holy Light',
    'holylt': 'Holy Light',
    'hlight': 'Holy Light',
    'demonbane': 'Demon Bane',
    'dbane': 'Demon Bane',
    'dmnban': 'Demon Bane',
    'signumcrucis': 'Signum Crucis',
    'signumcrusis': 'Signum Crucis',
    'scrucis': 'Signum Crucis',
    'signum': 'Signum Crucis',
    'increaseagi': 'Increase AGI',
    'increaseagility': 'Increase AGI',
    'incagi': 'Increase AGI',
    'incagility': 'Increase AGI',
    'agiup': 'Increase AGI',
    'agilityup': 'Increase AGI',
    'decreaseagi': 'Decrease AGI',
    'decreaseagility': 'Decrease AGI',
    'decagi': 'Decrease AGI',
    'decagility': 'Decrease AGI',
    'agidown': 'Decrease AGI',
    'agilitydown': 'Decrease AGI',
    'angelus': 'Angelus',
    'angel': 'Angelus',
    'blessing': 'Blessing',
    'bless': 'Blessing',
    'teleport': 'Teleport',
    'tele': 'Teleport',
    'pneuma': 'Pneuma',
    # Novice
    'firstaid': 'First Aid',
    'faid': 'First Aid',
    'playdead': 'Play Dead',
    'trickdead': 'Play Dead',
    'feigndeath': 'Play Dead',
}

# Japanese skill-cast strings -> clean English pill labels
_JP_SKILL_NAMES = {
    '露店開設': 'Vending',
    'プッシュカート': 'Pushcart',
    'カートレボリューション': 'Cart Revolution',
    'メマーナイト': 'Mammonite',
    'ラウドボイス': 'Crazy Uproar',
    'ディスカウント': 'Discount',
    'オーバーチャージ': 'Overcharge',
    'バッシュ': 'Bash',
    'マグナムブレイク': 'Magnum Break',
    'プロボック': 'Provoke',
    'インデュア': 'Endure',
    'オートバーサーク': 'Auto Berserk',
    '急所攻撃': 'Fatal Blow',
    'ダブルストレイフィング': 'Double Strafe',
    'チャージアロー': 'Charged Arrow',
    'アローシャワー': 'Arrow Shower',
    '集中力向上': 'Improve Concentration',
    '矢作成': 'Arrow Crafting',
    '矢を装備してください': 'Please equip arrows.',
    'ファイアーボルト': 'Fire Bolt',
    'ファイアーボール': 'Fireball',
    'ファイアーウォール': 'Fire Wall',
    'コールドボルト': 'Cold Bolt',
    'フロストダイバー': 'Frost Diver',
    'ライトニングボルト': 'Lightning Bolt',
    'サンダーストーム': 'Thunderstorm',
    'ソウルストライク': 'Soul Strike',
    'ナパームビート': 'Napalm Beat',
    'セイフティウォール': 'Safety Wall',
    'セイフティーウォール': 'Safety Wall',
    'ストーンカース': 'Stone Curse',
    'エナジーコート': 'Energy Coat',
    'サイト': 'Sight',
    'ヒール': 'Heal',
    'キュアー': 'Cure',
    'ブレッシング': 'Blessing',
    '速度増加': 'Increase AGI',
    '速度減少': 'Decrease AGI',
    'エンジェラス': 'Angelus',
    'ホーリーライト': 'Holy Light',
    'シグナムクルシス': 'Signum Crucis',
    'デーモンベイン': 'Demon Bane',
    'テレポート': 'Teleport',
    'ニューマ': 'Pneuma',
    '砂まき': 'Sand Attack',
    '石投げ': 'Throw Stone',
    '石拾い': 'Find Stone',
    'スティール': 'Steal',
    'ハイディング': 'Hiding',
    'インベナム': 'Envenom',
    '解毒': 'Detoxify',
    'バックステップ': 'Backslide',
    'ダブルアタック': 'Double Attack',
    'おうきゅうてあて': 'First Aid',
    'しんだふり': 'Play Dead',
}

# Buff/status ID (actor + 0x958 node[2]) -> (short label, 0xRRGGBB)
BUFF_INFO = {
    3: ('STUN', 0xffd248),      # Fatal Blow stun
    4: ('BERSERK', 0xff6848),
    10: ('PROVOKE', 0xff9448),
    11: ('ENDURE', 0xffd248),
    18: ('CONC', 0x70e8ff),
    19: ('ECOAT', 0x98b8ff),
    24: ('STONE', 0xb8b0a0),    # Stone Curse
    30: ('FROZEN', 0x78d8ff),   # Frost Diver
    35: ('UPROAR', 0xffa848),
    43: ('BLIND', 0xc080ff),
    46: ('STUN', 0xffd248),     # Throw Stone stun
    51: ('POISON', 0x90e860),
    58: ('AGI+', 0x60f0c8),
    59: ('AGI-', 0xd080ff),
    60: ('DEF-', 0xff8080),     # Signum Crucis DEF down
    61: ('ANGEL', 0x80d8ff),
    62: ('BLESS', 0xffe478),
    68: ('POISON', 0x90e860),   # Monster Poison
    69: ('SLOW', 0xd080ff),     # Monster Decrease AGI / Slow
    70: ('STUN', 0xffd248),     # Monster Stun
    72: ('CURSE', 0xc860ff),    # Monster Curse
    73: ('QUAG', 0xa89870),     # Quagmire (AGI% & speed% debuff)
    74: ('FROZEN', 0x78d8ff),   # Monster Freeze / Storm Gust
    75: ('POWER+', 0xffa848),   # ATK% + LUK buff
    1003: ('HASTE', 0x60f0c8),
    0x10000: ('ITEM', 0x68e0ff),
}

# Fallback status label/color by actor + 0x958 node[1] (status kind bit)
STATUS_KIND_INFO = {
    3: ('POISON', 0x90e860),
    4: ('BLIND', 0xc080ff),
    7: ('CURSE', 0xc860ff),
    8: ('STUN', 0xffd248),
    9: ('FROZEN', 0x78d8ff),
    10: ('STONE', 0xb8b0a0),
    11: ('SLEEP', 0xa898ff),
    12: ('SLOW', 0xd080ff),
    13: ('ECOAT', 0x98b8ff),
    14: ('PROVOKE', 0xff9448),
    15: ('QUAG', 0xa89870),
}


def clean_skill_text(raw: bytes) -> str | None:
    """Decode and clean a skill-cast bubble string. Returns None for pure JP text."""
    if not raw:
        return None
    raw = raw.split(b'\x00', 1)[0]
    if not raw:
        return None
    text = None
    for enc in ('cp932', 'utf-8'):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if not text:
        return None
    text = unicodedata.normalize('NFKC', text)
    # Split on both real newlines and EX3's literal \r / \n escape sequences.
    raw_lines = [ln.strip() for ln in re.split(r'(?:\\[rRnN]|[\r\n])+', text) if ln.strip()]
    if not raw_lines:
        return None
    cleaned_lines = []
    for ln in raw_lines:
        ln = ''.join(ch for ch in ln if unicodedata.category(ch) not in ('Cc', 'Cf'))
        ln = re.sub(r'\\[tT]', ' ', ln).strip()
        if ln:
            cleaned_lines.append(ln)
    if not cleaned_lines:
        return None
    # Check Japanese skill-cast names on single-line bubbles.
    if len(cleaned_lines) == 1:
        one = cleaned_lines[0]
        had_bang = one.endswith('!') or one.endswith('！')
        jp_core = one.rstrip('!！?？.。 ').strip()
        if jp_core in _JP_SKILL_NAMES:
            return _JP_SKILL_NAMES[jp_core] + ('!' if had_bang else '')
    joined = ' '.join(cleaned_lines)
    # Keep only strings whose main content is ASCII (so pure JP dialogue stays on EX3's JP font).
    ascii_chars = sum(1 for ch in joined if 32 <= ord(ch) < 127)
    if ascii_chars == 0 or ascii_chars * 2 < len(joined):
        return None
    out_lines = []
    for ln in cleaned_lines:
        ln = ''.join(ch for ch in ln if 32 <= ord(ch) < 127).strip()
        if not ln:
            continue
        # Normalize known skill names (single-line casts without dialogue colons).
        if len(cleaned_lines) == 1 and ':' not in ln:
            had_bang = ('!' in ln)
            core = ln.rstrip('! ').strip()
            key = re.sub(r'[^a-z0-9]', '', core.lower())
            if key in _SKILL_NAMES:
                out_lines.append(_SKILL_NAMES[key] + ('!' if had_bang else ''))
                continue
            if ' ' not in core and '?' not in core and '.' not in core and any(c.islower() for c in core) and any(c.isupper() for c in core[1:]):
                ln = re.sub(r'(?<=[a-z])(?=[A-Z])', ' ', core) + ('!' if had_bang else '')
        # Word-wrap long NPC dialogue lines cleanly so text is never cut off.
        max_cols = 36
        if len(ln) <= max_cols:
            out_lines.append(ln)
        else:
            words = ln.split(' ')
            cur = ''
            for w in words:
                if not cur:
                    cur = w
                elif len(cur) + 1 + len(w) <= max_cols:
                    cur += ' ' + w
                else:
                    out_lines.append(cur)
                    cur = w
            if cur:
                out_lines.append(cur)
    if not out_lines:
        return None
    return '\n'.join(out_lines[:4])


def _bgra(rgb: int, a: int = 255) -> bytes:
    return bytes((rgb & 0xff, (rgb >> 8) & 0xff, (rgb >> 16) & 0xff, a))


def _blit_outlined(buf: bytearray, bw: int, bh: int, x0: int, y0: int, text: str, fg: bytes, outline: bytes | None, scale: int = 2) -> int:
    def stamp(ox: int, oy: int, col: bytes) -> None:
        x = x0 + ox
        for ch in text:
            gw, rows = font.glyph(ch)
            for ry, bits in enumerate(rows):
                py0 = y0 + oy + ry * scale
                if py0 < 0 or py0 + scale > bh:
                    continue
                for rx, bit in enumerate(bits):
                    if bit != '#':
                        continue
                    px0 = x + rx * scale
                    if px0 < 0 or px0 + scale > bw:
                        continue
                    for dy in range(scale):
                        i = ((py0 + dy) * bw + px0) * 4
                        buf[i:i + 4 * scale] = col * scale
            x += (gw + font.ADVANCE_GAP) * scale

    if outline:
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
            stamp(ox, oy, outline)
    stamp(0, 0, fg)
    return font.measure(text, scale)


def _draw_pill_bg(w: int, h: int, fill: bytes, border_hi: bytes, border_lo: bytes) -> bytearray:
    buf = bytearray(w * h * 4)
    row_fill = fill * (w - 4)
    for y in range(2, h - 2):
        i = (y * w + 2) * 4
        buf[i:i + (w - 4) * 4] = row_fill
    # Top & bottom borders (2px, 2px corner bevel)
    for y in (0, 1):
        i = (y * w + 2) * 4
        buf[i:i + (w - 4) * 4] = border_hi * (w - 4)
    for y in (h - 2, h - 1):
        i = (y * w + 2) * 4
        buf[i:i + (w - 4) * 4] = border_lo * (w - 4)
    # Left & right borders
    for y in range(2, h - 2):
        il = (y * w) * 4
        ir = (y * w + w - 2) * 4
        buf[il:il + 8] = border_hi * 2
        buf[ir:ir + 8] = border_lo * 2
    return buf


@lru_cache(maxsize=256)
def render_skill_pill(text: str):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) rendered at 2x (supports multi-line)."""
    scale = 2
    lines = text.split('\n')
    line_h = 7 * scale
    line_gap = 6
    tw_txt = max(font.measure(ln, scale) for ln in lines)
    pad_x, pad_y = 14, 8
    tw = tw_txt + pad_x * 2
    th = len(lines) * line_h + (len(lines) - 1) * line_gap + pad_y * 2
    # Clear frosted twilight-slate bubble (gentle contrast over bright gameplay)
    buf = _draw_pill_bg(tw, th, _bgra(0x283a54, 186), _bgra(0xe8d8a8, 224), _bgra(0x88a0be, 212))
    fg = _bgra(0xfcfdff, 255)
    ol = _bgra(0x142032, 224)
    y = pad_y
    for ln in lines:
        lw_line = font.measure(ln, scale)
        x = pad_x if len(lines) > 1 else (((tw - lw_line) // 2) & ~1)
        _blit_outlined(buf, tw, th, x, y, ln, fg, ol, scale)
        y += line_h + line_gap
    return (tw + 1) // 2, (th + 1) // 2, tw, th, bytes(buf)


@lru_cache(maxsize=256)
def render_fps_pill(fps: int):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) for a compact 2x HD top-left FPS pill."""
    scale = 2
    val = max(0, min(999, int(fps)))
    val_txt = str(val)
    unit_txt = 'FPS'
    vw = font.measure(val_txt, scale)
    uw = font.measure(unit_txt, scale)
    gap = 6
    pad_x, pad_y = 10, 6
    tw = vw + gap + uw + pad_x * 2
    th = 7 * scale + pad_y * 2
    val_rgb = 0x8ef0b8 if val >= 50 else (0xffe078 if val >= 30 else 0xff8888)
    buf = _draw_pill_bg(tw, th, _bgra(0x22344e, 180), _bgra(0x88c8f4, 215), _bgra(0x52749c, 200))
    ol = _bgra(0x142032, 224)
    _blit_outlined(buf, tw, th, pad_x, pad_y, val_txt, _bgra(val_rgb, 255), ol, scale)
    _blit_outlined(buf, tw, th, pad_x + vw + gap, pad_y, unit_txt, _bgra(0xcce4ff, 255), ol, scale)
    return (tw + 1) // 2, (th + 1) // 2, tw, th, bytes(buf)


@lru_cache(maxsize=256)
def render_dps_pill(dps: int):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) for a clear 2x HD DMG/s pill."""
    scale = 2
    val_txt = str(max(0, int(dps)))
    unit_txt = 'DMG/s'
    vw = font.measure(val_txt, scale)
    uw = font.measure(unit_txt, scale)
    gap = 8
    pad_x, pad_y = 12, 6
    tw = vw + gap + uw + pad_x * 2
    th = 7 * scale + pad_y * 2
    buf = _draw_pill_bg(tw, th, _bgra(0x243650, 174), _bgra(0x94ccf8, 215), _bgra(0x5c7fa6, 200))
    ol = _bgra(0x142032, 224)
    _blit_outlined(buf, tw, th, pad_x, pad_y, val_txt, _bgra(0xffe488, 255), ol, scale)
    _blit_outlined(buf, tw, th, pad_x + vw + gap, pad_y, unit_txt, _bgra(0xcce4ff, 255), ol, scale)
    return (tw + 1) // 2, (th + 1) // 2, tw, th, bytes(buf)


# Authentic 8x10 faceted gemstone sprite (rendered at 2x = 16x20 px) matching EX3 SYSTEM.IMG icons 0x13 (Red) and 0x14 (Blue).
_GEM_MASK = (
    '..OOOO..',
    '.OHHHHO.',
    'OHSLLHMO',
    'OHLBBMMO',
    'OLBBBBMO',
    'OLBBBBMO',
    'OMBBBDD0',
    'OMBBDDDO',
    '.ODDDDO.',
    '..OOOO..',
)

_GEM_PALETTES = {
    0x13: {  # Red Gemstone (SYSTEM.IMG idx 0x13 at 544,144)
        'O': 0x2a1018, 'S': 0xffe8e4, 'H': 0xffa898, 'L': 0xff6e58,
        'B': 0xe43628, 'M': 0xb8241c, 'D': 0x7c1414, '0': 0x2a1018,
    },
    0x14: {  # Blue Gemstone (SYSTEM.IMG idx 0x14 at 560,144 — Safety Wall / Sanctuary / etc.)
        'O': 0x10183a, 'S': 0xe8f6ff, 'H': 0x90d4ff, 'L': 0x54a0ff,
        'B': 0x2460f8, 'M': 0x1c46d4, 'D': 0x122a8e, '0': 0x10183a,
    },
}


@lru_cache(maxsize=256)
def render_gem_pill(icon_id: int, count: int):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) for a clear 2x HD Gemstone counter pill."""
    scale = 2
    is_red = (icon_id == 0x13)
    val = max(0, int(count))
    val_txt = str(val)
    vw = font.measure(val_txt, scale)
    icon_w = 8 * scale
    icon_h = 10 * scale
    gap = 6
    pad_x, pad_y = 10, 6
    tw = icon_w + gap + vw + pad_x * 2
    th = max(icon_h + 8, 7 * scale + pad_y * 2)
    if is_red:
        b_hi, b_lo = 0xff948c, 0x9e4c4a
    else:
        b_hi, b_lo = 0x7ec2ff, 0x446da4
    buf = _draw_pill_bg(tw, th, _bgra(0x243650, 178), _bgra(b_hi, 220), _bgra(b_lo, 200))
    pal = _GEM_PALETTES[0x13 if is_red else 0x14]
    # Keep all 2x coordinates even so SD (1x) float32 nearest sampling never skips a 2px stroke.
    gx = pad_x
    gy = ((th - icon_h) // 2) & ~1
    for ry, row in enumerate(_GEM_MASK):
        for rx, ch in enumerate(row):
            rgb = pal.get(ch)
            if rgb is not None:
                _fill_rect(buf, tw, th, gx + rx * scale, gy + ry * scale, scale, scale, _bgra(rgb, 255))
    ol = _bgra(0x142032, 224)
    val_col = 0xff8488 if val == 0 else (0xffd8cc if is_red else 0xeef6ff)
    ty = ((th - 7 * scale + 1) // 2) & ~1
    _blit_outlined(buf, tw, th, gx + icon_w + gap, ty, val_txt, _bgra(val_col, 255), ol, scale)
    return (tw + 1) // 2, (th + 1) // 2, tw, th, bytes(buf)


@lru_cache(maxsize=512)
def render_buff_pill(label: str, time_str: str, rgb: int, warn: bool = False):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) rendered at 2x."""
    scale = 2
    lw_t = font.measure(label, scale)
    tw_t = font.measure(time_str, scale)
    gap = 8
    pad_x, pad_y = 10, 6
    tw = lw_t + gap + tw_t + pad_x * 2
    th = 7 * scale + pad_y * 2
    border = 0xff6e6e if warn else rgb
    border_lo = ((border >> 1) & 0x7f7f7f) + 0x202834
    buf = _draw_pill_bg(tw, th, _bgra(0x24344c, 174), _bgra(border, 218), _bgra(border_lo, 200))
    _blit_outlined(buf, tw, th, pad_x, pad_y, label, _bgra(border, 255), _bgra(0x142032, 220), scale)
    _blit_outlined(buf, tw, th, pad_x + lw_t + gap, pad_y, time_str, _bgra(0xf8fbff, 255), _bgra(0x142032, 220), scale)
    return (tw + 1) // 2, (th + 1) // 2, tw, th, bytes(buf)


def _fill_rect(buf: bytearray, bw: int, bh: int, x: int, y: int, w: int, h: int, col: bytes) -> None:
    x0 = max(0, x)
    y0 = max(0, y)
    x1 = min(bw, x + w)
    y1 = min(bh, y + h)
    if x1 <= x0 or y1 <= y0:
        return
    row = col * (x1 - x0)
    span = (x1 - x0) * 4
    for py in range(y0, y1):
        i = (py * bw + x0) * 4
        buf[i:i + span] = row


def _frame_rect(buf: bytearray, bw: int, bh: int, x: int, y: int, w: int, h: int, hi: bytes, lo: bytes, thick: int = 2) -> None:
    _fill_rect(buf, bw, bh, x, y, w, thick, hi)
    _fill_rect(buf, bw, bh, x, y + h - thick, w, thick, lo)
    _fill_rect(buf, bw, bh, x, y, thick, h, hi)
    _fill_rect(buf, bw, bh, x + w - thick, y, thick, h, lo)


def _draw_card_shell(tw: int, th: int, alpha: int, top_rgb: int, bot_rgb: int, hi_rgb: int, lo_rgb: int, stud_rgb: int, border_alpha: int = 215, soft_outer: bool = True) -> bytearray:
    buf = bytearray(tw * th * 4)
    tr, tg, tb = (top_rgb >> 16) & 0xff, (top_rgb >> 8) & 0xff, top_rgb & 0xff
    br, bg, bb = (bot_rgb >> 16) & 0xff, (bot_rgb >> 8) & 0xff, bot_rgb & 0xff
    inner_w = tw - 4
    span = inner_w * 4
    denom = max(1, th - 5)
    for y in range(2, th - 2):
        t = (y - 2) / denom
        r = int(tr + (br - tr) * t)
        g = int(tg + (bg - tg) * t)
        b = int(tb + (bb - tb) * t)
        row = bytes((b, g, r, alpha)) * inner_w
        i = (y * tw + 2) * 4
        buf[i:i + span] = row
    hi = _bgra(hi_rgb, border_alpha)
    lo = _bgra(lo_rgb, border_alpha)
    if soft_outer:
        outer = _bgra(0x1b283c, min(200, border_alpha))
        _frame_rect(buf, tw, th, 0, 0, tw, th, outer, outer, 1)
        _frame_rect(buf, tw, th, 1, 1, tw - 2, th - 2, hi, lo, 2)
        stud = _bgra(stud_rgb, min(235, border_alpha + 15))
        for sx, sy in ((1, 1), (tw - 5, 1), (1, th - 5), (tw - 5, th - 5)):
            _fill_rect(buf, tw, th, sx, sy, 4, 4, stud)
    else:
        _frame_rect(buf, tw, th, 0, 0, tw, th, hi, lo, 1)
    return buf


def _draw_gauge(buf: bytearray, tw: int, th: int, x: int, y: int, w: int, h: int, cur: int, mx: int, c_hi: int, c_mid: int, c_lo: int, c_cap: int) -> None:
    _fill_rect(buf, tw, th, x, y, w, h, _bgra(0x182538, 185))
    _frame_rect(buf, tw, th, x, y, w, h, _bgra(0x203048, 210), _bgra(0x6e88a8, 195), 1)
    ix, iy, iw, ih = x + 2, y + 2, w - 4, h - 4
    _fill_rect(buf, tw, th, ix, iy, iw, ih, _bgra(0x1e2e44, 175))
    ratio = 0.0 if mx <= 0 else max(0.0, min(1.0, cur / mx))
    fw = int(round(iw * ratio))
    if cur > 0 and fw < 2:
        fw = 2
    if fw > 0:
        hi_h = min(3, ih)
        lo_h = min(3, max(0, ih - hi_h))
        mid_h = max(0, ih - hi_h - lo_h)
        _fill_rect(buf, tw, th, ix, iy, fw, hi_h, _bgra(c_hi, 240))
        if mid_h:
            _fill_rect(buf, tw, th, ix, iy + hi_h, fw, mid_h, _bgra(c_mid, 240))
        if lo_h:
            _fill_rect(buf, tw, th, ix, iy + hi_h + mid_h, fw, lo_h, _bgra(c_lo, 240))
        if fw >= 3 and fw < iw:
            _fill_rect(buf, tw, th, ix + fw - 2, iy, 2, ih, _bgra(c_cap, 245))


_SLOT_ACCENTS = (0xeed492, 0x84ccff, 0x8ee69c)


def render_player_card(slot_idx: int, name: str, job_name: str, level: int, hp: int, max_hp: int, sp: int, max_sp: int, lives=None, eliminated: bool = False):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) for a clear 2x HD frosted battle HUD card."""
    tw, th = 422, 76
    dead = eliminated or hp <= 0
    if dead:
        buf = _draw_card_shell(tw, th, 165, 0x482c36, 0x2e1c24, 0xd8828a, 0x864e56, 0xf09ca4, border_alpha=215)
    else:
        buf = _draw_card_shell(tw, th, 158, 0x384e6e, 0x24344c, 0xecd8a4, 0x8aa4c4, 0xf8e8b8, border_alpha=215)

    outline = _bgra(0x142032, 224)

    # Row 1: P1/P2/P3 badge, Name, Job, LV, optional co-op Lives
    accent = 0xb85862 if dead else _SLOT_ACCENTS[slot_idx % 3]
    bx, by, bw_b, bh_b = 8, 6, 32, 18
    _fill_rect(buf, tw, th, bx, by, bw_b, bh_b, _bgra(accent, 232))
    _frame_rect(buf, tw, th, bx, by, bw_b, bh_b, _bgra(0x1c283c, 190), _bgra(0x1c283c, 190), 1)
    tag = f'P{slot_idx + 1}'
    tag_w = font.measure(tag, 2)
    _blit_outlined(buf, tw, th, bx + (bw_b - tag_w) // 2, by + 2, tag, _bgra(0xffffff if dead else 0x162234, 255), None, 2)

    right_x = tw - 10
    if lives is not None:
        l_txt = 'KO' if eliminated else f'x{lives}'
        l_col = 0xff7c82 if eliminated else (0xffe078 if lives == 1 else 0x92e698)
        lw_p = font.measure(l_txt, 2) + 12
        lx = right_x - lw_p
        _fill_rect(buf, tw, th, lx, 6, lw_p, 18, _bgra(0x3a2028 if eliminated else 0x22344c, 190))
        _frame_rect(buf, tw, th, lx, 6, lw_p, 18, _bgra(l_col, 215), _bgra((l_col >> 1) & 0x7f7f7f, 190), 1)
        _blit_outlined(buf, tw, th, lx + 6, 8, l_txt, _bgra(l_col, 255), outline, 2)
        right_x = lx - 8

    lv_txt = f'LV{max(1, int(level)):02d}'
    lv_w = font.measure(lv_txt, 2)
    lv_x = right_x - lv_w
    _blit_outlined(buf, tw, th, lv_x, 8, lv_txt, _bgra(0xf8e2a4, 255), outline, 2)
    right_x = lv_x - 8

    clean_name = (name or f'Player{slot_idx + 1}').strip()[:10]
    nx = bx + bw_b + 8
    max_name_w = max(48, right_x - nx)
    while len(clean_name) > 1 and font.measure(clean_name, 2) > max_name_w:
        clean_name = clean_name[:-1]
    name_w = _blit_outlined(buf, tw, th, nx, 8, clean_name, _bgra(0xf0dce0 if dead else 0xffffff, 255), outline, 2)

    if job_name:
        base_job = job_name.rsplit(' ', 1)[0] if job_name.endswith((' M', ' F')) else job_name
        short_job = {
            'Swordman': 'SWD', 'Archer': 'ARC', 'Magician': 'MAG',
            'Merchant': 'MER', 'Acolyte': 'ACO', 'Thief': 'THF', 'Novice': 'NOV',
            'Doppelganger': 'DOP', 'Kafra': 'KAF', 'Bongun': 'BON', 'Munak': 'MUN',
        }.get(base_job, base_job[:3].upper())
        avail_w = right_x - (nx + name_w + 10)
        for cand in (base_job, short_job):
            jw = font.measure(cand, 2)
            if jw <= avail_w:
                _blit_outlined(buf, tw, th, right_x - jw, 8, cand, _bgra(0xb8d6f6, 255), outline, 2)
                break

    # Row 2: HP bar (y=28..47)
    _blit_outlined(buf, tw, th, 10, 30, 'HP', _bgra(0xff8488 if dead else 0x94ee9a, 255), outline, 2)
    hp_ratio = 0.0 if max_hp <= 0 else hp / max_hp
    if hp_ratio > 0.35:
        hc = (0x6cf094, 0x2ec462, 0x1c8c44, 0xc8ffd8)
    elif hp_ratio > 0.15:
        hc = (0xffe070, 0xe8a028, 0xb06c14, 0xfff4bc)
    else:
        hc = (0xff8282, 0xe03c3c, 0x9c1c1c, 0xffcccc)
    gx, gw = 44, tw - 54
    _draw_gauge(buf, tw, th, gx, 28, gw, 20, hp, max_hp, *hc)
    hp_txt = 'KO' if eliminated else f'{max(0, int(hp))}/{max(1, int(max_hp))}'
    hp_tw = font.measure(hp_txt, 2)
    _blit_outlined(buf, tw, th, (gx + gw - hp_tw - 8) & ~1, 30, hp_txt, _bgra(0xff9898 if eliminated else 0xffffff, 255), outline, 2)

    # Row 3: SP bar (y=51..68)
    _blit_outlined(buf, tw, th, 10, 52, 'SP', _bgra(0x90ccff, 255), outline, 2)
    _draw_gauge(buf, tw, th, gx, 51, gw, 18, sp, max_sp, 0x86d0ff, 0x3e8ef0, 0x225ab0, 0xd4eeff)
    sp_txt = f'{max(0, int(sp))}/{max(1, int(max_sp))}'
    sp_tw = font.measure(sp_txt, 2)
    _blit_outlined(buf, tw, th, (gx + gw - sp_tw - 8) & ~1, 52, sp_txt, _bgra(0xffffff, 255), outline, 2)

    return tw // 2, th // 2, tw, th, bytes(buf)


@lru_cache(maxsize=4)
def render_empty_card(slot_idx: int):
    """Return (logical_w, logical_h, tex_w, tex_h, bgra_bytes) for an airy translucent empty slot."""
    tw, th = 422, 76
    buf = _draw_card_shell(tw, th, 74, 0x3a5272, 0x283a54, 0xa8c0dc, 0x6e88a8, 0xc0d4ec, border_alpha=145, soft_outer=False)
    bx, by, bw_b, bh_b = 8, 6, 32, 18
    _fill_rect(buf, tw, th, bx, by, bw_b, bh_b, _bgra(0x3a506e, 130))
    _frame_rect(buf, tw, th, bx, by, bw_b, bh_b, _bgra(0x94aecb, 145), _bgra(0x5c7492, 145), 1)
    tag = f'P{slot_idx + 1}'
    tag_w = font.measure(tag, 2)
    _blit_outlined(buf, tw, th, bx + (bw_b - tag_w) // 2, by + 2, tag, _bgra(0xdce8f8, 220), None, 2)
    msg = 'EMPTY SLOT'
    mw = font.measure(msg, 2)
    _blit_outlined(buf, tw, th, (tw - mw) // 2, (th - 14) // 2, msg, _bgra(0xe6f0fc, 225), _bgra(0x1b2a40, 165), 2)
    return tw // 2, th // 2, tw, th, bytes(buf)
