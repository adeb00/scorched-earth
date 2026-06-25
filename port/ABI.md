# Scorched Earth v1.5 -> Python port: ABI / porting convention (SHARED CONTRACT)

This is the binding contract for every subsystem agent (Wave 2). The originals
share one ABI: fixed struct offsets, `DAT_5f38_*` data-segment globals, and a
`__cdecl16far` calling convention. To make ported functions compose **exactly**
like the originals, every agent MUST follow the rules below. Deviation breaks
composition silently.

Ground truth: `../scorch-re/` (decompiles, FUNCTIONS.md, FLOW.md, MECHANICS.md,
catalogs/). Data-segment file offset = `0x55d80 + <5f38 offset>`.

This `port/` tree is the ABI-faithful layer. It is SEPARATE from the existing
`../scorch-py/scorch/` package (a prior behavior-organized reimplementation).
Do not import across the two; `port/` is the function-for-function target.

---

## (a) Function naming and module layout

Each recovered `FUN_<seg>_<off>` ports to:

```python
# in port/seg_<seg>.py
def fn_<seg>_<off>(...):
    """<seg>:<off>  <role from FUNCTIONS.md / catalog>.
    Recovered signature: <the __cdecl16far signature from the decompile>.
    Readable alias: <human name>, e.g. "shield_absorb".
    Source: FUN_<seg>_<off>.c[:lines] ; catalog NN s.X.
    """
```

- One module per segment: `port/seg_<seg>.py` (e.g. `port/seg_2a4a.py` for physics).
  The segment->module map is in section (d). This keeps the 1190 functions in 116
  files mirroring the original segmentation, so a callgraph edge `A -> B` is an
  import + call across known modules.
- The Python name is ALWAYS `fn_<seg>_<off>` (lowercase hex, the same `<off>` as the
  `FUN_` symbol). A readable alias MAY be added as a module-level assignment
  (`shield_absorb = fn_4191_0034`) and noted in the docstring, but the `fn_<seg>_<off>`
  name is the canonical one every caller uses. Do not rename the canonical symbol.
- `caseD_*` switch-fragment rows (e.g. `caseD_1e` at `38b5:0000`) have no standalone
  body; port them as `fn_38b5_0000_case_<n>` helpers inside `port/seg_38b5.py` and
  document that they are arms of the original jump table.
- Preserve the call structure. If the original `FUN_A` calls `FUN_B`, the port calls
  `fn_B`; do not inline across functions or merge two `FUN_`s into one `fn_`. The
  whole point is function-for-function composition.

## (b) Globals via the shared `g`

All `DAT_5f38_<off>` globals live on the singleton `g` in `port/gstate.py`, as named
attributes. A ported function reads/writes them through `g`:

```python
from port.gstate import g
def fn_2a4a_0b1f(...):
    # vy -= grav_step ; vx += wind_step   (DAT_5f38_ce9c / cea4)
    p.vy -= g.grav_step
    p.vx += g.wind_step
```

- Never re-declare a global as a module-level or function-local Python variable when
  it is shared. If a function writes a global the next function reads, that linkage
  MUST go through `g` (this is how the config parser feeds the integrator, the AI, etc.).
- If you find a referenced `DAT_5f38_*` that is NOT yet an attribute on `g`, ADD it to
  `gstate.py` (correct subsystem group, recovered default, hex-offset comment) rather
  than inventing a local. Update `gstate.py`, do not shadow it.
- Module-level CONSTANTS that are read-only and not part of mutable state (dirt color
  band, physics scale factors, AI vtable map, enum orderings) are in `gstate.py` as
  module constants / on `g` as `PHYS_*` read-only fields. Use them by name.

## (c) Struct field access via `structs.py`

Projectile (0x6c), Tank (0xca), Item (0x34), Team (0x16) are classes in
`port/structs.py` with fields at the exact recovered offsets. Access state by NAMED
attribute, never by raw offset arithmetic:

```python
from port.structs import Tank
# original:  iVar2 = FUN_4191_0034(tank, ...);  *(int*)(tank+0x96)
# port:
overflow = fn_4191_0034(tank, dmg)   # reads tank.shield_hp internally
```

- The original indexes arrays as `base + i*STRIDE + field`. In the port the arrays are
  `g.projectiles` / `g.tanks` / `g.items` / `g.teams` (lists of the structs), and the
  field is the named attribute: `g.projectiles[i].vx`, `g.tanks[i].shield_hp`.
