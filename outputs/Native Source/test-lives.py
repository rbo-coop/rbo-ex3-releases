"""Verify per-character 3 lives, survivor stage clear, full-party Game Over, death notice, and post-death tavern level-up."""
from pathlib import Path
import os, sys, re

source = Path("outputs/Native Source")
sys.path.insert(0, str(source.resolve()))
__file__ = str(source / "ex3host.py")

mode = os.getenv("EX3_LIVES_MODE", "gameover")
snap_dir = Path(os.getenv("EX3_LIVES_SNAP", "")) if os.getenv("EX3_LIVES_SNAP") else None
os.environ.update(EX3_NEXT="1", EX3_LIVE="test", EX3_TEST_MUTE="1")

s = Path(__file__).read_text()
if mode in ("gameover", "defeat_levelup"):
    s = s.replace("guest_jobs=[None,None]", "guest_jobs=[2,2]", 1)
else:
    s = s.replace("guest_jobs=[None,None]", "guest_jobs=[2,None]", 1)

mark = re.search(r"\n([ ]*)for n in range\(limit\):", s)
assert mark, "battle loop not found"
indent = mark.group(1)
a = mark.start() + 1
tail = re.search(r"\n" + indent + r"if testing_live:\n" + indent + r" assert n", s[mark.end():])
assert tail, "battle loop end not found"
b = mark.end() + tail.start() + 1

