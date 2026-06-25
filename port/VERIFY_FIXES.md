# VERIFY_FIXES — adversarial check of this session's gameplay fixes vs decompiles

Static RE only; SCORCH.EXE never executed. All facts read directly from the
decompiles (`scorch-re/decompiles/FUN_*.c`) and from raw bytes of
`1.5/SCORCH.EXE` via `objdump -b binary -m i8086` / `struct.unpack`. Offset map
used: CODE `file_off = 0x6a00 + (ghidra_seg-0x1000)*0x10 + off`; DATA
`file_off = 0x55d80 + seg_off`.

## Result table

| # | Item | Verdict |
|---|---|---|
| 1a | Kill award values (4000/500, -1500, -2000) | PASS |
| 1b | Survival pool (players*1000 BASIC / 5000 else) | PASS |
| 1c | Per-hit NORMAL (health) award multiplier | **DIVERGENCE** (binary 30x, port 1x) |
| 1d | Per-hit SHIELD award multiplier (2x) | PASS |
| 1e | Friendly-fire per-hit penalty | **DIVERGENCE** (binary -15x normal / -1x shield; port flat -1x) |
| 1f | "Binary credits BOTH +0xba AND +0xbe" | **DIVERGENCE** (award path writes ONLY +0xbe; claim is false) |
| 2 | Shield HP 55/100/100/150/200 + no RNG failure | PASS |
| 3 | Tosser opener / nearest-landing / cavern gate / +-10/+-2 | PASS |
| 4a | Riot wedge 45/60 half-angle, turret-aimed | PASS |
| 4b | Plasma ROUND(base*scale), no battery | PASS (structure); base value is a flagged guess (40 vs recovered 30/45) |
| 5 | Floor-bounce band -50<vy<50 on vy (e4e4) | PASS |

**Divergence count: 3** (items 1c, 1e, 1f). 1f is a documentation/claim error,
not a gameplay-value error; 1c is the load-bearing gameplay bug.

---

## Item 1 — CASH model

### Method
Disassembled `FUN_4098_0308` (file 0x37688), `FUN_1000_17a6` (0x81a6),
`FUN_1000_1816` (0x8216), `FUN_2089_0166` (0x173f6) from raw EXE bytes, and
emulated `FUN_1000_17a6` to resolve the per-hit multiplier the catalog tagged
BLOCKED. Read callers `FUN_3a16_0fe8` (normal hit) and `FUN_4191_0034` (shield
hit) to fix the meaning of `param_7` and `param_5`.

### 1a/1b — PASS
`FUN_4098_0263.c:19,28,31` give kill awards `0xfa24`=-1500 (self), `0xf830`=-2000
(teammate), 4000 (BASIC) / 500 (else). `0xfa24` = 64036-65536 = -1500;
`0xf830` = 63536-65536 = -2000. `FUN_4098_00f3.c:22,27` give survival pool
`DAT_5f38_50d4*1000` (BASIC) / 5000 (else). `constants.py:125-130` match byte for
byte.

### 1c — DIVERGENCE (the real bug). Binary per-hit NORMAL award = 30 * damage; port = 1 * damage.

`param_7` is the hit kind, fixed by the callers:
- `FUN_3a16_0fe8.c:60` (tank-health damage) calls `FUN_4098_0308(..., local_4, local_4>>0xf, 0)` -> **param_7 = 0 = NORMAL/health hit**, param_5 = damage.
- `FUN_4191_0034.c:25,30` (shield damage) calls `FUN_4098_0308(..., <shield dmg>, ..., 1)` -> **param_7 = 1 = SHIELD hit**, param_5 = damage.

Disassembly of `FUN_4098_0308` enemy-NORMAL branch (offset 0x49 in the function):
```asm
49: mov cx,[bp+10]      ; cx = param_6 (damage hi)
4c: mov bx,[bp+0e]      ; bx = param_5 (damage lo)
4f: xor dx,dx
51: mov ax,0x1e         ; ax = 30   <-- the recovered multiplier
54: call 0:0x17a6       ; FUN_1000_17a6 = 32x32->32 long-multiply -> 30 * damage
...  push dx; push ax; push p2; push p1; call 0459   ; award 30*damage
```
`FUN_1000_17a6` is `__lmul` (`DX:AX * CX:BX -> DX:AX`). With `DX:AX = 30`,
`CX:BX = (param_6:param_5) = damage`, the result is `30 * damage`. Emulated over
damage in {1,5,17,100,255,1000}: exact `30*damage` each time.

