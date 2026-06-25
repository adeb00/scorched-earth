"""Save / Restore game (System Menu -> Save Game / Restore Game).

Mirrors the ORIGINAL'S FILE FRAMING, not its byte layout.  Catalog 18 section 3
(`score.cpp`, seg 400b; FUN_400b_04ab save / FUN_400b_0686 restore) fixes the
framing the port must reproduce:

  - a fixed magic signature at the head of the file, re-checked on load
    (FUN_1000_5923 memcmp), and
  - a version word that restore requires to match
    (`if ((iVar2 == 0) && (local_c == 0x18)) {...}`, catalog 18 s3.2).

Restore emits one of two guard strings on a bad header (catalog 18 s3.1, Fact
from strings_clean.txt):
  - `"%s" is not a saved game.`            (L<n>, signature mismatch)
  - `File "%s" was created by a different version.` (L1434, version mismatch)

This port uses its OWN serialization (the task permits it; the original 0xca-byte
per-tank record layout is not needed for a working save).  DIVERGENCE, documented:
the on-disk magic here is the port's own (`SCORPY1\x00`), NOT the DOS
`HB$a8...scorch` bytes (catalog 18 s3.1, raw `48 42 24 61 38 4f 73 63 6f 72 63 68`).
A `.sav` written here is a Python-port save and is intentionally NOT byte-
compatible with SCORCH.EXE; the magic exists to reject foreign / corrupt files
exactly as the original's memcmp does, not to claim DOS-format conformance.

Format (little-endian header, then a UTF-8 JSON body):

    offset  size  field
    0       6     MAGIC          b"SCORPY"
    6       2     version (u16)  SAVE_VERSION
    8       ...   JSON body      utf-8, the dict from `serialize(state)`

The numpy terrain grid is base64'd inside the JSON body (raw uint8 bytes plus
its (w, h) shape), so the body is a single self-describing text blob.

JSON is chosen over pickle deliberately: a `.sav` is loaded from a user-named
file, and `pickle.load` on an untrusted file executes arbitrary code.  JSON +
explicit `apply()` cannot, and the body is auditable.
"""
import base64
import json
import struct

import numpy as np

from . import constants as C
from .config import Config
from .game import GameState


# 6-byte port magic (NOT the DOS HB$a8...scorch bytes; see module docstring).
MAGIC = b"SCORPY"
# Bump when the serialized dict shape changes incompatibly.  Restore refuses any
# other value (the version-guard, catalog 18 s3.2: restore requires equality).
SAVE_VERSION = 1

_HEADER = struct.Struct("<6sH")          # magic, version word (little-endian u16)
_HEADER_LEN = _HEADER.size               # 8 bytes


class SaveError(Exception):
    """Raised by load() when a file is not a valid / compatible port save.

    The message mirrors the original's two guard strings (catalog 18 s3.1) so
    the UI can show the same class of error the DOS build showed."""


# cfg fields persisted with the save.  These are the Config dataclass fields the
# live round depends on; the whole Config is small, so all declared fields are
# saved and re-applied (mirrors the original carrying the cfg-derived globals
# into the save -- e.g. DAT_5f38_e342 round index, DAT_5f38_50d4 player count).
def _cfg_to_dict(cfg):
    from dataclasses import fields
    return {f.name: getattr(cfg, f.name) for f in fields(Config)}


def _cfg_from_dict(d):
    cfg = Config()
    from dataclasses import fields
    valid = {f.name for f in fields(Config)}
    for k, v in d.items():
        if k in valid:
            setattr(cfg, k, v)
    # live per-round runtime globals beside the cfg globals (config.__post_init__
    # seeds these; restore them explicitly so wind / live wall mode survive).
    cfg.wind = int(d.get("_wind", cfg.wind))
    cfg.live_elastic = int(d.get("_live_elastic", cfg.live_elastic))
    return cfg


