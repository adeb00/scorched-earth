# Scorched Earth v1.5 -- full 1190-function inventory (Wave-2 work-breakdown)

Every callgraph row, grouped by segment/subsystem, with its decompile filename,
caller/callee counts, target port module, and a priority tag. This is the Wave-2
work-breakdown: pick a segment block, port its `FUN_<seg>_<off>` rows into
`port/seg_<seg>.py` per `ABI.md`.

## Provenance and counts (verified)

- Authoritative universe: `../scorch-re/decompiles/_callgraph.tsv` = **1190 rows**
  across **116 segments** (counts sum to 1190; cross-checked against
  `../scorch-re/FUNCTIONS.md` Cross-check table and `COVERAGE.md`).
- `body` column: the decompile file `../scorch-re/decompiles/FUN_<seg>_<off>.c`, or
  **[no-body]** for the 4 callgraph rows Ghidra lifted with no `.c`
  (`FUN_33a1_0a43`, `caseD_1e`, `FUN_42c2_00ff`, `FUN_4891_00ba`).
- `nC/nE` = nCallers/nCallees from the callgraph (0 callers usually = reached only by
  indirect far-ptr dispatch or the INT 3Fh overlay; see ABI.md (f)).
- 45 additional `.c` bodies exist with NO callgraph row ("ungraphed", listed at the
  end); they are real functions in their segment's subsystem and must be ported too.

## How to read / role lookup

Roles per function are in `../scorch-re/FUNCTIONS.md` (sections A..Z) and the
`../scorch-re/catalogs/`. This map does NOT re-transcribe every role string (that
would duplicate FUNCTIONS.md and drift); instead each segment block names the
subsystem, and the load-bearing named functions are cross-referenced below. For any
row, the role is: look up `FUN_<seg>_<off>` in FUNCTIONS.md section for that segment,
or open `FUN_<seg>_<off>.c`.

Named-role cross-reference (where to read the recovered role + formula):
- Flow / boot / round / turn loops -> FUNCTIONS.md A, J; FLOW.md; catalog 13, 15.
- Physics integrator + force model -> FUNCTIONS.md B; catalog 10; MECHANICS.md.
- Damage / terrain / fall / shields -> FUNCTIONS.md C, D; catalog 11; MECHANICS.md.
- Weapon behaviors / handlers -> FUNCTIONS.md E; catalog 12; MECHANICS.md addenda.
- Graphics / circle / sprite / sky / tank render -> FUNCTIONS.md F, G, H, I; catalog 09, 16.
- AI types / oracle / vtable / buying -> FUNCTIONS.md K; catalog 05, 07, 14; MECHANICS.md.
- Player records / teams / rankings / scoring -> FUNCTIONS.md L, M; catalog 08, 13.
- Store / economy / sell / market / annuity -> FUNCTIONS.md L; catalog 08, 13.
- Menus / widget engine / per-screen builders -> FUNCTIONS.md O, P; catalog 04, 17.
- Talk / quotes / messages -> FUNCTIONS.md N; catalog 06.
- Transitions / teleport / FX -> FUNCTIONS.md Q, R, I.
- Video init / SVGA / planar / text / sound -> FUNCTIONS.md S, T, W, X; catalog 16, 19.
- Input keyboard/mouse/joystick -> FUNCTIONS.md U; catalog 17.
- File I/O / config / RNG / bignum -> FUNCTIONS.md V; catalog 18; MECHANICS.md.
- Borland runtime / FP-emu / C++ string / BGI -> FUNCTIONS.md Y (mostly NOT ported).

## Priority legend

- **core-gameplay**: simulation/rules the port must reproduce faithfully (physics,
  damage, terrain, economy, scoring, AI, round/turn flow). Port first.
- **ui**: rendering, HUD, widgets, dialogs, FX. Needed for a playable port; depends on
  the pygame host layer (ABI.md (g)).
- **runtime**: Borland RTL / FP-emu / C++ string / BGI / SVGA / DOS device layer. Mostly
  NOT ported as game logic -- replaced by Python stdlib + the pygame host (ABI.md (g)).
  Listed for completeness/accounting.
- **blocked(no-body)** / **blocked(corrupt)**: implement the documented reconstruction
  per ABI.md (f); never silently fake.

## Load-bearing BLOCKED / corrupt rows (cite ABI.md (f) when porting)

- `FUN_33a1_0a43` [no-body] per-round tank placement (reconstruct from callee set).
- `caseD_1e` (38b5:0000) [no-body] CPU aim+fire dispatcher (50 callees).
- `FUN_42c2_00ff` [no-body] sky helper; `FUN_4891_00ba` [no-body] hardware panel.
- `FUN_271b_0005` [no-body] Shooter trajectory core; `FUN_36e6_01a0` [no-body] napalm impact.
- `FUN_4755_0283` [corrupt/overlay] turn-order permutation (builds firing_order).
- `FUN_3a16_198d` [corrupt] friendly/enemy test (recover CONTRACT only: 0 = friendly).
- `FUN_1dbc_0d29` [corrupt] shop purchase/bignum-debit path.
- `FUN_323a_0765` [corrupt] FP-heavy terrain column fill.
- `FUN_44ed_0dd5`, `FUN_4755_0283` over-read shark.cpp blobs (mis-bounded).
- Formula-level BLOCKED (no specific function): per-round cash interest, main-engine
  falloff multiplier, launch power->(vx,vy) scaling, per-tier shield HP, USELESS_ITEMS
  flag offset, Chooser tactic-selection rule. See ABI.md (f) for each reconstruction.

## Spurious (DO NOT IMPLEMENT)

`FUN_5f38_014b`, `FUN_5f38_bb1f`, `FUN_5f38_01af` -- misdisassembled data-segment bytes,
not code (FUNCTIONS.md Z). The `caseD_6(4f19:0ae6) -> FUN_5f38_01af` edge is spurious.

---

## Per-segment inventory (all 1190 rows)


### seg 33a1 -- A flow/boot/round-loop  (15 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 33a1:001d | FUN_33a1_001d | FUN_33a1_001d.c | 1/41 | seg_33a1.py | core-gameplay |
| 33a1:054a | FUN_33a1_054a | FUN_33a1_054a.c | 2/15 | seg_33a1.py | core-gameplay |
| 33a1:05ee | FUN_33a1_05ee | FUN_33a1_05ee.c | 1/12 | seg_33a1.py | core-gameplay |
| 33a1:06aa | FUN_33a1_06aa | FUN_33a1_06aa.c | 3/2 | seg_33a1.py | core-gameplay |
| 33a1:06eb | FUN_33a1_06eb | FUN_33a1_06eb.c | 1/10 | seg_33a1.py | core-gameplay |
| 33a1:07f2 | FUN_33a1_07f2 | FUN_33a1_07f2.c | 1/2 | seg_33a1.py | core-gameplay |
| 33a1:08e7 | FUN_33a1_08e7 | FUN_33a1_08e7.c | 1/3 | seg_33a1.py | core-gameplay |
| 33a1:0a43 | FUN_33a1_0a43 | **[no-body]** | 1/12 | seg_33a1.py | blocked(no-body) |
| 33a1:0e84 | FUN_33a1_0e84 | FUN_33a1_0e84.c | 3/8 | seg_33a1.py | core-gameplay |
| 33a1:0f25 | FUN_33a1_0f25 | FUN_33a1_0f25.c | 1/3 | seg_33a1.py | core-gameplay |
| 33a1:0fe5 | FUN_33a1_0fe5 | FUN_33a1_0fe5.c | 1/1 | seg_33a1.py | core-gameplay |
| 33a1:0ff5 | FUN_33a1_0ff5 | FUN_33a1_0ff5.c | 5/2 | seg_33a1.py | core-gameplay |
| 33a1:1061 | FUN_33a1_1061 | FUN_33a1_1061.c | 1/6 | seg_33a1.py | core-gameplay |
| 33a1:1241 | FUN_33a1_1241 | FUN_33a1_1241.c | 0/2 | seg_33a1.py | core-gameplay |
| 33a1:133b | FUN_33a1_133b | FUN_33a1_133b.c | 0/2 | seg_33a1.py | core-gameplay |

### seg 2a4a -- B physics integrator  (23 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2a4a:000d | FUN_2a4a_000d | FUN_2a4a_000d.c | 1/2 | seg_2a4a.py | core-gameplay |
| 2a4a:002d | FUN_2a4a_002d | FUN_2a4a_002d.c | 1/1 | seg_2a4a.py | core-gameplay |
| 2a4a:00c3 | FUN_2a4a_00c3 | FUN_2a4a_00c3.c | 1/2 | seg_2a4a.py | core-gameplay |
| 2a4a:01c4 | FUN_2a4a_01c4 | FUN_2a4a_01c4.c | 2/3 | seg_2a4a.py | core-gameplay |
| 2a4a:02f2 | FUN_2a4a_02f2 | FUN_2a4a_02f2.c | 1/14 | seg_2a4a.py | core-gameplay |
| 2a4a:06fc | FUN_2a4a_06fc | FUN_2a4a_06fc.c | 1/3 | seg_2a4a.py | core-gameplay |
| 2a4a:0763 | FUN_2a4a_0763 | FUN_2a4a_0763.c | 3/2 | seg_2a4a.py | core-gameplay |
| 2a4a:0a90 | FUN_2a4a_0a90 | FUN_2a4a_0a90.c | 3/3 | seg_2a4a.py | core-gameplay |
| 2a4a:0b1f | FUN_2a4a_0b1f | FUN_2a4a_0b1f.c | 3/13 | seg_2a4a.py | core-gameplay |
| 2a4a:1349 | FUN_2a4a_1349 | FUN_2a4a_1349.c | 0/1 | seg_2a4a.py | core-gameplay |
| 2a4a:1a3b | FUN_2a4a_1a3b | FUN_2a4a_1a3b.c | 0/2 | seg_2a4a.py | core-gameplay |
| 2a4a:1b74 | FUN_2a4a_1b74 | FUN_2a4a_1b74.c | 3/3 | seg_2a4a.py | core-gameplay |
| 2a4a:1f5a | FUN_2a4a_1f5a | FUN_2a4a_1f5a.c | 3/2 | seg_2a4a.py | core-gameplay |
| 2a4a:211c | FUN_2a4a_211c | FUN_2a4a_211c.c | 3/2 | seg_2a4a.py | core-gameplay |
| 2a4a:2228 | FUN_2a4a_2228 | FUN_2a4a_2228.c | 1/7 | seg_2a4a.py | core-gameplay |
| 2a4a:2337 | FUN_2a4a_2337 | FUN_2a4a_2337.c | 1/3 | seg_2a4a.py | core-gameplay |
| 2a4a:23f8 | FUN_2a4a_23f8 | FUN_2a4a_23f8.c | 10/6 | seg_2a4a.py | core-gameplay |
| 2a4a:2487 | FUN_2a4a_2487 | FUN_2a4a_2487.c | 1/8 | seg_2a4a.py | core-gameplay |
| 2a4a:273e | FUN_2a4a_273e | FUN_2a4a_273e.c | 1/6 | seg_2a4a.py | core-gameplay |
| 2a4a:2827 | FUN_2a4a_2827 | FUN_2a4a_2827.c | 4/3 | seg_2a4a.py | core-gameplay |
| 2a4a:28b4 | FUN_2a4a_28b4 | FUN_2a4a_28b4.c | 0/4 | seg_2a4a.py | core-gameplay |
| 2a4a:2a0e | FUN_2a4a_2a0e | FUN_2a4a_2a0e.c | 3/2 | seg_2a4a.py | core-gameplay |
| 2a4a:2a40 | FUN_2a4a_2a40 | FUN_2a4a_2a40.c | 2/5 | seg_2a4a.py | core-gameplay |

### seg 2a1e -- C dirt column gravity  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2a1e:0007 | FUN_2a1e_0007 | FUN_2a1e_0007.c | 1/2 | seg_2a1e.py | core-gameplay |
| 2a1e:0059 | FUN_2a1e_0059 | FUN_2a1e_0059.c | 2/1 | seg_2a1e.py | core-gameplay |
| 2a1e:0107 | FUN_2a1e_0107 | FUN_2a1e_0107.c | 2/7 | seg_2a1e.py | core-gameplay |

### seg 262c -- C dirt cut/settle  (6 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 262c:000c | FUN_262c_000c | FUN_262c_000c.c | 2/2 | seg_262c.py | core-gameplay |
| 262c:0078 | FUN_262c_0078 | FUN_262c_0078.c | 13/3 | seg_262c.py | core-gameplay |
| 262c:0104 | FUN_262c_0104 | FUN_262c_0104.c | 6/1 | seg_262c.py | core-gameplay |
| 262c:013e | FUN_262c_013e | FUN_262c_013e.c | 0/11 | seg_262c.py | core-gameplay |
| 262c:0238 | FUN_262c_0238 | FUN_262c_0238.c | 6/6 | seg_262c.py | core-gameplay |
| 262c:029f | FUN_262c_029f | FUN_262c_029f.c | 3/3 | seg_262c.py | core-gameplay |

### seg 35d5 -- C dirt/concussion dmg  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 35d5:0009 | FUN_35d5_0009 | FUN_35d5_0009.c | 3/9 | seg_35d5.py | core-gameplay |
| 35d5:0239 | FUN_35d5_0239 | FUN_35d5_0239.c | 1/10 | seg_35d5.py | core-gameplay |
| 35d5:041b | FUN_35d5_041b | FUN_35d5_041b.c | 0/3 | seg_35d5.py | core-gameplay |

### seg 4d1e -- C standard explosion dmg  (6 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4d1e:0021 | FUN_4d1e_0021 | FUN_4d1e_0021.c | 1/5 | seg_4d1e.py | core-gameplay |
| 4d1e:00ae | FUN_4d1e_00ae | FUN_4d1e_00ae.c | 3/1 | seg_4d1e.py | core-gameplay |
| 4d1e:0118 | FUN_4d1e_0118 | FUN_4d1e_0118.c | 0/2 | seg_4d1e.py | core-gameplay |
| 4d1e:015a | FUN_4d1e_015a | FUN_4d1e_015a.c | 3/15 | seg_4d1e.py | core-gameplay |
| 4d1e:039f | FUN_4d1e_039f | FUN_4d1e_039f.c | 0/1 | seg_4d1e.py | core-gameplay |
| 4d1e:03e3 | FUN_4d1e_03e3 | FUN_4d1e_03e3.c | 1/8 | seg_4d1e.py | core-gameplay |

### seg 2975 -- C tank-fall/settle  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2975:0008 | FUN_2975_0008 | FUN_2975_0008.c | 3/9 | seg_2975.py | core-gameplay |
| 2975:01a6 | FUN_2975_01a6 | FUN_2975_01a6.c | 1/1 | seg_2975.py | core-gameplay |
| 2975:0318 | FUN_2975_0318 | FUN_2975_0318.c | 1/1 | seg_2975.py | core-gameplay |
| 2975:048c | FUN_2975_048c | FUN_2975_048c.c | 1/13 | seg_2975.py | core-gameplay |

### seg 4191 -- D shields  (9 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4191:0004 | FUN_4191_0004 | FUN_4191_0004.c | 1/1 | seg_4191.py | core-gameplay |
| 4191:0034 | FUN_4191_0034 | FUN_4191_0034.c | 1/8 | seg_4191.py | core-gameplay |
| 4191:0262 | FUN_4191_0262 | FUN_4191_0262.c | 1/3 | seg_4191.py | core-gameplay |
| 4191:0339 | FUN_4191_0339 | FUN_4191_0339.c | 0/1 | seg_4191.py | core-gameplay |
| 4191:03d4 | FUN_4191_03d4 | FUN_4191_03d4.c | 0/2 | seg_4191.py | core-gameplay |
| 4191:0455 | FUN_4191_0455 | FUN_4191_0455.c | 2/8 | seg_4191.py | core-gameplay |
| 4191:068c | FUN_4191_068c | FUN_4191_068c.c | 0/1 | seg_4191.py | core-gameplay |
| 4191:06ca | FUN_4191_06ca | FUN_4191_06ca.c | 1/3 | seg_4191.py | core-gameplay |
| 4191:079c | FUN_4191_079c | FUN_4191_079c.c | 1/1 | seg_4191.py | core-gameplay |

### seg 271b -- E laser/concussion  (8 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 271b:0005 | FUN_271b_0005 | FUN_271b_0005.c | 1/31 | seg_271b.py | blocked(no-body) |
| 271b:0427 | FUN_271b_0427 | FUN_271b_0427.c | 1/2 | seg_271b.py | core-gameplay |
| 271b:04a3 | FUN_271b_04a3 | FUN_271b_04a3.c | 0/2 | seg_271b.py | core-gameplay |
| 271b:050e | FUN_271b_050e | FUN_271b_050e.c | 0/2 | seg_271b.py | core-gameplay |
| 271b:0543 | FUN_271b_0543 | FUN_271b_0543.c | 0/18 | seg_271b.py | core-gameplay |
| 271b:0733 | FUN_271b_0733 | FUN_271b_0733.c | 12/1 | seg_271b.py | core-gameplay |
| 271b:081b | FUN_271b_081b | FUN_271b_081b.c | 1/5 | seg_271b.py | core-gameplay |
| 271b:0884 | FUN_271b_0884 | FUN_271b_0884.c | 0/4 | seg_271b.py | core-gameplay |

### seg 3319 -- E laser/funky  (5 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3319:0016 | FUN_3319_0016 | FUN_3319_0016.c | 1/4 | seg_3319.py | core-gameplay |
| 3319:00d8 | FUN_3319_00d8 | FUN_3319_00d8.c | 0/2 | seg_3319.py | core-gameplay |
| 3319:01fe | FUN_3319_01fe | FUN_3319_01fe.c | 0/7 | seg_3319.py | core-gameplay |
| 3319:041e | FUN_3319_041e | FUN_3319_041e.c | 0/1 | seg_3319.py | core-gameplay |
| 3319:0516 | FUN_3319_0516 | FUN_3319_0516.c | 1/11 | seg_3319.py | core-gameplay |

### seg 480f -- E lightning+thunder  (3 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 480f:0148 | FUN_480f_0148 | FUN_480f_0148.c | 2/4 | seg_480f.py | ui |
| 480f:0219 | FUN_480f_0219 | FUN_480f_0219.c | 2/9 | seg_480f.py | ui |
| 480f:0390 | FUN_480f_0390 | FUN_480f_0390.c | 2/5 | seg_480f.py | ui |

### seg 37d2 -- E liquid dirt  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 37d2:000b | FUN_37d2_000b | FUN_37d2_000b.c | 2/2 | seg_37d2.py | core-gameplay |
| 37d2:004a | FUN_37d2_004a | FUN_37d2_004a.c | 1/7 | seg_37d2.py | core-gameplay |
| 37d2:0392 | FUN_37d2_0392 | FUN_37d2_0392.c | 2/9 | seg_37d2.py | core-gameplay |

### seg 36e6 -- E napalm  (6 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 36e6:000b | FUN_36e6_000b | FUN_36e6_000b.c | 1/1 | seg_36e6.py | core-gameplay |
| 36e6:007a | FUN_36e6_007a | FUN_36e6_007a.c | 0/3 | seg_36e6.py | core-gameplay |
| 36e6:013e | FUN_36e6_013e | FUN_36e6_013e.c | 0/3 | seg_36e6.py | core-gameplay |
| 36e6:0757 | FUN_36e6_0757 | FUN_36e6_0757.c | 0/1 | seg_36e6.py | core-gameplay |
| 36e6:076c | FUN_36e6_076c | FUN_36e6_076c.c | 0/1 | seg_36e6.py | core-gameplay |
| 36e6:0861 | FUN_36e6_0861 | FUN_36e6_0861.c | 1/1 | seg_36e6.py | core-gameplay |

### seg 3770 -- E nuke explosion  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3770:0385 | FUN_3770_0385 | FUN_3770_0385.c | 0/1 | seg_3770.py | core-gameplay |
| 3770:03eb | FUN_3770_03eb | FUN_3770_03eb.c | 0/2 | seg_3770.py | core-gameplay |
| 3770:041d | FUN_3770_041d | FUN_3770_041d.c | 0/14 | seg_3770.py | core-gameplay |

### seg 3f76 -- E plasma  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3f76:0111 | FUN_3f76_0111 | FUN_3f76_0111.c | 0/2 | seg_3f76.py | core-gameplay |
| 3f76:01c1 | FUN_3f76_01c1 | FUN_3f76_01c1.c | 1/6 | seg_3f76.py | core-gameplay |
| 3f76:03bd | FUN_3f76_03bd | FUN_3f76_03bd.c | 0/5 | seg_3f76.py | core-gameplay |

### seg 4bac -- E roller direction  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4bac:003d | FUN_4bac_003d | FUN_4bac_003d.c | 0/2 | seg_4bac.py | core-gameplay |
| 4bac:010c | FUN_4bac_010c | FUN_4bac_010c.c | 1/1 | seg_4bac.py | core-gameplay |
| 4bac:01b7 | FUN_4bac_01b7 | FUN_4bac_01b7.c | 1/1 | seg_4bac.py | core-gameplay |
| 4bac:022c | FUN_4bac_022c | FUN_4bac_022c.c | 1/3 | seg_4bac.py | core-gameplay |

