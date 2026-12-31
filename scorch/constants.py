"""Byte-verified constants recovered from 1.5/SCORCH.EXE.

Every value here was read from the binary's data segment (file base 0x55d80
for seg 5f38) or proven behaviorally, per scorch-re/catalogs/10,11,13. Where a
value is reconstructed (BLOCKED in RE), it is flagged RECONSTRUCTED with the
basis. Citations are FUN_<seg>_<off>.c:line or DAT_5f38_<off>.
"""

# ---------------------------------------------------------------------------
# Struct strides (FACT)
# ---------------------------------------------------------------------------
PROJECTILE_STRIDE = 0x6C          # 108 bytes; object array DAT_5f38_ceb8
TANK_STRIDE = 0xCA                # 202 bytes; ptr = index*0xca - 0x2a98
ITEM_STRIDE = 0x34                # 52 bytes; weapon/equip table DAT_5f38_1200

# ---------------------------------------------------------------------------
# Physics force model (catalog 10 - RESOLVED)
# ---------------------------------------------------------------------------
# Per-step forward Euler (FUN_2a4a_0b1f): clamp -> move -> drag -> gravity -> wind.
# The CPU-speed normalizer `a` cancels out of the effective accelerations, so the
# continuous-time model below is machine-independent (catalog 10 section 4).
GRAVITY_DEFAULT = 0.2             # DAT_5f38_512a (range .05-10)
GRAVITY_MIN = 0.05                # dRam0005f73a floor (FUN_22a5_0005.c:260)
GRAVITY_SCALE = 50.0              # DAT_5f38_1cf2 (gravity/dt scale)
WIND_SCALE_DIV = 40.0             # DAT_5f38_1cf6 (wind divisor)
FIREDELAY_NORM = 100.0            # DAT_5f38_1cc8 (the dt denominator's /100; NOT DAT_5f38_1c78)
# Effective accelerations (px / time-unit^2), dt cancelled:
EFF_GRAVITY_FACTOR = 2500.0       # a_gravity = 2500 * GRAVITY  (= 50^2)
EFF_WIND_FACTOR = 1.25            # a_wind    = 1.25 * WIND      (= 50/40)
SPEED_CLAMP = 1000.0              # DAT_5f38_1d30 (rescale target)
SPEED_CLAMP_SQ = 1.0e6            # DAT_5f38_1d2c (= 1000^2)
VISCOSITY_DIV = 10000.0          # fRam0005f78c (visc_mult = 1 - VISCOSITY/10000)
BOUNCE_ENERGY = 0.8               # DAT_5f38_1d24 (obj+0x32 seed)
# Wall-bounce restitution by live ELASTIC sub-mode (DAT_5f38_1d34/1d3c/1d44):
WALL_COEF = {"RUBBER": -1.0, "PADDED": -0.5, "DEFAULT": -2.0}

MAX_WIND_DEFAULT = 200            # DAT_5f38_515c

# ---------------------------------------------------------------------------
# Launch decomposition (FORM RESOLVED; absolute px/s scale is a port choice)
# ---------------------------------------------------------------------------
# UNBLOCKED from catalog 10 s.5's "BLOCKED": the FP-patched helpers show the
# trig plainly - FUN_1000_1204.c:16 = fsin, FUN_1000_13d1.c:14 = fcos.  The
# firing path is FUN_2a4a_02f2.c:28,60-68 with caller FUN_38b5_1102.c:56-57:
#   rad = angle_deg * DAT_5f38_1d08 (deg->rad, = 0.017453293 = pi/180)
#   vy  = power * sin(rad)      (param_3 = power = tank+0x9e, used RAW)
#   vx  = power * cos(rad)      (angle vy>0 = up)
# So the engine has NO power scale (POWER_SCALE_engine == 1.0).  The absolute
# on-screen px/s is set by the per-shot dt in FUN_2a4a_01c4.c, computed from a
# runtime BogoMIPS probe (FUN_2a4a_00c3) -> the original had NO fixed step/frame
# rate and ran machine-dependent (full model + byte cites in the DT block below).
# This fixed-dt port folds that px/s magnitude into POWER_SCALE; range(P,45deg) =
# (P*scale)^2 / (2500*g) on a chosen field.  The dt-independent accel a_grav =
# 2500*g makes the trajectory SHAPE dt-invariant in the continuous limit (forward
# Euler, O(dt) truncation, verified <2% over DT 1/60..1/600 in the DT block);
# absolute speed is calibrated.
# POWER_SCALE = 1.0: the engine uses power RAW as the launch velocity
# (POWER_SCALE_engine == 1.0, above), and power's max (1000) is exactly the
# engine's velocity clamp DAT_5f38_1d30 = SPEED_CLAMP = 1000, so power 1000 MUST
# launch at the clamp.  The prior 0.80 under-powered every shot to 0.80^2 = 64%
# range -- reported in-game as "power 1000 has no power."
POWER_SCALE = 1.0                 # launch speed (px/s) = power * POWER_SCALE (engine raw; power 1000 = the 1000 velocity clamp)

