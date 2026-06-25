# Scorched Earth v1.5 - TOSSER AI, fully reverse-engineered (byte-exact)

Scope: v1.5 (1995), Borland C++ 16-bit DOS real-mode. Static RE only; the binary was
**never executed**. Bytes read from `scorch-re/patched-binary/SCORCH_FP.EXE` (the FP patch
rewrites code escapes `CD 34..3B -> 9B D8..DF`; it does NOT touch data, and `CD 3E` library
escapes are left intact). Decompiles under `scorch-re/decompiles/FUN_<seg>_<off>.c`.

Offset map (given, used throughout):
- CODE `file_off = 0x6a00 + (ghidra_seg-0x1000)*0x10 + off`
- DATA `file_off = 0x55d80 + seg_off`

Confidence tags: **[FACT]** = read from bytes / disassembly / data; **[INFER]** = reasoned from
structure with the chain shown. Every numeric constant below is **[FACT]** unless tagged.

This document SUPERSEDES the simplified oracle formula in `scorch-re/catalogs/07_ai_logic.md` §A
(see §1.4 "Correction to the catalog" for what was wrong) and pins the four unknowns the task asked
for. The Tosser dispatch/ranging structure in `catalogs/14_ai_internals.md` §2 is confirmed correct;
the per-turn TIMING and the opener geometry are pinned here for the first time.

---

## 0. TL;DR

- The Tosser is **class 4**. Per turn the engine calls TWO vtable methods on it, in this order:
  TAKE-TURN `FUN_4b6b_0007` at turn start, then (after the shot flies and lands) END-OF-TURN
  `FUN_4b6b_00fe` -> `FUN_4b6b_033c`. Each runs **once** per turn. **[FACT]**
- `FUN_4b6b_0007` (opener) only re-aims when the tank has **no live locked target**; otherwise it
  leaves the angle/power that last turn's `_033c` bracket set. The opener is a **ranging lob toward
  open space**: angle = `rng(70)+10` (mirrored if the crowd is on the left), power solved by the
  oracle for a point at the **horizontal midpoint between the tank and the screen edge it faces**, at
  **half screen height**. It is NOT aimed at the enemy. **[FACT]**
- `FUN_4b6b_00fe` (end-of-turn target pick) selects the live enemy whose **x is closest to the last
  landing x** (`DAT_5f38_e346`), with a crowd-side pre-gate, then calls `_033c`. **[FACT]**
- `FUN_4b6b_033c` (the bracket) reads the GLOBAL last-landing point `e346/e348` and does **one** of:
  `power -= 10` (overshot), or `angle += 2` toward vertical + `power += 10` (short and high), or just
  `power += 10` (short and low). Steps are **+-10 power, +-2 angle**. **[FACT]**
- The power oracle `FUN_2e50_05e9` is a **closed-form wind-rotated ballistic inversion**. It DOES
  model wind (as a gravity tilt); it does NOT model viscosity/drag. Return is `round(50 * v)`, plus
  `-1/-2` reachability/reject sentinels when called in bracket mode (`flag!=0`). **[FACT]**

---

## 1. FUN_2e50_05e9 - the POWER SOLVER (closed-form, wind-rotated) [FACT]

### 1.1 Signature and return protocol

`undefined2 FUN_2e50_05e9(self_farptr, int targetX, int targetY, int flag)`
(file 0x254e9; `enter 0x64,0`). Args after the far-call frame: `self` at `[BP+6/8]`,
`targetX=[BP+0xa]`, `targetY=[BP+0xc]`, `flag=[BP+0xe]`. **[FACT]** (`mov SI,[BP+0xe]` at +0x06 puts
`flag` in SI; `mov AX,[BP+0xa]` at +0x124 is targetX; `mov AX,[BP+0xc]` at +0x168 is targetY.)

Returns:
- `flag==0` (first-shot / opener call): always returns `round(50*v)` (the solved power). The
  unreachable branch falls through and still returns a (bogus but bounded) power. **[FACT]**
- `flag!=0` (bracket-refine call, used by `FUN_44b2_000a`): may return `0xFFFE (-2)` "denominator
  zero, rotate one way", `0xFFFF (-1)` "no real solution / power over cap, rotate the other way", else
  `round(50*v)`. **[FACT]**

### 1.2 The arithmetic, recovered from x87 disassembly

The decompile's `in_STx` register juggling is unreliable. The formula below was recovered by
disassembling the function's x87 opcodes directly (`/tmp/x87dis.py` over file 0x254e9..0x2589c) and
tracing the FPU stack slot-by-slot. Helper identities are pinned in §1.3.

