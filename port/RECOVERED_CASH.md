# RECOVERED: Cash-earning mechanism, Scorched Earth v1.5 (byte-cited)

Status: RESOLVED from direct decompile reads. This document corrects two errors
that produced the "$0 all match" bug in the Python port:

1. The struct field map is wrong. `+0xa2/+0xa4` is **HEALTH**, not cash. Spendable
   **CASH lives at `+0xbe`** (a Borland C++ BCD/long money object), not `+0xa2`.
2. Round awards (kill / hit / survival) are credited to the **cash** money object
   `+0xbe` via `FUN_2089_0166`, not to a separate integer score. The port instead
   adds them to a Python `score` int (`scoring.py`), so cash never grows.

All offsets are tank-struct relative (stride `0xca`, base `index*0xca - 0x2a98`).
Decompile cites are `scorch-re/decompiles/FUN_<seg>_<off>.c:line`.

---

## 0. TL;DR fix

The original credits cash at **round end** (survival pool) and **on every scoring
event** (kill bonus, per-hit damage points) through one path:

```
FUN_4098_0263 (kill)  ─┐
FUN_4098_0308 (hit)   ─┼─► FUN_4098_0459 ─► FUN_2089_0166 ─► write money obj at tank+0xbe
FUN_4098_00f3 (survive)┘                                       (team mode: team rec e1ec instead)
```

The shop reads that same `+0xbe` balance for affordability (`FUN_2089_0038:16`)
and debits it on buy (`FUN_1dbc_0364:35`). So cash earned from combat is
immediately spendable in the next shop. The port broke this by routing awards to
`tank.score` and leaving `tank.cash` untouched by combat.

Port fix is in **`scoring.py`** (change award targets from `.score` to `.cash`,
with the `+0xbe` ceiling semantics) plus a one-line correction in **`objects.py`**
(field comments) and **`config.py`/`game.py`** (INITIAL_CASH seeds `+0xbe`, not the
health field). `economy.py` already operates on `tank.cash` correctly and needs no
change beyond the ceiling source (see §6). No change to `game.py` round flow; it
already calls `scoring.survival_award` at the right point (`game.py:1012`).

---

## 1. Does the original credit cash from round performance at ROUND END? YES.

### 1.1 Survival pool — `FUN_4098_00f3` (the end-of-round award)

Called from the main round loop **after** the round resolves:
`FUN_33a1_05ee:41` `FUN_4098_00f3(uVar1);` (the loop runs PLAY_MODE turn dispatch,
then this award, then `e342++` round counter, then the rankings screen
`FUN_3cc4_0983`).

Body (`FUN_4098_00f3.c`):

```c
if (DAT_5f38_e340 == 0) { FUN_4098_025f(); return; }      // :17  nobody survived -> no award
if (DAT_5f38_5148 == 0) {                                  // :21  BASIC (SCORING==0)
    local_6 = DAT_5f38_50d4 * 1000; local_4 = local_6>>0xf;//      pool = num_players * 1000
} else {
    local_4 = 0; local_6 = 5000;                           // :26  STANDARD/GREEDY: flat 5000
}
// non-team branch (DAT_5f38_50ea == 0):
for (iVar2=0; iVar2 < DAT_5f38_50d4; iVar2++)              // :30  per player
  if (((u16*)&DAT_5f38_d580)[iVar2*0x65] != 0) {           //      if alive (d580 mirror)
     ((u16*)&DAT_5f38_d614)[iVar2*0x65] += 1;              // :32  win/survive counter +0x94
     FUN_4098_0459(iVar2*0xca + -0x2a98, 0x5f38, local_6, local_4); // :34  CREDIT pool to that tank
  }
// team branch (DAT_5f38_50ea != 0): split pool among surviving team,
//   FUN_4098_052d to team record e1ec, dead winning-team members get half (FUN_1816(uVar4,2,0))
```

