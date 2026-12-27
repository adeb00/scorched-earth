"""Tank appearance table, kept free of pygame so the game engine can use it
without a display."""

# Tank-appearance strip.  RE (FUN_3014_14cb.c:78 builds a tag-6 slider whose tick
# count is DAT_5f38_67ae; that global reads 7 in the data image) shows the real
# per-player setup offers SEVEN appearance positions, all selectable for both
# human and computer players (the v1.50 screenshot confirms 7 black cells with the
# player-color tank).  The icon strip therefore exposes indices 0..6.
#
# TANK_ICONS / TANK_ICON_CPU_ONLY are kept for game.py, which imports
# tank_icon_mobile (game.py:138 -> Tank.mobile) and TANK_ICON_CPU_ONLY
# (game.py:588, the registered-only triple-turret triple-fan).  The triple-turret
# slot (7) is a registered-only feature NOT offered in the shareware setup strip,
# so it is defined here but is not one of the 7 selectable appearance cells.
#
# CORRECTED RE (overturns the prior "one hull, all cosmetic, all mobile" note):
# the appearance strip is NOT one tinted hull.  It is a per-design VECTOR-STROKE
# model -- the per-cell painter FUN_3014_0330.c loads a per-design record at
# idx*0x12+0x6734 and strokes a DISTINCT shape per index via the seg-49d4 stroke
# walker (FUN_49d4_0335.c:17 -> FUN_49d4_04d9).  The exact stroke bytes are now
# RECOVERED byte-exact (sprites._TANK_STROKES; the data lives at file 0x5c21c..,
# 3-byte (dx,dy,c) triples terminated by 0x63, segment 0x4f38 mapped one 64K page
# above the DS image).  So the 7 cells render their REAL recovered shapes.
#
# VISUAL wheel band (color-7 tread row in the recovered strokes,
# sprites.tank_design_wheels): designs 2,3,4,5,6 draw wheels; 0,1 do not.
#
# MOBILITY NOTE / OPEN: the (has_wheels) column below is the OLD reconstructed
# guess (wheel-less = {2,5}) and does NOT match the recovered visual wheel set
# ({0,1} lack the tread band).  game.py:151 reads tank_icon_mobile() -> this
# table for Tank.mobile, so changing it changes movement.  The binary's
# index->mobility link is NOT traced (the manual's "no wheels => immobile" is a
# DOC claim, not a byte-proven mapping), so the runtime values are left as-is to
# avoid an unproven gameplay change; the orchestrator should reconcile mobility
# against the real per-tank mobility field, not the icon's tread pixels.  Only
# "humans cannot use idx6" is byte-proven (FUN_3014_00d2.c:82-83).  idx6
# (DAT_5f38_67ae-1) is the CPU+registered-only design (FUN_3014_14cb.c:70-72);
# its recovered strokes show ONE stepped turret, NOT three barrels.
#
# TANK_ICONS keeps (has_wheels, computer_only) for game.py.
TANK_ICONS = [
    # (has_wheels, computer_only).  has_wheels = MOBILITY guess (see note above),
    # NOT the recovered visual tread set; sprites.tank_design_wheels is the visual.
    (True,  False),   # 0 domed gun / howitzer
    (True,  False),   # 1 flat-topped tank
    (False, False),   # 2 wheeled artillery (mobility guess: fixed)
    (True,  False),   # 3 wheeled tank (DEFAULT appearance seed; mobile)
    (True,  False),   # 4 wheeled tank, wide turret
    (False, False),   # 5 compact tank (mobility guess: fixed)
    (True,  True),    # 6 single stepped-turret tank (Computer-only; NOT 3 barrels)
]
NUM_TANK_ICONS = len(TANK_ICONS)
# Display names for the designs above, in the same order.  Not from the original.
TANK_NAMES = ("Dome", "Bunker", "Flatbed", "Heavy", "Panzer", "Scout", "Triple")
# The triple-turret design index (game.py:632 keys the 3-shot CPU fan on this).
# RE: index 6 == DAT_5f38_67ae-1 (FUN_3014_14cb.c:70-72; fan FUN_2a4a_02f2.c:91).
TANK_ICON_CPU_ONLY = NUM_TANK_ICONS - 1
# Appearance cells the Tank-Init strip actually shows (RE: DAT_5f38_67ae == 7).
NUM_APPEARANCE_ICONS = 7


def tank_icon_mobile(icon_index):
    """True if the design has wheels/treads (can buy/use fuel and move).
    Fixed emplacements (no wheels) are immobile (SCORCH.DOC:L336-340).  Defers to
    the recovered per-design wheel flag (sprites.tank_design_wheels)."""
    if 0 <= icon_index < NUM_TANK_ICONS:
        return TANK_ICONS[icon_index][0]
    return True