Port `scoring.py:57`:
```python
else:  _award(attacker, int(damage * HIT_POINT_MULT))   # HIT_POINT_MULT = 1.0
```
This is the enemy-NORMAL-hit path (`shield_hit == False`). Binary awards `30 *
damage`; port awards `1 * damage`. **Off by 30x on the most common scoring event.**

**Correction:** `scoring.py:11` set `HIT_POINT_MULT = 30` (and rename to reflect
it is the normal-hit multiplier). The catalog's "[BLOCKED] multiplier inside the
wrapper" was wrong: the constant is the plain immediate `mov ax,0x1e` at
function offset 0x51, not inside the BCD library. (`RECOVERED_CASH.md:11,120-123`
and `catalog 13:169` both say PARTIAL/BLOCKED; this VERIFY recovers it.)

### 1d — PASS. Enemy SHIELD-hit award = 2 * damage.
`FUN_4098_0308` enemy-SHIELD branch (offset 0xca):
```asm
ca: mov dx,[bp+10]   ; dx = damage hi
cd: mov ax,[bp+0e]   ; ax = damage lo
d0: add ax,ax        ; (dx:ax) = (damage) << 1
d2: rcl dx,1         ;        = 2 * damage
... call 0459
```
Port `scoring.py:55`: `_award(attacker, C.SCORE_SHIELD_HIT_MULT * int(damage))`,
`SCORE_SHIELD_HIT_MULT = 2`. Matches.

### 1e — DIVERGENCE. Friendly-fire per-hit penalty is split (-15x normal, -1x shield); port uses flat -1x.
`FUN_4098_0308` friendly branches:
- NORMAL friendly (offset 0x6b): `ax=0xffe2` (=-30), `call 17a6` -> `-30*damage`,
  then `push 0; push 2; call 1816` -> `(-30*damage)/2 = -15*damage`.
- SHIELD friendly (offset 0xe6): `ax=0xfffe` (=-2), `call 17a6` -> `-2*damage`,
  then `/2` -> `-1*damage`.

`FUN_1000_1816` is the 64-bit signed long-divide; the `push 0; push 2` operands
are the divisor 2. Port `scoring.py:53`: `_award(attacker, -int(damage))` for ALL
friendly hits. Correct only for the shield case by coincidence; the normal
friendly-fire penalty should be `-15 * damage`.

**Correction:** in `award_hit`, split the friendly branch by `shield_hit`:
`-15*damage` when `not shield_hit`, `-1*damage` when `shield_hit`. (Note this
also means friendly fire is gated on `5148 != 0` i.e. non-BASIC, which the port
already enforces via the early BASIC return.)

### 1f — DIVERGENCE (claim, not value). The award path credits ONLY +0xbe, never +0xba.
The prompt asks to confirm "the binary credits BOTH money objects (+0xba ranking
AND +0xbe cash)." It does not. `FUN_2089_0166` (the sole credit sink for kill /
hit / survival via `FUN_4098_0459`) writes ONLY `+0xbe`:
```asm
72: add ax,0xbe        ; operand = tank+0xbe
80: call 0:0x7a4       ; read/modify
c6: add ax,0xbe        ; tank+0xbe again
cd: call 0xaf7:0x25c9  ; write tank+0xbe
```
There is no `+0xba` store anywhere in `FUN_2089_0166`. `+0xba` (non-GREEDY rank
value) gets its value through a different path (the `FUN_1aa8_*` money library
used by save/restore), per `RECOVERED_CASH.md:182-188`.

The port's `_award` (`scoring.py:23-24`) credits BOTH `tank.score` and
`tank.cash`. This is a DELIBERATE reconstruction (collapse +0xba -> score,
+0xbe -> cash, credit both, debit only cash in the shop) and is defensible as a
model of the binary's *intent* (combat raises the rank value AND spendable cash;
shopping lowers only cash). But it is NOT what the prompt asserts the binary does.
Verdict: the port's score+cash dual-credit is an acceptable reconstruction; the
prompt's factual claim "the binary credits both money objects" is false for the
award path. No port code change required for this sub-item; the doc claim should
be corrected. `economy.credit` having no ceiling (`economy.py:74`) and
`accrue_interest` being a no-op (`economy.py:121`) are both consistent with the
decompiles (`+0xbe` has no clamp in `FUN_2089_0166`; no function multiplies cash
by INTEREST_RATE).

---

## Item 2 — Shield HP + no stochastic failure — PASS

Verified the 5 shield-def `+2` HP words directly from EXE bytes (the structs the
pointer table `5f38:61cc..61e0` points at, all at seg 0x4f38):