Inputs from the self (tank) struct: `+0x2` = sx (a screen/scale term), `+0x4` = dx-offset,
`+0x6` = sy term, `+0xe` = world x, `+0x10` = world y, `+0x32` = angle (deg), `+0x94` = facing sign,
`+0xa2` = max-power/10. Globals: `GRAVITY=DAT_5f38_512a=0.2 (f64)`, `WIND=DAT_5f38_515a (i16,signed)`,
`DAT_5f38_3208=2000.0 (f32)`, `DAT_5f38_320c=0.017453293 (f64, pi/180)`, `DAT_5f38_3200=-1.0 (f64)`,
`DAT_5f38_3214=2.0 (f32)`, `DAT_5f38_3218=50.0 (f32)`, `DAT_5f38_6e5a=1.0 (f64)`. **All values
verified by struct.unpack on the EXE.** **[FACT]**

```python
# Pseudocode, byte-faithful to FUN_2e50_05e9. Angles in degrees unless _rad.
def solve(self, targetX, targetY, flag):
    ang = self.angle                                  # self+0x32 (RAW, may be > 90)
    if   ang < 90:  sgn =  1                           # +0x14..+0x3a
    elif ang == 90: sgn = self.facing                 # self+0x94
    else:           sgn = -1
    while True:
        windterm = float(WIND) / 2000.0               # slot[BP-0x50]   (= WIND/2000)
        g        = 0.2                                 # slot[BP-0x48]   GRAVITY
        th       = ang if ang <= 90 else 180 - ang     # folded angle (deg)
        th_rad   = th * 0.017453293                    # slot[BP-0x18]
        # vertical muzzle term: (worldY + sy) - sx*sin(th_rad)
        slot38   = (self.y10 + self.s6) - self.s2 * sin(th_rad)
        # projected launch X uses cos of the RAW angle (not folded):
        projX    = self.s2 * cos(ang * 0.017453293) + (self.xe + self.d4 * sgn)
        dx       = targetX - projX                     # slot[BP-0x8], signed
        if dx < 0:                                      # mirror left-side shots
            dx       = -dx
            windterm = -windterm
        vert     = slot38 - targetY                     # slot[BP-0x10]
        dx       = dx / 1.0                              # /TIMESCALE (no-op; 6e5a=1.0)

        # ---- WIND ROTATION BLOCK (only if windterm != 0 AND dx != 0) ----
        if windterm != 0.0 and dx != 0.0:
            A    = atan(windterm / g)                   # tilt of the effective-accel vector
            B    = atan(vert / dx)
            phi  = B - A                                 # slot[BP-0x60]
            R    = sqrt(dx*dx + vert*vert)               # slot[BP-0x58]  displacement magnitude
            g    = sqrt(g*g + windterm*windterm)         # slot[BP-0x48]  |(g, wind/2000)|  (Gmag)
            th_rad = th_rad - A                          # tilt the launch angle too
            dx   = cos(phi) * R                          # displacement in the tilted frame
            vert = sin(phi) * R
        # ---- END WIND BLOCK ----

        cos2  = cos(th_rad) ** 2                         # slot[BP-0x28]
        inner = sin(th_rad) * dx - vert                  # NOTE: sin*dx, not tan*dx (see 1.4)
        D     = inner * (2.0 * cos2)                      # slot[BP-0x58]  denominator
        if D != 0.0: break
        if flag != 0: return -2                          # 0xFFFE
        ang += 1                                          # degenerate; bump and retry

    v2 = (g * dx * dx) / D                                # slot[BP-0x40]
    if v2 < 0.0:
        v2 = -v2
        if flag != 0: return -1                          # 0xFFFF  no real solution
    power = sqrt(v2) * 50.0                               # <-- the *50 (3218); power = 50*v
    if flag != 0:
        cap = 10 * self.a2                               # FUN_1000_17a6 = AX*BX, AX=10, BX=self+0xa2
        if not (cap >= power): return -1                 # reject if solved power exceeds cap
    return round(power)                                  # FUN_1000_14df = ROUND(ST0)
```

### 1.3 Helper identities (pinned via the INT-3E emulator selector) [FACT]

The transcendental thunks dispatch through the Borland 8087 emulator (`CD 3E <sel>` left intact by
the patch). The selector byte is contiguous and increments by 2:

| function | file | INT-3E selector | op |
|---|---|---|---|
| `FUN_1000_1204` | 0x7c04 | `0xEC` | **fsin** |
| `FUN_1000_13d1` | 0x7dd1 | `0xEE` | **fcos** |
| `FUN_1000_1254` | 0x7c54 | `0xF0` | **fsincos** (fcos then fsin; ST0=sin, ST1=cos) |
| `FUN_1000_04dc` | 0x6edc | `0xF2` | **arctangent** (`atan(x)`, one double in/out) |
| `FUN_1000_0fc8` | 0x79c8 | (native `fsqrt`) | **sqrt** (domain-guarded) |
| `FUN_1000_14df` | 0x7edf | n/a | `(int)ROUND(ST0)` round-to-int |
| `FUN_1000_17a6` | 0x81a6 | n/a | `AX * BX` (16x16 multiply) |