- The two tank addressings in the original (`i*0xca-0x2a98` full struct vs
  `d580[i*0x65]` scalar/alive mirror) are the SAME object. In the port they are the
  same `g.tanks[i]`; `g.tanks[i].alive` is the mirror field. Do not model two arrays.
- Inline per-attacker counter arrays (`tank+0x52[]`, `tank+0x66[]`) are
  `tank.hits_round` / `tank.hits_career` (Python lists indexed by attacker player index).
- Far-pointer fields (projectile `guidance_cb`/`collision_cb`, tank `saved_tactic`,
  item `handler`, `current_shooter`, `firing_order` entries) hold a Python object ref
  or callable (or `None`), NOT a seg:off integer. See (g) for how the original's
  per-mode VGA far-ptrs become host hooks.

## (d) Segment -> module map

`port/seg_<seg>.py` per segment. Subsystem letters are the FUNCTIONS.md sections.
Priority tags (also in FUNCTION_MAP.md): **core-gameplay**, **ui**, **runtime**,
**blocked**. Runtime (Borland RTL / FP-emu / BGI / SVGA / C++ string) is mostly NOT
ported as game logic; see (f) and FUNCTION_MAP.md.

| seg | module | subsystem | priority |
|---|---|---|---|
| 33a1 | seg_33a1.py | A flow / boot / main / round loop | core-gameplay |
| 2a4a | seg_2a4a.py | B physics / projectile integrator | core-gameplay |
| 2975 | seg_2975.py | C tank-fall / settle | core-gameplay |
| 2a1e | seg_2a1e.py | C dirt column gravity | core-gameplay |
| 262c | seg_262c.py | C dirt cut / settle engine | core-gameplay |
| 35d5 | seg_35d5.py | C dirt/concussion damage (linear law) | core-gameplay |
| 4d1e | seg_4d1e.py | C standard explosion + damage engine | core-gameplay |
| 4191 | seg_4191.py | D shields | core-gameplay |
| 251b | seg_251b.py | E weapon behaviors (worm/sphere/flame) | core-gameplay |
| 271b | seg_271b.py | E laser/concussion/bresenham | core-gameplay |
| 3319 | seg_3319.py | E laser/funky | core-gameplay |
| 36e6 | seg_36e6.py | E napalm | core-gameplay (handler [blocked]) |
| 3770 | seg_3770.py | E nuke explosion engine | core-gameplay |
| 37d2 | seg_37d2.py | E liquid dirt | core-gameplay |
| 3f76 | seg_3f76.py | E plasma | core-gameplay |
| 4bac | seg_4bac.py | E roller direction | core-gameplay |
| 480f | seg_480f.py | E lightning + thunder | ui/fx |
| 4c70 | seg_4c70.py | F explosion/circle/sprite primitives | core-gameplay |
| 4dcc | seg_4dcc.py | F second circle rasterizer | ui |
| 4dab | seg_4dab.py | F beveled box | ui |
| 4d9b | seg_4d9b.py | F DAC / palette upload | runtime (-> host palette) |
| 2f71 | seg_2f71.py | F sprite blitter (icons.cpp) | ui |
| 4912 | seg_4912.py | G tank hull/turret render + damage applier | core-gameplay |
| 49d4 | seg_49d4.py | G tank vector stroke model | ui |
| 4713 | seg_4713.py | G tank/HUD item readouts | ui |
| 42c2 | seg_42c2.py | H sky / background renderer | ui/fx |
| 3869 | seg_3869.py | I diamond-square plasma cloud | ui/fx |
| 352c | seg_352c.py | I dirt scatter FX + victory fanfare | ui/fx |
| 4451 | seg_4451.py | I fireball/blast animation | ui/fx |
| 2d4f | seg_2d4f.py | I fireworks / fractal curve | ui/fx |
| 38b5 | seg_38b5.py | J HUD / status bar / weapon select / CPU dispatch | core-gameplay+ui |
| 3014 | seg_3014.py | J player+team setup / turn state / inventory builder | core-gameplay |
| 323a | seg_323a.py | J terrain gen + wind compositor + dirt plotter | core-gameplay |
| 3667 | seg_3667.py | J arrow chooser dialog / fall loop | ui |
| 2e50 | seg_2e50.py | K AI power oracle (closed-form) | core-gameplay |
| 44b2 | seg_44b2.py | K AI angle refiner + Spoiler | core-gameplay |
| 24c8 | seg_24c8.py | K AI Cyborg (target weighting) | core-gameplay |
| 362c | seg_362c.py | K AI Moron | core-gameplay |
| 420d | seg_420d.py | K AI Shooter | core-gameplay |
| 415d | seg_415d.py | K AI Poolshark | core-gameplay |
| 4b6b | seg_4b6b.py | K AI Tosser | core-gameplay |
| 2132 | seg_2132.py | K AI Chooser (meta) | core-gameplay (select rule [blocked]) |
| 2276 | seg_2276.py | K AI target/sim helpers | core-gameplay |
| 21b5 | seg_21b5.py | K AI turn driver + buy gate + shared buyer | core-gameplay |
| 3a16 | seg_3a16.py | M player records / cash+health mutator / ranking / teams | core-gameplay |
| 4a4c | seg_4a4c.py | M teams UI / placement | core-gameplay+ui |
| 3cc4 | seg_3cc4.py | M rankings / play+display order build | core-gameplay+ui |
| 3e76 | seg_3e76.py | M stats panel | ui |
| 3ef5 | seg_3ef5.py | M tank destruction sequence | core-gameplay+fx |
| 1a69 | seg_1a69.py | M turn-order / choose-target | core-gameplay |
| 1d84 | seg_1d84.py | V/M projectile-trail wall-bounce | core-gameplay |
| 2144 | seg_2144.py | N talk lines / dialog box | ui |
| 269a | seg_269a.py | N war-quote display | ui |
| 3bf3 | seg_3bf3.py | N war-quote picker | ui |
| 36e4 | seg_36e4.py | N default tank-name picker | ui |
| 2dce | seg_2dce.py | N message/effect helper | ui |
| 31dd | seg_31dd.py | N message/dialog helper | ui |
| 2ff4 | seg_2ff4.py | N registration check | runtime/ui |
| 4f19 | seg_4f19.py | O widget/dialog engine (61 fns) | ui |
| 400b | seg_400b.py | O save/restore/message dialogs | ui |
| 4c2f | seg_4c2f.py | O message/confirm boxes | ui |
| 2fa0 | seg_2fa0.py | O ADS prompt + sandhog distance | core-gameplay+ui |
| 3fbd | seg_3fbd.py | O SubMenu engine driver | ui |
| 246a | seg_246a.py | O/V cfg line fetch / heap | runtime |
| 27a8 | seg_27a8.py | O control-panel widgets / toggles | core-gameplay+ui |
| 4891 | seg_4891.py | O FIRE button + hardware panel | core-gameplay+ui |
| 44ed | seg_44ed.py | P player setup screen (Tank Init) | ui |
| 2917 | seg_2917.py | Q/O screen wipes + pre-shop step + submenu | ui/fx |
| 265a | seg_265a.py | Q LFSR fizzlefade | ui/fx |
| 2676 | seg_2676.py | Q Morton-order melt | ui/fx |
| 3581 | seg_3581.py | R teleport / sparkle | core-gameplay+fx |
| 4ea1 | seg_4ea1.py | S video mode init + primitives | runtime (-> host) |
| 5a21 | seg_5a21.py | S SVGA autodetect + save/restore dialog | runtime/ui |
| 4d6e | seg_4d6e.py | S planar VGA driver | runtime (-> host) |
| 4ed0 | seg_4ed0.py | T sprite save-under | ui |
| 4e60 | seg_4e60.py | T mono debug console | runtime |
| 4e50 | seg_4e50.py | T comma number formatter | runtime |
| 4e7e | seg_4e7e.py | T gfx-primitive wrappers | ui |
| 4f15 | seg_4f15.py | T label strdup | runtime |
| 31e6 | seg_31e6.py | U keyboard (INT9) | runtime (-> host) |
| 54e7 | seg_54e7.py | U mouse/pointer/cursor | runtime (-> host) |
| 565a | seg_565a.py | U scancode/keymap | runtime (-> host) |
| 565f/5834/5838/583d | seg_<seg>.py | U joystick | runtime (-> host) |
| 22a5 | seg_22a5.py | V cfg parser + writer + splash | core-gameplay |
| 3c44 | seg_3c44.py | V .MTN find/load/wind | core-gameplay |
| 1aa8 | seg_1aa8.py | V bignum comma formatter | runtime/economy |
| 1af7 | seg_1af7.py | V signed bignum (money) math | runtime/economy |
| 3bf9 | seg_3bf9.py | V RNG (LCG, roulette, weights) | core-gameplay |
| 2d0b | seg_2d0b.py | V cfg open/close + debug | runtime |
| 34e0 | seg_34e0.py | L market reset / .mkt / FREE_MARKET update | core-gameplay |
| 40f5 | seg_40f5.py | L sell-back | core-gameplay |
| 4098 | seg_4098.py | L scoring (kill/hit/survival awards) | core-gameplay |
| 1dbc | seg_1dbc.py | L store UI + buy handler + annuity | core-gameplay+ui |
| 2089 | seg_2089.py | L economy long/BCD wrappers / net worth | core-gameplay/economy |
| 26b3 | seg_26b3.py | L store init / ARMS gating / handler install | core-gameplay |
| 5571 | seg_5571.py | W sound (PIT) + glyph table builder | runtime (-> host) |
| 4b59 | seg_4b59.py | W INT8 timer | runtime (-> host) |
| 5589 | seg_5589.py | X text / font rendering (dotext) | ui |
| 1000 | seg_1000.py | Y Borland C RTL (313 fns) | runtime (mostly NOT ported) |
| 5bfc | seg_5bfc.py | Y 80-bit FP emulator (24) | runtime (use Python float) |
| 5e73 | seg_5e73.py | Y C++ string class (20) | runtime (use Python str) |
| 556b/5660/57ad/58d8/58fb/596d/59bb/5ba0 | seg_<seg>.py | Y BGI driver | runtime (-> host) |
| 5f38 | (none) | Z misdisassembled data | DO NOT IMPLEMENT (3 spurious rows) |

