"""Per-weapon detonation and special flight behaviors.

Dispatch mirrors the weapon table at 5f38:1200 (per-type handler at +0x00,
behavior-class branch in FUN_2a4a_1349).  Effects follow MECHANICS "Weapon
behaviors" and catalog 11/12.  Where the exact geometry is FP-BLOCKED (riot
wedge trig, plasma battery multiplier) the documented effect is reconstructed
and flagged.
"""
import math

from . import constants as C
from . import damage
from . import palette as _pal
from .objects import Projectile
from .sound import sfx


def eff_radius(state, weapon):
    """Base blast radius * EXPLOSION_SCALE resolution scalar (catalog 09 s.1.5)."""
    return abs(weapon.blast) * state.explosion_scale


# ---------------------------------------------------------------------------
# Detonation dispatch (called when a projectile resolves at (x, y)).
# ---------------------------------------------------------------------------
def detonate(state, proj, x, y):
    w = proj.weapon
    # Latch the CURRENT detonating weapon (the binary's DAT_5f38_e344, set from
    # the projectile's +0x26 weapon-type id at FUN_2a4a_0b1f.c:36; catalog 12
    # s.40).  A tank killed by this blast reads it in damage.kill_tank so the
    # death crater uses this weapon's effective radius (FUN_3ef5_029a.c:96 reads
    # DAT_5f38_120e[DAT_5f38_e344]).
    state.current_weapon = w
    # Plasma and nuclear detonations have their OWN event tones (the plasma
    # siren FUN_3f76_03bd / the nuke engine FUN_3770_041d); the generic
    # "explosion" rumble (FUN_4d1e_03e3) is the standard-blast voice and would
    # double up on those two, so skip it for them and let their handler speak.
    cat = getattr(w, "category", "")
    if w.behavior not in ("tracer", "plasma") and cat != "nuclear":
        sfx.play("explosion", size=eff_radius(state, w), enabled=state.cfg.is_on("SOUND"))
    # Nuclear weapons (Baby Nuke / Nuke, category "nuclear") share behavior
    # "explosive" in the table but detonate through the NUKE engine FUN_3770_041d,
    # not the standard FUN_4d1e_015a: a big bright solid fireball, a long (129-frame)
    # white-hot flash, then a palette shrink-sweep -- distinct shape AND colour from
    # an ordinary missile (RECOVERED_ANIMATIONS.md s.2; bug C).  MIRV/Death's-Head
    # children are category "multi", so they correctly stay on the standard path.
    if getattr(w, "category", "") == "nuclear":
        _det_nuclear(state, proj, x, y)
        return
    fn = _DETONATORS.get(w.behavior, _det_explosive)
    fn(state, proj, x, y)


def _det_explosive(state, proj, x, y):
    damage.explode(state, x, y, eff_radius(state, proj.weapon))


def _det_nuclear(state, proj, x, y):
    """Nuke / Baby Nuke detonation -- port of FUN_3770_041d.

    Differs from the standard explosion (FUN_4d1e_015a) on three byte-confirmed
    points, all in FUN_3770_041d.c:
      * EXPAND (`for iVar2=1; iVar2<=R`) draws a FLAT-colour-200 filled disk at every
        radius (`FUN_4c70_07f6(x,y,iVar2,200)`, :40) -- a solid bright fireball, NOT
        the standard's `0xDD - r*20/R` thin ring ramp (FUN_4d1e_015a EXPAND ring).
      * FLASH runs `for iVar2=1; iVar2<0x82` = 129 frames (:48), vs the standard's
        `iVar2<0x32` = 49 (FUN_4d1e_015a.c:57) -- a much longer hold.
      * SHRINK sweeps the DAC band 200..241 (`for iVar2=200; iVar2<0xf2`, :64).
      * The radius is clamped to DAT_5f38_12aa (:35) -- the nuke is the largest blast
        in the game (Nuke blast=75 vs Missile 20).
    The explosion palette FUN_4d1e_00ae (shared by both engines) ramps the band to a
    pure-red hot ramp (R `(i*0x3f)/0x13`, G=B=0) then ANIMATES band 200 over span 40
    via the data-bound DAC callback `(*eefc)(200,0x28)`; the exact per-frame RGB of
    that callback is BLOCKED (video fn-pointer table, FUN_4ea1_0003), so the port
    renders the recovered STRUCTURE (flat hot fill + long flash + large size) with a
    white-hot->yellow->orange nuclear fireball in render._draw_explosion's nuke path.

    Damage is the same linear (R-d)*100/R law (FUN_3770_041d:78-100, multiplier
    DAT_5f38_5692=100.0, identical to the standard), so damage.explode carves the
    crater and applies radial damage; the visual is overridden to the nuke style."""
    # NUKE engine tone (FUN_3770_041d.c:39,48,51 -> a281 100/200 alternation,
    # sound module routes "nuke" through the explosion-family voice).  Replaces
    # the generic "explosion" detonate() suppresses for the nuclear category.
    sfx.play("nuke", size=eff_radius(state, proj.weapon), enabled=state.cfg.is_on("SOUND"))
    r = eff_radius(state, proj.weapon)
    damage.explode(state, x, y, r, carve=False)             # damage only (no fireball)
    state.terrain.carve_circle(int(x), int(y), int(r))      # the crater
    state.add_explosion(int(x), int(y), int(r), nuke=True)  # the nuke fireball


