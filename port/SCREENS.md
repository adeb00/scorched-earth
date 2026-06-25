# Scorched Earth v1.5 - EXACT UI Screen Specification (for a mouse-driven Python port)

Implementation-ready spec of every v1.5 UI screen. Built from reverse engineering
only; **SCORCH.EXE was NOT executed**. Sources:

- `scorch-re/catalogs/04_menus_ui.md` (verbatim labels + screen grouping)
- `scorch-re/catalogs/17_input_ui.md` (the 4f19 widget engine; per-screen builders)
- `scorch-re/catalogs/03_config_schema.md` + `13_rounds_scoring_shop.md` (config globals)
- `scorch-re/catalogs/strings_clean.txt` (the contiguous UI label block, lines ~1160-1640)
- `scorch-re/decompiles/FUN_*.c` (per-screen builders, read directly this pass)

## Confidence notation (REQUIRED reading)

Each label/binding is tagged:

- **[V]** Verbatim. The exact string is in the binary label block (`strings_clean.txt`
  line cited) or a title pointer was read from a decompile.
- **[M]** Manual-sourced. Text/value from `SCORCH.DOC` (per catalog 04/03), not present
  as a binary string. Reproduce as documented but it is not byte-verified from EXE.
- **[I]** Inferred. Grouping/binding reasoned from accelerator clustering, config-token
  names, or caller chain; no single verbatim source pins it. Treat as provisional.
- **[CODE]** Confirmed by direct read of the builder decompile this pass (widget count,
  call order, or a global write). Cited as `FUN_xxxx_yyyy.c:Lnn`.

The leading `~` in a label is the keyboard accelerator marker (Borland/OWL convention):
the letter after `~` is the Alt/hot key. Keep `~` in stored labels; render the letter
underlined. Labels ending `:` are field prompts (value follows).

---

## 0. Engine model the port MUST replicate

Two UI engines (per `17_input_ui.md` §0):

1. **Dialog/widget engine (seg `4f19`)** - reusable modal dialogs. Builder pattern:
   `FUN_4f19_00e2(x,y,w,h)` makes the dialog object, widget-adder calls populate it,
   `FUN_4f19_045d(...)` runs it modally, `FUN_4f19_024c(...)` tears down/repaints.
   Used by: Tank Control Panel, Shop, Sell, Inventory, Configure Teams, Rankings,
   confirm boxes, Hardware panel, Choose Target, Automatic Defense System.
2. **SubMenu engine (seg `3fbd` driver + `29xx`/`2axx`/`2dxx` option clusters)** -
   menu-bar/dropdown lists. Does **not** call `FUN_4f19_00e2`. Used by: Main Menu,
   System Menu, and the six option submenus (Sound/Hardware/Economics/Landscape/
   Physics/Play Options/Weapons). [CODE] `FUN_2917_000b.c:10` is a thin indirect-jump
   stub `(*DAT_1dbc_24fe)()`; the submenu item labels live in data pointer tables, not
   code, so per-submenu builders were not isolatable. Their **labels/values are
   authoritative from the label block**; their on-screen list geometry is [I].

Bespoke (neither engine): Save/Restore (seg `5a21`), Calibrate Joystick (seg `1000`).

### 0.1 Widget type-tag table (authoritative; `17_input_ui.md` §2.2)

| Tag | Type | Constructor | Port widget |
|---|---|---|---|
| 0 | Push-button (plain) | `FUN_4f19_2577` | Button |
| 0 | Default/data button (ENTER-default, hot key) | `FUN_4f19_26c2` | Button w/ default+accel |
| 1 | Static text label | `FUN_4f19_2a9b` | Label |
| 2 | Editable numeric value field (double; spinner) | `FUN_4f19_2cd1` | NumericEdit/Spinner |
| 3 | Multi-line / list text field | `FUN_4f19_34ff` | ListText |
| 4 | Icon / bitmap-button strip | `FUN_4f19_30be` | IconStrip |
| 5 | Checkbox / toggle | `FUN_4f19_2f39` | Checkbox |
| 6 | Slider (`AddMenuSlider`, value-array) | `FUN_4f19_3dfa` | Slider |
| 7 | Owner-draw / custom | `FUN_4f19_298b` | CustomDraw (scrollbar) |
| 8 | Radio-group / multi-cell selector | `FUN_4f19_3a81` | RadioGroup/IconArray |
| 9 | Zero-size spacer (skipped by layout) | `FUN_4f19_2862` | Spacer/anchor |
| 0xA | Frame / titled group-box | `FUN_4f19_333b` | Frame |

> NOTE [CODE]: in several builders read this pass, `FUN_4f19_2a9b` (tag 1, "label")
> is the constructor used for **clickable buttons** too (e.g. Shop Inventory/Update/
> Done at `FUN_1dbc_1536.c:68-76`; Hardware spinners at `FUN_4891_01e8.c:28-56`). The
> tag-1 constructor takes a callback/field-id and an accelerator; when a non-`0xffff`
> field-id/callback is passed it behaves as an actionable control, not pure static
> text. The port's Label widget MUST therefore support an optional action + accelerator.
> `2862` (tag 9) is used both as a true spacer AND as a positioning anchor that adopts
> another widget's id (the `0xfffe/0xffff/...` args are the anchored-widget index).

### 0.2 Modal behavior (every 4f19 dialog) - `FUN_4f19_045d` (`17_input_ui.md` §2.4)

These rules apply to EVERY 4f19 screen below unless the screen overrides `dialog[5]`:

- **Open**: hide cursor, draw dialog, show cursor; drain the opening mouse-click
  (wait for button release) and flush typeahead so the launching key is not re-eaten.
- **Enter (0x0D)** = activate the **default button** (the tag-0 button built by
  `FUN_4f19_26c2` with the default flag, or the one the dialog's `+0xc` default-accel
  points at).
- **Esc (0x1B)** = cancel, returns `-2`, **only if `dialog[5]==0`**. If `dialog[5]!=0`
  (modal/no-cancel) Esc is trapped.
- **Click outside the dialog rect** = cancel (`-2`), **only if `dialog[5]==0`**.
- **Left mouse on a widget** = activate with direction `+1`; **right mouse** = activate
  with direction `-1` (right-click decrements spinners/cycles enums backward).
- **Accelerator key** = scan widgets for matching `~`-letter at widget `+0xc`; tag-9
  spacer redirects to its focus target `+0xe`; tag-8 group matches its per-cell key list.
- Sliders (tag 6) drag-track and snap to ticks; numeric fields (tag 2) step by `+0x3e`,
  clamp to `[+0x2e,+0x36]`; both repaint and return the adjusted value.
- No Tab focus traversal in the runner. Text fields run their own editor loop
  (`FUN_4f19_43c2`: Backspace=8, Esc=null, Enter=commit, printable validated by a
  per-field charset callback).
- `dialog[5]==1` (set by some builders, e.g. Tank Control Panel `FUN_27a8_0930.c:139`,
  Tank Init `FUN_44ed_1870.c:139`) makes the dialog modal/no-cancel: **Esc and
  click-outside do NOT dismiss**; the user must pick an explicit exit button.

Per-screen "modal behavior" lines below state only DEVIATIONS from this baseline.

---

## 1. MAIN MENU

- **Screen**: Main Menu
- **Builder**: SubMenu engine. Catalog binds `FUN_2276_00a5` (2276:00a5) via co-reference
  of `s_Save__Changes`/`s__Weapons____`/`s__Economics____`. **[CODE caveat]**: the body
  of `FUN_2276_00a5.c` read this pass is a timing/FP-init helper (`dRam0005f694`,
  `FUN_2276_005e`), NOT a widget builder. Treat the Main Menu **structure as [V] from
  the label block** (`strings_clean.txt:1260-1270`), not from this function body. The
  actual list-render is SubMenu-engine data-table driven.
