"""Hand-made 24x24 pixel-art skill icons.

RBO EX3 ships no skill icons (DATA/CG/CharaSel only has the SKILL_NAME text
plates), so each skill gets a 12x12 motif drawn at 2x on an element tile.
Palette letters: k outline, w white, a/b/c skill main/light/dark,
y gold, r red, o orange, g grey, e brown, u blue, n green, p purple."""
from functools import lru_cache

from .sprite import Sprite

SIZE = 24

M = {}
M['sword'] = """
.........kk.
........kwk.
.......kwbk.
......kwbk..
.....kwbk...
.k..kwbk....
.kkkwbk.....
..kyck......
..kyyk......
.kyk.kk.....
kyk.........
kk.........."""
M['shield'] = """
............
..kkkkkkkk..
.kbbbbbbbck.
.kbaaaayack.
.kbaaayyack.
.kbaayyaack.
.kbayyaaack.
..kbaaaack..
..kcaaaack..
...kcaack...
....kcck....
.....kk....."""
M['heart'] = """
............
..kk...kk...
.kaak.kaak..
kawaakaaaak.
kawaaaaaaak.
kaaaaaaaaak.
.kaaaaaaak..
..kaaaaak...
...kaaak....
....kak.....
.....k......
............"""
M['boot'] = """
........kk..
.......knnk.
..kkkk.kkk..
..kbaak.....
..kbaak.....
..kbaak.....
..kbaak.....
..kbaaakkk..
..kbaaaaaak.
..kcccccccck
...kkkkkkkk.
............"""
M['burst'] = """
.....k......
....kak..k..
.k..kak.kak.
.kak.kakak..
..kaakaak...
kkkaawwaakkk
..kaawwaak..
..kakaakak..
.kak.kak.kak
..k..kak..k.
.....kak....
......k....."""
M['blast'] = """
....k..k....
..k.kakak.k.
.kak.aba.kak
..kaabbbaak.
.kaabbwbbaak
kaabbwwwbbak
.kaabbwbbaak
..kaabbbaak.
.kak.aba.kak
..k.kakak.k.
....k..k....
............"""
M['stars'] = """
............
..k.....k...
.kyk...kyk..
kyyyk.kyyyk.
.kyk...kyk..
..k..k..k...
....kak.....
...kaaak....
..kaawaak...
...kaaak....
....kak.....
.....k......"""
M['angry'] = """
...kkkkkk...
..kaaaaaak..
.kakaaaakak.
.kaakaakaak.
.kawkaakwak.
.kaaaaaaaak.
.kaakkkkaak.
.kakaaaakak.
..kaaaaaak..
...kkkkkk...
............
............"""
M['clown'] = """
.k........k.
kak......kbk
.kak....kbk.
..kakkkkbk..
..kwwwwwwk..
.kwkwwwwkwk.
.kwwwrrwwwk.
.kwwrwwrwwk.
..kwwrrwwk..
...kwwwwk...
....kkkk....
............"""
M['armor'] = """
............
.kkk....kkk.
.kbak..kabk.
.kbaakkaabk.
..kbaaaabk..
..kbaaaabk..
..kbacaabk..
..kbacaabk..
..kbaaaabk..
...kbaabk...
....kkkk....
............"""
M['arrow'] = """
.........kkk
........kwwk
.......kwbk.
......kbk...
.....kbk....
....kbk.....
...kbk......
..kbk.......
.kkk........
kaak........
kak.........
kk.........."""
M['bow'] = """
..kk........
..kak.......
...kak......
...kkak.....
...k.kak....
kkkkkkkbk...
...k.kak....
...kkak.....
...kak......
..kak.......
..kk........
............"""
M['eye'] = """
............
............
...kkkkkk...
..kwwwwwwk..
.kwwkaakwwk.
kwwkabbakwwk
kwwkabbakwwk
.kwwkaakwwk.
..kwwwwwwk..
...kkkkkk...
............
............"""
M['vulture'] = """
............
kk........kk
.kkk....kkk.
...kkkkkk...
..kwwwwwwk..
.kwwkaakwwk.
kwwkabbakwwk
.kwwkaakwwk.
..kwwwwwwk..
...kkkkkk...
............
............"""
M['twin'] = """
......kk..kk
.....kwk.kwk
....kbk.kbk.
...kbk.kbk..
..kbk.kbk...
.kbk.kbk....
kkk.kkk.....
kak.kak.....
kk..kk......
............
............
............"""
M['rain'] = """
.k...k...k..
.b...b...b..
.b...b...b..
.b..kbk..b..
kbk..b..kbk.
.b...b...b..
kbk.kbk.kbk.
.k...k...k..
............
.aaaaaaaaaa.
.cccccccccc.
............"""
M['target'] = """
....kkkk....
..kkaaaakk..
.kaawwwwaak.
.kawwaawwak.
kawwakkawwak
kawakbbkawak
kawakbbkawak
kawwakkawwak
.kawwaawwak.
.kaawwwwaak.
..kkaaaakk..
....kkkk...."""
M['drop'] = """
.....k......
....kak.....
....kak.....
...kaaak....
...kaaak....
..kawaaak...
..kawaaak...
.kaawaaaak..
.kaaaaaaak..
..kaaaaak...
...kkkkk....
............"""
M['ghost'] = """
...kkkkk....
..kaaaaak...
.kaaaaaaak..
.kawkaawka..
.kakkaakkak.
.kaaaaaaak..
.kaabbbaak..
.kaaaaaaak..
.kaaaaaaak..
.kakakakak..
.k.k.k.k.k..
............"""
M['orb'] = """
............
....kkkk....
...kaaaak...
..kabbbbak..
.kabwwbbbak.
.kabwbbbbak.
.kabbbbbbak.
.kabbbbbbak.
..kabbbbak..
...kaaaak...
....kkkk....
............"""
M['wall'] = """
............
kkkkkkkkkkkk
kbbbkbbbbkbk
kaaakaaaakak
kkkkkkkkkkkk
kbkbbbbkbbbk
kakaaaakaaak
kkkkkkkkkkkk
kbbbkbbbbkbk
kaaakaaaakak
kkkkkkkkkkkk
............"""
M['bubble'] = """
....kkkk....
..kkbbbbkk..
.kbb....bbk.
.kb..kk..bk.
kb..kaak..bk
kb.kaaaak.bk
kb.kaaaak.bk
kb..kaak..bk
.kb..kk..bk.
.kbb....bbk.
..kkbbbbkk..
....kkkk...."""
M['stone'] = """
............
....kkkk....
..kkbbbbkk..
.kbbaaaabak.
.kbaaacaaak.
kbaacaaaacak
kbaaaaaacaak
kbacaaaaaaak
.kaaacaaaak.
.kcaaaaacck.
..kkccccck..
....kkkkk..."""
M['bolt'] = """
.......kkk..
......kbbk..
.....kbbk...
....kbbk....
...kbbkkkk..
..kbbbbbbk..
..kkkkbbk...
....kbbk....
...kbbk.....
..kbbk......
..kbk.......
..kk........"""
M['fireball'] = """
............
.......k..k.
....k.kak.ak
...kakaaakak
..kaaaaaaak.
.kaabbbbaak.
kaabbwwbbak.
kaabwwwwbak.
kaabbwwbbak.
.kaabbbbak..
..kaaaaak...
...kkkkk...."""
M['flames'] = """
..k....k....
.kak..kak.k.
.kak..kak.ka
kaak.kaak.ka
kabak.kbak.k
kabakkabakak
kabbakabbaak
kbwbakbwbbak
kbwwbkbwwbak
kbwwbbbwwbak
kkkkkkkkkkkk
............"""
M['crystal'] = """
.....kk.....
....kwbk....
...kwbbak...
..kwbbaaak..
..kbbaaaak..
.kwbbaaaaak.
.kbbaaaaack.
..kbaaaack..
..kbaaaack..
...kbaack...
....kcck....
.....kk....."""
M['storm'] = """
...kkkk.....
..kaaaakkk..
.kaaaaaaaak.
kaaaaaaaaaak
kcccccccccck
.kkkkkkkkkk.
...kyk..kyk.
..kyk..kyk..
..kyyk.kyyk.
...kyk..kyk.
...kk...kk..
............"""
M['cart'] = """
............
k...........
.k..........
.kkkkkkkkkk.
.kbbbbbbbbk.
.kaaaaaaaak.
.kaaaaaaaak.
..kccccccck.
..kkkkkkkk..
..kgk..kgk..
...k....k...
............"""
M['coin'] = """
............
...kkkkkk...
..kyyyyyyk..
.kyywwyyyyk.
.kywyyyyeyk.
.kywyeeyeyk.
.kyyyeeyeyk.
.kyyyyyyeyk.
..kyeeeeek..
...kkkkkk...
............
............"""
M['tent'] = """
.....kk.....
....kaak....
...kaabak...
..kwawabak..
.kawawabaak.
kwawawababak
kkkkkkkkkkkk
.kek....kek.
.kek.yy.kek.
.kek.yy.kek.
.kkk....kkk.
............"""
M['bag'] = """
....kkkk....
...kekkek...
....kyyk....
...kaaaak...
..kaabbaak..
.kaabwbbaak.
.kaabbbbaak.
.kaaaaaaaak.
.kaaaaaaaak.
..kcccccck..
...kkkkkk...
............"""
M['horn'] = """
..........k.
.........kk.
k.......kbk.
kk.....kbak.
kbkkkkkbaak.
kbaaaaaaaak.
kbaaaaaaaak.
kkkkkkkbaak.
kk.....kbak.
k.......kbk.
.........kk.
..........k."""
M['sand'] = """
............
...k........
..kak..a.a..
..kaak...a.a
..kaaak.a.a.
..kaaaak..a.
..kaaaak.a..
..kaaak.a...
..kaak......
..kak.......
...k........
............"""
M['slide'] = """
............
............
...k........
..kak.......
.kaakkkkkkk.
kaaaaaaaaaak
.kaakkkkkkk.
..kak.......
...k...b.b.b
.......b.b..
............
............"""
M['rock'] = """
............
............
....kkkk....
..kkbbbakk..
.kbbbaaaaak.
.kbaaaaacak.
kbaaacaaaaak
kbaaaaaaaack
.kaaaaaaacck
..kkcccckkk.
....kkkk....
............"""
M['hand'] = """
...k.k.k....
..kakakak...
..kakakakk..
..kakakakak.
..kaaaaakak.
k.kaaaaaaak.
kakaaaaaaak.
.kaaaaaaak..
..kaaaaaak..
...kaaaak...
...kyyyk....
....kkk....."""
M['cloak'] = """
....kkkk....
...kccaak...
..kcckkaak..
..kck..kak..
.kcck..kaak.
.kcaakkaaak.
.kcaaaaaaak.
kccaaaaaaaak
kcaaaaaaaaak
kcaaaaaaaaak
kk.k.k.k.kkk
............"""
M['poison'] = """
.....k......
....kak.....
...kaaak....
..kaaaaak...
..kawaaak...
.kaaaaaaak..
.kakkakkak..
.kakwakwak..
..kaakaak...
...kakak....
....kkk.....
............"""
M['leaf'] = """
.........kk.
.......kkak.
.....kkbaak.
....kbbaaak.
...kbbaaaak.
..kbbaakaak.
..kbaakaak..
..kbakaak...
..kkkaak....
.kk.kkk.....
kk..........
k..........."""
M['cross'] = """
............
....kkkk....
....kwbk....
....kwak....
.kkkkwakkkk.
.kwwwwaaaak.
.kbaaaaaack.
.kkkkwakkkk.
....kwak....
....kwak....
....kcck....
....kkkk...."""
M['wing'] = """
............
k...........
kk..........
kbk.........
kbak........
kbaakkk.....
kbaaaaakkk..
kbbaaaaaaakk
.kbbaaaaaak.
..kkbbaaak..
....kkkkk...
............"""
M['up'] = """
.....kk.....
....kbak....
...kbaaak...
..kbaaaaak..
.kkkkaakkkk.
....kaak....
....kaak....
....kaak....
....kaak....
....kaak....
....kkkk....
............"""
M['down'] = """
............
....kkkk....
....kaak....
....kaak....
....kaak....
....kaak....
....kaak....
.kkkkaakkkk.
..kbaaaaak..
...kbaaak...
....kbak....
.....kk....."""
M['halo'] = """
...kkkkkk...
..kyyyyyyk..
...kkkkkk...
............
....kkkk....
...kaaaak...
..kabbbbak..
..kabwwbak..
..kabbbbak..
...kaaaak...
....kkkk....
............"""
M['sparkle'] = """
.....k......
.....k......
....kak.....
....kak.....
.kkkabakkk..
k.aabwbaa.k.
.kkkabakkk..
....kak...k.
....kak..kak
.....k....k.
.....k......
............"""
M['sun'] = """
.....kk.....
..k..kk..k..
...k.kk.k...
....kkkk....
kk.kbbbbk.kk
kkkkbwwbkkkk
...kbwwbk...
...kbbbbk...
..k.kkkk.k..
.k...kk...k.
.....kk.....
............"""
M['swirl'] = """
...kkkkkk...
..kaaaaaak..
.kak....kak.
kak..kk..kak
ka..kbbk..ak
ka.kb..bk.ak
ka.kb.kbk.ak
ka..kb....ak
kak..kkkk.ak
.kak.....ka.
..kaaaaaak..
...kkkkkk..."""
M['cloud'] = """
............
....kkk.....
...kwwwkk...
..kwwwwwwk..
.kkwwbbwwkk.
kwwwbbbbwwwk
kwwbbaabbwwk
kwbbaaaabbwk
.kkkkkkkkkk.
............
............
............"""
M['spin'] = """
...kkkkk....
..kaaaaak...
.ka.....ak..
ka...kk..a..
ka..kwbk..k.
ka..kbbk....
.ka..kk.....
..ka....kk..
...kaaakbak.
....kkkkbbk.
........kk..
............"""
M['megaphone'] = """
............
........kk..
......kkak..
....kkaaak..
kkkkaaaaak.k
kbbkaaaaak.k
kbbkaaaaak..
kkkkaaaaak.k
....kkaaak.k
......kkak..
........kk..
............"""

