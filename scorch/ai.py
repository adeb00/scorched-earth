"""Computer players (catalog 14 - type<->method bindings RESOLVED).

class_id = menu_index + 1 (human = 0).  The Shooter/Poolshark/Spoiler/Cyborg aim
by an in-turn ANGLE bracket (_search_aim = FUN_44b2_000a) wrapped around the
CLOSED-FORM power oracle (_oracle = FUN_2e50_05e9):
    v = sqrt( a * x^2 / (2*cos^2(theta) * (x*tan(theta) - y)) )
adapted to the port's a = 2500*GRAVITY and power = v/POWER_SCALE.  The oracle is
drag-free, so viscosity defeats it (matches the manual).  Per-tactic angle SEED:
Shooter = geometry (FUN_420d_007e atan2); Spoiler = fixed 65/115 (FUN_44b2_0163);
Cyborg = 85-w wind/viscosity blend (FUN_24c8_03e3); the bracket then walks +-1 deg.
Cyborg also swaps in the target scorer (catalog 14 s.4).  Targets: Shooter picks
the nearest-by-SCORE enemy, Spoiler a RANDOM enemy, Tosser the enemy nearest the
last landing.  aim()/_scan below are the SEPARATE sim-refine path the guidance/
firing code reuses (guidance.solve_ballistic_power) and the Tosser opener; the AI
turn methods do NOT use them.  Two buyers: the shared deterministic list (classes
2-7) and Moron's weighted-random.
"""
import math

from . import constants as C
from . import weapons
from . import physics


# ---------------------------------------------------------------------------
# Closed-form aim oracle
# ---------------------------------------------------------------------------
def _solve_power(cfg, sx, sy, tx, ty, elevation_deg):
    """Power to hit (tx,ty) from (sx,sy) at the given elevation (0..90).
    Returns power, or None if unreachable (apex below target)."""
    a = C.EFF_GRAVITY_FACTOR * cfg.GRAVITY
    x = abs(tx - sx)
    dy_up = sy - ty                          # +ve: target higher on screen
    if x < 1:
        x = 1
    th = math.radians(elevation_deg)
    ct = math.cos(th)
    denom = ct * ct * (x * math.tan(th) - dy_up)
    if denom <= 0:                           # can't reach: arc tops out below target
        return None
    v2 = a * x * x / (2.0 * denom)
    if v2 <= 0:
        return None
    v = math.sqrt(v2)
    return v / C.POWER_SCALE


# ---------------------------------------------------------------------------
# Iterative angle-search aim  (FUN_44b2_000a wrapped around the oracle's
# sentinel protocol -- the engine the Shooter / Poolshark / Spoiler / Cyborg
# actually use; distinct from aim() above, which the guidance/firing path
# (guidance.solve_ballistic_power) reuses for the in-flight Ballistic solve.)
# ---------------------------------------------------------------------------
# FUN_2e50_05e9 return sentinels (port mirror): the binary returns 0xFFFF (-1)
# "no real solution / power over cap -> rotate away from vertical", 0xFFFE (-2)
# "denominator zero -> rotate toward vertical", else a power.  catalog 07 sA L75-78
# / RECOVERED_AI_TOSSER.md s1.1.
_ORACLE_UNREACHABLE = -1                                # 0xFFFF
_ORACLE_DEGENERATE = -2                                 # 0xFFFE


def _oracle(cfg, tank, game_angle, tx, ty, strict):
    """FUN_2e50_05e9: closed-form power for (tx,ty) at the tank's CURRENT game
    angle.  Returns power (>=0), or, when strict (the FUN_44b2_000a bracket call,
    flag!=0), the -1/-2 sentinel telling the search which way to rotate.  Reuses
    _solve_power (the calibrated closed form shared with the Tosser/guidance) and
    classifies its failure by the denominator sign, the same split the binary
    makes between its v2<0 (-1) and D==0 (-2) exits (FUN_2e50_05e9.c:109-119)."""
    elev = game_angle if game_angle <= 90 else 180 - game_angle
    elev = max(0, min(90, elev))
    a = C.EFF_GRAVITY_FACTOR * cfg.GRAVITY
    x = max(1.0, abs(tx - tank.x))
    dy_up = tank.y - ty
    th = math.radians(elev)
    ct = math.cos(th)
    denom = ct * ct * (x * math.tan(th) - dy_up)
    if denom == 0.0:                                     # D == 0 -> 0xFFFE
        return _ORACLE_DEGENERATE if strict else 0.0
    v2 = a * x * x / (2.0 * denom)
    if v2 < 0.0:                                         # no real solution -> 0xFFFF
        if strict:
            return _ORACLE_UNREACHABLE
        v2 = -v2                                         # flag==0: solve anyway (bounded)
    power = math.sqrt(v2) / C.POWER_SCALE
    cap = 10 * max(1, tank.health)                       # 10 * health (RECOVERED_AI_TOSSER s1.2 L120)
    if strict and power > cap:                            # power over cap -> 0xFFFF (cap reject)
        return _ORACLE_UNREACHABLE
    return power


def _wall_flatten_active(state):
    """FUN_44b2_000a.c:17-22: the ceiling-clear flatten is armed for every wall
    sub-mode EXCEPT NONE(0)/CONCRETE(1) -- bVar1 = (5154 != 0 && 5154 != 1).  Reads
    DAT_5f38_5154 = cfg.live_elastic (config.py:97)."""
    mode = getattr(state.cfg, "live_elastic", getattr(state.cfg, "elastic", 0))
    return mode not in (0, 1)


