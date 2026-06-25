# RECOVERED: Per-tier shield constants — Scorched Earth v1.5

Static recovery from `1.5/SCORCH.EXE` via the FP-decoded image
`/home/user/Scorched Earth/scorch-re/patched-binary/SCORCH_FP.EXE` (415456 bytes,
`0x656e0`). **No binary executed.** This supersedes the "BLOCKED" tags in
`catalogs/02_defenses.md` §F and `catalogs/11_damage_terrain.md` §3.1/§3.3, which
were never backed by a struct/code disassembly.

## Offset model (verified)

MZ header = `0x6a00` bytes (`e_cparhdr=1696`). Runtime data segment `5f38` loads at
file `0x55d80` (anchor `5f38:322e` == file `0x58fae`, and `0x6a00 + 0x4f38*0x10 == 0x55d80`).

- `DAT_5f38_XXXX`  ->  `file_off = 0x55d80 + 0xXXXX`
- arbitrary far `seg:off`  ->  `file_off = 0x6a00 + seg*0x10 + off`
- The decompiler's runtime code segment `0x2a4a` == file-image segment `0x1a4a`
  (delta `0x1000` paras); CPU runtime `DS == 0x5f38`, so a bare `[0x1cf2]` in the
  instruction stream is `DAT_5f38_1cf2`, the same physical bytes as `0x55d80+0x1cf2`.

All multi-byte ints little-endian. Disassembly via capstone 5.0.7
(`Cs(CS_ARCH_X86, CS_MODE_16)`).

---

## TARGET 1 — Per-tier shield HP  (RECOVERED, byte-exact)  [FACT]

### How HP is set / capped (the arm/equip path)

`FUN_4191_0455` is the shields.cpp arm/equip handler (it carries the
`shields.cpp` assert strings `s_shields_cpp_5f38_61e6/61f2` at offsets `0x89`/`0x8c`).
It writes the per-tier HP from the shield-definition struct, NOT from a 5-entry
immediate table:

```c
// FUN_4191_0455.c
:43  *(int *)((int)param_1 + 200)  = param_2._2_2_;   // tank+0xc8 = shielddef segment
:44  *(int *)((int)param_1 + 0xc6) = (int)param_2;    // tank+0xc6 = shielddef offset
:46  *(undefined2 *)((int)param_1 + 0x96) = *(undefined2 *)((int)param_2 + 2); // HP = shielddef+2
```

- `tank+0x96` = current shield HP. Damage gate `FUN_4191_0034.c:16-17` does
  `if (D < HP) HP -= D` else destroy; recharge `FUN_4191_0262.c:12-14` does
  `HP += d` then clamps to `shielddef+2` (so **`shielddef+2` is BOTH the initial
  HP and the cap**). `FUN_4191_06ca` / `FUN_4912_09a9` confirm `shielddef+2` as the
  HP denominator in the shield-ring color math.

### The 5 shield-definition structs (16 bytes each, far ptrs in the 5f38 table)

Pointer table at `5f38:61cc` (file `0x5bf4c`), each entry far `seg:off`, all
`seg = 0x4f38`, offsets 0x10 apart -> 16-byte structs:

| decompiler ptr | -> far | struct file_off |
|---|---|---|
| `DAT_5f38_61cc` (None/default) | `4f38:616c` | `0x5beec` |
| `DAT_5f38_61d0` | `4f38:617c` | `0x5befc` |
| `DAT_5f38_61d4` | `4f38:618c` | `0x5bf0c` |
| `DAT_5f38_61d8` | `4f38:619c` | `0x5bf1c` |
| `DAT_5f38_61dc` | `4f38:61ac` | `0x5bf2c` |
| `DAT_5f38_61e0` | `4f38:61bc` | `0x5bf3c` |

Struct layout (confirmed by code use): `+0` tier id, **`+2` HP/cap**, `+4` ring
radius (drawn at `FUN_4912_09a9`), `+6/+8/+0xa` RGB (VGA 0..63), `+0xc` flags,
`+0xe` inventory-slot index (set at runtime by `FUN_26b3_00a4.c:35-39`).

Raw bytes (file offsets above) and decode:

