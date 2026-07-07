"""Tank death FX -- TWO sibling systems, re-verified from binary bytes 2026-07-07
(scorch-re/notes_death_throe_roulette.md, the full decode; supersedes this file's
earlier "exactly ONE death animation" header, which is REFUTED there):

1. THE KILL ROULETTE -- FUN_271b_0005 (file 0x1dbb5), the per-tank death handler.
   Fired by the dead-tank sweep FUN_2a4a_23f8 (sole caller in the image, far call
   at file 0x232e5) for EVERY tank whose 32-bit health reaches <= 0; the sweep
   re-runs until no new deaths (chain kills).  Per corpse, in order:
     a. status-row recolor + name redraw          (2.1; port: HUD redraws per frame)
     b. KILL AWARD  FUN_4098_0263                 (2.1 offset 006d)
     c. DIE TAUNT   2144:0315                     (2.1 offset 009a)
     d. clear in-play flag (+0x18), erase body, vertical dirt-cut 262c:0078(x,0x10)
        (the dirt-cut's exact semantics are NOT decoded; not ported, flagged)
     e. roll rand(11) -> case 0..10; REROLL while roll==8 and the Suspend-Dirt
        mode flag DAT_5f38_50d8 != 0              (2.2, bytes at file 0x1dca4+)
     f. cases 0-5 first run the 40-tick flash + rising 1000->4000 Hz tone helper
        271b:03b5 on the tank's colour            (2.3)
     g. the case body (2.4):
        | 0  | flash + 100 Hz thud, NO blast
        | 1  | single blast  radius [0x1242] (small)
        | 2  | double blast  [0x1242] then [0x1276] (large)
        | 3  | TRIPLE escalating blast [0x1242],[0x1276],[0x12aa] (cap)
        | 4  | expanding ball FX, rand(6)+5 steps, blue-white DAC swatch
        | 5  | SPIRAL (271b:0543 disassembled 2026-07-07: cos/sin pair
        |    | 1000:1204/13d1 + vector-stroke draw 4dcc:00a1 + particles
        |    | 271b:0733 + tone ladder; NO damage calls.  FUNCTIONS.md:151's
        |    | "Concussion-to-all" label is REFUTED by the bytes.)
        | 6  | sparkle-dissolve + sky-restore callback (25a0:0081: filled
        |    | circle + RNG particle shower per the 2026-06-25 objdump pass)
        | 7  | fireworks show, 6 launches + shimmer (2d4f:0258)
        | 8  | SINK into the ground (352c:00c9: y+=1 loop to a random depth,
        |    | falling 5000->300 Hz tones)
        | 9  | expanding trig rings (4451:016f)
        | 10 | ammo cook-off: armed-weapon predicate 3a16:121f, shield-collapse
        |    | follow-up 4912:091b, then 271b:081b = build the tank's
        |    | stroke-table vertex buffer (49d4:0177) and feed it to the
        |    | ballistic-scatter routine 37d2:0392 at the corpse -- the wreck's
        |    | HULL PIECES scatter.  NO projectile spawn, NO ammo consume
        |    | (disassembled 2026-07-07; the "fire sub-projectile" reading is
        |    | REFUTED -- no case stores into the projectile array).
        | 11 | dead table slot (rand max is 10; never reached)
   The roulette REPLACES the old port model's uniform weapon-radius "grave
   blast": most cases carve nothing at all.

2. THE ASCENSION / SELF-DESTRUCT SEQUENCE -- FUN_3ef5_029a (the retreat path:
   caseD_1e 'r' key -> confirm dialog FUN_3ef5_0031 -> 029a; plus one AI-segment
   caller).  Tones (:54-59), the rising 0x60c3 figure (:60-77), the grave blast
   FUN_4d1e_015a(x, y, DAT_5f38_120e, 1) (:96), live-count decrement (:97), and
   the dead-tank sweep (:98) -- so collateral kills of the ascension blast get
   roulette throes.  The ascending tank itself gets NO award and NO throe.

FRAME-DRIVEN MODEL: the binary BLOCKS inside these routines; the port's analogue
is state.death_queue, a FIFO of staged entries played ONE at a time by
step_queue (called from game._animate_effects each effect tick).  Stage waits
observe the port's emitter lists; a spawned cook-off projectile blocks the queue
until its flight resolves, like the binary's nested execution.  The
FIRING/SETTLE/SYNC/SIM phase machines hold while the queue is non-empty, and
round-end decisions run only after it drains, so every queued blast lands
before a winner is declared.

RNG stream: the roll happens when the corpse is PROCESSED (sweep order), the
binary's order.  Chain kills enqueue behind the current tail.

Provenance comments (FUN_<seg>_<off> / DAT_ refs) cite the notes file's decoded
bytes; geometry of the undecompiled FX segments (2dce/25a0/2d4f/4451) is
RECONSTRUCTED to the decoded entries + FUNCTIONS.md labels and flagged.
"""
from . import constants as C
from . import damage