def _apex_clears_ceiling(state, tank, game_angle, power):
    """FUN_2a4a_06fc + FUN_44b2_000a.c:50-51 apex test.  FUN_2a4a_06fc returns
    (+0x14) - round(power * sin(angle)); the flatten fires when that is
    < DAT_5f38_ef40 + 2.  +0x14 is the launch Y (muzzle); ef40 is the field ceiling
    (top), which the port pins at 0 (physics.py:227, Y grows down).  power is the
    oracle's raw result -- numerically the launch velocity since POWER_SCALE == 1.0
    (constants.py:62), so power*sin(angle) is the same vertical-rise proxy the binary
    uses.  Returns True if the predicted apex is at/under the ceiling+2 (=> flatten).

    INTERP: the port has no separate +0x14 muzzle field in _search_aim, so launch Y
    is taken as tank.y; the engine's +0x14 sits a few px above the base (barrel tip)
    and the binary's +2 ceiling slack absorbs that offset.  Mirror angle folded to
    elevation as elsewhere."""
    elev = game_angle if game_angle <= 90 else 180 - game_angle
    rise = round(power * math.sin(math.radians(elev)))
    apex_y = tank.y - rise                                # +0x14 - round(power*sin); Y grows down
    return apex_y < (0.0 + 2)                             # ef40(=0) + 2


def _search_aim(state, tank, tx, ty):
    """FUN_44b2_000a: from the tank's seeded angle (tank.angle, already set by the
    caller's tactic), bracket the ANGLE by re-solving the oracle and stepping
    +-1 deg toward/away from vertical per the -1/-2 sentinel, until a real power
    is found or the angle leaves [0,180].  Under reflective walls (mode not in
    {NONE,CONCRETE}) a ceiling-clear flatten (-2 deg away from vertical) is applied
    when the apex predictor says the arc tops out above the ceiling+2
    (FUN_44b2_000a.c:49-60).  Returns (game_angle, power)."""
    cfg = state.cfg
    angle = int(tank.angle)
    seen = 0                                             # uVar6: bit0 = hit -1, bit1 = hit -2
    wall = _wall_flatten_active(state)                  # bVar1 (FUN_44b2_000a.c:17-22)
    power = None
    for _ in range(200):                                 # bound; binary exits on seen==3 or angle OOB
        r = _oracle(cfg, tank, angle, tx, ty, strict=True)
        if r == _ORACLE_UNREACHABLE:                    # FUN_44b2_000a.c:29-37
            seen |= 1
            angle += -1 if angle < 90 else 1            # rotate AWAY from vertical
        elif r == _ORACLE_DEGENERATE:                   # FUN_44b2_000a.c:38-46
            seen |= 2
            angle += 1 if angle < 90 else -1            # rotate TOWARD vertical
        else:                                            # real solution (FUN_44b2_000a.c:47-61)
            if wall and _apex_clears_ceiling(state, tank, angle, r):   # :49-51 apex over ceiling
                seen |= 1                                # :53 uVar6 |= 1
                angle += -2 if angle < 90 else 2        # :54-59 flatten 2deg AWAY from vertical
            else:
                power = r                                # :61 accept (bVar2 false -> goto exit)
                break
        if seen == 3 or angle < 0 or angle > 180:       # L63 loop guard: bracketed or off-field
            break
    if power is None:                                    # L66-69: fall back to a bounded power
        power = _oracle(cfg, tank, max(0, min(180, angle)), tx, ty, strict=False) or 800.0
    return _clamp_ang(angle), _clamp_pow(power)


def aim(state, tank, tx, ty, prefer="lob"):
    """Return (game_angle, power).  Analytic closed-form gives the initial
    angle+power (prefer 'lob' = steep, 'flat' = line-of-fire); then power is
    refined by SIMULATING the shot with the real integrator (deterministic, no
    flight RNG), so the predicted landing equals the actual landing.  This is
    the Spoiler/Ballistic behaviour: solve power for the angle, correcting for
    wind (the sim includes wind) but not viscosity (drag-free oracle)."""
    cfg = state.cfg
    sol = _scan(cfg, tank.x, tank.y, tx, ty, prefer)
    if not sol:
        sol = ((45 if tx >= tank.x else 135), 800)       # give up: lob hard
    angle, power = sol
    power = float(power)
    target_range = max(1.0, abs(tx - tank.x))
    for _ in range(8):                                   # range refinement loop
        land_x = _simulate_landing(state, tank, angle, power, ty)
        if land_x is None:
            power = min(1000.0, power * 1.15)            # fell short of target height
            continue
        cur_range = max(1.0, abs(land_x - tank.x))
        if abs(land_x - tx) < 3.0:
            break
        # range ∝ power^2  =>  power *= sqrt(target_range / cur_range)
        power *= math.sqrt(target_range / cur_range)
        power = max(30.0, min(1000.0, power))
    return angle, int(round(power))