| Tier | struct file_off | +2 bytes | HP |
|---|---|---|---|
| Mag Deflector | 0x5befc | `37 00` | 55 |
| Shield | 0x5bf0c | `64 00` | 100 |
| Force Shield | 0x5bf1c | `64 00` | 100 |
| Heavy Shield | 0x5bf2c | `96 00` | 150 |
| Super Mag | 0x5bf3c | `c8 00` | 200 |

Matches `RECOVERED_SHIELDS.md:69-73` and the port's
`weapons.py` shield rows (55/100/100/150/200). The arm path `FUN_4191_0455.c:46`
sets `tank+0x96 = shielddef+2`; recharge `FUN_4191_0262.c:14` clamps to the same.
No RNG: none of the `FUN_4191_*` shields.cpp functions calls `FUN_3bf9_0099/048b`,
and every writer of `tank+0x96` is deterministic (arm/absorb/recharge/
overflow-destroy at `FUN_4191_0034.c:48`/swap/teleport). `RECOVERED_SHIELDS.md`
TARGET 2 holds.

---

## Item 3 — Tosser AI — PASS

Compared `ai.py:_turn_tosser` (and helpers) against `FUN_4b6b_0007` (opener),
`FUN_4b6b_00fe` (target pick), `FUN_4b6b_033c` (bracket), read directly.

- **Opener** (`FUN_4b6b_0007.c:18-27`): angle = `FUN_3bf9_048b(0x46)+10` = rng(70)+10
  (10..79); mirrored `0xb4-angle` on the crowd-left side; aim_x = midpoint between
  self and the faced wall (`(self.x - ef42)/2 + ef42` left / `self.x + (ef3c -
  self.x)/2` right); aim_y = `ef3a/2` (half screen); power = `FUN_2e50_05e9(self,
  aim_x, ef3a/2, 0)`. Port `ai.py:215-229` matches; it uses `ef42 = 0` (the
  faithful default, `RECOVERED_AI_TOSSER.md:469`), so `tank.x//2` == the binary's
  left-midpoint. Lob into open space, not at the enemy — faithful.
- **Target nearest last landing** (`FUN_4b6b_00fe.c:39-78`): among live, not-yet-
  resolved enemies on self's side of the landing, keep min `|landingX - enemyX|`.
  Port `_enemy_nearest_x` (`ai.py:251-258`) keys on `lx` = last landing x. Faithful.
- **Cavern steepen-gate** (`FUN_4b6b_033c.c:28`): `(50d8==0) || ((ef40+ef38)/2 <
  e348)`. Port `_tosser_steepen_gate` (`ai.py:261-268`): non-cavern -> always;
  cavern -> `h//2 < landing_y`. With ef40=0, ef38=h-1 the midpoints agree. Faithful.
- **+-10 / +-2 steps** (`FUN_4b6b_033c.c:23-39`): overshoot -> `power -= 10`;
  short+high (gated) -> `angle += 2` toward 85 / `-= 2` toward 95 (band [85,95]
  frozen) AND `power += 10`; short+low -> `power += 10`. Port `ai.py:236-248`
  reproduces all three mutually-exclusive branches and the [85,95] dead band.

Documented adaptation (not a divergence in the four named mechanics): the port
triggers the opener on `state.last_landing is None` (single-entry model), whereas
the binary triggers `_0007` on "this tank has no live locked target." This is the
known single-entry fold (`RECOVERED_AI_TOSSER.md:8.1`). The four mechanics the
prompt asked to confirm are byte-faithful.

---

## Item 4 — Riot wedge + Plasma — PASS (plasma base value flagged)

### 4a — Riot wedge 45/60, turret-aimed — PASS
`FUN_3f76_000d` IS present in the EXE (file 0x3616d) but absent from the Ghidra
decompile set because it carries two unpatched FP escapes (`CD 3B` at +0x25,
`CD 38` at +0x29) that desynced the disassembler. Confirmed by disassembling the
raw bytes: prologue `enter 8,0; push si; push di; cmp [0x519a],sp`, then
`mov bx,[0xe344]; imul bx,0x34; mov bx,[bx+0x120e]; add bx,bx; mov ax,[bx+0x60f8]`
— reading the EXTENT table at `5f38:60f8` indexed by `2*120e[type]`, exactly as
`RECOVERED_FP.md` Target 1 describes.

