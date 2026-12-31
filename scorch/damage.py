"""Detonation -> damage -> shield -> health, plus fall damage.

Damage law (catalog 11 s.1) is LINEAR: damage% = (R - d)*100/R, zero beyond R,
rounded to int.  Byte-verified this round: all three explosion engines use the
same multiplier 100.0 -- standard FUN_4d1e_015a:107 (DAT_5f38_683c=100.0f), nuke
FUN_3770_041d:83 (DAT_5f38_5692=100.0f), dirt FUN_35d5_0009:97
(DAT_5f38_52aa=100.0f).  The catalog tagged the main-engine multiplier BLOCKED;
direct byte reads (file_off 0x55d80+offset) promote it to FACT.

Two distinct damage paths in the engine:
  FUN_4912_04b2 (apply_tank_damage): hit-counters -> shield gate FUN_4191_0034
    -> overflow to health FUN_3a16_0fe8.  Used by every radial/charge/laser hit.
  FUN_3a16_0fe8 (apply_health_direct): subtract from health, NO shield, NO
    hit-counter.  Used by the direct-hit instakill (FUN_4d1e_0021:24) and by
    tank-fall damage (FUN_2975_048c:222 and the faller half of the squash) --
    so a shield does NOT absorb fall damage or a direct hit.

Shield gate (FUN_4191_0034, s.3): D<S absorbed (S-=D), D>=S destroys shield and
overflows D-S to health.  Fall damage = 2*pixels (s.5.2, DAT_5f38_5164=2);
parachute deploys iff threshold < predicted damage and negates it.
"""
import math

from . import constants as C
from . import scoring
from .sound import sfx

# Direct-hit shield "chip": there is NO separate chip constant in v1.5.  When a
# shell is intercepted by a shield on the no-detonate path, the shield absorbs the
# projectile's OWN damage via tank+0x96 -= D (FUN_4191_0034.c:16-17; the absorb
# gate `if (param_2 < HP) HP -= param_2`).  RECOVERED_SHIELDS.md T3c: "the chip ==
# the projectile's damage, absorbed."  At a point-blank intercept the impact
# distance d -> 0, so the linear law round((R-d)*100/R) (FALLOFF_NUM=100) yields the
# weapon's full damage regardless of radius.  The prior flat 15 was fabricated.
SHIELD_CHIP_FULL = C.FALLOFF_NUM   # FACT: point-blank projectile damage = 100 (d=0)


def _tank_center(t):
    """Blast-distance reference for a tank: the tank's stored integer coordinate
    (+0x0e, +0x10) = (x, y), the SAME struct fields the explosion loop reads.

    The standard-explosion per-tank loop (FUN_4d1e_015a.c:95-97) computes the
    distance from the impact center to each living tank via FUN_4c70_002b, which
    reads the tank's stored coordinate pair.  The struct holds exactly ONE
    coordinate (+0x0e/+0x10, catalog 11 s.0 field map); +0x10 is the settle-time
    integer Y written by the fall loop (FUN_2975_048c.c:172) and equals the
    ground-top under the tank -- the BASE row, which the port stores as t.y.
    There is no separate "body-center" field, and no decompiled code applies a
    vertical offset before the distance compute (the offset slot inside
    FUN_4c70_002b is FP-mangled/Blocked, but the input it reads is the base
    coordinate; INTERPRETATION: the engine measures to the base).

    A prior `t.y - 4` here injected a spurious 4px vertical displacement, so a
    ground-level blast beside a tank measured d = hypot(h, 4) instead of h.  That
    overstated d and systematically UNDER-applied falloff -- worst for small
    radii: a Baby Missile (R=10) point-blank ground blast dealt 60 instead of
    100, and the outer ring of partial hits dropped below the strict d < R gate
    and registered 0 (the reported "partial hits that aren't registering").
    Measuring to the base (no offset) restores round((R-d)*100/R)."""
    return t.x, t.y


def _body_gap(tank, x, y):
    """Distance from a point to the nearest part of the area where shots hit the tank."""
    return math.hypot(max(0, abs(tank.x - x) - tank.half_width),
                      max(0, y - tank.y, tank.y - C.TANK_HIT_HEIGHT - y))


def shield_gate(tank, amount):
    """FUN_4191_0034.  Returns (overflow_to_health, absorbed_by_shield)."""
    if tank.shield_hp != 0 and amount != 0:
        if amount < tank.shield_hp:
            tank.shield_hp -= amount
            return 0, amount
        overflow = amount - tank.shield_hp
        absorbed = tank.shield_hp
        tank.shield_hp = 0
        tank.shield_item = 0
        return overflow, absorbed
    return amount, 0