def _simulate_landing(state, tank, angle, power, ty):
    """Step a throwaway projectile with the real integrator; return its x when
    it descends through the target height ty.  None if it never gets there."""
    proj = physics.launch(tank, state.cfg, _DUMMY_WEAPON, power, angle)
    proj.guidance = None        # measure the UNGUIDED arc: the power solve refines
                                # a ballistic trajectory, not a steered one (also
                                # keeps guidance.solve_ballistic_power's sim clean
                                # when the firing tank has a steering slide set).
    # physics.step now uses the fine PHYSICS_DT (constants.py); the loop bound is
    # a max FLIGHT-TIME horizon, so scale it by the substep count to keep the same
    # ~66 s of simulated flight the old 4000-at-1/60 bound covered (a high lob in
    # low gravity needs the full horizon, else the predictor falsely returns None).
    for _ in range(4000 * C.PHYSICS_SUBSTEPS):
        prev_y = proj.py
        physics.step(proj, state.cfg)
        if not physics.handle_walls(proj, state.cfg, state.w, state.h):
            return None
        if proj.vy < 0 and prev_y <= ty <= proj.py:      # descending through ty
            return proj.px
        if proj.py >= state.h - 1:                        # hit the floor
            return proj.px
    return None


class _DummyWeapon:
    idx = 0
    warheads = 1
    behavior = "explosive"
    blast = 10


_DUMMY_WEAPON = _DummyWeapon()


def _scan(cfg, sx, sy, tx, ty, prefer):
    right = tx >= sx
    order = range(70, 20, -1) if prefer == "lob" else range(25, 80)
    best = None
    for elev in order:
        pw = _solve_power(cfg, sx, sy, tx, ty, elev)
        if pw is None or pw < 30 or pw > 1000:
            continue
        game_angle = elev if right else 180 - elev
        return game_angle, int(round(pw))
    return best


# ---------------------------------------------------------------------------
# Target selection
# ---------------------------------------------------------------------------
def nearest_enemy(state, tank):
    best, bd = None, 1e18
    for t in state.tanks:
        if t.alive and t is not tank and not _friendly(state, tank, t):
            d = abs(t.x - tank.x)
            if d < bd:
                best, bd = t, d
    return best


def _friendly(state, a, b):
    return a is not b and state.cfg.team_mode != C.TEAM_NONE and a.team_id == b.team_id


def cyborg_target(state, tank):
    """FUN_24c8_018a weighted scorer; pick the max (catalog 14 s.4.1)."""
    ranking = sorted([t for t in state.tanks], key=lambda t: t.score)
    rank_of = {id(t): i for i, t in enumerate(ranking)}
    turns = state.round_index + 1
    best, best_w = None, -1e18
    for e in state.tanks:
        if not e.alive or e is tank or _friendly(state, tank, e):
            continue
        recent = tank.hits_this_round.get(e.player_index, 0)
        career = tank.hits_career.get(e.player_index, 0)
        retaliation = career * (3 if tank.shield_hp > 0 else 5)
        w = state.rng.pick(32000) / 2000.0 + recent / turns + retaliation
        if e.shield_hp > 0:
            w -= (e.shield_hp / 10 + 1)
        between = abs(rank_of[id(tank)] - rank_of[id(e)]) - 1
        w -= 3 * max(0, between)
        if w > best_w:
            best, best_w = e, w
    return best or nearest_enemy(state, tank)


# ---------------------------------------------------------------------------
# Weapon selection
# ---------------------------------------------------------------------------
def pick_weapon(state, tank, random=False):
    owned = [i for i in range(weapons.NUM_ITEMS)
             if weapons.ITEMS[i].offensive and tank.has_ammo(i)]
    if random and owned:
        return owned[state.rng.pick(len(owned))]
    # prefer a real Missile, else Baby Missile (always available)
    if tank.has_ammo(weapons.SLOT_MISSILE):
        return weapons.SLOT_MISSILE
    return weapons.SLOT_BABY_MISSILE


# ---------------------------------------------------------------------------
# Per-type take-turn -> (angle, power, weapon_slot)
# ---------------------------------------------------------------------------
def _resolve_unknown(state, tank):
    """FUN_3014_10bd.c:69-75: an 'Unknown' tank (class 8 == name index 7 + 1)
    re-rolls its class to a random 1..7 (rand[0,7)+1) ONCE and records that the
    real type is hidden from the player (tank+0x24 = -2).  The binary does this in
    the turn DRIVER (FUN_3014_10bd / _0cee), not the AI dispatch; the port has no
    such driver hook, so it is folded into take_turn here -- the rewrite to
    tank.ai_class persists, so the choice is stable across the tank's turns and the
    end-game reveal stays -2.  game.py FLAG: if the driver later gains this hook,
    move it there.  rand[0,7)+1 cannot yield 8, so this never recurses."""
    if tank.ai_class == C.AI_UNKNOWN and tank.reveal_type != -2:
        tank.ai_class = state.rng.pick(7) + 1       # rand[0,7) + 1 => class 1..7
        tank.reveal_type = -2                       # tank+0x24 = -2 (type hidden)


def take_turn(state, tank):
    if getattr(tank, "skill", 0):                   # the browser version; not in the original
        return _turn_skilled(state, tank)
    _resolve_unknown(state, tank)                   # FUN_3014_10bd Unknown re-roll
    cls = tank.ai_class
    fn = _TURN.get(cls, _turn_shooter)
    angle, power, weapon = fn(state, tank)
    if state.terrain.has_roof and cls != C.AI_MORON:
        angle, power = _duck_roof(state, tank, angle, power)
    return angle, power, weapon


def _fly(state, tank, angle, power, roof=True):
    """Simulate a shot in a cave: (x, y, hit the roof).  Without `roof` it flies through."""
    proj = physics.launch(tank, state.cfg, _DUMMY_WEAPON, power, angle)
    proj.guidance = None
    for _ in range(20 * 60 * C.PHYSICS_SUBSTEPS):
        physics.step(proj, state.cfg)
        if not physics.handle_walls(proj, state.cfg, state.w, state.h):
            break
        x, y = int(proj.px), int(proj.py)
        if y >= state.h - 1:
            break
        if state.terrain.is_dirt(x, y):
            if state.terrain.roof_bottom(x, y) is None:
                break
            if roof:
                return proj.px, proj.py, True
    return proj.px, proj.py, False


