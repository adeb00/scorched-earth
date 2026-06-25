# In-Game String / Weapon-Name Audit — Scorched Earth v1.5 vs Python port

**Scope (this agent):** in-round HUD + status-bar text; all in-round messages and
prompts; the names + in-shop short descriptions of all 48 weapons/items. NOT in
scope (other agents): menu/shop-screen chrome, save/error/credits, the 15
war-quote taunts (confirmed ported, not re-extracted). Overlaps are flagged.

**Method.** Every load-bearing claim is byte-verified against the FP-patched
image `scorch-re/patched-binary/SCORCH_FP.EXE` (DATA file_off = `0x55d80 +
seg_off`; CODE file_off = `0x6a00 + (ghidra_seg-0x1000)*0x10 + off`), the
decompiles in `scorch-re/decompiles/`, and the catalogs. Strings are read from
the patched image so FP-encoded DS=5f38 strings (`CD 34..3B -> 9B D8..DF`) are
already decoded. **No FP-encoded string in this category failed to decode**
(scan in §6). Port cross-checked at `scorch-py/scorch/`.

FACT = read from a primary source with a locator. INTERP = labelled inference.

---

## 0. Headline

- **Weapon/item names: 48/48 correct, ONE casing divergence.** The port's 48-item
  name list AND its index order are byte-exact against the binary's runtime
  name-binding table (`DAT_5f38_1f90` copied per record by `FUN_26b3_03d5`,
  resolved in §1). The single text divergence is **`LeapFrog` (binary) vs
  `Leapfrog` (port)**. The 9 "extra" binary strings (Teleporter, Jump Jets,
  Popcorn Bomb, Dirt Tower, Plasma Laser, Warp/Teleport/Flicker Shield, Patriot
  Missiles) are **orphan/cut content** — proven never bound to any of the 48
  records (§1.3) — so the port correctly omits them.

- **Runtime narration the port never shows (the real gaps):**
  1. **`%s activating %s`** — the defense-activation line (FUN_4191_0455). MISSING.
  2. **HUD weapon readout format**: binary is **`%d: %s`** (`<count>: <name>`),
     port renders `<count> <name>` (no colon). PARTIAL.
  3. **`Choose Target`** prompt text — picker logic exists but the label is never
     drawn on screen. PARTIAL.
  4. **`Preparing Next Level...`**, **`No Winner`**, **`%d of %d rounds fought.`**
     — between-round status lines; port uses its own "ROUND OVER"/"? WINS!" text.
     MISSING (overlap with menus/flow agent).
  5. **`Some dumb tank: %s`** (comments.cpp talk fallback) — MISSING (low value).

---

## 1. Weapon / item NAMES (the 48-item table)

### 1.1 The authoritative name binding (how the engine names item `i`)

The 48-record equipment array has stride `0x34`; each record's name is a far
pointer at field `_11f6`/`_11f8` (record offset −4/−2 from the cost field
`_11fa`). **FACT:** in the static image those pointer fields are zero; they are
filled at init by `FUN_26b3_03d5`, which copies a *permuted* source array
`DAT_5f38_1f90` into each record's name field (`FUN_26b3_03d5.c:9-104`,
`s_..._5f38` symbols). Catalog 08 §1 confirms the record layout
(`08_store.md:30`); catalog 12 §3 confirms names are resolved by walking these
record name pointers (`12_weapon_behaviors.md:63`).

The HUD reads the name through this binding at display time:
- `FUN_38b5_1298.c:31-34` (top-bar weapon readout): `printf("%d: %s", count,
  ((u16*)&DAT_5f38_11f6)[idx*0x1a], ...)` — i.e. the record's name pointer.
- `FUN_4713_0164.c:21-24` (tank status weapon-name box): same name-pointer read.

### 1.2 Byte-exact verification of port names + order

I resolved the true record→name permutation from `FUN_26b3_03d5` and resolved
each pointer to its string in the patched image, then compared to
`scorch/weapons.py` `ITEMS[]`:

> **Result: 0 name mismatches across all 48 indices, 0 cost/bundle/arms
> mismatches** (the latter independently re-confirmed against `08_store.md` §1).