# ---- per-tank (objects.Tank) -------------------------------------------------
def _tank_to_dict(t):
    """Every round-relevant Tank attribute.  Object references (guidance_target)
    are stored as a player index, resolved back in apply()."""
    gt = getattr(t, "guidance_target", None)
    return {
        "player_index": t.player_index,
        "name": t.name,
        "ai_class": t.ai_class,
        "reveal_type": t.reveal_type,
        "team_id": t.team_id,
        "color": t.color,
        "tank_icon": t.tank_icon,
        "mobile": bool(t.mobile),
        "x": int(t.x),
        "y": int(t.y),
        "half_width": t.half_width,
        "angle": int(t.angle),
        "power": int(t.power),
        "health": t.health,
        "alive": bool(t.alive),
        # defenses
        "shield_hp": t.shield_hp,
        "shield_item": t.shield_item,
        "shield_push": bool(t.shield_push),
        "shield_deflect": bool(t.shield_deflect),
        "shield_laserproof": bool(t.shield_laserproof),
        "shield_failproof": bool(t.shield_failproof),
        "parachute_deployed": bool(t.parachute_deployed),
        "parachute_threshold": t.parachute_threshold,
        "chute_up": t.chute_up,
        "contact_trigger": bool(t.contact_trigger),
        "selected_guidance": t.selected_guidance,
        "guidance_target_index": gt.player_index if gt is not None else None,
        "guidance_target_pt": list(t.guidance_target_pt)
                              if t.guidance_target_pt is not None else None,
        # economy
        "cash": t.cash,
        "cash_ceiling": t.cash_ceiling,
        "inventory": list(t.inventory),
        "selected_weapon": t.selected_weapon,
        "fuel_remainder": t.fuel_remainder,
        # scoring / stats (dict keys are attacker player-indices; JSON makes them
        # strings, re-keyed to int in apply()).
        "score": t.score,
        "win_counter": t.win_counter,
        "hits_this_round": {str(k): v for k, v in t.hits_this_round.items()},
        "hits_career": {str(k): v for k, v in t.hits_career.items()},
        # fall / AI scratch
        "fall_accum": t.fall_accum,
        "falling": bool(t.falling),
        "ai_tries": t.ai_tries,
        # sim_keys is set by the driver only in SIMULTANEOUS; default empty.
        "sim_keys": list(getattr(t, "sim_keys", []) or []),
    }


def _apply_tank(t, d, tanks_by_index):
    t.name = d["name"]
    t.ai_class = d["ai_class"]
    t.reveal_type = d.get("reveal_type", t.ai_class - 1 if t.ai_class else -1)
    t.team_id = d["team_id"]
    t.color = d["color"]
    t.tank_icon = d["tank_icon"]
    t.mobile = d["mobile"]
    t.x = d["x"]
    t.y = d["y"]
    t.half_width = d["half_width"]
    t.angle = d["angle"]
    t.power = d["power"]
    t.health = d["health"]
    t.alive = d["alive"]
    t.shield_hp = d["shield_hp"]
    t.shield_item = d["shield_item"]
    t.shield_push = d["shield_push"]
    t.shield_deflect = d["shield_deflect"]
    t.shield_laserproof = d["shield_laserproof"]
    t.shield_failproof = d["shield_failproof"]
    t.parachute_deployed = d["parachute_deployed"]
    t.parachute_threshold = d["parachute_threshold"]
    t.chute_up = d["chute_up"]
    t.contact_trigger = d["contact_trigger"]
    t.selected_guidance = d["selected_guidance"]
    gti = d.get("guidance_target_index")
    t.guidance_target = tanks_by_index.get(gti) if gti is not None else None
    pt = d.get("guidance_target_pt")
    t.guidance_target_pt = tuple(pt) if pt is not None else None
    t.cash = d["cash"]
    t.cash_ceiling = d["cash_ceiling"]
    t.inventory = list(d["inventory"])
    t.selected_weapon = d["selected_weapon"]
    t.fuel_remainder = d["fuel_remainder"]
    t.score = d["score"]
    t.win_counter = d["win_counter"]
    t.hits_this_round = {int(k): v for k, v in d.get("hits_this_round", {}).items()}
    t.hits_career = {int(k): v for k, v in d.get("hits_career", {}).items()}
    t.fall_accum = d["fall_accum"]
    t.falling = d["falling"]
    t.ai_tries = d["ai_tries"]
    if d.get("sim_keys"):
        t.sim_keys = list(d["sim_keys"])