| Tier (id) | file_off | 16 raw bytes | +2 bytes | **HP** | +6/8/a RGB | +c flags |
|---|---|---|---|---|---|---|
| Mag Deflector (1) | `0x5befc` | `01 00 37 00 10 00 3f 00 3f 00 17 00 02 00 00 00` | `37 00` | **55**  | (63,63,23) | `0x0002` |
| Shield (2)        | `0x5bf0c` | `02 00 64 00 0f 00 3f 00 3f 00 3f 00 00 00 00 00` | `64 00` | **100** | (63,63,63) | `0x0000` |
| Force Shield (3)  | `0x5bf1c` | `03 00 64 00 0f 00 3f 00 17 00 3f 00 01 00 00 00` | `64 00` | **100** | (63,23,63) | `0x0001` |
| Heavy Shield (4)  | `0x5bf2c` | `04 00 96 00 10 00 3f 00 3f 00 3f 00 00 00 00 00` | `96 00` | **150** | (63,63,63) | `0x0000` |
| Super Mag (5)     | `0x5bf3c` | `05 00 c8 00 10 00 3f 00 35 00 21 00 04 00 00 00` | `c8 00` | **200** | (63,53,33) | `0x0004` |

(None/default struct at `0x5beec` is all-zero with `+0xe = 0xffff`; it is the
"no shield" placeholder loaded as the initial `tank+0xc6` in tank-init
`FUN_3a16_05a2.c:26-28` / `FUN_3a16_0320.c:21-22`.)

### id -> tier-name proof (three independent code paths)

1. `+0` ids run 1..5 in cost-ascending order; manual cost ladder is Mag $10k <
   Shield $20k < Force $25k < Heavy $30k < Super $40k (`catalogs/02_defenses.md`).
2. **Super Mag = id5**: `FUN_3319_01fe.c:63-66` (the laser/`Plasma Laser` path)
   special-cases `DAT_5f38_61e0` (id5): instead of damaging, it RECHARGES the
   shield. That is the manual's "Super Mags ... immune to lasers."
3. **Mag Deflector = id1**: `FUN_2a4a_1349.c:108-114` special-cases
   `DAT_5f38_61d0` (id1): a shell landing on a mag-deflector tank's pixels returns
   1 (detonation suppressed) — the "deflect" behaviour, lowest HP (55).
4. **Force Shield = id3**: bounce keys on `flags & 1` (`FUN_2a4a_1349.c:116` ->
   `FUN_2a4a_2487`); only id3 has bit0 set.

### Flag-bit semantics (`shielddef+0xc`)  [FACT for the reads; bit meanings = Interp from call sites]

- `bit0 (0x1)` = deflect/bounce projectile (Force Shield id3). `FUN_2a4a_1349.c:116`.
- `bit1 (0x2)` + `bit2 (0x4)` = "has Mag upward-push side-effect". `FUN_4191_0004`
  returns `flags & 6`; set on Mag Deflector (0x2) and Super Mag (0x4) — exactly the
  two tiers the manual gives the Mag push. Used as the per-tank mag-push gate
  (Target 3).
- `bit3 (0x8)` = a third bounce variant (`FUN_2a4a_1349.c:123` -> `FUN_2a4a_273e`);
  NOT set on any shipping shield.

### EDIT TO APPLY — `scorch-py/scorch/weapons.py` lines 88-94

Current values are GUESSES (`hp=100/250/400/600/800`) and are all wrong. Replace the
`hp=` in each shield `params`:

```python
Item(40, "Mag Deflector",10000,   2, 2, "shield", behavior="equip", params={"hp": 55,  "push": True}),
Item(41, "Shield",       20000,   3, 3, "shield", behavior="equip", params={"hp": 100}),
Item(42, "Force Shield", 25000,   3, 3, "shield", behavior="equip", params={"hp": 100, "deflect": True}),
Item(43, "Heavy Shield", 30000,   2, 4, "shield", behavior="equip", params={"hp": 150, "failproof": True}),
Item(44, "Super Mag",    40000,   2, 4, "shield", behavior="equip", params={"hp": 200, "push": True, "laser_immune": True}),
```

(Force Shield HP == normal Shield HP == 100 in the binary; the manual's "generally
capable of sustaining more damage than normal shields" is NOT reflected in `+2`.
This is a real divergence between manual prose and code — record it, do not
"correct" the bytes. `failproof` is now cosmetic: see Target 2.)