def _duck_roof(state, tank, angle, power):
    """RECONSTRUCTED: in a cave, swap a shot that would hit the roof for a flatter one
    that comes down in the same place, so each type keeps its own aim."""
    if not _fly(state, tank, angle, power)[2]:
        return angle, power
    aim_x = _fly(state, tank, angle, power, roof=False)[0]
    target = _enemy_nearest_x(state, tank, aim_x)
    if target is None:
        return angle, power
    best = (abs(aim_x - tank.x) + state.w, angle, power)
    for elev in range(70, 4, -5):
        turned = elev if aim_x >= tank.x else 180 - elev
        strength = _solve_power(state.cfg, tank.x, tank.y, aim_x, target.y, elev)
        for _ in range(3):                      # correct for wind
            if strength is None or not 30 <= strength <= 1000:
                break
            x, _y, roof = _fly(state, tank, turned, strength)
            if roof:
                break
            best = min(best, (abs(x - aim_x), turned, int(round(strength))))
            if best[0] < 5:
                return best[1:]
            strength *= math.sqrt(max(1, abs(aim_x - tank.x)) / max(1, abs(x - tank.x)))
    return best[1:]


# ---------------------------------------------------------------------------
# Skill levels, NOT in the original.  The original types differ in how they aim, so how good
# they are depends on the wind, the walls and the land.  The browser version gives each
# computer tank a `skill` from 1 to 5 instead: 1 fires at random, and the others work out
# the right shot and then miss by a random distance.
# ---------------------------------------------------------------------------
SKILL_ERROR = {2: 120, 3: 60, 4: 30, 5: 12}         # typical miss, in pixels
# Like people, they need a few shots to find the range.  The first shot of a round misses by
# this much more, and every next shot by RANGING times as much as the one before.
FIRST_ERROR = 150
RANGING = 0.7


def _turn_skilled(state, tank):
    if tank.skill == 1:
        return _turn_moron(state, tank)
    weapon = pick_weapon(state, tank)
    foes = [t for t in state.tanks if t.alive and t is not tank and not _friendly(state, tank, t)]
    if not foes:
        return _clamp_ang(tank.angle), _clamp_pow(tank.power), weapon
    if tank.skill >= 4:                             # the good ones finish off the most damaged
        # Shields do not count, or they would all start with whoever has not bought one.
        least = min(t.health for t in foes)
        foes = [t for t in foes if t.health == least]
    target = foes[state.rng.pick(len(foes))]
    angle, power = _best_shot(state, tank, target)
    typical = SKILL_ERROR[tank.skill] + FIRST_ERROR * RANGING ** tank.ai_tries
    tank.ai_tries += 1                              # back to 0 when a round starts
    error = sum(state.rng.uniform(-typical, typical) for _ in range(3))     # close to a bell curve
    far = max(1.0, abs(target.x - tank.x))
    # Range grows with the square of the power.  Never fall so short that it hits itself.
    power *= math.sqrt(max(min(far, 60.0), far + error) / far)
    return _clamp_ang(angle), _clamp_pow(int(round(power))), weapon


def _best_shot(state, tank, target):
    """(angle, power) that lands on `target`, or the closest there is, by trying it out
    with the real wind, land and roof."""
    far = max(1.0, abs(target.x - tank.x))
    best = (math.inf, 45 if target.x >= tank.x else 135, 500)
    for elev in (60, 45, 75, 30, 83, 15, 5):
        angle = elev if target.x >= tank.x else 180 - elev
        power = _solve_power(state.cfg, tank.x, tank.y, target.x, target.y, elev)
        for _ in range(4):                          # correct for wind
            if power is None or not 30 <= power <= 1000:
                break
            x, y, roof = _fly(state, tank, angle, power)
            if roof:
                break
            best = min(best, (math.hypot(x - target.x, (y - target.y) / 2), angle, power))
            if best[0] < 8:
                return best[1:]
            power *= math.sqrt(far / max(1.0, abs(x - tank.x)))
    return best[1:]


def _wind_seed_angle(state, right):
    """Spoiler/Cyborg seed: w = |3*WIND/10| + VISCOSITY/2 (clamp 70);
    angle = 85-w (right) or 95+w (left) (MECHANICS)."""
    w = abs(3 * state.cfg.wind / 10) + state.cfg.AIR_VISCOSITY / 2
    w = min(70, w)
    return (85 - w) if right else (95 + w)


def _turn_moron(state, tank):                       # FUN_362c_0241 (fully random)
    """Byte-faithful to FUN_362c_0241: power = (rng(self.health)+1)*10 where the
    cap is the tank's CURRENT health (tank+0xa2, FUN_362c_0241.c:19), so a damaged
    Moron rolls lower power; angle = rng(0xb5) = [0,180] re-rolled until it points
    to a side that actually holds an enemy (L22-32: reject angle>90 with no enemy
    on the left, angle<90 with none on the right).  Weapon is fully random
    (FUN_362c_02d1)."""
    power = (state.rng.pick(max(1, tank.health)) + 1) * 10   # (rng(health)+1)*10
    left = sum(1 for t in state.tanks
               if t.alive and t is not tank and not _friendly(state, tank, t) and t.x < tank.x)
    right = sum(1 for t in state.tanks
                if t.alive and t is not tank and not _friendly(state, tank, t) and t.x >= tank.x)
    angle = state.rng.pick(181)                              # rng(0xb5) => [0,180]
    if left or right:                                        # else: no enemies, take first roll
        for _ in range(64):                                 # bounded re-roll (binary loops to satisfy)
            aims_left = angle > 90                           # >0x5a, mirror of L26/L29 split at 90
            if (aims_left and left) or ((not aims_left) and right):
                break
            angle = state.rng.pick(181)
    return _clamp_ang(angle), _clamp_pow(power), pick_weapon(state, tank, random=True)


