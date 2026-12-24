"""Class, skill and stat tables for the EX3 creation screens.

Skill ids, maximum levels and prerequisites mirror what RBO_Ex3.exe's
SkillPrintInfo script (FUN_00408850) produces; test-ui-engine.py re-derives
them from the running engine and fails if this file drifts. Commands and
descriptions come from the official RBO manual (work/TestGame/manual) and the
move guide (work/TestGame/RBO.txt). Commands use numpad notation for a
character facing right: 2 down, 3 down-forward, 6 forward, 4 back, 8 up.
Buttons: A light (Z key), B strong (X key), D special (V key).
"""
from collections import namedtuple

CLASS_NAMES = ('Swordman', 'Archer', 'Magician', 'Merchant', 'Acolyte', 'Thief')
STATS = ('STR', 'AGI', 'VIT', 'INT', 'DEX', 'LUK')
THRESHOLDS = (0, 5, 10, 11, 20, 30, 40, 60)
STANDARD_JOBS = tuple(range(2, 14))
SECRET_JOBS = (14, 15, 16, 17)
CHEAT_SECRET_JOBS = (16, 17)                          # Hidden in character select until hold-V (5s) cheat code
SECRET_CHARA_ID = {14: 68, 15: 117, 16: 33, 17: 36}   # EX3 Chara_File.fob IDs: Doppelganger=68, Kafra=117, Bongun=33, Munak=36
SECRET_ENGINE_JOB = {14: 2, 15: 3, 16: 2, 17: 3}      # EX3 save/stat host job: Swordman M=2, Swordman F=3
JOBS = STANDARD_JOBS + SECRET_JOBS
SLOTS = (1, 2, 3)


def visible_jobs(cheat_unlocked=False):
    """Jobs shown in character select (Bongun & Munak stay hidden until cheat_unlocked)."""
    if cheat_unlocked:
        return JOBS
    return tuple(j for j in JOBS if j not in CHEAT_SECRET_JOBS)

CLASS_BLURB = (
    'Steady front-line fighter. Heavy sword combos, Bash and Magnum Break.',
    'Ranged attacker with limited arrows. Craft more with V.',
    'Powerful chanted magic. Press V to chant, then the spell command.',
    'Hits hard with money. Coins fuel Mammonite, potions and shops.',
    'Support and healing. Buffs make the whole party stronger.',
    'Fast combos and dodges. Hit and vanish before they hit back.',
)
SECRET_BLURB = {
    14: 'Secret boss fighter. Super Armor, sword waves, Provoke clowns & Mad Clowns.',
    15: 'Secret boss fighter. Super Armor, Cart attacks, Kafra CORP & Dry Branch.',
    16: 'Playable Payon jiangshi brawler. Heavy leaps, Dropkicks & Payon Seal Burst.',
    17: 'Playable Payon spirit striker. Fast claw flurries, spinning barrages & Spirit Tempest.',
}


def is_secret(job):
    return job in SECRET_JOBS


def engine_job(job):
    return SECRET_ENGINE_JOB.get(job, job)


def chara_id(job):
    return SECRET_CHARA_ID.get(job, job)


def class_index(job):
    if job in SECRET_ENGINE_JOB:
        return (SECRET_ENGINE_JOB[job] - 2) // 2
    return (job - 2) // 2


def is_male(job):
    if job in (14, 16):
        return True
    if job in (15, 17):
        return False
    return job % 2 == 0


def class_name(job):
    if job == 14:
        return 'Doppelganger'
    if job == 15:
        return 'Kafra'
    if job == 16:
        return 'Bongun'
    if job == 17:
        return 'Munak'
    if job in (0, 1):
        return 'Novice'
    idx = class_index(job)
    return CLASS_NAMES[idx] if 0 <= idx < len(CLASS_NAMES) else CLASS_NAMES[0]


def class_label(job):
    """'Swordman M' / 'Swordman F', or 'Doppelganger' / 'Kafra' for secret bosses."""
    if job in SECRET_JOBS:
        return class_name(job)
    return class_name(job) + (' M' if is_male(job) else ' F')


def class_blurb(job):
    if job in SECRET_BLURB:
        return SECRET_BLURB[job]
    idx = class_index(job)
    return CLASS_BLURB[idx] if 0 <= idx < len(CLASS_BLURB) else CLASS_BLURB[0]


def stat_cost(value):
    """Status points needed to raise a stat from value to value+1.
    Measured in the engine: 2 per point below 10, then +1 every 10."""
    return 2 + value // 10


Skill = namedtuple('Skill', 'sid name plate kind command desc')
# kind: 'active' (command move, can be hotkeyed), 'passive', or
# 'followup' (only works right after another move connects).
# command: numpad notation, or (male, female) when they differ.
#   '*' prefix  chant first with V (Magician / Acolyte spells)
#   '~' prefix  only while dodging (Thief); the dodge itself is V

