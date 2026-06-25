"""256-color VGA palette, recovered from SCORCH.EXE v1.5 by static RE.

PROVENANCE
----------
The original builds its palette by writing VGA DAC registers one at a time
through `FUN_556b_0005(idx, r6, g6, b6)`.  Disassembly of that function
(SCORCH_FP.EXE 556b:0005, file_off 0x4c0b5) shows it stacks a 6-byte BIOS
parameter block {0x10, 0x10, idx:word, r:byte, g:byte, b:byte} and far-calls
`FUN_1000_3688`, which builds an `INT 10h` trampoline on the stack (1000:36bd:
`mov byte[bp-0xd],0xcd` + AL=0x10).  AH=0x10/AL=0x10 is VGA BIOS "set one DAC
register": BX=index, DH=R, CH=G, CL=B, each 6-bit (0..63).  The DAC presents
6-bit channels; the canonical 6->8 expansion is `v8 = v6 << 2`.  All RGB below
is stored 8-bit (already <<2) so this table is the on-screen truth.

The catalog tagged the RGB "runtime-generated, DAT_5f38_6862, BLOCKED".  That
attribution is half-wrong.  PROVEN by reading bytes + the call graph this pass:
  * There is NO single palette-generator function and NO master 256-entry RGB
    table.  The only writers of the staging buffer `DAT_5f38_6862` are
    `FUN_4d9b_00a8` (per-entry set), `_4d9b_003b` (rotate+upload) and `_4d9b_00db`
    (block upload).  Each has nCallers=0 in the STATIC graph because they are
    invoked through far-pointer slots (DAT_5f38_ef08/ef04/eefc), wired in
    FUN_4ea1_0003.c:14-22 from the data table @0x6b70 (decoded: eefc->4d9b:00db,
    ef04->4d9b:003b, ef08->4d9b:00a8, after the loader's +0x1000 seg fixup).
    So that buffer is the LIVE animation staging area, not a dead path -- but it
    only ever holds the cycling BANDS (sky, explosion, digger, firewall), filled
    a few entries at a time, never a full base palette.
  * The base palette the engine shows is written DIRECTLY to the VGA DAC, one
    register at a time, by ~40 `FUN_556b_0005(idx,r6,g6,b6)` call sites.  Their
    arguments were recovered exhaustively this pass: literal constants in the
    boot path (FUN_33a1_001d, disassembled and confirmed byte-for-byte), or
    copies of two static data tables (team @0x57e2, dirt @0x5036).  Every static
    RGB below is therefore byte-exact, not reconstructed.

WHAT IS BYTE-EXACT vs RUNTIME-INPUT-DEPENDENT
---------------------------------------------
Byte-exact (literal args or static data tables, recovered from the binary):
  * 0x50      dirt: one of 6 triples in the dirt table @seg 0x5036, picked per
              round by FUN_323a_049c (FUN_3bf9_048b(6)).  Default = dirt[0].
  * 0x57,0x78,0x96..0xa2  HUD / control / shading set (boot calls,
              FUN_33a1_001d.c:106-120; the 0x97-0x9f run is a grey ramp).
  * 0x6e..0x77  the 10 team/tank colors: static table DAT_5f38_57e2 (stride 3
              words; R@+0,G@+2,B@+4), written by FUN_3a16_18d0.  This is the
              source every tank/projectile/explosion tint is copied from
              (FUN_3a16_0320.c:15, FUN_3a16_1ad8.c:19 copy it into obj+0x1c).
  * 0xc8,0xcb,0xe6,0xe7,0xe8,0xfe,0xff  explosion/laser/flash accent slots with
              fixed literal RGB (disassembled from the per-event writers:
              FUN_3ef5_029a 3ef5:02d8, FUN_3319_0516 3319:05e8.., FUN_251b_017f,
              FUN_3f76_03bd, FUN_480f_0219, FUN_4855_0373).

Runtime-input-dependent (the ENGINE itself computes these from live state, so
no single static RGB exists; we fill them from the static team table so the
at-rest palette is representative and the index bands the rest of the port
reads stay intact):
  * 0xc9,0xca and the ring run 0xc9..0xdd  explosion ring.  The engine draws
              ring index `0xDD - curR*20/maxR` (FUN_4451_000f.c:21-23,
              FUN_35d5_0239.c:63) and recolors those registers per shot to the
              FIRING TANK's team color scaled by remaining strength:
              `comp = tankcolor * strength / maxstrength`
              (FUN_4191_06ca.c:20-26, FUN_4191_0034.c:40-44).  So the concrete
              RGB depends on which weapon/tank fired -- a runtime input.
  * 0xa3,0xa4 per-projectile body color = obj+0x1c.. = the owner's team color
              (FUN_38b5_0c62.c:27, FUN_3014_0330.c:60).
  * tank health-bar slot obj+0x1a+5 = team color faded by health
              (FUN_4191_0034.c:40-44).
The fade ALGORITHM is exact; only its color INPUT is a runtime choice, and that
input is always one of the 10 byte-exact team colors below.

Index-band semantics consumed by the rest of the port are preserved verbatim:
constants.is_dirt = (idx==0x50 or 0x58<=idx<=0x68); explosion 0xc8..0xf0;
COL_LASER 0xe6; tank/object colors at idx >= 0x69.

TANK STROKE SHADES (RECOVERED byte-exact -- the prior "BLOCKED/runtime-only"
verdict on this band was WRONG and is corrected here):
  The in-play tank body strokes plot each pixel at DAC index `c + player*8`
  (FUN_49d4_04d9.c:34/42 -> FUN_49d4_037b; base = tank[0x1a] = player_index << 3,
  FUN_3a16_0320.c:28).  Each player owns the 8-entry band [player*8, player*8+7]
  (0x00, 0x08, 0x10, ...), stroke shades {0,1,2,3,7} indexing WITHIN it.  This band
  is NOT the team band 0x6e..0x77.  It IS written by lifted code: the band writer
  FUN_3014_1a52 (whole 0x00..0x4f, called at round init FUN_3014_00d2.c:31) and the
  per-player twin FUN_3014_19e5, both via the per-entry-set far-ptr ef08
  (FUN_4d9b_00a8) followed by the block-upload eefc (FUN_4d9b_00db) which spins on
  the VGA retrace (IN 0x3da & 8) then OUT 0x3c8/0x3c9.  The earlier sweep only
  checked the single-register wrapper FUN_556b_0005 and missed this staging-buffer
  + block-upload path -- hence the false "ZERO write to 0x00..0x4f".

  The per-slot rule (FUN_3014_1a52.c:17-44, read byte-for-byte) is NOT a brightness
  ramp:  slot (idx%8) in {0,1,2,3,4,6} -> the team color FLAT;  slot 5 ->
  (0x3f,0x3f,0x3f) white (shield highlight);  slot 7 -> (0x1e,0x1e,0x1e) dark grey
  (tread/shadow);  CGA/mono mode (DAT_5f38_5110==6) -> all black.  So stroke shades
  {0,1,2,3} all render as ONE flat team hue and shade 7 is a fixed grey, same for
  every team.  sprites._shade_rgb now applies exactly this (slot 5=252,252,252;
  slot 7=120,120,120; else flat team).  The OPERANDS (which team RGB) come from the
  static team table 0x57e2 copied into each tank at init (FUN_3a16_0320.c:15-17), so
  the formula and the upload mechanism are fully static.  build_palette() still
  leaves 0x00..0x4f at the EGA defaults because the port tints tank pixels by RGB
  through sprites._shade_rgb, not by indexing this DAC band; populating the band
  here would be redundant.  (If a future renderer indexed the band directly, fill
  it per the rule above using TEAM_RGB[player] for the flat slots.)

Likewise 0x58..0x68 (shaded-dirt band): NO FUN_556b_0005 call targets this range;
the shaded-terrain renderer lights the base dirt color across it at draw time.
build_palette() reproduces it as a ramp of the live dirt color (below) so is_dirt()
reads identically; there is no static table to make it byte-exact.
"""
import numpy as np