PALETTE = {
    'k': (14, 10, 8), 'w': (250, 246, 236), 'y': (248, 208, 72), 'r': (220, 52, 44),
    'o': (244, 130, 40), 'g': (150, 150, 160), 'e': (122, 78, 40), 'u': (80, 140, 240),
    'n': (90, 200, 90), 'p': (160, 90, 220),
}

TINTS = {
    'steel': ((190, 200, 214), (236, 242, 250), (110, 118, 132)),
    'gold': ((232, 180, 64), (255, 230, 130), (150, 104, 30)),
    'red': ((214, 56, 44), (255, 140, 110), (130, 24, 20)),
    'fire': ((240, 96, 30), (255, 214, 90), (150, 40, 10)),
    'ice': ((120, 190, 250), (220, 244, 255), (50, 100, 190)),
    'bolt': ((250, 226, 70), (255, 252, 200), (170, 130, 10)),
    'ghost': ((170, 120, 230), (226, 200, 255), (100, 60, 160)),
    'earth': ((168, 128, 80), (214, 184, 130), (100, 72, 40)),
    'green': ((80, 196, 96), (180, 250, 170), (30, 110, 50)),
    'poison': ((130, 210, 60), (210, 250, 150), (60, 120, 20)),
    'holy': ((250, 236, 170), (255, 255, 240), (190, 160, 80)),
    'blue': ((70, 120, 230), (150, 196, 255), (30, 60, 140)),
    'pink': ((240, 120, 170), (255, 200, 220), (160, 60, 100)),
    'wood': ((170, 110, 60), (214, 160, 100), (110, 66, 30)),
    'shadow': ((96, 90, 120), (150, 144, 176), (50, 46, 70)),
}