Constant tables read byte-for-byte from the EXE:
```
5f38:60f8 = 24 00 -> 36   (Riot Charge extent)
5f38:60fa = 3c 00 -> 60   (Riot Blast extent)
5f38:60fc = 2d 00 -> 45   (Riot Charge half-angle, deg)
5f38:60fe = 3c 00 -> 60   (Riot Blast half-angle, deg)
5f38:6100 = deg2rad 0.017453293 (table boundary confirmed: exactly 2 entries)
```
Center = turret aim (`FUN_3f76_000d:63` calls `FUN_4912_0ad4` -> `tank+0x92`,
mirrored 180-a if facing left). Port `weapon_behaviors.py:176-191`
(`RIOT_WEDGE_HALF` = {Charge:45, Blast:60}; `aim = turret angle`;
`carve_wedge(x,y,radius,half,aim)`) matches. The cite "FUN_3f76_000d" is correct.

### 4b — Plasma ROUND(base*scale), no battery — PASS (structure); base value flagged
`FUN_33a1_1061` (round-setup, file 0x2b471) computes `120e[type] = ROUND(
DAT_5f38_1204[type] * DAT_5f38_50da)` — base radius times EXPLOSION_SCALE, no
battery operand on the FP stack. `FUN_3f76_03bd` reads only `120e[type]` and
sweeps `0..0x168` (0..360 deg). Base radii read from EXE: rec 17 = 30
(`5f38:1578 = 1e 00`), rec 18 = 45 (`5f38:15ac = 2d 00`).

Port `_det_plasma` (`weapon_behaviors.py:198-212`) uses `eff_radius =
blast * explosion_scale` with NO battery term — the recovered structure is
faithful. Caveat (self-flagged in the port docstring): it uses the weapon's
`blast=40` rather than the recovered byte-exact 30/45, and `eff_radius` does not
apply `ROUND()` (the binary rounds via `FUN_1000_14df`). These are flagged
approximations on the radius VALUE, not on the recovered structure. If byte
exactness is wanted: base 30 (low) / 45 (high), `round(base*scale)`.

---

## Item 5 — Floor-bounce band — PASS

`FUN_2a4a_1349.c:76-77` (the slow-bounce floor stop):
```c
if ((param_3 == DAT_5f38_ef38) &&                 // shell on the floor row
    (DAT_5f38_1d4c < DAT_5f38_e4e4) &&            // -50.0 < vy
    (DAT_5f38_e4e4 < (double)DAT_5f38_1cf2))      // vy < 50.0
  { detonate; return 0; }
```
Constants read from EXE:
- `DAT_5f38_1d4c` (file 0x57acc) = f64 `00 00 00 00 00 00 49 c0` = **-50.0** (read
  as f64; the compare against the double `e4e4` is 8-byte).
- `DAT_5f38_1cf2` (file 0x57a72) = f32 `00 00 48 42` = **50.0** (the
  `(double)DAT_5f38_1cf2` cast widens the f32).
- `DAT_5f38_e4e4` = pre-bounce vertical velocity, saved at `FUN_2a4a_0b1f.c:71`.

So the band is `-50.0 < vy < 50.0`, and the quantity is `vy` (pre-bounce). Only
RUBBER(3)/SPRING(4) reach this test; all other modes detonate on the floor
(`FUN_2a4a_1349.c:70`). Port `physics.py:253-265` reproduces both the mode gate
(`mode == 3 or mode == 4`) and `if -50.0 < proj.vy < 50.0: return False`
(detonate). Faithful. The port's `proj.saved_vy = proj.vy` (`physics.py:159`)
correctly captures the pre-bounce value, matching e4e4.

---

## Summary

Three divergences. Only one is a gameplay-value error and it is large:

1. **`scoring.py` HIT_POINT_MULT must be 30, not 1** (item 1c). Enemy normal-hit
   scoring is `30 * damage` in the binary (recovered from `mov ax,0x1e` at
   `FUN_4098_0308` +0x51). The port awards 30x too little on every direct tank hit
   in STANDARD/GREEDY.
2. **`scoring.py` friendly-fire penalty must split** (item 1e): `-15 * damage`
   normal, `-1 * damage` shield. Port uses flat `-1 * damage`.
3. **Doc claim correction** (item 1f): the award path credits ONLY `+0xbe`, not
   both `+0xba` and `+0xbe`. The port's score+cash dual-credit is a defensible
   reconstruction of intent, but the binary does not write `+0xba` in the award
   path. No port-code change required; fix the assertion in `RECOVERED_CASH.md` /
   `scoring.py` comments.

Items 2, 3, 4, 5 are byte-faithful (plasma base radius is a self-flagged
approximation on the value only; the no-battery / ROUND(base*scale) structure is
correct).