def _det_funky(state, proj, x, y):
    """Funky Bomb (FUN_3319_0516 + chain FUN_3319_01fe).

    Energy budget = blast*10 (FUN_3319_0516:14, DAT_5f38_d506).  15 random
    scatter offsets are precomputed (FUN_3319_0016, DAT_5f38_d508/d526) and
    cycled 0..14.  The bounded chain spawns multi-colour flame sub-explosions
    and applies damage min(local_6,10) per step, where local_6 = budget/5 steps
    down by 0x32 (FUN_3319_01fe:59,75-83).  Confined to the scatter box."""
    r = eff_radius(state, proj.weapon)
    budget = int(abs(proj.weapon.blast)) * 10            # d506 = blast*10 (FUN_3319_0516:14)
    # 15 random scatter offsets (cycled 0..14), within the blast box (d508/d526)
    n = proj.weapon.params.get("scatter", 15)
    offsets = [(state.rng.pick(int(2 * r) + 1) - int(r),
                state.rng.pick(int(2 * r) + 1) - int(r)) for _ in range(n)]
    # NO central blast: FUN_3319_0516 goes straight to the scatter chain.  All
    # damage comes from the bounded flame chain.  The chain SEEDS at the bomb's
    # own impact point (DAT_5f38_e1e4/e1e6) then cycles the scatter offsets, so
    # the first flame lands where the bomb hit and subsequent flames scatter.
    flame_r = max(8, r * 0.3)
    chain = [(0, 0)] + offsets
    i = 0
    local_6 = budget // 5                                # FUN_3319_01fe:59
    while local_6 > 0:
        ox, oy = chain[i % len(chain)]
        sx, sy = int(x + ox), int(y + oy)
        # multi-colour flame sub-explosion (carves crater + radial damage)
        damage.explode(state, sx, sy, flame_r)
        # plus the per-step flat charge dmg = min(local_6, 10) applied AT the
        # flame point (FUN_4912_04b2 at DAT_5f38_e1e4/e1e6 = the sub-explosion
        # coordinate, :82), gated to a tank standing on that flame cell -- not
        # the global nearest, which would reach across the map.
        tk = _nearest_tank(state, sx, sy)
        if tk is not None and math.hypot(tk.x - sx, tk.y - sy) <= flame_r:
            dmg = local_6 if local_6 <= 10 else 10       # min(local_6, 10)
            damage.apply_tank_damage(state, tk, dmg)
        local_6 -= 0x32                                  # :75 step -50
        i += 1


def _nearest_tank(state, x, y):
    # Distance to the tank's stored base coordinate (t.x, t.y) -- the same
    # reference damage._tank_center uses, matching the binary's single
    # (+0x0e,+0x10) struct coord (no -4 body offset; see damage._tank_center).
    best, bd = None, 1e9
    for t in state.tanks:
        if t.alive:
            d = math.hypot(t.x - x, t.y - y)
            if d < bd:
                best, bd = t, d
    return best


def _pool_depth(state, x, y, r):
    """How deep the flame can pool at (x, y), in [0, 1].

    RECONSTRUCTED proxy for the BLOCKED 100-slot blob solver (catalog 12 s.7,
    FUN_36e6_000b / flow probe FUN_36e6_076c).  The decompiled flow probe reads
    pixels left/right/below: napalm stacks UPWARD only when walls on BOTH sides
    hold it (the `2 = stuck-between-walls` return); otherwise it drains down a
    slope.  A basin has terrain RISING ABOVE the landing on both flanks; flat
    open ground has no rise and drains.  Returns min(left_rise, right_rise)
    normalised by the blast radius -- the depth the pool can stack to before it
    overspills the lower rim.  Flat ground -> 0 (shallow splash); a deep pit ->
    ~1 (deep pool)."""
    t = state.terrain
    r = max(1, int(r))
    floor_y = t.column_top(x)                 # the pool floor (surface under impact)

    def rise(direction):
        best = 0
        for step in range(1, r + 1):
            top = t.column_top(x + direction * step)
            best = max(best, floor_y - top)   # how far the wall rises above the floor
        return best

    left, right = rise(-1), rise(1)
    enclosed = min(left, right)               # a pool only holds to the LOWER rim
    return max(0.0, min(1.0, enclosed / r))