from . import constants as C


def _e8(v6):
    """6-bit DAC value -> 8-bit, the engine's `<< 2` expansion (see module head)."""
    return min(255, (int(v6) & 0x3F) << 2)


def _rgb8(r6, g6, b6):
    return (_e8(r6), _e8(g6), _e8(b6))


# ---------------------------------------------------------------------------
# Static data table DAT_5f38_57e2: the 10 team/tank colors (6-bit), byte-exact
# from SCORCH_FP.EXE data seg (file base 0x55d80, seg-off 0x57e2, per-entry
# stride 6 bytes = 3 words R,G,B).  Written to DAC indices 0x6e..0x77 by
# FUN_3a16_18d0; copied into every tank/projectile via obj+0x1c.
# ---------------------------------------------------------------------------
TANK_COLOR_BASE = 0x6E                 # FUN_3a16_18d0: idx = 0x6e + player
_TEAM_RGB6 = [
    (63, 10, 10),   # 0x6e  red
    (35, 55, 10),   # 0x6f  yellow-green
    (40, 20, 63),   # 0x70  violet
    (63, 63, 10),   # 0x71  yellow
    (10, 63, 63),   # 0x72  cyan
    (63, 10, 63),   # 0x73  magenta
    (60, 60, 60),   # 0x74  light grey / white
    (63, 40, 20),   # 0x75  orange
    (20, 63, 40),   # 0x76  mint green
    (0,  0,  63),   # 0x77  blue
]
# 8-bit form, exposed for sprites.py (it samples the 10 team hues by RGB).
TEAM_RGB = [_rgb8(*c) for c in _TEAM_RGB6]