---

## TARGET 2 — Shield-failure probability  (PROVEN ABSENT)  [FACT: negative result]

**There is no stochastic shield-failure mechanic in the static image.** No
probability constant exists to recover.

### RNG identified, then shown uninvolved

- RNG core = `FUN_3bf9_0099` (lagged-Fibonacci/XOR over a 250-word state array
  `DAT_5f38_ea12`, cursor `DAT_5f38_ec06`; `:14-21`). Modulus roll = `FUN_3bf9_048b`
  (`rand()%n`, `:13-15`). There is NO LCG: scanning the whole file for the standard
  multipliers `0x41c64e6d / 0x015a4e35 / 0x000343fd / 22695477` (little-endian)
  returns 0 hits each.
- No shields.cpp function (`FUN_4191_0004/0034/0262/0339/03d4/0455/068c/06ca/079c`)
  calls any RNG (grep of all 9 for `FUN_3bf9_*` = none).

### Every writer of `tank+0x96` (shield HP), classified — none RNG-gated

| Site | Action | Class |
|---|---|---|
| `FUN_3a16_0245.c:26`, `FUN_3a16_0320.c:19` | `=0` in field-init block | tank spawn/reset |
| `FUN_3a16_135d.c:20,23`; `FUN_4912_0b04.c:38,47` | save, `=0`, redraw, **restore** | draw save/restore (no net change) |
| `FUN_3a16_0f44.c:24` | `=0` in redraw helper | draw |
| `FUN_4191_0034.c:17` | `-= damage` | absorption |
| `FUN_4191_0034.c:48` | `=0` in the `damage >= HP` branch | **deterministic** destruction by overflow |
| `FUN_4191_0262.c:12,14` | `+= d`, clamp to `def+2` | recharge |
| `FUN_4191_0455.c:41` | `=0` on swap to a different def | **deterministic** shield swap |
| `FUN_4191_0455.c:46` | `= def+2` | arm (full HP) |
| `FUN_4755_0283.c:2416` | `=0` after Teleport-Shield fade anim | **deterministic** teleport |

(`FUN_1af7_2201`, `FUN_1000_768f`, `FUN_22a5_07b1` hits are `-0x96` = negative stack
offsets, not the tank field.)

### No tier-exemption-next-to-a-roll signature

Heavy(`61dc`)/Super(`61e0`) ptrs appear only in `FUN_2a4a_1349`, `FUN_21b5_0003`,
`FUN_3319_01fe`, `FUN_4912_09a9`, `FUN_26b3_00a4` — none calls RNG. The two
tier-tests that look exemption-shaped are benign: `FUN_4912_09a9.c:34-35` (Heavy/Super
draw a double ring — cosmetic) and `FUN_3319_01fe.c:63-66` (Super Mag laser-recharge —
a benefit). There is also no "can-fail" flag bit the failure code could have keyed
on: Heavy and normal Shield both carry `flags == 0x0000`.

### Interpretation

The manual's "shield failures which often plague lesser shields" maps, in code, to
the deterministic overflow-destruction at `FUN_4191_0034.c:48`: lesser shields have
far less HP (55/100/100) than Heavy/Super (150/200), so they "fail" (collapse) under
far less cumulative damage. Heavy/Super are "immune to the failures" because their
high `+2` HP rarely overflows, plus Super Mag self-recharges off blasts. (Fact: no
RNG path. Interpretation: that the manual prose refers to the HP-overflow collapse.)

### EDIT TO APPLY — `scorch-py/scorch/constants.py`

`SHIELD_FAILURE_CHANCE = (1, 200)` (lines 91-94) is fabricated. **Remove it**, or
set it to disabled with a citation. Recommend:

```python
# Shield-failure mechanic: PROVEN ABSENT from the v1.5 binary.  No shields.cpp
# function calls the RNG (FUN_3bf9_0099/048b); every writer of tank+0x96 is
# deterministic (arm/absorb/recharge/overflow-destroy/swap/teleport).  The
# manual's "shield failures" = the deterministic HP-overflow collapse in
# FUN_4191_0034.c:48 (lesser tiers have 55/100/100 HP vs Heavy 150 / Super 200).
SHIELD_FAILURE_CHANCE = None      # no stochastic failure exists in v1.5
```