SKILLS = {s.sid: s for s in (
    # Swordman -------------------------------------------------------------
    Skill(5, 'Sword Mastery', (0, 6), 'passive', None,
          'Raises physical attack power with swords.'),
    Skill(7, 'Increase HP Recovery', (0, 8), 'passive', None,
          'Boosts natural HP regen and unlocks timed-guard HP recovery.'),
    Skill(2, 'Moving HP Recovery', (0, 3), 'passive', None,
          'Regenerates HP continuously even while moving or attacking.'),
    Skill(8, 'Bash', (0, 9), 'active', '236B',
          'Heavy sword slash. Follow up with X on hit if Fatal Blow is learned.'),
    Skill(9, 'Magnum Break', (0, 10), 'active', '236A',
          'Whirlwind slash into a fiery blast with invincibility frames.'),
    Skill(3, 'Fatal Blow', (0, 4), 'followup', 'B',
          'Press X when Bash connects for a second hit and a chance to stun.'),
    Skill(10, 'Provoke', (0, 11), 'active', '22B',
          'Taunts enemies ahead, lowering their DEF and raising ATK (not bosses).'),
    Skill(11, 'Endure', (0, 12), 'active', '22A',
          'Super armor: prevents flinching on hit (blocks Auto Berserk).'),
    Skill(4, 'Auto Berserk', (0, 5), 'passive', None,
          'Taking damage at 25% HP or below triggers invincibility and high ATK.'),
    # Archer ---------------------------------------------------------------
    Skill(12, 'Arrow Crafting', (0, 16), 'active', 'D',
          'Reloads arrows (2 base + 1/Lv). Normal shots spend arrows; skills do not.'),
    Skill(14, "Owl's Eye", (0, 18), 'passive', None,
          'Raises DEX (+1 per Lv), increasing bow and arrow skill damage.'),
    Skill(15, "Vulture's Eye", (0, 19), 'passive', None,
          'Raises AGI (+1 per Lv), increasing speed and evasion.'),
    Skill(18, 'Improve Concentration', (0, 22), 'active', '22A',
          'Temporarily raises DEX and overall attack power.'),
    Skill(13, 'Charged Arrow', (0, 17), 'active', '236A',
          'Charges and fires a heavy piercing arrow that knocks enemies back.'),
    Skill(16, 'Double Strafe', (0, 20), 'active', '236B',
          'Fires two high-damage arrows without spending arrow stock.'),
    Skill(17, 'Arrow Shower', (0, 21), 'active', '22B',
          'Rains a wide arrow volley without spending stock. Works in midair.'),
    # Magician -------------------------------------------------------------
    Skill(20, 'Increase SP Recovery', (1, 1), 'passive', None,
          'Boosts natural SP regeneration.'),
    Skill(21, 'Napalm Beat', (1, 2), 'active', '*D',
          'Releases a ghost-elemental psychokinetic burst in front of you.'),
    Skill(22, 'Soul Strike', (1, 3), 'active', '22A',
          'Fires ghost bolts with no chant needed. Works in midair.'),
    Skill(19, 'Energy Coat', (1, 0), 'active', '*66B',
          'Reduces incoming physical damage by draining SP on each hit.'),
    Skill(23, 'Safety Wall', (1, 4), 'active', '*28B',
          'Raises a protective barrier on the ground that blocks melee hits.'),
    Skill(24, 'Stone Curse', (1, 5), 'active', '*66A',
          'Curses enemies ahead with a chance to petrify them.'),
    Skill(26, 'Fire Bolt', (1, 7), 'active', '*22A',
          'Drops bolts of fire onto enemies ahead.'),
    Skill(27, 'Fireball', (1, 8), 'active', '*46B',
          'Launches a fireball that bursts on impact and splashes nearby foes.'),
    Skill(28, 'Fire Wall', (1, 9), 'active', '22B',
          'Raises a flame wall that blocks and pushes foes back. No chant needed.'),
    Skill(29, 'Cold Bolt', (1, 10), 'active', '*22B',
          'Drops shards of ice onto enemies ahead.'),
    Skill(30, 'Frost Diver', (1, 11), 'active', '*46A',
          'Sends a line of ice that can freeze enemies solid.'),
    Skill(31, 'Lightning Bolt', (1, 12), 'active', '*236A',
          'Strikes enemies ahead with bolts of lightning.'),
    Skill(32, 'Thunderstorm', (1, 13), 'active', '*236B',
          'Calls down lightning strikes over a wide area.'),
    # Merchant -------------------------------------------------------------
    Skill(36, 'Increase Weight Limit', (1, 19), 'passive', None,
          'Raises max Zeny/arrow stock and spawns more Vending items.'),
    Skill(39, 'Pushcart', (1, 22), 'active', '22B',
          'Summons your cart (2 Zeny). Needed for Cart Revolution and Vending.'),
    Skill(33, 'Cart Revolution', (1, 16), 'active', '22B',
          'With cart out: heavy cart attack (30 SP; consumes the cart).'),
    Skill(41, 'Vending', (1, 24), 'active', '22D',
          'With cart out: drops healing items onto the field (40 SP + 5 Zeny).'),
    Skill(42, 'Mammonite', (1, 25), 'active', '22A',
          'Massive AoE smash (10 Zeny + 40 SP; Male gets super armor).'),
    Skill(35, 'Crazy Uproar', (1, 18), 'active', '236B',
          'Raises STR and multiplies attack power for a while (30 SP).'),
    # Thief ----------------------------------------------------------------
    Skill(48, 'Improved Dodge', (2, 5), 'passive', None,
          'Chance to auto-evade enemy hits and unlocks Evade with V.'),
    Skill(43, 'Sand Attack', (2, 0), 'active', '66B',
          'Throws blinding sand at enemies ahead.'),
    Skill(46, 'Throw Stone', (2, 3), 'active', '22B',
          'Throws a stone at range. Works in midair.'),
    Skill(44, 'Backslide', (2, 1), 'active', '~4D',
          'During Evade: slides backwards quickly out of danger.'),
    Skill(47, 'Double Attack', (2, 4), 'active', '22D',
          'Summons an afterimage clone that mimics your attacks for extra damage.'),
    Skill(49, 'Steal', (2, 6), 'active', '236A',
          'Strikes an enemy with a chance to make it drop an item.'),
    Skill(50, 'Hiding', (2, 7), 'active', '~D',
          'During Evade: vanishes from sight with temporary invulnerability.'),
    Skill(51, 'Envenom', (2, 8), 'active', '236B',
          'Poison strike that lowers non-boss DEF and drains HP over time.'),
    Skill(52, 'Detoxify', (2, 9), 'active', '22A',
          'Cures poison status.'),
    # Acolyte --------------------------------------------------------------
    Skill(54, 'Divine Protection', (2, 17), 'passive', None,
          'Passively raises defense against all incoming attacks.'),
    Skill(55, 'Demon Bane', (2, 18), 'passive', None,
          'Passively raises attack power against all enemies.'),
    Skill(56, 'Heal', (2, 19), 'active', '*22B',
          'Restores HP to yourself and nearby allies.'),
    Skill(58, 'Increase Agility', (2, 21), 'active', '*66A',
          'Raises AGI for faster movement and attacks.'),
    Skill(59, 'Decrease Agility', (2, 22), 'active', '*44A',
          'Slows enemies down.'),
    Skill(61, 'Angelus', (2, 24), 'active', '*236B',
          'Raises party defense to reduce incoming damage.'),
    Skill(62, 'Blessing', (2, 25), 'active', '*22A',
          'Raises STR, INT, and DEX for yourself and nearby allies.'),
    Skill(53, 'Holy Light', (2, 16), 'active', '236B',
          'Drops a holy orb overhead (hit it to bat it forward). No chant needed.'),
    Skill(66, 'Teleport', (2, 29), 'active', '22B',
          'Instantly warps a distance away. Works in midair.'),
    Skill(63, 'Pneuma', (2, 26), 'active', '22A',
          'Creates a barrier cloud that blocks projectiles. No chant needed.'),
)}

# Per class index: base skills (level 1 at creation) and
# sid -> (max level, ((required sid, level), ...)).
TREES = (
    ((5, 7, 10), {5: (10, ()), 7: (10, ()), 10: (10, ()),
                  8: (10, ((5, 3),)), 9: (10, ((8, 3),)), 2: (10, ((7, 3),)),
                  11: (10, ((10, 3),)), 4: (10, ((11, 3),)),
                  3: (10, ((10, 3), (8, 3)))}),
    ((12, 14, 16), {12: (10, ()), 14: (10, ()), 16: (10, ()),
                    15: (10, ((14, 3),)), 18: (10, ((15, 3),)), 13: (10, ((18, 3),)),
                    17: (10, ((16, 3),))}),
    ((20, 21, 24, 26, 29, 31), {20: (10, ()), 21: (10, ()), 24: (10, ()), 26: (10, ()),
                                29: (10, ()), 31: (10, ()),
                                22: (10, ((21, 3),)), 19: (10, ((22, 3),)), 23: (10, ((22, 3),)),
                                27: (10, ((26, 3),)), 28: (10, ((27, 3),)),
                                30: (10, ((29, 3),)), 32: (10, ((31, 3),))}),
    ((35, 36, 42), {35: (10, ()), 36: (10, ()), 42: (10, ()),
                    39: (10, ((36, 3),)), 33: (10, ((39, 3),)), 41: (10, ((39, 3),))}),
    ((54, 56, 66), {54: (10, ()), 56: (10, ()), 66: (1, ()),
                    55: (10, ((54, 2),)), 61: (10, ((54, 2),)), 62: (10, ((54, 3),)),
                    53: (10, ((61, 2), (62, 2))),
                    58: (10, ((56, 3),)), 59: (10, ((58, 3),)),
                    63: (1, ((66, 1),))}),
    ((43, 48, 49, 51), {43: (10, ()), 48: (10, ()), 49: (10, ()), 51: (10, ()),
                        46: (10, ((43, 3),)), 44: (1, ((48, 3),)), 50: (10, ((49, 3),)),
                        47: (10, ((44, 1), (50, 3))), 52: (1, ((51, 1),))}),
)


