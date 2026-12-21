# RBO EX3 (`RBO_Ex3.exe`) Memory & Pointer Map

Quick lookup of verified virtual addresses, struct layouts, globals, and key native functions used by [ex3host.py](ex3host.py), [online/host.py](../../online/host.py), and `ex3ui/`.

> **Note on `ex3_native` vs. Unicorn:** Mid-function `UC_HOOK_CODE` hooks do **not** fire inside precompiled native C code (`ex3_native.dylib` / `ex3_native.dll`). Prefer modifying RAM globals (e.g., `0x49d17c`, `0x256b940`) or skipping whole render passes in `draw_returns_modern` so behavior is identical on both backends.

---

## 1. Battle Party & Actor Structs

### Active Battle Party Pointers
| Address | Type | Description |
|---|---|---|
| `0xadff5c` | `u32[3]` | Active player actor pointers (`P1`, `P2`, `P3`; `0` = empty slot). Returned by `0x435c00(slot)`. |
| `0x22e84ec + i*0x974` | `u32` (`i=0..5`) | Linked-list heads for battle entity pools (`i=1` at `0x22e84ec+0x974` is enemies; `next` at `entity+0x04`). |

### Actor Struct (`p = read(0xadff5c + 4*slot)[0]`)
| Offset | Type | Description |
|---|---|---|
| `+0x04` | `u32` | Next entity pointer in pool linked list |
| `+0x28` | `u32` | Actor flags / team mask |
| `+0x34` (`+52`) | `u32` | Actor / enemy type ID |
| `+0x60` (`+96`) | `u32` | Action / state ID |
| `+0x98` (`+152`) | `i32` | World X position |
| `+0x9c` | `i32` | World Y position |
| `+0xa4` | `i32` | World Z / height |
| `+0x3f4` | `u32` | Facing / movement state |
| `+0x4c8` | `u32` | Invulnerability / hit-state field |
| `+0x540` | `u16` | Queued next action ID (`0x447240(actor)` commits immediately to `+0x60`) |
| `+0x542` | `u16` | Queued action variant (`0xffff` = default) |
| `+0x544` | `u8` | Queued facing left (`0` = right, `1` = left) |
| `+0x54c` | `u32` | Guard / action timer |
| **`+0x814`** | `ptr` | **Combat HP/SP struct (`st`)** — live HP, MaxHP, SP, MaxSP |
| **`+0x818`** | `ptr` | **RPG / Character status struct (`rpg`)** — live Level, EXP, job, base & effective stats |
| `+0x81c` | `ptr` | Derived combat parameters sub-struct |
| `+0x820` | `ptr` | Live skill levels sub-struct (`+0x08` copied from `rec+0x54` by `0x4564c0`) |
| `+0x824` | `ptr` | Live `DAMAGE AVE.` (`DMG/s`) tracker node (pass to `0x472310(node, dmg)`) |
| `+0x848` | `u32` | Respawn / death state field |
| `+0x854`, `+0x858` | `u32` | Player control / death flags |
| **`+0x958`** | `ptr` | **Active buffs / debuffs linked list head** |

### Combat HP/SP Struct (`st = read(p + 0x814)[0]`)
| Offset | Type | Description |
|---|---|---|
| `+0x04` | `u32` | **NOT level** (stays `1` for players — do not use for LV!) |
| `+0x10`, `+0x14` | `i32` | Derived base HP/SP scaling (`0x455f90`, `0x456050`) |
| **`+0x18`** (`+24`) | `i32` | **Current HP** |
| **`+0x1c`** | `i32` | **Max HP** |
| **`+0x20`** | `i32` | **Current SP** |
| **`+0x24`** | `i32` | **Max SP** |
| `+0x28`, `+0x2c` | `i32` | Guard / stagger gauge current & max (`1000`) |
| `+0x54` | `u32` | Alive / zero-HP flag (`== 0` when dead) |

### RPG / Character Status Struct (`rpg = read(p + 0x818)[0]`)
Initialized from the persistent character record by `FUN_0044a1b0(actor, rec)` and read directly by EX3's native Battle HUD (`0x4707bf` / `0x470afe`).

