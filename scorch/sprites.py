"""Original Scorched Earth v1.5 sprites - REAL artwork extracted from the binary.

Provenance (all FACT, decoded from 1.5/SCORCH.EXE; the patched
scorch-re/patched-binary/SCORCH_FP.EXE carries byte-identical data):

  * The engine ships TWO embedded sprite tables in its data segment, decoded by
    the blitter `FUN_2f71_0000` (icons.cpp, seg 2f71).  Catalog 16 section 6.
      - Table A: base `5f38:0x3826`, 48 records, index [0, 0x2f]   (weapon/HUD/UI icons)
      - Table B: base `5f38:0x324a`, 12 records, index [0, 0x0b]   (cursors, parachute,
                                                                    tank, bomb, dome, crate)
    Data-segment file offset = 0x55d80 + seg_offset, so Table A is at file
    0x595a6 and Table B at file 0x58fca (verified: both decode cleanly, every
    record terminates with 0x9D inside the 125-byte stride).

  * Record format (FACT, from the table wrappers `FUN_2f71_00c7/_0135/_01a3`
    for A and `FUN_2f71_0210/_0280` for B, plus the blitter body):
        byte0 = xoff   (signed char, draw origin x bias)
        byte1 = yoff   (signed char, draw origin y bias)
        byte2 = width  (row stride in pixels)
        byte3.. = pixel bytes (SIGNED palette indices), row advances every
                  `width` pixels, until the terminator byte 0x9D (-99).
    Stride between records is 0x7d = 125 bytes (so <= 122 pixel bytes/record).

  * Blit modes (FACT, `FUN_2f71_0000.c:17-41`).  A pixel value of 0 is always
    transparent (skipped).  Otherwise:
        mode=0, color<0   -> plot fixed text color (UI glyph)
        mode=0, color>=0  -> plot abs(pixel) + color        (palette REMAP)
        mode!=0           -> plot only positive pixels, fixed `color`
    The tank/turret/weapon icons use the REMAP path (`abs(pixel)+color`), which
    is how one bitmap is tinted to each player's color band (catalog 16 section 6.3).

  * The in-PLAY tank BODY is per-design VECTOR-STROKE art, NOT one shared hull
    (this CORRECTS the prior claim of "exactly ONE tank hull shape").  The draw
    dispatch `FUN_4912_0007` calls, in order: (1) `FUN_49d4_0335 -> FUN_49d4_04d9`
    = the per-design stroke list (the real silhouette), (2) `FUN_4912_021f` = the
    barrel line + muzzle dot, (3) `FUN_4912_0526` ONLY when tank+0xc != 0 (a
    special-state fallback hull).  There are SEVEN distinct designs, one per
    appearance index, each a list of (dx,dy,shade) pixel triples; recovered
    byte-exact below as `_TANK_STROKES`.  The "triple-turret" (index 6) is a
    single-turret tank in the art (NOT 3 barrels); "fires 3 shots" is a firing
    mode (FUN_2a4a_02f2), not a 3-barrel icon.  See the tank section below for
    the full provenance and the recovered data location.

PALETTE NOTE: the 256-color palette is generated at runtime in the original
(DAT_5f38_6862, BLOCKED) - there is no static RGB table in the EXE.  The sprite
pixel bytes are palette INDICES.  For standalone rendering this module maps the
small index values the sprites actually use (1..20) to a legible inspection RGB
(`_VIS_RGB`).  When `scorch.palette.build_palette()` is importable, real bitmaps
can also be tinted through the recovered index bands via the `color` (remap base)
argument, exactly as the original does (`abs(idx)+color`).

COMPLETE STORED-PIXEL INVENTORY (audited exhaustively against the binary; see
the section banners further down for per-asset provenance).  The engine's ENTIRE
store of stored pixel data is exactly these six things:
  1. Sprite Table A    - 48 records  @ 5f38:0x3826  (`_TABLE_A_RAW`, below).
  2. Sprite Table B    - 12 records  @ 5f38:0x324a  (`_TABLE_B_RAW`, below).
  3. Proportional font - 161 glyphs   @ 5f38:0x70e4..0x94c5 (`_FONT_GLYPH_HEX`).
  4. Cursor arrow      - 28 (dx,dy)    @ 5f38:0x703a   (`CURSOR_POINTS`).
  5. Window icon       - shipped 1.5/SCORCH.ICO (32x32, 16 colors) (`_ICON_*`).
  6. Tank designs      - 7 stroke lists @ 4f38:0x649c.. (file 0x5c21c..)
                         (`_TANK_STROKES`, below; per-design (dx,dy,c) pixels).
There is NO third sprite-TABLE (the 5 blit wrappers reference only bases 0x3826
and 0x324a; Table B abuts Table A with no gap), NO embedded title/splash image
(`scorch.pcx` is a dead string - no PCX decoder is linked; this build draws titles
procedurally).  The 7 tank designs ARE stored pixel data, in the seg-0x4f38
stroke-triple form (a different encoding than the terminator-walk sprite tables),
recovered below.  Explosions / fizzle / smoke are procedural (filled circles +
LFSR), not stored bitmaps.  The file-dialog toolbar
(`FUN_4f19_4d75`) is a function-pointer dispatcher that reuses the font glyphs +
procedural primitives, not a separate bitmap set.

This module imports without a display.  pygame is imported lazily inside the
functions that build Surfaces.
"""
from __future__ import annotations

import math
import os

# --------------------------------------------------------------------------
# REAL sprite records, copied byte-for-byte out of 1.5/SCORCH.EXE.
# header = [xoff(s8), yoff(s8), width]; pixels (s8); terminator 0x9D.
# Index -> best-effort meaning is in _TABLE_*_NAMES below (the binary does NOT
# label per-index meaning - catalog 16 section 6.3 - so names are INFERENCE
# from the decoded shapes and are not load-bearing).
# --------------------------------------------------------------------------
_TABLE_A_RAW = [
    bytes.fromhex('0204070101010000000000010101010101010101000000009d'),
    bytes.fromhex('00030a01010101000000000000000101010101010101000001010101010101010100010101010101010100010101010000000000009d'),
    bytes.fromhex('010308010000000101010001010101010101080101010101010108010101010101010801000000010101009d'),
    bytes.fromhex('00030a01010100000101080800000101010101010808080001010101010108080800010101010101080808010101000001010808009d'),
    bytes.fromhex('00020b010100000000000000000000000100000000000000000000000100000000010100000000000100000100000100000000010001000000000000000000010100000000000000000001000000000000000000000100000000009d'),
    bytes.fromhex('00000b0009000000000000000a0009090900000000000a0a0a0009000000000000000a0000000000000800000000000000000008080800000000000000080808080800000000000000080808000000000000000000080000000000000b000000000000000c000b0b0b00000000000c0c0c000b000000000000000c009d'),
    bytes.fromhex('00000b000000000101010000000000000001000100010000000000010000010000010000000001000001000001000000010000000100000001000001000000010000000100000100000001000000010000000000000000000000000008000000080000000800080808000808080008080800080000000800000008009d'),
    bytes.fromhex('0201070003030303030003030303030303030300030003030303000300030300030303030300000003000300000000030303000000000000000000000003030300009d'),
    bytes.fromhex('0302060000020000000000000200000002000200000002000802000202080208080803080802080808030308080008080800009d'),
    bytes.fromhex('01010a000000020200000000000000000008030000000000000200020800000200000202000203000202000002080000080008020000030802020808080200020803030808030308020208030808030808080208030803080808080308000808080308080308009d'),
    bytes.fromhex('050501019d'),
    bytes.fromhex('0404030001000101010001009d'),
    bytes.fromhex('03030500100f0000110000130012000f120013001011000f0000000000101112139d'),
    bytes.fromhex('0301060f131211000000000000100000111000000f1200000f00131300101300120f0011120011100000000010001112130f009d'),
    bytes.fromhex('0101090000100f1312000000001100000000110000120000121100001000130013000010000f000f000f00110f00130010001000121300120011001100000000110012000012130f10000000130000000000001000000f101112130f009d'),
    bytes.fromhex('0301050000000006000000060000000006060006060600060006060600060600060000000600000000060600000000069d'),
    bytes.fromhex('02000700000000000606000000000606060000000600060000000006060006000606060006060600060606000600060600060006000000060006000000000606000600000000060606000000000006069d'),
    bytes.fromhex('030307000006000600000006000606060006060606000606060006000606060606060006000600060006060600000006060600009d'),
    bytes.fromhex('0202090000000606060000000000060600000600000606060006060606000600060606000606060006000600060600060606060600060006060006000006060606000000060606000600000000000006060000009d'),
    bytes.fromhex('00000bf9f914f9f9f9f9f9f9f9f9f9f9f914f914f9f9f9f9f9f9f914f91414f9f9f9f9f9f914f9f914f9f9f9f9f9f9f914f914f914f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f99d'),
    bytes.fromhex('00000bf9f914f9f9f9f914f9f9f9f9f9f914f91414f9f9f9f9f9f914f91414f914f9f9f9f914f9f914f914f9f9f9f9f914f914f91414f9f9f9f914f914f914f9f914f9f9f9f914f914f9f91414f9f9f9f9f914f9f91414f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f9f99d'),
    bytes.fromhex('00000bf9f914f9f9f9f914f9f9f9f9f9f914f91414f91414f9f9f914f91414f914f9f914f914f9f914f914f9f914f9f914f914f91414f91414f914f914f914f9f914f9f914f914f914f9f91414f9f914f9f914f9f914f9f9f914f9f914f914f9f91414f9f9f914f9f9f91414f9f914f9f9f9f9f914f9f914f9f914f99d'),
    bytes.fromhex('00000bf9f9f9f9f9f9f9f9f9f9f914f9f9f9f9f9f9f9f9f9f9f914f9f9f9f9f9f9f9f9f9f9f914f9f9f9f9f9f9f9f9f9f9f914f9141414141414f9f9f9f914f9f9f9f9f9f9f9f9f914f914f9f9f9f9f9f9f914f9f914f9f9f9f9f9f914f9f9f9f914f9f9f9f914f9f9f9f9f9f914f9f9f9f9f9f9f9f9f9f9f914f9f99d'),
    bytes.fromhex('00000bf9f9f914f9f9f9f9f9f9f914f9f9f914f9f9f9f9f914f914f914f9f9f9f9f914f9f9f914f9f9f914f914f9f9f9f9f914f914f914f9f9f9f9f9f9f914f9f9f9141414f9f9f914f914f9f9f9f9f9f9f914f9f914f9f9f9f9f9f914f9f9f9f914f9f9f9f914f9f9f9f9f9f914f9f9f9f9f9f9f9f9f9f9f914f9f99d'),
    bytes.fromhex('00000bf9f9f914f9f9f9f9f9f9f914f9f9f914141414141414f914f914f914f9f9f9f9f9f9f914f9f9f914f9f9f9f9f914f914f914f914f9141414f9f9f914f9f9f914f9f9f9f9f91414f9f9f9f914f9f9f914f91414f9f9f9f914f914f9f914f914f9f914f914f9f9f914f9f914f914f9f914f91414f9f9f91414f99d'),
    bytes.fromhex('030304000707000707070707070707000707009d'),
    bytes.fromhex('030305000707070007070707070707070707070707070700070707009d'),
    bytes.fromhex('00030b00000000070707000000000000000707070707000000000007070707070707000000000707070707070700000000070707070707070000000000070707070700000000000000070707000000009d'),
    bytes.fromhex('04030400070000000707000707070707070707000707009d'),
    bytes.fromhex('00010b070700070707000700070707000700070007070700070007000707070007070700000007070707070007000000000007000700070000000000000007000700000000000000000707000000000000000000000700000000009d'),
    bytes.fromhex('03010500000100000100000001000001000001010001010000010000010000000100000100009d'),
    bytes.fromhex('00000b000000010101010100000000000101010101010100000001fefe010101fefe010001fefefefe01fefefefe0101fefefefe01fefefefe010101010101fe010101010101010101fefefe01010101000101fefefefefe010100000001fefefefefe01000000000001010101010000009d'),
    bytes.fromhex('0103090000000008000001010008000008000001011308121108100f01010008000008000001010000000008000001019d'),
    bytes.fromhex('00010b01000000000000000000000001000000000000000000000001000000000000000000000001000000000000000000000001000100000000000000000001010000000000000000010101000000000000000000000000010101000000000000000101010100000000000001010101019d'),
    bytes.fromhex('00010b00000000010100000000000000000100000100000000000001000000000100000000000100000000010000000001000000000000010000000100000000000001000000010000000001000100010100000000000001010100010000000000000001000001000000000000000000009d'),
    bytes.fromhex('00030b000001000000000001000000010000000000000001000101010101010101010101000100000000000000010000000100000000000100009d'),
    bytes.fromhex('030005000001000000010101000100010001000001000000000100000000010000000001000000000100000100010001000101010000000100009d'),
    bytes.fromhex('00020b000000000000000000000100000000000000000001000000000000000000000100000000000001010000010000000001010000010100000000010000000000000000000001000000000000000001010000000000000000009d'),
    bytes.fromhex('00020b00000004040404040000000004040404040404040400040404000001000004040404000000000100000000040001000000010000000100000001000001000001000000000001000100010000009d'),
    bytes.fromhex('00020b000101000000000001010001010101010101010101010100000000000000000001010000080000000000000101000808080001010100010100000800000000000001010000000000000000000101010101010101010101019d'),
    bytes.fromhex('00030b0000000000010000000000000000000101010000000000000001010101010000000000000000010000000000000100000001000000010001010100000100000101019d'),
    bytes.fromhex('00000b000000000404040000000000000404000000040400000004000000000000000400000400000000000000040004000000000000000000040400000000000000000004040000000000000000000400040000000000000004000004000000000000000400000004040000000404000000000000040404000000009d'),
    bytes.fromhex('00000b000000000505050000000000000505000000050500000005000000010000000500000500000101010000050005000001010101010000050500000000010000000005050000000001000000000500050000000100000005000005000000000000000500000005050000000505000000000000050505000000009d'),
    bytes.fromhex('00000b000000040404040400000000000404040404040400000004040400000004040400040404000000000004040404040000000000000004040404000000000000000404040400000000000000040404040400000000000404040004040400000004040400000004040404040404000000000004040404040000009d'),
    bytes.fromhex('00000b000000050505050500000000000501010101010500000005010100000001010500050101000404040001010505010000040000000001050501000004040400000105050100000000040000010505010100040404000101050005010100000001010500000005010101010105000000000005050505050000009d'),
    bytes.fromhex('00010b0000010101010101010000000001f3f3f3f3f3010000000001f3f3f3f3f3010000000001f3f3f3f3f30100000000010101010101010000000101fc010101fc01010001fc010101fc010101fc01010101010101010101010101010101010101010101019d'),
    bytes.fromhex('02010700010101010100000100000001000101010101010101f2f2f2f2f20101f201f201f20101f2f201f2f20101f201f201f20101f2f2f2f2f201010101010101019d'),
    bytes.fromhex('0204070000010101000000010e0e0e0100010101010101019d'),
]