# Secret boss character skill trees (mapped onto EX3's 9 native Swordman save slots: 5,7,10,8,9,2,11,4,3).
SECRET_SKILLS = {
    14: {s.sid: s for s in (
        Skill(5,  'Cursed Mastery',  None, 'passive', None,   'Boosts Doppelganger melee, wave & boss skill damage (+3%/Lv).'),
        Skill(8,  'Dark Bash',       None, 'active',  '236B', 'Heavy cursed sword slash. Follow up with 26+Z for Second Bash.'),
        Skill(9,  'Dark Magnum',     None, 'active',  '236A', 'Dark whirlwind burst that launches and burns nearby foes.'),
        Skill(3,  'Rushing Attack',  None, 'active',  '623B', 'High-speed charging tackle that tears through enemy lines.'),
        Skill(7,  'Dark Vitality',   None, 'passive', None,   'Passively accelerates HP and SP recovery between clashes.'),
        Skill(2,  'Shadow Aura',     None, 'passive', None,   'Keeps HP and SP regenerating while moving and fortifies armor.'),
        Skill(10, 'Clown Provoke',   None, 'active',  '22B',  'Summons five clown spirits that rush down enemies ahead.'),
        Skill(11, 'Dark Endure',     None, 'active',  '22A',  'Reinforces Super Armor and shrugs off heavy enemy flinching.'),
        Skill(4,  'Mad Clowns',      None, 'active',  '426A', 'Signature ultimate: unleashes a screen-wide barrage of mad clowns.'),
    )},
    15: {s.sid: s for s in (
        Skill(5,  'Service Mastery', None, 'passive', None,   'Boosts Kafra cleaver, cart & boss skill damage (+3%/Lv).'),
        Skill(8,  'Cleaver Break',   None, 'active',  '236A', 'Massive giant cleaver smash (700 base power) that crushes foes ahead.'),
        Skill(9,  'Energy Bomb',     None, 'active',  '236B', 'Close-range energy aura explosion around Kafra that blasts and launches nearby foes.'),
        Skill(3,  'Dry Branch',      None, 'active',  '623A', 'Throws a Dead Branch that summons an allied Kafra clone or giant falling blade.'),
        Skill(7,  'Storage Vigor',   None, 'passive', None,   'Passively accelerates Kafra HP and SP recovery.'),
        Skill(2,  'Express Service', None, 'passive', None,   'Keeps HP and SP regenerating while moving and dashing.'),
        Skill(10, 'Cart Slow',       None, 'active',  '22A',  'Drops a heavy Kafra shockwave that slows nearby enemies.'),
        Skill(11, 'Reign of Blades', None, 'active',  '22B',  'Rains a storm of blades down across the battlefield.'),
        Skill(4,  'Shadow Branch',   None, 'active',  '623B', 'Signature ultimate: invulnerable shadow vanish that summons two attacking Kafra clones.'),
    )},
    16: {s.sid: s for s in (
        Skill(5,  'Jiangshi Mastery', None, 'passive', None,   'Boosts Bongun claw, leap & talisman damage (+3%/Lv).'),
        Skill(8,  'Talisman Strike',  None, 'active',  '236A', 'Backstep into a heavy charged spiritual palm strike that launches foes (12 SP).'),
        Skill(3,  'Backflip Vault',   None, 'active',  '623A', '0-SP evasive spinning backflip kick (also Air X); leveling boosts its damage.'),
        Skill(7,  'Spirit Vitality',  None, 'passive', None,   'Passively accelerates Bongun HP and SP recovery and stacks with resting.'),
        Skill(2,  'Hopping Rhythm',   None, 'passive', None,   'Keeps HP and SP regenerating while hopping across the stage.'),
        Skill(10, 'Flying Dropkick',  None, 'active',  '22A',  '0-SP diving flying dropkick (also Air Z); leveling boosts its damage.'),
        Skill(11, 'Earthquake Leap',  None, 'active',  '22B',  'Heavy leaping ground smash that launches nearby foes (18 SP).'),
        Skill(4,  'Payon Seal Rush',  None, 'active',  '623B', 'Signature ultimate: high-speed Payon sprint straight into Earthquake Leap (26 SP).'),
    )},
    17: {s.sid: s for s in (
        Skill(5,  'Spirit Mastery',   None, 'passive', None,   'Boosts Munak claw, barrage & talisman skill damage (+3%/Lv).'),
        Skill(8,  'Spinning Barrage', None, 'active',  '236A', 'Six-hit spinning claw barrage that chains into a heavy slam on hit.'),
        Skill(9,  'Spirit Tempest',   None, 'active',  '236B', 'Relentless whirlwind barrage finished with an overhead launch slam.'),
        Skill(7,  'Soul Vitality',    None, 'passive', None,   'Passively accelerates Munak HP and SP recovery while resting.'),
        Skill(2,  'Floating Grace',   None, 'passive', None,   'Keeps HP and SP regenerating while gliding across battle.'),
        Skill(10, 'Charm Dash',       None, 'active',  '22A',  'Swift talisman lunge that darts quickly past enemy lines.'),
        Skill(11, 'Leaping Pounce',   None, 'active',  '22B',  'Springing three-hit claw pounce that knocks foes back.'),
    )},
}

# Authentic subset trees for playable enemy characters (no invented/duplicate skills;
# every skill ID, max level, and prerequisite matches EX3's native Swordman tree).
SECRET_TREES = {
    16: ((5, 7, 10), {
        5: (10, ()), 7: (10, ()), 10: (10, ()),
        8: (10, ((5, 3),)),
        2: (10, ((7, 3),)),
        11: (10, ((10, 3),)),
        4: (10, ((11, 3),)),
        3: (10, ((10, 3), (8, 3))),
    }),
    17: ((5, 7, 10), {
        5: (10, ()), 7: (10, ()), 10: (10, ()),
        8: (10, ((5, 3),)),
        9: (10, ((8, 3),)),
        2: (10, ((7, 3),)),
        11: (10, ((10, 3),)),
    }),
}

SECRET_SKILL_NOTES = {
    14: {
        5: 'Up to +30% ATK at Lv 10.',
        8: 'Unlocks Dark Bash (76-130% power by Lv).',
        9: 'Unlocks Dark Magnum Break (76-130% power by Lv).',
        3: 'Unlocks Rushing Attack (76-130% power by Lv).',
        7: 'Stacks with Sit / Rest.',
        2: 'Active while walking or running.',
        10: 'Unlocks Clown Provoke (76-130% power by Lv).',
        11: 'Unlocks Dark Endure (scales with Lv).',
        4: 'Unlocks Mad Clowns (76-130% power by Lv).',
    },
    15: {
        5: 'Up to +30% ATK at Lv 10.',
        8: 'Unlocks Cleaver Break (76-130% power by Lv).',
        9: 'Unlocks Energy Bomb (76-130% power by Lv).',
        3: 'Unlocks Dry Branch (76-130% power by Lv).',
        7: 'Stacks with Sit / Rest.',
        2: 'Active while walking or dashing.',
        10: 'Unlocks Cart Slow (76-130% power by Lv).',
        11: 'Unlocks Reign of Blades (76-130% power by Lv).',
        4: 'Unlocks Shadow Dry Branch (76-130% power by Lv).',
    },
    16: {
        5: 'Up to +30% ATK at Lv 10.',
        8: 'Unlocks Talisman Strike (76-130% power by Lv, 12 SP).',
        3: 'Always free (0 SP, Air X / 623+Z); +5% power/Lv.',
        7: 'Stacks with Sit / Rest.',
        2: 'Active while hopping/walking.',
        10: 'Always free (0 SP, Air Z / 22+Z); +5% power/Lv.',
        11: 'Unlocks Earthquake Leap (76-130% power by Lv, 18 SP).',
        4: 'Unlocks Payon Seal Rush (76-130% power by Lv, 26 SP).',
    },
    17: {
        5: 'Up to +30% ATK at Lv 10.',
        8: 'Unlocks Spinning Barrage (76-130% power by Lv).',
        9: 'Unlocks Spirit Tempest (76-130% power by Lv).',
        7: 'Stacks with Sit / Rest.',
        2: 'Active while moving.',
        10: 'Unlocks Charm Dash (76-130% power by Lv).',
        11: 'Unlocks Leaping Pounce (76-130% power by Lv).',
    },
}


def skill(job, sid):
    """Return the job-specific Skill definition (secret bosses override Swordman slots)."""
    if job in SECRET_SKILLS and sid in SECRET_SKILLS[job]:
        return SECRET_SKILLS[job][sid]
    return SKILLS[sid]


def skill_note(job, sid):
    if job in SECRET_SKILL_NOTES and sid in SECRET_SKILL_NOTES[job]:
        return SECRET_SKILL_NOTES[job][sid]
    return SKILL_NOTES.get(sid, '')


def tree(job):
    if job in (0, 1):
        return (), {}
    if job in SECRET_TREES:
        return SECRET_TREES[job]
    return TREES[class_index(job)]


def class_skills(job):
    return sorted(tree(job)[1])


def requirements(job, sid):
    return tree(job)[1][sid][1]


def max_level(job, sid):
    return tree(job)[1][sid][0]


