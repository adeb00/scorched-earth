"""Projectile and Tank/Player models.

These mirror the recovered struct layouts (projectile stride 0x6c, tank stride
0xca).  The original field offsets are kept in comments for traceability; the
Python uses named attributes.  NOTE: the catalog tank+0xa2 collision is RESOLVED
(VERIFY_FIXES.md / RECOVERED_CASH.md): +0xa2/+0xa4 is HEALTH (the direct-hit
instakill reads it as current HP; +0xa6 is its max).  Spendable CASH is the
separate object at +0xbe.  The catalog-08 "cash @ +0xa2" label was the error.
"""
from . import constants as C
from . import weapons


class Projectile:
    """Object array DAT_5f38_ceb8 entry (stride 0x6c)."""

    __slots__ = (
        "vx", "vy", "px", "py", "sx", "sy", "prev_px", "prev_py",
        "saved_vx", "saved_vy", "weapon", "weapon_type", "owner",
        "owner_index", "active", "mode", "flags", "bounce_energy",
        "bounce_count", "spring_armed", "warheads_left", "guidance", "target",
        "state", "trail", "armed", "split_done", "contact",
    )

    def __init__(self, owner, weapon, px, py, vx, vy):
        self.vx = float(vx)              # +0x04
        self.vy = float(vy)              # +0x0c
        self.px = float(px)              # +0x14
        self.py = float(py)              # +0x1c
        self.sx = int(round(px))         # +0x00 (FUN_1000_14df rounding)
        self.sy = int(round(py))         # +0x02
        self.prev_px = self.px
        self.prev_py = self.py
        self.saved_vx = self.vx          # DAT_5f38_e4dc pre-bounce vx (FUN_2a4a_0b1f.c:70)
        self.saved_vy = self.vy          # DAT_5f38_e4e4 pre-bounce vy (FUN_2a4a_0b1f.c:71)
        self.weapon = weapon
        self.weapon_type = weapon.idx    # +0x26
        self.owner = owner
        self.owner_index = owner.player_index if owner else -1
        self.active = True               # +0x3c
        self.mode = 0                    # +0x4a (1 = stuck/landed)
        self.flags = 0                   # +0x3a (bit0 = dirt/riot blast)
        self.bounce_energy = C.BOUNCE_ENERGY  # +0x32 (seed 0.8, DAT_5f38_1d24)
        self.bounce_count = 0            # +0x30 wall-bounce counter (FUN_2a4a_0763.c:87)
        self.spring_armed = False        # DAT_5f38_1c7a spring-catapult flag
        self.warheads_left = weapon.warheads  # multi-warhead counter (+0x2e analog)
        self.guidance = None             # +0x4c predicate analog
        self.target = None
        self.state = {}                  # behavior scratch (rollers/diggers/etc.)
        self.trail = []                  # TRACE / smoke-tracer path
        self.armed = True                # self-hit / muzzle-clearance gate
        self.split_done = False          # MIRV apogee split latch
        # Contact Trigger (+0x4a == 0xffff in the original): this shot detonates on
        # FIRST contact, disabling tunnelling for it (DOC L1436 "equivalent to
        # turning off the Tunneling option").  One trigger covers all MIRV
        # warheads, so children inherit it.  Default off.
        self.contact = False


