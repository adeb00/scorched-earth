"""structs.py -- ABI-faithful struct layouts for the Scorched Earth v1.5 port.

Every class below reproduces a recovered C/C++ object at its EXACT byte offsets.
Field NAMES are ours; the trailing comment on each field is the recovered byte
offset and the source catalog/decompile it was read from. A ported FUN_<seg>_<off>
function MUST access struct state only through these named attributes so the
offset semantics stay centralized here (change an offset in one place, not 1190).

Sources (scorch-re/):
  - Projectile (stride 0x6c):  catalog 10 s.0 (kinematic map), 11 s.0,
                               FUN_2a4a_0763.c (spawn writes), FUN_2a4a_0b1f.c.
  - Tank/player (stride 0xca): catalog 11 s.0, 13 s.5, 08 s.2, 14 s.4.3,
                               FUN_3a16_0245.c / _0320.c (init), FUN_3a16_0fe8.c.
  - Item record (stride 0x34): catalog 08 s.1, 13 s.4, MECHANICS.md.
  - Team record (stride 0x16): catalog 13 s.2.3/2.4, FUN_4098_0459.c:19,
                               FUN_4a4c_0de6.c.

Data-segment provenance: globals are DAT_5f38_<off>; file_off = 0x55d80 + <off>.

INTEGER vs DOUBLE: fields tagged "(double)" / "(dbl)" are IEEE-754 float64 in the
FP-decoded C (Borland's INT 0x34-0x3B FP-emu escapes were patched to real x87).
All other numeric fields are 16-bit ints unless tagged "long" (32-bit). See ABI.md.

CONTRADICTION FLAGGED -- Tank +0xa2 cash-vs-health:
  catalog 08 s.2 calls player+0xa2 the 32-bit CASH accumulator (lo +0xa2, hi +0xa4),
  with the cash CEILING at +0xa6/+0xa8 (= INITIAL_CASH, never raised).
  catalog 11 s.0 ALSO lists tank+0xa2/+0xa4 as the "health/energy 32-bit accumulator"
  and FUN_4d1e_0021.c:16-25 reads *(tank+0xa2) as the damage amount for a direct hit
  ("removes the tank's full remaining health").
  These cannot both be the same 32-bit slot. This Tank class models BOTH a `cash`
  quantity and a `health` quantity and deliberately keeps them as SEPARATE attributes
  so a porting agent picks the correct one per call site; see Tank.__init__ note.
  Resolution is owed to the user (see the returned summary). Until resolved, treat
  the economy code (08) and the damage code (11) as referring to DIFFERENT fields and
  do NOT alias them.
"""

from __future__ import annotations

# ---------------------------------------------------------------------------
# Recovered strides (bytes). Load-bearing: array indexing uses these.
# ---------------------------------------------------------------------------
PROJECTILE_STRIDE = 0x6C   # 108 bytes (catalog 10 s.0; MECHANICS.md "Projectile model")
TANK_STRIDE       = 0xCA   # 202 bytes = 0x65 words (catalog 08 s.2, 11 s.0)
ITEM_STRIDE       = 0x34   # 52 bytes  = 0x1a words (catalog 08 s.1)
TEAM_STRIDE       = 0x16   # 22 bytes  = 0xb words  (catalog 13: e1ec stride 0xb words)