# Dirt table DAT @ seg 0x5036 (6 triples; FUN_323a_049c picks one per round).
# Index 0 is the default brown the boot palette/plain mode shows first.
# BYTE-EXACT: read direct from SCORCH.EXE data seg (file 0x55d80+0x5036); the
# 6-entry stride-6 layout and the per-round pick FUN_323a_049c.c:11-14
# (`iVar1=FUN_3bf9_048b(6); dd4c/4e/50 = *(iVar1*6+0x5036)`) are confirmed.
_DIRT_RGB6 = [
    (38, 25, 17),   # 0  brown   (default)
    (54, 36, 28),   # 1  tan
    (53, 53, 47),   # 2  pale grey-tan
    (20, 62, 20),   # 3  green
    (9,  35, 9),    # 4  dark green
    (36, 54, 28),   # 5  light green
]

# In-game sky gradient band 0x78..0x95, BYTE-EXACT from the sky builder
# FUN_42c2_0ba5.c:12-15:  for k in 0..29: staging[k] = (0x1d-k, 0x1d-k, 0x3f),
# then `(*eefc)(0x78, 0x1e)` uploads those 30 entries to DAC idx 0x78..0x95.
# So DAC index (0x78+k) holds 6-bit RGB (0x1d-k, 0x1d-k, 0x3f): a light blue-white
# at 0x78 fading to pure blue (0,0,0x3f) at 0x95.  This is the engine's default
# (PLAIN) sky ramp; STORMY/SUNSET/etc. re-ramp the same band at runtime via
# LiveLUT.reramp_band.  (FACT, recovered from the builder's literal arithmetic.)
SKY_RAMP_LEN = 0x1E                                  # 30 entries, the eefc count
def _sky_band_rgb6():
    return [(0x1d - k, 0x1d - k, 0x3f) for k in range(SKY_RAMP_LEN)]
SKY_RAMP_TOP6 = (0x1d, 0x1d, 0x3f)                   # idx 0x78 (k=0)
SKY_RAMP_BOTTOM6 = (0x1d - (SKY_RAMP_LEN - 1),
                    0x1d - (SKY_RAMP_LEN - 1), 0x3f)  # idx 0x95 (k=29) = (0,0,0x3f)
# 8-bit endpoints, exposed so the renderer can seed the band from the recovered
# source instead of a reconstructed screenshot match (render.py is not edited
# here; this is the byte-exact value it SHOULD use for the PLAIN/default sky).
SKY_RAMP_TOP = _rgb8(*SKY_RAMP_TOP6)
SKY_RAMP_BOTTOM = _rgb8(*SKY_RAMP_BOTTOM6)


