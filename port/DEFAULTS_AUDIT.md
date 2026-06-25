# Scorched Earth v1.5 — New-Match DEFAULTS Audit (original vs Python port)

Static RE only. No binary was executed. Primary sources used:

- **Manual (PRIMARY):** `/home/user/Scorched Earth/1.5/SCORCH.DOC` (v1.5). Line cites below
  are into a control-byte-stripped copy that preserves line numbers; the same text is
  in `scorch-re/catalogs/SCORCH_clean.doc`.
- **Decompile (PRIMARY):** `/home/user/Scorched Earth/scorch-re/decompiles/FUN_*.c`.
- **Binary data segment (PRIMARY):** `/home/user/Scorched Earth/scorch-re/patched-binary/SCORCH_FP.EXE`,
  seg `5f38:0` -> file base `0x55d80` (verified mapping). Token strings read directly.
- **Port:** `/home/user/Scorched Earth/scorch-py/scorch/config.py`, `game.py`, `objects.py`,
  `screens.py`, `constants.py`.

Catalog files (`scorch-re/catalogs/03_config_schema.md`, `13_*`) are SECONDARY (RE working
notes); every load-bearing claim below was re-verified against the manual text, the decompile
`.c`, or the binary bytes.

---

## 0. Two sources of "the original default", and which one a fresh match uses

There is no standalone "set-defaults" function. The built-in defaults live **inline in the
`scorch.cfg` parser** `FUN_22a5_0005` (`/home/user/Scorched Earth/scorch-re/decompiles/FUN_22a5_0005.c`,
called by main `FUN_33a1_001d` per `_callgraph.tsv`). The key-lookup helper
`FUN_246a_00d4` returns a pointer to an **empty string** when a key is absent
(`FUN_246a_00d4.c:40-42`: loop exhausts -> `DAT_5f38_cc9e='\0'; return &DAT_5f38_cc9e`).
So for each key the parser does: look up value; if it does not match any token / is empty,
fall to the built-in default. That absent-key arm IS the no-`scorch.cfg` default
(exactly the `fix.bat` "reset the defaults automatically" behavior, manual L1718-1720).

For **most** keys the parser's absent default equals the manual's "Default" column. For
**four** boolean keys it does NOT (FLATLAND, RANDOM_LAND, USELESS_ITEMS, TUNNELLING).
Both are primary; they disagree. This audit reports the conflict and, for the port edit,
treats the **binary no-cfg path** as "the original's default for a fresh match" (that is
literally what the engine seeds when no cfg exists), while flagging the manual divergence.

Boolean token polarity is FACT, read from the binary: `DAT_5f38_20cc -> "On"`,
`DAT_5f38_20c8 -> "Off"`; `DAT_5f38_2104 -> "Medium"`, `DAT_5f38_2108 -> "Large"`.

The Tank Initialization Panel defaults (player type / AI / icon / team) are NOT in the
manual; they are decompile + data-segment facts (`FUN_3014_*`, `FUN_3a16_0320`).

---

## 1. Field-by-field table

Legend: cite "DOC:Lxxxx" = v1.5 manual; "F_xxx.c:n" = decompile; "bin" = data-segment byte.
Port cite is `file:line`. M = MATCH, X = MISMATCH.