### seg 251b -- E weapon behaviors  (8 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 251b:0120 | FUN_251b_0120 | FUN_251b_0120.c | 0/2 | seg_251b.py | core-gameplay |
| 251b:014d | FUN_251b_014d | FUN_251b_014d.c | 0/2 | seg_251b.py | core-gameplay |
| 251b:017f | FUN_251b_017f | FUN_251b_017f.c | 1/10 | seg_251b.py | core-gameplay |
| 251b:02a7 | FUN_251b_02a7 | FUN_251b_02a7.c | 1/5 | seg_251b.py | core-gameplay |
| 251b:0307 | FUN_251b_0307 | FUN_251b_0307.c | 1/2 | seg_251b.py | core-gameplay |
| 251b:03f1 | FUN_251b_03f1 | FUN_251b_03f1.c | 2/2 | seg_251b.py | core-gameplay |
| 251b:05f8 | FUN_251b_05f8 | FUN_251b_05f8.c | 0/4 | seg_251b.py | core-gameplay |
| 251b:0665 | FUN_251b_0665 | FUN_251b_0665.c | 1/7 | seg_251b.py | core-gameplay |

### seg 4dcc -- F 2nd circle rasterizer  (18 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4dcc:0019 | FUN_4dcc_0019 | FUN_4dcc_0019.c | 2/2 | seg_4dcc.py | ui |
| 4dcc:00a1 | FUN_4dcc_00a1 | FUN_4dcc_00a1.c | 12/1 | seg_4dcc.py | ui |
| 4dcc:00ce | FUN_4dcc_00ce | FUN_4dcc_00ce.c | 5/1 | seg_4dcc.py | ui |
| 4dcc:0157 | FUN_4dcc_0157 | FUN_4dcc_0157.c | 0/1 | seg_4dcc.py | ui |
| 4dcc:0206 | FUN_4dcc_0206 | FUN_4dcc_0206.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:025a | FUN_4dcc_025a | FUN_4dcc_025a.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:02d1 | FUN_4dcc_02d1 | FUN_4dcc_02d1.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:034a | FUN_4dcc_034a | FUN_4dcc_034a.c | 0/1 | seg_4dcc.py | ui |
| 4dcc:036b | FUN_4dcc_036b | FUN_4dcc_036b.c | 2/1 | seg_4dcc.py | ui |
| 4dcc:038d | FUN_4dcc_038d | FUN_4dcc_038d.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:048c | FUN_4dcc_048c | FUN_4dcc_048c.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:04c7 | FUN_4dcc_04c7 | FUN_4dcc_04c7.c | 0/1 | seg_4dcc.py | ui |
| 4dcc:0545 | FUN_4dcc_0545 | FUN_4dcc_0545.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:063c | FUN_4dcc_063c | FUN_4dcc_063c.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:0677 | FUN_4dcc_0677 | FUN_4dcc_0677.c | 0/1 | seg_4dcc.py | ui |
| 4dcc:06fc | FUN_4dcc_06fc | FUN_4dcc_06fc.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:0798 | FUN_4dcc_0798 | FUN_4dcc_0798.c | 1/1 | seg_4dcc.py | ui |
| 4dcc:07d3 | FUN_4dcc_07d3 | FUN_4dcc_07d3.c | 1/1 | seg_4dcc.py | ui |

### seg 4d9b -- F DAC/palette  (3 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4d9b:003b | FUN_4d9b_003b | FUN_4d9b_003b.c | 0/0 | seg_4d9b.py | runtime |
| 4d9b:00a8 | FUN_4d9b_00a8 | FUN_4d9b_00a8.c | 0/0 | seg_4d9b.py | runtime |
| 4d9b:00db | FUN_4d9b_00db | FUN_4d9b_00db.c | 0/0 | seg_4d9b.py | runtime |

### seg 4dab -- F beveled box  (3 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4dab:000b | FUN_4dab_000b | FUN_4dab_000b.c | 9/0 | seg_4dab.py | ui |
| 4dab:0180 | FUN_4dab_0180 | FUN_4dab_0180.c | 9/0 | seg_4dab.py | ui |
| 4dab:01df | FUN_4dab_01df | FUN_4dab_01df.c | 1/0 | seg_4dab.py | ui |

### seg 4c70 -- F circle/explosion prims  (16 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4c70:002b | FUN_4c70_002b | FUN_4c70_002b.c | 6/3 | seg_4c70.py | core-gameplay |
| 4c70:015c | FUN_4c70_015c | FUN_4c70_015c.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:01ed | FUN_4c70_01ed | FUN_4c70_01ed.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:026f | FUN_4c70_026f | FUN_4c70_026f.c | 2/2 | seg_4c70.py | core-gameplay |
| 4c70:02f3 | FUN_4c70_02f3 | FUN_4c70_02f3.c | 0/2 | seg_4c70.py | core-gameplay |
| 4c70:031f | FUN_4c70_031f | FUN_4c70_031f.c | 0/2 | seg_4c70.py | core-gameplay |
| 4c70:034c | FUN_4c70_034c | FUN_4c70_034c.c | 1/3 | seg_4c70.py | core-gameplay |
| 4c70:054a | FUN_4c70_054a | FUN_4c70_054a.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:0590 | FUN_4c70_0590 | FUN_4c70_0590.c | 4/2 | seg_4c70.py | core-gameplay |
| 4c70:061b | FUN_4c70_061b | FUN_4c70_061b.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:07b0 | FUN_4c70_07b0 | FUN_4c70_07b0.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:07f6 | FUN_4c70_07f6 | FUN_4c70_07f6.c | 2/2 | seg_4c70.py | core-gameplay |
| 4c70:0886 | FUN_4c70_0886 | FUN_4c70_0886.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:0984 | FUN_4c70_0984 | FUN_4c70_0984.c | 1/2 | seg_4c70.py | core-gameplay |
| 4c70:09ca | FUN_4c70_09ca | FUN_4c70_09ca.c | 15/2 | seg_4c70.py | core-gameplay |
| 4c70:0a4e | FUN_4c70_0a4e | FUN_4c70_0a4e.c | 4/2 | seg_4c70.py | core-gameplay |

### seg 2f71 -- F sprite blitter  (6 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2f71:0000 | FUN_2f71_0000 | FUN_2f71_0000.c | 5/1 | seg_2f71.py | ui |
| 2f71:00c7 | FUN_2f71_00c7 | FUN_2f71_00c7.c | 12/3 | seg_2f71.py | ui |
| 2f71:0135 | FUN_2f71_0135 | FUN_2f71_0135.c | 2/3 | seg_2f71.py | ui |
| 2f71:01a3 | FUN_2f71_01a3 | FUN_2f71_01a3.c | 1/3 | seg_2f71.py | ui |
| 2f71:0210 | FUN_2f71_0210 | FUN_2f71_0210.c | 6/3 | seg_2f71.py | ui |
| 2f71:0280 | FUN_2f71_0280 | FUN_2f71_0280.c | 0/3 | seg_2f71.py | ui |

### seg 4912 -- G tank render+dmg applier  (15 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4912:0007 | FUN_4912_0007 | FUN_4912_0007.c | 14/6 | seg_4912.py | core-gameplay |
| 4912:00f1 | FUN_4912_00f1 | FUN_4912_00f1.c | 0/2 | seg_4912.py | core-gameplay |
| 4912:0126 | FUN_4912_0126 | FUN_4912_0126.c | 0/1 | seg_4912.py | core-gameplay |
| 4912:015d | FUN_4912_015d | FUN_4912_015d.c | 7/5 | seg_4912.py | core-gameplay |
| 4912:021f | FUN_4912_021f | FUN_4912_021f.c | 7/6 | seg_4912.py | core-gameplay |
| 4912:03ed | FUN_4912_03ed | FUN_4912_03ed.c | 0/2 | seg_4912.py | core-gameplay |
| 4912:0465 | FUN_4912_0465 | FUN_4912_0465.c | 4/2 | seg_4912.py | core-gameplay |
| 4912:04b2 | FUN_4912_04b2 | FUN_4912_04b2.c | 11/3 | seg_4912.py | core-gameplay |
| 4912:0526 | FUN_4912_0526 | FUN_4912_0526.c | 1/2 | seg_4912.py | core-gameplay |
| 4912:08d5 | FUN_4912_08d5 | FUN_4912_08d5.c | 4/2 | seg_4912.py | core-gameplay |
| 4912:091b | FUN_4912_091b | FUN_4912_091b.c | 5/2 | seg_4912.py | core-gameplay |
| 4912:095c | FUN_4912_095c | FUN_4912_095c.c | 0/1 | seg_4912.py | core-gameplay |
| 4912:09a9 | FUN_4912_09a9 | FUN_4912_09a9.c | 3/3 | seg_4912.py | core-gameplay |
| 4912:0ad4 | FUN_4912_0ad4 | FUN_4912_0ad4.c | 3/1 | seg_4912.py | core-gameplay |
| 4912:0b04 | FUN_4912_0b04 | FUN_4912_0b04.c | 3/3 | seg_4912.py | core-gameplay |

### seg 49d4 -- G tank vector model  (9 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 49d4:0121 | FUN_49d4_0121 | FUN_49d4_0121.c | 0/1 | seg_49d4.py | ui |
| 49d4:0177 | FUN_49d4_0177 | FUN_49d4_0177.c | 2/3 | seg_49d4.py | ui |
| 49d4:0335 | FUN_49d4_0335 | FUN_49d4_0335.c | 1/2 | seg_49d4.py | ui |
| 49d4:037b | FUN_49d4_037b | FUN_49d4_037b.c | 3/1 | seg_49d4.py | ui |
| 49d4:03f3 | FUN_49d4_03f3 | FUN_49d4_03f3.c | 0/1 | seg_49d4.py | ui |
| 49d4:0463 | FUN_49d4_0463 | FUN_49d4_0463.c | 2/2 | seg_49d4.py | ui |
| 49d4:04d9 | FUN_49d4_04d9 | FUN_49d4_04d9.c | 1/3 | seg_49d4.py | ui |
| 49d4:05e7 | FUN_49d4_05e7 | FUN_49d4_05e7.c | 0/1 | seg_49d4.py | ui |
| 49d4:0636 | FUN_49d4_0636 | FUN_49d4_0636.c | 2/2 | seg_49d4.py | ui |

### seg 4713 -- G tank/HUD readouts  (6 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4713:0000 | FUN_4713_0000 | FUN_4713_0000.c | 4/7 | seg_4713.py | ui |
| 4713:0164 | FUN_4713_0164 | FUN_4713_0164.c | 2/6 | seg_4713.py | ui |
| 4713:0229 | FUN_4713_0229 | FUN_4713_0229.c | 2/2 | seg_4713.py | ui |
| 4713:0265 | FUN_4713_0265 | FUN_4713_0265.c | 2/7 | seg_4713.py | ui |
| 4713:032e | FUN_4713_032e | FUN_4713_032e.c | 2/2 | seg_4713.py | ui |
| 4713:036b | FUN_4713_036b | FUN_4713_036b.c | 2/5 | seg_4713.py | ui |

### seg 42c2 -- H sky renderer  (29 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 42c2:006d | FUN_42c2_006d | FUN_42c2_006d.c | 0/1 | seg_42c2.py | ui |
| 42c2:00da | FUN_42c2_00da | FUN_42c2_00da.c | 1/1 | seg_42c2.py | ui |
| 42c2:00ff | FUN_42c2_00ff | **[no-body]** | 1/10 | seg_42c2.py | blocked(no-body) |
| 42c2:0839 | FUN_42c2_0839 | FUN_42c2_0839.c | 1/2 | seg_42c2.py | ui |
| 42c2:09fc | FUN_42c2_09fc | FUN_42c2_09fc.c | 2/1 | seg_42c2.py | ui |
| 42c2:0a26 | FUN_42c2_0a26 | FUN_42c2_0a26.c | 6/2 | seg_42c2.py | ui |
| 42c2:0a79 | FUN_42c2_0a79 | FUN_42c2_0a79.c | 3/1 | seg_42c2.py | ui |
| 42c2:0b62 | FUN_42c2_0b62 | FUN_42c2_0b62.c | 0/2 | seg_42c2.py | ui |
| 42c2:0b86 | FUN_42c2_0b86 | FUN_42c2_0b86.c | 0/1 | seg_42c2.py | ui |
| 42c2:0ba5 | FUN_42c2_0ba5 | FUN_42c2_0ba5.c | 0/1 | seg_42c2.py | ui |
| 42c2:0c13 | FUN_42c2_0c13 | FUN_42c2_0c13.c | 0/1 | seg_42c2.py | ui |
| 42c2:0c43 | FUN_42c2_0c43 | FUN_42c2_0c43.c | 0/7 | seg_42c2.py | ui |
| 42c2:0d7a | FUN_42c2_0d7a | FUN_42c2_0d7a.c | 0/1 | seg_42c2.py | ui |
| 42c2:0e36 | FUN_42c2_0e36 | FUN_42c2_0e36.c | 0/2 | seg_42c2.py | ui |
| 42c2:0e7e | FUN_42c2_0e7e | FUN_42c2_0e7e.c | 2/4 | seg_42c2.py | ui |
| 42c2:0f81 | FUN_42c2_0f81 | FUN_42c2_0f81.c | 0/1 | seg_42c2.py | ui |
| 42c2:101c | FUN_42c2_101c | FUN_42c2_101c.c | 0/3 | seg_42c2.py | ui |
| 42c2:1140 | FUN_42c2_1140 | FUN_42c2_1140.c | 1/1 | seg_42c2.py | ui |
| 42c2:1190 | FUN_42c2_1190 | FUN_42c2_1190.c | 1/4 | seg_42c2.py | ui |
| 42c2:1259 | FUN_42c2_1259 | FUN_42c2_1259.c | 0/0 | seg_42c2.py | ui |
| 42c2:12d6 | FUN_42c2_12d6 | FUN_42c2_12d6.c | 0/2 | seg_42c2.py | ui |
| 42c2:13b3 | FUN_42c2_13b3 | FUN_42c2_13b3.c | 0/1 | seg_42c2.py | ui |
| 42c2:13e3 | FUN_42c2_13e3 | FUN_42c2_13e3.c | 0/2 | seg_42c2.py | ui |
| 42c2:14e9 | FUN_42c2_14e9 | FUN_42c2_14e9.c | 0/1 | seg_42c2.py | ui |
| 42c2:1519 | FUN_42c2_1519 | FUN_42c2_1519.c | 39/6 | seg_42c2.py | ui |
| 42c2:1733 | FUN_42c2_1733 | FUN_42c2_1733.c | 0/4 | seg_42c2.py | ui |
| 42c2:1789 | FUN_42c2_1789 | FUN_42c2_1789.c | 2/5 | seg_42c2.py | ui |
| 42c2:17eb | FUN_42c2_17eb | FUN_42c2_17eb.c | 1/2 | seg_42c2.py | ui |
| 42c2:187f | FUN_42c2_187f | FUN_42c2_187f.c | 0/1 | seg_42c2.py | ui |

### seg 352c -- I dirt scatter FX  (3 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 352c:0003 | FUN_352c_0003 | FUN_352c_0003.c | 1/2 | seg_352c.py | ui |
| 352c:0047 | FUN_352c_0047 | FUN_352c_0047.c | 1/3 | seg_352c.py | ui |
| 352c:00c9 | FUN_352c_00c9 | FUN_352c_00c9.c | 0/11 | seg_352c.py | ui |

### seg 4451 -- I fireball anim  (4 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4451:000f | FUN_4451_000f | FUN_4451_000f.c | 2/6 | seg_4451.py | ui |
| 4451:00f5 | FUN_4451_00f5 | FUN_4451_00f5.c | 0/2 | seg_4451.py | ui |
| 4451:016f | FUN_4451_016f | FUN_4451_016f.c | 0/2 | seg_4451.py | ui |
| 4451:022b | caseD_0 | FUN_4451_022b.c | 0/8 | seg_4451.py | ui |

### seg 2d4f -- I fireworks/fractal  (7 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2d4f:0073 | FUN_2d4f_0073 | FUN_2d4f_0073.c | 2/1 | seg_2d4f.py | ui |
| 2d4f:00cc | FUN_2d4f_00cc | FUN_2d4f_00cc.c | 1/2 | seg_2d4f.py | ui |
| 2d4f:014e | FUN_2d4f_014e | FUN_2d4f_014e.c | 0/4 | seg_2d4f.py | ui |
| 2d4f:0258 | FUN_2d4f_0258 | FUN_2d4f_0258.c | 0/8 | seg_2d4f.py | ui |
| 2d4f:043e | FUN_2d4f_043e | FUN_2d4f_043e.c | 0/10 | seg_2d4f.py | ui |
| 2d4f:0645 | FUN_2d4f_0645 | FUN_2d4f_0645.c | 1/4 | seg_2d4f.py | ui |
| 2d4f:071d | FUN_2d4f_071d | FUN_2d4f_071d.c | 2/3 | seg_2d4f.py | ui |

### seg 3869 -- I plasma cloud  (5 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3869:0081 | FUN_3869_0081 | FUN_3869_0081.c | 1/7 | seg_3869.py | ui |
| 3869:01a0 | FUN_3869_01a0 | FUN_3869_01a0.c | 0/1 | seg_3869.py | ui |
| 3869:01e5 | FUN_3869_01e5 | FUN_3869_01e5.c | 0/3 | seg_3869.py | ui |
| 3869:0266 | FUN_3869_0266 | FUN_3869_0266.c | 2/3 | seg_3869.py | ui |
| 3869:03c1 | FUN_3869_03c1 | FUN_3869_03c1.c | 1/2 | seg_3869.py | ui |

### seg 38b5 -- J HUD/weapon-select/CPU dispatch  (13 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 38b5:0000 | caseD_1e | **[no-body]** (switch frag) | 2/50 | seg_38b5.py | blocked(no-body) |
| 38b5:067b | FUN_38b5_067b | FUN_38b5_067b.c | 1/2 | seg_38b5.py | core-gameplay |
| 38b5:0734 | FUN_38b5_0734 | FUN_38b5_0734.c | 1/10 | seg_38b5.py | core-gameplay |
| 38b5:096e | FUN_38b5_096e | FUN_38b5_096e.c | 1/2 | seg_38b5.py | core-gameplay |
| 38b5:0c62 | FUN_38b5_0c62 | FUN_38b5_0c62.c | 2/13 | seg_38b5.py | core-gameplay |
| 38b5:0fe1 | FUN_38b5_0fe1 | FUN_38b5_0fe1.c | 2/6 | seg_38b5.py | core-gameplay |
| 38b5:1102 | FUN_38b5_1102 | FUN_38b5_1102.c | 3/9 | seg_38b5.py | core-gameplay |
| 38b5:1298 | FUN_38b5_1298 | FUN_38b5_1298.c | 2/5 | seg_38b5.py | core-gameplay |
| 38b5:13c0 | FUN_38b5_13c0 | FUN_38b5_13c0.c | 1/3 | seg_38b5.py | core-gameplay |
| 38b5:145b | FUN_38b5_145b | FUN_38b5_145b.c | 5/4 | seg_38b5.py | core-gameplay |
| 38b5:1505 | FUN_38b5_1505 | FUN_38b5_1505.c | 1/1 | seg_38b5.py | core-gameplay |
| 38b5:1537 | caseD_0 | FUN_38b5_1537.c | 0/2 | seg_38b5.py | core-gameplay |
| 38b5:15a0 | FUN_38b5_15a0 | FUN_38b5_15a0.c | 1/2 | seg_38b5.py | core-gameplay |

### seg 3667 -- J arrow dialog/fall loop  (5 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3667:0004 | FUN_3667_0004 | FUN_3667_0004.c | 1/13 | seg_3667.py | ui |
| 3667:02dc | FUN_3667_02dc | FUN_3667_02dc.c | 1/1 | seg_3667.py | ui |
| 3667:0443 | FUN_3667_0443 | FUN_3667_0443.c | 0/17 | seg_3667.py | ui |
| 3667:06d1 | FUN_3667_06d1 | FUN_3667_06d1.c | 0/5 | seg_3667.py | ui |
| 3667:07c1 | FUN_3667_07c1 | FUN_3667_07c1.c | 4/0 | seg_3667.py | ui |

### seg 3014 -- J player+team setup/turn-state  (18 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3014:0029 | FUN_3014_0029 | FUN_3014_0029.c | 2/1 | seg_3014.py | core-gameplay |
| 3014:00d2 | FUN_3014_00d2 | FUN_3014_00d2.c | 1/13 | seg_3014.py | core-gameplay |
| 3014:02fe | FUN_3014_02fe | FUN_3014_02fe.c | 0/1 | seg_3014.py | core-gameplay |
| 3014:0330 | FUN_3014_0330 | FUN_3014_0330.c | 0/7 | seg_3014.py | core-gameplay |
| 3014:0860 | FUN_3014_0860 | FUN_3014_0860.c | 0/1 | seg_3014.py | core-gameplay |
| 3014:0899 | FUN_3014_0899 | FUN_3014_0899.c | 1/1 | seg_3014.py | core-gameplay |
| 3014:08d8 | FUN_3014_08d8 | FUN_3014_08d8.c | 1/1 | seg_3014.py | core-gameplay |
| 3014:08f8 | FUN_3014_08f8 | FUN_3014_08f8.c | 0/4 | seg_3014.py | core-gameplay |
| 3014:0c11 | FUN_3014_0c11 | FUN_3014_0c11.c | 0/2 | seg_3014.py | core-gameplay |
| 3014:0ca5 | FUN_3014_0ca5 | FUN_3014_0ca5.c | 1/2 | seg_3014.py | core-gameplay |
| 3014:0cee | FUN_3014_0cee | FUN_3014_0cee.c | 1/14 | seg_3014.py | core-gameplay |
| 3014:10bd | FUN_3014_10bd | FUN_3014_10bd.c | 1/16 | seg_3014.py | core-gameplay |
| 3014:14cb | FUN_3014_14cb | FUN_3014_14cb.c | 2/15 | seg_3014.py | core-gameplay |
| 3014:19e5 | FUN_3014_19e5 | FUN_3014_19e5.c | 1/1 | seg_3014.py | core-gameplay |
| 3014:1a52 | FUN_3014_1a52 | FUN_3014_1a52.c | 5/2 | seg_3014.py | core-gameplay |
| 3014:1b47 | FUN_3014_1b47 | FUN_3014_1b47.c | 1/3 | seg_3014.py | core-gameplay |
| 3014:1bb4 | FUN_3014_1bb4 | FUN_3014_1bb4.c | 2/1 | seg_3014.py | core-gameplay |
| 3014:1bc9 | FUN_3014_1bc9 | FUN_3014_1bc9.c | 0/1 | seg_3014.py | core-gameplay |