Full per-function inventory with decompile filename + priority = `FUNCTION_MAP.md`.

## (e) Integer vs double conventions; FP-emu reality

- The FP-decoded C is **real x87** arithmetic: Borland's `INT 0x34-0x3B` FP-emulator
  escapes were patched to ESC `D8`-`DF` and re-decompiled (MECHANICS.md). So a value
  the catalogs tag `double`/`longdouble` is a genuine IEEE-754 float64; port it as a
  Python `float`. There is no fixed-point disguised as float here.
- Fields/globals NOT tagged double are 16-bit ints (`int`/`uint`) unless tagged `long`
  (32-bit, stored lo word + hi word). Port ints as Python `int`. For values the original
  stores as two 16-bit words (cash `+0xa2/+0xa4`, item price `1210/1212`), model ONE
  Python `int`; the lo/hi split is an artifact of 16-bit storage, not semantics. Honor
  the documented widths for overflow behavior only where it is load-bearing (item cost
  is u16, max 65535 -- catalog 08 s.1 idx44 = 40000).
- Rounding: the original rounds FP->int with `FUN_1000_14df` (x87 `ftol`, round-to-
  nearest-even, then truncate-to-int64). Where a formula ends in `ROUND(...)` (annuity,
  free-market price, sell-back offer, damage falloff), port as Python
  `round()`-to-nearest then `int()`; flag any case where banker's-rounding vs half-up
  changes a result.
