"""Projectile physics integrator - function-for-function port of the v1.5 engine.

Ground truth (READ-ONLY RE, binary never executed):
  FUN_2a4a_02f2  shot driver / fixed-step loop (decompiles/FUN_2a4a_02f2.c)
  FUN_2a4a_0763  spawn: seeds pos/vel, +0x4c guidance cb (FUN_2a4a_0763.c)
  FUN_2a4a_01c4  per-shot dt/grav/wind scalar setup (FUN_2a4a_01c4.c)
  FUN_2a4a_0b1f  per-step integrator + bounce apply (FUN_2a4a_0b1f.c)
  FUN_2a4a_1349  projectile-vs-boundary handler (FUN_2a4a_1349.c)
  FUN_2a4a_1f5a  reposition/redraw at boundary (FUN_2a4a_1f5a.c)
  FUN_2a4a_2228  DETONATION dispatch (FUN_2a4a_2228.c) -> "die" in this port

Wall sub-modes (catalogs/04_menus_ui.md:414, 03_config_schema.md:113):
  NONE      no effect (fly off; tracked to EDGES_EXTEND then removed)
  CONCRETE  bounce, white  - side/ceiling reflect coef -2.0
  PADDED    absorb, green  - side/ceiling reflect coef -0.5
  RUBBER    bounce, red    - side/ceiling/floor reflect coef -1.0 (perfect elastic)
  SPRING    bounce+kick,   - reflect coef -2.0 (the |coef|>1 is the pinball kick);
            cyan             also floor-bounces (modes 3/4), FUN_2a4a_1349.c:69-88
  WRAP      yellow         - per FUN_2a4a_1349.c side/ceiling DETONATE (see note)
  RANDOM/ERRATIC           - resolved to a concrete 0..5 per round/shot before flight

Per-step force model (RESOLVED, catalog 10 s.2/s.6, FUN_2a4a_0b1f.c:44-82),
forward (explicit) Euler in this exact order:

    clamp:   if vx*vx + vy*vy > 1e6:  rescale (vx,vy) to |v| = 1000   (:47-55)
    move:    px += vx*dt ;  py -= vy*dt                               (:62-68)
    drag:    if mode != 1 and visc_mult != 1: vx,vy *= visc_mult      (:72-78)
    gravity: vy -= G_step                                            (:79-80)
    wind:    vx += W_step                                            (:81-82)

The CPU-speed-and-N normalizer `local_a` (FUN_2a4a_01c4.c:29) cancels out of the
trajectory only in the CONTINUOUS (dt->0) limit -- the effective accelerations
below are dt-independent, but the engine integrates with forward Euler, whose
O(dt) truncation does NOT cancel (so the original's landing was machine- and
N-dependent; see constants.PHYSICS_DT's block).  With a fixed step:

    a_gravity = 2500 * GRAVITY  (= 50^2, DAT_5f38_1cf2^2)   vy -= a_gravity*dt
    a_wind    = 1.25 * WIND     (= 50/40, 1cf2/1cf6)        vx += a_wind*dt

The port integrates at the fixed fine PHYSICS_DT (constants.py), realizing the
fast-machine limit where that truncation is negligible and the landing is
N-invariant -- the de-facto canonical behavior all real original hardware sat at.

Screen Y grows downward; py -= vy*dt means vy > 0 is "up".

Launch decomposition (UNBLOCKED via the FP-patched helpers; catalog 10 s.5 had
this BLOCKED but FUN_1000_1204.c:16 is now plainly `fsin` and FUN_1000_13d1.c:14
is `fcos`):

    FUN_2a4a_02f2.c:28   local_a = angle_deg * DAT_5f38_1d08   (deg->rad = pi/180)
    FUN_2a4a_02f2.c:60   FUN_1000_1204(local_a)  -> sin(angle) in ST0
    FUN_2a4a_02f2.c:63   ST0 = power * sin(angle)              -> vy   (param_3 = power)
    FUN_2a4a_02f2.c:65   FUN_1000_13d1(local_a)  -> cos(angle) in ST0
    FUN_2a4a_02f2.c:68   ST0 = power * cos(angle)              -> vx
    caller FUN_38b5_1102.c:56-57: param_3 = tank+0x9e (power),
           param_4 = (win? angle : 180-angle) in degrees.

So the engine form is vx = power*cos(rad), vy = power*sin(rad), power used RAW
(no engine-side power scale).  The absolute px/s scale on screen is set by the
per-shot dt in FUN_2a4a_01c4.c, which is computed from a runtime BogoMIPS probe
(FUN_2a4a_00c3) -> the original had NO fixed frame/step-rate target and its
absolute speed was machine-dependent (full timing model + byte cites in
constants.DT's block).  The trajectory SHAPE is dt-invariant in the continuous
limit (a_grav = 2500*g is dt-free; the integrator is forward Euler so smaller dt
just reduces O(dt) truncation), so the fixed-dt port carries the px/s magnitude
in the calibrated POWER_SCALE; the decomposition FORM above is the recovered
ground truth.
"""
import math

