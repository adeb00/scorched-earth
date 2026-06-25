# RECOVERED_MISC.md - four BLOCKED v1.5 constants, statically resolved

Method: capstone 16-bit disassembly of the FP-patched image
`scorch-re/patched-binary/SCORCH_FP.EXE` (CD 34-3B INT escapes rewritten to
9B D8-DF so the x87 ops decode), plus the lifted decompiles and catalogs.
The binary was NOT executed.

Address formulas (both validated against known patch entries and the
INTEREST_RATE constant):
- CODE file_off = `0x6a00 + (label_seg - 0x1000)*0x10 + off`
  (the far-call segment byte in an instruction is `label_seg - 0x1000`; e.g.
  `lcall 0x3912,...` targets Ghidra label seg `0x4912`).
- DATA file_off = `0x55d80 + seg_off` (DS = 5f38).

Result summary:

| # | Target | Verdict | Value |
|---|--------|---------|-------|
| 1 | LIGHTNING-hit damage | RECOVERED (byte-exact) | base **10** |
| 2 | Floor-bounce velocity cutoff `DAT_5f38_1d4c` | RECOVERED (byte-exact) | **-50.0** (band -50..+50 on vy) |
| 3 | WRAP wall mode 5 | RECOVERED (instruction-exact) | **DETONATES** (does not wrap) |
| 4 | Per-round cash interest | IRREDUCIBLE - proven NOT PRESENT | n/a |

---

## TARGET 1 - LIGHTNING-hit DAMAGE = 10 (RECOVERED, byte-exact)

### Call chain (all instruction- or decompile-confirmed)

1. Storm trigger `FUN_42c2_1789` (sky type `DAT_5f38_5110==3`): on `rng(4)==1`
   calls the strike `FUN_480f_0219`. [FUN_42c2_1789.c:15-19]
2. `FUN_480f_0219` -> `FUN_480f_0390` (recursive fractal bolt). Each bolt
   segment is traced by the Bresenham line walker `FUN_271b_0733`, which calls
   a per-pixel callback `(*param_5)(seg,x,y)` for every pixel.
   `FUN_480f_0390.c:18` passes the callback as far ptr `0x480f:0x000c`
   (Ghidra collapsed offset `0xc`, seg `0x480f` into `param_5`).
3. The per-pixel callback is **`FUN_480f_000c`** (NOT lifted by Ghidra;
   disassembled here). It reads the framebuffer pixel colour at (x,y) via the
   read-pixel far ptr `[0xeef8]`, then:

```
480f:0070  push di ; push si ; lcall [0xeef8]   ; ax = pixel colour at (x,y)
480f:0079  mov [bp-2], ax
480f:007c  cmp word [bp-2], 0x50 ; jge 0xc3      ; colour >= 0x50 -> terrain/object
480f:0082  cmp word [0x513c], 0  ; je  0xad      ; (colour < 0x50 = TANK pixel)
                                                 ;   gate: DAT_5f38_513c = HOSTILE_ENVIRONMENT
480f:0089  push 1                               ; param_3 = 1
480f:008b  push 0x0a                            ; param_2 = 10   <-- LIGHTNING DAMAGE
480f:008d  mov ax,[bp-2] ; mov bx,8 ; cdq ; idiv bx   ; ax = colour/8 = TANK INDEX
480f:0096  imul ax,ax,0xca                      ; * 0xca (tank struct stride)
480f:009a  add ax,0xd568                        ; + base  (= index*0xca - 0x2a98)
480f:009d  push ds ; push ax                    ; param_1 = far ptr to tank struct
480f:009f  lcall 0x3912,0x04b2                  ; -> FUN_4912_04b2(tank, 10, 1)
480f:00a7  mov word [0xee44], 1                 ; arm post-strike death sweep
```

Byte verification (file offsets):
- `480f:008b` bytes `6a 0a` = `push 0x0a` (push 10). [the damage immediate]
- `480f:0089` bytes `6a 01` = `push 1` (flag).
- `480f:009f` bytes `9a b2 04 12 39` = `lcall 0x3912:0x04b2` -> Ghidra `FUN_4912_04b2`.
- `480f:0082` bytes `83 3e 3c 51 00` = `cmp word [0x513c],0` (HOSTILE_ENVIRONMENT gate).