### seg 323a -- J terrain gen+wind+dirt plot  (21 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 323a:0004 | FUN_323a_0004 | FUN_323a_0004.c | 1/1 | seg_323a.py | core-gameplay |
| 323a:0052 | FUN_323a_0052 | FUN_323a_0052.c | 1/3 | seg_323a.py | core-gameplay |
| 323a:00a3 | FUN_323a_00a3 | FUN_323a_00a3.c | 0/1 | seg_323a.py | core-gameplay |
| 323a:00f9 | FUN_323a_00f9 | FUN_323a_00f9.c | 1/3 | seg_323a.py | core-gameplay |
| 323a:017d | FUN_323a_017d | FUN_323a_017d.c | 3/8 | seg_323a.py | core-gameplay |
| 323a:02bd | FUN_323a_02bd | FUN_323a_02bd.c | 1/2 | seg_323a.py | core-gameplay |
| 323a:0308 | FUN_323a_0308 | FUN_323a_0308.c | 2/3 | seg_323a.py | core-gameplay |
| 323a:049c | FUN_323a_049c | FUN_323a_049c.c | 2/2 | seg_323a.py | core-gameplay |
| 323a:04de | FUN_323a_04de | FUN_323a_04de.c | 1/11 | seg_323a.py | core-gameplay |
| 323a:0765 | FUN_323a_0765 | FUN_323a_0765.c | 2/1 | seg_323a.py | blocked(corrupt) |
| 323a:07c4 | FUN_323a_07c4 | FUN_323a_07c4.c | 1/2 | seg_323a.py | core-gameplay |
| 323a:07f5 | FUN_323a_07f5 | FUN_323a_07f5.c | 2/2 | seg_323a.py | core-gameplay |
| 323a:083f | FUN_323a_083f | FUN_323a_083f.c | 3/4 | seg_323a.py | core-gameplay |
| 323a:0980 | FUN_323a_0980 | FUN_323a_0980.c | 3/2 | seg_323a.py | core-gameplay |
| 323a:0a68 | FUN_323a_0a68 | FUN_323a_0a68.c | 0/3 | seg_323a.py | core-gameplay |
| 323a:0b6b | FUN_323a_0b6b | FUN_323a_0b6b.c | 2/3 | seg_323a.py | core-gameplay |
| 323a:0bcb | FUN_323a_0bcb | FUN_323a_0bcb.c | 3/1 | seg_323a.py | core-gameplay |
| 323a:0c20 | FUN_323a_0c20 | FUN_323a_0c20.c | 5/2 | seg_323a.py | core-gameplay |
| 323a:0cca | FUN_323a_0cca | FUN_323a_0cca.c | 0/2 | seg_323a.py | core-gameplay |
| 323a:0d77 | FUN_323a_0d77 | FUN_323a_0d77.c | 0/1 | seg_323a.py | core-gameplay |
| 323a:0dde | FUN_323a_0dde | FUN_323a_0dde.c | 0/1 | seg_323a.py | core-gameplay |

### seg 4249 -- J/K Synchronous turn loop  (9 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4249:000f | FUN_4249_000f | FUN_4249_000f.c | 1/16 | seg_4249.py | core-gameplay |
| 4249:01ee | FUN_4249_01ee | FUN_4249_01ee.c | 1/2 | seg_4249.py | core-gameplay |
| 4249:0255 | FUN_4249_0255 | FUN_4249_0255.c | 1/2 | seg_4249.py | core-gameplay |
| 4249:02fe | FUN_4249_02fe | FUN_4249_02fe.c | 1/7 | seg_4249.py | core-gameplay |
| 4249:03d6 | FUN_4249_03d6 | FUN_4249_03d6.c | 1/7 | seg_4249.py | core-gameplay |
| 4249:05f2 | FUN_4249_05f2 | FUN_4249_05f2.c | 5/1 | seg_4249.py | core-gameplay |
| 4249:0662 | FUN_4249_0662 | FUN_4249_0662.c | 2/2 | seg_4249.py | core-gameplay |
| 4249:06b4 | FUN_4249_06b4 | FUN_4249_06b4.c | 3/3 | seg_4249.py | core-gameplay |
| 4249:070f | FUN_4249_070f | FUN_4249_070f.c | 2/4 | seg_4249.py | core-gameplay |

### seg 2132 -- K AI Chooser  (1 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2132:00f0 | FUN_2132_00f0 | FUN_2132_00f0.c | 0/1 | seg_2132.py | core-gameplay |

### seg 24c8 -- K AI Cyborg  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 24c8:000a | FUN_24c8_000a | FUN_24c8_000a.c | 1/2 | seg_24c8.py | core-gameplay |
| 24c8:018a | FUN_24c8_018a | FUN_24c8_018a.c | 1/8 | seg_24c8.py | core-gameplay |
| 24c8:03e3 | FUN_24c8_03e3 | FUN_24c8_03e3.c | 0/5 | seg_24c8.py | core-gameplay |
| 24c8:0501 | FUN_24c8_0501 | FUN_24c8_0501.c | 0/1 | seg_24c8.py | core-gameplay |

### seg 362c -- K AI Moron  (2 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 362c:0241 | FUN_362c_0241 | FUN_362c_0241.c | 0/4 | seg_362c.py | core-gameplay |
| 362c:02d1 | FUN_362c_02d1 | FUN_362c_02d1.c | 1/3 | seg_362c.py | core-gameplay |

### seg 415d -- K AI Poolshark  (1 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 415d:0241 | FUN_415d_0241 | FUN_415d_0241.c | 0/1 | seg_415d.py | core-gameplay |

### seg 420d -- K AI Shooter  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 420d:0049 | FUN_420d_0049 | FUN_420d_0049.c | 1/2 | seg_420d.py | core-gameplay |
| 420d:007e | FUN_420d_007e | FUN_420d_007e.c | 2/9 | seg_420d.py | core-gameplay |
| 420d:0380 | FUN_420d_0380 | FUN_420d_0380.c | 0/1 | seg_420d.py | core-gameplay |

### seg 4b6b -- K AI Tosser  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4b6b:0007 | FUN_4b6b_0007 | FUN_4b6b_0007.c | 1/5 | seg_4b6b.py | core-gameplay |
| 4b6b:00fe | FUN_4b6b_00fe | FUN_4b6b_00fe.c | 0/4 | seg_4b6b.py | core-gameplay |
| 4b6b:033c | FUN_4b6b_033c | FUN_4b6b_033c.c | 2/1 | seg_4b6b.py | core-gameplay |

### seg 21b5 -- K AI driver+buy  (5 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 21b5:0003 | FUN_21b5_0003 | FUN_21b5_0003.c | 2/15 | seg_21b5.py | core-gameplay |
| 21b5:04df | FUN_21b5_04df | FUN_21b5_04df.c | 1/1 | seg_21b5.py | core-gameplay |
| 21b5:0abc | FUN_21b5_0abc | FUN_21b5_0abc.c | 4/2 | seg_21b5.py | core-gameplay |
| 21b5:0b3b | FUN_21b5_0b3b | FUN_21b5_0b3b.c | 1/3 | seg_21b5.py | core-gameplay |
| 21b5:0bab | FUN_21b5_0bab | FUN_21b5_0bab.c | 0/1 | seg_21b5.py | core-gameplay |

### seg 2e50 -- K AI power oracle  (5 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2e50:0001 | FUN_2e50_0001 | FUN_2e50_0001.c | 1/2 | seg_2e50.py | core-gameplay |
| 2e50:05e9 | FUN_2e50_05e9 | FUN_2e50_05e9.c | 4/8 | seg_2e50.py | core-gameplay |
| 2e50:0ec1 | FUN_2e50_0ec1 | FUN_2e50_0ec1.c | 1/1 | seg_2e50.py | core-gameplay |
| 2e50:0ee9 | FUN_2e50_0ee9 | FUN_2e50_0ee9.c | 1/4 | seg_2e50.py | core-gameplay |
| 2e50:1037 | FUN_2e50_1037 | FUN_2e50_1037.c | 0/6 | seg_2e50.py | core-gameplay |

### seg 44b2 -- K AI refiner+Spoiler  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 44b2:000a | FUN_44b2_000a | FUN_44b2_000a.c | 2/4 | seg_44b2.py | core-gameplay |
| 44b2:0163 | FUN_44b2_0163 | FUN_44b2_0163.c | 1/1 | seg_44b2.py | core-gameplay |
| 44b2:02f3 | FUN_44b2_02f3 | FUN_44b2_02f3.c | 0/1 | seg_44b2.py | core-gameplay |
| 44b2:0334 | FUN_44b2_0334 | FUN_44b2_0334.c | 1/2 | seg_44b2.py | core-gameplay |

### seg 2276 -- K AI target/sim  (5 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2276:005e | FUN_2276_005e | FUN_2276_005e.c | 1/2 | seg_2276.py | core-gameplay |
| 2276:00a5 | FUN_2276_00a5 | FUN_2276_00a5.c | 1/6 | seg_2276.py | core-gameplay |
| 2276:014e | FUN_2276_014e | FUN_2276_014e.c | 1/2 | seg_2276.py | core-gameplay |
| 2276:01e7 | FUN_2276_01e7 | FUN_2276_01e7.c | 3/2 | seg_2276.py | core-gameplay |
| 2276:0286 | FUN_2276_0286 | FUN_2276_0286.c | 2/2 | seg_2276.py | core-gameplay |

### seg 4855 -- K/flow Simultaneous turn loop  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4855:000e | FUN_4855_000e | FUN_4855_000e.c | 1/17 | seg_4855.py | core-gameplay |
| 4855:02dd | FUN_4855_02dd | FUN_4855_02dd.c | 0/1 | seg_4855.py | core-gameplay |
| 4855:0329 | FUN_4855_0329 | FUN_4855_0329.c | 0/2 | seg_4855.py | core-gameplay |
| 4855:0373 | FUN_4855_0373 | FUN_4855_0373.c | 1/3 | seg_4855.py | core-gameplay |

### seg 2089 -- L economy wrappers/net-worth  (11 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2089:0038 | FUN_2089_0038 | FUN_2089_0038.c | 11/4 | seg_2089.py | core-gameplay |
| 2089:00de | FUN_2089_00de | FUN_2089_00de.c | 2/3 | seg_2089.py | core-gameplay |
| 2089:0166 | FUN_2089_0166 | FUN_2089_0166.c | 3/8 | seg_2089.py | core-gameplay |
| 2089:028c | FUN_2089_028c | FUN_2089_028c.c | 1/3 | seg_2089.py | core-gameplay |
| 2089:037c | FUN_2089_037c | FUN_2089_037c.c | 1/7 | seg_2089.py | core-gameplay |
| 2089:044d | FUN_2089_044d | FUN_2089_044d.c | 1/3 | seg_2089.py | core-gameplay |
| 2089:052c | FUN_2089_052c | FUN_2089_052c.c | 1/10 | seg_2089.py | core-gameplay |
| 2089:0714 | FUN_2089_0714 | FUN_2089_0714.c | 1/10 | seg_2089.py | core-gameplay |
| 2089:090a | FUN_2089_090a | FUN_2089_090a.c | 7/6 | seg_2089.py | core-gameplay |
| 2089:0991 | FUN_2089_0991 | FUN_2089_0991.c | 2/6 | seg_2089.py | core-gameplay |
| 2089:0a18 | FUN_2089_0a18 | FUN_2089_0a18.c | 2/6 | seg_2089.py | core-gameplay |

### seg 34e0 -- L market/.mkt/free-market  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 34e0:000a | FUN_34e0_000a | FUN_34e0_000a.c | 1/1 | seg_34e0.py | core-gameplay |
| 34e0:0073 | FUN_34e0_0073 | FUN_34e0_0073.c | 1/6 | seg_34e0.py | core-gameplay |
| 34e0:0252 | FUN_34e0_0252 | FUN_34e0_0252.c | 1/5 | seg_34e0.py | core-gameplay |
| 34e0:035e | FUN_34e0_035e | FUN_34e0_035e.c | 1/2 | seg_34e0.py | core-gameplay |

### seg 4098 -- L scoring awards  (8 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4098:0001 | FUN_4098_0001 | FUN_4098_0001.c | 1/4 | seg_4098.py | core-gameplay |
| 4098:00f3 | FUN_4098_00f3 | FUN_4098_00f3.c | 1/2 | seg_4098.py | core-gameplay |
| 4098:0161 | FUN_4098_0161 | FUN_4098_0161.c | 1/2 | seg_4098.py | core-gameplay |
| 4098:025f | FUN_4098_025f | FUN_4098_025f.c | 2/0 | seg_4098.py | core-gameplay |
| 4098:0263 | FUN_4098_0263 | FUN_4098_0263.c | 1/3 | seg_4098.py | core-gameplay |
| 4098:0308 | FUN_4098_0308 | FUN_4098_0308.c | 2/5 | seg_4098.py | core-gameplay |
| 4098:0459 | FUN_4098_0459 | FUN_4098_0459.c | 4/7 | seg_4098.py | core-gameplay |
| 4098:052d | FUN_4098_052d | FUN_4098_052d.c | 1/5 | seg_4098.py | core-gameplay |

### seg 40f5 -- L sell-back  (7 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 40f5:0005 | FUN_40f5_0005 | FUN_40f5_0005.c | 2/3 | seg_40f5.py | core-gameplay |
| 40f5:0070 | FUN_40f5_0070 | FUN_40f5_0070.c | 2/6 | seg_40f5.py | core-gameplay |
| 40f5:0110 | FUN_40f5_0110 | FUN_40f5_0110.c | 0/4 | seg_40f5.py | core-gameplay |
| 40f5:023f | FUN_40f5_023f | FUN_40f5_023f.c | 0/4 | seg_40f5.py | core-gameplay |
| 40f5:02bc | FUN_40f5_02bc | FUN_40f5_02bc.c | 0/3 | seg_40f5.py | core-gameplay |
| 40f5:0303 | FUN_40f5_0303 | FUN_40f5_0303.c | 0/2 | seg_40f5.py | core-gameplay |
| 40f5:0350 | FUN_40f5_0350 | FUN_40f5_0350.c | 1/15 | seg_40f5.py | core-gameplay |

### seg 1dbc -- L store UI+buy+annuity  (30 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 1dbc:0002 | FUN_1dbc_0002 | FUN_1dbc_0002.c | 3/2 | seg_1dbc.py | core-gameplay |
| 1dbc:00cd | FUN_1dbc_00cd | FUN_1dbc_00cd.c | 1/1 | seg_1dbc.py | core-gameplay |
| 1dbc:0105 | FUN_1dbc_0105 | FUN_1dbc_0105.c | 1/3 | seg_1dbc.py | core-gameplay |
| 1dbc:01ca | FUN_1dbc_01ca | FUN_1dbc_01ca.c | 2/11 | seg_1dbc.py | core-gameplay |
| 1dbc:0306 | FUN_1dbc_0306 | FUN_1dbc_0306.c | 1/2 | seg_1dbc.py | core-gameplay |
| 1dbc:0364 | FUN_1dbc_0364 | FUN_1dbc_0364.c | 1/11 | seg_1dbc.py | core-gameplay |
| 1dbc:05f0 | FUN_1dbc_05f0 | FUN_1dbc_05f0.c | 2/8 | seg_1dbc.py | core-gameplay |
| 1dbc:069c | FUN_1dbc_069c | FUN_1dbc_069c.c | 1/3 | seg_1dbc.py | core-gameplay |
| 1dbc:0704 | FUN_1dbc_0704 | FUN_1dbc_0704.c | 3/10 | seg_1dbc.py | core-gameplay |
| 1dbc:0874 | FUN_1dbc_0874 | FUN_1dbc_0874.c | 0/1 | seg_1dbc.py | core-gameplay |
| 1dbc:0a38 | FUN_1dbc_0a38 | FUN_1dbc_0a38.c | 0/3 | seg_1dbc.py | core-gameplay |
| 1dbc:0a7b | FUN_1dbc_0a7b | FUN_1dbc_0a7b.c | 0/9 | seg_1dbc.py | core-gameplay |
| 1dbc:0d15 | FUN_1dbc_0d15 | FUN_1dbc_0d15.c | 0/1 | seg_1dbc.py | core-gameplay |
| 1dbc:0d29 | FUN_1dbc_0d29 | FUN_1dbc_0d29.c | 0/1 | seg_1dbc.py | blocked(corrupt) |
| 1dbc:0f12 | FUN_1dbc_0f12 | FUN_1dbc_0f12.c | 2/1 | seg_1dbc.py | core-gameplay |
| 1dbc:124d | FUN_1dbc_124d | FUN_1dbc_124d.c | 0/3 | seg_1dbc.py | core-gameplay |
| 1dbc:1521 | FUN_1dbc_1521 | FUN_1dbc_1521.c | 0/1 | seg_1dbc.py | core-gameplay |
| 1dbc:1536 | FUN_1dbc_1536 | FUN_1dbc_1536.c | 1/6 | seg_1dbc.py | core-gameplay |
| 1dbc:18f2 | FUN_1dbc_18f2 | FUN_1dbc_18f2.c | 0/8 | seg_1dbc.py | core-gameplay |
| 1dbc:19e1 | FUN_1dbc_19e1 | FUN_1dbc_19e1.c | 1/4 | seg_1dbc.py | core-gameplay |
| 1dbc:1aa8 | FUN_1dbc_1aa8 | FUN_1dbc_1aa8.c | 1/18 | seg_1dbc.py | core-gameplay |
| 1dbc:1f3d | FUN_1dbc_1f3d | FUN_1dbc_1f3d.c | 0/4 | seg_1dbc.py | core-gameplay |
| 1dbc:1f9e | FUN_1dbc_1f9e | FUN_1dbc_1f9e.c | 1/6 | seg_1dbc.py | core-gameplay |
| 1dbc:20d0 | FUN_1dbc_20d0 | FUN_1dbc_20d0.c | 1/9 | seg_1dbc.py | core-gameplay |
| 1dbc:2266 | FUN_1dbc_2266 | FUN_1dbc_2266.c | 2/5 | seg_1dbc.py | core-gameplay |
| 1dbc:23f0 | FUN_1dbc_23f0 | FUN_1dbc_23f0.c | 3/3 | seg_1dbc.py | core-gameplay |
| 1dbc:277a | FUN_1dbc_277a | FUN_1dbc_277a.c | 2/9 | seg_1dbc.py | core-gameplay |
| 1dbc:2938 | FUN_1dbc_2938 | FUN_1dbc_2938.c | 1/10 | seg_1dbc.py | core-gameplay |
| 1dbc:2aee | FUN_1dbc_2aee | FUN_1dbc_2aee.c | 1/8 | seg_1dbc.py | core-gameplay |
| 1dbc:2caa | FUN_1dbc_2caa | FUN_1dbc_2caa.c | 0/2 | seg_1dbc.py | core-gameplay |

### seg 26b3 -- L store init/ARMS  (4 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 26b3:0002 | FUN_26b3_0002 | FUN_26b3_0002.c | 1/2 | seg_26b3.py | core-gameplay |
| 26b3:004b | FUN_26b3_004b | FUN_26b3_004b.c | 1/3 | seg_26b3.py | core-gameplay |
| 26b3:00a4 | FUN_26b3_00a4 | FUN_26b3_00a4.c | 1/4 | seg_26b3.py | core-gameplay |
| 26b3:03d5 | FUN_26b3_03d5 | FUN_26b3_03d5.c | 0/1 | seg_26b3.py | core-gameplay |

