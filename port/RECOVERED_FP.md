# Recovered FP-blocked weapon constants — Scorched Earth v1.5

Static recovery from `scorch-re/patched-binary/SCORCH_FP.EXE` via capstone 16-bit
disassembly + FP-escape decoding. SCORCH.EXE was NOT executed.

**Binary-offset mapping (re-derived and verified this round).** The Ghidra segment
labels in the decompiles are `+0x1000` paragraphs above the true load-image
paragraph. Proof: the data segment `5f38:0000` is known to be at file `0x55d80`,
and `0x6a00 + (0x5f38 - 0x1000)*0x10 = 0x55d80` (MZ header size `e_cparhdr*16 =
0x6a00`). So:

- **CODE**: `file_off = 0x6a00 + (ghidra_seg - 0x1000)*0x10 + off`
- **DATA**: `file_off = 0x55d80 + seg_off` (within `5f38`)

Cross-checked three ways: (a) the equip table at `5f38:1200` reads handler segments
`0x3d1e/0x2fbd/0x2f76/0x25d5/0x26e6` = exactly the decompile labels
`4d1e/3fbd/3f76/35d5/36e6` minus `0x1000`; (b) `5f38:6100` reads back as the
deg2rad double `0.017453293`, `5f38:322e` as PI `3.14159`, `5f38:52aa` as `100.0f`;
(c) disassembling `FUN_3f76_01c1` at the computed offset reproduces its decompile
byte-for-byte (stack check vs `[0x519a]`, then `fild`/`fmul qword [0x6100]`/`fstp`).

**FP-patch convention (confirmed).** The patcher rewrote Borland FP-emulator escapes
`CD 34..3B` -> `9B D8..DF` (WAIT + x87 ESC opcode), padding with `90`. Two routines
on the wedge path were left UNPATCHED (raw `CD 38`/`CD 3B`); I decoded them with the
inverse map `CD 34..3B -> D8..DF` (`/tmp/fpdis.py`), verified against the
already-patched `FUN_3f76_01c1` which uses `9B Dx` natively.

---

## TARGET 1 — Riot / Dirt wedge geometry: RECOVERED (byte-exact)

### What the catalog said, and why it was wrong

Catalog 11 §2.7 and catalog 12 §10/§11 marked the wedge **BLOCKED**, reasoning that
the only arc-sweep primitive `FUN_3f76_01c1` has only full-360 callers (Plasma) and
that the wedge trig was "in the FP-mangled `2a4a` impact bodies." Both premises were
incomplete:

- The wedge is NOT carved by a `2a4a` body. It is carved by `FUN_3f76_01c1` (the same
  arc primitive Plasma uses) called with a **partial** arc.
- That partial-arc caller, `FUN_3f76_000d`, was **absent from the decompile set**
  because it still contained two UNPATCHED FP escapes (`CD 3B` at off `0x32`, `CD 38`
  at off `0x36`) that desynced Ghidra. It does not appear in `_manifest.tsv` or
  `_callgraph.tsv`, which is why the "only full-360 callers" search missed it.

### The handler: `FUN_3f76_000d` (synchronous turret class `(0x0d, 0x3f76)`)

This is the detonation handler for equip records **15 and 16** = **Riot Charge /
Riot Blast** (handler word-pair `{+0x00=0x000d, +0x02=0x2f76}`, byte-read from the
equip table at `5f38:1200`, stride `0x34`). It is a synchronous (non-ballistic)
weapon dispatched from `FUN_2a4a_02f2:35` via `(*_1200[type])()` — matching the
manual: Riot Charge/Blast fire from the turret and are NOT projectiles, unlike Riot
Bomb (`SCORCH.DOC` L1133).

FP-aware disassembly (`file_off = 0x3616d`):

