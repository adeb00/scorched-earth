"""Hostile-sky hazards: the recursive fractal LIGHTNING bolt and the per-turn
strike hook (segment 480f; sky weather tick FUN_42c2_1789 / FUN_42c2_1733).

Ground truth (primary-source decompiles + catalog 06 section 2.2):
  - SKY enum (catalog 03 / 06 s.2.1): PLAIN STORMY STARS SHADED SUNSET CAVERN
    BLACK RANDOM.  RANDOM picks any type EXCEPT BLACK at round start
    (06_messages_world.md:93, SCORCH.DOC:L1968-1974).
  - The ONLY documented hostile-sky attack in v1.5 is LIGHTNING, emitted by the
    STORMY sky (06_messages_world.md:104,131; SCORCH.DOC:L1972-1974).  There are
    NO meteor showers in v1.5 (06_messages_world.md:133 flags the task term as
    having zero binary/manual evidence); this module implements lightning only.
  - HOSTILE_ENVIRONMENT=OFF neutralises the damage but keeps the visual
    (06_messages_world.md:131, SCORCH.DOC:L1985-1990).

Lightning generator (FUN_480f_0390, FACT):
  Recursive bolt from a start point down to the ground row DAT_5f38_ef38 (the
  bottom clip extent; 16_video.md:49).  Each call (decompile lines cited):
    - draw one segment via the laser tracer FUN_271b_0733 from (x, y) to
      (x + rng(dy+1) - dy//2, target_y), where dy = target_y - y     (:14-18)
    - terminate when y == target_y                                    (:13)
    - branch gate: rng(10) > 7  (values {8,9} -> 2/10 = 20%) AND
      depth DAT_5f38_ee42 < 0xd (13).  TWO nested branch chances per node,
      each incrementing the depth counter.                            (:21-30)

Strike cadence (FUN_42c2_1789.c:15-19, FUN_42c2_1733.c:13-17, FACT):
  The weather tick acts only when the sky style is STORMY (DAT_5f38_5110 == 3).
  On a tick: rng(4) == 1  -> spawn lightning (FUN_480f_0219, the 1-in-4 gate);
  else rng(2) == 0 -> spawn the thunder/cloud SFX (FUN_480f_0148).  This module
  fires lightning on the 1-in-4 gate.

RECONSTRUCTED (flagged): the lightning STRIKE DAMAGE.  The decompiled strike
path (FUN_480f_0219 -> FUN_480f_0390) traces and flashes the bolt; the
tank-damage application from a lightning hit is not byte-pinned in the recovered
code (the strike's damage call site was not isolated), and the manual gives no
number.  LIGHTNING_DAMAGE below is reconstructed; it is applied through the
documented radial-damage hook (damage.apply_tank_damage), so a shield absorbs it
exactly as it would a shell hit (catalog 11 s.3).
"""
import math

import numpy as np

from . import constants as C
from . import damage
from .sound import sfx


# ---------------------------------------------------------------------------
# Tuning
# ---------------------------------------------------------------------------
BRANCH_DEPTH_CAP = 13          # FACT: DAT_5f38_ee42 < 0xd (FUN_480f_0390:22)
BRANCH_RNG_N = 10              # FACT: rng(10)        (FUN_480f_0390:23,26)
BRANCH_RNG_GT = 7             # FACT: > 7 -> branch  (FUN_480f_0390:23,27)
STRIKE_CADENCE = (1, 4)        # FACT: rng(4)==1 -> strike (FUN_42c2_1789:16-17)
FLICKER_CADENCE = (1, 2)       # FACT: else rng(2)==0 -> thunder flicker (FUN_42c2_1789:18)

# Ground-strike full-screen flash (FUN_480f_0219.c:18,25-49): the strike sets the
# hot DAC colour FUN_556b_0005(0xff,0x3f,0x3f,...) -- 0x3f is the max 6-bit value,
# so the registered colour is white (255,255,255).  The flash ramps brightness up
# over ~30 frames (`for iVar1=0;iVar1<10` + `for iVar1=10;iVar1<0x1e`) then back
# down ~30 (the mirror loops at :43-49).  FACT.
STRIKE_FLASH_UP = 30
STRIKE_FLASH_DOWN = 30
STRIKE_FLASH_RGB = (255, 255, 255)