| Offset | Type | Description |
|---|---|---|
| **`+0x08`** | `u32` | **Live Battle Level** (updates on mid-stage level-up!) |
| `+0x0c` | `u32` | **Live EXP** |
| `+0x10` | `u32` | Job / class ID (`0..1` Novice, `2..13` standard classes) |
| `+0x14` | `u32` | Current stage kill/score counter |
| `+0x18` | `u32` | Combo / hit counter |
| `+0x1c` | `u32` | EXP needed for next level (`FUN_00456200(lv)`) |
| `+0x3c` | `u32[6]` | Base stats (`STR, AGI, VIT, INT, DEX, LUK`, copied via `0x456450`) |
| `+0x54` | `u32[...]` | Effective/buffed stat block passed to damage formulas (`FUN_0042d690`) |

### Active Buff / Debuff Node (`cur = read(p + 0x958)[0]`)
| Offset | Type | Description |
|---|---|---|
| `+0x00` | `ptr` | Next buff node (`0` = end) |
| `+0x04` | `u32` | Buff category / kind |
| `+0x08` | `u32` | Buff / skill ID (`bid`, mapped in `ex3ui.hud.BUFF_INFO`; `58` = AGI Up/Down) |
| `+0x0c` | `u32` | Remaining duration in ticks (`60 ticks = 1 second`) |
| `+0x20` | `i32` | Stat delta (for `bid == 58`, `< 0` means `AGI-` debuff) |

---

## 2. Persistent Character Roster & Save Records

| Address / Call | Description |
|---|---|
| `call(0x456790, slot)` | Returns roster index (`0..29`) assigned to party slot `slot` (`0..2`) |
| `call(0x456780, slot, ridx)` | Assigns roster index `ridx` (`0xffffffff` = clear) to party slot `slot` |
| `call(0x4567c0)` | Returns active party player count |
| `call(0x4562e0, ridx)` | Returns pointer `rec` to persistent character record (`0x660` bytes) |
| `call(0x456a90, ridx, buf)` / `call(0x456b00, ridx, buf)` | Read / write raw `0x660`-byte character record (`ridx = 29` used as scratch slot) |
| `call(0x456710, mode, stage)` / `call(0x456750, mode, stage)` | Check / mark stage clear flag |
| `call(0x456210, buf)` | Serialize / deserialize save buffer |

### Persistent Character Record (`rec = call(0x4562e0, ridx)`, size `0x660`)
| Offset | Type | Description |
|---|---|---|
| `+0x00` | `u32` | Job / class ID (`2..13` standard, `0..1` Novice) |
| `+0x04` | `char[16]` | Character name (CP932, null-terminated) |
| `+0x18` | `u32` | Saved Level |
| `+0x1c` | `u32` | Saved EXP |
| `+0x20` | `u32[6]` | Allocated stats (`STR, AGI, VIT, INT, DEX, LUK`) |
| `+0x54` | `u32[]` | Skill levels indexed by `sid` (`rec + 0x54 + 4*sid`) |

---

## 3. Battle HUD, `DAMAGE AVE.` (DMG/s), Skill Bubbles & Pause

### HUD Visibility & Layout Globals
| Address | Type | Description |
|---|---|---|
| `0x2569798` | `u32` | HUD master fade alpha (`0..255`) |
| `0x256b924` | `u32` | Battle HUD layer alpha (`0..255`; combined `alpha = (a*b)//255`) |
| `0x256979c` | `i32` | HUD vertical slide offset (`hud_y`) |
| `0xadeafc`, `0xadff7c` | `u32` | Cutscene / boss-hide HUD suppression flags (nonzero = hide HUD) |
| `0x256b654` | `u32` | System HUD texture handle (`sys_tex`) |
| `0x49d178`, `0x49d180`, `0x49d188` | `i32` | Native party card X positions (`P1, P2, P3`) |
| **`0x49d17c`, `0x49d184`, `0x49d18c`** | `i32` | **Native party card Y positions** (`16` in Original; set to `-2000` in Modern mode to hide native cards off-screen cleanly in both `ex3_native` and Unicorn) |
| `0x49f570 + g*40` | `f32[4]` | System HUD glyph UV rects (`u0, v0, du, dv`) |
| `0x2563c18` | `u32` | Battle banner / boss-intro / pause-block active flag |
| `0xadea14` / `0xadea64` | `u32` | Native FPS HUD counters (`slot 0` = target FPS in parens, `slot 1` = live render FPS; call `0x437410(slot)` to format digits at `0xadea18/0xadea24 + slot*0x50` read by `0x4374c0` / `0x470090`) |