The non-obvious permutation the port got right: source-array slot 15 is
`Plasma Blast` but it is bound to **record 31** (between Earth Disrupter@30 and
Laser@32), exactly as the port places it. Records 30 and 31 are swapped relative
to the source array (`rec30←src32 Earth Disrupter`, `rec31←src15 Plasma Blast`);
shields skip the orphan slots (`rec42←src48 Force Shield`, not src45 Warp Shield).
The port's `ITEMS[31]="Plasma Blast"` and the whole tail match.

### 1.3 The 9 orphan strings — proven cut, correctly omitted

The source name array `DAT_5f38_1f90` physically contains, interleaved, strings
that **no record's name field is ever assigned**. Verified by enumerating every
source index used as an RHS in `FUN_26b3_03d5` (§1.1) and listing the unreferenced
ones:

| Source string (DS off) | src idx | Referenced by a record? |
|---|---|---|
| `Dirt Tower` (0x2573) | 31 | **ORPHAN** |
| `Plasma Laser` (0x2594) | 34 | **ORPHAN** |
| `~Batteries:` (0x25f3) | 42 | **ORPHAN** (a label string, not an item) |
| `Warp Shield` (0x2614) | 45 | **ORPHAN** |
| `Teleport Shield` (0x2620) | 46 | **ORPHAN** |
| `Flicker Shield` (0x2630) | 47 | **ORPHAN** |
| `Patriot Missiles` (0x2663) | 51 | **ORPHAN** |

Plus `Teleporter`, `Jump Jets`, `Popcorn Bomb` (file 0x58185/0x58193/0x5819d) sit
*before* `Baby Missile` in the string block and are **not in the `1f90` array at
all**. None of these 9+3 is purchasable, selectable, or displayable in v1.5.
**Port correctly omits all of them.** (Matches catalog 01 §B/C and 02 §E flags.)

### 1.4 The one name divergence — `Leapfrog` casing

- **FACT:** binary string at file `0x581ce` is **`LeapFrog`** (capital F); it is
  the string bound to record 4 (src idx 4) and is what the HUD prints.
  `strings_clean.txt:1167` and `01_weapons.md:17` both record `LeapFrog`.
- **Port:** `weapons.py:46` `Item(4, "Leapfrog", ...)` → renders `Leapfrog`.
- **Classification: PARTIAL** (functionally identical, 1-char display divergence).
- **Fix:** `scorch/weapons.py:46` change `"Leapfrog"` → `"LeapFrog"`. (Any port
  code that matches the name case-insensitively via `weapons.by_name` is
  unaffected; `by_name` lowercases both sides, `weapons.py:132`.)

### 1.5 In-shop "short descriptions"

**FACT:** the EXE stores item **names only**; there are **no per-item short
descriptions or numeric-attribute records adjacent to the names** in the binary
(`01_weapons.md:10`). The shop list shows name + stock + price only
(`FUN_1dbc_0a7b`, `20_inventory_aa.md:45`; buy-row format `$%ld/%d` at DS 0x011c).
The port's shop (`screens.py:995-1004`) renders Description(=name)/Stock/Owned/
Price — matching: there is no missing per-item description string, because none
exists in v1.5. (Prose descriptions live only in `SCORCH.DOC`, not the runtime.)
**PRESENT** (no gap; flagged so it is not mistaken for a missing feature).

---

## 2. In-round HUD + status bar

Top control bar layout (manual `SCORCH.DOC:L360`): `Power: N   Angle: N
<name>            <icon> <count> <weapon>`. Wind is drawn in the sky upper-right,
not on the bar. The status bar is a second line shown only when `STATUS_BAR=ON`.