_TABLE_B_RAW = [
    bytes.fromhex('0102090000000001010100000000000100000001000000010000000000010100010001000000010001010100000000000000010000000000009d'),
    bytes.fromhex('0102090000010101000000000001000000010000000100000000000100000100000001000100010000000000010101000000000000000100009d'),
    bytes.fromhex('0202050000010000000101010001010101010000010000000001000000000100009d'),
    bytes.fromhex('0202050000010000000001000000000100000101010101000101010000000100009d'),
    bytes.fromhex('0000090000000001000000000000000101010000000000010001000100000001000001000001000101010100010101010001000001000001000000010001000100000000000101010000000000000001000000009d'),
    bytes.fromhex('0102090001000000000000000000010101010101010001010101010101010101010100000000000101000001000000000101000000000000000101000000000000009d'),
    bytes.fromhex('0100090000000101010000000000000100010000000000000100010000000000000100010000000000000100010000000000010100010100000001010000000101000001000000000001000101000000000001010100000000000000010101010101010101019d'),
    bytes.fromhex('00010b00000001010101010101010000010000000000000101000100000000000001f2010101010101010101f2f2010100000000000001f2f2010100010101010001f2f2010100000000000001f20100010000000000000101000001010101010101010000009d'),
    bytes.fromhex('00020b0000000101010101000000000001000000000001000000010000000000000001000100000000000100000001010000000001000000000101010101010101010101019d'),
    bytes.fromhex('00010b0001010101010101010100010101010101010101010101010000000000000001010000000100000001000000000001010101010101000000010101000000010101000001010100000001010100000101010000000101010000010101010101010101009d'),
    bytes.fromhex('0100090000000101010000000000000101010000000000000101010000000000000001000000000000010101010100000001000001000001000100000001000000010000000101010000000000010000000100000000010000000100000001010000000101009d'),
    bytes.fromhex('00010b0000010101010101010000000001000000000001000000000100000000000100000000010000000000010000000001010101010101000000010100010101000101000100010101000101010001010101010101010101010101010101010101010101019d'),
]

# Best-effort labels for the recovered shapes.  INFERENCE only (per-index
# meaning is not in the binary).  Keyed by index; the icon dispatch in the game
# selects by index, so callers can also use the raw index.
_TABLE_A_NAMES = {
    0: "arrow_small", 1: "shell_a", 2: "shell_b", 3: "shell_tail",
    4: "trajectory", 5: "guidance_cross", 6: "mirv_split", 7: "tree_burst",
    8: "napalm_a", 9: "napalm_b", 10: "dot", 11: "plus_small",
    12: "dirt_dither_a", 13: "dirt_dither_b", 14: "dirt_dither_c",
    15: "bolt_a", 16: "bolt_b", 17: "bolt_c", 18: "bolt_d",
    19: "clod_a", 20: "clod_b", 21: "clod_c", 22: "clod_streak_a",
    23: "clod_streak_b", 24: "clod_streak_c", 25: "ball_4", 26: "ball_5",
    27: "ball_big", 28: "ball_drop", 29: "spray", 30: "spark_star",
    31: "mine", 32: "fuse_box", 33: "roller_split", 34: "vee_split",
    35: "spread_h", 36: "spread_v", 37: "kick", 38: "parachute",
    39: "supply_box", 40: "fork", 41: "shield_ring_a", 42: "shield_ring_b",
    43: "shield_disc", 44: "force_shield", 45: "battery", 46: "fuel_can",
    47: "flag_small",
}
_TABLE_B_NAMES = {
    0: "cursor_dl", 1: "cursor_dr", 2: "aim_up", 3: "aim_down",
    4: "starburst", 5: "pointer", 6: "parachute", 7: "crate",
    8: "dome", 9: "tank_a", 10: "bomb_fins", 11: "tank_b",
}

# Legible inspection RGB for the low palette indices the sprites use.  NOT the
# runtime game colors (those are generated at runtime, BLOCKED).  abs(idx) is
# used because the remap path keys on magnitude.
_VIS_RGB = {
    0: (0, 0, 0),
    1: (230, 230, 230), 2: (255, 170, 60), 3: (255, 90, 40), 4: (120, 200, 255),
    5: (80, 140, 255), 6: (255, 240, 90), 7: (170, 120, 60), 8: (120, 120, 120),
    9: (255, 80, 80), 10: (80, 255, 80), 11: (255, 80, 255), 12: (80, 255, 255),
    13: (255, 220, 0), 14: (160, 160, 160), 15: (150, 95, 40), 16: (130, 82, 34),
    17: (170, 110, 50), 18: (110, 70, 30), 19: (190, 130, 70), 20: (90, 60, 30),
}


def _s8(b):
    return b - 256 if b >= 128 else b


def decode_record(rec):
    """Decode one raw sprite record into (xoff, yoff, width, height, pixels).

    `pixels` is a flat list of signed palette indices, row-major, length =
    width*height (last partial row, if any, is right-padded with 0).  Faithful
    to the walk in `FUN_2f71_0000`: read bytes until 0x9D, advancing a row every
    `width` pixels.
    """
    xoff = _s8(rec[0])
    yoff = _s8(rec[1])
    width = rec[2]
    px = []
    i = 3
    while i < len(rec) and rec[i] != 0x9D:
        px.append(_s8(rec[i]))
        i += 1
    height = (len(px) + width - 1) // width if width else 0
    if len(px) < width * height:
        px = px + [0] * (width * height - len(px))
    return xoff, yoff, width, height, px


# --------------------------------------------------------------------------
# Surface construction (pygame imported lazily).
# --------------------------------------------------------------------------
def _index_to_rgb(idx, color=None, pal=None):
    """Map a (positive, abs-taken) palette index to RGB.

    If `color` is given and a real palette `pal` (256x3) is available, follow the
    original remap: plot index (abs(idx)+color) through the palette.  Otherwise
    fall back to the legible inspection palette.
    """
    a = abs(idx)
    if color is not None and pal is not None:
        j = max(0, min(255, a + color))
        r, g, b = pal[j]
        return int(r), int(g), int(b)
    return _VIS_RGB.get(a, (255, 0, 255))