### Colour map (catalog 11:242-243, confirmed against FUN_2a4a_1349:100-128)
`colour/8 = tank index`, `colour%8 = sub-pixel kind` (==5 is a shield pixel).
Tank pixels occupy the player-colour band `< 0x50`; dirt is `0x50..0x68`;
object markers are `>= 0x69`. So lightning deposits damage when a bolt pixel
lands on a tank's colour band; the call then `xor ax,ax; ret 0` (480f:0140),
which STOPS the Bresenham line at the struck tank. Damage is therefore applied
ONCE per bolt path that reaches a tank.

### Damage application (decompile-confirmed)
`FUN_4912_04b2(tank, amount=10, flag=1)` [FUN_4912_04b2.c]:
- bumps hit counters `tank+0x52`, `tank+0x66`,
- `eff = FUN_4191_0034(tank, 10)` = **shield-absorption resolver**: if
  `amount < shield(+0x96)` the shield eats it all and `eff=0`; else shield
  breaks and `eff = amount - shield`. [FUN_4191_0034.c:15-31]
- `if (eff>0 && flag) FUN_3a16_0fe8(tank, eff, 0)` applies `eff` to the tank's
  HP/cash long `+0xa2/+0xa4`. [FUN_4912_04b2.c:18-20]

So lightning is base damage **10**, gated on HOSTILE_ENVIRONMENT, passed through
the SAME shield path a shell uses (matches the prior reconstruction note: a
shield absorbs lightning exactly like a shell hit).

### Adversarial check
Is `0x0a` an offset/colour rather than damage? No: it is `param_2` of
`FUN_4912_04b2`, and `FUN_4191_0034`'s only use of `param_2` is the
shield/HP subtraction (`+0x96 - param_2`, return `param_2 - shield`). It is the
damage magnitude. The other pushed values are the far ptr (param_1) and the
flag `1` (param_3). Confirmed.

### PORT EDIT - `scorch/constants.py` and `scorch/hazard.py`
`scorch/hazard.py:53` currently reads:
```python
LIGHTNING_DAMAGE = 20          # RECONSTRUCTED: per-strike damage.  Not byte-pinned
```
Change to:
```python
LIGHTNING_DAMAGE = 10          # FACT: push 0x0a at FUN_480f_000c (480f:008b),
#   param_2 of FUN_4912_04b2(tank, 10, 1).  Gated on HOSTILE_ENVIRONMENT
#   (DAT_5f38_513c, 480f:0082).  Applied per struck tank through the shield
#   resolver FUN_4191_0034 -> FUN_3a16_0fe8 (shield absorbs as for a shell).
```
Keep the existing routing through the shield-respecting hook
(`damage.apply_tank_damage`); only the magnitude (20 -> 10) and the FACT
provenance change. No `constants.py` edit is required unless you prefer to
centralise it there; if so add `LIGHTNING_DAMAGE = 10` next to the damage block
(constants.py:59-67) and import it.

---

## TARGET 2 - FLOOR-bounce velocity CUTOFF `DAT_5f38_1d4c` = -50.0 (RECOVERED)

### Byte value
- `DAT_5f38_1d4c` file_off `0x57acc`, bytes `00 00 00 00 00 00 49 c0` = **-50.0** (double).
- `DAT_5f38_1cf2` file_off `0x57a72`, bytes `00 00 48 42` = **50.0** (float).

### Instructions (FUN_2a4a_1349, floor branch, modes RUBBER=3 / SPRING=4 only,
when the projectile sits exactly on the floor row `di == ef38`):
```
2a4a:148f  fld   qword [0x1d4c]      ; load -50.0
2a4a:1495  fcomp qword [0xe4e4]      ; compare with e4e4
2a4a:149a  fnstsw [bp-2] ; sahf
2a4a:14a3  jae   0x14d3              ; if -50.0 >= e4e4 -> skip stop (keep bouncing)
2a4a:14a6  fld   qword [0xe4e4]      ; load e4e4
2a4a:14ab  fcomp dword [0x1cf2]      ; compare with 50.0
2a4a:14b0  fnstsw [bp-2] ; sahf
2a4a:14b9  jae   0x14d3              ; if e4e4 >= 50.0 -> skip stop
2a4a:14bb  ... call 0x211c ; call 0x2228 ; mov [0xce98],1   ; DETONATE (slow-bounce stop)
```