| # | Field | Original default | Source (PRIMARY) | Port default | Port cite | Verdict |
|---|-------|------------------|------------------|--------------|-----------|---------|
| 1 | Number of players (MAXPLAYERS) | **2** (range 2-10) | DOC:L1658; `FUN_22a5_0005.c:30` (absent->2); `FUN_3a16_0320` loops `DAT_5f38_50d4` | `MAXPLAYERS = 2` | config.py:26 | **M** |
| 2 | Human vs computer split | **All players default Human**; user TABs each to Computer. No 1-human-rest-CPU preset | `FUN_3a16_0320.c:25` (`+0x22=0` for every player); panel type seed `DAT_5f38_500a=1`=Person (`FUN_3014_0cee.c:24,67`) | **P1 Human, players 2..N Computer** | screens.py:503 | **X** |
| 3 | Default computer AI type | **Tosser (4)**; panel AI selector seed `DAT_5f38_4fe4 = 3`, class = idx+1 = 4 | `FUN_3014_0cee.c:69-70`; `FUN_4f19_3a81.c:52`; bin `5f38:4fe4=3` | **Spoiler (6)** (`ai_index=5`, class=idx+1=6) | screens.py:505 | **X** |
| 4 | Number of rounds (MAXROUNDS) | **10** (range 1-1000) | DOC:L1661; `FUN_22a5_0005.c:40` (absent->10) | `MAXROUNDS = 10` | config.py:27 | **M** |
| 5 | Starting cash (INITIAL_CASH) | **$0** ($0-$1,000,000) | DOC:L1816; `FUN_22a5_0005.c:180` (absent->0) | `INITIAL_CASH = 0` | config.py:37 | **M** |
| 6 | Interest rate (INTEREST_RATE) | **.05** (0-.30) | DOC:L1808; `FUN_22a5_0005.c:165-174` (absent-> FP const = 0.05) | `INTEREST_RATE = 0.05` | config.py:38 | **M** |
| 7 | Wind on/off (MAX_WIND) | **200** (0-500; 0=no wind) | DOC:L1977; `FUN_22a5_0005.c:358`; `MAX_WIND_DEFAULT` bin `5f38:515c` | `MAX_WIND = 200` | config.py:45 | **M** |
| 8 | Changing wind (CHANGING_WIND) | **OFF** | DOC:L1980; `FUN_22a5_0005.c:370` (absent->0) | `CHANGING_WIND = "OFF"` | config.py:46 | **M** |
| 9 | Gravity (GRAVITY) | **.2** (.05-10) | DOC:L1887; `FUN_22a5_0005.c:245-252` (absent-> FP const = 0.2) | `GRAVITY = 0.2` | config.py:43 | **M** |
| 10 | Air viscosity (AIR_VISCOSITY) | **0** (0-20) | DOC:L1880; `FUN_22a5_0005.c` absent->0 | `AIR_VISCOSITY = 0` | config.py:44 | **M** |
| 11 | Sky type (SKY) | **RANDOM** | DOC:L1968; parser pre-init `5110=7` (=RANDOM, enum order) `FUN_22a5_0005.c:346-353` | `SKY = "RANDOM"` | config.py:59 | **M** |
| 12 | Hostile environment | **ON** (range OFF/ON) | DOC:L1985 | `HOSTILE_ENVIRONMENT = "ON"` | config.py:32 | **M** (see note A) |
| 13 | Landscape bumpiness (LAND1) | **20** (0-100) | DOC:L1991; `FUN_22a5_0005.c:390` (absent->0x14) | `LAND1 = 20` | config.py:52 | **M** |
| 14 | Landscape slope (LAND2) | **20** (0-100) | DOC:L1994; `FUN_22a5_0005.c:400` (absent->0x14) | `LAND2 = 20` | config.py:53 | **M** |
| 15 | Talking tanks (TALKING_TANKS) | **OFF** (OFF/COMPUTERS/ALL) | DOC:L2075; `FUN_22a5_0005.c:449` (3-way, absent->0) | `TALKING_TANKS = "OFF"` | config.py:77 | **M** |
| 16 | Sound (SOUND) | **ON** (manual). Engine global `502e`=0 -> PC speaker (audible) | DOC:L1693; sound-device selector, not a mute flag | `SOUND = "ON"` | config.py:74 | **M** |
| 17 | Computers buy (COMPUTERS_BUY) | **ON** | DOC:L1822; `FUN_22a5_0005.c:199-207` (absent->1) | `COMPUTERS_BUY = "ON"` | config.py:39 | **M** |
| 18 | Free market (FREE_MARKET) | **OFF** | DOC:L1828; `FUN_22a5_0005.c:216` (absent->0) | `FREE_MARKET = "OFF"` | config.py:40 | **M** |
| 19 | Scoring / randomness | **STANDARD** (BASIC/STANDARD/GREEDY) | DOC:L1848; static `5148=1` (token chain assigns only on match) | `SCORING = "STANDARD"` | config.py:41 | **M** |
| 20 | MAXPLAYERS ceiling | 10 (range 2-10) | DOC:L1658 | range not enforced in Config; menu uses 2-10 | screens.py (player setup) | **M** (range correct in UI) |
| 21 | Tank / team mode (TEAM_MODE) | **NONE** (NONE/STANDARD/CORPORATE/VICIOUS) | DOC:L2036; parser pre-init `50ea=0` | `TEAM_MODE = "NONE"` | config.py:31 | **M** |
| 22 | Default starting weapons (inventory) | slot 0 (Baby Missile) seeded **99** + infinite via fire-path guard; slots 1..47 **0** | `FUN_3a16_0320.c:31-39`; infinite: `FUN_38b5_1102.c:18-22`, refill `FUN_38b5_145b.c:17-18` | inventory `[0]*48` (slot 0 = 0), infinite via `has_ammo`/`consume` predicate | objects.py:104,128-135 | **X (cosmetic)** see note B |
| 23 | Per-weapon starting counts | Baby Missile 99 (constant, never decremented); all others 0 | `FUN_3a16_0320.c:31-39` | all 0; Baby Missile treated infinite | objects.py:104 | **X (cosmetic)** note B |
| 24 | Default tank icon | **index 3** (of 7); seed `DAT_5f38_4fe0=3` | `FUN_3014_14cb.c:78-80`; `FUN_3014_0cee.c:116-119`; bin `5f38:4fe0=3` | `player_index % (NUM_TANK_ICONS-1)` (P1=0, P2=1, ...) | screens.py:508 | **X** |