### seg 3a16 -- M player records/cash+health/rank  (35 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3a16:0005 | FUN_3a16_0005 | FUN_3a16_0005.c | 1/4 | seg_3a16.py | core-gameplay |
| 3a16:00a3 | FUN_3a16_00a3 | FUN_3a16_00a3.c | 1/4 | seg_3a16.py | core-gameplay |
| 3a16:0146 | FUN_3a16_0146 | FUN_3a16_0146.c | 1/6 | seg_3a16.py | core-gameplay |
| 3a16:0245 | FUN_3a16_0245 | FUN_3a16_0245.c | 1/2 | seg_3a16.py | core-gameplay |
| 3a16:0320 | FUN_3a16_0320 | FUN_3a16_0320.c | 1/2 | seg_3a16.py | core-gameplay |
| 3a16:04bf | FUN_3a16_04bf | FUN_3a16_04bf.c | 0/4 | seg_3a16.py | core-gameplay |
| 3a16:05a2 | FUN_3a16_05a2 | FUN_3a16_05a2.c | 1/5 | seg_3a16.py | core-gameplay |
| 3a16:06be | FUN_3a16_06be | FUN_3a16_06be.c | 4/1 | seg_3a16.py | core-gameplay |
| 3a16:06e9 | FUN_3a16_06e9 | FUN_3a16_06e9.c | 6/1 | seg_3a16.py | core-gameplay |
| 3a16:0718 | FUN_3a16_0718 | FUN_3a16_0718.c | 1/1 | seg_3a16.py | core-gameplay |
| 3a16:0819 | FUN_3a16_0819 | FUN_3a16_0819.c | 4/10 | seg_3a16.py | core-gameplay |
| 3a16:09bf | FUN_3a16_09bf | FUN_3a16_09bf.c | 3/5 | seg_3a16.py | core-gameplay |
| 3a16:0abe | FUN_3a16_0abe | FUN_3a16_0abe.c | 3/4 | seg_3a16.py | core-gameplay |
| 3a16:0b03 | FUN_3a16_0b03 | FUN_3a16_0b03.c | 3/4 | seg_3a16.py | core-gameplay |
| 3a16:0b6e | FUN_3a16_0b6e | FUN_3a16_0b6e.c | 3/5 | seg_3a16.py | core-gameplay |
| 3a16:0c71 | FUN_3a16_0c71 | FUN_3a16_0c71.c | 3/7 | seg_3a16.py | core-gameplay |
| 3a16:0d78 | FUN_3a16_0d78 | FUN_3a16_0d78.c | 2/9 | seg_3a16.py | core-gameplay |
| 3a16:0f44 | FUN_3a16_0f44 | FUN_3a16_0f44.c | 1/5 | seg_3a16.py | core-gameplay |
| 3a16:0fe8 | FUN_3a16_0fe8 | FUN_3a16_0fe8.c | 7/5 | seg_3a16.py | core-gameplay |
| 3a16:11f6 | FUN_3a16_11f6 | FUN_3a16_11f6.c | 2/1 | seg_3a16.py | core-gameplay |
| 3a16:121f | FUN_3a16_121f | FUN_3a16_121f.c | 9/3 | seg_3a16.py | core-gameplay |
| 3a16:12e0 | FUN_3a16_12e0 | FUN_3a16_12e0.c | 3/2 | seg_3a16.py | core-gameplay |
| 3a16:135d | FUN_3a16_135d | FUN_3a16_135d.c | 5/10 | seg_3a16.py | core-gameplay |
| 3a16:14e9 | FUN_3a16_14e9 | FUN_3a16_14e9.c | 5/2 | seg_3a16.py | core-gameplay |
| 3a16:1530 | FUN_3a16_1530 | FUN_3a16_1530.c | 1/2 | seg_3a16.py | core-gameplay |
| 3a16:15a6 | FUN_3a16_15a6 | FUN_3a16_15a6.c | 1/2 | seg_3a16.py | core-gameplay |
| 3a16:15e3 | FUN_3a16_15e3 | FUN_3a16_15e3.c | 2/1 | seg_3a16.py | core-gameplay |
| 3a16:1606 | FUN_3a16_1606 | FUN_3a16_1606.c | 11/1 | seg_3a16.py | core-gameplay |
| 3a16:1648 | FUN_3a16_1648 | FUN_3a16_1648.c | 9/1 | seg_3a16.py | core-gameplay |
| 3a16:1715 | FUN_3a16_1715 | FUN_3a16_1715.c | 5/10 | seg_3a16.py | core-gameplay |
| 3a16:18d0 | FUN_3a16_18d0 | FUN_3a16_18d0.c | 1/2 | seg_3a16.py | core-gameplay |
| 3a16:1915 | FUN_3a16_1915 | FUN_3a16_1915.c | 0/2 | seg_3a16.py | core-gameplay |
| 3a16:198d | FUN_3a16_198d | FUN_3a16_198d.c | 5/12 | seg_3a16.py | blocked(corrupt) |
| 3a16:1ad8 | FUN_3a16_1ad8 | FUN_3a16_1ad8.c | 2/3 | seg_3a16.py | core-gameplay |
| 3a16:1cc8 | FUN_3a16_1cc8 | FUN_3a16_1cc8.c | 0/4 | seg_3a16.py | core-gameplay |

### seg 1d84 -- M projectile trail bounce  (2 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 1d84:0280 | FUN_1d84_0280 | FUN_1d84_0280.c | 1/1 | seg_1d84.py | core-gameplay |
| 1d84:02a4 | FUN_1d84_02a4 | FUN_1d84_02a4.c | 0/2 | seg_1d84.py | core-gameplay |

### seg 3cc4 -- M rankings/order build  (16 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3cc4:000f | FUN_3cc4_000f | FUN_3cc4_000f.c | 2/3 | seg_3cc4.py | core-gameplay |
| 3cc4:0128 | FUN_3cc4_0128 | FUN_3cc4_0128.c | 2/2 | seg_3cc4.py | core-gameplay |
| 3cc4:0184 | FUN_3cc4_0184 | FUN_3cc4_0184.c | 1/3 | seg_3cc4.py | core-gameplay |
| 3cc4:02f2 | FUN_3cc4_02f2 | FUN_3cc4_02f2.c | 1/4 | seg_3cc4.py | core-gameplay |
| 3cc4:04d3 | FUN_3cc4_04d3 | FUN_3cc4_04d3.c | 0/2 | seg_3cc4.py | core-gameplay |
| 3cc4:0523 | FUN_3cc4_0523 | FUN_3cc4_0523.c | 1/12 | seg_3cc4.py | core-gameplay |
| 3cc4:0927 | FUN_3cc4_0927 | FUN_3cc4_0927.c | 0/2 | seg_3cc4.py | core-gameplay |
| 3cc4:0983 | FUN_3cc4_0983 | FUN_3cc4_0983.c | 1/33 | seg_3cc4.py | core-gameplay |
| 3cc4:131d | FUN_3cc4_131d | FUN_3cc4_131d.c | 0/5 | seg_3cc4.py | core-gameplay |
| 3cc4:13dd | FUN_3cc4_13dd | FUN_3cc4_13dd.c | 0/5 | seg_3cc4.py | core-gameplay |
| 3cc4:163b | FUN_3cc4_163b | FUN_3cc4_163b.c | 0/1 | seg_3cc4.py | core-gameplay |
| 3cc4:1666 | FUN_3cc4_1666 | FUN_3cc4_1666.c | 0/1 | seg_3cc4.py | core-gameplay |
| 3cc4:1686 | FUN_3cc4_1686 | FUN_3cc4_1686.c | 0/5 | seg_3cc4.py | core-gameplay |
| 3cc4:189e | FUN_3cc4_189e | FUN_3cc4_189e.c | 1/1 | seg_3cc4.py | core-gameplay |
| 3cc4:18cf | FUN_3cc4_18cf | FUN_3cc4_18cf.c | 0/1 | seg_3cc4.py | core-gameplay |
| 3cc4:18ef | FUN_3cc4_18ef | FUN_3cc4_18ef.c | 1/10 | seg_3cc4.py | core-gameplay |

### seg 3e76 -- M stats panel  (6 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3e76:000c | FUN_3e76_000c | FUN_3e76_000c.c | 2/1 | seg_3e76.py | ui |
| 3e76:002e | FUN_3e76_002e | FUN_3e76_002e.c | 1/3 | seg_3e76.py | ui |
| 3e76:00b2 | FUN_3e76_00b2 | FUN_3e76_00b2.c | 0/6 | seg_3e76.py | ui |
| 3e76:0436 | FUN_3e76_0436 | FUN_3e76_0436.c | 0/1 | seg_3e76.py | ui |
| 3e76:048f | caseD_0 | FUN_3e76_048f.c | 0/3 | seg_3e76.py | ui |
| 3e76:059a | FUN_3e76_059a | FUN_3e76_059a.c | 1/5 | seg_3e76.py | ui |

### seg 3ef5 -- M tank destruction  (7 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3ef5:0031 | FUN_3ef5_0031 | FUN_3ef5_0031.c | 0/11 | seg_3ef5.py | core-gameplay |
| 3ef5:01f0 | FUN_3ef5_01f0 | FUN_3ef5_01f0.c | 0/1 | seg_3ef5.py | core-gameplay |
| 3ef5:024c | FUN_3ef5_024c | FUN_3ef5_024c.c | 0/2 | seg_3ef5.py | core-gameplay |
| 3ef5:029a | FUN_3ef5_029a | FUN_3ef5_029a.c | 2/17 | seg_3ef5.py | core-gameplay |
| 3ef5:067b | FUN_3ef5_067b | FUN_3ef5_067b.c | 1/1 | seg_3ef5.py | core-gameplay |
| 3ef5:06d4 | FUN_3ef5_06d4 | FUN_3ef5_06d4.c | 1/1 | seg_3ef5.py | core-gameplay |
| 3ef5:0742 | FUN_3ef5_0742 | FUN_3ef5_0742.c | 2/1 | seg_3ef5.py | core-gameplay |

### seg 4a4c -- M teams UI/placement  (19 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4a4c:00d7 | FUN_4a4c_00d7 | FUN_4a4c_00d7.c | 1/2 | seg_4a4c.py | core-gameplay |
| 4a4c:0152 | FUN_4a4c_0152 | FUN_4a4c_0152.c | 1/2 | seg_4a4c.py | core-gameplay |
| 4a4c:018c | FUN_4a4c_018c | FUN_4a4c_018c.c | 1/2 | seg_4a4c.py | core-gameplay |
| 4a4c:0221 | FUN_4a4c_0221 | FUN_4a4c_0221.c | 0/7 | seg_4a4c.py | core-gameplay |
| 4a4c:03ff | FUN_4a4c_03ff | FUN_4a4c_03ff.c | 0/4 | seg_4a4c.py | core-gameplay |
| 4a4c:053e | FUN_4a4c_053e | FUN_4a4c_053e.c | 0/3 | seg_4a4c.py | core-gameplay |
| 4a4c:0646 | FUN_4a4c_0646 | FUN_4a4c_0646.c | 1/14 | seg_4a4c.py | core-gameplay |
| 4a4c:0961 | FUN_4a4c_0961 | FUN_4a4c_0961.c | 0/3 | seg_4a4c.py | core-gameplay |
| 4a4c:09e2 | FUN_4a4c_09e2 | FUN_4a4c_09e2.c | 0/4 | seg_4a4c.py | core-gameplay |
| 4a4c:0a6e | FUN_4a4c_0a6e | FUN_4a4c_0a6e.c | 0/4 | seg_4a4c.py | core-gameplay |
| 4a4c:0b2b | FUN_4a4c_0b2b | FUN_4a4c_0b2b.c | 0/4 | seg_4a4c.py | core-gameplay |
| 4a4c:0c02 | FUN_4a4c_0c02 | FUN_4a4c_0c02.c | 2/3 | seg_4a4c.py | core-gameplay |
| 4a4c:0c54 | FUN_4a4c_0c54 | FUN_4a4c_0c54.c | 0/2 | seg_4a4c.py | core-gameplay |
| 4a4c:0c88 | FUN_4a4c_0c88 | FUN_4a4c_0c88.c | 0/2 | seg_4a4c.py | core-gameplay |
| 4a4c:0cbc | FUN_4a4c_0cbc | FUN_4a4c_0cbc.c | 1/5 | seg_4a4c.py | core-gameplay |
| 4a4c:0de6 | FUN_4a4c_0de6 | FUN_4a4c_0de6.c | 2/7 | seg_4a4c.py | core-gameplay |
| 4a4c:0ee9 | FUN_4a4c_0ee9 | FUN_4a4c_0ee9.c | 1/1 | seg_4a4c.py | core-gameplay |
| 4a4c:0f3f | FUN_4a4c_0f3f | FUN_4a4c_0f3f.c | 0/4 | seg_4a4c.py | core-gameplay |
| 4a4c:0fbf | FUN_4a4c_0fbf | FUN_4a4c_0fbf.c | 1/5 | seg_4a4c.py | core-gameplay |

### seg 1a69 -- M turn-order/choose-target  (2 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 1a69:0002 | FUN_1a69_0002 | FUN_1a69_0002.c | 1/18 | seg_1a69.py | core-gameplay |
| 1a69:02b1 | FUN_1a69_02b1 | FUN_1a69_02b1.c | 1/2 | seg_1a69.py | core-gameplay |

### seg 2dce -- N message helper  (1 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2dce:008b | FUN_2dce_008b | FUN_2dce_008b.c | 0/11 | seg_2dce.py | ui |

### seg 31dd -- N message helper  (1 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 31dd:0005 | FUN_31dd_0005 | FUN_31dd_0005.c | 2/0 | seg_31dd.py | ui |

### seg 2ff4 -- N registration  (2 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2ff4:0098 | FUN_2ff4_0098 | FUN_2ff4_0098.c | 0/1 | seg_2ff4.py | runtime |
| 2ff4:00ad | FUN_2ff4_00ad | FUN_2ff4_00ad.c | 1/1 | seg_2ff4.py | runtime |

### seg 2144 -- N talk/dialog  (10 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2144:004d | FUN_2144_004d | FUN_2144_004d.c | 1/2 | seg_2144.py | ui |
| 2144:00c9 | FUN_2144_00c9 | FUN_2144_00c9.c | 2/2 | seg_2144.py | ui |
| 2144:0110 | FUN_2144_0110 | FUN_2144_0110.c | 1/10 | seg_2144.py | ui |
| 2144:02c7 | FUN_2144_02c7 | FUN_2144_02c7.c | 2/3 | seg_2144.py | ui |
| 2144:0315 | FUN_2144_0315 | FUN_2144_0315.c | 1/4 | seg_2144.py | ui |
| 2144:0361 | FUN_2144_0361 | FUN_2144_0361.c | 1/6 | seg_2144.py | ui |
| 2144:042c | FUN_2144_042c | FUN_2144_042c.c | 1/1 | seg_2144.py | ui |
| 2144:04bd | FUN_2144_04bd | FUN_2144_04bd.c | 2/12 | seg_2144.py | ui |
| 2144:05f3 | FUN_2144_05f3 | FUN_2144_05f3.c | 1/2 | seg_2144.py | ui |
| 2144:06a5 | FUN_2144_06a5 | FUN_2144_06a5.c | 0/2 | seg_2144.py | ui |

### seg 36e4 -- N tank-name picker  (1 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 36e4:0004 | FUN_36e4_0004 | FUN_36e4_0004.c | 2/2 | seg_36e4.py | ui |

### seg 269a -- N war-quote display  (1 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 269a:0001 | FUN_269a_0001 | FUN_269a_0001.c | 1/6 | seg_269a.py | ui |

### seg 3bf3 -- N war-quote picker  (2 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3bf3:000b | FUN_3bf3_000b | FUN_3bf3_000b.c | 1/2 | seg_3bf3.py | ui |
| 3bf3:0044 | FUN_3bf3_0044 | FUN_3bf3_0044.c | 1/1 | seg_3bf3.py | ui |

### seg 2fa0 -- O ADS prompt/sandhog dist  (3 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2fa0:000f | FUN_2fa0_000f | FUN_2fa0_000f.c | 2/3 | seg_2fa0.py | core-gameplay |
| 2fa0:0091 | FUN_2fa0_0091 | FUN_2fa0_0091.c | 2/3 | seg_2fa0.py | core-gameplay |
| 2fa0:041d | FUN_2fa0_041d | FUN_2fa0_041d.c | 1/8 | seg_2fa0.py | core-gameplay |

### seg 4891 -- O FIRE button+hardware panel  (15 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4891:0016 | FUN_4891_0016 | FUN_4891_0016.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:003d | FUN_4891_003d | FUN_4891_003d.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:0064 | FUN_4891_0064 | FUN_4891_0064.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:0079 | FUN_4891_0079 | FUN_4891_0079.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:00a0 | FUN_4891_00a0 | FUN_4891_00a0.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:00ba | FUN_4891_00ba | **[no-body]** | 0/2 | seg_4891.py | blocked(no-body) |
| 4891:01c1 | FUN_4891_01c1 | FUN_4891_01c1.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:01e8 | FUN_4891_01e8 | FUN_4891_01e8.c | 2/14 | seg_4891.py | core-gameplay |
| 4891:0561 | FUN_4891_0561 | FUN_4891_0561.c | 0/3 | seg_4891.py | core-gameplay |
| 4891:058c | FUN_4891_058c | FUN_4891_058c.c | 0/3 | seg_4891.py | core-gameplay |
| 4891:05c6 | FUN_4891_05c6 | FUN_4891_05c6.c | 0/3 | seg_4891.py | core-gameplay |
| 4891:0600 | FUN_4891_0600 | FUN_4891_0600.c | 0/1 | seg_4891.py | core-gameplay |
| 4891:062b | FUN_4891_062b | FUN_4891_062b.c | 4/10 | seg_4891.py | core-gameplay |
| 4891:0795 | FUN_4891_0795 | FUN_4891_0795.c | 0/2 | seg_4891.py | core-gameplay |
| 4891:07ee | FUN_4891_07ee | FUN_4891_07ee.c | 0/3 | seg_4891.py | core-gameplay |

### seg 3fbd -- O SubMenu engine  (2 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3fbd:021f | FUN_3fbd_021f | FUN_3fbd_021f.c | 1/0 | seg_3fbd.py | ui |
| 3fbd:027b | FUN_3fbd_027b | FUN_3fbd_027b.c | 0/2 | seg_3fbd.py | ui |

### seg 27a8 -- O control-panel widgets  (17 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 27a8:004f | FUN_27a8_004f | FUN_27a8_004f.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:00bc | FUN_27a8_00bc | FUN_27a8_00bc.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:00f2 | FUN_27a8_00f2 | FUN_27a8_00f2.c | 0/3 | seg_27a8.py | core-gameplay |
| 27a8:013a | FUN_27a8_013a | FUN_27a8_013a.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:0169 | FUN_27a8_0169 | FUN_27a8_0169.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:019f | FUN_27a8_019f | FUN_27a8_019f.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:01c5 | FUN_27a8_01c5 | FUN_27a8_01c5.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:01e9 | FUN_27a8_01e9 | FUN_27a8_01e9.c | 2/1 | seg_27a8.py | core-gameplay |
| 27a8:023e | FUN_27a8_023e | FUN_27a8_023e.c | 0/12 | seg_27a8.py | core-gameplay |
| 27a8:067f | FUN_27a8_067f | FUN_27a8_067f.c | 0/5 | seg_27a8.py | core-gameplay |
| 27a8:076e | FUN_27a8_076e | FUN_27a8_076e.c | 0/1 | seg_27a8.py | core-gameplay |
| 27a8:0930 | FUN_27a8_0930 | FUN_27a8_0930.c | 1/17 | seg_27a8.py | core-gameplay |
| 27a8:0e45 | FUN_27a8_0e45 | FUN_27a8_0e45.c | 2/5 | seg_27a8.py | core-gameplay |
| 27a8:0eb7 | FUN_27a8_0eb7 | FUN_27a8_0eb7.c | 1/8 | seg_27a8.py | core-gameplay |
| 27a8:1131 | FUN_27a8_1131 | FUN_27a8_1131.c | 1/1 | seg_27a8.py | core-gameplay |
| 27a8:11d5 | FUN_27a8_11d5 | FUN_27a8_11d5.c | 2/7 | seg_27a8.py | core-gameplay |
| 27a8:13dd | FUN_27a8_13dd | FUN_27a8_13dd.c | 1/11 | seg_27a8.py | core-gameplay |

### seg 4c2f -- O message boxes  (3 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4c2f:0230 | FUN_4c2f_0230 | FUN_4c2f_0230.c | 1/7 | seg_4c2f.py | ui |
| 4c2f:035b | FUN_4c2f_035b | FUN_4c2f_035b.c | 0/2 | seg_4c2f.py | ui |
| 4c2f:0390 | FUN_4c2f_0390 | FUN_4c2f_0390.c | 0/5 | seg_4c2f.py | ui |

### seg 400b -- O save/restore dialogs  (10 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 400b:008b | FUN_400b_008b | FUN_400b_008b.c | 0/1 | seg_400b.py | ui |
| 400b:00b6 | FUN_400b_00b6 | FUN_400b_00b6.c | 0/3 | seg_400b.py | ui |
| 400b:0119 | FUN_400b_0119 | FUN_400b_0119.c | 0/1 | seg_400b.py | ui |
| 400b:012e | FUN_400b_012e | FUN_400b_012e.c | 2/7 | seg_400b.py | ui |
| 400b:033a | FUN_400b_033a | FUN_400b_033a.c | 4/11 | seg_400b.py | ui |
| 400b:04ab | FUN_400b_04ab | FUN_400b_04ab.c | 0/10 | seg_400b.py | ui |
| 400b:0686 | FUN_400b_0686 | FUN_400b_0686.c | 0/11 | seg_400b.py | ui |
| 400b:0798 | FUN_400b_0798 | FUN_400b_0798.c | 1/4 | seg_400b.py | ui |
| 400b:08ba | FUN_400b_08ba | FUN_400b_08ba.c | 2/0 | seg_400b.py | ui |
| 400b:08ce | FUN_400b_08ce | FUN_400b_08ce.c | 2/0 | seg_400b.py | ui |