# --------------------------------------------------------------------------- #
# Tunables and byte-pinned constants.
# --------------------------------------------------------------------------- #

# 271b:03b5 (file 0x1df65): 40 loop iterations of flash + rising tone (FACT).
THROE_FRONT_TICKS = 40
# Case 2/3 inter-blast delay(0x64): the front helper spends one 9af6(5) delay
# unit per tick, so 0x64 units ~= 20 ticks (RECONSTRUCTED time mapping).
THROE_DELAY_TICKS = 20

# The escalation radii DAT_5f38_1242 < _1276 < _12aa ("small / large / cap").
# All three are BSS runtime globals, 00 00 in the static image, initialised
# behind the video-mode descriptor indirection Ghidra dropped (catalog
# 09:59,63,499) -- literal values are UNRECOVERABLE from the bytes.
# RECONSTRUCTED to the port's weapon radius classes (missile 20 / baby nuke 40 /
# nuke 75, weapons catalog), scaled by explosion_scale at use, preserving the
# byte-proven strict ordering.
RADIUS_SMALL = 20               # DAT_5f38_1242 analogue
RADIUS_LARGE = 40               # DAT_5f38_1276 analogue
RADIUS_CAP = 75                 # DAT_5f38_12aa analogue

# Case 10 hull-debris scatter: fragment count/kinematics live in game.add_throe
# ("debris" kind), RECONSTRUCTED (the scatter routine 37d2:0392 is FP-mangled;
# the stroke-buffer source 49d4:0177 is byte-identified).

# Case 8 sink depth: FUN_352c_00c9 sinks to a random depth bounded by the floor
# global [0xef38].  Port draw: random 8..31 px, floor-clamped (RECONSTRUCTED
# range; the loop shape and the falling tones are FACT).
SINK_DEPTH_MIN = 8
SINK_DEPTH_RAND = 24

# Case 4 expanding ball: entry decodes rand(6)+5 expansion steps (FACT) with a
# blue-white DAC swatch 556b:0005(0xfe, 0x1e,0x1e,0x3f); segment 2dce
# UNDECOMPILED, so the ball is a reconstructed expanding disc.  Life per step
# is the port's frame quantum for throes (game.THROE_LIFE handles the total).
BALL_STEP_FRAMES = 6

# --- the ascension sequence's debris climb (unchanged geometry) --- #

# FUN_3ef5_067b/_06d4 stamp a 5(w) x 6(h) byte grid (0x60c3); columns iVar1 in
# [-2,4), rows iVar2 in [0,5).  The fountain marches UP one row per step from the
# tank to the top clip (FUN_3ef5_029a.c:61).
DEBRIS_PUFF_RADIUS = 2          # 5x6 sprite ~ a 2px puff in the port's space
DEBRIS_ROW_STRIDE = 6           # sample the rising column every ~sprite-height rows
DEBRIS_TOP_MARGIN = 7           # :61 stops at DAT_5f38_ef40 - 7 (top clip - 7)

# FUN_4d1e_015a(:96) is called with DAT_5f38_120e = the CURRENT weapon's
# effective radius word.  For a retreat there is no detonating weapon, so the
# fallback radius applies.
DEATH_BLAST_FALLBACK = 18       # px (the port's long-standing fallback crater)

PLAYFIELD_TOP = 2
# ef40 is the top of the PLAYFIELD: the binary's climb never enters the status
# area above it.  The port composites the ~Icon Bar OVER the field instead of
# insetting the field (render draws the bar AFTER the death tiles), so with the
# bar on, the faithful ceiling analogue is the bar's bottom edge -- otherwise the
# figure's cap climbs under the bar and is dimmed to ~25% brightness (reported:
# "the UFO is missing its top pixels").  == render.Renderer.BAR_H; duplicated so
# death.py stays renderer-free.
STATUS_BAR_H = 22


def _blast_radius(state, weapon=None):
    """The ascension grave-crater radius (FUN_3ef5_029a.c:96, DAT_5f38_120e ==
    the current weapon's effective radius; retreat has no weapon -> fallback)."""
    if weapon is not None:
        from . import weapon_behaviors
        r = weapon_behaviors.eff_radius(state, weapon)
        if r and r > 0:
            return int(r)
    return int(DEATH_BLAST_FALLBACK * getattr(state, "explosion_scale", 1.0))