def _det_napalm(state, proj, x, y):
    """Napalm / Hot Napalm: pooling flame; deeper pools do more heat.

    Heat coefficient pair is byte-confirmed (catalog 12 s.7, 5f38:5682-568e):
    Napalm (25, 30), Hot Napalm (40, 50).  The handler selects within the pair
    by pool depth -- a shallow splash uses the low coeff, a deep pool the high
    coeff ("creates more heat ... if it forms deep pools", manual L1074).
    weapon.heat carries the low coeff; weapon.params['deep_heat'] the high one.
    Per-tank burn is linear falloff over the pool (the trail-points x tanks
    double loop renders as distance-scaled heat passes)."""
    r = eff_radius(state, proj.weapon)
    low = proj.weapon.heat
    high = proj.weapon.params.get("deep_heat", low)
    depth = _pool_depth(state, int(x), int(y), r)      # 0 shallow .. 1 deep basin
    coeff = low + (high - low) * depth                 # deeper pool -> high coeff
    pool_r = r * (1.0 + 0.5 * depth)                   # a deep pool also spreads wider
    damage.explode(state, x, y, r, carve=False)
    state.add_explosion(int(x), int(y), int(pool_r))
    # heat damage to tanks in the pool, scaled by the depth-selected coefficient
    for t in state.tanks:
        if not t.alive:
            continue
        d = math.hypot(t.x - x, t.y - y)        # base coord (see damage._tank_center)
        if d < pool_r:
            damage.apply_tank_damage(state, t, round(coeff * (1 - d / pool_r)))


def _dirt_settle_sfx(state):
    """Dirt gravity-drop tone (FUN_3667_06d1.c:39,52 -> 0007 30 Hz per drop, 20 Hz
    settle).  Fired by the dirt-moving detonators, the deliberate settle events
    (the binary's settle routine is what voices it)."""
    sfx.play("dirt_settle", enabled=state.cfg.is_on("SOUND"))


def _det_dirt_sphere(state, proj, x, y):
    state.terrain.deposit_circle(x, y, eff_radius(state, proj.weapon))
    state.terrain.settle(state.cfg, state.rng, x - 60, x + 60)
    _dirt_settle_sfx(state)


def _det_dirt_slump(state, proj, x, y):
    """Liquid Dirt (record 28): deposit dirt, then slump/settle to fill holes.

    Handler is FUN_37d2_004a (FACT, catalog 12 s.10 / summary table line 432;
    body decompiled at FUN_37d2_004a.c).  It is a slump-until-stable particle
    solver: it stamps the dirt particles, then loops up to 0x32 = 50 passes
    (FUN_37d2_004a.c:40 `while (local_a < 0x32 && !bVar2)`) in which each
    particle falls one cell when the cell below is solid (`> 0x69`, :46-51) or
    slides one cell sideways into a hole (:52-79); the loop ends early when a
    full pass moves nothing (`bVar2` stays set).  "Oozes, fills holes, smooths
    terrain."

    REFUTES the audit's claim that Liquid Dirt shares napalm's handler: napalm
    is FUN_36e6_01a0 in code segment 0x36e6 (heat/flow, body un-decompiled);
    Liquid Dirt is FUN_37d2_004a in segment 0x37d2 (dirt slump, body PRESENT).
    Different segment, different offset, different mechanic (deposit-and-settle
    vs burn).  Liquid Dirt is NOT routed through _det_napalm.

    The port keeps deposit_circle + settle (the right family).  The exact
    slump cadence is APPROXIMATED: the binary runs up to 50 stability-bounded
    passes over individual particles; the port uses the bulk terrain.settle
    with a fixed pass count (RECONSTRUCTED iteration count, left under the
    Dirt-geometry DO-NOT-TOUCH boundary)."""
    state.terrain.deposit_circle(x, y, eff_radius(state, proj.weapon))
    for _ in range(3):
        state.terrain.settle(state.cfg, state.rng, x - 80, x + 80)
    _dirt_settle_sfx(state)


