"""gstate.py -- the single shared global-state object for the Scorched Earth port.

The original is a 16-bit DOS binary whose mutable state is one flat data segment
(Ghidra segment 5f38). Functions communicate through DAT_5f38_<off> globals at
fixed offsets. This module reproduces that shared namespace as ONE class `G`
(singleton instance `g`) so ported FUN_<seg>_<off> functions compose exactly like
the originals: a write by the config parser is visible to the integrator, the AI,
the renderer, etc., with no parameter threading.

Each attribute = one DAT_5f38_<off> global, named for its role, initialized to its
recovered default, with the hex offset + source catalog/decompile in the trailing
comment. file_off in the EXE = 0x55d80 + <off> (catalog 08 s.0, 10 s.0, 11, 13 s.0).

DEFAULTS: where catalog 13 s.0 / 11 s.6 / 10 s.4 / 08 s.8 give a byte-exact static
default, that value is used and tagged. Config keys whose default is the MANUAL
default (recreated by fix.bat) but whose compiled-in image byte differs are tagged
"(manual; image byte=...)"; the manual default is authoritative for a v1.5 reimpl
(catalog 03). Runtime-only values (no static initializer) start at a neutral 0/None
and are tagged "(runtime)".

ENUM ORDERINGS are recovered, not guessed (catalog 13 s.0, behaviorally proven):
  SCORING   0=BASIC 1=STANDARD 2=GREEDY
  TEAM_MODE 0=NONE 1=STANDARD 2=CORPORATE 3=VICIOUS
  PLAY_MODE 0=Sequential 1=Synchronous 2=Simultaneous
  PLAY_ORDER 0=RANDOM 1=LOSERS-FIRST 2=WINNERS-FIRST 3=ROUND-ROBIN
  ELASTIC   0=NONE 1=CONCRETE 2=PADDED 3=RUBBER 4=SPRING 5=WRAP 6=RANDOM 7=ERRATIC

Pointers/arrays: the original holds far-pointers and DS-relative array bases. In
Python those are object refs / lists. The struct array BASES (ceb8, d580, e1ec,
1200) are documented here but the live containers live on `g` as lists of the
structs.py classes (see "projectile / tank / item / team arrays").
"""

from __future__ import annotations