def _score_nearest_enemy(state, tank):
    """FUN_420d_007e.c:72-77 target pick: the live enemy nearest by HORIZONTAL
    DISTANCE -- minimises abs(DAT_5f38_d576[cand] - self+0xe), where +0xe / d576 is
    world X (FACT: the same +0xe term is the X coordinate in the power oracle
    FUN_2e50_05e9.c:67, and FUN_24c8_000a.c:35 compares d576[i] against +0xe as the
    X axis; the SoA base algebra is d576 = record_base + 0xe).  The prior port keyed
    on abs(enemy.score - self.score) under a FALSE catalog claim 'tank+0xe = score';
    +0xe is X, +0xac is score (objects.py:76,118).  The candidate prefilter at L33-35
    (DAT_5f38_d578[i] <= self+0x10, and the line-of-fire weighting via FUN_420d_0049
    -> DAT_5f38_ec88) is not pinned to a port field and is left unported -- FLAGGED."""
    return _score_nearest_enemy_ex(state, tank, None)


def _score_nearest_enemy_ex(state, tank, exclude):
    """FUN_420d_007e.c:72-77 with the inline-refine give-up exclusion (:103-106):
    skip any target id in `exclude` (those whose +0x7a skip flag the binary set when
    a prior refine pass walked to exactly 90)."""
    best, bd = None, 1 << 30
    for t in state.tanks:
        if exclude and id(t) in exclude:
            continue
        if t.alive and t is not tank and not _friendly(state, tank, t):
            d = abs(t.x - tank.x)                    # FUN_420d_007e.c:72-74 |d576[cand]-(+0xe)|
            if d < bd:
                best, bd = t, d
    return best


def _seed_angle(tank, target):
    """FUN_420d_007e.c:86-91 seeds the angle from FUN_1000_1421(self.y-target.y+2,
    target.x-self.x) -- a 2-arg arctangent of the target geometry -- stored to +0x32
    (FUN_1000_14df), with NO steepening: the binary passes the raw atan2 seed.

    FACT: the seed is the line-of-sight elevation derived from the target geometry;
    arg1 = (self+0x10 - target+0x10) + 2 = the Y delta (+ve = target higher), arg2 =
    target+0xe - self+0xe = the X delta.  Shooter then runs its OWN one-sided refine
    (FUN_420d_007e.c:92-108, _shooter_refine), not the FUN_44b2_000a bracket.

    The prior port forced max(LOS, 85) (steep) on an INTERP that the bracket dies at
    the LOS; that override has no decompile basis (the binary passes the raw seed)
    and is removed.  Game-angle space (0=E, 90=up, 180=W); mirrored left.  The exact
    FUN_1000_1421 internal arg order is the documented INT-3E emulator gap, but the
    seed quantity (atan2 of the target geometry) is what +0x32 receives."""
    dy_up = (tank.y - target.y) + 2                  # arg1: +ve = target higher on screen
    dx = target.x - tank.x                           # arg2: X delta
    los = math.degrees(math.atan2(dy_up, abs(dx)))   # raw line-of-sight elevation seed
    elev = max(1, min(89, los))                      # FUN_420d_007e.c:86-91 raw seed, no steepen
    return int(round(elev if dx >= 0 else 180 - elev))


def _shooter_refine(state, tank, target):
    """FUN_420d_007e.c:92-108: the Shooter's OWN one-sided inline refine, NOT the
    FUN_44b2_000a two-sided bracket.  From the seeded angle (+0x32), re-solve the
    strict oracle (FUN_2e50_05e9, :93); on ANY negative sentinel (-1 OR -2, the
    inline loop does NOT distinguish them, :94) step the angle TOWARD vertical
    (+1 if <90 else -1, :95-100); loop while no real power (local_10 < 1, :108).  At
    exactly 90 (:102) it marks the target resolved and RECURSES to re-pick a
    different target (:103-106); the port models that by excluding this target and
    re-running the Shooter pick.  Returns (game_angle, power) or None to recurse.

    INTERP: the oracle is called strict here -- a flag-less (param_4==0) call never
    returns a negative (FUN_2e50_05e9.c:110-119 only emit 0xfffe/0xffff when
    param_4!=0), so the :94 `local_10 < 0` test can only fire under strict; the same
    strict path FUN_44b2_000a.c:27 uses."""
    cfg = state.cfg
    angle = int(tank.angle)
    power = None
    for _ in range(200):                             # bound; binary exits on power or angle==90
        r = _oracle(cfg, tank, angle, target.x, target.y, strict=True)   # :93
        if r < 0:                                    # :94 either sentinel -> step toward 90
            angle += 1 if angle < 90 else -1         # :95-100
        elif r >= 1:                                 # :108 loop exits only on local_10 >= 1
            power = r                                # real power -> done
            break
        else:
            # 0 <= r < 1: the binary neither steers (:94 false) nor exits (:108
            # `< 1` true) -- an unreachable corner (a sub-1 hit power needs target
            # ~= source given x=max(1,|dx|)).  Break to the bounded fallback rather
            # than spin the unchanged angle to the loop bound.
            break
        if angle == 90:                              # :102 hit vertical -> drop target, recurse
            return None                              # :103-106 (port: exclude + re-pick)
    return _clamp_ang(angle), _clamp_pow(power if power is not None else 0)


