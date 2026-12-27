"""In-flight weapon guidance - the projectile's +0x4c per-step predicate.

Ground truth (READ-ONLY RE, binary never executed):
  FUN_2a4a_0763.c:99-110  spawn: the +0x4a/+0x4c slots are seeded; only the
                          guidance weapon class (far entry 5f38:00cf,
                          DAT_5f38_d552) installs a +0x4c callback.
  FUN_2a4a_0b1f.c:40-46   the integrator calls that callback BEFORE the
                          magnitude clamp / move step:
                            (puVar3 = obj+0x4c, iVar5 = (*puVar3)(),
                             iVar5 != 0 && obj+0x3c != 0)
                          i.e. the predicate steers (mutates vx/vy in place) and
                          returns nonzero to keep the shell live; the step then
                          proceeds.  catalog 10 s.1 labels +0x4c the per-
                          projectile guidance/lifetime predicate.

Guidance TYPES (catalog 02 section A, slots 33-37; DOC L1289-L1330, read
verbatim):
  Heat (Ht, DOC L1289)        - heat detector; when within range of ANY enemy
                                tank, steer in a STRAIGHT LINE to that tank.
                                Auto-acquires nearest in range; no target pick.
  Ballistic (B, DOC L1300)    - keep the firing angle; auto-solve the POWER to
                                land on the chosen target.  Corrects for ANY
                                wind, NOT air viscosity.  Acts at LAUNCH, not in
                                flight (see physics.launch / solve_ballistic_power).
  Horizontal (H, DOC L1311)   - once the shell is EVEN WITH the target (same y),
                                turn and fly horizontally straight at it.
  Vertical (V, DOC L1316)     - once the shell is OVER the target (same x / past
                                it), drop straight DOWN onto it.
  Lazy Boy (L, DOC L1324)     - fly to the exact clicked point and detonate
                                there; detonate early if it hits a non-target
                                tank (the early-detonation is handled by the
                                normal collision path in game._resolve_hit, not
                                here - here we only steer toward the point).

Weapons that ignore ALL guidance (DOC L1286, verbatim): "MIRVs, Death's Heads,
Riot Charges, Riot Blasts, and Plasma Blasts."  attach() returns None for those
behaviors, so firing them with a guidance slide selected installs no callback
(the slide is still cleared by the caller, matching "does not consume the
guidance" - it was never armed on the shell).

proj.guidance shape (dict, or None when unguided):
    {
      "type":   one of "heat"|"ballistic"|"horizontal"|"vertical"|"lazyboy",
      "target": Tank or None       # chosen enemy tank (Choose-Target result)
      "point":  (x, y) or None     # clicked aim point (Lazy Boy; also Choose pt)
      "tanks":  list[Tank] or None # live tank list for Heat "nearest enemy in
                                   #   range"; NOT reachable from launch() args
                                   #   (Tank has no GameState backref), so it is
                                   #   populated by a 1-line game._step_flight
                                   #   hook - see module note GAME HOOK below.
      "armed":  bool               # Horz/Vert lock latch: once the turn-to-line
                                   #   fires, it stays engaged.
      "_last_x":float or None      # px/py seen on the previous apply() call;
      "_last_y":float or None      #   used for the axis-crossing arming test,
                                   #   because step() clobbers proj.prev_px to
                                   #   equal proj.px before apply() runs.
    }

GAME HOOK (the only game.py change the port needs; 1 line):
  Heat needs the live tank list, which is not reachable from physics.launch's
  arguments.  In game._step_flight, right after the existing
      physics.step(proj, self.cfg)
  becomes
      physics.step(proj, self.cfg, tanks=self.tanks)
  step() forwards `tanks` to guidance.apply, which stores it on proj.guidance so
  Heat can scan it.  Without the hook every guidance type EXCEPT Heat works from
  the data already on proj.guidance; Heat is simply inert (flies ballistically).
"""
import math

from . import weapons
from . import ai


# Item-index -> guidance type.  Slots 33-37 (weapons.ITEMS), catalog 02 A.
_SLOT_TYPE = {
    33: "heat",
    34: "ballistic",
    35: "horizontal",
    36: "vertical",
    37: "lazyboy",
}

# Behaviors that ignore ALL guidance (DOC L1286).  Keyed by weapons.Item.behavior.
_IGNORES_GUIDANCE = frozenset({"mirv", "riot_wedge", "plasma"})

# Heat acquisition range (px).  DOC L1289 says "when in range of any enemy
# tank"; the concrete range scalar is BLOCKED in RE (no byte-pinned
# DAT for the heat-seeker radius was recovered).  RECONSTRUCTED: a generous
# fixed radius so the seeker engages on a near-miss as the manual implies
# ("get it close to the target you want to hit").
HEAT_RANGE = 80.0

