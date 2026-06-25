# Recovered energy-weapon + battery mechanics — Scorched Earth v1.5

Static recovery from `scorch-re/decompiles/` (read directly) + byte reads of
`scorch-re/patched-binary/SCORCH_FP.EXE`. SCORCH.EXE was NOT executed; no DOSBox.

Offset map (FACT, re-verified prior round):
- CODE `file_off = 0x6a00 + (ghidra_seg - 0x1000)*0x10 + off`
- DATA `file_off = 0x55d80 + seg_off` (segment 5f38)
- FP-emulator patch: `CD 34..3B -> 9B D8..DF` (code only).
- The equip/weapon table is at DATA `5f38:1200` (file `0x56f80`), stride `0x34`,
  48 records. Per record: `+0x00` = handler IP (low word of far ptr, FILE-segment
  basis), `+0x02` = handler SEGMENT (FILE seg = Ghidra seg - 0x1000), `+0x04` =
  static base-radius word.

FACT = read from a primary source with a locator. INTERP = labelled inference.

---

## Headline corrections to the task premise and to RECOVERED_FP.md

The brief (and `RECOVERED_FP.md` Target 2) assumed the handler `{0x3bd,0x2f76}` =
`FUN_3f76_03bd` is "Plasma", records 17/18, base 30/45. **The binary disproves
this.** Reading the equip table directly (file `0x56f80`, stride `0x34`):

| record | handler {IP,SEG} (file) | +0x04 base | Ghidra label | port `weapons.py` item |
|---:|---|---:|---|---|
| 17 | `{0x3bd, 0x2f76}` | **30** | `FUN_3f76_03bd` | idx 17 **Riot Bomb** |
| 18 | `{0x3bd, 0x2f76}` | **45** | `FUN_3f76_03bd` | idx 18 **Heavy Riot Bomb** |
| 31 | `{0x9, 0x2770}` | **0** | `FUN_3770_0009` | idx 31 **Plasma Blast** |
| 32 | `{0x4, 0x2319}` | **0** | `FUN_3319_0004` | idx 32 **Laser** |

FACT. The handler `{0x3bd,0x2f76}` carries records **17 and 18**, which are
**Riot Bomb / Heavy Riot Bomb**, NOT Plasma. The record numbering is the same
0-based equip-table index the port uses (cross-check: records 15/16 = `{0xd,0x2f76}`
= Riot Charge / Riot Blast, matching `weapons.py` idx 15/16; records 0..3 =
`{0x21,0x3d1e}` = Baby Missile / Missile / Baby Nuke / Nuke). The base radii 30/45
RECOVERED_FP.md found are correct -- they are Riot Bomb / Heavy Riot Bomb -- and
the port already carries them byte-exact (`weapons.py:64-65`, blast 30/45,
`riot_sphere`). No edit needed there.

The radius-ROUND special class in the round-setup `FUN_33a1_1061.c:40-45` tests
the handler pair against three Ghidra-segment values (`0x3fbd/0x4d1e/0x3f76`),
i.e. FILE segments `0x2fbd/0x3d1e/0x2f76`. Reading the table, the class members
are: records 0-3 (missile/nuke, `{0x21,0x3d1e}`), records 12-14 (rollers,
`{0x3,0x2fbd}`), records 17-18 (riot bomb, `{0x3bd,0x2f76}`). For these,
`120e[type] = ROUND(base * EXPLOSION_SCALE)` (FACT, `FUN_33a1_1061.c:46,51`).
**Plasma (rec 31) is NOT a member**: its handler `{0x9,0x2770}` matches none of
the three, so it takes the static word `1204[31] = 0` (`FUN_33a1_1061.c:49`),
i.e. `120e[plasma] = 0`. Plasma does not source its radius from this path.

---

## TARGET A — Plasma Blast (rec 31): the REAL handler FUN_3770_0009

Disassembled FP-aware from the binary (the function is absent from the decompile
set; only `FUN_3770_0385/03eb/041d` are present). File offset:
`0x6a00 + (0x3770-0x1000)*0x10 + 0x9 = 0x2e109` (FACT; bytes at `0x2e109` =
`c8 14 00 00` = `ENTER 0x14,0`). The body contains NO FP escapes; Ghidra desynced
on an embedded CS-relative jump table at `CS:0x2c4`, not on FP.

### Dispatch: SYNCHRONOUS, not ballistic (FACT)