def _turn_shooter(state, tank, _exclude=None):      # FUN_420d_007e
    exclude = _exclude if _exclude is not None else set()
    target = _score_nearest_enemy_ex(state, tank, exclude)
    if not target:
        # FUN_420d_007e.c:56-60: no candidate -> fall back to the Tosser opener.
        return _tosser_opener(state, tank, pick_weapon(state, tank))
    tank.angle = _clamp_ang(_seed_angle(tank, target))   # FUN_1000_14df store to +0x32
    res = _shooter_refine(state, tank, target)           # FUN_420d_007e.c:92-108 one-sided refine
    if res is None:                                       # :105 recurse with this target resolved
        exclude = exclude | {id(target)}
        return _turn_shooter(state, tank, exclude)
    angle, power = res
    return angle, power, pick_weapon(state, tank)


def _turn_poolshark(state, tank):                   # FUN_415d_000c (Shooter) + _0241 wall fine-tune
    """Poolshark take-turn shares the Shooter aim (FUN_415d_000c is a real-bytes
    Shooter entry, catalog 14 s.1.3/s.5).  Its DISTINCT behaviour is the
    end-of-turn FUN_415d_0241 fine-tune: under bouncy walls (DAT_5f38_5154==3||4)
    a +-1 deg micro-adjust off the last landing point, capped at 4 tries
    (tank+0x38).  The port has one entry, so the fine-tune is folded in here when a
    landing has been observed and the live wall mode is bouncy; otherwise it aims
    like the Shooter."""
    exclude = set()
    for _ in range(8):                               # bound the give-up/re-pick recursion
        target = _score_nearest_enemy_ex(state, tank, exclude)
        if not target:
            # FUN_420d_007e.c:56-60 (shared Shooter entry): no candidate -> Tosser opener.
            return _tosser_opener(state, tank, pick_weapon(state, tank))
        adj = _poolshark_walltune(state, tank, target)
        if adj is not None:                          # FUN_415d_0241 (wall-gated ranging)
            return adj[0], adj[1], pick_weapon(state, tank)
        tank.angle = _clamp_ang(_seed_angle(tank, target))
        res = _shooter_refine(state, tank, target)   # shared FUN_420d_007e.c:92-108 one-sided refine
        if res is None:                              # :105 drop this target, re-pick
            exclude.add(id(target))
            continue
        angle, power = res
        return angle, power, pick_weapon(state, tank)
    return tank.angle, tank.power, pick_weapon(state, tank)


def _poolshark_bouncy_walls(state):
    """DAT_5f38_5154 in {3,4} gates FUN_415d_0241 (FUN_415d_0241.c:17).  The port
    holds 5154 in cfg.live_elastic, and the enum (config.py:21-22) pins
    3 = RUBBER, 4 = SPRING -- byte-exact match to the binary's == 3 || == 4."""
    return getattr(state.cfg, "live_elastic", getattr(state.cfg, "elastic", 0)) in (3, 4)


def _poolshark_walltune(state, tank, target):
    """FUN_415d_0241: only under bouncy walls, and only once a shot has landed,
    do a +-1 deg micro-adjust off the GLOBAL last-landing x (DAT_5f38_e346) capped
    at 4 tries via tank.ai_tries (tank+0x38).  Returns (angle,power) or None to
    fall through to the Shooter aim.  Steps are byte-exact (+-1 deg); the +0x38
    4-try cap resets and drops the target on exhaustion (L30-34)."""
    last = state.last_landing
    if last is None or not _poolshark_bouncy_walls(state):
        return None
    lx, ly = last
    tank.ai_tries += 1                               # tank+0x38 += 1
    if tank.ai_tries > 4:                            # L30-34: give up after 4
        tank.ai_tries = 0
        return None
    angle = int(tank.angle)
    if abs(tank.x - target.x) < abs(tank.x - lx):    # L36 landed FARTHER than target
        angle += 1                                   # L37  +1 deg
        if angle == 90:                              # L38-42 hit vertical -> drop target
            tank.ai_tries = 0
            return None
    elif ly >= target.y and angle != 0:              # L45/48-53 landed not-higher: -1 deg
        angle -= 1
    return _clamp_ang(angle), _clamp_pow(tank.power)


def _tosser_opener(state, tank, weapon):
    """FUN_4b6b_0007: the ranging lob into OPEN SPACE toward the tank<->screen-edge
    midpoint at half screen height (NOT aimed at the enemy).  Extracted so the
    Shooter no-target fallback (FUN_420d_007e.c:59 calls FUN_4b6b_0007) reuses the
    exact opener; also the last_landing-is-None branch of _turn_tosser."""
    target = nearest_enemy(state, tank)             # only to choose a side
    right = (target.x >= tank.x) if target else True
    angle = state.rng.pick(70) + 10                 # rng(0x46)+10 => 10..79 (FUN_4b6b_0007.c:18-19)
    if not right:
        angle = 180 - angle                         # 0xb4 - angle => 101..170 (:21)
        aim_x = tank.x // 2                          # midpoint self<->left edge (:22)
    else:
        aim_x = tank.x + (state.w - 1 - tank.x) // 2   # midpoint self<->right edge (:25)
    aim_y = (state.h - 1) // 2                       # ef3a/2 = half screen height (:27)
    elev = min(89, angle if angle <= 90 else 180 - angle)
    power = _solve_power(state.cfg, tank.x, tank.y, aim_x, aim_y, elev)
    if power is None:
        power = 600.0                                # opener oracle never -1's; bounded fallback
    return _clamp_ang(angle), _clamp_pow(power), weapon