# Per-step turn aggression for the straight-line steers.  The engine rewrites
# the velocity components directly (FUN_2a4a_0b1f.c steers in place); these are
# the port's blend rates for "veer in a straight line" / "fly horizontally" /
# "drop straight down".  Magnitudes are a port choice (the RE callback body that
# would pin them is BLOCKED behind the +0x4c indirect call, far 5f38:00cf).
_HEAT_TURN = 0.35          # fraction of speed redirected toward the tank per step
MIN_SPEED = 150.0          # px/s; a weak shot would otherwise hover, held up by steering
LAZY_ARRIVED = 1.0         # px from the clicked point; a flight step is at most 0.52 px
# (Horizontal/Vertical zero the cross-axis on arm rather than bleeding it, so
#  "horizontal/straight-down" is exactly axis-aligned - DOC L1311/L1316.)


def attach(tank, cfg, weapon, proj):
    """Build and install proj.guidance from the firing tank's selection.

    Called from physics.launch after the projectile exists.  Returns the
    guidance dict it installed (also stored on proj.guidance), or None when the
    shot is unguided (no slide selected, or a guidance-ignoring weapon).

    The Choose-Target result lives on the tank as guidance_target (Tank) and
    guidance_target_pt ((x,y) click point); selected_guidance is the slide.
    """
    slot = getattr(tank, "selected_guidance", None)
    if slot is None:
        proj.guidance = None
        return None
    gtype = _SLOT_TYPE.get(slot)
    if gtype is None:
        proj.guidance = None
        return None
    if weapon.behavior in _IGNORES_GUIDANCE:
        # DOC L1286: these ignore guidance; no callback is installed and the
        # guidance is not consumed (the caller still clears the slide).
        proj.guidance = None
        return None

    g = {
        "type": gtype,
        "target": getattr(tank, "guidance_target", None),
        "point": getattr(tank, "guidance_target_pt", None),
        "tanks": None,          # populated by the game hook (see module note)
        "armed": False,
        "_last_x": None,        # px/py seen on the previous apply() (crossing test)
        "_last_y": None,
    }
    proj.guidance = g
    return g


def apply(proj, cfg, tanks=None):
    """The +0x4c predicate: steer proj in place for one physics step.

    Mirrors FUN_2a4a_0b1f.c:40-46 ordering - this runs BEFORE the magnitude
    clamp and the position/velocity integration, so the (vx,vy) it writes is
    what the same step then moves and decays.

    `tanks` is the live tank list forwarded by physics.step (originating from the
    game hook).  When given, it is cached on proj.guidance["tanks"] so Heat keeps
    working on later steps even if a caller stops forwarding it.

    Ballistic is intentionally a no-op here: it is solved at LAUNCH (the manual
    says it "determines the amount of power needed ... based on your current
    firing angle"), so by flight time there is nothing left to steer.

    Returns True to keep the shell live (the engine predicate's nonzero return);
    no guidance type self-terminates the shell, detonation is the collision
    path's job.
    """
    g = proj.guidance
    if not g:
        return True
    if tanks is not None:
        g["tanks"] = tanks

    # apply() runs in physics.step BEFORE the move (FUN_2a4a_0b1f.c:40-46), at
    # which point proj.prev_px == proj.px (step() just copied them), so the
    # arming crossing test cannot use prev_px.  Track the position seen on the
    # PREVIOUS apply() call here; the crossing of the target axis happened over
    # the step between _last_x and the current proj.px.
    last_x = g.get("_last_x")
    last_y = g.get("_last_y")

    gtype = g["type"]
    if gtype == "heat":
        _steer_heat(proj, g)
    elif gtype == "horizontal":
        _steer_horizontal(proj, g, last_x, last_y)
    elif gtype == "vertical":
        _steer_vertical(proj, g, last_x, last_y)
    elif gtype == "lazyboy":
        _steer_lazyboy(proj, g)
    # "ballistic": no in-flight steering (solved at launch).

    g["_last_x"] = proj.px
    g["_last_y"] = proj.py
    return True


# ---------------------------------------------------------------------------
# Per-type steering.  Each mutates proj.vx / proj.vy in place.
# Screen Y grows downward; vy > 0 means "up" (physics.step: py -= vy*dt).
# ---------------------------------------------------------------------------
def _speed(proj):
    return math.hypot(proj.vx, proj.vy)


def _cruise(proj, g):
    """The speed to steer at: the speed when steering began.  Without this, gravity
    and wind slow a guided shell down until it hangs in the air for ever."""
    return g.setdefault("speed", max(_speed(proj), MIN_SPEED))


