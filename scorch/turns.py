"""Run the game one turn at a time and record each turn as a replay.

This is the server's entry point into the engine.  Nothing here needs pygame or
a display.  The flow for one shot is:

    gs = load_game(blob)
    take_shot(gs, player, angle, power, weapon)
    replay = play_turn(gs)
    blob = dump_game(gs)

play_turn() stops at the next turn boundary, so each replay holds one shot.  When
needs_play(gs) is still true an AI is up next: call play_turn() again.

Sounds are captured through the one shared `sfx` object, so a process must run
one turn at a time; play_turn() holds a lock for that.
"""
import base64
import io
import pickle
import threading
import zlib

import numpy as np

from . import constants as C
from . import napalm
from . import weapons
from .game import (GameState, TURN_START, AIM, ROUND_END, SHOP, GAME_OVER,
                   SYNC_AIM, SYNC_VOLLEY, FIRING, SETTLE)
from .objects import Tank
from .rng import Rng
from .sound import sfx
from .weapons import Item

FPS = 60
MAX_TURN_FRAMES = FPS * 120          # safety stop; normal turns take 1-5 seconds
MAX_TAIL_FRAMES = FPS * 4            # longest wait for leftover effects to fade
SAVE_FORMAT = 1                      # bump when old rooms can no longer be loaded

# Lists of visual effects, sent as the engine keeps them.
_EFFECTS = ("explosions", "beams", "plasma_rings", "death_fountains", "throe_fx",
            "active_bolts", "flashes", "trace_marks")
_TANK_FIELDS = ("x", "y", "angle", "health", "alive", "shield_hp", "shield_item",
                "color", "score")

_NOT_FLYING = ("laser", "plasma", "riot_wedge")     # these go off at the tank itself

_lock = threading.Lock()


class TurnError(ValueError):
    """A player asked for something the rules do not allow right now."""


class SaveFormatError(ValueError):
    """The saved game came from an incompatible version."""


def new_game(cfg, width, height, players, seed):
    """Create a game.  `players` is a list of GameState.add_player() kwargs."""
    if cfg.play_mode != C.PLAYMODE_SEQUENTIAL:
        raise ValueError("only Sequential play is supported")
    gs = GameState(cfg, width, height, rng=Rng(seed))
    for p in players:
        gs.add_player(**p)
    gs.new_game()
    gs.hits = []
    return gs


# ------------------------------------------------------------------ save / load
# A room is pickled whole, because effects that are still pending between turns
# (such as a lightning kill) hold references to tanks.  Only ever load blobs this
# server wrote itself: unpickling data from a player would let them run code.
class _Pickler(pickle.Pickler):
    def persistent_id(self, obj):
        if obj is sfx:
            return "sfx"
        if isinstance(obj, Item) and weapons.ITEMS[obj.idx] is obj:
            return ("item", obj.idx)
        return None


class _Unpickler(pickle.Unpickler):
    def persistent_load(self, pid):
        return sfx if pid == "sfx" else weapons.ITEMS[pid[1]]


def dump_game(gs):
    buf = io.BytesIO()
    _Pickler(buf, protocol=4).dump(gs)
    return bytes([SAVE_FORMAT]) + zlib.compress(buf.getvalue(), 6)


def load_game(blob):
    if not blob or blob[0] != SAVE_FORMAT:
        raise SaveFormatError("this game was saved by a different version")
    return _Unpickler(io.BytesIO(zlib.decompress(blob[1:]))).load()


# --------------------------------------------------------------- player actions
def take_shot(gs, player_index, angle, power, weapon):
    """Fire for a human player, after checking the request against the rules."""
    shooter = gs.current_shooter
    if gs.phase != AIM or shooter is None or shooter.ai_class != C.AI_HUMAN:
        raise TurnError("nobody can fire right now")
    if shooter.player_index != player_index:
        raise TurnError("it is not your turn")
    for name, value, top in (("angle", angle, 180), ("power", power, 1000),
                             ("weapon", weapon, weapons.NUM_ITEMS - 1)):
        if type(value) is not int or not 0 <= value <= top:
            raise TurnError(f"{name} must be a whole number from 0 to {top}")
    if not weapons.ITEMS[weapon].offensive or not shooter.has_ammo(weapon):
        raise TurnError("you do not have that weapon")
    shooter.angle, shooter.power, shooter.selected_weapon = angle, power, weapon
    with _lock:
        gs.pending_sounds = _record_sounds(gs.fire)


# --------------------------------------------------------------------- replays
def needs_play(gs):
    """True while the game can move on without a human decision."""
    return gs.phase in (TURN_START, FIRING, SETTLE)