| Binary string (DS off / line) | Using fn / locator | Port emits? | Class |
|---|---|---|---|
| `Power` (58878) | top bar `FUN_38b5_096e`; manual L361 | `render.py:410` `f"Power: {int(t.power)}"` | **PRESENT** |
| `Angle` (5887e) | top bar; manual L361 | `render.py:414` `f"Angle: {elev}{side}"` | **PRESENT** |
| `Wind` (58884) / `No Wind` (58889) | `_draw_wind` `06_messages_world.md:129` | `render.py:468/472` | **PRESENT** |
| **weapon readout `%d: %s`** (DS 0x57db, file 0x5b55b) | `FUN_38b5_1298.c:31` | `render.py:443` `f"{count_s} {name}"` — **no colon** | **PARTIAL** |
| weapon count `--` for unlimited Baby Missile | manual (unlimited) | `render.py:438-441` shows `--` | **PRESENT** (interp: original draws an infinity glyph; `--` is a reasonable stand-in) |
| `Max` (58c7a) — status bar | manual L394 status line | `render.py:520` `f"Max: {maxv}"` (=10×power) | **PRESENT** |
| `~Parachutes` (58bdb) | status/panel | `render.py` status cell `[para]`; panel `ingame.py:778` | **PRESENT** (token form differs; see §2.1) |
| `~Triggers` (58be7) | status/panel | `[trig]` cell; panel `ingame.py:784` | **PRESENT** |
| `~Guidance` (58bf1)/`Guidance` (589ff) | status/panel | `[guid]` cell; panel selector `ingame.py:775` | **PRESENT** |
| `Shields` (58c7e) | status/panel | `[shlds]` cell; panel selector `ingame.py:794` | **PRESENT** |
| `Fuel` (58bc8)/`~Fuel Remaining:` (58a08) | status/panel | `[fuel]` cell; panel `ingame.py:768` | **PRESENT** |
| `~Batteries:` (58373) | panel button | `ingame.py:791` `~Batteries: N (discharge +10)` | **PRESENT** |
| `Batteries to discharge:` (58c86) | battery-discharge prompt | **not emitted** | **MISSING** (see §3) |
| `Remaining Power:` (589dd) | control-panel spinner | `ingame.py:759` | **PRESENT** |
| `Energy Left` (589ee)/`~Energy Left` (58d35) | panel label / Auto-Defense panel | `ingame.py:763` `Energy Left: N` | **PRESENT** (control panel); see §3 Auto-Defense |
| `None` (589fa) | guidance "off" label | `ingame.py:697` `"None"` | **PRESENT** |

### 2.1 Status-bar token wording (INTERP, minor)

The original v1.5 status bar is described in the manual (`SCORCH.DOC:L394`) but
its bracketed cell tokens (`[batt]`/`[para]`/etc.) are **not discrete binary
strings** — they are drawn from the inventory-icon labels above. The port's
`render.py:517-524` uses `N [batt] N [para] N [shlds] X% N [guid] N [trig] N
[fuel]`, which the port's own comment already flags as reproduced-per-manual, not
byte-exact. **Not a gap** (no binary string is being contradicted), but if exact
parity is wanted, the labels should derive from the inventory-icon strings. Class
**PRESENT** (acceptable reconstruction).

### 2.2 The `%d: %s` weapon readout — concrete fix

- **FACT:** `FUN_38b5_1298.c:31` formats the top-bar weapon as `%d: %s` (count,
  name); byte-read of DS 0x57db = `b'%d: %s'` (file 0x5b55b). The tank-status box
  `FUN_4713_0164.c:21` formats the count alone as `%d` (DS 0x6476 = `b'%d'`).
  NOTE: `20_inventory_ab.md:77` calls this `%d - %s`; that catalog line is
  **wrong** — the byte-exact format is `%d: %s`.
- **Port:** `render.py:443` `label = f"{count_s} {name}"` and `ingame.py:103`
  `f"{count_s} {item.name}"` (kept in sync). Produces `3 Dirt Clod`.
- **Fix:** make both `f"{count_s}: {name}"` → `3: Dirt Clod`. Keep the unlimited
  Baby Missile branch; the original would print `<inf>: Baby Missile` form, so
  `--: Baby Missile` is the faithful shape. Two sites: `render.py:443`,
  `ingame.py:103`.

---

## 3. In-round messages, prompts, activations