`FUN_2a4a_02f2.c:29-37` dispatches the pair `{seg=0x3770, off=0x9}` through the
direct-call branch `(*(code*)_1200[type])()` (line 35), like Riot Charge
`{0x3f76,0xd}` and one other. It does NOT spawn a projectile (the `else` ballistic
path at `:43-158`). FACT: Plasma fires straight from the turret as a modal
"aim-and-charge" area effect (a cursor/drag loop with on-screen charge bars), not
as an arcing shell.

### Radius source (FACT, with a BSS irreducibility caveat)

The radius passed to the blast painter `FUN_3770_041d` comes from two sites:
- uncharged path (off `0x30`): `param_3 = DAT_5f38_1242`.
- fire path (off `0x239-0x252`, instruction-exact):
  `param_3 = DAT_5f38_1242 + (DAT_5f38_12aa - DAT_5f38_1242) * si / 10`,
  a linear interpolation between min (`1242`) and max (`12aa`) by charge tier
  `si/10`, where `si in [0, min(ammo,10)]` (clamp at off `0xa6`).

`FUN_3770_041d` then drives an expanding-ring loop `for r=1..param_3`, clamped
above by `12aa` (`FUN_3770_041d.c:32-33,37`).

Resolution of each operand:
- `DAT_5f38_1242` (file `0x56fc2`): bytes `00 00`. FACT: BSS, AND **entirely
  unreferenced** in the corpus (zero reads, zero writes across all 1228 `FUN_*.c`).
  No initializer present.
- `DAT_5f38_12aa` (file `0x5702a`): bytes `00 00`. FACT: BSS, 5 reads / 0 writes.
  It is the engine MAX-explosion-radius cap (sizes the blast sprite buffer at
  `FUN_33a1_1061.c:62` via `FUN_4dcc_00a1(100,100,-12aa,-12aa,...)`; upper clamp
  at `FUN_3770_041d.c:32`). No initializer present.
- `si` (charge tier): driven by the mouse-drag loop calling `0x44e7:*` (the cursor
  library, absent from the corpus). Bounded `[0, min(ammo,10)]` from visible code;
  the per-tick increment is in absent code.

**Irreducibility (FACT).** The runtime VALUES of `1242` and `12aa` are not
statically recoverable: both are `00 00` on disk and have no writer in the corpus.
They are set by config-load / equip-init code not in the decompile set. So the
recovered formula cannot be instantiated to a concrete radius. The port keeps a
FLAGGED documentary placeholder for the plasma radius (see "Port edits").

### Batteries do NOT affect Plasma (FACT)

The only inventory slot `FUN_3770_0009` reads is `*(far(tank+0xb2))[d556]` (the
`cmp es:[bx],0` at off `0x2a` and `sub es:[bx],si` at off `0x229`). FACT: that
slot is the weapon's own AMMO count (the `+0xb2` heap array indexed by the
selected-weapon index `d556`; same array/index pattern as every other weapon's
ammo, e.g. `FUN_21b5_0003.c:53,58-59` gates fire on `< 1` and decrements). No
battery global, no energy global, is read anywhere in the handler. **Plasma
consumes its own ammo (a count), not batteries; nothing multiplies the radius by
a battery count.** This independently confirms RECOVERED_FP.md's "no battery
term" conclusion, for a stronger reason: the REAL Plasma handler was traced (the
prior analysis was on `FUN_33a1_1061` round-setup and on the mislabeled
`FUN_3f76_03bd` Riot Bomb handler).

---

## TARGET B — Laser (rec 32): handler FUN_3319_0516

FACT: `FUN_3319_0004` (the literal equip-pointer target, file `0x29b94`) is a
16-byte stack-check stub (`push bp; mov bp,sp; cmp [0x519a],sp; ja; call
0:a2ce; pop bp; retf`), NOT a wrapper. The real handler is `FUN_3319_0516`,
reached by literal-pair match `{0x3319,4}` at `FUN_2a4a_02f2.c:38-42` (direct
call -> SYNCHRONOUS hitscan, not ballistic).

- **Energy** `DAT_5f38_d506 = field * 10` (`FUN_3319_0516.c:14`). FACT: `field`
  is the dispatcher's `param_3`, supplied by `FUN_38b5_1102.c:56-57` as
  `*(tank+0x9e)` = LAUNCH POWER. NOT batteries. (`+0x9e` is power: clamped to
  `+0x9c` max at `FUN_3a16_0b6e.c:14-18`, init 200 at `FUN_3a16_0245.c:36`; the
  angle is a separate arg from `+0x92`.)