class Projectile:
    """In-flight warhead / effect object. Array base = DAT_5f38_ceb8;
    slot count = DAT_5f38_1c7c; in-motion count = DAT_5f38_1c78.
    Indexed as ceb8 + slot*0x6c (FUN_2a4a_0763.c:44, FUN_2a4a_0b1f.c).

    Per-step integration (FUN_2a4a_0b1f): clamp speed -> px+=vx*dt, py-=vy*dt
    -> drag -> vy-=G_step, vx+=W_step. screen-Y grows downward, so vy>0 = up.
    """

    def __init__(self) -> None:
        # --- kinematics (catalog 10 s.0, confirmed FUN_2a4a_0763.c:44-47) ---
        self.sx = 0          # +0x00 int   integer screen X (round of px, FUN_1000_14df)
        self.sy = 0          # +0x02 int   integer screen Y
        self.vx = 0.0        # +0x04 dbl   X velocity   (catalog 10 s.0)
        self.vy = 0.0        # +0x0c dbl   Y velocity   (catalog 10 s.0)
        self.px = 0.0        # +0x14 dbl   X position   (seeded from launch X)
        self.py = 0.0        # +0x1c dbl   Y position   (seeded from launch Y)
        # --- type / behavior ---
        self.weapon_type = 0  # +0x26 int  weapon-type id (FUN_2a4a_0763.c:53 = param_2;
        #                                  indexes weapon table DAT_5f38_1200 / 0x120a)
        self.bounce_energy = 0.0  # +0x32 dbl per-object bounce-energy scratch
        #                                  (seeded DAT_5f38_1d24 = 0.8, FUN_2a4a_0763.c:86)
        self.flags = 0       # +0x3a int   flags; bit0 = dirt/riot blast (catalog 11 s.0)
        #                                  set from firing tank +0x3a (FUN_2a4a_0763.c:85)
        self.active = 0      # +0x3c int   active flag (0 = dead slot); FUN_2a4a_0763.c:48=1
        # firing-tank back-reference copied at spawn (FUN_2a4a_0763.c:67-68):
        self.owner_x = 0     # +0x44 int   <- firing tank +0x3a (target/owner x scratch)
        self.owner_y = 0     # +0x46 int   <- firing tank +0x3c
        self.mode = 0        # +0x4a int   object mode; ==1 "stuck/landed" special
        #                                  (0/1/0xffff, FUN_2a4a_0763.c:106-109)
        # callback far-pointers (per-object). In Python these hold a callable or None;
        # the original stored a seg:off far-ptr (offset word at +0x4c/+0x50, seg at
        # +0x4e/+0x52). See ABI.md "far-pointer fields".
        self.guidance_cb = None   # +0x4c  MOVE/guidance predicate (catalog 10 s.1).
        #                                  0 for ordinary shells; the DAT_5f38_d552 weapon
        #                                  class gets far-ptr 5f38:00cf (seek handler).
        self.collision_cb = None  # +0x50  COLLISION/impact callback; wired per-weapon
        #                                  from DAT_5f38_1206 (FUN_2a4a_02f2.c:104-108).