### Supplementary keys (also seeded at new match; not in the task's minimum list)
| Field | Original | Source | Port | Cite | Verdict |
|-------|----------|--------|------|------|---------|
| ARMS (arms level) | **4** (0-4) | DOC:L2124; static `518c=4`, `FUN_22a5_0005.c:522-530` | `ARMS = 4` | config.py:28 | M |
| PLAY_MODE | **Sequential** | DOC:L2023; pre-init `5188=0` | `"SEQUENTIAL"` | config.py:29 | M |
| PLAY_ORDER | **RANDOM** | DOC:L2048; pre-init `519c=0` | `"RANDOM"` | config.py:30 | M |
| EXPLOSION_SCALE | **NORMAL** | DOC:L2154; parser absent->0 (terminal else `FUN_22a5_0005.c:573`; "Medium"->1,"Large"->2) | `"NORMAL"` | config.py:35 | M |
| BOMB_ICON | **BIG** | DOC:L2135 | `"BIG"` | config.py:66 | M |
| SUSPEND_DIRT | **0** | DOC:L1890 | `SUSPEND_DIRT = 0` | config.py:57 | M |
| FALLING_TANKS (Tanks Fall) | **ON** | DOC:L1899 | `"ON"` | config.py:48 | M |
| EDGES_EXTEND (Borders Extend) | **75** | DOC:L1904; `FUN_22a5_0005.c:282` (=0x4b) | `EDGES_EXTEND = 75` | config.py:49 | M |
| MTN_PERCENT | **20** | DOC:L2008; `FUN_22a5_0005.c:424-429` | `MTN_PERCENT = 20.0` | config.py:56 | M |
| FALLING_DELAY | **10** | DOC:L? (Hardware); parser :156 | `FALLING_DELAY = 10` | config.py:64 | M |
| FIRE_DELAY | **100** | DOC (Hardware, coprocessor); parser :146 | `FIRE_DELAY = 100` | config.py:63 | M |
| STATUS_BAR | **OFF** | DOC:L2042 | `"OFF"` | config.py:65 | M |
| FAST_COMPUTERS | **OFF** | DOC:L2063 | `"OFF"` | config.py:68 | M |
| TALK_PROBABILITY | **100** | DOC:L2083; parser :456 | `100` | config.py:78 | M |
| ELASTIC (Effect of Walls) | **NONE** | DOC:L1921; static `5156=0`, parser only assigns on token match | `"NONE"` | config.py:47 | M |
| DAMAGE_TANKS_ON_IMPACT | **ON** | DOC:L2203 (archaic) | `"ON"` | config.py:50 | M |
| FLATLAND (Flatten Peaks) | manual **OFF** / **binary no-cfg ON(1)** | DOC:L1997 vs `FUN_22a5_0005.c:371-385` | `"OFF"` | config.py:54 | **X vs binary** note C |
| RANDOM_LAND | manual **OFF** / **binary no-cfg ON(1)** | DOC:L2001 vs `FUN_22a5_0005.c:546-560` | `"OFF"` | config.py:55 | **X vs binary** note C |
| USELESS_ITEMS | manual **OFF** / **binary no-cfg ON(1)** | DOC:L2185 vs `FUN_22a5_0005.c:597-605` | `"OFF"` | config.py:33 (USELESS_ITEMS) | **X vs binary** note C |
| TUNNELLING | manual **ON** / **binary no-cfg OFF(0)** | DOC:L2142 vs `FUN_22a5_0005.c:576-582` | `"ON"` | config.py:33 (TUNNELLING) | **X vs binary** note C |
| EXTRA_DIRT | **OFF** | DOC:L2178; parser :596 (absent->0) | `"OFF"` | config.py:58 | M |
| TRACE | **OFF** | DOC:L2167 | `"OFF"` | config.py:67 | M |