- **Title**: `Main Menu` **[M]** (catalog 04 §1; not isolated as a binary title pointer).
- **Modal behavior**: top-level menu; Esc does not exit the program (it is the root).
  Items ending `...` open a submenu. Enter activates the highlighted item.

Ordered items (verbatim labels, `strings_clean.txt` lines in brackets):

| # | Tag | Label [V] | Accel | Binding |
|---|---|---|---|---|
| 1 | 0 | `~Start` [1260] | S | Action: begin game -> player setup (`FUN_33a1_001d`). Manual: START enters Tank Init per player. |
| 2 | 2 | `~Players:` [1261] | P | Numeric, value = `MAXPLAYERS` (cfg). Global `DAT_5f38_50d4` (live count). Range 2-10 (cfg default 2). |
| 3 | 2 | `~Rounds:` [1262] | R | Numeric, value = `MAXROUNDS` (cfg). Global `DAT_5f38_5160` (default 10). Range 1-1000. |
| 4 | 0 | `S~ound...` [1263] | O | Opens Sound submenu (§4a). |
| 5 | 0 | `~Hardware...` [1264] | H | Opens Hardware submenu (§4b) -> 4f19 panel `FUN_4891_01e8`. |
| 6 | 0 | `~Economics...` [1265] | E | Opens Economics submenu (§4c). |
| 7 | 0 | `~Landscape...` [1266] | L | Opens Landscape submenu (§4d). |
| 8 | 0 | `Ph~ysics...` [1267] | Y | Opens Physics submenu (§4e). |
| 9 | 0 | `Play Op~tions...` [1268] | T | Opens Play Options submenu (§4f). |
| 10 | 0 | `~Weapons...` [1269] | W | Opens Weapons submenu (§4g). |
| 11 | 0 | `Save ~Changes` [1270] | C | Action: persist all settings to `scorch.cfg`. Shows `Saving Configuration` / `Please Wait...` [V 1404-1405]. |

`~Players:` range 1..10: catalog 04 cites adjacent `Minimum`/`1~0` strings; cfg schema
says 2-10 (`MAXPLAYERS` default 2). Use **2-10** (cfg is the harder source). **[I]** on
the exact min.

---

## 2. OPTION SUBMENUS (SubMenu engine)

All six are SubMenu-engine lists (§0, item labels [V], list geometry [I]). Each row is a
field: a toggle (On/Off), a numeric value, or an enum cycle. Enum **value labels** below
are [V] from the label block; the **value<->cfg-enum mapping** is from `03_config_schema.md`
(cfg-token order) cross-checked with `13_rounds_scoring_shop.md` default-byte bindings.

### 2a. Sound submenu - `S~ound...`

- **Title**: `Sound` **[I]**.

| Tag | Label [V] | Accel | cfg key / global | Values |
|---|---|---|---|---|
| 5/8 | `~Sound:` [1271] | S | `SOUND` | `On` / `Off` (cfg ON/OFF, default ON) |
| 5/8 | `~Flight Sounds:` [1272] | F | `FLY_SOUND` | cfg enum POS/VEL/OFF (default OFF). Manual: POS=by height, VEL=by velocity. Display labels [I]. |
| 8 | `~Graphics Mode:` [1273] | G | `GRAPHICS_MODE` | cfg enum: `320x200`/`320x240`/`320x400`/`320x480`/`360x480`/`640x400`/`640x480`/`800x600`/`1024x768` (default `360x480`). Change shows `@Graphics mode changed!`; needs restart. |

Grouping of Graphics Mode under Sound is **[I]** (catalog 04 §4a).

### 2b. Hardware submenu - `~Hardware...` -> 4f19 panel `FUN_4891_01e8` (4891:01e8)

This submenu opens a **4f19 dialog** (the only option panel confirmed as a 4f19 dialog).
- **Builder**: `FUN_4891_01e8`. **[CODE]** exact widget mix: 1 title button (`2577`),
  **9 numeric spinners (`2a9b`)**, **1 selector (`2f39`)** = Pointer. Title ptr `0x145`
  (`FUN_4891_01e8.c:27`). Layout `36db`+`2c62`+`019c`. Runner `045d` with mode 1.
- **Modal behavior**: baseline. On exit, `DAT_5f38_ef46` <- Pointer selector value
  (`:64`); cursor enable `DAT_5f38_5146` derived from it (`:66-73`).

Widget order from the decompile (field-id arg is the 7th param; label ptr pair shown):

| # | Tag | Label [V] | Accel | Label ptr | cfg key / global | Values / range |
|---|---|---|---|---|---|---|
| 1 | 0 | (title) | - | `2224/2226` | - | title bar |
| 2 | 1(spin) | `~Firing Delay:` [1277] | F | `2228/222a` | `FIRE_DELAY` (id 0) | 0-500, default 100 |
| 3 | 1(spin) | `~Hardware Delay:` [1278] | H | `222c/222e` | (id 1) Hardware Delay | int (no v1.5 cfg key; `04` §4b lists it). **[M]** |
| 4 | 1(spin) | `~Mouse Rate:` [1363] | M | `2238/223a` | `MOUSE_RATE` (id 3) | .5-5, default .5 (cfg `%.2lf`) |
| 5 | 1(spin) | `Falling ~Delay:` [1366] | D | `223c/223e` | `FALLING_DELAY` (id 7) | 0-1000, default 10 |
| 6 | 1(spin) | `~Joystick Rate:` [1364] | J | `2240/2242` | (id 5) Joystick Rate | int. **[M]** |
| 7 | 1(spin) | `Joystick ~Threshold:` [1365] | T | `2244/2246` | (id 6) Joystick Threshold | int. **[M]** |
| 8 | 1(spin) | (id 4 field) | - | `2248/224a` | (id 4) | int. label ptr `2248/224a`; matches one of Mouse/Joystick group. **[I]** |
| 9 | 1(spin) | (id 2 field) | - | `2230/2232` | (id 2) | int. **[I]** |
| 10 | 5 | `~Pointer:` [1362] | P | `2158/215a` | `POINTER` -> `DAT_5f38_ef46` | `None` / `Mouse` [1360] / `Joystick` [1361] (default Mouse) |

The remaining Hardware-submenu items - `~Bios Keyboard` [1274], `~Small Memory` [1275],
`~Mouse Enabled` [1276], `~Calibrate Joystick` [1367], `~Fast Computers` [1368] - are
**toggles/actions in the submenu LIST** (SubMenu engine), not in the `FUN_4891_01e8`
numeric panel (the decompile has no checkbox/`2f39` for them). **[CODE]** the panel is
exactly 9 spinners + 1 Pointer selector. So Hardware splits: list-level toggles +
a numeric sub-panel.

| Tag | Label [V] | Accel | cfg key | Values |
|---|---|---|---|---|
| 5 | `~Bios Keyboard` [1274] | B | `BIOS_KEYBOARD` | On/Off (default OFF) |
| 5 | `~Small Memory` [1275] | S | `LOWMEM` | On/Off (default OFF) |
| 5 | `~Mouse Enabled` [1276] | M | (no cfg key; runtime) | On/Off |
| 0 | `~Calibrate Joystick` [1367] | C | action | opens Calibrate dialog (§13) |
| 5 | `~Fast Computers` [1368] | F | `FAST_COMPUTERS` | On/Off (default OFF) |

### 2c. Economics submenu - `~Economics...`

- **Title**: `Economics` **[I]**.