| Binary string (DS off) | Using fn / locator | Port | Class |
|---|---|---|---|
| **`%s activating %s\n`** (DS 0x61fe, file 0x5bf7e) | `FUN_4191_0455.c:31` (shields.cpp) — printed when a tank arms/triggers a defense | `grep activating` = none; shields armed silently in `ingame.ControlPanelScreen._s_set` | **MISSING** |
| **`Choose Target`** (58a4e) | the guided-shot target picker (`FUN_1a69_0002`, `54e7` overlay) | picker LOGIC present (`ingame.py:406-542`) but the **label is never drawn** | **PARTIAL** |
| `Identify Tank` (58bcd) | Simultaneous per-player identify | `screens.py:621` `f"Player {n}: Identify Tank"` | **PRESENT** (overlap: setup/sim flow) |
| `Automatic Defense System` (58d1c) + `~Energy Left` (58d35) + `~Launch` (58d42) | the Auto-Defense pre-round arm panel | `game.py` references the name; **no dedicated Auto-Defense panel with these labels** | **PARTIAL** (the control-panel covers arming; the named ADS dialog is not reproduced) |
| `Batteries to discharge:` (58c86) | the "how many batteries?" prompt for energy weapons / discharge | port discharges via control-panel button / status cell with **no prompt** | **MISSING** |
| `Engage` (58c... panel) | control-panel exit button | `ingame.py:800` `Engage` button | **PRESENT** |
| `~Launch` (58d42) | control-panel fire button | `ingame.py:799` `~Launch` | **PRESENT** |
| `Do you want to retreat?` (58928) | retreat confirm | **not emitted** (no retreat feature in port) | **MISSING** |
| `You seriously want to disgrace` / `and humiliate yourself` / `by retreating?` (58df3/58e12/58e29) | retreat double-confirm | **not emitted** | **MISSING** |
| `~Mass Kill` (588bc) / `Mass kill everyone?` (58986) | System Menu + confirm | `ingame.py:898` label + confirm prompt | **PRESENT** |
| `Mass Kill` (58a5c) | mass-kill status/announce | System-Menu action only | **PARTIAL** (label form vs the `~`-accel menu form both exist in binary) |
| `Do you want to quit?` (58934) | System Menu confirm | `ingame.py:899` | **PRESENT** |
| `Do you really want to restart the game?` (5894d) | New-Game confirm | `ingame.py:904` | **PRESENT** |
| `NO KIBITZING!!` (58baa) | the `k` kibitz-lock box | **not emitted** | **MISSING** |
| `Preparing Next Level...` (58b8e) | between-round transition splash | **not emitted** (port shows "ROUND OVER") | **MISSING** (overlap: flow/menus agent) |
| `No Winner` (58a66) | round/game with no survivor | **not emitted** (port falls back to `"?"`, `main.py:106`) | **MISSING** |
| `%s rounds remain` (5899a) / `1 round remains` (589ab) | shop/round-summary line | `screens.py:974` exact both forms | **PRESENT** (overlap: shop screen) |
| `%d of %d rounds fought.` (58d82) | round-progress line | **not emitted** | **MISSING** (overlap) |
| `Some dumb tank: %s` (DS 0x300, file 0x56080) | comments.cpp talk fallback (CommentGenerator) | **not emitted** | **MISSING** (low value) |
| `Initializing code... one moment.` (5882d) | boot splash | **not emitted** | **MISSING** (overlap: boot/flow agent) |
| `Saving Configuration` / `Please Wait...` | config-save splash | **not emitted** | out of scope (menus agent) |

### 3.1 Talk-system prompt scaffolding — PRESENT

The talking-tank pipeline is faithfully ported (`scorch/talk.py`): TALKING_TANKS
gate (OFF/COMPUTERS/ALL), TALK_PROBABILITY pre-fire roll, attack pool draw before
firing (`game.py:376-378`), die pool draw on death, blank-line "say nothing" and
duplicate-weighting preserved, TALK_DELAY on-screen lifetime. War quotes (15
entries) verbatim. **No taunt-text gap.** The only talk-adjacent miss is the
`Some dumb tank: %s` comments.cpp fallback (§3, low value).

---

## 4. World/weather/hazard runtime strings (in-round)

| String | Locator | Port | Class |
|---|---|---|---|
| Sky labels `Plain/Shaded/Stars/Storm/Sunset/Black` (58b68–58b88), `Cavern` (58f6d) | sky enum | `render.py:127-217` builds all 8 (incl. CAVERN/BLACK/RANDOM resolved upstream) | **PRESENT** (these are config labels, not in-round HUD text; rendered as skies) |
| Lightning (hostile-sky attack) | `FUN_480f_0390` | `hazard.py` recursive bolt + 1-in-4 cadence + HOSTILE_ENVIRONMENT gate | **PRESENT** (no text; visual hazard, faithful) |
| Wall-state labels `Wrap-around/Padded/Rubber/Spring/Concrete/Walls` (5850e–58d7c) | the `u` wall-status box | not surfaced as an in-round text box | **PARTIAL** (overlap: physics/menu) |