ELEMENT_BG = {
    'physical': ((70, 74, 88), (38, 40, 50)),
    'fire': ((128, 40, 24), (70, 18, 12)),
    'water': ((32, 70, 132), (16, 34, 74)),
    'wind': ((116, 96, 26), (64, 50, 10)),
    'earth': ((96, 70, 36), (52, 36, 18)),
    'ghost': ((80, 46, 116), (42, 22, 64)),
    'holy': ((128, 116, 72), (72, 62, 34)),
    'support': ((34, 96, 52), (16, 52, 26)),
    'money': ((112, 88, 26), (60, 46, 10)),
    'shadow': ((48, 44, 64), (24, 22, 34)),
}

# sid -> (motif, tint, element)
ICONS = {
    5: ('sword', 'steel', 'physical'), 7: ('heart', 'red', 'support'),
    2: ('boot', 'wood', 'support'), 8: ('burst', 'gold', 'physical'),
    9: ('blast', 'fire', 'fire'), 3: ('stars', 'gold', 'physical'),
    10: ('clown', 'red', 'shadow'), 11: ('armor', 'steel', 'earth'),
    4: ('angry', 'red', 'fire'),
    12: ('arrow', 'wood', 'earth'), 14: ('eye', 'gold', 'wind'),
    15: ('vulture', 'earth', 'wind'), 18: ('target', 'red', 'wind'),
    13: ('bow', 'bolt', 'wind'), 16: ('twin', 'steel', 'physical'),
    17: ('rain', 'blue', 'wind'),
    20: ('drop', 'blue', 'water'), 21: ('ghost', 'ghost', 'ghost'),
    22: ('orb', 'ghost', 'ghost'), 19: ('bubble', 'blue', 'water'),
    23: ('wall', 'holy', 'holy'), 24: ('stone', 'earth', 'earth'),
    26: ('bolt', 'fire', 'fire'), 27: ('fireball', 'fire', 'fire'),
    28: ('flames', 'fire', 'fire'), 29: ('bolt', 'ice', 'water'),
    30: ('crystal', 'ice', 'water'), 31: ('bolt', 'bolt', 'wind'),
    32: ('storm', 'shadow', 'wind'),
    36: ('bag', 'wood', 'money'), 39: ('cart', 'wood', 'earth'),
    33: ('spin', 'wood', 'physical'), 41: ('tent', 'red', 'money'),
    42: ('coin', 'gold', 'money'), 35: ('megaphone', 'red', 'fire'),
    48: ('slide', 'shadow', 'shadow'), 43: ('sand', 'earth', 'earth'),
    46: ('rock', 'steel', 'earth'), 44: ('down', 'shadow', 'shadow'),
    47: ('twin', 'gold', 'shadow'), 49: ('hand', 'pink', 'shadow'),
    50: ('cloak', 'shadow', 'shadow'), 51: ('poison', 'poison', 'shadow'),
    52: ('leaf', 'green', 'support'),
    54: ('shield', 'holy', 'holy'), 55: ('horn', 'red', 'holy'),
    56: ('cross', 'green', 'support'), 58: ('up', 'green', 'support'),
    59: ('down', 'red', 'shadow'), 61: ('wing', 'holy', 'holy'),
    62: ('sparkle', 'gold', 'holy'), 53: ('sun', 'holy', 'holy'),
    66: ('swirl', 'blue', 'ghost'), 63: ('cloud', 'blue', 'holy'),
}