| Tag | Label [V] | Accel | cfg key / global | Values |
|---|---|---|---|---|
| 2 | `~Interest Rate:` [1279] | I | `INTEREST_RATE` (`DAT_5f38_5190`, dbl, dflt .05) | 0-.30 |
| 2 | `~Cash at Start:` [1280] | C | `INITIAL_CASH` (`%ld`, dflt 0) | $0-$1,000,000 |
| 5 | `Computers ~Buy` [1281] | B | `COMPUTERS_BUY` | On/Off (default ON) |
| 5 | `~Free Market` [1282] | F | `FREE_MARKET` | On/Off (default OFF); writes `scorch.mkt` |
| 8 | `~Scoring Mode:` [1283] | S | `SCORING` (`DAT_5f38_5148`) | `Basic`(0) [1240] / `Standard`(1) / `Greedy`(2) [1241]. **[CODE]** enum 0/1/2=BASIC/STANDARD/GREEDY proven 3 ways (`13...:27-31`), default 1=STANDARD. `Standard` [V 1254]. |

NOTE: `Erratic` [1242] and `Random` [1243] appear adjacent in the label block but those
are wall/AI-buy values, NOT `~Scoring Mode:` values. `SCORING` is exactly Basic/Standard/
Greedy. The `Basic/Greedy/Erratic/Random` cluster is the **AI buy-behavior** pool. **[I]**.

### 2d. Landscape submenu - `~Landscape...` (weather folded in)

- **Title**: `Landscape` **[I]**.

| Tag | Label [V] | Accel | cfg key / global | Values |
|---|---|---|---|---|
| 2 | `~Bumpiness:` [1284] | B | `LAND1` (dflt 20) | 0-100. LAND1=Bumpiness is **[I]** positional (`03...:243`). |
| 2 | `S~lope:` [1285] | L | `LAND2` (dflt 20) | 0-100. LAND2=Slope **[I]**. ("Slope" is not a binary string; label `S~lope:` is.) |
| 5 | `~Flatten Peaks` [1286] | F | `FLATLAND` | On/Off (default OFF) |
| 5 | `~Random Land` [1287] | R | `RANDOM_LAND` | On/Off (default OFF); overrides Bumpiness/Slope/Flatten |
| 8 | `~Sky:` [1293] | S | `SKY` | `Plain`[1374]/`Shaded`[1375]/`Stars`[1376]/`Storm`[1377]/`Sunset`[1378]/`Black`[1379]/`Cavern`[1437] + `Random`. cfg enum PLAIN/STORMY/STARS/SHADED/SUNSET/CAVERN/BLACK/RANDOM (default RANDOM). NOTE display `Storm` vs cfg `STORMY`; `Cavern` is the cfg `CAVERN` display. **[I]** on exact display<->cfg pairing of Storm/Stormy. |
| 2 | `~Max. Wind:` [1294] | M | `MAX_WIND` (default 200) | 0-500; 0 disables wind |
| 5 | `~Changing Wind` [1295] | C | `CHANGING_WIND` | On/Off (default OFF) |
| 2 | `@Percent Scanned Mountains:` | - | `MTN_PERCENT` (`%f`, dflt 20) | 0-100. Label has `@` icon-escape prefix [M], not a `~` accel. |

`Extra Dirt` and `Suspend Dirt` may render here or under Physics; see §4f note.

### 2e. Physics submenu - `Ph~ysics...`

- **Title**: `Physics` **[I]**. Header `Walls` [V 1413] appears in this region.

| Tag | Label [V] | Accel | cfg key / global | Values |
|---|---|---|---|---|
| 2 | `~Air Viscosity:` [1288] | A | `AIR_VISCOSITY` (dflt 0) | 0-20 |
| 2 | `~Gravity:` [1289] | G | `GRAVITY` (dbl, dflt .2) | .05-10 |
| 2 | `~Borders Extend:` [1290] | B | `EDGES_EXTEND` (dflt 75) | 0-10000 |
| 8 | `~Effect of Walls:` [1291] | E | `ELASTIC` (`DAT_5f38_5156`, dflt 0=NONE) | see §6 wall enum |
| 2 | `~Suspend Dirt:` [1292] | S | `SUSPEND_DIRT` (dflt 0) | 0-100 (% chance/shot all dirt falls) |

Wall enum values (tag-8 cycle), cfg `ELASTIC` index order 0-7 (`13...:33`):
`None`(0)/`Concrete`(1)[1248]/`Padded`(2)[1245]/`Rubber`(3)[1246]/`Spring`(4)[1247]/
`Wrap-around`(5)[1244]/`Random`(6)/`Erratic`(7)[1242]. cfg tokens NONE/CONCRETE/PADDED/
RUBBER/SPRING/WRAP/RANDOM/ERRATIC. NOTE display `Wrap-around` vs cfg token `WRAP`. **[I]**
that the 8 display labels map index-for-index to the cfg order; only the value pool is [V].
Colour key [M] (`SCORCH.DOC:L1948`): Gray=None, White=Concrete, Green=Padded, Red=Rubber,
Cyan=Spring, Yellow=Wrap-around.

### 2f. Play Options submenu - `Play Op~tions...`

- **Title**: `Play Options` **[I]**.

| Tag | Label [V] | Accel | cfg key / global | Values |
|---|---|---|---|---|
| 8 | `~Mode:` [1370] | M | `PLAY_MODE` (`DAT_5f38_5188`, dflt 0) | `Sequential`(0)[1257]/`Synchronous`(1)[1259]/`Simultaneous`(2)[1258]. **[CODE]** default 0. |
| 8 | `Play ~Order:` [1371] | O | `PLAY_ORDER` (`DAT_5f38_519c`, dflt 0) | `Random`(0)[1243]/`Losers-First`(1)[1356]/`Winners-First`(2)[1357]/`Round-Robin`(3)[1358]. **[CODE]** default 0=Random. |
| 8 | `~Teams:` [1372] | T | `TEAM_MODE` (`DAT_5f38_50ea`, dflt 0) | `None`(0)[1345]/`Standard`(1)[1254]/`Corporate`(2)[1255]/`Vicious`(3)[1256]. **[CODE]** default 0=None. |
| 5 | `Status ~Bar` [1350] | B | `STATUS_BAR` | On/Off (default OFF). Toggles §5b status bar. |
| 5 | `~Icon Bar` [1351] | I | (no cfg key) | On/Off. Toggles §5a top bar. **[M]** behavior. |
| 8 | `Ta~lking Tanks:` [1296] | L | `TALKING_TANKS` | cfg enum OFF/COMPUTERS/ALL (default OFF). Display: `Computers`[1359] is the COMPUTERS value; Off/All [I]. |
| 2 | `Talk ~Probability:` [1369] | P | `TALK_PROBABILITY` (dflt 100) | 0-100 (% chance a tank speaks before firing) |
| 2 | `~Attack File:` [1297] | A | `ATTACK_COMMENTS` (dflt `talk1.cfg`) | filename text |
| 2 | `~Die File:` [1298] | D | `DIE_COMMENTS` (dflt `talk2.cfg`) | filename text |
| 0/8 | `~Language` [1349] | L | (no cfg key) | selector. **[M]** behavior undocumented. |
| 5 | `~Hostile Environment` [1348] | H | `HOSTILE_ENVIRONMENT` | On/Off (default ON). OFF = sky attacks do no damage. |
| 5 | `Tanks ~Fall` [1299] | F | `FALLING_TANKS` | On/Off (default ON) |
| 5 | `~Impact Damage` [1300] | I | `DAMAGE_TANKS_ON_IMPACT` | On/Off (default ON). ARCHAIC; cfg-only per `03...:188`. **[I]** it renders in a normal menu. |
| 5 | `~Tunneling` [1303] | T | `TUNNELLING` (double-L in v1.5) | On/Off (default ON) |
| 5 | `Trace ~Paths` [1305] | P | `TRACE` | On/Off (default OFF) |
| 8 | `~Scale:` [1304] | S | `EXPLOSION_SCALE` | `Normal`[1251]/`Medium`[1252]/`Large`[1253] (cfg NORMAL/MEDIUM/LARGE, default NORMAL) |
| 5 | `~Extra Dirt` [1306] | E | `EXTRA_DIRT` | On/Off (default OFF) |
| 5 | `~Useless Items` [1307] | U | `USELESS_ITEMS` | On/Off (default OFF). OFF hides no-effect items from Buy. |