Constants (FACT):
- **BASIC survival pool = `num_players * 1000`** (`DAT_5f38_50d4 * 1000`, line 22).
- **STANDARD / GREEDY survival pool = `5000` flat** (line 27).
- Mode selector `DAT_5f38_5148`: `0` = BASIC. Catalog 13 s.2 pins `5148==0` as the
  only value giving zero per-hit damage points and the flat kill bonus = BASIC.
- Team split: `pool / team_size` (`FUN_1000_1816` 32-bit divide); dead members of
  the winning team receive half-share (`FUN_4098_00f3.c:62` `FUN_1000_1816(uVar4,2,0)`).

The credit target is `+0xbe` (proven in §4/§5). It is NOT clamped to a ceiling
here; the ceiling story in catalog 08 was the health-field misread (§4).

### 1.2 Kill bonus — `FUN_4098_0263`

`FUN_4098_0263.c` (param_1 = attacker far-ptr, param_2 = victim far-ptr):

```c
iVar2 = FUN_3a16_198d(param_1, param_2);            // :16  friendly/enemy test (0 = friendly/self)
if (iVar2 == 0) {                                   //      friendly or self:
   uVar3 = (param_1==param_2) ? 0xfa24 : 0xf830;    // :19  self = -1500 ; teammate = -2000
   FUN_4098_0459(param_1, uVar3, 0xffff);           // :24  credit (sign-extended negative)
} else {                                            //      enemy kill:
   uVar3 = (DAT_5f38_5148 == 0) ? 4000 : 500;       // :27  BASIC +4000 ; else +500
   FUN_4098_0459(param_1, uVar3, 0);                // :33  credit positive
}
if (param_1 != param_2)                             // :35  bump per-attacker kill counter
   *(int*)(param_2 + *(int*)(param_1+0xa0)*2 + 0x52) += 5;
```

- `0xfa24` = -1500 (self-kill), `0xf830` = -2000 (teammate kill) — two's-complement,
  passed with high word `0xffff`. **Negative credit = penalty.**
- Enemy kill: **+4000 BASIC**, **+500 STANDARD/GREEDY** (`DAT_5f38_5148`).

### 1.3 Per-hit damage points — `FUN_4098_0308`

`FUN_4098_0308.c` (param_5 = damage magnitude, param_7 = hit kind):

```c
if (DAT_5f38_5148 != 0) {                           // :19  ALL per-hit awards gated on non-BASIC
  iVar1 = FUN_3a16_198d(...);                        //      friend/enemy
  if (iVar1 == 0) {                                  //      enemy-shield path (param_7==0):
     ... FUN_4098_0459(p, FUN_1000_1816(FUN_1000_17a6(2,0),0xffff,2,0)); // points ~ const
  } else if (param_7 == 1) {                          //      enemy direct-hit (param_7==1):
     FUN_4098_0459(param_1, param_5*2, ...);          // :51  points = 2 * damage  (shield/enemy hit)
  }
}
```

- **BASIC (`5148==0`) awards nothing per hit** (whole body gated by `!=0`). Matches
  the manual: BASIC scores "only for killing tanks and surviving."
- Enemy hit points are **linear in damage** (`param_5 * 2` on the direct-hit branch,
  line 51). The exact multiplier on the other branch routes through the BCD wrapper
  (`FUN_1000_17a6` 16x16->32 multiply + `FUN_1000_1816` divide); the `*2` direct-hit
  form is visible as plain C. [PARTIAL: linear FACT; the shield-branch constant is
  inside the wrapper.]

All three call `FUN_4098_0459`, which lands on the `+0xbe` cash object (§5).

---

## 2. Per-round prize / allowance independent of performance?

Two things, both performance-independent:

1. **INITIAL_CASH seed each round.** `FUN_3a16_0320:52` (per-round tank reset) seeds
   the `+0xbe` cash object from `DAT_5f38_516a/516c`:
   ```c
   uVar4 = DAT_5f38_516a; uVar5 = DAT_5f38_516c;      // :46-47  INITIAL_CASH (long)
   if (DAT_5f38_50ea == 2) { uVar4 = 0; uVar5 = 0; }  // :48-50  team-mode 2: start at 0
   FUN_1af7_02c4(iVar1 + 0xbe, uVar3, uVar4, uVar5);  // :52     seed cash = INITIAL_CASH
   ```
   Catalog 13 s.1.1 confirms `516a/516c` is the config `INITIAL_CASH` long and also
   the pre-round-shop gate (`3000 < DAT_5f38_516a`, FLOW). So INITIAL_CASH is a flat
   per-game starting allowance, not per-round income. (Whether cash is re-seeded
   every round or only at game start depends on whether `FUN_3a16_0320` runs per
   round or per game; it is the per-round tank reset, so absent a save/restore of
   `+0xbe`, banked cash would NOT persist unless preserved elsewhere — see §3 note
   on the save/restore module `FUN_4a4c_*` / `FUN_3a16_04bf/05a2` which serialize
   `+0xba/+0xbe/+0xc2` together. This is the persistence path; the seed only fires
   for a fresh player record.)

2. **Per-round CASH interest accrual — documented, NOT in lifted C [BLOCKED].**
   Manual ("Interest Rate") says banked cash earns `INTEREST_RATE` per round.
   Exhaustively re-verified absent from lifted code (catalog 13 §3, catalog 08 §3):
   - `DAT_5f38_5190` (INTEREST_RATE=0.05) has two referencers only: the config
     parser write (`FUN_22a5_0005:180`) and the repeated-use-item annuity
     `FUN_1dbc_0105` (multiplies item BASE COST, never cash).
   - No function multiplies the cash object by a rate; the "Earned interest" string
     (data 0x2edf) is referenced by no lifted function.
   It lives in one of the ~48 un-patched FP-emulator escapes. The port's
   `economy.accrue_interest` reconstruction is the right call; keep it, but apply it
   to `+0xbe` cash and DROP the bogus INITIAL_CASH ceiling (§6).

---

## 3. Relationship of cash vs score: SEPARATE fields; the binary's awards feed CASH, not a score integer.

The player struct holds **three** BCD/long money objects plus one vestigial int:

| Offset | Role | Evidence |
|---|---|---|
| `+0xba` | cumulative SCORE-as-money: the **ranking value** in non-GREEDY modes | `FUN_3a16_0819:34` reads `+0xba` as the rank key; reset `FUN_3a16_0320:44` |
| `+0xbe` | **spendable CASH**: shop charge/credit + all combat awards land here | `FUN_2089_0166:30-33`, `FUN_2089_0038:16`, `FUN_3a16_0320:52` (INITIAL_CASH) |
| `+0xc2` | third money object (spend/career tracker) | `FUN_2089_00de:16` reads `+0xc2`; reset `FUN_3a16_0320:45` |
| `+0xac` | 16-bit int "score" — **written only to 0, never incremented; vestigial** | only writers: `FUN_3a16_0320:27` (=0); only reader: `FUN_3a16_0c71:24-26` |

`is score == cash?` No — `+0xba` (score-money) and `+0xbe` (cash) are distinct
slots. `credited together?` The award path (`FUN_2089_0166`) writes **only `+0xbe`**
(plus team record in team mode); it does not touch `+0xba`. So in the lifted code,
combat awards credit **cash**, and the displayed "score" column on the rankings
screen is `FUN_3a16_0819` = `+0xba` (non-GREEDY) or cash+stock net worth (GREEDY) —
see `FUN_3cc4_0983:188` which formats the `FUN_3a16_0819` value, NOT `+0xac`.

