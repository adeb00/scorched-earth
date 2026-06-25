# String Audit: Menus / Screens / Dialogs / Buttons / Shop (Scorched Earth v1.5 vs Python port)

Scope (this agent): strings shown in MENUS, SCREEN TITLES, DIALOGS, BUTTON/CONTROL
LABELS, the SHOP and SELL screens, the OPTIONS submenus (Sound/Hardware/Economics/
Physics/Landscape/Play Options/Weapons), Configure-Teams, the Tank-Init panel, Rankings,
and Inventory. The in-round HUD/runtime messages, weapon NAMES, and save/restore/error/
credits strings are other agents' jobs; overlaps are noted, not adjudicated here.

Method: static RE only. SCORCH.EXE was NOT executed. The binary's string table
(`scorch-re/catalogs/strings_clean.txt`, the contiguous UI block at lines ~955-1640) is
used as the COVERAGE CHECKLIST. Each label is cross-referenced to the drawing/using
function via `port/SCREENS.md` (which cites `FUN_<seg>_<off>.c:Lnn` from
`scorch-re/decompiles/`) and `scorch-re/catalogs/04_menus_ui.md` / `17_input_ui.md`. The
port is checked at `scorch-py/scorch/{screens,widgets,ingame,ui,render,main}.py`.

Classification: PRESENT (same string + control), PARTIAL (renamed / wrong layout /
dropped accelerator / collapsed control / dead button), MISSING (not rendered at all).

Confidence tags reused from SCREENS.md: [V]=verbatim binary string (strings_clean.txt
line in brackets), [CODE]=confirmed by decompile read, [M]=manual, [I]=inferred. FACT vs
inference is stated per row.

---

## 0. FP-decode bounding (raw-image strings I could NOT independently decode)

The prompt asks for explicit bounding of any DS=5f38 strings that are FP-encoded in the
raw `SCORCH_FP.EXE` image and could not be decoded. I did NOT need to hand-decode the raw
data segment for this category: every menu/dialog/shop label in scope is already present
as cleartext in `scorch-re/catalogs/strings_clean.txt` (the prior RE pass dumped the
UI label block in clear), and `port/SCREENS.md` resolved the per-screen title pointers
(`6040-6063` Rankings, `0x124d` Shop, `0x23f` Sell, `0x23e` Tank Control, `0x90`/Identify
Tank, `0x330` Inventory, `0x145` Hardware) by offset against that block.

Bounded gaps (strings whose EXACT text is NOT pinned by a verbatim source, per SCREENS.md
§18 / catalog 04 §7 — treat as soft, not as audit failures):
- Tank Control Panel and Shop **title strings** are data-image pointers read by offset,
  not clean symbols (SCREENS.md §18.11). FACT: the pointers were read; the resolved text
  is by-offset inference.
- Shop **buy-max** label `Max`: no `Max` literal found in this pass (SCREENS.md §4.2,
  §18.6). [I].
- Status-bar bracket tokens (`Max`, `[batt]`, `[para]`, `[shlds]`, `[guid]`, `[trig]`,
  `[fuel]`) are manual-only, NOT binary strings (SCREENS.md §8c, §18.5) — out of my
  category (HUD), noted for the HUD agent.
- The continue/"press to continue" button text on the interim Rankings screen
  (ptr `2374/2376`) was NOT isolated to a literal (SCREENS.md §12:695). [V-absent].

No FP-escaped label in this category was left undecoded that would change a PRESENT/
MISSING verdict; the soft items above are title-by-offset and the two non-existent
literals (`Max`, `~Go`, `~No`) that SCREENS.md already proved absent.

---

## 1. MAIN MENU  (screens.py MainMenuScreen; SCREENS.md §1)

Builder context: SubMenu engine; structure is [V] from `strings_clean.txt:1260-1270`.
Port renders the left button column with verbatim labels; `~` kept, hot letter underlined
(widgets.py:33-64 `_draw_accel_text`). FACT: verified each label string below appears in
screens.py:331-345.

| # | Binary label [V] | Port | Class | Note |
|---|---|---|---|---|
| 1 | `~Start` [1260] | `~Start` (screens.py:331) | PRESENT | |
| 2 | `~Players:` [1261] | `~Players:` spinner 2-10 (screens.py:333) | PRESENT | |
| 3 | `~Rounds:` [1262] | `~Rounds:` spinner 1-1000 (screens.py:335) | PRESENT | |
| 4 | `S~ound...` [1263] | `S~ound...` (screens.py:338) | PRESENT | |
| 5 | `~Hardware...` [1264] | `~Hardware...` (screens.py:338) | PRESENT | |
| 6 | `~Economics...` [1265] | `~Economics...` (screens.py:339) | PRESENT | |
| 7 | `~Landscape...` [1266] | `~Landscape...` (screens.py:339) | PRESENT | |
| 8 | `Ph~ysics...` [1267] | `Ph~ysics...` (screens.py:340) | PRESENT | |
| 9 | `Play Op~tions...` [1268] | `Play Op~tions...` (screens.py:340) | PRESENT | |
| 10 | `~Weapons...` [1269] | `~Weapons...` (screens.py:341) | PRESENT | |
| 11 | `Save ~Changes` [1270] | `Save ~Changes` (screens.py:345) | PRESENT | button |
| Title | `Main Menu` [M] | `Main Menu` (screens.py:316) | PRESENT | |
| Title art | `Scorched Earth`[1218] / `The Mother of All Games`[1219] / `** Shareware Version **`[1643] / `Copyright (c) 1991-1995 Wendell Hicken`[1642] / `1.50`[1456] | all drawn on the art panel (screens.py:388-414) | PRESENT | RECONSTRUCTED colors; overlap with credits agent on copyright string |