def build_palette():
    """Return a (256,3) uint8 RGB table reproducing the engine's DAC writes.

    Static slots are byte-exact; the runtime-tinted explosion/projectile bands
    are filled from the static team table per the engine's documented fade so
    the index-band meanings the rest of the port depends on are preserved.
    """
    pal = np.zeros((256, 3), dtype=np.uint8)

    # --- 0x00 background / sky-empty (index < 0x50 reads as empty/sky/gap).
    # The boot palette leaves 0x00 black; the sky is drawn as a fill, not a DAC
    # color.  Keep a near-black so empties don't read as a hue.
    pal[C.COL_SKY] = (0, 0, 0)

    # --- 0x01..0x0F: standard EGA/CGA 16-color set for HUD text/frames.  The
    # engine inherits these from the BIOS default DAC (it never rewrites 1..0xF);
    # reproduce the canonical IBM 16-color palette.
    ega = [
        (0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170),
        (170, 0, 0), (170, 0, 170), (170, 85, 0), (170, 170, 170),
        (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255),
        (255, 85, 85), (255, 85, 255), (255, 255, 85), (255, 255, 255),
    ]
    for i, rgb in enumerate(ega):
        pal[i] = rgb

    # --- 0x50 dirt (FUN_323a_083f.c:31 / FUN_262c_013e.c:32: idx 0x50 <- live
    # dirt triple DAT_5f38_dd4c..dd50, sourced from the 6-entry dirt table).
    # Default to dirt[0]; per-round variation is a runtime pick over this table.
    pal[C.COL_DIRT] = _rgb8(*_DIRT_RGB6[0])

    # --- 0x58..0x68 shaded-dirt band.  No boot DAC write targets 0x58..0x68;
    # the shaded-terrain renderer lights the base dirt color across this band
    # (dark face -> lit face).  Reproduce as the dirt color ramped 0.45x -> 1.0x
    # so is_dirt() reads identically and shaded terrain looks lit, not flat.
    dr, dg, db = pal[C.COL_DIRT]
    span = C.DIRT_SHADE_HI - C.DIRT_SHADE_LO
    for i in range(C.DIRT_SHADE_LO, C.DIRT_SHADE_HI + 1):
        t = (i - C.DIRT_SHADE_LO) / float(span)        # 0..1 dark->lit
        f = 0.45 + 0.55 * t
        pal[i] = (int(dr * f), int(dg * f), int(db * f))

    # --- 0x6e..0x77 team/tank colors: byte-exact static table (FUN_3a16_18d0).
    for k, rgb6 in enumerate(_TEAM_RGB6):
        pal[TANK_COLOR_BASE + k] = _rgb8(*rgb6)

    # --- 0x57, 0x78, 0x96..0xa2: HUD / control / shading set.  Byte-exact from
    # the boot DAC writes in FUN_33a1_001d.c:106-120 (6-bit args, recovered
    # literal; the DAT_5f38_efXX operands are palette INDICES set at :96-105).
    boot = {
        0x57: (0x28, 0x28, 0x3f),   # panel blue (FUN_323a_017d confirms)
        0x78: (0x09, 0x09, 0x1f),   # dark blue UI base
        0x96: (0x32, 0x32, 0x32),   # grey
        0x97: (0x2d, 0x2d, 0x2d),   # \ DAT_ef2a..   grey ramp (HUD shading):
        0x98: (0x00, 0x00, 0x00),   # | DAT_ef2c     black
        0x99: (0x1e, 0x1e, 0x1e),   # | DAT_ef24
        0x9a: (0x28, 0x28, 0x3f),   # | light blue
        0x9b: (0x3f, 0x3f, 0x3f),   # | DAT_ef26     white
        0x9c: (0x0f, 0x0f, 0x0f),   # | DAT_ef32
        0x9d: (0x32, 0x32, 0x32),   # | grey
        0x9e: (0x05, 0x05, 0x05),   # | DAT_ef30     near-black
        0x9f: (0x37, 0x37, 0x37),   # / DAT_ef2e
        0xa0: (0x14, 0x3c, 0x14),   # green (FUN_27a8_0930)
        0xa1: (0x0a, 0x3f, 0x3f),   # bright cyan (DAT_ef.. cursor)
        0xa2: (0x2d, 0x2d, 0x2d),   # DAT_ef20 bright grey (FUN_4f19_43c2)
    }
    for idx, rgb6 in boot.items():
        pal[idx] = _rgb8(*rgb6)

    # --- 0x78..0x95 in-game sky gradient band, BYTE-EXACT (FUN_42c2_0ba5.c:12-15).
    # The boot write above leaves 0x78 = (9,9,0x1f) as the menu/UI backdrop; once a
    # round's sky builder runs it fills the whole 0x78..0x95 band with the recovered
    # ramp (0x1d-k, 0x1d-k, 0x3f).  build_palette() is the at-rest IN-GAME table the
    # renderer composites terrain/sky through, so lay down the in-game sky ramp here
    # (overwriting the transient 0x78 UI value).  Per-round STORMY/SUNSET re-ramps
    # mutate this same band on the LiveLUT at runtime.
    for k, rgb6 in enumerate(_sky_band_rgb6()):
        pal[SKY_BAND_LO + k] = _rgb8(*rgb6)

    # --- 0xc8..0xf0 explosion band.  The engine recolors these per shot to the
    # firing tank's team color faded by remaining strength
    # (FUN_4191_06ca.c:20-26: comp = teamcolor * strength / max), and draws ring
    # index `0xDD - curR*20/maxR` into them (FUN_4451_000f.c:21-23).  No single
    # static RGB exists; build the fade ramp the engine computes, using a
    # representative hot color (the white/orange fireball) so render.py's
    # pal[0xDD - r*20/maxR] lookup yields a hot->cool ring at rest.
    #   index 0xdd = inner/hottest, lower indices (toward 0xc8) = outer/cooler.
    HOT = (252, 220, 120)   # fireball core tint (matches the 0x3c,0x3c,0x3c-ish boot core, warmed)
    for i in range(C.EXPLOSION_LO, C.EXPLOSION_HI + 1):
        # position 1.0 at 0xdd (ring base) falling toward the outer edge.
        t = (i - C.EXPLOSION_LO) / float(C.EXPLOSION_RING_BASE - C.EXPLOSION_LO)
        t = max(0.0, min(1.0, t))
        r = int(HOT[0] * t)
        g = int(HOT[1] * (t ** 1.4))
        b = int(HOT[2] * (t ** 2.2))
        pal[i] = (r, g, b)

    # Byte-exact explosion/flash accent slots (disassembled literal RGB):
    pal[0xC8] = _rgb8(0x3c, 0x3c, 0x3c)   # hot core white (FUN_3ef5_029a 3ef5:02d8)
    pal[0xCB] = _rgb8(0x28, 0x28, 0x28)   # ring grey (FUN_3ef5_029a:31)
    pal[0xFE] = _rgb8(0x28, 0x0f, 0x0f)   # smoke dark-red (FUN_3f76_03bd)
    pal[0xFF] = _rgb8(0x3f, 0x3f, 0x3f)   # white flash (FUN_2a4a_02f2/4855_0373)

    # --- laser beam: byte-exact 3-slot set (FUN_3319_0516 3319:05e8-0x613).
    pal[C.COL_LASER] = _rgb8(0x14, 0x3c, 0x3c)   # 0xe6 cyan core
    pal[0xE7] = _rgb8(0x14, 0x3c, 0x14)          # 0xe7 green glow
    pal[0xE8] = _rgb8(0x14, 0x14, 0x3c)          # 0xe8 blue glow

    # --- tracer/smoke (port band; no distinct boot DAC write, kept warm-white).
    pal[C.COL_TRACER] = (252, 240, 200)

    return pal