def shield_failure_check(state, tank):
    """No-op: v1.5 has NO stochastic shield failure (RECOVERED_SHIELDS.md T2,
    byte-exact negative result).  Every writer of the shield-HP field tank+0x96
    was enumerated and classified deterministic (arm / absorb / recharge /
    overflow-destroy / swap / teleport); no RNG (FUN_3bf9_0099/048b) call exists
    on any shields.cpp path.  The manual's "shield failures" are the deterministic
    HP-overflow collapse in shield_gate (FUN_4191_0034:48), not a random drop.
    Kept as a no-op so the call site in apply_tank_damage is unchanged."""
    return False


def _note(state, tank, health=0, shield=0, cause="shot"):
    """Remember damage and what did it, for the shot log and so that no player is
    named for what lightning did."""
    if getattr(state, "struck", False):
        cause = "lightning"
        state.lightning_hits = [*state.lightning_hits, (tank.player_index, health, shield)]
    if getattr(state, "hits", None) is not None:
        state.hits.append((tank.player_index, cause, health, shield))


def apply_tank_damage(state, tank, amount, cause="shot"):
    """FUN_4912_04b2 -> shield gate -> FUN_3a16_0fe8 (health) + scoring."""
    amount = int(amount)
    if tank is None or amount <= 0 or not tank.alive:
        return
    shooter = state.current_shooter
    if shooter is not None:                         # hit counters (catalog 14 s.4.2)
        i = shooter.player_index
        tank.hits_this_round[i] = tank.hits_this_round.get(i, 0) + 1
        tank.hits_career[i] = tank.hits_career.get(i, 0) + 1

    overflow, absorbed = shield_gate(tank, amount)
    if absorbed > 0 and tank.shield_hp == 0:        # shield destroyed by this hit
        sfx.play("shield_collapse", enabled=state.cfg.is_on("SOUND"))
    if absorbed > 0:
        _note(state, tank, shield=absorbed, cause=cause)
        scoring.award_hit(state, shooter, tank, absorbed, shield_hit=True)
        # A non-failproof shield that just took a hit may spontaneously fail
        # (catalog 02 s.9).  Only meaningful while the shield survived the hit
        # (D < S); a hit that already destroyed the shield (overflow > 0) has
        # nothing left to fail.
        if tank.shield_hp > 0:
            shield_failure_check(state, tank)
    if overflow > 0:
        _apply_health_direct(state, tank, overflow, count_hit=False, cause=cause)


def _apply_health_direct(state, tank, amount, count_hit=True, cause="shot"):
    """FUN_3a16_0fe8: subtract from the health accumulator, bypassing the shield.

    Awards the per-hit score (FUN_4098_0308 at FUN_3a16_0fe8:60) when count_hit;
    when called as the overflow tail of FUN_4912_04b2, the score was already
    awarded by the shield gate so count_hit is False.  Kills when health crosses
    zero (the DAT_5f38_dd5c burial branch routes a buried tank to FUN_3a16_0f44;
    here every zero-crossing kills)."""
    amount = int(amount)
    if amount <= 0 or not tank.alive:
        return
    if count_hit:
        scoring.award_hit(state, state.current_shooter, tank, amount, shield_hit=False)
    _note(state, tank, health=min(amount, tank.health), cause=cause)
    tank.health -= amount
    if tank.health <= 0:
        tank.health = 0
        kill_tank(state, tank)


def apply_fall_damage(state, tank, amount):
    """Tank-fall damage path (FUN_2975_048c:222 / squash faller :71): health
    direct, no shield, no hit-counter, attributed to no shooter."""
    _apply_health_direct(state, tank, amount, count_hit=False, cause="fall")


def kill_tank(state, victim, weapon=None):
    """Mark `victim` dead and run the death FX.

    `weapon` is the KILLING weapon Item (the detonating weapon whose blast did
    the lethal damage), threaded through to the death blast so its crater uses
    that weapon's effective radius.  The binary reads this as the global
    `DAT_5f38_120e[DAT_5f38_e344]` at FUN_3ef5_029a.c:96 -- the CURRENT
    projectile's per-weapon radius word (catalog 11 s.1.1:101; e344 =
    "current projectile's weapon-type id", catalog 12 s.40).  The port latches
    that current weapon in `state.current_weapon` at detonation (explode /
    direct_hit) and falls back to it when no explicit `weapon` is passed, so a
    radial-blast kill (which never threads a weapon argument through the radial
    loop) still recovers the killing weapon's radius -- exactly the binary's
    global-current-weapon model.  A non-weapon kill (fall/burial/squash) leaves
    both None and the death FX uses its fallback radius (death.py:71)."""
    if not victim.alive:
        return
    victim.alive = False
    victim.health = 0
    # NO award here: the binary awards inside the kill roulette (FUN_271b_0005
    # offset 006d -> FUN_4098_0263) when the dead-tank sweep PROCESSES the
    # corpse, not when health crosses zero.  The port's death queue fires the
    # ("award", tank) signal at that processing point (death.step_queue), where
    # game runs scoring.award_kill + the die taunt.  A stub state without the
    # queue (dump mocks) gets FX only, matching the old caller-owns-scoring
    # split.  See scorch-re/notes_death_throe_roulette.md s.2.1.
    if weapon is None:
        weapon = getattr(state, "current_weapon", None)
    state.on_tank_destroyed(victim, weapon)