- The economy is **bignum in TENTHS** (MECHANICS.md addenda): cash/prices are signed
  multi-precision integers in tenths of a dollar; 1 weapon unit = 10 cash units; net
  worth = `qty*10 + cash`. Segment 1af7 = the bignum lib, 1aa8 = the comma formatter.
  Port the money math on Python `int` (arbitrary precision is free); preserve the
  tenths scaling and the `qty*10` relationship. Do NOT reimplement BCD limbs.
- Angles: AI/turret angles are degrees (0 = east, 90 = up, 180 = west). Launch
  decomposition `vx = power*cos, vy = power*sin` is [PARTIAL] (deg->rad const
  0.017453293 at 5f38:6100); the exact power scaling is BLOCKED (catalog 10 s.5).
- Screen Y grows DOWN; projectile `vy > 0` means up (move step is `py -= vy*dt`).

## (f) BLOCKED / overlay / corrupt functions

A function is unrecoverable for one of three reasons (FUNCTIONS.md tags, COVERAGE.md):
**[no-body]** (callgraph row, no `.c`), **[corrupt]** (instruction-overlap garbage),
or **[BLOCKED]** in MECHANICS/catalog (residual FP escape or INT 3Fh overlay).

Rule: implement the DOCUMENTED RECONSTRUCTION with a clear comment citing the source;
never silently fake, and never report a stub as working (this is an error-integrity
requirement -- a stub MUST signal it is a stub).