**FLAG [I]** (catalog 04 §4f, restated): exact submenu PLACEMENT of Talking Tanks, Tanks
Fall, Impact Damage, Trace, Scale, Extra Dirt, Useless Items, Tunneling is soft - the
flat label table has no structural delimiter. The cfg keys are certain; which submenu
each renders in is inferred from accelerator clustering. The port MAY group them as above.

### 2g. Weapons submenu - `~Weapons...`

Enables/disables individual weapons + defenses, plus Arms Level and Bomb Icon.

| Tag | Label [V] | Accel | cfg key / global | Values |
|---|---|---|---|---|
| 2 | `~Arms Level:` [1301] | A | `ARMS` (`DAT_5f38_518a`, dflt 4) | 0-4. Item buyable iff `item.arms_req <= ARMS` (`13...:4.1`). 0=fewest. |
| 8 | `~Bomb Icon:` [1302] | B | `BOMB_ICON` | cfg enum INVISIBLE/SMALL/BIG (default BIG). Display labels present: `Small`[1249]/`Invisible`[1250]/`Big`(cfg-only, no display string). **[I]** that the field cycles exactly {Invisible, Small, Big}; `Normal/Medium/Large/Standard`[1251-1254] are EXPLOSION_SCALE/other values, NOT bomb-icon. |
| 5 (xN) | one toggle per weapon/defense | (per name) | per-item enable flag | On/Off per weapon name |

Per-weapon enable list: one checkbox per entry in the weapon-name table
(`strings_clean.txt:1160-1217`), e.g. `Baby Missile`, `Missile`, `Nuke`, `MIRV`,
`Funky Bomb`, `Death's Head`, `Napalm`, `Roller`, `Riot Bomb`, `Digger`, `Sandhog`,
`Dirt Clod`, `Liquid Dirt`, `Earth Disrupter`, `Laser`, plus defenses `Parachute`,
`Battery`, `Mag Deflector`, `Shield`, `Force Shield`, `Heavy Shield`, `Super Mag`,
`Patriot Missiles`, `Auto Defense`, `Fuel Tank`, `Contact Trigger`. The exact set and
their order = the full weapons catalog (`01_weapons.md`/`02_defenses.md`). Each row is a
toggle binding to that item's enabled flag. **[I]** that the submenu lists every name with
a checkbox (manual: weapons can be individually disabled).

---

## 3. TANK INITIALIZATION PANEL (player setup, per player)

- **Screen**: Tank Initialization Panel (repeats once per player). `Player` [V 1310] is
  the per-player title prefix.
- **Builder**: `FUN_44ed_1870` (44ed:1870). Called by new-game driver `FUN_33a1_001d`.
- **Title**: `Identify Tank` [V 1385] is the most likely title string (referenced near
  this flow). Catalog calls it "Tank Initialization Panel" [M]. **[I]** between the two.
- **Modal behavior**: `dialog[5]=1` and `dialog[6]=1` set (`FUN_44ed_1870.c:138-139`) =>
  **modal/no-cancel and non-movable**: Esc and click-outside do NOT dismiss. Exit via
  `~Done`. Keyboard mode forced to 1 during the run (`:140` `FUN_31e6_0039(1)`).
- **[CODE]** widget mix (`FUN_44ed_1870.c:54-68`): `2a9b`x9 (one label + the 8 type
  radios/labels), **`2cd1`x2** (two numeric edits, see below), then layout `36db`,
  runner `045d`, teardown `024c`.

> CORRECTION to catalog 04/17: the catalog claims one `2cd1` (Name). The decompile has
> **two** `2cd1` calls. First (`:55`) binds value `(double)DAT_5f38_50d4` with max
> `_DAT_5f38_6380`/min `_DAT_5f38_636c` step 1.0 - this is a **player-index/count
> numeric**, label ptr `2130/2132`. Second (`:58`) binds `(double)DAT_5f38_5160` (rounds)
> max/min `633c/634c` - a **rounds numeric**, label `2134/2136`. The **Name text field**
> is among the `2a9b` group OR is one of these `2cd1` in text mode; the digit/charset
> string `s_8_0123456789` cited by catalog 17 (`8 0123456789`) is the name-field input
> validator. **[I]**: name field = a `2cd1`-built edit running the `FUN_4f19_43c2` line
> editor with the `8 0123456789`-plus-letters charset. Treat as a text field, max length
> ~8 (the `8` prefix), allowing letters + digits + space.

Widgets (verbatim labels, types per the 8-radio group):

| # | Tag | Label [V] | Accel | Binding / values |
|---|---|---|---|---|
| 1 | 5 | `~Computer` [1311] / `~Person` [1312] | C / P | Player-type toggle. TAB switches (manual). Stored in player `+0x22` (AI class; 0=human). |
| 2 | 2(text) | `Name` [1313] / `~Name` [1314] | N | Text field. Charset `8 0123456789` + letters + space; max ~8. Stores player name. |
| 3 | 1 | `~Type` [1315] | T | Selects the computer-type radio group (only when type=Computer). |
| 4 | 8 | computer-type radio group (8 cells) | (per cell) | Stores AI type into player `+0x22`. Labels [V 1230-1237], display names [V 1220-1227]: |
| | | `~Moron`/`Moron` (0) | M | weakest (manual L182) |
| | | `S~hooter`/`Shooter` (1) | H | |
| | | `~Poolshark`/`Poolshark` (2) | P | exploits RUBBER walls |
| | | `~Tosser`/`Tosser` (3) | T | |
| | | `~Chooser`/`Chooser` (4) | C | |
| | | `~Spoiler`/`Spoiler` (5) | S | |
| | | `C~yborg`/`Cyborg` (6) | Y | |
| | | `~Unknown`/`Unknown` (7) | U | |
| 5 | 4 | Tank-icon strip (bottom) | - | Graphical tank-icon selector. Sub-builder `FUN_44ed_1789` (icon button-grid). One icon (Triple-turreted) is Computer-only + registered-only [M]. Icons w/o wheels can't move [M]. |
| 6 | 0 | `~Done` [1342] | D | Default button = confirm this player (ENTER equivalent). |

`Sentient` [1228] / `Sentient?` [1229] exist in the label block with NO `~`-accelerator
and no manual entry. **[I]**: hidden/highest AI tiers, likely not in the visible 8-radio
group. Do not add to the radio group unless reproducing hidden behavior.

### 3.1 Simultaneous-mode 6-key bind block (on this panel, for humans)

Built INSIDE the Inventory builder when `PLAY_MODE==Simultaneous` (`5188==1`), via 6
`FUN_4f19_333b` frame widgets (`FUN_3014_14cb.c:135-149`), stored `DAT_5f38_d08e[0..5]`.
**[CODE]** the 6 keys map to player struct `DAT_5f38_e2c8[player*0xc + i]`, i=0..5.

Six unique keys (manual L262-268; order [M]): clockwise turret, counter-clockwise turret,
power up, power down, fire, change-weapon. Each key MUST be unique. The frames (`333b`,
tag 0xA) each capture one keypress. Default accel set to `0x73` (`:149`).

---

## 4. SHOP / BUY SCREEN

- **Screen**: Buy / Shop (between rounds, and at start if INITIAL_CASH>0).
- **Builders**: orchestrator `FUN_1dbc_1aa8` (1dbc:1aa8) + widget builder
  `FUN_1dbc_1536` (1dbc:1536). Orchestrator from round transition `FUN_1dbc_01ca`.
- **Title**: `Weapons` [V 1340] is the active category header rendered as the dialog
  title slot (`FUN_1dbc_1536.c:21-22`, title ptr `0x124d`). Category headers cycle.