```asm
000d: enter 8,0 / push si / push di / stack-check vs [0x519a]
001e: mov  bx,[0xe344]          ; bx = current weapon-type id  (DAT_5f38_e344)
0022: imul bx,bx,0x34
0025: mov  bx,[bx+0x120e]       ; bx = 120e[type]  (effective radius word, post-round-setup)
0029: add  bx,bx                ; bx = 2 * 120e[type]   (word index)
002b: mov  ax,[bx+0x60f8]       ; ax = EXTENT table[2*120e]   <-- table A @ 5f38:60f8
002f: mov  [bp-8],ax
0032: 9b / df46f8               ; fild  word [bp-8]            ST0 = (double) extent
0036: 9b / dc0eda50             ; fmul  qword [0x50da]         ST0 = extent * EXPLOSION_SCALE (DAT_5f38_50da)
003b: lcall 0,0x14df            ; FUN_1000_14df = ROUND(ST0) -> int
0040: mov  [bp-4],ax            ; [bp-4] = ROUND(extent*scale)  = radial-ring count
0043: mov  bx,[0xe344]/imul/mov bx,[bx+0x120e]/add bx,bx
0050: mov  ax,[bx+0x60fc]       ; ax = HALF-ANGLE table[2*120e] <-- table B @ 5f38:60fc
0054: mov  [bp-6],ax            ; [bp-6] = angular half-width (DEGREES)
0063: lcall 0x3912,0xad4        ; FUN_4912_0ad4() -> turret aim angle (center direction); ax->di
006c: sub  ax,[bp-6]            ; ax = center - half_angle
006f: mov  [bp-2],ax            ; [bp-2] = START angle (deg)
0072: add  di,[bp-6]            ; di    = END angle  = center + half_angle (deg)
0086: mov  si,1
008b: loop si=1..[bp-4]:        ; for each radius ring r=1..count
        push 1                  ;   param_6 = mode 1 (CARVE/clear)
        push si                 ;   param_5 = radius r
        push di                 ;   param_4 = endDeg   = center + half_angle
        push [bp-2]             ;   param_3 = startDeg = center - half_angle
        push [bp+8]/[bp+6]      ;   param_2,param_1 = impact y,x
        call 0x1c1              ;   FUN_3f76_01c1(x, y, startDeg, endDeg, r, 1)
00bc: erase loop (mode 0)       ; redraw arc in background color (visual cleanup)
```

`FUN_4912_0ad4` (clean decompile) returns the shooter's turret angle: `tank+0x92`,
mirrored to `0xb4 - angle` (180 - angle) when the facing flag `tank+0x94 == -1`.
`FUN_3f76_01c1(x,y,startDeg,endDeg,r,mode)` multiplies the two angles by deg2rad
(`5f38:6100`) and, for each angular step (`DAT_5f38_6108`), draws a radial spoke from
`(x,y)` out to radius `r` (`FUN_1000_1204`=sin, `FUN_1000_13d1`=cos, line via
`FUN_271b_0733`). Mode 1 sets the clear color (`ec4e=0xfe`), so the per-pixel callback
`FUN_3f76_0111` clears dirt. Sweeping `r=1..count` fills a solid wedge centered on the
turret, spanning `[center - half_angle, center + half_angle]`, out to `count` rings.

### The two constant tables (byte-exact)

Read from `SCORCH_FP.EXE` at the data offsets the code indexes. Both tables are
exactly **2 entries** (the next word, `5f38:6100`, is the deg2rad double — confirms
the table boundary). Indexed by `2 * 120e[type]`, i.e. record 15 -> index 0,
record 16 -> index 2.

| weapon | record | 120e base | EXTENT `5f38:60f8[2·120e]` | HALF-ANGLE `5f38:60fc[2·120e]` |
|---|---:|---:|---:|---:|
| **Riot Charge** | 15 | 0 | `5f38:60f8` = **36** | `5f38:60fc` = **45°** |
| **Riot Blast**  | 16 | 1 | `5f38:60fa` = **60** | `5f38:60fe` = **60°** |

Byte evidence (LE words):
```
5f38:60f8 = 24 00  -> 36     (Riot Charge radial extent)
5f38:60fa = 3c 00  -> 60     (Riot Blast  radial extent)
5f38:60fc = 2d 00  -> 45     (Riot Charge half-angle, degrees)
5f38:60fe = 3c 00  -> 60     (Riot Blast  half-angle, degrees)
```

The extent values 36 / 60 are EXACTLY the manual blast-radius column (Riot Charge 36,
Riot Blast 60 — `01_weapons.md` rows 16-17). The half-angles 45° / 60° confirm the
manual prose: Riot Blast "destroys a wider angle... and the thickness of the wedge
destroyed is also greater" (`SCORCH.DOC` L1129) — wider angle (60° vs 45° half =
120° vs 90° full) AND greater extent (60 vs 36).

### Recovered formula (Fact)