### seg 4f19 -- O widget/dialog engine  (61 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4f19:004c | FUN_4f19_004c | FUN_4f19_004c.c | 1/4 | seg_4f19.py | ui |
| 4f19:00e2 | FUN_4f19_00e2 | FUN_4f19_00e2.c | 18/2 | seg_4f19.py | ui |
| 4f19:019c | FUN_4f19_019c | FUN_4f19_019c.c | 16/0 | seg_4f19.py | ui |
| 4f19:024c | FUN_4f19_024c | FUN_4f19_024c.c | 20/1 | seg_4f19.py | ui |
| 4f19:033b | FUN_4f19_033b | FUN_4f19_033b.c | 4/1 | seg_4f19.py | ui |
| 4f19:036f | FUN_4f19_036f | FUN_4f19_036f.c | 1/4 | seg_4f19.py | ui |
| 4f19:039f | FUN_4f19_039f | FUN_4f19_039f.c | 1/2 | seg_4f19.py | ui |
| 4f19:045d | FUN_4f19_045d | FUN_4f19_045d.c | 19/13 | seg_4f19.py | ui |
| 4f19:0ae6 | caseD_6 | FUN_4f19_0ae6.c | 0/10 | seg_4f19.py | ui |
| 4f19:17da | FUN_4f19_17da | FUN_4f19_17da.c | 2/3 | seg_4f19.py | ui |
| 4f19:18c5 | FUN_4f19_18c5 | FUN_4f19_18c5.c | 0/0 | seg_4f19.py | ui |
| 4f19:1951 | FUN_4f19_1951 | FUN_4f19_1951.c | 4/3 | seg_4f19.py | ui |
| 4f19:24a1 | FUN_4f19_24a1 | FUN_4f19_24a1.c | 1/1 | seg_4f19.py | ui |
| 4f19:2535 | FUN_4f19_2535 | FUN_4f19_2535.c | 11/1 | seg_4f19.py | ui |
| 4f19:2577 | FUN_4f19_2577 | FUN_4f19_2577.c | 14/3 | seg_4f19.py | ui |
| 4f19:26c2 | FUN_4f19_26c2 | FUN_4f19_26c2.c | 1/4 | seg_4f19.py | ui |
| 4f19:2862 | FUN_4f19_2862 | FUN_4f19_2862.c | 8/1 | seg_4f19.py | ui |
| 4f19:298b | FUN_4f19_298b | FUN_4f19_298b.c | 2/1 | seg_4f19.py | ui |
| 4f19:2a9b | FUN_4f19_2a9b | FUN_4f19_2a9b.c | 14/4 | seg_4f19.py | ui |
| 4f19:2c62 | FUN_4f19_2c62 | FUN_4f19_2c62.c | 14/1 | seg_4f19.py | ui |
| 4f19:2cd1 | FUN_4f19_2cd1 | FUN_4f19_2cd1.c | 3/8 | seg_4f19.py | ui |
| 4f19:2f39 | FUN_4f19_2f39 | FUN_4f19_2f39.c | 3/4 | seg_4f19.py | ui |
| 4f19:30be | FUN_4f19_30be | FUN_4f19_30be.c | 4/8 | seg_4f19.py | ui |
| 4f19:333b | FUN_4f19_333b | FUN_4f19_333b.c | 1/2 | seg_4f19.py | ui |
| 4f19:348c | FUN_4f19_348c | FUN_4f19_348c.c | 1/1 | seg_4f19.py | ui |
| 4f19:34ff | FUN_4f19_34ff | FUN_4f19_34ff.c | 1/5 | seg_4f19.py | ui |
| 4f19:36db | FUN_4f19_36db | FUN_4f19_36db.c | 13/0 | seg_4f19.py | ui |
| 4f19:3781 | FUN_4f19_3781 | FUN_4f19_3781.c | 3/0 | seg_4f19.py | ui |
| 4f19:37bc | FUN_4f19_37bc | FUN_4f19_37bc.c | 13/1 | seg_4f19.py | ui |
| 4f19:381d | FUN_4f19_381d | FUN_4f19_381d.c | 1/0 | seg_4f19.py | ui |
| 4f19:38a0 | FUN_4f19_38a0 | FUN_4f19_38a0.c | 1/0 | seg_4f19.py | ui |
| 4f19:39b5 | FUN_4f19_39b5 | FUN_4f19_39b5.c | 1/0 | seg_4f19.py | ui |
| 4f19:3a81 | FUN_4f19_3a81 | FUN_4f19_3a81.c | 1/4 | seg_4f19.py | ui |
| 4f19:3d91 | FUN_4f19_3d91 | FUN_4f19_3d91.c | 2/1 | seg_4f19.py | ui |
| 4f19:3dfa | FUN_4f19_3dfa | FUN_4f19_3dfa.c | 3/3 | seg_4f19.py | ui |
| 4f19:3fb1 | FUN_4f19_3fb1 | FUN_4f19_3fb1.c | 1/2 | seg_4f19.py | ui |
| 4f19:3ffd | FUN_4f19_3ffd | FUN_4f19_3ffd.c | 0/5 | seg_4f19.py | ui |
| 4f19:42c9 | FUN_4f19_42c9 | FUN_4f19_42c9.c | 0/1 | seg_4f19.py | ui |
| 4f19:43c2 | FUN_4f19_43c2 | FUN_4f19_43c2.c | 0/10 | seg_4f19.py | ui |
| 4f19:466b | FUN_4f19_466b | FUN_4f19_466b.c | 0/0 | seg_4f19.py | ui |
| 4f19:467d | FUN_4f19_467d | FUN_4f19_467d.c | 1/0 | seg_4f19.py | ui |
| 4f19:4695 | FUN_4f19_4695 | FUN_4f19_4695.c | 1/1 | seg_4f19.py | ui |
| 4f19:46f1 | FUN_4f19_46f1 | FUN_4f19_46f1.c | 3/0 | seg_4f19.py | ui |
| 4f19:4808 | FUN_4f19_4808 | FUN_4f19_4808.c | 7/1 | seg_4f19.py | ui |
| 4f19:490e | FUN_4f19_490e | FUN_4f19_490e.c | 0/1 | seg_4f19.py | ui |
| 4f19:4a2a | FUN_4f19_4a2a | FUN_4f19_4a2a.c | 0/0 | seg_4f19.py | ui |
| 4f19:4a99 | FUN_4f19_4a99 | FUN_4f19_4a99.c | 1/1 | seg_4f19.py | ui |
| 4f19:4bdb | FUN_4f19_4bdb | FUN_4f19_4bdb.c | 1/1 | seg_4f19.py | ui |
| 4f19:4c20 | FUN_4f19_4c20 | FUN_4f19_4c20.c | 0/10 | seg_4f19.py | ui |
| 4f19:4d6a | FUN_4f19_4d6a | FUN_4f19_4d6a.c | 1/0 | seg_4f19.py | ui |
| 4f19:4d75 | FUN_4f19_4d75 | FUN_4f19_4d75.c | 1/2 | seg_4f19.py | ui |
| 4f19:4fcb | FUN_4f19_4fcb | FUN_4f19_4fcb.c | 1/8 | seg_4f19.py | ui |
| 4f19:5260 | FUN_4f19_5260 | FUN_4f19_5260.c | 3/2 | seg_4f19.py | ui |
| 4f19:5524 | FUN_4f19_5524 | FUN_4f19_5524.c | 1/1 | seg_4f19.py | ui |
| 4f19:5824 | FUN_4f19_5824 | FUN_4f19_5824.c | 1/1 | seg_4f19.py | ui |
| 4f19:58e6 | FUN_4f19_58e6 | FUN_4f19_58e6.c | 1/4 | seg_4f19.py | ui |
| 4f19:5c8d | FUN_4f19_5c8d | FUN_4f19_5c8d.c | 0/0 | seg_4f19.py | ui |
| 4f19:5c97 | FUN_4f19_5c97 | FUN_4f19_5c97.c | 6/3 | seg_4f19.py | ui |
| 4f19:5cb7 | caseD_0 | FUN_4f19_5cb7.c | 0/1 | seg_4f19.py | ui |
| 4f19:5cc1 | FUN_4f19_5cc1 | FUN_4f19_5cc1.c | 2/0 | seg_4f19.py | ui |
| 4f19:5cc4 | FUN_4f19_5cc4 | FUN_4f19_5cc4.c | 0/1 | seg_4f19.py | ui |

### seg 246a -- O/V cfg line/heap  (7 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 246a:000b | FUN_246a_000b | FUN_246a_000b.c | 1/4 | seg_246a.py | runtime |
| 246a:0055 | FUN_246a_0055 | FUN_246a_0055.c | 1/2 | seg_246a.py | runtime |
| 246a:009f | FUN_246a_009f | FUN_246a_009f.c | 4/2 | seg_246a.py | runtime |
| 246a:00d4 | FUN_246a_00d4 | FUN_246a_00d4.c | 1/6 | seg_246a.py | runtime |
| 246a:0470 | FUN_246a_0470 | FUN_246a_0470.c | 4/2 | seg_246a.py | runtime |
| 246a:049d | FUN_246a_049d | FUN_246a_049d.c | 1/11 | seg_246a.py | runtime |
| 246a:05b4 | FUN_246a_05b4 | FUN_246a_05b4.c | 0/3 | seg_246a.py | runtime |

### seg 44ed -- P player setup screen  (12 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 44ed:0027 | FUN_44ed_0027 | FUN_44ed_0027.c | 0/1 | seg_44ed.py | ui |
| 44ed:003c | FUN_44ed_003c | FUN_44ed_003c.c | 0/1 | seg_44ed.py | ui |
| 44ed:0051 | FUN_44ed_0051 | FUN_44ed_0051.c | 0/1 | seg_44ed.py | ui |
| 44ed:0066 | FUN_44ed_0066 | FUN_44ed_0066.c | 0/1 | seg_44ed.py | ui |
| 44ed:0090 | FUN_44ed_0090 | FUN_44ed_0090.c | 0/3 | seg_44ed.py | ui |
| 44ed:014c | FUN_44ed_014c | FUN_44ed_014c.c | 0/1 | seg_44ed.py | ui |
| 44ed:0161 | FUN_44ed_0161 | FUN_44ed_0161.c | 0/3 | seg_44ed.py | ui |
| 44ed:018e | FUN_44ed_018e | FUN_44ed_018e.c | 0/1 | seg_44ed.py | ui |
| 44ed:1701 | FUN_44ed_1701 | FUN_44ed_1701.c | 0/1 | seg_44ed.py | ui |
| 44ed:1789 | FUN_44ed_1789 | FUN_44ed_1789.c | 0/3 | seg_44ed.py | ui |
| 44ed:1870 | FUN_44ed_1870 | FUN_44ed_1870.c | 1/24 | seg_44ed.py | ui |
| 44ed:2058 | FUN_44ed_2058 | FUN_44ed_2058.c | 0/1 | seg_44ed.py | ui |

### seg 265a -- Q LFSR fizzlefade  (3 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 265a:0005 | FUN_265a_0005 | FUN_265a_0005.c | 2/1 | seg_265a.py | ui |
| 265a:0027 | FUN_265a_0027 | FUN_265a_0027.c | 2/3 | seg_265a.py | ui |
| 265a:00fb | FUN_265a_00fb | FUN_265a_00fb.c | 1/3 | seg_265a.py | ui |

### seg 2676 -- Q Morton melt  (5 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2676:0003 | FUN_2676_0003 | FUN_2676_0003.c | 1/1 | seg_2676.py | ui |
| 2676:0025 | FUN_2676_0025 | FUN_2676_0025.c | 0/3 | seg_2676.py | ui |
| 2676:0119 | FUN_2676_0119 | FUN_2676_0119.c | 0/1 | seg_2676.py | ui |
| 2676:0143 | FUN_2676_0143 | FUN_2676_0143.c | 0/1 | seg_2676.py | ui |
| 2676:015c | FUN_2676_015c | FUN_2676_015c.c | 0/1 | seg_2676.py | ui |

### seg 2917 -- Q screen wipes+submenu  (9 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2917:000b | FUN_2917_000b | FUN_2917_000b.c | 3/1 | seg_2917.py | ui |
| 2917:019a | FUN_2917_019a | FUN_2917_019a.c | 0/1 | seg_2917.py | ui |
| 2917:0201 | FUN_2917_0201 | FUN_2917_0201.c | 0/2 | seg_2917.py | ui |
| 2917:026b | FUN_2917_026b | FUN_2917_026b.c | 0/3 | seg_2917.py | ui |
| 2917:0319 | FUN_2917_0319 | FUN_2917_0319.c | 0/2 | seg_2917.py | ui |
| 2917:041d | FUN_2917_041d | FUN_2917_041d.c | 0/2 | seg_2917.py | ui |
| 2917:046c | FUN_2917_046c | FUN_2917_046c.c | 0/1 | seg_2917.py | ui |
| 2917:04f1 | FUN_2917_04f1 | FUN_2917_04f1.c | 1/1 | seg_2917.py | ui |
| 2917:054a | FUN_2917_054a | FUN_2917_054a.c | 0/2 | seg_2917.py | ui |

### seg 3581 -- R teleport/sparkle  (5 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3581:000f | FUN_3581_000f | FUN_3581_000f.c | 1/4 | seg_3581.py | core-gameplay |
| 3581:00d4 | FUN_3581_00d4 | FUN_3581_00d4.c | 1/10 | seg_3581.py | core-gameplay |
| 3581:0359 | FUN_3581_0359 | FUN_3581_0359.c | 0/2 | seg_3581.py | core-gameplay |
| 3581:03f1 | FUN_3581_03f1 | FUN_3581_03f1.c | 1/9 | seg_3581.py | core-gameplay |
| 3581:04ec | FUN_3581_04ec | FUN_3581_04ec.c | 1/2 | seg_3581.py | core-gameplay |

### seg 5a21 -- S SVGA detect/save-restore  (21 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5a21:0003 | FUN_5a21_0003 | FUN_5a21_0003.c | 0/38 | seg_5a21.py | runtime |
| 5a21:09ae | FUN_5a21_09ae | FUN_5a21_09ae.c | 1/0 | seg_5a21.py | runtime |
| 5a21:09ca | FUN_5a21_09ca | FUN_5a21_09ca.c | 1/0 | seg_5a21.py | runtime |
| 5a21:09ec | FUN_5a21_09ec | FUN_5a21_09ec.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0a01 | FUN_5a21_0a01 | FUN_5a21_0a01.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0a2a | FUN_5a21_0a2a | FUN_5a21_0a2a.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0a45 | FUN_5a21_0a45 | FUN_5a21_0a45.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0a6e | FUN_5a21_0a6e | FUN_5a21_0a6e.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0a9b | FUN_5a21_0a9b | FUN_5a21_0a9b.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0ab2 | FUN_5a21_0ab2 | FUN_5a21_0ab2.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0aca | FUN_5a21_0aca | FUN_5a21_0aca.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0ace | FUN_5a21_0ace | FUN_5a21_0ace.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0adf | FUN_5a21_0adf | FUN_5a21_0adf.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0af3 | FUN_5a21_0af3 | FUN_5a21_0af3.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b07 | FUN_5a21_0b07 | FUN_5a21_0b07.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b26 | FUN_5a21_0b26 | FUN_5a21_0b26.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b44 | FUN_5a21_0b44 | FUN_5a21_0b44.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b4e | FUN_5a21_0b4e | FUN_5a21_0b4e.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b5d | FUN_5a21_0b5d | FUN_5a21_0b5d.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b74 | FUN_5a21_0b74 | FUN_5a21_0b74.c | 1/0 | seg_5a21.py | runtime |
| 5a21:0b84 | FUN_5a21_0b84 | FUN_5a21_0b84.c | 1/0 | seg_5a21.py | runtime |

### seg 4d6e -- S planar VGA driver  (9 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4d6e:000c | FUN_4d6e_000c | FUN_4d6e_000c.c | 1/0 | seg_4d6e.py | runtime |
| 4d6e:004a | FUN_4d6e_004a | FUN_4d6e_004a.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:007d | FUN_4d6e_007d | FUN_4d6e_007d.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:00ac | FUN_4d6e_00ac | FUN_4d6e_00ac.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:00fb | FUN_4d6e_00fb | FUN_4d6e_00fb.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:013e | FUN_4d6e_013e | FUN_4d6e_013e.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:01a9 | FUN_4d6e_01a9 | FUN_4d6e_01a9.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:0205 | FUN_4d6e_0205 | FUN_4d6e_0205.c | 0/0 | seg_4d6e.py | runtime |
| 4d6e:0271 | FUN_4d6e_0271 | FUN_4d6e_0271.c | 0/0 | seg_4d6e.py | runtime |

### seg 4ea1 -- S video mode init+prims  (7 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4ea1:0003 | FUN_4ea1_0003 | FUN_4ea1_0003.c | 1/2 | seg_4ea1.py | runtime |
| 4ea1:0198 | FUN_4ea1_0198 | FUN_4ea1_0198.c | 3/0 | seg_4ea1.py | runtime |
| 4ea1:01b3 | FUN_4ea1_01b3 | FUN_4ea1_01b3.c | 2/0 | seg_4ea1.py | runtime |
| 4ea1:028f | FUN_4ea1_028f | FUN_4ea1_028f.c | 54/0 | seg_4ea1.py | runtime |
| 4ea1:029a | FUN_4ea1_029a | FUN_4ea1_029a.c | 0/0 | seg_4ea1.py | runtime |
| 4ea1:02ba | FUN_4ea1_02ba | FUN_4ea1_02ba.c | 0/0 | seg_4ea1.py | runtime |
| 4ea1:02da | FUN_4ea1_02da | FUN_4ea1_02da.c | 0/0 | seg_4ea1.py | runtime |

### seg 4e7e -- T gfx wrappers  (6 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4e7e:00c7 | FUN_4e7e_00c7 | FUN_4e7e_00c7.c | 0/3 | seg_4e7e.py | ui |
| 4e7e:00f2 | FUN_4e7e_00f2 | FUN_4e7e_00f2.c | 0/3 | seg_4e7e.py | ui |
| 4e7e:011d | FUN_4e7e_011d | FUN_4e7e_011d.c | 0/2 | seg_4e7e.py | ui |
| 4e7e:0168 | FUN_4e7e_0168 | FUN_4e7e_0168.c | 0/2 | seg_4e7e.py | ui |
| 4e7e:01dc | FUN_4e7e_01dc | FUN_4e7e_01dc.c | 0/2 | seg_4e7e.py | ui |
| 4e7e:0217 | FUN_4e7e_0217 | FUN_4e7e_0217.c | 0/2 | seg_4e7e.py | ui |

### seg 4f15 -- T label strdup  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4f15:000e | FUN_4f15_000e | FUN_4f15_000e.c | 11/3 | seg_4f15.py | runtime |

### seg 4e60 -- T mono console  (4 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4e60:000d | FUN_4e60_000d | FUN_4e60_000d.c | 14/6 | seg_4e60.py | runtime |
| 4e60:00b6 | FUN_4e60_00b6 | FUN_4e60_00b6.c | 1/1 | seg_4e60.py | runtime |
| 4e60:0114 | FUN_4e60_0114 | FUN_4e60_0114.c | 1/0 | seg_4e60.py | runtime |
| 4e60:0181 | FUN_4e60_0181 | FUN_4e60_0181.c | 1/0 | seg_4e60.py | runtime |

### seg 4e50 -- T number formatter  (3 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4e50:000c | FUN_4e50_000c | FUN_4e50_000c.c | 2/3 | seg_4e50.py | runtime |
| 4e50:00a7 | FUN_4e50_00a7 | FUN_4e50_00a7.c | 1/1 | seg_4e50.py | runtime |
| 4e50:00f0 | FUN_4e50_00f0 | FUN_4e50_00f0.c | 6/1 | seg_4e50.py | runtime |

### seg 4ed0 -- T sprite save-under  (6 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4ed0:000d | FUN_4ed0_000d | FUN_4ed0_000d.c | 6/11 | seg_4ed0.py | ui |
| 4ed0:01f4 | FUN_4ed0_01f4 | FUN_4ed0_01f4.c | 6/9 | seg_4ed0.py | ui |
| 4ed0:0330 | FUN_4ed0_0330 | FUN_4ed0_0330.c | 0/0 | seg_4ed0.py | ui |
| 4ed0:038e | FUN_4ed0_038e | FUN_4ed0_038e.c | 0/0 | seg_4ed0.py | ui |
| 4ed0:03ef | FUN_4ed0_03ef | FUN_4ed0_03ef.c | 0/2 | seg_4ed0.py | ui |
| 4ed0:0454 | FUN_4ed0_0454 | FUN_4ed0_0454.c | 0/1 | seg_4ed0.py | ui |

### seg 5834 -- U joystick X  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5834:0007 | FUN_5834_0007 | FUN_5834_0007.c | 4/0 | seg_5834.py | runtime |

### seg 5838 -- U joystick Y  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5838:000e | FUN_5838_000e | FUN_5838_000e.c | 4/0 | seg_5838.py | runtime |

### seg 565f -- U joystick buttons  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 565f:0001 | FUN_565f_0001 | FUN_565f_0001.c | 1/0 | seg_565f.py | runtime |

### seg 583d -- U joystick detect  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 583d:0005 | FUN_583d_0005 | FUN_583d_0005.c | 1/2 | seg_583d.py | runtime |