- **Modal behavior**: `dialog[0xc]=1`, `dialog[0xe]=0` (`FUN_1dbc_1536.c:19-20`). Runner
  `045d` mode 0 (`FUN_1dbc_1aa8.c:94`). Baseline Esc/click-outside cancel.

### 4.1 Orchestrator draw (`FUN_1dbc_1aa8`) - chrome, not widgets

[CODE] The orchestrator sets up a 20-entry palette (`:26-46`), then draws static text:
- Cash readout: `Cash` label [V 1238] at ptr `20c0/20c2` (`:71`), then `$%ld` value at
  ptr `20bc/20be` (`:75`). Global cash from player record. (`$%s`/`$%ld` price format [V].)
- Rounds-remaining line (`:78-86`): if `MAXROUNDS-round==1` -> `1 round remains`
  [V 1338] (ptr `2268/226a`); else `%s rounds remain` [V 1337] (ptr `2264/2266`).
- Item grid background cells laid out in a loop (`:49-65`), up to 0x2c (44) rows,
  geometry `cac6`/`cac8` arrays.

### 4.2 Widget list (`FUN_1dbc_1536`) - [CODE] exact order

| # | Tag | Label [V] | Accel | id | Binding / values |
|---|---|---|---|---|---|
| 1 | 9 | (item-row anchor) | - | 0xffff | `FUN_4f19_2862` spacer/anchor for the item rows (`:28`). |
| 2 | 6 | (vertical scroll slider) | - | 0x100 | `FUN_4f19_3dfa` value-array `cba2`, max=`iVar3` clamped 0xf0 (`:34`). Scrolls the item list. `DAT_5f38_cab2`. |
| 3 | 9 | (spacer) | - | (anchors slider) | `2862` tag-9 (`:40`). |
| 4 | 1 | `Cash` value cell | - | 0x101 | `2a9b` `DAT_5f38_caae`, ptr `1521`, value glyph `0xfffd` (`:42`). |
| 5 | 1 | stock/qty cell | - | 0x102 | `2a9b` `DAT_5f38_cab0`, ptr `1521`, value glyph `0xfffc` (`:46`). |
| 6 | 9 | header glyph `0x14f` | - | 0xfffe | `2862` column-header anchor (`:54`). |
| 7 | 9 | header glyph `0x147` | - | 0xffff | `2862` (`:56`). |
| 8 | 9 | header glyph `0x148` | - | 0xfffb | `2862` (`:58`). |
| 9 | 9 | header glyph `0x150` | - | 0xfffa | `2862` (`:60`). |
| 10 | 1 | `~Inventory` [1398] | I | (action) | `2a9b` `local_c[0]`, ptr `2320/2322` (`:68`). Opens Inventory panel (§6). |
| 11 | 1 | `~Update` [1382] / `Update` [1383] | U | (action) | `2a9b` `local_c[1]`, ptr `2360/2362` (`:71`). Applies purchase. |
| 12 | 1 | `~Done` [1342] | D | (default) | `2a9b` `local_c[2]`, ptr `2278/227a` (`:74`). Leaves shop. |
| 13 | 7 | (scrollbar custom) | - | - | `FUN_4f19_298b` `:89`. Owner-draw scrollbar for the grid. |

Each visible item ROW shows (manual + headers [V]):
`Description` [V 1389] | `Amount in stock` [V 1390] | `Cash` [V 1238] (your cash) |
`$%s`/`$price` [V]. The four `0x14f/0x147/0x148/0x150` header glyphs are the column
header positions. The category tabs cycle through (verbatim headers):
`Weapons`[1340] | `Shields`[1399] | `Fuel`[1384] | `~Guidance`[1388] | `~Triggers`[1387]
| `~Parachutes`[1386] | `~Batteries:`[1205] | `Miscellaneous`[1341]. `Max`[M only - not a
binary string this pass] = buy-max; **[I]** since no `Max` literal was found, treat
buy-max as right-click-to-max on the qty, not a labelled button.

Buy action (`FUN_1dbc_0364`, `13...:4.2`): gate on ARMS-availability flag; check
affordability; debit cash (negated price); `inventory += bundle_size`; cap 99; bump
FREE_MARKET demand tally (price does NOT change immediately). Can't-afford or full -> beep.

---

## 5. SELL EQUIPMENT

- **Screen**: `Sell Equipment` [V 1393].
- **Builder**: `FUN_40f5_0350` (40f5:0350). From inventory-click dispatcher
  `FUN_4755_07db`. Sets `DAT_5f38_ec6e=1` (quantity), `ec76`=item, `ec78/ec7a`=player.
- **Title**: ptr `0x23f` (`FUN_40f5_0350.c:22`) = `Sell Equipment` [V].
- **Modal behavior**: baseline. On Accept (`DAT_5f38_ec70 != 0`, `:47`) the sale commits
  via `FUN_1dbc_05f0`/`FUN_1dbc_2aee`; if the item count drops below 1 and a flag is set,
  clears player `+0x28`.

[CODE] widget order (`FUN_40f5_0350.c:25-44`):

| # | Tag | Label [V] | Accel | id | Binding / values |
|---|---|---|---|---|---|
| 1 | 0 | (Offer label/button) | - | `ec72` | `2577` (`:25`). `Offer` [V 1392] = price offered. |
| 2 | 0 | (Accept/Reject pair part) | - | `ec74` | `2577` (`:26`). |
| 3 | 0 | (button) | - | - | `2577` (`:28`) after a `FUN_1000_5754` format. |
| 4 | 2 | `~Quantity to sell:` [1391] | Q | `ec6c` | `2cd1` spinner (`:29`). label ptr `2344/2346`. value = current inventory of the item (`player+0xb2[item]`); min 1.0, step 1.0. |
| 5 | 1 | (label) | - | - | `2a9b` (`:34`). |
| 6 | 1 | (label) | - | - | `2a9b` (`:35`). |
| 7 | 9 | (spacer) | - | - | `2862` (`:36`). |
| 8 | 9 | (spacer) | - | - | `2862` (`:37`). |

Then layout `36db`/`019c`/`2c62`x4, `4808` (distribute; sets the default = Accept),
runner `045d`, teardown `024c`. The two action buttons:
- `~Accept` [V 1394] (A) - commits the sale; **default button** (Enter).
- `~Reject` [V 1395] (R) - cancels the sale.

`Offer` [1392] is the offered sell-back price (manual: 0.80 x live price per prior
catalogs, **[M]**). Quantity spinner clamps 1..owned.

---

## 6. INVENTORY / WEAPON-LOADOUT PANEL

- **Screen**: `Inventory` [V 1355] (key `i`; also at player setup as loadout).
- **Builders**: widget builder `FUN_3014_14cb` (3014:14cb) + two runners:
  `FUN_3014_0cee` (player-setup loadout) and `FUN_3014_10bd` (in-round `i` key).
- **Title**: ptr `0x330` (`FUN_3014_14cb.c:153`). Inventory [V].
- **Modal behavior**: `dialog[0xa]=1` (`:25`) = modal. The panel is built as **two
  stacked dialog objects**: `DAT_5f38_d0a0` (main) + `DAT_5f38_d0a4` (the Simultaneous
  key-bind sub-dialog, only when `5188==1`). Runner `045d` mode arg differs: 0 for setup
  (`FUN_3014_0cee.c:59`), 1 for in-round (`FUN_3014_10bd.c:53`).

[CODE] `FUN_3014_14cb` builds, gated by `param_1` (0=setup full UI, 1=in-round view,
2=adopted/reused):