def _det_dirt_wedge(state, proj, x, y):
    """Dirt Charge: expels a wedge of dirt upward (reconstructed)."""
    r = int(eff_radius(state, proj.weapon))
    ha = math.radians(35)
    for dy in range(0, r + 1):
        spread = int(dy * math.tan(ha)) + 2
        yy = y - dy
        for dx in range(-spread, spread + 1):
            if not state.terrain.is_solid(x + dx, yy):
                state.terrain.write(x + dx, yy, C.DIRT_SHADE_LO + 4)
    _dirt_settle_sfx(state)


def _det_dirt_settle(state, proj, x, y):
    """Earth Disrupter: force all suspended dirt to settle (FUN_3667_06d1)."""
    state.terrain.settle(state.cfg, state.rng, 0, state.terrain.w)
    _dirt_settle_sfx(state)


def _det_riot_sphere(state, proj, x, y):
    """Riot Bomb: removes a dirt sphere, no tank damage."""
    state.terrain.carve_circle(x, y, eff_radius(state, proj.weapon))
    state.add_explosion(x, y, int(eff_radius(state, proj.weapon)), dirt_only=True)


RIOT_WEDGE_HALF = {                 # half-angle (deg), byte-exact 5f38:60fc/60fe
    "Riot Charge": 45,              # RECOVERED_FP.md T1 (FUN_3f76_000d)
    "Riot Blast": 60,
}


def _det_riot_wedge(state, proj, x, y):
    """Riot Charge/Blast: clear a TURRET-CENTERED wedge of dirt, no tank damage.
    Byte-exact (RECOVERED_FP.md T1, FUN_3f76_000d): half-angle 45deg (Charge) /
    60deg (Blast) from 5f38:60fc/60fe, centered on the firing tank's turret aim;
    radial extent = eff_radius (the weapon's blast 36/60 x EXPLOSION_SCALE, the
    5f38:60f8/60fa values).  The old version carved a fixed 35deg wedge straight
    up, ignoring the turret."""
    half = RIOT_WEDGE_HALF.get(proj.weapon.name, 45)
    aim = getattr(proj.owner, "angle", 90)
    state.terrain.carve_wedge(x, y, eff_radius(state, proj.weapon), half, aim)


def _det_tracer(state, proj, x, y):
    pass                                            # no destructive capability


def _det_plasma(state, proj, x, y):
    """Plasma Blast: a 360deg turret-independent blast (charge-and-fire energy).

    CORRECTED (RECOVERED_BATTERY.md): the real Plasma is record 31, handler
    FUN_3770_0009.  The 30/45 radii in RECOVERED_FP.md T2 belong to Riot Bomb /
    Heavy Riot Bomb (records 17/18) - a wrong-weapon mixup; do NOT stamp them on
    Plasma.  Plasma's radius interpolates between BSS endpoints 5f38:1242/12aa
    (both uninitialised on disk, no static value in the corpus) by tier, and it
    consumes its OWN ammo, NOT batteries (the prior port battery curve was
    fabricated and was removed).  No byte-exact radius is recoverable, so
    weapons.py keeps blast=40 (a flagged placeholder inside the manual's 10..75
    envelope); we render a radial blast via eff_radius (blast x EXPLOSION_SCALE).
    Turret direction is ignored.

    Animation (FUN_3f76_03bd.c:16-23): the real Plasma sweeps a 360deg ring that
    GROWS from radius 1 to R, then SHRINKS (erases) back -- not the generic grow
    fireball.  damage.explode carves + damages + queues that generic fireball; we
    suppress its fireball (carve=False, explicit carve_circle) and overlay the
    recovered grow->shrink ring via state.add_plasma_ring, so the visible plasma
    matches the binary's expanding/contracting ring."""
    # Plasma siren (FUN_3f76_03bd.c:18,22 -> 0007 1000..9000..1000 Hz sweep).
    # Plasma fires synchronously from game.fire (not via detonate()), so latch
    # the current weapon here too and play the plasma voice in place of the
    # generic "explosion" rumble.
    state.current_weapon = proj.weapon
    sfx.play("plasma", enabled=state.cfg.is_on("SOUND"))
    r = eff_radius(state, proj.weapon)
    # damage + crater without the generic GROW fireball (the ring replaces it)
    damage.explode(state, x, y, r, carve=False)
    state.terrain.carve_circle(int(x), int(y), int(r))
    state.add_plasma_ring(x, y, r)


def _det_dud(state, proj, x, y):
    pass                                            # diggers/sandhogs handle their own