---

## 2. Notes

**Note A (HOSTILE_ENVIRONMENT).** Manual default = ON (DOC:L1985); port = ON (MATCH). The
parser's stored absent-default at `5172` is 0/OFF (`FUN_22a5_0005.c:412`), but the random-options
path `FUN_323a_07c4.c` overwrites `5172` with `rand()%2` at round start, so the parser literal
is not the effective value. Port = ON matches the manual's documented default and is the safe
choice. No port change needed.

**Note B (Baby Missile starting count = 99).** The original seeds `inventory[0]=99`
(`FUN_3a16_0320.c:31`) and NEVER decrements slot 0 when fired (`FUN_38b5_1102.c:18-22`: decrement
gated on `DAT_5f38_e344 != 0`), and force-refills slot 0 to 99 if you land on it empty
(`FUN_38b5_145b.c:17-18`). Net effect: infinite Baby Missiles, with a constant displayed count of 99.

The port leaves `inventory[0]=0` (objects.py:104) but special-cases slot 0 as infinite in
`Tank.has_ammo` (returns True, objects.py:128-131) and `Tank.consume` (never decrements,
objects.py:133-135). **Behaviorally this MATCHES** (infinite Baby Missiles). The only divergence
is the displayed ammo COUNT (original shows 99, port shows 0/infinite) and any GREEDY net-worth
calc that totals inventory * unit value (original counts 99 baby missiles at value; port counts 0).
The port author already documented the choice (game.py:159-160). Classed as a **cosmetic mismatch**,
not a gameplay-arming one. Fix only if exact count display / GREEDY net-worth parity is required
(see edit 5).

**Note C (manual vs binary no-cfg conflict on 4 boolean keys).** These four keys have a parser
absent-default that contradicts the manual's "Default" column. Both are primary sources:

| Key | Manual "Default" | Binary no-cfg default | Decompile cite |
|-----|------------------|-----------------------|----------------|
| FLATLAND | OFF | **ON (1)** | `FUN_22a5_0005.c:374-375` value=="On"->1, =="Off"->0, absent->terminal else =1 |
| RANDOM_LAND | OFF | **ON (1)** | `FUN_22a5_0005.c:549-558` same idiom, absent->1 |
| USELESS_ITEMS | OFF | **ON (1)** | `FUN_22a5_0005.c:599-605` same idiom, absent->1 |
| TUNNELLING | ON | **OFF (0)** | `FUN_22a5_0005.c:579-582` `5168 = (strcmp(value,"On")==0)`; absent value="" -> !=0 -> 0 |

Token polarity verified from binary bytes: `20cc="On"`, `20c8="Off"`.

INTERPRETATION (reasoning shown, labelled): the manual's "Default" column is Wendell Hicken's
documentation of intended UX; the parser absent-arm is what the shipping engine actually seeds
when `scorch.cfg` is missing. For "the original's default for a fresh match", the **binary no-cfg
path is the ground truth** (it is what runs after `fix.bat` deletes the cfg). RANDOM_LAND=ON is
especially consequential: ON makes the engine randomize bumpiness/slope/flatten every round
(DOC:L2001-2006), so the LAND1/LAND2/FLATLAND values become unused. A port that wants to match the
actual fresh-match engine behavior SHOULD set these four to the binary values. A port that wants to
match the printed manual keeps the current values. The port currently matches the MANUAL on all
four. The discrepancy is real and the user must choose which source is authoritative; this audit
recommends the binary (edits 4a-4d) because the task asks for the original's fresh-match default,
but flags that it diverges from the manual.