from . import constants as C
from . import guidance
from .objects import Projectile

# deg->rad, DAT_5f38_1d08 on the firing path / DAT_5f38_6100 = 0.017453293 on the
# arc-preview path (byte-confirmed, catalogs/fp_constant_table.log:144).
DEG2RAD = 0.017453293

TURRET_LEN = 12.0

# Boundary-handler return codes (mirror of FUN_2a4a_1349's effect on the
# integrator's DAT_5f38_ce98 / DAT_5f38_ce9a state machine).
_NONE = 0       # no boundary crossed this step (ce9a == 0, ce98 == 0)
_WALL_X = 1     # reflected off a side wall (sets ce9a = 1)  -> vx *= coef
_WALL_Y = 2     # reflected off ceiling/floor (sets ce9a = 2) -> vy *= coef
_DIE = 3        # absorbed / detonated (sets ce98 = 1)        -> remove from flight


def launch(tank, cfg, weapon, power=None, angle=None):
    """Build the projectile leaving `tank`'s muzzle (spawn FUN_2a4a_0763).

    Velocity decomposition per FUN_2a4a_02f2.c:28-68 (UNBLOCKED, see module
    docstring): rad = angle_deg * DEG2RAD; vx = v*cos(rad), vy = v*sin(rad),
    with vy > 0 = up.  `v = power * POWER_SCALE`: the engine uses power raw and
    folds the px/s scale into the MIPS-adaptive dt (FUN_2a4a_01c4.c) which is
    not statically pinned; the browser port carries it in POWER_SCALE.

    FUN_2a4a_0763.c:46-47 seeds px/py (obj+0x14/+0x1c) from the integer launch
    coords param_6/param_7; obj+0x32 bounce energy seeded 0.8 (line 86,
    DAT_5f38_1d24); obj+0x30 bounce counter zeroed (line 87).
    """
    if angle is None:
        angle = tank.angle
    # Ballistic guidance acts at LAUNCH: keep the angle, solve the POWER for the
    # chosen target (DOC L1300, catalog 02 A.2).  Only when the caller did not
    # already supply an explicit power (e.g. a pre-solved game hook passing the
    # wind-corrected guidance.solve_ballistic_power result).  The in-launch solve
    # is drag/wind-free (launch has no world dims); the game hook supplies the
    # wind-corrected refinement.  See guidance.py module note.
    if power is None and getattr(tank, "selected_guidance", None) == 34 \
            and weapon.behavior not in guidance._IGNORES_GUIDANCE:
        solved = guidance.solve_ballistic_power_launch(cfg, tank, weapon)
        if solved is not None:
            power = solved
    if power is None:
        power = tank.power
    rad = angle * DEG2RAD                      # FUN_2a4a_02f2.c:28 angle*DAT_5f38_1d08
    cos_a, sin_a = math.cos(rad), math.sin(rad)
    pivot_x = tank.x
    pivot_y = tank.y - 4
    px = pivot_x + cos_a * TURRET_LEN
    py = pivot_y - sin_a * TURRET_LEN
    v = power * C.POWER_SCALE
    vx = v * cos_a                             # FUN_2a4a_02f2.c:68 power*cos -> vx (+0x04)
    vy = v * sin_a                             # FUN_2a4a_02f2.c:63 power*sin -> vy (+0x0c)
    proj = Projectile(tank, weapon, px, py, vx, vy)
    # Install the +0x4c guidance predicate (FUN_2a4a_0763.c:99-110 analog):
    # reads tank.selected_guidance + guidance_target/_pt, builds proj.guidance.
    # Returns None (no guidance) for unguided shots and guidance-ignoring weapons.
    guidance.attach(tank, cfg, weapon, proj)
    return proj