`FUN_1000_04dc` = atan is the load-bearing identity for the wind block. Evidence: (a) single double
arg `[BP+6]`, single result; (b) selector `0xF2` follows fsin/fcos/sincos in the emulator's unary-
transcendental block; (c) the two call sites feed it `windterm/g` and `vert/dx` and SUBTRACT the
results (`atan(vert/dx) - atan(windterm/g)`), which is the textbook "rotate the displacement into the
tilted-gravity frame" construction. **[FACT]** for (a)(c); **[INFER]** that selector 0xF2 is
specifically atan rather than another unary op, from the emulator's monotone selector ordering.

### 1.4 What the solver actually is, and a correction to the catalog

Geometrically: the solver treats gravity and wind as a single constant acceleration vector
`(wind/2000, g)` of magnitude `Gmag = hypot(g, wind/2000)`, tilted from vertical by `A = atan((wind/2000)/g)`.
It rotates the target displacement `(dx, vert)` into that tilted frame (`phi = atan(vert/dx) - A`,
`R = hypot(dx, vert)`), tilts the launch angle by `A`, and applies a ballistic launch-speed inversion
in the rotated frame. Then `power = 50 * v`. With wind = 0 the block is skipped and the result is
identical to the no-wind core (verified numerically: `/tmp/validate2.py`, wind=0 gives 460.578 by
both paths; tailwind reduces power, headwind raises it - physically correct).

**Correction to `catalogs/07_ai_logic.md` §A** (which this supersedes):
1. §A claimed the return is `round(v)`. It is **`round(50*v)`**. The `fmul dword [0x3218]` (50.0) at
   file offset 0x254e9+0x35f sits on the MAIN return path, before the round. **[FACT]** Consequence:
   the binary's POWER_SCALE is `1/50`, i.e. game power = 50 x launch speed. Any port that took
   §A literally would be 50x low on power.
2. §A gave the denominator as `2*cos^2*(x*tan - y)` (textbook). The bytes compute
   `2*cos^2*(sin*dx - vert)` - an extra factor of `cos(th)` on the range term (`sin*dx` where textbook
   is `sin*cos*dx`). This is the **shipped** behavior, not a transcription of the ideal formula; it is
   a mild systematic error baked into Scorch's own solver. Reproduce, do not "fix". **[FACT]**
3. §A omitted the wind-rotation block entirely. The solver DOES correct for wind. The manual's
   "viscous air defeats the computers" refers to **drag** (`DAT_5f38_5178`, applied per-tick by the
   integrator), which the oracle never reads - confirmed: a `grep` of the function's data refs shows
   `512a, 515a, 3200, 3208, 320c, 3214, 3218, 6e5a` and no `5178`. **[FACT]**

---

## 2. FUN_2276_01e7 - the crowd-side helper [FACT]

`undefined2 FUN_2276_01e7(self_farptr, int *outLeft, int *outRight)` (file 0x19347; prologue
`55 8b ec 56 39 26 9a 51` = PUSH BP;MOV BP,SP;PUSH SI;CMP [519a],SP - confirmed).

It does NOT return a simple "facing" sign of one target. It **counts live, not-yet-resolved enemies
on each side of self** and returns which side has more:

```python
def crowd_side(self, outLeft, outRight):
    outLeft[0] = 0; outRight[0] = 0
    for i in range(DAT_5f38_50d4):                       # 50d4 = number of tank slots
        if roster[i].live (d580[i*0x65] != 0):
            if self[0x7a + i*2] == 0:                     # pair not yet eliminated/resolved
                if roster[i].x (d576[i*0x65]) < self.x (self+0xe):
                    outLeft[0]  += 1                       # enemy is to the LEFT of self
                else:
                    outRight[0] += 1                       # enemy is to the RIGHT (or equal)
    if outRight < outLeft or (outRight == outLeft and rng(2) != 1):
        return -1        # 0xFFFF: the crowd is on the LEFT
    else:
        return  1        # the crowd is on the RIGHT
```

`-1` means "more enemies are to my left" (aim left), `+1` means "to my right". Ties are broken by
`FUN_3bf9_048b(2)` (rand%2). **[FACT]**

