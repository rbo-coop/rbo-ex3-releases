# RBO EX3 Live on this Mac

Open **RBO EX3 Live.app** where it is. The first launch may take about 30 seconds. Keep the project together. The launcher needs the adjacent game bundle, Native Source, the imports report, work folder and Homebrew Python.

Quit fully (Command-Q) and reopen the app after this update so the new party setup, status tree, skill tree and S/D/F hotkeys load. A running game keeps its previous code mapped.

**Online guests** can click **Check Status** in the browser during the lobby, tavern or stage map. Use Left and Right to select a stat or skill, Up to spend points and Down to refund. V opens the move list. Z advances through Skills, Review and Save build. Use X to go back or discard from Status. The host waits at the map until everyone finishes. Unsaved drafts expire after two minutes of inactivity. Rejoin with the same browser profile, class and slot to continue.


## Display

Use the number row outside name entry. Each launch starts in HD. The window preserves the original 4∶3 aspect ratio when resized.

| Key | Display mode |
| --- | --- |
| 5 | HD. Battle geometry renders at 1280 × 960 with Metal filtering at the display resolution. |
| 4 | Performance. Battle geometry renders at 640 × 480 with the same Metal filter. |
| 1 | Original. 640 × 480 with nearest-neighbor scaling. |

Menus and transition captures retain the original 640 × 480 layout. The source art stays intact. See the [resolution comparison](HD%20comparison.html) for a matching battle frame. The separate pre-HD backup in EX3 Pre-HD.o7NyKo uses its own save directory.

## Start or resume

1. Press Z or Return for Normal Mode. **Party setup** opens over the moving tavern. The top shows the focused player's portrait, class and the chosen save. Below are three rows, P1, P2 and P3, each with a CLASS field and three save cards (SAVE 1–3). Up and Down move between fields. On a CLASS field, Left and Right change the class (for example Swordman M, Swordman F); on P2 or P3, "Not playing" leaves that player out. On the save cards, Left and Right choose the save: a card shows the name, level and stats of a saved character, or "Empty · + New character". A save another player already uses says so and is skipped. Z starts. X removes P2 or P3.
2. A saved character goes straight to the lobby. A new one runs the creation steps shown at the top right: **1 Name ► 2 Status ► 3 Skills ► 4 Confirm**. Type a name of up to 7 letters or digits and press Return. Delete on an empty name goes back to party setup. Tab switches to the original letter grid.
3. **Status tree.** Left and Right select a stat. Hold Up or Down to raise or lower it. The rows mark move requirements from 5 through 60 as well as the original chain milestones. Each row shows the point cost at that value. Combined Moves lists multi-stat requirements separately. The move guide sorts by prerequisite count, then total required levels. Green marks indicate that the selected stats and skills meet the listed conditions. Press **V** on either tree to see the full move list, commands, level bonuses, class HP and SP rates and resource tips. Press **V** or **X** to return without spending points. Commands assume you face right.
4. **Skill tree.** Every skill the class can learn is a node with an icon, its name and level. Lines show the requirements (for example "Lv3" of the skill before it). Left and Right move through the nodes; Up spends a skill point and Down takes it back. The panel shows the full name, the game's own name plate, ACTIVE, PASSIVE or FOLLOW-UP, the command to perform it, a description and the requirements. With an active skill learned, press S, D or F to bind it to that key; press the same key again to clear it. Bindings show on the node and in the HOTKEYS bar and are saved with that save slot. X goes back to the status tree; Z opens Confirm, and Z there creates the character.
5. Choose **Check Status** to edit the active character. Left and Right select a stat or skill. Up spends points and Down refunds them. Lowering a prerequisite refunds dependent skills and clears their hotkeys. Press Z to advance through Status, Skills and Save. Confirm with Z to keep the build. X goes back, or discards the draft on Status. Esc discards from the editor. V opens the move guide. Choose Deploy to play.
6. On the map, Left and Right move only between stages this character has opened. A new character can enter Stage 1, EX1, EX3, and EX6. Clear one and the next stage on that route opens. After the fade, press Z or Return. X keeps the map open. Loading can briefly freeze the window.
7. In battle, move with arrows. Z is light attack and X is strong attack. Hold C to guard and use V for the class special (chant, dodge or arrow crafting). S, D and F perform the bound skill: the key plays that skill's command for you, mirrored when you face left. Magician and Acolyte spells chant first, so the key takes a moment. Esc toggles the pause menu. While paused, press V for Move List. The host can switch party members with Left and Right. X, V or Esc returns to the pause menu. Up and Down select, Z confirms and X steps back. Return to Title restarts the window and can take a few seconds. M toggles sound and Command-Q quits. In solo play, K defeats all living enemies in this part.