def _motif(name):
    rows = [r for r in M[name].strip('\n').split('\n')]
    rows = [(r + '.' * 12)[:12] for r in rows][:12]
    return rows + ['.' * 12] * (12 - len(rows))


def _bgra(rgb):
    r, g, b = rgb
    return bytes((b, g, r, 255))


SECRET_ICONS = {
    14: {
        5: ('sword', 'ghost', 'shadow'),
        8: ('burst', 'red', 'shadow'),
        9: ('blast', 'fire', 'shadow'),
        3: ('slide', 'red', 'shadow'),
        7: ('heart', 'ghost', 'shadow'),
        2: ('swirl', 'ghost', 'shadow'),
        10: ('clown', 'red', 'shadow'),
        11: ('armor', 'ghost', 'shadow'),
        4: ('angry', 'red', 'shadow'),
    },
    15: {
        5: ('sparkle', 'gold', 'ghost'),
        8: ('spin', 'steel', 'physical'),
        9: ('orb', 'ghost', 'ghost'),
        3: ('leaf', 'wood', 'earth'),
        7: ('heart', 'pink', 'support'),
        2: ('boot', 'gold', 'wind'),
        10: ('cart', 'wood', 'earth'),
        11: ('rain', 'steel', 'shadow'),
        4: ('leaf', 'ghost', 'shadow'),
    },
}