class G:
    def __init__(self) -> None:

        # =====================================================================
        # CONFIG / GAMEPLAY  (scorch.cfg, parsed by FUN_22a5_0005; catalog 03, 13 s.0)
        # =====================================================================
        self.MAXPLAYERS = 2          # gameplay; manual default 2 (range 2-10). cfg MAXPLAYERS
        self.MAXROUNDS = 10          # DAT_5f38_5160 @0x5160 =10 (byte-exact, 13 s.0). round limit
        self.ARMS = 4                # DAT_5f38_518a @0x518a =4 (byte-exact, 13 s.0). arms level 0-4
        self.SCORING = 1             # DAT_5f38_5148 @0x5148 =1 STANDARD (byte-exact, 13 s.0)
        self.TEAM_MODE = 0           # DAT_5f38_50ea @0x50ea =0 NONE (byte-exact, 13 s.0)
        self.PLAY_MODE = 0           # DAT_5f38_5188 @0x5188 =0 Sequential (byte-exact, 13 s.0)
        self.PLAY_ORDER = 0          # DAT_5f38_519c @0x519c =0 RANDOM (byte-exact, 13 s.0)
        self.HOSTILE_ENVIRONMENT = 1  # gameplay; manual default ON. OFF = sky attacks no damage
        self.USELESS_ITEMS = 0       # manual default OFF. Exact DAT_5f38 offset NOT pinned (one of
        #                              5158/513a/5168/5162 in FUN_26b3_00a4 hide block). [BLOCKED]
        self.TUNNELLING = 1          # gameplay; manual default ON (v1.5 double-L spelling)
        self.EXPLOSION_SCALE = 0     # enum NORMAL(0)/MEDIUM/LARGE; selects DAT_5f38_50da scalar
        self.BOMB_ICON = 2           # enum INVISIBLE(0)/SMALL(1)/BIG(2); manual default BIG
        self.DAMAGE_TANKS_ON_IMPACT = 0  # DAT_5f38_5114 @0x5114 =0 (byte-exact 11 s.6). 0 = damage
        #                              while falling; nonzero = on landing. (archaic cfg key)

        # =====================================================================
        # ECONOMY  (catalog 08, 13 s.0)
        # =====================================================================
        self.INITIAL_CASH = 0        # DAT_5f38_50e4/50e6 long. manual default 0 (image byte=100,
        #                              file 0x5ae64). Seeds player cash AND ceiling (08 s.2).
        self.INTEREST_RATE = 0.05    # DAT_5f38_5190 @0x5190 =0.05 (byte-exact 08 s.3 / 13 s.0).
        #                              Drives item-cost annuity; (manual) cash interest BLOCKED.
        self.COMPUTERS_BUY = 1       # DAT_5f38_515e @0x515e =1 ON (byte-exact 08 s.6). AI-buy gate.
        self.FREE_MARKET = 0         # DAT_5f38_514a @0x514a =0 OFF (byte-exact 08 s.4). Gates .mkt.
        self.item_count = 48         # DAT_5f38_1bb6 @0x1bb6 =0x30 (byte-exact 08 s.1). 48 items.
        self.FREE_MKT_EMA_WEIGHT = 0.7   # DAT_5f38_5260 @0x5260 =0.7 (08 s.8). EMA smoothing
        self.FREE_MKT_ACC_RESET = 0.1    # DAT_5f38_5268 @0x5268 =0.1 (08 s.8). EMA reset value
        self.FREE_MKT_RATIO_DIV = 10.0   # DAT_5f38_5298 @0x5298 =10.0 f32 (08 s.8). ratio divisor
        self.SELLBACK_MULT_NORMAL = 0.80  # DAT_5f38_613c @0x613c =0.80 (byte-exact 08 s.5)
        self.SELLBACK_MULT_FREEMKT = 0.65  # DAT_5f38_6144 @0x6144 =0.65 (byte-exact 08 s.5)
        # economy struct array base + working globals:
        #   DAT_5f38_1200 = item-record array base (stride 0x34) -> g.items (list[Item])
        self.current_item = 0        # DAT_5f38_e344 current weapon index (read by explosion handler)
        self.annuity_item = 0        # DAT_5f38_d562 repeated-use item index (FUN_1dbc_0105 target)
        self.sell_item = 0           # DAT_5f38_ec76 sell-dialog item index (runtime)
        self.sell_qty = 1            # DAT_5f38_ec6e sell quantity (init 1, FUN_40f5_0350)
        self.sell_player = None      # DAT_5f38_ec78/ec7a sell-dialog player far-ptr (runtime)

        # =====================================================================
        # SCORING / ROUNDS / TURN ORDER  (catalog 13)
        # =====================================================================
        self.round_index = 0         # DAT_5f38_e342 current round index; reset 0 (FUN_33a1_001d:176)
        self.alive_count = 0         # DAT_5f38_e340 alive-tank count; <2 = round over (non-team)
        self.player_count = 0        # DAT_5f38_50d4 number of players (runtime; from MAXPLAYERS)
        self.menu_state = 0          # DAT_5f38_50f6 top-level state selector (0=start/quit gate)
        self.game_over_flag = 0      # DAT_5f38_50e2 set 0 on max-rounds exit (FUN_33a1_05ee:12)
        self.current_shooter = None  # DAT_5f38_5182 current player/tank far-ptr (the active tank)
        self.firing_order = []       # DAT_5f38_e4f6 firing-order array (far-ptrs, stride 4).
        #                              Built by overlay FUN_4755_0283 [BLOCKED]; reconstruct per
        #                              PLAY_ORDER (random shuffle / score sort / round rotate).
        self.firing_start_idx = 0    # DAT_5f38_e4f4 start index into firing_order (runtime)
        self.ranked_players = []     # DAT_5f38_ec10 ranked player index array (runtime)
        self.ranked_teams = []       # DAT_5f38_ec24 ranked team index array (runtime)
        # team score-record array base DAT_5f38_e1ec (stride 0xb words) -> g.teams (list[Team])
        self.round_over_signal = 0   # DAT_5f38_e1e2 round-over / firing flag (turn loop break)
        self.last_landing_x = 0      # DAT_5f38_e346 projectile resting X (AI ranging; int)
        self.last_landing_y = 0      # DAT_5f38_e348 projectile resting Y (AI ranging; int)

        # =====================================================================
        # PHYSICS  (catalog 10; MECHANICS.md "Physics integration")
        # =====================================================================
        self.GRAVITY = 0.2           # DAT_5f38_512a @0x512a =0.2 (byte-exact 10 s.4). live gravity,
        #                              floored at 0.05 (FUN_22a5_0005.c:260). range .05-10.
        self.WIND = 0                # DAT_5f38_515a @0x515a =0 (image). current wind (signed int);
        #                              re-rolled per round = rand(MAXWIND)-MAXWIND/4 (FUN_323a_04de).
        self.MAX_WIND = 200          # DAT_5f38_515c @0x515c =200 (byte-exact 10 s.4). MAX_WIND.
        self.VISCOSITY_PCT = 0       # DAT_5f38_5180 @0x5180 =0 (byte-exact 10 s.4). live VISCOSITY %.
        self.visc_mult = 1.0         # DAT_5f38_5178 live drag multiplier = 1 - VISCOSITY/10000
        #                              (FUN_22a5_0005.c:245); default 1.0 = no drag.
        self.FIRE_DELAY = 100        # DAT_5f38_5140 @0x5140 =100 (byte-exact 10 s.4). FireDelay.
        self.FALLING_DELAY = 10      # DAT_5f38_5160-adjacent; settle anim ticks. (catalog 11 s.6
        #                              tags DAT_5f38_5160=10 for FALLING_DELAY; NOTE this collides
        #                              with MAXROUNDS=5160 in 13 s.0 -- flagged in summary.)
        self.settle_step_delay = 20  # DAT_5f38_5116 @0x5116 =20 (byte-exact 11 s.6). inter-step delay
        self.ELASTIC = 0             # DAT_5f38_5156 @0x5156 =0 NONE (byte-exact 13 s.0). wall effect.
        self.elastic_live = 0        # DAT_5f38_5154 live wall effect (copy of 5156; re-rolled if 6/7)
        self.CHANGING_WIND = 0       # DAT_5f38_50fa CHANGING_WIND flag (manual default OFF)
        self.EDGES_EXTEND = 75       # physics; manual default 75 (off-screen tracking distance)
        # per-shot baked integration scalars (FUN_2a4a_01c4 writes; integrator reads):
        self.dt = 0.0                # DAT_5f38_ceac timestep (runtime; FUN_2a4a_01c4.c:69)
        self.grav_step = 0.0         # DAT_5f38_ce9c gravity displacement/step: vy -= ce9c (runtime)
        self.wind_step = 0.0         # DAT_5f38_cea4 wind displacement/step: vx += cea4 (runtime)
        # physics constants (read-only, byte-exact 10 s.4):
        self.PHYS_GRAV_SCALE = 50.0      # DAT_5f38_1cf2 @0x1cf2 =50.0  gravity/dt scale
        self.PHYS_WIND_DIV = 40.0        # DAT_5f38_1cf6 @0x1cf6 =40.0  wind scale divisor
        self.PHYS_DT_DEGENERATE = 89128.96  # DAT_5f38_1cfa branch-A dt
        self.PHYS_FIREDELAY_NORM = 100.0    # DAT_5f38_1cc8 @0x1cc8 =100.0 FireDelay normaliser
        self.PHYS_SPEED2_CLAMP = 1.0e6      # DAT_5f38_1d2c @0x1d2c =1e6  speed^2 clamp (1000^2)
        self.PHYS_SPEED_TARGET = 1000.0     # DAT_5f38_1d30 @0x1d30 =1000.0 rescale target
        self.PHYS_BOUNCE_SEED = 0.8         # DAT_5f38_1d24 @0x1d24 =0.8 projectile +0x32 seed
        self.PHYS_BOUNCE_M3 = -1.0          # DAT_5f38_1d34 wall-bounce coeff (mode 3)
        self.PHYS_BOUNCE_M2 = -0.5          # DAT_5f38_1d3c wall-bounce coeff (mode 2)
        self.PHYS_BOUNCE_DEFAULT = -2.0     # DAT_5f38_1d44 wall-bounce coeff (default)
        self.PHYS_VISC_DIV = 10000.0        # 5f38:040c =10000.0 viscosity-% divisor
        self.PHYS_GRAV_MIN = 0.05           # 5f38:03ba =0.05 gravity floor
        self.mips = 0.0              # DAT_5f38_1c86 measured CPU-speed (runtime; FUN_2a4a_00c3).
        #                              For a fixed-rate port, choose dt; the trajectory SHAPE is
        #                              dt-independent (a_grav = 2500*GRAVITY). MECHANICS.md.

        # =====================================================================
        # DAMAGE / TERRAIN  (catalog 11)
        # =====================================================================
        self.FALL_DMG_PER_PX = 2     # DAT_5f38_5164 @0x5164 =2 (byte-exact 11 s.5.2). fall dmg/pixel.
        self.SUSPEND_DIRT = 100      # DAT_5f38_5158 @0x5158 =100 (byte-exact 11 s.2.5). stored as
        #                              100 - cfg_value; 100 => dirt always falls; 0 => never.
        self.suspend_dirt_mode = 0   # DAT_5f38_50d8 floating-dirt allowed flag (11 s.4)
        self.FALOFF_NUMERATOR = 100.0  # DAT_5f38_52aa @0x52aa =100.0f (byte-exact 11 s.1.2).
        #                              dirt/concussion falloff: damage% = (R - d)*100/R.
        self.blast_scale = 1.0       # DAT_5f38_50da explosion resolution scalar
        #                              (0.5/0.75/1.0/2.0/3.0 by {screen width, EXPLOSION_SCALE};
        #                              set in FUN_33a1_1061; MECHANICS.md "EXPLOSION_SCALE").
        self.dirt_colors = []        # DAT_5f38_d4e6[] dirt-color table (count DAT_5f38_d4e4).
        #                              0x50 in plain mode, else 0x58..0x67 (11 s.2.2).
        self.dirt_color_count = 0    # DAT_5f38_d4e4 count of dirt_colors (runtime)
        self.dirty_rect_lo = 0       # DAT_5f38_5174 dirt-settle dirty-rect left X (runtime)
        self.dirty_rect_hi = 0       # DAT_5f38_5176 dirt-settle dirty-rect right X (runtime)
        self.burial_mode = 0         # DAT_5f38_dd5c =1 during tank-settle (burial-kill; 11 s.4)
        # direct-hit target (set during flight step; FUN_4d1e_0021.c:16):
        self.direct_hit_tank = None  # DAT_5f38_e1e4/e1e6 directly-struck tank far-ptr
        self.direct_hit_marker = 0   # DAT_5f38_e1e8 direct-hit marker case
        # per-player fall state, indexed by tank.player_index (catalog 11 s.6):
        self.fall_willfall = []      # DAT_5f38_ce58[] will-fall flag
        self.fall_processed = []     # DAT_5f38_ce6c[] processed flag
        self.fall_accum = []         # DAT_5f38_ce80[] accumulated fall damage
        # DIRT band cutoffs (constants, catalog 11 s.2.2): dirt iff color in {0x50} U 0x58..0x68;
        # < 0x50 = empty/sky; >= 0x69 = tank/object. Kept as module constants below.

        # =====================================================================
        # AI  (catalog 14; MECHANICS.md "Computer / AI aiming")
        # =====================================================================
        self.FAST_COMPUTERS = 0      # AI; manual default OFF. Speeds all-CPU exchanges (turret snap).
        self.clear_line_flag = 0     # DAT_5f38_ec88 Shooter "clear line of fire" (FUN_420d_007e:57)
        self.heavy_shield_item = 0   # DAT_5f38_d556 Shield/Battery item slot (also d554 Parachute)
        # AI vtable: data-segment base 0x260, 0x10 bytes/class, indexed by tank.class_id.
        # slots: +0x262 name ptr, +0x266 BUY, +0x26a TAKE-TURN, +0x26e END (catalog 14 s.1.1).
        # The vtable is a static data table; in the port it is the dispatch map AI_VTABLE below.
        self.ai_desirability = []    # DAT_5f38_52ae[] Moron buy desirability (30 doubles, 14 s.6.2)

        # weapon/item SLOT indices resolved by FUN_26b3_00a4 (used by AI buyer + parachute/shield):
        self.slot_parachute = 0      # DAT_5f38_d554 Parachute item slot
        self.slot_shield = 0         # DAT_5f38_d55a Shield slot
        self.slot_force_shield = 0   # DAT_5f38_d55c Force Shield slot
        self.slot_heavy_shield = 0   # DAT_5f38_d55e Heavy Shield slot
        self.slot_sellable_lo = 0    # DAT_5f38_d548 sellable-range low bound
        self.slot_sellable_hi = 0    # DAT_5f38_d552 sellable-range high bound (also guidance class)

        # =====================================================================
        # VIDEO / RENDER HOST INTERFACE  (catalog 16)
        # =====================================================================
        # In the original these are far-ptrs to the per-mode VGA driver, installed by
        # FUN_4ea1_0003 from the mode descriptor table at 5f38:6b66. In the port they are
        # bound to the pygame host layer (see ABI.md "DOS device layer -> pygame host").
        self.write_pixel = None      # DAT_5f38_eef4 putpixel(seg,x,y,color)  -> host.write_pixel
        self.read_pixel = None       # DAT_5f38_eef8 getpixel(seg,x,y)->color -> host.read_pixel
        self.fast_hspan = None       # DAT_5f38_ef0c hspan(seg,x0,x1,y,color) -> host.hspan
        self.fast_vline = None       # DAT_5f38_ef10 vline(seg,x,y0,y1,color) -> host.vline
        self.fast_fillrect = None    # DAT_5f38_ef14 fillrect(seg,x0,y0,x1,y1,c) -> host.fill_rect
        self.screen_w_minus1 = 319   # DAT_5f38_ef3e screen width-1 (mode-dependent; 360x480 default)
        self.screen_h_minus1 = 479   # DAT_5f38_ef3a screen height-1
        self.clip_left = 0           # DAT_5f38_ef42 live clip rect left
        self.clip_top = 0            # DAT_5f38_ef40 live clip rect top
        self.clip_right = 319        # DAT_5f38_ef3c live clip rect right
        self.clip_bottom = 479       # DAT_5f38_ef38 live clip rect bottom (floor)
        self.draw_color = 0          # DAT_5f38_6e2a current line/draw color (FUN_4ea1_028f)
        self.text_color2 = 0         # DAT_5f38_f2d8 secondary/shadow text color (FUN_5589_0679)
        self.text_color = 0          # DAT_5f38_ef28 default text color (mode color block)
        self.sky_color = 0           # DAT_5f38_ef24 sky/background color
        self.border_thickness = 2    # DAT_5f38_6e28 bevel border thickness (2 or 3)
        self.gfx_active = 0          # DAT_5f38_6ed6 graphics-mode-active flag
        self.mode_index = 0          # DAT_5f38_6e26 video mode index (into descriptor table)
        self.palette = [(0, 0, 0)] * 256  # DAT_5f38_6862 runtime RGB staging buffer (3 bytes/entry).
        #                              No static palette; generators run at startup (catalog 16 s.2).
        self.sky_style = 0           # DAT_5f38_5110 active sky style (switch key, FUN_42c2_1519)
        self.sky_style_pending = 0   # DAT_5f38_624e pending sky style (committed to 5110)
        self.SKY = 7                 # display; manual default RANDOM(7). enum PLAIN/STORMY/STARS/
        #                              SHADED/SUNSET/CAVERN/BLACK/RANDOM.

        # =====================================================================
        # INPUT  (catalog 17)
        # =====================================================================
        self.STATUS_BAR = 0          # DAT_5f38_5142 STATUS_BAR flag (manual default OFF)
        self.BIOS_KEYBOARD = 0       # input; manual default OFF. ON routes via BIOS (slower).
        self.POINTER = 1             # input; manual default Mouse(1). enum None(0)/Mouse(1)/Joystick(2)
        self.MOUSE_RATE = 0.5        # input; manual default .5 (cursor speed multiplier)
        self.kbd_mode = 0            # DAT_5f38_5030 custom INT9 buffer mode selector
        self.kbd_bios_flag = 0       # DAT_5f38_502e BIOS-keyboard path flag
        self.getkey_fp = None        # DAT_5f38_6ff6 getkey far-ptr (-> host.get_key)
        self.key_filter = None       # DAT_5f38_d0b4 user key filter hook (may veto)
        self.pointer_enabled = 0     # DAT_5f38_7030 pointer subsystem enabled
        self.cursor_visible_depth = 0  # DAT_5f38_7032 show/hide nesting count
        self.cursor_x = 0            # DAT_5f38_7036 cursor X
        self.cursor_y = 0            # DAT_5f38_7038 cursor Y
        self.cursor_shape = 0        # DAT_5f38_7034 current cursor shape id
        self.pointer_is_joystick = 0  # DAT_5f38_6e42 pointer-is-joystick flag
        self.joystick_present = 0    # DAT_5f38_6e40 joystick detected/init flag

        # =====================================================================
        # SOUND / TIMER  (catalog 19)
        # =====================================================================
        self.SOUND = 1               # sound; manual default ON
        self.FLY_SOUND = 0           # sound; manual default OFF. enum POS/VEL/OFF
        self.sound_gate = 0          # DAT_5f38_ef46 one-shot tone gate (FUN_5571_0007)

        # =====================================================================
        # TALK  (catalog 06 / N)
        # =====================================================================
        self.TALKING_TANKS = 0       # talk; manual default OFF. enum OFF/COMPUTERS/ALL
        self.TALK_PROBABILITY = 100  # talk; manual default 100 (% chance tank speaks)
        self.TALK_DELAY = 0          # talk; cfg key, not in manual options table (catalog 03 flag)

        # =====================================================================
        # RNG  (catalog V; FUN_3bf9_*)
        # =====================================================================
        # LCG state lives in the RNG module; the seed entry is FUN_3bf9_0004(seed) from a timer
        # (FUN_33a1_001d:87). DAT_5f38_ec06 is an internal RNG index/counter.
        self.rng_index = 0           # DAT_5f38_ec06 RNG internal counter (FUN_3bf9_0099/_00f7)

        # =====================================================================
        # PROJECTILE / TANK / ITEM / TEAM ARRAYS  (the struct array bases)
        # =====================================================================
        # Original far-pointer / DS-relative array bases (documented for the offset math);
        # the live Python containers are lists of structs.py instances:
        #   DAT_5f38_ceb8 (proj base, stride 0x6c)  -> g.projectiles : list[Projectile]
        #   DAT_5f38_1c7c (proj slot count)          -> len(g.projectiles)
        #   DAT_5f38_1c78 (proj in-motion count)     -> g.projectiles_in_motion
        #   tank base i*0xca-0x2a98 / d580[i*0x65]   -> g.tanks : list[Tank]
        #   DAT_5f38_1200 (item base, stride 0x34)   -> g.items : list[Item]
        #   DAT_5f38_e1ec (team base, stride 0xb wd) -> g.teams : list[Team]
        self.projectiles = []        # list[Projectile]
        self.projectiles_in_motion = 0  # DAT_5f38_1c78 mirror
        self.projectile_slots = 0    # DAT_5f38_1c7c mirror
        self.tanks = []              # list[Tank]
        self.items = []              # list[Item]  (length g.item_count = 48)
        self.teams = []              # list[Team]