def _turn_tosser(state, tank):                      # FUN_4b6b_0007 / _00fe / _033c
    """Artillery ranging, byte-faithful (port/RECOVERED_AI_TOSSER.md).  The binary
    runs a turn-start opener (FUN_4b6b_0007) then a turn-end bracket (FUN_4b6b_00fe
    -> _033c); the port has one entry, so: with no observed landing yet -> OPENER
    (a ranging lob into OPEN SPACE toward the tank<->screen-edge midpoint at half
    screen height, NOT aimed at the enemy); with a prior landing -> pick the enemy
    nearest THAT landing (FUN_4b6b_00fe) and apply one +-10 power / +-2 angle
    bracket step (FUN_4b6b_033c).  last_landing is correctly a single GLOBAL
    (matches DAT_5f38_e346/e348 - confirmed faithful, do not make it per-tank)."""
    last = state.last_landing
    weapon = pick_weapon(state, tank)

    if last is None:                                # FUN_4b6b_0007 opener
        return _tosser_opener(state, tank, weapon)

    lx, ly = last                                    # FUN_4b6b_00fe: enemy nearest the landing x
    # FUN_4b6b_00fe.c:84-93 forced-target override: if the last flight's
    # directly-hit tank (DAT_5f38_e1e4/e1e6) is valid, alive, and reachable
    # (FUN_3a16_198d friendly test), aim at THAT tank instead of the
    # nearest-to-landing pick.  Cleared at each shot launch (game.fire).
    target = getattr(state, "direct_hit_tank", None)
    if target is None or not target.alive or _friendly(state, tank, target):
        target = _enemy_nearest_x(state, tank, lx)
    if target is None:
        return _clamp_ang(tank.angle), _clamp_pow(tank.power), weapon

    angle, power = tank.angle, tank.power            # FUN_4b6b_033c: one bracket step
    if abs(tank.x - target.x) < abs(tank.x - lx):    # shell fell FARTHER => overshoot
        power -= 10
    elif ly < target.y:                              # shell landed HIGHER on screen (short + high)
        if _tosser_steepen_gate(state, ly):
            if angle < 85:
                angle += 2                           # toward vertical (85)
            elif angle > 95:
                angle -= 2                           # (95); [85,95] frozen
        power += 10
    else:                                            # short + low: just add power
        power += 10
    return _clamp_ang(angle), _clamp_pow(power), weapon


def _enemy_nearest_x(state, tank, x):               # FUN_4b6b_00fe core
    best, bd = None, 1 << 30
    for t in state.tanks:
        if t.alive and t is not tank and not _friendly(state, tank, t):
            d = abs(t.x - x)
            if d < bd:
                best, bd = t, d
    return best