A hostile reviewer would attack any "the port is correct" claim here by pointing at whichever
source the port did not follow. The honest position: port == manual, port != engine no-cfg, on
these four keys.

---

## 3. MISMATCHES and exact edits

Edits 1-3 and 5 (Tank Init Panel + inventory) are decompile/binary facts the manual does not
cover. Edits 4a-4d resolve the manual-vs-binary conflict toward the binary no-cfg path.

### MISMATCH 1 — Human/computer split (screens.py:503)
Original: every player defaults to Human; the user TABs each panel to Computer
(`FUN_3a16_0320.c:25`, type byte `+0x22=0` for all; panel toggle seed `DAT_5f38_500a=1`=Person,
`FUN_3014_0cee.c:24`). The port presets player 1 Human and players 2..N Computer.

Current:
```python
        self.is_computer = (player_index != 0)   # P1 human by default, rest CPU
```
Edit:
```python
        self.is_computer = False                 # all players default Human (FUN_3a16_0320.c:25;
                                                  # panel toggle seed DAT_5f38_500a=1=Person)
```

### MISMATCH 2 — Default computer AI type (screens.py:505)
Original: Tosser (class 4). Panel AI selector seed `DAT_5f38_4fe4 = 3` (bin), class = index+1 = 4
(`FUN_3014_0cee.c:69-70`, `FUN_4f19_3a81.c:52`). Port defaults the radio to index 5 -> Spoiler(6).

Current:
```python
        self.ai_index = 5                         # default Spoiler (radio idx 5)
```
Edit:
```python
        self.ai_index = 3                         # default Tosser (radio idx 3; bin DAT_5f38_4fe4=3,
                                                  # class = idx+1 = 4 = AI_TOSSER)
```

### MISMATCH 3 — Default tank icon (screens.py:508)
Original: icon index 3 of 7 (`DAT_5f38_4fe0 = 3`, `FUN_3014_14cb.c:78-80`). Port cycles icons by
player index (P1=0, P2=1, ...).

Current:
```python
        self.icon_index = player_index % (NUM_TANK_ICONS - 1)
```
Edit (to match the byte-default exactly):
```python
        self.icon_index = 3                       # default icon index 3 (bin DAT_5f38_4fe0=3)
```
CAVEAT: the original uses ONE shared seed (3) for every player, so two players who do not change
it share icon 3; in the original each subsequent panel re-shows the last-used value. If the port
wants distinct icons per player out of the box that is a deliberate UX deviation, not the binary
default. If you keep per-player cycling, document it as RECONSTRUCTED UX, not the original default.

### MISMATCH 4 — manual-vs-binary boolean keys (config.py) [recommended toward binary no-cfg]
These change the port from "matches manual" to "matches engine no-cfg path". Apply only if you
want fresh-match parity with the actual engine (see Note C). Each is one default-value edit.

4a. FLATLAND (config.py:54)
```python
    FLATLAND: str = "OFF"               # Flatten Peaks
```
->
```python
    FLATLAND: str = "ON"                # Flatten Peaks (binary no-cfg default; FUN_22a5_0005.c:375.
                                        # NOTE: manual DOC:L1997 says OFF -- conflict, see DEFAULTS_AUDIT note C)
```

4b. RANDOM_LAND (config.py:55)
```python
    RANDOM_LAND: str = "OFF"
```
->
```python
    RANDOM_LAND: str = "ON"             # binary no-cfg default; FUN_22a5_0005.c:550.
                                        # manual DOC:L2001 says OFF -- conflict (note C). ON randomizes
                                        # LAND1/LAND2/FLATLAND per round, making them unused.
```

4c. USELESS_ITEMS (config.py:33)
```python
    USELESS_ITEMS: str = "OFF"
```
->
```python
    USELESS_ITEMS: str = "ON"           # binary no-cfg default; FUN_22a5_0005.c:600.
                                        # manual DOC:L2185 says OFF -- conflict (note C)
```