PARTIAL — `Save ~Changes` feedback. The original shows `Saving Configuration` [V 1404] /
`Please Wait...` [V 1405] while persisting (SCREENS.md §1 row 11). The port writes the cfg
silently (`main.py:226-227` `cfg.save()`), no dialog. Class: PARTIAL (dropped progress
dialog). Player-visible: low. Fix: in `main.py` `_act("save_changes")`, push a one-frame
modal showing `Saving Configuration` / `Please Wait...` (a `_ConfirmScreen`-style box with
no button, auto-dismissed after the save). Strings are [V].

NOTE — there is a SECOND, dead Main Menu in `ui.py` (`class MainMenu`, ui.py:19-150) with
a non-verbatim title `SCORCHED  EARTH` and ad-hoc row labels (`Players`, `Cash at Start`,
`Play Mode`, `Gravity x100`, `START GAME`, `Quit`). It is NOT wired into the live flow
(`main.py:19,139` use `screens.MainMenuScreen`). FACT: `ui.MainMenu` is unreferenced by
`main.py`. It is harmless dead code but is misleading; recommend deleting `ui.MainMenu` and
`ui.Shop` (also dead) to avoid future confusion. Not a player-visible gap.

---

## 2. OPTION SUBMENUS  (screens.py OptionsScreen + SUBMENUS table; SCREENS.md §2a-2g)

### 2a Sound — `S~ound...`  (SCREENS.md §2a)

| Binary label [V] | Port (screens.py SUBMENUS["sound"], 138-142) | Class |
|---|---|---|
| `~Sound:` [1271] | `~Sound:` toggle | PRESENT |
| `~Flight Sounds:` [1272] | `~Flight Sounds:` selector (By Height/By Velocity/Off) | PRESENT (display labels [I]) |
| `~Graphics Mode:` [1273] | `~Graphics Mode:` selector (9 resolutions) | PRESENT |

Title `Sound` [I] PRESENT. No gaps.

### 2b Hardware — `~Hardware...`  (SCREENS.md §2b; FUN_4891_01e8 = 9 spinners + Pointer [CODE])

| Binary label [V] | Port (SUBMENUS["hardware"], 144-155) | Class | Note |
|---|---|---|---|
| `~Bios Keyboard` [1274] | `~Bios Keyboard` toggle | PRESENT | |
| `~Small Memory` [1275] | `~Small Memory` toggle | PRESENT | |
| `~Mouse Enabled` [1276] | — | **MISSING** | toggle dropped |
| `~Firing Delay:` [1277] | `~Firing Delay:` spinner | PRESENT | |
| `~Hardware Delay:` [1278] | — | **MISSING** | spinner dropped (no cfg key; [M] field) |
| `~Mouse Rate:` [1363] | `~Mouse Rate:` spinner | PRESENT | |
| `Falling ~Delay:` [1366] | `Falling ~Delay:` spinner | PRESENT | |
| `~Joystick Rate:` [1364] | — | **MISSING** | spinner dropped |
| `Joystick ~Threshold:` [1365] | — | **MISSING** | spinner dropped |
| `~Pointer:` [1362] | `~Pointer:` selector None/Mouse/Joystick | PRESENT | |
| `~Calibrate Joystick` [1367] | `~Calibrate Joystick` button | PARTIAL | DEAD button (see below) |
| `~Fast Computers` [1368] | `~Fast Computers` toggle | PRESENT | |

FACT (MISSING set): `config.py` has no `HARDWARE_DELAY`, `JOYSTICK_RATE`,
`JOYSTICK_THRESHOLD`, or `MOUSE_ENABLED` field (full field list grep, config.py:29-84). The
SUBMENUS["hardware"] table omits all four. SCREENS.md §2b [CODE] specifies the numeric
panel is exactly 9 spinners + 1 Pointer; the port renders 3 spinners + Pointer. Joystick
controls have no gameplay effect in a mouse/keyboard port, but the LABELS are part of the
verbatim coverage checklist.

PARTIAL — `~Calibrate Joystick` is a DEAD button. FACT: it returns action string
`"calibrate"` (screens.py:148), and `main.py` `_act` has no `"calibrate"` branch
(grep: only hit is screens.py:148), so clicking it does nothing. The Calibrate dialog
itself is MISSING: `Calibrate Joystick` [V 1415], `Center joystick and press` [V 1416],
`the fire button.` [V 1417], `(Press any key to cancel.)` [V 1418] render nowhere (grep:
"Center joystick" = <<MISSING>>). Player-visible: low (joystick is irrelevant to the port)
but the button looks live and is not. Fix options: (a) remove the button, or (b) add a
trivial `CalibrateScreen` showing the three [V] lines and a cancel. Recommend (b) for
checklist fidelity, since the button label is [V].

### 2c Economics — `~Economics...`  (SCREENS.md §2c)

| Binary label [V] | Port (SUBMENUS["economics"], 157-163) | Class |
|---|---|---|
| `~Interest Rate:` [1279] | `~Interest Rate:` spinner 0-.30 | PRESENT |
| `~Cash at Start:` [1280] | `~Cash at Start:` spinner | PRESENT |
| `Computers ~Buy` [1281] | `Computers ~Buy` toggle | PRESENT |
| `~Free Market` [1282] | `~Free Market` toggle | PRESENT |
| `~Scoring Mode:` [1283] | `~Scoring Mode:` selector Basic/Standard/Greedy | PRESENT ([CODE]-solid enum) |