# ---------------------------------------------------------------------------
# Binary-only items (catalog 01 section B): present in the EXE master item
# block, ABSENT from SCORCH.DOC.  No stats, no prose, no decompiled handler
# (the name->handler binding is linker-fixed data, catalog 12 s.14).  Behaviors
# below are RECONSTRUCTED from the name + EXE block position and FLAGGED.
# ---------------------------------------------------------------------------
def _det_popcorn(state, proj, x, y):
    """Popcorn Bomb [RECONSTRUCTED]: a small cluster of popping sub-explosions.

    Name + position (immediately before Baby Missile in the EXE block) read as a
    cheap cluster bomblet -- "popcorn" = many small pops.  Modeled as a funky-
    style scatter chain but smaller and WITHOUT the toxic-flame budget: a fixed
    handful of bomblets scattered in the blast box, each a baby-missile blast.
    Undocumented in the manual."""
    r = eff_radius(state, proj.weapon)
    pops = proj.weapon.params.get("pops", 8)
    bomblet_r = max(4, r * 0.35)
    damage.explode(state, x, y, bomblet_r)                  # the kernel pop
    for _ in range(pops):
        ox = state.rng.pick(int(2 * r) + 1) - int(r)
        oy = state.rng.pick(int(r) + 1)                     # scatter mostly upward
        damage.explode(state, int(x + ox), int(y - oy), bomblet_r)