4d. TUNNELLING (config.py:33)
```python
    TUNNELLING: str = "ON"
```
->
```python
    TUNNELLING: str = "OFF"             # binary no-cfg default; FUN_22a5_0005.c:582 (5168 = (value=="On")).
                                        # manual DOC:L2142 says ON -- conflict (note C)
```

DECISION REQUIRED from the user: keep manual values (status quo, current port) OR switch to binary
no-cfg values (edits 4a-4d). Do not apply 4a-4d silently; they contradict the printed manual.

### MISMATCH 5 — Baby Missile starting count (objects.py:104) [cosmetic; optional]
Original seeds `inventory[0]=99`; port seeds 0 and treats slot 0 infinite by predicate. Behavior
matches; only the displayed count and GREEDY net-worth differ (Note B). If exact parity is wanted:

Current:
```python
        self.inventory = [0] * weapons.NUM_ITEMS  # per-item counts (*(tank+0xb2))
```
Edit:
```python
        self.inventory = [0] * weapons.NUM_ITEMS  # per-item counts (*(tank+0xb2))
        self.inventory[weapons.SLOT_BABY_MISSILE] = 99   # FUN_3a16_0320.c:31 seeds slot 0 = 99
                                                         # (display/net-worth; infinite via has_ammo)
```
NOTE: this only matters if the count is shown to the player or summed in GREEDY net-worth. Verify
the port's net-worth/scoring code does not double-count an infinite slot before applying. If the
99 is purely cosmetic in the port, this edit is optional.

---

## 4. Fields with NO port default (architectural)

`config.py` (the `scorch.cfg` dataclass) does NOT and should NOT hold these; they are per-player
runtime state set at the Tank Init Panel, mirrored in the port by `TankInitScreen` (screens.py)
and `GameState.add_player` (game.py:132):

- number of human vs computer players (per-player type byte) -> screens.py:503 (MISMATCH 1)
- computer AI type/skill -> screens.py:505 (MISMATCH 2)
- per-player tank icon -> screens.py:508 (MISMATCH 3)
- per-player team -> set in a separate Configure-Teams pass (`FUN_4a4c_0646`), only when teams on;
  the Tank Init Panel sets no default team. Port: `_team_for()` / ConfigureTeamsScreen. No fresh-match
  team default to compare (TEAM_MODE=NONE by default, so teams flow does not run).

Starting weapon inventory is seeded in `Tank.__init__` (objects.py:104), mirroring
`FUN_3a16_0320`; covered by MISMATCH 5.

`mayhem` cheat: original `DAT_5f38_50f2=0` (absent command-line flag); port `getattr(cfg,"mayhem",False)`
defaults off (game.py:163). MATCH.

---

## 5. Summary of verdicts

- **MATCH (config.py / engine):** MAXPLAYERS, MAXROUNDS, INITIAL_CASH, INTEREST_RATE, MAX_WIND,
  CHANGING_WIND, GRAVITY, AIR_VISCOSITY, SKY, HOSTILE_ENVIRONMENT, LAND1, LAND2, TALKING_TANKS,
  SOUND, COMPUTERS_BUY, FREE_MARKET, SCORING, TEAM_MODE, ARMS, PLAY_MODE, PLAY_ORDER,
  EXPLOSION_SCALE, BOMB_ICON, SUSPEND_DIRT, FALLING_TANKS, EDGES_EXTEND, MTN_PERCENT, FIRE_DELAY,
  FALLING_DELAY, STATUS_BAR, FAST_COMPUTERS, TALK_PROBABILITY, ELASTIC, DAMAGE_TANKS_ON_IMPACT,
  EXTRA_DIRT, TRACE, ATTACK_COMMENTS, DIE_COMMENTS, mayhem-off. (Baby-missile ammo is a
  behavioral MATCH.)
- **MISMATCH, decompile-grounded, manual silent (apply edits):** human/CPU split (1), default AI
  type (2), default tank icon (3).
- **MISMATCH, manual-vs-binary conflict (user decision):** FLATLAND, RANDOM_LAND, USELESS_ITEMS,
  TUNNELLING (4a-4d). Port currently follows the manual.
- **MISMATCH, cosmetic only (optional):** Baby Missile starting count 99 vs 0 (5).