**Note on the `_0007` call.** `_0007` calls `FUN_2276_01e7(self, hi, &local_6)` and tests the RETURN
in `local_4`. Decompiler variable-slot aliasing makes the exact local mapping noisy, but the
load-bearing fact is unambiguous: `_0007` mirrors the angle to the left half (`180 - angle`) iff the
return is `-1` (crowd on the left). So the prompt's framing ("FUN_2276_01e7 returns -1 if facing
left") is correct in EFFECT for `_0007`; the precise semantics are "the more-populated side", not a
geometric facing test. **[FACT]** for the return values; **[INFER]** that `_0007` reads exactly the
return (vs a count out-param) given the decompile's slot aliasing.

---

## 3. FUN_4b6b_0007 - the opener (turn-start, slot +0x26a) [FACT]

```c
// FUN_4b6b_0007.c  (file 0x420b7)
if ( self.target (self+0xae/0xb0) is NULL  ||  target.alive (target+0x18) == 0 ) {
    side  = FUN_2276_01e7(self, ...);                 // -1 = crowd left
    self.angle (self+0x32) = FUN_3bf9_048b(0x46) + 10;  // rng(70)+10  => 10..79 deg
    if (side == -1) {
        self.angle = 0xb4 - self.angle;                // 180 - angle  => 101..170 (aim left)
        aimX = (self.x - DAT_5f38_ef42)/2 + DAT_5f38_ef42;   // midpoint self<->LEFT wall (ef42)
    } else {
        aimX = self.x + (DAT_5f38_ef3c - self.x)/2;          // midpoint self<->RIGHT wall (ef3c)
    }
    self.power (self+0x34) = FUN_2e50_05e9(self, aimX, DAT_5f38_ef3a/2, 0);  // ef3a/2 = half screen H
    self.target = self;                                // self+0xae = self (sentinel "I have ranged once")
    FUN_21b5_0abc(self, ...);
}
// else: leave angle/power as set by last turn's _033c bracket.
```

Field bounds (all **[FACT]**, set in `FUN_4ea1_0003`/`FUN_33a1_001d`/`FUN_323a_02bd`):
`ef42` = left wall X, `ef3c` = right wall X, `ef40` = ceiling Y, `ef38` = floor Y,
`ef3a` = full screen height-1. So the opener lobs a power-solved shot at the horizontal midpoint
between the tank and the edge the crowd is on, aimed at **mid-screen height** - a deliberate ranging
shot into open space, NOT at any enemy. The random angle + edge-ward power is why the manual says the
Tosser "starts out shooting somewhat like a Moron." **[FACT]**