def play_turn(gs):
    """Run to the next turn boundary and return the replay as JSON-ready data.

    `start` is the full picture; each frame then holds only what changed.  When
    the game then waits for people, the replay also covers effects fading out,
    because nothing moves on the server until the next turn."""
    if gs.phase in (SYNC_AIM, SYNC_VOLLEY) or not needs_play(gs):
        raise TurnError("the game is waiting for a player")
    with _lock:
        previous = picture(gs)
        grid = gs.terrain.grid.copy()
        start = full_picture(gs)
        frames = []
        sounds = gs.__dict__.pop("pending_sounds", [])
        acted = gs.phase != TURN_START
        tail = noted = 0
        while True:
            if len(frames) >= MAX_TURN_FRAMES:
                raise RuntimeError("turn did not finish")
            before = gs.phase
            sounds += _record_sounds(lambda: gs.update(1 / FPS))
            if gs.hits and len(gs.hits) != noted:
                # Now, because at its next turn a tank raises a new shield.
                noted = len(gs.hits)
                gs.left = {hit[0]: (gs.tanks[hit[0]].health, gs.tanks[hit[0]].shield_hp) for hit in gs.hits}
            current = picture(gs)
            frame = {k: v for k, v in current.items() if v != previous[k]}
            patch = _land_changes(grid, gs.terrain.grid)
            if patch:
                frame["land"] = patch
                grid = gs.terrain.grid.copy()
            if gs.lightning_hits:
                frame["lightning"] = _plain(gs.lightning_hits)
            if sounds:
                frame["sounds"] = sounds
                sounds = []
            frames.append(frame)
            previous = current
            if gs.phase == AIM and not gs.current_shooter.alive:
                gs.phase = SETTLE             # lightning struck the tank whose turn it is
            if gs.phase in (AIM, ROUND_END, SHOP, GAME_OVER):
                tail += 1
                if tail > MAX_TAIL_FRAMES or not _effects_fading(gs):
                    break
                continue
            acted = acted or gs.phase in (FIRING, SETTLE)
            if gs.phase == TURN_START and before != TURN_START and acted:
                break
        return {"fps": FPS, "size": [gs.w, gs.h], "start": start, "frames": frames}


def take_log(gs):
    """What happened since the last call, for the shot log.  None if nothing did.

    Holds the shot as it was fired (or {"player", "retreat"}), where it `land`ed and
    all damage in `hits`, added up per tank and cause: "shot", "fall" or "lightning".
    `left` is what every tank that was hit had after the last hit: [player, health, shield]."""
    shot, hits, last = gs.shot, {}, {}
    for player, cause, health, shield in gs.hits or ():
        hit = hits.setdefault((player, cause), {"player": player, "cause": cause,
                                                "health": 0, "shield": 0, "dead": False})
        hit["health"] += health
        hit["shield"] += shield
        if health:
            last[player] = hit
    for player, hit in last.items():           # nothing hurts a tank after it is destroyed
        hit["dead"] = not gs.tanks[player].alive
    gs.shot, gs.hits = None, []
    if not shot and not hits:
        return None
    entry = {**(shot or {"player": None}), "hits": list(hits.values())}
    if gs.left:
        entry["left"] = [[i, *values] for i, values in sorted(gs.left.items())]
    if shot and gs.last_landing and "weapon" in shot \
            and weapons.ITEMS[shot["weapon"]].behavior not in _NOT_FLYING:
        entry["land"] = gs.last_landing
    gs.left = None
    return _plain(entry)


def _effects_fading(gs):
    return bool(gs.flashes or gs.active_bolts or gs._digger_cycle or gs.speech)


def _record_sounds(action):
    heard = []
    previous = sfx.recorder
    sfx.recorder = lambda event, kw: heard.append([event, _plain(kw)])
    try:
        action()
    finally:
        sfx.recorder = previous
    return heard


def picture(gs):
    """Everything all players may see, except the land."""
    pic = {name: _plain(getattr(gs, name)) for name in _EFFECTS}
    # A bomblet of the Funky Bomb also has a number, so that the browser can draw its arc.
    pic["shots"] = [[p.sx, p.sy, p.weapon.idx, *([p.state["bomblet"]] if "bomblet" in p.state else [])]
                    for p in gs.projectiles if p.active]
    pic["napalm"] = napalm.spots(gs)
    pic["tanks"] = [_tank(t) for t in gs.tanks]
    pic["speech"] = _plain(gs.speech)
    pic["shooter"] = _plain(gs.current_shooter)
    pic["phase"] = gs.phase
    pic["wind"] = int(gs.cfg.wind)
    pic["sky"] = gs.live_sky
    pic["round"] = gs.round_index
    return pic


def full_picture(gs):
    """picture() plus the land: all a phone needs to start drawing."""
    return dict(picture(gs), land=_land_patch(gs.terrain.grid, 0, 0))


def _tank(t):
    d = {name: _plain(getattr(t, name)) for name in _TANK_FIELDS}
    descent = getattr(t, "chute_descent", None)
    if descent:                       # drawn drifting down; it has already landed
        i = min(int(descent["i"]), len(descent["path"]) - 1)
        d["chute"] = _plain(descent["path"][i])
    return d


def _plain(v):
    """Copy engine data into JSON types.  Tanks become their player number."""
    if v is None or isinstance(v, (bool, int, str)):
        return v
    if isinstance(v, float):
        return round(v, 1)
    if isinstance(v, Tank):
        return v.player_index
    if isinstance(v, Item):
        return v.idx
    if isinstance(v, dict):
        return {str(k): _plain(x) for k, x in v.items()}
    if isinstance(v, (list, tuple, set)):
        return [_plain(x) for x in v]
    if isinstance(v, np.ndarray):
        return _plain(v.tolist())
    if isinstance(v, np.generic):
        return _plain(v.item())
    raise TypeError(f"cannot put {type(v).__name__} in a replay")


def _land_changes(old, new):
    changed = old != new
    if not changed.any():
        return None
    xs = np.flatnonzero(changed.any(axis=1))
    ys = np.flatnonzero(changed.any(axis=0))
    x, y = int(xs[0]), int(ys[0])
    return _land_patch(new[x:xs[-1] + 1, y:ys[-1] + 1], x, y)


def _land_patch(area, x, y):
    """[x, y, width, height, data]; data is zlib + base64, one column at a time."""
    raw = zlib.compress(np.ascontiguousarray(area).tobytes(), 6)
    return [x, y, area.shape[0], area.shape[1], base64.b64encode(raw).decode("ascii")]