| # | Tag | Label [V] | Accel | global | Binding / values |
|---|---|---|---|---|---|
| 1 | 6 | (arms-level scroll) | - | `d09c` | `3dfa` value `DAT_5f38_4fe2`, label ptr `501d` (`:35`). Arms-level scroll. |
| 2 | 1 | `~Done` [1342] | D | `d088` | `2a9b` default button, ptr `2278/227a` (`:51`). |
| 3 | 9 | (Done anchor) | - | (`d088`) | `2862` (`:59`). |
| 4 | 9 | (arms-scroll anchor) | - | (`d09c`) | `2862` (`:61`). |
| 5 | 6 | (weapon-list scroll) | - | `d09a` | `3dfa` value `DAT_5f38_4fe0`, label ptr `501e` (`:78`). Scrolls weapon list; last cell disabled if `d0ac==1` and no ammo (`:70-72`). |
| 6 | 8 | weapon-icon array (8 cells) | (per cell) | `d08c` | `3a81` 8-cell icon group, labels `DAT_5f38_4fe6`, default `DAT_5f38_4fe4` (`:101`). Selected weapon -> `*DAT_5f38_5182` (player current weapon). |

In-round mode (param_1==1) ADDS:
- `4` Guidance icon-strip `d09e` (`FUN_4f19_30be`, label ptr `5021`, `:132`), values from
  player `[0x5b]/[0x5c]`. Shows guidance options.
- If `PLAY_MODE==Simultaneous` (`5188==1`): 6 `333b` frame widgets `d08e[0..5]` (`:144`)
  = the 6-key bind block (§3.1), each binding `DAT_5f38_e2c8[player*0xc+i]`.

Layout `36db`+`019c`. The panel lists owned items by category with counts (manual).
`Identify Tank` [V 1385] may be a related action (catalog). Weapon-change in-round
resets fire state and reloads the active-weapon record (`FUN_3014_10bd.c:94-110`).

---

## 7. TANK CONTROL PANEL

- **Screen**: Tank Control Panel (key `t`, or click the player name). NOT available in
  Simultaneous mode (`SCORCH.DOC:L2246`).
- **Builder**: `FUN_27a8_0930` (27a8:0930). Run by per-turn loop via `FUN_33a1_0f25`.
  Ends by calling fire/launch `FUN_4912_0465` (`:134`).
- **Title**: ptr `0x23e` (`FUN_27a8_0930.c:41`). The title string is in the data image;
  catalog calls this the Tank Control Panel [M].
- **Modal behavior**: `dialog[0xc]=1` (`:42`), `dialog[5]=1` and `dialog[6]=1` (`:138-139`)
  => **modal/no-cancel, non-movable**. Exit only via an explicit button (Launch/Engage/
  Quit). Sets modal ctx `DAT_5f38_5108`.
- **Two layouts** keyed on `DAT_5f38_5108` (`:46`): `==0` sequential build (full panel);
  `!=0` Simultaneous-aim variant (only weapon + a button). [CODE].

[CODE] widget mix (sequential, `DAT_5f38_5108==0`): `2577`x4, `26c2`x4, `2f39`x1,
`30be`x1, `3dfa`x2, layout `36db`/`2c62`, runner `045d` mode 1.

Widget list (sequential), labels [V] from `strings_clean.txt`:

| # | Tag | Label [V] | Accel | global | Binding / values |
|---|---|---|---|---|---|
| 1 | 0 | (button, ptr `227c/227e`) | - | `ce40` | `2577` (`:47`). |
| 2 | 0(default) | (button, ptr `2038/203a`) | - | `ce4a` | `26c2` default flag=1 (`:52`). |
| 3 | 0(default) | (button `%s: %d` fmt, ptr `2330/2332`) | - | `ce46` | `26c2` flag=2 (`:72`). Shows a weapon/count `%s: %d`. |
| 4 | 5 | `Guidance`[1346] / `~Guidance`[1388] | G | `ce42` | `2f39` checkbox/toggle (`:87`). Bound to player `+0x2a` (guidance). `None`[1345] when off. |
| 5 | 4 | `Shields`[1399] / shield icon | - | `ce44` | `30be` icon-strip (`:91`), accel forced `0x76` (v). Bound to player `+0x2c` (shield/trigger sel). |
| 6 | 0 | (button, ptr `2338/233a`) | - | - | `2577` (`:95`). |
| 7 | 6 | Power slider | - | `ce3c` | `3dfa` value-array `0x1be6`, value = player `+0x9a` minus base (`:97`). `Remaining Power:`[1343]. |
| 8 | 6 | Batteries slider | - | `ce3e` | `3dfa` value-array `0x1bfe`, value `_DAT_5f38_e1de` (`:104`). `~Batteries:`[1205]. |
| 9 | 0(default) | (button, ptr `2394/2396`) | - | `ce3a` | `26c2` flag=4 (`:110`). |
| 10 | 0(default) | (button, ptr `228c/228e`) | - | `ce48` | `26c2` flag=3 (`:113`). |

The verbatim button/label pool for this panel (`strings_clean.txt`, [V]):
`Remaining Power:`[1343], `Energy Left`[1344] / `~Energy Left`[1409], `None`[1345],
`Guidance`[1346], `~Fuel Remaining:`[1347], `~Parachutes`[1386], `~Triggers`[1387],
`~Guidance`[1388], `~Launch`[1410], `~Batteries:`[1205], `Shields`[1399],
`Engage`[1401], `~Quit`[1402].

Field/value bindings [V from labels, [I] on which `ce` widget renders which]:
- `Remaining Power:` -> power slider `ce3c` (player `+0x9a`). Range 0..max (1000 full).
- `~Energy Left` / `Energy Left` -> energy/health display.
- `~Fuel Remaining:` -> fuel value (player fuel field).
- `Guidance` / `~Guidance` (None when none) -> guidance toggle `ce42` (player `+0x2a`).
- `~Parachutes` -> parachute count/toggle.
- `~Triggers` -> contact-trigger count/toggle.
- `~Batteries:` -> battery slider `ce3e`.
- `Shields` -> shield icon-strip `ce44` (player `+0x2c`).
- `~Launch` -> fire the selected weapon (default action -> `FUN_4912_0465`).
- `Engage` -> commit aim / engage (one of the `26c2` defaults).
- `~Quit` -> leave the panel without firing.

> CORRECTION to catalog 04 §5c: `~Go` is listed there but **no `~Go` string exists** in
> the binary label block (verified this pass). The exit/commit buttons that DO exist are
> `~Launch`, `Engage`, `~Quit`. Bind those; **do NOT add a `~Go` button** unless a third
> source produces it. The 4 `26c2` default-buttons (`ce4a`/`ce46`/`ce3a`/`ce48`) carry
> flags 1/2/4/3; map them to Launch/weapon/Engage/Quit by label-ptr [I].

### 7.1 Battery-discharge dialog

- Prompt `Batteries to discharge:` [V 1400]. A numeric input (spinner) for how many
  batteries to discharge into power. Reached from the Batteries slider/button. Generic
  numeric input box (`FUN_4891_062b` two-spinner or `400b_033a`). **[I]** which builder.

---

## 8. IN-ROUND HUD AND STATUS BAR

### 8a. Top control bar (always present unless `~Icon Bar` off)

Drawn each turn (NOT a 4f19 dialog; direct-draw). Manual layout (`SCORCH.DOC:L360`) [M]:
```
[Power: 345      Angle: 35                Sprig              o 3 Dirt Clod]
```
Fields:
- `Power` [V 1316] - label + value `%s: %d` [V 1445]. 0..max (1000 full strength). `[M]`.
- `Angle` [V 1317] - label + value. 0..90 degrees. `[M]`.
- Current player name (e.g. `Sprig`) - from the player record.
- Far right: weapon icon (`@n` inline-icon escape) + weapon name + remaining count,
  rendered `%s %d %s` [V 1448] or weapon `%s: %d` [V].
- `Cash Left:` [V 1373] may appear in some HUD contexts.

Click on the player name = open the Tank Control Panel (§7). `NO KIBITZING!!` [V 1381]
is shown if a non-active player tries to act.

### 8b. Wind indicator (drawn in the sky, upper-right)