class Tank:
    """Player/tank record (also called the player struct). Stride 0xca.
    Full-struct pointer = index*0xca - 0x2a98 (DS-relative; catalog 11 s.0).
    The scalar 'alive' mirror view is DAT_5f38_d580[index*0x65] (word stride 0x65);
    the iterator FUN_3a16_1648 ties the two addressings. Current shooter far-ptr is
    DAT_5f38_5182.

    Per-attacker hit-counter ARRAYS live inline in the struct: +0x52[] (this round)
    and +0x66[] (career), each indexed by the attacker's player index (catalog 14 s.4).
    """

    def __init__(self, max_players: int = 10) -> None:
        # --- geometry / placement (catalog 11 s.0; FUN_2975_048c.c) ---
        self.half_width = 0   # +0x08 int   tank half-width (footprint scan radius)
        self.chute_up = 0     # +0x0c int   "parachute up THIS fall" flag (zeros fall dmg)
        self.x = 0            # +0x0e int   tank X (settle-time integer coords)
        self.y = 0            # +0x10 int   tank Y
        self.alive = 0        # +0x18 int   active / in-play / needs-redraw (turn loop
        #                                  skips when 0; FUN_33a1_06eb.c:38). Mirror:
        #                                  DAT_5f38_d580[i*0x65] (catalog 11 s.0).
        self.screen_x = 0     # +0x1a int   screen X (status/sound anchor)
        self.class_id = 0     # +0x22 int   AI class id; 0 = human, 1..8 = AI type
        #                                  (= menu name index + 1; FUN_3014_10bd.c:67).
        #                                  Indexes AI vtable: base 0x260 + class*0x10.
        self.reveal_type = 0  # +0x24 int   name index for end-game "reveal"; Unknown
        #                                  sets it -2 to stay hidden (FUN_3014_10bd.c:70-76)
        self.parachute_deployed = 0  # +0x28 int  DEPLOYED(1)/PASSIVE(0); 'p' toggles
        #                                  (FUN_27a8_11d5.c:18-22; init 0 FUN_3a16_0320:23)
        self.chute_threshold = 5     # +0x2c int  parachute safety threshold (default 5;
        #                                  FUN_3a16_0320.c:24). Deploy iff threshold < pred dmg.
        self.team_id = 0      # +0x30 int   team id; round-end + friendly-fire test;
        #                                  also indexes team record e1ec (FUN_4098_0459.c:19).
        self.ai_angle = 0     # +0x32 int   AI turret angle scratch (FUN_4b6b_0007.c:19)
        self.ai_power = 0     # +0x34 int   AI power scratch (FUN_4b6b_0007.c:28)
        self.ai_tries = 0     # +0x38 int   AI ranging attempt counter (Poolshark caps at 4,
        #                                  FUN_415d_0241.c; reset on give-up)
        # per-attacker hit counters (inline arrays indexed by attacker player index):
        self.hits_round = [0] * max_players   # +0x52[]  hits taken this round per attacker
        #                                  (FUN_3a16_0fe8.c:51-53 +=1; reset FUN_3a16_0320:41)
        self.hits_career = [0] * max_players  # +0x66[]  career hits per attacker
        #                                  (FUN_3a16_0fe8.c:54-57 +=1; persists the match)
        self.saved_tactic = None  # +0x8e  far-ptr to chosen tactic's vtable record
        #                                  (Chooser/Shooter/Cyborg delegation; +0x90 = seg;
        #                                  FUN_2132_00f0.c:17-20). Holds a vtable-record ref.
        self.win_counter = 0  # +0x94 int   rounds-survived / win counter shown on rankings
        #                                  (FUN_4098_00f3 +=1; = DAT_5f38_d614[i*0x65]).
        self.shield_hp = 0    # +0x96 int   shield strength HP. D<S absorbs (S-=D);
        #                                  D>=S destroys shield, D-S overflows to health
        #                                  (FUN_4191_0034.c:15-57). Also the active-shield id
        #                                  view DAT_5f38_d5fe (0 = none; catalog 14 s.4.3).
        self.player_index = 0  # +0xa0 int  player index (own slot). Also the team/owner key
        #                                  for the friendly-fire test (FUN_3a16_198d compares
        #                                  *(p+0xa0)). catalog 11 s.0 + 13 s.5.
        # --- +0xa2 AMBIGUITY: model BOTH (see module docstring) ---
        self.health = 0       # +0xa2 long  DAMAGE view: live health/energy accumulator
        #                                  (lo +0xa2, hi +0xa4). Direct hit applies *(+0xa2)
        #                                  as damage = instant kill (FUN_4d1e_0021.c:16-25).
        #                                  [catalog 11 s.0]  *** see flag ***
        self.cash = 0         # +0xa2 long  ECONOMY view: per-player cash (lo +0xa2, hi +0xa4),
        #                                  init = INITIAL_CASH (FUN_3a16_0245.c:18-23).
        #                                  [catalog 08 s.2]  *** see flag: aliases +0xa2 with
        #                                  health above; kept separate deliberately. ***
        self.cash_ceiling = 0  # +0xa6 long max-cash ceiling (lo +0xa6, hi +0xa8) = INITIAL_CASH;
        #                                  credits clamp to it; never raised (08 s.2). Also the
        #                                  cash-gauge full-scale (FUN_3a16_0b03).
        self.score = 0        # +0xac int   cumulative SCORE (BASIC/STANDARD ranking key;
        #                                  init 0 FUN_3a16_0320:27; comparator FUN_3a16_0c71).
        self.inventory_ptr = None  # +0xb2  far-ptr to per-tank item-count array, item-indexed
        #                                  (FUN_1dbc_0364.c:21 reads *(+0xb2)[item]; cap 99).
        #                                  In Python: a list[int] of length DAT_5f38_1bb6 (48).
        self.shield_type = 0  # +0xc6 long  active shield's type bits (FUN_4191_0004.c:14,
        #                                  read as undefined4). 0 = none.