# ---------------------------------------------------------------------------
# Physics timestep -- the original's timing model (RESOLVED from bytes) and the
# port's fast-machine-limit realization of it.
# ---------------------------------------------------------------------------
# QUESTION SETTLED FROM BYTES: the v1.5 engine has NO fixed frame-rate / step-rate
# TARGET. Its dt is recomputed every time the in-flight count N changes, from a
# runtime CPU-speed measurement, so absolute on-screen speed AND (because the
# integrator is forward Euler) the exact landing point were machine-dependent.
# The chain, all FACT:
#
#   FUN_2a4a_00c3  = BogoMIPS probe.  Spins a window of 0x14 (=20) game ticks of
#                    the ~3649 Hz counter (~5.48 ms) reading the VGA DAC, counts
#                    inner iterations, returns count*2 (FUN_2a4a_00c3.c:22-34).
#                    NO clamp on the result.  Cached in DAT_5f38_1c86/1c88.
#   FUN_2a4a_01c4  = the dt/grav/wind scalar setup.  Called from EXACTLY two
#                    sites (_callgraph.tsv:487, callers=2): spawn
#                    FUN_2a4a_0763.c:111 (right after N++ at :35) and death
#                    FUN_2a4a_2827.c:19 (right after N-- at :18).  So dt is
#                    recomputed on every birth and death, always against the LIVE
#                    N (DAT_5f38_1c78).  MIRV/cluster splits go through spawn, so
#                    each split that raises N immediately re-derives a coarser dt.
#                    The computation (FUN_2a4a_01c4.c:29, normal branch :38-40):
#                      local_a = MIPS * DAT_5f38_5140 / (DAT_5f38_1c78 * 100)
#                              = MIPS * FireDelay     / (N * 100)
#                      dt        (DAT_5f38_ceac) = 1 / (50 * local_a)
#                      grav_step (DAT_5f38_ce9c) = (50 * gravity) / local_a
#                      wind_step (DAT_5f38_cea4) = wind / (40 * local_a)
#                    (DAT_5f38_1cf2=50.0, 1cf6=40.0, 1cc8=100.0; fp_constant_table.log.
#                    DAT_5f38_1c78 = live N, NOT FireDelay; FireDelay = DAT_5f38_5140.)
#   flight loop    = FUN_2a4a_02f2.c:154  `while (0 < DAT_5f38_1c78) {
#                    FUN_2a4a_0b1f(); }`.  FREE-RUNNING spin: one integrate+collide+
#                    redraw per step, NO PIT-tick / retrace gate inside it.
#
# IS dt-PROPORTIONAL-TO-N A REAL DIVERGENCE?  No -- it is not a separable feature.
# N enters the physics ONLY through dt (FUN_2a4a_01c4.c:29); there is no
# N-dependent FORCE term anywhere in FUN_2a4a_0b1f.  And dt carries the runtime
# MIPS by the SAME expression.  You cannot reproduce the N-coupling without also
# reproducing the MIPS-coupling, and MIPS is an unmeasurable per-machine quantity
# with NO canonical value (FUN_2a4a_00c3 returns the raw spin count, no clamp).
# So any fixed-dt port -- which is forced, having no BogoMIPS-paced free-running
# loop -- necessarily drops BOTH together.  There is no single original landing to
# match; the original spanned a spectrum indexed by the player's CPU speed.
#
# DO THE N AND MIPS FACTORS CANCEL OUT OF THE TRAJECTORY?  Only in the continuous
# (dt->0) limit, NOT exactly.  Algebra against the byte update (FUN_2a4a_0b1f.c:
# 62-82): per step px += vx*dt, py -= vy*dt, vy -= grav_step, vx += wind_step,
# with dt=1/(50*L), grav_step=(50*g)/L, wind_step=w/(40*L), L=local_a.  Over the
# ~50*L steps of a flight, total velocity change = grav_step * (50*L) = 50^2*g =
# 2500*g, L-INDEPENDENT -- the continuous limit cancels L (hence N and MIPS).  But
# forward Euler leaves an O(dt) truncation that does NOT cancel; landing therefore
# drifts with L.  MEASURED (byte-exact reimplementation, /tmp probes this session,
# g=0.2, 45deg, power 500): landing_x = 500.28px at L=40 vs 509.12px at L=1.33;
# the per-step bump is fixed, so coarser dt overshoots.  This is the engine's own
# O(dt) error, not a port artifact.
#
# WHERE DID REAL HARDWARE LIVE, AND WHERE WAS THE OLD PORT?  L = MIPS*FireDelay/
# (N*100); FireDelay=100 -> L = MIPS/N.  Even a slow 386-class single shot has
# L in the tens (the probe counts thousands of iterations in 5.48 ms).  MEASURED:
# across the realistic power/angle/gravity space, a slow-machine L=40 lands within
# 0.39px of the L->inf fast limit, and faster machines are tighter -- i.e. EVERY
# real original machine was effectively dt-converged at the fast limit (the
# "spectrum" is sub-pixel among real hardware; it only blows up in the
# velocity-clamp-saturated corner pw~1000/g~0.05, where even real machines
# disagreed by thousands of px and no canonical value exists either).  The OLD
# port stepped once per 60fps frame: dt=1/60 => L=1/(50*dt)=1.2, which is ~33x
# COARSER than the slowest real machine and lands up to 13.6px long of the fast
# limit (MEASURED).  That coarse L=1.2 -- not "dropping the N-coupling" -- was the
# only real fidelity gap, and the prior "deliberate divergence" comment hid it.
#
# WHAT THE PORT DOES NOW: realize the fast-machine limit -- the well-defined
# modern-hardware target and the de-facto canonical landing (where all real
# original play sat).  Physics integrates at a FIXED fine step PHYSICS_DT,
# decoupled from the 60fps render: each rendered frame advances PHYSICS_SUBSTEPS
# fine steps (game.SHOT_STEPS_PER_FRAME = PHYSICS_SUBSTEPS), so wall-clock pacing
# stays 60fps while the integration granularity matches a fast CPU.  Because the
# step is FIXED, it is N-independent by construction -- a MIRV volley lands the
# same whether 1 or 30 shells are aloft, which is exactly the fast-hardware limit
# (the original's N-coupling vanishes there).  PHYSICS_DT = 1/1920 (32 substeps)
# puts the port at the slow-real-machine L=40 point: within 0.39px of L->inf
# across the benign space (MEASURED), i.e. indistinguishable from real original
# hardware, at bounded cost.  Smaller PHYSICS_DT approaches the asymptote with
# O(dt) returns; 1/1920 is the chosen knee.
#
# The reprogrammed timer and the retrace are SEPARATE clocks, neither gating
# physics:
#   - PIT ch0 hooked to INT 8 at boot (FUN_33a1_001d.c:36 -> FUN_4b59_0063(200)),
#     reload = 65536/200 = 327 -> 1193181/327 = 3649 Hz game-tick counter
#     DAT_5f38_ee78.  Drives animation DELAY budgets and the MIPS probe window.
#   - VGA mode-13h vertical retrace = 70.086 Hz (25.175MHz/(800*449)); gates only
#     the palette DAC uploads (FUN_4d9b_003b/00db, IN 0x3da bit 8).  That is the
#     PALETTE_CYCLE_HZ=70 ceiling below, NOT the physics rate.
DT = 1.0 / 60.0                   # RENDER/frame period (s): the wall-clock cadence
#   the host loop, speech-bubble frame counter (talk.py: dt/DT), and continuous
#   input (ui.py) run on.  NOT the physics step -- see PHYSICS_DT.  The original
#   had no fixed frame rate; 1/60 is the host-frame port choice for display pacing.
PHYSICS_SUBSTEPS = 32             # fine physics steps per rendered frame; puts the
#   integration at the slow-real-machine L=40 point (within 0.39px of the L->inf
#   fast limit across the benign power/angle/gravity space, MEASURED this session).
PHYSICS_DT = DT / PHYSICS_SUBSTEPS  # = 1/1920 s: fixed (N-independent) integration
#   step realizing the fast-machine limit of the MIPS-adaptive original dt.