How `+0xba` itself gets a value is via the `FUN_1aa8_*` money library used by
`FUN_3a16_04bf/05a2` (save/restore) and the lifecycle ctor/dtor `FUN_3a16_0005`/
`FUN_3a16_00a3` (both called from the SAME function `FUN_3014_0330`, confirming
lifecycle not award). The increment of `+0xba` from cash is not isolated to a
single plain-C site (it is inside the BCD wrapper family `FUN_1aa8_*`). [PARTIAL:
`+0xba` = non-GREEDY rank value is FACT from `FUN_3a16_0819:34`; the exact cash->
`+0xba` propagation instruction is inside the wrapper.]

**The `+0xac` integer is a dead/fast-path field in the shipped data path.**
`FUN_3a16_0c71:24` uses it ONLY as a fast comparison when the two values differ;
since nothing increments it, both are 0 and the comparator always falls through to
the net-worth/`+0xba` comparison (lines 30-47). The rankings renderer never reads
`+0xac`. Treating `+0xac` as "the score that awards feed" (port assumption) is the
error.

### Consequence for the port (the bug)

`scoring.py` does:
```python
killer.score += bonus                 # award_kill   :31  -> +0xac model (wrong target)
attacker.score += int(damage*MULT)    # award_hit    :45
t.score += pool                       # survival_award:61
```
None of these touch `tank.cash`. With `INITIAL_CASH=0`, `tank.cash` starts 0 and
only the shop mutates it, so the player earns $0 and can never buy. The binary
would have `tank.cash` (`+0xbe`) grow by exactly these amounts.

---

## 4. What does `+0xa2/+0xa4` actually hold? HEALTH. (R4 and catalog 08 are wrong.)

`+0xa2/+0xa4` is a 32-bit **HEALTH / energy** accumulator with max at `+0xa6/+0xa8`.
It is NOT cash. Direct proof:

### 4.1 `FUN_3a16_0fe8` is the DAMAGE routine, not a cash mutator

`FUN_3a16_0fe8.c(tank, amount, flag)`:
- `amount < 0` branch (heal): `*(+0xa2) -= amount` (adds), then **clamps UP to the
  max at `+0xa6/+0xa8`** (lines 28-34: `if cur >= max -> cur := max`). A cash field
  does not have a "heal" branch that clamps to a max.
- `amount > 0` branch (damage): subtracts from `+0xa2/+0xa4`, and when it crosses
  zero from positive calls the **death handler** `FUN_3a16_0f44` (lines 66-70:
  `if (0<iVar6 && +0xa4<1 && ...) FUN_3a16_0f44(...)`). Cash hitting zero does not
  kill a tank.
- It increments per-attacker **hit counters** `+0x52[]` and `+0x66[]` (lines 53-57)
  and runs a shield/armor absorption loop (`+10` steps, lines 71-85). This is the
  hit-resolution routine.

### 4.2 The instakill reads `+0xa2` as remaining HEALTH

`FUN_4d1e_0021:24`:
```c
FUN_3a16_0fe8(DAT_5f38_e1e4, DAT_5f38_e1e6, *(undefined2*)(DAT_5f38_e1e4 + 0xa2), 1);
```
It passes `*(tank+0xa2)` AS THE DAMAGE AMOUNT for a direct hit — i.e. "apply damage
equal to the tank's full remaining `+0xa2`" = instant kill. That is only coherent if
`+0xa2` is current HP.

### 4.3 `+0xa2` is seeded as `current = max` health, NOT from INITIAL_CASH

`FUN_3a16_0245:18-23` (the energy init):
```c
*(u16*)(t+0xa8) = DAT_5f38_50e6;   // max hi
*(u16*)(t+0xa6) = DAT_5f38_50e4;   // max lo
*(u16*)(t+0xa4) = *(u16*)(t+0xa8); // current hi = max hi
*(u16*)(t+0xa2) = *(u16*)(t+0xa6); // current lo = max lo
```
`DAT_5f38_50e4/50e6` is the MAX-HEALTH config (current := max), NOT INITIAL_CASH.
Catalog 08 mislabels `50e4` as INITIAL_CASH; the actual INITIAL_CASH is
`516a/516c`, which seeds the `+0xbe` cash object (`FUN_3a16_0320:52`, §2). Two
different globals, two different fields.

