"""Verify all opening title menu items: Utility, View Ranking, Exit, and Arena Mode."""
import os, sys
import flowtest
from flowtest import Z, X, DOWN, UP, RIGHT, LEFT

mode = os.getenv("EX3_TITLE_TEST_MODE", "utility_ranking_exit")
flowtest.profile()

if mode == "utility_ranking_exit":
    prof = flowtest.profile()
    # Copy one existing user save (read-only) into isolated test profile if present so Character Stats & Point Ranking are populated
    real_chars = flowtest.work / 'characters'
    if real_chars.is_dir():
        for src_sv4 in sorted(real_chars.glob('class-*.sv4'))[:2]:
            if src_sv4.stat().st_size == 0x66c:
                (prof / src_sv4.name).write_bytes(src_sv4.read_bytes())
    # Title menu order: 0=Normal, 1=Arena, 2=Utility, 3=View Ranking, 4=Online Mode, 5=Exit
    scripts = {
        b'EX3   |': [
            # Visit 1: Down, Down -> Utility -> Z (submenu fades in ~45f) -> Z (item 0)
            {15: DOWN, 30: DOWN, 45: Z, 120: Z},
            # Visit 2: Cursor stays on Utility -> Down -> View Ranking -> Z
            {25: DOWN, 45: Z},
            # Visit 3: Cursor stays on View Ranking -> Down -> Online Mode -> Z (opens Multiplayer overlay)
            {25: DOWN, 45: Z},
            # Visit 4: Back from Multiplayer (cursor still on Online Mode) -> Down -> Exit -> Z
            {25: DOWN, 45: Z},
        ],
        b'Multiplayer': [
            # Back to Title screen with X
            {30: X},
        ],
        b'Utility': [
            # Wait for ReadMail fade-in, advance text with Z, then X to return to Title
            {110: Z, 170: Z, 230: X},
        ],
        b'View Ranking': [
            # Open Character Stats (Z), browse, X back to Ranking Menu, then Down -> Title Screen -> Z (or X)
            {90: Z, 160: RIGHT, 210: X, 270: DOWN, 290: DOWN, 310: DOWN, 330: DOWN, 350: Z, 420: X},
        ],
    }
    log, w = flowtest.run(scripts, {}, prefix='title-menu', shot_frames=(90, 150), watchdog=1200)
    assert 'Title menu Utility selected ' in log, log[-1500:]
    assert 'Title menu View Ranking selected' in log, log[-1500:]
    assert 'Title menu Online Mode selected' in log, log[-1500:]
    assert 'Title menu Exit selected' in log, log[-1500:]
    assert w.visits.get(b'Utility', 0) == 1, w.visits
    assert w.visits.get(b'View Ranking', 0) == 1, w.visits
    assert w.visits.get(b'Multiplayer', 0) == 1, w.visits
    assert w.visits.get(b'EX3   |', 0) == 4, w.visits
    # Ensure rendered screenshots are non-blank
    for name, raw in w.shots.items():
        nonzero = sum(1 for b in raw[::16] if b)
        print('shot', name, 'nonzero samples:', nonzero)
        assert nonzero > 500, (name, nonzero)
    print('PASS: Title menu Utility, View Ranking, and Exit verified')
elif mode == "arena":
    # Title menu: Down -> Arena Mode -> Z -> create character -> Lobby (lobby==6) -> Arena list -> Battle -> Return -> X (title 73)
    def finish_arena(self, n, call, read, decoded):
        if n == 260:
            # Simulate returning to Arena Stage List (result 10 -> mode 7)
            call(0x43c120, 0)
            call(0x401060, 2)
            call(0x4017d0, 2)
            return False
        return False

    scripts = {
        b'EX3   |': [{20: DOWN, 40: Z}],
        b'Party setup': [{40: Z}],
        b'Status tree': [{30: Z}],
        b'Skill tree': [{30: Z}],
        b'Confirm': [{30: Z}],
        b'Lobby': [{35: Z, 90: Z}],
        b'Arena': [
            # Visit 1: Down once, then Z to launch Arena stage 1
            {90: DOWN, 130: Z},
            # Visit 2: X to return to Title (exit 73)
            {90: X},
        ],
    }
    # In battle, Esc -> Pause banner -> Z opens pause menu (option 0 = Return to Stage Select) -> Z -> Left (Yes) -> Z -> result 10!
    def arena_battle_keys(n):
        if n == 240: return 0x10000  # Esc -> Pause
        if n == 265: return Z        # Z -> open pause menu options (option 0 = Stage Select)
        if n == 290: return Z        # Z -> confirm / Yes-No dialog
        if n == 315: return LEFT     # Left -> Yes
        if n == 340: return Z        # Z -> confirm Yes -> exits battle with result 10 -> Arena Stage List visit 2!
        return 0 if n < 600 else -1

    returned_title = False
    arena_visits = 0
    try:
        log, w = flowtest.run(scripts, {b'Name entry': [b'ARENA\r']}, arena_battle_keys,
                              prefix='title-arena', shot_frames=(80, 120), watchdog=1200)
    except SystemExit as e:
        assert e.code == 73, f"Expected exit 73 (return to title), got {e.code}"
        returned_title = True
    assert returned_title, "Arena Mode did not return to Title (exit 73) on X"
    assert (flowtest.shots / 'title-arena-arena2.png').is_file(), "Arena Mode did not return to Arena Stage List (visit 2) after battle!"
    print('PASS: Arena Mode full loop (Title -> Character -> Lobby -> Arena List -> Battle -> Arena List -> Title) verified')
else:
    raise SystemExit(f"Unknown mode: {mode}")
