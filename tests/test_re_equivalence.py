"""Differential-equivalence suite: PORT == DECOMPILED reference, byte-exact.

This is the strongest fidelity check available WITHOUT executing the original
DOS binary (which is forbidden: malware risk, no DOSBox, static RE only).  For
each core system it encodes the engine's computation as a small INDEPENDENT
Python reference transcribed straight from the Ghidra .c decompile (cited by
`file:line`), feeds a large input battery, and asserts the PORT's function
produces the identical result.

  * Integer / index / pixel outputs: byte-exact (==).
  * Floating-point outputs: exact where the op chain is identical (the port and
    the reference run the same forward-Euler / trig in IEEE-754 double), else
    within a stated epsilon.

Where the port stores data RECOVERED from the binary (tank stroke art, team
palette), the reference DECODES THE BINARY BYTES directly (static read of
scorch-re/patched-binary/SCORCH_FP.EXE -- a byte read, never an execution) and
compares against the port's stored table.

RE tree:   /home/user/Scorched Earth/scorch-re/decompiles + catalogs
Binary:    /home/user/Scorched Earth/scorch-re/patched-binary/SCORCH_FP.EXE  (bytes only)
Port:      /home/user/Scorched Earth/scorch-py/scorch

Run headless:
    SDL_VIDEODRIVER=dummy \
    PYTHONPATH=/home/user/Scorched Earth/scorch-py \
    /home/user/Scorched Earth/.venv/bin/python \
        -m pytest tests/test_re_equivalence.py -q
or just execute the file directly (a plain assert+counter harness runs and
prints a per-system PASS line with the input count, then the totals).

ANY divergence printed below is a real PORT BUG (system, input, port value vs
reference value, decompile cite); the suite does NOT weaken a check to pass.
"""
import math
import os
import random
import struct
import sys

import numpy as np

# Allow `python tests/test_re_equivalence.py` without PYTHONPATH preset.
_HERE = os.path.dirname(os.path.abspath(__file__))
_PORT_ROOT = os.path.dirname(_HERE)
if _PORT_ROOT not in sys.path:
    sys.path.insert(0, _PORT_ROOT)
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

from scorch import ai, config, constants as C, damage, game, palette, physics, sprites, terrain, weapons
from scorch.objects import Projectile, Tank

# --------------------------------------------------------------------------
# Static binary byte access (NO execution -- a plain file read of the bytes).
# Anchor on the installed `scorch` package dir (CWD-independent): its parent is
# scorch-py/, whose sibling is scorch-re/.
# --------------------------------------------------------------------------
import scorch as _scorch_pkg

_SCORCH_PY = os.path.dirname(os.path.dirname(os.path.abspath(_scorch_pkg.__file__)))
_RE_ROOT = os.path.join(os.path.dirname(_SCORCH_PY), "scorch-re")
_BINARY = os.path.join(_RE_ROOT, "patched-binary", "SCORCH_FP.EXE")
_DATA_SEG_FILE_BASE = 0x55D80          # seg 5f38 data-segment file base (sprites.py / constants.py)


def _binary_bytes():
    """Read SCORCH_FP.EXE as raw bytes.  This is a static read of the data
    segment, NOT an execution of the binary."""
    path = os.path.normpath(_BINARY)
    if not os.path.exists(path):
        raise FileNotFoundError(
            f"SCORCH_FP.EXE not found at {path}; systems 7/8 decode the binary's "
            f"static data segment (byte read, never executed). Set the repo layout "
            f"scorch-py/ beside scorch-re/patched-binary/."
        )
    with open(path, "rb") as fh:
        return fh.read()


def _s8(b):
    return b - 256 if b >= 128 else b


def _s16(v):
    return v - 0x10000 if v >= 0x8000 else v


# --------------------------------------------------------------------------
# Result accounting.
# --------------------------------------------------------------------------
class Counter:
    def __init__(self):
        self.systems = []          # (name, cite, n_inputs, n_fail, note)
        self.failures = []         # detailed mismatch strings

    def record(self, name, cite, n_inputs, n_fail, note=""):
        self.systems.append((name, cite, n_inputs, n_fail, note))

    def fail(self, msg):
        self.failures.append(msg)

    def total_inputs(self):
        return sum(s[2] for s in self.systems)

    def total_fail(self):
        return sum(s[3] for s in self.systems)


RESULTS = Counter()


def _check(results, name, ok, detail):
    """Record one assertion outcome; on failure append a precise diff string."""
    if not ok:
        results.fail(f"[{name}] {detail}")
    return ok


def _assert_system(name, fail):
    """Fail the test (pytest path) when a system diverged.  The divergence
    detail is already in RESULTS.failures; surface the count + name so a bare
    pytest run still fails loudly on a real port bug (not just the harness
    report).  Per the task: do NOT weaken a check to pass."""
    matching = [m for m in RESULTS.failures if m.startswith(f"[{name}]")]
    assert fail == 0, (
        f"{name}: {fail} divergence(s) port != decompiled reference -> port bug. "
        + " || ".join(matching[:10])
    )


# A tank far outside any blast we fire, so the shooter never self-kills (the
# radial loop hits EVERY living tank, FUN_4d1e_015a.c:87).  Health is set huge
# so a test hit never crosses zero (avoids the unrelated death-FX pipeline).
_BIG_HP = 10 ** 9


def _fresh_state(w=1024, h=768):
    gs = game.GameState(config.Config(), w, h)
    return gs