def _scaled(state, r):
    """Escalation radii are mode-derived in the binary; the port scales its
    reconstructed class radii by the same explosion_scale every blast uses."""
    return max(1, int(r * getattr(state, "explosion_scale", 1.0)))


def _debris_fountain(state, tank, scatter=False):
    """Port of FUN_3ef5_029a.c:60-77 -- the RISING ascension tile (see the
    module header; geometry unchanged from the byte decode of 0x60c3)."""
    cfg = getattr(state, "cfg", None)
    icon_bar = bool(cfg is not None and cfg.is_on("ICON_BAR"))
    field_top = STATUS_BAR_H if icon_bar else PLAYFIELD_TOP
    top = max(PLAYFIELD_TOP, field_top) + DEBRIS_TOP_MARGIN       # ef40-7 analogue
    if not hasattr(state, "add_death_fountain"):
        # defensive fallback (a GameState stub without the emitter): stamp once at
        # the tank so a debris puff still appears, never the full-height streak.
        state.add_explosion(max(0, min(state.w - 1, tank.x)), tank.y,
                            DEBRIS_PUFF_RADIUS, dirt_only=True)
        return
    state.add_death_fountain(tank.x, tank.y, top,
                             color=getattr(tank, "color", 15),
                             stride=DEBRIS_ROW_STRIDE,
                             scatter=3 if scatter else 1)


def _ascension_blast(state, tank, radius):
    """FUN_3ef5_029a.c:96 -- the standard explosion FUN_4d1e_015a at the tank
    center with param_4=1 (carve + radial damage + settle)."""
    damage.explode(state, tank.x, tank.y, radius, carve=True)


# --------------------------------------------------------------------------- #
# Queue entries.
# --------------------------------------------------------------------------- #

def death_sequence(state, tank, weapon=None):
    """A tank's health reached <= 0: register it for the KILL ROULETTE.

    The binary's dead-tank sweep (FUN_2a4a_23f8) processes corpses at the next
    settle point; the port's equivalent is enqueueing here (from damage.kill_tank
    -> on_tank_destroyed) and processing in step_queue.  The award, taunt, roll
    and FX all happen at PROCESSING time, the binary's order -- see step_queue.

    `weapon` (the killing weapon) is accepted for call-site compatibility but the
    roulette does not use it: the killing shot's own explosion already happened,
    and the throe REPLACES the old uniform "grave blast".

    Stub fallback (no state.death_queue): run the roll + case body immediately,
    FX only (no award/taunt -- scoring stays with the caller's own model).
    Returns the roll for the immediate path, else None (the roll now happens at
    processing time)."""
    q = getattr(state, "death_queue", None)
    if q is None:
        roll = _roll_throe(state)
        _case_body_immediate(state, tank, roll)
        return roll
    q.append({"kind": "throe", "tank": tank, "stage": "start",
              "roll": None, "tick": 0, "sub": 0})
    return None


def retreat_sequence(state, tank, weapon=None):
    """The 'r'-key retreat / self-destruct path: FUN_3ef5_029a.  Tones + the
    rising 0x60c3 figure + the weapon-radius grave blast, THEN the sweep (the
    blast's collateral kills get roulette throes via the normal kill chain).
    The ascending tank gets NO kill award and NO throe (its in-play flag is
    cleared at 029a:53, before the sweep at :98)."""
    q = getattr(state, "death_queue", None)
    radius = _blast_radius(state, weapon)
    if q is None:
        _debris_fountain(state, tank, scatter=False)
        _ascension_blast(state, tank, radius)
        return
    q.append({"kind": "ascension", "tank": tank, "stage": "climb",
              "radius": radius, "tick": 0, "spawned": False})


def _roll_throe(state):
    """rand(11) -> 0..10, rerolling 8 (sink) while Suspend-Dirt is active
    (FUN_271b_0005 offsets 00f4..010a; DAT_5f38_50d8 == the Suspend-Dirt mode
    flag per catalog 11:387 -- the port's cfg.SUSPEND_DIRT nonzero is its
    configured analogue)."""
    cfg = getattr(state, "cfg", None)
    suspend = bool(cfg is not None and getattr(cfg, "SUSPEND_DIRT", 0))
    roll = state.rng.pick(11)
    while suspend and roll == 8:
        roll = state.rng.pick(11)
    return roll