class Item:
    """Equipment / weapon-table record. Array base = DAT_5f38_1200, stride 0x34.
    Indexed as ((u16*)&DAT_5f38_1200)[i*0x1a]  ==  i*0x34 bytes (catalog 08 s.1,
    11 s.0). Field-global names below are the DAT_5f38_<off> for record index 0;
    the per-record byte offset is the trailing comment.

    Handler dispatch (MECHANICS.md, catalog 11 s.0): on terrain impact the engine
    runs *(weapon_type*0x1a + 0x1200) = the +0x00 handler word; the per-projectile
    collision callback is copied from +0x06 (0x1206) to projectile +0x50; chained
    secondary handler is +0x0a (0x120a).
    """

    def __init__(self) -> None:
        self.handler = None   # 11f6/11f8  -4/-2  far-ptr behaviour handler (offset, segment).
        #                                  Installed by FUN_26b3_03d5 from table 1f90..206a.
        #                                  NOTE: stored 4 bytes BEFORE the cost field; the
        #                                  record base for indexing is the cost field (+0x00).
        self.cost = 0         # 11fa  +0x00  u16  base cost template (dollars), immutable.
        #                                  Copied to live price 1210 at reset (FUN_34e0_000a:17).
        self.bundle = 0       # 11fc  +0x02  u16  bundle size (units per purchase). Added to
        #                                  inventory on buy (FUN_1dbc_0364.c:42).
        self.arms = 0         # 11fe  +0x04  u16  arms-level requirement. Buyable iff arms<=ARMS
        #                                  (FUN_26b3_00a4.c:52).
        self.blast_radius = 0  # 1204 +0x04? signed blast radius / dirt depth (negative = dirt
        #                                  removal). MECHANICS.md addenda: Baby Missile 10 ...
        #                                  Nuke 75; DIGGER tunnel -10/-20/-35. (Field +0x04 in
        #                                  the raw dump per 11 s.1.1 "+0x04 base R".)
        self.eff_radius = 0   # 120e  +0x0e  effective/scaled radius, populated at round setup
        #                                  (FUN_33a1_1061 copies +0x04->+0x0e, then *DAT_5f38_50da
        #                                  at draw/damage time). catalog 11 s.1.1.
        self.price = 0        # 1210/1212 +0x16  long  CURRENT (live, charged) price
        #                                  (lo 1210 + hi 1212). Float-market / annuity update it.
        self.demand = 0       # 1214  +0x1a  u16  buy/demand tally since last round
        #                                  (FUN_1dbc_0364.c:38 ++ on buy; drives FREE_MARKET).
        self.avail = 0        # 1216  +0x1c  u16  available-at-current-arms flag (1/0)
        #                                  (FUN_26b3_00a4.c:52-57).
        self.nobuy = 0        # 1218  +0x1e  u16  consecutive no-buy round counter
        #                                  (FUN_34e0_035e.c:17-23).
        self.ema_ratio = 0.1  # 121a  +0x20  dbl  FREE_MARKET price-ratio EMA accumulator
        #                                  (reset to 0.1 = DAT_5f38_5268; persisted in .mkt).
        self.ema_demand = 0.1  # 1222 +0x28  dbl  FREE_MARKET demand EMA accumulator
        #                                  (reset to 0.1; persisted in .mkt). catalog 08 s.4.


class Team:
    """Team score record. Array base = DAT_5f38_e1ec, stride 0xb words (0x16 bytes).
    Indexed by tank.team_id: e1ec + team_id*0xb (FUN_4098_0459.c:19). Ranked
    by field +4 with the same 5148!=2 (GREEDY) gate as players (FUN_4a4c_0de6.c:24,
    catalog 13 s.2.3/2.4).
    """

    def __init__(self) -> None:
        self.win_counter = 0  # +0x00 (word 0)  team rounds-won counter
        #                                  (FUN_4098_00f3 bumps team_record[t].+0x00 on survival).
        self.score = 0        # +0x04 (word 2)  team cumulative score / ranking key
        #                                  (FUN_4a4c_0de6.c:24 ranks by +4). Cash/score added via
        #                                  FUN_4098_052d from FUN_4098_0459. Remaining words 3..a
        #                                  (+0x06..+0x14) hold name/aux; not individually pinned
        #                                  in the catalogs (flagged in FUNCTION_MAP.md).
