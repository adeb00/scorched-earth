"""GameState: the round loop, turn loop, and fire/physics/settle pipeline.

Mirrors FLOW.md sections 3-7:
  round loop  FUN_33a1_05ee : terrain gen -> tank placement -> turn loop by
              PLAY_MODE -> survival award -> e342++ -> rankings + shop
  turn loop   FUN_33a1_06eb : advance firing order e4f6 (skip dead +0x18),
              AI (caseD_1e) vs human (FUN_21b5_0003) -> fire   (SEQUENTIAL)
  sync loop   FUN_4249_000f : every alive player picks power/angle/weapon, THEN
              all shots fire at once; the volley flies together; survivors
              re-aim each volley (catalog 04 s.6.1, 13 s.1.4)   (SYNCHRONOUS)
  sim loop    FUN_4855_000e : all players aim+fire in real time; a player may
              not re-fire until their own shell explodes, may re-aim mid-flight;
              control panel / mouse / i-t-r keys disabled; chutes auto-deploy
              unless an Auto-Defense System is owned                (SIMULTANEOUS)
  fire/impact FUN_2a4a_02f2 : "while in_motion > 0 step()" -> detonation ->
              per-weapon handler -> damage/terrain -> dirt settle / tank fall
  win test    FUN_33a1_0ff5 : NONE/VICIOUS last tank; teams last team

Frame-driven so the pygame loop renders each physics step.  start_round()
dispatches by cfg.play_mode (the catalog 13 s.1.2 site): SEQUENTIAL keeps the
firing-order turn loop; SYNCHRONOUS runs the collect-then-volley loop;
SIMULTANEOUS runs the real-time loop.  self.projectiles is a list, so a volley
(SYNCHRONOUS) or many independent shells (SIMULTANEOUS) coexist in flight and
_step_flight advances them all per frame.

BLOCKED (catalog 10 s.4/s.7 #2, same MIPS-adaptive dt that POWER_SCALE folds):
the SIMULTANEOUS AI re-fire cadence is not statically pinned by the binary; the
"may not re-fire until your own shell explodes" gate IS pinned (task spec /
FUN_4855_000e behavior), but the extra inter-shot delay an AI waits after its
shell clears is a runtime quantity.  SIM_AI_RECOCK_DELAY is RECONSTRUCTED.
"""
import math
import os

import numpy as np

from . import constants as C
from . import physics, weapon_behaviors as wb, damage, ai, guidance, scoring
from .terrain import Terrain
from .economy import Economy
from .objects import Tank
from . import weapons
from .palette import tank_color_index, LiveLUT
from . import palette as _pal
from .rng import rng as global_rng
from . import hazard, death, napalm, talk
from .sound import sfx

# phases
PLACE = "place"
TURN_START = "turn_start"
AIM = "aim"
FIRING = "firing"
SETTLE = "settle"
ROUND_END = "round_end"
SHOP = "shop"
GAME_OVER = "game_over"
# Synchronous (FUN_4249_000f): collect every alive player's locked aim, then fire
# the whole volley at once and fly it together; settle once; survivors re-aim.
SYNC_AIM = "sync_aim"          # collecting locked (angle,power,weapon) per player
SYNC_VOLLEY = "sync_volley"    # the volley is in flight (reuses _step_flight)
# Simultaneous (FUN_4855_000e): one real-time phase; every alive tank acts on its
# own clock, shells coexist, a tank re-fires only after its own shell explodes.
SIM_LIVE = "sim_live"

AI_TURN_DELAY = 0.6        # s, so AI turns are watchable
TAUNT_PAUSE = 0.8            # seconds between a computer's attack line and its shot
SHOT_STEPS_PER_FRAME = C.PHYSICS_SUBSTEPS   # physics substeps per rendered frame:
#   _step_flight (integrate + collide + redraw, mirroring FUN_2a4a_0b1f's per-step
#   body) runs this many fine PHYSICS_DT steps per 60fps frame, decoupling
#   integration granularity from render pacing so the port realizes the original's
#   fast-machine limit (constants.PHYSICS_DT block) instead of the coarse 1-step/
#   frame dt=1/60 (L=1.2) it used before.

# Synchronous pacing: a brief watchable hold after the volley is locked before it
# launches, and a beat between AI lock-ins so the collection reads on screen.
SYNC_LOCK_DELAY = 0.25     # s, AI lock-in beat (RECONSTRUCTED pacing)
SYNC_VOLLEY_DELAY = 0.4    # s, hold after the full volley is locked (RECONSTRUCTED)

# Simultaneous AI cadence.  The per-tank "no re-fire until your own shell exploded"
# gate is the pinned rule (FUN_4855_000e / task spec).  SIM_AI_RECOCK_DELAY is the
# additional beat an AI waits, AFTER its shell has cleared, before re-aiming and
# firing again -- a runtime quantity tied to the unpinned MIPS-adaptive dt
# (catalog 10 s.4/s.7 BLOCKED #2), so it is RECONSTRUCTED here, not byte-derived.
SIM_AI_RECOCK_DELAY = 0.5  # s
SIM_AI_FIRST_DELAY_MAX = 0.6  # s, staggered first-shot delay ceiling per AI
SIM_AIM_RATE = 50.0    # deg/s, held-turret rotation for the local human (RECONSTRUCTED)
SIM_POWER_RATE = 250.0  # power/s, held power ramp for the local human (RECONSTRUCTED)
CHUTE_DESCENT_PX_PER_FRAME = 2  # visual parachute-descent replay speed (slow drift)

# Triple-turret triple-shot (manual L347): the CPU-only triple-turret fires THREE
# Missiles / Baby Missiles at once, fanned a few degrees apart.
TRIPLE_FAN_DEG = 5         # half-fan applied to the outer two barrels (RECONSTRUCTED)


ROLL_TICKS = 10           # flight steps per pixel: about 190 pixels a second
TUNNEL_TICKS = 24         # about 80 pixels a second
BEAM_FRAMES = 30          # half a second; the binary's flash is easy to miss