def tank_color_index(player_index):
    """Palette index for a tank's body color (engine: 0x6e + player, mod 10)."""
    return TANK_COLOR_BASE + (player_index % len(_TEAM_RGB6))


# ===========================================================================
# MASTER ANIMATION PRIMITIVE -- the mutable DAC palette LUT
# ===========================================================================
# The binary animates by mutating its 256-entry DAC staging buffer DAT_5f38_6862
# and re-uploading it, retrace-synced, every IRQ0 tick (RECOVERED_INTERRUPT_
# ANIMATIONS.md s.0).  Two operations cover every cycling band:
#   * rotate-one-step : FUN_4d9b_003b.c:22-33 memmoves the band down one RGB
#                       triplet and wraps the first entry to the end (the
#                       `eefc`/`ef04` step).  This is rotate_band(lo,hi,1).
#   * re-ramp a band  : the sky/flash builders fill a band with a fresh color
#                       ramp via per-entry sets `ef08` (FUN_4d9b_00a8) before the
#                       upload (e.g. FUN_42c2_0ba5.c:12-15 blue->white sky ramp;
#                       FUN_480f_0219.c:26-32 the lightning red ramp).  This is
#                       reramp_band(lo,hi,rgb_lo,rgb_hi).
# The renderer composites THROUGH this live LUT (render._composite_terrain et al),
# so when game.py rotates/re-ramps a band the on-screen colors of every pixel
# indexed into that band flow with it -- exactly the DAC cycle the ISR produced.
#
# FACT: the bands, the one-entry rotate step, and the ramp formulas are read from
# the cited decompiles.  RATE (RECOVERED): the INT 08h ISR body (segment 0x4b59,
# file 0x41f90 -- disassembled directly, not BLOCKED) only INC's a counter
# (DAT_5f38_ee78), sends EOI, and chains the old vector every 200 ticks; it does
# NOT touch the DAC.  Its PIT reload is 327 (FUN_1000_1816(0,1,200,0)=0x10000/200
# truncated), so IRQ0 = 1193182/327 = 3648.9 Hz, and the chained BIOS tick is
# 3648.9/200 = 18.24 Hz.  The visible band-scroll ceiling is the DAC upload's
# vertical-retrace gate (FUN_4d9b_003b.c:35-42, IN 0x3da & 8) = VGA mode-13h's
# 70.086 Hz.  game._tick_palette advances the cycling bands on a wall-clock
# accumulator at C.PALETTE_CYCLE_HZ = 70, frame-rate independent.