```python
def fn_4755_0283(...):
    """4755:0283  per-mode TURN-ORDER permutation that builds firing_order.
    [BLOCKED] overlay/corrupt (FLOW.md s.5; MECHANICS.md "Still blocked").
    Reconstruction per catalog 13 s.6 (PLAY_ORDER semantics): RANDOM=Fisher-Yates
    shuffle; LOSERS-FIRST=ascending score; WINNERS-FIRST=descending score;
    ROUND-ROBIN=rotate by round_index. Build g.firing_order from g.tanks.
    """
    raise NotImplementedError(...)   # until the reconstruction is written; do NOT return a
    #                                   plausible-but-fake order silently.
```

Per-item directives (the load-bearing blocked set; cite these in code):

- **firing_order build** (`FUN_4755_0283`, PLAY_ORDER): reconstruct from catalog 13 s.6.
- **per-round CASH interest** (no lifted site): at round start, for each surviving player
  with cash > 0, `cash += round(cash * INTEREST_RATE)`, clamp to `cash_ceiling`
  (catalog 08 s.3 / 13 s.3, per manual). Exact `(1+r)` vs `+r` form UNCONFIRMED -- comment it.
- **main explosion falloff multiplier** (`FUN_4d1e_015a`, `FUN_3770_041d`): use the linear
  `damage% = (R-d)*100/R` law (FALOFF_NUMERATOR=100), labelled INFERENCE -- the loop is
  structurally identical to the clean linear `35d5` handler (catalog 11 s.1.3). Comment it.
- **launch power->(vx,vy)**: `vx=power*cos(angle)`, `vy=power*sin(angle)`; power scaling
  [PARTIAL] (catalog 10 s.5). Comment the unconfirmed scale.
- **MIRV/Death's-Head apogee split**: split at vy sign change into N children fanned in vx,
  no RNG; MIRV N=5/blast20/fan50, Death's Head 9/35/20 (MECHANICS.md addenda, byte-confirmed).
- **roller/digger/sandhog per-tier distances**: data-bound; use the MECHANICS.md addenda
  table (rollers 10/20/45, digger tunnel -10/-20/-35, liquid dirt -20).
- **Chooser tactic-selection rule** (`FUN_2132_000f` entry): [INFERENCE] clear shot->Shooter,
  reflective walls+no clear shot->Poolshark, else Tosser, Moron fallback (catalog 14 s.3).
- **per-tier shield HP / deflect force**: no numbers in code or manual [BLOCKED]; expose as a
  tunable with a comment, do not invent a "real" value.
- **USELESS_ITEMS flag offset**: unpinned (catalog 08 s.6); gate on `g.USELESS_ITEMS`.
- **`FUN_33a1_0a43`** [no-body] per-round tank placement: reconstruct from its callee set
  (FLOW.md s.3.1): drop tanks on terrain, settle each (15px min spacing, FUN_4a4c_0ee9),
  init per-tank round state, draw opening frame.
- **`FUN_3a16_198d`** [corrupt] friendly/enemy test: implement the recovered CONTRACT only --
  return 0 iff `p1.player_index`/team key == `p2`'s (same team/self), nonzero = enemy
  (catalog 13 s.2.1). Body is garbage; the contract is what every caller relies on.

The Borland overlay manager (INT 3Fh) and the FP-emu INT handlers are NOT in the decoded
image (FLOW.md s.5). Functions reachable only via INT 3Fh are not enumerable statically;
treat the segment-4755 corrupt bodies as the documented reconstructions above.

## (g) DOS device layer -> pygame host layer

The original talks to hardware through INT handlers and per-mode VGA far-pointers. The
port REPLACES that layer with a pygame host. Porting agents call host hooks; they do NOT
port INT 9 / INT 33h / INT 8 / the planar VGA blit / SVGA autodetect as game logic.

A single host object is bound onto `g` at startup (the original's `FUN_4ea1_0003` /
`FUN_54e7_*` / `FUN_31e6_*` install paths become "bind the host hooks onto `g`").
Required host hook signatures (the contract Wave-2 video/input/sound agents code against):