# --------------------------------------------------------------------------- #
# The queue stepper.
# --------------------------------------------------------------------------- #

def step_queue(state):
    """Advance the staged death FIFO one effect tick; returns [(signal, payload)]
    for the caller's sound/palette side-effects:

      ("award", tank)      kill award + die taunt due (processing time)
      ("front", color)     40-tick flash + rising-tone lead-in starts (cases 0-5)
      ("thud", None)       case 0's 100 Hz thud
      ("blast", radius)    one escalation blast fired (cases 1-3)
      ("sink", None)       case 8 began sinking (falling tones)
      ("cookoff", None)    case 10 fired the corpse's armed weapon
      ("climb", None)      ascension tones + figure rise began

    ONE entry plays at a time (binary: blocking, nested).  A live projectile
    (the cook-off shell, or the killing shot still in flight when a settle-path
    kill enqueued) blocks the queue -- the binary resolves flights inside the
    case body before the sweep continues."""
    signals = []
    q = getattr(state, "death_queue", None)
    if not q:
        return signals
    guard = 0
    while q and guard < 64:
        guard += 1
        if getattr(state, "projectiles", None):
            break                                  # a flight owns the screen first
        e = q[0]
        if e["kind"] == "ascension":
            if not _step_ascension(state, e, signals):
                break
        else:
            if not _step_throe(state, e, signals):
                break
        if q and q[0] is e and e["stage"] == "done":
            q.pop(0)
    return signals


def _step_ascension(state, e, signals):
    """FUN_3ef5_029a: tones + climb (:54-77), then the grave blast (:96).
    Returns True when the entry finished a stage transition this tick (the
    caller may continue), False to wait."""
    if e["stage"] == "climb":
        if not e["spawned"]:
            e["spawned"] = True
            _debris_fountain(state, e["tank"], scatter=False)
            signals.append(("climb", None))
        if getattr(state, "death_fountains", None):
            return False                           # the 0x60c3 figure still rising
        e["stage"] = "blast"
    if e["stage"] == "blast":
        _ascension_blast(state, e["tank"], e["radius"])
        e["stage"] = "done"
    return True


def _step_throe(state, e, signals):
    """FUN_271b_0005 for one corpse: award/taunt, roll, cases.  Returns True to
    continue the queue this tick, False to wait."""
    t = e["tank"]
    if e["stage"] == "start":
        signals.append(("award", t))               # 2.1: award + taunt at processing
        e["roll"] = _roll_throe(state)
        if e["roll"] <= 5:
            e["stage"] = "front"                   # 2.3: cases 0-5 get the lead-in
            e["tick"] = 0
            signals.append(("front", getattr(t, "color", 15)))
            return False
        e["stage"] = "body"
    if e["stage"] == "front":
        e["tick"] += 1
        if e["tick"] < THROE_FRONT_TICKS:
            return False
        e["stage"] = "body"
        e["tick"] = 0
    if e["stage"] == "body":
        return _case_body_staged(state, e, signals)
    return True