class GameState:
    napalm = ()                        # burning pools; here because older saves lack it
    struck = False                     # damage done right now comes from lightning
    lightning_hits = ()                # what it did in this update: (player, health, shield)
    # For the shot log (turns.take_log).  Damage is only kept once `hits` is a list.
    left = None                        # {player: (health, shield)} after the last damage
    spared = None                      # a tank that the blast going off now does not harm
    hits = None                        # damage so far: (player, cause, health, shield)
    shot = None                        # the last shot, as it was fired

    def __init__(self, cfg, width, height, rng=None):
        self.cfg = cfg
        self.w = width
        self.h = height
        # a server runs many games at once and gives each its own generator
        self.rng = rng if rng is not None else global_rng
        self.terrain = Terrain(width, height)
        self.economy = Economy(cfg)
        self.tanks = []
        self.round_index = 0           # DAT_5f38_e342
        self.current_shooter = None    # DAT_5f38_5182
        self.current_weapon = None     # DAT_5f38_e344 analog: the weapon whose
        #   detonation is being resolved right now.  Latched in
        #   weapon_behaviors.detonate / _det_plasma / fire_laser at each
        #   detonation; read by damage.kill_tank so a kill's death blast uses the
        #   killing weapon's effective radius (FUN_3ef5_029a.c:96).
        self.projectiles = []
        self.explosions = []           # visual fireballs {x,y,maxr,frame,dirt}
        self.beams = []                # laser beams {pts, frame}
        self.last_landing = None       # DAT_5f38_e346/e348 (Tosser)
        # DAT_5f38_e1e4/e1e6: far pointer to the tank the CURRENT/LAST flight
        # directly hit (set during flight, FUN_2a4a_1349.c:105; cleared at the
        # next shot launch).  Read by the Tosser's turn-end bracket
        # (FUN_4b6b_00fe.c:84-93) as the forced-target override.
        self.direct_hit_tank = None
        self.firing_order = []         # DAT_5f38_e4f6
        self.fire_index = 0            # DAT_5f38_e4f4
        self.phase = PLACE
        self.timer = 0.0
        self.message = ""
        self.ranking = []
        self.winner = None
        self.explosion_scale = self._scale_factor()
        # real scanned mountains: 1.5/*.MTN at the project root (../../1.5 from here)
        import glob
        base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        self.mtn_ranges = sorted(glob.glob(os.path.join(base, "1.5", "*.MTN")))
        # human-input wiring (set by main): which tank is the local human
        self.awaiting_human = False
        # --- integrated subsystems ---
        self._data_dir = os.path.join(base, "1.5")   # talk*.cfg live here
        self.active_bolts = []          # hostile-sky lightning (hazard)
        # Persistent TRACE marks (FUN_2a4a_0763 persistent path): when TRACE is ON
        # the binary writes the trail into the framebuffer, so it survives the
        # projectile.  The port re-composites each frame, so completed traced paths
        # are flushed here (list of (x, y, color_index)) and drawn until cleared at
        # round start.  Empty when TRACE is OFF (no lasting mark).
        self.trace_marks = []
        self.plasma_rings = []          # plasma grow->shrink rings (FUN_3f76_03bd)
        self.death_fountains = []       # rising tank-death debris (FUN_3ef5_029a:60-77)
        self.throe_fx = []              # death-throe animations (FUN_271b_0005 roulette, #21)
        # Staged tank-death FX (death.step_queue): FIFO of pending death sequences,
        # each played throe -> climb -> grave blast, ONE at a time -- the
        # frame-driven analogue of the binary's blocking FUN_3ef5_029a call.
        self.death_queue = []
        self.flashes = []               # full-screen palette flashes (lightning)
        # 51-frame status-bar shield SWATCH fade (FUN_4191_0034 collapse / _0455
        # activate): {player_index: {"dir": +1 arm-in / -1 collapse-out, "frame"}}.
        self.shield_fades = {}
        self._prev_shield_hp = {}       # to detect a shield collapsing to 0
        self.speech = None              # active tank speech bubble (talk)
        self._speech_frame = 0
        self._taunted = False           # the computer up now has said its line
        self.live_sky = (cfg.SKY or "PLAIN").upper()  # resolved per round (hazard)
        # MASTER ANIMATION PRIMITIVE: the live, mutable DAC palette LUT the binary
        # rotated/re-ramped from its IRQ0 timer ISR (RECOVERED_INTERRUPT_ANIMATIONS
        # .md s.0).  _tick_palette() advances the cycling bands once per frame;
        # render.Renderer composites THROUGH this same instance (state.lut) so the
        # rotation shows on screen.  The base table is restored per-band when an
        # effect ends.  See palette.LiveLUT.
        self.lut = LiveLUT()
        # Seed the digger trail glow ramp (FUN_352c_00c9.c:21-27) into the 0xAF
        # band of BOTH the live LUT and the rotation base, so the digger cycle
        # rotates the glow colors and the band reverts to the glow ramp (not the
        # zeroed build_palette default) between carves.
        _dg = _pal.digger_glow_rgb()
        self.lut.set_band(_pal.DIGGER_BAND_LO, _pal.DIGGER_BAND_HI, _dg)
        self._lut_base = self.lut.copy_table()        # build_palette() snapshot
        self._lut_base[_pal.DIGGER_BAND_LO:_pal.DIGGER_BAND_HI + 1] = \
            np.asarray(_dg, dtype=np.uint8)[:_pal.DIGGER_BAND_HI - _pal.DIGGER_BAND_LO + 1]
        self._sky_step = 0                            # accumulated sky-band phase
        self._pal_accum = 0.0                         # wall-clock accumulator -> 70 Hz band steps (C.PALETTE_CYCLE_HZ)
        self._digger_cycle = 0                        # frames left of trail cycle
        self._digger_step = 0                         # accumulated trail rotation
        self._explo_band_active = False               # red ramp currently loaded?
        self._death_pulse = None       # 40-tick victim-colour flash (271b:03b5)
        # Firewall fire shimmer (FUN_1dbc_0874): a vertical flame wall whose flame
        # idx 8-11 / ember 0xE-0x12 / pulse idx 2 cycle every frame while active
        # (band 0xAA,0x14).  No Firewall WEAPON exists in the recovered 48-item
        # table (weapons.py; the lifted item block has no such slot), so nothing
        # spawns one in normal play -- this is the SCAFFOLD per task #4: the cycle +
        # a minimal flame-wall draw, driven by add_firewall().  See _tick_firewall_
        # band and render._draw_firewall.  FLAGGED: a full effect needs a Firewall
        # Item + detonator (terrain ignition, per-tank burn) which the byte-exact
        # item table does not carry.
        self.firewalls = []                           # active flame walls
        self._firewall_counter = 0                    # DAT_5f38_00ec analog
        self._firewall_band_active = False            # firewall ramp loaded?
        self.sfx = sfx
        sfx.enabled = cfg.is_on("SOUND")
        sfx.fly_mode = cfg.FLY_SOUND
        sfx.field_height = height
        self.talk = None                # talk pools, loaded in new_game

    def _scale_factor(self):
        # EXPLOSION_SCALE resolution compensation (catalog 09): reconstructed for
        # the 640-wide port: NORMAL 1.0 / MEDIUM 1.5 / LARGE 2.0.
        return {0: 1.0, 1: 1.5, 2: 2.0}[self.cfg.explosion_scale]

    # ------------------------------------------------------------------ setup
    def add_player(self, name, ai_class=0, team_id=0, tank_icon=0):
        t = Tank(len(self.tanks), name, ai_class, team_id, tank_icon)
        # icon mobility: a wheelless icon is a fixed emplacement (no fuel,
        # immobile) per SCORCH.DOC:L336-340.  tank_icons.tank_icon_mobile is the
        # authority on which icons have wheels/treads.
        from .tank_icons import tank_icon_mobile
        t.mobile = tank_icon_mobile(tank_icon)
        self.tanks.append(t)
        return t

    def new_game(self):
        """FUN_33a1_001d init: seed cash from INITIAL_CASH, reset round index.
        If INITIAL_CASH > 0 the player gets a pre-round shop (manual / catalog 13
        s.1.1 gate) before the first round; the shop runs in the SHOP phase and
        start_round() follows, so bought shields get armed."""
        self.round_index = 0
        cash = self.cfg.INITIAL_CASH
        for t in self.tanks:
            t.cash = cash
            t.cash_ceiling = cash
            t.score = 0
            t.win_counter = 0
            t.hits_career = {}
            # FUN_3a16_0320.c:31-39 new-game tank init: zero the whole arsenal,
            # then force slot 0 (Baby Missile) to 99.  Weapons do NOT carry from a
            # previous match.  (The per-round _reset_round_tanks deliberately does
            # not touch inventory, so bought weapons DO carry across rounds.)
            for i in range(weapons.NUM_ITEMS):
                t.inventory[i] = 0
            t.inventory[weapons.SLOT_BABY_MISSILE] = 99
        # `mayhem` cheat (FUN_3a16_0320.c:32-38): the command-line flag
        # (FUN_33a1_001d.c:59-61 sets DAT_5f38_50f2) stocks 99 of every ENABLED
        # item into each tank.  Gated per-item on the enable flag the binary
        # reads as DAT_5f38_1216[i*0x1a]; here weapons.ITEMS[i].enabled.  Slot 0
        # is already 99 from the seed above.  Weapons only (shields/fuel are
        # separate slots but still gated by .enabled, exactly as the binary loops
        # the whole item table).
        if getattr(self.cfg, "mayhem", False):
            for t in self.tanks:
                for slot in range(1, weapons.NUM_ITEMS):
                    if weapons.ITEMS[slot].enabled:
                        t.inventory[slot] = 99
        self.economy.refresh_availability()
        if self.talk is None:            # load attack/die taunt pools once
            self.talk = talk.load_from_config(self.cfg, self._data_dir)
        if cash > 0:
            self.phase = SHOP            # pre-round shop; main calls begin_next_round() after
        else:
            self.start_round()

    # -------------------------------------------------------------- round loop
    def start_round(self):
        """Round loop body head (FUN_33a1_05ee): terrain + placement + order."""
        self.cfg.live_elastic = self._roll_elastic()
        self._setup_wind()
        self.terrain.generate(self.cfg, self.rng, self.mtn_ranges)
        self.live_sky = hazard.resolve_round_sky(self.cfg, self.rng)  # SKY=RANDOM -> concrete
        hazard.install_cavern_ceiling(self)        # solid dirt ceiling if CAVERN
        sfx.field_height = self.h
        self._place_tanks()
        self._reset_round_tanks()
        self._build_firing_order()
        self.projectiles.clear()
        self.explosions.clear()
        self.beams.clear()
        self.plasma_rings.clear()
        self.napalm = []
        self.death_fountains.clear()
        self.throe_fx.clear()
        self.death_queue.clear()
        self._death_pulse = None
        self.flashes.clear()
        self.trace_marks.clear()
        self.shield_fades.clear()
        self._prev_shield_hp.clear()
        self.last_landing = None
        self.fire_index = 0
        self.timer = 0.0
        # nobody is up yet: a leftover computer shooter would fire out of turn
        self.current_shooter = None
        # PLAY_MODE dispatch (catalog 13 s.1.2): SEQUENTIAL keeps the firing-order
        # turn loop; SYNCHRONOUS / SIMULTANEOUS install their own entry phase.
        pm = self.cfg.play_mode
        if pm == C.PLAYMODE_SYNCHRONOUS:
            self._sync_begin_round()
        elif pm == C.PLAYMODE_SIMULTANEOUS:
            self._sim_begin_round()
        else:
            self.phase = TURN_START

    def _roll_elastic(self):
        """Resolve cfg.ELASTIC to a concrete live wall sub-mode for round setup.

        RANDOM (6) picks one sub-mode that holds for the whole round.  ERRATIC
        (7) is re-rolled PER SHOT, not per round: the binary re-picks
        DAT_5f38_5154 (= live_elastic) at the end of every detonation step when
        DAT_5f38_5156 (= ELASTIC setting) == 7 (FUN_2a4a_0b1f.c:197-198, via
        FUN_3bf9_048b; catalog 13 s.0).  This round-start seed gives ERRATIC a
        valid first value; _reroll_erratic() then re-rolls it at each shot."""
        e = self.cfg.elastic
        if e == 6:                              # RANDOM: pick one per round
            return self.rng.pick(6)
        if e == 7:                              # ERRATIC: seed; re-rolled per shot
            return self.rng.pick(6)
        return e

    def _reroll_erratic(self):
        """Per-shot ERRATIC re-roll (FUN_2a4a_0b1f.c:197-198): when ELASTIC is
        ERRATIC (cfg.elastic == 7) the binary re-picks the live wall sub-mode
        DAT_5f38_5154 from FUN_3bf9_048b at each detonation step, so consecutive
        shots in one round can hit different wall behaviours.  Called at fire
        time (each shot) so live_elastic is fresh for that shot's flight.  No-op
        for every other ELASTIC setting (those hold for the round)."""
        if self.cfg.elastic == 7:               # ERRATIC (DAT_5f38_5156 == 7)
            self.cfg.live_elastic = self.rng.pick(6)   # FUN_3bf9_048b()

    def _setup_wind(self):
        """FUN_323a_04de:52-60 per-round wind init.  Base spread then two nested
        doublings, no clamp (the clamp lives only in the per-turn jitter, s.2):

            wind  = rand(MAX_WIND/2) - MAX_WIND/4         ; FUN_323a_04de:52-53
            if rand(100) < 20:  wind *= 2                 ; :55-56  (20% chance)
                if rand(100) < 40:  wind *= 2             ; :58-59  (nested 40%)

        FACT (quoted FUN_323a_04de.c:52-60): the second doubling is NESTED inside
        the first (it only rolls when the 20% roll already fired), giving a max
        |wind| of MAX_WIND with no explicit clamp call here."""
        mw = self.cfg.MAX_WIND
        if mw <= 0:
            self.cfg.wind = 0
            return
        w = self.rng.pick(max(1, mw // 2)) - mw // 4
        if self.rng.chance(20, 100):                # :55-56  20% double
            w *= 2
            if self.rng.chance(40, 100):            # :58-59  nested 40% double
                w *= 2
        self.cfg.wind = w

    def _perturb_wind(self):
        """CHANGING_WIND per-turn jitter (FUN_323a_00f9, gated by DAT_5f38_50fa
        at FUN_323a_017d.c:12).  Each time it fires:

            wind += rand(11) - 5                          ; FUN_323a_00f9.c:10-11
            clamp wind to [-MAX_WIND, +MAX_WIND]          ; :13-20

        FACT (quoted FUN_323a_00f9.c:10-11): `iVar1 = FUN_3bf9_048b(0xb);
        DAT_5f38_515a = DAT_5f38_515a + iVar1 + -5;` -- a uniform delta in
        [-5,+5].  The clamp at :13-20 is symmetric to +/-DAT_5f38_515c (MAX_WIND).
        The binary re-randomizes once per player's turn (the only live caller is
        the wind-bar redraw FUN_323a_017d invoked after each shot resolves in the
        turn loop FUN_4855_000e.c:134); this method is called at the head of each
        turn so the next shooter faces a freshly jittered wind.  With CHANGING_WIND
        OFF the binary skips the jitter (the bar still redraws); here the caller
        gates on cfg.CHANGING_WIND, so OFF leaves cfg.wind at its per-round init."""
        mw = self.cfg.MAX_WIND
        if mw <= 0:
            self.cfg.wind = 0
            return
        self.cfg.wind = max(-mw, min(mw, self.cfg.wind + self.rng.pick(11) - 5))

    def _place_tanks(self):
        """Drop tanks onto the terrain, min 15px spacing (FUN_33a1_0a43)."""
        n = len(self.tanks)
        margin = 30
        usable = self.w - 2 * margin
        xs = []
        for i in range(n):
            base = margin + int(usable * (i + 0.5) / n)
            jitter = self.rng.pick(20) - 10
            xs.append(max(margin, min(self.w - margin, base + jitter)))
        # enforce >= 15px spacing (FUN_4a4c_0ee9)
        xs.sort()
        for i in range(1, n):
            if xs[i] - xs[i - 1] < 15:
                xs[i] = min(self.w - margin, xs[i - 1] + 15)
        self.rng.shuffle(xs)
        for t, x in zip(self.tanks, xs):
            t.x = x
            t.y = self.terrain.drop_to_footprint(x, t.half_width)   # FUN_4a4c_0fbf full-footprint drop
            # carve the flat seat under the tank (FUN_33a1_08e7 conform: erase
            # dirt above the center-column surface across the footprint, fill the
            # gap below) so the body sits level on a slope.  Tanks are >= 15px
            # apart and the footprint is 15px, so seats do not overlap.
            self.terrain.level_under_tank(x, t.y, t.half_width)
            t.color = tank_color_index(t.player_index)

    def _reset_round_tanks(self):
        for t in self.tanks:
            t.alive = True
            t.health = C.TANK_DEFAULT_HEALTH
            t.shield_hp = 0
            t.shield_item = 0
            t.chute_up = 0
            t.chute_descent = None          # clear any leftover parachute replay (#33)
            t.fall_accum = 0
            t.hits_this_round = {}
            t.ai_tries = 0
            t.angle = 45 if t.x < self.w / 2 else 135
            t.power = 500
            t.selected_guidance = None
            t.selected_weapon = 0          # FUN_3a16_0320.c:29: round init resets the
                                           # selected weapon to slot 0 (Baby Missile),
                                           # never carries the prior round's selection
            # auto-activate the best owned shield (defenses are pre-armed)
            self._arm_defenses(t)

    def _announce_defense(self, tank, slot):
        """Surface the "<tankname> activating <DefenseName>" notice when a tank
        arms/triggers a defense (the binary's "%s activating %s", DS 0x61fe).

        FACT (FUN_4191_0455.c:31): the format is `"%s activating %s"` with %1 =
        the tank name (tank+0xb6) and %2 = the item's display name, and in the
        binary it fires ONLY on the shield-arm path (callers FUN_21b5_0003.c:115
        auto-arm, FUN_4755_07db.c:126 manual equip) via the status-line printer
        FUN_4e60_000d -- parachute/battery/Auto-Defense do NOT route through it.
        The port has no status-line channel; per task spec the notice is shown via
        the on-screen speech system (talk.set_speech) and extended to the other
        arming defenses with their exact item names (weapons.ITEMS[slot].name).
        Names are byte-exact from the item table (weapons.py:95-101)."""
        name = weapons.ITEMS[slot].name
        talk.set_speech(self, tank, "{} activating {}".format(tank.name, name),
                        self.talk)

    def _arm_defenses(self, t):
        # Auto-Defense gate (catalog 02 s.C, DOC L2248): in SIMULTANEOUS mode a
        # tank may use shields ONLY if it owns an Automatic Defense System.
        # Without it the round auto-arms no shield (parachutes still default-on,
        # handled in _sim_begin_round per DOC L2250).  SEQUENTIAL / SYNCHRONOUS
        # pre-arm the best owned shield unconditionally.
        if self.cfg.play_mode == C.PLAYMODE_SIMULTANEOUS \
                and t.inventory[weapons.SLOT_AUTO_DEFENSE] <= 0:
            t.shield_hp = 0
            t.shield_item = 0
            return
        if self.cfg.play_mode == C.PLAYMODE_SIMULTANEOUS \
                and t.inventory[weapons.SLOT_AUTO_DEFENSE] > 0:
            # The Auto-Defense System is the gate that LET this tank arm a shield
            # in SIMULTANEOUS (catalog 02 s.C).  The binary treats it as a passive
            # enabler (it never routes through FUN_4191_0455), but the task spec
            # asks for its activation to surface; announce it as the enabling
            # defense, then the shield it gated in.  (One on-screen bubble at a
            # time, so in a multi-tank batch only the last tank's notice persists.)
            slot = self._arm_best_shield(t, announce=False)
            if slot is not None:
                self._announce_defense(t, weapons.SLOT_AUTO_DEFENSE)
                self._announce_defense(t, slot)
            return
        self._arm_best_shield(t, announce=False)

    def _arm_best_shield(self, t, announce=True):
        """Arm the highest-tier owned shield IF none is currently up, consuming
        one from inventory (FUN_21b5_0003.c:91-115: gated on tank+0x96==0, walks
        the tiers, last owned wins, decrements, then FUN_4191_0455 arms+notices).

        Returns the armed slot, or None when nothing armed (no shield up already,
        or none owned).  `announce` drives the "%s activating %s" notice -- True at
        the per-turn arm site (matching the binary's live notice), False for the
        round-start batch pre-arm (where one-bubble-at-a-time would only show the
        last tank and the arm is not a live turn event)."""
        if t.shield_hp > 0:                  # FUN_21b5_0003.c:91 -- shield already up
            return None
        for slot in reversed(weapons.SHIELD_SLOTS):
            if t.inventory[slot] > 0:
                p = weapons.ITEMS[slot].params
                t.shield_hp = p.get("hp", 100)
                t.shield_item = slot
                t.shield_push = p.get("push", False)
                t.shield_deflect = p.get("deflect", False)
                t.shield_laserproof = p.get("laserproof", False)
                t.shield_failproof = p.get("failproof", False)
                t.inventory[slot] -= 1
                # 51-frame swatch fade-IN on activate (FUN_4191_0455.c:50-64).
                self._start_shield_fade(t, +1)
                # Shield-deploy rising sweep (FUN_4191_0455.c:58-62): the activate
                # routine plays it on every arm, so it is gated on the arm itself,
                # not on `announce` (the binary routes all arms through _0455).
                sfx.play("shield_deploy", enabled=self.cfg.is_on("SOUND"))
                if announce:
                    self._announce_defense(t, slot)
                return slot
        return None

    # 51-frame shield SWATCH fade (FUN_4191_0034.c:37 collapse / FUN_4191_0455.c:50
    # activate both loop `for ... < 0x33` = 51 frames).  Status-bar swatch only;
    # the tank ring is static.  RECOVERED_ANIMATIONS.md s.7.
    SHIELD_FADE_FRAMES = 51            # 0x33 (FUN_4191_0034.c:37, FUN_4191_0455.c:50)

    def _start_shield_fade(self, tank, direction):
        """Begin a swatch fade: direction +1 = fade-in (shield armed), -1 = fade-out
        (shield collapsed).  51 frames, matching the binary's 0x33 loops."""
        self.shield_fades[tank.player_index] = {"dir": direction, "frame": 0}

    def _tick_shield_fades(self):
        """Advance shield swatch fades and detect collapses to 0.  A shield going
        from >0 HP to 0 (chipped away / failed / collapsed in damage.py, which the
        port does not own) starts a fade-OUT; a fresh arm starts a fade-IN via
        _start_shield_fade.  Both run 51 frames then expire."""
        for t in self.tanks:
            prev = self._prev_shield_hp.get(t.player_index, 0)
            if prev > 0 and t.shield_hp <= 0:        # collapsed this frame
                self._start_shield_fade(t, -1)
            self._prev_shield_hp[t.player_index] = t.shield_hp
        for f in self.shield_fades.values():
            f["frame"] += 1
        self.shield_fades = {k: f for k, f in self.shield_fades.items()
                             if f["frame"] <= self.SHIELD_FADE_FRAMES}

    def _build_firing_order(self):
        """PLAY_ORDER (BLOCKED build; documented semantics, catalog 03)."""
        order = list(range(len(self.tanks)))
        po = self.cfg.play_order
        if po == C.PLAYORDER_RANDOM:
            self.rng.shuffle(order)
        elif po == C.PLAYORDER_LOSERS:
            order.sort(key=lambda i: self.tanks[i].score)
        elif po == C.PLAYORDER_WINNERS:
            order.sort(key=lambda i: self.tanks[i].score, reverse=True)
        elif po == C.PLAYORDER_ROBIN:
            shift = self.round_index % len(order)
            order = order[shift:] + order[:shift]
        self.firing_order = order

    # --------------------------------------------------------------- turn loop
    def _alive_count(self):
        return sum(1 for t in self.tanks if t.alive)

    def _win_check(self):
        """FUN_33a1_0ff5."""
        tm = self.cfg.team_mode
        if tm in (C.TEAM_NONE, C.TEAM_VICIOUS):
            return self._alive_count() < 2
        teams = {t.team_id for t in self.tanks if t.alive}
        return len(teams) <= 1

    def _next_shooter(self):
        """Advance fire_index over firing_order, skipping dead (+0x18)."""
        n = len(self.firing_order)
        for _ in range(n):
            t = self.tanks[self.firing_order[self.fire_index]]
            self.fire_index = (self.fire_index + 1) % n
            if t.alive:
                return t
        return None

    def _resolve_unknown_class(self, tank):
        """Per-turn Unknown(class 8) class re-roll (FUN_3014_10bd.c:70-75, the
        SEQUENTIAL per-turn human/AI setup; sibling _0cee.c:73-77).

        FACT (FUN_3014_10bd.c:70-75): at per-turn setup, when the tank's class
        field [0x11] == 8 (Unknown) and its reveal field [0x12] != -2, the binary
        sets [0x12] = -2 then re-picks the class as FUN_3bf9_048b(7)+1 (a uniform
        1..7).  Done ONCE -- the -2 latch means a tank that already revealed keeps
        its rolled class for the rest of the match, so the choice is stable across
        the tank's turns.  This is the binary's home for the re-roll; the AI
        agent's copy inside ai.take_turn (_resolve_unknown) is the same gate, so
        running this first makes that copy a no-op for the SEQUENTIAL loop (its
        guard ai_class==8 is already false).  SYNCHRONOUS / SIMULTANEOUS have no
        single turn-start convergence in game.py and still rely on ai.py's
        idempotent stopgap (flagged to the orchestrator)."""
        if tank.ai_class == C.AI_UNKNOWN and tank.reveal_type != -2:  # [0x11]==8 && [0x12]!=-2
            tank.reveal_type = -2                          # [0x12] = -2 (type hidden)
            tank.ai_class = self.rng.pick(7) + 1           # FUN_3bf9_048b(7)+1 => 1..7

    def _begin_turn(self):
        self.struck = False
        if self._win_check():
            self._end_round()
            return
        shooter = self._next_shooter()
        if shooter is None:
            self._end_round()
            return
        self.current_shooter = shooter
        self._taunted = False
        sfx.play("turn", enabled=self.cfg.is_on("SOUND"))   # next-player tone (FUN_38b5_13c0)
        self._resolve_unknown_class(shooter)  # FUN_3014_10bd Unknown class re-roll
        if self.cfg.is_on("CHANGING_WIND"):  # FUN_323a_00f9 jitter, once per turn
            self._perturb_wind()
        # FUN_21b5_0003.c:91-115 re-arms the best owned shield at turn start when
        # none is up, with the "%s activating %s" notice.  The round-start pre-arm
        # (silent) covers turn 1; this fires the live notice on a fresh arm after a
        # shield was destroyed earlier in the round (SEQUENTIAL auto-arms; the
        # SIMULTANEOUS Auto-Defense gate does not apply to the sequential loop).
        self._arm_best_shield(shooter, announce=True)
        hazard.maybe_strike(self)            # hostile-sky lightning at turn start
        if shooter.ai_class == C.AI_HUMAN:
            self.awaiting_human = True
            self.phase = AIM
        else:
            self.awaiting_human = False
            ang, pw, slot = ai.take_turn(self, shooter)
            shooter.angle = int(max(0, min(180, ang)))
            shooter.power = int(max(0, min(1000, pw)))
            shooter.selected_weapon = slot
            self.phase = TURN_START
            self.timer = AI_TURN_DELAY      # brief pause, then fire

    # ----------------------------------------------------------------- retreat
    def retreat(self, tank=None):
        """The 'r' Retreat action (SCORCH.DOC:L520-528, read directly).

        RE ground truth (manual, primary -- the key handler itself lives in the
        Ghidra-orphaned aiming switch switchD_3000:8d9a and was not lifted to C,
        so the manual + binary string table are the authority):

          > r: Retreat from the playing field.  ...You will gain no points for
          > this action, but may prevent an enemy from getting points for killing
          > you.  ...If you kill yourself, you will actually lose cash!  ...You
          > will escape in an emergency helicopter (model G.N.A.T.), and your tank
          > will blow up behind you.                       (SCORCH.DOC:L520-528)

        So retreat = flee + forfeit the round for this tank:
          * the tank LEAVES the field (escapes; its tank blows up) -> removed from
            the round (alive=False, death/explosion sequence),
          * it GAINS NO POINTS,
          * it DENIES the enemy the kill bonus they would have earned for the kill
            (manual L522).  In the binary this is the end-of-turn death cleanup
            zeroing the current-firer DAT_5f38_5182 before the death queue runs
            (FUN_33a1_0e84.c:18-19) so no attacker is credited; mirrored here by
            clearing current_shooter before the kill so scoring.award_kill gets
            killer=None and no-ops (scoring.py:37).
          * NO cash penalty for plain retreat: the manual attributes the -1500
            cash hit to "if you kill yourself" (a self-inflicted shot), NOT to
            retreat (which it describes only as "no points").  The deciding call
            site is inside the un-lifted switch, so this is the manual-backed
            reading; flagged.  (The self-kill -1500 path still exists via
            scoring.award_kill when a tank truly kills itself with a shot.)

        Removal uses the same death path as any kill (damage.kill_tank ->
        on_tank_destroyed -> death_sequence), which is the binary's "blow up
        behind you" (the GNAT fly-off animation is in the un-lifted switch and has
        no lifted sprite, so it is not reproduced).  After the tank is gone the
        round advances: SETTLE drives _do_settle then the next turn / round end,
        keeping the death animation on screen.  Returns True if a tank retreated.
        """
        t = tank if tank is not None else self.current_shooter
        if t is None or not t.alive:
            return False
        # The binary's retreat runs the ASCENSION sequence (FUN_3ef5_029a), NOT
        # the kill roulette: the tank leaves with the rising 0x60c3 figure and
        # its grave blast, gets NO kill award and NO throe (its in-play flag is
        # cleared at 029a:53 before the sweep at :98).  The retreat cleanup also
        # zeroes the current firer (FUN_33a1_0e84.c:18-19), so collateral kills
        # of the ascension blast award to NO ONE -- mirrored by nulling
        # current_shooter before the staged blast lands.
        self.current_shooter = None
        self.shot = {"player": t.player_index, "retreat": True}
        t.alive = False
        t.health = 0
        death.retreat_sequence(self, t)
        # advance the round.  In SEQUENTIAL/SYNCHRONOUS the SETTLE phase runs the
        # post-event settle then _begin_turn / _end_round; in SIMULTANEOUS the
        # live loop already advances on its own clock (the tank is now dead, so the
        # win check / per-tank loop simply skips it), so only the turn-based loops
        # need the phase nudge.
        if self.cfg.play_mode == C.PLAYMODE_SEQUENTIAL:
            # No immediate win check: the staged death FX (state.death_queue) must
            # play out and the grave blast must LAND (it can damage/kill
            # neighbours) first, exactly as the binary's blocking FUN_3ef5_029a
            # completes before its caller continues.  SETTLE holds while the queue
            # drains, then its exit runs the same _win_check / _end_round.
            self.awaiting_human = False
            self.phase = SETTLE
        return True

    # ------------------------------------------------------------------- fire
    def fire(self, shooter=None):
        """Launch `shooter`'s selected weapon (FUN_2a4a_02f2 entry).

        `shooter` defaults to self.current_shooter, so every SEQUENTIAL caller
        (main._act, ui.HumanController, ingame.ControlPanelScreen, update()) is
        unchanged.  The SYNCHRONOUS volley and the SIMULTANEOUS real-time loop
        pass an explicit tank, because more than one tank fires per turn and the
        firer is not always the single current_shooter."""
        t = shooter if shooter is not None else self.current_shooter
        if t is None:
            return []
        # Mode-aware human entry: external callers (main._act, ui, ingame) reach
        # fire() with no shooter on a human fire action.  In SYNCHRONOUS that must
        # LOCK the human's aim (the volley fires later, all at once); in
        # SIMULTANEOUS it must respect the per-tank re-fire gate.  The volley
        # launcher / sim AI cadence pass shooter=t and set the phase first, so
        # they skip this re-entry guard (they call _sync_launch_volley /
        # _sim_update which set SYNC_VOLLEY / SIM_LIVE before calling fire(t)).
        if shooter is None:
            if self.phase == AIM and self.cfg.play_mode == C.PLAYMODE_SYNCHRONOUS:
                self._sync_human_fire(t)
                return []
            if self.phase == SIM_LIVE and self.cfg.play_mode == C.PLAYMODE_SIMULTANEOUS:
                self._sim_human_fire(t)
                return []
        # ERRATIC re-rolls the live wall sub-mode PER SHOT (FUN_2a4a_0b1f.c:197-198);
        # do it at fire time so this shot's flight sees a freshly picked sub-mode.
        self._reroll_erratic()
        # A new flight starts: the direct-hit latch (DAT_5f38_e1e4/e1e6) is
        # cleared so the Tosser's bracket reads THIS flight's hit, not a stale one.
        self.direct_hit_tank = None
        # Stash the launch height for the POS flight-tone pitch -- the binary saves
        # it (DAT_5f38_ce96) in the fire entry FUN_2a4a_02f2 before the flight loop,
        # and FUN_2a4a_1349.c:163 reads (launch_y - cur_y)*8 + 1000.  The launch
        # reference is the turret pivot (physics.launch pivot_y = t.y - 4).
        sfx.set_launch_y(t.y - 4)
        slot = t.selected_weapon
        weapon = weapons.ITEMS[slot]
        if not t.has_ammo(slot):
            slot = weapons.SLOT_BABY_MISSILE
            weapon = weapons.ITEMS[slot]
        self.shot = {"player": t.player_index, "weapon": slot, "angle": t.angle, "power": t.power,
                     "x": t.x, "y": t.y, "wind": int(self.cfg.wind),
                     "guidance": t.selected_guidance, "trigger": bool(t.contact_trigger)}
        t.consume(slot)
        # Auto-switch off a depleted weapon.  FUN_38b5_145b.c:16-20: when the current
        # weapon empties, the binary's weapon-select falls the selection back to Baby
        # Missile (slot 0, refilled to 99) -- it does NOT scan for the next owned
        # weapon.  So once the last of a weapon is fired, drop the HUD selection to
        # Baby Missile instead of leaving it stuck on a 0-quantity weapon.
        if (t.selected_weapon != weapons.SLOT_BABY_MISSILE
                and not t.has_ammo(t.selected_weapon)):
            t.selected_weapon = weapons.SLOT_BABY_MISSILE
        self.awaiting_human = False
        if not getattr(self, "_taunted", False):       # a computer has already spoken
            self._taunt(t)
        self._taunted = False
        sfx.play("fire", enabled=self.cfg.is_on("SOUND"))

        beh = weapon.behavior
        if beh == "laser":
            proj = physics.launch(t, self.cfg, weapon)
            # d506 = field*10 (FUN_3319_0516:14).  RESOLVED (RECOVERED_BATTERY.md):
            # `field` is tank+0x9e = LAUNCH POWER, byte-confirmed at the dispatcher
            # caller FUN_38b5_1102.c:56-57 (3rd arg = *(tank+0x9e)).  The Laser does
            # NOT consume batteries (zero +0xb2 refs in any FUN_3319_*) -- the prior
            # `+ batteries*100` term and the battery discharge here were FABRICATED
            # and are removed.  The 0x28/px beam bleed (FUN_3319_01fe:96) gives
            # range ~ energy/40 px.
            proj.state["energy"] = max(200, t.power) * 10
            wb.fire_laser(self, proj)
            self._enter_firing()
            return [proj]
        if beh == "plasma":
            # Plasma is synchronous charge-and-fire (FUN_3770_0009), consuming its
            # OWN ammo (sub es:[bx],si), NOT batteries -- zero +0xb2 refs in any
            # FUN_3770_*.  The prior battery spend here was FABRICATED and is
            # removed; the radius (charge-tier interp 1242+(12aa-1242)*tier/10) is
            # unrecoverable (both endpoints are BSS, 00 on disk), so _det_plasma
            # keeps the eff_radius placeholder.  See RECOVERED_BATTERY.md.
            proj = physics.launch(t, self.cfg, weapon)
            wb._det_plasma(self, proj, t.x, t.y - 4)
            self._enter_firing()
            return [proj]

        if beh == "riot_wedge":
            # Clears the dirt around your own turret; nothing is launched (manual,
            # Earth Destroying Weapons).
            proj = physics.launch(t, self.cfg, weapon)
            proj.active = False
            wb.detonate(self, proj, t.x, t.y - 4)
            self._enter_firing()
            return [proj]

        # Triple-turret triple-shot (manual L347): the CPU-only triple-turret tank
        # fires THREE Missiles / Baby Missiles at once, fanned a few degrees apart.
        # Any other icon, or any other weapon, fires a single shell.
        angles = self._triple_fan_angles(t, slot)
        power = None                        # the tank's own, unless Ballistic works it out
        if t.selected_guidance == weapons.SLOT_BALLISTIC \
                and weapon.behavior not in guidance._IGNORES_GUIDANCE:
            power = guidance.solve_ballistic_power(self, t, weapon)
        spawned = []
        for ang in angles:
            proj = physics.launch(t, self.cfg, weapon, angle=ang, power=power)
            if t.contact_trigger:
                # detonate on first contact, disabling tunnelling for this shot
                # (catalog 02 s.15 / DOC L1436); MIRV children inherit it below.
                proj.contact = True
            self.projectiles.append(proj)
            spawned.append(proj)
        # contact trigger is a one-shot: consume it once for the whole salvo
        # (one trigger covers all MIRV warheads, DOC L1436).
        if t.contact_trigger:
            t.contact_trigger = False
        if spawned:
            sfx.start_fly(mode=self.cfg.FLY_SOUND, enabled=self.cfg.is_on("SOUND"))
        self._enter_firing()
        return spawned

    def _taunt(self, t):
        """Maybe say an attack line.  Returns True if there is something to read."""
        line = talk.maybe_attack_taunt(t, self.talk, self.rng)
        if line is not None:
            talk.set_speech(self, t, line, self.talk)
        return bool(line)

    def _speak_first(self):
        """Let the computer whose turn it is speak before it fires.

        Returns True while the shot has to wait: for the bubble of somebody else
        (such as the last words of a tank), and then for its own line."""
        t = self.current_shooter
        if getattr(self, "_taunted", False) or not talk.talks(t, self.talk):
            return False
        if self.speech is not None:
            return True
        self._taunted = True
        if not self._taunt(t):
            return False
        self.timer = min(TAUNT_PAUSE, self.talk.delay * C.DT)
        return True

    def _triple_fan_angles(self, t, slot):
        """Return the firing angle(s) for this shot: three fanned angles for the
        CPU-only triple-turret firing a Missile / Baby Missile (manual L347),
        else the single current angle."""
        from .tank_icons import TANK_ICON_CPU_ONLY
        if t.tank_icon == TANK_ICON_CPU_ONLY and slot in (weapons.SLOT_MISSILE,
                                                          weapons.SLOT_BABY_MISSILE):
            return [t.angle - TRIPLE_FAN_DEG, t.angle, t.angle + TRIPLE_FAN_DEG]
        return [t.angle]

    def _enter_firing(self):
        """Sequential fire() transitions into the FIRING phase here.  In the
        SYNCHRONOUS / SIMULTANEOUS loops fire() is called with the phase already
        set by the loop (SYNC_VOLLEY / SIM_LIVE), so the phase MUST NOT be
        clobbered -- only a Sequential firing-entry phase advances to FIRING."""
        if self.phase in (AIM, TURN_START):
            self.phase = FIRING

    def _discharge_batteries(self, t, count=None):
        if count is None:
            count = t.batteries
        used = 0
        for _ in range(count):
            if t.inventory[weapons.SLOT_BATTERY] > 0:
                t.inventory[weapons.SLOT_BATTERY] -= 1
                sfx.play("battery", enabled=self.cfg.is_on("SOUND"))
                used += 1
        if used > 0:                         # "%s activating Battery"
            self._announce_defense(t, weapons.SLOT_BATTERY)

    def _battery_auto_trigger(self, t):
        """SIMULTANEOUS auto-recharge (catalog 02 s.D, DOC L2254): while a tank is
        intact and its power(health) is below 91, trigger as many batteries as
        needed to bring it back above 90 (each battery = +10, capped at full).
        Each battery used is consumed from inventory.  Returns the count used."""
        used = 0
        while t.alive and t.health < 91 and t.inventory[weapons.SLOT_BATTERY] > 0:
            t.inventory[weapons.SLOT_BATTERY] -= 1
            t.health = min(C.TANK_DEFAULT_HEALTH, t.health + 10)
            used += 1
        if used > 0:                         # "%s activating Battery"
            self._announce_defense(t, weapons.SLOT_BATTERY)
        return used

    # ------------------------------------------------------------- main update
    def update(self, dt):
        self.lightning_hits = []
        talk.tick(self, dt)                  # expire on-screen speech bubbles
        self._tick_palette(dt)               # rotate/re-ramp the cycling DAC bands (70 Hz wall-clock)
        self._tick_sky()                     # bolts + flashes age every frame
        if self.phase == TURN_START:
            self.timer -= dt
            if self.timer <= 0:
                if self.current_shooter and self.current_shooter.ai_class != C.AI_HUMAN \
                        and not self.projectiles:
                    if not self.current_shooter.alive:
                        self.phase = SETTLE         # lightning struck it before it could fire
                    elif not self._speak_first():
                        self.fire()
                else:
                    self._begin_turn()
        elif self.phase == AIM:
            pass                                # waiting on human input
        elif self.phase == FIRING:
            for _ in range(SHOT_STEPS_PER_FRAME):
                self._step_flight()
            self._animate_effects()
            if not self.projectiles and not self.explosions and not self.beams \
                    and not self.plasma_rings and not self.napalm and not self.death_fountains \
                    and not self.throe_fx and not self.death_queue:
                sfx.stop_fly()
                self.phase = SETTLE
                self._settle_done = False
        elif self.phase == SETTLE:
            # Death FX enqueued OUTSIDE the FIRING phase (a retreat, a fall/burial
            # kill during the settle itself) still have to play out -- and their
            # grave blast must LAND (it damages neighbours) -- before the settle
            # completes and any round-end decision runs, exactly as the binary's
            # blocking FUN_3ef5_029a finishes before its caller continues.  Hold
            # SETTLE and drive the effect tick here (it is otherwise only driven
            # by FIRING/SYNC/SIM); re-settle afterwards for the new crater.
            if self.death_queue or self.death_fountains or self.throe_fx \
                    or self.explosions:
                self._animate_effects()
                self._settle_done = False
                return
            if not getattr(self, "_settle_done", False):
                self._do_settle()
                self._settle_done = True
            self._step_chute_anims(dt)          # animate parachute descents (#33)
            if any(getattr(t, "chute_descent", None) for t in self.tanks):
                return                          # hold SETTLE while a canopy descends
            self._settle_done = False
            if self._win_check():
                # A round-ending kill sets a die-taunt bubble (on_tank_destroyed).
                # Linger on the playfield until talk.tick (above) expires it before
                # switching to the rankings overlay -- otherwise, in a 2-player game
                # where every kill ends the round, the die-taunt is never seen
                # (reported "AI talking after dying is missing").
                if self.speech is None:
                    self._end_round()
            else:
                self._begin_turn()
        elif self.phase == SYNC_AIM:
            self._sync_collect(dt)
        elif self.phase == SYNC_VOLLEY:
            self._sync_volley(dt)
        elif self.phase == SIM_LIVE:
            self._sim_update(dt)

    # ====================================================================
    # SYNCHRONOUS turn loop (FUN_4249_000f; catalog 04 s.6.1, 13 s.1.4)
    # ====================================================================
    # Every alive player (human + AI) chooses power/angle/weapon; THEN all shots
    # fire at once and the volley flies together (self.projectiles holds them
    # all); survivors re-aim each volley.  Round ends per the same win test.
    #
    # Collection model, frame-driven (no blocking): SYNC_AIM walks the alive
    # roster in firing order.  An AI lock-in is instant (ai.take_turn) with a
    # short watchable beat; a human lock-in reuses the SEQUENTIAL human path
    # (phase flips to AIM with current_shooter set so ingame.py / main.py drive
    # the same aim UI), and fire() while in SYNCHRONOUS records the lock instead
    # of launching (see _sync_human_fire).  When every alive tank is locked, the
    # whole volley launches and the phase becomes SYNC_VOLLEY.

    def _sync_begin_round(self):
        self._sync_locks = {}        # player_index -> (angle, power, slot)
        self._sync_queue = [i for i in self.firing_order if self.tanks[i].alive]
        self.current_shooter = None
        self.awaiting_human = False
        self.phase = SYNC_AIM
        self.timer = 0.0
        self._sync_advance()

    def _sync_start_volley(self):
        """Re-aim phase head for the next volley: rebuild the alive queue and
        collect a fresh lock from every survivor."""
        if self.cfg.is_on("CHANGING_WIND"):  # jitter once per re-aim cycle (FUN_323a_00f9)
            self._perturb_wind()
        self._sync_locks = {}
        self._sync_queue = [i for i in self.firing_order if self.tanks[i].alive]
        self.current_shooter = None
        self.awaiting_human = False
        self.phase = SYNC_AIM
        self.timer = 0.0
        self._sync_advance()

    def _sync_advance(self):
        """Pop the next un-locked alive tank.  AI locks instantly (after a beat);
        a human gets the AIM phase and we wait for its fire()/lock."""
        if self._win_check():
            self._end_round()
            return
        # drop dead/duplicate entries
        while self._sync_queue and (not self.tanks[self._sync_queue[0]].alive
                                    or self._sync_queue[0] in self._sync_locks):
            self._sync_queue.pop(0)
        if not self._sync_queue:
            self._sync_launch_volley()
            return
        idx = self._sync_queue[0]
        shooter = self.tanks[idx]
        self.current_shooter = shooter
        if shooter.ai_class == C.AI_HUMAN:
            # reuse the Sequential human aim UI: ingame.py/main.py gate on
            # phase == AIM + current_shooter; fire() records the lock (below).
            self.awaiting_human = True
            self.phase = AIM
        else:
            self.awaiting_human = False
            ang, pw, slot = ai.take_turn(self, shooter)
            self._sync_record_lock(shooter, ang, pw, slot)
            self.phase = SYNC_AIM
            self.timer = SYNC_LOCK_DELAY          # watchable beat, then next tank

    def _sync_record_lock(self, shooter, ang, pw, slot):
        shooter.angle = int(max(0, min(180, ang)))
        shooter.power = int(max(0, min(1000, pw)))
        shooter.selected_weapon = slot
        self._sync_locks[shooter.player_index] = (shooter.angle, shooter.power, slot)
        if self._sync_queue and self._sync_queue[0] == shooter.player_index:
            self._sync_queue.pop(0)

    def _sync_human_fire(self, shooter):
        """A human pressing fire in SYNCHRONOUS does NOT launch immediately; it
        locks this human's aim and advances collection.  Returns True when the
        fire() call was a SYNCHRONOUS lock (so fire() must not launch)."""
        self._sync_record_lock(shooter, shooter.angle, shooter.power,
                               shooter.selected_weapon)
        self.awaiting_human = False
        self.current_shooter = None
        self.phase = SYNC_AIM
        self.timer = SYNC_LOCK_DELAY
        return True

    def _sync_collect(self, dt):
        """SYNC_AIM frame step: AI beats tick down here; a human turn parks on
        AIM (handled by the AIM branch / external input) until its lock."""
        if self.current_shooter is not None \
                and self.current_shooter.ai_class == C.AI_HUMAN:
            return                                # waiting on the human's lock
        if self.timer > 0:
            self.timer -= dt
            if self.timer > 0:
                return
        self._sync_advance()

    def _sync_launch_volley(self):
        """Fire every locked alive tank at once, then fly the volley together."""
        self.current_shooter = None
        self.awaiting_human = False
        # fire in firing order; fire() appends to self.projectiles for each, and
        # _enter_firing() is a no-op here because the phase is not a Sequential
        # firing-entry phase.
        self.phase = SYNC_VOLLEY
        for i in self.firing_order:
            t = self.tanks[i]
            if t.alive and t.player_index in self._sync_locks:
                self.current_shooter = t          # so launch/laser draw against it
                self.fire(t)
        self.current_shooter = None
        self.timer = SYNC_VOLLEY_DELAY

    def _sync_volley(self, dt):
        """SYNC_VOLLEY frame step: advance the whole volley, then settle once and
        re-aim survivors (or end the round)."""
        for _ in range(SHOT_STEPS_PER_FRAME):
            self._step_flight()
        self._animate_effects()
        if self.projectiles or self.explosions or self.beams or self.plasma_rings \
                or self.napalm or self.death_fountains or self.throe_fx or self.death_queue:
            return
        # let the post-volley beat play out so the last detonation is visible
        if self.timer > 0:
            self.timer -= dt
            return
        self._do_settle()
        if self._win_check():
            self._end_round()
        else:
            self._sync_start_volley()

    # ====================================================================
    # SIMULTANEOUS turn loop (FUN_4855_000e)
    # ====================================================================
    # All players aim and fire in real time at once.  A tank may not fire again
    # until its own shell has exploded, but may re-aim mid-flight.  The Tank
    # Control Panel, the mouse, and the i/t/r keys are disabled.  Parachutes
    # auto-deploy unless the tank owns an Auto-Defense System.  Humans use 6
    # unique keys captured at setup (TankInitScreen.sim_keys); empty -> a sane
    # default keymap for a single human, and AI fire on their own cadence.
    #
    # Frame-driven: SIM_LIVE is the only phase.  Each alive tank carries a small
    # control record in self._sim (keyed by player_index): whether it currently
    # has a shell in flight (in_flight), and an AI re-cock timer.  Each frame:
    # step all shells, animate, settle any landed shells, then let AI re-aim+fire
    # when their previous shell has cleared and the recock beat elapsed.

    def _sim_begin_round(self):
        self.current_shooter = None
        self.awaiting_human = False
        self._sim = {}
        for t in self.tanks:
            if not t.alive:
                continue
            # auto-deploy parachutes unless an Auto-Defense System is owned
            # (task spec): the chute is passive-on for the whole round.
            if t.inventory[weapons.SLOT_AUTO_DEFENSE] > 0:
                t.parachute_deployed = False
            else:
                t.parachute_deployed = True
            # stagger first shots so AI don't all fire on frame 0
            first = self.rng.pick(max(1, int(SIM_AI_FIRST_DELAY_MAX * 1000))) / 1000.0
            self._sim[t.player_index] = {"timer": first, "shots": 0}
        # the local human (if any) drives sim_keys; default keymap when empty.
        self._sim_human = next((t for t in self.tanks if t.alive
                                and t.ai_class == C.AI_HUMAN), None)
        self._sim_keymap = self._sim_build_keymap(self._sim_human)
        self.phase = SIM_LIVE
        self.timer = 0.0

    def _sim_build_keymap(self, human):
        """Map the 6 Simultaneous controls to pygame key codes.  Uses the keys
        captured at setup (Tank.sim_keys, set by the driver from
        TankInitScreen.sim_keys) when present; otherwise a sane default for a
        single human.  Order matches TankInitScreen.SIM_KEY_LABELS:
        [CW turret, CCW turret, power up, power down, fire, change weapon]."""
        labels = ("cw", "ccw", "power_up", "power_down", "fire", "weapon")
        keys = getattr(human, "sim_keys", None) if human is not None else None
        try:
            import pygame
        except Exception:                          # headless without pygame video
            pygame = None
        if keys and any(keys) and pygame is not None:
            out = {}
            for label, name in zip(labels, keys):
                code = pygame.key.key_code(name.lower()) if name else None
                if code is not None:
                    out[label] = code
            if len(out) == len(labels):
                return out
        # default single-human keymap (RECONSTRUCTED): a sane WASD-ish default.
        if pygame is None:
            return {}
        return {
            "ccw": pygame.K_a, "cw": pygame.K_d,
            "power_up": pygame.K_w, "power_down": pygame.K_s,
            "fire": pygame.K_SPACE, "weapon": pygame.K_TAB,
        }

    def _sim_in_flight(self, tank):
        """True while any of this tank's own shells is still in flight.  A tank
        may not re-fire until its own shell has exploded (task spec); detonation
        drops the shell from self.projectiles (_step_flight sets active=False and
        filters), so an empty owner set is exactly "the shell has exploded"."""
        return any(p.owner is tank for p in self.projectiles)

    def _sim_update(self, dt):
        """SIMULTANEOUS frame: step every in-flight shell, animate, settle any
        landed shells, then let each tank act on its own clock."""
        for _ in range(SHOT_STEPS_PER_FRAME):
            self._step_flight()
        self._animate_effects()
        # Settle after flights resolve: in real-time mode the ground keeps
        # collapsing as shells land.  Settle only when no shell is mid-flight so
        # tanks are not yanked while a salvo is still arriving (the original
        # settles per detonation; collapsing to a between-shell settle keeps the
        # terrain/tank state coherent without a blocking per-shot pause).
        if not self.projectiles:
            self._do_settle()
        # SIMULTANEOUS battery auto-trigger (catalog 02 s.D, DOC L2254): each
        # intact tank whose power(health) has dropped below 91 fires off enough
        # batteries to bring it back above 90.
        for t in self.tanks:
            self._battery_auto_trigger(t)
        # A pending staged death still owes its grave blast (damage!): the round
        # cannot end until the queue drains, or the blast would never land.
        if not self.death_queue and self._win_check():
            self._end_round()
            return
        # AI cadence: re-aim + fire when the previous shell has cleared and the
        # recock beat has elapsed.  Humans fire via _sim_human_fire (key-driven).
        for t in self.tanks:
            if not t.alive or t.ai_class == C.AI_HUMAN:
                continue
            rec = self._sim.get(t.player_index)
            if rec is None:
                continue
            if self._sim_in_flight(t):
                continue                          # own shell still out: gated
            if rec["timer"] > 0:
                rec["timer"] -= dt
                continue
            if self.cfg.is_on("CHANGING_WIND"):   # jitter as each shot resolves (FUN_4855_000e.c:134)
                self._perturb_wind()
            ang, pw, slot = ai.take_turn(self, t)
            t.angle = int(max(0, min(180, ang)))
            t.power = int(max(0, min(1000, pw)))
            t.selected_weapon = slot
            self.current_shooter = t              # for launch/laser draw + checks
            self.fire(t)
            rec["shots"] += 1
            rec["timer"] = SIM_AI_RECOCK_DELAY
        self.current_shooter = self._sim_human    # HUD shows the local human

    def _sim_human_fire(self, tank):
        """A human fire keypress in SIMULTANEOUS: launch only if this tank has no
        shell currently in flight (the re-fire gate).  Returns True when the
        fire() call was handled by the SIMULTANEOUS gate (so fire() must not run
        the Sequential path)."""
        if self._sim_in_flight(tank):
            return True                           # gated: own shell still out
        self.current_shooter = tank
        self.fire(tank)
        return True

    def _sim_human_input(self, keys, dt):
        """Drive the local human's tank from the HELD SIMULTANEOUS controls each
        frame (_sim_keymap, captured at setup; default A/D turret, W/S power).
        cw/ccw rotate the turret, power_up/_down ramp power.  fire + weapon are
        edge-triggered in _sim_human_keydown.  No-op outside SIM_LIVE or when the
        local human is gone.  Without this the human is a spectator in SIM mode:
        _sim_keymap was built but never read.  Rates are RECONSTRUCTED (the binary's
        held-repeat cadence lives in the keyboard ISR, not statically recoverable)."""
        t = self._sim_human
        if t is None or not t.alive or self.phase != SIM_LIVE or not keys:
            return

        def held(label):
            c = self._sim_keymap.get(label) if self._sim_keymap else None
            return c is not None and 0 <= c < len(keys) and keys[c]

        ang, pw = float(t.angle), float(t.power)
        if held("cw"):
            ang -= SIM_AIM_RATE * dt               # clockwise -> toward East (angle 0)
        if held("ccw"):
            ang += SIM_AIM_RATE * dt
        if held("power_up"):
            pw += SIM_POWER_RATE * dt
        if held("power_down"):
            pw -= SIM_POWER_RATE * dt
        t.angle = int(max(0, min(180, ang)))
        t.power = int(max(0, min(1000, pw)))

    def _sim_human_keydown(self, key):
        """Edge-triggered SIMULTANEOUS controls for the local human: fire (gated by
        _sim_human_fire's own-shell-in-flight check) and cycle weapon.  Returns
        True if `key` was one of the human's SIM controls (so the caller swallows
        it).  No-op outside SIM_LIVE."""
        t = self._sim_human
        if t is None or not t.alive or self.phase != SIM_LIVE or not self._sim_keymap:
            return False
        if key == self._sim_keymap.get("fire"):
            self._sim_human_fire(t)
            return True
        if key == self._sim_keymap.get("weapon"):
            from . import ingame                    # deferred: ingame imports game
            self.current_shooter = t
            ingame.cycle_weapon(self, 1)
            return True
        return False

    # ---- flight (one physics step over all in-flight projectiles) ----
    def _step_flight(self):
        for proj in list(self.projectiles):
            if not proj.active:
                continue
            st = proj.state
            if st.get("rolling") or st.get("tunneling"):
                # One pixel per flight step would be over before anyone sees it.
                st["ticks"] = st.get("ticks", 0) + 1
                if st["ticks"] % (ROLL_TICKS if st.get("rolling") else TUNNEL_TICKS):
                    continue
            if st.get("rolling"):
                wb.step_roller(self, proj)
                continue
            if st.get("tunneling"):
                wb.step_tunnel(self, proj)
                continue

            prev_vy = proj.vy
            physics.step(proj, self.cfg, tanks=self.tanks)   # guidance steering hook
            sfx.fly_tone(self.cfg.FLY_SOUND, proj, enabled=self.cfg.is_on("SOUND"))
            _bc = getattr(proj, "bounce_count", 0)
            if not physics.handle_walls(proj, self.cfg, self.w, self.h):
                # handle_walls returned False = the projectile left the tracked
                # field.  The binary's boundary handler FUN_2a4a_1349 does NOT treat
                # every off-field exit the same: the FLOOR row and a WRAP-mode side/
                # ceiling exit DETONATE at the edge (FUN_2a4a_2228 -> the weapon's
                # per-type handler at the clamped coords, FUN_2a4a_1349.c:55,65,72,79),
                # while a NONE-mode side exit past EDGES_EXTEND is LOST (FUN_2a4a_2337,
                # no detonation, :44-47).  The old port dropped ALL of them silently,
                # so a shell sailing off the bottom (esp. past a tank at the screen
                # bottom) or a WRAP wall hit produced NO boom (bugs A & D).  Decide
                # the detonation here -- the boundary geometry lives in physics.py
                # (not edited); only the detonate-vs-lose decision is the port's.
                self._resolve_off_field(proj)
                continue
            if getattr(proj, "bounce_count", 0) > _bc:
                sfx.play("bounce", enabled=self.cfg.is_on("SOUND"))
            # MIRV/Death's Head split at apogee (vy crosses + -> <=0)
            if proj.weapon.behavior == "mirv" and not proj.split_done \
                    and prev_vy > 0 >= proj.vy:
                n_before = len(self.projectiles)
                wb.on_apogee(self, proj)
                if proj.contact:                      # one trigger covers every
                    for child in self.projectiles[n_before:]:   # warhead (DOC L1436)
                        child.contact = True
                continue
            if "arc" in st:
                if st["arc"][-1] != (proj.sx, proj.sy):
                    st["arc"].append((proj.sx, proj.sy))
                x, y, r = st["leaving"]
                if math.hypot(proj.px - x, proj.py - y) <= r:
                    continue
                st["leaving"] = (x, y, -1)            # it is out, and may come back
            self._mag_deflect(proj)
            self._force_deflect(proj)
            self._collect_trace(proj)             # TRACE-gated persistent path
            hit = self._check_collision(proj)
            if hit:
                self._resolve_hit(proj, hit)
            elif proj.guidance and proj.guidance.get("arrived"):
                proj.contact = True               # Lazy Boy: goes off at the chosen point
                self._resolve_hit(proj, ("terrain", None, proj.sx, proj.sy))
        # flush completed traced paths into the persistent layer (TRACE-ON only):
        # a path on a now-inactive projectile would otherwise vanish when the
        # projectile is dropped, but the binary's framebuffer trail survives impact.
        for p in self.projectiles:
            if not p.active:
                self._flush_trace(p)
        self.projectiles = [p for p in self.projectiles if p.active]

    def _resolve_off_field(self, proj):
        """Detonate-or-lose decision for a projectile that left the tracked field
        (port of FUN_2a4a_1349's boundary split; the geometry/restitution already
        ran in physics.handle_walls, which is not edited).

        DETONATE at the clamped edge (FUN_2a4a_2228 -> per-type handler):
          * the FLOOR row, every wall mode except RUBBER/SPRING bounce, and the
            RUBBER/SPRING slow-bounce STOP (FUN_2a4a_1349.c:69-82);
          * a WRAP-mode (live_elastic==5) side or ceiling exit (:21-26, :53-58).
        LOSE (no boom, FUN_2a4a_2337):
          * a NONE/non-WRAP side or ceiling exit past EDGES_EXTEND (:44-47) -- the
            shell genuinely flies off and is gone.

        The old port dropped EVERY off-field exit silently, so a shot leaving the
        bottom (a rocket fired past a tank at the screen bottom, or a nuke arced off
        the bottom) produced no explosion (bugs A & D)."""
        mode = self.cfg.live_elastic if hasattr(self.cfg, "live_elastic") else self.cfg.elastic
        floor_row = self.h - 2                      # ef38 floor (the carve/blast row)
        x = max(0, min(self.w - 1, proj.sx))
        hit_floor = proj.py >= self.h - 1
        wrap = (mode == 5)
        hit_side = proj.px < 0 or proj.px > self.w - 1
        hit_ceil = proj.py < 0
        if hit_floor:
            detonate, dx, dy = True, x, floor_row    # FUN_2a4a_2228 at (x, ef38)
        elif wrap and (hit_side or hit_ceil):
            dx = 0 if proj.px < 0 else (self.w - 2 if proj.px > self.w - 1 else x)
            dy = 2 if hit_ceil else max(2, min(floor_row, proj.sy))
            detonate, dx, dy = True, dx, dy
        else:
            detonate = False
        proj.active = False
        beh = proj.weapon.behavior
        if beh != "bomblet":                         # where the Funky Bomb itself fell counts
            self.last_landing = (dx, dy) if detonate else (proj.sx, proj.sy)
        if not detonate:
            return                                   # tracked off, no detonation
        if beh == "tracer":
            return                                   # tracers never detonate
        if beh in ("digger", "sandhog"):
            # a tunneller that reaches the edge without ever entering terrain has no
            # warhead (digger fizzles; sandhog needs a tank).  Detonate as a surface
            # explosive only if it carries a positive blast, else fizzle silently.
            if abs(proj.weapon.blast) <= 0:
                return
            damage.explode(self, dx, dy, wb.eff_radius(self, proj.weapon))
            return
        wb.detonate(self, proj, dx, dy)              # per-type handler at the edge

    def _flush_trace(self, proj):
        path = proj.state.get("trace_path")
        if not path:
            return
        owner = getattr(proj, "owner", None)
        cidx = max(0, min(0xff, (owner.color if owner is not None else C.COL_TRACER) + 110))
        for (x, y) in path:
            self.trace_marks.append((x, y, cidx))
        proj.state["trace_path"] = []

    def _collect_trace(self, proj):
        """Record the projectile's persistent ballistic trail, gated by TRACE
        (FUN_2a4a_0763.c:90-97).  With TRACE OFF (default) and a non-tracer weapon
        the binary leaves NO lasting mark (`+0x28 = 0x78`, transient) -- only the
        moving marker -- so the path is not collected.  With TRACE ON, or for the
        tracer weapon class (Tracer / Smoke Tracer, behavior=='tracer'), the binary
        plots a PERSISTENT colour pixel at each integer step (`+0x28 = player band
        + 110`); the port mirrors this by accumulating the per-step positions, which
        the renderer strokes in the trace colour.  One point per integer position,
        matching the binary's per-pixel plot."""
        persist = self.cfg.is_on("TRACE") or proj.weapon.behavior == "tracer"
        if not persist:
            return
        # the path lives in the projectile's scratch dict (Projectile uses __slots__,
        # so a bare attribute cannot be added; state is the existing scratch dict).
        path = proj.state.get("trace_path")
        if path is None:
            path = proj.state["trace_path"] = []
        # plot the segment prev->current (the binary plots every integer step)
        x0, y0 = int(proj.prev_px), int(proj.prev_py)
        x1, y1 = proj.sx, proj.sy
        for pt in _bresenham(x0, y0, x1, y1):
            if not path or path[-1] != pt:
                path.append(pt)

    def _mag_deflect(self, proj):
        """Mag Deflector / Super Mag (shield flag & 6): a per-step UPWARD velocity
        bump on a shell inside an overhead box.  Byte-exact port of FUN_2a4a_28b4
        (the node+4 callback the integrator walks each step, FUN_2a4a_0b1f.c:170;
        installed by FUN_2a4a_2a40 for any tank whose live shield-def flag has
        bit 2 or 4 set).  Recovered model:

          gate (FUN_2a4a_28b4.c:14-22, disasm SCORCH_FP.EXE 0x237df/0x237e4/0x2381b):
            tank up + shell is not the owner's own shot
            + -15 <= round(px - tank_x) <= 15        (horizontal box, half-width 15)
            + 0 < round(tank_y - py) <= (h-1)/4      (overhead, within a quarter-height)
            + vx != 0                                (a vertical shell is not pushed)
          force: vy += 50.0/FireDelay                (purely vertical; vx untouched)

        vy>0 = up (physics.step does py-=vy*dt), so +(50/FireDelay) nudges the
        shell upward.  No fast-fall velocity threshold exists in the image
        (constants.py note); the manual's "falls too fast to deflect" is emergent
        -- a fast shell crosses the box in fewer steps so the bump barely bends it.
        FireDelay==0 yields the full 50.0 (matches the cmp ds:0x5140,0 branch)."""
        fire_delay = self.cfg.FIRE_DELAY
        bump = C.MAG_PUSH_VY_NUM if fire_delay == 0 else C.MAG_PUSH_VY_NUM / fire_delay
        h_div = (self.h - 1) // C.MAG_PUSH_HEIGHT_DIV
        for t in self.tanks:
            if not (t.alive and t.shield_hp > 0 and t.shield_push):
                continue
            if t is proj.owner:                         # never the owner's own shot
                continue
            if proj.vx == 0.0:                          # vx==0 short-circuit (0x23847)
                continue
            if abs(round(proj.px - t.x)) > C.MAG_PUSH_HALF_W:   # |dx| <= 15
                continue
            dy = round(t.y - proj.py)                   # tank_y - py, screen-down
            if not (0 < dy <= h_div):                   # overhead, within (h-1)/4
                continue
            proj.vy += bump

    def _force_deflect(self, proj):
        """Force Shield (shield flag & 1): a single MIRROR REFLECTION when the
        shell reaches the shield ring, NOT a per-step radial push.  Byte-exact
        port of FUN_2a4a_2487 (called from FUN_2a4a_1349:120 on a ring-pixel hit):

          dx = hit_x - tank_x ; dy = tank_y - hit_y     (FUN_2a4a_2487.c:24-25)
          if the shell is already moving away on BOTH axes -> no reflect
              (sign test, :27-75; a geometric gate, not a speed gate)
          else: reflect the velocity about the tank-centre -> shell normal,
              angle_out = 2*atan2(dy,dx) - atan2(vy,vx)  (factor 2.0, fmul DWORD
                  ds:0x1d5c @ 0x234c9, the standard mirror-reflection doubling),
              then |v| *= 0.7                            (fld QWORD ds:0x1d60
                  @ 0x235b6/0x235c5 = restitution 0.7).

        The engine reflects on contact with the drawn shield ring (r~16,
        render._draw_shield_ring / FUN_4912_09a9).  This port has no per-pixel
        ring in the flight loop, so it triggers when the shell first enters the
        ring radius and latches per ring-entry so the single reflection is applied
        once (re-arming once the shell leaves the ring), reproducing the one-shot
        bounce rather than a per-step accel.  Tank centre is +0xe/+0x10 (x, base
        y), matching the bytes (not the turret pivot)."""
        latched = proj.state.get("force_reflect_in_ring")
        in_ring_now = False
        for t in self.tanks:
            if not (t.alive and t.shield_hp > 0 and t.shield_deflect):
                continue
            ring_r = t.half_width + C.FORCE_SHIELD_RING_PAD   # drawn outer ring
            # ring-entry test against the DRAWN ring centre (y-4 pivot, render.py),
            # so the bounce coincides with the on-screen ring.
            ddx = proj.sx - t.x
            ddy = proj.sy - (t.y - 4)
            if ddx * ddx + ddy * ddy >= ring_r * ring_r:
                continue
            in_ring_now = True
            if latched:                                 # already bounced this entry
                continue
            harmless = proj.weapon.behavior in wb.HARMLESS
            if harmless and proj.state.get("force_bounced"):
                continue                    # it cannot wear the shield down: bounce once
            proj.state["force_bounced"] = True
            # the reflection NORMAL uses the tank base centre +0xe/+0x10 (x, base y),
            # which the bytes use, not the drawn-ring pivot.
            # (FUN_2a4a_2487.c:24-25): ndx = hit_x - tank_x, ndy = tank_y - hit_y, so
            # up is positive, as it is for the velocity (FUN_2a4a_02f2.c:63).
            ndx = float(proj.sx - t.x)
            ndy = float(t.y - proj.sy)
            ev_x = proj.vx
            ev_y = proj.vy
            # sign-test early-out (:27-75): skip when the shell is already departing
            # on both axes (sign(ndx)==sign(evx) and sign(ndy)==sign(evy)).
            if _sgn(ndx) == _sgn(ev_x) and _sgn(ndy) == _sgn(ev_y):
                proj.state["force_reflect_in_ring"] = True
                continue
            # delta = (vel_ang - normal_ang) * 2.0.  Ground-truth operand order from
            # the FP disasm (SCORCH_FP.EXE): [bp-0x8]=atan2(dy,dx)=normal_ang (0x23497),
            # [bp-0x10]=atan2(vy,vx)=vel_ang (0x234bd), then fld[bp-0x10];fsub[bp-0x8]
            # = vel_ang - normal_ang (0x234c1/0x234c5), *2.0 (0x234c9).  (The Ghidra
            # decompile's "in_ST1 - in_ST0" had the subtrahend order reversed; the
            # bytes give vel-normal, which is the sign that yields a true mirror
            # reflection -cos(2n-phi) rather than the spurious cos(2n-3phi).)
            normal_ang = math.atan2(ndy, ndx)
            vel_ang = math.atan2(ev_y, ev_x)
            delta = (vel_ang - normal_ang) * C.FORCE_REFLECT_ANGLE_K
            cos_d = math.cos(delta)        # FUN_1000_13d1 -> ST2
            sin_d = math.sin(delta)        # FUN_1000_1204 -> ST3
            # exact engine rotation (FUN_2a4a_2487.c:82-84, dVar1 = -e4dc):
            #   e4dc' = sin*(-e4e4) + cos*(-e4dc) = -cos*evx - sin*evy
            #   e4e4' = cos*(-e4e4) - sin*(-e4dc) =  sin*evx - cos*evy
            nevx = (-cos_d * ev_x - sin_d * ev_y) * C.FORCE_REFLECT_RESTITUTION
            nevy = (sin_d * ev_x - cos_d * ev_y) * C.FORCE_REFLECT_RESTITUTION
            proj.vx = nevx
            proj.vy = nevy
            proj.guidance = None           # or it would steer straight back, for ever
            if not harmless:
                damage.shield_chip(t, state=self)      # the ring takes the hit (FUN_4912_04b2)
            proj.state["force_reflect_in_ring"] = True
        if not in_ring_now and latched:    # left every ring -> re-arm
            proj.state["force_reflect_in_ring"] = False

    def _check_collision(self, proj):
        """Walk the segment prev->current; first tank bbox or dirt pixel."""
        x0, y0 = int(proj.prev_px), int(proj.prev_py)
        x1, y1 = proj.sx, proj.sy
        for (x, y) in _bresenham(x0, y0, x1, y1):
            if y >= self.h - 1:
                return ("terrain", None, x, self.h - 2)
            for t in self.tanks:
                if t.alive and t is not proj.owner and \
                        abs(t.x - x) <= t.half_width and 0 <= (t.y - y) <= C.TANK_HIT_HEIGHT:
                    return ("tank", t, x, y)
                # a tank can hit itself only after the shell has left the muzzle
                if t is proj.owner and abs(t.x - x) <= t.half_width and \
                        0 <= (t.y - y) <= C.TANK_HIT_HEIGHT and proj.armed and \
                        math.hypot(x - proj.owner.x, y - (proj.owner.y - 4)) > 16:
                    return ("tank", t, x, y)
            if 0 <= x < self.w and 0 <= y < self.h and self.terrain.is_dirt(x, y):
                return ("terrain", None, x, y)
        return None

    def _resolve_hit(self, proj, hit):
        kind, tank, x, y = hit
        beh = proj.weapon.behavior
        if beh != "bomblet":                # where the Funky Bomb itself fell counts
            self.last_landing = (x, y)
        if kind == "tank":
            if tank.shield_hp > 0 and beh not in wb.HARMLESS:
                # The original swallows the shot here (catalog 11 s.3.2), so that even a
                # Nuke just vanished.  Here the shield takes the direct hit, and then the
                # weapon goes off.  Its blast does not harm this tank a second time.
                self.current_weapon = proj.weapon
                sfx.play("shield_hit", enabled=self.cfg.is_on("SOUND"))
                damage.apply_tank_damage(self, tank, damage.SHIELD_CHIP_FULL)
                self.spared = tank
                try:
                    wb.detonate(self, proj, x, y)
                finally:
                    self.spared = None
                proj.active = False
                return
            if beh == "digger":
                proj.active = False                     # fizzle (no damage)
                sfx.play("fizzle", enabled=self.cfg.is_on("SOUND"))
                return
            if beh in wb.HARMLESS:
                wb.detonate(self, proj, x, y)           # no tank damage by design
                proj.active = False
                return
            # Latch the directly-hit tank (DAT_5f38_e1e4/e1e6, set during the
            # flight; FUN_2a4a_1349.c:105).  The Tosser's turn-end bracket reads
            # it as the forced target (FUN_4b6b_00fe.c:84-93).
            self.direct_hit_tank = tank
            damage.direct_hit(self, tank)               # instakill
            wb.detonate(self, proj, x, y)               # radial + crater
            proj.active = False
        else:  # terrain
            # The roof of a cave: nothing rolls or tunnels there, it goes off at once,
            # and liquids pour out below the rock.
            below = self.terrain.roof_bottom(x, y)
            if below is not None:
                proj.contact = True
                y = below
            # Contact Trigger disables tunnelling/rolling: the shot detonates on
            # first ground contact instead of burrowing or rolling on (DOC L1436).
            if not proj.contact:
                if beh == "roller":
                    wb.start_roller(self, proj, x, y)
                    return
                if beh in ("digger", "sandhog"):
                    wb.start_tunnels(self, proj, x, y)
                    return
            if beh == "tracer":
                proj.active = False
                return
            # A contact-triggered digger/sandhog can't tunnel, so it detonates at
            # the surface: a digger (negative blast = dirt depth) carves a crater;
            # a sandhog detonates as a surface explosive.  (wb._DETONATORS maps
            # both to no-op duds, which assume the tunnelling path ran, so route
            # the contact case explicitly.)
            if proj.contact and beh == "digger":
                r = int(wb.eff_radius(self, proj.weapon))
                self.terrain.carve_circle(x, y, r)
                self.add_explosion(x, y, r, dirt_only=True)
                proj.active = False
                return
            if proj.contact and beh == "sandhog":
                damage.explode(self, x, y, wb.eff_radius(self, proj.weapon))
                proj.active = False
                return
            wb.detonate(self, proj, x, y)
            if beh == "leapfrog" and proj.warheads_left > 1:
                self._leapfrog_hop(proj, x, y, from_roof=below is not None)
            proj.active = False

    def _leapfrog_hop(self, proj, x, y, from_roof=False):
        """Leapfrog: next warhead launches forward from the impact (3 total)."""
        idx = proj.weapon.warheads - proj.warheads_left + 1
        radii = proj.weapon.params.get("radii", [20, 25, 30])
        nxt = physics.launch(proj.owner, self.cfg, proj.weapon,
                             power=350, angle=(60 if proj.vx >= 0 else 120))
        nxt.warheads_left = proj.warheads_left - 1
        nxt.weapon = wb._single_warhead(proj.weapon)
        nxt.weapon.behavior = "leapfrog"
        nxt.weapon.warheads = proj.weapon.warheads
        nxt.weapon.blast = radii[min(idx, len(radii) - 1)]
        nxt.px, nxt.py = float(x), float(y - 4)
        if from_roof:                       # it drops off the roof of a cave
            nxt.py, nxt.vy = float(y + 4), 0.0
        nxt.contact = proj.contact          # carry the contact trigger to the hop
        self.projectiles.append(nxt)

    # ---- settle: dirt collapse + tank fall (catalog 11 sections 2.5, 5) ----
    def _do_settle(self):
        self.terrain.settle(self.cfg, self.rng)
        for t in self.tanks:
            if t.alive:
                self._settle_tank(t)

    def _settle_tank(self, t):
        """One tank's post-blast settle (FUN_2975_048c collapsed to a single
        drop).  Fall damage = 2*pixels (DAT_5f38_5164); a chute deployed for
        this fall negates it.  Fall/squash-faller damage uses the health-direct
        path (FUN_3a16_0fe8 -> apply_fall_damage), so the SHIELD does NOT absorb
        it; the squash VICTIM goes through the shield gate (FUN_2975_048c:65)."""
        if not self.cfg.is_on("FALLING_TANKS"):
            t.y = max(2, self.terrain.column_top(t.x) - 1)
            return
        floor = self.h - 2
        # decide parachute BEFORE moving (predictor runs on the pre-fall position)
        chute = damage.chute_should_deploy(self.terrain, t)
        pixels = 0
        path = [(t.x, t.y)]              # recorded descent, for the parachute replay
        while t.y < floor and not self.terrain.is_supported(t.x, t.y, t.half_width):
            t.y += 1
            pixels += 1
            # Parachute wind-drift (FUN_2975_048c.c:173-214).  The binary's fall
            # loop, gated on the chute flag tank+0xc != 0 (line 175) AND |wind| > 10
            # (line 178), has a round(|wind|)/100 chance per step (FUN_3bf9_048b(100)
            # < round(|wind|), lines 182-183) to drift ONE pixel downwind
            # (local_a = sign(wind), lines 184-189), terrain permitting, then clamps
            # x to [ef42+9, ef3c-9] = [9, w-10] (lines 209-213).  Without a chute the
            # +0xc gate is 0 and the tank falls straight (the prior port behavior).
            if chute and abs(self.cfg.wind) > 10 \
                    and self.rng.pick(100) < round(abs(self.cfg.wind)):
                drift = 1 if self.cfg.wind > 0 else -1
                nx = t.x + drift
                if 9 <= nx <= self.w - 10 and not self.terrain.is_solid(nx, t.y):
                    t.x = nx
            path.append((t.x, t.y))
        if pixels <= 0:
            return
        accum = pixels * C.FALL_DMG_PER_PIXEL
        # landed on an enemy?  BOTH take damage regardless of chute
        # (FUN_2975_048c:57-74): victim accum+50 (shield gate), faller accum/2+10
        # (health direct).
        landed_on = self._tank_under(t)
        if landed_on is not None:
            damage.apply_tank_damage(self, landed_on, accum + C.FALL_ON_ENEMY_VICTIM_BONUS, cause="fall")
            damage.apply_fall_damage(self, t, accum // 2 + C.FALL_ON_ENEMY_FALLER_BASE)
            return
        if chute:
            sfx.play("parachute", enabled=self.cfg.is_on("SOUND"))
            self._announce_defense(t, weapons.SLOT_PARACHUTE)   # "%s activating Parachute"
            if t.inventory[weapons.SLOT_PARACHUTE] > 0:
                t.inventory[weapons.SLOT_PARACHUTE] -= 1   # consume one chute (:40-41)
            if t.parachutes < 1:
                t.parachute_deployed = False               # out of chutes -> passive
            self._start_chute_descent(t, path)             # visual canopy descent (#33)
            return                                         # chute negates fall damage
        damage.apply_fall_damage(self, t, accum)

    def _start_chute_descent(self, t, path):
        """Register a VISUAL-ONLY parachute descent for `t` (#33).  The logical fall
        + chute consumption already happened in _settle_tank (t is at its landed
        position); this replays the recorded descent `path` over time so the player
        SEES the tank drift down under the canopy.  render._draw_tank reads
        t.chute_descent for the on-screen position and draws the canopy; the SETTLE
        phase waits while any descent is active.  No-op for a trivial path."""
        if not path or len(path) < 2:
            return
        t.chute_descent = {"path": path, "i": 0.0}

    def _step_chute_anims(self, dt):
        """Advance each active parachute descent (#33); clear it on reaching the
        landed position.  Visual only -- no logical state changes."""
        for t in self.tanks:
            cd = getattr(t, "chute_descent", None)
            if not cd:
                continue
            cd["i"] += CHUTE_DESCENT_PX_PER_FRAME
            if cd["i"] >= len(cd["path"]) - 1:
                t.chute_descent = None

    def _tank_under(self, faller):
        for t in self.tanks:
            if t is not faller and t.alive and abs(t.x - faller.x) <= t.half_width + 2 \
                    and 0 <= (faller.y - t.y) <= 4:
                return t
        return None

    # ---- visual effects animation ----
    # Explosion animation drives PER TYPE, matching the two explosion paths in the
    # binary that share the FUN_4c70 circle rasterizer but differ in whether they
    # grow it (RECOVERED_ANIMATIONS.md s.2, verified against the decompiles):
    #   GROW  -- the generic explosive / missile / nuke / tank-death family
    #            (FUN_4d1e_0021 -> FUN_4d1e_015a, FUN_3770_041d, FUN_3ef5_029a:96)
    #            wraps the rasterizer in an EXPAND loop (radii 1..R, step 1 if
    #            R<0x28 else 2; FUN_4d1e_015a.c:38-50), then a FLASH phase of 49
    #            frames when R>=0x1f (:57 `for iVar2=1; iVar2<0x32`), then a SHRINK
    #            phase of 25 frames (:75 `for iVar2=0; iVar2<0x19`).
    #   STAMP -- the riot / dirt-charge / funky-flame family (FUN_251b_017f,
    #            FUN_251b_02a7, FUN_35d5_0009) calls FUN_4c70_09ca ONCE at the full
    #            radius (one octant pass, NO frame loop, NO delay) -> an instant
    #            draw+erase.  Held a few frames here so it reads at the port's frame
    #            rate (the binary's single draw persists until its paired erase).
    # The dirt_only puffs (riot spheres, dirt deposits, death debris) are the STAMP
    # set; fireballs from damage.explode are the GROW set.  EXPAND step and the
    # 49/25 phase counts are byte-exact; one frame == one binary radius/phase unit
    # (the port renders one physics step per frame, RECOVERED_ANIMATIONS.md s.intro).
    EXPLO_FLASH_FRAMES = 49          # FUN_4d1e_015a.c:57  for iVar2=1; iVar2<0x32
    EXPLO_SHRINK_FRAMES = 25         # FUN_4d1e_015a.c:75  for iVar2=0; iVar2<0x19
    EXPLO_FLASH_MIN_R = 0x1f         # FUN_4d1e_015a.c:51  flash only when R>=0x1f
    EXPLO_STAMP_HOLD = 3             # port hold for the single-pass stamp (visual)
    NUKE_FLASH_FRAMES = 129          # FUN_3770_041d.c:48  for iVar2=1; iVar2<0x82

    def add_explosion(self, x, y, r, dirt_only=False, nuke=False, colour=None):
        """`colour` is for the Funky Bomb: an RGB that replaces the usual red."""
        r = max(2, int(r))
        # EXPAND step is 1 below 0x28 (40), else 2 (FUN_4d1e_015a.c:38-43).  The nuke
        # engine FUN_3770_041d.c:39 steps by 1 for the whole grow regardless of R.
        step = 1 if (nuke or r < 0x28) else 2
        if nuke:
            style = "nuke"           # FUN_3770_041d: flat-fill grow + 129-frame flash
        elif dirt_only:
            style = "stamp"          # FUN_4c70_09ca single pass (riot/dirt/debris)
        else:
            style = "grow"           # FUN_4d1e_015a ring grow + 49-frame flash
        # nuke ALWAYS flashes (it is the largest blast, well over R>=0x1f);
        # otherwise flash only when R>=0x1f and it is a fireball (not a dirt stamp).
        # A coloured blast lingers too, so that the first one is there when the last ones land.
        flash = nuke or colour is not None or ((not dirt_only) and r >= self.EXPLO_FLASH_MIN_R)
        self.explosions.append({
            "x": int(x), "y": int(y), "maxr": r,
            "style": style,
            "dirt": dirt_only,
            "step": step,
            "flash": flash,
            # phase: 0=expand, 1=flash, 2=shrink, 3=done.  `frame` is the per-phase
            # counter the renderer reads to compute the drawn radius / fade.
            "phase": 0,
            "frame": 0,
            **({"rgb": colour} if colour else {}),
        })

    def add_beam(self, pts):
        self.beams.append({"pts": pts, "frame": 0})

    # ---- plasma ring (FUN_3f76_03bd) ----
    def add_plasma_ring(self, x, y, max_r):
        """Spawn the plasma grow->shrink ring (FUN_3f76_03bd.c:16-23): a 360deg
        turret-independent ring OUTLINE that grows from radius 1 to R-1 (the GROW
        loop `for iVar2=1; iVar2<iVar1`), then erases the same radii back down (the
        SHRINK loop).  One radius per frame, so the lifetime is 2*(R-1) frames.
        Damage/terrain are applied by weapon_behaviors._det_plasma; this is the
        visual sweep only."""
        max_r = max(2, int(max_r))
        self.plasma_rings.append({"x": int(x), "y": int(y), "maxr": max_r,
                                  "r": 1, "dir": 1})

    def _step_plasma_rings(self):
        for ring in self.plasma_rings:
            ring["r"] += ring["dir"]
            if ring["r"] >= ring["maxr"]:            # reached R -> begin shrink
                ring["r"] = ring["maxr"]
                ring["dir"] = -1
        # expire once the shrink has erased back past radius 1
        self.plasma_rings = [r for r in self.plasma_rings if r["r"] >= 1]

    # ---- full-screen palette flash (lightning ground strike / thunder) ----
    def add_flash(self, up_frames, down_frames, rgb=(255, 255, 235), delay=0):
        """Queue a full-screen brightness flash that ramps UP over `up_frames`
        then DOWN over `down_frames`, peaking at `rgb`.  Models the binary's DAC
        palette flash (FUN_480f_0219.c:25-49 ground strike ~30 up/~30 down;
        FUN_480f_0148.c per-flicker ramp).  `delay` holds the flash off for N
        frames so multiple flickers can be staggered (the thunder multi-flicker).
        Additive over the scene."""
        self.flashes.append({"up": max(1, int(up_frames)), "down": max(1, int(down_frames)),
                             "frame": -max(0, int(delay)), "rgb": rgb})

    def _step_flashes(self):
        for f in self.flashes:
            f["frame"] += 1
        # a flash is live while frame in [0, up+down]; negative frame = pending delay
        self.flashes = [f for f in self.flashes if f["frame"] <= f["up"] + f["down"]]

    # ---- tank-death debris fountain (FUN_3ef5_029a.c:60-77) ----
    def add_death_fountain(self, x, y, top, color=15, stride=6, scatter=1):
        """Register the RISING tank-death / retreat ASCENSION tile (FUN_3ef5_029a:
        60-77).  A single 6x5 sprite (data 0x60c3) climbs from the tank (y) UP to
        the top clip (`top` = DAT_5f38_ef40-7 analogue), jittering X by rand(3)-1
        each step (the FUN_3bf9_048b(3)-1 jitter at :62).  `color` is the dying
        tank's palette index -- the sprite BODY renders in the tank's own colour
        (FUN_3ef5_029a.c:28-29 pal202 = tank+0x1c/+0x1e/+0x20); render.
        _draw_death_tiles owns the pixel shape + the fixed-grey cap/neck/edge.
        Advanced per frame in _step_death_fountains so the one tile CLIMBS over
        time; the terrain recomposite erases the prior position, so it ascends with
        no trail -- NOT the old colourless dirt-puff fountain, NOT a tombstone."""
        self.death_fountains.append({
            "col": int(x), "y": int(y), "top": int(top),
            "color": int(color), "stride": int(stride), "scatter": int(scatter),
        })

    def _step_death_fountains(self):
        """Climb each death/retreat tile one step UP toward its top clip, then
        retire it (FUN_3ef5_029a:61 `for iVar6 = tank.y; iVar6 >= ef40-7;
        iVar6 -= ...`).  Each step drifts X by rng.pick(3)-1 in {-1,0,+1} (the
        FUN_3bf9_048b(3)-1 jitter at :62).  The tile itself is drawn by render.
        _draw_death_tiles; this only advances its position (the binary's
        stamp/erase/move loop, :65-77)."""
        for f in self.death_fountains:
            drift = (self.rng.pick(3) - 1) * f["scatter"]      # {-1,0,+1} * width
            f["col"] = max(0, min(self.w - 1, f["col"] + drift))
            f["y"] -= f["stride"]
        self.death_fountains = [f for f in self.death_fountains if f["y"] >= f["top"]]

    # ---- death-throe animations (the FUN_271b_0005 rand(11) roulette, #21) ----
    # Kinds re-anchored to the byte decode (scorch-re/notes_death_throe_roulette.md
    # s.2.4 + the 2026-07-07 case-body disassemblies): ball = case 4 expanding
    # blue-white ball; spiral = case 5 (271b:0543 cos/sin stroke spiral); sparkle
    # = case 6 dissolve shower (25a0:0081); fireworks = case 7 "6 launches +
    # shimmer" (2d4f:0258); sink = case 8; ring = case 9 expanding trig rings;
    # debris = case 10 hull-piece ballistic scatter (49d4:0177 stroke buffer ->
    # 37d2:0392).  The former geyser kind was a misassigned reading and is gone.
    THROE_LIFE = {"ball": 60, "spiral": 46, "sparkle": 46, "ring": 40,
                  "fireworks": 56, "sink": 34, "debris": 50}

    def add_throe(self, kind, x, y, color, life=None):
        """Spawn one death-throe animation of `kind` at (x, y) in palette `color`
        (the dying tank's colour).  Geometry is RECONSTRUCTED to the decoded case
        entries (several case bodies are FP-mangled/undecompiled);
        render._draw_throe_fx draws from `frame`.  `life` overrides THROE_LIFE
        (case 4's rand(6)+5 expansion steps).  fireworks/sparkle carry shimmer
        particles; debris carries chunkier, slower hull fragments."""
        e = {"kind": kind, "x": int(x), "y": int(y), "color": int(color),
             "frame": 0, "life": int(life) if life else self.THROE_LIFE.get(kind, 40)}
        if kind in ("fireworks", "sparkle"):
            parts = []
            for _ in range(36):
                ang = self.rng.pick(360) * math.pi / 180.0
                spd = 1.0 + self.rng.pick(40) / 10.0
                parts.append([float(x), float(y),
                              spd * math.cos(ang), spd * math.sin(ang) - 2.4])
            e["parts"] = parts
        elif kind == "debris":
            # 14 hull fragments on slower ballistic arcs (case 10; count and
            # kinematics RECONSTRUCTED -- 37d2:0392 is FP-mangled).
            parts = []
            for _ in range(14):
                ang = self.rng.pick(360) * math.pi / 180.0
                spd = 0.6 + self.rng.pick(24) / 10.0
                parts.append([float(x), float(y),
                              spd * math.cos(ang), spd * math.sin(ang) - 3.0])
            e["parts"] = parts
        elif kind == "sink":
            self.terrain.carve_circle(int(x), int(y), 11)   # the collapse pit
        self.throe_fx.append(e)

    def _step_throe_fx(self):
        """Advance each death-throe a frame; retire when it outlives its `life`.
        Particle kinds (fireworks/sparkle shimmer, debris hull chunks) fall under
        gravity; the geometric throes (ball/spiral/ring/sink) are computed from
        `frame` in the renderer."""
        for e in self.throe_fx:
            e["frame"] += 1
            if e["kind"] in ("fireworks", "sparkle", "debris"):
                for p in e["parts"]:
                    p[0] += p[2]
                    p[1] += p[3]
                    p[3] += 0.35                  # gravity
        self.throe_fx = [e for e in self.throe_fx if e["frame"] < e["life"]]

    def _step_explosion(self, e):
        """Advance one explosion through expand -> flash -> shrink.  STAMP effects
        skip straight to a short hold then expire (single-pass draw in the binary).
        The nuke style uses the longer 129-frame flash (FUN_3770_041d.c:48) instead
        of the standard 49 (FUN_4d1e_015a.c:57)."""
        e["frame"] += 1
        if e["style"] == "stamp":
            if e["frame"] > self.EXPLO_STAMP_HOLD:
                e["phase"] = 3
            return
        flash_frames = (self.NUKE_FLASH_FRAMES if e["style"] == "nuke"
                        else self.EXPLO_FLASH_FRAMES)
        ph = e["phase"]
        if ph == 0:                                  # EXPAND: radii 1..R by step
            if e["frame"] * e["step"] >= e["maxr"]:
                e["phase"] = 1 if e["flash"] else 2
                e["frame"] = 0
        elif ph == 1:                                # FLASH: 49 (nuke 129) frames at full R
            if e["frame"] >= flash_frames:
                e["phase"] = 2
                e["frame"] = 0
        elif ph == 2:                                # SHRINK: 25-frame fade-out
            if e["frame"] >= self.EXPLO_SHRINK_FRAMES:
                e["phase"] = 3

    def _animate_effects(self):
        self._step_death_fountains()         # rising tank-death debris (emit first)
        for e in self.explosions:
            self._step_explosion(e)
        self.explosions = [e for e in self.explosions if e["phase"] < 3]
        if not self.explosions and not any("arc" in p.state for p in self.projectiles):
            self.arcs = []                   # the Funky Bomb is over
        for b in self.beams:
            b["frame"] += 1
        self.beams = [b for b in self.beams if b["frame"] <= BEAM_FRAMES]
        napalm.step(self)
        self._step_plasma_rings()            # plasma grow->shrink ring sweep
        self._step_throe_fx()                # death-throe animations (#21)
        self._step_death_queue()             # staged death sequences (LAST: observes
                                             # the post-step lists, spawns same-tick)

    def _step_death_queue(self):
        """Advance the staged death FIFO (death.step_queue) and run the game-side
        effects its signals request.  The award + die taunt fire HERE, at corpse
        processing time -- the binary's sweep order (FUN_2a4a_23f8 ->
        FUN_271b_0005 offsets 006d/009a), not at the health-zero instant."""
        snd = self.cfg.is_on("SOUND")
        for sig, payload in death.step_queue(self):
            if sig == "award":
                scoring.award_kill(self, self.current_shooter, payload)
                _line = talk.die_taunt(payload, self.talk, self.rng)
                if _line is not None:
                    talk.set_speech(self, payload, _line, self.talk)
            elif sig == "front":
                # the 40-tick flash (271b:03b5): pulse the victim's palette entry
                self._death_pulse = {"color": int(payload), "frame": 0}
                sfx.play("throe_front", enabled=snd)
            elif sig == "thud":
                sfx.play("throe_thud", enabled=snd)
            elif sig == "blast":
                sfx.play("explosion", enabled=snd, size=payload)
            elif sig == "sink":
                sfx.play("sink", enabled=snd)
            elif sig == "cookoff":
                # the wreck bursts (hull-debris scatter): a small blast report
                sfx.play("explosion", enabled=snd, size=18)
            elif sig == "climb":
                sfx.play("death", enabled=snd)

    def _tick_sky(self):
        """Age the sky-borne transient visuals every frame, regardless of phase:
        lightning can strike at turn start (during AIM), where _animate_effects is
        not driven, so its bolt + screen flash must advance on their own clock."""
        self._step_flashes()                 # full-screen lightning flashes
        self._tick_shield_fades()            # 51-frame shield swatch fades
        hazard.age_bolts(self)               # expire hostile-sky lightning bolts

    # ---- master palette tick (the IRQ0/retrace-rate band animator) ----
    # RATE NOTE: the binary's DAC band uploads are retrace-gated (FUN_4d9b_003b
    # .c:35-42 / FUN_4d9b_00db.c:11-15 spin on IN 0x3da & 8 before each upload),
    # so a band advances at most once per VGA vertical retrace.  In mode 13h that
    # ceiling is the fixed IBM-VGA 70.086 Hz (C.PALETTE_CYCLE_HZ).  The INT 08h
    # ISR (seg 0x4b59) ticks ~3649 Hz and only bumps a counter the main loop polls
    # (verified by disassembling the ISR body @ file 0x41f90: it INC's DAT_5f38_
    # ee78, EOIs, and chains old INT 08h every 200 ticks -> 18.24 Hz; it does NOT
    # touch the DAC).  So the visible band-scroll rate is the retrace rate, and the
    # port advances the cycling bands on a wall-clock accumulator at 70 Hz rather
    # than 1 step/frame (which was 60/s @ 60fps, ~14% slow).  The bands, the
    # one-entry rotate STEP, and the ramp formulas are FACT (cited per band).

    def _tick_palette(self, dt):
        """Advance whichever DAC bands are currently cycling at the VGA retrace
        rate (C.PALETTE_CYCLE_HZ = 70 Hz), accumulated against wall-clock `dt`.

        Phase-stepped bands (sky march, digger trail, firewall shimmer) advance by
        the whole number of 70 Hz steps elapsed this frame; the fractional remainder
        carries in self._pal_accum so the long-run rate is exactly 70 steps/sec
        independent of frame rate.  Level-driven bands (explosion ramp, lightning
        whiten) recompute from live state once per call (idempotent).  Mutating
        state.lut here is the port's equivalent of the ISR-era retrace upload;
        render.py composites through the same LiveLUT."""
        lut = self.lut
        # Convert this frame's dt into a whole number of retrace-rate band steps,
        # carrying the fraction so the rate averages exactly PALETTE_CYCLE_HZ.
        self._pal_accum += dt * C.PALETTE_CYCLE_HZ
        steps = int(self._pal_accum)
        self._pal_accum -= steps

        # 1) Sky band -- STATIC.  The in-game sky does NOT scroll.  The earlier
        #    per-retrace rotation of band 0x78..0x95 was a FABRICATION: nothing in
        #    the binary rotates the sky band (the seg-42c2 builders write the
        #    gradient ONCE; FUN_4d9b_003b uploads the band, it does not roll the
        #    source).  User-confirmed (2026-06-22): the SHADED/gradient sky must be
        #    static.  Reset the band to its seeded gradient base each frame WITHOUT
        #    rolling, so the gradient stays put while the step-3 lightning whiten
        #    remains a non-destructive per-frame overlay that recovers after a strike.
        base_sky = self._lut_base[_pal.SKY_BAND_LO:_pal.SKY_BAND_HI + 1]
        lut.set_band(_pal.SKY_BAND_LO, _pal.SKY_BAND_HI, base_sky)

        # 2) Explosion / nuke fireball band (0xC8..0xEF).  The binary ramps the
        #    band to red (FUN_4d1e_00ae.c:11-17), HOLDS it bright through the
        #    flash (50 missile / 130 nuke frames, FUN_4d1e_015a.c:57 /
        #    FUN_3770_041d.c:48), then cycles it DOWN during the shrink
        #    (FUN_4d1e_015a.c:75).  Drive the band off the hottest live fireball.
        self._tick_explosion_band()

        # 3) Lightning ground-strike: ramp the sky band toward white-hot tracking
        #    the active strike-flash level (FUN_480f_0219.c:26-49 ramps band
        #    0x78,0x1e up then down around the bolt).  The full-screen additive
        #    overlay (_draw_flash) remains; this makes the DAC band itself ramp so
        #    sky-indexed pixels whiten with the strike, matching the binary's path.
        self._tick_lightning_band()

        # 3b) Death-flash pulse (FUN_271b_03b5, file 0x1df65): 40 ticks of the
        #     dying tank's OWN palette register blinking (two video-helper calls
        #     per tick on the colour base) while the rising tone plays.  The
        #     port's analogue: alternate the victim's LUT entry between white
        #     and its base each tick, restore at 40.
        if self._death_pulse is not None:
            p = self._death_pulse
            idx = p["color"]
            base_row = self._lut_base[idx]
            if p["frame"] >= 40:
                lut.set_band(idx, idx, [base_row])
                self._death_pulse = None
            else:
                white = (255, 255, 255)
                lut.set_band(idx, idx, [white if p["frame"] % 2 else base_row])
                p["frame"] += 1

        # 4) Digger/tunneler trail glow cycle (band 0xAF..0xB8).  While a digger
        #    or sandhog is carving, FUN_352c_00c9.c:118 inits the 10-entry cycle
        #    (*ef00)(0xaf,10) and :119-128 steps it (*ef04)(0xaf,10) once per frame
        #    for 200 frames.  start_digger_cycle() (re)arms the 200-frame counter on
        #    each carve; here we rotate the band one entry/frame until it expires,
        #    then restore the at-rest glow ramp.
        self._tick_digger_band(steps)

        # 5) Firewall fire shimmer (band 0xAA,0x14): while a flame wall is active,
        #    cycle flame idx 8-11 + ember 0xE-0x12 + pulse idx 2 at the retrace rate
        #    (FUN_1dbc_0874.c:8-70).  Scaffold (no spawner in the item table).
        self._tick_firewall_band(steps)

    # Explosion/nuke band colours, BYTE-EXACT from FUN_4d1e_00ae.c:11-17: it fills
    # band idx 200..239 via ef08(i, R, 0, 0) -- PURE RED, G=B=0, R ramping 0->0x3f
    # (black -> bright red) then 0x3f->0 (back to black).  There is NO yellow,
    # orange, or white anywhere; the fireball is RED (6-bit 0x3f -> 8-bit 252).  The
    # renderer samples this band (pal[0xDD - r*20/maxr]); the shrink phase darkens
    # it (the DAC cycle-DOWN).  (Prior values faked a white-hot core -> wrong.)
    _EXPLO_HOT_OUTER = (24, 0, 0)        # near-black dark red at the band's low end
    _EXPLO_HOT_INNER = (252, 0, 0)       # bright red (0x3f << 2) at the ring base

    def _tick_explosion_band(self):
        """Load/animate the explosion red band from the live fireballs.

        While any grow/nuke fireball is in its expand or flash phase the band is
        held at the hot ramp; while the hottest such fireball is shrinking the
        band is darkened proportionally (the DAC cycle-down); when no fireball is
        active the band is restored to its build_palette() base."""
        lo, hi = _pal.EXPLO_BAND_LO, _pal.EXPLO_BAND_HI
        ring = C.EXPLOSION_RING_BASE     # 0xDD: the hot end of the on-screen ring
        # pick the controlling fireball: prefer expand/flash (bright), else the
        # least-shrunk shrinking one; ignore dirt stamps (they don't flash).
        bright = None        # an expanding/flashing fireball -> full hot ramp
        dim_t = None         # 0..1 darkening for a shrinking fireball
        for e in self.explosions:
            if e["style"] == "stamp":
                continue
            ph = e["phase"]
            if ph in (0, 1):
                bright = e
                break
            if ph == 2:
                t = min(1.0, e["frame"] / float(self.EXPLO_SHRINK_FRAMES))
                dim_t = t if dim_t is None else min(dim_t, t)
        if bright is not None or dim_t is not None:
            # (re)build the hot ramp: cool red at `lo` rising to white-hot at the
            # ring base 0xDD, the band's bright end the renderer samples first.
            self.lut.reramp_band(lo, ring, self._EXPLO_HOT_OUTER, self._EXPLO_HOT_INNER)
            # the tail 0xDE..0xEF (above the ring base) stays at the inner hot color
            self.lut.reramp_band(ring, hi, self._EXPLO_HOT_INNER, self._EXPLO_HOT_INNER)
            if dim_t is not None and bright is None:
                # cycle the whole band DOWN during shrink: scale toward black.
                f = max(0.0, 1.0 - 0.9 * dim_t)
                band = self.lut.table[lo:hi + 1].astype(np.float32) * f
                self.lut.set_band(lo, hi, band.astype(np.uint8))
            self._explo_band_active = True
        elif self._explo_band_active:
            # no live fireball -> revert the band to its at-rest build_palette ramp.
            self.lut.set_band(lo, hi, self._lut_base[lo:hi + 1])
            self._explo_band_active = False

    def _tick_lightning_band(self):
        """Ramp the sky band toward white-hot per the active strike flash level.

        FUN_480f_0219.c:26-49 ramps band 0x78,0x1e up then down around a ground
        strike.  We read the peak level of any live screen-flash (game.flashes,
        added by hazard.maybe_strike) and blend the sky band's CURRENT entries
        (already rotating from step 1) toward white by that level, so the sky
        whitens and dims with the bolt without freezing the gradient march."""
        flashes = self.flashes
        if not flashes:
            return
        level = 0.0
        for f in flashes:
            fr = f["frame"]
            if fr < 0:                       # still in its stagger delay
                continue
            up, down = f["up"], f["down"]
            lv = fr / float(up) if fr <= up else max(0.0, 1.0 - (fr - up) / float(down))
            level = max(level, lv)
        if level <= 0.0:
            return
        lo, hi = _pal.LIGHTNING_BAND_LO, _pal.LIGHTNING_BAND_HI
        white = np.array((255, 255, 255), dtype=np.float32)
        cur = self.lut.table[lo:hi + 1].astype(np.float32)
        blended = cur * (1.0 - level) + white[None, :] * level
        self.lut.set_band(lo, hi, np.clip(blended, 0, 255).astype(np.uint8))

    # Digger/tunneler trail cycle length (FUN_352c_00c9.c:119 `for iVar2=0;
    # iVar2<200`): 200 frames of (*ef04)(0xaf,10) rotation after a carve.
    DIGGER_CYCLE_FRAMES = 200          # 0xc8 (FUN_352c_00c9.c:119)

    def start_digger_cycle(self):
        """Arm the 200-frame digger trail glow cycle.  Nothing calls this any more:
        the glow was a guess, and it held up the next turn for three seconds."""
        self._digger_cycle = self.DIGGER_CYCLE_FRAMES

    def _tick_digger_band(self, steps=1):
        """Rotate the 0xAF trail band at the retrace rate (`steps` entries this
        frame) while the cycle is armed, then restore the at-rest glow ramp.
        Mirrors the (*ef04)(0xaf,10) step (one-entry rotate + retrace upload,
        FUN_4d9b_003b.c:22-33) run 200 times (FUN_352c_00c9.c:119-128).  The cycle
        LIFETIME (_digger_cycle) is a frame-count budget (the decompile's 200-iter
        loop) and decrements per frame; only the visible rotation phase is paced at
        70 Hz."""
        lo, hi = _pal.DIGGER_BAND_LO, _pal.DIGGER_BAND_HI
        n = hi - lo + 1
        if self._digger_cycle > 0:
            self._digger_step = (self._digger_step + steps) % n
            base = self._lut_base[lo:hi + 1]
            self.lut.set_band(lo, hi, np.roll(base, self._digger_step, axis=0))
            self._digger_cycle -= 1
            if self._digger_cycle == 0:                # expired: retire the trail
                self.lut.set_band(lo, hi, base)        # LUT back to glow base
                self._digger_step = 0
                # sweep the 0xAF trail pixels out of the terrain plane so the bore
                # reads as empty sky, not a static solid glow band (FUN_352c_00c9
                # .c:143-152 restores the carved columns via the background).
                self.terrain.clear_index_band(lo, hi)

    # Firewall flame-wall lifetime (RECONSTRUCTED: the binary holds the wall while
    # its modal/effect is up and the idle hook pumps FUN_1dbc_0874; the port ages
    # it on a fixed budget since no item drives the duration).
    FIREWALL_FRAMES = 120

    def add_firewall(self, x, top_y, bottom_y):
        """Spawn a vertical flame wall at column `x` spanning rows [top_y,
        bottom_y].  SCAFFOLD entry for the firewall fire shimmer (FUN_1dbc_0874):
        no recovered weapon spawns one (the byte-exact 48-item table has no
        Firewall slot), so this is the test/extension hook -- render._draw_firewall
        draws the wall through the cycling flame band, and _tick_firewall_band
        animates the palette while any wall is alive.  FLAGGED: a full firewall
        weapon needs an Item + detonator (ignite terrain, burn tanks in the
        column) the item table does not carry."""
        self.firewalls.append({"x": int(x), "y0": int(min(top_y, bottom_y)),
                               "y1": int(max(top_y, bottom_y)), "frame": 0})
        # prime the flame/ember slots immediately so a fresh wall reads as fire
        # from frame 0 (the binary's idx 8-11 hold flame-table colors throughout;
        # otherwise the EGA defaults in 8-11 flash for the first 8 ticks before the
        # `ec & 7 == 0` flame step lands).
        _pal.firewall_apply(self.lut, 0)
        self._firewall_band_active = True

    def _tick_firewall_band(self, steps=1):
        """Animate the firewall palette (flame 8-11, ember 0xE-0x12, pulse idx 2)
        at the retrace rate while any flame wall is alive, then restore those slots.
        Mirrors FUN_1dbc_0874.c:8-70 (palette.firewall_apply); ages the walls.  The
        shimmer counter advances by `steps` (70 Hz-paced); firewall_apply folds it
        over [0,100] internally, so we wrap the stored value at 101 to match."""
        if self.firewalls:
            self._firewall_counter += steps            # DAT_5f38_00ec++ (:6), retrace-paced
            if self._firewall_counter > 100:           # :7 wrap at 100
                self._firewall_counter %= 101
            _pal.firewall_apply(self.lut, self._firewall_counter)
            self._firewall_band_active = True
            for fw in self.firewalls:
                fw["frame"] += 1
            self.firewalls = [fw for fw in self.firewalls
                              if fw["frame"] <= self.FIREWALL_FRAMES]
        elif self._firewall_band_active:
            # no live wall -> restore the firewall slots to their build_palette base
            for idx in (_pal.FIREWALL_PULSE_IDX,):
                self.lut.set_index(idx, self._lut_base[idx])
            self.lut.set_band(_pal.FIREWALL_FLAME_LO, _pal.FIREWALL_FLAME_HI,
                              self._lut_base[_pal.FIREWALL_FLAME_LO:_pal.FIREWALL_FLAME_HI + 1])
            self.lut.set_band(_pal.FIREWALL_EMBER_LO, _pal.FIREWALL_EMBER_HI,
                              self._lut_base[_pal.FIREWALL_EMBER_LO:_pal.FIREWALL_EMBER_HI + 1])
            self._firewall_band_active = False

    def on_tank_destroyed(self, victim, weapon=None):
        """A tank died: stage its KILL ROULETTE throe (FUN_271b_0005).

        `weapon` (the killing weapon Item) is threaded from damage.kill_tank for
        call-site compatibility; the roulette does not use it (the killing
        shot's own explosion already happened, and the throe REPLACES the old
        uniform weapon-radius "grave blast")."""
        # Enqueue ONLY: the kill roulette (award, taunt, roll, case FX) runs when
        # the queue PROCESSES this corpse -- the binary's dead-tank-sweep order
        # (FUN_2a4a_23f8 -> FUN_271b_0005; notes_death_throe_roulette.md s.2-3).
        # The ("award", tank) signal from death.step_queue drives the award and
        # the die taunt in _step_death_queue below.
        death.death_sequence(self, victim, weapon)

    # --------------------------------------------------------------- round end
    def _end_round(self):
        scoring.survival_award(self)
        # Victory fanfare (FUN_352c_00c9.c:90-119 rising sweep) on the winner path:
        # a round that ends with a surviving tank has a winner.  A mutual-kill
        # round (no survivor) ends with no winner, so no fanfare.
        if any(t.alive for t in self.tanks):
            sfx.play("victory", enabled=self.cfg.is_on("SOUND"))
        self.round_index += 1
        self.ranking = scoring.rank(self)
        self.phase = ROUND_END

    def finish_round(self):
        """End the round now, between turns; every living tank has survived it."""
        self._end_round()

    def mass_kill(self):
        """System Menu -> Mass Kill (SCORCH.DOC:L1461-1469): kill EVERY tank, split
        the round's survival pool EQUALLY across all tanks with NO win/survival
        credit (no win_counter++), then end the round.  Distinct from
        scoring.survival_award, which credits only survivors.  Wired from the
        System Menu (ingame.do_mass_kill -> main App._act 'mass_kill')."""
        n = len(self.tanks)
        if n == 0:
            return
        pool = (n * C.SCORE_SURVIVAL_BASIC_PER if self.cfg.scoring == C.SCORING_BASIC
                else C.SCORE_SURVIVAL_STD)
        share = pool // n
        for t in self.tanks:
            t.alive = False
            t.health = 0
            t.score += share                       # equal split, NO win_counter++
            t.cash = max(0, t.cash + share)         # awards feed cash too (RECOVERED_CASH.md)
        self.round_index += 1
        self.ranking = scoring.rank(self)
        self.phase = ROUND_END

    def proceed_after_round(self):
        """Called by main after the rankings screen: shop, then next round or end."""
        if self.round_index >= self.cfg.MAXROUNDS:
            self.winner = self.ranking[0] if self.ranking else None
            self.phase = GAME_OVER
            return
        # post-round economy: interest, annuity, market, AI buys
        self.economy.accrue_interest(self.tanks)
        # Annuity remaining-rounds N (FUN_1dbc_0105.c:19): the binary passes
        # (DAT_5f38_5160 - DAT_5f38_e342) - 1 = MAXROUNDS - round - 1.  round_index
        # is post-incremented in _end_round, matching e342's post-increment before
        # the annuity call (FUN_33a1_05ee:48 -> FUN_3cc4_0983:319), so the -1 is
        # required to match the binary's count (was off by one).
        self.economy.update_repeated_use(self.cfg.MAXROUNDS - self.round_index - 1)
        self.economy.market_update(len(self.tanks))
        self.phase = SHOP

    def run_ai_buys(self):
        for t in self.tanks:
            if t.ai_class != C.AI_HUMAN:
                ai.buy(self, t)

    def begin_next_round(self):
        self.start_round()


def _sgn(v):
    """Three-way sign (-1/0/+1), matching the binary's <0 / ==0 / >0 ladders
    in the FUN_2a4a_2487 deflect early-out (e.g. .c:27-37)."""
    return (v > 0) - (v < 0)


def _bresenham(x0, y0, x1, y1):
    """Integer line walk (the flight-path tracer FUN_271b_0733)."""
    pts = []
    dx = abs(x1 - x0)
    dy = -abs(y1 - y0)
    sx = 1 if x0 < x1 else -1
    sy = 1 if y0 < y1 else -1
    err = dx + dy
    x, y = x0, y0
    limit = dx - dy + 2
    while limit >= 0:
        pts.append((x, y))
        if x == x1 and y == y1:
            break
        e2 = 2 * err
        if e2 >= dy:
            err += dy
            x += sx
        if e2 <= dx:
            err += dx
            y += sy
        limit -= 1
    return pts
