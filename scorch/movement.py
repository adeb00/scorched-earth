"""Tank movement via fuel (manual SCORCH.DOC L1430 / catalog 02 section D).

Ground truth, all cited:

  Manual (1.5/SCORCH.DOC L1430, catalog 02_defenses.md:127-128):
    "Fuel Tanks allow you to move your tank, if it is equipped with treads.
     Each fuel tank will give you 10 units of fuel.  Each unit of fuel will let
     you move 1 pixel, less if you are going uphill.  To use fuel, choose f from
     the Tank Control Panel."
    (DOC L335-340: a wheelless icon is a fixed emplacement, cannot buy/use fuel,
     and is immobile for the round.)

  Decompile FUN_3667_0443.c (the fuel-move function):
    param_1 = signed direction step (+1 right / -1 left).
    iVar3 = tank.x + dir                          (+0xe = x; :23)  -> new x
    iVar7 = tank.y                                (+0x10 = y; :24)
    iVar5 = tank.x + half_width*dir               (+0x08 = half_width; :25)
                                                  -> the LEADING-edge column
    Probe the leading-edge column to find the new resting row (the two branches
    at :27 flat/step-down vs :39 step-up), counting the climb/drop in `local_8`
    / `local_14` (each capped at 4, i.e. a 1..3-pixel probe).  It then deducts
    that step count as fuel via FUN_3a16_0718(tank, cost) (:33 / :69), commits
    the new x/y (:74-75), and re-runs the tank-settle driver FUN_2975_0008 (:100)
    so the moved tank falls/settles exactly like a post-blast tank.

  Decompile FUN_3a16_0718.c (the fuel deduct; catalog 20_inventory_ab.md:87,141):
    tank+0xaa -= cost                                                 (:18)
    while (tank+0xaa < 0 && inventory[FUEL] > 0):                     (:19-23)
        tank+0xaa += 10 ;  inventory[FUEL] -= 1     # one tank == 10 units
    if (tank+0xaa < 0): tank+0xaa = 0                                 (:24-26)
    Net worth FUN_3a16_06e9 = inventory[FUEL]*10 + (tank+0xaa), so +0xaa is the
    tenths-of-a-tank REMAINDER and the inventory holds the bulk; total available
    fuel units = inventory[FUEL]*10 + remainder (catalog 20_inventory_ab.md:141).

  FUN_27a8_00f2 (catalog 20_inventory_aa.md:94): control-panel predicate
    "movement allowed (has fuel and is mobile)" -- the gate this module exposes
    as `can_move`.

FUEL MODEL (faithful, no game.py edit required):
  `Tank.fuel` (units available) == inventory[SLOT_FUEL]*10 + Tank.fuel_remainder,
  exactly FUN_3a16_06e9's net-worth form.  `fuel_remainder` is the live +0xaa
  counter, seeded at 0 (its construction value), so a freshly-set inventory of N
  Fuel Tanks yields N*10 units with NO separate round-seed hook -- consuming fuel
  mutates the remainder and borrows whole tanks from the inventory precisely as
  FUN_3a16_0718 does.  This keeps the "10 units per tank" derivation and the live
  counter as the same quantity, and needs nothing edited in the READ-ONLY
  game.py round loop.

COST CURVE (uphill costs more):
  Flat or downhill: 1 unit/pixel (manual; FUN_3667_0443 flat branch deducts 1).
  Uphill:           1 + rise units, where `rise` is the surface climb at the new
                    column, clamped to the engine's 1..3-pixel probe span
                    (FUN_3667_0443 caps local_8/local_14 at 4 => max 3 climb
                    steps charged).  The per-pixel curve's exact 16-bit branch
                    arithmetic is RECONSTRUCTED from that cap; the manual fact
                    ("more, less if uphill") and the cap are FACT.
"""
from . import weapons


# Engine probe span: FUN_3667_0443 walks at most 3 rows (local_8/local_14 run
# 1..3 before the `!= 4` terminal), so a single 1px move is charged at most 3+1
# fuel units (1 base + up to 3 climb).  Matching that cap keeps a steep wall from
# draining an absurd amount per pixel.
_MAX_CLIMB_CHARGE = 3
UNITS_PER_TANK = 10                  # FUN_3a16_0718.c:21 (`tank+0xaa += 10`)