### `DAMAGE AVE.` (`DMG/s`) Linked List (`0x256b940`)
Updated by `0x472200`, rendered in Original mode by `0x4723d0`. In Modern mode, `submit_passes()` temporarily zeroes `0x256b940` around `u.emu_start` and draws the 2× HD frosted pill via `draw_modern_dps_hud()`.

| Offset | Type | Description |
|---|---|---|
| `+0x00` | `ptr` | Next `DAMAGE AVE.` node (`0` = end) |
| **`+0x18`** | `u32` | **Exact integer `DMG/s` value** |
| `+0x1c` | `i32` | Screen X (`<160` → P1, `<380` → P2, else P3) |
| `+0x20` | `i32` | Screen Y (`card_y + 36`; `52` in Original, `-1964` if spawned in Modern) |
| `+0x28..0x38` | `i32[5]` | 5 pre-split decimal digits (`-1` = leading blank) |
| **`+0x44`** | `u32` | **Fade alpha (`0..255`; `0` = hidden)** |

### Per-Player Gemstone Counters (`0x2563d38`, stride `0x60`, 3 slots)
Initialized by `FUN_00472790`, updated by `FUN_00472830`, rendered in Original mode by `FUN_00472930` (hidden in Modern via `0x49d17c/84/8c = -2000` and replaced by `draw_modern_gem_hud()`).

| Offset | Type | Description |
|---|---|---|
| `+0x00` | `u32` | State (`6` = inactive, `7..10` = active) |
| **`+0x04`** | `u32` | **Icon ID (`0x13` = Blue Gemstone, `0x14` = Red Gemstone)** |
| `+0x08` | `ptr` | Pointer to live integer counter in actor struct |
| `+0x0c` | `i32` | Cached integer count |
| `+0x34` | `u32` | Fade alpha (`0..255`) |
| `+0x4c` | `u32` | Flash alpha (`0..255`) |

### Boss Warning Banner & BGM Stop
| Address | Type | Description |
|---|---|---|
| `0x256b798` | `u32` | Boss `WARNING!!` animation active flag (`FUN_0046de10` triggers, `FUN_0046de30` updates, `FUN_0046dea0` draws) |
| `0x43b6e0` | fn | `FUN_0043b6e0(slot, str_ptr)` — displays boss subtitle (`BOSS MONSTER "..."`) |
| `0x466750` | fn | `FUN_00466750(bank)` — stops BGM bank `bank` (`< 0` stops all banks) |

### Floating Skill Shout & NPC Dialogue Bubbles (`0x22e830c`, `0x22e83ac`)
| Offset | Type | Description |
|---|---|---|
| `+0x00` | `ptr` | Next bubble node |
| `+0x1c` | `u32` | Texture handle |
| `+0x2c` | `u32` | Line count / bubble flags |
| `+0x3c`, `+0x40` | `i32` | Static bubble center/offset X, Y |
| `+0x44`, `+0x48` | `i32` | Bubble width, height |
| `+0x70` | `u32` | Animated positioning flag (when `!= 0`, `0x450a31` reads `+0x78/+0x7c` instead of `+0x3c/+0x40`) |
| `+0x78`, `+0x7c` | `i32` | Animated bubble center/offset X, Y |

### Battle Pause Menu
| Address | Type | Description |
|---|---|---|
| `0xbc7af8` | `u32` | Pause state (`0` = unpaused, `!= 0` = paused) |
| `0xbc7b08` | `u32` | Pause menu cursor index (`0` Continue, `1` Move List / Status, `2` Return to Tavern, `3` Return to Title) |

### Battle Render Passes (`draw_functions`)
Executed sequentially in `submit_passes()`:
- `0x43c5f0`, `0x439450`, `0x473cb0`, `0x473890`, `0x473f20`, **`0x474d40`** *(skipped in Modern)*, `0x45f0a0`, `0x43c600`, **`0x470090`** *(skipped in Modern)*, `0x444860`, **`0x470730`** *(native party cards + top strip + `0x4723d0` DPS)*, `0x46bd80`, `0x475c90`, `0x43c5c0`, `0x43c5e0`, `0x433ea0`, `0x433ec0`.