### seg 31e6 -- U keyboard INT9  (13 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 31e6:0006 | FUN_31e6_0006 | FUN_31e6_0006.c | 1/1 | seg_31e6.py | runtime |
| 31e6:0039 | FUN_31e6_0039 | FUN_31e6_0039.c | 5/2 | seg_31e6.py | runtime |
| 31e6:0096 | FUN_31e6_0096 | FUN_31e6_0096.c | 1/1 | seg_31e6.py | runtime |
| 31e6:00da | FUN_31e6_00da | FUN_31e6_00da.c | 2/1 | seg_31e6.py | runtime |
| 31e6:0220 | FUN_31e6_0220 | FUN_31e6_0220.c | 17/5 | seg_31e6.py | runtime |
| 31e6:02d1 | FUN_31e6_02d1 | FUN_31e6_02d1.c | 1/5 | seg_31e6.py | runtime |
| 31e6:03ab | FUN_31e6_03ab | FUN_31e6_03ab.c | 0/3 | seg_31e6.py | runtime |
| 31e6:03f3 | FUN_31e6_03f3 | FUN_31e6_03f3.c | 1/4 | seg_31e6.py | runtime |
| 31e6:0451 | FUN_31e6_0451 | FUN_31e6_0451.c | 1/2 | seg_31e6.py | runtime |
| 31e6:0498 | FUN_31e6_0498 | FUN_31e6_0498.c | 1/2 | seg_31e6.py | runtime |
| 31e6:04bb | FUN_31e6_04bb | FUN_31e6_04bb.c | 1/1 | seg_31e6.py | runtime |
| 31e6:04e8 | FUN_31e6_04e8 | FUN_31e6_04e8.c | 1/1 | seg_31e6.py | runtime |
| 31e6:0525 | FUN_31e6_0525 | FUN_31e6_0525.c | 1/1 | seg_31e6.py | runtime |

### seg 565a -- U keymap  (2 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 565a:0003 | FUN_565a_0003 | FUN_565a_0003.c | 3/0 | seg_565a.py | runtime |
| 565a:0013 | FUN_565a_0013 | FUN_565a_0013.c | 3/1 | seg_565a.py | runtime |

### seg 54e7 -- U mouse/pointer  (19 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 54e7:0009 | FUN_54e7_0009 | FUN_54e7_0009.c | 1/0 | seg_54e7.py | runtime |
| 54e7:0097 | FUN_54e7_0097 | FUN_54e7_0097.c | 0/1 | seg_54e7.py | runtime |
| 54e7:00bf | FUN_54e7_00bf | FUN_54e7_00bf.c | 1/1 | seg_54e7.py | runtime |
| 54e7:0117 | FUN_54e7_0117 | FUN_54e7_0117.c | 2/0 | seg_54e7.py | runtime |
| 54e7:0133 | FUN_54e7_0133 | FUN_54e7_0133.c | 1/0 | seg_54e7.py | runtime |
| 54e7:0147 | FUN_54e7_0147 | FUN_54e7_0147.c | 20/0 | seg_54e7.py | runtime |
| 54e7:01c5 | FUN_54e7_01c5 | FUN_54e7_01c5.c | 18/0 | seg_54e7.py | runtime |
| 54e7:0213 | FUN_54e7_0213 | FUN_54e7_0213.c | 6/5 | seg_54e7.py | runtime |
| 54e7:03f9 | FUN_54e7_03f9 | FUN_54e7_03f9.c | 2/5 | seg_54e7.py | runtime |
| 54e7:0533 | FUN_54e7_0533 | FUN_54e7_0533.c | 13/2 | seg_54e7.py | runtime |
| 54e7:0575 | FUN_54e7_0575 | FUN_54e7_0575.c | 1/2 | seg_54e7.py | runtime |
| 54e7:05e5 | FUN_54e7_05e5 | FUN_54e7_05e5.c | 1/1 | seg_54e7.py | runtime |
| 54e7:061c | FUN_54e7_061c | FUN_54e7_061c.c | 1/1 | seg_54e7.py | runtime |
| 54e7:063e | FUN_54e7_063e | FUN_54e7_063e.c | 1/1 | seg_54e7.py | runtime |
| 54e7:066b | FUN_54e7_066b | FUN_54e7_066b.c | 2/1 | seg_54e7.py | runtime |
| 54e7:069c | FUN_54e7_069c | FUN_54e7_069c.c | 1/1 | seg_54e7.py | runtime |
| 54e7:06c0 | FUN_54e7_06c0 | FUN_54e7_06c0.c | 1/2 | seg_54e7.py | runtime |
| 54e7:074d | FUN_54e7_074d | FUN_54e7_074d.c | 1/4 | seg_54e7.py | runtime |
| 54e7:0798 | FUN_54e7_0798 | FUN_54e7_0798.c | 0/0 | seg_54e7.py | runtime |

### seg 3c44 -- V .MTN load/wind  (5 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3c44:056a | FUN_3c44_056a | FUN_3c44_056a.c | 1/5 | seg_3c44.py | core-gameplay |
| 3c44:05d6 | FUN_3c44_05d6 | FUN_3c44_05d6.c | 2/4 | seg_3c44.py | core-gameplay |
| 3c44:061e | FUN_3c44_061e | FUN_3c44_061e.c | 2/3 | seg_3c44.py | core-gameplay |
| 3c44:0676 | FUN_3c44_0676 | FUN_3c44_0676.c | 2/11 | seg_3c44.py | core-gameplay |
| 3c44:07ec | FUN_3c44_07ec | FUN_3c44_07ec.c | 1/2 | seg_3c44.py | core-gameplay |

### seg 3bf9 -- V RNG  (8 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 3bf9:0004 | FUN_3bf9_0004 | FUN_3bf9_0004.c | 1/3 | seg_3bf9.py | core-gameplay |
| 3bf9:0099 | FUN_3bf9_0099 | FUN_3bf9_0099.c | 1/1 | seg_3bf9.py | core-gameplay |
| 3bf9:00f7 | FUN_3bf9_00f7 | FUN_3bf9_00f7.c | 5/1 | seg_3bf9.py | core-gameplay |
| 3bf9:0165 | FUN_3bf9_0165 | FUN_3bf9_0165.c | 0/2 | seg_3bf9.py | core-gameplay |
| 3bf9:01d5 | FUN_3bf9_01d5 | FUN_3bf9_01d5.c | 0/1 | seg_3bf9.py | core-gameplay |
| 3bf9:0275 | FUN_3bf9_0275 | FUN_3bf9_0275.c | 1/5 | seg_3bf9.py | core-gameplay |
| 3bf9:03f4 | FUN_3bf9_03f4 | FUN_3bf9_03f4.c | 3/2 | seg_3bf9.py | core-gameplay |
| 3bf9:048b | FUN_3bf9_048b | FUN_3bf9_048b.c | 59/2 | seg_3bf9.py | core-gameplay |

### seg 1aa8 -- V bignum formatter  (3 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 1aa8:003b | FUN_1aa8_003b | FUN_1aa8_003b.c | 4/13 | seg_1aa8.py | runtime |
| 1aa8:039d | FUN_1aa8_039d | FUN_1aa8_039d.c | 2/2 | seg_1aa8.py | runtime |
| 1aa8:0413 | FUN_1aa8_0413 | FUN_1aa8_0413.c | 2/7 | seg_1aa8.py | runtime |

### seg 2d0b -- V cfg open/debug  (8 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 2d0b:0009 | FUN_2d0b_0009 | FUN_2d0b_0009.c | 2/3 | seg_2d0b.py | runtime |
| 2d0b:0043 | FUN_2d0b_0043 | FUN_2d0b_0043.c | 1/2 | seg_2d0b.py | runtime |
| 2d0b:005f | FUN_2d0b_005f | FUN_2d0b_005f.c | 1/3 | seg_2d0b.py | runtime |
| 2d0b:00da | FUN_2d0b_00da | FUN_2d0b_00da.c | 14/3 | seg_2d0b.py | runtime |
| 2d0b:0108 | FUN_2d0b_0108 | FUN_2d0b_0108.c | 3/3 | seg_2d0b.py | runtime |
| 2d0b:0148 | FUN_2d0b_0148 | FUN_2d0b_0148.c | 0/5 | seg_2d0b.py | runtime |
| 2d0b:0284 | FUN_2d0b_0284 | FUN_2d0b_0284.c | 1/6 | seg_2d0b.py | runtime |
| 2d0b:03c2 | FUN_2d0b_03c2 | FUN_2d0b_03c2.c | 2/6 | seg_2d0b.py | runtime |

### seg 22a5 -- V cfg parser/writer  (2 fns, default priority: core-gameplay)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 22a5:0005 | FUN_22a5_0005 | FUN_22a5_0005.c | 1/10 | seg_22a5.py | core-gameplay |
| 22a5:141a | FUN_22a5_141a | FUN_22a5_141a.c | 1/12 | seg_22a5.py | core-gameplay |

### seg 1af7 -- V signed bignum money  (19 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 1af7:0000 | FUN_1af7_0000 | FUN_1af7_0000.c | 6/3 | seg_1af7.py | runtime |
| 1af7:0089 | FUN_1af7_0089 | FUN_1af7_0089.c | 15/2 | seg_1af7.py | runtime |
| 1af7:00e3 | FUN_1af7_00e3 | FUN_1af7_00e3.c | 39/2 | seg_1af7.py | runtime |
| 1af7:0153 | FUN_1af7_0153 | FUN_1af7_0153.c | 13/2 | seg_1af7.py | runtime |
| 1af7:01bc | FUN_1af7_01bc | FUN_1af7_01bc.c | 18/4 | seg_1af7.py | runtime |
| 1af7:02c4 | FUN_1af7_02c4 | FUN_1af7_02c4.c | 5/5 | seg_1af7.py | runtime |
| 1af7:0652 | FUN_1af7_0652 | FUN_1af7_0652.c | 3/7 | seg_1af7.py | runtime |
| 1af7:0705 | FUN_1af7_0705 | FUN_1af7_0705.c | 7/5 | seg_1af7.py | runtime |
| 1af7:08f4 | FUN_1af7_08f4 | FUN_1af7_08f4.c | 4/6 | seg_1af7.py | runtime |
| 1af7:0b3a | FUN_1af7_0b3a | FUN_1af7_0b3a.c | 2/9 | seg_1af7.py | runtime |
| 1af7:1008 | FUN_1af7_1008 | FUN_1af7_1008.c | 4/6 | seg_1af7.py | runtime |
| 1af7:13cc | FUN_1af7_13cc | FUN_1af7_13cc.c | 3/11 | seg_1af7.py | runtime |
| 1af7:16ed | FUN_1af7_16ed | FUN_1af7_16ed.c | 3/1 | seg_1af7.py | runtime |
| 1af7:1874 | FUN_1af7_1874 | FUN_1af7_1874.c | 1/15 | seg_1af7.py | runtime |
| 1af7:2526 | FUN_1af7_2526 | FUN_1af7_2526.c | 4/6 | seg_1af7.py | runtime |
| 1af7:25c9 | FUN_1af7_25c9 | FUN_1af7_25c9.c | 9/2 | seg_1af7.py | runtime |
| 1af7:26d0 | FUN_1af7_26d0 | FUN_1af7_26d0.c | 4/2 | seg_1af7.py | runtime |
| 1af7:27d8 | FUN_1af7_27d8 | FUN_1af7_27d8.c | 3/1 | seg_1af7.py | runtime |
| 1af7:2827 | FUN_1af7_2827 | FUN_1af7_2827.c | 0/1 | seg_1af7.py | runtime |

### seg 4b59 -- W INT8 timer  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4b59:0063 | FUN_4b59_0063 | FUN_4b59_0063.c | 2/5 | seg_4b59.py | runtime |

### seg 5571 -- W sound PIT+glyph table  (7 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5571:0007 | FUN_5571_0007 | FUN_5571_0007.c | 37/3 | seg_5571.py | runtime |
| 5571:0033 | FUN_5571_0033 | FUN_5571_0033.c | 0/0 | seg_5571.py | runtime |
| 5571:0067 | FUN_5571_0067 | FUN_5571_0067.c | 0/1 | seg_5571.py | runtime |
| 5571:00c8 | FUN_5571_00c8 | FUN_5571_00c8.c | 0/0 | seg_5571.py | runtime |
| 5571:0111 | FUN_5571_0111 | FUN_5571_0111.c | 1/1 | seg_5571.py | runtime |
| 5571:0168 | FUN_5571_0168 | FUN_5571_0168.c | 20/0 | seg_5571.py | runtime |
| 5571:0180 | FUN_5571_0180 | FUN_5571_0180.c | 5/0 | seg_5571.py | runtime |

### seg 5589 -- X text/font dotext  (9 fns, default priority: ui)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5589:0679 | FUN_5589_0679 | FUN_5589_0679.c | 1/0 | seg_5589.py | ui |
| 5589:0684 | FUN_5589_0684 | FUN_5589_0684.c | 43/5 | seg_5589.py | ui |
| 5589:085c | FUN_5589_085c | FUN_5589_085c.c | 1/0 | seg_5589.py | ui |
| 5589:08a1 | FUN_5589_08a1 | FUN_5589_08a1.c | 1/1 | seg_5589.py | ui |
| 5589:0a1f | FUN_5589_0a1f | FUN_5589_0a1f.c | 0/1 | seg_5589.py | ui |
| 5589:0a51 | FUN_5589_0a51 | FUN_5589_0a51.c | 1/2 | seg_5589.py | ui |
| 5589:0b87 | FUN_5589_0b87 | FUN_5589_0b87.c | 35/1 | seg_5589.py | ui |
| 5589:0bd4 | FUN_5589_0bd4 | FUN_5589_0bd4.c | 1/1 | seg_5589.py | ui |
| 5589:0c6d | FUN_5589_0c6d | FUN_5589_0c6d.c | 3/2 | seg_5589.py | ui |

### seg 556b -- Y BGI driver  (2 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 556b:0005 | FUN_556b_0005 | FUN_556b_0005.c | 31/1 | seg_556b.py | runtime |
| 556b:003f | FUN_556b_003f | FUN_556b_003f.c | 1/1 | seg_556b.py | runtime |

### seg 5660 -- Y BGI driver  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5660:0007 | FUN_5660_0007 | FUN_5660_0007.c | 2/0 | seg_5660.py | runtime |

### seg 57ad -- Y BGI driver  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 57ad:000b | FUN_57ad_000b | FUN_57ad_000b.c | 1/0 | seg_57ad.py | runtime |

### seg 58d8 -- Y BGI driver  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 58d8:000d | FUN_58d8_000d | FUN_58d8_000d.c | 1/0 | seg_58d8.py | runtime |

### seg 58fb -- Y BGI driver  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 58fb:0001 | FUN_58fb_0001 | FUN_58fb_0001.c | 1/0 | seg_58fb.py | runtime |

### seg 596d -- Y BGI driver  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 596d:0006 | FUN_596d_0006 | FUN_596d_0006.c | 1/0 | seg_596d.py | runtime |

### seg 59bb -- Y BGI driver  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 59bb:0009 | FUN_59bb_0009 | FUN_59bb_0009.c | 4/0 | seg_59bb.py | runtime |

### seg 5ba0 -- Y BGI/licensing stub  (1 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5ba0:04e0 | FUN_5ba0_04e0 | FUN_5ba0_04e0.c | 0/0 | seg_5ba0.py | runtime |