# ---- economy (economy.Economy) ----------------------------------------------
def _economy_to_dict(econ):
    return {
        "price": list(econ.price),
        "demand_tally": list(econ.demand_tally),
        "nobuy": list(econ.nobuy),
        "demand_ema": list(econ.demand_ema),
        "ratio_ema": list(econ.ratio_ema),
        "available": [bool(b) for b in econ.available],
    }


def _apply_economy(econ, d):
    # Length-guard each list: the item table is fixed at 48 (weapons.NUM_ITEMS,
    # asserted in weapons.py); a save whose arrays do not match the build is from
    # an incompatible item table and must not be silently truncated.
    n = econ.n
    for key in ("price", "demand_tally", "nobuy", "demand_ema", "ratio_ema",
                "available"):
        vals = d.get(key)
        if vals is None or len(vals) != n:
            raise SaveError(
                f'"{key}" length {0 if vals is None else len(vals)} != item '
                f"count {n}: save was created by a different version.")
    econ.price = list(d["price"])
    econ.demand_tally = list(d["demand_tally"])
    econ.nobuy = list(d["nobuy"])
    econ.demand_ema = list(d["demand_ema"])
    econ.ratio_ema = list(d["ratio_ema"])
    econ.available = [bool(b) for b in d["available"]]


# ---- terrain grid (numpy uint8 W x H) ----------------------------------------
def _grid_to_dict(grid):
    g = np.ascontiguousarray(grid, dtype=np.uint8)
    return {
        "w": int(g.shape[0]),
        "h": int(g.shape[1]),
        "b64": base64.b64encode(g.tobytes()).decode("ascii"),
    }


def _grid_from_dict(d):
    w, h = int(d["w"]), int(d["h"])
    raw = base64.b64decode(d["b64"])
    expect = w * h
    if len(raw) != expect:
        raise SaveError(
            f"terrain payload {len(raw)} bytes != {w}x{h}={expect}: corrupt save.")
    return np.frombuffer(raw, dtype=np.uint8).reshape((w, h)).copy()


# =============================================================================
# Public API
# =============================================================================
def serialize(state):
    """GameState -> a plain JSON-able dict (no file I/O).  Exposed for tests."""
    def idx_of(tank):
        return tank.player_index if tank is not None else None

    return {
        "round_index": state.round_index,           # DAT_5f38_e342
        "phase": state.phase,
        "timer": state.timer,
        "message": state.message,
        "fire_index": state.fire_index,             # DAT_5f38_e4f4
        "firing_order": list(state.firing_order),   # DAT_5f38_e4f6
        "current_shooter_index": idx_of(state.current_shooter),
        "last_landing": list(state.last_landing) if state.last_landing else None,
        "winner_index": idx_of(state.winner),
        "ranking_indices": [t.player_index for t in state.ranking],
        "w": state.w,
        "h": state.h,
        "cfg": _cfg_to_dict(state.cfg),
        "_wind": int(state.cfg.wind),
        "_live_elastic": int(state.cfg.live_elastic),
        "tanks": [_tank_to_dict(t) for t in state.tanks],
        "economy": _economy_to_dict(state.economy),
        "terrain": _grid_to_dict(state.terrain.grid),
    }


def save(state, path):
    """Write `state` to `path`: 6-byte magic + version word + JSON body.

    Writes a fresh file (the original deletes-then-writes; catalog 18 s3.3 FLAG
    on the "ab" append mode notes the intended effect is a fresh blob).  Returns
    the number of body bytes written."""
    body = json.dumps(serialize(state), separators=(",", ":")).encode("utf-8")
    header = _HEADER.pack(MAGIC, SAVE_VERSION)
    with open(path, "wb") as fh:
        fh.write(header)
        fh.write(body)
    return len(body)