def command(job, sid):
    cmd = skill(job, sid).command
    if isinstance(cmd, tuple):
        cmd = cmd[0 if is_male(job) else 1]
    return cmd


_ARROWS = {'1': '\u2199', '2': '\u2193', '3': '\u2198', '4': '\u2190', '6': '\u2192',
           '7': '\u2196', '8': '\u2191', '9': '\u2197'}
_KEYS = {'A': 'Z', 'B': 'X', 'D': 'V'}


def command_text(job, sid):
    """Keyboard notation for display, e.g. '\u2193\u2198\u2192 + X'."""
    sk = skill(job, sid)
    cmd = command(job, sid)
    if cmd is None:
        return 'Passive - always active'
    if sk.kind == 'followup':
        return 'When Bash hits: ' + _KEYS[cmd]
    if '+' in cmd and all(ch in _KEYS for ch in cmd.split('+')):
        return '+'.join(_KEYS[ch] for ch in cmd.split('+'))
    pre = ''
    if cmd[0] == '*':
        pre, cmd = 'Chant V, then ', cmd[1:]
    elif cmd[0] == '~':
        pre, cmd = 'Dodge V, then ', cmd[1:]
    arrows = ''.join(_ARROWS[ch] for ch in cmd[:-1])
    key = _KEYS[cmd[-1]]
    return pre + (arrows + ' + ' + key if arrows else key)


def bindable(sid, job=None):
    return skill(job, sid).kind == 'active'


# Status tree ---------------------------------------------------------------
STAT_INFO = (
    'Raises MIN and MAX physical attack damage.',
    'Speeds movement and attacks and raises Dodge chance.',
    'Raises Max HP, HP recovery, DEF, and Super Armor (flinch resist).',
    'Raises Max SP, SP recovery, Magic Attack, and Magic Defense.',
    'Raises MIN damage and adds +1 strong attack chain per 10 DEX.',
    'Raises Critical chance, Critical damage, and Super Armor.',
)

Unlock = namedtuple('Unlock', 'key name stats skill command desc')
# stats: ((stat index, threshold), ...); more than one entry draws converging
# lines. skill: (sid, level) that must also be learned, or None.

_CHAIN = tuple(Unlock(f'chain{t}', f'Chain +{t // 10}', ((4, t),), None, None,
                      'Add another strong attack to a chain.')
               for t in (10, 20, 30, 40))

# Class guide references: https://rbo.fandom.com/wiki/{class name}.
# Display data only. EX3 owns skill allocation, hotkeys and combat checks.
BONUSES = (
    'Lv 2 STR   Lv 12 VIT   Lv 20 DEX   Lv 27 STR',
    'Lv 4 DEX   Lv 12 STR   Lv 14 DEX   Lv 20 INT',
    'Lv 4 INT   Lv 12 DEX   Lv 20 DEX   Lv 28 INT',
    'Lv 12 DEX & VIT   Lv 20 STR   Lv 28 DEX',
    'Lv 4 LUK   Lv 12 VIT   Lv 20 INT   Lv 28 DEX',
    'Lv 4 AGI   Lv 12 STR   Lv 20 DEX   Lv 28 VIT',
)

# Class multipliers before other modifiers. See the RBO Mechanics guide.
BASE_RATES = ((120,60),(90,70),(80,120),(110,80),(90,100),(100,65))
RESOURCES = (
    'Use a timed guard for HP recovery. Save Endure for attacks that interrupt combos.',
    'Shared arrows start at 10. Capacity is 50 solo or up to 99 with allies. V reloads.',
    'Chant with V before spells. Soul Strike and Fire Wall need no chant.',
    'The party starts with 10 Zeny. At 99 Zeny your melee bonus reaches 20%.',
    'Chant with V for Heal and buffs. Holy Light, Pneuma and Teleport need no chant.',
    'Learn Improved Dodge to evade with V. Follow with a direction and V to reposition.',
)
TIPS = (
    'Juggle tall targets with repeated air attacks. Time guard to recover HP.',
    'Control groups with Magnum Break. Bash can also start in the air.',
    'Cancel shots into a dash to reposition. Fire straight ahead in midair.',
    'Use Dash Kick to launch a foe, then follow with an airborne shot.',
    'Mix dagger attacks with spells. Lightning Kick scales with INT.',
    'Create space with Lightning Palm. Air Dash sets up Staff Dive.',
    'Use long reach to start Overcharge. Keep spare Zeny for your cart.',
    'Roll through danger and use Drop Kick on the ground or in the air.',
    'Extend your dash strikes with another forward input. Aim Heal Bomb carefully.',
    'Chain light hits into Holy Home Run. Grab Heal uses a second Heal cost.',
    'Steal works in midair. Try Steal from Hiding or Envenom from Evade.',
    'Envenom works in midair. Try Envenom from Hiding or Steal from Evade.',
)

def bonuses_text(job):
    if job in (0, 1):
        return 'No bonus stats'
    idx = class_index(job)
    return BONUSES[idx] if 0 <= idx < len(BONUSES) else 'No bonus stats'


def base_rates(job):
    if job in (0, 1):
        return (70, 40)
    idx = class_index(job)
    return BASE_RATES[idx] if 0 <= idx < len(BASE_RATES) else BASE_RATES[0]


def resource_text(job):
    if job == 14:
        return 'Unlock Doppelganger skills in the Skill Tree; higher skill levels boost damage (up to 130%).'
    if job == 15:
        return 'Unlock Kafra skills in the Skill Tree; higher skill levels boost damage (up to 130%).'
    if job == 16:
        return 'Unlock Bongun skills in the Skill Tree; higher skill levels boost damage (up to 130%).'
    if job == 17:
        return 'Unlock Munak skills in the Skill Tree; higher skill levels boost damage (up to 130%).'
    if job in (0, 1):
        return 'Novice relies on high stats to unlock special moves. Hold Down to recover HP/SP.'
    idx = class_index(job)
    return RESOURCES[idx] if 0 <= idx < len(RESOURCES) else RESOURCES[0]


def tip_text(job):
    if job == 14:
        return 'Learn Dark Bash, Clown Provoke & Mad Clowns in the Skill Tree; raise STR/DEX for Auto Counter.'
    if job == 15:
        return 'Learn Cleaver Break, Reign of Blades & Shadow Branch in the Skill Tree; raise INT/DEX for Kafra CORP.'
    if job == 16:
        return 'Learn Jiangshi Slam, Flying Dropkick & Payon Seal Burst in the Skill Tree; use air Z/X to dive.'
    if job == 17:
        return 'Learn Claw Flurry, Spinning Barrage & Spirit Tempest in the Skill Tree for huge multi-hit combos.'
    if job == 0:
        return 'Build STR, AGI, and DEX to unlock Dash, Barbarian Swing, and Rocket Jumps.'
    if job == 1:
        return 'Build STR, INT, and DEX to unlock Aura Blade, Hip Press, and Comet Air Dash.'
    idx = job - 2
    return TIPS[idx] if 0 <= idx < len(TIPS) else TIPS[0]


def stat_info(job, index):
    if index == 0 and job in (4, 5):
        return 'Raises MIN/MAX non-arrow melee damage. DEX powers arrow attacks.'
    if index == 3 and job in (6, 7, 10, 11):
        return 'Raises Magic Attack, Max SP, SP recovery, and Magic Defense.'
    if index == 4:
        if job in (4, 5):
            return 'Raises arrow damage, MIN damage, and +1 strong chain per 10 DEX.'
        if job in (6, 7):
            return 'Raises MIN physical/magic damage and +1 strong chain per 10 DEX.'
    return STAT_INFO[index]

def move(key, name, cmd, desc, skill=None, **stats):
    return Unlock(key, name, tuple((STATS.index(k), v) for k, v in stats.items()), skill, cmd, desc)