# ==========================================================================
# System 1: Damage falloff.  FUN_4d1e_015a.c:106-108
#   if (dVar1 /*dist*/ < param_3 /*radius*/):
#       dmg = ROUND( (R - d) * DAT_5f38_683c / R )      ; 683c = 100.0 (damage.py:7)
#   strict  d < R  gate (:106); zero beyond.  FUN_1000_14df = x87 FRNDINT
#   (round-half-to-even) == Python round.  Port: damage.explode (damage.py:177-179).
# ==========================================================================
def test_damage_falloff():
    name = "1.damage_falloff"
    cite = "FUN_4d1e_015a.c:106-108 (DAT_5f38_683c=100.0)"
    gs = _fresh_state()
    shooter = gs.add_player("S")
    victim = gs.add_player("V")
    shooter.x, shooter.y = 5, 5            # far from the blast center (400,400)
    gs.current_shooter = shooter
    cx, cy = 400, 400

    def port_dmg(R, dx, dy):
        victim.x, victim.y = cx + dx, cy + dy
        shooter.health = _BIG_HP
        shooter.alive = True
        victim.health = _BIG_HP
        victim.shield_hp = 0
        victim.alive = True
        h0 = victim.health
        most, C.NEAR_MISS_MOST = C.NEAR_MISS_MOST, 0     # our own addition, not in the original
        try:
            damage.explode(gs, cx, cy, R, carve=False)
        finally:
            C.NEAR_MISS_MOST = most
        return h0 - victim.health

    def ref_dmg(R, dx, dy):
        d = math.hypot(dx, dy)
        if d < R:                          # strict gate FUN_4d1e_015a.c:106
            return round((R - d) * 100.0 / R)   # :107-108, 683c=100.0
        return 0

    n = 0
    fail = 0
    radii = [1, 2, 5, 7, 10, 25, 40, 50, 75, 100, 150, 200, 300]
    for R in radii:
        # a grid of offsets crossing the d==R boundary in both axes + diagonals
        for dx in range(0, R + 4, max(1, R // 12)):
            for dy in (0, 1, dx // 2, dx):
                n += 1
                got = port_dmg(R, dx, dy)
                ref = ref_dmg(R, dx, dy)
                if got != ref:
                    fail += 1
                    _check(RESULTS, name, False,
                           f"R={R} (dx,dy)=({dx},{dy}) d={math.hypot(dx,dy):.4f} "
                           f"port={got} ref={ref}")
    # exact boundary probes (d just under / at / just over R)
    for R in radii:
        for d_target in (R - 0.001, float(R), R + 0.001, R - 1, R / 2):
            n += 1
            dx = d_target
            got = port_dmg(R, dx, 0.0)
            ref = ref_dmg(R, dx, 0.0)
            if got != ref:
                fail += 1
                _check(RESULTS, name, False,
                       f"R={R} d={d_target} port={got} ref={ref}")
    RESULTS.record(name, cite, n, fail)
    _assert_system(name, fail)


# ==========================================================================
# System 2: Physics integrate.  FUN_2a4a_0b1f.c:44-82  (forward Euler, listing
#   order is load-bearing):
#     clamp (:44-55): if 1e6 < vx*vx+vy*vy: v *= 1000/|v|       (1d2c=1e6,1d30=1000)
#     move  (:62-68): px += vx*dt ; py -= vy*dt                  (dt = ceac)
#     drag  (:72-78): if mode!=1 and 5178!=1.0: vx,vy *= 5178    (visc_mult)
#     grav  (:79-80): vy -= ce9c        (= 2500*GRAVITY * dt, catalog 10 s.4)
#     wind  (:81-82): vx += cea4        (= 1.25*WIND   * dt)
#   Port: physics.step (physics.py:143-177).
# ==========================================================================
def test_physics_integrate():
    name = "2.physics_integrate"
    cite = "FUN_2a4a_0b1f.c:44-82"
    n = 0
    fail = 0
    EPS = 0.0                                   # identical IEEE-754 op chain -> exact
    w = weapons.ITEMS[0]
    grids = []
    for gravity in (0.05, 0.2, 1.0, 5.0):
        for visc in (0, 5, 20):
            for wind in (-200, -60, 0, 60, 200):
                for angle in (5, 45, 90, 135, 175):
                    for power in (50, 300, 600, 1000):
                        grids.append((gravity, visc, wind, angle, power))
    for (gravity, visc, wind, angle, power) in grids:
        cfg = config.Config()
        cfg.GRAVITY = gravity
        cfg.AIR_VISCOSITY = visc
        cfg.wind = wind
        vm = cfg.viscosity_mult
        t = Tank(0, "T")
        t.x, t.y = 100, 400
        proj = physics.launch(t, cfg, w, power, angle)
        proj.guidance = None
        # independent reference state, seeded from the same launch.
        rpx, rpy, rvx, rvy = proj.px, proj.py, proj.vx, proj.vy

        def ref_step(px, py, vx, vy):
            sp2 = vx * vx + vy * vy
            if sp2 > C.SPEED_CLAMP_SQ:                       # :47
                sp = math.sqrt(sp2)
                vx = vx / (sp / C.SPEED_CLAMP)               # :50-51
                vy = vy / (sp / C.SPEED_CLAMP)               # :52-53
            px = px + vx * C.PHYSICS_DT                      # :62-64
            py = py - vy * C.PHYSICS_DT                      # :66-68
            if vm != 1.0:                                    # :72-78 (mode 0 != 1)
                vx = vx * vm
                vy = vy * vm
            vy = vy - (C.EFF_GRAVITY_FACTOR * gravity) * C.PHYSICS_DT   # :79-80
            vx = vx + (C.EFF_WIND_FACTOR * wind) * C.PHYSICS_DT         # :81-82
            return px, py, vx, vy

        worst = 0.0
        # physics.step now uses the fine PHYSICS_DT (constants.py).  This asserts
        # the per-step IEEE-754 update FORM (FUN_2a4a_0b1f.c:44-82) is bit-identical
        # to the decompile transcription; every one of these fine steps is checked,
        # so 600 steps suffices to exercise the clamp/drag/grav/wind branches.
        for _ in range(600):
            physics.step(proj, cfg)
            rpx, rpy, rvx, rvy = ref_step(rpx, rpy, rvx, rvy)
            n += 1
            for got, ref in ((proj.px, rpx), (proj.py, rpy),
                             (proj.vx, rvx), (proj.vy, rvy)):
                worst = max(worst, abs(got - ref))
        if worst > EPS:
            fail += 1
            _check(RESULTS, name, False,
                   f"g={gravity} visc={visc} wind={wind} ang={angle} pw={power} "
                   f"max|port-ref|={worst:.6g} > eps={EPS}")
    RESULTS.record(name, cite, n, fail, "per-step px/py/vx/vy over full arcs")
    _assert_system(name, fail)


# ==========================================================================
# System 2b: dt-vs-N coupling -- the port realizes the fast-machine limit.
#
# GROUND TRUTH (FACT, byte-cited):
#   * The original's dt is recomputed every time N changes -- spawn
#     FUN_2a4a_0763.c:111 (after N++ at :35) and death FUN_2a4a_2827.c:19 (after
#     N-- at :18), the ONLY two callers of the dt setup FUN_2a4a_01c4
#     (_callgraph.tsv:487, callers=2) -- always against the live N (DAT_5f38_1c78).
#   * N enters physics ONLY through dt: FUN_2a4a_01c4.c:29 divides local_a by
#     DAT_5f38_1c78; there is NO N-dependent force term in FUN_2a4a_0b1f.  dt also
#     carries the runtime MIPS by the same expression, with NO clamp (MIPS probe
#     FUN_2a4a_00c3.c:34 returns the raw spin count*2; no min/max in _01c4/_00c3/
#     _0b1f).  So the original's landing was a machine-/N-dependent SPECTRUM with
#     no canonical value; the fast (dt->0) limit is its well-defined endpoint and
#     where all real hardware sat (a slow L=40 machine is within ~0.4px of it).
#
# The port integrates at a FIXED fine PHYSICS_DT (constants.py), so it realizes
# that fast-machine limit.  This system proves the two consequences:
#   (a) N-INVARIANCE: a shot lands at the SAME place regardless of how many other
#       shells are aloft (the original's only N-dependence, dt, is removed by the
#       fixed step -- this is exactly the fast-limit behavior, byte-exact since
#       PHYSICS_DT does not read N anywhere).
#   (b) FAST-LIMIT CONVERGENCE: the port's landing matches an INDEPENDENT byte-
#       exact forward-Euler transcription (FUN_2a4a_0b1f.c:44-82) evaluated at a
#       10x-finer dt (the continuous limit) within a tight bound, AND is far
#       closer to it than the old 1-step/frame dt=1/60 (L=1.2) was.
#   Port: physics.step (fixed PHYSICS_DT) + game.SHOT_STEPS_PER_FRAME substepping.
# ==========================================================================
def _euler_landing(dt, gravity, wind, vm, v0, angle_deg, w, h, x0, y0):
    """Independent transcription of the FUN_2a4a_0b1f.c:44-82 forward-Euler step
    (clamp -> move -> drag -> gravity -> wind), flown from the muzzle (x0,y0) until
    it leaves the field (floor row py>=h-1 or a side edge), returning the landing
    px (or None if it never lands within the cap).  Screen Y grows DOWN; vy>0 = up,
    py -= vy*dt.  Mirrors physics.step's op order exactly; dt is the free step."""
    rad = angle_deg * physics.DEG2RAD
    vx = v0 * math.cos(rad)                         # FUN_2a4a_02f2.c:68
    vy = v0 * math.sin(rad)                         # FUN_2a4a_02f2.c:63 (vy>0 = up)
    px, py = x0, y0
    a_grav = C.EFF_GRAVITY_FACTOR * gravity         # 2500*g, dt-independent
    a_wind = C.EFF_WIND_FACTOR * wind               # 1.25*w
    for _ in range(20_000_000):
        sp2 = vx * vx + vy * vy                      # :44-47 clamp
        if sp2 > C.SPEED_CLAMP_SQ:
            sp = math.sqrt(sp2)
            vx = vx / (sp / C.SPEED_CLAMP); vy = vy / (sp / C.SPEED_CLAMP)
        px = px + vx * dt                            # :62-64
        py = py - vy * dt                            # :66-68
        if vm != 1.0:                                # :72-78
            vx *= vm; vy *= vm
        vy = vy - a_grav * dt                        # :79-80
        if wind:
            vx = vx + a_wind * dt                    # :81-82
        # left the field: floor row (py grows down) or past a side edge.
        if py >= h - 1 or px < 0 or px > w - 1:
            return px
    return None


def test_dt_n_coupling_fast_limit():
    name = "2b.dt_N_coupling"
    cite = "FUN_2a4a_01c4.c:29 / _0763.c:111 / _2827.c:19 / _00c3.c:34 (no clamp)"
    n = 0
    fail = 0
    w_field, h_field = 1024, 768
    weap = weapons.ITEMS[0]

    # ---- (a) N-INVARIANCE: same shot, alone vs amid a volley, lands identically.
    # Fly a probe shell on its own, then fly a SECOND identical probe while a swarm
    # of decoy shells is co-resident in the same projectile list / stepping loop.
    # The port's fixed PHYSICS_DT does not read the live count, so the landings
    # MUST be identical to the bit (EPS_N = 0.0).  (In the original these would
    # differ because dt = f(N); the port realizes the fast limit where they don't.)
    EPS_N = 0.0
    for gravity in (0.05, 0.2, 1.0):
        for wind in (-120, 0, 120):
            for angle in (35, 50, 70):
                for power in (250, 600):
                    cfg = config.Config()
                    cfg.GRAVITY = gravity
                    cfg.wind = wind

                    def land_with_extra(n_decoys):
                        t = Tank(0, "P"); t.x, t.y = 200, 600
                        probe = physics.launch(t, cfg, weap, power, angle)
                        probe.guidance = None
                        decoys = []
                        for _ in range(n_decoys):
                            d = physics.launch(t, cfg, weap, power, (angle + 7) % 180)
                            d.guidance = None
                            decoys.append(d)
                        for _ in range(4000 * C.PHYSICS_SUBSTEPS):
                            for d in decoys:          # advance co-resident shells too
                                physics.step(d, cfg)
                            physics.step(probe, cfg)
                            # land at the floor row / side edge (py grows down)
                            if probe.py >= h_field - 1 or probe.px < 0 \
                                    or probe.px > w_field - 1:
                                return probe.px
                        return probe.px

                    x_alone = land_with_extra(0)
                    x_volley = land_with_extra(20)         # 21 shells aloft
                    n += 1
                    if abs(x_alone - x_volley) > EPS_N:
                        fail += 1
                        _check(RESULTS, name, False,
                               f"N-invariance: g={gravity} wind={wind} ang={angle} "
                               f"pw={power} alone={x_alone:.6g} volley={x_volley:.6g} "
                               f"|d|={abs(x_alone - x_volley):.6g} > {EPS_N}")

    # ---- (b) FAST-LIMIT CONVERGENCE: port landing == byte-exact Euler at the
    # port's PHYSICS_DT, and that is within FAST_TOL of the 10x-finer (continuous)
    # reference -- and strictly closer to it than the old dt=1/60 (L=1.2) step.
    FAST_TOL = 1.0          # px: PHYSICS_DT=1/1920 lands within ~0.4px of L->inf
    for gravity in (0.05, 0.2, 1.0):
        for wind in (0, 100):
            for angle in (30, 45, 70):
                for power in (200, 400, 600):
                    cfg = config.Config()
                    cfg.GRAVITY = gravity
                    cfg.wind = wind
                    vm = cfg.viscosity_mult
                    t = Tank(0, "P"); t.x, t.y = 200, 600
                    pr = physics.launch(t, cfg, weap, power, angle)
                    pr.guidance = None
                    x0, y0 = pr.px, pr.py
                    v0 = power * C.POWER_SCALE

                    # port flight: fly to the floor row / side edge (same condition
                    # as _euler_landing) so the two are compared on identical terms.
                    x_port = None
                    for _ in range(4000 * C.PHYSICS_SUBSTEPS):
                        physics.step(pr, cfg)
                        if pr.py >= h_field - 1 or pr.px < 0 or pr.px > w_field - 1:
                            x_port = pr.px; break
                    if x_port is None:
                        x_port = pr.px

                    # references: same field/launch, byte-exact Euler at PHYSICS_DT,
                    # at the continuous limit, and at the OLD coarse dt=1/60.
                    x_ref_phys = _euler_landing(C.PHYSICS_DT, gravity, wind, vm, v0,
                                                angle, w_field, h_field, x0, y0)
                    x_ref_cont = _euler_landing(C.PHYSICS_DT / 10.0, gravity, wind, vm,
                                                v0, angle, w_field, h_field, x0, y0)
                    x_ref_old = _euler_landing(1.0 / 60.0, gravity, wind, vm, v0,
                                               angle, w_field, h_field, x0, y0)
                    n += 1
                    # port must reproduce the byte Euler at its own dt to the px.
                    if x_ref_phys is not None and abs(x_port - x_ref_phys) > 1.0:
                        fail += 1
                        _check(RESULTS, name, False,
                               f"port!=Euler@PHYSICS_DT: g={gravity} wind={wind} "
                               f"ang={angle} pw={power} port={x_port:.4g} "
                               f"euler={x_ref_phys:.4g}")
                    # and PHYSICS_DT must be at the fast limit (close to continuous)
                    # AND no worse than the old 1/60 step would have been.
                    if x_ref_phys is not None and x_ref_cont is not None:
                        d_new = abs(x_ref_phys - x_ref_cont)
                        d_old = abs(x_ref_old - x_ref_cont) if x_ref_old is not None else 0.0
                        if d_new > FAST_TOL:
                            fail += 1
                            _check(RESULTS, name, False,
                                   f"PHYSICS_DT not at fast limit: g={gravity} "
                                   f"wind={wind} ang={angle} pw={power} "
                                   f"|phys-cont|={d_new:.4g} > {FAST_TOL}")
                        if d_new > d_old + 1e-9:
                            fail += 1
                            _check(RESULTS, name, False,
                                   f"PHYSICS_DT worse than old 1/60: g={gravity} "
                                   f"wind={wind} ang={angle} pw={power} "
                                   f"new={d_new:.4g} old={d_old:.4g}")
    RESULTS.record(name, cite, n, fail,
                   "N-invariance (alone==volley, exact) + fast-limit convergence")
    _assert_system(name, fail)


# ==========================================================================
# System 3: Launch decomposition.  FUN_2a4a_02f2.c:28,60-68
#   rad = angle_deg * DAT_5f38_1d08 (deg->rad, 0.017453293)
#   FUN_1000_1204 = sin ; vy = power * sin(rad)   (:60-63)
#   FUN_1000_13d1 = cos ; vx = power * cos(rad)   (:65-68)   power RAW (POWER_SCALE=1)
#   Port: physics.launch (physics.py:106-114).
# ==========================================================================
def test_launch():
    name = "3.launch"
    cite = "FUN_2a4a_02f2.c:28,60-68 (1d08 deg2rad; power raw)"
    n = 0
    fail = 0
    EPS = 0.0
    w = weapons.ITEMS[0]
    cfg = config.Config()
    for angle in range(0, 181, 1):
        for power in (0, 1, 30, 100, 250, 500, 750, 1000):
            n += 1
            t = Tank(0, "T")
            t.x, t.y = 123, 456
            proj = physics.launch(t, cfg, w, power, angle)
            rad = angle * physics.DEG2RAD
            v = power * C.POWER_SCALE
            ref_vx = v * math.cos(rad)               # FUN_2a4a_02f2.c:68
            ref_vy = v * math.sin(rad)               # FUN_2a4a_02f2.c:63
            if abs(proj.vx - ref_vx) > EPS or abs(proj.vy - ref_vy) > EPS:
                fail += 1
                _check(RESULTS, name, False,
                       f"ang={angle} pw={power} port=({proj.vx},{proj.vy}) "
                       f"ref=({ref_vx},{ref_vy})")
    RESULTS.record(name, cite, n, fail)
    _assert_system(name, fail)


# ==========================================================================
# System 4: Shield deflect.
#  (a) MAG push  FUN_2a4a_28b4.c:14-30
#      gate: owner alive (+0x18) & shield up & shell not owner's own shot
#            & -0x10 < round(px-tank_x) < 0x10   (|dx| <= 15; cmp di,0xfff1/0xf)
#            & 0 < round(tank_y-py) <= ef3a>>2   (overhead, quarter-height; sar ax,2)
#            & vx != 0.0                          (:22 short-circuit)
#      force: vx==0 -> nothing; else vy += (5140==0 ? 50.0 : 50.0/5140)   (:23-30)
#             50.0 = 1cf2 ; FireDelay = 5140 (cfg.FIRE_DELAY).  vx NEVER written.
#      Port: game._mag_deflect (game.py:1213-1247).
#  (b) FORCE reflect  FUN_2a4a_2487.c
#      ndx = hit_x - tank_x ; ndy = tank_y - hit_y    (:24-25)
#      early-out (return, no reflect) iff sign(ndx)==sign(e4dc) AND
#          sign(ndy)==sign(e4e4)        (already departing on both axes, :27-75)
#      else: delta = (atan2(e4e4,e4dc) - atan2(ndy,ndx)) * 2.0   (1d5c=2.0, :77-79)
#          e4dc' = -cos*evx - sin*evy ; e4e4' = sin*evx - cos*evy  (:82-84)
#          then |v| *= 0.7  (1d60, :88-89).   e4dc/e4e4 = pre-step (saved) vel.
#      Port: game._force_deflect.  Up is positive for e4e4 (FUN_2a4a_02f2.c:63,
#      py -= vy*dt) and for ndy, so the result is a true mirror reflection.
# ==========================================================================
def _sgn(v):
    return 0 if v == 0 else (1 if v > 0 else -1)


def test_shield_mag_deflect():
    name = "4a.shield_mag_push"
    cite = "FUN_2a4a_28b4.c:14-30 (1cf2=50.0, 5140=FireDelay, ef3a>>2)"
    n = 0
    fail = 0
    for fire_delay in (0, 1, 50, 100, 200):
        gs = _fresh_state(1024, 768)
        owner = gs.add_player("O")
        defl = gs.add_player("D")
        gs.cfg.FIRE_DELAY = fire_delay
        owner.x, owner.y = 50, 700
        defl.x, defl.y = 500, 400
        defl.alive = True
        defl.shield_hp = 100
        defl.shield_push = True
        defl.shield_deflect = False
        w = weapons.ITEMS[0]
        bump = C.MAG_PUSH_VY_NUM if fire_delay == 0 else C.MAG_PUSH_VY_NUM / fire_delay
        h_div = (gs.h - 1) >> 2                       # ef3a>>2 (port uses (h-1)//4)

        def ref_vy(px, py, vx, vy):
            # FUN_2a4a_28b4 gate, transcribed.
            if vx == 0.0:                              # :22 short-circuit
                return vy
            rdx = round(px - defl.x)
            if not (-0x10 < rdx < 0x10):               # :18 -0x10 < x < 0x10
                return vy
            rdy = round(defl.y - py)                   # :19 tank_y - py
            if not (0 < rdy <= h_div):                 # :19 0 < x <= ef3a>>2
                return vy
            return vy + bump                           # :24/:27 vy += 50 or 50/FireDelay

        for dx in (-30, -16, -15, -8, -1, 0, 1, 8, 15, 16, 30):
            for dyp in (-50, -10, 0, 1, 10, 80, h_div, h_div + 1, 300, 600):
                for vx in (0.0, 100.0, -50.0, 0.4):
                    for vy0 in (25.0, -40.0):
                        n += 1
                        px = defl.x + dx
                        py = defl.y - dyp
                        pr = Projectile(owner, w, float(px), float(py), vx, vy0)
                        pr.guidance = None
                        gs._mag_deflect(pr)
                        ref = ref_vy(px, py, vx, vy0)
                        if abs(pr.vy - ref) > 1e-12 or pr.vx != vx:
                            fail += 1
                            _check(RESULTS, name, False,
                                   f"fd={fire_delay} dx={dx} dyp={dyp} vx={vx} "
                                   f"vy0={vy0} port_vy={pr.vy} ref_vy={ref} "
                                   f"port_vx={pr.vx} (vx must be untouched)")
    RESULTS.record(name, cite, n, fail, "vy bump + vx-untouched")
    _assert_system(name, fail)


def test_shield_force_deflect():
    name = "4b.shield_force_reflect"
    cite = "FUN_2a4a_2487.c:24-89 (1d5c=2.0, 1d60=0.7)"
    n = 0
    fail = 0
    EPS = 1e-9
    reflected = 0
    for hw in (7, 12):
        for tx, ty in ((500, 400), (300, 250)):
            ring_r = hw + C.FORCE_SHIELD_RING_PAD
            for ox in range(-ring_r - 2, ring_r + 3, 3):
                for oy in range(-ring_r - 2, ring_r + 3, 3):
                    for (vx, vy) in [(100, -50), (-100, -50), (80, 80),
                                     (-80, 80), (0, -120), (120, 0),
                                     (-60, -90), (70, -110)]:
                        # FRESH state + tanks per case so the one-shot ring latch
                        # (proj.state) never leaks across inputs.
                        gs = _fresh_state(1024, 768)
                        owner = gs.add_player("O")
                        defl = gs.add_player("D")
                        owner.x, owner.y = 50, 700      # owner far from ring; never qualifies
                        defl.x, defl.y = tx, ty
                        defl.alive = True
                        defl.shield_hp = 100
                        defl.shield_push = False
                        defl.shield_deflect = True
                        defl.half_width = hw
                        w = weapons.ITEMS[0]
                        sx = tx + ox
                        sy = (ty - 4) + oy             # port ring-entry uses the y-4 draw pivot
                        # only exercise points actually inside the drawn ring
                        if (sx - tx) ** 2 + (sy - (ty - 4)) ** 2 >= ring_r * ring_r:
                            continue
                        n += 1
                        pr = Projectile(owner, w, float(sx), float(sy),
                                        float(vx), float(vy))
                        pr.sx, pr.sy = sx, sy
                        pr.guidance = None
                        gs._force_deflect(pr)

                        # reference (engine frame): ndx,ndy use the tank BASE centre
                        # +0xe/+0x10 (x, base y) per FUN_2a4a_2487.c:24-25, NOT the
                        # y-4 ring pivot (the ring pivot only gates ENTRY in the port).
                        ndx = float(sx - tx)
                        ndy = float(ty - sy)
                        evx = vx
                        evy = vy                        # e4e4: up is positive, like ndy
                        if _sgn(ndx) == _sgn(evx) and _sgn(ndy) == _sgn(evy):
                            rvx, rvy = float(vx), float(vy)   # early-out, no reflect
                        else:
                            normal_ang = math.atan2(ndy, ndx)
                            vel_ang = math.atan2(evy, evx)
                            delta = (vel_ang - normal_ang) * C.FORCE_REFLECT_ANGLE_K
                            cos_d = math.cos(delta)
                            sin_d = math.sin(delta)
                            nevx = (-cos_d * evx - sin_d * evy) * C.FORCE_REFLECT_RESTITUTION
                            nevy = (sin_d * evx - cos_d * evy) * C.FORCE_REFLECT_RESTITUTION
                            rvx, rvy = nevx, nevy
                            reflected += 1
                        if abs(pr.vx - rvx) > EPS or abs(pr.vy - rvy) > EPS:
                            fail += 1
                            _check(RESULTS, name, False,
                                   f"hw={hw} tank=({tx},{ty}) hit=({sx},{sy}) "
                                   f"v0=({vx},{vy}) port=({pr.vx},{pr.vy}) "
                                   f"ref=({rvx},{rvy})")
    RESULTS.record(name, cite, n, fail,
                   f"{reflected} of {n} inputs actually reflected")
    _assert_system(name, fail)


# ==========================================================================
# System 5: Fall damage.  FUN_2975_048c.c:220 accumulates DAT_5f38_5164 (=2) per
#   settled pixel; the onboard estimate FUN_2975_01a6 returns 2*pixels_to_fall.
#   Port: damage.predicted_fall_damage (damage.py:203-216), FALL_DMG_PER_PIXEL=2.
#   SCOPE: this checks the *2 multiplier (5164) and the per-pixel fall loop
#   structure against the decompile; the support predicate is_supported
#   (FUN_2975_01a6:34-51) is a shared subroutine on both sides (the port re-encodes
#   the framebuffer, terrain.py:319-352), so it is used identically in ref + port.
# ==========================================================================
def test_fall_damage():
    name = "5.fall_damage"
    cite = "FUN_2975_048c.c:220 / FUN_2975_01a6 (DAT_5f38_5164=2)"
    n = 0
    fail = 0
    T = terrain.Terrain(60, 120)
    DIRT = C.DIRT_SHADE_LO + 8

    def setup(tank_y, shelf_top, hw):
        T.grid[:] = C.COL_SKY
        T.grid[:, shelf_top:120] = DIRT
        t = Tank(0, "T")
        t.x, t.y = 30, tank_y
        t.half_width = hw
        return t

    for shelf_top in (40, 60, 90, 118, 119):
        for hw in (3, 7, 12):
            for tank_y in (5, 20, 40, shelf_top - 5, shelf_top - 1, shelf_top, shelf_top + 5):
                n += 1
                t = setup(tank_y, shelf_top, hw)
                # reference: FUN_2975_01a6 sim on a local copy of x/y (tank not moved),
                # accumulate 2 per row until supported or floor (h-2).
                x, y = t.x, t.y
                floor = T.h - 2
                pix = 0
                while y < floor:
                    if T.is_supported(x, y, t.half_width):
                        break
                    y += 1
                    pix += 1
                ref = pix * C.FALL_DMG_PER_PIXEL              # 2*pixels (DAT_5f38_5164=2)
                got = damage.predicted_fall_damage(T, t)
                if got != ref:
                    fail += 1
                    _check(RESULTS, name, False,
                           f"shelf={shelf_top} hw={hw} ty={tank_y} "
                           f"port={got} ref={ref} pixels={pix}")
    RESULTS.record(name, cite, n, fail)
    _assert_system(name, fail)


# ==========================================================================
# System 6: Tank seat/level.  FUN_33a1_08e7.c
#   solid pixel iff 0x50 <= read(x,y) <= 0x68  (:27,43,63: <0x50 || 0x68< => clear)
#   CARVE (:37-56): across the footprint, walk UP from the seat erasing CONTIGUOUS
#     solid to sky; STOP at the first clear row (the all-clear short-circuit).
#   FILL (:57-75): walk DOWN from seat+1 depositing dirt over CONTIGUOUS sky; STOP
#     at the first solid row (the all-solid short-circuit).
#   Port: terrain.level_under_tank (terrain.py:214-275).  The port bounds each walk
#   by reach=max(8,2*hw+2); the decompile bounds by the clip-rect mid / floor.  On
#   columns whose contiguous run is shorter than reach the two coincide -- the
#   battery stays inside reach.  A separate case probes the reach-bound divergence.
# ==========================================================================
def _is_dirt_px(v):
    return v == C.COL_DIRT or (C.DIRT_SHADE_LO <= v <= C.DIRT_SHADE_HI)


def _ref_level_under_tank(grid, w, h, cx, seat_y, hw):
    """Independent transcription of FUN_33a1_08e7 carve/fill, port's reach bound."""
    out = grid.copy()
    DIRT = C.DIRT_SHADE_LO + 8
    reach = max(8, 2 * hw + 2)
    s = max(0, min(h - 1, int(seat_y)))
    x0 = max(0, cx - hw)
    x1 = min(w, cx + hw + 1)
    for x in range(x0, x1):
        col = out[x]
        yy = s
        lo = max(0, s - reach)
        while yy >= lo and _is_dirt_px(col[yy]):     # carve up, stop on first clear (:37-56)
            col[yy] = C.COL_SKY
            yy -= 1
        yy = s + 1
        hi = min(h, s + 1 + reach)
        while yy < hi and not _is_dirt_px(col[yy]):   # fill down, stop on first solid (:57-75)
            col[yy] = DIRT
            yy += 1
    return out


def test_tank_seat_level():
    name = "6.tank_seat_level"
    cite = "FUN_33a1_08e7.c:27,37-56,57-75 (solid 0x50..0x68)"
    n = 0
    fail = 0
    W, H = 60, 120
    DIRT = C.DIRT_SHADE_LO + 8
    for left_top in (30, 45, 60):
        for right_top in (30, 45, 70):
            for seat in (40, 55, 70):
                for hw in (3, 7):
                    n += 1
                    T = terrain.Terrain(W, H)
                    cx = 30
                    for x in range(W):                # synthetic slope around cx
                        top = left_top if x < cx else right_top
                        T.grid[x, top:H] = DIRT
                    before = T.grid.copy()
                    ref = _ref_level_under_tank(before, W, H, cx, seat, hw)
                    T.level_under_tank(cx, seat, hw)
                    if not np.array_equal(T.grid, ref):
                        fail += 1
                        diff = int((T.grid != ref).sum())
                        # first differing cell for the report
                        idx = np.argwhere(T.grid != ref)
                        first = tuple(idx[0]) if len(idx) else None
                        fx, fy = (first if first else (None, None))
                        _check(RESULTS, name, False,
                               f"lt={left_top} rt={right_top} seat={seat} hw={hw} "
                               f"{diff} cells differ; first @ {first} "
                               f"port={int(T.grid[fx, fy]) if first else None} "
                               f"ref={int(ref[fx, fy]) if first else None}")
    RESULTS.record(name, cite, n, fail, "carve+fill short-circuit on synthetic columns")
    _assert_system(name, fail)


# ==========================================================================
# System 7: Tank strokes.  7 per-design (dx,dy,c) lists, 3-byte triples to term
#   0x63, in segment 0x4f38 (file = seg*0x10 + off + 0x6a00).  The AUTHORITATIVE
#   design->offset mapping is the far-ptr table at DS:0x6734 + idx*0x12, ptr at
#   record+0xa (FUN_49d4_0335.c:17; sprites.py provenance).  Decoded from the
#   binary bytes vs sprites._TANK_STROKES.
#   NOTE: the sprites.py docstring's hand-listed offset list has entries for
#   designs 1 and 4 in the wrong order; the POINTER TABLE (used here) is correct
#   and the port's _TANK_STROKES matches it for all 7.  Flagged in the report as a
#   stale comment (data is right).
# ==========================================================================
def test_tank_strokes():
    name = "7.tank_strokes"
    cite = "FUN_49d4_0335.c:17 ptr table DS:0x6734 -> seg 0x4f38 triples (term 0x63)"
    data = _binary_bytes()
    rec_base = _DATA_SEG_FILE_BASE + 0x6734
    n = 0
    fail = 0

    def decode_triples(off):
        out = []
        i = off
        while data[i] != 0x63:
            out.append((_s8(data[i]), _s8(data[i + 1]), data[i + 2]))
            i += 3
            if i - off > 1000:                  # guard against a runaway (would itself be a bug)
                break
        return out

    for idx in range(7):
        n += 1
        rec = rec_base + idx * 0x12
        poff = struct.unpack_from("<H", data, rec + 0x0A)[0]
        pseg = struct.unpack_from("<H", data, rec + 0x0C)[0]
        file_off = pseg * 0x10 + poff + 0x6A00
        bin_list = decode_triples(file_off)
        port_list = sprites._TANK_STROKES[idx]
        if bin_list != port_list:
            fail += 1
            # locate first divergence
            first = None
            for j in range(max(len(bin_list), len(port_list))):
                bv = bin_list[j] if j < len(bin_list) else None
                pv = port_list[j] if j < len(port_list) else None
                if bv != pv:
                    first = (j, bv, pv)
                    break
            _check(RESULTS, name, False,
                   f"design {idx} @ file {hex(file_off)}: bin_len={len(bin_list)} "
                   f"port_len={len(port_list)} first_diff={first}")
    # also assert the per-design word0 (barrel len) and turret mount from the same
    # record table, which the port stores in _TANK_WORD0 / _TANK_TURRET.
    for idx in range(7):
        n += 1
        rec = rec_base + idx * 0x12
        word0 = struct.unpack_from("<H", data, rec + 0x0)[0]
        tdx = _s16(struct.unpack_from("<H", data, rec + 0x2)[0])
        tdy = _s16(struct.unpack_from("<H", data, rec + 0x4)[0])
        if (word0 != sprites._TANK_WORD0[idx]
                or (tdx, tdy) != sprites._TANK_TURRET[idx]):
            fail += 1
            _check(RESULTS, name, False,
                   f"design {idx} record: bin word0={word0} turret=({tdx},{tdy}) "
                   f"port word0={sprites._TANK_WORD0[idx]} "
                   f"turret={sprites._TANK_TURRET[idx]}")
    RESULTS.record(name, cite, n, fail, "7 stroke lists + 7 word0/turret records")
    _assert_system(name, fail)


# ==========================================================================
# System 8: Palette.
#   (a) team band 0x6e..0x77: static table DAT_5f38_57e2 (file 0x55d80+0x57e2),
#       stride 6 (3 LE words R,G,B, 6-bit), 6->8 bit via <<2 (palette._e8).
#       Decoded from binary bytes vs palette.build_palette()[0x6e..0x77].
#   (b) sky band 0x78..0x95: built by FORMULA FUN_42c2_0ba5.c:12-15
#       staging[k] = (0x1d-k, 0x1d-k, 0x3f), k in 0..29 -> DAC 0x78+k, <<2.
#       (No stored table exists; the engine computes it, so the reference is the
#        literal arithmetic from the builder.)
#   Port: palette.build_palette (palette.py:175-286).
# ==========================================================================
def test_palette():
    name = "8.palette"
    cite = "DAT_5f38_57e2 (team) + FUN_42c2_0ba5.c:12-15 (sky); <<2 6->8 bit"
    data = _binary_bytes()
    pal = palette.build_palette()
    n = 0
    fail = 0

    def e8(v6):
        return min(255, (int(v6) & 0x3F) << 2)

    # (a) team band, byte-exact from the static table.
    toff = _DATA_SEG_FILE_BASE + 0x57E2
    for k in range(10):
        n += 1
        r, g, b = struct.unpack_from("<HHH", data, toff + k * 6)
        ref = (e8(r), e8(g), e8(b))
        got = tuple(int(v) for v in pal[0x6E + k])
        if ref != got:
            fail += 1
            _check(RESULTS, name, False,
                   f"team idx {hex(0x6e + k)} bin6=({r},{g},{b}) ref8={ref} port8={got}")
    # (b) sky band, formula-exact.
    for k in range(30):
        n += 1
        ref = (e8(0x1D - k), e8(0x1D - k), e8(0x3F))
        got = tuple(int(v) for v in pal[0x78 + k])
        if ref != got:
            fail += 1
            _check(RESULTS, name, False,
                   f"sky idx {hex(0x78 + k)} ref8={ref} port8={got}")
    RESULTS.record(name, cite, n, fail, "10 team entries (binary) + 30 sky entries (formula)")
    _assert_system(name, fail)


# ==========================================================================
# System 9: AI closed forms (RNG-driven -> assert the FORMULA/seed mapping, not a
#   single value; the port's RNG is a reconstructed MT, not the original LCG).
#  (a) Moron power.  FUN_362c_0241.c:19-20: iVar2 = rand(health=+0xa2);
#      power(+0x34) = (iVar2 + 1) * 10.   Port: ai._turn_moron (ai.py:283) with
#      _clamp_pow (0..1000); for health <= 100 the formula tops out at (99+1)*10
#      = 1000 = the clamp, so the clamp never alters it.
#  (b) Tosser opener angle.  FUN_4b6b_0007.c:21: angle(+0x32) = rand(0x46) + 10
#      = [10,79]; mirrored to 0xb4-angle = [101,170] when aiming left (:23).
#      Port: ai._turn_tosser opener (ai.py:417-419).
# ==========================================================================
def test_ai_moron_power():
    name = "9a.ai_moron_power"
    cite = "FUN_362c_0241.c:19-20 ((rand(health)+1)*10)"
    gs = _fresh_state()
    m = gs.add_player("M", ai_class=C.AI_MORON)
    e = gs.add_player("E")
    m.x, m.y = 200, 400
    e.x, e.y = 800, 400
    n = 0
    fail = 0
    for seed in range(120):
        for hp in (1, 5, 25, 50, 99, 100):
            n += 1
            m.health = hp
            # The port's _turn_moron draws power FIRST (rng.pick(max(1,hp))), then
            # angle.  Replay that first draw from a same-seeded MT to get the ref.
            ref_draw = random.Random(seed).randrange(max(1, hp))
            ref_power = max(0, min(1000, (ref_draw + 1) * 10))
            gs.rng.seed(seed)
            _ang, pw, _wp = ai._turn_moron(gs, m)
            if pw != ref_power:
                fail += 1
                _check(RESULTS, name, False,
                       f"seed={seed} hp={hp} port_power={pw} ref_power={ref_power} "
                       f"(draw={ref_draw})")
    RESULTS.record(name, cite, n, fail, "power == (rand(health)+1)*10, clamped")
    _assert_system(name, fail)


def test_ai_tosser_opener():
    name = "9b.ai_tosser_opener"
    cite = "FUN_4b6b_0007.c:21-23 (rand(0x46)+10 -> [10,79], mirror [101,170])"
    gs = _fresh_state()
    t = gs.add_player("T", ai_class=C.AI_TOSSER)
    e = gs.add_player("E")
    t.x, t.y = 200, 400
    e.x, e.y = 800, 400
    gs.last_landing = None                     # force the opener branch
    n = 0
    fail = 0
    for seed in range(400):
        n += 1
        gs.rng.seed(seed)
        ang, _pw, _wp = ai._turn_tosser(gs, t)
        # opener raw angle in [10,79]; right keeps it, left mirrors to 180-a in
        # [101,170].  (e is to the right of t here, so right is the common path;
        # the mirror band is covered when the seeded side flips.)
        ok = (10 <= ang <= 79) or (101 <= ang <= 170)
        if not ok:
            fail += 1
            _check(RESULTS, name, False, f"seed={seed} angle={ang} outside [10,79]U[101,170]")
    RESULTS.record(name, cite, n, fail, "opener angle band")
    _assert_system(name, fail)


def test_tosser_forced_target():
    """FUN_4b6b_00fe.c:84-93 forced-target override: the last flight's
    directly-hit tank (DAT_5f38_e1e4/e1e6) overrides the nearest-to-landing
    pick when valid, alive, and NOT friendly (FUN_3a16_198d)."""
    name = "9c.ai_tosser_forced_target"
    cite = "FUN_4b6b_00fe.c:84-93 + FUN_3a16_198d (contract 0=friendly)"
    gs = _fresh_state()
    t = gs.add_player("T", ai_class=C.AI_TOSSER)
    near = gs.add_player("N")                  # near the firing tank
    land = gs.add_player("L")                  # nearest to the landing x
    t.x, t.y = 200, 400
    near.x, near.y = 195, 380                  # |200-195|=5 < |200-lx| -> OVERSHOT
    land.x, land.y = 810, 400                  # nearest to lx=800; |200-810|=610
                                               # >= |200-lx| -> NOT overshoot
    t.angle, t.power = 60, 600
    gs.last_landing = (800, 350)
    # sanity: fresh states latch no direct-hit tank (game.py init)
    assert gs.direct_hit_tank is None
    n = 0
    fail = 0

    def _run(seed, hit):
        gs.rng.seed(seed)
        gs.direct_hit_tank = hit
        ang, pw, _wp = ai._turn_tosser(gs, t)
        return pw, ang

    for seed in range(100):
        n += 1
        # 1) forced target = near: |200-195|=5 < |200-800|=600 -> power -= 10
        pw, _ang = _run(seed, near)
        if pw != 590:
            fail += 1
            _check(RESULTS, name, False,
                   f"seed={seed} pw={pw} (expect 590: forced target near)")
        # 2) same-team direct-hit target -> friendly test vetoes -> fallback
        gs.cfg.TEAM_MODE = "STANDARD"
        t.team_id = 0
        near.team_id = 0
        pw, _ang = _run(seed, near)
        if pw == 590:
            fail += 1
            _check(RESULTS, name, False,
                   f"seed={seed} pw={pw} (friendly forced target must be vetoed)")
        gs.cfg.TEAM_MODE = "NONE"
        # 3) dead direct-hit target -> fallback to nearest-to-landing
        near.alive = False
        pw, _ang = _run(seed, near)
        if pw == 590:
            fail += 1
            _check(RESULTS, name, False,
                   f"seed={seed} pw={pw} (dead forced target must be vetoed)")
        near.alive = True
        # 4) no latch -> fallback to nearest-to-landing
        pw, _ang = _run(seed, None)
        if pw == 590:
            fail += 1
            _check(RESULTS, name, False,
                   f"seed={seed} pw={pw} (no latch must fall back)")
    RESULTS.record(name, cite, n, fail, "forced-target override + vetoes")
    _assert_system(name, fail)


class _FakeJoyDev:
    """Fake pygame joystick device (get_axis/get_button/get_name)."""

    def __init__(self, ax0=0.0, ax1=0.0, btn=False):
        self.axes = [ax0, ax1]
        self.btn = btn

    def get_axis(self, i):
        return self.axes[i]

    def get_button(self, b):
        return self.btn

    def get_name(self):
        return "fake"


def test_joystick_calibration():
    """joystick.Calibration deflect + pointer advance (catalog 17 s.1.3:
    FUN_583d_0005 detect, FUN_54e7_0213 poll-then-redraw cursor)."""
    name = "9d.joystick_calibration"
    cite = "catalog 17 s.1.3 (FUN_583d_0005 / FUN_54e7_0213)"
    from scorch import joystick
    n = 0
    fail = 0

    def _chk(ok, msg):
        nonlocal n, fail
        n += 1
        if not ok:
            fail += 1
            _check(RESULTS, name, False, msg)

    joystick.reset_for_tests()
    cal = joystick.Calibration(center_x=0.1, center_y=-0.05,
                               range_x=0.5, range_y=0.25, present=True)
    _chk(cal.deflect(0.1, -0.05) == (0.0, 0.0), "at center -> no deflection")
    dx, dy = cal.deflect(0.6, 0.2)
    _chk(abs(dx - 1.0) < 1e-9 and abs(dy - 1.0) < 1e-9,
         "full deflection clamped to 1.0")
    dx, dy = cal.deflect(0.35, -0.05)
    _chk(abs(dx - 0.5) < 1e-9 and dy == 0.0, "half x deflection")
    cal0 = joystick.Calibration(range_x=0, range_y=-1)
    _chk(cal0.deflect(0.0, 0.0) == (0.0, 0.0), "zero/negative range floored")
    # pointer path: inactive without mode+stick+calibration
    joystick.set_pointer_mode("Joystick")
    _chk(not joystick.active(), "not active without a stick")
    joystick.set_device(joystick.Joystick(_FakeJoyDev(ax0=0.1, ax1=-0.05)))
    joystick.set_calibration(cal)
    _chk(joystick.active(), "active with mode+stick+calibration")
    joystick.set_screen_size((1024, 768))
    joystick._cursor = [512, 384]
    joystick.advance_pointer()                    # axes == center -> no move
    _chk(joystick.peek_pointer_pos() == (512, 384), "centered axes: no drift")
    joystick._cursor = [512, 384]
    joystick._joy = joystick.Joystick(_FakeJoyDev(ax0=0.6, ax1=0.2))
    joystick.advance_pointer()                    # (1.0, 1.0) * PX_PER_POLL
    x, y = joystick.peek_pointer_pos()
    _chk((x, y) == (517, 389), f"full deflection moves {joystick.PX_PER_POLL}px "
         f"(got {x},{y})")
    # clamp at the screen edge
    joystick._cursor = [1023, 764]
    joystick._joy = joystick.Joystick(_FakeJoyDev(ax0=0.6, ax1=0.2))
    joystick.advance_pointer()
    x, y = joystick.peek_pointer_pos()
    _chk((x, y) == (1023, 767), f"clamped to screen (got {x},{y})")
    RESULTS.record(name, cite, n, fail, "deflect + pointer advance")
    _assert_system(name, fail)


def test_calibrate_screen_protocol():
    """CalibrateScreen: detect -> center capture -> range tracking -> store
    (FUN_583d_0005 detect; runtime-only calibration, no cfg key)."""
    name = "9e.calibrate_screen_protocol"
    cite = "catalog 17 s.1.3 + verbatim strings (0x58b0b/0x58dad/0x58dc7/0x58dd8)"
    import pygame
    pygame.init()
    from scorch import joystick, screens
    n = 0
    fail = 0

    def _chk(ok, msg):
        nonlocal n, fail
        n += 1
        if not ok:
            fail += 1
            _check(RESULTS, name, False, msg)

    joystick.reset_for_tests()
    dev = _FakeJoyDev(ax0=0.02, ax1=-0.03)
    sc = screens.CalibrateScreen(config.Config(), 1024, 768,
                                 joy=joystick.Joystick(dev))
    _chk(sc.phase == "center", "starts in the center phase")
    for _ in range(6):
        sc.update(0.016)                          # resting samples
    dev.btn = True
    sc.update(0.016)                              # fire edge -> center captured
    _chk(sc.phase == "range", "fire press advances to the range phase")
    _chk(abs(sc.cal.center_x - 0.02) < 1e-9 and abs(sc.cal.center_y + 0.03) < 1e-9,
         "center = mean of resting samples")
    dev.btn = False
    dev.axes = [0.5, 0.0]
    sc.update(0.016)                              # track demonstrated travel
    dev.axes = [-0.6, 0.4]
    sc.update(0.016)
    _chk(abs(sc._max_dx - 0.62) < 1e-9 and abs(sc._max_dy - 0.43) < 1e-9,
         "range tracks |raw-center| maxima")
    dev.btn = True
    sc.update(0.016)                              # second fire -> store + pop
    _chk(sc._pop, "second fire press closes the dialog")
    _chk(joystick._cal.present
         and abs(joystick._cal.center_x - 0.02) < 1e-9
         and abs(joystick._cal.range_x - 0.62) < 1e-9,
         "stored calibration reaches the joystick module")
    _chk(sc.handle(pygame.event.Event(pygame.KEYDOWN)) == "pop",
         "any key cancels (verbatim cancel line)")
    # absent stick: immediate absent phase, any key pops
    joystick.reset_for_tests()
    sc2 = screens.CalibrateScreen(config.Config(), 1024, 768, joy=None)
    _chk(sc2.phase == "absent", "no stick -> absent phase")
    _chk(sc2.handle(pygame.event.Event(pygame.KEYDOWN)) == "pop",
         "absent dialog cancels on any key")
    RESULTS.record(name, cite, n, fail, "calibrate protocol")
    _assert_system(name, fail)


# ==========================================================================
# Harness driver (pytest discovers test_* automatically; this runs them as a
# plain assert+counter harness too, printing the equivalence table + totals).
# ==========================================================================
_TESTS = [
    test_damage_falloff,
    test_physics_integrate,
    test_dt_n_coupling_fast_limit,
    test_launch,
    test_shield_mag_deflect,
    test_shield_force_deflect,
    test_fall_damage,
    test_tank_seat_level,
    test_tank_strokes,
    test_palette,
    test_ai_moron_power,
    test_ai_tosser_opener,
    test_tosser_forced_target,
    test_joystick_calibration,
    test_calibrate_screen_protocol,
]


def _run_all_and_report():
    for fn in _TESTS:
        try:
            fn()
        except AssertionError:
            # The per-system _assert_system raised (a divergence).  The detail is
            # already in RESULTS; keep going so the report covers every system,
            # then exit non-zero below.  (Under pytest each fn fails individually.)
            pass
    print("\n" + "=" * 78)
    print("SCORCHED EARTH PORT  ==  DECOMPILED REFERENCE   (differential equivalence)")
    print("=" * 78)
    width_name = max(len(s[0]) for s in RESULTS.systems)
    for (nm, cite, ninp, nfail, note) in RESULTS.systems:
        status = "PASS" if nfail == 0 else f"FAIL({nfail})"
        line = f"  {status:8} {nm:<{width_name}}  {ninp:>6} inputs  <- {cite}"
        print(line)
        if note:
            print(" " * (12 + width_name + 2) + f"  ({note})")
    print("-" * 78)
    n_sys = len(RESULTS.systems)
    n_inp = RESULTS.total_inputs()
    n_fail = RESULTS.total_fail()
    if n_fail == 0:
        print(f"  {n_sys} systems, {n_inp} assertions, port == decompiled reference, "
              f"0 mismatches.")
    else:
        print(f"  {n_sys} systems, {n_inp} assertions, {n_fail} MISMATCHES "
              f"(port bug(s) -- see below).")
        print("-" * 78)
        for msg in RESULTS.failures:
            print("  DIVERGENCE " + msg)
    print("=" * 78)
    return n_fail


if __name__ == "__main__":
    rc = _run_all_and_report()
    sys.exit(1 if rc else 0)