- **Per pixel** (`FUN_3319_01fe`): cut terrain band 0x50..0x68 (`:50-52`), bleed
  energy `-0x28` (40) every pixel (`:96`), tank damage `d506/5` in <=10 chunks
  (`:59,75-83`), stop when `d506 < 1` (`:97`). FACT.
- **Super Mag (shield id5, `DAT_5f38_61e0`) is laserproof** AND the laser RECHARGES
  it: `FUN_3319_01fe.c:60-66` adds `d506/0x14` to shield HP via `FUN_4191_0262`
  then zeroes `d506` (kills the beam). All other shields take normal damage. FACT.
- **Batteries**: zero `+0xb2` refs in `FUN_3319_0516` / `FUN_3319_01fe`. FACT: the
  Laser does NOT consume batteries.

---

## TARGET C — Battery item mechanics (rec 39)

### Storage (FACT)

The battery COUNT lives in the per-tank heap inventory at
`*(int*)( *(far*)(tank+0xb2) + DAT_5f38_d556*2 )` -- the SAME `+0xb2` array as
weapon ammo, at the battery item's index `d556` (set by name-lookup at store
init, `FUN_26b3_00a4.c:26`; not a hardcoded 39). No dedicated battery struct
field. Seen at `FUN_3a16_0fe8.c:72,79`, `FUN_27a8_13dd.c:33,53,61`.

### Recharge effect: +10 per battery, capped at 100 (FACT)

- HEALTH is `tank+0xa2` (32-bit, lo `+0xa2` / hi `+0xa4`). Damage subtracts from
  it and the alive->dead transition fires `FUN_3a16_0f44` (`FUN_3a16_0fe8.c:64-69`).
  Distinct from launch power `+0x9e`.
- The cap is **100**: cap field `+0xa6/+0xa8` seeded from `DAT_5f38_50e4` (file
  `0x5ae64` = `64 00 00 00` = 100) at `FUN_3a16_0245.c:18-23`; clamp branch
  `FUN_3a16_0fe8.c:28-33`.
- Manual single discharge `FUN_27a8_13dd.c:53-64`: refuse if no battery owned or
  health already `> 99` (beep); else decrement 1 battery and call the applier with
  `param_2 = 0xfff6` (-10) -> the add-and-clamp branch -> `power := min(power+10,
  100)`. FACT. Matches manual (10 power = 10% of 100, DOC L555/L621).

### Simultaneous-mode auto-trigger (FACT)

`FUN_3a16_0fe8.c:71-85`, gated on `DAT_5f38_5188 == 1` (simultaneous mode): while
batteries > 0 and tank alive and health not within 10 of the cap, consume 1
battery and `+0xa2 += 10`. Stops once health is in the top-10 band (above 90).
Matches DOC L2254 ("trigger enough batteries to bring power above 90").

### Discharge-COUNT prompt builder: ABSENT from the corpus (FACT)

The string `"Batteries to discharge:"` is at file `0x58c86` (DATA `5f38:2f06`,
verbatim binary read). NO decompiled function references it: grep across all 1230
files for `2f06`, `dea5` (the ghidra-pointer alias = `0x2f06 + 0xaf9f`),
`discharge` returns zero hits. The discharge-count dialog builder lives in
absent/overlay code. So the port reproduces the documented mechanic + the verbatim
label, not lifted layout.

---

## CRITICAL FINDING: energy weapons do NOT consume batteries (in the recovered code)

FACT, triple-confirmed (Plasma handler, Laser handler, and the launch driver all
read no battery slot): **neither Plasma Blast nor Laser consumes the battery
inventory.** The Laser's energy is launch power (`tank+0x9e`), not batteries.
Plasma's radius is a charge-tier interpolation; it consumes its own ammo. The
manual's prose that batteries "power Plasma Blast attacks" (DOC L1200) has NO
support in the recovered code; if such a coupling exists it is in absent/overlay
code and is **unrecovered** -- it MUST NOT be fabricated.

This corrects the port's prior reconstruction, which had both energy weapons spend
batteries on every shot (`game.py` laser `field = power + batteries*100` +
`_discharge_batteries(t)`; plasma `batts = min(batteries,10)` +
`_discharge_batteries(t, batts)`). Both battery terms were FABRICATED and have
been removed (see Port edits).

---

## Port edits applied

Files owned: `weapons.py`, `game.py`, `ingame.py`, `screens.py`.