def _det_dirt_tower(state, proj, x, y):
    """Dirt Tower [RECONSTRUCTED]: raise a tall vertical pillar of dirt.

    No weapon routine builds a vertical dirt column in the .c set (catalog 10
    s.10, 12 s.13: BLOCKED).  Name read literally: deposit a narrow, tall dirt
    column up from the impact -- the dirt analogue that buries a tank in a
    tower rather than a sphere.  Width ~ blast/4, height ~ blast*2.
    Undocumented in the manual."""
    r = int(eff_radius(state, proj.weapon))
    half_w = max(2, r // 4)
    height = max(r, r * 2)
    top = max(0, y - height)
    for xx in range(x - half_w, x + half_w + 1):
        for yy in range(top, y + 1):
            if not state.terrain.is_solid(xx, yy):
                state.terrain.write(xx, yy, C.DIRT_SHADE_LO + 8)
    state.terrain.settle(state.cfg, state.rng, x - half_w - 4, x + half_w + 4)
    _dirt_settle_sfx(state)


def _det_plasma_laser(state, proj, x, y):
    """Plasma Laser detonation fallback [RECONSTRUCTED].

    Flight is handled synchronously by fire_plasma_laser (a laser-style beam);
    this radial form is only reached if it is ever dispatched as a ballistic
    detonation.  Treated as a plasma burst at the impact."""
    _det_plasma(state, proj, x, y)


_DETONATORS = {
    "explosive": _det_explosive,
    "funky": _det_funky,
    "napalm": _det_napalm,
    "dirt_sphere": _det_dirt_sphere,
    "dirt_slump": _det_dirt_slump,
    "dirt_wedge": _det_dirt_wedge,
    "dirt_settle": _det_dirt_settle,
    "riot_sphere": _det_riot_sphere,
    "riot_wedge": _det_riot_wedge,
    "tracer": _det_tracer,
    "plasma": _det_plasma,
    "roller": _det_explosive,     # roller detonates as an explosive at its valley
    "leapfrog": _det_explosive,
    "mirv": _det_explosive,       # each warhead is an explosive
    "digger": _det_dud,
    "sandhog": _det_dud,
    # binary-only, reconstructed (catalog 01 section B)
    "popcorn": _det_popcorn,
    "dirt_tower": _det_dirt_tower,
    "plasma_laser": _det_plasma_laser,
}


# ---------------------------------------------------------------------------
# Special flight behaviors (driven per-step by the game projectile loop).
# Each returns True if the projectile is still live, False if resolved.
# ---------------------------------------------------------------------------
def on_apogee(state, proj):
    """MIRV / Death's Head apogee split (FUN_35d5_041b).

    Byte-confirmed table at 5f38:529e {20,35,5,9,50,20}: MIRV (120e=0) ->
    count=5, fan-step=50, child blast=20; Death's Head (120e=1) -> count=9,
    fan-step=20, child blast=35.  The spawner loops i in [0, count); the
    per-child X-velocity offset is the INTEGER `fan * (i - (count+1)//2)`, and a
    child is spawned only when that offset != 0 (FUN_35d5_041b:33).  So the
    center (zero-offset) warhead is skipped -- count=5 spawns 4 children, count=9
    spawns 8 -- and the fan is asymmetric (more children to one side).  No
    randomness (contrast Funky Bomb).  Children inherit the parent's apogee
    position and Y-velocity; only X-velocity is fanned."""
    if proj.weapon.behavior != "mirv" or proj.split_done:
        return
    # Cluster-split tick (FUN_35d5_041b.c:29 -> 0007 one blip; freq arg BLOCKED,
    # the port "mirv" voice is a flagged placeholder, sound.py:439).
    sfx.play("mirv", enabled=state.cfg.is_on("SOUND"))
    proj.split_done = True
    proj.active = False
    n = proj.weapon.warheads
    fan = proj.weapon.fan
    center = (n + 1) // 2                                 # (count+1)/2, integer
    for i in range(n):
        offset = fan * (i - center)
        if offset == 0:                                  # zero-offset child skipped
            continue
        child = Projectile(proj.owner, _single_warhead(proj.weapon),
                           proj.px, proj.py, proj.vx + offset, proj.vy)
        child.warheads_left = 1
        child.split_done = True
        state.projectiles.append(child)


def _single_warhead(weapon):
    """A split MIRV child explodes as a plain explosive of the child blast
    (the child carries the spawn-table blast radius already on weapon.blast)."""
    from copy import copy
    w = copy(weapon)
    w.behavior = "explosive"
    w.warheads = 1
    return w


def start_roller(state, proj, x, y):
    """Roller hits ground -> roll downhill until a valley/tank, then detonate."""
    proj.state["rolling"] = True
    proj.vx = proj.vy = 0.0
    # initial roll direction: downhill (toward the lower neighbor surface)
    left = state.terrain.column_top(x - 3)
    right = state.terrain.column_top(x + 3)
    proj.state["dir"] = 1 if right > left else -1
    proj.px, proj.py = float(x), float(state.terrain.column_top(x) - 1)


def step_roller(state, proj):
    t = state.terrain
    d = proj.state["dir"]
    nx = int(proj.px) + d
    if nx <= 1 or nx >= t.w - 1:
        return _resolve_roller(state, proj)
    surf = t.column_top(nx)
    here = t.column_top(int(proj.px))
    # tank in the way?
    for tk in state.tanks:
        if tk.alive and abs(tk.x - nx) <= tk.half_width:
            return _resolve_roller(state, proj)
    if surf > here + 6:                 # steep drop ahead -> keep rolling (falls)
        proj.px = float(nx)
        proj.py = float(surf - 1)
    elif surf < here - 1:               # uphill ahead -> this is a valley
        return _resolve_roller(state, proj)
    else:
        proj.px = float(nx)
        proj.py = float(surf - 1)
    proj.sx, proj.sy = int(proj.px), int(proj.py)
    return True


def _resolve_roller(state, proj):
    detonate(state, proj, int(proj.px), int(proj.py))
    proj.active = False
    return False


def start_digger(state, proj, x, y):
    proj.state["tunneling"] = True
    proj.state["depth"] = 0
    proj.state["max_depth"] = abs(proj.weapon.blast)   # tier depth (10/20/35)
    # Bore half-width.  RECONSTRUCTED: the real bore geometry lives in the
    # un-decompiled 0x99c stepper (BLOCKED -- see _stamp_digger_trail), so the
    # width is not byte-sourced.  The prior FIXED 7px channel (half=3) removed too
    # little dirt (user-reported); scale the width with the tier's effective radius
    # (abs(blast), the digger's only byte-known size) so Baby < Digger < Heavy and
    # the tunnel is tier-appropriate instead of a uniform thin slot.
    r = abs(proj.weapon.blast)
    proj.state["bore_half"] = max(5, r // 2)           # Baby 5 / Digger 10 / Heavy 17
    proj.px, proj.py = float(x), float(y)
    proj.vx = proj.vy = 0.0


def _stamp_digger_trail(state, x, y, half):
    """Carve the bore span and stamp a glowing trail band the digger cycles.

    The real digger path is the dispatch at FUN_2a4a_1349.c:200-219 (which arms
    the data-bound stepper at code offset 0x99c, set into the projectile's +0x4c)
    plus the span-clear support FUN_262c_0078.c (string s_Teleport_Shield; clears
    the bored column via FUN_262c_0104).  The bore depth = abs(blast) = 10/20/35
    is byte-correct.

    CITATION FIX + the 0xAF band is now RECONSTRUCTED, not sourced.  The prior
    code cited FUN_352c_00c9.c:103-128 for the 0xAF..0xB8 glow.  That function
    is a WINNER/fanfare render routine: 0 callers (_callgraph.tsv), it takes a
    TANK-RECORD pointer, programs a full DAC palette (FUN_352c_00c9.c:21-33),
    sprays a 200-frame rising-siren particle column (:119-136) and reaps pixels
    > 0xa9 (:143-152).  It is the ONLY corpus site that writes `iVar2 + 0xaf`
    (:107,111) or arms the (*ef00/ef04)(0xaf,10) cycle (:118,128) -- so the
    0xAF..0xB8 trail band CANNOT be confirmed from the real digger path.  The
    actual 0x99c stepper body is BLOCKED (un-decompiled; manifest has no
    FUN_..._099c), and neither FUN_2a4a_1349 nor FUN_262c_0078 writes a glow
    band.  The 0xAF glow + 200-frame cycle below is therefore a RECONSTRUCTED
    trail effect (a plausible match to the fanfare's palette idiom), NOT a
    byte-sourced digger property.  We clear the bore to sky, edge the channel
    walls with the reconstructed 0xAF glow, then arm the trail cycle."""
    t = state.terrain
    lo = _pal.DIGGER_BAND_LO
    span = _pal.DIGGER_BAND_HI - lo                # 0xAF..0xB8 -> 9 offsets max
    for dx in range(-half, half + 1):
        t.write(x + dx, y, C.COL_SKY)              # bore the channel to sky
    # edge glow: stamp the trail band on the rim cells just outside the bore and
    # one row below, where the binary's >0x69 test catches wall/debris pixels.
    for k, dx in enumerate(range(half, half + 3)):
        gi = min(_pal.DIGGER_BAND_HI, lo + k)
        if t.is_solid(x + dx, y):
            t.write(x + dx, y, gi)
        if t.is_solid(x - dx, y):
            t.write(x - dx, y, gi)
    for k, dx in enumerate(range(0, min(half + 1, span + 1))):
        gi = min(_pal.DIGGER_BAND_HI, lo + k)
        if t.is_solid(x + dx, y + 1):
            t.write(x + dx, y + 1, gi)
        if t.is_solid(x - dx, y + 1):
            t.write(x - dx, y + 1, gi)
    if hasattr(state, "start_digger_cycle"):
        state.start_digger_cycle()


def step_digger(state, proj):
    t = state.terrain
    x, y = int(proj.px), int(proj.py)
    # clear a span at this depth + stamp/arm the 0xAF trail glow cycle.  The bore
    # half-width is tier-scaled (start_digger; was a fixed 3 that removed too little).
    _stamp_digger_trail(state, x, y, proj.state.get("bore_half", 3))
    proj.state["depth"] += 1
    proj.py += 1
    proj.sx, proj.sy = int(proj.px), int(proj.py)
    if proj.state["depth"] >= proj.state["max_depth"] or proj.py >= t.h - 2:
        proj.active = False                     # fizzles, no damage
        return False
    return True


def start_sandhog(state, proj, x, y):
    proj.state["tunneling"] = True
    proj.state["depth"] = 0
    proj.state["start_y"] = y
    proj.state["warheads"] = proj.weapon.warheads
    # Homing target = the FIRST alive enemy in ARRAY (tank-index) order, not the
    # nearest.  FUN_2e50_0001.c:14-28 walks iVar3 = 0.. upward over the tank
    # array and `break`s on the first record that is (a) not the firing tank's
    # own coord (the +0x2a/+0x2c self guard, :22), (b) alive (d580[iVar3*0x65]
    # != 0, :23), and (c) within range (FUN_2fa0_000f(...d576,d578) <
    # DAT_5f38_5186, :24-25).  It does NOT minimise distance.  The range
    # threshold DAT_5f38_5186 is BSS/unrecovered in the corpus, so the port
    # cannot gate on it byte-faithfully; it takes the first alive enemy in
    # index order (RECONSTRUCTED range gate -- the binary additionally requires
    # the in-range test).  No live enemy -> tunnel straight down (target = x).
    target = _first_enemy_in_order(state, proj.owner)
    proj.state["target_x"] = target.x if target else x
    proj.px, proj.py = float(x), float(y)
    proj.vx = proj.vy = 0.0


def step_sandhog(state, proj):
    t = state.terrain
    x, y = int(proj.px), int(proj.py)
    _stamp_digger_trail(state, x, y, 2)         # bore + 0xAF trail glow cycle
    tgt = proj.state["target_x"]
    proj.px += 1 if tgt > x else (-1 if tgt < x else 0)
    proj.py += 1
    proj.state["depth"] += 1
    proj.sx, proj.sy = int(proj.px), int(proj.py)
    # under a tank? fire the under-tank charge (FUN_35d5_0009): linear in
    # remaining depth, dmg = (tunnel_depth - tank_depth)*100/tunnel_depth,
    # through the standard applier (shield gate applies).  No floor.
    for tk in state.tanks:
        if tk.alive and abs(tk.x - int(proj.px)) <= tk.half_width and proj.py >= tk.y:
            depth = max(1, proj.state["depth"])
            tank_depth = max(0, tk.y - proj.state["start_y"])
            if tank_depth < depth:
                # latch the sandhog as the current weapon so a lethal under-tank
                # charge sizes its death blast by the sandhog's radius
                state.current_weapon = proj.weapon
                dmg = round((depth - tank_depth) * C.FALLOFF_NUM / depth)
                damage.apply_tank_damage(state, tk, dmg)
            proj.state["warheads"] -= 1
            if proj.state["warheads"] <= 0:
                proj.active = False
                return False
    if proj.py >= t.h - 2 or proj.state["depth"] > 200:
        proj.active = False
        return False
    return True


LASER_BLEED = 0x28        # FUN_3319_01fe:96 energy bleed per beam pixel (40)


def fire_laser(state, proj):
    """Laser (FUN_3319_0516 -> FUN_271b_0733 -> FUN_3319_01fe).

    Straight Bresenham beam from the muzzle along the turret direction.  Energy
    d506 = battery-field * 10 (FUN_3319_0516:14).  Per pixel: cut dirt to sky
    and bleed energy by 0x28 (FUN_3319_01fe:53,96); on a tank apply damage
    local_6 = d506/5 through the standard applier (so a shield ABSORBS the hit
    but does NOT stop the beam -- it keeps cutting through terrain, shields and
    tanks); write beam colour 0xe6.  The beam stops ONLY when energy < 1
    (FUN_3319_01fe:97), never on a hit.  Range ~= energy/0x28 pixels minus
    per-hit bleed.  Super Mag laserproof shields are the one stop case."""
    # Laser fire tone (FUN_3581_00d4.c:67-72 -> a281 rising chirp 1000->cap).
    # The laser fires synchronously from game.fire (not via detonate()), so
    # latch the current weapon here for any laser kill's death-blast radius.
    state.current_weapon = proj.weapon
    sfx.play("laser", enabled=state.cfg.is_on("SOUND"))
    energy = proj.state.get("energy", 50)
    ang = math.atan2(proj.vy, proj.vx)
    dx, dy = math.cos(ang), -math.sin(ang)
    x, y = proj.px, proj.py
    pts = []
    hit = set()
    while energy >= 1 and 0 <= x < state.terrain.w and 0 <= y < state.terrain.h:
        ix, iy = int(x), int(y)
        pts.append((ix, iy))
        if state.terrain.is_dirt(ix, iy):
            state.terrain.write(ix, iy, C.COL_SKY)         # cut dirt
        for tk in state.tanks:
            if tk.alive and tk not in hit and abs(tk.x - ix) <= tk.half_width \
                    and abs((tk.y - 4) - iy) <= 6:
                if tk.shield_laserproof and tk.shield_hp > 0:
                    energy = 0                             # Super Mag stops the beam
                    break
                damage.apply_tank_damage(state, tk, max(1, energy // 5))  # d506/5
                hit.add(tk)
        x += dx
        y += dy
        energy -= LASER_BLEED                              # bleed 0x28 per pixel
    proj.trail = pts
    state.add_beam(pts)
    proj.active = False


def fire_plasma_laser(state, proj):
    """Plasma Laser [RECONSTRUCTED]: a battery-powered beam that bursts into a
    plasma sweep at its terminal point.

    Binary-only, undocumented (catalog 01 section B).  Name = Laser + Plasma:
    modeled as the laser beam (cuts dirt + damages everything per pixel, energy
    = field*10) followed by a battery-scaled plasma burst where the beam
    terminates.  Reuses fire_laser for the beam, then a plasma blast at the last
    beam pixel.  FLAGGED reconstructed."""
    fire_laser(state, proj)
    if proj.trail:
        ex, ey = proj.trail[-1]
    else:
        ex, ey = int(proj.px), int(proj.py)
    _det_plasma(state, proj, ex, ey)


def _first_enemy_in_order(state, owner):
    """First alive enemy in tank-array (index) order -- the sandhog homing pick.

    FUN_2e50_0001.c:14-28 iterates the tank array by index and returns the FIRST
    record that is alive (:23) and is not the firing tank (:22); it does not pick
    the nearest.  state.tanks is in tank-record order, so the first qualifying
    element here matches the binary's `break`.  The binary's additional in-range
    gate (`< DAT_5f38_5186`, :24-25) is omitted -- that threshold is unrecovered
    (BSS, not in the corpus); see start_sandhog."""
    for t in state.tanks:
        if t.alive and t is not owner:
            return t
    return None