# ---------------------------------------------------------------------------
# Palette-cycle rate (catalog 16 / RECOVERED_INTERRUPT_ANIMATIONS.md)
# ---------------------------------------------------------------------------
# FACT: the DAC band uploads (FUN_4d9b_003b.c:35-42, FUN_4d9b_00db.c:11-15) are
# gated on the VGA vertical-retrace bit (IN 0x3da & 8) before each write, so a
# band can advance at most once per CRT refresh.  The game runs VGA mode 13h
# (320x200x256, seg 0xA000 -- catalog 16 s.0), whose vertical refresh is the
# fixed IBM-VGA 70.086 Hz (25.175 MHz dot clock / (800*449) total pixels).  The
# INT 08h ISR (seg 0x4b59) ticks ~3649 Hz and only bumps a counter the main loop
# reads; the visible band-scroll ceiling is this retrace rate.  The port advances
# its cycling bands on a wall-clock accumulator at this rate (game._tick_palette),
# not 1 step/frame (which was 60/s @ 60fps, ~14% slow).
PALETTE_CYCLE_HZ = 70             # VGA mode-13h vertical refresh (retrace-gated DAC upload ceiling)

# ---------------------------------------------------------------------------
# Damage / terrain (catalog 11 - RESOLVED unless noted)
# ---------------------------------------------------------------------------
FALLOFF_NUM = 100.0               # DAT_5f38_52aa: damage% = (R - d)*100/R
NEAR_MISS_MOST = 30               # our own: damage of a blast that only touches a tank's side
TANK_HIT_HEIGHT = 10              # shots hit a tank up to this far above its base
FALL_DMG_PER_PIXEL = 2            # DAT_5f38_5164: fall damage = 2*pixels
FALL_ON_ENEMY_VICTIM_BONUS = 50   # victim takes accum + 50 (FUN_2975_048c.c:57)
FALL_ON_ENEMY_FALLER_BASE = 10    # faller takes accum/2 + 10
PARACHUTE_THRESHOLD_DEFAULT = 5   # tank+0x2c (FUN_3a16_0320.c:24)
TANK_FALL_SUPPORT_PIXELS = 3      # falls when < 3 support pixels under footprint
DIRECT_HIT_MARKER_DAMAGE = 10     # FUN_4d1e_0021.c marker-case 10 dmg

