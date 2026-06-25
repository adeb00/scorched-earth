"""scorch.cfg schema: the 49 config keys, defaults, and enum orderings.

Verbatim from scorch-re/catalogs/03_config_schema.md (all 49 KEY=%spec keys)
and catalog 13 section 0 (enum default-byte bindings).  Defaults are the v1.5
manual built-in defaults, EXCEPT FLATLAND / RANDOM_LAND / USELESS_ITEMS /
TUNNELLING, which follow the binary's no-scorch.cfg parser defaults
(FUN_22a5_0005.c): those four disagree with the manual and the binary is the
chosen authority (port/DEFAULTS_AUDIT.md).
"""
from dataclasses import dataclass, field, fields, asdict

from . import constants as C

# Enum token -> internal index (catalog 13 s.0; SCORING/TEAM/PLAY_MODE/PLAY_ORDER
# default-byte verified).
SCORING = {"BASIC": 0, "STANDARD": 1, "GREEDY": 2}
TEAM_MODE = {"NONE": 0, "STANDARD": 1, "CORPORATE": 2, "VICIOUS": 3}
PLAY_MODE = {"SEQUENTIAL": 0, "SYNCHRONOUS": 1, "SIMULTANEOUS": 2}
PLAY_ORDER = {"RANDOM": 0, "LOSERS-FIRST": 1, "WINNERS-FIRST": 2, "ROUND-ROBIN": 3}
# ELASTIC live sub-mode order (catalog 13 s.0 note on DAT_5f38_5156, 0..7):
ELASTIC = {"NONE": 0, "WRAP": 1, "PADDED": 2, "RUBBER": 3,
           "SPRING": 4, "CONCRETE": 5, "RANDOM": 6, "ERRATIC": 7}
# FIX 2026-06-25: Concrete<->Wrap were SWAPPED.  Parser FUN_22a5_0005 byte-resolved:
# idx1=4f38:278e "Wrap-around", idx5=4f38:27af "Concrete".  physics.py keys on the
# index (mode 1 = opposite-edge wrap per FUN_2a4a_1349:27-33; mode 5 = detonate-on-
# border per :21-26), so the old map made "Concrete" walls wrap and "Wrap-around"
# walls block -- backwards.  Do NOT touch physics.py; only this string->index map.
EXPLOSION_SCALE = {"NORMAL": 0, "MEDIUM": 1, "LARGE": 2}