def load(path):
    """Read `path`, validate magic + version, return the serialized dict.

    Raises SaveError with a message mirroring the original's guard strings
    (catalog 18 s3.1) when the file is not a valid / compatible port save.  The
    UI shows the message verbatim.  OSError (missing/unreadable file) propagates
    unchanged -- a missing file is not a "bad save", it is an I/O failure the
    caller surfaces separately."""
    with open(path, "rb") as fh:
        head = fh.read(_HEADER_LEN)
        if len(head) < _HEADER_LEN:
            raise SaveError(f'"{path}" is not a saved game.')
        magic, version = _HEADER.unpack(head)
        if magic != MAGIC:
            # signature mismatch -> "not a saved game" (FUN_400b_0686 line 74).
            raise SaveError(f'"{path}" is not a saved game.')
        if version != SAVE_VERSION:
            # version-word mismatch -> "different version" (FUN_400b_0686 line 68;
            # the guard `local_c == 0x18`).
            raise SaveError(
                f'File "{path}" was created by a different version.')
        body = fh.read()
    try:
        data = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        # Header passed but the body is unreadable: a truncated / corrupt save.
        # This is not a success, so it must fail loudly (DTM 6.1) -- chain the
        # cause so the real decode error is not lost.
        raise SaveError(f'"{path}" is a corrupt saved game.') from exc
    return data


def apply(data, state=None):
    """Restore `data` (from load()) into a GameState.

    With `state=None` a fresh GameState is built from the saved cfg + dimensions
    and every tank is recreated, mirroring the original's restore that rebuilds
    the player array from the file.  With an existing `state` whose roster shape
    differs, a fresh one is still built (the save is authoritative); when the
    roster matches, the live objects are updated in place.  Returns the
    GameState."""
    cfg = _cfg_from_dict(data["cfg"])
    w, h = int(data["w"]), int(data["h"])

    tank_dicts = data["tanks"]
    rebuild = (state is None or len(state.tanks) != len(tank_dicts)
               or state.w != w or state.h != h)
    if rebuild:
        gs = GameState(cfg, w, h)
        for td in tank_dicts:
            gs.add_player(td["name"], td["ai_class"], td["team_id"],
                          td["tank_icon"])
    else:
        gs = state
        gs.cfg = cfg
        gs.economy.cfg = cfg

    tanks_by_index = {t.player_index: t for t in gs.tanks}
    for t, td in zip(gs.tanks, tank_dicts):
        _apply_tank(t, td, tanks_by_index)

    _apply_economy(gs.economy, data["economy"])
    gs.terrain.grid = _grid_from_dict(data["terrain"])

    gs.round_index = data["round_index"]
    gs.phase = data["phase"]
    gs.timer = data.get("timer", 0.0)
    gs.message = data.get("message", "")
    gs.fire_index = data.get("fire_index", 0)
    gs.firing_order = list(data.get("firing_order", list(range(len(gs.tanks)))))
    ll = data.get("last_landing")
    gs.last_landing = tuple(ll) if ll else None
    csi = data.get("current_shooter_index")
    gs.current_shooter = tanks_by_index.get(csi) if csi is not None else None
    wi = data.get("winner_index")
    gs.winner = tanks_by_index.get(wi) if wi is not None else None
    gs.ranking = [tanks_by_index[i] for i in data.get("ranking_indices", [])
                  if i in tanks_by_index]

    # transient in-flight state is not persisted (the original saves between
    # turns, not mid-volley): clear projectiles / effects so the restored round
    # resumes cleanly at its phase.
    gs.projectiles.clear()
    gs.explosions.clear()
    gs.beams.clear()
    gs.awaiting_human = False
    return gs