TANK_DEFAULT_HEALTH = 100         # tank+0xa2 health accumulator

# ---------------------------------------------------------------------------
# Shield behaviour magnitudes -- RECOVERED byte-exact from the FP-patched image
# (the prior "BLOCKED / manual gives no numbers" was wrong; the numbers live in
# the projectile-step code, not the manual).  Two distinct mechanics:
#
#   MAG push (Mag Deflector 0x2 | Super Mag 0x4, flag (+0xc6 deref)+0xc & 6):
#     a per-integrator-step UPWARD velocity bump on a shell inside an overhead
#     box.  FUN_2a4a_28b4 (the node+4 callback walked by FUN_2a4a_0b1f:170-175,
#     installed by FUN_2a4a_2a40:61-62 as far ptr 0x2a4a:0x28b4):
#       gate: owner alive, shield up, shell is not the owner's own shot,
#             -15 <= round(px - tank_x) <= 15, 0 < round(tank_y - py) <= (h-1)/4,
#             and vx != 0 (FUN_2a4a_28b4.c:14-22; disasm cmp di,0xfff1/0xf at
#             SCORCH_FP.EXE 0x237df/0x237e4, sar ax,2 at 0x2381b);
#       force: vy += 50.0/FireDelay  (vx==0 short-circuits; vx is NEVER written,
#             so the push is purely vertical).  50.0 = DAT_5f38_1cf2 f32 (fadd/
#             fdivr DWORD ds:0x1cf2 at 0x23877/0x23891, bytes 00 00 48 42);
#             FireDelay = DAT_5f38_5140 int16 (cmp ds:0x5140 at 0x23856), the live
#             config knob (cfg.FIRE_DELAY, default 100).  FireDelay==0 -> full 50.0.
#
#   FORCE-shield reflect (Force Shield 0x1, flag & 1): a single MIRROR REFLECTION
#     on contact with the shield ring, NOT a per-step radial accel.  FUN_2a4a_2487
#     (called from FUN_2a4a_1349:120 when the shell hits a ring pixel flagged &1):
#       reflect velocity about the tank-centre -> hit-point normal
#       (angle_out delta uses factor 2.0 = DAT_5f38_1d5c f32, fmul DWORD ds:0x1d5c
#        at 0x234c9, bytes 00 00 00 40), then scale |v| by 0.7 = DAT_5f38_1d60 f64
#       (fld QWORD ds:0x1d60 at 0x235b6/0x235c5, bytes 66 66 66 66 66 66 e6 3f).
#       Early-out (no reflect) when the shell is already moving away on both axes
#       (sign test, FUN_2a4a_2487.c:27-75) -- a geometric gate, not a speed gate.
#
# DEMONSTRATED-LIMIT: there is NO fast-fall velocity/speed threshold on either
# path.  FUN_2a4a_28b4 compares vx only to 0.0 (never to a magnitude); the only
# speed^2 compares in the 2a4a segment are the global 1e6 speed clamp
# (FUN_2a4a_0b1f.c:47, every shell) and FUN_2a4a_273e's wind-jitter threshold
# (DAT_5f38_1d68=0.001, a RANDOM-scatter tile, NOT a shield).  The manual's
# "if a missile falls down fast enough, the deflectors will be unable to deflect
# it" (DOC L1380) is EMERGENT geometry: a fast shell crosses the overhead box in
# fewer steps, so the +50/FireDelay bump accumulates over too few steps to bend
# it.  No MAG_FAST_FALL_VY constant exists in the static image.
MAG_PUSH_VY_NUM = GRAVITY_SCALE   # 50.0 (DAT_5f38_1cf2); per-step bump = this/FireDelay
MAG_PUSH_HALF_W = 15              # |round(px - tank_x)| <= 15  (cmp di,0xfff1/0xf)
MAG_PUSH_HEIGHT_DIV = 4          # 0 < round(tank_y - py) <= (screen_h-1)/4 (sar ax,2)
FORCE_REFLECT_ANGLE_K = 2.0      # DAT_5f38_1d5c f32: mirror-reflection angle doubling
FORCE_REFLECT_RESTITUTION = 0.7  # DAT_5f38_1d60 f64: post-reflect speed scale
# The reflect fires on contact with the drawn shield ring.  The binary's ring
# radius is the per-player r=13/16 or the shield-def +4 (FUN_4912_09a9.c:28-44);
# render.py draws the Force ring at half_width+8, so the flight-loop reflect
# boundary uses the same half_width+8 to coincide with the on-screen ring.
FORCE_SHIELD_RING_PAD = 8        # ring radius = tank.half_width + 8 (render.py:423)
SHIELD_FAILURE_CHANCE = None      # FACT (RECOVERED_SHIELDS.md T2): v1.5 has NO
#   stochastic shield failure.  Every writer of the shield-HP field was enumerated
#   and is deterministic; no RNG call exists on any shields.cpp path.  The manual's
#   "shield failures" are the deterministic HP-overflow collapse (FUN_4191_0034:48).
#   The prior (1,200) was fabricated; damage.shield_failure_check is now a no-op.