def _case_body_staged(state, e, signals):
    """Dispatch e['roll'] (0..10; 11 is the dead table slot).  Sub-staged where
    the binary delays or animates.  Returns True when the entry reached 'done'
    (or a same-tick continuation is fine), False to wait a tick."""
    t = e["tank"]
    roll = e["roll"]
    if roll == 0:
        # flash + thud, NO blast (case 0, file 0x1dcce)
        signals.append(("thud", None))
        e["stage"] = "done"
        return True
    if roll in (1, 2, 3):
        # escalating standard blasts, small -> large -> cap, delay between
        # (cases 1/2/3, files 0x1dcf5/0x1dd0a/0x1dd37)
        ladder = [RADIUS_SMALL, RADIUS_LARGE, RADIUS_CAP][: roll]
        if e["tick"] > 0:                          # in a between-blast delay
            e["tick"] -= 1
            return False
        r = _scaled(state, ladder[e["sub"]])
        damage.explode(state, t.x, t.y, r, carve=True)
        signals.append(("blast", r))
        e["sub"] += 1
        if e["sub"] >= len(ladder):
            e["stage"] = "done"
            return True
        e["tick"] = THROE_DELAY_TICKS              # delay(0x64) analogue
        return False
    if roll == 4:
        # expanding blue-white ball, rand(6)+5 steps (case 4; 2dce UNDECOMPILED,
        # visual-only reconstruction -- no crater, no damage)
        if not e.get("spawned"):
            e["spawned"] = True
            steps = state.rng.pick(6) + 5
            state.add_throe("ball", t.x, t.y, getattr(t, "color", 15),
                            life=steps * BALL_STEP_FRAMES)
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    if roll == 5:
        # SPIRAL (271b:0543, disassembled: cos/sin + stroke draws + particles +
        # tones, zero damage calls).  Visual only.
        if not e.get("spawned"):
            e["spawned"] = True
            state.add_throe("spiral", t.x, t.y, getattr(t, "color", 15))
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    if roll == 6:
        # sparkle-dissolve + sky restore (25a0:0081: RNG particle shower; the
        # port's per-frame recomposite IS the sky restore).  Visual only.
        if not e.get("spawned"):
            e["spawned"] = True
            state.add_throe("sparkle", t.x, t.y, getattr(t, "color", 15))
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    if roll == 7:
        # fireworks show, 6 launches + shimmer (2d4f:0258; label per
        # FUNCTIONS.md).  Visual-only reconstruction.
        if not e.get("spawned"):
            e["spawned"] = True
            state.add_throe("fireworks", t.x, t.y, getattr(t, "color", 15))
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    if roll == 8:
        # SINK into the ground (352c:00c9): y += 1 per step to a random depth,
        # falling tones.  The binary redraws the tank sprite each step; the port
        # draws the sink collapse throe at the descending position (RECONSTRUCTED
        # visual -- the port does not draw dead tank sprites).
        if not e.get("spawned"):
            e["spawned"] = True
            e["tick"] = SINK_DEPTH_MIN + state.rng.pick(SINK_DEPTH_RAND)
            state.add_throe("sink", t.x, t.y, getattr(t, "color", 15))
            signals.append(("sink", None))
            return False
        if e["tick"] > 0:
            e["tick"] -= 1
            t.y = min(state.h - 1, t.y + 1)        # the corpse descends
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    if roll == 9:
        # expanding trig rings (4451:016f).  The port's ring starburst visual.
        if not e.get("spawned"):
            e["spawned"] = True
            state.add_throe("ring", t.x, t.y, getattr(t, "color", 15))
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    if roll == 10:
        # ammo cook-off (3a16:121f armed-ammo predicate; 271b:081b builds the
        # tank's stroke-table vertex buffer via 49d4:0177 and feeds the
        # ballistic-scatter routine 37d2:0392): the wreck's HULL PIECES scatter.
        # Visual only -- no projectile spawn, no ammo consume (byte-verified;
        # no roulette case stores into the projectile array).
        if not e.get("spawned"):
            e["spawned"] = True
            if hasattr(t, "has_ammo") and t.has_ammo(getattr(t, "selected_weapon", 0)):
                state.add_throe("debris", t.x, t.y, getattr(t, "color", 15))
                signals.append(("cookoff", None))
            else:
                e["stage"] = "done"
                return True
            return False
        if getattr(state, "throe_fx", None):
            return False
        e["stage"] = "done"
        return True
    # roll 11: the dead table slot (rand max is 10) -- and any out-of-range
    # defensive value: nothing.
    e["stage"] = "done"
    return True


def _case_body_immediate(state, tank, roll):
    """Stub fallback (no death_queue): the case FX in one tick, no staging, no
    award/taunt.  Keeps bare test doubles (dump mocks) working."""
    if roll in (1, 2, 3):
        for r in [RADIUS_SMALL, RADIUS_LARGE, RADIUS_CAP][: roll]:
            damage.explode(state, tank.x, tank.y, _scaled(state, r), carve=True)
    elif roll == 4:
        state.add_throe("ball", tank.x, tank.y, getattr(tank, "color", 15),
                        life=(state.rng.pick(6) + 5) * BALL_STEP_FRAMES)
    elif roll == 5:
        state.add_throe("spiral", tank.x, tank.y, getattr(tank, "color", 15))
    elif roll == 6:
        state.add_throe("sparkle", tank.x, tank.y, getattr(tank, "color", 15))
    elif roll == 7:
        state.add_throe("fireworks", tank.x, tank.y, getattr(tank, "color", 15))
    elif roll == 8:
        state.add_throe("sink", tank.x, tank.y, getattr(tank, "color", 15))
    elif roll == 9:
        state.add_throe("ring", tank.x, tank.y, getattr(tank, "color", 15))
    elif roll == 10:
        if hasattr(tank, "has_ammo") and tank.has_ammo(getattr(tank, "selected_weapon", 0)):
            state.add_throe("debris", tank.x, tank.y, getattr(tank, "color", 15))
    # 0 (thud) and 11: no FX here.