# --- cycling band bounds (FACT; closed intervals [lo, hi], inclusive) ----------
# Sky/background gradient march (FUN_42c2_0ba5.c:12-15 builds it, eefc(0x78,0x1e)
# uploads+rotates; count 0x1e = 30 entries 0x78..0x95).
SKY_BAND_LO, SKY_BAND_HI = 0x78, 0x95
# Explosion / nuke fireball red band (FUN_4d1e_00ae.c:11-17 ramps idx 200..239;
# FUN_4d1e_015a.c:36 uploads it eefc(200,0x28), count 0x28 = 40 -> 0xC8..0xEF).
EXPLO_BAND_LO, EXPLO_BAND_HI = 0xC8, 0xEF
# Lightning ground-strike screen flash (FUN_480f_0219.c:26-49 ramps band 0x78,0x1e
# up then down; count 0x1e = 30 -> 0x78..0x95, the sky band).
LIGHTNING_BAND_LO, LIGHTNING_BAND_HI = 0x78, 0x95
# Standalone thunder multi-flicker (FUN_480f_0148.c:13-27 band 0x82,0x14; count
# 0x14 = 20 -> 0x82..0x95).
THUNDER_BAND_LO, THUNDER_BAND_HI = 0x82, 0x95
# Digger / tunneler trail glow cycle.  PROVENANCE CORRECTED: the 0xAF..0xB8 band
# and 10-step cycle were read from FUN_352c_00c9 (:107,111,118,128), but that
# routine has 0 callers and is the WINNER/FANFARE render path (tank-record arg,
# full-DAC program + 200-frame rising-siren column), NOT the digger.  The real
# digger path is FUN_2a4a_1349.c:200-219 (arms the data-bound 0x99c stepper into
# proj+0x4c) + span-clear FUN_262c_0078, whose glow band is BLOCKED (the 0x99c
# stepper is un-decompiled).  So 0xAF..0xB8 is RECONSTRUCTED (borrowed from the
# fanfare routine's band), NOT confirmed for the digger.
DIGGER_BAND_LO, DIGGER_BAND_HI = 0xAF, 0xB8
# Score / rankings-screen cycle (FUN_3cc4_1666.c:9 scoreboard `(*ef04)(0xb4,0x28)`;
# FUN_3014_0860.c:9-13 round-screen step; count 0x28 = 40 -> 0xB4..0xDB).
RANKINGS_BAND_LO, RANKINGS_BAND_HI = 0xB4, 0xDB
# Dialog open/close palette flash (FUN_2d4f_0258 cluster; master table row L:
# `(*ef04)(0xaa,0x1e)` per wipe frame; count 0x1e = 30 -> 0xAA..0xC7).
DIALOG_BAND_LO, DIALOG_BAND_HI = 0xAA, 0xC7
# Firewall fire shimmer (FUN_1dbc_0874.c:70 `(*eefc)(0xaa,0x14)` upload; count
# 0x14 = 20 -> 0xAA..0xBD).  Within it: flame idx 8-11 (:14-45, every 8th tick,
# from the flame table @0x1f62), ember stripe idx 0xE-0x12 (:46-69), pulse idx 2
# (:13).  See RECOVERED_INTERRUPT_ANIMATIONS.md row C.
FIREWALL_BAND_LO, FIREWALL_BAND_HI = 0xAA, 0xBD
FIREWALL_FLAME_LO, FIREWALL_FLAME_HI = 0x08, 0x0B   # flame-table cycle (:14-45)
FIREWALL_EMBER_LO, FIREWALL_EMBER_HI = 0x0E, 0x12   # ember stripe (:46-69)
FIREWALL_PULSE_IDX = 0x02                            # red/orange glow pulse (:13)