### What `e4e4` is (resolved, not assumed)
`DAT_5f38_e4dc / e4e4` are the saved pre-bounce **velocity** components, not
position. Integrator stores them at:
```
2a4a:0d80  fld qword [bx+4]  ; +4  = vx  -> fstp [0xe4dc]
2a4a:0d97  fld qword [bx+0xc]; +0xc = vy -> fstp [0xe4e4]
```
(+4/+0xc are velocity per catalog 10 s.2.) The same block at
`FUN_2a4a_1349:16a0-16d6` damps `e4dc/e4e4` by `DAT_5f38_1d54`=0.75 and tests
`e4dc^2 + e4e4^2` against `DAT_5f38_1d58`=2000.0 - a squared-SPEED test, which
only makes sense for velocity. So `e4e4` = vy.

### Meaning
The slow-bounce floor stop fires when the projectile is on the floor row AND
the **vertical velocity is in the band `-50.0 < vy < 50.0`**. Outside that band
(fast vy, up or down) the RUBBER/SPRING shell keeps floor-bouncing. The
decompiled predicate `(DAT_5f38_1d4c < e4e4) && (e4e4 < (double)DAT_5f38_1cf2)`
is now byte-confirmed as `(-50.0 < vy) && (vy < 50.0)`.

### Supporting constants (byte-read, for the port's bounce block)
| sym | file_off | bytes | value |
|-----|----------|-------|-------|
| `1d4c` | 0x57acc | `00 00 00 00 00 00 49 c0` | -50.0 (f64) |
| `1cf2` | 0x57a72 | `00 00 48 42` | 50.0 (f32) |
| `1d54` | 0x57ad4 | `00 00 40 3f` | 0.75 (f32) bounce-vel damp |
| `1d58` | 0x57ad8 | `00 00 fa 44` | 2000.0 (f32) squared-speed re-detonate |
| `1d24` | 0x57aa4 | `9a 99 99 99 99 99 e9 3f` | 0.8 (f64) bounce energy |
| `1d34` | 0x57ab4 | `00..f0 bf` | -1.0 RUBBER coef |
| `1d3c` | 0x57abc | `00..e0 bf` | -0.5 PADDED coef |
| `1d44` | 0x57ac4 | `00..00 c0` | -2.0 default coef |