---

## 4. Stage, Camera, Fade & Co-op Lives Hooks

| Address | Type | Description |
|---|---|---|
| `0xb07948` | `u32` | Selected stage ID (`0..28`) |
| `0xb07950` | `u32` | Stage / boss state flag |
| `0xb07958` | `u32` | Map names loaded flag (`0x435ae0`) |
| `0xbc7dfc` | `u32` | Currently loaded battle stage cursor |
| `call(0x433fb0)` | `fn` | Current game mode (`0` Normal, `1` Arena, etc.) |
| `0x48fb10` | `u32[3]` | Active camera coords |
| `0xa2ed64` | `u32[3]` | Saved / viewport camera coords |
| `0xadeb50`, `0xadeb58` | `i32` | Battle screen camera X bounds (`min_x`, `max_x`) |
| `0x255fa28` | `u32` | Screen fade active flag |
| `0x255fa40..0x255fa4c` | `u32[4]` | Screen fade color (`R`, `G`, `B`, `Alpha`) |
| `0xadff78`, `0xadfea4` | `u32` | Shared party remaining lives counters |
| `0xade9c0` | `u32` | Count of currently dying players |
| `0x24b1d58 + 4*i` | `u32` | Per-player active/present flags |
| `0x44cd40`, `0x436c40`, `0x4468a0`, `0x444530`, `0x425410`, `0x437fa6`, `0x47181e` | `fn` | Hooked addresses for co-op per-player lives, respawn, eliminated corpse suppression, and camera bounds |
| `0x4495d0(enemy)` | `fn` | Script helper that zeroes enemy HP and triggers death |
| `0x447240(actor)` | `fn` | Commits queued action (`+0x540`, `+0x542`, `+0x544`) immediately, starting EX3's full native multi-frame animation |
| `0x443d50(target, mode, dmg, crit, delay, -1, ox, oy)` | `fn` | Spawns EX3's native bouncing RO damage numbers (`mode=4`, `crit=0` white / `crit=1` golden crit burst star; mask signed args `& 0xffffffff`) |
| `0x443ba0(2, 0x3c, 0x46, 0, x, y, 8)` | `fn` | Spawns EX3's native impact/hit-spark burst at world `(x, y)` (mask signed coords `& 0xffffffff`) |
| `0x472310(dps_node, dmg)` | `fn` | Records dealt damage into EX3's live `DAMAGE AVE.` (`DMG/s`) tracker (`dps_node = [actor + 0x824]`) |

---

## 5. Title, Tavern / Lobby, Character Creation & Stage Select

### Title Screen
| Address | Type | Description |
|---|---|---|
| `0x256bc58`, `0x256bc6c` | `ptr` | Title screen state struct |
| `0x256bca0`, `0x256bd14` | `u32`, `u32[6]` | Title menu item count & item IDs (`0, 8, 9, 7, 1, 2`) |
| `0x256bcdc` | `u32` | Title menu cursor index |
| `0x256bd30` | `u32` | Title transition / overlay state (`3` triggers `0x472e30`) |
| `0x256bcb8` | `u32` | Title draw-active flag (`0x478070`) |
| `0x251281c` | `u32` | Utility submenu selection |

### Tavern & Lobby (`0x4a5974` mode machine)
| Address | Type | Description |
|---|---|---|
| `0x4a5974` | `u32` | Lobby mode (`2` Character Creation, `3` Intro / Check Status, `4` Tavern Hub) |
| `0x4a2918` | `u32` | Character creation active sub-flag |
| `0x4a2920 + 0x1018*i` | `struct[3]` | Per-player lobby / creation UI structs (`player`; `+0x44` step, `+0x14c` name buffer, `+0x160` name/stats, `+0x194` stats, `+0x1b0` selected skill ID, `+0x1c0`/`+0x670` skill arrays, `+0x100c` state) |
| `0x4a2964` | `u32` | P1 creation step (`5, 6, 7` = class/preview steps) |
| `0x4a5e78` | `u32` | Lobby confirm / sub-state |
| `0x4a63e0` | `u32` | Battle finish reason (`1` = stage cleared) |
| `0x4a63e8`, `0x4a63ec` | `u32` | Tavern sub-screen state (`4, 6` = Tavern Hub menu open) |
| `0x4a6440` | `u32` | Tavern Hub menu item count (`<= 6`) |
| `0x4a6424 + 4*i` | `u32` | Tavern Hub menu action IDs |
| `0x4a6444` | `u32` | Tavern Hub menu cursor index |
| `0x4a64d0`, `0x4a64d4`, `0x4a64ec` | `u32` | Tavern asset / dialogue init flags |
| `0x25109c8` | `u32` | Selected class preview ID (`0..13`) |
| `0x2512614` | `u32[100]` | Skill tree / creation draft table |