_LIGHT = (
    move('combo2','2-hit Z combo','A A','Press Z after the first hit lands.', AGI=10),
    move('combo3','3-hit Z combo','A A A','Continue into a third hit.', AGI=20),
)
_SWORD = _LIGHT + (
    move('tackle','Tackle','66B','Dash into a sword attack.', STR=20),
    move('rebash','Bash chain','236B','Repeat Bash as the last Bash connects.',(8,1), DEX=20),
    move('vital','Vital Force','C','Guard just before impact to regain HP.',(7,1)),
)
_BOW = _LIGHT + (
    move('stand','Standing Shot','6B','Fire forward from a standing position.'),
    move('low','Low Shot','3B','Shoot from a crouch.'),
    move('slide','Back Sliding','2D','Quickly retreat while facing your target.', AGI=30),
)
_MAGIC = (move('airdash','Air Dash','air 66','Dash forward after jumping.', AGI=10),)
_SHOP = (
    move('discount','Discount','D','Counter a hit to collect 5 Zeny.'),
    move('over','Overcharge','236A','Grab a target and collect Zeny with each hit.'),
    move('finish','Overcharge Finisher','A','Press Z during Overcharge for a final blow.',STR=20,DEX=10),
)
_ROGUE = _LIGHT + (
    move('evade','Evade','D','Dodge briefly. Other moves can follow.',(48,1)),
    move('stealth','Stealth Dash','6D','During Evade, rush forward.',(48,1),AGI=10),
    move('airdash','Air Dash','air 66','Dash in the air.',DEX=10),
)
_NOVICE = (
    move('emote','Random Emoticon','236A','Show a random emoticon.'),
    move('backstep','Back Step','22B','Step back to evade an incoming attack.'),
    move('dash','Dash','66','Run forward quickly.',AGI=20),
    move('combo2','2-hit Z combo','A A','Second light hit on connect.',STR=20,DEX=15,AGI=10),
    move('combo3','3-hit Z combo','A A A','Third light hit on connect.',STR=25,DEX=20,AGI=20),
    move('swing','Barbarian Swing','66B','Wind up a heavy dagger swing.',STR=25),
    move('aura','Aura Blast','22A','Energy blast that drains HP and SP.',INT=50),
)
MOVES = {
    0: _NOVICE + (
        move('hurl','Rotation Hurl','66','During Barbarian Swing, hurl forward.',STR=30),
        move('panic','100 M Panic','66A','Frantic forward sprint.',AGI=40),
        move('jumpkick','Jump Kick','air 236A','Flying kick across the air.',DEX=20),
        move('rocket','Rocket Jump','3B','Super jump from the ground.',DEX=20),
        move('srocket','Super Rocket Jump','air 236B','High-damage skyward launch.',DEX=30)),
    1: _NOVICE + (
        move('swim','Air Swim','air 6B','Push forward while jumping.'),
        move('aurablade','Aura Blade','66','During Barbarian Swing, slash wide.',STR=25,INT=20),
        move('hippress','Flying Hip Press','236B','Leap and bounce down on foes.',STR=25,DEX=20),
        move('roll','Rolling Over','66A','Forward roll attack.',AGI=40,DEX=5),
        move('comet','Comet Air Dash','air 66B','Blazing aerial dash.',INT=20,DEX=30)),
    2: _SWORD + (move('lowpierce','Low Pierce','air 2B','Dive straight down with the sword.',DEX=20),),
    3: _SWORD + (move('airbash','Aerial Bash','air 236B','Slash downward from a jump.',(8,1)),),
    4: _BOW + (
        move('shoulder','Shoulder Tackle','66A','Shoulder charge at close range.',STR=10),
        move('antiair','Anti-Air Arrow','66B','Shoot diagonally upward.',DEX=30),
        move('airshot','Air-to-Air Arrow','air 6B','Fire straight ahead while airborne.'),
        move('downshot','Low Air Shot','air 2B','Fire vertically down.',DEX=30)),
    5: _BOW + (
        move('antiair','Ground-to-Air Arrow','66B','Curve an arrow upward.',DEX=30),
        move('double','Double Kick','air 2A','Kick twice on the way down.',STR=10),
        move('dashkick','Dash Kick','66A','Launch a target with a running kick.',DEX=20),
        move('airshot','Air-to-Air Arrow','air 6A','Fire horizontally in midair.',DEX=10),
        move('downshot','Low Air Shot','air 6B','Shoot diagonally toward the ground.')),
    6: _MAGIC + (
        move('dagger','Damascus Dagger','66A','Dash into a spinning dagger strike.',STR=10),
        move('kick','Lightning Kick','66B','Rush forward with an INT-powered kick.',AGI=20,DEX=20),
        move('field','Napalm Field','6B','Raise a brief ring of fire around you.'),
        move('cape','Razor Cape','3B','Spin upward behind your cape.')),
    7: _MAGIC + (
        move('upper','Staff Uppercut','66A','Launch and juggle with the staff.',STR=5),
        move('palm','Lightning Palm','66B','Blast a foe across the screen.',STR=10,INT=10),
        move('dive','Aerial Staff Dive','6A','Use during Air Dash to dive through a group.',AGI=10,DEX=10),
        move('spin','Spinning Staff','6B','Spin repeatedly on the ground or in midair.'),
        move('geyser','Napalm Geyser','3B','Erupt fire directly in front of you.')),
    8: _SHOP + (
        move('potion','Drink a Potion','236D','Spend 3 Zeny on a random restorative.'),
        _LIGHT[0],
        move('fake','Ready Attack','66A','Step back, then lunge.',INT=10),
        move('hip','Hip Attack','66B','Leap forward with a hip check.',STR=10,DEX=10),
        move('airhip','Aerial Hip Attack','air 66B','Use the hip check while airborne.',STR=11,DEX=11)),
    9: _SHOP + (
        move('potion','Drink a Potion','236D','Spend 3 Zeny on a random restorative.'),
        move('combo2','2-hit Z combo','A A','Press Z again on hit.',LUK=10),
        move('roll','Rolling Over','66A','Roll forward.',AGI=10),
        move('drop','Drop Kick','66B','Flying kick, also usable in midair.',STR=10,DEX=10)),
    10: _LIGHT + (
        move('bomb','Heal Bomb','6B','During Heal, hold forward and press X to throw it.',(56,1),INT=10),
        move('palm','Spin Palm Strike','66B','1 SP. Add a third forward input for extra reach.',STR=10,DEX=10),
        move('heel','Spin Heel Kick','66A','1 SP. Add a third forward input for extra reach.',DEX=5),
        move('flurry','Aerial Machine-gun Punch','air 236A','Repeatable aerial flurry. Costs 5 HP and 5 SP.',STR=10,AGI=20)),
    11: (
        move('combo2','2-hit Z combo','A A','Press Z again on hit.',DEX=5),
        move('combo3','3-hit Z combo','A A A','Continue the combo with a third Z.',STR=20,DEX=10),
        move('grab','Grab Heal','6B','During Heal, grab a target and spend Heal SP again.',(56,1),VIT=10),
        move('home','Holy Home Run','66B','Launch enemies for 2 SP.',STR=10),
        move('hammer','Holy Hammer','66A','Hammer strike for 2 SP.',INT=10),
        move('lariat','Lunar Buster Lariat','Z+X','Press both attacks together. Costs 10 SP.',STR=60)),
    12: _ROGUE + (
        move('hill','Down Hill Kick','air 22A','Short dive kick. The manual calls this Eight-way Leap.',STR=20,AGI=20),),
    13: _ROGUE + (
        move('hill','Down Hill Kick','air 22A','Kick diagonally downward.',AGI=30),
        move('knife','Diving Knife','air 22B','Dive blade first.',STR=20),
        move('fog','Divide Fog','66A','Rush forward with a knife slash.',AGI=10,DEX=10)),
    14: (
        move('d_run','Run / Sword Waves','66','Sprint forward (release to stop). X / 6X / 2X fire dark sword waves.'),
        move('d_secbash','Second Bash','26A','Follow-up slash after Dark Bash connects.',(8,1),STR=10),
        move('d_thrust','Ground Thrust','air 22B','Dive downward from midair with a piercing sword slam.',AGI=20),
        move('d_counter','Auto Counter','A+B','Hold Z+X briefly to enter counter stance and parry attacks.',STR=20,DEX=10)),
    15: (
        move('k_spear','Spear Pierce','2B','Long-reach crouching spear thrust along the ground.'),
        move('k_cart','Throw Cart','3B','Hurl a Kafra cart straight forward through enemies.'),
        move('k_dash','Dash','66','High-speed forward dash.'),
        move('k_hammer','Hammer Fall','air 6B','Smash downward from midair with a heavy hammer swing.'),
        move('k_corp','Kafra CORP.','A+B','Hold Z+X briefly to summon five Kafra clones against foes.',INT=20,DEX=10)),
    16: (
        move('b_claw','Jiangshi Claws','A','Three-hit hopping claw combo hitting low enemies; cancels into X and skills.'),
        move('b_backstep','Backstep Lash','B','Reverse evasive sleeve sweep; press X again (X > X) unconditionally for Heavy Palm.'),
        move('b_fwdpalm','Forward Heavy Palm','6B','Advancing knockdown palm smash (also X > X); cancels freely into specials.'),
        move('b_lowz','Low Claw / Low Palm','2A','Crouching low attacks (2+Z / 2+X) that catch small ground enemies cleanly.'),
        move('b_djump','Double Somersault','air 8','High midair somersault double jump.'),
        move('b_airdrop','Aerial Dropkick','air A','0-SP diving dropkick on Jump 1 & Double Jump (also auto anti-airs foes or 22+Z).'),
        move('b_airvault','Aerial Backflip Vault','air B','Free 0-SP spinning backflip kick usable on Jump 1 & Double Jump (also 623+Z).')),
    17: (
        move('m_claw','Cursed Claws','A','Three-hit claw combo with knockback finisher; chains into X and skills.'),
        move('m_heavy','Spirit Flurry','B','Rapid five-hit claw slash combo with knockback finisher.'),
        move('m_djump','Spirit Double Jump','air 8','Midair double jump hop.'),
        move('m_airpounce','Aerial Pounce','air 22B','Use Leaping Pounce in midair (25 SP).',(11,1),AGI=10)),
}
UNLOCKS = {job: tuple(sorted(_CHAIN + tuple(m for m in moves if m.stats),
                            key=lambda m: max(t for _, t in m.stats))) for job,moves in MOVES.items()}

