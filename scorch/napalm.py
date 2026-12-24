"""Burning liquid for Napalm and Hot Napalm.

RECONSTRUCTED: the original moves 100 blobs with a flow solver that was never
recovered (catalog 12 s.7, FUN_36e6_000b / FUN_36e6_076c).  This keeps what is known
about it: 100 blobs drain down slopes, stack up only where the ground holds them, and
burn hotter in deep pools.  The heat strengths come from the weapon table.

A pool is a plain dictionary, so that it can be saved with the game.  Blobs live on a
coarse grid of CELL pixels and never share a cell.
"""
from . import damage

CELL = 3                 # pixels
BLOBS = 100              # Hot Napalm burns hotter, it is not more liquid
POUR = 4                 # blobs that come out per step
LIFE = 75                # steps a blob burns, give or take a quarter
FRAMES_PER_STEP = 2
CELLS_PER_STEP = 2       # how fast it falls and flows
REACH = 4                # on nearly flat ground, looks this many cells aside for a drop
BURN_EVERY = 6           # steps between burns
BURNS = 5                # burns it takes to do all the damage a pool can do
DEEP = 25                # blobs around a tank that count as a deep pool


def add(state, x, y, weapon):
    low = weapon.heat
    state.napalm = [*state.napalm, {
        "x": int(x) // CELL, "y": int(y) // CELL, "left": BLOBS, "step": 0, "frame": 0,
        "low": low, "high": weapon.params.get("deep_heat", low), "weapon": weapon,
        "blobs": [],          # [column, row, direction it prefers, steps left to burn]
        "burnt": {},          # tank number -> damage done so far
    }]


def spots(state):
    """Where to draw flames: a flat list x, y, x, y, ..."""
    return [v * CELL + CELL // 2 for pool in state.napalm for blob in pool["blobs"] for v in blob[:2]]


def step(state):
    for pool in state.napalm:
        pool["frame"] += 1
        if pool["frame"] % FRAMES_PER_STEP == 0:
            _step_pool(state, pool)
    state.napalm = [p for p in state.napalm if p["left"] or p["blobs"]]


def _step_pool(state, pool):
    pool["step"] += 1
    for blob in pool["blobs"]:
        blob[3] -= 1
    pool["blobs"] = [b for b in pool["blobs"] if b[3] > 0]
    taken = {(b[0], b[1]) for b in pool["blobs"]}

    def free(col, row):
        x, y = col * CELL + CELL // 2, row * CELL + CELL // 2
        return (0 <= x < state.w and y < state.h and (col, row) not in taken
                and not state.terrain.is_solid(x, y))

    # The lowest blobs move first and make room for the ones above.
    for blob in sorted(pool["blobs"], key=lambda b: -b[1]):
        taken.discard((blob[0], blob[1]))
        for _ in range(CELLS_PER_STEP):
            if not _flow(blob, free):
                break
        taken.add((blob[0], blob[1]))

    _pour(state, pool, taken, free)
    if pool["step"] % BURN_EVERY == 0:
        _burn(state, pool)


def _flow(blob, free):
    """Move one cell down, or sideways towards a drop.  Returns False when it rests."""
    col, row, way, _ = blob
    if free(col, row + 1):
        blob[1] += 1
        return True
    for side in (way, -way):
        for n in range(1, REACH + 1):
            if not free(col + side * n, row):
                break
            if free(col + side * n, row + 1):
                blob[0] += side
                blob[2] = side
                return True
    return False


def _pour(state, pool, taken, free):
    if pool["step"] > LIFE:
        pool["left"] = 0                    # no room, for example deep underground
    for _ in range(min(POUR, pool["left"])):
        # The shell went a little way into the ground, so start at the first open cell.
        row = next((r for r in range(pool["y"], pool["y"] - 10, -1) if free(pool["x"], r)), None)
        if row is None:
            return                          # crowded: wait for the rest to flow away
        life = LIFE * 3 // 4 + state.rng.pick(LIFE // 2)
        pool["blobs"].append([pool["x"], row, state.rng.pick(2) * 2 - 1, life])
        taken.add((pool["x"], row))
        pool["left"] -= 1


def _burn(state, pool):
    """Burn every tank that stands in the flames, harder where the pool is deep."""
    for tank in list(state.tanks):
        if not tank.alive:
            continue
        near = sum(abs(b[0] * CELL - tank.x) <= tank.half_width + CELL
                   and -12 <= b[1] * CELL - tank.y <= 2 * CELL for b in pool["blobs"])
        if not near:
            continue
        most = pool["low"] + (pool["high"] - pool["low"]) * min(1, near / DEEP)
        done = pool["burnt"].get(tank.player_index, 0)
        amount = min(-(-most // BURNS), int(most) - done)
        if amount > 0:
            pool["burnt"][tank.player_index] = done + amount
            state.current_weapon = pool["weapon"]
            damage.apply_tank_damage(state, tank, amount)