### 4.4 Verdict on the catalog-08 claim

Catalog 08 §2 ("Cash = long at player+0xa2", ceiling `+0xa6/+0xa8`,
"FUN_3a16_0fe8 = cash mutation") is a **misread**: it took the health damage/heal
routine for a cash credit/debit routine and the max-health for a cash ceiling.
Catalog 13's own SUMMARY table line 355 copied that error, but catalog 13's BODY
(s.4.1, lines 213-224) is correct — it derives net worth from `FUN_2089_0038`
(`+0xbe`) and `FUN_3a16_0819` (`+0xba`), never `+0xa2`. Trust the bodies/decompiles.

`structs.py` (port) flagged this exact `+0xa2` cash-vs-health collision as
"Resolution owed to the user." **Resolution: `+0xa2` = HEALTH; CASH = `+0xbe`.**

---

## 5. End-of-round flow: who credits cash, where the shop reads it.

### Credit chain (all paths)

```
FUN_33a1_05ee  (MAIN ROUND LOOP)
  :30-40  resolve round by PLAY_MODE (FUN_33a1_06eb / FUN_4249_000f / FUN_4855_000e)
  :41     FUN_4098_00f3(...)         ── end-of-round SURVIVAL award
            └► FUN_4098_0459(tank, pool_lo, pool_hi)
                 └► FUN_2089_0166(tank, ...)
                      :30  iVar1 = FUN_1af7_25c9(tank+0xbe, ...)   // read current cash money obj
                      :33  FUN_1af7_02c4(tank+0xbe, ...)           // write updated cash  ◄── +0xbe
                      (team mode 50ea!=0 + team flag: FUN_2089_037c -> team rec e1ec instead)
  :48     e342++ (round counter)
  :49     FUN_3cc4_0983()            ── rankings screen (reads FUN_3a16_0819 = +0xba / net worth)
```

In-round, `FUN_4098_0263` (kill) and `FUN_4098_0308` (hit) reach the same
`FUN_4098_0459 -> FUN_2089_0166 -> +0xbe` credit (§1.2, §1.3).

### Shop reads/charges the same `+0xbe`

- **Affordability read:** `FUN_2089_0038:16` `FUN_1af7_0089(..., param_3 + 0xbe, ...)`
  builds the "can I pay?" operand from `+0xbe`. Called by the BUY handler at
  `FUN_1dbc_0364:24` (`FUN_1af7_25c9(local_a)` compares price vs that operand).
- **Debit on buy:** `FUN_1dbc_0364:35`
  ```c
  FUN_2089_0166(iVar5, uVar6, -((u16*)&DAT_5f38_1210)[slot*0x1a],
                -(uint)(price_lo!=0) - ((u16*)&DAT_5f38_1212)[slot*0x1a]);
  ```
  passes the **negated** live price (`1210/1212`) -> `FUN_2089_0166` subtracts from
  `+0xbe`. (Buy negates; survival/sell pass positive.)
- **Sell credit:** `FUN_40f5_02bc` -> `FUN_2089_0166(tank, offer, hi)` (un-negated)
  credits `+0xbe` (catalog 08 s.5, line 238).

So combat earnings (`+0xbe`) are exactly what the next shop spends. The loop closes.

---

## 6. Precise port fix (document only; do not edit)

### 6.1 `scorch/scoring.py` — REQUIRED: award targets must be cash, not score

The three award functions MUST credit `tank.cash` (the `+0xbe` object), not
`tank.score` (the vestigial `+0xac`). Concretely:

- `award_kill` (`scoring.py:28,31`): change `killer.score += ...` to
  `state.economy.credit(killer, bonus)` (and the self/teammate penalties likewise;
  penalties are negative credits, which the binary applies via `0xfa24`/`0xf830`).