def unlocks(job):
    return UNLOCKS[job]

SKILL_NOTES = {
    36:'Caps at 99 arrows total.',
    12:'Max stock 50 solo / 99 co-op.',14:'',15:'',
    21:'Power 120-255/hit.',22:'Power 600/hit.',
    24:'Power 100.',26:'Power 850/hit.',27:'Power 750-1812.',
    28:'Power 200/hit.',29:'Power 600/hit.',30:'Power 110-200.',
    31:'Power 333/hit.',32:'Power 777/hit.',
    39:'',41:'',42:'',
    56:'30-66 SP.',58:'30-39 SP.',59:'10-19 SP.',61:'15 SP.',62:'30-39 SP.',
    53:'8 down to 4 SP.',66:'10 SP.',63:'20 SP.',
}


# Per-level upgrade scaling (verified directly against EX3 SkillEffect.fob & class FOBs).
_ENDURE_SEC = (10, 15, 16, 19, 22, 25, 28, 31, 35, 37)
_VITAL_PCT = (5, 6, 8, 10, 12, 14, 16, 18, 20, 22)
_ASHOW_SP = (30, 33, 36, 39, 42, 45, 48, 52, 55, 58)
_ECOAT_DR = ((8, 32), (11, 33), (13, 35), (15, 37), (17, 38),
             (20, 40), (22, 42), (24, 44), (26, 45), (29, 47))
_FWALL_SP = (40, 40, 41, 41, 42, 42, 43, 44, 45, 45)
_CBOLT_SP = (10, 11, 12, 13, 15, 17, 19, 22, 25, 28)
_INC_AGI_SPD = (4, 8, 12, 16, 20, 24, 32, 36, 40, 45)
_INC_AGI_SEC = (27, 30, 33, 40, 43, 47, 50, 53, 57, 60)
_DEC_AGI_SEC = (20, 27, 33, 40, 47, 53, 60, 67, 73, 120)
_PUSHCART_SPD = (88, 88, 88, 92, 92, 92, 96, 96, 96, 100)


def _fmt_sec(ticks):
    s = ticks / 120.0
    return f'{int(round(s))}s' if abs(s - round(s)) < 0.05 else f'{s:.1f}s'


_SECRET_SKILL_SP = {
    14: {8: 25, 9: 35, 3: 35, 10: 30, 11: 28, 4: 55},
    15: {8: 25, 9: 30, 3: 35, 10: 25, 11: 35, 4: 55},
    16: {8: 12, 3: 0, 10: 0, 11: 18, 4: 26},
    17: {8: 20, 9: 35, 10: 12, 11: 20},
}