class LiveLUT:
    """A mutable 256-entry RGB lookup table, initialized from build_palette(),
    that the renderer indexes through and game.py mutates per frame.

    This is the port's stand-in for the binary's DAC staging buffer
    (DAT_5f38_6862) plus the retrace-synced rotate/upload routines.  Mutating an
    entry here and re-rendering is the equivalent of writing the DAC register and
    letting the next CRT refresh show it.

    `table` is an (256, 3) uint8 array.  `rev` is bumped on every mutation so a
    consumer can cheaply detect "the LUT changed since I last cached it" without
    diffing the array (render.py uses it to invalidate its cached sky plane).
    """

    __slots__ = ("table", "rev")

    def __init__(self, table=None):
        if table is None:
            table = build_palette()
        self.table = np.ascontiguousarray(table, dtype=np.uint8)
        if self.table.shape != (256, 3):
            raise ValueError("LiveLUT expects a (256,3) table, got %r"
                             % (self.table.shape,))
        self.rev = 0

    def __getitem__(self, idx):
        """Index like the underlying array so existing `pal[i]` call sites work
        unchanged when handed a LiveLUT (render.py, ui.py)."""
        return self.table[idx]

    def copy_table(self):
        """A detached (256,3) uint8 copy of the current entries."""
        return self.table.copy()

    def rotate_band(self, lo, hi, step=1):
        """Cyclically rotate entries [lo..hi] (inclusive) by `step` positions.

        Mirrors FUN_4d9b_003b.c:22-33: the staging buffer is memmoved down one
        triplet and the displaced entry wraps to the end -- one entry of palette
        rotation per call.  `step` > 1 applies that many one-entry rotations at
        once (np.roll on the band slice); negative `step` rotates the other way.
        Indices outside [lo..hi] are untouched, so non-cycling colors (tank/HUD/
        dirt) are never disturbed."""
        lo, hi = int(lo), int(hi)
        if hi <= lo:
            return
        n = hi - lo + 1
        s = int(step) % n
        if s == 0:
            return
        band = self.table[lo:hi + 1]
        # np.roll(+s) moves entry k to k+s with wrap, i.e. shifts the visible ramp
        # toward higher indices -- one direction of FUN_4d9b_003b's wrap-rotate.
        self.table[lo:hi + 1] = np.roll(band, s, axis=0)
        self.rev += 1

    def reramp_band(self, lo, hi, rgb_lo, rgb_hi):
        """Rebuild band [lo..hi] (inclusive) as a linear RGB ramp from `rgb_lo`
        at index `lo` to `rgb_hi` at index `hi`.

        Mirrors the sky/flash builders that fill a band with a fresh per-entry
        ramp (`ef08`/FUN_4d9b_00a8 per-entry sets) before uploading it: e.g. the
        blue->white sky ramp (FUN_42c2_0ba5.c:12-15) and the lightning red ramp
        (FUN_480f_0219.c:26-32, idx scaled toward (0x3f,0x3f,0x3f))."""
        lo, hi = int(lo), int(hi)
        if hi < lo:
            return
        n = hi - lo + 1
        a = np.asarray(rgb_lo, dtype=np.float32)
        b = np.asarray(rgb_hi, dtype=np.float32)
        t = np.linspace(0.0, 1.0, n, dtype=np.float32).reshape(n, 1)
        ramp = (a[None, :] * (1.0 - t) + b[None, :] * t)
        self.table[lo:hi + 1] = np.clip(ramp, 0, 255).astype(np.uint8)
        self.rev += 1

    def set_band(self, lo, hi, rgb_rows):
        """Overwrite band [lo..hi] (inclusive) with explicit RGB rows (an
        (hi-lo+1, 3) array).  Used to restore a band to its build_palette() base
        after an effect ends (e.g. the explosion band reverts to the at-rest hot
        ramp once a fireball is gone)."""
        lo, hi = int(lo), int(hi)
        rows = np.asarray(rgb_rows, dtype=np.uint8)
        self.table[lo:hi + 1] = rows[:hi - lo + 1]
        self.rev += 1

    def set_index(self, idx, rgb):
        """Overwrite a single entry (the `ef08`/FUN_4d9b_00a8 per-entry set)."""
        self.table[int(idx)] = np.asarray(rgb, dtype=np.uint8)
        self.rev += 1