- `award_hit` (`scoring.py:41,43,45`): change `attacker.score += ...` /
  `attacker.score -= ...` to `state.economy.credit(attacker, signed_amount)`.
- `survival_award` (`scoring.py:61,69,71`): change `t.score += pool` /
  `t.score += share` / `t.score += share // 2` to `state.economy.credit(t, amount)`.

Rationale (FACT): `FUN_4098_0263/0308/00f3` -> `FUN_2089_0166` write `+0xbe` (cash),
never `+0xac`. The amounts/gating the port already encodes are byte-exact (verified:
+4000/+500 kill `FUN_4098_0263:27`; -1500/-2000 `0xfa24`/`0xf830` :19; survival
players*1000 / 5000 `FUN_4098_00f3:22,27`; BASIC zero per-hit `FUN_4098_0308:19`).
Only the destination field is wrong.

Keep `tank.score` (`+0xac`) as-is (init 0, never incremented) for ABI fidelity; it
is vestigial. The ranking key is the issue below.

### 6.2 `scorch/scoring.py` `rank()` / `net_worth()` — ranking key is cash-based in ALL modes

`rank()` (`scoring.py:90`) currently keys non-GREEDY on `t.score`. Per
`FUN_3a16_0c71` + `FUN_3a16_0819:34`, the non-GREEDY rank value is the `+0xba`
score-money object, and GREEDY is cash + stock. Since the port collapses `+0xba`
into the same earned total, the correct non-GREEDY key after fix 6.1 is
`t.cash` (the earned balance), and GREEDY stays `net_worth` (cash + stock).
Change `key = lambda t: t.score` to `key = lambda t: t.cash`. (`+0xac` is not the
key in the binary; the renderer reads `FUN_3a16_0819`, not `+0xac`.)