def _tosser_steepen_gate(state, landing_y):         # FUN_4b6b_033c.c:28
    """(50d8==0) || ((ef40+ef38)/2 < e348): 50d8 = Cavern flag (solid roof).  Not a
    cavern -> always steepen; in a cavern only steepen if the shell landed in the
    LOWER half (else a steeper lob hits the roof).  Port: live_sky == CAVERN, with
    the playfield vertical midpoint approximated as h/2 (Y grows downward)."""
    if (getattr(state, "live_sky", "") or "").upper() != "CAVERN":
        return True
    return (state.h // 2) < landing_y


def _clamp_ang(a):
    return int(max(0, min(180, a)))


def _clamp_pow(p):
    return int(max(0, min(1000, p)))


def _spoiler_target(state, tank):
    """FUN_44b2_0163.c:23-35: pick a live, not-yet-resolved enemy at RANDOM
    (FUN_3bf9_048b over the candidate count), not the nearest.  This is the only
    difference between Spoiler and Cyborg target selection (Cyborg swaps in the
    weighted scorer, FUN_24c8_03e3.c:29)."""
    cands = [t for t in state.tanks
             if t.alive and t is not tank and not _friendly(state, tank, t)]
    if not cands:
        return None
    return cands[state.rng.pick(len(cands))]


def _turn_spoiler(state, tank):                     # FUN_44b2_0163 (random target + angle search)
    target = _spoiler_target(state, tank)
    if not target:
        return tank.angle, tank.power, pick_weapon(state, tank)
    # FUN_44b2_0163.c:38-43: fixed steep seed -- 0x41 (65) aiming right, 0x73 (115)
    # aiming left (tank+0xe = world x) -- then the FUN_44b2_000a angle bracket.
    tank.angle = 65 if tank.x < target.x else 115
    angle, power = _search_aim(state, tank, target.x, target.y)
    return angle, power, pick_weapon(state, tank)


def _turn_cyborg(state, tank):                      # FUN_24c8_03e3 (scorer + wind-seeded search)
    target = cyborg_target(state, tank)
    if not target:
        return tank.angle, tank.power, pick_weapon(state, tank)
    # FUN_24c8_03e3.c:33-46: w = |3*wind/10| + visc/2, clamp 70; angle = 85-w
    # aiming right (self.x < target.x), 95+w aiming left; then FUN_44b2_000a.
    tank.angle = _clamp_ang(_wind_seed_angle(state, tank.x < target.x))
    angle, power = _search_aim(state, tank, target.x, target.y)
    return angle, power, pick_weapon(state, tank)


def _turn_chooser(state, tank):                     # FUN_2132_000f (byte-exact 2026-06-25)
    """Three-way selector, recovered from the RAW BYTES of FUN_2132_000f (the entry
    is not a Ghidra function object -- disassembled at file 0x17d2f; the far-ptr
    globals DS 0x2e6/0x2ea/0x2f6 resolve to class records 2/3/6, take-turn slots
    320d:007e / 315d:000c / 34b2:0163).  The binary:
      1. runs the SHOOTER turn unconditionally (FUN_420d_007e), which sets the
         clear-line-of-fire flag DAT_5f38_ec88 as a side effect (0x17d64);
      2. if ec88==1 (clear shot) -> commit Shooter, done -- it already fired (0x17d6f);
      3. else, no clear shot: bouncy walls (5154==3 RUBBER || 4 SPRING) -> Poolshark
         (0x17d9d/0x17dab); otherwise -> Spoiler (0x17dd2).
    It NEVER selects Tosser or Moron: the prior 'else -> Tosser, Moron fallback'
    (catalog 14 s.3 + the old port) is REFUTED by the bytes -- 0x17dd2 installs class
    6 (Spoiler), and classes 1/4 are never referenced in the function.  The port has
    no ec88 field, so it substitutes the _clear_shot terrain line-of-fire probe for
    'Shooter found a clear shot' (FUN_420d_0049->ec88 left unported, see
    _score_nearest_enemy).  The binary's fast-path (0x17d4a: re-run the SAVED tactic
    while the current target lives) is a per-turn optimisation the port approximates
    by re-selecting each turn -- FLAGGED: diverges only if the line-of-fire/wall
    state changes mid-engagement against a still-living target."""
    target = nearest_enemy(state, tank)
    if target and _clear_shot(state, tank, target):     # ec88==1: clear line of fire -> Shooter
        return _turn_shooter(state, tank)               # 0x17d76 commit Shooter (already fired)
    if _poolshark_bouncy_walls(state):                  # 0x17d9d 5154==3||4 (RUBBER/SPRING)
        return _turn_poolshark(state, tank)             # 0x17dab Poolshark
    return _turn_spoiler(state, tank)                   # 0x17dd2 Spoiler (NOT Tosser/Moron)


def _clear_shot(state, tank, target):
    """Crude line-of-fire test: sample the straight line for terrain."""
    x0, y0 = tank.x, tank.y - 6
    x1, y1 = target.x, target.y - 6
    steps = max(1, int(math.hypot(x1 - x0, y1 - y0)))
    for i in range(1, steps):
        x = int(x0 + (x1 - x0) * i / steps)
        y = int(y0 + (y1 - y0) * i / steps)
        if state.terrain.is_dirt(x, y):
            return False
    return True


_TURN = {
    C.AI_MORON: _turn_moron,
    C.AI_SHOOTER: _turn_shooter,
    C.AI_POOLSHARK: _turn_poolshark,
    C.AI_TOSSER: _turn_tosser,
    C.AI_CHOOSER: _turn_chooser,
    C.AI_SPOILER: _turn_spoiler,
    C.AI_CYBORG: _turn_cyborg,
}


# ---------------------------------------------------------------------------
# Buying (catalog 14 section 6)
# ---------------------------------------------------------------------------
def buy(state, tank):
    if not state.cfg.is_on("COMPUTERS_BUY"):
        return
    if tank.ai_class == C.AI_MORON:
        _buy_moron(state, tank)
    else:
        _buy_shared(state, tank)


def _owns(tank, slot):
    return tank.inventory[slot] > 0


def _buy_shared(state, tank):
    """FUN_21b5_05f7 (classes 2-7): best shield, parachute, missiles to 5,
    batteries to 8 - deterministic."""
    econ = state.economy
    for shield in (weapons.SLOT_HEAVY_SHIELD, weapons.SLOT_FORCE_SHIELD, weapons.SLOT_SHIELD):
        if not any(_owns(tank, s) for s in weapons.SHIELD_SLOTS):
            econ.buy(tank, shield)
    if not _owns(tank, weapons.SLOT_PARACHUTE):
        if econ.buy(tank, weapons.SLOT_PARACHUTE):
            tank.parachute_deployed = True
    for slot in (weapons.SLOT_MISSILE, weapons.SLOT_BABY_MISSILE):
        guard = 0
        while tank.inventory[slot] < 5 and econ.available[slot] and guard < 20:
            if not econ.buy(tank, slot):
                break
            guard += 1
    guard = 0
    while tank.inventory[weapons.SLOT_BATTERY] < 8 and guard < 20:
        if not econ.buy(tank, weapons.SLOT_BATTERY):
            break
        guard += 1


def _buy_moron(state, tank):
    """FUN_362c_004e: weighted-random over the desirability table."""
    econ = state.economy
    for _ in range(10):                              # up to 10 roulette picks
        cands, wts = [], []
        for slot, wt in weapons.MORON_WEIGHTS.items():
            if wt > 0 and econ.can_buy(tank, slot):
                cands.append(slot)
                wts.append(wt)
        if not cands:
            break
        pick = cands[state.rng.roulette(wts)]
        if not econ.buy(tank, pick):
            break