No `meteor` string exists in image or manual (`06_messages_world.md:133`); the
port's hazard.py correctly implements lightning only. **Not a gap.**

---

## 5. Prioritized gap list (this category)

Ordered by player-visible impact and fidelity cost.

**P1 — runtime narration the original shows during play, port is silent:**
1. **`%s activating %s`** (FUN_4191_0455). Add an on-screen line (reuse the
   speech-bubble/banner channel) when a defense activates: shield arm, parachute
   deploy, battery discharge, auto-defense. Format `"<tank.name> activating
   <item.name>"`. Hook sites in port: shield arm in `ingame.ControlPanelScreen.
   _s_set`, battery in `game._discharge_batteries`/`_battery_auto_trigger`,
   parachute deploy in the fall path (`game.py:969` already plays the chute sfx).
2. **Weapon readout `%d: %s`** (FUN_38b5_1298). Change `render.py:443` and
   `ingame.py:103` from `f"{count_s} {name}"` to `f"{count_s}: {name}"`.

**P2 — present-but-mislabelled / silent prompts:**
3. **`Leapfrog` → `LeapFrog`** casing, `weapons.py:46`.
4. **`Choose Target`** — draw the literal prompt while the target picker is live.
   Port has `ingame.enter_target_mode`/`in_target_mode`; render the string
   (top-of-field or banner) whenever `_in_choose_target(state)` is true.
5. **`Batteries to discharge:`** — for energy weapons (Plasma) and manual battery
   use, the original prompts for a count; the port auto-picks (`game.py:397`
   `min(t.batteries,10)`). Add the prompt for human shooters, or document the
   auto-pick as an intentional simplification.

**P3 — between-round / status lines (overlap with flow/menus agent; confirm
ownership before implementing):**
6. **`Preparing Next Level...`** splash between rounds (port shows "ROUND OVER").
7. **`No Winner`** when a round/game ends with no survivor (`main.py:106` `"?"`).
8. **`%d of %d rounds fought.`** round-progress line.
9. **`NO KIBITZING!!`** box (the `k` key) — only if the kibitz-lock is ported.

**P4 — features the port does not implement at all (decide scope first):**
10. **Retreat** flow + its prompts (`Do you want to retreat?` and the
    `disgrace/humiliate/retreating` double-confirm). No retreat in the port.
11. **`Some dumb tank: %s`** comments.cpp fallback (cosmetic; lowest value).
12. **`Automatic Defense System`** named pre-round panel with `~Energy Left` /
    `~Launch` (the port arms defenses via the generic control panel instead).

---

## 6. FP-decode coverage (gap bounding)

Per the brief, many DS=5f38 strings are FP-encoded. I read every in-round
message/HUD/weapon-name string in §1–§4 directly from the FP-patched image. **All
decoded to clean ASCII** — there is **no undecodable string in this category**.
The escape sites the residue notes (`COVERAGE.md` §4.8) are FP *numeric* operands
(damage multipliers, deg→rad, plasma `k`), not text; they do not touch any string
in this audit. Explicit undecodable-string list for this category: **none.**

---

## 7. Cross-checks and corrections logged

- **CORRECTION to `20_inventory_ab.md:77`:** the top-bar weapon format is `%d: %s`
  (byte-read DS 0x57db, file 0x5b55b), not `%d - %s` as that inventory line
  states. The byte value is authoritative.
- **Name ordering vindicated:** a naive read of `DAT_5f38_1f90` as a parallel
  0..47 name array MISaligns past idx 14 (it interleaves the 9 orphans +
  `~Batteries:`); the *permuted* copy in `FUN_26b3_03d5` is what binds names to
  records, and resolving it confirms the port's 48 names + order are byte-exact
  (§1.2). Future audits MUST resolve through `FUN_26b3_03d5`, not the raw array.
- **(cost,bundle,arms)** independently re-verified byte-exact for all 48 against
  `08_store.md` §1 (`weapons.py` vs the `_11fa` record fields).