def step(proj, cfg, dt=C.PHYSICS_DT, tanks=None):
    """One forward-Euler step, listing-order from FUN_2a4a_0b1f.c:44-82.

    Order is load-bearing (catalog 10 s.3): position uses the velocity carried
    from the previous step (explicit Euler), then drag, then gravity/wind update
    velocity for the next step.

    `tanks` (optional, keyword) is the live tank list forwarded to the guidance
    predicate so Heat can scan for the nearest enemy in range.  All existing
    positional callers (game._step_flight, ai._simulate_landing) are unaffected;
    they pass no tanks and Heat is simply inert for them.  See guidance.py GAME
    HOOK note for the 1-line game change that supplies it.
    """
    proj.prev_px, proj.prev_py = proj.px, proj.py

    # Step 0: guidance predicate (+0x4c).  FUN_2a4a_0b1f.c:40-46 fires it BEFORE
    # the clamp/move; it steers vx/vy in place and returns nonzero to stay live.
    if proj.guidance is not None:
        guidance.apply(proj, cfg, tanks=tanks)

    # Step A: velocity-magnitude clamp.  FUN_2a4a_0b1f.c:44-55.
    #   local_a = vy*vy + vx*vx ; if (DAT_5f38_1d2c=1e6) < local_a:
    #   v /= (speed / DAT_5f38_1d30) where 1d30 = 1000.  Speed-helper is
    #   FUN_1000_0fc8 (sqrt magnitude).  v /= (sp/1000) == v * (1000/sp).
    sp2 = proj.vx * proj.vx + proj.vy * proj.vy
    if sp2 > C.SPEED_CLAMP_SQ:
        sp = math.sqrt(sp2)
        proj.vx = proj.vx / (sp / C.SPEED_CLAMP)
        proj.vy = proj.vy / (sp / C.SPEED_CLAMP)

    # Step B: position integration.  FUN_2a4a_0b1f.c:62-68.
    #   px += vx*dt ; py -= vy*dt   (dt = DAT_5f38_ceac).  Pre-bounce velocity is
    #   saved to DAT_5f38_e4dc/e4e4 (lines 70-71) -> proj.saved_vx/vy below.
    proj.px += proj.vx * dt
    proj.py -= proj.vy * dt
    proj.saved_vx = proj.vx                    # DAT_5f38_e4dc (FUN_2a4a_0b1f.c:70)
    proj.saved_vy = proj.vy                    # DAT_5f38_e4e4 (FUN_2a4a_0b1f.c:71)

    # Step C: air viscosity (multiplicative drag).  FUN_2a4a_0b1f.c:72-78.
    #   Only when obj mode (+0x4a) != 1 AND DAT_5f38_5178 != 1.0.
    vm = cfg.viscosity_mult
    if proj.mode != 1 and vm != 1.0:
        proj.vx *= vm
        proj.vy *= vm

    # Step D: gravity then wind, applied to velocity.  FUN_2a4a_0b1f.c:79-82.
    #   (still inside the mode != 1 guard) vy -= DAT_5f38_ce9c ; vx += DAT_5f38_cea4.
    #   Effective accelerations with the dt-cancellation (catalog 10 s.4):
    #   ce9c == a_grav*dt, cea4 == a_wind*dt.
    if proj.mode != 1:
        a_grav = C.EFF_GRAVITY_FACTOR * cfg.GRAVITY
        proj.vy -= a_grav * dt
        if cfg.wind and not proj.state.get("windless"):
            a_wind = C.EFF_WIND_FACTOR * cfg.wind
            proj.vx += a_wind * dt

    # round px,py -> integer screen coords (FUN_1000_14df ROUND).  FUN_2a4a_0b1f.c:86-91.
    proj.sx = int(round(proj.px))
    proj.sy = int(round(proj.py))