NOT on the bar. Word `Wind` [V 1318] + a left/right arrow + a speed number; or
`No Wind` [V 1319] if zero (`SCORCH.DOC:L376`) [M]. Bound to current-wind global
`DAT_5f38_515a` (set per round; max `MAX_WIND`).

### 8c. Status Bar (optional; `Status ~Bar` toggle, cfg `STATUS_BAR` default OFF)

Second line, only when enabled. Manual layout (`SCORCH.DOC:L394`) [M] - **NONE of these
bracket tokens are binary strings** (verified: no `Max`, `[batt]`, `[para]`, `[shlds]`,
`[guid]`, `[trig]`, `[fuel]` literals in the label block). Reproduce per manual [M]:
```
[Max: 1000  0 [batt]  0 [para]   0 [shlds] 0%   0 [guid]  0 [trig]  0 [fuel]
```
Left to right: `Max` (10x remaining power; 0=dead), battery count, parachute count,
shield count + % remaining, guidance count, contact-trigger count, fuel (fuel icon
omitted in 320x200). All [M]. In Simultaneous mode the top bar shows each tank's
power/weapon colour-coded and the status bar shows much less (`SCORCH.DOC:L2231`) [M].

`deployed` [V 1320] / `passive` [V 1321] are defense-state words shown for shields/parachutes.

---

## 9. SYSTEM MENU (Alt-S / F1)

- **Screen**: `System Menu` [V 1322].
- **Builder**: SubMenu engine (driver `FUN_3fbd_027b`). Item labels [V]; list geometry [I].
- **Modal behavior**: dropdown list; Esc closes the menu (returns to round). Items open
  confirm boxes or sub-dialogs.

Ordered items (verbatim):

| # | Tag | Label [V] | Accel | Action / confirm |
|---|---|---|---|---|
| 1 | 0 | `~Clear Screen` [1323] | C | Redraw the playfield (no confirm). |
| 2 | 0 | `~Mass Kill` [1324] | M | Confirm `Mass kill everyone?` [V 1336] -> kills all tanks. |
| 3 | 0 | `~Quit Game` [1325] | Q | Confirm `Do you want to quit?` [V 1334] -> quit to DOS. |
| 4 | 0 | `Reassign ~Players` [1327] (`Reassign Players` [1326]) | P | Re-open player setup (Tank Init) mid-game. |
| 5 | 0 | `Reassign ~Teams` [1328] | T | Opens Configure Teams dialog (§10). |
| 6 | 0 | `Save ~Game` [1329] | G | Opens Save Game dialog (§11). |
| 7 | 0 | `~Restore Game` [1330] | R | Opens Restore dialog (§11). |
| 8 | 0 | `~New Game` [1331] (`New ~Game` [1403]) | N | Confirm `Do you really want to restart the game?` [V 1335] -> restart. |

### 9.1 In-round confirm/retreat prompts (verbatim)

- Retreat: `Do you want to retreat?` [V 1332] with `~Yes` [V 1333]. **NOTE [I]**: `~No`
  is **NOT** in the binary (verified). The second option is Esc-cancel or a generic No;
  do NOT assume a `~No` label. Catalog 04 §5d's `~No` is unverified.
- Escalated retreat: `You seriously want to disgrace` [V 1419] / `and humiliate yourself`
  [V 1420] / `by retreating?` [V 1421] (three lines, one prompt).
- Round-count messages: `%s rounds remain` [V 1337], `1 round remains` [V 1338],
  `%d of %d rounds fought.` [V 1414].
- `Preparing Next Level...` [V 1380], `Initializing code... one moment.` [V 1309].

---

## 10. CONFIGURE TEAMS (System Menu -> Reassign Teams)

- **Screen**: `Configure Teams` [V 1396].
- **Builder**: `FUN_4a4c_0646` (4a4c:0646). Uses `Team %d` [V 1447] (`s_Team__d`). Called
  by team-setup driver `FUN_3014_00d2`.
- **Title**: `Configure Teams` [V].
- **Modal behavior**: baseline.
- Widgets (per `17_input_ui.md` §3.1): `2577`xN + `2862`xN (one button + team-id label
  per player over `1..DAT_5f38_50d4`), `2a9b` team-number spinner, `298b` scrollbar,
  layout `36db`/`2c62`x2/`019c`, runner `045d`, teardown `024c`.
- Labels [V]: `~Teams` [1617/1620/1625], `~Players` [1619/1621/1624], `T~ype`,
  `Team %d` [1447]. Each player row: player name + a `Team %d` assignment spinner.

---

## 11. SAVE / RESTORE GAME (bespoke, seg 5a21)

- **Screen**: `Save Game in Progress` [V 1429] / `Restore a Previous Game` [V 1430].
- **Builder**: `FUN_5a21_0003` (5a21:0003) + callbacks `FUN_5a21_09ae..0b84`. Bespoke
  file-picker (uses `FUN_4f19_4d75`/`_4fcb`/`_5c97`, NOT `FUN_4f19_00e2`). Save-vs-Restore
  is a mode parameter. Invoked via vtable from the System Menu.
- **Modal behavior**: file dialog; `~Cancel` exits.

Widgets / labels [V]:

| Tag | Label [V] | Accel | Binding |
|---|---|---|---|
| 2 | `~File:` [1422] | F | Filename text field. |
| 0 | `~Save` [1431] | S | (Save mode) write the save file. |
| 0 | `~Restore` [1432] | R | (Restore mode) load the save file. |
| 0 | `~Cancel` [1427] | C | Close without saving/loading. |
| 3 | file list | - | List of existing saves (`(of %d)` [V 1436] counter). |

Error/guard strings [V]: `Error Message` [1428]; `File "%s" exists.  Delete it?` [1423];
`File "%s" doesn't exist!` [1426]; `"%s" is not a saved game.` [1433];
`File "%s" was created by a different version.` [1434]; `Version` [1435];
`Error trying to rename file "%s" to "%s"!` [1424]; `Error trying to create file "%s"!`
[1425]; `Unable to open file "%s".` [1411].

---

## 12. PLAYER RANKINGS / TEAM RANKINGS / FINAL SCORING

- **Screen**: `Player Rankings` [V 1616], `Team Rankings` [V 1618], `Final Scoring`
  [V 1308]. Shown after each round (interim) and at game end (final).
- **Builder**: `FUN_3cc4_0983` (3cc4:0983). From round loop `FUN_33a1_05ee:49`. Sort
  `FUN_3cc4_0184`; comparator `FUN_3a16_0c71`. Sub-dialog `FUN_3cc4_18ef`.
- **Title** [CODE, ptrs read from decompile]:
  - Player interim: `s_Player_Rankings_5f38_6042` = `Player Rankings` (`:131`).
  - Player final (game end, `e342==5160`): ptr `0x6040` (`:122`) = `Final Scoring`-class.
  - Team interim: `s_Team_Rankings_5f38_6063` = `Team Rankings` (`:252`).
  - Team final: ptr `0x6062` (`:249`).
- **Modal behavior**: `dialog[0xc]=1` (`:116`). Interim screens chain into the post-round
  shop (`FUN_1dbc_01ca`, `:319`). Final screen is terminal. Built as one dialog for
  non-team, TWO stacked dialogs (`ec38` player + `ec3c` team) when `TEAM_MODE != 0`.

[CODE] Per-row widgets (loop over `DAT_5f38_50d4` players, ranked via index array
`DAT_5f38_ec10`):

| Tag | Content [V] | Binding |
|---|---|---|
| 0 | rank number `%d` (ptr `6052`) | `2577` (`:172`). Rank position. |
| 0 | player name | `2577` (`:173`), name from `d61e/d620[idx]`. |
| 0 | team name (if `TEAM_MODE!=0`) | `2577` (`:179`), team name. |
| 0 | win/survive count `%d` (ptr `6056`) | `2577` (`:185`), value `d614[idx]` (player `+0x94`). |
| 0 | net-worth cash `$%ld` (ptr `20bc/20be`) | `2577` (`:193`), value from `FUN_3a16_0819` (GREEDY net worth = cash + stock; else cash). |