The `"failproof"` param on Heavy Shield (weapons.py) becomes a no-op flag; keep it
only if other code reads it, otherwise drop it.

---

## TARGET 3 — Mag push / Force-Shield deflect / direct-hit chip

### 3a. Mag-Deflector / Super-Mag upward force  (RECOVERED, byte-exact)  [FACT]

NOT in an overlay (`SCORCH_FP.EXE` contains zero `CD 3F` INT-3Fh thunks). The push
is applied by `FUN_2a4a_28b4` (runtime far `0x1a4a:0x28b4`, **file `0x23754`**),
invoked once per in-flight projectile per physics frame via a callback-list node
registered by `FUN_2a4a_2a40`, gated on the active shield's `flags & 6`.

Disassembly (file `0x23754`+, verified, `vaddr` shown is runtime offset):

```text
28b4: enter 8,0; push si; push di
28ba: mov  si,[bp+6]                 ; si = projectile index
28c8: les  bx,[bp+8]; ... mov [bp-4]/[bp-2] ; tank far ptr
28db: cmp  word es:[bx+0x18],0; je 0x28f4      ; gate: tank+0x18 != 0
28e8: lcall 0x2a16,0x11f6                       ; FUN_3a16_11f6(tank) shield-strength guard
2902: cmp tank owner (+0x2a/+0x2c) vs shooter; je skip   ; not own shell
2924: fld qword [bx+0x14]; fild [bp-8]=tank.x[+0xe]; fsubp ; round
293f: cmp di,-0x0f; jl skip;  2944: cmp di,0x0f; jle ...  ; |dx| <= 15 band
...  (vertical band: 0 < dy <= [0xef3a] >> 2)
; --- velocity push ---
29a1: fld qword [bx+4]; fldz; fcompp; ... je 0x2a08       ; ONLY push if vx != 0
29b6: cmp word [0x5140],0; je 0x29e1                       ; FireDelay != 0 ?
29ca: fld qword [bx+0xc]; fild [0x5140]; fdivr dword [0x1cf2]; faddp  ; vy += 50.0/FireDelay
29ee: fld qword [bx+0xc]; fadd  dword [0x1cf2]             ; (FireDelay==0) vy += 50.0
2a03: fstp qword [bx+0xc]                                  ; store vy
```

`bx+0xc` = vy (double), `bx+4` = vx (double), base = projectile array
`DAT_5f38_ceb8`, stride `0x6c`. Screen-Y grows down and the integrator steps
`py -= vy*dt`, so increasing vy = upward push (matches manual).

**Force constant** = `DAT_5f38_1cf2`, file `0x57a72`, bytes `00 00 48 42`,
**f32 = 50.0** (read as `dword ptr` by both `fdivr`/`fadd`, so f32 is authoritative;
f64 of those 8 bytes = 3.4e10, meaningless). Per-frame upward velocity increment =
`50.0 / FireDelay`.

**FireDelay** = `DAT_5f38_5140`, file `0x5aec0`, bytes `64 00`, **i16 = 100**
(default). So default per-frame kick = **50.0 / 100 = 0.5** added to vy.

NOTE: `0x1cf2` is the SAME constant `constants.py:24` already calls
`GRAVITY_SCALE = 50.0`. The engine has no dedicated mag-push magnitude — it adds the
gravity-scale value to vy. The push's strength relative to gravity is therefore
fixed by that shared 50.0 (and by `1 / FireDelay`).

**"Falls fast enough" cutoff**: there is NO explicit velocity-threshold constant.
The defeat is geometric: the kick is bounded (`50/FireDelay` per frame) and only
applied inside the band `|dx| <= 15`, `0 < dy <= ef3a/4`. A fast shell crosses the
band in fewer frames, gets fewer kicks, and is not lifted clear before gravity
carries it through. `DAT_5f38_ef3a` (band height seed) reads 0 statically (file
`0x64cba`, bytes `00 00`) because it is runtime-initialised world geometry, same
BSS-class as gravity/wind/dt (`DAT_5f38_ce9c/cea4/ceac` also read 0).

### 3b. Force-Shield deflect magnitude  (RECOVERED, byte-exact)  [FACT]

`FUN_2a4a_2487` (the `flags & 1` bounce, invoked from `FUN_2a4a_1349.c:120`):
reflect velocity about the surface normal, renormalize to pre-bounce speed, then
scale both components by a retention factor.