class Tank:
    """Player struct array entry (stride 0xca)."""

    def __init__(self, player_index, name, ai_class=0, team_id=0, tank_icon=0):
        self.player_index = player_index   # +0xa0
        self.name = name
        self.ai_class = ai_class           # +0x22 (0 = human)
        self.reveal_type = ai_class - 1 if ai_class else -1  # +0x24
        self.team_id = team_id             # +0x30
        self.color = 0                     # palette index, set at placement
        # chosen tank-icon index (Tank Init Panel icon strip, SCORCH.DOC:L332-347).
        # Icons without wheels/treads are fixed emplacements: immobile, no fuel.
        self.tank_icon = tank_icon
        self.mobile = True                 # set False for a wheelless icon

        # kinematics / placement
        self.x = 0                         # +0x0e screen X (center)
        self.y = 0                         # +0x10 screen Y (base)
        self.half_width = 7                # +0x08
        self.angle = 45                    # +0x32 firing angle (deg, 0=E,90=up,180=W)
        self.power = 500                   # +0x34 firing power (0..1000)

        # health / life
        self.health = C.TANK_DEFAULT_HEALTH  # tank+0xa2 (energy/health 0..100)
        self.alive = True                  # +0x18 (in-play flag)

        # defenses
        self.shield_hp = 0                 # +0x96
        self.shield_item = 0               # active shield slot (0 = none)
        self.shield_push = False
        self.shield_deflect = False
        self.shield_laserproof = False
        self.shield_failproof = False
        self.parachute_deployed = True     # +0x28 (default deployed)
        self.parachute_threshold = C.PARACHUTE_THRESHOLD_DEFAULT  # +0x2c (=5)
        self.chute_up = 0                  # +0x0c (chute up THIS fall)
        self.contact_trigger = False       # one-shot detonate-on-contact
        self.selected_guidance = None      # resets to None after firing
        self.guidance_target = None        # +0xae/+0xb0 chosen target tank (Choose Target)
        self.guidance_target_pt = None     # +0x3a/+0x3c stored click point (x,y)

        # economy
        self.cash = 0                      # +0xbe spendable cash (VERIFY_FIXES.md 1f)
        self.cash_ceiling = 0              # DEAD: was +0xa6 (health-max) misread as a cash
        #   cap; economy.credit no longer clamps to it.  Kept only for savegame compat.
        self.inventory = [0] * weapons.NUM_ITEMS  # per-item counts (*(tank+0xb2))
        self.inventory[weapons.SLOT_BABY_MISSILE] = 99  # FUN_3a16_0320.c:31 seeds
        #   slot 0 = 99 unconditionally at every tank init; the "unlimited" Baby
        #   Missile is a live, decrementing count (not a sentinel) -- see consume().
        self.selected_weapon = 0           # current weapon slot
        # fuel: +0xaa = the tenths-of-a-tank REMAINDER counter (FUN_3a16_0718).
        # Total fuel units = inventory[SLOT_FUEL]*10 + fuel_remainder, the
        # net-worth form of FUN_3a16_06e9 (catalog 20_inventory_ab.md:141).  Seeded
        # at 0; a set inventory of N Fuel Tanks is therefore N*10 units with no
        # separate round-seed.  movement.move_tank spends this; see movement.py.
        self.fuel_remainder = 0            # +0xaa (live spend counter)

        # scoring / stats
        self.score = 0                     # +0xac cumulative score
        self.win_counter = 0               # +0x94 rounds-survived
        self.hits_this_round = {}          # +0x52[attacker]
        self.hits_career = {}              # +0x66[attacker] (persists match)

        # fall state (indexed-by-player arrays in the original)
        self.fall_accum = 0                # DAT_5f38_ce80[player]
        self.falling = False

        # AI scratch
        self.ai_tries = 0                  # +0x38 ranging attempt counter
        self.ai_saved_tactic = None        # +0x8e delegated tactic (Chooser/Cyborg)

    # ----- baby missiles are unlimited (manual L1043) -----
    def has_ammo(self, slot):
        # Slot 0 is never "out": the binary's weapon-select fallback always lands
        # on it and refills to 99 (FUN_38b5_145b.c:18), so it is always firable.
        if slot == weapons.SLOT_BABY_MISSILE:
            return True
        return self.inventory[slot] > 0

    def consume(self, slot):
        if slot == weapons.SLOT_BABY_MISSILE:
            # The binary holds slot 0 as a live count: fire decrements it, and the
            # weapon-select fallback tops it back to 99 when it would empty (seed
            # FUN_3a16_0320.c:31 = 99; refill FUN_38b5_145b.c:18 = 99).  Collapse
            # that to a zero-crossing refill so the HUD shows a count ticking down
            # and snapping back to 99 -- never a "--" sentinel, never a stuck 0.
            # INTERP: the original briefly shows 0 between the depleting shot and
            # the next select; the port refills one shot earlier (1 -> 99).  The
            # divergence is a single frame at the floor.
            self.inventory[slot] = self.inventory[slot] - 1 if self.inventory[slot] > 1 else 99
            return
        if self.inventory[slot] > 0:
            self.inventory[slot] -= 1

    @property
    def fuel(self):
        """Total fuel units available = inventory[SLOT_FUEL]*10 + remainder
        (FUN_3a16_06e9 net-worth form; see fuel_remainder above)."""
        return self.inventory[weapons.SLOT_FUEL] * 10 + self.fuel_remainder

    @property
    def parachutes(self):
        return self.inventory[weapons.SLOT_PARACHUTE]

    @property
    def batteries(self):
        return self.inventory[weapons.SLOT_BATTERY]