### PORT EDIT - `scorch/physics.py`
`handle_walls()` floor branch (physics.py:250-260) currently OMITS the cutoff
and notes it BLOCKED. Replace the floor `elif` with the byte-exact stop. The
struck-axis velocity at the floor is `proj.vy` (port convention: screen-Y down,
vy>0 = up; the integrator's vy is `proj.vy`). Apply the band test against the
PRE-bounce vy (the value at floor contact, before the coef multiply):

```python
elif y >= floor_y:
    if mode == 3 or mode == 4:                  # RUBBER / SPRING bounce off floor
        # Slow-bounce floor STOP, FUN_2a4a_1349:148f-14b9 (byte-exact):
        #   stop (detonate) iff  -50.0 < vy < 50.0  at the floor row.
        #   1d4c = -50.0 (f64), 1cf2 = 50.0 (f32).  e4e4 = pre-bounce vy.
        if -50.0 < proj.vy < 50.0:
            return False                        # detonate: slow vertical bounce
        code = _WALL_Y
        reflect_to = floor_y
    else:
        return False                            # non-bounce modes detonate on floor
```
Note: this uses the velocity at floor contact; in the port that is `proj.vy`
immediately before the reflection coef is applied below. Keep the existing
`>6-bounce` energy decay; the cutoff just adds the early stop the binary has.

---

## TARGET 3 - WRAP wall mode 5 = DETONATES (RECOVERED, instruction-exact)

The manual (Landscape Menu) describes WRAP as "wrap to the opposite edge."
A prior disassembly suspected DETONATE. The instructions settle it: **mode 5
DETONATES the airborne projectile at every field edge; there is no
wrap-to-opposite-edge code path in FUN_2a4a_1349.**

### Side wall (FUN_2a4a_1349, off-x branch)
```
2a4a:13a1  cmp word [0x5154], 5      ; live wall mode == WRAP ?
2a4a:13a6  jne 0x13bf
2a4a:13a8  call 0x211c               ; FUN_2a4a_211c (erase tank-shadow scratch)
2a4a:13ad  push di ; push si
2a4a:13b1  call 0x2228               ; FUN_2a4a_2228 = DETONATION DISPATCH
2a4a:13b7  mov word [0xce98], 1      ; ce98 = "detonated" flag
```

### Ceiling (FUN_2a4a_1349, off-top branch) - identical
```
2a4a:1419  cmp word [0x5154], 5
2a4a:141e  jne 0x1437
2a4a:1421  call 0x211c
2a4a:1429  call 0x2228               ; DETONATE
2a4a:142f  mov word [0xce98], 1
```

### What `FUN_2a4a_2228` is (decompile-confirmed it is detonation, not reposition)
`FUN_2a4a_2228` [FUN_2a4a_2228.c]: increments the explosion counter
`DAT_5f38_ce94`, calls `FUN_42c2_0a79(1)` (blast palette), and dispatches the
weapon's explosion vtable
`(*(code*)((u2*)&DAT_5f38_1200)[type*0x1a])(...)`. That is the warhead going
off. The reposition-to-edge helper is the SEPARATE `FUN_2a4a_1f5a`, which mode 5
never calls. Modes 1..4 call `FUN_2a4a_1f5a` (snap-to-wall + reflect); mode 5
and mode 0-past-EDGES_EXTENT call `FUN_2a4a_2228` (detonate).

### Verdict
Mode 5 (WRAP) at a side wall or ceiling: erase scratch (211c) -> detonate
(2228) -> set ce98=1. No edge wrap. The manual text is contradicted by the
shipped bytes for the AIRBORNE projectile. (Horizontal wrap of ROLLERS / napalm
flow is a different mechanism gated on `DAT_5f38_510e`, FUN_2a4a_1349:cf-band
and catalog 12; that is terrain-following wrap, not the field-edge wall mode.)

### PORT EDIT - `scorch/physics.py`
`handle_walls()` already implements this correctly (physics.py:226-231,
245-247: mode 5 side wall and ceiling `return False` = detonate, with the
FUN_2a4a_1349:21-26/53-58 cite). **No code change required.** Recommended:
strengthen the comment from "the catalog 07 paraphrase ... is contradicted by
these bytes" to cite the exact instructions:
```python
if mode == 5:                          # WRAP: side wall -> DETONATE
    # FUN_2a4a_1349 (2a4a:13a1 cmp [5154],5 ; 2a4a:13b1 call 0x2228 = detonation
    # dispatch ; 2a4a:13b7 mov [ce98],1).  No wrap-to-opposite-edge path exists
    # for the airborne projectile; the manual's "wrap" text is not what shipped.
    return False
```

---

## TARGET 4 - per-round CASH INTEREST = IRREDUCIBLE (proven NOT PRESENT in v1.5)

Catalog 13 s.3 marked this BLOCKED and hypothesised it lives in an unpatched FP
escape (and the task prompt allows "the writer is only in the INT 3Fh overlay").
The strongest available disproof was run and it inverts the hypothesis: the
accrual does not live in an overlay - **it does not exist in this binary at all.**

### Disconfirming evidence (all from the static image directly)

1. **No overlays.** `CD 3F` (INT 3Fh, the Borland overlay-manager trap) appears
   **0 times** in the file. Declared EXE image = 0x656e0 = file size 0x656e0;
   there is **no overlay region past the image**. Everything executable is in
   the static image. The "INT 3Fh overlay" escape hatch does not apply.

2. **Cash never enters the FPU.** `cash * 0.05` requires converting the integer
   cash long to floating point (FILD), because the rate is a double. Across the
   whole code image (all 760 remaining FP escapes decoded to x87), there are 699
   `FILD` instructions. **None** has displacement `0xa2` or `0xa4` (the cash
   long `+0xa2/+0xa4`). The FILD displacement histogram shows fields `0xa7`,
   `0x8f`, `0xac`, `0xd9`, ... enter the FPU; `0xa2`/`0xa4` never do. Therefore
   `cash * rate` (FP) is never computed anywhere.

3. **Rate `DAT_5f38_5190` has 13 instruction references in 7 functions**
   (the catalog said "exactly two"; that undercount was the only error in its
   analysis). Every one was read/disassembled:
   - `FUN_1dbc_0105` (item annuity): `price = base * ((1+r) - (1+r)^-N)/r`,
     rounded - multiplies an ITEM BASE COST, never cash. [the only legit
     arithmetic user]
   - `FUN_2089_052c`, `FUN_2089_0714`: net-worth display (cash + stock via the
     long/BCD `FUN_1af7_*` ops); the 5190 ref is the embedded annuity, not a
     cash multiply.
   - `FUN_22a5_0005`, `FUN_22a5_141a`: config parser (writes the rate).
   - `FUN_34e0_035e`: FREE_MARKET price recompute.
   - `FUN_44ed_0dd5` (end-of-round rankings): reuses the `0x5190` ADDRESS as a
     running-max scratch over player score doubles (`fld [bx+0x26]; fcomp
     [0x5190]; fstp [0x5190]`); not interest.

4. **Three copies of the double `0.05`** exist (`0x3ba`, `0x5190`, `0x6370`).
   `0x3ba` is the gravity floor (catalog 10:297, FUN_22a5_0005). `0x6370` is used
   only in the rankings screen `FUN_44ed_05cd`/`_0dd5`. Neither is near a cash
   access. No `1.05`/`0.95`/`20.0`-double interest constant exists in the data.

5. **"Earned interest" string** (`5f38:2edf`, the panel label the manual L847
   refers to) is pushed/moved by **0 instructions in the entire 415 KB file**
   (`68 df 2e` and `b8 df 2e` both absent). In this binary a string is shown
   only via a `push offset` + print call. Zero pushes, no overlay to hide it in
   => the label is vestigial.

6. The cash mutator `FUN_3a16_0fe8` does integer add/subtract and clamps to the
   `+0xa6/+0xa8` ceiling. No multiply by a rate.

### Conclusion
In Scorched Earth v1.5 (`1.5/SCORCH.EXE`), `INTEREST_RATE` (0.05) is wired ONLY
to the repeated-use-item annuity. The banked-cash per-round accrual the manual
describes (L1808-1814: "earn interest on money in the bank") is **not
implemented**: cash never enters the FPU, no code multiplies the cash field by
the rate, the display label is unreferenced, and there is no overlay that could
contain hidden code. This is genuine irreducibility by absence, established by
disproof rather than by a missing source.

### PORT EDIT - `scorch/economy.py`
The port currently RECONSTRUCTS interest (economy.py:111-118,
`accrue_interest`: `credit(t, round(t.cash * r))`). That is faithful to the
MANUAL but NOT to the v1.5 binary. Decision is the maintainer's; document both:

Option A (binary-faithful, RECOMMENDED for a "function-for-function" v1.5 port):
make `accrue_interest` a no-op for cash, since the shipped binary accrues none.
```python
def accrue_interest(self, tanks):
    # v1.5 SCORCH.EXE does NOT accrue banked-cash interest: cash (+0xa2) never
    # enters the FPU, no code multiplies it by INTEREST_RATE, the "Earned
    # interest" label is unreferenced, and there is no overlay (RECOVERED_MISC.md
    # Target 4).  INTEREST_RATE drives ONLY the repeated-use annuity
    # (FUN_1dbc_0105), which is handled in update_repeated_use().  Kept as a
    # no-op so the round flow's call site is unchanged.
    return
```

Option B (manual-faithful, if you prefer the documented behaviour): keep the
current `round(t.cash * r)` accrual but ANNOTATE it as a deliberate divergence
from the v1.5 binary (manual L1808; binary applies none). Do NOT present it as
byte-recovered. If kept, the existing clamp-to-ceiling in `credit()` is correct
and the form (`cash + round(cash*r)`) remains an inference, not a recovered fact
- there is no binary form to match, so neither `cash*(1+r)` nor
`cash + round(cash*r)` is "the" v1.5 behaviour.

Either way: the prior claim that the form/rounding is "in an unpatched FP escape"
is withdrawn - there is no such escape.

---

## Provenance index (absolute paths)
- Disassembler helper: `/tmp/scorch_dis.py`
- Binary: `/home/user/Scorched Earth/scorch-re/patched-binary/SCORCH_FP.EXE`
- Lifted decompiles: `/home/user/Scorched Earth/scorch-re/decompiles/`
  (`FUN_2a4a_1349.c`, `FUN_4912_04b2.c`, `FUN_4191_0034.c`, `FUN_3a16_0fe8.c`,
  `FUN_2a4a_2228.c`, `FUN_2a4a_1f5a.c`, `FUN_1dbc_0105.c`, `FUN_22a5_0005.c`)
- Disassembled (NOT lifted by Ghidra): `FUN_480f_000c` (lightning per-pixel
  callback), `FUN_44ed_0dd5` unpatched-escape region.
- Catalogs: `scorch-re/catalogs/10_physics.md`, `11_damage_terrain.md`,
  `13_rounds_scoring_shop.md`, `06_messages_world.md`; `SCORCH_clean.doc`.