1. **`weapons.py:31` (Plasma Blast `blast`)** — KEPT at the flagged placeholder
   `40` (inside the manual's documented 10..75 Plasma envelope,
   `RECOVERED_FP.md:280`), with a corrected comment recording: the real handler is
   `FUN_3770_0009` (synchronous charge-and-fire); radius is the unrecoverable
   `1242+(12aa-1242)*tier/10`; static base `+0x04` is 0; and that
   `{0x3bd,0x2f76}` (RECOVERED_FP.md's "Plasma") is actually Riot Bomb / Heavy
   Riot Bomb (rec 17/18, base 30/45, already correct). **NOT set to 30 or 45**:
   those are the Riot Bomb values, not Plasma; setting them would fabricate a
   wrong-weapon constant onto Plasma. There is no byte-exact static radius for
   Plasma to set (its base word is 0; its effective radius is runtime-loaded and
   absent from the corpus).

2. **`ingame.py` — "Batteries to discharge:" prompt** — added
   `_BatteryDischargeScreen` (Panel + Spinner 1..owned + `~Ok`/`~Cancel`, titled
   with the verbatim string). `ControlPanelScreen._discharge` now: if owned > 1,
   opens the count modal; if owned == 1 (or 0), discharges directly (no prompt
   needed). On Ok it spends `n` batteries for `+10` health each, capped at full
   (`TANK_DEFAULT_HEALTH = 100`), stopping early if full (no waste). Input range is
   1..owned (the Spinner bounds enforce it). The control-panel `+10/battery`
   recharge (`ingame.py` `_discharge_battery`, the status-cell helper, and the sim
   auto-trigger `game._battery_auto_trigger`) were already faithful and are
   unchanged.

3. **`game.py` — removed fabricated energy-weapon battery effects** — the Laser
   energy is now `max(200, power)*10` (recovered `d506 = power*10`, the `+
   batteries*100` term removed) and no longer discharges batteries; the Plasma
   fire path no longer discharges batteries. Both comment blocks now cite the
   resolved RE and flag the removed terms. The dead write `proj.state["batteries"]`
   (never read anywhere) was removed.

### Implemented vs flagged-unrecovered (summary)

- IMPLEMENTED (FACT-backed): the "Batteries to discharge:" prompt (range 1..owned);
  `+10`/battery health recharge capped at 100; the existing sim auto-trigger
  (>90 stop). Energy-weapon battery consumption REMOVED (binary proves none).
- FLAGGED UNRECOVERED (in absent/overlay code, NOT fabricated): the discharge-COUNT
  dialog builder (`5f38:2f06`, no referencing fn); the Plasma min/max radius
  endpoints `1242`/`12aa` (BSS, no initializer) and the per-tick charge increment
  (`0x44e7:*`, absent); any battery->energy-weapon coupling the manual implies but
  the code does not contain.

## Function / byte index (absolute)
- `scorch-re/patched-binary/SCORCH_FP.EXE` — equip table file `0x56f80` (stride
  0x34); Plasma handler `FUN_3770_0009` file `0x2e109`; Laser stub `FUN_3319_0004`
  file `0x29b94`; cap const `DAT_5f38_50e4` file `0x5ae64` = 100;
  `DAT_5f38_1242` file `0x56fc2` = `00 00`; `DAT_5f38_12aa` file `0x5702a` = `00 00`.
- `scorch-re/decompiles/FUN_33a1_1061.c` — round-setup: special-class test (:40-45),
  `120e=ROUND(base*scale)` (:46,51), non-special `120e=1204[type]` (:49),
  `12aa` reads (:39,53,62).
- `scorch-re/decompiles/FUN_2a4a_02f2.c` — fire dispatcher: plasma/riot direct call
  (:29-37), laser direct call (:38-42).
- `scorch-re/decompiles/FUN_3770_041d.c` — plasma blast painter (ring loop, 12aa clamp).
- `scorch-re/decompiles/FUN_3319_0516.c` — laser dispatch, `d506 = param_3*10` (:14).
- `scorch-re/decompiles/FUN_3319_01fe.c` — laser per-pixel callback.
- `scorch-re/decompiles/FUN_38b5_1102.c` — launch driver, passes `+0x9e` power (:56-57).
- `scorch-re/decompiles/FUN_3a16_0fe8.c` — recharge applier: +10 (:83), cap (:28-33),
  death (:64-69), sim auto-trigger (:71-85).
- `scorch-re/decompiles/FUN_27a8_13dd.c` — manual single-battery discharge (:50-64).
- `scorch-re/decompiles/FUN_3a16_0245.c` — tank init: health/cap=100 (:18-23),
  power=200 (:36).
- `scorch-re/decompiles/FUN_26b3_00a4.c` — battery item index `d556` by name (:26).