No gaps. (`Standard` [V 1254] is the index-1 value; enum 0/1/2 proven in SCREENS.md §2c.)

### 2d Landscape — `~Landscape...`  (SCREENS.md §2d)

| Binary label [V] | Port (SUBMENUS["landscape"], 165-174) | Class | Note |
|---|---|---|---|
| `~Bumpiness:` [1284] | `~Bumpiness:` spinner | PRESENT | |
| `S~lope:` [1285] | `S~lope:` spinner | PRESENT | |
| `~Flatten Peaks` [1286] | `~Flatten Peaks` toggle | PRESENT | |
| `~Random Land` [1287] | `~Random Land` toggle | PRESENT | |
| `~Sky:` [1293] | `~Sky:` selector (8 values incl. `Cavern`[1437]) | PRESENT | display Storm vs cfg STORMY [I] |
| `~Max. Wind:` [1294] | `~Max. Wind:` spinner | PRESENT | |
| `~Changing Wind` [1295] | `~Changing Wind` toggle | PRESENT | |
| `@Percent Scanned Mountains:` | `Percent Scanned Mountains:` spinner (screens.py:173) | PARTIAL | dropped `@` icon-escape prefix |

PARTIAL — `@Percent Scanned Mountains:` [V 1640]. The port label is
`"Percent Scanned Mountains:"` (no `@`). The `@` is an inline-icon escape, not a visible
char (SCREENS.md §2d, catalog 04:224), so the rendered TEXT matches; the icon glyph the `@`
would draw is absent. Class: PARTIAL (cosmetic, missing leading icon). Player-visible:
negligible. Fix: optional — if the port grows the `@`-icon renderer, prefix it; otherwise
leave (the visible text is correct).

### 2e Physics — `Ph~ysics...`  (SCREENS.md §2e)

| Binary label [V] | Port (SUBMENUS["physics"], 176-182) | Class |
|---|---|---|
| `~Air Viscosity:` [1288] | `~Air Viscosity:` spinner 0-20 | PRESENT |
| `~Gravity:` [1289] | `~Gravity:` spinner .05-10 | PRESENT |
| `~Borders Extend:` [1290] | `~Borders Extend:` spinner | PRESENT |
| `~Effect of Walls:` [1291] | `~Effect of Walls:` selector (8 wall types) | PRESENT |
| `~Suspend Dirt:` [1292] | `~Suspend Dirt:` spinner | PRESENT |

Wall enum values all PRESENT and in cfg order (screens.py:61-64): None/Concrete/Padded/
Rubber/Spring/Wrap-around/Random/Erratic, matching [1248/1245/1246/1247/1244/1242]. The
`Walls` [V 1413] section header is not drawn as a separate label; the panel title is
`Physics`. Class for the `Walls` header: PARTIAL (header folded into the `~Effect of Walls:`
field). Player-visible: negligible.

### 2f Play Options — `Play Op~tions...`  (SCREENS.md §2f)

| Binary label [V] | Port (SUBMENUS["play_options"], 184-199) | Class | Note |
|---|---|---|---|
| `~Mode:` [1370] | `~Mode:` selector Seq/Sync/Sim | PRESENT | |
| `Play ~Order:` [1371] | `Play ~Order:` selector (4) | PRESENT | |
| `~Teams:` [1372] | `~Teams:` selector (4) | PRESENT | |
| `Status ~Bar` [1350] | `Status ~Bar` toggle | PRESENT | |
| `~Icon Bar` [1351] | — | **MISSING** | toggle dropped |
| `Ta~lking Tanks:` [1296] | `Ta~lking Tanks:` selector Off/Computers/All | PRESENT | display [I] |
| `Talk ~Probability:` [1369] | `Talk ~Probability:` spinner | PRESENT | |
| `~Attack File:` [1297] | — | **MISSING** | filename field dropped |
| `~Die File:` [1298] | — | **MISSING** | filename field dropped |
| `~Language` [1349] | — | **MISSING** | selector dropped |
| `~Hostile Environment` [1348] | `~Hostile Environment` toggle | PRESENT | |
| `Tanks ~Fall` [1299] | `Tanks ~Fall` toggle | PRESENT | |
| `~Impact Damage` [1300] | `~Impact Damage` toggle | PRESENT | |
| `~Tunneling` [1303] | `~Tunneling` toggle | PRESENT | |
| `Trace ~Paths` [1305] | `Trace ~Paths` toggle | PRESENT | |
| `~Scale:` [1304] | `~Scale:` selector Normal/Medium/Large | PRESENT | |
| `~Extra Dirt` [1306] | `~Extra Dirt` toggle | PRESENT | |
| `~Useless Items` [1307] | `~Useless Items` toggle | PRESENT | |

MISSING (4): `~Icon Bar` [1351], `~Attack File:` [1297], `~Die File:` [1298],
`~Language` [1349]. FACT:
- `~Icon Bar`: no `ICON_BAR` cfg field and no widget. The render layer treats the top bar
  as "always on unless toggled off" (render.py:400 comment) but exposes NO toggle. The
  player cannot turn it off. Player-visible: medium (a documented toggle is absent).