**Guard timing.** During a basic attack, hold C to guard as soon as EX3 allows. If you release C near the end of the swing, the game remembers it for up to 133 ms. A new action cancels the queued guard. Early taps expire, and guard does not cut an attack short. In co-op, Player 2 guards with Y and Player 3 with keypad /.

After a clear, the tavern opens on its own. Choose Deploy there to return to the map. The next stage on that route is then selectable. A loss stays on the original result or ranking screen, and a story finish stays on the arena list, ending pictures, or ending scroll, until that screen continues, retries, or returns to the title.

## Local co-op

Party setup shows Player 1, Player 2, and Player 3 at the same time on the tavern. To add a player, move to their CLASS field and press Left or Right. Player 3 can join once Player 2 has. Each player picks one of three saves for their class; two players can share a class but not a save. Only Player 1 spends status points and opens the skill tree. A new guest types a name of up to 7 letters or digits and presses Return. The window title on the map shows those names. Only Player 1 controls menus and the stage list. If nobody else joined, 2 and 3 on the map still cycle a copy of the leader or another saved class. K moves Player 2 down.

| Player | Up, left, down, right | Light, strong | Other buttons |
| --- | --- | --- | --- |
| 2 | I J K L | U O | Y P H ; B N |
| 3 (numeric keypad) | 8 4 5 6 | 7 9 | / * 0 decimal + - |

The first two macOS extended gamepads are mapped to guests. Use the left stick or D-pad and A/B for attacks. Physical controller input still needs verification.

## Progress

Each class (M and F count separately) has three saves in work/characters, class-<n>-s1.sv4 to -s3.sv4, written with EX3's own save check. An older one-file save, class-<n>.sv4, shows up as SAVE 1 until SAVE 1 is saved again. Skill hotkeys sit next to the save as class-<n>-s<slot>.hotkeys. The game checks for changes about every five seconds during battle and saves on stage exit, Return to Title, and normal quit. Player 1's slot keeps the stage route. Player 2 and Player 3 keep the name, level, stats, and skills in the slot they picked. A stage starts from its beginning when you reenter. Enemy positions and unfinished fights are temporary. Keep work/stage-clears with the saves for earlier unlocks.

The title and the original letter grid keep their Japanese and English lines, and the title background is one of the original pictures. Party setup and the creation screens are drawn by the Mac host over the live tavern, which keeps animating at 60 frames per second behind the panels. The trees hide the game's own creation windows instead of covering them. EX3 has no skill icons, only English name plates, so the tree uses icons drawn for this port and shows the game's plate for the focused skill. The UI code lives in Native Source/ex3ui. The story screens still need work. Indexed pretransformed batches draw as line lists, triangle lists, and strips. Markers and bars stay with the layers after them, including after a blend or alpha-test change. Quads use the original mix: normal, additive, or screen. Sprites follow the game sampler: point or linear filtering, and wrap or clamp on the texture address. A music change plays its intro once, then loops the following part, crossfading into the next track and ducking along the original centibel ramp, with a long loop decoded before the frame that starts it. Performance varies by scene.

This uses original x86 EX3 routines through Unicorn with a Mac window, audio and ARM64 renderer. No Wine is launched. The latest run is logged in work/live-session.log.

## Move reference

The guide uses [Swordman](https://rbo.fandom.com/wiki/Swordman), [Archer](https://rbo.fandom.com/wiki/Archer), [Magician](https://rbo.fandom.com/wiki/Magician), [Merchant](https://rbo.fandom.com/wiki/Merchant), [Acolyte](https://rbo.fandom.com/wiki/Acolyte), [Thief](https://rbo.fandom.com/wiki/Thief) and [Mechanics](https://rbo.fandom.com/wiki/Mechanics). Base percentages are class multipliers before other modifiers. Ready checks the stats and learned skills shown in creation. Some moves also need a successful hit, a stance, a jump or resources. For Staff Dive the guide includes Air Dash's AGI requirement as well as the DEX check. Male Merchant's airborne hip strike uses the 11 STR and DEX row from the Merchant guide. Female Archer's double kick and female Merchant's potion have different inputs in the manual and the wiki, so the guide includes both. EX3 still controls combat and point spending.