### seg 1000 -- Y Borland C RTL  (313 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 1000:0000 | entry | FUN_1000_0000.c | 0/1 | seg_1000.py | runtime |
| 1000:007a | FUN_1000_007a | FUN_1000_007a.c | 1/5 | seg_1000.py | runtime |
| 1000:0146 | FUN_1000_0146 | FUN_1000_0146.c | 1/1 | seg_1000.py | runtime |
| 1000:0159 | FUN_1000_0159 | FUN_1000_0159.c | 1/0 | seg_1000.py | runtime |
| 1000:015a | FUN_1000_015a | FUN_1000_015a.c | 1/2 | seg_1000.py | runtime |
| 1000:0178 | FUN_1000_0178 | FUN_1000_0178.c | 1/0 | seg_1000.py | runtime |
| 1000:01bb | FUN_1000_01bb | FUN_1000_01bb.c | 1/0 | seg_1000.py | runtime |
| 1000:01e8 | FUN_1000_01e8 | FUN_1000_01e8.c | 1/0 | seg_1000.py | runtime |
| 1000:022c | FUN_1000_022c | FUN_1000_022c.c | 1/0 | seg_1000.py | runtime |
| 1000:033a | FUN_1000_033a | FUN_1000_033a.c | 1/0 | seg_1000.py | runtime |
| 1000:04d8 | FUN_1000_04d8 | FUN_1000_04d8.c | 1/0 | seg_1000.py | runtime |
| 1000:04dc | FUN_1000_04dc | FUN_1000_04dc.c | 1/0 | seg_1000.py | runtime |
| 1000:04e9 | FUN_1000_04e9 | FUN_1000_04e9.c | 1/1 | seg_1000.py | runtime |
| 1000:0500 | FUN_1000_0500 | FUN_1000_0500.c | 1/0 | seg_1000.py | runtime |
| 1000:050f | FUN_1000_050f | FUN_1000_050f.c | 2/0 | seg_1000.py | runtime |
| 1000:05cd | FUN_1000_05cd | FUN_1000_05cd.c | 1/0 | seg_1000.py | runtime |
| 1000:05ef | FUN_1000_05ef | FUN_1000_05ef.c | 0/2 | seg_1000.py | runtime |
| 1000:0798 | FUN_1000_0798 | FUN_1000_0798.c | 0/0 | seg_1000.py | runtime |
| 1000:079d | FUN_1000_079d | FUN_1000_079d.c | 0/1 | seg_1000.py | runtime |
| 1000:0ab3 | FUN_1000_0ab3 | FUN_1000_0ab3.c | 0/0 | seg_1000.py | runtime |
| 1000:0abb | FUN_1000_0abb | FUN_1000_0abb.c | 0/1 | seg_1000.py | runtime |
| 1000:0b38 | FUN_1000_0b38 | FUN_1000_0b38.c | 0/0 | seg_1000.py | runtime |
| 1000:0b3d | FUN_1000_0b3d | FUN_1000_0b3d.c | 0/0 | seg_1000.py | runtime |
| 1000:0b64 | FUN_1000_0b64 | FUN_1000_0b64.c | 0/0 | seg_1000.py | runtime |
| 1000:0b6f | FUN_1000_0b6f | FUN_1000_0b6f.c | 1/1 | seg_1000.py | runtime |
| 1000:0bdb | FUN_1000_0bdb | FUN_1000_0bdb.c | 1/2 | seg_1000.py | runtime |
| 1000:0c0f | FUN_1000_0c0f | FUN_1000_0c0f.c | 1/0 | seg_1000.py | runtime |
| 1000:0e23 | FUN_1000_0e23 | FUN_1000_0e23.c | 0/2 | seg_1000.py | runtime |
| 1000:0eca | FUN_1000_0eca | FUN_1000_0eca.c | 1/0 | seg_1000.py | runtime |
| 1000:0f93 | FUN_1000_0f93 | FUN_1000_0f93.c | 1/1 | seg_1000.py | runtime |
| 1000:0f9e | FUN_1000_0f9e | FUN_1000_0f9e.c | 1/0 | seg_1000.py | runtime |
| 1000:0fc8 | FUN_1000_0fc8 | FUN_1000_0fc8.c | 12/1 | seg_1000.py | runtime |
| 1000:100a | FUN_1000_100a | FUN_1000_100a.c | 0/1 | seg_1000.py | runtime |
| 1000:1077 | FUN_1000_1077 | FUN_1000_1077.c | 2/1 | seg_1000.py | runtime |
| 1000:1204 | FUN_1000_1204 | FUN_1000_1204.c | 13/1 | seg_1000.py | runtime |
| 1000:1254 | FUN_1000_1254 | FUN_1000_1254.c | 1/1 | seg_1000.py | runtime |
| 1000:12a7 | FUN_1000_12a7 | FUN_1000_12a7.c | 1/1 | seg_1000.py | runtime |
| 1000:1323 | FUN_1000_1323 | FUN_1000_1323.c | 8/2 | seg_1000.py | runtime |
| 1000:13d1 | FUN_1000_13d1 | FUN_1000_13d1.c | 11/1 | seg_1000.py | runtime |
| 1000:1421 | FUN_1000_1421 | FUN_1000_1421.c | 3/1 | seg_1000.py | runtime |
| 1000:14df | FUN_1000_14df | FUN_1000_14df.c | 65/0 | seg_1000.py | runtime |
| 1000:150b | FUN_1000_150b | FUN_1000_150b.c | 3/2 | seg_1000.py | runtime |
| 1000:1526 | FUN_1000_1526 | FUN_1000_1526.c | 1/2 | seg_1000.py | runtime |
| 1000:1563 | FUN_1000_1563 | FUN_1000_1563.c | 7/2 | seg_1000.py | runtime |
| 1000:1577 | FUN_1000_1577 | FUN_1000_1577.c | 2/0 | seg_1000.py | runtime |
| 1000:15b6 | FUN_1000_15b6 | FUN_1000_15b6.c | 1/0 | seg_1000.py | runtime |
| 1000:160f | FUN_1000_160f | FUN_1000_160f.c | 1/1 | seg_1000.py | runtime |
| 1000:1639 | FUN_1000_1639 | FUN_1000_1639.c | 24/1 | seg_1000.py | runtime |
| 1000:164f | FUN_1000_164f | FUN_1000_164f.c | 27/1 | seg_1000.py | runtime |
| 1000:1665 | FUN_1000_1665 | FUN_1000_1665.c | 1/1 | seg_1000.py | runtime |
| 1000:1689 | FUN_1000_1689 | FUN_1000_1689.c | 0/1 | seg_1000.py | runtime |
| 1000:16aa | FUN_1000_16aa | FUN_1000_16aa.c | 1/0 | seg_1000.py | runtime |
| 1000:16bd | FUN_1000_16bd | FUN_1000_16bd.c | 1/0 | seg_1000.py | runtime |
| 1000:16d2 | FUN_1000_16d2 | FUN_1000_16d2.c | 2/2 | seg_1000.py | runtime |
| 1000:16fc | FUN_1000_16fc | FUN_1000_16fc.c | 1/0 | seg_1000.py | runtime |
| 1000:1701 | FUN_1000_1701 | FUN_1000_1701.c | 2/5 | seg_1000.py | runtime |
| 1000:175b | FUN_1000_175b | FUN_1000_175b.c | 6/1 | seg_1000.py | runtime |
| 1000:176e | FUN_1000_176e | FUN_1000_176e.c | 4/1 | seg_1000.py | runtime |
| 1000:17a6 | FUN_1000_17a6 | FUN_1000_17a6.c | 19/0 | seg_1000.py | runtime |
| 1000:17bd | FUN_1000_17bd | FUN_1000_17bd.c | 1/0 | seg_1000.py | runtime |
| 1000:17d4 | FUN_1000_17d4 | FUN_1000_17d4.c | 1/0 | seg_1000.py | runtime |
| 1000:17eb | FUN_1000_17eb | FUN_1000_17eb.c | 2/0 | seg_1000.py | runtime |
| 1000:17fe | FUN_1000_17fe | FUN_1000_17fe.c | 4/0 | seg_1000.py | runtime |
| 1000:1813 | FUN_1000_1813 | FUN_1000_1813.c | 1/0 | seg_1000.py | runtime |
| 1000:1816 | FUN_1000_1816 | FUN_1000_1816.c | 9/0 | seg_1000.py | runtime |
| 1000:181a | FUN_1000_181a | FUN_1000_181a.c | 1/0 | seg_1000.py | runtime |
| 1000:181d | FUN_1000_181d | FUN_1000_181d.c | 3/0 | seg_1000.py | runtime |
| 1000:1822 | FUN_1000_1822 | FUN_1000_1822.c | 1/0 | seg_1000.py | runtime |
| 1000:182d | FUN_1000_182d | FUN_1000_182d.c | 1/0 | seg_1000.py | runtime |
| 1000:18c1 | FUN_1000_18c1 | FUN_1000_18c1.c | 1/0 | seg_1000.py | runtime |
| 1000:18c4 | FUN_1000_18c4 | FUN_1000_18c4.c | 2/0 | seg_1000.py | runtime |
| 1000:18e5 | FUN_1000_18e5 | FUN_1000_18e5.c | 1/0 | seg_1000.py | runtime |
| 1000:1905 | FUN_1000_1905 | FUN_1000_1905.c | 2/0 | seg_1000.py | runtime |
| 1000:1923 | FUN_1000_1923 | FUN_1000_1923.c | 3/0 | seg_1000.py | runtime |
| 1000:1983 | FUN_1000_1983 | FUN_1000_1983.c | 20/0 | seg_1000.py | runtime |
| 1000:19c1 | FUN_1000_19c1 | FUN_1000_19c1.c | 2/1 | seg_1000.py | runtime |
| 1000:19d5 | FUN_1000_19d5 | FUN_1000_19d5.c | 1/0 | seg_1000.py | runtime |
| 1000:19ea | FUN_1000_19ea | FUN_1000_19ea.c | 1/0 | seg_1000.py | runtime |
| 1000:1a16 | FUN_1000_1a16 | FUN_1000_1a16.c | 2/0 | seg_1000.py | runtime |
| 1000:1a98 | FUN_1000_1a98 | FUN_1000_1a98.c | 1/1 | seg_1000.py | runtime |
| 1000:1abc | FUN_1000_1abc | FUN_1000_1abc.c | 6/1 | seg_1000.py | runtime |
| 1000:1ae9 | FUN_1000_1ae9 | FUN_1000_1ae9.c | 2/3 | seg_1000.py | runtime |
| 1000:1b4a | FUN_1000_1b4a | FUN_1000_1b4a.c | 2/2 | seg_1000.py | runtime |
| 1000:1bc1 | FUN_1000_1bc1 | FUN_1000_1bc1.c | 2/4 | seg_1000.py | runtime |
| 1000:1c2c | FUN_1000_1c2c | FUN_1000_1c2c.c | 9/0 | seg_1000.py | runtime |
| 1000:1c5a | FUN_1000_1c5a | FUN_1000_1c5a.c | 32/2 | seg_1000.py | runtime |
| 1000:1cab | FUN_1000_1cab | FUN_1000_1cab.c | 0/2 | seg_1000.py | runtime |
| 1000:1e97 | FUN_1000_1e97 | FUN_1000_1e97.c | 34/1 | seg_1000.py | runtime |
| 1000:1ea9 | FUN_1000_1ea9 | FUN_1000_1ea9.c | 1/2 | seg_1000.py | runtime |
| 1000:1efe | FUN_1000_1efe | FUN_1000_1efe.c | 0/1 | seg_1000.py | runtime |
| 1000:1f14 | FUN_1000_1f14 | FUN_1000_1f14.c | 8/0 | seg_1000.py | runtime |
| 1000:1f2b | FUN_1000_1f2b | FUN_1000_1f2b.c | 3/0 | seg_1000.py | runtime |
| 1000:1f90 | FUN_1000_1f90 | FUN_1000_1f90.c | 1/0 | seg_1000.py | runtime |
| 1000:1fa5 | FUN_1000_1fa5 | FUN_1000_1fa5.c | 3/1 | seg_1000.py | runtime |
| 1000:1fce | FUN_1000_1fce | FUN_1000_1fce.c | 3/1 | seg_1000.py | runtime |
| 1000:2000 | FUN_1000_2000 | FUN_1000_2000.c | 1/1 | seg_1000.py | runtime |
| 1000:201c | FUN_1000_201c | FUN_1000_201c.c | 1/0 | seg_1000.py | runtime |
| 1000:203e | FUN_1000_203e | FUN_1000_203e.c | 1/0 | seg_1000.py | runtime |
| 1000:2055 | FUN_1000_2055 | FUN_1000_2055.c | 1/0 | seg_1000.py | runtime |
| 1000:2110 | FUN_1000_2110 | FUN_1000_2110.c | 0/3 | seg_1000.py | runtime |
| 1000:2150 | FUN_1000_2150 | FUN_1000_2150.c | 3/3 | seg_1000.py | runtime |
| 1000:21b2 | FUN_1000_21b2 | FUN_1000_21b2.c | 3/0 | seg_1000.py | runtime |
| 1000:21e2 | FUN_1000_21e2 | FUN_1000_21e2.c | 1/0 | seg_1000.py | runtime |
| 1000:2212 | FUN_1000_2212 | FUN_1000_2212.c | 7/1 | seg_1000.py | runtime |
| 1000:222e | FUN_1000_222e | FUN_1000_222e.c | 1/3 | seg_1000.py | runtime |
| 1000:2782 | FUN_1000_2782 | FUN_1000_2782.c | 1/1 | seg_1000.py | runtime |
| 1000:2789 | FUN_1000_2789 | FUN_1000_2789.c | 1/1 | seg_1000.py | runtime |
| 1000:2792 | FUN_1000_2792 | FUN_1000_2792.c | 1/0 | seg_1000.py | runtime |
| 1000:279a | FUN_1000_279a | FUN_1000_279a.c | 4/1 | seg_1000.py | runtime |
| 1000:27b4 | FUN_1000_27b4 | FUN_1000_27b4.c | 1/0 | seg_1000.py | runtime |
| 1000:27c1 | FUN_1000_27c1 | FUN_1000_27c1.c | 1/0 | seg_1000.py | runtime |
| 1000:27ca | FUN_1000_27ca | FUN_1000_27ca.c | 1/0 | seg_1000.py | runtime |
| 1000:27fe | FUN_1000_27fe | FUN_1000_27fe.c | 1/6 | seg_1000.py | runtime |
| 1000:2c5d | FUN_1000_2c5d | FUN_1000_2c5d.c | 4/0 | seg_1000.py | runtime |
| 1000:2c81 | FUN_1000_2c81 | FUN_1000_2c81.c | 2/0 | seg_1000.py | runtime |
| 1000:2cfb | FUN_1000_2cfb | FUN_1000_2cfb.c | 0/1 | seg_1000.py | runtime |
| 1000:2d25 | FUN_1000_2d25 | FUN_1000_2d25.c | 41/0 | seg_1000.py | runtime |
| 1000:2d82 | FUN_1000_2d82 | FUN_1000_2d82.c | 24/0 | seg_1000.py | runtime |
| 1000:2d88 | FUN_1000_2d88 | FUN_1000_2d88.c | 2/0 | seg_1000.py | runtime |
| 1000:2d8e | FUN_1000_2d8e | FUN_1000_2d8e.c | 20/2 | seg_1000.py | runtime |
| 1000:2dfd | FUN_1000_2dfd | FUN_1000_2dfd.c | 18/1 | seg_1000.py | runtime |
| 1000:2e1b | FUN_1000_2e1b | FUN_1000_2e1b.c | 0/0 | seg_1000.py | runtime |
| 1000:2e87 | FUN_1000_2e87 | FUN_1000_2e87.c | 2/4 | seg_1000.py | runtime |
| 1000:2f0f | FUN_1000_2f0f | FUN_1000_2f0f.c | 0/0 | seg_1000.py | runtime |
| 1000:2f51 | FUN_1000_2f51 | FUN_1000_2f51.c | 0/1 | seg_1000.py | runtime |
| 1000:2fa0 | FUN_1000_2fa0 | FUN_1000_2fa0.c | 0/0 | seg_1000.py | runtime |
| 1000:2ff4 | FUN_1000_2ff4 | FUN_1000_2ff4.c | 0/0 | seg_1000.py | runtime |
| 1000:304c | FUN_1000_304c | FUN_1000_304c.c | 1/0 | seg_1000.py | runtime |
| 1000:3102 | FUN_1000_3102 | FUN_1000_3102.c | 1/2 | seg_1000.py | runtime |
| 1000:3165 | FUN_1000_3165 | FUN_1000_3165.c | 1/1 | seg_1000.py | runtime |
| 1000:31d6 | FUN_1000_31d6 | FUN_1000_31d6.c | 2/0 | seg_1000.py | runtime |
| 1000:31ff | FUN_1000_31ff | FUN_1000_31ff.c | 1/0 | seg_1000.py | runtime |
| 1000:3236 | FUN_1000_3236 | FUN_1000_3236.c | 10/2 | seg_1000.py | runtime |
| 1000:325f | FUN_1000_325f | FUN_1000_325f.c | 1/1 | seg_1000.py | runtime |
| 1000:32c3 | FUN_1000_32c3 | FUN_1000_32c3.c | 1/1 | seg_1000.py | runtime |
| 1000:331d | FUN_1000_331d | FUN_1000_331d.c | 1/0 | seg_1000.py | runtime |
| 1000:3340 | FUN_1000_3340 | FUN_1000_3340.c | 7/0 | seg_1000.py | runtime |
| 1000:334a | FUN_1000_334a | FUN_1000_334a.c | 3/4 | seg_1000.py | runtime |
| 1000:33c7 | FUN_1000_33c7 | FUN_1000_33c7.c | 1/2 | seg_1000.py | runtime |
| 1000:3443 | FUN_1000_3443 | FUN_1000_3443.c | 1/2 | seg_1000.py | runtime |
| 1000:34a7 | FUN_1000_34a7 | FUN_1000_34a7.c | 3/4 | seg_1000.py | runtime |
| 1000:3528 | FUN_1000_3528 | FUN_1000_3528.c | 2/1 | seg_1000.py | runtime |
| 1000:35b6 | FUN_1000_35b6 | FUN_1000_35b6.c | 2/2 | seg_1000.py | runtime |
| 1000:35f9 | FUN_1000_35f9 | FUN_1000_35f9.c | 2/4 | seg_1000.py | runtime |
| 1000:3688 | FUN_1000_3688 | FUN_1000_3688.c | 8/2 | seg_1000.py | runtime |
| 1000:36bd | FUN_1000_36bd | FUN_1000_36bd.c | 1/1 | seg_1000.py | runtime |
| 1000:3757 | FUN_1000_3757 | FUN_1000_3757.c | 1/1 | seg_1000.py | runtime |
| 1000:39d6 | FUN_1000_39d6 | FUN_1000_39d6.c | 2/0 | seg_1000.py | runtime |
| 1000:39fb | FUN_1000_39fb | FUN_1000_39fb.c | 0/3 | seg_1000.py | runtime |
| 1000:3b29 | FUN_1000_3b29 | FUN_1000_3b29.c | 1/3 | seg_1000.py | runtime |
| 1000:3bc0 | FUN_1000_3bc0 | FUN_1000_3bc0.c | 1/1 | seg_1000.py | runtime |
| 1000:3bfb | FUN_1000_3bfb | FUN_1000_3bfb.c | 1/3 | seg_1000.py | runtime |
| 1000:3d28 | FUN_1000_3d28 | FUN_1000_3d28.c | 1/4 | seg_1000.py | runtime |
| 1000:3f2f | FUN_1000_3f2f | FUN_1000_3f2f.c | 1/1 | seg_1000.py | runtime |
| 1000:3f49 | FUN_1000_3f49 | FUN_1000_3f49.c | 4/0 | seg_1000.py | runtime |
| 1000:3fbe | FUN_1000_3fbe | FUN_1000_3fbe.c | 0/1 | seg_1000.py | runtime |
| 1000:3fd3 | FUN_1000_3fd3 | FUN_1000_3fd3.c | 2/1 | seg_1000.py | runtime |
| 1000:3ff4 | FUN_1000_3ff4 | FUN_1000_3ff4.c | 2/2 | seg_1000.py | runtime |
| 1000:4020 | FUN_1000_4020 | FUN_1000_4020.c | 3/1 | seg_1000.py | runtime |
| 1000:4042 | FUN_1000_4042 | FUN_1000_4042.c | 0/1 | seg_1000.py | runtime |
| 1000:4053 | FUN_1000_4053 | FUN_1000_4053.c | 1/1 | seg_1000.py | runtime |
| 1000:40d0 | FUN_1000_40d0 | FUN_1000_40d0.c | 14/5 | seg_1000.py | runtime |
| 1000:4190 | FUN_1000_4190 | FUN_1000_4190.c | 9/2 | seg_1000.py | runtime |
| 1000:4261 | FUN_1000_4261 | FUN_1000_4261.c | 2/1 | seg_1000.py | runtime |
| 1000:42fb | FUN_1000_42fb | FUN_1000_42fb.c | 1/1 | seg_1000.py | runtime |
| 1000:4332 | FUN_1000_4332 | FUN_1000_4332.c | 1/1 | seg_1000.py | runtime |
| 1000:4363 | FUN_1000_4363 | FUN_1000_4363.c | 2/1 | seg_1000.py | runtime |
| 1000:43af | FUN_1000_43af | FUN_1000_43af.c | 1/0 | seg_1000.py | runtime |
| 1000:4483 | FUN_1000_4483 | FUN_1000_4483.c | 1/5 | seg_1000.py | runtime |
| 1000:4555 | FUN_1000_4555 | FUN_1000_4555.c | 1/0 | seg_1000.py | runtime |
| 1000:45a2 | FUN_1000_45a2 | FUN_1000_45a2.c | 14/2 | seg_1000.py | runtime |
| 1000:45db | FUN_1000_45db | FUN_1000_45db.c | 5/1 | seg_1000.py | runtime |
| 1000:45fb | FUN_1000_45fb | FUN_1000_45fb.c | 1/2 | seg_1000.py | runtime |
| 1000:4650 | FUN_1000_4650 | FUN_1000_4650.c | 1/2 | seg_1000.py | runtime |
| 1000:476b | FUN_1000_476b | FUN_1000_476b.c | 8/3 | seg_1000.py | runtime |
| 1000:4805 | FUN_1000_4805 | FUN_1000_4805.c | 2/0 | seg_1000.py | runtime |
| 1000:488e | FUN_1000_488e | FUN_1000_488e.c | 3/3 | seg_1000.py | runtime |
| 1000:4910 | FUN_1000_4910 | FUN_1000_4910.c | 1/2 | seg_1000.py | runtime |
| 1000:49f1 | FUN_1000_49f1 | FUN_1000_49f1.c | 6/3 | seg_1000.py | runtime |
| 1000:4a8a | FUN_1000_4a8a | FUN_1000_4a8a.c | 2/1 | seg_1000.py | runtime |
| 1000:4acf | FUN_1000_4acf | FUN_1000_4acf.c | 1/2 | seg_1000.py | runtime |
| 1000:4b4a | FUN_1000_4b4a | FUN_1000_4b4a.c | 2/1 | seg_1000.py | runtime |
| 1000:4b66 | FUN_1000_4b66 | FUN_1000_4b66.c | 1/4 | seg_1000.py | runtime |
| 1000:4c6f | FUN_1000_4c6f | FUN_1000_4c6f.c | 4/0 | seg_1000.py | runtime |
| 1000:4cdf | FUN_1000_4cdf | FUN_1000_4cdf.c | 2/0 | seg_1000.py | runtime |
| 1000:4d07 | FUN_1000_4d07 | FUN_1000_4d07.c | 15/0 | seg_1000.py | runtime |
| 1000:4d2b | FUN_1000_4d2b | FUN_1000_4d2b.c | 1/0 | seg_1000.py | runtime |
| 1000:4d51 | FUN_1000_4d51 | FUN_1000_4d51.c | 13/1 | seg_1000.py | runtime |
| 1000:4d73 | FUN_1000_4d73 | FUN_1000_4d73.c | 1/1 | seg_1000.py | runtime |
| 1000:4dc5 | FUN_1000_4dc5 | FUN_1000_4dc5.c | 1/1 | seg_1000.py | runtime |
| 1000:4dea | FUN_1000_4dea | FUN_1000_4dea.c | 1/1 | seg_1000.py | runtime |
| 1000:4e09 | FUN_1000_4e09 | FUN_1000_4e09.c | 1/0 | seg_1000.py | runtime |
| 1000:4e1f | FUN_1000_4e1f | FUN_1000_4e1f.c | 1/7 | seg_1000.py | runtime |
| 1000:4fb5 | FUN_1000_4fb5 | FUN_1000_4fb5.c | 2/1 | seg_1000.py | runtime |
| 1000:5008 | FUN_1000_5008 | FUN_1000_5008.c | 0/1 | seg_1000.py | runtime |
| 1000:5021 | FUN_1000_5021 | FUN_1000_5021.c | 0/1 | seg_1000.py | runtime |
| 1000:50b2 | FUN_1000_50b2 | FUN_1000_50b2.c | 3/1 | seg_1000.py | runtime |
| 1000:50d1 | FUN_1000_50d1 | FUN_1000_50d1.c | 1/1 | seg_1000.py | runtime |
| 1000:50f1 | FUN_1000_50f1 | FUN_1000_50f1.c | 4/3 | seg_1000.py | runtime |
| 1000:527c | FUN_1000_527c | FUN_1000_527c.c | 0/1 | seg_1000.py | runtime |
| 1000:5294 | FUN_1000_5294 | FUN_1000_5294.c | 3/7 | seg_1000.py | runtime |
| 1000:549f | FUN_1000_549f | FUN_1000_549f.c | 1/3 | seg_1000.py | runtime |
| 1000:5500 | FUN_1000_5500 | FUN_1000_5500.c | 2/4 | seg_1000.py | runtime |
| 1000:55cf | FUN_1000_55cf | FUN_1000_55cf.c | 1/1 | seg_1000.py | runtime |
| 1000:55ee | FUN_1000_55ee | FUN_1000_55ee.c | 1/3 | seg_1000.py | runtime |
| 1000:570f | FUN_1000_570f | FUN_1000_570f.c | 0/1 | seg_1000.py | runtime |
| 1000:5754 | FUN_1000_5754 | FUN_1000_5754.c | 38/1 | seg_1000.py | runtime |
| 1000:577a | FUN_1000_577a | FUN_1000_577a.c | 3/1 | seg_1000.py | runtime |
| 1000:579f | FUN_1000_579f | FUN_1000_579f.c | 4/0 | seg_1000.py | runtime |
| 1000:57de | FUN_1000_57de | FUN_1000_57de.c | 4/0 | seg_1000.py | runtime |
| 1000:581d | FUN_1000_581d | FUN_1000_581d.c | 11/0 | seg_1000.py | runtime |
| 1000:584d | FUN_1000_584d | FUN_1000_584d.c | 13/0 | seg_1000.py | runtime |
| 1000:5876 | FUN_1000_5876 | FUN_1000_5876.c | 2/3 | seg_1000.py | runtime |
| 1000:58c1 | FUN_1000_58c1 | FUN_1000_58c1.c | 4/0 | seg_1000.py | runtime |
| 1000:5902 | FUN_1000_5902 | FUN_1000_5902.c | 24/0 | seg_1000.py | runtime |
| 1000:5923 | FUN_1000_5923 | FUN_1000_5923.c | 1/0 | seg_1000.py | runtime |
| 1000:595b | FUN_1000_595b | FUN_1000_595b.c | 1/0 | seg_1000.py | runtime |
| 1000:598c | FUN_1000_598c | FUN_1000_598c.c | 1/1 | seg_1000.py | runtime |
| 1000:59d9 | FUN_1000_59d9 | FUN_1000_59d9.c | 1/0 | seg_1000.py | runtime |
| 1000:5aa4 | FUN_1000_5aa4 | FUN_1000_5aa4.c | 1/1 | seg_1000.py | runtime |
| 1000:5ac1 | FUN_1000_5ac1 | FUN_1000_5ac1.c | 1/1 | seg_1000.py | runtime |
| 1000:5ae4 | FUN_1000_5ae4 | FUN_1000_5ae4.c | 0/2 | seg_1000.py | runtime |
| 1000:5b2f | FUN_1000_5b2f | FUN_1000_5b2f.c | 1/1 | seg_1000.py | runtime |
| 1000:5b46 | FUN_1000_5b46 | FUN_1000_5b46.c | 2/7 | seg_1000.py | runtime |
| 1000:5d42 | FUN_1000_5d42 | FUN_1000_5d42.c | 2/0 | seg_1000.py | runtime |
| 1000:5e2e | FUN_1000_5e2e | FUN_1000_5e2e.c | 2/3 | seg_1000.py | runtime |
| 1000:5f94 | FUN_1000_5f94 | FUN_1000_5f94.c | 5/1 | seg_1000.py | runtime |
| 1000:5fd3 | FUN_1000_5fd3 | FUN_1000_5fd3.c | 0/1 | seg_1000.py | runtime |
| 1000:5fef | FUN_1000_5fef | FUN_1000_5fef.c | 0/1 | seg_1000.py | runtime |
| 1000:6031 | FUN_1000_6031 | FUN_1000_6031.c | 0/1 | seg_1000.py | runtime |
| 1000:6070 | FUN_1000_6070 | FUN_1000_6070.c | 0/3 | seg_1000.py | runtime |
| 1000:60ef | FUN_1000_60ef | FUN_1000_60ef.c | 3/4 | seg_1000.py | runtime |
| 1000:6167 | FUN_1000_6167 | FUN_1000_6167.c | 0/2 | seg_1000.py | runtime |
| 1000:6295 | FUN_1000_6295 | FUN_1000_6295.c | 4/5 | seg_1000.py | runtime |
| 1000:6360 | FUN_1000_6360 | FUN_1000_6360.c | 4/5 | seg_1000.py | runtime |
| 1000:640b | FUN_1000_640b | FUN_1000_640b.c | 4/3 | seg_1000.py | runtime |
| 1000:6638 | FUN_1000_6638 | FUN_1000_6638.c | 1/0 | seg_1000.py | runtime |
| 1000:665d | FUN_1000_665d | FUN_1000_665d.c | 7/0 | seg_1000.py | runtime |
| 1000:66fa | FUN_1000_66fa | FUN_1000_66fa.c | 2/2 | seg_1000.py | runtime |
| 1000:684d | FUN_1000_684d | FUN_1000_684d.c | 1/2 | seg_1000.py | runtime |
| 1000:69c1 | FUN_1000_69c1 | FUN_1000_69c1.c | 1/2 | seg_1000.py | runtime |
| 1000:6a1d | FUN_1000_6a1d | FUN_1000_6a1d.c | 0/1 | seg_1000.py | runtime |
| 1000:6a56 | FUN_1000_6a56 | FUN_1000_6a56.c | 1/1 | seg_1000.py | runtime |
| 1000:6b5b | FUN_1000_6b5b | FUN_1000_6b5b.c | 2/0 | seg_1000.py | runtime |
| 1000:6ea9 | FUN_1000_6ea9 | FUN_1000_6ea9.c | 3/0 | seg_1000.py | runtime |
| 1000:7061 | FUN_1000_7061 | FUN_1000_7061.c | 1/0 | seg_1000.py | runtime |
| 1000:7180 | FUN_1000_7180 | FUN_1000_7180.c | 2/8 | seg_1000.py | runtime |
| 1000:74af | FUN_1000_74af | FUN_1000_74af.c | 8/1 | seg_1000.py | runtime |
| 1000:7508 | FUN_1000_7508 | FUN_1000_7508.c | 0/2 | seg_1000.py | runtime |
| 1000:75b2 | FUN_1000_75b2 | FUN_1000_75b2.c | 1/0 | seg_1000.py | runtime |
| 1000:75b7 | FUN_1000_75b7 | FUN_1000_75b7.c | 2/1 | seg_1000.py | runtime |
| 1000:7643 | FUN_1000_7643 | FUN_1000_7643.c | 0/1 | seg_1000.py | runtime |
| 1000:768a | FUN_1000_768a | FUN_1000_768a.c | 1/0 | seg_1000.py | runtime |
| 1000:768f | FUN_1000_768f | FUN_1000_768f.c | 1/4 | seg_1000.py | runtime |
| 1000:7b38 | FUN_1000_7b38 | FUN_1000_7b38.c | 2/3 | seg_1000.py | runtime |
| 1000:7b88 | FUN_1000_7b88 | FUN_1000_7b88.c | 2/2 | seg_1000.py | runtime |
| 1000:7c60 | FUN_1000_7c60 | FUN_1000_7c60.c | 0/1 | seg_1000.py | runtime |
| 1000:7cdd | FUN_1000_7cdd | FUN_1000_7cdd.c | 2/2 | seg_1000.py | runtime |
| 1000:7da9 | FUN_1000_7da9 | FUN_1000_7da9.c | 1/1 | seg_1000.py | runtime |
| 1000:7e2c | FUN_1000_7e2c | FUN_1000_7e2c.c | 0/6 | seg_1000.py | runtime |
| 1000:80d2 | FUN_1000_80d2 | FUN_1000_80d2.c | 1/2 | seg_1000.py | runtime |
| 1000:82bd | FUN_1000_82bd | FUN_1000_82bd.c | 0/1 | seg_1000.py | runtime |
| 1000:82e7 | FUN_1000_82e7 | FUN_1000_82e7.c | 0/1 | seg_1000.py | runtime |
| 1000:873d | FUN_1000_873d | FUN_1000_873d.c | 1/3 | seg_1000.py | runtime |
| 1000:87a9 | FUN_1000_87a9 | FUN_1000_87a9.c | 1/1 | seg_1000.py | runtime |
| 1000:882a | FUN_1000_882a | FUN_1000_882a.c | 4/4 | seg_1000.py | runtime |
| 1000:8af5 | FUN_1000_8af5 | FUN_1000_8af5.c | 2/3 | seg_1000.py | runtime |
| 1000:8bf7 | FUN_1000_8bf7 | FUN_1000_8bf7.c | 1/0 | seg_1000.py | runtime |
| 1000:8ca8 | FUN_1000_8ca8 | FUN_1000_8ca8.c | 1/7 | seg_1000.py | runtime |
| 1000:90b3 | FUN_1000_90b3 | FUN_1000_90b3.c | 0/1 | seg_1000.py | runtime |
| 1000:913a | FUN_1000_913a | FUN_1000_913a.c | 0/2 | seg_1000.py | runtime |
| 1000:91a8 | FUN_1000_91a8 | FUN_1000_91a8.c | 0/0 | seg_1000.py | runtime |
| 1000:91b7 | FUN_1000_91b7 | FUN_1000_91b7.c | 0/1 | seg_1000.py | runtime |
| 1000:91eb | FUN_1000_91eb | FUN_1000_91eb.c | 1/1 | seg_1000.py | runtime |
| 1000:9211 | FUN_1000_9211 | FUN_1000_9211.c | 0/1 | seg_1000.py | runtime |
| 1000:9232 | FUN_1000_9232 | FUN_1000_9232.c | 0/1 | seg_1000.py | runtime |
| 1000:92aa | FUN_1000_92aa | FUN_1000_92aa.c | 0/1 | seg_1000.py | runtime |
| 1000:92c4 | FUN_1000_92c4 | FUN_1000_92c4.c | 0/1 | seg_1000.py | runtime |
| 1000:9347 | FUN_1000_9347 | FUN_1000_9347.c | 2/2 | seg_1000.py | runtime |
| 1000:958d | FUN_1000_958d | FUN_1000_958d.c | 0/3 | seg_1000.py | runtime |
| 1000:977a | FUN_1000_977a | FUN_1000_977a.c | 1/5 | seg_1000.py | runtime |
| 1000:98ca | FUN_1000_98ca | FUN_1000_98ca.c | 1/0 | seg_1000.py | runtime |
| 1000:98fb | FUN_1000_98fb | FUN_1000_98fb.c | 2/1 | seg_1000.py | runtime |
| 1000:990d | FUN_1000_990d | FUN_1000_990d.c | 7/1 | seg_1000.py | runtime |
| 1000:99bd | FUN_1000_99bd | FUN_1000_99bd.c | 0/3 | seg_1000.py | runtime |
| 1000:9aa2 | FUN_1000_9aa2 | FUN_1000_9aa2.c | 1/0 | seg_1000.py | runtime |
| 1000:9aa7 | FUN_1000_9aa7 | FUN_1000_9aa7.c | 2/1 | seg_1000.py | runtime |
| 1000:9ac5 | FUN_1000_9ac5 | FUN_1000_9ac5.c | 0/1 | seg_1000.py | runtime |
| 1000:9af6 | FUN_1000_9af6 | FUN_1000_9af6.c | 20/2 | seg_1000.py | runtime |
| 1000:9b57 | FUN_1000_9b57 | FUN_1000_9b57.c | 4/0 | seg_1000.py | runtime |
| 1000:9bcb | FUN_1000_9bcb | FUN_1000_9bcb.c | 1/3 | seg_1000.py | runtime |
| 1000:9c2f | FUN_1000_9c2f | FUN_1000_9c2f.c | 1/3 | seg_1000.py | runtime |
| 1000:9c93 | FUN_1000_9c93 | FUN_1000_9c93.c | 4/0 | seg_1000.py | runtime |
| 1000:9ca9 | FUN_1000_9ca9 | FUN_1000_9ca9.c | 1/3 | seg_1000.py | runtime |
| 1000:9d51 | FUN_1000_9d51 | FUN_1000_9d51.c | 0/1 | seg_1000.py | runtime |
| 1000:9d6a | thunk_FUN_1000_05ef | FUN_1000_9d6a.c | 1/0 | seg_1000.py | runtime |
| 1000:9d6e | thunk_FUN_1000_079d | FUN_1000_9d6e.c | 1/0 | seg_1000.py | runtime |
| 1000:9d7a | FUN_1000_9d7a | FUN_1000_9d7a.c | 1/0 | seg_1000.py | runtime |
| 1000:9db4 | FUN_1000_9db4 | FUN_1000_9db4.c | 1/1 | seg_1000.py | runtime |
| 1000:9dec | FUN_1000_9dec | FUN_1000_9dec.c | 1/4 | seg_1000.py | runtime |
| 1000:9ebe | FUN_1000_9ebe | FUN_1000_9ebe.c | 3/2 | seg_1000.py | runtime |
| 1000:9efc | FUN_1000_9efc | FUN_1000_9efc.c | 3/0 | seg_1000.py | runtime |
| 1000:9f55 | FUN_1000_9f55 | FUN_1000_9f55.c | 1/0 | seg_1000.py | runtime |
| 1000:9f7b | FUN_1000_9f7b | FUN_1000_9f7b.c | 1/5 | seg_1000.py | runtime |
| 1000:a209 | FUN_1000_a209 | FUN_1000_a209.c | 1/1 | seg_1000.py | runtime |
| 1000:a281 | FUN_1000_a281 | FUN_1000_a281.c | 20/0 | seg_1000.py | runtime |
| 1000:a2b1 | FUN_1000_a2b1 | FUN_1000_a2b1.c | 2/0 | seg_1000.py | runtime |
| 1000:a2ce | FUN_1000_a2ce | FUN_1000_a2ce.c | 620/1 | seg_1000.py | runtime |
| 1000:a2e0 | FUN_1000_a2e0 | FUN_1000_a2e0.c | 2/1 | seg_1000.py | runtime |
| 1000:a3fa | FUN_1000_a3fa | FUN_1000_a3fa.c | 0/3 | seg_1000.py | runtime |
| 1000:a5ab | FUN_1000_a5ab | FUN_1000_a5ab.c | 0/3 | seg_1000.py | runtime |
| 1000:a5f8 | FUN_1000_a5f8 | FUN_1000_a5f8.c | 0/3 | seg_1000.py | runtime |
| 1000:a645 | FUN_1000_a645 | FUN_1000_a645.c | 0/3 | seg_1000.py | runtime |