def can_move(tank):
    """FUN_27a8_00f2: movement is allowed iff the tank is mobile (has wheels/
    treads) AND it has at least one fuel unit left.  Fixed emplacements never
    move (manual DOC L335-340)."""
    return bool(tank.mobile) and fuel_units(tank) > 0


def fuel_units(tank):
    """Total fuel units available = inventory[FUEL]*10 + remainder, the net-worth
    form of FUN_3a16_06e9 (catalog 20_inventory_ab.md:141)."""
    return tank.inventory[weapons.SLOT_FUEL] * UNITS_PER_TANK + tank.fuel_remainder


def _consume_fuel(tank, cost):
    """Deduct `cost` fuel units, faithful to FUN_3a16_0718.c:18-26:
    spend from the remainder, borrowing whole 10-unit tanks from the inventory
    when it underflows; floor the remainder at 0 when fuel runs out."""
    tank.fuel_remainder -= cost
    while tank.fuel_remainder < 0 and tank.inventory[weapons.SLOT_FUEL] > 0:
        tank.fuel_remainder += UNITS_PER_TANK
        tank.inventory[weapons.SLOT_FUEL] -= 1
    if tank.fuel_remainder < 0:
        tank.fuel_remainder = 0


def _surface_y(terrain, x):
    """Resting base-row Y for a tank centred at column x: one pixel above the
    column's topmost dirt (the same formula game._place_tanks / _settle_tank use,
    `column_top(x) - 1`)."""
    return max(2, terrain.column_top(x) - 1)


def _move_cost(terrain, old_y, new_y):
    """Fuel cost of one 1px horizontal step.  Y grows DOWN (catalog 11:412), so a
    SMALLER new_y means the surface rose = uphill.  Flat/downhill: 1 unit.
    Uphill: 1 + climb, clamped to the engine's probe span (_MAX_CLIMB_CHARGE)."""
    rise = old_y - new_y                 # >0 = surface climbed (uphill)
    if rise <= 0:
        return 1                          # flat or downhill: 1 unit/px (manual)
    return 1 + min(rise, _MAX_CLIMB_CHARGE)


def move_tank(state, tank, direction):
    """Move `tank` one pixel horizontally in `direction` (-1 left / +1 right),
    consuming fuel, and re-settle it onto the new surface.  Faithful to
    FUN_3667_0443.

    Returns True if the tank moved, False if it could not (immobile, out of fuel,
    or blocked at the field edge).  A False return is the original's beep/no-op
    (FUN_3667_0443 returns 0 when no commit happens; the caller MAY beep).
    """
    if direction not in (-1, 1):
        return False
    if not can_move(tank):               # FUN_27a8_00f2 gate
        return False

    terrain = state.terrain
    # Field edge clamp: tanks live in [half_width .. w-1-half_width] so the body
    # stays on-screen (mirrors the X clamp in the settle walk, catalog 11:415).
    new_x = tank.x + direction
    if new_x < tank.half_width or new_x > state.w - 1 - tank.half_width:
        return False                      # at the edge: no move (beep)

    new_y = _surface_y(terrain, new_x)
    cost = _move_cost(terrain, tank.y, new_y)
    # Can't afford this step?  No partial move (the original commits the whole
    # 1px step then deducts; with fuel >= 1 guaranteed by can_move, an uphill
    # step still spends what fuel remains and floors at 0 -- matching
    # FUN_3a16_0718's floor -- so a move with any fuel left always proceeds).
    _consume_fuel(tank, cost)
    tank.x = new_x
    tank.y = new_y

    # FUN_3667_0443.c:100 -> FUN_2975_0008: re-settle the moved tank exactly like
    # a post-blast tank (fall onto the new column, apply fall damage if it drops).
    # game._settle_tank is the port's faithful single-tank settle; it is the
    # READ-ONLY surface/fall authority and is reused here (no game.py edit).
    if tank.alive:
        state._settle_tank(tank)
    return True