# DIRT color band constants (catalog 11 s.2.2). Used by every "is this pixel dirt" test.
DIRT_COLOR_PLAIN = 0x50          # single dirt color in plain mode
DIRT_BAND_LO = 0x58              # shaded-dirt low (inclusive)
DIRT_BAND_HI = 0x68              # shaded-dirt high (inclusive cutoff): solid iff color < 0x69
SKY_CUTOFF = 0x50                # color < 0x50 = empty gap/sky
SOLID_CUTOFF = 0x69              # color >= 0x69 = tank/object/non-dirt
EXPLOSION_BAND_LO = 200          # explosion palette band (MECHANICS.md): indices 200-240
EXPLOSION_BAND_HI = 240
LASER_COLOR = 0xE6               # straight Bresenham laser beam color (MECHANICS.md)

# AI vtable (catalog 14 s.1.1). class_id (tank+0x22) -> (buy, take_turn, end) port fn names.
# Human (class 0) never hits this table. Wave-2 AI agents bind these to port/seg_<seg>.py defs.
AI_VTABLE = {
    1: dict(name="Moron",     buy="fn_362c_004e", take_turn="fn_362c_0241", end=None),
    2: dict(name="Shooter",   buy="fn_21b5_05f7", take_turn="fn_420d_007e", end="fn_420d_0380"),
    3: dict(name="Poolshark", buy="fn_21b5_05f7", take_turn="fn_415d_000c", end="fn_415d_0241"),
    4: dict(name="Tosser",    buy="fn_21b5_05f7", take_turn="fn_4b6b_0007", end="fn_4b6b_00fe"),
    5: dict(name="Chooser",   buy="fn_21b5_05f7", take_turn="fn_2132_000f", end="fn_2132_00f0"),
    6: dict(name="Spoiler",   buy="fn_21b5_05f7", take_turn="fn_44b2_0163", end="fn_44b2_02f3"),
    7: dict(name="Cyborg",    buy="fn_21b5_05f7", take_turn="fn_24c8_03e3", end="fn_24c8_0501"),
    # class 8 = Unknown: re-rolls tank.class_id to a random 1..7 at turn start,
    # sets tank.reveal_type = -2 (FUN_3014_10bd.c:70-76). No own vtable row.
}


# The shared singleton. Every ported function imports `g` from here.
g = G()