- `~Attack File:` / `~Die File:`: `config.py:83-84` HAS `ATTACK_COMMENTS`/`DIE_COMMENTS`
  (defaults `talk1.cfg`/`talk2.cfg`) but no TextField widget binds them. The user cannot
  edit which talk file is used. Player-visible: low.
- `~Language`: no cfg field, no widget; behavior was undocumented even in the manual
  (SCREENS.md §2f, catalog 04 §7.5). Player-visible: low.

Fix (all four, screens.py SUBMENUS["play_options"]): add rows —
  `("toggle", "ICON_BAR", "~Icon Bar")` (also add `ICON_BAR: str = "ON"` to config.py and
  gate render.py's top-bar draw on `cfg.is_on("ICON_BAR")`);
  `("text", "ATTACK_COMMENTS", "~Attack File:")` and `("text", "DIE_COMMENTS", "~Die File:")`
  (needs a `"text"` kind in OptionsScreen._build bound to a TextField);
  `~Language` — either add a stub selector or document as intentionally omitted.

### 2g Weapons — `~Weapons...`  (SCREENS.md §2g)

| Binary label [V] | Port (SUBMENUS["weapons"], 202-206) | Class |
|---|---|---|
| `~Arms Level:` [1301] | `~Arms Level:` spinner 0-4 | PRESENT |
| `~Bomb Icon:` [1302] | `~Bomb Icon:` selector Invisible/Small/Big | PRESENT (subset [I]) |
| per-weapon enable toggles | one Toggle per weapon name, scrollable (screens.py:497-538) | PRESENT |

No gaps in scope. (Bomb-icon value-pool mapping is [I] per SCREENS.md §2g; weapon NAMES
are the weapons agent's concern.)

---

## 3. TANK INITIALIZATION PANEL  (screens.py TankInitScreen; SCREENS.md §3)

| Binary label [V] | Port (screens.py TankInitScreen) | Class | Note |
|---|---|---|---|
| Title `Identify Tank` [1385] + `Player` [1310] prefix | `Player N: Identify Tank` (screens.py:613) | PRESENT | matches `Player`+`Identify Tank` [I] join |
| `~Computer` [1311] / `~Person` [1312] | toggle flips label (screens.py:628,748) | PRESENT | |
| `Name` [1313] / `~Name` [1314] | `~Name:` label + TextField max 8 (screens.py:636-638) | PRESENT | label is `~Name:` (added `:`); [V] has `~Name` no colon — see note |
| `~Type` [1315] | `~Type:` label (screens.py:641) | PARTIAL | added trailing `:` not in [V] |
| 8-cell type radio (`~Moron`[1230]..`~Unknown`[1237]) | RadioGroup AI_TYPE_LABELS (screens.py:211-212,643) | PRESENT | all 8 verbatim incl. `S~hooter`,`C~yborg` |
| tank-icon strip | IconStrip 8 cells, CPU-only triple-turret (screens.py:226-238,651) | PRESENT | art RECONSTRUCTED |
| Simultaneous 6-key block | 6 capture Frames when PLAY_MODE=SIM (screens.py:658-675) | PRESENT | labels CW/CCW/Power up/Power down/Fire/Change weapon [M] |
| `~Done` [1342] | `~Done` default button (screens.py:677) | PRESENT | |

PARTIAL — `~Type` rendered as `~Type:` and `~Name` as `~Name:`. FACT: [V 1315] is `~Type`
(no colon), [V 1314] is `~Name` (no colon); the port appends `:` (screens.py:636,641).
Trivial; the accelerator still works. Player-visible: negligible. Fix: drop the `:` to
match [V] exactly, or leave (field-prompt `:` is a reasonable convention).

`Sentient`[1228]/`Sentient?`[1229]: correctly EXCLUDED from the visible radio group
(SCREENS.md §3 [I]: hidden tiers). Not a gap.

---

## 3b. CONFIGURE TEAMS  (screens.py ConfigureTeamsScreen; SCREENS.md §10)

| Binary label [V] | Port | Class |
|---|---|---|
| Title `Configure Teams` [1396] | `Configure Teams` (screens.py:793) | PRESENT |
| `Team %d` [1447] per-row | `Team N` spinner (screens.py:811, range 0-9) | PRESENT |
| player-name rows | static Label per player (screens.py:803) | PRESENT |
| `~Done` | `~Done` default button (screens.py:815) | PRESENT |

No gaps. (`~Teams`/`~Players`/`T~ype` [1617-1625] are header labels in the binary's
team-rankings region, not Configure-Teams controls; covered under Rankings §12.)

---

## 4. SHOP / BUY SCREEN  (screens.py ShopScreen; SCREENS.md §4)

| Binary label [V] | Port (screens.py ShopScreen) | Class | Note |
|---|---|---|---|
| category headers: `Weapons`[1340] `Shields`[1399] `Fuel`[1384] `~Guidance`[1388] `~Triggers`[1387] `~Parachutes`[1386] `~Batteries:`[1205] `Miscellaneous`[1341] | SHOP_CATEGORIES tabs (screens.py:249-250,883-895) | PRESENT | all 8 verbatim, clickable tabs |
| `Description` [1389] | `Description` header (screens.py:966) | PRESENT | |
| `Amount in stock` [1390] | `Stock` header (screens.py:967) | **PARTIAL** | RENAMED to `Stock` |
| `Cash` [1238] + `$%ld` | `Cash  ${n}` (screens.py:962) | PRESENT | one-string join of `Cash`+`$%ld` |
| `$%s` / `$price` [V] | `${price}` per row (screens.py:990) | PRESENT | |
| `~Inventory` [1398] | `~Inventory` button (screens.py:898) | **PARTIAL** | DEAD button (see below) |
| `~Update`[1382] / `Update`[1383] | `~Update` button -> buy (screens.py:899) | PRESENT | |
| `~Done` [1342] | `~Done` button (screens.py:901) | PRESENT | |
| `1 round remains`[1338] / `%s rounds remain`[1337] | rendered (screens.py:961-962) | PRESENT | overlap with HUD/flow agent |
| `Max` (buy-max) | — | n/a | not a binary string [I] (SCREENS.md §18.6); port uses no Max button — acceptable |

PARTIAL — `Amount in stock` RENAMED to `Stock`. FACT: binary [V 1390] is `Amount in stock`;
screens.py:967 draws `"Stock"`. The port ALSO adds an `Owned` column (screens.py:968) not
in the original headers. Class: PARTIAL (header text changed). Player-visible: medium (a
visible column header differs from the original). Fix: change screens.py:967 string to
`"Amount in stock"` (widen the column / move the `Owned` and `Price` x-offsets to fit).
The extra `Owned` column is an improvement, not a regression; keep it but it has no [V]
header — label it or accept the divergence.

PARTIAL (functional, label is fine) — `~Inventory` button is DEAD in the shop. FACT: the
button returns action `"inventory"` (screens.py:898); `ShopScreen.handle` (screens.py:916-
950) intercepts `__tab__`/`buy`/`sell_req` but lets `"inventory"` fall through to
`main.py._act`, which has NO `"inventory"` branch (only `"open_inventory"` from the in-round
HUD, main.py:242). So pressing `~Inventory` in the shop does nothing. The Inventory PANEL
exists (InventoryScreen) and works in-round, but is unreachable from the shop. Class:
PARTIAL (live-looking control with no effect). Player-visible: HIGH (a labelled shop button
that does nothing). Fix: in `ShopScreen.handle`, catch `act == "inventory"` and return
`"push:shop_inventory"`, or simpler — return `"open_inventory"` and extend `main.py._act`
to push `InventoryScreen(self.gs, self.top.tank, ...)` when the top is a ShopScreen.

Sell button: the port adds a `Sell` button (screens.py:900) wired to `sell_req` ->
SellScreen. The original reaches Sell by clicking an owned item in the Inventory panel
(SCREENS.md §5 builder chain `FUN_4755_07db`), not via a `Sell` button on the Buy screen.
Class: PARTIAL (added control, no [V] label `Sell`, different entry path). Player-visible:
low (it works and is clearer). Note, do not "fix" by removing — it is functional.

---

## 5. SELL EQUIPMENT  (screens.py SellScreen; SCREENS.md §5)

| Binary label [V] | Port (screens.py SellScreen) | Class | Note |
|---|---|---|---|
| Title `Sell Equipment` [1393] | `Sell Equipment` (screens.py:1013) | PRESENT | |
| `~Quantity to sell:` [1391] | `~Quantity to sell:` spinner 1..owned (screens.py:1039) | PRESENT | |
| `Offer` [1392] | `Offer: ${n}` (screens.py:1048,1062) | PARTIAL | binary label is bare `Offer`; port renders `Offer: $value` |
| `~Accept` [1394] | `~Accept` default button (screens.py:1045) | PRESENT | |
| `~Reject` [1395] | `~Reject` button (screens.py:1046) | PRESENT | |

PARTIAL — `Offer` vs `Offer: $value`. FACT: [V 1392] is `Offer` (the price is a separate
value glyph in the original layout). The port merges label+value into `Offer: $123`. The
word `Offer` is present; the layout differs. Player-visible: negligible (arguably clearer).
No fix required; note for layout-fidelity completeness.

---

## 6. INVENTORY / WEAPON-LOADOUT PANEL  (screens.py InventoryScreen; SCREENS.md §6)

| Binary label [V] | Port (screens.py InventoryScreen) | Class | Note |
|---|---|---|---|
| Title `Inventory` [1355] | `Inventory` (screens.py:1109) | PRESENT | |
| `~Done` [1342] | `~Done` default button (screens.py:1143) | PRESENT | |
| 8-cell weapon-icon array | IconStrip with real sprites (screens.py:1152) | PRESENT | |
| owned-items-by-category lists | weapons (left) + guidance (right) + read-only defenses (screens.py:1220-1266) | PRESENT | |
| `Guidance`[1346] / `~Guidance`[1388] / `None`[1345] | `Guidance` header + `None` row (screens.py:1222,1245) | PRESENT | |
| `Shields`[1399] / `~Parachutes`[1386] / `~Triggers`[1387] / `Fuel`[1384] / `~Batteries:`[1205] | read-only count labels `Shields`/`Parachutes`/`Batteries`/`Triggers`/`Fuel` (screens.py:1256-1262) | PARTIAL | rendered WITHOUT the `~` accelerator marker (read-only, so no hot key) |
| `Weapons` column header | `Weapons` (screens.py:1220) | PRESENT | |
| ad-hoc `Weapon array (click to select):` | (screens.py:1269) | n/a | port-added helper text, no [V] source |

PARTIAL — read-only defense labels drop the `~` accel. FACT: the original Inventory/Tank-
Control labels carry accelerators (`~Parachutes`, `~Triggers`, `~Batteries:`); the port's
Inventory panel shows them as plain read-only text (screens.py:1256-1260: `"Parachutes"`,
`"Batteries"`, `"Triggers"`, `"Fuel"`, `"Shields"`). Because they are read-only here (the
actual toggles live on the Tank Control Panel), the missing accelerator has no function.
Player-visible: low. Fix: none required for behavior; for label fidelity the read-only
counts could keep the verbatim `~`-prefixed text (rendered underlined but inert).

Modal divergence (documented in screens.py:1086-1091): the original Inventory is
no-cancel (`dialog[0xa]=1`); the port allows Esc/click-out -> 'pop'. Intentional per the
task contract. Not a string gap.

---

## 7. TANK CONTROL PANEL  (ingame.py ControlPanelScreen; SCREENS.md §7)

| Binary label [V] | Port (ingame.py ControlPanelScreen._build, 748-802) | Class | Note |
|---|---|---|---|
| Title (data-image ptr `0x23e`) | `Tank Control Panel` (ingame.py:753) | PRESENT | [M] title |
| `Remaining Power:` [1343] | `Remaining Power:` spinner 0-1000 (ingame.py:759) | PRESENT | |
| `Energy Left`[1344] / `~Energy Left`[1409] | `Energy Left: {hp}` label (ingame.py:763) | PARTIAL | dropped `~` accel; value-joined |
| `~Fuel Remaining:` [1347] | `~Fuel Remaining: {fuel}` label + Move buttons (ingame.py:768-772) | PRESENT | adds `< Move`/`Move >` (no [V] label) |
| `Guidance`[1346] / `~Guidance`[1388] / `None`[1345] | `~Guidance` selector incl. `None` (ingame.py:775) | PRESENT | |
| `~Parachutes` [1386] | `~Parachutes (N)` toggle (ingame.py:778) | PRESENT | |
| `~Triggers` [1387] | `~Triggers (N)` toggle (ingame.py:784) | PRESENT | |
| `~Batteries:` [1205] | `~Batteries: N (discharge +10)` button (ingame.py:790) | PRESENT | |
| `Shields` [1399] | `Shields` selector (ingame.py:794) | PRESENT | |
| `~Launch` [1410] | `~Launch` default button (ingame.py:799) | PRESENT | |
| `Engage` [1401] | `Engage` button (ingame.py:800) | PARTIAL | maps to `back`, identical to `~Quit` |
| `~Quit` [1402] | `~Quit` button (ingame.py:801) | PRESENT | |

PARTIAL — `Engage` and `~Quit` both return `"back"` (ingame.py:800-801). In the original,
the four `26c2` default-buttons carry distinct flags 1/2/4/3 (SCREENS.md §7), mapped
[I] to Launch/weapon/Engage/Quit. The port collapses Engage and Quit into the same close-
without-firing action. FACT: both buttons' action arg is `"back"`. The labels are both
[V] and both present; their behaviors are identical (a semantic, not string, gap). Player-
visible: low-medium (two buttons that do the same thing). Out-of-strict-scope (behavior),
flagged for completeness. Fix (behavioral): give `Engage` a distinct action (e.g. commit
aim / lock target for guidance) per the manual, or document the collapse.

PARTIAL — `Energy Left` drops `~`. Same class as the Inventory read-only labels; the
field is a read-only health display so the accel is inert. The original has BOTH
`Energy Left` [1344] and `~Energy Left` [1409] (the latter accel'd). Player-visible:
negligible.

`~Go` correctly ABSENT (SCREENS.md §7 correction; catalog 04 §5c was wrong). Not a gap.

### 7.1 Battery-discharge dialog — `Batteries to discharge:` [V 1400]

**MISSING as a dialog.** FACT: grep "Batteries to discharge" = <<MISSING>>. The original
opens a numeric input box prompting `Batteries to discharge:` (SCREENS.md §7.1). The port
discharges exactly ONE battery per button press (`ControlPanelScreen._discharge_battery`,
ingame.py:742-746: `inventory -= 1`, `+10` health) with no quantity prompt. Class: MISSING
(the multi-discharge prompt string + control). Player-visible: low-medium (can only
discharge one at a time; no labelled prompt). Fix: when the `~Batteries:` button is pressed
and count>1, push a small numeric-input modal titled/labelled `Batteries to discharge:`
(reuse a Spinner 1..owned), then apply `+10*n` health capped at full. String is [V].

---

## 8. SYSTEM MENU  (ingame.py SystemMenuScreen; SCREENS.md §9)

| Binary label [V] | Port (ingame.py SystemMenuScreen.ITEMS, 896-905) | Class | Confirm prompt |
|---|---|---|---|
| Title `System Menu` [1322] | `System Menu` (ingame.py:919) | PRESENT | |
| `~Clear Screen` [1323] | `~Clear Screen` | PRESENT | none |
| `~Mass Kill` [1324] | `~Mass Kill` | PRESENT | `Mass kill everyone?` [V 1336] |
| `~Quit Game` [1325] | `~Quit Game` | PRESENT | `Do you want to quit?` [V 1334] |
| `Reassign ~Players` [1327] | `Reassign ~Players` | PRESENT | none |
| `Reassign ~Teams` [1328] | `Reassign ~Teams` | PRESENT | none |
| `Save ~Game` [1329] | `Save ~Game` | PRESENT | none |
| `~Restore Game` [1330] | `~Restore Game` | PRESENT | none |
| `~New Game` [1331] | `~New Game` | PRESENT | `Do you really want to restart the game?` [V 1335] |

All 8 items + title PRESENT and verbatim. Confirm prompts use only `~Yes` [V 1333]
(ingame.py:867), correctly NO `~No` (SCREENS.md §9.1, §18.4). FACT: verified each string.

Behavioral note (out of string scope, flagged): `main.py._act` handles `quit_game`,
`new_game`, `reassign_teams`; it does NOT handle `mass_kill`, `reassign_players`,
`clear_screen`, `save_game`/`restore_game` are handled (main.py:244-247), but
`mass_kill`/`reassign_players`/`clear_screen` "fall through" (main.py:294-295 comment) —
i.e. those three menu items are currently NO-OPS. The LABELS are present and correct; the
ACTIONS are stubs. Player-visible: medium (three live-looking menu items do nothing). This
straddles string/behavior; recommend wiring them (clear_screen = redraw, mass_kill = kill
all tanks + end round, reassign_players = re-run TankInit sequence).

### In-round retreat / round-count prompts (overlap with HUD/flow agent)

`Do you want to retreat?`[1332]/`~Yes`[1333], the escalated 3-line `You seriously want to
disgrace`/`and humiliate yourself`/`by retreating?`[1419-1421], `%s rounds remain`[1337],
`1 round remains`[1338], `%d of %d rounds fought.`[1414], `Preparing Next Level...`[1380],
`Initializing code... one moment.`[1309]: these are flow/HUD runtime messages — NOTED as
another agent's category. Within mine, the retreat prompt is NOT rendered by any
out-of-game screen here (grep "retreat" hits only the ingame.py comment), so if the HUD
agent does not cover it, `Do you want to retreat?` + the escalation lines are MISSING.
Flagging the overlap so it is not assumed-covered.

---

## 9. RANKINGS / FINAL SCORING  (main.py RankingsScreen + ui.draw_rankings; SCREENS.md §12)

| Binary label [V] | Port | Class | Note |
|---|---|---|---|
| `Player Rankings` [1616] | — | **MISSING** | port title is `ROUND OVER` (main.py:274) |
| `Team Rankings` [1618] | — | **MISSING** | no team-ranking view |
| `Final Scoring` [1308] | — | **MISSING** | game-end title is `{winner} WINS!` (main.py:107) |
| `No Winner` [1354] | — | **MISSING** | not rendered (grep <<MISSING>>) |
| `Score` [1339] | — | PARTIAL | port shows `pts` not the `Score` header |
| `Cash` [1238] | `$cash` per row (ui.py:283) | PRESENT | value shown, header word not |
| `Rankings` [1239] | — | PARTIAL | generic banner title instead |
| `Thanks for registering!` [1412] | — | **MISSING** | shareware end string (overlap w/ credits agent) |

FACT: the interim and end-of-game ranking screens both route through
`ui.draw_rankings(surf, renderer, gs, title)` (main.py:91,107). The title argument is the
hardcoded non-verbatim `"ROUND OVER"` (main.py:274) for interim and `f"{w} WINS!"`
(main.py:107) for game end. The verbatim titles `Player Rankings`, `Team Rankings`,
`Final Scoring`, and the no-winner string `No Winner` are used NOWHERE (greps all
<<MISSING>>). The per-row line is `"{i}. {name}  {score} pts   ${cash}"` (ui.py:283),
which omits the `Score`/`Cash` column-header words.

Class: MISSING (4 verbatim title/state strings) + PARTIAL (column headers). Player-visible:
HIGH — the rankings screen is shown after every round and at game end, and its title is
wrong on every appearance. Also, there is NO separate Team Rankings view even when
TEAM_MODE != NONE (the original builds two stacked dialogs and toggles via a `~Players`
button, SCREENS.md §12:698-699).

Fix (concentrated, high payoff):
1. `main.py:274`: pass the verbatim interim title. Compute it: `"Team Rankings"` if
   `gs.cfg.team_mode != C.TEAM_NONE` else `"Player Rankings"`.
2. `main.py` GameOverScreen / the game_over path: title `"Final Scoring"`; if there is no
   surviving winner, banner `"No Winner"` [V 1354] instead of `{w} WINS!`.
3. `ui.draw_rankings`: draw `Score` [1339] and `Cash` [1238] as column headers above the
   rows (the value columns already exist).
4. (Team view) add a `~Players`/`~Teams` toggle on the rankings screen when teams are on,
   showing team standings (`Team Rankings`, `Team %d` rows). Larger task; flag if deferred.
5. `Thanks for registering!` is a registered-build string — coordinate with the credits
   agent; in a shareware-faithful port it likely never shows.

---

## 10. SAVE / RESTORE  (screens.py SaveScreen/RestoreScreen; SCREENS.md §11)

This is primarily the save/restore agent's category. Within MY menu/button scope, the
dialog CHROME labels are:

| Binary label [V] | Port (screens.py _FileListScreen) | Class | Note |
|---|---|---|---|
| Title `Save Game in Progress` [1429] | `Save Game` (screens.py:1414) | PARTIAL | shortened title |
| Title `Restore a Previous Game` [1430] | `Restore Game` (screens.py:1445) | PARTIAL | shortened title |
| `~File:` [1422] | `~File:` (screens.py:1340) | PRESENT | |
| `~Save` [1431] | `~Save` (screens.py:1410) | PRESENT | |
| `~Restore` [1432] | `~Restore` (screens.py:1441) | PRESENT | |
| `~Cancel` [1427] | `~Cancel` (screens.py:1359) | PRESENT | |

PARTIAL — titles shortened: `Save Game in Progress` -> `Save Game`; `Restore a Previous
Game` -> `Restore Game`. FACT: screens.py:1414,1445. Player-visible: low. Fix: use the
verbatim long titles. The version-guard / error strings (`"%s" is not a saved game.`,
`File "%s" was created by a different version.`, etc.) are the save/restore agent's; noted
as overlap.

---

## 11. DIALOGS PRESENT IN BINARY, MISSING/PARTIAL IN PORT (cross-screen)

| Binary string [V] | Screen | Class | Player-visible |
|---|---|---|---|
| `Calibrate Joystick`[1415] + 3 prompt lines [1416-1418] | Calibrate dialog (§2b) | MISSING (button is dead) | low |
| `Batteries to discharge:`[1400] | Battery-discharge prompt (§7.1) | MISSING (one-at-a-time, no prompt) | low-med |
| `Saving Configuration`[1404] / `Please Wait...`[1405] | Save-Changes feedback (§1) | MISSING (silent save) | low |
| `Choose Target`[1352] | Choose-Target picker (§15) | see note | med |
| `Automatic Defense System`[1408] | Auto-defense prompt (§14) | see note | low |
| `NO KIBITZING!!`[1381] | HUD non-active-player warning (§8a) | MISSING | low (HUD agent overlap) |
| `Cash Left:`[1373] | HUD/shop cash context (§8a) | MISSING | low (HUD agent overlap) |
| `Earned interest`[1397] | post-round economy line | MISSING | low (economy/flow agent overlap) |

Notes:
- `Choose Target` [V 1352]: grep hits `ingame.py`/`objects.py`. The port HAS a target-mode
  mechanism (`enter_target_mode`, referenced in ingame.py); whether it draws the verbatim
  `Choose Target` label is the HUD/guidance agent's call. Flagged as overlap; if no agent
  renders the literal, it is MISSING. SCREENS.md §15 rates this [I]/medium confidence.
- `Automatic Defense System` [V 1408]: grep hits `game.py` (logic exists). Whether a
  labelled confirm box is drawn is unverified here; flag for the in-round agent.
- `NO KIBITZING!!`, `Cash Left:`, `Earned interest`: in scope-adjacent screens but
  primarily HUD/economy strings; listed so they are not assumed covered.

---

## 12. PRIORITIZED GAP LIST (most player-visible first)

This is the actionable summary. "Visible" = how often a player sees the defect.

P0 (seen every round / live-looking control that misfires):
1. **Rankings titles wrong** — `Player Rankings`/`Team Rankings`/`Final Scoring`/`No Winner`
   never used; port shows `ROUND OVER` and `{winner} WINS!`. Shown after every round + at
   game end. Fix: main.py:274 + main.py:107 + ui.draw_rankings (see §9).
2. **Shop `~Inventory` button is dead** — labelled button does nothing (action `"inventory"`
   unhandled). Fix: wire to InventoryScreen (see §4).
3. **Shop header renamed** — `Amount in stock` shown as `Stock`. Fix: screens.py:967 (see §4).

P1 (visible menu controls absent or inert):
4. **Play Options: `~Icon Bar` MISSING** — no toggle; top bar cannot be turned off. Add
   cfg `ICON_BAR` + toggle + render gate (see §2f).
5. **System Menu stubs** — `~Mass Kill`, `Reassign ~Players`, `~Clear Screen` are no-ops
   (labels correct, actions unhandled, main.py:294). Wire them (see §8).
6. **Hardware: 4 controls MISSING** — `~Mouse Enabled`, `~Hardware Delay:`, `~Joystick
   Rate:`, `Joystick ~Threshold:` absent (config + widgets). Add labels/fields (see §2b).
7. **`~Calibrate Joystick` dead button + missing Calibrate dialog** (`Center joystick...`).
   Add a stub dialog or remove the button (see §2b).

P2 (low-frequency / cosmetic / behavioral):
8. **Battery-discharge prompt MISSING** — `Batteries to discharge:`; port discharges one at
   a time, no prompt (see §7.1).
9. **Play Options: `~Attack File:`, `~Die File:`, `~Language` MISSING** (cfg exists for the
   first two; no widgets) (see §2f).
10. **Tank Control `Engage` == `Quit`** — two [V] buttons, identical behavior (see §7).
11. **Save/Restore titles shortened** — `Save Game in Progress`/`Restore a Previous Game`
    -> `Save Game`/`Restore Game` (see §10).
12. **Save-Changes silent** — no `Saving Configuration`/`Please Wait...` feedback (see §1).
13. **Cosmetic label drift**: `~Type`->`~Type:`, `~Name`->`~Name:` (TankInit); `Offer`->
    `Offer: $value` (Sell); `@Percent Scanned Mountains:` drops `@` icon; Inventory/Control
    read-only defense labels drop the inert `~` accel. All negligible (see §3, §5, §2d, §6).

Overlaps explicitly handed off (do not double-fix here): retreat prompts, `NO KIBITZING!!`,
`Cash Left:`, `Earned interest`, `Choose Target`, `Automatic Defense System`,
`Thanks for registering!`, save/restore error/version strings, weapon NAMES, status-bar
bracket tokens.

Dead code to delete (not a player gap): `ui.MainMenu`, `ui.Shop`, `ui.HumanController`
(superseded by screens.py + ingame.py; only `ui.draw_rankings` is live).