```python
class Host:                      # implemented once by the host/runtime agent (pygame)
    # --- framebuffer (replaces DAT_5f38_eef4/eef8/ef0c/ef10/ef14; catalog 16 s.1) ---
    def read_pixel(self, x: int, y: int) -> int: ...          # -> palette index (getpixel)
    def write_pixel(self, x: int, y: int, color: int) -> None: ...  # putpixel
    def hspan(self, x0: int, x1: int, y: int, color: int) -> None: ...   # fast h-line
    def vline(self, x: int, y0: int, y1: int, color: int) -> None: ...   # fast v-line
    def fill_rect(self, x0: int, y0: int, x1: int, y1: int, color: int) -> None: ...
    def blit_sprite(self, table: int, index: int, x: int, y: int,
                    color: int, mode: int) -> None: ...       # FUN_2f71_0000 codec (3 modes)
    def screen_size(self) -> tuple[int, int]: ...             # (w, h); sets ef3e/ef3a -1
    # --- palette (replaces DAC port streaming FUN_4d9b_*; catalog 16 s.2) ---
    def set_palette_entry(self, index: int, r: int, g: int, b: int) -> None: ...  # stage
    def commit_palette(self, start: int = 0, count: int = 256) -> None: ...       # upload range
    def present(self) -> None: ...                            # flip / vsync (replaces retrace)
    # --- keyboard (replaces INT 9 module seg 31e6; catalog 17 s.1.1) ---
    def get_key(self) -> int: ...                             # blocking dequeue (scancode/char)
    def key_available(self) -> bool: ...                      # kbhit
    def drain_keys(self) -> None: ...                         # flush typeahead
    def key_down(self, scancode: int) -> bool: ...            # held-keys map (Simultaneous mode)
    # --- pointer / mouse / joystick (replaces seg 54e7 / 565f / 5834..583d; catalog 17 s.1.2-1.4) ---
    def pointer_button(self) -> int: ...                      # button mask (mouse or joystick)
    def pointer_pos(self) -> tuple[int, int]: ...             # (x, y) clamped to screen
    def pointer_poll(self) -> None: ...                       # update pos + redraw cursor
    def show_cursor(self) -> None: ...                        # push (save-under)
    def hide_cursor(self) -> None: ...                        # pop (restore)
    def set_cursor_shape(self, shape_id: int) -> None: ...
    def warp_cursor(self, x: int, y: int) -> None: ...
    # --- sound / timer (replaces PC-speaker PIT seg 5571 / INT 8 seg 4b59; catalog 19) ---
    def tone(self, freq_hz: int, duration_ms: int) -> None: ...  # gated one-shot tone
    def tone_off(self) -> None: ...
    def ticks_ms(self) -> int: ...                            # monotonic clock (INT 8 tick replacement)
```

Binding: `g.write_pixel = host.write_pixel`, `g.read_pixel = host.read_pixel`,
`g.fast_fillrect = host.fill_rect`, `g.getkey_fp = host.get_key`, etc. Ported drawing
code calls `g.write_pixel(x, y, color)` exactly where the original called
`(*DAT_5f38_eef4)(seg, x, y, color)` -- the segment argument is dropped (linear RGBA
framebuffer, catalog 16 s.14). Terrain remains PIXELS in this framebuffer (color band =
dirt), not a heightmap (catalog 11 s.2.1): all collision/carve/dirt tests go through
`g.read_pixel` / `g.write_pixel` against the dirt color band (gstate constants).

OUT OF SCOPE to port as logic (inventory only -- the host replaces them): SVGA chipset
autodetect `FUN_5a21_0003` + 20 mem-size probes, planar/banked writer `FUN_4f19_1951`
case 1 + bank vectors `9fd8/9fd4` + base `b964`, INT 10h text-mode restore, the BGI
driver segments, the Borland FPU `swi(0x3c/0x3d)` save/restore, the stack-overflow guard
`FUN_1000_a2ce`, `scorch.pcx` (dead string, no decoder).

---

## Error / test integrity (binding, not optional)

- A function that cannot complete its contract MUST raise or return a documented error
  signal -- never return a success value while the underlying op failed, never log-and-
  continue. A `[BLOCKED]` stub MUST `raise NotImplementedError` (or equivalent) until its
  reconstruction is written; it MUST NOT return a plausible fake.
- Do not suppress exceptions to make a function "look" ported. No bare `except:`.
- When a value comes from a `[PARTIAL]`/`[INFERENCE]` reconstruction (main-engine falloff,
  cash interest, launch scaling), say so in the docstring AND at the call site comment, so
  a later bit-exactness check knows where the uncertainty is.