def _heat_target(proj, g):
    """Nearest LIVE enemy tank within HEAT_RANGE of the shell, else None.

    Enemy = alive, not the owner, and (if teams are on) not a teammate.  The
    seeker auto-acquires; the stored Choose-Target tank is NOT used for Heat
    (DOC L1289: it homes any enemy in range)."""
    tanks = g.get("tanks")
    if not tanks:
        return None
    owner = proj.owner
    team_mode = 0
    # owner may be None in throwaway sims; guard team lookups.
    own_team = getattr(owner, "team_id", None)
    best, bd = None, HEAT_RANGE
    for t in tanks:
        if not t.alive or t is owner:
            continue
        if own_team is not None and getattr(t, "team_id", None) == own_team \
                and team_mode_active(t, owner):
            continue
        d = math.hypot(t.x - proj.px, (t.y - 4) - proj.py)
        if d <= bd:
            best, bd = t, d
    return best


def team_mode_active(a, b):
    """True when a and b are on the same NON-zero team (teams enabled).

    Mirrors ai._friendly's intent without importing GameState: team_id 0 is the
    'no team' sentinel, so equal nonzero team_ids are friendly."""
    ta = getattr(a, "team_id", 0)
    tb = getattr(b, "team_id", 0)
    return ta != 0 and ta == tb


def _steer_heat(proj, g):
    """Homing: blend the velocity toward the acquired tank, preserving speed.
    DOC L1289 'guide it in a straight line to that tank'."""
    tgt = _heat_target(proj, g)
    if tgt is None:
        return                                   # out of range: fly ballistic
    sp = _cruise(proj, g)
    dx = tgt.x - proj.px
    dy = (tgt.y - 4) - proj.py                    # toward the tank body
    d = math.hypot(dx, dy)
    if d < 1e-6:
        return
    # desired direction unit vector, in vx/vy convention (vy>0 = up = -screen_y)
    ux = dx / d
    uy = -dy / d                                  # screen-down dy -> vy-down
    # blend current heading toward desired, then renormalize to the same speed
    nx = proj.vx + (ux * sp - proj.vx) * _HEAT_TURN
    ny = proj.vy + (uy * sp - proj.vy) * _HEAT_TURN
    nsp = math.hypot(nx, ny)
    if nsp < 1e-6:
        return
    proj.vx = nx / nsp * sp
    proj.vy = ny / nsp * sp


def _steer_horizontal(proj, g, last_x, last_y):
    """Once the shell is EVEN WITH the target altitude, fly horizontally at it.
    DOC L1311.  'Even with' = the shell's y reached the target's y.

    last_y is the py from the previous step; the altitude crossing happened over
    [last_y, proj.py]."""
    tgt = g.get("target")
    pt = g.get("point")
    ty = (tgt.y - 4) if tgt is not None else (pt[1] if pt else None)
    tx = tgt.x if tgt is not None else (pt[0] if pt else None)
    if ty is None or tx is None:
        return
    if not g["armed"]:
        # arm once the shell crossed the target altitude over the last step, or
        # is already at/below it on the descending leg.
        if last_y is not None and (last_y - ty) * (proj.py - ty) <= 0:
            g["armed"] = True
    if not g["armed"]:
        return
    # horizontal flight toward tx: redirect the whole speed onto the x axis and
    # zero vy so the shell flies level (DOC L1311 "horizontal straight line").
    sp = _cruise(proj, g)
    way = g.setdefault("way", 1.0 if tx >= proj.px else -1.0)
    if (tx - proj.px) * way < 0:
        proj.guidance = None      # past a point in the open air: let it fall from here
        return
    proj.vx = way * sp
    proj.vy = 0.0


def _steer_vertical(proj, g, last_x, last_y):
    """Once the shell is OVER the target x, drop straight DOWN onto it.
    DOC L1316: 'once your warhead is above a target, it will head straight
    down to that target.'

    last_x is the px from the previous step; the column crossing happened over
    [last_x, proj.px]."""
    tgt = g.get("target")
    pt = g.get("point")
    tx = tgt.x if tgt is not None else (pt[0] if pt else None)
    if tx is None:
        return
    if not g["armed"]:
        # arm when the shell crossed the target column over the last step.
        if last_x is not None and (last_x - tx) * (proj.px - tx) <= 0:
            g["armed"] = True
            proj.px = float(tx)                  # snap onto the column (over it)
    if not g["armed"]:
        return
    # straight down: zero horizontal, redirect the whole speed downward (vy<0 =
    # down on screen), and hold the target column (DOC L1316 "head straight
    # down to that target").
    sp = _speed(proj)
    proj.vx = 0.0
    proj.vy = -sp
    proj.px = float(tx)