# Thunder flicker (FUN_480f_0148.c): rng(4)+2 = 2..5 sky flashes, no bolt; each
# ramps a palette register up then down, with a random PIT hold between flashes
# (FUN_1000_9af6(rng(200))).  FACT.  Modeled as 2..5 staggered full-screen flashes.
FLICKER_MIN = 2                # FUN_480f_0148.c:12-13  rng(4)+2 lower bound
FLICKER_RAND = 4              # FUN_480f_0148.c:12      rng(4)
FLICKER_UP = 8
FLICKER_DOWN = 8
FLICKER_GAP = 6               # frames between flickers (the random 9af6 hold)
FLICKER_RGB = (230, 230, 235)

LIGHTNING_DAMAGE = 10          # FACT (RECOVERED_MISC.md T1): push 0x0a at
#   FUN_480f_000c (480f:008b, bytes 6a 0a) = param_2 of FUN_4912_04b2(tank,10,1),
#   gated on HOSTILE_ENVIRONMENT (DAT_5f38_513c, 480f:0082).  Applied per struck
#   tank through the shield resolver FUN_4191_0034 -> FUN_3a16_0fe8, so a shield
#   absorbs it exactly as a shell hit.  Routed here via damage.apply_tank_damage.
STRIKE_HALF_WIDTH = 6          # px: horizontal reach of a strike around its aim x.

# RANDOM excludes BLACK (06_messages_world.md:93).
_RANDOM_SKY_POOL = ("PLAIN", "STORMY", "STARS", "SHADED", "SUNSET", "CAVERN")
HOSTILE_SKIES = ("STORMY",)    # the documented hostile sky (06 s.2.2)


# ---------------------------------------------------------------------------
# Per-round sky resolution (the single site both render.py and hazard.py read)
# ---------------------------------------------------------------------------
def resolve_round_sky(cfg, rng):
    """Resolve cfg.SKY to a concrete sky for this round.  RANDOM picks any type
    except BLACK (06_messages_world.md:93)."""
    m = (cfg.SKY or "PLAIN").upper()
    if m == "RANDOM":
        return _RANDOM_SKY_POOL[rng.pick(len(_RANDOM_SKY_POOL))]
    return m


def is_hostile(sky_mode):
    """True if the resolved sky launches its own attacks (STORMY; 06 s.2.2)."""
    return (sky_mode or "").upper() in HOSTILE_SKIES


# ---------------------------------------------------------------------------
# Recursive fractal lightning bolt (FUN_480f_0390)
# ---------------------------------------------------------------------------
def lightning_bolt(x, y, target_y, rng, _depth=None):
    """Generate a branching lightning bolt from (x, y) down to target_y.

    Faithful to FUN_480f_0390: each step draws one jittered segment toward
    target_y, then recurses with a 20% branch chance (rng(10) > 7) capped at
    depth 13 (DAT_5f38_ee42 < 0xd).  Returns a list of polylines (each a list of
    (x, y) points) for the renderer to stroke -- the main trunk first, then any
    branch polylines.  A shared mutable depth counter mirrors the binary's single
    global DAT_5f38_ee42 (incremented per taken branch, never reset mid-bolt)."""
    if _depth is None:
        _depth = [0]                       # mirrors the single global DAT_5f38_ee42
    polylines = []
    trunk = [(int(x), int(y))]
    cx, cy = x, y
    # Walk the trunk segment-by-segment to the ground, jittering x each step
    # (FUN_480f_0390 recurses one segment per call; the iterative trunk here is
    # the unrolled tail-recursion on the y!=target_y termination at :13).
    guard = 0
    while cy != target_y and guard < 4096:
        guard += 1
        dy = target_y - cy
        step = dy if abs(dy) <= 12 else (12 if dy > 0 else -12)   # seg granularity
        ny = cy + step
        # horizontal jitter (FUN_480f_0390:15-18): rng(|dy|+1) - |dy|//2
        span = abs(dy)
        jit = rng.pick(span + 1) - (span >> 1)
        # damp the jitter to the remaining distance so the bolt converges
        nx = cx + (jit * step) // max(1, span)
        trunk.append((int(nx), int(ny)))
        # branch off this node (two nested chances, FUN_480f_0390:21-30)
        if _depth[0] < BRANCH_DEPTH_CAP and rng.pick(BRANCH_RNG_N) > BRANCH_RNG_GT:
            _depth[0] += 1
            polylines.extend(
                lightning_bolt(nx, ny, target_y, rng, _depth))
            if _depth[0] < BRANCH_DEPTH_CAP and rng.pick(BRANCH_RNG_N) > BRANCH_RNG_GT:
                _depth[0] += 1
                polylines.extend(
                    lightning_bolt(nx, ny, target_y, rng, _depth))
        cx, cy = nx, ny
    return [trunk] + polylines