@lru_cache(maxsize=None)
def icon(sid, passive=False, dim=False, job=None):
    """24x24 Sprite. dim=True greys the icon out for locked skills."""
    if job in SECRET_ICONS and sid in SECRET_ICONS[job]:
        motif, tint, element = SECRET_ICONS[job][sid]
    else:
        motif, tint, element = ICONS[sid]
    main, light, dark = TINTS[tint]
    colors = dict(PALETTE, a=main, b=light, c=dark)
    top, bottom = ELEMENT_BG[element]
    px = bytearray(SIZE * SIZE * 4)

    def put(x, y, rgb):
        if dim:
            v = (rgb[0] * 3 + rgb[1] * 4 + rgb[2]) // 8
            rgb = (v * 3 // 5 + 16, v * 3 // 5 + 14, v * 3 // 5 + 12)
        o = (y * SIZE + x) * 4
        px[o:o + 4] = _bgra(rgb)

    for y in range(SIZE):
        t = y / (SIZE - 1)
        rgb = tuple(int(top[i] * (1 - t) + bottom[i] * t) for i in range(3))
        for x in range(SIZE):
            put(x, y, rgb)
    for my, row in enumerate(_motif(motif)):
        for mx, ch in enumerate(row):
            rgb = colors.get(ch)
            if rgb is None:
                continue
            for dy in range(2):
                for dx in range(2):
                    put(mx * 2 + dx, my * 2 + dy, rgb)
    edge = (232, 186, 92) if passive else (14, 10, 8)
    for i in range(SIZE):
        for x, y in ((i, 0), (i, SIZE - 1), (0, i), (SIZE - 1, i)):
            put(x, y, edge)
    if passive:
        for x, y in ((1, 1), (SIZE - 2, 1), (1, SIZE - 2), (SIZE - 2, SIZE - 2)):
            put(x, y, edge)
    return Sprite.from_bgra(SIZE, SIZE, px)