### Stage Select Map
| Address | Type | Description |
|---|---|---|
| `0x2553b80` | `u32` | Stage select ready/open flag |
| `0x2553b88` | `u32` | Highest stage index |
| `0x2553c20` | `u32` | Selected stage cursor (`0..28`) |
| `0x2553c24` | `u32` | Highlighted stage ID |
| `0x2553c2c` | `u32` | Stage select fade alpha (`0xff` = fully open) |
| `0x49ceac + i*8` | `u32` | Stage unlock bitmask (`& 4` = stage open) |

---

## 6. Input, Graphics Queue, Audio & Initialization

### Input Buffers (Wired to `gate` Scratch Memory)
| Address | Type | Description |
|---|---|---|
| `0xbc80bc` | `ptr` | Pointer to 3-player pad pointer table (`gate+0x8000` → `gate+0x8010/8020/8030`) |
| `0xbc80c4` | `ptr, u32` | Menu/global pad pointer (`gate+0x8050`) and player count (`3`) |
| `0x251fd38` | `ptr` | Keyboard state buffer (`gate+0x9000`) |

### Graphics & Draw Queue
| Address | Type | Description |
|---|---|---|
| `0xa2ef28` | `ptr` | Direct3D device pointer |
| `0xa33ab4`, `0xa33ab8` | `ptr` | Frontbuffer / backbuffer surface handles |
| `0x4a6500` | `struct[]` | Render state commands (36 B each; count at `0x80473c`) |
| `0x4b7e40`, `0x4b7e44`, `0x4b7e48` | `u32` | Quad2 count, tri count, quad count (note `>9900` suppresses extra HUD emits) |
| `0x4b7e50` | `struct[]` | Triangle buffer (100 B each) |
| `0x4b91d8..0x4d7e08` | `struct[]` | Quad2 buffer (252 B each) |
| `0x7662c8` | `u32` | Toggle command count |
| `0x7662d0..0x766ed0` | `u32[256*3]` | Layer `0..255` sprite/quad linked-list heads (`0x19` = HUD layer, prepended by `0x40fa90`) |
| `0x766ec4` | `u32` | Overlay/menu layer active flag |
| `0x803dc0` | `struct[]` | Toggle buffer (24 B each) |
| `0x40faf0` / `0x40fa90(layer, node)` | `fn` | Allocate / prepend a quad node onto render layer `layer` (`node+0x80` = 4 vertices, `node+0x100` = texture handle) |

### Audio & BGM
| Address | Description |
|---|---|
| `0x4665a0..0x467130` | Intercepted DirectSound / BGM / SFX functions (`0x4665a0`, `0x466670`, `0x466820`, `0x4668a0`, `0x466900`, `0x466940`, `0x466be0`, `0x466c10`, `0x466c40`, `0x467030`) |
| `0xbc91a0`, `0xbc91a4` | Audio / BGM volume levels (`0..8`) |
| `0xb29688`, `0xadfd84` | Loaded asset / BGM path buffer (`260` bytes) |

### Core Update / Loader Entrypoints
| Address | Description |
|---|---|
| `0x43c170` | Battle simulation tick (120 Hz internal clock) |
| `0x40b380` / `0x40b450` / `0x40b490` | Lobby / Tavern / Character Creation frame update |
| `0x467130` | Audio mixer update |
| `0x43bd00` / `0x46c1c0` / `0x43be20` / `0x43bea0` / `0x43bec0` | Battle stage load / init / teardown |
| `0x43a6d0` (`0xbc7be8`), `0x444e10` (`0xbd349c`), `0x43acf0` (`0x2553b14`), `0x455770` (`0x25109c0`), `0x4624b0` (`0x251fcc4`) | One-time table loaders (fonts, actors, characters, skills, input) |