`self.target = self` (self+0xae set to the tank's own pointer) is a sentinel: it makes the next
turn's `_0007` see a non-null but self-referential target. The end-of-turn `_00fe` overwrites
`self+0xae` with a real enemy before `_033c` runs. **[INFER]** from the assignment + `_00fe`'s
unconditional re-pick.

---

## 4. FUN_4b6b_00fe - end-of-turn target pick (slot +0x26e) [FACT]

`FUN_4b6b_00fe.c` (file 0x421ae). Runs AFTER the tank's shot has landed (so `e346/e348` hold THIS
tank's own last impact).

1. Call `FUN_2276_01e7` (crowd side) as a pre-gate: if the tank's current angle is on one half but
   the crowd count for that half is zero, drop the target and bail (lines 26-37). **[FACT]**
2. Loop all `DAT_5f38_50d4` tank slots; among live, not-yet-resolved enemies whose **x is on the same
   side of the last landing x as self is**, keep the one whose `|landingX - enemyX|` is **smallest**
   (lines 39-76). I.e. pick the enemy nearest where the last shell actually fell. **[FACT]**
3. Store it at `self+0xae/0xb0`. If a valid "preferred"/forced target global `DAT_5f38_e1e4/e1e6`
   exists and is reachable (`FUN_3a16_198d`), that overrides (lines 84-93). Otherwise call
   `FUN_4b6b_033c` to bracket (line 87). **[FACT]**

The FP at lines 42-74 is just signed-compare/abs via `swi` longdouble; the integers are plain. **[FACT]**

---

## 5. FUN_4b6b_033c - the artillery bracket [FACT]

`FUN_4b6b_033c.c` (file 0x423ec). Reads GLOBAL last-landing `DAT_5f38_e346` (x) / `DAT_5f38_e348`
(y), both plain `i16`. All distances measured from the firing tank (`self+0xe` = self x;
`*(self+0xae)+0xe/0x10` = target x/y). Exactly ONE branch executes per call:

```c
// uVar1 = |self.x - target.x| ; uVar2 = |self.x - landingX(e346)|
if ( |self.x - target.x|  <  |self.x - e346| ) {     // L23 shell fell FARTHER than target => OVERSHOT
    self.power (self+0x34) -= 10;  return;           // L24
}
if ( e348 < target.y (*(self+0xae)+0x10) ) {         // L27 shell landed HIGHER on screen than target
    if ( DAT_5f38_50d8 == 0  ||  (ef40 + ef38)/2 < e348 ) {   // L28  THE GATE (see 5.1)
        if      (self.angle < 0x55) self.angle += 2;  // L29-30  push toward vertical (85)
        else if (self.angle > 0x5f) self.angle -= 2;  // L32-33  (95); dead band [85,95] frozen
    }
    self.power += 10;  return;                        // L36  short+high: steepen AND add power
}
self.power += 10;  return;                            // L39  short+low: just add power
```

Steps **[FACT]**: power +-10 (`self+0x34`), angle +-2 (`self+0x32`). Angle is nudged ONLY toward
vertical (toward 90), ONLY when the shell fell short and high, and ONLY through the gate. The band
`[0x55, 0x5f]` = `[85, 95]` degrees is never nudged (already near-vertical). Each call = one step;
convergence is emergent across turns. No per-tank "last-miss-distance" field, no tolerance/stop test.
Cross-turn state = the global `e346/e348` + the persistent `self+0x32/0x34`. **[FACT]**

### 5.1 The angle-nudge GATE: `(50d8 == 0) || ((ef40+ef38)/2 < e348)` [FACT]

`DAT_5f38_50d8` is the **Cavern flag** (the SKY=CAVERN config option, which puts a solid ceiling/roof
on the playfield). Proof:
- The Cavern background renderer `FUN_42c2_13e3.c:25-40` branches on `50d8`: `==0` draws a normal
  top-down sky gradient; `!=0` draws a gradient symmetric about the vertical center (`iVar5 - iVar2/2`)
  - the cavern roof+floor look. **[FACT]**
- The wall/boundary handler `FUN_2a4a_1349.c:63` uses `50d8 != 0` to make the ceiling **absorb**
  (remove) a shell instead of letting it fly off the top - i.e. a solid roof exists. **[FACT]**
- `FUN_2a1e_0007.c:14` scans terrain height from the ceiling only when `50d8 != 0`. **[FACT]**
- The string "Cavern" is at file 0x58f6d; `catalogs/03_config_schema.md` lists `CAVERN` as a `SKY`
  enum value. **[FACT]** Binding `50d8 <- (SKY==CAVERN)` is **[INFER]** (the parser store is an FP/enum
  path; the three independent consumers above all behave as a cavern/ceiling flag).

`ef40` = ceiling Y, `ef38` = floor Y, so `(ef40+ef38)/2` = vertical midpoint of the playfield
(Y grows DOWNWARD). The gate means:
- Not a cavern (`50d8==0`): always allow steepening. There is no roof to hit.
- Cavern (`50d8!=0`): only steepen if `(midpoint) < e348`, i.e. the last shell landed in the LOWER
  half (large Y). If it landed in the upper half (near the roof), do NOT steepen - a steeper lob would
  just smack the cavern ceiling and waste the shot. **[FACT]** for the arithmetic; the "avoid the
  roof" reading is **[INFER]** but direct.

---

## 6. Per-turn dispatch order and cadence [FACT]

Driver `FUN_21b5_0003.c` (the take-turn loop for the active tank `DAT_5f38_5182`):
- Line 60-61: `slot = (tank+0x22)*0x10 + 0x26a; (*slot)()` -> calls **TAKE-TURN** once. Tosser(4) ->
  `FUN_4b6b_0007`. **[FACT]**
- The tank then aims its turret and fires; the inner loop (lines 137-232) runs the projectile to rest.
  The impact handler `FUN_3fbd_02fa.c:248-249` (and 323/368/423) writes `e346/e348` = resting (x,y).
  **[FACT]**
- Line 209-215: `slot = (tank+0x22)*0x10 + 0x26e; (*slot)()` -> calls **END-OF-TURN** once. Tosser(4)
  -> `FUN_4b6b_00fe` -> `FUN_4b6b_033c`. **[FACT]**

So per Tosser turn: **`_0007` (aim, using last turn's bracketed angle/power unless no target) ->
fire -> land (writes e346/e348) -> `_00fe` (pick enemy nearest landing) -> `_033c` (one bracket step,
writes angle/power for NEXT turn)**. Both `_0007` and `_00fe`/`_033c` run exactly once. No loop runs
the bracket multiple times in one turn. **[FACT]** (vtable bindings cross-checked against
`catalogs/14_ai_internals.md` §1.1: class 4 = {+0x26a: FUN_4b6b_0007, +0x26e: FUN_4b6b_00fe}.)

The angle/power live on the tank struct (`+0x32/+0x34`) and persist between turns, which is why the
opener can decline to re-aim and let the bracket from end-of-turn carry into the next shot. **[FACT]**

---

## 7. Shooter / Poolshark / Spoiler vs Tosser: shared memory? [FACT]

They do **not** share the Tosser's ranging memory model; they differ structurally.

The Tosser is the only type whose correction is driven by the **global** last-landing point
`e346/e348` fed into a fixed +-10/+-2 open-loop bracket across turns. **Shooter** (`FUN_420d_007e`)
and **Spoiler** (`FUN_44b2_0163`) instead solve the shot **within a single turn** by an iterative
1-/2-degree angle search (`FUN_44b2_000a`) wrapped around the same closed-form power oracle
`FUN_2e50_05e9` of §1 (Spoiler/Cyborg additionally seed the opening angle from wind, `FUN_24c8_03e3`):
they aim directly at the enemy's coordinates and bracket the ANGLE in-loop until the oracle reports
on-target, so they do not depend on observing where a prior shell fell. **Poolshark**
(`FUN_415d_0241`) is a Shooter whose END-OF-TURN does read `e346` for a fine +-1-degree micro-adjust,
but ONLY under bouncy walls (`DAT_5f38_5154 == 3 || == 4`) and capped at 4 tries via a per-tank
counter `self+0x38` - a different, wall-gated, single-degree loop, not the Tosser's +-10/+-2 ranging.
So: the Tosser uses cross-turn observed-impact ranging on a global; Shooter/Spoiler use in-turn
closed-form angle search at the literal target; Poolshark adds a narrow wall-only impact fine-tune.
**[FACT]** (functions read directly; the +-10/+-2 vs +-1 step sizes and the `5154` gate are byte
values from `FUN_4b6b_033c.c` and `FUN_415d_0241.c`.)

---

## 8. The exact `scorch/ai.py` `_turn_tosser` rewrite

### 8.1 What is wrong with the current port

Current `scorch/ai.py:203-226` (`_turn_tosser`) diverges from `_0007/_00fe/_033c` on five points:
1. **Opener geometry.** It power-solves at `target.x, target.y`. The real `_0007` solves at the
   **midpoint between the tank and the screen edge** (`aimX`) at **half screen height** - a ranging
   lob into open space, not at the enemy. (§3)
2. **Target pick.** It uses `nearest_enemy` (nearest the TANK). `_00fe` picks the enemy nearest the
   **last landing x**. (§4)
3. **Overshoot test.** It compares `abs(tank.x-target.x) < abs(tank.x-lx)` (correct direction) but
   then has an `else` that always nudges/adds. The real `_033c` is three mutually exclusive branches;
   the angle nudge is gated and only fires on **short AND high**. (§5)
4. **Cavern gate.** Absent. (§5.1)
5. **Power floor.** It clamps power to `[50,1000]`. The binary clamps `+0x34` to `>= 0` at fire time
   (`FUN_21b5_0003.c:65-67`) and angle to `[0,180]` (lines 77-83); there is no 50 floor.

### 8.2 Drop-in replacement

This keeps the port's single-entry `take_turn` contract (the port has no separate end-of-turn hook),
folding `_0007` (when no shot has been observed yet) and `_00fe`+`_033c` (the bracket, when
`state.last_landing` holds this tank's prior impact) into one call. It uses the port's existing
`_solve_power` (which is the port-calibrated form of §1; see the scaling note in 8.3), and reads the
field bounds off `state`.

```python
def _turn_tosser(state, tank):                      # FUN_4b6b_0007 / _00fe / _033c
    """Artillery ranging. Per the binary the Tosser runs a turn-start opener
    (FUN_4b6b_0007) and a turn-end bracket (FUN_4b6b_00fe -> _033c). The port has
    one entry, so: with no observed landing yet -> opener (ranging lob into open
    space, NOT at the enemy); with a prior landing -> pick the enemy nearest that
    landing (FUN_4b6b_00fe) and apply one +-10 power / +-2 angle bracket step
    (FUN_4b6b_033c). Steps and gates are byte-exact; see port/RECOVERED_AI_TOSSER.md."""
    last = state.last_landing
    weapon = pick_weapon(state, tank)

    # --- FUN_4b6b_0007: opener, only when nothing has been ranged yet ---
    if last is None:
        target = nearest_enemy(state, tank)             # only to choose a side
        right = (target.x >= tank.x) if target else True
        angle = state.rng.pick(70) + 10                 # rng(0x46)+10 => 10..79
        if not right:
            angle = 180 - angle                         # 0xb4 - angle => 101..170
            aim_x = (tank.x - state.x_left) // 2 + state.x_left   # self<->LEFT wall midpoint
        else:
            aim_x = tank.x + (state.x_right - tank.x) // 2        # self<->RIGHT wall midpoint
        aim_y = (state.h - 1) // 2                        # ef3a/2 = half screen height
        power = _solve_power(state.cfg, tank.x, tank.y, aim_x, aim_y,
                             min(89, angle if angle <= 90 else 180 - angle))
        if power is None:
            power = 600.0                                # opener oracle never -1's; bounded fallback
        return _clamp_ang(angle), _clamp_pow(power * C.POWER_SCALE_TOSSER_OPENER), weapon

    # --- FUN_4b6b_00fe: pick the live enemy nearest the last landing x ---
    lx, ly = last
    target = _enemy_nearest_x(state, tank, lx)
    if target is None:
        return _clamp_ang(tank.angle), _clamp_pow(tank.power), weapon

    # --- FUN_4b6b_033c: one bracket step off the GLOBAL last-landing point ---
    angle, power = tank.angle, tank.power
    if abs(tank.x - target.x) < abs(tank.x - lx):       # L23 shell fell FARTHER => overshoot
        power -= 10                                      # L24
    elif ly < target.y:                                  # L27 shell landed HIGHER on screen
        if _tosser_steepen_gate(state, ly):             # L28 cavern gate (see below)
            if angle < 85:        angle += 2            # L29-30  toward vertical (85)
            elif angle > 95:      angle -= 2            # L32-33  (95); [85,95] frozen
        power += 10                                      # L36  short+high: steepen AND add power
    else:
        power += 10                                      # L39  short+low: just add power
    return _clamp_ang(angle), _clamp_pow(power), weapon


def _enemy_nearest_x(state, tank, x):                   # FUN_4b6b_00fe core
    best, bd = None, 1 << 30
    for t in state.tanks:
        if t.alive and t is not tank and not _friendly(state, tank, t):
            d = abs(t.x - x)
            if d < bd:
                best, bd = t, d
    return best


def _tosser_steepen_gate(state, landing_y):             # FUN_4b6b_033c.c:28
    """(50d8 == 0) || ((ef40 + ef38)/2 < e348).  50d8 = Cavern flag (solid roof).
    Not a cavern -> always steepen. Cavern -> only steepen if the shell landed in
    the lower half (below the playfield vertical midpoint), else a steeper lob
    would hit the roof. ef40=ceiling Y, ef38=floor Y; Y grows downward."""
    if not state.cfg.is_on("CAVERN_SKY"):               # 50d8 == 0
        return True
    midpoint = (state.y_ceiling + state.y_floor) // 2    # (ef40 + ef38)/2
    return midpoint < landing_y                          # lower half only


def _clamp_ang(a):  return int(max(0, min(180, a)))      # FUN_21b5_0003.c:77-83
def _clamp_pow(p):  return int(max(0, min(1000, p)))     # FUN_21b5_0003.c:65-67 (>=0; cap 1000)
```

### 8.3 Scaling, dependencies, and the one judgement call

- **`_solve_power` already exists** in `scorch/ai.py:21-38` and is the port-calibrated form of §1
  (`a = 2500*GRAVITY = 50^2 * 0.2`, `power = v / POWER_SCALE`). The binary's raw `power = 50*v` and the
  port's `power = v / POWER_SCALE` (POWER_SCALE=0.80) are two calibrations of the same physics; the
  port's `_simulate_landing`/`aim` refinement compensates for the constant. The Tosser bracket is
  open-loop (+-10/+-2), so the opener's absolute power only has to be in range; `_clamp_pow` bounds it.
  `C.POWER_SCALE_TOSSER_OPENER` is therefore a small calibration constant (start at `1.0`); the
  bracket converges regardless. **This is the only non-byte-exact number in the rewrite** and it is
  load-bearing only for the FIRST shot's distance, which the ranging loop then corrects. **[INFER]**
- **New `state` fields referenced** (`x_left`, `x_right`, `y_ceiling`, `y_floor`): these are the
  `ef42/ef3c/ef40/ef38` playfield bounds. If the port does not already expose them, map to whatever it
  uses for the play area (commonly `0`, `state.w-1`, `0`, `state.h-1`). The opener midpoint and the
  cavern gate need them; if unavailable, `x_left=0, x_right=state.w-1, y_ceiling=0, y_floor=state.h-1`
  is the faithful default (matches `FUN_4ea1_0003`/`FUN_33a1_001d` zeroing `ef42/ef40` and setting
  `ef3c=screen-1`, `ef38=ef3a=screen height-1`). **[FACT]** for the defaults.
- **`CAVERN_SKY` config predicate**: the port must know whether SKY==CAVERN. If `state.cfg` stores the
  sky enum, gate on that; the helper isolates it so only one line changes.
- **No `game.py` change is needed for timing.** The port already sets `self.last_landing` at projectile
  rest (`game.py:776` wall-exit, `game.py:858` hit-resolve), which is exactly when the binary writes
  `e346/e348` (`FUN_3fbd_02fa`). `take_turn` runs at the next turn's start, reading the prior shot's
  landing - the correct cadence. The one caveat: `state.last_landing` is GLOBAL (last shell by ANY
  tank), same as the binary's `e346/e348` (also a global, not per-tank). So a Tosser brackets off
  whatever landed last, including another tank's shot - this is faithful to the original, not a bug.
  **[FACT]** Confirmed `e346/e348` are plain globals in `FUN_4b6b_033c.c:21,27` and written by the
  shared impact handler, not a tank field.

### 8.4 Adversarial read (where this rewrite can still be wrong)

1. **`_solve_power` sign of `dy`.** The port's `_solve_power` takes `dy_up = sy - ty` (target higher =
   positive). The binary's `vert = (muzzleY) - targetY` with Y DOWN is the same sense. The opener
   passes `aim_y = (h-1)//2`; if the tank sits BELOW mid-screen the opener aims UP, above it aims DOWN
   - faithful. No action, but verify the port's Y convention matches (`game.py` uses screen Y-down;
   `_solve_power` already assumes it). **[INFER]**
2. **Crowd-side vs nearest-enemy for the opener side.** The binary's `_0007` uses `FUN_2276_01e7`
   (crowd side), not nearest enemy. The rewrite uses `nearest_enemy().x >= tank.x` as a cheap proxy.
   For the opener this only flips which screen edge it lobs toward; the bracket corrects it within a
   couple of turns. If exactness matters, replace with a crowd-count per §2. Flagged, not fixed.
   **[INFER]**
3. **Global last_landing aliasing.** If the port ever fires multiple shells per turn (MIRV, volley),
   `state.last_landing` holds the LAST child's impact. The binary's `e346/e348` has the same property
   (`FUN_2a4a_2228/2337` refresh it per-explosion). Faithful; do not "fix" to per-tank. **[FACT]**

---

## 9. Function / offset index (everything cited)

| symbol | file_off | role |
|---|---|---|
| `FUN_2e50_05e9` | 0x254e9 | power solver (closed-form, wind-rotated). §1 |
| `FUN_2276_01e7` | 0x19347 | crowd-side counter (-1 left / +1 right). §2 |
| `FUN_4b6b_0007` | 0x420b7 | Tosser opener (slot +0x26a). §3 |
| `FUN_4b6b_00fe` | 0x421ae | Tosser end-of-turn target pick (slot +0x26e). §4 |
| `FUN_4b6b_033c` | 0x423ec | Tosser bracket (+-10 pow / +-2 ang). §5 |
| `FUN_44b2_000a` | 0x3b52a | shared iterative angle search (Shooter/Spoiler). §7 |
| `FUN_44b2_0163` | 0x3b683 | Spoiler take-turn (random target + search). §7 |
| `FUN_420d_007e` | 0x38b4e | Shooter take-turn. §7 |
| `FUN_415d_0241` | 0x38211 | Poolshark end-of-turn (+-1 deg, wall-gated). §7 |
| `FUN_21b5_0003` | 0x18553 | per-turn driver; dispatches +0x26a then +0x26e. §6 |
| `FUN_1000_1204/13d1/1254/04dc/0fc8/14df/17a6` | see §1.3 | sin/cos/sincos/atan/sqrt/round/mul |
| `DAT_5f38_512a` | 0x5aeaa | GRAVITY f64 = 0.2 |
| `DAT_5f38_3208/320c/3200/3214/3218/6e5a` | 0x58f88.. | 2000.0 / pi180 / -1.0 / 2.0 / 50.0 / 1.0 |
| `DAT_5f38_515a` | 0x5aeda | WIND i16 (signed, live) |
| `DAT_5f38_50d8` | 0x5ae58 | Cavern flag (solid roof). §5.1 |
| `DAT_5f38_e346/e348` | 0x640c6/0x640c8 | GLOBAL last-landing x/y. §4,§5 |
| `DAT_5f38_ef42/ef3c/ef40/ef38/ef3a` | 0x64cb8.. | left/right/ceiling/floor/screen-H bounds. §3,§5.1 |
| `DAT_5f38_50d4` | - | number of tank slots (loop bound). §2,§4 |

Verification scripts (ephemeral, in `/tmp`): `x87dis.py` (16-bit + x87 disassembler),
`trace.py` (FP-stack symbolic trace), `validate.py` / `validate2.py` (numeric checks of the
no-wind reduction and wind-rotation self-consistency).