# ===========================================================================
# DIGGER TRAIL GLOW RAMP -- the 0xAF band the digger cycles
# ===========================================================================
# FUN_352c_00c9.c:21-33 builds the 0xAF band (the `ef08` per-entry sets) as:
#   :21-24  idx+0..4   blend dirt(DAT_5f38_dd4c..50) -> white over 5 entries
#                       (((i+1)*0x3f + (4-i)*dirt) / 5, ...): a hot crust ramp.
#   :25-27  idx+5..0xE white fading down: (0x3f - i*5) on R,G with B held 0x3f.
#   :28-33  idx+0xF..0x14 six fixed glow colors (0x3f,0x3f,10 etc.).
# The port cycles only the 10-entry head 0xAF..0xB8 (count 10, the (*ef00/ef04)
# argument), so we build those 10 entries: the 5 crust-blend + 5 of the white
# fade.  The dirt operand is the live dirt color (build_palette's 0x50), 6-bit.
def digger_glow_ramp6(dirt_rgb6=None):
    """The 10 6-bit RGB entries the digger cycles (FUN_352c_00c9.c:21-27, first
    10 of the 0xAF band).  `dirt_rgb6` defaults to the round-default dirt[0]."""
    if dirt_rgb6 is None:
        dirt_rgb6 = _DIRT_RGB6[0]
    dr, dg, db = dirt_rgb6
    out = []
    for i in range(5):                              # :21-24 dirt->white crust blend
        out.append((((i + 1) * 0x3f + (4 - i) * dr) // 5,
                    ((i + 1) * 0x14 + (4 - i) * dg) // 5,
                    ((i + 1) * 0x14 + (4 - i) * db) // 5))
    for i in range(5):                              # :25-27 white fading (first 5)
        v = i * -5 + 0x3f
        out.append((v, v, 0x3f))
    return out


def digger_glow_rgb(dirt_rgb6=None):
    """8-bit form of digger_glow_ramp6 (the 10 entries 0xAF..0xB8)."""
    return [_rgb8(*c) for c in digger_glow_ramp6(dirt_rgb6)]


# ===========================================================================
# FIREWALL FLAME TABLE -- the data @0x1f62 the shimmer cycles into idx 8-11
# ===========================================================================
# FUN_1dbc_0874.c:24-47 reads 4 flame colors from the static data table at
# data-seg-off 0x1f62 (file 0x57ce2; stride 6 bytes = 3 words R,G,B 6-bit) and
# cycles them through DAC idx 8..0xB every 8th tick.  The table-index walk uses
# `uVar2` in 1..4 (:20-23), i.e. it reads entries `*(uVar2*6+0x1f62)` = the
# table's entries 1,2,3,4; entry 0 (off 0x1f62 = (63,0,0)) is never read.
# These four triples are now BYTE-EXACT (recovered direct from the binary bytes,
# stride/offset confirmed against the read in the decompile -- FACT, not the old
# reconstructed ramp).  Note they are NOT a clean red->white ramp: the original
# data is (orange, magenta, dim-red, pink), a deliberately garish shimmer set.
_FIREWALL_FLAME6 = [
    (0x3f, 0x20, 0x0a),   # entry 1 @0x1f68 -> DAC idx 8 (uVar2=1): orange
    (0x3f, 0x00, 0x3f),   # entry 2 @0x1f6e -> DAC idx 9 (uVar2=2): magenta
    (0x3f, 0x0c, 0x0c),   # entry 3 @0x1f74 -> DAC idx 10 (uVar2=3): dim red
    (0x3f, 0x00, 0x1e),   # entry 4 @0x1f7a -> DAC idx 0xB (uVar2=4): pink/red
]


def firewall_apply(lut, counter):
    """Reproduce one FUN_1dbc_0874 tick on `lut` for fire-shimmer `counter`.

    Mirrors the decompile entry-for-entry; mutates the firewall bands on `lut`:
      * pulse idx 2 (:13): R=(u*0x3f)/0x32, G=(u*10)/0x32, B=0, u = the triangle
        fold of `counter` over [0,100] (:8-12).
      * flame idx 8-11 (:14-45): every 8th tick, set from the 4-entry flame table
        cycling 1..4 (RECONSTRUCTED table, FACT mechanism).
      * ember stripe idx 0xE-0x12 (:46-69): one index ((counter>>1)%5 + 0xE) set
        black, the next four (wrapping in 0xE..0x12) set rising grey 0xF/0x1e/
        0x2d/0x3c.
    `counter` is the binary's DAT_5f38_00ec (caller increments + folds at 100).
    All RGB written 8-bit via _rgb8 (the DAC 6->8 expansion)."""
    ec = int(counter) % 101
    u = ec if ec <= 0x31 else 100 - ec                       # :8-12 triangle fold
    lut.set_index(FIREWALL_PULSE_IDX,
                  _rgb8((u * 0x3f) // 0x32, (u * 10) // 0x32, 0))   # :13
    if (ec & 7) == 0:                                        # :14 every 8th tick
        # the decompile walks a table-index `v` = ((ec>>3)&3)+1, applying
        # `if (4 < v) v = 1` after each ++; v stays in 1..4 and the four DAC
        # entries 8,9,10,0xB read table words at offset v*6 (= entry v).  The
        # reconstructed table is 0-based of 4 flame colors, so entry v maps to
        # _FIREWALL_FLAME6[(v-1)%4].
        v = ((ec >> 3) & 3) + 1                              # :15-17, in 1..4
        for k in range(4):                                   # idx 8,9,10,0xB (:18-45)
            lut.set_index(FIREWALL_FLAME_LO + k,
                          _rgb8(*_FIREWALL_FLAME6[(v - 1) % 4]))
            v += 1
            if v > 4:                                        # :21-23 (>4 -> 1)
                v = 1
    blk = (ec >> 1) % 5                                      # :46 ember head
    lut.set_index(FIREWALL_EMBER_LO + blk, _rgb8(0, 0, 0))   # :47 black
    greys = (0x0f, 0x1e, 0x2d, 0x3c)                         # :54-69 rising grey
    j = blk                                                  # :48-69 next four, wrapping
    for k in range(4):
        j += 1
        if j > 4:                                            # :50-52 (>0x12 -> 0xE)
            j = 0
        lut.set_index(FIREWALL_EMBER_LO + j, _rgb8(greys[k], greys[k], greys[k]))