Column headers / labels [V]: `Score` [1339], `Cash` [1238], `Rankings` [1239]. End-game
labels: `No Winner` [V 1354], `Thanks for registering!` [V 1412].

Interim screens add (`:209-224`):
- A continue button (ptr `2374/2376`) [V text not isolated; the "press to continue"].
- Rounds-remaining text: `1 round remains` [1338] or `%s rounds remain` [1337] (`:201-208`).
- `(of %d)` [V 1436] context.
- `~Players` button ptr `s__Players_5f38_6071` = `Players` [V 1619] for the team screen
  (`:275`), to toggle player<->team view.

Comparator gate (`FUN_3a16_0c71`, `13...:2.4`): non-GREEDY ranks by player `+0xac`
(score); GREEDY (`SCORING==2`) or tie ranks by net worth. Team comparator `FUN_4a4c_0de6`
ranks team records `DAT_5f38_e1ec` by field +4.

---

## 13. CALIBRATE JOYSTICK (bespoke, seg 1000)

- **Screen**: `Calibrate Joystick` [V 1415].
- **Builder**: `FUN_1000_05ef` (1000:05ef), caller `FUN_1000_27fe`. Bespoke direct-draw
  (not a dialog object). Reached from Hardware submenu `~Calibrate Joystick`.
- **Prompt** [V]: `Center joystick and press` [1416] / `the fire button.` [1417] /
  `(Press any key to cancel.)` [1418] (three lines).
- **Modal behavior**: waits for the joystick fire button; any key cancels. No widgets.

---

## 14. AUTOMATIC DEFENSE SYSTEM PROMPT

- **Screen**: `Automatic Defense System` [V 1408].
- **Builder**: `FUN_2fa0_041d` (2fa0:041d). Title = `s_Automatic_Defense_System` + 4
  (`FUN_2fa0_041d.c:32`). From in-round dispatch.
- **Modal behavior**: baseline. Widgets: `2577` (prompt/button), `2c62`, `019c`, runner
  `045d`, teardown `024c`. A confirm-style box for the auto-defense purchase/activation.

---

## 15. CHOOSE TARGET (inferred binding)

- **Screen**: `Choose Target` [V 1352].
- **Builder**: `FUN_1a69_0002` (1a69:0002) **[I]** - caller chain `FUN_38b5_0fe1` only;
  the `Choose Target` string is NOT referenced by any decompiled function (it is in the
  data-image label table). Confidence: medium.
- **Modal behavior**: a picker - click a tank (hit-test `FUN_2fa0_0091`) or press a digit
  key; stores target into player `+0xae/+0xb0` (ptr) and `+0x3a/+0x3c` (x/y). Widgets:
  `2577` (prompt), `36db`, `2c62`, `019c`, `17da`, custom loop.

---

## 16. GENERIC REUSED DIALOGS (confirm boxes, value editors)

These back several prompts above. Reproduce as small modal boxes.

| Builder | seg:off | Shape |
|---|---|---|
| `FUN_400b_012e` | 400b:012e | value-editor (dropdown + edit + Accept) |
| `FUN_400b_033a` | 400b:033a | single-line input/prompt (1 edit + 3 buttons) |
| `FUN_4891_062b` | 4891:062b | two-spinner numeric input (e.g. battery discharge) |
| `FUN_4c2f_0230` / `_0390` | 4c2f:0230 / 0390 | one-button message/confirm box |
| `FUN_2ff4_00ad` | 2ff4:00ad | `Thanks for registering!` message |

Confirm boxes use `~Yes` [V 1333] as the affirmative default. Generic error box uses
`Error Message` [V 1428]. Memory error: `Out of memory... needed %ld byte%s.` [V 1407];
`Internal Error... sorry!` [V 1406].

---

## 17. SCREEN INVENTORY (coverage checklist)

Covered, with builder bound:
1. Main Menu (Start/Players/Rounds + 7 submenu items + Save Changes) - §1
2. Sound submenu - §2a
3. Hardware submenu (+ `FUN_4891_01e8` numeric panel) - §2b
4. Economics submenu - §2c
5. Landscape submenu (weather folded in) - §2d
6. Physics submenu (+ wall enum) - §2e
7. Play Options submenu - §2f
8. Weapons submenu (Arms Level, Bomb Icon, per-weapon toggles) - §2g
9. Tank Initialization Panel (+ Simultaneous 6-key block) - §3
10. Shop / Buy - §4
11. Sell Equipment - §5
12. Inventory / loadout panel - §6
13. Tank Control Panel (+ battery-discharge) - §7
14. Top HUD bar + Wind + Status Bar - §8
15. System Menu (+ confirms/retreat) - §9
16. Configure Teams - §10
17. Save / Restore - §11
18. Player/Team Rankings + Final Scoring - §12
19. Calibrate Joystick - §13
20. Automatic Defense System - §14
21. Choose Target - §15
22. Generic confirm/value dialogs - §16

---

## 18. GAPS AND CORRECTIONS (what the port team MUST treat as soft)

1. **Main Menu builder body mismatch** [CODE]. `FUN_2276_00a5.c` is a timing/FP-init
   helper, not a widget builder. Main Menu structure is sourced from the label block,
   not this function. The SubMenu-engine list-render code was not isolated.
2. **Option submenu geometry** [I]. The six option submenus are SubMenu-engine
   data-table lists; only the Hardware numeric sub-panel (`FUN_4891_01e8`) is a confirmed
   4f19 dialog. Item labels/values are [V]; per-row screen positions are [I].
3. **`~Go` does not exist** (Tank Control Panel). Use `~Launch`/`Engage`/`~Quit`. Catalog
   04 §5c is wrong on this point (verified against the label block this pass).
4. **`~No` does not exist** (retreat/confirm). Only `~Yes` is a binary string. The
   negative path is Esc/cancel or a generic No; do not invent a `~No` label.
5. **Status Bar bracket tokens are manual-only** [M]. `Max`, `[batt]`, `[para]`,
   `[shlds]`, `[guid]`, `[trig]`, `[fuel]` are NOT binary strings; reproduce per
   `SCORCH.DOC` layout, not as verbatim labels.
6. **`Max` (buy-max) button** is not a binary string [I]. Treat shop buy-max as
   right-click-to-max, not a labelled `Max` button, unless a third source confirms.
7. **Tank Init has TWO `2cd1` numeric fields** [CODE], not one as the catalog stated;
   the Name text field's exact widget (which `2cd1`/`2a9b`) and max length (~8 from the
   `8 0123456789` charset) are [I].
8. **Enum value<->cfg-index mappings** are [V] on the value pool but [I] on index order
   for Sky (Storm/Stormy, Cavern), Flight Sounds (POS/VEL/OFF display), Talking Tanks
   (Off/Computers/All display), and Bomb Icon ({Invisible,Small,Big} subset). The
   default-byte-verified ones (SCORING, PLAY_MODE, PLAY_ORDER, TEAM_MODE, ELASTIC, ARMS)
   are [CODE]-solid via `13_rounds_scoring_shop.md` §0.
9. **`Sentient`/`Sentient?`** AI types exist with no accelerator and no manual entry [I];
   excluded from the visible 8-radio group.
10. **Choose Target builder** is caller-chain-only [I] (`FUN_1a69_0002`); medium confidence.
11. **Screen titles**: most title pointers are in the data image, not assigned in code;
    Rankings (`6040-6063`), Shop (`0x124d`), Sell (`0x23f`), Tank Control (`0x23e`),
    Tank Init (`0x90`/Identify Tank), Inventory (`0x330`), Hardware (`0x145`) ptrs were
    read; their resolved text comes from the label block by offset, not a clean symbol.