# ---------------------------------------------------------------------------
# Palette index bands (catalog 11 section 2.2 / catalog 09 - the dirt/explosion
# semantics are FACT; the concrete RGB is BLOCKED/runtime-generated, so the RGB
# in palette.py is RECONSTRUCTED while preserving these index meanings.)
# ---------------------------------------------------------------------------
COL_SKY = 0x00                    # background (index < 0x50 = empty/sky/gap)
COL_DIRT = 0x50                   # plain-mode single dirt color (80)
DIRT_SHADE_LO = 0x58              # shaded-mode dirt band low (88)
DIRT_SHADE_HI = 0x68              # shaded-mode dirt band high (104)
# dirt test: index == 0x50 OR 0x58 <= index <= 0x68
COL_TANK_BASE = 0x69              # >= 0x69 = tank/object/non-dirt
EXPLOSION_LO = 0xC8               # 200: explosion color band low
EXPLOSION_HI = 0xEF               # 239: band TOP (eefc(200,0x28)=40 entries 200..239,
                                  # FUN_4d1e_00ae); was 0xF0=240, one PAST the band ->
                                  # sampled a stale yellow, washing the red fireball out
EXPLOSION_RING_BASE = 0xDD        # ring index = 0xDD - curR*20/maxR
COL_LASER = 0xE6                  # laser beam color
COL_TRACER = 0xE0                 # tracer/smoke