For Riot Charge / Riot Blast detonation, centered on turret aim angle `theta`
(= `tank+0x92`, mirrored `180-theta` if facing left):

- **angular span** = `[theta - H, theta + H]` where `H` = half-angle in degrees
  (45° Riot Charge, 60° Riot Blast). **Full wedge angle = 2·H** (90° / 120°).
- **radial extent** = `ROUND(E * EXPLOSION_SCALE)` rings, `E` = 36 (Charge) / 60
  (Blast); `EXPLOSION_SCALE` = `DAT_5f38_50da` ∈ {0.5,0.75,1.0,2.0,3.0} per
  catalog 09 §1.5. At scale 1.0 the extent is 36 / 60 pixels.
- No tank damage (the carve path never calls `FUN_4912_04b2`).

### Dirt Charge note (scope)

The carve-wedge handler `{0x000d,0x2f76}` has EXACTLY two equip records (15, 16);
both are riot (dirt-REMOVAL). **Dirt Charge** (manual #30, "expels a cloud of dirt
in a wedge shape", dirt-ADDITION) is NOT bound to this handler — its handler pointer
is linker-fixed data that reads as a raw word, and no dirt-deposit-wedge routine is
present in the decompile set (consistent with catalog 12 §10's BLOCKED note for Dirt
Charge specifically). Recommendation: reuse the recovered wedge GEOMETRY for Dirt
Charge but with a dirt-deposit fill instead of carve, flagged as inference (the
geometry tables are riot-only; Dirt Charge's own extent/angle were not recoverable).

### Exact edit to apply

`scorch-py/scorch/terrain.py` — `carve_wedge` currently hardcodes
`half_angle_deg=35` and carves straight up (`y = cy - dy`), ignoring turret angle.
Replace with the recovered geometry: per-weapon half-angle, centered on the turret
aim. Suggested signature/body:

```python
def carve_wedge(self, cx, cy, r, half_angle_deg, aim_deg):
    """Riot Charge/Blast: clear a wedge of dirt centered on the turret aim.
    RECOVERED (byte-exact) from FUN_3f76_000d + tables 5f38:60f8 / 5f38:60fc:
      angular span = [aim - H, aim + H]; radial extent = r rings.
      H = 45deg (Riot Charge) / 60deg (Riot Blast); r = ROUND(36|60 * scale).
    aim_deg = turret angle (tank+0x92), engine-mirrored to 180-aim when facing left."""
    import math
    a0 = math.radians(aim_deg - half_angle_deg)
    a1 = math.radians(aim_deg + half_angle_deg)
    steps = max(1, int((a1 - a0) / math.radians(1)))   # ~1deg spokes (engine: DAT_5f38_6108)
    for k in range(steps + 1):
        ang = a0 + (a1 - a0) * k / steps
        dxu, dyu = math.cos(ang), -math.sin(ang)       # screen-up = -sin (turret aims up)
        for rr in range(1, int(r) + 1):
            px, py = int(cx + dxu * rr), int(cy + dyu * rr)
            if self.is_dirt(px, py):
                self.write(px, py, C.COL_SKY)
```

`scorch-py/scorch/weapon_behaviors.py` — `_det_riot_wedge` must pass the per-weapon
half-angle (45 Riot Charge / 60 Riot Blast) and the shooter turret angle:

```python
# module constants (byte-exact, 5f38:60f8 / 5f38:60fc):
RIOT_WEDGE = {                  # keyed by the weapon's identity
    "riot_charge": (36, 45),    # (extent E, half-angle H deg)
    "riot_blast":  (60, 60),
}

def _det_riot_wedge(state, proj, x, y):
    """Riot Charge/Blast: clear a turret-centered wedge of dirt, no tank damage.
    RECOVERED: FUN_3f76_000d. extent/half-angle from 5f38:60f8/60fc."""
    E, H = RIOT_WEDGE.get(proj.weapon.key, (36, 45))
    r = round(E * state.explosion_scale)
    aim = state.shooter_turret_angle()      # tank+0x92, 180-a if facing left
    state.terrain.carve_wedge(x, y, r, H, aim)
```

(`proj.weapon.key`/`state.shooter_turret_angle()` are illustrative hooks — wire to
whatever the port already uses for weapon identity and the firing tank's turret
angle. The load-bearing numbers are E∈{36,60}, H∈{45,60}, center=turret aim.)

---

## TARGET 2 — Plasma battery multiplier: PARTIALLY RECOVERED + irreducibility proof

### What the catalog said, and what the bytes show

Catalog 12 §9 claimed the Plasma radius is "REPLACED by an FPU-rounded dynamic value
at fire-time `FUN_33a1_1061.c:52-64`" with a battery->radius multiplier "dropped by
the FP emulator." **The disassembly disproves the battery part of that claim.**

`FUN_33a1_1061` is **round-setup**, not fire-time: its sole caller is
`FUN_33a1_001d:173`, the landscape/round generator (it iterates ALL weapon records,
`si < DAT_5f38_e4f0`). The special-class radius computation, fully decoded
(`file_off = 0x2b471`), is:

```asm
113a: mov ax,[bx+0x1204]    ; ax = DAT_5f38_1204[type] = STATIC base radius word (+0x04)
1143: mov [bp-0xa],ax
1147: 9b / df46f6            ; fild word [bp-0xa]        ST0 = (double) base_radius
114b: 9b / dc0eda50          ; fmul qword [0x50da]       ST0 = base_radius * EXPLOSION_SCALE
114f: lcall 0,0x14df         ; FUN_1000_14df = ROUND(ST0)
1164: mov [bx+0x120e],ax     ; 120e[type] = ROUND(base * scale)
```

There is **no battery operand on the FP stack** — the only multiplier is
`DAT_5f38_50da` (EXPLOSION_SCALE), and the only other operand is the static base
radius word `DAT_5f38_1204[type]`. `FUN_1000_14df` is a pure `ROUND(in_ST0)` (clean
decompile). So for the Plasma records:

```
120e[plasma] = ROUND( base_radius * EXPLOSION_SCALE )
```

with base read byte-exact from the equip table:

| weapon (Plasma handler `{0x03bd,0x2f76}`) | record | base radius `+0x04` |
|---|---:|---:|
| Plasma (low tier) | 17 | **30** |
| Plasma (high tier) | 18 | **45** |

The Plasma detonation handler `FUN_3f76_03bd` reads ONLY `120e[type]` as its sweep
bound (disasm at `0x03d1`: `mov bx,[0xe344]; imul 0x34; mov ax,[bx+0x120e]`), pushes
the literal arc bounds `0` and `0x168` (= 0..360°), and sweeps. No energy/battery
global is read in the handler.

### Irreducibility proof for the battery term

The "battery -> radius" multiplier is **genuinely not present in the decompiled
corpus**, and the radius-computation code that IS present contains no battery term.
Evidence (all Fact):

1. `DAT_5f38_120e` (effective radius) has **exactly one writer** in the entire
   `.c` corpus: `FUN_33a1_1061:51` (round-setup). Every other reference is a read.
   Grep-confirmed across all `FUN_*.c`.
2. `DAT_5f38_1204` (base radius) has **zero writers** — read only at
   `FUN_33a1_1061:49`. It is a static word.
3. No fire-time path recomputes Plasma radius from a battery count. The fire
   dispatcher `FUN_2a4a_02f2` routes Plasma's `(0x0d,0x3f76)` sibling synchronously
   and the `(0x3bd,0x2f76)` detonation reads the round-fixed `120e`. The only
   fire-time "energy" input, `tank+0x9e`, is the launch POWER field; tracing every
   write of `+0x9e` (init=200 `FUN_3a16_0245:36`; slider `FUN_3a16_0b6e`; +/- keys
   `FUN_3a16_0abe`; AI `FUN_38b5_0fe1`) shows it only drives projectile velocity and
   the laser beam length (`FUN_3319_0516:14`, `d506 = power*10`), never the Plasma
   radius.
4. The battery item exists only as a shop label in the corpus
   (`FUN_44ed_0dd5`/`FUN_4755_0283`). The battery-discharge dialog string
   `"Batteries to discharge:"` (`5f38:2f06`) and `"Energy Left"` (`5f38:2c6e`) are
   referenced by NO decompiled function, and the manual's prompt text ("how many
   batteries you want to use") has no matching string in the binary at all. The
   battery-consumption / energy-accounting logic lives in code NOT present in this
   decompile set (overlay or a function Ghidra dropped).

**Conclusion.** Two cases, stated honestly:

- (a) The radius-computation code in the binary (round-setup + the Plasma handler) is
  FULLY recovered and is `ROUND(base * EXPLOSION_SCALE)` with base ∈ {30, 45}. There
  is no battery multiplier in it. This is Fact.
- (b) IF a battery multiplier exists (the manual's "10-75" and the discharge prompt
  imply one), it lives in code absent from this corpus and is therefore irreducible
  from the present material. It is NOT, as the prior catalog asserted, an FP-dropped
  operand inside `FUN_33a1_1061` — that operand is `base * scale`, recovered in full.
  Promoting (b) requires the battery-dialog handler that consumes `5f38:2f06`, which
  is not in the `.c` set (or runtime observation, excluded).

The manual's "10-75" envelope is consistent with the recovered statics WITHOUT a
battery term: base ∈ {30,45} times EXPLOSION_SCALE ∈ {0.5,0.75,1.0,2.0,3.0} yields
radii from 15 up to 135. The low end (~10-15) and the documented spread are explained
by the scale scalar alone; whether batteries add a further per-shot factor cannot be
decided from this corpus.

### Exact edit to apply

`scorch-py/scorch/weapon_behaviors.py` — `_det_plasma` currently fabricates a
`10..75` battery envelope (`PLASMA_R_MIN/MAX`, `(batteries-1)/9`). That linear
battery curve is not in the binary. Two defensible options; pick per fidelity goal:

Option A (match the RECOVERED binary code exactly — recommended for "function-for-
function"): drop the battery term, use the round-fixed radius.

```python
PLASMA_BASE = {"plasma_blast": 30, "plasma_laser": 45}   # 5f38:1204[rec 17/18]

def _det_plasma(state, proj, x, y):
    """Plasma Blast: 360deg turret-independent sweep.
    RECOVERED: radius = ROUND(base * EXPLOSION_SCALE); base 30 (rec17)/45 (rec18),
    byte-read from the equip table. The handler FUN_3f76_03bd reads only 120e; the
    round-setup FUN_33a1_1061 sets 120e = ROUND(base*scale) with NO battery term.
    The manual's battery scaling lives in code absent from the decompile corpus
    (see port/RECOVERED_FP.md, Target 2) -- not modeled here to avoid fabricating
    a curve the binary does not contain."""
    base = PLASMA_BASE.get(proj.weapon.key, 30)
    r = round(base * state.explosion_scale)
    damage.explode(state, x, y, r)
```

Option B (keep a battery feel but flag it as inference): retain a battery scale but
anchor it on the recovered base 30 instead of the invented `10..75` endpoints, and
relabel the comment from "FP-BLOCKED multiplier" to "battery-consumption code absent
from corpus; curve is INFERENCE." Do this only if the port intends to surface the
"how many batteries" prompt; otherwise Option A is the faithful choice.

Either way, the docstring's current claim that the multiplier is "FP-BLOCKED
(catalog 12 §9)" is now incorrect and MUST be corrected: the FP operand was
`base * scale`, fully recovered; the battery term is *absent from the corpus*, a
different and stronger statement.

---

## Summary

| Target | Status | Recovered value(s) | Evidence |
|---|---|---|---|
| Riot wedge half-angle | **RECOVERED (Fact)** | Riot Charge **45°**, Riot Blast **60°** | `5f38:60fc`=45, `5f38:60fe`=60 |
| Riot wedge radial extent | **RECOVERED (Fact)** | Charge **36**, Blast **60** (× scale) | `5f38:60f8`=36, `5f38:60fa`=60 |
| Wedge center | **RECOVERED (Fact)** | turret aim (`tank+0x92`, 180−a if left) | `FUN_4912_0ad4`; `FUN_3f76_000d:63` |
| Wedge mechanism | **RECOVERED (Fact)** | `FUN_3f76_01c1` partial arc, r=1..count | `FUN_3f76_000d` (FP-decoded) |
| Dirt Charge wedge | Inference | reuse riot geometry + dirt fill | no dirt-wedge record/handler in corpus |
| Plasma radius (code present) | **RECOVERED (Fact)** | `ROUND(base·scale)`, base 30/45 | `FUN_33a1_1061:113a-1164`; `5f38:1204` |
| Plasma battery multiplier | **Irreducible from corpus** | absent here; not an FP-dropped operand | proof in Target 2 (4 points) |