### seg 5e73 -- Y C++ string class  (20 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5e73:0000 | FUN_5e73_0000 | FUN_5e73_0000.c | 2/4 | seg_5e73.py | runtime |
| 5e73:00e9 | FUN_5e73_00e9 | FUN_5e73_00e9.c | 3/6 | seg_5e73.py | runtime |
| 5e73:0305 | FUN_5e73_0305 | FUN_5e73_0305.c | 4/5 | seg_5e73.py | runtime |
| 5e73:038b | FUN_5e73_038b | FUN_5e73_038b.c | 0/7 | seg_5e73.py | runtime |
| 5e73:0449 | FUN_5e73_0449 | FUN_5e73_0449.c | 0/7 | seg_5e73.py | runtime |
| 5e73:0507 | FUN_5e73_0507 | FUN_5e73_0507.c | 0/7 | seg_5e73.py | runtime |
| 5e73:05c2 | FUN_5e73_05c2 | FUN_5e73_05c2.c | 1/6 | seg_5e73.py | runtime |
| 5e73:06a8 | FUN_5e73_06a8 | FUN_5e73_06a8.c | 1/5 | seg_5e73.py | runtime |
| 5e73:0708 | FUN_5e73_0708 | FUN_5e73_0708.c | 0/4 | seg_5e73.py | runtime |
| 5e73:0776 | FUN_5e73_0776 | FUN_5e73_0776.c | 0/4 | seg_5e73.py | runtime |
| 5e73:07de | FUN_5e73_07de | FUN_5e73_07de.c | 1/4 | seg_5e73.py | runtime |
| 5e73:0840 | FUN_5e73_0840 | FUN_5e73_0840.c | 4/2 | seg_5e73.py | runtime |
| 5e73:087f | FUN_5e73_087f | FUN_5e73_087f.c | 0/10 | seg_5e73.py | runtime |
| 5e73:0a3d | FUN_5e73_0a3d | FUN_5e73_0a3d.c | 0/0 | seg_5e73.py | runtime |
| 5e73:0a5a | FUN_5e73_0a5a | FUN_5e73_0a5a.c | 0/0 | seg_5e73.py | runtime |
| 5e73:0a77 | FUN_5e73_0a77 | FUN_5e73_0a77.c | 0/0 | seg_5e73.py | runtime |
| 5e73:0a94 | FUN_5e73_0a94 | FUN_5e73_0a94.c | 0/0 | seg_5e73.py | runtime |
| 5e73:0aac | FUN_5e73_0aac | FUN_5e73_0aac.c | 1/0 | seg_5e73.py | runtime |
| 5e73:0ab1 | FUN_5e73_0ab1 | FUN_5e73_0ab1.c | 0/0 | seg_5e73.py | runtime |
| 5e73:0adb | FUN_5e73_0adb | FUN_5e73_0adb.c | 0/0 | seg_5e73.py | runtime |

### seg 5bfc -- Y FP emulator  (24 fns, default priority: runtime)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5bfc:0012 | FUN_5bfc_0012 | FUN_5bfc_0012.c | 1/1 | seg_5bfc.py | runtime |
| 5bfc:00ef | FUN_5bfc_00ef | FUN_5bfc_00ef.c | 1/0 | seg_5bfc.py | runtime |
| 5bfc:00f3 | FUN_5bfc_00f3 | FUN_5bfc_00f3.c | 2/1 | seg_5bfc.py | runtime |
| 5bfc:02bd | FUN_5bfc_02bd | FUN_5bfc_02bd.c | 4/5 | seg_5bfc.py | runtime |
| 5bfc:0353 | FUN_5bfc_0353 | FUN_5bfc_0353.c | 2/0 | seg_5bfc.py | runtime |
| 5bfc:048a | FUN_5bfc_048a | FUN_5bfc_048a.c | 2/0 | seg_5bfc.py | runtime |
| 5bfc:07de | FUN_5bfc_07de | FUN_5bfc_07de.c | 0/0 | seg_5bfc.py | runtime |
| 5bfc:0dc1 | FUN_5bfc_0dc1 | FUN_5bfc_0dc1.c | 2/0 | seg_5bfc.py | runtime |
| 5bfc:0e3d | FUN_5bfc_0e3d | FUN_5bfc_0e3d.c | 2/0 | seg_5bfc.py | runtime |
| 5bfc:0e53 | FUN_5bfc_0e53 | FUN_5bfc_0e53.c | 2/1 | seg_5bfc.py | runtime |
| 5bfc:0e6b | FUN_5bfc_0e6b | FUN_5bfc_0e6b.c | 2/0 | seg_5bfc.py | runtime |
| 5bfc:0e87 | FUN_5bfc_0e87 | FUN_5bfc_0e87.c | 3/0 | seg_5bfc.py | runtime |
| 5bfc:0ea4 | FUN_5bfc_0ea4 | FUN_5bfc_0ea4.c | 1/0 | seg_5bfc.py | runtime |
| 5bfc:0eba | FUN_5bfc_0eba | FUN_5bfc_0eba.c | 1/0 | seg_5bfc.py | runtime |
| 5bfc:1446 | FUN_5bfc_1446 | FUN_5bfc_1446.c | 2/0 | seg_5bfc.py | runtime |
| 5bfc:154e | FUN_5bfc_154e | FUN_5bfc_154e.c | 2/2 | seg_5bfc.py | runtime |
| 5bfc:18d9 | FUN_5bfc_18d9 | FUN_5bfc_18d9.c | 1/5 | seg_5bfc.py | runtime |
| 5bfc:1b5d | FUN_5bfc_1b5d | FUN_5bfc_1b5d.c | 0/4 | seg_5bfc.py | runtime |
| 5bfc:1b96 | FUN_5bfc_1b96 | FUN_5bfc_1b96.c | 1/7 | seg_5bfc.py | runtime |
| 5bfc:1eb8 | FUN_5bfc_1eb8 | FUN_5bfc_1eb8.c | 1/0 | seg_5bfc.py | runtime |
| 5bfc:1ee7 | FUN_5bfc_1ee7 | FUN_5bfc_1ee7.c | 0/1 | seg_5bfc.py | runtime |
| 5bfc:1fb2 | FUN_5bfc_1fb2 | FUN_5bfc_1fb2.c | 1/0 | seg_5bfc.py | runtime |
| 5bfc:1fd0 | FUN_5bfc_1fd0 | FUN_5bfc_1fd0.c | 0/2 | seg_5bfc.py | runtime |
| 5bfc:2709 | FUN_5bfc_2709 | FUN_5bfc_2709.c | 6/1 | seg_5bfc.py | runtime |

### seg 5f38 -- Z misdisassembled data  (3 fns, default priority: blocked)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 5f38:014b | FUN_5f38_014b | FUN_5f38_014b.c | 2/0 | (none) | blocked |
| 5f38:01af | FUN_5f38_01af | FUN_5f38_01af.c | 1/0 | (none) | blocked |
| 5f38:bb1f | FUN_5f38_bb1f | FUN_5f38_bb1f.c | 0/0 | (none) | blocked |

### seg 4755 -- flow overlay (turn-order)  (4 fns, default priority: blocked)

| seg:off | name | body | nC/nE | module | prio |
|---|---|---|---|---|---|
| 4755:01c6 | FUN_4755_01c6 | FUN_4755_01c6.c | 1/3 | seg_4755.py | blocked |
| 4755:0283 | FUN_4755_0283 | FUN_4755_0283.c | 0/22 | seg_4755.py | blocked(corrupt) |
| 4755:06b5 | FUN_4755_06b5 | FUN_4755_06b5.c | 0/6 | seg_4755.py | blocked |
| 4755:07db | FUN_4755_07db | FUN_4755_07db.c | 2/21 | seg_4755.py | blocked |

---

## Decompiled-but-ungraphed (45 .c bodies with no callgraph row)

These have a `FUN_<seg>_<off>.c` body but no `_callgraph.tsv` row (Ghidra lifted them;
no recorded call edge). They are real functions belonging to their segment's subsystem
above, and MUST be ported into the same `port/seg_<seg>.py`. Port them under that
segment's priority unless noted blocked.

```
FUN_1000_15d5 (rt setjmp/longjmp), FUN_1000_3fb9 (rt empty stub),
FUN_1000_4ac7 (rt _flushall dup), FUN_1000_5273 (rt putc helper),
FUN_1af7_2201 (bignum), FUN_1dbc_299a (store UI), FUN_21b5_0ab3 (AI fallthrough),
FUN_2276_01df / FUN_2276_01e4 (AI target helpers), FUN_22a5_07b1 (cfg parser cont.),
FUN_2917_0021 (wipe helper), FUN_2a4a_2639 (projectile-step helper),
FUN_2d4f_0283 / _02b2 / _0309 / _0511 (FX fractal), FUN_2e50_082d / _0990 (AI/bounce),
FUN_2ff4_00c1 (registration), FUN_37d2_05ae / _05d1 / _075a / _0954 / _095b / _0974 (liquid dirt),
FUN_38b5_0447 / _05d6 (HUD helpers), FUN_3e76_0104 (stats panel),
FUN_3f76_0329 (plasma sweep helper), FUN_3fbd_02fa / _0484 (SubMenu drivers),
FUN_415d_0213 / _0229 (Poolshark helpers), FUN_42c2_081e / _0d0c (sky shaders),
FUN_44ed_02f9 / _05cd / _0a61 (setup helpers), FUN_44ed_0dd5 (over-read shark.cpp blob [BLOCKED]),
FUN_4a4c_01bd (placement helper), FUN_5bfc_09ae / _22f0 / _2691 (rt FP-emu),
thunk_FUN_1000_5273, thunk_FUN_2276_01e4 (thunks).
```

## Totals

- Callgraph rows: **1190** (116 segments).  No-body: **4**.  Ungraphed `.c`: **45**.
- Runtime/platform (segments 1000, 5bfc, 5e73, BGI, 5a21): **387** rows -- mostly NOT
  ported as game logic (ABI.md (g)); replaced by Python stdlib + pygame host.
- Net game-code to port (core-gameplay + ui): the remaining ~800 rows across the
  application segments above.