def apogee_reached(proj):
    """Y-velocity at/over apogee (vy <= 0).  MIRV/Death's Head split trigger.

    game.py latches the crossing with `prev_vy > 0 >= proj.vy`; this predicate
    is kept for callers that test the post-step sign directly.
    """
    return proj.vy <= 0.0


def handle_walls(proj, cfg, w, h):
    """Reflect / wrap / absorb at the field edges - port of FUN_2a4a_1349
    (boundary detect + reposition) composed with FUN_2a4a_0b1f.c:107-160
    (restitution-coefficient selection and application).

    Live wall sub-mode is DAT_5f38_5154 (cfg.live_elastic), one of
    NONE/CONCRETE/PADDED/RUBBER/SPRING/WRAP/RANDOM/ERRATIC (0..7); RANDOM/ERRATIC
    are resolved to a concrete 0..5 mode per round/shot (catalog 13 s.0,
    FUN_2a4a_0b1f.c:197-198) so by the time a projectile is in flight
    live_elastic is already in 0..5.

    Returns False when the projectile leaves the tracked field or detonates
    against a boundary (mirror of DAT_5f38_ce98 == 1 -> FUN_2a4a_2228 / off-field
    EDGES_EXTEND track-out); True when it stays in flight (possibly after a
    bounce that mutated px/py/vx/vy in place).
    """
    mode = cfg.live_elastic if hasattr(cfg, "live_elastic") else cfg.elastic
    ext = cfg.EDGES_EXTEND
    x, y = proj.px, proj.py

    # --- boundary detection (FUN_2a4a_1349.c:19-88) --------------------------
    # Field bounds: DAT_5f38_ef42 = left, ef3c = right, ef40 = ceiling (top),
    # ef38 = floor (bottom).  Here those are 0, w-1, 0, h-1 respectively.
    left, right, ceil_y, floor_y = 0.0, float(w - 1), 0.0, float(h - 1)
    code = _NONE
    reflect_to = None        # snapped screen coord for the reflected axis

    # Side walls.  FUN_2a4a_1349.c:19-50.
    if x < left or x > right:
        if mode == 0:                          # NONE: only die once past EDGES_EXTEND
            # FUN_2a4a_1349.c:44 gate is (x < ef42 - 513e) || (ef3c + 513e < x).
            # ef42 = left = 0, ef3c = right = w-1, 513e = EDGES_EXTEND.  Use the
            # binary's bounds exactly (right edge is w-1, not w).
            if x < left - ext or x > right + ext:
                return False                   # (catalog: NONE = fly off, tracked to ext)
            return True
        if mode == 5:                          # WRAP: side wall -> DETONATE (FUN_2a4a_2228)
            # GROUND TRUTH FUN_2a4a_1349.c:21-26: live mode 5 at a side wall calls
            # FUN_2a4a_2228 (detonation dispatch) and sets ce98=1.  The catalog 07
            # paraphrase ("wrap to other edge") is contradicted by these bytes; the
            # airborne projectile detonates, it does not wrap.  See module notes.
            return False
        # CONCRETE/PADDED/RUBBER/SPRING (1..4): reflect off the side wall (ce9a = 1).
        code = _WALL_X
        if mode == 1:
            # CONCRETE snaps to the OPPOSITE edge column, byte-exact
            # FUN_2a4a_1349.c:27-33: iVar3 = ef42; if (x < ef42) iVar3 = ef3c;
            # i.e. left-exit -> snap to RIGHT (ef3c), right-exit -> snap to LEFT
            # (ef42).  The snapped column is then written back as px in
            # FUN_2a4a_0b1f.c:147-150 and the struck-axis velocity is scaled by the
            # CONCRETE coef -2.0 (DAT_5f38_1d44).  NOTE: the v1.5 manual (SCORCH.DOC
            # L1924 "CONCRETE walls will block shots from going off screen") describes
            # a block; the shipped bytes instead reposition to the far edge then
            # reverse-and-double vx.  Bytes are authoritative here; the manual prose
            # diverges.  (Mode 5 WRAP, the documented wrap, detonates per :21-26.)
            reflect_to = right if x < left else left
        else:
            # PADDED/RUBBER/SPRING snap to the SAME edge column, FUN_2a4a_1349.c:34-40:
            # iVar3 = ef3c; if (x < ef42) iVar3 = ef42;  i.e. left-exit -> ef42,
            # right-exit -> ef3c.
            reflect_to = left if x < left else right

    # Ceiling.  FUN_2a4a_1349.c:51-68.  Only modes != 0 and != 1 bounce; CONCRETE
    # (1) and NONE (0) do not reflect off the ceiling here.
    elif y < ceil_y:
        if mode == 0 or mode == 1:
            # NONE/CONCRETE: ceiling is not a reflector in 1349; for NONE the shell
            # simply continues (it will only die past the side EDGES_EXTEND or on
            # terrain).  Keep it in flight; clamp the screen coord like _1f5a.
            return True
        if mode == 5:                          # WRAP ceiling -> detonate (1349:53-58)
            return False
        code = _WALL_Y
        reflect_to = ceil_y

    # Floor.  FUN_2a4a_1349.c:69-88.  Only RUBBER (3) and SPRING (4) bounce off
    # the floor; everything else detonates.
    elif y >= floor_y:
        if mode == 3 or mode == 4:             # RUBBER / SPRING floor bounce
            # Slow-bounce floor STOP, byte-exact (FUN_2a4a_1349:148f-14b9,
            # RECOVERED_MISC.md T2): a RUBBER/SPRING shell on the floor row whose
            # pre-bounce vertical velocity is in the band -50 < vy < 50 STOPS
            # (detonates) rather than bouncing.  1d4c=-50.0 (f64), 1cf2=50.0 (f32),
            # e4e4=pre-bounce vy.  The band is symmetric, so the port's vy sign
            # convention does not matter.
            if -50.0 < proj.vy < 50.0:
                return False                   # detonate: too slow to keep bouncing
            code = _WALL_Y
            reflect_to = floor_y
        else:
            return False                       # detonate on floor (FUN_2a4a_2228)

    if code == _NONE:
        return True

    # --- restitution coefficient + apply (FUN_2a4a_0b1f.c:120-159) -----------
    proj.bounce_count += 1                      # obj+0x30 ++ (FUN_2a4a_0b1f.c:121-122)

    # Coefficient by live wall mode, FUN_2a4a_0b1f.c:123-132 (with DAT_5f38_1c7a
    # == 0, which holds for plain field-edge bounces; the 1c7a != 0 branch at
    # :134-138 is the SHIELD-DEFLECT path armed by FUN_2a4a_2487 on a deflector-
    # shield hit, not a field edge, so it is out of handle_walls' scope):
    #   RUBBER(3) -> DAT_5f38_1d34 = -1.0
    #   PADDED(2) -> DAT_5f38_1d3c = -0.5
    #   default (CONCRETE 1 / SPRING 4 / other) -> DAT_5f38_1d44 = -2.0
    # SPRING(4) takes the default -2.0: that >1 magnitude IS the "pinball kick"
    # the manual describes (catalogs/04_menus_ui.md:414); SPRING is not a saved-
    # velocity restore.
    if mode == 3:
        coef = C.WALL_COEF["RUBBER"]            # DAT_5f38_1d34 = -1.0
    elif mode == 2:
        coef = C.WALL_COEF["PADDED"]            # DAT_5f38_1d3c = -0.5
    else:
        coef = C.WALL_COEF["DEFAULT"]           # DAT_5f38_1d44 = -2.0

    # Bounce-energy decay after the 6th bounce.  FUN_2a4a_0b1f.c:141-145:
    #   if (obj+0x30 > 6) { coef *= obj+0x32 ; obj+0x32 *= DAT_5f38_1d24 (=0.8) }
    if proj.bounce_count > 6:
        coef *= proj.bounce_energy
        proj.bounce_energy *= C.BOUNCE_ENERGY

    # Reposition to the wall, then scale the struck-axis velocity by coef.
    # FUN_2a4a_0b1f.c:147-159 writes px/py back from the snapped integer screen
    # coords (&DAT_5f38_e34a / e412) and multiplies vx (ce9a==1) or vy (ce9a==2).
    if code == _WALL_X:
        proj.px = reflect_to
        proj.vx *= coef
    else:                                       # _WALL_Y
        proj.py = reflect_to
        proj.vy *= coef

    proj.sx = int(round(proj.px))
    proj.sy = int(round(proj.py))
    return True