def _skill_stat_at(job, sid, lv):
    """Compact stat string for skill (job, sid) at exact level lv (1..max_level)."""
    if job in SECRET_JOBS:
        if sid == 5:
            return f'+{3 * lv}% ATK'
        if sid == 7:
            iv = max(30, 130 - 8 * lv) / 60.0
            return f'Every {iv:.1f}s: +{lv / 4.5:.1f}% HP, +{lv / 3.5:.1f}% SP (2x rest)'
        if sid == 2:
            return f'Move +{lv / 4.5:.1f}% HP, +{lv / 3.5:.1f}% SP (stacks w/ Lv7)'
        if job == 16 and sid in (10, 3):
            return f'{100 + 5 * lv}% power \u00b7 0 SP'
        sp = _SECRET_SKILL_SP.get(job, {}).get(sid)
        return f'{70 + 6 * lv}% skill power \u00b7 {sp} SP' if sp else f'{70 + 6 * lv}% skill power'

    # Swordman
    if sid == 5:
        return f'+{4 * lv}% sword ATK'
    if sid == 7:
        return f'+{5 * lv} HP & +{lv * 0.1:.1f}% MaxHP/tick \u00b7 Guard heal {_VITAL_PCT[lv - 1]}%'
    if sid == 2:
        return f'{50 + 20 * lv}% move regen & +{lv * 0.1:.1f}% MaxHP / 8s'
    if sid == 8:
        return f'{104 + 16 * lv}% dmg \u00b7 30 SP'
    if sid == 9:
        return f'{100 + 15 * lv}% dmg \u00b7 40 SP'
    if sid == 3:
        return f'{5 + (lv - 1) * 15 // 9}% stun chance (3s)'
    if sid == 10:
        return f'Foe DEF -{6 * lv}% / ATK +{2 * lv}% (30s) \u00b7 30 SP'
    if sid == 11:
        return f'{_ENDURE_SEC[lv - 1]}s armor \u00b7 30 SP'
    if sid == 4:
        return f'{50 + 5 * lv}% proc \u00b7 +{10 + 2 * lv}% ATK (15s)'
    # Archer
    if sid == 12:
        return f'+{2 + lv} arrows/reload'
    if sid == 14:
        return f'+{lv} DEX'
    if sid == 15:
        return f'+{lv} AGI'
    if sid == 18:
        dur = _fmt_sec(1600 + 800 * lv)
        return f'AGI/DEX {102 + lv}% \u00b7 +{lv}% Dodge \u00b7 {dur} \u00b7 {44 + lv} SP'
    if sid == 13:
        return f'{100 + 15 * lv}% dmg \u00b7 {19 + (lv + 1) // 2} SP'
    if sid == 16:
        return f'{90 + 10 * lv}% dmg \u00b7 {28 + 4 * lv} SP'
    if sid == 17:
        return f'{75 + 5 * lv}% dmg \u00b7 {_ASHOW_SP[lv - 1]} SP'
    # Magician
    if sid == 20:
        return f'+{3 * lv} SP/tick'
    if sid == 21:
        hits = (lv + 1) // 2
        return f'{70 + 10 * lv}% dmg \u00b7 {hits} hit{"s" if hits != 1 else ""} \u00b7 15 SP'
    if sid == 22:
        bolts = (lv + 1) // 2
        return f'{bolts} bolt{"s" if bolts != 1 else ""} \u00b7 30 SP'
    if sid == 19:
        lo, hi = _ECOAT_DR[lv - 1]
        return f'{lo}-{hi}% phys DR (100s) \u00b7 30 SP'
    if sid == 23:
        return f'{4 + lv} hits \u00b7 {10 + 2 * lv}s \u00b7 {28 + 2 * lv} SP + 1 Gem'
    if sid == 24:
        return f'{20 + 4 * lv}% petrify (5s slow + 6s stone) \u00b7 15 SP'
    if sid == 26:
        return f'{lv} bolt{"s" if lv != 1 else ""} \u00b7 {9 + (lv + 1) // 2} SP'
    if sid == 27:
        return f'{95 + 5 * lv}% dmg \u00b7 {25 + lv} SP'
    if sid == 28:
        return f'{4 + lv} hits \u00b7 {8 + lv}s \u00b7 {_FWALL_SP[lv - 1]} SP'
    if sid == 29:
        return f'{lv} shard{"s" if lv != 1 else ""} \u00b7 {_CBOLT_SP[lv - 1]} SP'
    if sid == 30:
        return f'{100 + 10 * lv}% dmg \u00b7 {35 + 3 * lv}% freeze ({3 * lv}s) \u00b7 10 SP'
    if sid == 31:
        return f'{lv} bolt{"s" if lv != 1 else ""} \u00b7 {19 + lv} SP'
    if sid == 32:
        return f'{lv} strike{"s" if lv != 1 else ""} \u00b7 {25 + 5 * lv} SP'
    # Merchant
    if sid == 36:
        return f'Cap {min(99, 10 * lv)} stock \u00b7 +{3 * lv} Vending items'
    if sid == 39:
        return f'{_PUSHCART_SPD[lv - 1]}% cart speed \u00b7 2 Zeny'
    if sid == 33:
        return f'{100 + 10 * lv}% dmg \u00b7 30 SP + Cart'
    if sid == 41:
        return f'+{lv} items & Lv{lv} item tier \u00b7 40 SP + 5 Zeny'
    if sid == 42:
        return f'{100 + 50 * lv}% dmg \u00b7 40 SP + 10 Zeny'
    if sid == 35:
        dur = _fmt_sec(1600 + 800 * lv)
        return f'+{3 + (lv + 1) // 2} STR \u00b7 {100 + 2 * lv}% ATK \u00b7 {dur} \u00b7 30 SP'
    # Thief
    if sid == 48:
        pct = 5.0 + 2.5 * lv
        p_txt = f'{int(pct)}' if pct == int(pct) else f'{pct:.1f}'
        return f'{p_txt}% auto-dodge'
    if sid == 43:
        return f'{105 + 2 * lv}% dmg \u00b7 {4 + lv}% blind (30s) \u00b7 9 SP'
    if sid == 46:
        return '30 fixed dmg \u00b7 5 SP (no Lv scaling)'
    if sid == 44:
        return '5 SP (Max Lv 1)'
    if sid == 47:
        return f'{8 + 2 * lv}s clone \u00b7 70 SP'
    if sid == 49:
        return f'{10 + 3 * lv}% base steal (+DEX) \u00b7 8 SP'
    if sid == 50:
        return f'{15 + 5 * lv}s hide \u00b7 10 SP'
    if sid == 51:
        sp = '15 SP (20 hide)' if job == 13 else '15 SP'
        return f'{100 + 10 * lv}% dmg \u00b7 {10 + 4 * lv}% poison \u00b7 {sp}'
    if sid == 52:
        return 'Cures poison \u00b7 10 SP (Max Lv 1)'
    # Acolyte
    if sid == 54:
        return f'-{2 * lv}% damage taken'
    if sid == 55:
        return f'+{2 * lv}% physical ATK'
    if sid == 56:
        return f'{40 + 80 * lv} base HP (+Lv/INT) \u00b7 {26 + 4 * lv} SP'
    if sid == 58:
        return f'+{2 + lv} AGI \u00b7 +{_INC_AGI_SPD[lv - 1]}% Spd \u00b7 {_INC_AGI_SEC[lv - 1]}s \u00b7 {29 + lv} SP/{8 + 2 * lv} HP'
    if sid == 59:
        return f'-{2 + lv} AGI \u00b7 -{_INC_AGI_SPD[lv - 1]}% Spd \u00b7 {_DEC_AGI_SEC[lv - 1]}s \u00b7 {9 + lv} SP'
    if sid == 61:
        dur = 150 if lv == 10 else 10 * lv
        return f'{110 + 5 * lv}% VIT DEF \u00b7 {dur}s \u00b7 15 SP'
    if sid == 62:
        return f'+{lv} STR/INT/DEX \u00b7 {8 + 4 * lv}s \u00b7 {29 + lv} SP'
    if sid == 53:
        return f'{100 + 3 * lv}% dmg \u00b7 {9 - (lv + 1) // 2} SP'
    if sid == 66:
        return 'Instant warp \u00b7 10 SP (Max Lv 1)'
    if sid == 63:
        return '10s projectile barrier \u00b7 20 SP (Max Lv 1)'
    return ''


