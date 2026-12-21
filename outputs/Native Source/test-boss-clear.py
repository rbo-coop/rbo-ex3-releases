"""Clear one EX3 boss with the original battle simulation.

Headless Swordsman, stage selected the same way as the other scripted
runs. No K (0x20000), no health writes, no planted actor pointers.
Two concerns are recorded from update_battle's own return: the result
byte, and whether that result is what opens the tavern.
"""
from pathlib import Path
import os, sys
source = Path("outputs/Native Source")
sys.path.insert(0, str(source.resolve()))
__file__ = str(source / "ex3host.py")
os.environ.update(EX3_NEXT="1", EX3_LIVE="test", EX3_AREA="1", EX3_TEST_MUTE="1")
s = Path(__file__).read_text()
import re
mark = re.search(r"\n([ ]*)for n in range\(limit\):", s)
if not mark: raise SystemExit("battle loop not found")
indent = mark.group(1)
a = mark.start() + 1
tail = re.search(r"\n" + indent + r"if testing_live:\n" + indent + r" assert n", s[mark.end():])
if not tail: raise SystemExit("battle loop end not found")
b = mark.end() + tail.start() + 1
payload = r'''   print("class", job, "stage", cursor, "actor", hex(actor))
   assert job==2
   phase="approach"
   boss_seen=-1
   boss_snap=None
   boss_addr=0
   boss_x_prev=None
   boss_hp_seen=None
   boss_anchor=None
   jump_until=0
   scanned=False
   hurt_log=-999
   last_hurt=None
   still_x=None
   still_since=0
   def signed(v):
    return v-0x100000000 if v>=0x80000000 else v
   def enemies():
    out=[]
    enemy=read(0x22e84ec+0x974)[0]
    seen=set()
    while enemy and enemy not in seen and len(out)<400:
     seen.add(enemy)
     kind=read(enemy+52)[0]
     encountered.add(kind)
     stats=read(enemy+0x814)[0]
     hp=read(stats+24)[0] if stats else 0
     out.append((enemy, kind, signed(read(enemy+152)[0]), signed(read(enemy+156)[0]), hp, read(enemy+96)[0]&255, stats, signed(read(enemy+0xa4)[0]), read(enemy+0x78c)[0], read(enemy+0x8b8)[0], read(enemy+0x10)[0]))
     enemy=read(enemy+4)[0]
    return out
   def dump_tavern(result, reason, n, x, hp, state):
    print("battle mode returned", result, n)
    print("battle finished", reason, cursor)
    print("RESULT class", job, "Swordsman stage", cursor, "frames", n, "result", result, "reason", reason)
    print("last", x, hp, state, "kinds", sorted(encountered))
    if result!=6:
     print("tavern opened", False, "result", result)
     return False
    opened=False
    try:
     put(0xbc91a4, 4); call(0x437380, 1); call(0x43bec0, 0); put(0xbc91a0, 4)
     if call(0x409020)!=1 or call(0x4090f0, 0)!=1:
      print("tavern did not open")
     else:
      call(0x409270)
      shown=-1
      for step in range(240):
       hub=read(0x4a5974)[0]
       if hub!=shown:
        print("tavern hub", hub, "menu", read(0x4a6468)[0], "player", read(0x4a2964)[0])
        shown=hub
       lobby=(frame(0) if hub==4 else call(0x40b490))&255
       sound=read(0x251fd38)[0]
       if sound:
        for channel in (0x14, 0x15): call(0x466ab0, sound+channel*0x20)
       call(0x40f860)
       if lobby==2:
        print("tavern returned to the stage map")
        opened=True
        break
       if lobby not in (0, 1):
        print("tavern left the hub", lobby)
        opened=True
        break
      else:
       opened=shown not in (-1,)
       print("tavern stayed", "hub", shown)
    except Exception as error:
     print("tavern did not open", type(error).__name__, error)
     opened=False
    print("tavern opened", opened, "because result", result, "reason", reason)
    return opened
   for n in range(160000):
    ents=enemies()
    x=signed(read(actor+152)[0])
    y=signed(read(actor+156)[0])
    hp=read(read(actor+0x814)[0]+24)[0]
    state=read(actor+96)[0]&255
    alive=[e for e in ents if e[0]!=actor and 0<e[4]<1000000]
    boss=next((e for e in alive if e[1]==181), None)
    if boss and phase!="boss":
     phase="boss"
     boss_seen=n
     boss_addr=boss[0]
     boss_snap=read(boss[6], 16) if boss[6] else None
     boss_hp_seen=boss[4]
     boss_anchor=x
     print("boss seen", n, "player", x, y, hp, state, "boss", boss[2], boss[4], boss[5], "hurt", boss[8], "alive", len(alive))
    key=0
    if n%2==0:
     if phase!="boss":
      pick=min(alive, key=lambda e: abs(e[2]-x)) if alive else None
      dx, kind=(pick[2]-x, pick[1]) if pick else (999, 0)
      key=1 if dx>=0 else 2
      if abs(dx)<125 and n%24 in (0, 10):
       key|=32 if n%72==0 or kind==92 else 16
     else:
      # Stay on the near side of the wave. The rider and the porings spawn ahead and close together.
      front=min(alive, key=lambda e: e[2]) if alive else None
      dx=front[2]-x if front else 999
      kind=front[1] if front else 0
      if dx>140: key=1
      elif dx<70: key=2
      else: key=32 if n%18<8 else 16
      if state in (23,24,25,26,36): key=(2 if dx>=0 else 1)|16
     if boss_anchor is not None and x!=boss_anchor and jump_until==0: jump_until=n+24
     if n<jump_until: key=4|32
    if phase=="boss" and not scanned and n>boss_seen+900:
     scanned=True
     try:
      for slot in range(8):
       enemy=read(0x22e84ec+slot*0x974)[0]
       seen=set(); count=0; notes=[]
       while enemy and enemy not in seen and count<80:
        seen.add(enemy); count+=1
        kind=read(enemy+52)[0]
        hurt=read(enemy+0x78c)[0]
        atk=read(enemy+0x768)[0]
        stats=read(enemy+0x814)[0]
        ehp=read(stats+24)[0] if stats else 0
        if hurt or atk or kind not in (25,181):
         notes.append((kind, signed(read(enemy+152)[0]), ehp, hurt, atk, read(enemy+96)[0]&255))
        enemy=read(enemy+4)[0]
       print("list", slot, count, notes[:8])
     except Exception as error:
      print("list scan", type(error).__name__, error)
    if boss: boss_x_prev=boss[2]
    if key&0x20000: raise AssertionError(hex(key))
    result=update_battle(key)
    if boss and boss[4]!=boss_hp_seen:
     print("boss hp", n, boss_hp_seen, boss[4], "st", boss[5], "dx", boss[2]-x, "pst", state, "y", y)
     boss_hp_seen=boss[4]
    if last_hurt is not None and hp+60<last_hurt and n>hurt_log+400:
     print("hurt", n, last_hurt, hp, "state", state, "x", x, "y", y, "alive", len(alive), "bossdx", None if not boss else boss[2]-x)
     hurt_log=n
    last_hurt=hp
    if boss and boss_seen>=0 and n==boss_seen+3000 and boss[6]:
     now=read(boss[6], 16)
     print("boss stats", n, now)
     print("boss stat delta", [(i, boss_snap[i], now[i]) for i in range(16) if boss_snap and boss_snap[i]!=now[i]])
     print("hit counters", read(actor+0x7bc)[0], read(boss_addr+0x7bc)[0] if boss_addr else None)
    if n%1200==0:
     btxt=None if not boss else (boss[2], boss[4], boss[5], boss[2]-x, read(boss[0]+0x7bc)[0])
     print("fight", n, x, y, hp, state, phase, btxt, len(alive), sorted(encountered))
     if phase=="boss":
      pack={}
      near=0
      for e in alive:
       rec=pack.setdefault(e[1], [e[4], e[4], 0])
       rec[0]=min(rec[0], e[4]); rec[1]=max(rec[1], e[4]); rec[2]+=1
       if abs(e[2]-x)<160: near+=1
      print("pack", n, "near", near, "y", y, "state", state, "atk", read(actor+0x768)[0], "bossHurt", boss[8] if boss else None, pack)
    if n%600==0:
     buf, count=battle_frame()
    if x!=still_x:
     still_x=x; still_since=n
    elif n-still_since==8000 and not boss:
     print("held position", n, x, hp, state, sorted(encountered), len(alive))
    if result!=1:
     reason=read(0x4a63e0)[0]
     opened=dump_tavern(result, reason, n, x, hp, state)
     if result==6 and reason==1 and opened:
      print("PASS: natural boss clear opened the tavern")
      raise SystemExit(0)
     raise SystemExit(2)
   reason=read(0x4a63e0)[0]
   print("timeout", 160000, "phase", phase, "hp", hp, "x", x, "kinds", sorted(encountered))
   print("RESULT class", job, "Swordsman stage", cursor, "frames", 160000, "result", 1, "reason", reason)
   print("tavern opened", False, "because result", 1)
   raise SystemExit(3)
'''
shift = len(indent) - 3
if shift:
 payload = "\n".join(((" "*shift + line) if line else line) for line in payload.split("\n"))
s = s[:a] + payload + s[b:]
exec(compile(s, __file__, "exec"))