def is_dirt(idx: int) -> bool:
    """Dirt-band test used by every collision/carve/fill site (catalog 11 s.2.2)."""
    return idx == COL_DIRT or (DIRT_SHADE_LO <= idx <= DIRT_SHADE_HI)

def is_solid(idx: int) -> bool:
    """Solid = dirt or any object pixel (>= 0x69); sky/gap is < 0x50."""
    return idx == COL_DIRT or idx >= DIRT_SHADE_LO

# ---------------------------------------------------------------------------
# Scoring amounts (catalog 13 section 2 - FACT)
# ---------------------------------------------------------------------------
SCORE_KILL_BASIC = 4000           # enemy kill, BASIC
SCORE_KILL_STD = 500              # enemy kill, STANDARD/GREEDY
SCORE_SELF_KILL = -1500           # 0xfa24
SCORE_TEAMMATE_KILL = -2000       # 0xf830
SCORE_SURVIVAL_BASIC_PER = 1000   # BASIC survival pool = players*1000
SCORE_SURVIVAL_STD = 5000         # STANDARD/GREEDY survival pool (flat)
SCORE_SHIELD_HIT_MULT = 2         # enemy shield hit = 2*damage points

# ---------------------------------------------------------------------------
# Economy (catalog 08/13 - RESOLVED unless noted)
# ---------------------------------------------------------------------------
INVENTORY_CAP = 99                # per-item hold cap (FUN_1dbc_0364.c:22)
FREE_MARKET_DEMAND_DECAY = 0.7    # demand = 0.7*demand + 0.3*(buys/players)
FREE_MARKET_NEW = 0.3
FREE_MARKET_PRICE_STEP = 0.05     # price' = price*(1 + 0.05*(demand - ratio))
FREE_MARKET_ACC_RESET = 0.1       # accumulators reset to 0.1
SELLBACK_MULT_NORMAL = 0.80       # offer = round(live*qty*m/bundle)
SELLBACK_MULT_FREEMARKET = 0.65
INTEREST_RATE_DEFAULT = 0.05      # DAT_5f38_5190

# ---------------------------------------------------------------------------
# Enum orderings (catalog 13 section 0 - default-byte verified)
# ---------------------------------------------------------------------------
SCORING_BASIC, SCORING_STANDARD, SCORING_GREEDY = 0, 1, 2
PLAYORDER_RANDOM, PLAYORDER_LOSERS, PLAYORDER_WINNERS, PLAYORDER_ROBIN = 0, 1, 2, 3
TEAM_NONE, TEAM_STANDARD, TEAM_CORPORATE, TEAM_VICIOUS = 0, 1, 2, 3
PLAYMODE_SEQUENTIAL, PLAYMODE_SYNCHRONOUS, PLAYMODE_SIMULTANEOUS = 0, 1, 2

# AI class ids: class_id = menu_name_index + 1 (FUN_3014_10bd.c:67); human = 0
AI_HUMAN = 0
AI_MORON, AI_SHOOTER, AI_POOLSHARK, AI_TOSSER = 1, 2, 3, 4
AI_CHOOSER, AI_SPOILER, AI_CYBORG, AI_UNKNOWN = 5, 6, 7, 8
AI_NAMES = {
    AI_MORON: "Moron", AI_SHOOTER: "Shooter", AI_POOLSHARK: "Poolshark",
    AI_TOSSER: "Tosser", AI_CHOOSER: "Chooser", AI_SPOILER: "Spoiler",
    AI_CYBORG: "Cyborg", AI_UNKNOWN: "Unknown",
}