if mode == "gameover":
    payload = r'''   snap_dir = Path(os.getenv("EX3_LIVES_SNAP", "")) if os.getenv("EX3_LIVES_SNAP") else None
   def save_snap(name, scale=1):
    buf, cnt = battle_frame(scale)
    if snap_dir:
     snap_dir.mkdir(parents=True, exist_ok=True)
     png(buf.raw, snap_dir / name)
    return buf, cnt

   ps = read(0xadff5c, 3)
   assert all(ps) and len(set(ps)) == 3, ps
   assert life_state["active"] is True
   assert life_state["respawns"] == [2, 2, 2], life_state
   assert life_state["eliminated"] == [False, False, False], life_state

   def wait_ticks(count, key=0):
    res = 1
    for _ in range(count):
     res = update_battle(key)
     if res != 1:
      return res
    return res

   assert wait_ticks(260) == 1
   save_snap("lives_3p_start.png")

   # P1: 3 lives -> dies 3 times, respawns twice, eliminated on 3rd, NO Game Over!
   for attempt in range(3):
    call(0x4495d0, ps[0])
    assert wait_ticks(650) == 1
    if attempt < 2:
     assert life_state["eliminated"][0] is False
     assert life_state["respawns"][0] == 1 - attempt
     assert read(read(ps[0] + 0x814)[0] + 0x18)[0] > 0
    else:
     assert life_state["eliminated"] == [True, False, False], life_state
     assert (read(ps[0] + 0x60)[0] & 255) == 0xdd
     assert read(0xb07950)[0] == 0
   print("PASS: P1 used 3 lives and entered 0xdd without Game Over")
   save_snap("lives_3p_p1dead.png")

   # P2: dies twice -> down to last life (respawns=0, alive)
   for attempt in range(2):
    call(0x4495d0, ps[1])
    assert wait_ticks(650) == 1
    assert life_state["eliminated"][1] is False
    assert life_state["respawns"][1] == 1 - attempt
    assert read(read(ps[1] + 0x814)[0] + 0x18)[0] > 0
   save_snap("lives_3p_p2last.png")

   # P2: 3rd death -> eliminated, STILL NO Game Over because P3 has 3 lives!
   call(0x4495d0, ps[1])
   assert wait_ticks(650) == 1
   assert life_state["eliminated"] == [True, True, False], life_state
   assert (read(ps[1] + 0x60)[0] & 255) == 0xdd
   assert read(0xb07950)[0] == 0
   print("PASS: P2 used 3 lives and entered 0xdd without Game Over")

   # P3: dies twice -> respawns twice; 3rd death -> full-party Game Over!
   for attempt in range(2):
    call(0x4495d0, ps[2])
    assert wait_ticks(650) == 1
    assert life_state["eliminated"][2] is False
    assert life_state["respawns"][2] == 1 - attempt
   call(0x4495d0, ps[2])
   assert wait_ticks(450) == 1
   assert life_state["eliminated"] == [True, True, True], life_state
   assert read(0xb07950)[0] == 1, "Expected Game Over when all 3 players are out of lives"
   assert read(0xadeafc)[0] == 2, f"Expected death notice ready, got {read(0xadeafc)[0]}"

   # Verify death notice box is NOT blank (orange + cyan text pixels inside the box!)
   buf, _ = save_snap("gameover_fixed.png")
   raw = buf.raw
   orange_px = 0
   cyan_px = 0
   # Notice box center is (392.5, 160.5) size 360x120 -> x in [220, 560], y in [115, 210]
   for y in range(115, 210):
    for x in range(220, 560):
     off = (y * 640 + x) * 4
     b_c, g_c, r_c = raw[off], raw[off + 1], raw[off + 2]
     if r_c > 180 and g_c > 90 and b_c < 80:
      orange_px += 1
     if b_c > 180 and g_c > 170 and r_c < 190:
      cyan_px += 1
   print("Death notice text pixels (orange, cyan):", orange_px, cyan_px)
   assert orange_px > 250 and cyan_px > 200, (orange_px, cyan_px)

   # Also test HD scale rendering with the notice!
   save_snap("gameover_fixed_hd.png", scale=2)

   # Press Z on the death notice -> returns to tavern with defeat reason 2!
   res = wait_ticks(300, key=16)
   assert res == 6 and read(0x4a63e0)[0] == 2, (res, read(0x4a63e0)[0])
   print("PASS: 3-player per-character lives, full-party Game Over, and English death notice verified")
   raise SystemExit(0)
'''
elif mode == "defeat_levelup":
    payload = r'''   import ctypes
   from online.lan import Room
   from online.players import Profiles, Choice
   from online.select_ui import hotkeys
   room = Room(ctypes.CDLL("work/lan60/ex3window.dylib"), "127.0.0.1", True)
   profiles = Profiles(room, True)
   try:
    for idx, name in enumerate(("Guest2", "Guest3")):
     choice = Choice(f"{idx+1:048x}", 2, name, 1)
     room.seats[idx].choice = choice
     room.seats[idx].pc = object()
     room.seats[idx].session = f"sess-{idx}"
    for slot in (1, 2):
     addr = call(0x4562e0, slot)
     choice = room.seats[slot - 1].choice
     data = bytes(u.mem_read(addr, 0x660))
     profiles.active[slot] = (choice, data)
     profiles.runners[slot] = (hotkeys.MacroPlayer(), hotkeys.Bindings({}))
    profiles.before = [None, None]
    lv1_req = read(0x2511d24 + 4)[0]
    jlv1_req = read(0x251082c + 4)[0]
    for i in range(3):
     addr = call(0x4562e0, i)
     put(addr + 0x508, max(0, lv1_req - 300))
     put(addr + 0x50c, max(0, jlv1_req - 300))
    for slot in (1, 2):
     addr = call(0x4562e0, slot)
     profiles.active[slot] = (room.seats[slot - 1].choice, bytes(u.mem_read(addr, 0x660)))
    before_lv = [read(call(0x4562e0, i) + 0x18)[0] for i in range(3)]
    before_jlv = [read(call(0x4562e0, i) + 0x1c)[0] for i in range(3)]
    before_pts = [read(call(0x4562e0, i) + 0x38)[0] for i in range(3)]
    before_sp = [read(call(0x4562e0, i) + 0x504)[0] for i in range(3)]
    before_xp = [read(call(0x4562e0, i) + 0x508)[0] for i in range(3)]
    before_jxp = [read(call(0x4562e0, i) + 0x50c)[0] for i in range(3)]
    print("before defeat lv/jlv/pts/sp/xp/jxp:", before_lv, before_jlv, before_pts, before_sp, before_xp, before_jxp, "req:", lv1_req, jlv1_req)

    def wait_ticks(count, key=0):
     res = 1
     for _ in range(count):
      res = update_battle(key)
      if res != 1: return res
     return res

    ps = read(0xadff5c, 3)
    assert all(ps)
    assert wait_ticks(260) == 1
    # Simulate enemy damage dealt during battle (DAT_00adfee8) so defeat bonus levels up Lv1 -> Lv2+
    put(0xadfee8, 50000)

    # All 3 players lose all 3 lives -> Game Over!
    for p in ps:
     for _ in range(3):
      call(0x4495d0, p)
      assert wait_ticks(650) == 1
    assert read(0xb07950)[0] == 1 and read(0xadeafc)[0] == 2
    res = wait_ticks(300, key=16)
    assert res == 6 and read(0x4a63e0)[0] == 2, (res, read(0x4a63e0)[0])

    # Enter tavern mode WITHOUT calling end_party first (matching our fix in ex3host.py!)
    reset_party_lives()
    put(0xbc91a4, 4); call(0x437380, 1); call(0x43bec0, 0); put(0xbc91a0, 4)
    assert call(0x409020) == 1 and call(0x4090f0, 0) == 1
    call(0x409270)
    shown_hub = -1
    shown_menu = -1
    for step in range(3000):
     key = 16 if step % 30 == 15 else 0
     put(gate + 0x8014, key); put(gate + 0x8050, key)
     for slot in (1, 2):
      put(gate + 0x8050 + 4 * slot, 0); put(gate + 0x8014 + 16 * slot, 0)
     lobby = (frame(key & 0x3f) if shown_hub == 4 else call(0x40b490)) & 255
     sound = read(0x251fd38)[0]
     if sound:
      for ch in (0x14, 0x15): call(0x466ab0, sound + ch * 0x20)
     call(0x40f860)
     hub = read(0x4a5974)[0]
     menu = read(0x4a6468)[0]
     if hub != shown_hub or menu != shown_menu:
      print("tavern step", step, "hub", hub, "menu", menu)
      shown_hub = hub
      shown_menu = menu
      if hub == 4:
       profiles.checkpoint(globals())
       room.phase = "Tavern"
       break
    assert shown_hub == 4, f"Tavern did not reach hub 4 (got {shown_hub}, menu={shown_menu})"

    after_lv = [read(call(0x4562e0, i) + 0x18)[0] for i in range(3)]
    after_jlv = [read(call(0x4562e0, i) + 0x1c)[0] for i in range(3)]
    after_xp = [read(call(0x4562e0, i) + 0x508)[0] for i in range(3)]
    after_jxp = [read(call(0x4562e0, i) + 0x50c)[0] for i in range(3)]
    after_pts = [read(call(0x4562e0, i) + 0x38)[0] for i in range(3)]
    after_sp = [read(call(0x4562e0, i) + 0x504)[0] for i in range(3)]
    print("after defeat tavern lv/jlv/pts/sp/xp/jxp:", after_lv, after_jlv, after_pts, after_sp, after_xp, after_jxp)
    for i in range(3):
     assert after_xp[i] > before_xp[i], (i, before_xp, after_xp)
     assert after_jxp[i] > before_jxp[i], (i, before_jxp, after_jxp)
     assert after_lv[i] > before_lv[i], (i, before_lv, after_lv)
     assert after_jlv[i] > before_jlv[i], (i, before_jlv, after_jlv)
     assert after_pts[i] > before_pts[i] and after_sp[i] > before_sp[i], (i, before_pts, after_pts, before_sp, after_sp)

    # Verify saved guest files on disk ALSO have the leveled-up level/XP/points!
    for slot in (1, 2):
     choice = room.seats[slot - 1].choice
     saved = profiles.load(globals(), choice.path(profiles.root), choice)
     lv = struct.unpack_from("<I", saved, 0x18)[0]
     jlv = struct.unpack_from("<I", saved, 0x1c)[0]
     xp = struct.unpack_from("<I", saved, 0x508)[0]
     jxp = struct.unpack_from("<I", saved, 0x50c)[0]
     pts = struct.unpack_from("<I", saved, 0x38)[0]
     sp_u = struct.unpack_from("<I", saved, 0x504)[0]
     assert (lv, jlv, xp, jxp, pts, sp_u) == (after_lv[slot], after_jlv[slot], after_xp[slot], after_jxp[slot], after_pts[slot], after_sp[slot]), (slot, lv, jlv, xp, jxp, pts, sp_u)

    # Verify online Check Status in Tavern sees the new points and saving a respec survives end_party!
    seat = room.seats[0]
    info, _ = profiles.builds.apply(globals(), seat, seat.session, None, [])
    assert info["points"] == after_pts[1] and info["skills"] == after_sp[1], info
    rev = info["revision"]
    # Spend 1 status point (UP), advance to skills (Z), confirm (Z), save (Z)
    res_b, _ = profiles.builds.apply(globals(), seat, seat.session, rev, [4, 16, 16, 16])
    assert res_b["action"] == "save", res_b

    # Verify host selecting Deploy (Z) in hub 4 with 3 players loaded cleanly exits tavern to Stage Map (lobby==2)!
    left = False
    for step in range(600):
     key = 16 if step % 30 == 15 else 0
     put(gate + 0x8014, key); put(gate + 0x8050, key)
     for slot in (1, 2):
      put(gate + 0x8050 + 4 * slot, 0); put(gate + 0x8014 + 16 * slot, 0)
     lobby = (frame(key & 0x3f) if shown_hub == 4 else call(0x40b490)) & 255
     sound = read(0x251fd38)[0]
     if sound:
      for ch in (0x14, 0x15): call(0x466ab0, sound + ch * 0x20)
     call(0x40f860)
     shown_hub = read(0x4a5974)[0]
     if lobby == 2:
      left = True
      break
    assert left, f"Tavern did not return to stage map with 3 players loaded (lobby={lobby}, hub={shown_hub})"

    # Now simulate end_party checkpointing — it must NOT revert the tavern respec!
    profiles.checkpoint(globals())
    end_party(party)
    profiles.end(guest_jobs)
    reloaded = profiles.load(globals(), seat.choice.path(profiles.root), seat.choice)
    assert struct.unpack_from("<I", reloaded, 0x38)[0] < after_pts[1], "Tavern respec was clobbered!"
    print("PASS: post-death tavern leveled up ALL 3 players, saved online guests, preserved Tavern respec, and cleanly returned to Stage Map")
   finally:
    profiles.temp.cleanup()
   raise SystemExit(0)
'''
else:
    payload = r'''   ps = read(0xadff5c, 3)
   p0, p1 = ps[0], ps[1]
   assert p0 and p1 and not ps[2], ps
   assert life_state["active"] is True and life_state["respawns"] == [2, 2, 0]

   # Eliminate P1 (3 deaths), then let P2 clear all 3 areas + Stage 1 Boss!
   result = 1
   for n in range(36000):
    if n in (260, 750, 1250):
     call(0x4495d0, p0)
    if n == 1800:
     assert life_state["eliminated"] == [True, False, False], life_state
     assert (read(p0 + 0x60)[0] & 255) == 0xdd
     assert read(0xb07950)[0] == 0
    if n >= 1800:
     pads[0] = 1
     if n % 90 == 0:
      enemy = read(0x22e84ec + 0x974)[0]; seen_e = set()
      while enemy and enemy not in seen_e and len(seen_e) < 200:
       seen_e.add(enemy); nxt = read(enemy + 4)[0]
       st = read(enemy + 0x814)[0]
       if st and read(st + 0x18)[0] > 0:
        call(0x4495d0, enemy)
       enemy = nxt
     key = 16 if n % 60 == 0 else 0
    else:
     pads[0] = 0; key = 0
    result = update_battle(key)
    if n in (2400, 8400, 16000):
     battle_frame(1)
    if result != 1:
     break
   assert result == 6 and read(0x4a63e0)[0] == 1, (result, read(0x4a63e0)[0])
   print("PASS: P2 solo-cleared Stage 1 (all 3 areas + boss) after P1 lost all 3 lives")
   raise SystemExit(0)
'''

shift = len(indent) - 3
if shift:
    payload = "\n".join(((" " * shift + line) if line else line) for line in payload.split("\n"))
s = s[:a] + payload + s[b:]
exec(compile(s, __file__, "exec"))