@dataclass
class Config:
    # gameplay
    MAXPLAYERS: int = 2
    MAXROUNDS: int = 10
    ARMS: int = 4                       # 0-4 weapon tier gate
    PLAY_MODE: str = "SEQUENTIAL"
    PLAY_ORDER: str = "RANDOM"
    TEAM_MODE: str = "NONE"
    HOSTILE_ENVIRONMENT: str = "ON"
    TUNNELLING: str = "OFF"             # binary no-cfg default (FUN_22a5_0005.c:582; manual says ON)
    USELESS_ITEMS: str = "ON"           # binary no-cfg default (FUN_22a5_0005.c:600; manual says OFF)
    EXPLOSION_SCALE: str = "NORMAL"
    # economy
    INITIAL_CASH: int = 0               # $0-$1,000,000
    INTEREST_RATE: float = 0.05
    COMPUTERS_BUY: str = "ON"
    FREE_MARKET: str = "OFF"
    SCORING: str = "STANDARD"
    # physics
    GRAVITY: float = 0.2
    AIR_VISCOSITY: int = 0              # 0-20 (note: live mult uses /10000)
    MAX_WIND: int = 200
    CHANGING_WIND: str = "OFF"
    ELASTIC: str = "NONE"               # Effect of Walls
    FALLING_TANKS: str = "ON"
    EDGES_EXTEND: int = 75              # off-screen tracking px
    DAMAGE_TANKS_ON_IMPACT: str = "ON"  # ON=damage on landing, OFF=while falling
    # terrain
    LAND1: int = 20                     # Bumpiness
    LAND2: int = 20                     # Slope
    FLATLAND: str = "ON"                # Flatten Peaks; binary no-cfg default (FUN_22a5_0005.c:375; manual OFF)
    RANDOM_LAND: str = "ON"             # binary no-cfg default (FUN_22a5_0005.c:550; manual OFF): randomizes terrain per round
    MTN_PERCENT: float = 20.0
    SUSPEND_DIRT: int = 0               # % chance/shot dirt falls
    EXTRA_DIRT: str = "OFF"
    SKY: str = "RANDOM"
    # display
    GRAPHICS_MODE: str = "1024x768"     # landscape; user-specified target resolution
    LOWMEM: str = "OFF"
    FIRE_DELAY: int = 100               # projectile draw pacing
    FALLING_DELAY: int = 10
    STATUS_BAR: str = "OFF"
    ICON_BAR: str = "ON"                 # Play-Options ~Icon Bar (strings_clean.txt:1351):
    #   top control bar visibility.  Default ON = the binary's bar-on
    #   (render.py:400 "always on unless toggled off").  INTERP: this is a 50th
    #   persisted key; the original's 49-key writer block (STRING_AUDIT_SYSTEM.md:
    #   99-106) has no ICON_BAR, so persisting it to scorch.cfg is a port choice
    #   (faithful to the toggle EXISTING, not to the writer block).
    BOMB_ICON: str = "BIG"
    TRACE: str = "OFF"                  # trace projectile paths
    FAST_COMPUTERS: str = "OFF"
    # input
    BIOS_KEYBOARD: str = "OFF"
    POINTER: str = "Mouse"
    MOUSE_RATE: float = 0.5
    # sound
    SOUND: str = "ON"
    FLY_SOUND: str = "OFF"
    # talk
    TALKING_TANKS: str = "OFF"
    TALK_PROBABILITY: int = 100
    TALK_DELAY: int = 50
    ATTACK_COMMENTS: str = "talk1.cfg"
    DIE_COMMENTS: str = "talk2.cfg"

    def __post_init__(self):
        # Live per-round runtime globals that sit beside the config globals in
        # data segment 5f38 (DAT_5f38_515a wind, DAT_5f38_5154 live wall mode).
        # Not dataclass fields, so they are not written to scorch.cfg.
        self.wind = 0                       # DAT_5f38_515a current wind (signed)
        self.live_elastic = self.elastic    # DAT_5f38_5154 current wall sub-mode

    # ----- derived accessors (enum string -> internal index) -----
    @property
    def scoring(self):       return SCORING.get(self.SCORING.upper(), 1)
    @property
    def team_mode(self):     return TEAM_MODE.get(self.TEAM_MODE.upper(), 0)
    @property
    def play_mode(self):     return PLAY_MODE.get(self.PLAY_MODE.upper(), 0)
    @property
    def play_order(self):    return PLAY_ORDER.get(self.PLAY_ORDER.upper(), 0)
    @property
    def elastic(self):       return ELASTIC.get(self.ELASTIC.upper(), 0)
    @property
    def explosion_scale(self): return EXPLOSION_SCALE.get(self.EXPLOSION_SCALE.upper(), 0)

    def is_on(self, key):
        return str(getattr(self, key)).upper() == "ON"

    @property
    def resolution(self):
        # A loaded original scorch.cfg may carry a legacy DOS GRAPHICS_MODE token
        # (not "WxH"); the port runs on modern hardware at its own resolution, so
        # fall back to 1024x768 rather than crash on an unparseable value.
        try:
            w, h = self.GRAPHICS_MODE.lower().split("x")
            return int(w), int(h)
        except (ValueError, AttributeError):
            return 1024, 768

    @property
    def viscosity_mult(self):
        # visc_mult = 1 - VISCOSITY/10000 (FUN_22a5_0005.c:245).  Note the config
        # field is 0-20 in the manual but the live drag uses the raw % / 10000.
        return 1.0 - (self.AIR_VISCOSITY / C.VISCOSITY_DIV)

    # ----- scorch.cfg round-trip (KEY=value, case-insensitive read) -----
    @classmethod
    def load(cls, path):
        cfg = cls()
        try:
            with open(path) as fh:
                lines = fh.readlines()
        except OSError:
            return cfg                      # no cfg -> built-in defaults (fix.bat behavior)
        valid = {f.name: f.type for f in fields(cls)}
        for line in lines:
            line = line.strip()
            if not line or line.startswith(";") or "=" not in line:
                continue
            key, _, val = line.partition("=")
            key, val = key.strip().upper(), val.strip()
            if key in valid:
                setattr(cfg, key, _coerce(valid[key], val))
        return cfg

    def save(self, path):
        with open(path, "w") as fh:
            fh.write("; Configuration File for Scorched Earth Version 1.5-py\n")
            for f in fields(self):
                v = getattr(self, f.name)
                if isinstance(v, bool):
                    v = "on" if v else "off"
                fh.write(f"{f.name}={v}\n")


def _coerce(typ, val):
    if typ is int:
        try:
            return int(val)
        except ValueError:
            return 0
    if typ is float:
        try:
            return float(val)
        except ValueError:
            return 0.0
    return val