def _build_surface(rec, color=None, pal=None, scale=1):
    """Build a per-pixel-alpha pygame Surface from a sprite record.

    color/pal: optional real-palette remap (matches `abs(pixel)+color`).
    scale: integer nearest-neighbor upscale (tanks/icons are tiny).
    """
    import pygame

    xoff, yoff, w, h, px = decode_record(rec)
    surf = pygame.Surface((max(1, w * scale), max(1, h * scale)), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    for ry in range(h):
        for rx in range(w):
            v = px[ry * w + rx]
            if v == 0:
                continue  # transparent
            r, g, b = _index_to_rgb(v, color, pal)
            if scale == 1:
                surf.set_at((rx, ry), (r, g, b, 255))
            else:
                surf.fill((r, g, b, 255), (rx * scale, ry * scale, scale, scale))
    return surf


# Public name -> (table, index) registry so draw_icon can take a friendly name.
_ICON_REGISTRY = {}
for _i, _n in _TABLE_A_NAMES.items():
    _ICON_REGISTRY.setdefault(_n, ("A", _i))
for _i, _n in _TABLE_B_NAMES.items():
    _ICON_REGISTRY.setdefault("b_" + _n, ("B", _i))  # namespace B's dup names
# also expose every sprite by canonical "a<NN>" / "b<NN>" keys
for _i in range(len(_TABLE_A_RAW)):
    _ICON_REGISTRY["a%02d" % _i] = ("A", _i)
for _i in range(len(_TABLE_B_RAW)):
    _ICON_REGISTRY["b%02d" % _i] = ("B", _i)


def _raw(table, index):
    return (_TABLE_A_RAW if table == "A" else _TABLE_B_RAW)[index]


# The 48 Table-A weapon icons are authored against the shop's 21-colour palette
# uploaded to DAC band 0xAA..0xBE (FUN_1dbc_1aa8.c:26-47; 6-bit DAC, <<2 to 8-bit).
# The shop, inventory, and HUD all draw a weapon's icon by its SLOT through this
# band: get_sprite("A", slot, color=WEAPON_ICON_BASE, pal=weapon_icon_palette()).
WEAPON_ICON_BASE = 0xAA
_SHOP_ICON_RGB6 = [
    (0, 0, 0), (0x3f, 0x3f, 0), (0x3f, 0x0a, 0x0a), (0x3f, 0x3f, 0x3f),
    (0x3f, 0x17, 0x3f), (0x28, 0x0f, 0x0f), (0x26, 0x19, 0x11), (0x3f, 0, 0),
    (0x3f, 0x20, 0x0a), (0x3f, 0, 0x3f), (0x3f, 0x0c, 0x0c), (0x3f, 0, 0x1e),
    (0x0a, 0x0a, 0x1e), (0x0f, 0x0f, 0x0f), (0, 0, 0), (0x0f, 0x0f, 0x0f),
    (0x1e, 0x1e, 0x1e), (0x2d, 0x2d, 0x2d), (0x3c, 0x3c, 0x3c), (0x2d, 0x2d, 0x2d),
    (0x14, 0x14, 0x3c),
]
_weapon_icon_pal_cache = None


def weapon_icon_palette():
    """256x3 palette: the in-game base with the weapon-icon band (0xAA..0xBE)
    overlaid, so any weapon's real Table-A icon renders in its authored colours
    (FUN_1dbc_1aa8.c:26-47), NOT the _VIS_RGB inspection fallback."""
    global _weapon_icon_pal_cache
    if _weapon_icon_pal_cache is None:
        import numpy as _np
        try:
            from . import palette as _pal
            base = _np.array(_pal.build_palette(), dtype=_np.uint8)
            if base.shape[0] < 256:
                base = _np.vstack([base, _np.zeros((256 - base.shape[0], 3), _np.uint8)])
        except Exception:
            base = _np.zeros((256, 3), dtype=_np.uint8)
        for i, (r, g, b) in enumerate(_SHOP_ICON_RGB6):
            base[WEAPON_ICON_BASE + i] = (r << 2, g << 2, b << 2)
        _weapon_icon_pal_cache = base
    return _weapon_icon_pal_cache


def get_sprite(table, index, color=None, pal=None, scale=1):
    """Return a pygame Surface for one real sprite record.

    table: "A" (48 weapon/HUD icons) or "B" (12 cursor/parachute/tank/bomb).
    color: remap base; with `pal` (256x3) supplied, pixels plot as abs+color.
    """
    return _build_surface(_raw(table, index), color=color, pal=pal, scale=scale)


def get_table_a(color=None, pal=None, scale=1):
    """All 48 real Table-A sprites (weapon/HUD/UI icons) as Surfaces."""
    return [get_sprite("A", i, color, pal, scale) for i in range(len(_TABLE_A_RAW))]


def get_table_b(color=None, pal=None, scale=1):
    """All 12 real Table-B sprites (cursors, parachute, tank, bomb, ...)."""
    return [get_sprite("B", i, color, pal, scale) for i in range(len(_TABLE_B_RAW))]


def draw_icon(surf, x, y, name, color=None, pal=None, scale=1):
    """Blit a recovered icon by name (or "a<NN>"/"b<NN>" index key) at (x, y).

    Honors the sprite's own xoff/yoff draw bias, like the original blitter.
    Returns the (w, h) drawn, or None if the name is unknown.
    """
    key = name if name in _ICON_REGISTRY else None
    if key is None:
        # tolerate the B-table friendly names without the b_ prefix collision
        key = "b_" + name if ("b_" + name) in _ICON_REGISTRY else None
    if key is None:
        return None
    table, index = _ICON_REGISTRY[key]
    rec = _raw(table, index)
    xoff, yoff, w, h, _ = decode_record(rec)
    spr = _build_surface(rec, color=color, pal=pal, scale=scale)
    surf.blit(spr, (x + xoff * scale, y + yoff * scale))
    return (w * scale, h * scale)


def icon_names():
    """Sorted list of every name draw_icon accepts."""
    return sorted(_ICON_REGISTRY.keys())


# ==========================================================================
# Tank body - the REAL per-design VECTOR-STROKE art, recovered byte-exact from
# 1.5/SCORCH.EXE.  This replaces the prior procedural "fan" hull, which was a
# MIS-DECODE: the prior code anchored on FUN_4912_0526 (a fallback hull used only
# for the special-state branch, tank+0xc != 0) and built `(i+2,-i)` rows that
# widen going UP = an inverted fan with a vertical stick.  The NORMAL tank is NOT
# that function.  FUN_4912_0007 (the per-tank draw dispatch) calls, in order:
#   1. FUN_49d4_0335  -> FUN_49d4_04d9 : the DESIGN STROKE art (the real shape).
#   2. FUN_4912_021f                   : the barrel line + muzzle dot (aim angle).
#   3. FUN_4912_0526                   : ONLY when tank+0xc != 0 (special hull).
# So the authoritative tank silhouette is the design-stroke art (1), recovered
# below; FUN_4912_0526 is not used for the normal tank.
#
# STROKE FORMAT (FACT, from FUN_49d4_04d9.c:18,24 and FUN_49d4_0177.c:26,43-47):
#   * Per-design far-ptr table @ DS:0x673e/0x6740, stride 0x12, 7 designs
#     (FUN_49d4_0335.c:17 reads  *param_1*0x12 + 0x673e ).  Each ptr is seg:off
#     into segment 0x4f38.
#   * The pointed-at data is a list of 3-BYTE TRIPLES (dx, dy, c) terminated by a
#     byte 0x63 ('c').  dx,dy are SIGNED char pixel offsets from the tank origin;
#     c is a per-pixel SHADE index added to the tank's base color (FUN_49d4_037b
#     plots at color = c + tank.color, FUN_49d4_04d9.c:34/42).  The walk steps +3
#     bytes per pixel until the dx byte == 0x63.
#   * X is MIRRORED by facing: dx + tank.x when tank+0x94 == 1, else tank.x - dx
#     (FUN_49d4_04d9.c:20 vs 26).  The tank ORIGIN (dy==0) is the GROUND-CONTACT
#     / wheel row; dy<0 is UP the screen (turret above the wheels).  So the art
#     is right-side-up: wheels at the bottom, hull, turret on top.
#
# RECOVERY of the data location (the prior agent read at the WRONG offset and got
# garbage / no 0x63 terminator).  The naive  seg*0x10+off-0x9600  lands at file
# 0x4c21c (junk).  The real bytes are at 0x5c21c (delta +0x10000): segment 0x4f38
# is loaded one 64K page higher than the DS image, so for THIS segment the map is
#     file = seg*0x10 + off + 0x6a00 .
# Verified: idx0 ptr 4f38:649c -> file 0x5c21c, and all 7 designs decode as clean
# 3-byte-triple lists terminating in 0x63.  The 7 lists sit contiguous / back-to-
# back in the file at ASCENDING offsets 0x5c21c, 0x5c288, 0x5c2f7, 0x5c357,
# 0x5c3c0, 0x5c40b, 0x5c441 -- but that file order is NOT the design-index order.
# The design -> stroke mapping is the far-ptr table at DS:0x6734+idx*0x12 (off at
# +0xa, seg at +0xc), which is NOT monotonic in the file (dumped byte-exact from
# SCORCH_FP.EXE):
#   idx0 -> 0x5c21c  idx1 -> 0x5c3c0  idx2 -> 0x5c2f7  idx3 -> 0x5c357
#   idx4 -> 0x5c288  idx5 -> 0x5c40b  idx6 -> 0x5c441
# So _TANK_STROKES below is keyed by DESIGN INDEX: idx1 IS the 0x5c3c0 list (24
# triples), idx4 IS the 0x5c288 list (36 triples) -- do NOT re-sort to file order.
# Verified per-index against the pointer table by tests/test_re_equivalence.py
# system 7.  An independent file scan for "runs of small signed triples ending in
# 0x63" finds exactly these 7 runs, nothing else tank-shaped.  See the dumps below.
#
# DESIGN INDEX 6 ("triple-turret"): the recovered strokes show ONE stepped turret
# block (top pixels at columns -3,-2 only), NOT three barrels.  The "3 shots"
# behaviour (FUN_2a4a_02f2.c:91) is a firing mode, not a 3-barrel icon.  The icon
# is a single-turret wheeled tank.  No tank is drawn with 3 barrels.
# --------------------------------------------------------------------------
# The 7 recovered stroke lists, copied byte-for-byte from 1.5/SCORCH.EXE.
# Each entry is (dx, dy, c): dx,dy signed pixel offset from the tank origin
# (dy<=0 = up on screen, origin at the wheel/ground row), c = shade index.
# The shade values that occur are {0, 1, 2, 3, 7}; 0 is the darkest (outline),
# 7 is the wheel/tread band shade.
_TANK_STROKES = {
    0: [(-1,-4,0), (0,-4,0), (1,-4,0), (-3,-3,0), (-2,-3,0), (2,-3,0), (3,-3,0), (-3,-2,0), (3,-2,0), (-4,-1,0), (4,-1,0), (-4,0,0), (4,0,0), (-1,-3,1), (0,-3,1), (1,-3,1), (-2,-2,1), (2,-2,1), (-3,-1,1), (3,-1,1), (-3,0,1), (3,0,1), (-1,-2,2), (0,-2,2), (1,-2,2), (-2,-1,2), (2,-1,2), (-2,0,2), (2,0,2), (-1,0,3), (0,0,3), (1,0,3), (0,-1,3), (-1,-1,3), (1,-1,3)],
    1: [(-4,0,0), (-3,0,0), (-2,0,0), (-1,0,0), (0,0,0), (1,0,0), (2,0,0), (3,0,0), (4,0,0), (-4,-1,1), (-3,-1,1), (3,-1,1), (4,-1,1), (-4,-2,2), (4,-2,2), (-1,-1,1), (0,-1,1), (1,-1,1), (-1,-2,2), (0,-2,2), (1,-2,2), (-1,-3,2), (0,-3,2), (1,-3,2)],
    2: [(-5,-1,0), (5,-1,0), (-5,-2,0), (-4,-2,0), (-3,-2,0), (-2,-2,0), (5,-2,0), (4,-2,0), (3,-2,0), (2,-2,0), (-1,-2,1), (0,-2,1), (1,-2,1), (-4,0,7), (-3,0,7), (-2,0,7), (-1,0,7), (0,0,7), (1,0,7), (2,0,7), (3,0,7), (4,0,7), (-4,-1,7), (-2,-1,7), (0,-1,7), (2,-1,7), (4,-1,7), (-2,-3,2), (-3,-3,2), (-4,-4,2), (-4,-5,2)],
    3: [(-4,-1,0), (4,-1,0), (-4,-2,0), (-3,-2,0), (-2,-2,0), (-1,-2,0), (0,-2,0), (1,-2,0), (2,-2,0), (3,-2,0), (4,-2,0), (-3,-3,1), (-2,-3,1), (-1,-3,1), (0,-3,1), (1,-3,1), (2,-3,1), (3,-3,1), (-3,0,7), (-2,0,7), (-1,0,7), (0,0,7), (1,0,7), (2,0,7), (3,0,7), (-3,-1,7), (-1,-1,7), (1,-1,7), (3,-1,7), (-4,-3,2), (-2,-4,2), (-1,-4,2), (-3,-5,2), (-3,-6,2)],
    4: [(-5,-1,0), (5,-1,0), (-5,-2,0), (-4,-2,0), (-3,-2,0), (-2,-2,0), (5,-2,0), (4,-2,0), (3,-2,0), (2,-2,0), (-1,-2,1), (0,-2,1), (1,-2,1), (-1,-3,2), (0,-3,2), (1,-3,2), (-4,0,7), (-3,0,7), (-2,0,7), (-1,0,7), (0,0,7), (1,0,7), (2,0,7), (3,0,7), (4,0,7), (-4,-1,7), (-2,-1,7), (0,-1,7), (2,-1,7), (4,-1,7), (-3,-4,2), (-2,-4,2), (-1,-4,2), (0,-4,3), (1,-4,3), (2,-4,3)],
    5: [(-3,0,0), (-2,0,0), (-2,-1,0), (-1,-1,0), (3,-1,0), (-1,-2,0), (0,-2,0), (1,-2,0), (2,-2,0), (3,-2,0), (-1,-3,0), (-2,-4,0), (0,0,7), (0,-1,7), (1,0,7), (2,0,7), (2,-1,7)],
    6: [(-4,-1,0), (4,-1,0), (-4,-2,0), (-3,-2,0), (-2,-2,0), (-1,-2,0), (0,-2,0), (4,-2,0), (3,-2,0), (2,-2,0), (1,-2,0), (-3,-1,7), (-1,-1,7), (1,-1,7), (3,-1,7), (-3,0,7), (-2,0,7), (-1,0,7), (0,0,7), (1,0,7), (2,0,7), (3,0,7), (-4,-3,1), (-3,-3,1), (-2,-3,1), (-1,-3,1), (0,-3,1), (2,-3,1), (1,-3,1), (-4,-4,2), (-3,-4,2), (-2,-4,2), (-1,-4,2), (0,-4,2), (-3,-5,3), (-2,-5,3)],
}

# Per-design turret-MOUNT offsets (dx, dy) where the barrel pivots, read from the
# 18-byte design records at DS:0x6734+idx*0x12, words +2/+4 (signed).  FACT:
#   idx0 (0,0)  idx1 (0,-4)  idx2 (-3,-4)  idx3 (-2,-5)  idx4 (1,-5)
#   idx5 (-1,-4)  idx6 (-1,-5).  dy<0 = up.  The barrel (FUN_4912_021f) emanates
# from this mount at the aim angle.
_TANK_TURRET = {
    0: (0, 0), 1: (0, -4), 2: (-3, -4), 3: (-2, -5),
    4: (1, -5), 5: (-1, -4), 6: (-1, -5),
}

# word0 of each design record (DS:0x6734+idx*0x12); FACT 8,7,8,8,5,6,6.  RECOVERED
# meaning: word0 IS the per-design BARREL LENGTH in pixels (see _TANK_BARREL_LEN /
# Target 2).  It is the radius the aim sin/cos is scaled by (FUN_4912_021f).  Not
# part of the body shape (the strokes carry that); kept for provenance / callers.
_TANK_WORD0 = {0: 8, 1: 7, 2: 8, 3: 8, 4: 5, 5: 6, 6: 6}

# Whether a design has the color-7 wheel/tread band in its recovered strokes.
# FACT from the data: designs 0 and 1 have NO color-7 band (they are flat-based /
# domed bodies); 2,3,4,5,6 carry the wheel band.  (This is the VISUAL wheel
# presence; game.py's mobility table is separate -- see the report's note.)
_TANK_HAS_WHEELS = {i: any(c == 7 for (_, _, c) in _TANK_STROKES[i]) for i in range(7)}

NUM_TANK_DESIGNS = 7
TANK_ICON_COUNT = NUM_TANK_DESIGNS
# Per-design barrel length in source pixels (RECOVERED byte-exact, Target 2).
# FUN_4912_021f draws the aim line from the turret mount; its radius is tank[+0x2],
# committed at design-assign as ROUND(word0 * 1.0) = word0 (FUN_3014_10bd disasm
# @ file 0x27ec0: fld1 in FUN_3014_1bb4 @ file 0x1bc2 bytes 9b d9 e8, then
# fmulp/ROUND -> es:[bx+0x2]).  word0 = design record @ DS:0x6734+idx*0x12 =
# {8,7,8,8,5,6,6}.  So the barrel length is per-design, not the prior flat 8.
_TANK_BARREL_LEN = dict(_TANK_WORD0)         # {0:8,1:7,2:8,3:8,4:5,5:6,6:6}
_BARREL_LEN = _TANK_BARREL_LEN[0]            # default (design 0 = 8) for external callers


def _barrel_len(idx):
    """Per-design barrel length (pixels).  RECOVERED = design word0 (Target 2)."""
    return _TANK_BARREL_LEN.get(int(idx), _BARREL_LEN)

# Public, RGB-only "design table" kept for callers that introspect it
# (screens.py comments reference sprites.TANK_DESIGNS).  Now carries the RECOVERED
# facts per index instead of the old guessed knobs.
TANK_DESIGNS = [
    dict(strokes=_TANK_STROKES[i], turret=_TANK_TURRET[i], word0=_TANK_WORD0[i],
         wheels=_TANK_HAS_WHEELS[i])
    for i in range(NUM_TANK_DESIGNS)
]


def tank_design_wheels(idx):
    """True if design `idx` draws a wheel/tread band (color-7 row).  FACT from
    the recovered strokes: designs 2,3,4,5,6 have wheels; 0,1 do not.  This is the
    VISUAL test; game.py owns the mobility coupling (flagged in the report)."""
    if 0 <= idx < NUM_TANK_DESIGNS:
        return _TANK_HAS_WHEELS[idx]
    return True


def _design_strokes(idx):
    if 0 <= idx < NUM_TANK_DESIGNS:
        return idx
    return 0


def _shade_rgb(col, c):
    """Map a stroke SHADE index `c` to an RGB, from the team color `col`.

    RECOVERED color math (FACT, was previously mis-flagged BLOCKED).  The stroke
    walker plots each pixel at DAC index `c + base`, base = tank[0x1a] =
    player_index << 3 (FUN_49d4_04d9.c:34/42 -> FUN_49d4_037b; FUN_3a16_0320.c:28).
    The per-player 8-entry band [player*8 .. +7] IS written by a lifted function:
    the band writer FUN_3014_1a52 (whole band 0x00..0x4f, called at round init
    FUN_3014_00d2.c:31) and its per-player twin FUN_3014_19e5.  Both fill DAC
    indices via the per-entry-set far-ptr ef08 (FUN_4d9b_00a8) then block-upload
    them through eefc (FUN_4d9b_00db, which spins on the VGA retrace IN 0x3da & 8
    then OUT 0x3c8/0x3c9).  The prior "ZERO write to 0x00..0x4f" sweep only checked
    the single-register wrapper FUN_556b_0005; the band goes through the staging
    buffer + block upload instead.

    The per-slot rule is NOT a brightness ramp.  FUN_3014_1a52.c:17-44 (read
    byte-for-byte; FUN_3014_19e5.c:15-33 is identical per-player):
        slot (idx % 8) in {0,1,2,3,4,6} -> the team color, FLAT (no scaling)
        slot 5                          -> (0x3f,0x3f,0x3f) white (shield highlight)
        slot 7                          -> (0x1e,0x1e,0x1e) dark grey (tread/shadow)
        (CGA/mono video mode DAT_5f38_5110==6 -> all black; not modelled here.)
    Stroke shades {0,1,2,3} therefore all render as the SAME flat team color (the
    tank body is one solid hue); shade 7 is the fixed dark-grey tread band, the
    same grey for every team.  Slot +5 is the runtime health/shield slot (white at
    rest); +6 is the barrel pen (see _barrel_color).  6-bit DAC -> 8-bit is << 2:
    0x3f -> 252, 0x1e -> 120.
    """
    if c == 5:
        return (252, 252, 252)        # 0x3f<<2: white shield highlight (FUN_3014_1a52.c:23)
    if c == 7:
        return (120, 120, 120)        # 0x1e<<2: dark-grey tread/shadow (FUN_3014_1a52.c:28)
    # slots 0,1,2,3,4,6: flat team color (FUN_3014_1a52.c:35-37).
    r, g, b = col
    return (min(255, int(r)), min(255, int(g)), min(255, int(b)))


def _barrel_color(color):
    """The barrel pen.  RECOVERED (FACT): FUN_4912_021f.c:50 sets the line pen
    DAT_5f38_ee4e = tank[0x1a] + 4 = the player band's slot 4, which the band
    writer fills with the FLAT team color (FUN_3014_1a52.c:35-37, slot %8==4 ->
    team).  So the barrel is the same solid team hue as the body, not white and
    not a lightened tint.  (The earlier 0.55x+90 lighten was a guess.)"""
    r, g, b = color
    return (min(255, int(r)), min(255, int(g)), min(255, int(b)))


def _draw_strokes_into(surf, px, py, color, idx, facing=1, angle=90, scale=1,
                       barrel_rgb=None, draw_barrel=True):
    """Render design `idx` with its ORIGIN (the ground/wheel row, dy==0) at
    (px, py) in surf coords.  `facing` 1 = right (dx as-is), -1 = left (mirror x,
    FUN_49d4_04d9).  `angle` is render.py convention (0=E, 90=up, 180=W); the
    barrel is drawn from the design's turret mount at that angle.  `barrel_rgb`
    None = derive from the team color (faithful); pass an RGB to override."""
    import pygame

    strokes = _TANK_STROKES[_design_strokes(idx)]
    for (dx, dy, c) in strokes:
        sx = px + (dx if facing >= 0 else -dx) * scale
        sy = py + dy * scale
        rgb = _shade_rgb(color, c)
        if scale == 1:
            surf.set_at((sx, sy), (*rgb, 255))
        else:
            surf.fill((*rgb, 255), (sx, sy, scale, scale))
    if draw_barrel:
        # barrel from the turret mount at the aim angle (FUN_4912_021f geometry).
        # length = per-design word0 (RECOVERED, Target 2), not a flat 8.
        tx, ty = _TANK_TURRET.get(_design_strokes(idx), (0, 0))
        blen = _barrel_len(_design_strokes(idx))
        ox = px + (tx if facing >= 0 else -tx) * scale
        oy = py + ty * scale
        rad = math.radians(angle)
        bx = ox + int(round(math.cos(rad) * blen * scale))
        by = oy - int(round(math.sin(rad) * blen * scale))
        bcol = barrel_rgb if barrel_rgb is not None else _barrel_color(color)
        pygame.draw.line(surf, (*bcol, 255), (ox, oy), (bx, by),
                         max(1, scale))


def _design_bbox(idx):
    """(minx, maxx, miny, maxy) of design `idx`'s strokes in origin-relative
    pixels (origin at the wheel row; miny<=0)."""
    s = _TANK_STROKES[_design_strokes(idx)]
    xs = [p[0] for p in s]
    ys = [p[1] for p in s]
    return min(xs), max(xs), min(ys), max(ys)


def tank_silhouette(idx=0):
    """Return (width, height, set-of-(x,y)) of design `idx`'s strokes in bbox-
    local coords (top-left origin).  For tests / non-pygame rendering."""
    minx, maxx, miny, maxy = _design_bbox(idx)
    w = maxx - minx + 1
    h = maxy - miny + 1
    local = {(x - minx, y - miny) for (x, y, _) in _TANK_STROKES[_design_strokes(idx)]}
    return w, h, local


def get_tank_icons(colors=None, pal=None, scale=2, idx=0):
    """Return a list of tank Surfaces (design `idx`), one per requested color."""
    import pygame

    if colors is None:
        colors = [
            (255, 64, 64), (64, 128, 255), (64, 255, 64), (255, 255, 64),
            (255, 128, 0), (192, 64, 255), (0, 224, 224), (255, 128, 192),
            (160, 160, 160), (255, 255, 255),
        ]
    minx, maxx, miny, maxy = _design_bbox(idx)
    pad_top = (-miny + _barrel_len(idx) + 1)
    w = (maxx - minx + 3) * scale
    h = (pad_top + 2) * scale
    icons = []
    for col in colors:
        surf = pygame.Surface((w, h), pygame.SRCALPHA)
        surf.fill((0, 0, 0, 0))
        px = (-minx + 1) * scale
        py = (pad_top - 1) * scale       # origin (wheel row) near the bottom
        _draw_strokes_into(surf, px, py, col, idx, angle=90, scale=scale)
        icons.append(surf)
    return icons


def draw_tank(surf, x, y, icon_index, color, angle, scale=1, pal=None, facing=1):
    """Draw the chosen tank body + turret at (x, y).

    Signature per the task: (surf, x, y, icon_index, color, angle).
      x, y       : screen position of the tank's GROUND-CONTACT point (the design
                   origin, dy==0 row) - matches render.py's (t.x, t.y).
      icon_index : the tank's APPEARANCE/DESIGN index 0..6 (Tank.tank_icon).  Each
                   design is a distinct recovered stroke bitmap (FUN_49d4_0335 ->
                   FUN_49d4_04d9).  Out of range clamps to design 0.
      color      : RGB triple OR an int palette index (with `pal` supplied).
      angle      : aim angle, render.py convention (0=E, 90=up, 180=W).
      facing     : 1 = right, -1 = left (mirrors x, per FUN_49d4_04d9 tank+0x94).
    """
    if isinstance(color, int):
        if pal is not None:
            r, g, b = pal[max(0, min(255, color))]
            rgb = (int(r), int(g), int(b))
        else:
            rgb = _VIS_RGB.get(abs(color), (200, 200, 200))
    else:
        rgb = color
    _draw_strokes_into(surf, x, y, rgb, int(icon_index), facing=facing,
                       angle=angle, scale=scale)


def draw_tank_icon_cell(surf, box, color, design_index=0, triple=None,
                        grayed=False, wheels=None, scale=2):
    """Paint ONE Tank-Initialization appearance cell with its OWN design.

    Renders the recovered design `design_index` (0..6) tinted to `color`, centered
    in `box` (a pygame.Rect), barrel at rest (straight up).  `triple` and `wheels`
    are accepted for caller back-compat but ignored: the design's own recovered
    shape is authoritative (idx6 is a single-turret tank, NOT three barrels)."""
    design_index = int(design_index)
    rgb = (120, 120, 120) if grayed else color
    barrel = (150, 150, 150) if grayed else None   # None -> derive from color
    minx, maxx, miny, maxy = _design_bbox(design_index)
    # The drawn extent runs from the barrel tip (above the turret mount) down to
    # the wheel row (dy==0).  Center that whole extent in the cell.
    tx, ty = _TANK_TURRET.get(_design_strokes(design_index), (0, 0))
    top = min(miny, ty - _barrel_len(design_index))  # highest drawn pixel (most -ve)
    bottom = maxy                              # = 0 (wheel row)
    cx = box.centerx
    # vertical center: place origin so the [top, bottom] extent centers in box.
    extent_h = (bottom - top) * scale
    origin_y = box.centery + extent_h // 2 - (bottom * scale)
    _draw_strokes_into(surf, cx, origin_y, rgb, design_index, angle=90,
                       scale=scale, barrel_rgb=barrel)


# ==========================================================================
# REAL proportional BITMAP FONT - extracted byte-exact from 1.5/SCORCH.EXE.
#
# Provenance (FACT):
#   * Glyph table init `FUN_5571_0180` (decompiles/FUN_5571_0180.c) fills 256
#     descriptor slots with the blank-glyph pointer 5f38:0x70e4, then overrides
#     printable + extended codes with specific glyph data addresses (0x70e5 ..
#     0x94c5).  The descriptor array is the far-ptr pair DAT_5f38_f35a (offset)
#     / f35c (segment), one 4-byte far pointer per character code.
#   * Glyph data format (catalog 16 section 7; confirmed against the bytes):
#         byte0           = WIDTH in pixels (0 = blank / no glyph)
#         next 12*WIDTH   = 12 ROWS of `WIDTH` bytes, top to bottom;
#                           a NONZERO byte = a set (inked) pixel.
#     Cell height is 12 rows; cap height occupies rows ~3..9.
#   * Renderer `FUN_5589_0684` ("dotext") plots set pixels via DAT_5f38_eef4 at
#     the current text color DAT_5f38_6e2a and advances x by WIDTH+1 per glyph.
#     `FUN_5589_0b87` measures a string as sum(WIDTH+1).
#
# Data-segment file offset = 0x55d80 + seg_off, so the glyph block is file
# 0x5ce64 .. 0x5f245 (verified: every override offset lands inside it).
#
# Coverage: 161 glyphs.  All 95 printable ASCII (32..126) plus a CP437/Latin-1
# accented subset (128..173, 224..253).  Codes with a width-0 stub (e.g. 0x22
# double-quote, whose descriptor points at a 1-byte zero-width entry) render as
# blank - faithful to the binary, NOT an extraction gap.
#
# render.py currently substitutes a pygame SysFont; `get_font_glyph` /
# `render_text` / `font_text_width` here expose the AUTHENTIC glyphs so the port
# can drop the substitute.  Stored as "<width><12*width rows>" hex per code.
# --------------------------------------------------------------------------
_FONT_GLYPH_HEX = {
    32: "04000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000",
    33: "01000001010101010100010000",
    34: "00",
    35: "05000000000000000000000000000000000100010000010001000101010101000100010001010101010001000100000100010000000000000000000000",
    36: "05000000000000000000000000000000000101010001000100010100010000000101010000000100010100010001000101010000000000000000000000",
    37: "06000000000000000000000000010100000000010100000001000000000100000000010000000001000000000100000000010000000101000000000101000000000000000000000000",
    38: "05000000000000000000000000000000000101000001000001000100000100000101000101000001000100000100000101000100000000000000000000",
    39: "02000000000001000100010100000000000000000000000000",
    40: "03000000000000000000000001000100010000010000010000000100000001000000000000",
    41: "03000000000000000000010000000100000001000001000001000100010000000000000000",
    42: "05000000000000000000000000000000000000000001000100010001010100010101010100010101000100010001000000000000000000000000000000",
    43: "05000000000000000000000000000000000000000000000100000000010000010101010100000100000000010000000000000000000000000000000000",
    44: "03000000000000000000000000000000000000000000000000000101000101000100010000",
    45: "05000000000000000000000000000000000000000000000000000000000000010101010100000000000000000000000000000000000000000000000000",
    46: "02000000000000000000000000000000000101010100000000",
    47: "05000000000000000000000000000000000000000000000000000000000001000000010000000100000001000000010000000000000000000000000000",
    48: "05000000000000000000000000000000000101010001000000010100000001010000000101000000010100000001000101010000000000000000000000",
    49: "04000000000000000000000000000001000001010000000100000001000000010000000100000101010000000000000000",
    50: "05000000000000000000000000000000000101010001000000010000000001000000010000000100000001000000010101010100000000000000000000",
    51: "05000000000000000000000000000000000101010001000000010000000001000001010000000000010100000001000101010000000000000000000000",
    52: "05000000000000000000000000000000000000010000000101000001000100010101010100000001000000000100000000010000000000000000000000",
    53: "05000000000000000000000000000000010101010101000000000100010100010100000100000000010100000001000101010000000000000000000000",
    54: "05000000000000000000000000000000000000000100000101000001000000010101010001000000010100000001000101010000000000000000000000",
    55: "05000000000000000000000000000000010101010100000000010000000100000001000000010000000100000000010000000000000000000000000000",
    56: "05000000000000000000000000000000000101010001000000010100000001000101010001000000010100000001000101010000000000000000000000",
    57: "05000000000000000000000000000000000101010001000000010100000001000101010100000000010100000001000101010000000000000000000000",
    58: "02000000000000000000000101010100000101010100000000",
    59: "02000000000000000000000101010100000101010101000000",
    60: "04000000000000000000000000000000010000010000010000010000000001000000000100000000010000000000000000",
    61: "05000000000000000000000000000000000000000000000000000101010101000000000001010101010000000000000000000000000000000000000000",
    62: "04000000000000000000000000010000000001000000000100000000010000010000010000010000000000000000000000",
    63: "05000000000000000000000000000000000101010001000000010000000001000000010000000100000000000000000001000000000000000000000000",
    64: "05000000000000000000000000000000000101010001000000010100000001010001010101000101000100000000000101010100000000000000000000",
    65: "05000000000000000000000000000000000001000000010001000100000001010101010101000000010100000001010000000100000000000000000000",
    66: "05000000000000000000000000000000010101010001000000010100000001010101010001000000010100000001010101010000000000000000000000",
    67: "05000000000000000000000000000000000101010001000000010100000000010000000001000000000100000001000101010000000000000000000000",
    68: "05000000000000000000000000000000010101010001000000010100000001010000000101000000010100000001010101010000000000000000000000",
    69: "05000000000000000000000000000000010101010101000000000100000000010101000001000000000100000000010101010100000000000000000000",
    70: "05000000000000000000000000000000010101010101000000000100000000010101000001000000000100000000010000000000000000000000000000",
    71: "05000000000000000000000000000000000101010001000000010100000000010001010101000000010100000001000101010000000000000000000000",
    72: "05000000000000000000000000000000010000000101000000010100000001010101010101000000010100000001010000000100000000000000000000",
    73: "03000000000000000000010101000100000100000100000100000100010101000000000000",
    74: "05000000000000000000000000000000000001010100000001000000000100000000010000000001000100000100000101000000000000000000000000",
    75: "05000000000000000000000000000000010000000101000001000100010000010100000001000100000100000100010000000100000000000000000000",
    76: "05000000000000000000000000000000010000000001000000000100000000010000000001000000000100000000010101010100000000000000000000",
    77: "05000000000000000000000000000000010000000101010001010100010001010000000101000000010100000001010000000100000000000000000000",
    78: "05000000000000000000000000000000010000000101010000010101000001010001000101000001010100000101010000000100000000000000000000",
    79: "05000000000000000000000000000000000101010001000000010100000001010000000101000000010100000001000101010000000000000000000000",
    80: "05000000000000000000000000000000010101010001000000010100000001010000000101010101000100000000010000000000000000000000000000",
    81: "05000000000000000000000000000000000101010001000000010100000001010000000101000100010100000101000101010100000000000000000000",
    82: "05000000000000000000000000000000010101010001000000010100000001010000000101010101000100000100010000000100000000000000000000",
    83: "05000000000000000000000000000000000101010001000000010100000000000101010000000000010100000001000101010000000000000000000000",
    84: "05000000000000000000000000000000010101010100000100000000010000000001000000000100000000010000000001000000000000000000000000",
    85: "05000000000000000000000000000000010000000101000000010100000001010000000101000000010100000001000101010000000000000000000000",
    86: "05000000000000000000000000000000010000000101000000010100000001010000000101000000010001000100000001000000000000000000000000",
    87: "05000000000000000000000000000000010000000101000000010100000001010000000101000100010101000101010000000100000000000000000000",
    88: "05000000000000000000000000000000010000000100010001000001000100000001000000010001000001000100010000000100000000000000000000",
    89: "05000000000000000000000000000000010000000101000000010001000100000001000000000100000000010000000001000000000000000000000000",
    90: "05000000000000000000000000000000010101010100000000010000000100000001000000010000000100000000010101010100000000000000000000",
    91: "03000000000000000000010101010000010000010000010000010000010101000000000000",
    92: "05000000000000000000000000000000000000000000000000000100000000000100000000000100000000000100000000000100000000000000000000",
    93: "03000000000000000000010101000001000001000001000001000001010101000000000000",
    94: "05000000000000000000000000000000000000000000000100000001000100010000000100000000000000000000000000000000000000000000000000",
    95: "05000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000001010101010000000000",
    96: "03000000000000000000000000010000000100000001000000000000000000000000000000",
    97: "05000000000000000000000000000000000000000000000000000001010100000000000100010101010100000001000101010100000000000000000000",
    98: "05000000000000000000000000000000010000000001000000000101010100010000000101000000010100000001010101010000000000000000000000",
    99: "05000000000000000000000000000000000000000000000000000001010101010000000001000000000100000000000101010100000000000000000000",
    100: "05000000000000000000000000000000000000000100000000010001010101010000000101000000010100000001000101010100000000000000000000",
    101: "05000000000000000000000000000000000000000000000000000001010100010000000101010101010100000000000101010000000000000000000000",
    102: "03000000000000000000000001000100000100010101000100000100000100000000000000",
    103: "05000000000000000000000000000000000000000000000000000001010101010000000101000000010100000001000101010100000000010000010100",
    104: "05000000000000000000000000000000010000000001000000000101010100010000000101000000010100000001010000000100000000000000000000",
    105: "03000000000000000000000100000000010100000100000100000100010101000000000000",
    106: "03000000000000000000000001000000000001000001000001000001000001000001010100",
    107: "04000000000000000000000000010000000100000001000001010101000100000001010100010000010000000000000000",
    108: "03000000000000000000010100000100000100000100000100000100010101000000000000",
    109: "05000000000000000000000000000000000000000000000000000101000100010001000101000100010100010001010001000100000000000000000000",
    110: "05000000000000000000000000000000000000000000000000000101010100010000000101000000010100000001010000000100000000000000000000",
    111: "05000000000000000000000000000000000000000000000000000001010100010000000101000000010100000001000101010000000000000000000000",
    112: "05000000000000000000000000000000000000000000000000000101010100010000000101000000010100000001010101010001000000000100000000",
    113: "05000000000000000000000000000000000000000000000000000001010101010000000101000000010100000001000101010100000000010000000001",
    114: "04000000000000000000000000000000000000000001000101010100000100000001000000010000000000000000000000",
    115: "05000000000000000000000000000000000000000000000000000001010101010000000000010101000000000001010101010000000000000000000000",
    116: "03000000000000000000000000000100010101000100000100000100000001000000000000",
    117: "05000000000000000000000000000000000000000000000000000100000001010000000101000000010100000001000101010100000000000000000000",
    118: "05000000000000000000000000000000000000000000000000000100000001000100010000010001000000010000000001000000000000000000000000",
    119: "05000000000000000000000000000000000000000000000000000100000001010000000101000000010100010001000100010000000000000000000000",
    120: "05000000000000000000000000000000000000000000000000000100000001000100010000000100000001000100010000000100000000000000000000",
    121: "05000000000000000000000000000000000000000000000000000100000001010000000101000000010100000001000101010100000000010000010100",
    122: "05000000000000000000000000000000000000000000000000000101010101000000010000000100000001000000010101010100000000000000000000",
    123: "04000000000000000000000000000001010001000000010000010000000001000000010000000001010000000000000000",
    124: "01000000010101010101010000",
    125: "04000000000000000000000000010100000000010000000100000000010000010000000100010100000000000000000000",
    126: "05000000000000000000000000000001000101010001000000000000000000000000000000000000000000000000000000000000000000000000000000",
    128: "05000000000000000000000001010100010000000101000000000100000000010000000001000000010001010100010001000001000001000001010000",
    129: "05000000000000000000000001000100000100010000000000000100000001010000000101000000010100000001000101010100000000000000000000",
    130: "05000000000000000000000000000100000101000000000000000001010100010000000101010101010100000000000101010000000000000000000000",
    131: "05000000000000000100000001000100010000000100000000000001010100000000000100010101010100000001000101010100000000000000000000",
    132: "05000000000000000000000001000001000100000100000000000001010100000000000100010101010100000001000101010100000000000000000000",
    133: "05000000000000000000000001000000000001010000000000000001010100000000000100010101010100000001000101010100000000000000000000",
    134: "05000000000000000000000000010000000100010000000100000001010100000000000100010101010100000001000101010100000000000000000000",
    135: "04000000000000000000000000000000000000000000010101010000000100000000010101010001000100000100010100",
    136: "05000000000000000100000001000100010000000100000000000001010100010000000101010101010100000000000101010000000000000000000000",
    137: "05000000000000000000000001000100000100010000000000000001010100010000000101010101010100000000000101010000000000000000000000",
    138: "05000000000000000000000001000000000001010000000000000001010100010000000101010101010100000000000101010000000000000000000000",
    139: "03000000000000010001010001000000010100000100000100000100010100000000000000",
    140: "05000000000000000100000001000100010000000100000000000001010000000001000000000100000000010000000101000000000000000000000000",
    141: "03000000000000010000000101000000000101000001000001000001000101000000000000",
    142: "05000100010000010001000000000000000001000000010001000100000001010101010101000000010100000001010000000100000000000000000000",
    143: "05000001000000010001000000010000000001000000010001000100000001010101010101000000010100000001010000000100000000000000000000",
    144: "05000000000000000000000000000100000101000000000000000101010101010000000001010100000100000000010101010100000000000000000000",
    145: "09000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000101010001010100000000000100000001000101010101010101010000000100000000000101010101010100000000000000000000000000000000000000",
    146: "09000000000000000000000000000000000000000000000000000000000001000101010101000100010100000000010000000100000000010101010101010000010000000100000000010000000100000000010000000101010101000000000000000000000000000000000000",
    147: "05000000000000000100000001000100010000000100000000000001010100010000000101000000010100000001000101010000000000000000000000",
    148: "05000000000000000000000001000100000100010000000000000001010100010000000101000000010100000001000101010000000000000000000000",
    149: "05000000000000000000000001000000000001010000000000000001010100010000000101000000010100000001000101010000000000000000000000",
    150: "05000000000000000100000001000100010000000100000000000100000001010000000101000000010100000001000101010100000000000000000000",
    151: "05000000000000000000000001000000000001010000000000000100000001010000000101000000010100000001000101010100000000000000000000",
    152: "05000000000000000000000001000100000100010000000000000100000001010000000101000000010100000001000101010100000000010000010100",
    153: "05000100010000010001000000000000000101010001000000010100000001010000000101000000010100000001000101010000000000000000000000",
    154: "05000100010000010001000000000000010000000101000000010100000001010000000101000000010100000001000101010000000000000000000000",
    155: "05000000000000000000000000000000000000000000000000000001010101010000010101000100010101000001010101010000000000000000000000",
    156: "06000000000000000000000000000000000000000000000000000001010000000100000000010101000000000100000000000100000001000101010100000000000000000000000000",
    157: "07000000000000000000000000000000000000000000000001010100010001000000010000010000010100000100010001000001010000010000010000000100010001010100000000000000000000000000000000",
    158: "07000000000000000000000000000001010101000000010000000100000100000001000001000000010100010101010101010100000000010001000000000100010000000000010000000000000000000000000000",
    159: "07000000000000000000000000000000000000000000000000000101000000000100000100000001000000000000010000000000010101000000000001000000000000010000000100000100000000010100000000",
    160: "05000000000000000000000000000100000101000000000000000001010100000000000100010101010100000001000101010100000000000000000000",
    161: "03000000000000000001010100000000010100000100000100000100010100000000000000",
    162: "05000000000000000000000000000100000101000000000000000001010100010000000101000000010100000001000101010000000000000000000000",
    163: "05000000000000000000000000000100000101000000000000000100000001010000000101000000010100000001000101010100000000000000000000",
    164: "05000000000000000000010001010100010000000000000000000101010100010000000101000000010100000001010000000100000000000000000000",
    165: "05000000000100010101000100000000010000000101010000010101000001010001000101000001010100000101010000000100000000000000000000",
    166: "05000000000000000000000000000000000101010000000000010001010101010000000100010101010000000000010101010100000000000000000000",
    167: "05000000000000000000000000000000000101010001000000010100000001000101010000000000000000000000010101010100000000000000000000",
    168: "05000000000000000000000000000000000001000000000100000000010000000100000001000000000100000001000101010000000000000000000000",
    171: "06000000000000000000000000000000000000000100000001010100000100000100010000010101010101000001010001000100000100010000010101000000000000000000000000",
    172: "06000000000000000000000000000000000000000100000001010100000100000100010000010101000100000001010100000101010101010000000100000000000000000000000000",
    173: "01000001010101010101010000",
    224: "06000000000000000000000000000000000000000000000000000000000000000101000001010000010100010000000100010000010001000101000001000000000000000000000000",
    225: "05000000000000000000000000000000000000000001010101000100000001010001010001000000010101010100010000000001000000000000000000",
    226: "04000000000000000000000000000000000000000001010101010000010100000001000000010000000000000000000000",
    227: "06000000000000000000000000000000000000000000000000000000000000010101010101000100000100000100000100000100000100000100000100000000000000000000000000",
    228: "05000000000000000000000000000000010101010100010000010001000000000001000000010000000001000001010101010100000000000000000000",
    229: "06000000000000000000000000000000000000000000000000000000000000000001010101000101000000010000010000010000010000000101000000000000000000000000000000",
    230: "05000000000000000000000000000000000000000000000000000000000000000100000100010000010001000001000101010000010000000100000000",
    231: "06000000000000000000000000000000000000000000000000000000000000000101000001010000010100010000010000000000010000000000010000000000010000000000000000",
    232: "05000000000000000000000000000000010101010100000100000001010100010000000101000000010001010100000001000001010101010000000000",
    233: "05000000000000000000000000000000000101010001000000010100000001010101010101000000010100000001000101010000000000000000000000",
    234: "05000000000000000000000000000000000101010001000000010100000001010000000100010001000001000100010100010100000000000000000000",
    235: "04000000000000000000000000010101010001000100010000000101000100000101000001000101000000000000000000",
    236: "07000000000000000000000000000000000000000000000000000000000000000000000000000000000000000101000101000100000100000101000001000001000101000101000000000000000000000000000000",
    237: "05000000000000000000000000000000000000000000000000000001010101010000010101000100010101000001010101010000000000000000000000",
    238: "04000000000000000000000000000101010100000001000000010101000100000001000000000101010000000000000000",
    239: "05000000000000000000000000000000000101010001000000010100000001010000000101000000010100000001010000000100000000000000000000",
    241: "05000000000000000000000000000000000001000000000100000101010101000001000000000100000000000000010101010100000000000000000000",
    242: "05000000000000000000000000000000010000000000010100000000000101000001010001010000000000000000010101010100000000000000000000",
    243: "05000000000000000000000000000000000000000100000101000101000000000101000000000001010000000000010101010100000000000000000000",
    248: "04000000000000000000000000000101000100000101000001000101000000000000000000000000000000000000000000",
    252: "05000000000000000000000000000000010101010001000000010100000001010000000100000000000000000000000000000000000000000000000000",
    253: "03000000000000000000010101010001000100010101000000000000000000000000000000",
}
_FONT_ROWS = 12   # every glyph is 12 rows tall (FUN_5589_0684 plots rows 0..11)


def _font_decode(code):
    """Return (width, rows) for a character code, or (0, []) if absent.

    rows is a list of `_FONT_ROWS` lists, each `width` ints (0 = clear,
    nonzero = inked), exactly as walked by FUN_5589_0684."""
    h = _FONT_GLYPH_HEX.get(code)
    if h is None:
        return 0, []
    data = bytes.fromhex(h)
    w = data[0]
    rows = []
    p = 1
    for _ in range(_FONT_ROWS):
        rows.append(list(data[p:p + w]))
        p += w
    return w, rows


def font_glyph_width(code):
    """Pixel width of one glyph (0 if blank/absent).  Advance is width+1."""
    h = _FONT_GLYPH_HEX.get(code)
    return bytes.fromhex(h)[0] if h else 0


def font_text_width(s):
    """Pixel width of a string, matching FUN_5589_0b87: sum(width+1), and the
    `~` (0x7e) color-escape consumes no width (it is a color toggle)."""
    total = 0
    for ch in s:
        if ch == "~":
            continue
        total += font_glyph_width(ord(ch)) + 1
    return total


def get_font_glyph(code, rgb=(235, 235, 245), scale=1):
    """Build a per-pixel-alpha pygame Surface for one glyph code.

    rgb: ink color (the original uses the live text color DAT_5f38_6e2a).
    Returns a (max(1,width*scale) x 12*scale) Surface; transparent where clear.
    """
    import pygame

    w, rows = _font_decode(code)
    surf = pygame.Surface((max(1, w * scale), _FONT_ROWS * scale), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    r, g, b = rgb
    for ry in range(_FONT_ROWS):
        row = rows[ry] if ry < len(rows) else []
        for rx in range(w):
            if rx < len(row) and row[rx]:
                if scale == 1:
                    surf.set_at((rx, ry), (r, g, b, 255))
                else:
                    surf.fill((r, g, b, 255), (rx * scale, ry * scale, scale, scale))
    return surf


def render_text(s, rgb=(235, 235, 245), scale=1, spacing=1):
    """Render a string with the authentic bitmap font into one Surface.

    Mirrors FUN_5589_0684's advance (width + `spacing`).  The `~` color escape
    is NOT interpreted here (callers wanting two-color text should split the
    string); it is skipped so width matches font_text_width.
    """
    import pygame

    width = max(1, font_text_width(s) * scale)
    surf = pygame.Surface((width, _FONT_ROWS * scale), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    x = 0
    for ch in s:
        if ch == "~":
            continue
        code = ord(ch)
        w = font_glyph_width(code)
        if w:
            surf.blit(get_font_glyph(code, rgb, scale), (x * scale, 0))
        x += w + spacing
    return surf


def font_codes():
    """Every character code with a real (width>0) glyph, sorted."""
    return sorted(c for c in _FONT_GLYPH_HEX if font_glyph_width(c) > 0)


# ==========================================================================
# REAL mouse CURSOR (default arrow) - extracted byte-exact from SCORCH.EXE.
#
# Provenance (FACT):
#   * `FUN_54e7_06c0(0)` (select default shape, decompiles/FUN_54e7_06c0.c)
#     sets hotspot (DAT_5f38_f1ee/f1f0)=(0,0), nominal box 5x5
#     (f1f2/f1f4), point count DAT_5f38_f1f6 = 0x1c = 28, and copies 28 entries
#     of (dx, dy, color) from the static source arrays 5f38:703a (dx) / 703c
#     (dy) / 703e (color), stride 6 bytes (3 words), into the live shape arrays
#     DAT_5f38_f230/f232/f234.
#   * `FUN_54e7_0147` (show, FUN_54e7_0147.c) walks those 28 triplets: for each
#     it saves the background pixel at (dx+curX, dy+curY) then plots color[i].
#     `FUN_54e7_01c5` restores on hide.  Classic save-under software cursor.
#   * The (dx,dy) geometry below is read from file 0x55d80+0x703a.  The COLOR
#     word in the static data is 0 and is overwritten at runtime by
#     `FUN_54e7_0009`'s 6 params (the arrow body/outline colors); the port
#     supplies the color, so only geometry is stored here.  Geometry spans
#     dx 0..6, dy 0..6 (the diagonal tail runs past the nominal 5x5 box).
# --------------------------------------------------------------------------
CURSOR_HOTSPOT = (0, 0)         # FUN_54e7_06c0: f1ee/f1f0
CURSOR_POINTS = [
    (0, 0),  (0, 1),  (0, 2),  (0, 3),
    (0, 4),  (3, 4),  (4, 5),  (5, 6),
    (1, 0),  (2, 0),  (3, 0),  (4, 0),
    (1, 4),  (2, 3),  (3, 2),  (4, 1),
    (4, 3),  (5, 4),  (6, 5),  (1, 1),
    (1, 2),  (1, 3),  (2, 1),  (2, 2),
    (3, 1),  (3, 3),  (4, 4),  (5, 5),
]


def get_cursor(rgb=(255, 255, 255), scale=1):
    """Build the default arrow cursor as a per-pixel-alpha pygame Surface.

    rgb: arrow color (runtime-supplied in the original via FUN_54e7_0009).
    Returns (surface, hotspot) where hotspot is in scaled surface coords.
    """
    import pygame

    xs = [p[0] for p in CURSOR_POINTS]
    ys = [p[1] for p in CURSOR_POINTS]
    minx, maxx = min(xs), max(xs)
    miny, maxy = min(ys), max(ys)
    w = (maxx - minx + 1) * scale
    h = (maxy - miny + 1) * scale
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    r, g, b = rgb
    for (dx, dy) in CURSOR_POINTS:
        px = (dx - minx) * scale
        py = (dy - miny) * scale
        if scale == 1:
            surf.set_at((px, py), (r, g, b, 255))
        else:
            surf.fill((r, g, b, 255), (px, py, scale, scale))
    hotspot = ((CURSOR_HOTSPOT[0] - minx) * scale, (CURSOR_HOTSPOT[1] - miny) * scale)
    return surf, hotspot


# ==========================================================================
# WINDOW ICON - decoded byte-exact from the shipped 1.5/SCORCH.ICO (766 bytes).
#
# Provenance (FACT): standard Windows .ICO (ICONDIR type=1, 1 image), a 32x32
# 4-bpp (16-color) DIB: BITMAPINFOHEADER (40 bytes) + 16-entry BGRA palette +
# a bottom-up 4-bpp XOR color bitmap + a 1-bpp AND transparency mask.  README
# lists it as "Scorched Earth Icon for MS Windows".  This is the ONLY icon file
# the game ships; the DOS MZ EXE has no resource section (no embedded icon).
#
# Stored compactly: the 16-color palette (RGB), the 32x32 XOR bitmap as packed
# 4-bit indices (2 px/byte, row-major TOP-DOWN as decoded), and the 32x32 AND
# mask as packed bits (1 = transparent).
# --------------------------------------------------------------------------
_ICON_W, _ICON_H = 32, 32
_ICON_PALETTE = [
    (0, 0, 0),
    (128, 0, 0),
    (0, 128, 0),
    (128, 128, 0),
    (0, 0, 128),
    (128, 0, 128),
    (0, 128, 128),
    (128, 128, 128),
    (192, 192, 192),
    (255, 0, 0),
    (0, 255, 0),
    (255, 255, 0),
    (0, 0, 255),
    (255, 0, 255),
    (0, 255, 255),
    (255, 255, 255),
]
_ICON_XOR_HEX = (
    "000000000000000000000000000000000eeeeeeeeeeeeeeeeeeeeeeeebbbb0000eeeeeeeeeeeeeeeeeeeeeeeebbbb0000eee"
    "eeeeeeeeeeeeeeeeeeeeeebbb0770eeeeeeeeeeeeeeeeeeeeeeeeeebb0770eeeeeeeeeeeeeeeeeeeeeeeeeeee0770eeeeeee"
    "eeeeeeeeeeeeeeeeeeeee0770eeeeeeeeeeeeeeeeeeee0eeeeeee0770eeeeeeeeeeeeeeee0eeeeeeeee0e0770eeeeeeeeeee"
    "eeeeeeeeeeeeeeeee0770eeeeeeeeeeeee0eeeeeeeeeeeeee0770eeeeeeeeeeeeeeeeeeeeeeeeeeee0770eeeeeeeeeee0eee"
    "eeeeeeeeeeeee0770eeeeeeeeeeeeeeeeeeeeeeeeeeee0770eeeeeeeeeeeeeeeeeeeeeeeeeeee0770eeeeeeee9eeeeeeeeee"
    "eeeeeeeee0770eeeeeee9eeeeeeeeeeeeeeeeeeee0770eeee9e9eeeeeeeeeeeeeeeeeeeee0770eeee99eeeeeeeeeeeeeeeee"
    "eeeee0770beeee99eeeeeeeeeeeeeeeeeeeee0770abe99999999eeeeeeeeeeeeeeeee0770aab999999999eeeeeeeeeeeeeee"
    "e0770a02977777779eeeeeeeeeeeeeebb0770020970707079bbbeeeeeeeeeeeba077020207777777aaabbbbbbebbbbbaa077"
    "00202020202aaaaaaaaaabaaaaaaa0770202020202aaaaaaaaaaaaaaaaaaa0770020aaaaaaaaaaaaaaaaaaaaaaaaa077020a"
    "aaaaaaaaaaaaaaaaaaaaaaaaa077000000000000000000000000000000770007777777777777777777777777777700077777"
    "777777777777777777777777"
)
_ICON_AND_HEX = (
    "0000000300000003000000030000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000000"
    "0000000000000000000000000000000000000000e0000000e0000000"
)


def get_window_icon(scale=1):
    """Build the Scorched Earth window icon as a pygame Surface (RGBA).

    Transparent where the .ICO AND mask is set.  Suitable for
    pygame.display.set_icon (use scale=1; the OS expects ~32x32).
    """
    import pygame

    xor = bytes.fromhex(_ICON_XOR_HEX)
    andb = bytes.fromhex(_ICON_AND_HEX)
    w, h = _ICON_W, _ICON_H
    surf = pygame.Surface((w * scale, h * scale), pygame.SRCALPHA)
    surf.fill((0, 0, 0, 0))
    for y in range(h):
        for x in range(w):
            bi = y * w + x
            byte = xor[bi // 2]
            idx = (byte >> 4) if (bi & 1) == 0 else (byte & 0x0F)
            abyte = andb[bi // 8]
            transparent = (abyte >> (7 - (bi & 7))) & 1
            if transparent:
                continue
            r, g, b = _ICON_PALETTE[idx]
            if scale == 1:
                surf.set_at((x, y), (r, g, b, 255))
            else:
                surf.fill((r, g, b, 255), (x * scale, y * scale, scale, scale))
    return surf


# ==========================================================================
# TITLE-SCREEN MOUNTAIN - the digitized grayscale granite photo on the main
# menu's right panel.  REAL artwork, decoded byte-exact from the shipped
# 1.5/*.MTN files via port.mtn (the verified .MTN decoder).
#
# Provenance (FACT):
#   * The main-menu builder FUN_4755_0283 draws a "picture" object (vtable
#     5f38:0x5078) immediately BEFORE the title text: it stores 0x5078 into a
#     local (FUN_4755_0283.c:2031) then calls the picture DRAW dispatcher
#     FUN_323a_083f (FUN_4755_0283.c:2095).  Right after, :2128 draws the
#     "Scorched Earth" 3D title (FUN_5589_0c6d), :2150 "The Mother of All
#     Games", :2169 "** Shareware Version **", and the bottom copyright.  So
#     the title panel paints a bitmap MOUNTAIN behind the title text -- it is
#     NOT a pure-procedural title.  (This corrects 16_video.md:339, which is
#     right only about scorch.pcx: that PCX string is dead, no PCX decoder is
#     linked -- the title image is an .MTN, not a PCX.)
#   * The picture object holds only a filename (FUN_3c44_056a) chosen by
#     find_mtn_file = FUN_3c44_0676: it globs *.mtn, validates the magic
#     'M''T' 0xBE 0xEF + a 10-name whitelist + dims, and returns the Nth valid
#     file for an index param (FUN_3c44_0676.c:47-69).  The title's index is
#     RNG-selected by the caller; the exact title seed is NOT statically
#     isolated, so WHICH mountain shows on a given boot is RECONSTRUCTED, not
#     FACT.  We default to ROCK001 (a granite cliff matching the El-Capitan /
#     Half-Dome style title art); any whitelisted file may be passed.
#   * The .MTN itself is the digitized photo: ROCK001..006 carry near-neutral
#     16-level GRAYSCALE/tan ramps (e.g. ROCK005 palette = greys 165/148/132,
#     SNOW001 = 90/222/214) -- these are the "scanned mountains" the manual
#     mentions, stored as terrain silhouettes.  Decode is byte-exact (port.mtn,
#     verified consuming all 10 files with 0 bytes leftover).
#
# Sky note (RECONSTRUCTED): in the original the area above the mountain is the
# DAC sky color (a single index, ef24) and the .MTN's own sky_index (0) is
# white/transparent; the purple->magenta vertical GRADIENT seen on the title is
# supplied here (the engine's runtime DAC sky is not statically recoverable as
# RGB -- 16_video.md s.2).  The gradient endpoints are caller-supplied so the
# menu owns the look; see render.make_title_backdrop.
# --------------------------------------------------------------------------
TITLE_MTN_DEFAULT = "ROCK001.MTN"
# The 10-name whitelist enforced by find_mtn_file (FUN_3c44_0676), verbatim
# (strings_clean.txt:1599-1608); upper-cased to match the shipped filenames.
TITLE_MTN_WHITELIST = (
    "ICE001.MTN", "ICE002.MTN", "ICE003.MTN",
    "ROCK001.MTN", "ROCK002.MTN", "ROCK003.MTN", "ROCK004.MTN",
    "ROCK005.MTN", "ROCK006.MTN", "SNOW001.MTN",
)


def _data_dir():
    """Absolute path to the shipped 1.5/ data directory.

    Mirrors game.GameState's resolution (game.py:110): the project root is three
    parents up from this module, and the data ships in 1.5/ beside scorch/.
    """
    base = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base, "1.5")


def title_mountain_path(name=None):
    """Resolve a title-mountain .MTN to an absolute path, or None if absent.

    `name` defaults to TITLE_MTN_DEFAULT; it MUST be one of the whitelist names
    (find_mtn_file's contract).  Returns None when the file is not present so
    callers can fall back to a gradient-only backdrop rather than fail.
    """
    fname = (name or TITLE_MTN_DEFAULT)
    if fname.upper() not in TITLE_MTN_WHITELIST:
        return None
    path = os.path.join(_data_dir(), fname)
    return path if os.path.exists(path) else None


def load_title_mountain(name=None):
    """Decode a title .MTN into an RGBA pygame Surface (ground only; sky alpha 0).

    Returns a pygame.Surface of size (width, height) from the .MTN header, with
    GROUND pixels in the file's own (digitized grayscale) palette at full alpha
    and the unstored SKY left fully transparent, so the caller can composite the
    mountain over any sky.  Returns None when the file is unavailable.

    Byte-exact: pixels come straight from port.mtn.decode (palette indices) +
    the file palette; no resampling of color.  Geometric scaling is the caller's
    job (render.make_title_backdrop), done aspect-preserving.
    """
    import pygame
    import numpy as np
    from port import mtn

    path = title_mountain_path(name)
    if path is None:
        return None
    hdr = mtn.parse_header(path)
    palette = hdr["palette"]                       # list of (r,g,b), len ncolors
    grid = mtn.decode(path)                         # (h, w) int16, -1 = sky
    h, w = grid.shape
    surf = pygame.Surface((w, h), pygame.SRCALPHA)
    # Build an (h, w, 4) RGBA array: ground = palette[idx] opaque, sky = alpha 0.
    pal = np.array(palette, dtype=np.uint8)         # (ncolors, 3)
    sky_mask = grid < 0
    idx = np.where(sky_mask, 0, grid).astype(np.intp)
    rgb = pal[idx]                                  # (h, w, 3)
    alpha = np.where(sky_mask, 0, 255).astype(np.uint8)
    rgba = np.dstack([rgb, alpha])                  # (h, w, 4)
    # pygame surfarray wants (w, h, 4); transpose rows/cols.
    pygame.surfarray.blit_array(
        surf, np.ascontiguousarray(rgba[:, :, :3].transpose(1, 0, 2)))
    # blit_array sets RGB; set the alpha plane separately (per-pixel alpha).
    alpha_wh = np.ascontiguousarray(alpha.transpose(1, 0))
    pygame.surfarray.pixels_alpha(surf)[:, :] = alpha_wh
    return surf