NOTE this means non-GREEDY and GREEDY differ only by whether held stock is added —
matching catalog 13 s.2.4 (BASIC/STANDARD rank by the score-money that combat feeds;
GREEDY adds stock value). If you want to preserve a *separate* score-money vs
spendable-cash distinction (the binary's `+0xba` vs `+0xbe` split), add a second
`tank.score_money` attribute credited alongside `tank.cash` in 6.1 and key
non-GREEDY on it. For gameplay correctness (player can buy weapons) the single-cash
model is sufficient; the two-object split only affects whether shop spending lowers
your *ranking* (in the binary it does not, because rank uses `+0xba`, untouched by
the shop). **Recommendation: add `tank.score_money`, credit both in 6.1, key
non-GREEDY rank on `score_money`, debit only `cash` in the shop.** That reproduces
the binary exactly (combat raises both; shopping lowers only spendable cash).

### 6.3 `scorch/economy.py` `credit()` — REMOVE the bogus INITIAL_CASH ceiling

`economy.credit` (`economy.py:69-72`) clamps `tank.cash` to `tank.cash_ceiling`
(=INITIAL_CASH). That ceiling is the **health-field misread** (§4): `+0xa6/+0xa8` is
MAX HEALTH, not a cash cap. The cash object `+0xbe` has **no upward ceiling** in the
binary (`FUN_2089_0166` just adds via the BCD library; no clamp). With the ceiling
in place AND INITIAL_CASH=0, every credit clamps back to 0 — a SECOND mechanism that
would zero earnings even after fix 6.1.

REQUIRED: delete the ceiling clamp:
```python
def credit(self, tank, amount):
    tank.cash += amount          # +0xbe money object; no upward ceiling in binary
```
The same `accrue_interest` (`economy.py:112-118`) must then drop its
"clamped to ceiling" comment and the clamp it relies on. Interest stays a manual
reconstruction (binary site BLOCKED, §2) but applies to uncapped `+0xbe`.

### 6.4 `scorch/objects.py` and `scorch/config.py`/`game.py` — field-comment + seed correction

- `objects.py:102-103`: the comments `# +0xa2 (catalog 08) - dollars` and
  `# +0xa6 (= INITIAL_CASH ...)` are wrong. Cash is `+0xbe`; `+0xa6/+0xa8` is MAX
  HEALTH. The Python attribute name `cash` is fine; fix the offset comment to
  `+0xbe` and DELETE `cash_ceiling` (or repurpose it as `max_health` mapped to
  `+0xa6`). `objects.py:83` (`self.health ... tank+0xa2`) is CORRECT — keep it.
- `game.py:144-152`: seeding `t.cash = cash; t.cash_ceiling = cash` from
  INITIAL_CASH is the right VALUE source (INITIAL_CASH) but `cash_ceiling` should go
  away per 6.3. INITIAL_CASH maps to `516a/516c` -> `+0xbe`, which the port already
  does conceptually (seeds `t.cash`). Just remove the ceiling line.
- No change to the round flow in `game.py` (it already calls
  `scoring.survival_award(self)` at `game.py:1012`, matching `FUN_33a1_05ee:41`).
- `savegame.py:127-128,177-178` serializes `cash` + `cash_ceiling`; drop
  `cash_ceiling` from the save record when 6.3 lands (or keep as max_health).

### 6.5 Summary of files to touch

| File | Change | Severity |
|---|---|---|
| `scoring.py` | award_kill/award_hit/survival_award credit `tank.cash` (via `economy.credit`), not `tank.score`; `rank()` non-GREEDY key -> cash/score_money | REQUIRED (the bug) |
| `economy.py` | delete the INITIAL_CASH ceiling clamp in `credit()` (and interest) | REQUIRED (second zeroing mechanism) |
| `objects.py` | fix `cash` offset comment to `+0xbe`; drop/repurpose `cash_ceiling`; `health@+0xa2` stays | correctness/ABI |
| `config.py`/`game.py` | INITIAL_CASH seeds `+0xbe` cash only; remove ceiling seed | cleanup |
| `savegame.py` | drop `cash_ceiling` from save record (or rename max_health) | cleanup |

Do the `score_money` two-object option (6.2) if exact rank-vs-spend behavior is
wanted; otherwise the single-`cash` model fixes "earn $0 / can't buy."

---

## Provenance / confidence

- FACT (read directly this session): `FUN_3a16_0fe8`, `FUN_3a16_0245`, `FUN_3a16_0320`,
  `FUN_4098_00f3`, `FUN_4098_0263`, `FUN_4098_0308`, `FUN_4098_0459`, `FUN_4098_0001`,
  `FUN_2089_0166`, `FUN_2089_0038`, `FUN_2089_037c`, `FUN_2089_00de`, `FUN_1dbc_0364`,
  `FUN_4d1e_0021`, `FUN_33a1_05ee`, `FUN_3cc4_0983`, `FUN_3a16_0c71`, `FUN_3a16_0819`,
  `FUN_3a16_0005`, `FUN_3a16_00a3`, `FUN_3a16_04bf`, `FUN_3a16_05a2`.
- PARTIAL (linear/structure FACT, embedded constant inside BCD wrapper):
  per-hit damage->points multiplier (`FUN_4098_0308`, `*2` direct-hit form visible);
  cash->`+0xba` propagation (inside `FUN_1aa8_*`).
- BLOCKED (un-patched FP-emulator escape, manual confirms existence): per-round CASH
  INTEREST accrual. Reconstruct per manual; do NOT implement "no interest."
- CORRECTED prior RE: catalog 08 §2 (cash@`+0xa2`, ceiling@`+0xa6`) and R4
  ("FUN_3a16_0fe8 mutates cash") are misreads of the HEALTH routine. `structs.py`
  flagged the collision; resolved here: `+0xa2`=HEALTH, `+0xbe`=CASH.