def _steer_lazyboy(proj, g):
    """Fly to the exact clicked point.  DOC L1324: 'flies to the exact point you
    click and detonates there.'  Steering blends the heading toward the point
    like Heat.  Close to the point it sets "arrived", and game._step_flight detonates
    the shell there; hitting another tank first is an ordinary collision."""
    pt = g.get("point")
    if pt is None:
        # no click point: fall back to the chosen tank if one was stored.
        tgt = g.get("target")
        if tgt is None:
            return
        pt = (tgt.x, tgt.y - 4)
    sp = _cruise(proj, g)
    dx = pt[0] - proj.px
    dy = pt[1] - proj.py
    d = math.hypot(dx, dy)
    if d <= LAZY_ARRIVED:
        g["arrived"] = True
        return
    ux = dx / d
    uy = -dy / d
    # tighter blend than Heat: Lazy Boy is the "ultimate" guidance (DOC L1324).
    blend = 0.6
    nx = proj.vx + (ux * sp - proj.vx) * blend
    ny = proj.vy + (uy * sp - proj.vy) * blend
    nsp = math.hypot(nx, ny)
    if nsp < 1e-6:
        return
    proj.vx = nx / nsp * sp
    proj.vy = ny / nsp * sp


# ---------------------------------------------------------------------------
# Ballistic: solved at LAUNCH (not in flight).
# ---------------------------------------------------------------------------
def solve_ballistic_power(state, tank, weapon):
    """Power to land on the chosen target at the tank's CURRENT angle, with full
    wind correction (DOC L1300: 'correct for any type of wind, but cannot
    correct for air viscosity').

    Reuses ai.aim's wind-correcting simulate-refine but PINS the angle to the
    tank's selected firing angle (ai.aim normally also picks the angle).  Needs
    state.w/state.h for the simulate-refine, so it CANNOT run inside
    physics.launch (which has only cfg).  An optional game hook may call this
    before launch() and pass the result as launch(..., power=...); see module
    note.  physics.launch itself uses the drag/wind-free closed form as a self-
    contained fallback when this is not pre-solved.

    Returns an int power (0..1000), or None if no target is selected.  When the
    shot is impossible at the fixed angle (apex below target), the closed form
    returns None and we fall back to max power, matching DOC L1300's 'become
    confused and fire at whatever power it feels like' (here: full power)."""
    tgt = getattr(tank, "guidance_target", None)
    pt = getattr(tank, "guidance_target_pt", None)
    if tgt is not None:
        tx, ty = tgt.x, tgt.y - 4
    elif pt is not None:
        tx, ty = pt[0], pt[1]
    else:
        return None
    angle = tank.angle
    elev = angle if angle <= 90 else 180 - angle
    base = ai._solve_power(state.cfg, tank.x, tank.y, tx, ty, elev)
    if base is None:
        return 1000                              # "confused": fire at full power
    # wind-correcting refinement: range ~ power^2, refine against the real
    # integrator (which includes wind), reusing ai._simulate_landing.
    power = float(base)
    target_range = max(1.0, abs(tx - tank.x))
    for _ in range(8):
        land_x = ai._simulate_landing(state, tank, angle, power, ty)
        if land_x is None:
            power = min(1000.0, power * 1.15)
            continue
        cur_range = max(1.0, abs(land_x - tank.x))
        if abs(land_x - tx) < 3.0:
            break
        power *= math.sqrt(target_range / cur_range)
        power = max(30.0, min(1000.0, power))
    return int(round(power))


def solve_ballistic_power_launch(cfg, tank, weapon):
    """Self-contained Ballistic power for use INSIDE physics.launch (cfg only,
    no world dims): the drag/wind-free closed form at the fixed angle.

    This is the in-launch baseline.  It solves power for the target at the fixed
    angle (DOC L1300 core behavior) but does NOT apply the wind-correcting
    simulate-refine, because that needs world dimensions launch() does not have.
    For full wind correction use solve_ballistic_power via the game hook.

    Returns int power (0..1000), or None if no target."""
    tgt = getattr(tank, "guidance_target", None)
    pt = getattr(tank, "guidance_target_pt", None)
    if tgt is not None:
        tx, ty = tgt.x, tgt.y - 4
    elif pt is not None:
        tx, ty = pt[0], pt[1]
    else:
        return None
    angle = tank.angle
    elev = angle if angle <= 90 else 180 - angle
    base = ai._solve_power(cfg, tank.x, tank.y, tx, ty, elev)
    if base is None:
        return 1000
    return int(round(max(30.0, min(1000.0, base))))