def explode(state, cx, cy, radius, carve=True, spare=None, most=None):
    """Standard explosion FUN_4d1e_015a: carve crater + linear radial damage.

    Per-tank loop (:87-126): for each living tank, d = dist(center); if d < R,
    dmg = ROUND((R - d) * 100 / R) -> FUN_4912_04b2.  Strict d < R gate (:106).

    Not in the original: the distance is measured to the middle of the tank's base, so a
    small blast could touch the side of a tank without harming it.  A blast that reaches
    the body now does at least a little damage, up to NEAR_MISS_MOST.

    `state.current_weapon` is the weapon whose blast this is (set by the caller
    in weapon_behaviors.detonate, the latch site mirroring DAT_5f38_e344); a
    kill triggered inside the radial loop reads it for the death-blast radius.
    `spare` is a tank that this blast does not harm; `most` caps the damage per tank."""
    radius = int(radius)
    if radius <= 0:
        return
    if carve:
        state.terrain.carve_circle(cx, cy, radius)
        state.add_explosion(cx, cy, radius)
    for tank in list(state.tanks):
        if not tank.alive or tank is spare or tank is getattr(state, "spared", None):
            continue
        tx, ty = _tank_center(tank)
        d = math.hypot(tx - cx, ty - cy)
        dmg = 0
        if d < radius:
            dmg = round((radius - d) * C.FALLOFF_NUM / radius)
        gap = _body_gap(tank, cx, cy)
        if gap < radius:
            dmg = max(dmg, math.ceil((radius - gap) * C.NEAR_MISS_MOST / radius))
        if most is not None:
            dmg = min(dmg, most)
        apply_tank_damage(state, tank, dmg)             # ignores a damage of 0


def direct_hit(state, tank):
    """FUN_4d1e_0021:24 direct-hit path: FUN_3a16_0fe8(tank, tank+0xa2, 1) --
    removes the tank's full remaining health via the health-direct path, so it
    bypasses the shield (a shielded tank never reaches here; it intercepts the
    shell and only chips, s.3.2).  The lethal kill's death blast reads the
    detonating weapon from state.current_weapon (latched in detonate())."""
    if tank.alive:
        _apply_health_direct(state, tank, tank.health, count_hit=True)


def shield_chip(tank, damage=SHIELD_CHIP_FULL, state=None):
    """Direct hit on a shielded tank: chip the shield, no detonation (s.3.2).

    The chip is the projectile's OWN damage absorbed by the shield -- there is no
    separate chip constant (RECOVERED_SHIELDS.md T3c; FUN_4191_0034.c:16-17 does
    `if (D < HP) HP -= D` else destroy).  `damage` defaults to the point-blank
    impact value (FALLOFF_NUM=100): at the intercept the distance d -> 0 and the
    linear law round((R-d)*100/R) gives the full damage for any radius.  Mirrors
    the gate's absorb-or-destroy on tank+0x96."""
    if tank.shield_hp > 0:
        if state is not None:
            _note(state, tank, shield=min(tank.shield_hp, int(damage)))
        tank.shield_hp = max(0, tank.shield_hp - int(damage))
        if tank.shield_hp == 0:
            tank.shield_item = 0


# ---- fall damage (catalog 11 section 5) ----
def predicted_fall_damage(terrain, tank):
    """FUN_2975_01a6: simulate the drop on a LOCAL copy of x/y (the tank is not
    moved); accumulate DAT_5f38_5164 (=2) per pixel until the footprint is
    supported (is_supported) or the floor (terrain.h-2) is reached.  Returns
    2 * pixels_it_would_fall -- the manual's 'onboard computer estimate'."""
    x, y = tank.x, tank.y
    floor = terrain.h - 2
    pixels = 0
    while y < floor:
        if terrain.is_supported(x, y, tank.half_width):
            break
        y += 1
        pixels += 1
    return pixels * C.FALL_DMG_PER_PIXEL


def chute_should_deploy(terrain, tank):
    """FUN_2975_048c:157-168 deploy decision: only if the chute is DEPLOYED
    (+0x28) and chutes remain; then deploy iff threshold (+0x2c) == 0 OR
    threshold < predicted_fall_damage."""
    if not tank.parachute_deployed or tank.parachutes < 1:
        return False
    if tank.parachute_threshold == 0:
        return True
    return tank.parachute_threshold < predicted_fall_damage(terrain, tank)