_SCALING_SUMMARY = {
    # Swordman
    5:  'Per Lv: +4% sword physical ATK (+4% to +40% at Lv 10).',
    7:  'Per Lv: +5 HP & +0.1% MaxHP/tick; timed-guard heal 5% to 22%.',
    2:  'Per Lv: +20% moving regen rate (70-250%) & +0.1% MaxHP every 8s.',
    8:  'Per Lv: +16% dmg (120-264%); 30 SP (Chain Bash 10 SP).',
    9:  'Per Lv: +15% dmg (115-250%); 40 SP.',
    3:  'Per Lv: raises Bash/Chain/2nd Bash stun chance (5% to 20%, 3s stun).',
    10: 'Per Lv: foe DEF -6% (-6 to -60%) & ATK +2% (+2 to +20%), 30s, 30 SP.',
    11: 'Per Lv: duration 10/15/16/19/22/25/28/31/35/37s across Lv 1-10; 30 SP.',
    4:  'Per Lv: +5% trigger chance (55-100%) & +2% ATK (+12 to +30%, 15s, 30s CD).',
    # Archer
    12: 'Per Lv: +1 arrow per reload (3 to 12; base 2 at Lv 0). Max 50 solo / 99 co-op.',
    14: 'Per Lv: +1 permanent DEX (+1 to +10).',
    15: 'Per Lv: +1 permanent AGI (+1 to +10).',
    18: 'Per Lv: +1% AGI/DEX (103-112%), +1% Dodge, +6.7s (20-80s), +1 SP (45-54).',
    13: 'Per Lv: +15% dmg (115-250%); SP 20-24 (+1 every 2 Lv).',
    16: 'Per Lv: +10% dmg (100-190%); +4 SP (32-68 SP).',
    17: 'Per Lv: +5% dmg (80-125%); +3 SP (30-58 SP).',
    # Magician
    20: 'Per Lv: +3 SP per natural recovery tick (+3 to +30 SP).',
    21: 'Per Lv: +10% dmg (80-170%); +1 hit at Lv 3, 5, 7, 9 (1-5 hits); 15 SP.',
    22: 'Per Lv: +1 spirit bolt at Lv 3, 5, 7, 9 (1-5 bolts); 30 SP.',
    19: 'Per Lv: stronger phys DR (8-32% Lv1 up to 29-47% Lv10 by SP%); drains 1-3% SP/hit.',
    23: 'Per Lv: +1 hit blocked (5-14), +2s (12-30s), +2 SP (30-48 SP) + 1 Blue Gem.',
    24: 'Per Lv: +4% petrify chance (24-60%, 5s slow + 6s stone, non-boss); 15 SP.',
    26: 'Per Lv: +1 fire bolt (1-10); SP 10-14 (+1 every 2 Lv).',
    27: 'Per Lv: +5% dmg (100-145%); +1 SP (26-35 SP).',
    28: 'Per Lv: +1 max hit (5-14) & +1s duration (9-18s); SP 40-45.',
    29: 'Per Lv: +1 ice shard (1-10); SP 10-28 (10/11/12/13/15/17/19/22/25/28).',
    30: 'Per Lv: +10% dmg (110-200%), +3% freeze (38-65%), +3s freeze (3-30s); 10 SP.',
    31: 'Per Lv: +1 lightning bolt (1-10); +1 SP (20-29 SP).',
    32: 'Per Lv: +1 lightning strike (1-10); +5 SP (30-75 SP).',
    # Merchant
    36: 'Per Lv: +10 max stock (cap 99) & +3 extra items dropped by Vending.',
    39: 'Per Lv: cart walk speed 88% (Lv1-3), 92% (Lv4-6), 96% (Lv7-9), 100% (Lv10).',
    33: 'Per Lv: +10% dmg (110-200%); 30 SP + consumes cart.',
    41: 'Per Lv: +1 item dropped (+3 per Weight Limit Lv) & unlocks better healing items.',
    42: 'Per Lv: +50% dmg (150-600%); 40 SP + 10 Zeny.',
    35: 'Per Lv: +6.7s (20-80s), +2% ATK (102-120%), +1 STR every 2 Lv (+4 to +8); 30 SP.',
    # Thief
    48: 'Per Lv: +2.5% auto-dodge chance (7.5% at Lv 1 up to 30% at Lv 10).',
    43: 'Per Lv: +2% dmg (107-125%) & +1% blind chance (5-15%, 30s); 9 SP.',
    46: 'Per Lv: fixed 30 dmg & 5 SP at all levels (leveling adds no damage).',
    44: 'Single-level skill: unlocks backward dash during Evade (5 SP).',
    47: 'Per Lv: +2s afterimage clone duration (10-28s); 70 SP.',
    49: 'Per Lv: +3% steal chance (13-40%, higher with DEX); damage stays constant; 8 SP.',
    50: 'Per Lv: +5s hiding duration (20-65s, ticks faster at high speed); 10 SP.',
    51: 'Per Lv: +10% dmg (110-200%) & +4% poison chance (14-50%, 30s); 15 SP.',
    52: 'Single-level skill: cures Poison status (10 SP).',
    # Acolyte
    54: 'Per Lv: -2% incoming damage from all attacks (-2% to -20%).',
    55: 'Per Lv: +2% physical attack power (+2% to +20%).',
    56: 'Per Lv: +80 base HP healed (120-840, scales with Lv+INT); +4 SP (30-66 SP).',
    58: 'Per Lv: +1 AGI (+3..+12), Spd +4..+45%, 27-60s; +1 SP (30-39) & +2 HP (10-28).',
    59: 'Per Lv: -1 enemy AGI (-3..-12), Spd -4..-45%, 20-73s (120s Lv10); +1 SP (10-19).',
    61: 'Per Lv: +5% party VIT DEF (115-160%); +10s (10-90s Lv1-9, 150s Lv10); 15 SP.',
    62: 'Per Lv: +1 party STR/INT/DEX (+1..+10), +4s (12-48s), +1 SP (30-39 SP).',
    53: 'Per Lv: +3% dmg (103-130%); SP cost drops from 8 to 4 (-1 every 2 Lv).',
    66: 'Single-level skill: instant warp on ground or in midair (10 SP).',
    63: 'Single-level skill: 10s barrier cloud that blocks projectiles (20 SP).',
}

_SECRET_SCALING_SUMMARY = {
    14: {
        5:  'Per Lv: +3% ATK on all attacks & skills (+3% to +30% at Lv 10).',
        8:  'Per Lv: +6% skill power (76-130%); 25 SP (Second Bash 12 SP).',
        9:  'Per Lv: +6% skill power (76-130%); 35 SP.',
        3:  'Per Lv: +6% skill power (76-130%); 35 SP.',
        7:  'Per Lv: faster idle/crouch ticks (2.0s to 0.8s) & higher HP/SP regen.',
        2:  'Per Lv: keeps regen active while moving & adds HP/SP regen + tick speed.',
        10: 'Per Lv: +6% skill power (76-130%); 30 SP.',
        11: 'Per Lv: +6% skill power (76-130%) while active; 28 SP.',
        4:  'Per Lv: +6% skill power (76-130%); 55 SP.',
    },
    15: {
        5:  'Per Lv: +3% ATK on all attacks & skills (+3% to +30% at Lv 10).',
        8:  'Per Lv: +6% skill power (76-130%); 25 SP.',
        9:  'Per Lv: +6% skill power (76-130%); 30 SP.',
        3:  'Per Lv: +6% skill power (76-130%); 35 SP.',
        7:  'Per Lv: faster idle/crouch ticks (2.0s to 0.8s) & higher HP/SP regen.',
        2:  'Per Lv: keeps regen active while moving/dashing & adds HP/SP regen.',
        10: 'Per Lv: +6% skill power (76-130%); 25 SP (40 SP combo).',
        11: 'Per Lv: +6% skill power (76-130%); 35 SP (40 SP combo).',
        4:  'Per Lv: +6% skill power (76-130%); 55 SP.',
    },
    16: {
        5:  'Per Lv: +3% ATK on all attacks & skills (+3% to +30% at Lv 10).',
        8:  'Per Lv: +6% skill power (76-130%); 25 SP.',
        3:  'Per Lv: +6% skill power (76-130%); 18 SP.',
        7:  'Per Lv: faster idle/crouch ticks (2.0s to 0.8s) & higher HP/SP regen.',
        2:  'Per Lv: keeps regen active while hopping/walking & adds HP/SP regen.',
        10: 'Per Lv: +6% skill power (76-130%); 22 SP.',
        11: 'Per Lv: +6% skill power (76-130%); 30 SP.',
        4:  'Per Lv: +6% skill power (76-130%); 45 SP.',
    },
    17: {
        5:  'Per Lv: +3% ATK on all attacks & skills (+3% to +30% at Lv 10).',
        8:  'Per Lv: +6% skill power (76-130%); 25 SP.',
        9:  'Per Lv: +6% skill power (76-130%); 45 SP.',
        7:  'Per Lv: faster idle/crouch ticks (2.0s to 0.8s) & higher HP/SP regen.',
        2:  'Per Lv: keeps regen active while moving & adds HP/SP regen.',
        10: 'Per Lv: +6% skill power (76-130%); 15 SP.',
        11: 'Per Lv: +6% skill power (76-130%); 25 SP.',
    },
}


def skill_upgrade_lines(job, sid, lv):
    """Return (current_next_line, per_level_summary) for the Skill Tree detail tooltip."""
    mx = max_level(job, sid)
    if mx <= 1:
        top = f'Lv 1: {_skill_stat_at(job, sid, 1)}'
    elif lv <= 0:
        top = f'Lv 1: {_skill_stat_at(job, sid, 1)}   \u2192   Lv {mx}: {_skill_stat_at(job, sid, mx)}'
    elif lv < mx:
        top = f'Lv {lv}: {_skill_stat_at(job, sid, lv)}   \u2192   Lv {lv + 1}: {_skill_stat_at(job, sid, lv + 1)}'
    else:
        top = f'Lv {mx} (MAX): {_skill_stat_at(job, sid, mx)}'
    if job in _SECRET_SCALING_SUMMARY and sid in _SECRET_SCALING_SUMMARY[job]:
        per_lv = _SECRET_SCALING_SUMMARY[job][sid]
    else:
        per_lv = _SCALING_SUMMARY.get(sid, '')
    return top, per_lv

def notation_text(cmd):
    """Display text for a raw command such as 'air 236A' or 'A A'."""
    if cmd is None:
        return ''
    parts = cmd.split(' ')
    out = []
    for p in parts:
        if p == 'air':
            out.append('air')
        elif '+' in p and all(ch in _KEYS for ch in p.split('+')):
            out.append('+'.join(_KEYS[ch] for ch in p.split('+')))
        elif all(ch in _KEYS for ch in p):
            out.append(' '.join(_KEYS[ch] for ch in p))
        elif p and p[-1] in _KEYS:
            out.append(''.join(_ARROWS.get(ch, ch) for ch in p[:-1]) + ' + ' + _KEYS[p[-1]])
        else:
            out.append(''.join(_ARROWS.get(ch, ch) for ch in p))
    return ' '.join(out)