def bolt_segments(state, target_x, target_y):
    """Build a bolt aimed from the top of the sky down to (target_x, target_y).

    The origin mirrors FUN_480f_0219:23: a near-top start jittered horizontally
    around the aim x.  Returns the polyline list for the renderer."""
    span = max(2, state.w // 16)
    x0 = target_x + state.rng.pick(2 * span + 1) - span
    x0 = max(0, min(state.w - 1, x0))
    return lightning_bolt(x0, 0, int(target_y), state.rng)


# ---------------------------------------------------------------------------
# Per-turn strike hook (sky weather tick: FUN_42c2_1789 / FUN_42c2_1733)
# ---------------------------------------------------------------------------
def maybe_strike(state):
    """One sky weather tick.  Call at turn start (game.py hook).

    When the round's sky is hostile (STORMY) and the 1-in-4 cadence gate fires
    (FUN_42c2_1789:16), spawn a lightning bolt at a random living tank.  The bolt
    polylines are stored on state.active_bolts for the renderer to draw.  Damage
    is applied via damage.apply_tank_damage ONLY when HOSTILE_ENVIRONMENT is ON;
    OFF keeps the visual but does no damage (06_messages_world.md:131).

    Returns the spawned bolt's polyline list, or None when nothing struck (sky
    not hostile, the cadence gate did not fire, or no living target).  A thunder
    flicker on the else-branch returns None (no bolt) but does queue its flashes."""
    sky = getattr(state, "live_sky", None)
    if sky is None:
        # round-sky not resolved yet (e.g. a unit test set cfg.SKY directly):
        # resolve it now so the hook is self-contained.
        sky = resolve_round_sky(state.cfg, state.rng)
        state.live_sky = sky
    if not is_hostile(sky):
        return None
    # FUN_42c2_1789.c:15-19: rng(4)==1 -> ground strike; else rng(2)==0 -> thunder
    # flicker (no bolt).  The two are mutually exclusive on a tick.
    num, den = STRIKE_CADENCE
    if not state.rng.chance(num, den):     # FUN_42c2_1789:16 (rng(4)==1)
        fnum, fden = FLICKER_CADENCE
        if state.rng.chance(fnum, fden):   # FUN_42c2_1789:18 (else rng(2)==0)
            _thunder_flicker(state)        # FUN_480f_0148: 2..5 flashes, no bolt
        return None

    targets = [t for t in state.tanks if t.alive]
    if not targets:
        return None
    target = targets[state.rng.pick(len(targets))]
    aim_x, aim_y = target.x, target.y - 4

    bolt = bolt_segments(state, aim_x, aim_y)
    _register_bolt(state, bolt)
    # FUN_480f_0219.c:20 -- a281(2000): the ground-strike emits a steady 2000 Hz
    # tone (the "lightning" event).  Fired on the strike, gated on SOUND.
    sfx.play("lightning", enabled=state.cfg.is_on("SOUND"))
    # FUN_480f_0219.c:18,25-49: the strike flashes the whole screen white-hot,
    # ramping up ~30 frames then down ~30.  Queued for the renderer to overlay.
    if hasattr(state, "add_flash"):
        state.add_flash(STRIKE_FLASH_UP, STRIKE_FLASH_DOWN, STRIKE_FLASH_RGB)

    # HOSTILE_ENVIRONMENT gate (catalog 03:170 / 06:131): OFF = visual only.
    if state.cfg.is_on("HOSTILE_ENVIRONMENT"):
        _strike_damage(state, aim_x, aim_y)
    return bolt


def _thunder_flicker(state):
    """Standalone thunder: 2..5 sky flashes with NO bolt (FUN_480f_0148.c:12-27).
    Count = rng(4)+2; each flash ramps up then down, with a hold between flashes
    (the binary's random FUN_1000_9af6 PIT delay).  Staggered via the flash delay
    so they play in sequence rather than all at once."""
    if not hasattr(state, "add_flash"):
        return
    # Thunder/heat-lightning SFX (FUN_480f_0148.c -> 0007 rand(100) low-tone
    # flicker burst): the else-branch of the weather tick voices thunder with no
    # bolt.  Fired once for the flicker burst, gated on SOUND.
    sfx.play("thunder", enabled=state.cfg.is_on("SOUND"))
    count = state.rng.pick(FLICKER_RAND) + FLICKER_MIN      # rng(4)+2 -> 2..5
    span = FLICKER_UP + FLICKER_DOWN + FLICKER_GAP
    for i in range(count):
        state.add_flash(FLICKER_UP, FLICKER_DOWN, FLICKER_RGB, delay=i * span)


def _strike_damage(state, aim_x, aim_y):
    """Apply the lightning strike's damage to any tank under the strike column.

    Uses the documented radial-damage hook (damage.apply_tank_damage), so the
    strike respects shields exactly as a shell hit does.  Damage amount is
    RECONSTRUCTED (LIGHTNING_DAMAGE); see module docstring."""
    state.struck = True
    for t in list(state.tanks):
        if not t.alive:
            continue
        if abs(t.x - aim_x) <= t.half_width + STRIKE_HALF_WIDTH \
                and (t.y - 4) >= aim_y - 4:
            damage.apply_tank_damage(state, t, LIGHTNING_DAMAGE)
    # A tank that dies before its shot explodes without anyone having fired, so what
    # that blast does counts as lightning too, until the next turn begins.
    shooter = state.current_shooter
    state.struck = shooter is not None and not shooter.alive


def _register_bolt(state, bolt):
    """Push a bolt onto state.active_bolts as a short-lived visual {pts, frame}.

    Each entry is one polyline so the renderer can stroke the trunk and every
    branch independently; the game's _animate_effects-style ageing (or the
    renderer) expires them."""
    if not hasattr(state, "active_bolts"):
        state.active_bolts = []
    for poly in bolt:
        if len(poly) >= 2:
            state.active_bolts.append({"pts": poly, "frame": 0})


def age_bolts(state, max_frames=6):
    """Advance and expire active lightning visuals.  Mirrors the beam/explosion
    frame ageing in game._animate_effects; call it from the same place (or let
    the renderer age them).  Safe to call when there are no bolts."""
    bolts = getattr(state, "active_bolts", None)
    if not bolts:
        return
    for b in bolts:
        b["frame"] += 1
    state.active_bolts = [b for b in bolts if b["frame"] <= max_frames]


# ---------------------------------------------------------------------------
# CAVERN ceiling (interacts with the terrain top)
# ---------------------------------------------------------------------------
# RECONSTRUCTED shape; all sizes are parts of the field height.
CAVE_ROOF = (0.10, 0.17)       # how thick the roof is between the hanging rocks
CAVE_SPIKE = (0.03, 0.10)      # how far a hanging rock sticks out below it
CAVE_PEAK = (0.52, 0.66)       # the highest ground: leaves room to shoot under the roof


def install_cavern_ceiling(state):
    """Give a CAVERN round an uneven rock roof with hanging rocks.

    The CAVERN sky is "actually a landscape" (the README note quoted at
    06_messages_world.md:112): the top of the playfield is solid rock.  It is written
    into the terrain plane, so shells collide with it and craters chew into it.
    Called once from start_round, after terrain.generate and before the tanks are
    placed.  Mountains are lowered to keep them clear of the roof.

    Returns the depth of the roof for every column, or None when the sky is not
    CAVERN."""
    sky = getattr(state, "live_sky", None) or resolve_round_sky(state.cfg, state.rng)
    if sky.upper() != "CAVERN":
        return None
    t, rng = state.terrain, state.rng
    w, h = t.w, t.h

    ground = np.array([t.column_top(x) for x in range(w)], dtype=float)
    peak, floor = rng.uniform(*CAVE_PEAK) * h, ground.max()
    if ground.min() < peak < floor:
        ground = floor - (floor - ground) * (floor - peak) / (floor - ground.min())
        t.grid[:] = C.COL_SKY
        t._rasterize(ground, rng)

    # The roof: random heights joined by lines, with some roughness.
    knots = np.append(np.arange(0, w, 40), w - 1)
    depth = np.interp(np.arange(w), knots, [rng.uniform(*CAVE_ROOF) * h for _ in knots])
    x = 0
    while True:                             # hanging rocks, wide at the top
        x += 25 + rng.pick(75)
        if x >= w:
            break
        length, half = rng.uniform(*CAVE_SPIKE) * h, 5 + rng.pick(8)
        for col in range(max(0, x - half), min(w, x + half + 1)):
            depth[col] += length * (1 - abs(col - x) / (half + 1)) ** 1.5
    depth = [int(d) + rng.pick(3) for d in depth]

    for x, rows in enumerate(depth):
        col = t.grid[x]
        col[:rows] = C.DIRT_SHADE_LO + 8
        col[:rows // 3] = C.DIRT_SHADE_LO + 3       # darker deep inside, like the ground
        col[rows - 2:rows] = C.DIRT_SHADE_HI
    t.has_roof = True                       # keeps settle() from dropping it
    return depth