- `DAT_5f38_1d5c`, file `0x57adc`, bytes `00 00 00 40`, **f32 = 2.0** — the
  reflection doubling factor (`(in_ST1 - in_ST0) * 2.0`, `:79`).
- `DAT_5f38_1d60`, file `0x57ae0`, bytes `66 66 66 66 66 66 e6 3f`, **f64 = 0.7** —
  post-bounce velocity retention (`vy *= 0.7; vx *= 0.7`, `:88-89`). 30% speed lost
  per Force-Shield deflect.

### 3c. Per-direct-hit chip amount  (NO SEPARATE CONSTANT)  [FACT]

The manual's "a weapon which hits a shield directly will not explode, though it will
damage the shield slightly" is just the ordinary absorption path: a direct hit
deals its own damage value `D` to `tank+0x96` via `HP -= D` (`FUN_4191_0034.c:17`).
There is no distinct "chip" immediate; the chip == the projectile's damage,
absorbed. Detonation is suppressed because the shield interception (mag cancel /
force bounce in `FUN_2a4a_1349`) fires before the projectile's `+0x50` detonation
predicate runs.

### EDITS TO APPLY — `scorch-py/scorch/constants.py`

Replace the four RECONSTRUCTED guesses (lines 79-90) with the recovered facts:

```python
# Mag-Deflector / Super-Mag upward push (FUN_2a4a_28b4 @ file 0x23754, reached via
# the per-frame callback list registered by FUN_2a4a_2a40 gated on shielddef+0xc & 6).
# Per frame, for a shell with vx != 0 inside |dx|<=15 and 0<dy<=ef3a/4 over the tank:
#   vy += MAG_PUSH_ACCEL / FIREDELAY      (vy up = away from ground)
MAG_PUSH_ACCEL = 50.0             # DAT_5f38_1cf2 f32 @0x57a72 (== GRAVITY_SCALE; engine
                                  #   reuses the gravity-scale constant, no dedicated mag value)
MAG_PUSH_FIREDELAY = 100          # DAT_5f38_5140 i16 @0x5aec0 (divisor; default kick = 0.5/frame)
MAG_PUSH_DX = 15                  # horizontal half-band (px), cmp di,+/-0xf at vaddr 0x293f
# Mag fast-fall cutoff: NO explicit constant in the binary; defeat is geometric
# (bounded kick over a fixed band).  MAG_PUSH_RANGE/MAG_FAST_FALL_VY were guesses; drop.
FORCE_DEFLECT_REFLECT = 2.0       # DAT_5f38_1d5c f32 @0x57adc (reflection factor, FUN_2a4a_2487)
FORCE_DEFLECT_RETENTION = 0.7     # DAT_5f38_1d60 f64 @0x57ae0 (speed kept after bounce; 30% lost)
# Direct-hit "chip": NO separate constant; the hit's own damage is absorbed via
# tank+0x96 -= damage (FUN_4191_0034.c:17).  Remove DIRECT_HIT chip guesses.
```

Delete `MAG_PUSH_RANGE`, `MAG_FAST_FALL_VY`, `FORCE_DEFLECT_RANGE`,
`FORCE_DEFLECT_ACCEL` (all fabricated; the real geometry is `MAG_PUSH_DX` + the
runtime band height, and the deflect is the reflect/retention pair above).

---

## Irreducible-from-static-image items (with proof)

1. **Mag fast-fall velocity cutoff** — does not exist as a constant. Proof: the push
   routine `FUN_2a4a_28b4` (file `0x23754`-`0x2a0d`) contains no velocity-magnitude
   compare; the only guards are `vx != 0`, `|dx|<=15`, `0<dy<=ef3a/4`. The "fast fall
   defeats it" behaviour is emergent from the bounded per-frame kick.
2. **Band height `DAT_5f38_ef3a`** — value is runtime-initialised (static bytes
   `00 00` at file `0x64cba`), same class as gravity/wind/dt (`ce9c/cea4/ceac`, all
   static-zero). Not statically determinable; a port picks a screen-proportional
   value. This is the only shield-push quantity that is genuinely runtime-only, and
   it is geometry, not a tuning magnitude.

Everything else in all three targets is recovered byte-exact above.
