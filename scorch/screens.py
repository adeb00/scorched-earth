"""Mouse-driven out-of-game UI screens for the Scorched Earth port.

Faithful to port/SCREENS.md: verbatim labels (the `~` accelerator marker is
kept; the hot letter renders underlined), the widget mix per the 4f19 builders,
and the modal contract from SCREENS.md s0.2.  Every screen is mouse-first
(clickable widgets, hit-testing) with `~`-accelerators as a secondary path,
Enter = default button, Esc = cancel (unless the panel is no-cancel), and
click-outside = cancel (unless no-cancel).

Each screen subclasses screen.Screen and returns action strings from handle():
  MainMenuScreen     : 'start_game', 'save_changes', 'push:<submenu>'
  OptionsScreen      : 'pop'
  TankInitScreen     : 'tank_done'  (then read .result =
                       (name, ai_class, team, tank_icon))
  ConfigureTeamsScreen : 'pop'  (mutates each Tank.team_id in place)
  ShopScreen         : 'pop', 'push:sell'  (then read .sell_slot)
  SellScreen         : 'pop'

The submenu names pushed by MainMenuScreen match the SUBMENUS keys below.
SCREENS.md citations are inline (s<section>, strings_clean.txt:Lnn).
"""
import os

import pygame

from . import constants as C
from . import weapons
from . import config as cfgmod
from . import ingame
from . import sprites
from . import render
from . import palette
from . import savegame
from .screen import Screen
from . import widgets as W
from .widgets import (Panel, Button, Label, Spinner, Selector, Toggle,
                      TextField, RadioGroup, Slider, Frame, draw_cursor,
                      IconStrip)


# ---------------------------------------------------------------------------
# Enum field bindings: (cfg_token_order, verbatim_display_labels).
# Token order is config.py's enum dict order (the order the engine consumes);
# the display strings are the verbatim labels from SCREENS.md, index-for-index.
# Where SCREENS.md flags a display<->cfg pairing [I], the binding follows the
# cfg token order so the Selector index equals the engine's enum index.
# ---------------------------------------------------------------------------
ENUM_LABELS = {
    # SCORING (s2c, [CODE] 0/1/2 = Basic/Standard/Greedy)
    "SCORING":  (["BASIC", "STANDARD", "GREEDY"], ["Basic", "Standard", "Greedy"]),
    # TEAM_MODE (s2f, [CODE] default 0=None)
    "TEAM_MODE": (["NONE", "STANDARD", "CORPORATE", "VICIOUS"],
                  ["None", "Standard", "Corporate", "Vicious"]),
    # PLAY_MODE (s2f, [CODE] default 0=Sequential)
    "PLAY_MODE": (["SEQUENTIAL", "SYNCHRONOUS", "SIMULTANEOUS"],
                  ["Sequential", "Synchronous", "Simultaneous"]),
    # PLAY_ORDER (s2f, [CODE] default 0=Random)
    "PLAY_ORDER": (["RANDOM", "LOSERS-FIRST", "WINNERS-FIRST", "ROUND-ROBIN"],
                   ["Random", "Losers-First", "Winners-First", "Round-Robin"]),
    # ELASTIC / Effect of Walls (s2e, cfg index order 0..7)
    "ELASTIC":  (["NONE", "WRAP", "PADDED", "RUBBER", "SPRING", "CONCRETE",
                  "RANDOM", "ERRATIC"],
                 ["None", "Wrap-around", "Padded", "Rubber", "Spring",
                  "Concrete", "Random", "Erratic"]),
    # EXPLOSION_SCALE / Scale (s2f, cfg NORMAL/MEDIUM/LARGE)
    "EXPLOSION_SCALE": (["NORMAL", "MEDIUM", "LARGE"], ["Normal", "Medium", "Large"]),
    # SKY (s2d) - cfg token order from config.py; verbatim display per token.
    "SKY":      (["PLAIN", "STORMY", "STARS", "SHADED", "SUNSET", "CAVERN",
                  "BLACK", "RANDOM"],
                 ["Plain", "Storm", "Stars", "Shaded", "Sunset", "Cavern",
                  "Black", "Random"]),
    # GRAPHICS_MODE (s2a) - verbatim resolution strings, default 360x480.
    "GRAPHICS_MODE": (["320x200", "320x240", "320x400", "320x480", "360x480",
                       "640x400", "640x480", "800x600", "1024x768"],
                      ["320x200", "320x240", "320x400", "320x480", "360x480",
                       "640x400", "640x480", "800x600", "1024x768"]),
    # FLY_SOUND / Flight Sounds (s2a) - POS/VEL/OFF (display [I]).
    "FLY_SOUND": (["POS", "VEL", "OFF"], ["By Height", "By Velocity", "Off"]),
    # TALKING_TANKS (s2f) - OFF/COMPUTERS/ALL (Computers [V 1359]; Off/All [I]).
    "TALKING_TANKS": (["OFF", "COMPUTERS", "ALL"], ["Off", "Computers", "All"]),
    # BOMB_ICON (s2g) - {Invisible, Small, Big} (subset [I]).
    "BOMB_ICON": (["INVISIBLE", "SMALL", "BIG"], ["Invisible", "Small", "Big"]),
}


def _enum_selector(panel, x, y, cfg, key, label, w=300):
    """Build a Selector bound to a string-enum cfg key via ENUM_LABELS."""
    tokens, display = ENUM_LABELS[key]

    def get_idx():
        # Case-insensitive match: GRAPHICS_MODE tokens are mixed-case ("1024x768")
        # while cur is uppercased, so without upper-casing the tokens too the
        # selector never matches its own value and sticks at index 0 (every other
        # enum's tokens are already uppercase).  Menu-audit defect.
        cur = str(getattr(cfg, key)).upper()
        tokens_u = [t.upper() for t in tokens]
        return tokens_u.index(cur) if cur in tokens_u else 0

    def set_idx(i):
        setattr(cfg, key, tokens[i % len(tokens)])

    return panel.add(Selector(x, y, label, display, get_idx, set_idx, w=w))


def _toggle(panel, x, y, cfg, key, label, w=300):
    """Build a Toggle (On/Off) bound to a cfg ON/OFF string key."""
    def get():
        return cfg.is_on(key)

    def set_(v):
        setattr(cfg, key, "ON" if v else "OFF")

    return panel.add(Toggle(x, y, label, get, set_, w=w))


def _num_spinner(panel, x, y, cfg, key, label, lo, hi, step=1, fmt=str, w=300):
    """Build a numeric Spinner bound to a cfg int/float key."""
    def get():
        return getattr(cfg, key)

    def set_(v):
        setattr(cfg, key, v)

    return panel.add(Spinner(x, y, label, get, set_, lo, hi, step=step, fmt=fmt, w=w))


# ---------------------------------------------------------------------------
# Submenu field tables.  Each row is a tuple whose first element is the widget
# kind, the rest its binding.  Kinds:
#   ("toggle",  cfg_key, label)
#   ("enum",    cfg_key, label)            -> ENUM_LABELS
#   ("int",     cfg_key, label, lo, hi[, step])
#   ("float",   cfg_key, label, lo, hi, step, fmt)
#   ("action",  action_string, label)      -> a Button (e.g. Calibrate)
# Labels and ranges are verbatim from SCREENS.md (sections cited per group).
# ---------------------------------------------------------------------------
def _f2(v):
    return f"{v:.2f}"


SUBMENUS = {
    # 2a Sound
    "sound": ("Sound", [
        ("toggle", "SOUND", "~Sound:"),
        ("enum", "FLY_SOUND", "~Flight Sounds:"),
        # Graphics Mode is NOT in Sound -- the real v1.50 Hardware screenshot puts
        # it FIRST in the Hardware menu (moved there; catalog 04's Sound grouping
        # was flagged [inferred] and is wrong).
    ]),
    # 2b Hardware.  Order from the REAL v1.50 Hardware screenshot (memory
    # scorch-real-screenshots): Graphics Mode is in HARDWARE (first), NOT Sound;
    # then Bios Keyboard, Small Memory, Pointer, Mouse Rate, Firing Delay, Falling
    # Delay.  CORRECTION: FUN_4891_01e8 (prior-labeled the "Hardware numeric panel")
    # is actually the SYSTEM MENU -- its label far-ptrs resolve byte-for-byte to
    # Clear Screen / Mass Kill / Reassign Players / Reassign Teams / Sound / Save /
    # Restore / New / Quit Game.  So the old toggle+numeric-panel split was a
    # misattribution; the real Hardware menu is this single list.
    "hardware": ("Hardware", [
        ("enum", "GRAPHICS_MODE", "~Graphics Mode:"),
        ("toggle", "BIOS_KEYBOARD", "~Bios Keyboard"),
        ("toggle", "LOWMEM", "~Small Memory"),
        ("enum_hw_pointer", "POINTER", "~Pointer:"),
        ("float", "MOUSE_RATE", "~Mouse Rate:", 0.5, 5.0, 0.5, _f2),
        ("int", "FIRE_DELAY", "~Firing Delay:", 0, 500),
        ("int", "FALLING_DELAY", "Falling ~Delay:", 0, 1000),
        # Documented (cfg/action-backed) options NOT in the Pointer=Mouse screenshot
        # view -- kept settable, appended (joystick fields are conditional in the
        # original).  REMOVED: the 4 cfg-LESS display reconstructions (Mouse Enabled,
        # Hardware Delay, Joystick Rate/Threshold; GAP 1, no scorch.cfg key, not in
        # the screenshot) as speculative.
        ("action", "calibrate", "~Calibrate Joystick"),
        ("toggle", "FAST_COMPUTERS", "~Fast Computers"),
    ]),
    # 2c Economics
    "economics": ("Economics", [
        ("float", "INTEREST_RATE", "~Interest Rate:", 0.0, 0.30, 0.01, _f2),
        ("int", "INITIAL_CASH", "~Cash at Start:", 0, 1_000_000, 1000),
        ("toggle", "COMPUTERS_BUY", "Computers ~Buy"),
        ("toggle", "FREE_MARKET", "~Free Market"),
        ("enum", "SCORING", "~Scoring Mode:"),
    ]),
    # 2d Landscape (weather folded in)
    "landscape": ("Landscape", [
        ("int", "LAND1", "~Bumpiness:", 0, 100),
        ("int", "LAND2", "S~lope:", 0, 100),
        ("toggle", "FLATLAND", "~Flatten Peaks"),
        ("toggle", "RANDOM_LAND", "~Random Land"),
        ("enum", "SKY", "~Sky:"),
        ("int", "MAX_WIND", "~Max. Wind:", 0, 500),
        ("toggle", "CHANGING_WIND", "~Changing Wind"),
        ("float", "MTN_PERCENT", "Percent Scanned Mountains:", 0.0, 100.0, 1.0, _f2),
    ]),
    # 2e Physics (+ wall enum)
    "physics": ("Physics", [
        ("int", "AIR_VISCOSITY", "~Air Viscosity:", 0, 20),
        ("float", "GRAVITY", "~Gravity:", 0.05, 10.0, 0.05, _f2),
        ("int", "EDGES_EXTEND", "~Borders Extend:", 0, 10000),
        ("enum", "ELASTIC", "~Effect of Walls:"),
        ("int", "SUSPEND_DIRT", "~Suspend Dirt:", 0, 100),
    ]),
    # 2f Play Options
    "play_options": ("Play Options", [
        ("enum", "PLAY_MODE", "~Mode:"),
        ("enum", "PLAY_ORDER", "Play ~Order:"),
        ("enum", "TEAM_MODE", "~Teams:"),
        ("toggle", "STATUS_BAR", "Status ~Bar"),
        # ~Icon Bar (strings_clean.txt:1351) sits directly after Status ~Bar in the
        # verbatim label block (:1350-1351); cfg ICON_BAR gates the top control bar.
        ("toggle", "ICON_BAR", "~Icon Bar"),
        ("enum", "TALKING_TANKS", "Ta~lking Tanks:"),
        ("int", "TALK_PROBABILITY", "Talk ~Probability:", 0, 100),
        # ~Attack File / ~Die File: taunt-comment filenames (cfg ATTACK_COMMENTS /
        # DIE_COMMENTS; catalog 04 s.4f L250-251, schema 03 L174-175, defaults
        # talk1.cfg/talk2.cfg).  Were MISSING from the port's Play Options.
        ("text", "ATTACK_COMMENTS", "~Attack File:"),
        ("text", "DIE_COMMENTS", "~Die File:"),
        ("toggle", "HOSTILE_ENVIRONMENT", "~Hostile Environment"),
        ("toggle", "FALLING_TANKS", "Tanks ~Fall"),
        ("toggle", "DAMAGE_TANKS_ON_IMPACT", "~Impact Damage"),
        ("toggle", "TUNNELLING", "~Tunneling"),
        ("toggle", "TRACE", "Trace ~Paths"),
        ("enum", "EXPLOSION_SCALE", "~Scale:"),
        ("toggle", "EXTRA_DIRT", "~Extra Dirt"),
        ("toggle", "USELESS_ITEMS", "~Useless Items"),
    ]),
    # 2g Weapons: Arms Level + Bomb Icon + per-weapon enable toggles (built
    # specially in OptionsScreen so the 48-item list scrolls).
    "weapons": ("Weapons", [
        ("int", "ARMS", "~Arms Level:", 0, 4),
        ("enum", "BOMB_ICON", "~Bomb Icon:"),
        ("weapon_list", None, None),
    ]),
}

# Verbatim AI computer-type radio labels.  Byte-verified from the data image
# (FUN_3014_1bc9 copies these 8 far-ptrs into the tag-8 radio array DAT_5f38_4fe6;
# pointers DAT_5f38_209c[0..7] resolve to 4f38:2713.. in SCORCH_FP.EXE,
# strings_clean.txt:1230-1237).  Group order; index i -> AI class i+1 (human = 0).
AI_TYPE_LABELS = ["~Moron", "S~hooter", "~Poolshark", "~Tosser",
                  "~Chooser", "~Spoiler", "C~yborg", "~Unknown"]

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

# NOTE: the shop HAS two category tabs (Weapons / Miscellaneous), NOT one flat
# list -- FUN_1dbc_18f2 toggles DAT_5f38_cab4 and FUN_1dbc_0704 then builds the
# list from one of two disjoint index ranges (Weapons = the leading run of items
# carrying a projectile handler, [0,e4f0); Miscellaneous = the handler-less equip
# items, [e4f0,1bb6)).  An EARLIER rebuild wrongly concluded "no categories" from
# an incomplete read of FUN_1dbc_0704 (it missed the param_1 category arg) and
# removed the tabs; ShopScreen now restores them via self.category + _cat_tabs,
# filtering ITEMS by `behavior != "equip"` (the port's handler/handler-less split).


# ===========================================================================
# 1. MAIN MENU
# ===========================================================================
class MainMenuScreen(Screen):
    """SCREENS.md s1 + the v1.5 title panel (menu builder FUN_4755_0283).

    LEFT: the verbatim button stack (Start / Players / Rounds / the seven
    submenu items / Save Changes) -- Players/Rounds are inline spinners, the
    submenu items push their OptionsScreen, ~Start -> 'start_game', Save
    ~Changes -> 'save_changes'.  Root menu: Esc does NOT exit (no_cancel).

    RIGHT: the title art panel the original paints (FUN_4755_0283: an .MTN
    "picture" object at :2031/:2095, then the 3D title at :2128, "The Mother of
    All Games" :2150, "** Shareware Version **" :2169, copyright at the bottom).
    Reproduced here as render.make_title_backdrop (gradient sky + digitized
    granite mountain, byte-exact via sprites.load_title_mountain) with the title
    text composited over it and "Version 1.50" / copyright along the bottom.

    Scaling (the original is 640x480; the port runs at cfg.resolution, default
    1024x768): the photo is placed ASPECT-PRESERVING (render.make_title_backdrop
    fits it to the panel and anchors it bottom-right -- no distortion).
    """
    opaque = True

    # Title text colors (RECONSTRUCTED to match the supplied v1.5 screenshot;
    # the original's 3D title is FUN_5589_0c6d -- the string drawn 5x diagonally
    # offset in 5 DAC bevel shades ef2c/ef32/ef24/ef2a/ef26, white-faced.  Those
    # DAC colors are runtime-generated and not statically recoverable as RGB
    # (16_video.md s.2), so the white/pink/cyan here come from the screenshot).
    C_TITLE_FACE = (255, 255, 255)      # "Scorched Earth" blocky white face
    C_TITLE_SHADOW = (24, 16, 64)       # the 5-pass diagonal drop shadow
    C_SUBTITLE = (255, 120, 190)        # "The Mother of All Games" (pink)
    C_SHAREWARE = (110, 230, 235)       # "** Shareware Version **" (cyan)
    C_VERSION = (235, 235, 245)         # bottom version/copyright line

    def __init__(self, cfg, w, h):
        self.cfg = cfg
        self.w, self.h = w, h
        # LEFT button column (verbatim label set, unchanged behaviour).  The
        # panel title bar reads "Main Menu" (04_menus_ui.md:43); the big
        # "Scorched Earth" title now lives on the right art panel.
        panel_w = 340
        self.panel = Panel(40, 40, panel_w, h - 110, "Main Menu", no_cancel=True)
        # RIGHT title-art panel rect (gradient + mountain go here).
        art_x = 40 + panel_w + 24
        self.art_rect = pygame.Rect(art_x, 40, w - art_x - 24, h - 110)
        # Build the backdrop once (gradient + decoded mountain); cache it.
        self._backdrop = render.make_title_backdrop(
            self.art_rect.w, self.art_rect.h)
        self._build()

    def _build(self):
        p = self.panel
        x = p.rect.x + 18
        y = p.rect.y + 32
        dy = 26
        # 1. ~Start (tag 0) -> begin game
        p.add(Button(x, y, "~Start", "start_game", default=True)); y += dy
        # 2. ~Players: inline spinner (range 2-10, cfg MAXPLAYERS)
        _num_spinner(p, x, y, self.cfg, "MAXPLAYERS", "~Players:", 2, 10, w=250); y += dy
        # 3. ~Rounds: inline spinner (range 1-1000, cfg MAXROUNDS)
        _num_spinner(p, x, y, self.cfg, "MAXROUNDS", "~Rounds:", 1, 1000, w=250); y += dy
        # 4-10. submenu items (push:<name>); labels verbatim with the `...`
        for label, name in [
            ("S~ound...", "sound"), ("~Hardware...", "hardware"),
            ("~Economics...", "economics"), ("~Landscape...", "landscape"),
            ("Ph~ysics...", "physics"), ("Play Op~tions...", "play_options"),
            ("~Weapons...", "weapons"),
        ]:
            p.add(Label(x, y, label, action="push:" + name)); y += dy
        # 11. ~About: open the shareware registration / about panel
        # (STRING_AUDIT_SYSTEM #1; port-added reachability for the verbatim
        # registration text -- the exact DOS menu trigger is not pinned, s3.2).
        # Accel 'a' (not 'r'): '~Rounds:' already owns 'r' on this menu.
        p.add(Button(x, y, "~About", "register")); y += dy
        # 12. Save ~Changes
        p.add(Button(x, y, "Save ~Changes", "save_changes")); y += dy

    def handle(self, e):
        return self.panel.handle(e)

    def _fit_font(self, text, size, max_w, bold=True):
        """Largest bold font <= `size` whose `text` fits in `max_w` px."""
        while size > 12:
            fnt = W.font(size, bold=bold)
            if fnt.size(text)[0] <= max_w:
                return fnt
            size -= 2
        return W.font(size, bold=bold)

    def _draw_title_3d(self, surf, text, cx, top_y, size, max_w):
        """Big blocky title with a 5-pass diagonal drop shadow, fit to max_w.

        Mirrors FUN_5589_0c6d: the original draws the 2x-scaled string five
        times at +0..+4 px diagonal offset (shadow shades) then the face on
        top; here a bold SysFont is drawn 4x offset (shadow) + once (white).
        The shadow offset accounts for ~4px, so the fit budget reserves it."""
        fnt = self._fit_font(text, size, max_w - 4)
        face = fnt.render(text, True, self.C_TITLE_FACE)
        tx = cx - face.get_width() // 2
        for d in (4, 3, 2, 1):
            sh = fnt.render(text, True, self.C_TITLE_SHADOW)
            surf.blit(sh, (tx + d, top_y + d))
        surf.blit(face, (tx, top_y))
        return face.get_height()

    def draw(self, surf):
        surf.fill(W.C_BG)
        # Right title-art panel: gradient sky + digitized granite mountain.
        ar = self.art_rect
        surf.blit(self._backdrop, (ar.x, ar.y))
        pygame.draw.rect(surf, W.C_PANEL_HI, ar, 1)

        # Title text stacked over the upper part of the art panel.  Fonts are
        # fit to the panel width so the layout holds at any resolution.
        cx = ar.centerx
        y = ar.y + 24
        # scale the 3D title font to the panel width (RECONSTRUCTED placement)
        title_size = max(28, min(64, ar.w // 9))
        th = self._draw_title_3d(surf, "Scorched Earth", cx, y, title_size, ar.w - 16)
        y += th + 8
        sub_fnt = self._fit_font("The Mother of All Games",
                                 max(15, title_size // 2), ar.w - 16)
        sub = sub_fnt.render("The Mother of All Games", True, self.C_SUBTITLE)
        surf.blit(sub, (cx - sub.get_width() // 2, y))
        y += sub.get_height() + 4
        shw_fnt = self._fit_font("** Shareware Version **",
                                 max(14, title_size // 2 - 2), ar.w - 16)
        shw = shw_fnt.render("** Shareware Version **", True, self.C_SHAREWARE)
        surf.blit(shw, (cx - shw.get_width() // 2, y))

        # Bottom strip: "Version 1.50" + copyright (verbatim, 04_menus_ui.md).
        # Across the full window width when both fit; otherwise centered on two
        # lines so they never overlap on a narrow panel.
        bf = W.font(16, bold=True)
        ver = bf.render("Version 1.50", True, self.C_VERSION)
        cpy = bf.render("Copyright (c) 1991-1995 Wendell Hicken", True,
                        self.C_VERSION)
        gap = 24
        if ver.get_width() + cpy.get_width() + gap <= self.w - 2 * ar.x:
            by = self.h - 30
            surf.blit(ver, (ar.x, by))
            surf.blit(cpy, (self.w - ar.x - cpy.get_width(), by))
        else:
            surf.blit(cpy, (self.w // 2 - cpy.get_width() // 2, self.h - 44))
            surf.blit(ver, (self.w // 2 - ver.get_width() // 2, self.h - 24))

        # LEFT button column on top of the cleared background.
        self.panel.draw(surf, dim_bg=False)
        draw_cursor(surf)


# ===========================================================================
# 1b. REGISTRATION / ABOUT  (the shareware registration panel)
# ===========================================================================
# STRING_AUDIT_SYSTEM #1 / s3.2: the DOS build shows a static registration panel
# that the port was missing entirely.  The 14 content lines below are RE-PINNED
# byte-for-byte from the primary image SCORCH_FP.EXE (read, not run) at the DATA
# region file_off = 0x55d80 + seg_off, seg_off 0x0bfe..0x10ad (strings_clean.txt
# L1086-1100).  The binary stores each line space-padded to a fixed width inside
# a box-drawing border; the leading/trailing pad is stripped here, and the three
# contact rows keep their internal column spacing (they are pre-justified in the
# image, NOT assembled from the %s%*s templates at 0x1158+).  Verbatim; do not
# paraphrase.
REGISTRATION_LINES = [
    "Thank you for playing the shareware version of Scorched Earth.  If you enjoy",
    "this game (and don't we all?), you are encouraged to register it.",
    "",
    "Basic registration costs $20, and includes a disk with the registered",
    "version - including 25 new mountains and enabling the triple-turreted tank.",
    "Deluxe registration costs $30, and includes the above, plus a printed,",
    "illustrated copy of the manual.",
    "",
    "For more information, consult the files README and ORDER.FRM",
    "Scorch HQ can be reached at:",
    "",
    "     Wendell Hicken                Internet  : whicken@itis.com",
    "     P.O. Box 1215                 Ftp Site  : tower.itis.com/pub/scorch",
    "     Whittier, CA 90609-1215       Web Site  : http://tower.itis.com/scorch",
]


class RegistrationScreen(Screen):
    """The shareware registration / about panel (STRING_AUDIT_SYSTEM #1, s3.2).

    A static, scroll-free info panel: the 14 verbatim REGISTRATION_LINES drawn in
    a monospace font (so the contact rows' columns line up), framed by a
    widgets.Panel titled "Register Scorched Earth", with a single ~OK button that
    returns 'pop'.  Esc / click-outside / Enter also dismiss (standard panel
    contract).  Reachable from the Main Menu (~Register) and the System Menu
    (~About Scorch).
    """
    opaque = True

    def __init__(self, cfg_or_state, w, h):
        # Accepts either the Config (from the Main Menu) or the GameState (from the
        # in-round System Menu); only w/h are used.  Kept loose so the same screen
        # serves both entry points.
        self.w, self.h = w, h
        # Size the panel to the widest line in a monospace font + margins.
        self._font = W.font(15)
        text_w = max(self._font.size(s)[0] for s in REGISTRATION_LINES)
        self._line_h = self._font.get_height() + 2
        pad = 24
        pw = min(w - 40, text_w + 2 * pad)
        ph = min(h - 40, 28 + len(REGISTRATION_LINES) * self._line_h + 56)
        px, py = (w - pw) // 2, (h - ph) // 2
        self._panel_rect = pygame.Rect(px, py, pw, ph)
        self._text_x = px + pad
        self._text_y = py + 30
        self.panel = Panel(px, py, pw, ph, title="Register Scorched Earth",
                           cancel_action="pop")
        # ~OK closes the panel (returns 'pop').
        self.panel.add(Button(px + pw // 2 - 30, py + ph - 30, "~OK", "pop",
                              default=True))

    def handle(self, e):
        return self.panel.handle(e)

    def update(self, dt):
        return None

    def draw(self, surf):
        surf.fill(W.C_BG)
        # Draw the panel frame + ~OK button, then the verbatim text on top of it.
        self.panel.draw(surf, dim_bg=False)
        y = self._text_y
        for line in REGISTRATION_LINES:
            if line:
                surf.blit(self._font.render(line, True, W.C_TEXT),
                          (self._text_x, y))
            y += self._line_h
        draw_cursor(surf)


# ===========================================================================
# 2. OPTION SUBMENUS
# ===========================================================================
class OptionsScreen(Screen):
    """One screen per submenu (Sound/Hardware/Economics/Landscape/Physics/
    Play Options/Weapons).  Built from the SUBMENUS field table; each widget is
    bound to its Config key.  Esc/Done -> 'pop'.  (SCREENS.md s2a-s2g.)

    `spec` is the SUBMENUS key.

    ACCELERATOR COLLISIONS (inherent to the verbatim labels when the original's
    multi-dialog submenus are flattened into one panel; NOT a widget-engine
    bug).  The accel scan matches the first widget in build order, so on a
    collision the earlier field wins the hot key; ~Done is reached by Enter
    (default button) or click regardless:
      - hardware: 'f' = Firing Delay vs Fast Computers; 'd' = Falling Delay
        vs ~Done.  In SCORCH.EXE these are split between the SubMenu list and
        the FUN_4891_01e8 numeric sub-panel (SCREENS.md s2b [CODE]), so they do
        not collide there.
      - play_options: 't' = ~Teams: vs ~Tunneling; 'p' = Talk ~Probability:
        vs Trace ~Paths.  SCREENS.md s2f flags Tunneling/Trace placement as
        soft [I]; the collision is in the source label set.
    Verbatim accelerators are preserved (the spec requires keeping the `~`
    marker), so the collision is documented rather than silently re-keyed.
    """
    opaque = False

    def __init__(self, cfg, w, h, spec):
        self.cfg = cfg
        self.w, self.h = w, h
        self.spec = spec
        # Per-screen backing for the cfg-less Hardware fields (GAP 1): plain
        # instance attributes, NOT scorch.cfg keys, so the spinners render and
        # adjust at runtime but persist nothing -- matching the original, which
        # has no cfg key for any of these (config_keys.txt).  Defaults are benign
        # placeholders (INTERP; no verbatim value is statically recoverable).
        self._hw_attrs = {
            "_hw_mouse_enabled": True,
            "_hw_hardware_delay": 0,
            "_hw_joystick_rate": 0,
            "_hw_joystick_threshold": 0,
        }
        title, fields = SUBMENUS[spec]
        # tall enough for the weapon list submenu; scroll offset for that case
        self.scroll = 0
        self.weapon_list = None
        self.panel = Panel(w // 2 - 200, 24, 400, h - 80, title, cancel_action="pop")
        self._build(fields)

    def _build(self, fields):
        p = self.panel
        x = p.rect.x + 16
        y = p.rect.y + 30
        for row in fields:
            kind = row[0]
            if kind == "toggle":
                _toggle(p, x, y, self.cfg, row[1], row[2]); y += 24
            elif kind == "enum":
                _enum_selector(p, x, y, self.cfg, row[1], row[2]); y += 24
            elif kind == "enum_hw_pointer":
                # Pointer selector: None / Mouse / Joystick (cfg POINTER string)
                tokens = ["None", "Mouse", "Joystick"]

                def gp(c=self.cfg):
                    cur = str(c.POINTER)
                    return tokens.index(cur) if cur in tokens else 1

                def sp(i, c=self.cfg):
                    c.POINTER = tokens[i % len(tokens)]
                    from . import joystick
                    joystick.set_pointer_mode(c.POINTER)
                p.add(Selector(x, y, row[2], tokens, gp, sp, w=300)); y += 24
            elif kind == "int":
                lo, hi = row[3], row[4]
                step = row[5] if len(row) > 5 else 1
                _num_spinner(p, x, y, self.cfg, row[1], row[2], lo, hi, step=step); y += 24
            elif kind == "float":
                lo, hi, step, fmt = row[3], row[4], row[5], row[6]
                _num_spinner(p, x, y, self.cfg, row[1], row[2], lo, hi,
                             step=step, fmt=fmt); y += 24
            elif kind == "text":
                # filename/string cfg field (Attack File / Die File): editable
                # TextField bound to the cfg key.
                key = row[1]
                p.add(TextField(x, y, row[2],
                                (lambda k=key: str(getattr(self.cfg, k))),
                                (lambda v, k=key: setattr(self.cfg, k, v)),
                                w=300, label_w=110))
                y += 24
            elif kind == "display_int":
                # GAP 1: cfg-less Hardware spinner backed by self._hw_attrs[attr],
                # NOT a cfg key (the original persists none of these).
                attr, lo, hi = row[1], row[3], row[4]

                def dg(a=attr):
                    return self._hw_attrs[a]

                def ds(v, a=attr):
                    self._hw_attrs[a] = v
                p.add(Spinner(x, y, row[2], dg, ds, lo, hi, w=300)); y += 24
            elif kind == "display_toggle":
                # GAP 1: cfg-less Hardware toggle (~Mouse Enabled) backed by
                # self._hw_attrs[attr], NOT a cfg key.
                attr = row[1]

                def dtg(a=attr):
                    return bool(self._hw_attrs[a])

                def dts(v, a=attr):
                    self._hw_attrs[a] = bool(v)
                p.add(Toggle(x, y, row[2], dtg, dts, w=300)); y += 24
            elif kind == "action":
                p.add(Button(x, y, row[2], row[1])); y += 26
            elif kind == "weapon_list":
                self._build_weapon_list(x, y)
                y += 24 * 8 + 6        # reserve the scroll viewport height
        # ~Done at the bottom (default button; Enter/Esc both leave)
        p.add(Button(p.rect.centerx - 30, p.rect.bottom - 30, "~Done", "pop",
                     default=True))

    def _build_weapon_list(self, x, y):
        """SCREENS.md s2g: one On/Off toggle per weapon/defense, bound to a
        per-item enabled flag.  The flag lives on the Item (added here as a
        runtime attribute) since the engine table has no enabled column yet;
        a disabled item is filtered from the shop by ShopScreen.
        """
        self._wl_x, self._wl_y, self._wl_h = x, y, 8     # 8 visible rows
        self.weapon_items = list(range(weapons.NUM_ITEMS))
        # ensure every item has an `enabled` flag (default True)
        for it in weapons.ITEMS:
            if not hasattr(it, "enabled"):
                try:
                    it.enabled = True
                except (AttributeError, TypeError):
                    pass
        self._wl_toggles = []          # rebuilt per draw frame for the scroll window
        self._refresh_weapon_toggles()

    def _refresh_weapon_toggles(self):
        # remove old weapon toggles from the panel, rebuild for current scroll
        self.panel.widgets = [w for w in self.panel.widgets
                              if w not in self._wl_toggles]
        self._wl_toggles = []
        top = self.scroll
        for r in range(self._wl_h):
            idx = top + r
            if idx >= len(self.weapon_items):
                break
            slot = self.weapon_items[idx]
            it = weapons.ITEMS[slot]
            yy = self._wl_y + r * 24

            def get(s=slot):
                return getattr(weapons.ITEMS[s], "enabled", True)

            def set_(v, s=slot):
                try:
                    weapons.ITEMS[s].enabled = bool(v)
                except (AttributeError, TypeError):
                    pass
            t = Toggle(self._wl_x, yy, it.name, get, set_, w=260)
            self._wl_toggles.append(self.panel.add(t))

    def handle(self, e):
        # weapon-list scroll wheel (only the Weapons submenu has a list)
        if self.spec == "weapons" and e.type == pygame.MOUSEBUTTONDOWN \
                and e.button in (4, 5):
            n = len(self.weapon_items)
            if e.button == 4:
                self.scroll = max(0, self.scroll - 1)
            else:
                self.scroll = min(max(0, n - self._wl_h), self.scroll + 1)
            self._refresh_weapon_toggles()
            return None
        return self.panel.handle(e)

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        if self.spec == "weapons":
            # scroll hint
            r = self.panel.rect
            # Below the 8-row viewport (rows span _wl_y .. _wl_y+_wl_h*24); the old
            # `- 18` put the hint INSIDE the viewport, overlapping the 8th row
            # (Death's Head).  +6 clears it.
            W._draw_accel_text(surf, "(scroll for more weapons)",
                               r.x + 16, self._wl_y + self._wl_h * 24 + 6,
                               W.C_TEXT, W.font(12))
        draw_cursor(surf)


class CalibrateScreen(Screen):
    """Hardware -> ~Calibrate Joystick dialog (REMAINING_GAPS.md GAP 1; now
    functional).  Verbatim original text (binary-read; file offsets in
    REMAINING_GAPS.md):
        Calibrate Joystick           (title, 0x58b0b)
        Center joystick and press    (0x58dad)
        the fire button.             (0x58dc7)
        (Press any key to cancel.)   (0x58dd8)
    Protocol (FUN_583d_0005 detect + the dialog's center/range measurement):
      - detect the stick; absent -> "No joystick detected." (FUN_583d_0005
        returns 0 present / 0xffff absent).
      - CENTER phase: average the last ~12 resting axis reads; a fire-button
        press (falling edge) captures the center.
      - RANGE phase: |raw-center| maxima are live-tracked while the user
        moves; a second fire press stores the runtime calibration
        (joystick.set_calibration), which the POINTER=Joystick cursor path
        consumes (joystick.advance_pointer / FUN_54e7_0213).
    Calibration is runtime-only: the original persists no joystick keys to
    scorch.cfg (config schema: 0 hits), so neither does the port.
    Any key cancels (verbatim cancel line).
    [port-added text -- NO recovered string exists]: the phase-2 instruction
    and the no-joystick notice; marked as such in the labels.
    """
    opaque = False

    def __init__(self, cfg, w, h, joy=None):
        self.cfg = cfg
        self.w, self.h = w, h
        self.panel = Panel(w // 2 - 160, h // 2 - 70, 320, 140,
                           "Calibrate Joystick", cancel_action="pop")
        x = self.panel.rect.x + 20
        y = self.panel.rect.y + 36
        self._instr1 = self.panel.add(Label(x, y, "Center joystick and press"))
        y += 22
        self._instr2 = self.panel.add(Label(x, y, "the fire button."))
        y += 26
        self.panel.add(Label(x, y, "(Press any key to cancel.)"))
        y += 28
        self.panel.add(Button(self.panel.rect.centerx - 32,
                              self.panel.rect.bottom - 28, "~Cancel", "pop",
                              default=True))
        from . import joystick
        # `joy` is a test seam: the screen takes the device it calibrates.
        self.joy = joy if joy is not None else joystick.detect()
        self._pop = False
        if self.joy is None:
            self.phase = "absent"
            self._instr1.label = "[port-added] No joystick detected."
            self._instr2.label = ""
        else:
            self.phase = "center"
            self.samples = []
            self.prev_fire = False
            self.cal = joystick.Calibration(present=True)
            self._max_dx = 0.0
            self._max_dy = 0.0

    def handle(self, e):
        if self._pop:
            return "pop"
        # "(Press any key to cancel.)": any KEYDOWN dismisses, not only Esc.
        if e.type == pygame.KEYDOWN:
            return "pop"
        return self.panel.handle(e)

    def update(self, dt):
        if self.phase not in ("center", "range"):
            return
        x, y = self.joy.axes()
        fire = self.joy.fire_down()
        edge = fire and not self.prev_fire
        self.prev_fire = fire
        if self.phase == "center":
            self.samples.append((x, y))
            del self.samples[:-12]
            if edge:
                n = len(self.samples)
                self.cal.center_x = sum(s[0] for s in self.samples) / n
                self.cal.center_y = sum(s[1] for s in self.samples) / n
                self.phase = "range"
                self._instr1.label = "[port-added] Move joystick to the limits,"
                self._instr2.label = "[port-added] then press the fire button."
        elif edge:
            # range = the user's demonstrated stick travel (|raw-center| max);
            # deflect() maps that travel to full cursor deflection -- the
            # original's "move the stick around" gain semantics.
            self.cal.range_x = max(self._max_dx, 0.1)
            self.cal.range_y = max(self._max_dy, 0.1)
            from . import joystick
            joystick.set_calibration(self.cal)
            self._pop = True
        else:
            # live-track the demonstrated deflection range while the user moves
            self._max_dx = max(self._max_dx, abs(x - self.cal.center_x))
            self._max_dy = max(self._max_dy, abs(y - self.cal.center_y))

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        draw_cursor(surf)


# ===========================================================================
# 3. TANK INITIALIZATION PANEL
# ===========================================================================
class TankInitScreen(Screen):
    """Per-player setup ("Player N (of M)").  Built from the v1.50 screenshots
    (primary source) cross-checked against the binary's real builder.

    RE (CORRECTS the prior rebuild, which used FUN_44ed_1870 -- that is the
    Players/Rounds prompt, NOT this dialog):
      - Real builder = FUN_3014_14cb, driver = FUN_3014_0cee.
      - Title template "(of %d)" (FUN_3014_0cee.c:59), runtime-composed to
        "Player N (of M)".  NOT "Player 1: Identify Tank".
      - Two sub-panels selected by a 2-position tag-6 slider DAT_5f38_d09c
        (built FUN_3014_14cb.c:35; swap logic FUN_3014_08f8.c:25-34):
          * Person panel  -> a Name text field,
          * Computer panel -> the 8 AI-type radios.
        The human/computer choice is that 2-position selector (rendered here as a
        2-cell icon strip: person glyph / tank glyph, with a short slider
        beneath), NOT a checkbox and NOT a TAB switch.
      - AI radios: tag-8, 8 cells, laid out in THREE columns (FUN_3014_14cb.c:
        97-99 use i%3 / i/3), labels byte-verified (AI_TYPE_LABELS).  NOT 2 cols.
      - Tank-appearance strip: a tag-6 slider with DAT_5f38_67ae == 7 ticks
        (FUN_3014_14cb.c:78) -> SEVEN appearance cells, all selectable for human
        and computer.  NOT 8, no hidden-scroll.
      - ~Done (FUN_3014_14cb.c:52 carries the ~Done label).

    Background = vertical bands of this player's color (SCORCH.DOC:L228-229);
    kept from the prior rebuild.

    Modal/no-cancel: Esc and click-outside do NOT dismiss; exit only via ~Done.

    On ~Done returns action 'tank_done'; the driver (main.py:208,223-224) reads
    `.result` as the 4-tuple:
        (name:str, ai_class:int, team:int, tank_icon:int)
    - ai_class is C.AI_HUMAN (0) for Person, else AI class id (radio index + 1;
      FUN_3014_0cee.c:68 stores player[0x11] = radio + 1).
    - team is the per-player-index DEFAULT (FUN_4a4c_0152.c:12); 0 if TEAM_NONE.
    - tank_icon is the chosen appearance index (0..NUM_APPEARANCE_ICONS-1); the
      driver sets Tank.tank_icon and Tank.mobile (game.py:138) from it.
    """
    opaque = True

    # Simultaneous-mode key-bind labels, in the manual's order (L262-268).  Kept
    # for game.py (Tank.sim_keys is seeded from TankInitScreen.sim_keys; the
    # in-round driver reads SIM_KEY_LABELS order, game.py:830).
    SIM_KEY_LABELS = ["CW turret", "CCW turret", "Power up", "Power down",
                      "Fire", "Change weapon"]

    # Person/Computer selector cells: index 0 = Person (human), 1 = Computer.
    # Matches the 2-position slider DAT_5f38_d09c (FUN_3014_14cb.c:35).
    _SEL_PERSON, _SEL_COMPUTER = 0, 1

    def __init__(self, cfg, w, h, player_index):
        self.cfg = cfg
        self.w, self.h = w, h
        self.player_index = player_index
        # original defaults EVERY player to Human (Person), not P2+ to CPU
        # (FUN_3a16_0320.c:25; panel toggle seed 5f38:500a=1=Person).
        self.is_computer = False
        self.name = f"Player {player_index + 1}"
        # when a player IS switched to Computer, the original's default type is
        # Tosser=class 4 (radio idx 3; panel seed 5f38:4fe4=3, class=idx+1,
        # FUN_3014_0cee.c:68).
        self.ai_index = 3
        # default appearance index 3 (shared panel seed 5f38:4fe0=3); a normal
        # appearance cell, valid for both human and computer.  0..6 are the seven
        # selectable cells (RE: DAT_5f38_67ae == 7).
        self.icon_index = 3
        self.sim_keys = ["", "", "", "", "", ""]  # 6 keys, only in Simultaneous
        self.result = None
        # total player count drives the "(of M)" title (cfg.MAXPLAYERS).
        self._num_players = self.cfg.MAXPLAYERS
        self._sim = (self.cfg.play_mode == C.PLAYMODE_SIMULTANEOUS)
        ph = 360 + (96 if self._sim else 0)
        # Title = "Player N (of M)" (RE FUN_3014_0cee.c:59 template "(of %d)").
        self.panel = Panel(w // 2 - 190, 24, 380, ph,
                           f"Player {player_index + 1} (of {self._num_players})",
                           no_cancel=True)
        # Background = "several shades of a particular color ... will represent
        # the player being configured" (SCORCH.DOC:L228-229).
        #
        # RE of the real fill (FUN_3014_00d2.c:36-48, FACT): the bands are
        # VERTICAL and STATIC.  The loop `for iVar6=0; iVar6<=ef3e; iVar6+=9`
        # (:36) steps the X coordinate +9px across the screen width (ef3e); each
        # stripe is filled FULL height (ef3a) via the mode box-fill pointer
        # `(*DAT_5f38_ef14)(seg, x, 0, x+8, height, color)` (:42) in color index
        # iVar5, starting 0xb4 (180), +1 per stripe, WRAPPING at 0xdb (219) back
        # to 0xb4 (:43-44) -> a 40-shade ramp ("several shades of a particular
        # color", SCORCH.DOC:L228-229).  There is NO time/phase term: the field is
        # drawn ONCE and never moves.
        #
        # ANIMATION (CORRECTED -- the user confirms it MOVES fast in the real game):
        # the 40-shade band (DAC 0xb4..0xdb) is PALETTE-CYCLED.  FUN_4d9b_003b syncs
        # on the VGA vertical retrace (port 0x3DA bit 3) and rotates the 0xb4..0xdb
        # staging band one entry per call (FUN_4d9b_003b.c:22-55), so the bright
        # shade FLOWS through the fixed 9px stripes.  A prior agent called that
        # routine "dead code, 0 callers" -- but it is driven from the retrace/timer
        # INTERRUPT path, which a static callgraph cannot see (nCallers=0 is the
        # signature of an ISR, not of dead code).  The port reproduces the
        # observable: fixed stripes, shade index rotated by a per-frame phase.  The
        # cycle RATE is reconstructed (the retrace/timer cadence is BLOCKED
        # MIPS-adaptive timing); ~one shade/frame approximates the ~70Hz retrace,
        # cycling the 40-band in ~0.6s.
        self._player_color = palette.TEAM_RGB[player_index % len(palette.TEAM_RGB)]
        self._RAMP = 40                   # 0xb4..0xdb inclusive = 40 shades
        # The binary's 9px stripe (FUN_3014_00d2.c:36 step +9) is at its 360-wide
        # native mode, where 40 stripes span the screen ONCE.  SCALE that to the
        # port's width so the 40-shade ramp still spans the screen exactly once
        # (~26px at 1024).  Fixed 9px at 1024 wrapped the ramp ~2.8x -> ~113 cramped
        # narrow bands; the user reported the original as "far less shades, wider
        # columns, generally wider" -- i.e. one ramp of wide bands, which this is.
        self._BAND_W = max(2, round(w / self._RAMP))
        self._shades = self._build_shades(self._player_color, self._RAMP)
        self._cycle_phase = 0.0           # rotating shade offset (the palette cycle)
        self._cycle_rate = 55.0           # shades/sec (RECONSTRUCTED ~ retrace rate)
        self._build()

    @staticmethod
    def _build_shades(color, n):
        """The n-step shade ramp through `color`.  The original walks the DAC
        index 0xb4..0xdb across consecutive 9px stripes (FUN_3014_00d2.c:36-44);
        this maps that 40-step index ramp onto the player color, one shade per
        stripe (stripe k shows shade k)."""
        r, g, b = color
        out = []
        for k in range(n):
            f = 0.30 + 0.75 * (k / max(1, n - 1))
            out.append((min(255, int(r * f)), min(255, int(g * f)),
                        min(255, int(b * f))))
        return out

    def _draw_shade_field(self, surf):
        """Paint the vertical shade stripes with the palette cycle applied
        (FUN_3014_00d2.c:36-44 fill + FUN_4d9b_003b.c:22-55 retrace rotate).

        9px stripes are FIXED in X; the shade INDEX is rotated by the running cycle
        phase so the bright band flows through them -- the palette cycle the binary
        runs off the VGA retrace.  Stripe k shows shade `(k + phase) % 40`."""
        bw = self._BAND_W
        n = len(self._shades)
        ph = int(self._cycle_phase)
        x = 0
        k = 0
        while x < self.w:
            surf.fill(self._shades[(k + ph) % n], (x, 0, bw + 1, self.h))
            x += bw
            k += 1

    def _build(self):
        p = self.panel
        x = p.rect.x + 18
        y = p.rect.y + 30
        # --- conditional top region (RE: two sub-panels selected by d09c) ------
        # Person -> Name field; Computer -> 8 AI radios in 3 columns.  Both
        # widgets are built; draw()/handle() enable exactly one per is_computer.
        # 1. Name text field (Person panel; tag-2 edit, charset+space, max 8).
        def get_name():
            return self.name

        def set_name(v):
            self.name = v
        self.name_label = p.add(Label(x, y, "~Name:"))
        self.name_field = p.add(TextField(x + 56, y - 2, "", get_name, set_name,
                                          maxlen=8, w=240))
        # 2. 8-cell AI-type radio group in THREE columns (Computer panel; tag-8,
        #    FUN_3014_14cb.c:97-103).  Occupies the same vertical slot as Name.
        self.radio = p.add(RadioGroup(
            x, y, AI_TYPE_LABELS,
            lambda: self.ai_index,
            lambda i: setattr(self, "ai_index", i),
            cols=3, cell_w=116, cell_h=20))
        # radios are 3 rows tall (8 cells / 3 cols); reserve that height
        y += 3 * 20 + 14
        # --- tank-appearance strip + its slider (RE: 7-tick tag-6 slider) ------
        # NO text label: the real dialog (FUN_3014_14cb) builds tag-9 BLANK spacers
        # here, not label widgets -- the Done button (DAT_5f38_2278 '~Done') is the
        # only text in the dialog.  The verbose "Tank appearance:" label was
        # port-added and is removed (user: setup screen not faithful).
        self.icons = p.add(W.IconStrip(
            x, y, list(range(NUM_APPEARANCE_ICONS)),
            lambda: self.icon_index,
            self._set_icon,
            cell=40, draw_cell=self._draw_tank_icon))
        y += 40 + 2
        # appearance slider (drives the same index as the strip; 0..6).
        self.icon_slider = p.add(Slider(
            x, y, "", list(range(NUM_APPEARANCE_ICONS)),
            lambda: self.icon_index,
            self._set_icon, w=NUM_APPEARANCE_ICONS * 40))
        y += 30
        # --- human/computer selector: 2 icon cells + short slider beneath ------
        # (RE: the 2-position slider d09c that swaps Person<->Computer panels.)
        # NO text label (tag-9 blank spacer in the real; "Player type:" was added).
        self.type_icons = p.add(W.IconStrip(
            x, y, [self._SEL_PERSON, self._SEL_COMPUTER],
            lambda: (self._SEL_COMPUTER if self.is_computer else self._SEL_PERSON),
            self._set_player_type,
            cell=40, draw_cell=self._draw_type_cell))
        y += 40 + 2
        self.type_slider = p.add(Slider(
            x, y, "", [self._SEL_PERSON, self._SEL_COMPUTER],
            lambda: (self._SEL_COMPUTER if self.is_computer else self._SEL_PERSON),
            self._set_player_type, w=2 * 40,
            fmt=lambda v: "Computer" if v == self._SEL_COMPUTER else "Person"))
        y += 30
        # --- Simultaneous 6-key bind block (humans only): six capture Frames ---
        self.sim_frames = []
        if self._sim:
            p.add(Label(x, y, "Keys (Simultaneous):"))
            y += 18
            fw, fh = 108, 26
            for i, lbl in enumerate(self.SIM_KEY_LABELS):
                fx = x + (i % 3) * (fw + 4)
                fy = y + (i // 3) * (fh + 16)

                def getk(i=i):
                    return self.sim_keys[i] or "?"

                def setk(v, i=i):
                    self._set_sim_key(i, v)
                fr = Frame(fx, fy, fw, fh, title=lbl, capture=True,
                           get_key=getk, set_key=setk)
                self.sim_frames.append(p.add(fr))
            y += 2 * (fh + 16)
        # --- ~Done (default button; bottom-right) ------------------------------
        p.add(Button(p.rect.right - 86, p.rect.bottom - 30, "~Done",
                     "tank_done", default=True))
        # Seed the enabled flags for the conditional top region so hit-testing is
        # correct on the first frame regardless of the host loop's draw/handle
        # order (draw() re-asserts these every frame).
        self.radio.enabled = self.is_computer
        self.name_field.enabled = not self.is_computer
        self.name_label.enabled = not self.is_computer

    def _set_icon(self, i):
        # appearance index, clamped to the seven selectable cells.
        self.icon_index = max(0, min(NUM_APPEARANCE_ICONS - 1, int(i)))

    def _set_player_type(self, i):
        # the 2-position selector: 0 = Person, 1 = Computer.
        self.is_computer = (int(i) == self._SEL_COMPUTER)

    def _set_sim_key(self, i, v):
        # each of the six keys MUST be unique (manual L264-266: a repeat beeps and
        # is rejected).  Reject a duplicate rather than overwrite.
        v = str(v).upper()
        if v and v in [k for j, k in enumerate(self.sim_keys) if j != i]:
            return                       # duplicate -> reject (the "beep")
        self.sim_keys[i] = v

    # Per-cell appearance: each of the 7 cells draws its OWN design (RE: the
    # appearance picker is design-parameterized, NOT one tinted hull -- per-cell
    # painter FUN_3014_0330.c:86-99 strokes a distinct shape per index;
    # sprites.TANK_DESIGNS).  All cells are the player's own color (the v1.50
    # screenshot shows player-color tanks).  The triple-turret cell (index 6) is
    # CPU+registered-only; it is drawn GRAYED when the current player is a human
    # (SCORCH.DOC:L344-346 "will appear grayed").
    def _draw_tank_icon(self, surf, box, i, c):
        """Paint appearance cell `i` as its own design, in the player's color."""
        # CPU-only triple-turret cell is grayed while configuring a human.
        grayed = (i == TANK_ICON_CPU_ONLY) and not self.is_computer
        sprites.draw_tank_icon_cell(surf, box, self._player_color,
                                    design_index=i, grayed=grayed, scale=2)

    def _draw_type_cell(self, surf, box, i, c):
        """Paint the human/computer selector cells: a stick-figure PERSON glyph
        (Person) and a tank glyph (Computer).  These are plain UI glyphs drawn
        procedurally (no decoded sprite table is touched)."""
        if i == self._SEL_COMPUTER:
            sprites.draw_tank_icon_cell(surf, box, self._player_color,
                                        design_index=0, scale=2)
        else:
            self._draw_person_glyph(surf, box)

    @staticmethod
    def _draw_person_glyph(surf, box):
        """A simple stick figure centered in `box` (the Person selector cell)."""
        col = (235, 235, 235)
        cx, cy = box.centerx, box.centery
        top = box.y + 8
        # head
        pygame.draw.circle(surf, col, (cx, top + 3), 4, 1)
        # body
        pygame.draw.line(surf, col, (cx, top + 7), (cx, cy + 6), 2)
        # arms
        pygame.draw.line(surf, col, (cx - 7, cy - 2), (cx + 7, cy - 2), 2)
        # legs
        pygame.draw.line(surf, col, (cx, cy + 6), (cx - 6, box.bottom - 4), 2)
        pygame.draw.line(surf, col, (cx, cy + 6), (cx + 6, box.bottom - 4), 2)

    def _team_for(self):
        # FUN_4a4c_0152.c:12 pre-fills team_id = player_index (each player on
        # their own team) when TEAM_MODE != NONE; 0 (no team) otherwise.
        if self.cfg.team_mode == C.TEAM_NONE:
            return 0
        return self.player_index

    def handle(self, e):
        act = self.panel.handle(e)
        if act == "tank_done":
            ai_class = (self.ai_index + 1) if self.is_computer else C.AI_HUMAN
            nm = self.name.strip() or f"Player {self.player_index + 1}"
            self.result = (nm, ai_class, self._team_for(), self.icon_index)
            return "tank_done"
        return act

    def _cover(self, surf, rect, pad=3):
        """Opaquely paint the panel color over the INACTIVE top-region widget so
        it is fully hidden (the screenshots show Name XOR radios, never both; a
        translucent scrim leaves text legible, so an opaque fill is required)."""
        r = rect.inflate(pad * 2, pad * 2)
        surf.fill(W.C_PANEL, r)

    def update(self, dt):
        # Advance the background palette cycle (FUN_4d9b_003b retrace rotate): the
        # 40-shade band rotates so the bright stripe flows across.  See __init__.
        self._cycle_phase = (self._cycle_phase + self._cycle_rate * dt) % self._RAMP
        return None

    def draw(self, surf):
        # Exactly one top-region widget is active per is_computer: Person shows
        # the Name field, Computer shows the AI radios (RE: the two sub-panels).
        self.name_label.enabled = not self.is_computer
        self.name_field.enabled = not self.is_computer
        self.radio.enabled = self.is_computer
        for fr in self.sim_frames:
            fr.enabled = not self.is_computer
        # Background: the player-color vertical shade field, palette-cycled so it
        # flows (SCORCH.DOC:L228-229; FUN_3014_00d2.c:36-44 + FUN_4d9b_003b rotate).
        self._draw_shade_field(surf)
        self.panel.draw(surf, dim_bg=False)
        # The Name field and the AI radios share the same vertical slot (RE: the
        # two sub-panels).  Cover the INACTIVE one with the panel color, then
        # re-draw the ACTIVE one on top so the dialog reads as Name XOR radios.
        if self.is_computer:
            # Person panel hidden: cover the Name field region; redraw radios.
            self._cover(surf, self.name_field.rect.union(self.name_label.rect))
            self.radio.draw(surf)
        else:
            # Computer panel hidden: cover the radios; redraw the Name field.
            self._cover(surf, self.radio.rect)
            self.name_label.draw(surf)
            self.name_field.draw(surf)
        draw_cursor(surf)


# ===========================================================================
# 3b. CONFIGURE TEAMS  (System Menu -> Reassign Teams; and after setup when
#     TEAM_MODE != NONE, per FUN_3014_00d2.c:70-73)
# ===========================================================================
class ConfigureTeamsScreen(Screen):
    """SCREENS.md s10 / FUN_4a4c_0646.  `Configure Teams` [V 1396]: one row per
    player (player name + a `Team %d` team-id spinner, label [V 1447]).  The
    user assigns each player's team; FUN_4a4c_0152.c:12 pre-fills team_id =
    player_index, so the dialog opens with every player on their own team.
    Spinner range is [0,9] (FUN_4a4c_018c.c:12-13 validates team-id in 0..9).

    Mutates each Tank.team_id in place; returns 'pop' on ~Done / Esc /
    click-outside (baseline modal, dialog[5]==0).  `state` exposes `.tanks`.
    """
    opaque = False

    TEAM_MIN, TEAM_MAX = 0, 9          # FUN_4a4c_018c.c:12-13 valid team range

    def __init__(self, state, w, h):
        self.state = state
        self.w, self.h = w, h
        self.tanks = list(state.tanks)
        n = len(self.tanks)
        ph = 56 + n * 26 + 40
        self.panel = Panel(w // 2 - 170, max(20, h // 2 - ph // 2), 340, ph,
                           "Configure Teams", cancel_action="pop")
        self._build()

    def _build(self):
        p = self.panel
        x = p.rect.x + 18
        y = p.rect.y + 30
        # one row per player: name (static) + `Team %d` spinner bound to team_id.
        # accel keys '1'..'9','0' per row mirror FUN_4a4c_0646.c:46-52.
        for i, t in enumerate(self.tanks):
            p.add(Label(x, y + 2, t.name, bold=True))

            def getn(t=t):
                return t.team_id

            def setn(v, t=t):
                t.team_id = int(v)
            # "Team %d" label (verbatim format [V 1447])
            p.add(Spinner(x + 150, y, "Team", getn, setn,
                          self.TEAM_MIN, self.TEAM_MAX, step=1, w=160))
            y += 26
        # ~Done (default button); Enter/Esc/click-outside all leave -> 'pop'
        p.add(Button(p.rect.centerx - 30, p.rect.bottom - 30, "~Done", "pop",
                     default=True))

    def handle(self, e):
        return self.panel.handle(e)

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        draw_cursor(surf)


# ===========================================================================
# 4. SHOP / BUY SCREEN
# ===========================================================================
# The shop's 21-entry icon palette (6-bit DAC), byte-recovered from the shop
# runner FUN_1dbc_1aa8.c:26-46 (the `ef08(0x1000, idx, R, G, B)` per-entry sets,
# in idx order 0..0x14).  Uploaded to DAC band 0xAA..0xBE on shop open via
# `eefc(0x1000, 0xaa, 0x15)` (FUN_1dbc_1aa8.c:47); shop icon pixel value v -> DAC
# index 0xAA+v.  Defined here (not in palette.py, which this agent must not edit).
SHOP_ICON_BASE = 0xAA                                   # DAC index 0xaa = staging[0]
SHOP_ICON_COUNT = 0x15                                  # 21 entries (eefc count)
SHOP_ICON_RGB6 = [
    (0x00, 0x00, 0x00),   # 0x00
    (0x3f, 0x3f, 0x00),   # 0x01  yellow
    (0x3f, 0x0a, 0x0a),   # 0x02  red  (cycled: pulse, FUN_1dbc_0874:13)
    (0x3f, 0x3f, 0x3f),   # 0x03  white
    (0x3f, 0x17, 0x3f),   # 0x04  violet
    (0x28, 0x0f, 0x0f),   # 0x05  dark red
    (0x26, 0x19, 0x11),   # 0x06  brown
    (0x3f, 0x00, 0x00),   # 0x07  pure red
    (0x3f, 0x20, 0x0a),   # 0x08  orange  (cycled: flame)
    (0x3f, 0x00, 0x3f),   # 0x09  magenta (cycled: flame)
    (0x3f, 0x0c, 0x0c),   # 0x0a  light red (cycled: flame)
    (0x3f, 0x00, 0x1e),   # 0x0b  pink/red (cycled: flame)
    (0x0a, 0x0a, 0x1e),   # 0x0c  dark blue
    (0x0f, 0x0f, 0x0f),   # 0x0d  dark grey
    (0x00, 0x00, 0x00),   # 0x0e  black     (cycled: ember head)
    (0x0f, 0x0f, 0x0f),   # 0x0f  grey ramp (cycled: ember)
    (0x1e, 0x1e, 0x1e),   # 0x10  grey ramp (cycled: ember)
    (0x2d, 0x2d, 0x2d),   # 0x11  grey ramp (cycled: ember)
    (0x3c, 0x3c, 0x3c),   # 0x12  grey ramp (cycled: ember)
    (0x2d, 0x2d, 0x2d),   # 0x13  grey
    (0x14, 0x14, 0x3c),   # 0x14  blue
]
# Re-upload count for the per-frame cycle (FUN_1dbc_0874.c:71 `eefc(...,0xaa,0x14)`
# = 20 staging entries 0..0x13 -> DAC 0xAA..0xBD); idx 0x14 is set once on open and
# never re-cycled, so it is excluded from the per-frame mirror.
SHOP_CYCLE_COUNT = 0x14


def _build_shop_lut():
    """A LiveLUT seeded from the at-rest palette, with the 21-entry shop icon band
    installed at DAC 0xAA..0xBE AND mirrored into the low staging slots 0..0x14
    (FUN_1dbc_0874 cycles those low slots, then re-uploads them to 0xAA..).

    The low-slot copy lets palette.firewall_apply -- which reproduces FUN_1dbc_0874
    by writing the low indices 2 / 8..0xB / 0xE..0x12 -- run against the real shop
    base colours; ShopScreen.update then mirrors the cycled low slots up to the
    0xAA band the icons actually index."""
    lut = palette.LiveLUT()
    rows = [palette._rgb8(*c) for c in SHOP_ICON_RGB6]
    for i, rgb in enumerate(rows):
        lut.set_index(i, rgb)                       # staging slot i (cycler base)
        lut.set_index(SHOP_ICON_BASE + i, rgb)      # DAC band the icons read
    return lut


class ShopScreen(Screen):
    """The buy SHOP, rebuilt from the v1.50 screenshot (primary source) and
    cross-checked against the binary's real shop builder.

    RE (the shop HAS two category tabs -- an EARLIER rebuild wrongly removed them
    after an incomplete read; restored 2026-06-25 from FUN_1dbc_0704/_18f2):
      - Builder FUN_1dbc_1536, runner FUN_1dbc_1aa8, row renderer FUN_1dbc_2266,
        list builder FUN_1dbc_0704, tab toggle FUN_1dbc_18f2.
      - TWO category tabs, Weapons (string 0x589c1) and Miscellaneous (0x589c9):
        FUN_1dbc_18f2 sets DAT_5f38_cab4 to the clicked tab's id (+0xe) then calls
        FUN_1dbc_0704(cab4,...), which builds the list from ONE of two disjoint
        index ranges -- [0,e4f0) for Weapons, [e4f0,1bb6) for Miscellaneous.
        FUN_26b3_00a4.c:11-16 sets e4f0 at the first item whose handler words
        (+0x1200/+0x1202) are both zero, i.e. the weapons (which carry a projectile
        handler) come first, then the handler-less equip items.  Within a category
        the list is ARMS+affordability-filtered (FUN_1dbc_0704.c:29).  "Weapons" is
        ALSO the static dialog TITLE (FUN_1dbc_1536.c:22); the tabs are separate.
      - Row layout, left-to-right (FUN_1dbc_2266.c:16-39):
          [Owned count "%d"] [weapon icon] [Name] [right "$%ld/%d" = price/bundle]
        The price is ONE token "$<price>/<bundle>", NOT split columns.  The
        selected row carries a ">" selection arrow at far left.
      - Scroll = a tag-6 slider (id 0x100, FUN_1dbc_1536.c:34) + a tag-7
        owner-draw scrollbar (FUN_1dbc_1536.c:89): up/down scroll arrows, NOT
        Prev/Next page buttons.
      - Right controls: ~Inventory (FUN_1dbc_1536.c:68), ~Update (`:71`), ~Done
        (`:74`) stacked, plus the buy-quantity slider (the tag-6 slider) with two
        small icon cells above it (ids 0x101/0x102, `:42`/`:46`).
      - Top bar (FUN_1dbc_1aa8.c:68-86): player name in player color (left),
        "Cash" + "$%ld" (center), "1 round remains" / "%s rounds remain" (right).

    Wiring preserved for main.py/game.py:
      - `.tank` (read by main.py:294,303), `.sell_slot` (main.py:292).
      - actions: 'pop' (~Done), 'push:sell' (Sell), 'shop_inventory' (~Inventory).
      - buys via economy.buy (the gate is economy.buy; _affordable mirrors it).

    SHOP ICON PALETTE + PER-FRAME CYCLE (RE, byte-exact -- CORRECTS a prior
    "the shop has NO animation" negative result, which was wrong):
      - The prior verdict claimed FUN_1dbc_1536.c:19 zeroes the modal idle hook so
        nothing ticks.  The BYTES say otherwise: the shop dialog builder installs
        THREE far-pointer hooks into the dialog struct, including the idle/redraw
        hook at struct +0x1c/+0x1e = FUN_1dbc_0874 (FUN_1dbc_1536.c:23-24
        `*(struct+0x1c)=0x874; *(struct+0x1e)=<seg>`).  The modal runner fires that
        hook EVERY idle iteration: FUN_4f19_045d.c:137-142
        `if (param_2[0xe]!=0 ...) (*(code*)param_2[0xe])()`, where param_2[0xe] is
        byte offset 0x1c.  So FUN_1dbc_0874 IS the shop's per-frame palette cycle;
        its "0 static callers / vestigial firewall" label is the idle-hook-dispatch
        trap (the shared `s_..firewall..triggered` string is just the stack-guard
        panic message every function references, NOT a firewall semantic).
      - The shop installs a 21-entry icon palette to DAC band 0xAA on open
        (FUN_1dbc_1aa8.c:26-47): `ef08(0x1000,i,R,G,B)` writes staging[i] for
        i=0..0x14, then `eefc(0x1000,0xaa,0x15)` uploads staging[0..0x14] to
        DAC[0xAA..0xBE] (block-upload FUN_4d9b_00db: out(0x3c8,0xaa) then 21 RGB
        triples; per-entry set FUN_4d9b_00a8: staging[i*3..]).  Shop icon pixel
        value v -> DAC[0xAA+v].  The 21 colours are byte-exact (SHOP_ICON_RGB6).
      - FUN_1dbc_0874 then re-cycles a subset of that band every idle tick: pulse
        idx 2 (:13), flame idx 8..0xB from the 4-colour table @0x1f62 every 8th
        tick (:14-47), ember/grey ramp idx 0xE..0x12 (:49-70), then re-uploads
        staging[0..0x13] to DAC[0xAA..0xBD] (`eefc(...,0xaa,0x14)`, :71).  14 of the
        48 Table-A weapon icons use a cycled slot, so those icons shimmer.  The
        per-tick math is palette.firewall_apply (verified line-for-line vs the
        decompile); only its NAME there is the misattribution.
      - CADENCE (RECONSTRUCTED): the idle loop is retrace-gated, not a fixed FPS
        ([[scorch-timing-model]]); the counter is advanced on a wall-clock
        accumulator at C.PALETTE_CYCLE_HZ (70), the same ceiling game._tick_palette
        uses, so it is frame-rate independent.
      - Other shop motion is still INPUT-driven only (scroll-list + selection bar/
        '>' arrow); no zoom-wipe on shop open/close (FUN_4f19_024c -> FUN_1000_1639,
        not the FUN_2917 wipe).
    """
    opaque = True

    def __init__(self, state, tank, w, h):
        self.state = state
        self.tank = tank
        self.w, self.h = w, h
        self.econ = state.economy
        self.sel_row = 0                 # selected item index (into self.items)
        self.scroll = 0                  # top visible row
        self.rows_visible = 18           # default; recomputed from panel geometry below
        self.category = 0                # 0=Weapons, 1=Miscellaneous (RE: DAT_5f38_cab4)
        self.sell_slot = None
        # Static title "Weapons" (RE: dialog title, not a tab).
        self.panel = Panel(0, 0, w, h, "Weapons", cancel_action="pop")
        self._build_chrome()
        # FUN_1dbc_1536.c:18 builds the shop at (0,0,ef3e,ef3a) = the FULL screen
        # (edge-to-edge, not an inset panel); and FUN_1dbc_1aa8.c:48-54 sizes the page
        # (cabe) to however many 20px rows fit in [grid_top, list_bottom], native cap
        # 0x2c=44 -- it SCALES with screen height.  Derive rows_visible from the panel
        # geometry (port grid pitch 18px, see the item-grid render) instead of a fixed
        # 18, so a tall window fills the screen and one arrow-press pages a screenful.
        self.rows_visible = max(1, min(44, (self._scroll_dn_y - self._grid_top) // 18))
        self._refresh_items()
        # Shop icon palette (DAC band 0xAA) + its per-frame DAC cycle (FUN_1dbc_0874,
        # installed as the shop modal's idle hook -- see the class docstring).  The
        # icons are drawn THROUGH this LUT (pal=..., color=0xAA), not the fake
        # sprites._VIS_RGB inspection palette.
        self.shop_lut = _build_shop_lut()
        self._cycle_counter = 0          # FUN_1dbc_0874 DAT_5f38_00ec analog
        self._cycle_accum = 0.0          # wall-clock accumulator (70 Hz pacing)

    # -- item list (ONE flat ARMS-filtered list; RE FUN_1dbc_0704) ----------
    def _refresh_items(self):
        """The visible purchasable list for the ACTIVE category, in on-disk order.
        The shop has TWO category tabs (RE: FUN_1dbc_18f2 toggles DAT_5f38_cab4,
        then FUN_1dbc_0704 re-filters one of two disjoint index ranges): Weapons =
        the leading run of items that carry a projectile handler (port: behavior
        != "equip"), Miscellaneous = the rest (the handler-less equip items --
        guidance/utility/shield).  FUN_26b3_00a4.c:11-16 finds the boundary e4f0 at
        the first record whose handler words (+0x1200/+0x1202) are both zero; in
        the port that is exactly idx 33 (Heat Guidance), so 0..32 = Weapons,
        33..47 = Miscellaneous.  Within the category an item shows iff it is
        ARMS-gated in / enabled AND the tank can AFFORD its bundle price now (cash
        >= price); unaffordable items are REMOVED, not greyed (FUN_1dbc_0704.c:29
        gates each row on the money test), so the list compacts.  The 99 cap is a
        BUY gate, not a display filter."""
        want_weapon = (self.category == 0)
        self.items = [slot for slot, it in enumerate(weapons.ITEMS)
                      if self.econ.available[slot]
                      and getattr(it, "enabled", True)
                      and ((it.behavior != "equip") == want_weapon)
                      and self.tank.cash >= self.econ.price[slot]]
        self.sel_row = min(self.sel_row, max(0, len(self.items) - 1))
        self.scroll = max(0, min(self._max_scroll(), self.scroll))

    # -- chrome (right-side controls + scroll arrows, persistent) -----------
    def _build_chrome(self):
        p = self.panel
        # Geometry: the list occupies the left ~75%; the controls column is on the
        # right.  Top bar sits in the title-bar band; the column-header row and the
        # item grid sit below it.
        self._list_x = p.rect.x + 12
        self._ctrl_x = p.rect.right - 150       # right controls column
        self._list_right = self._ctrl_x - 40    # leave room for the scroll arrows
        self._hdr_y = p.rect.y + 52
        self._grid_top = self._hdr_y + 20
        # up/down scroll arrows (the tag-7 scrollbar pair) at the right edge of
        # the list.  Routed via internal tuple actions so no new main.py action is
        # needed; the keyboard PgUp/PgDn + wheel mirror them in handle().
        sx = self._list_right + 8
        self._scroll_up = p.add(Button(sx, self._grid_top, "^", ("__scroll__", -1),
                                       w=24))
        self._scroll_dn_y = p.rect.bottom - 56
        self._scroll_dn = p.add(Button(sx, self._scroll_dn_y, "v",
                                       ("__scroll__", 1), w=24))
        # right controls column: Update / Inventory / Done (stacked).  RE (the
        # shop builder FUN_1dbc_1536.c:68/71/74) has EXACTLY these three buttons;
        # there is no Sell button in the v1.50 shop, so none is drawn here.  The
        # SellScreen and main.py's 'push:sell' path remain intact but are not
        # reached from the shop (matching the binary); a sell is a separate
        # dialog in the original.
        cx = self._ctrl_x
        cy = p.rect.y + 56
        p.add(Button(cx, cy, "~Update", "buy", w=130, default=True)); cy += 30
        p.add(Button(cx, cy, "~Inventory", "inventory", w=130)); cy += 30
        p.add(Button(cx, cy, "~Done", "pop", w=130)); cy += 44
        # category tabs: Weapons / Miscellaneous (RE: FUN_1dbc_18f2 toggles
        # DAT_5f38_cab4, then FUN_1dbc_0704 re-filters the list).  The binary draws
        # these as the gun/box group-selector icons; the port labels them.  The
        # active tab is highlighted (IconStrip outlines get_idx()).  This REPLACES
        # the prior fabricated qty icons + "Qty" slider -- the v1.50 shop has no
        # quantity control (it buys one bundle per Update click).
        self._cat_tabs = p.add(W.IconStrip(
            cx, cy, [0, 1],
            lambda: self.category, self._category_click,
            cell=65, draw_cell=self._draw_category_icon))

    def _category_click(self, i):
        """Switch the active shop category (0=Weapons, 1=Miscellaneous) and
        re-filter the list (RE: FUN_1dbc_18f2 sets DAT_5f38_cab4 then calls
        FUN_1dbc_0704).  Resets the cursor to the top of the new list."""
        i = 0 if i == 0 else 1
        if i != self.category:
            self.category = i
            self.sel_row = 0
            self.scroll = 0
            self._refresh_items()

    def _draw_category_icon(self, surf, box, i, c):
        txt = "Weapons" if i == 0 else "Misc"
        t = W.font(12, bold=True).render(txt, True, W.C_TEXT)
        surf.blit(t, (box.centerx - t.get_width() // 2,
                      box.centery - t.get_height() // 2))

    # -- scrolling ----------------------------------------------------------
    def _max_scroll(self):
        return max(0, len(self.items) - self.rows_visible)

    def _scroll_by(self, delta):
        self.scroll = max(0, min(self._max_scroll(), self.scroll + delta))

    def _move_selection(self, delta):
        """Move the selected row by `delta`, clamped, scrolling to keep it in the
        visible window."""
        if not self.items:
            return
        self.sel_row = max(0, min(len(self.items) - 1, self.sel_row + delta))
        if self.sel_row < self.scroll:
            self.scroll = self.sel_row
        elif self.sel_row >= self.scroll + self.rows_visible:
            self.scroll = self.sel_row - self.rows_visible + 1
        self.scroll = max(0, min(self._max_scroll(), self.scroll))

    def _affordable(self, slot):
        """True iff the tank can buy this row now (price <= cash AND arms-gated
        in AND below the 99 cap).  Mirrors the economy.buy gate (economy.py:
        41-52)."""
        return (self.econ.available[slot]
                and self.tank.cash >= self.econ.price[slot]
                and self.tank.inventory[slot] < C.INVENTORY_CAP)

    # -- helpers ------------------------------------------------------------
    def _selected_slot(self):
        if 0 <= self.sel_row < len(self.items):
            return self.items[self.sel_row]
        return None

    def _buy_selected(self):
        """~Update buys ONE bundle of the selected row.  The v1.50 shop buys a
        single bundle per Update click -- there is no quantity control (the
        fabricated qty slider was removed).  A failed gate beeps."""
        slot = self._selected_slot()
        if slot is None:
            return
        if not self._affordable(slot) or not self.econ.buy(self.tank, slot):
            from .sound import sfx             # ui beep on buy fail (FUN_5571_0007(200,0x28))
            sfx.play("ui_beep", enabled=self.econ.cfg.is_on("SOUND"))
        else:
            # Cash dropped: rebuild the visible list so items the tank can no
            # longer afford are REMOVED (the real shop re-runs FUN_1dbc_0704 after
            # each buy).  Keep the cursor on the same item when it survives.
            self._refresh_items()
            if slot in self.items:
                self.sel_row = self.items.index(slot)
                self.scroll = max(0, min(self._max_scroll(), self.scroll))

    def handle(self, e):
        # row selection by mouse click inside the grid
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            gy = self._grid_top
            for r in range(self.rows_visible):
                idx = self.scroll + r
                if idx >= len(self.items):
                    break
                row_rect = pygame.Rect(self._list_x, gy + r * 18,
                                       self._list_right - self._list_x, 18)
                if row_rect.collidepoint(e.pos):
                    self.sel_row = idx
                    return None
        # mouse wheel scrolls one row
        if e.type == pygame.MOUSEBUTTONDOWN and e.button in (4, 5):
            self._scroll_by(-1 if e.button == 4 else 1)
            return None
        # keyboard: Up/Down move the selection; PgUp/PgDn page the grid.
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_DOWN:
                self._move_selection(1); return None
            if e.key == pygame.K_UP:
                self._move_selection(-1); return None
            if e.key == pygame.K_PAGEDOWN:
                self._scroll_by(self.rows_visible)
                self.sel_row = min(len(self.items) - 1,
                                   max(self.sel_row, self.scroll))
                return None
            if e.key == pygame.K_PAGEUP:
                self._scroll_by(-self.rows_visible)
                self.sel_row = max(0, min(self.sel_row,
                                          self.scroll + self.rows_visible - 1))
                return None
        # scroll arrows resolve to ('__scroll__', d) internal actions
        act = self.panel.handle(e)
        if isinstance(act, tuple) and act and act[0] == "__scroll__":
            # The shop PAGES: FUN_1dbc_0d29 does cac2 +/-= cabe (page size), never
            # +/-1 (exhaustive opcode scan: cac2 is only ever moved by a page or to 0).
            # act[1] is the direction (+/-1); step a full visible page.
            self._scroll_by(act[1] * self.rows_visible)
            return None
        if act == "buy":
            self._buy_selected()
            return None
        if act == "inventory":
            # ~Inventory: open this shopper's loadout panel over the shop.  main.py
            # reads self.top.tank to push InventoryScreen for THIS tank.
            return "shop_inventory"
        if act == "sell_req":
            slot = self._selected_slot()
            if slot is not None and self.tank.inventory[slot] > 0:
                self.sell_slot = slot
                return "push:sell"
            return None
        return act

    def update(self, dt):
        """Drive the shop's per-frame DAC color cycle (FUN_1dbc_0874, the shop
        modal's idle hook -- see the class docstring).

        The binary's idle loop is retrace-gated, not a fixed FPS; advance the
        counter on a wall-clock accumulator at C.PALETTE_CYCLE_HZ (70) so the cycle
        is frame-rate independent (cadence RECONSTRUCTED, mechanism/colours exact).
        palette.firewall_apply reproduces FUN_1dbc_0874 tick-for-tick on the LOW
        staging slots (idx 2 / 8..0xB / 0xE..0x12); mirror those up to the 0xAA band
        the icons index, reproducing the per-tick `eefc(...,0xaa,0x14)` re-upload of
        staging[0..0x13] -> DAC[0xAA..0xBD] (FUN_1dbc_0874.c:71)."""
        self._cycle_accum += dt * C.PALETTE_CYCLE_HZ
        ticks = int(self._cycle_accum)
        if ticks <= 0:
            return None
        self._cycle_accum -= ticks
        for _ in range(ticks):
            self._cycle_counter += 1                 # :6  DAT_5f38_00ec++
            if self._cycle_counter > 100:            # :7  wrap at 100
                self._cycle_counter %= 101
            palette.firewall_apply(self.shop_lut, self._cycle_counter)
        # mirror the re-uploaded staging slots up to the icon band (eefc 0xaa,0x14)
        for i in range(SHOP_CYCLE_COUNT):            # 0..0x13
            self.shop_lut.set_index(SHOP_ICON_BASE + i, self.shop_lut[i])
        return None

    def draw(self, surf):
        surf.fill(W.C_BG)
        self.panel.draw(surf, dim_bg=False)
        p = self.panel
        # -- top bar (RE FUN_1dbc_1aa8.c:68-86): name (player color) | Cash | rounds
        bar_y = p.rect.y + 26
        # player name in the player's color, far left (Tank.player_index keys the
        # team-color table, same source the in-game HUD uses)
        pidx = getattr(self.tank, "player_index", 0)
        name_col = palette.TEAM_RGB[pidx % len(palette.TEAM_RGB)]
        W._draw_accel_text(surf, self.tank.name, p.rect.x + 12, bar_y, name_col,
                           W.font(15, bold=True))
        # "Cash: $%ld" centered (RE: "Cash" label + "$%ld" value; no comma in the
        # binary's printf -- the screenshot's comma is a display artifact).
        cash = f"Cash: ${self.tank.cash}"
        cf = W.font(15, bold=True)
        cw = cf.size(cash)[0]
        W._draw_accel_text(surf, cash, p.rect.centerx - cw // 2, bar_y, W.C_TEXT, cf)
        # "%d rounds remain" / "1 round remains" right
        remain = self.state.cfg.MAXROUNDS - self.state.round_index
        rtext = "1 round remains" if remain == 1 else f"{remain} rounds remain"
        rw = W.font(15).size(rtext)[0]
        W._draw_accel_text(surf, rtext, self._list_right - rw, bar_y, W.C_TEXT,
                           W.font(15))
        # No per-list section/column header is drawn: the binary's shop draws the
        # word "Weapons" exactly ONCE, as the dialog TITLE (FUN_1dbc_1536.c:22,
        # string id 0x124d -> Panel title bar above).  FUN_1dbc_1aa8 (top bar) and
        # FUN_1dbc_2266 (rows) draw no second "Weapons" label and no column-header
        # row -- the rows follow the name/Cash/rounds bar directly.  The prior
        # second "Weapons" label here was a port artifact (it read like a lone
        # category tab) and is removed; _grid_top geometry is unchanged.
        # -- item rows (RE FUN_1dbc_2266): >arrow | owned | icon | name | $p/b ----
        gy = self._grid_top
        lx = self._list_x
        # column x-offsets within a row (left-to-right), price right-aligned.
        arrow_x = lx
        owned_x = lx + 14
        icon_x = lx + 44
        name_x = lx + 70
        price_right = self._list_right - 6
        fnt = W.font(14)
        for r in range(self.rows_visible):
            idx = self.scroll + r
            if idx >= len(self.items):
                break
            slot = self.items[idx]
            it = weapons.ITEMS[slot]
            yy = gy + r * 18
            sel = (idx == self.sel_row)
            if sel:
                pygame.draw.rect(surf, W.C_PANEL_HI,
                                 (lx - 2, yy - 1, self._list_right - lx, 17))
            # Every visible row is affordable (unaffordable items are filtered
            # OUT of self.items per FUN_1dbc_0704, not greyed), so rows draw in the
            # normal text colour.  A maxed item (Baby Missile at 99) shows
            # normally; the 99 cap only blocks the buy (a beep), it is not a
            # display state.
            col = W.C_TEXT
            # selection ">" arrow at far left (RE: selected-row marker)
            if sel:
                surf.blit(W.font(14, bold=True).render(">", True, W.C_TEXT),
                          (arrow_x, yy))
            # Owned count (RE: leftmost field; inventory[slot], e.g. Baby Missile 99)
            owned = self.tank.inventory[slot]
            surf.blit(fnt.render(str(owned), True, col), (owned_x, yy))
            # weapon icon: the REAL per-weapon Table-A sprite, indexed by the
            # weapon SLOT -- exactly as the binary's row renderer does
            # (FUN_1dbc_2266.c:21  FUN_2f71_01a3(x, y, weapon_index); Table-A base
            # 0x3826 stride 0x7d, 48 icons 0..0x2f aligned to the 48 item slots).
            # The prior code drew render.weapon_icon_name() = a CATEGORY-shared
            # icon (all 3 rollers -> one ball, all shields -> one ring), so
            # per-weapon icons AND their colours were wrong.  Rendered THROUGH the
            # shop's real DAC band 0xAA (color base = SHOP_ICON_BASE + the live shop
            # LUT) so pixel value v plots DAC[0xAA+v] -- the colours the icons were
            # authored against (FUN_1dbc_1aa8.c:26-47), NOT the fake _VIS_RGB.
            # scale=1 = native ~13px (the binary does not scale shop icons); at
            # scale=2 the icon overflows the 18px row and bleeds into the next row.
            spr = sprites.get_sprite("A", slot, color=SHOP_ICON_BASE,
                                     pal=self.shop_lut.table, scale=1)
            if spr is not None:
                surf.blit(spr, (icon_x, yy))
            # Name
            surf.blit(fnt.render(it.name, True, col), (name_x, yy))
            # price token "$<price>/<bundle>" as ONE right-aligned token (RE
            # FUN_1dbc_2266.c:34-39 format "$%ld/%d")
            price = self.econ.price[slot]
            bundle = it.bundle
            ptok = f"${price}/{bundle}"
            pw = fnt.size(ptok)[0]
            surf.blit(fnt.render(ptok, True, col), (price_right - pw, yy))
        draw_cursor(surf)


# ===========================================================================
# 5. SELL EQUIPMENT
# ===========================================================================
class SellScreen(Screen):
    """SCREENS.md s5.  Sell Equipment dialog for one item: the Offer (computed
    from live price, exactly as economy.sell), a Quantity-to-sell spinner
    (1..owned), and ~Accept (default) / ~Reject.  Accept commits via
    economy.sell then 'pop'; Reject -> 'pop'.
    """
    opaque = False

    def __init__(self, state, tank, slot, w, h):
        self.state = state
        self.tank = tank
        self.slot = slot
        self.econ = state.economy
        self.w, self.h = w, h
        self.qty = 1
        self.committed = 0
        self.panel = Panel(w // 2 - 150, h // 2 - 90, 300, 180, "Sell Equipment",
                           cancel_action="pop")
        self._build()

    def _offer(self, qty):
        """Replicates economy.sell pricing WITHOUT committing (s5; offer =
        0.80/0.65 x live per-unit price x qty)."""
        mult = (C.SELLBACK_MULT_FREEMARKET if self.econ.cfg.is_on("FREE_MARKET")
                else C.SELLBACK_MULT_NORMAL)
        bundle = weapons.ITEMS[self.slot].bundle or 1
        return round(self.econ.price[self.slot] * qty * mult / bundle)

    def _build(self):
        p = self.panel
        x = p.rect.x + 18
        y = p.rect.y + 30
        it = weapons.ITEMS[self.slot]
        p.add(Label(x, y, it.name, bold=True)); y += 24
        # ~Quantity to sell: spinner, clamps 1..owned (s5)
        owned = max(1, self.tank.inventory[self.slot])

        def getq():
            return self.qty

        def setq(v):
            self.qty = int(v)
        self.qty_spin = p.add(Spinner(x, y, "~Quantity to sell:", getq, setq,
                                      1, owned, step=1, w=250))
        y += 26
        # Offer label (computed live in draw)
        self.offer_label = p.add(Label(x, y, "Offer: $0")); y += 30
        # ~Accept (default) / ~Reject
        p.add(Button(x, p.rect.bottom - 30, "~Accept", "accept", default=True))
        p.add(Button(x + 110, p.rect.bottom - 30, "~Reject", "pop"))

    def handle(self, e):
        act = self.panel.handle(e)
        if act == "accept":
            self.committed = self.econ.sell(self.tank, self.slot, self.qty)
            return "pop"
        return act

    def draw(self, surf):
        # recompute offer for the current quantity
        self.offer_label.label = f"Offer: ${self._offer(self.qty)}"
        self.panel.draw(surf, dim_bg=True)
        draw_cursor(surf)


# ===========================================================================
# 6. INVENTORY / WEAPON-LOADOUT PANEL
# ===========================================================================
class InventoryScreen(Screen):
    """SCREENS.md s6 / catalog 17 s3.1.  In-round Inventory panel (key `i`, or
    right-click the player name -> 'open_inventory').  Builder FUN_3014_14cb +
    runner FUN_3014_10bd (in-round, param_1==1).

    Lists the player's owned items by category with counts (s6:478), shows the
    8-cell weapon-icon array (s6 widget #6, tag 8 `3a81`; selected weapon ->
    *DAT_5f38_5182), and exposes the in-round guidance icon-strip (s6 widget #4,
    tag 4 `30be`; "Shows guidance options", bound to player +0x2a).

    Behaviour (per task contract):
      - clicking an offensive-weapon row OR a weapon-array cell sets
        `tank.selected_weapon` (identical to the HUD weapon-cycle: the row set is
        `ingame._owned_offensive`, i.e. offensive AND has_ammo; Baby Missile is
        always present and shows "unlimited"),
      - clicking a guidance row sets `tank.selected_guidance` (the `None` row
        clears it to Python `None`; guidance otherwise resets to None after
        firing, objects.Tank.selected_guidance),
      - shields / parachutes / batteries / triggers / fuel are shown read-only
        (the status-bar fields, s8c).

    Modal contract: SCREENS.md s6:455 marks the dialog modal (`dialog[0xa]=1`),
    and widgets.Panel lists in-round Inventory among the no_cancel panels.  The
    task overrides that here: this port returns 'pop' on ~Done / Esc /
    click-outside so a player can always leave the loadout view.  Divergence
    documented; behaviour follows the task's explicit contract.
    """
    opaque = True

    # guidance item slots (weapons.ITEMS category == "guidance"): 33..37.
    _GUIDANCE_SLOTS = [i for i, it in enumerate(weapons.ITEMS)
                       if it.category == "guidance"]

    def __init__(self, state, tank, w, h):
        self.state = state
        self.tank = tank
        self.w, self.h = w, h
        # weapon set == the HUD weapon-cycle set (offensive AND owned/has_ammo).
        # Reusing ingame._owned_offensive keeps this panel and the HUD cycle from
        # drifting (ingame.py:335; task: "same as the HUD weapon-cycle").
        self.weapon_slots = ingame._owned_offensive(tank)
        # owned guidance items (count > 0); the panel always offers a "None" row.
        self.guidance_slots = [s for s in self._GUIDANCE_SLOTS
                               if tank.inventory[s] > 0]
        self.panel = Panel(20, 16, w - 40, h - 32, "Inventory",
                           cancel_action="pop")
        # geometry filled in by _build_chrome / used by draw + hit-testing
        self._wrows = []          # (slot, y) for the clickable weapon rows
        self._grows = []          # (slot_or_None, y) for the guidance rows
        self._build_chrome()

    # -- helpers ------------------------------------------------------------
    def _count_str(self, slot):
        """Owned count for a weapon row; Baby Missile is unlimited (manual)."""
        if slot == weapons.SLOT_BABY_MISSILE:
            return "unlimited"
        return str(self.tank.inventory[slot])

    def _select_weapon(self, slot):
        self.tank.selected_weapon = slot

    def _select_guidance(self, slot):
        # the "None" row clears guidance; otherwise arm the chosen guidance item.
        self.tank.selected_guidance = slot

    def _weapon_array_index(self):
        """8-icon array cell index for the current selection (-1 if the active
        weapon is not in the owned-offensive set, e.g. just spent its last)."""
        try:
            return self.weapon_slots.index(self.tank.selected_weapon)
        except ValueError:
            return -1

    # -- chrome (buttons + the 8-icon weapon array) -------------------------
    def _build_chrome(self):
        p = self.panel
        # ~Done [1342] default button (s6 widget #2); Enter/Esc/click-out all
        # leave -> 'pop'.
        p.add(Button(p.rect.right - 80, p.rect.bottom - 30, "~Done", "pop",
                     default=True))
        # 8-cell weapon-icon array (s6 widget #6, tag 8 `3a81`).  Cells map to the
        # first <=8 owned-offensive slots; clicking a cell selects that weapon.
        self._array_slots = self.weapon_slots[:8]
        ax = p.rect.x + 16
        ay = p.rect.bottom - 30 - 40
        self._array_y = ay
        if self._array_slots:
            self.weapon_array = p.add(IconStrip(
                ax, ay, list(range(len(self._array_slots))),
                self._weapon_array_index, self._array_click,
                cell=36, draw_cell=self._draw_array_cell))
        else:
            self.weapon_array = None

    def _array_click(self, i):
        if 0 <= i < len(self._array_slots):
            self._select_weapon(self._array_slots[i])

    def _draw_array_cell(self, surf, box, i, c):
        """Paint a real extracted weapon sprite into an 8-array cell (the same
        sprite the HUD/projectile use, via render.weapon_icon_name)."""
        slot = self._array_slots[i]
        # REAL per-weapon Table-A icon by slot (FUN_2f71_01a3(x,y,weapon_index)),
        # through the shop's authored band-0xAA palette -- same as the shop list.
        # (Was render.weapon_icon_name = a category-shared icon, so every roller /
        # shield / digger drew identically.)
        spr = sprites.get_sprite("A", slot, color=sprites.WEAPON_ICON_BASE,
                                 pal=sprites.weapon_icon_palette(), scale=2)
        if spr is not None:
            surf.blit(spr, (box.x + 8, box.y + 8))

    # -- layout for the two clickable lists (recomputed each draw) ----------
    def _layout_lists(self):
        p = self.panel
        col_w = (p.rect.w - 48) // 2
        lx = p.rect.x + 16          # left column: offensive weapons
        rx = p.rect.x + 24 + col_w  # right column: guidance + read-only counts
        top = p.rect.y + 48
        self._wcol_x, self._gcol_x = lx, rx
        self._list_top = top
        self._wrows = []
        for r, slot in enumerate(self.weapon_slots):
            self._wrows.append((slot, top + r * 18))
        self._grows = []
        gy = top
        for slot in self.guidance_slots:        # owned guidance items
            self._grows.append((slot, gy)); gy += 18
        self._grows.append((None, gy))           # the always-present "None" row
        self._guidance_bottom = gy + 18

    def handle(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            self._layout_lists()
            # weapon rows (left column) -> set selected_weapon
            for slot, yy in self._wrows:
                row = pygame.Rect(self._wcol_x - 2, yy - 1,
                                  (self._gcol_x - 8) - self._wcol_x, 17)
                if row.collidepoint(e.pos):
                    self._select_weapon(slot)
                    return None
            # guidance rows (right column) -> set selected_guidance (None clears)
            for slot, yy in self._grows:
                row = pygame.Rect(self._gcol_x - 2, yy - 1,
                                  (self.panel.rect.right - 16) - self._gcol_x, 17)
                if row.collidepoint(e.pos):
                    self._select_guidance(slot)
                    return None
        # buttons + the 8-icon array + Esc/click-outside go through the Panel
        return self.panel.handle(e)

    def draw(self, surf):
        surf.fill(W.C_BG)
        self.panel.draw(surf, dim_bg=False)
        self._layout_lists()
        p = self.panel
        t = self.tank
        f = W.font(14)
        # column headers
        W._draw_accel_text(surf, "Weapons", self._wcol_x, self._list_top - 18,
                           W.C_SEL)
        W._draw_accel_text(surf, "Guidance", self._gcol_x, self._list_top - 18,
                           W.C_SEL)
        # left column: owned offensive weapons (name + count); highlight active
        for slot, yy in self._wrows:
            sel = (slot == t.selected_weapon)
            if sel:
                pygame.draw.rect(surf, W.C_PANEL_HI,
                                 (self._wcol_x - 2, yy - 1,
                                  (self._gcol_x - 8) - self._wcol_x, 17))
            item = weapons.ITEMS[slot]
            surf.blit(f.render(item.name, True, W.C_TEXT), (self._wcol_x, yy))
            cnt = self._count_str(slot)
            cw = f.size(cnt)[0]
            surf.blit(f.render(cnt, True, W.C_TEXT),
                      (self._gcol_x - 12 - cw, yy))
        # right column: guidance options (owned + None); highlight the armed one
        for slot, yy in self._grows:
            armed = (t.selected_guidance == slot)
            if armed:
                pygame.draw.rect(surf, W.C_PANEL_HI,
                                 (self._gcol_x - 2, yy - 1,
                                  (p.rect.right - 16) - self._gcol_x, 17))
            if slot is None:
                name, cnt = "None", ""
            else:
                name, cnt = weapons.ITEMS[slot].name, str(t.inventory[slot])
            surf.blit(f.render(name, True, W.C_TEXT), (self._gcol_x, yy))
            if cnt:
                cw = f.size(cnt)[0]
                surf.blit(f.render(cnt, True, W.C_TEXT),
                          (p.rect.right - 24 - cw, yy))
        # read-only defensive/consumable counts (status-bar fields, s8c)
        ry = max(self._guidance_bottom, self._array_y - 110) + 8
        shields = sum(t.inventory[s] for s in weapons.SHIELD_SLOTS)
        readonly = [
            ("Shields", shields),
            ("Parachutes", t.inventory[weapons.SLOT_PARACHUTE]),
            ("Batteries", t.inventory[weapons.SLOT_BATTERY]),
            ("Triggers", t.inventory[weapons.SLOT_CONTACT_TRIGGER]),
            ("Fuel", t.inventory[weapons.SLOT_FUEL]),
        ]
        for lbl, n in readonly:
            surf.blit(f.render(f"{lbl}: {n}", True, W.C_TEXT),
                      (self._gcol_x, ry))
            ry += 18
        # label the 8-icon weapon array
        if self.weapon_array is not None:
            W._draw_accel_text(surf, "Weapon array (click to select):",
                               self._wcol_x, self._array_y - 18, W.C_TEXT)
        draw_cursor(surf)


# ===========================================================================
# 7. SAVE / RESTORE GAME  (System Menu -> Save Game / Restore Game)
# ===========================================================================
# Catalog 04 s.5d/s.5e (System Menu items) + catalog 18 s3 (the binary save
# framing): Save prompts for a filename and writes the game; Restore prompts for
# a filename, validates the magic + version, and queues the round to resume.
# These two screens are the port's filename-prompt dialogs (FUN_400b_012e
# analog) wrapped around savegame.save / savegame.load + savegame.apply.

# Saves live in a `saves/` dir beside the working directory (the .sav store).
SAVE_DIR = os.path.join(os.getcwd(), "saves")
SAVE_EXT = ".sav"


def _list_saves(directory=None):
    """Existing .sav basenames (without extension), sorted.  A missing dir is
    not an error -- it just means no saves yet (returns [])."""
    directory = directory or SAVE_DIR
    try:
        names = os.listdir(directory)
    except OSError:
        return []
    return sorted(os.path.splitext(n)[0] for n in names
                  if n.lower().endswith(SAVE_EXT))


def _save_path(name, directory=None):
    """Resolve a typed name to a .sav path inside the save dir.  basename() the
    name so a typed path cannot escape the save dir (no traversal)."""
    directory = directory or SAVE_DIR
    base = os.path.basename(name.strip())
    if not base:
        return None
    if not base.lower().endswith(SAVE_EXT):
        base += SAVE_EXT
    return os.path.join(directory, base)


class _FileListScreen(Screen):
    """Shared chrome for Save / Restore: a name TextField, a clickable list of
    existing .sav files, a status line, and the action buttons.  Subclasses set
    the title, the primary button label/action, and implement _commit().

    Conforms to the Screen protocol: handle(event) -> action|None, update(dt),
    draw(surf).  Returns 'pop' once the save/restore is done (or cancelled).
    """
    opaque = True

    PRIMARY_LABEL = "~Ok"
    PRIMARY_ACTION = "primary"

    def __init__(self, state, w, h, title):
        self.state = state
        self.w, self.h = w, h
        self.name = ""
        self.status = ""
        self.saves = _list_saves()
        self.panel = Panel(w // 2 - 200, max(20, h // 2 - 150), 400, 300, title,
                           cancel_action="pop")
        self._build()

    def _build(self):
        p = self.panel
        x = p.rect.x + 18
        y = p.rect.y + 30
        # name field (tag-2 edit; the filename to save under / restore from)
        p.add(Label(x, y, "~File:"))

        def getn():
            return self.name

        def setn(v):
            self.name = v
        self.name_field = p.add(TextField(x + 56, y - 2, "", getn, setn,
                                          maxlen=20, w=300))
        y += 30
        p.add(Label(x, y, "Existing saves:")); y += 4
        # the clickable list viewport top (rows drawn + hit-tested in draw/handle)
        self._list_top = y + 18
        self._row_h = 18
        self._list_rows = 8
        # primary (~Save / ~Restore) + ~Cancel along the bottom
        by = p.rect.bottom - 30
        p.add(Button(x, by, self.PRIMARY_LABEL, self.PRIMARY_ACTION,
                     default=True))
        p.add(Button(p.rect.right - 90, by, "~Cancel", "pop"))

    # -- the .sav list: click a row to fill the name field ------------------
    def _row_rect(self, r):
        return pygame.Rect(self.panel.rect.x + 18, self._list_top + r * self._row_h,
                           self.panel.rect.w - 36, self._row_h)

    def handle(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            for r in range(min(self._list_rows, len(self.saves))):
                if self._row_rect(r).collidepoint(e.pos):
                    self.name = self.saves[r]
                    return None
        act = self.panel.handle(e)
        if act == self.PRIMARY_ACTION:
            return self._commit()
        return act

    def _commit(self):
        raise NotImplementedError

    def update(self, dt):
        pass

    def draw(self, surf):
        surf.fill(W.C_BG)
        self.panel.draw(surf, dim_bg=False)
        f = W.font(14)
        for r in range(min(self._list_rows, len(self.saves))):
            rr = self._row_rect(r)
            if W.plain(self.name) == self.saves[r]:
                pygame.draw.rect(surf, W.C_PANEL_HI, rr)
            surf.blit(f.render(self.saves[r] + SAVE_EXT, True, W.C_TEXT),
                      (rr.x + 2, rr.y))
        if not self.saves:
            surf.blit(f.render("(none)", True, W.C_TEXT),
                      (self.panel.rect.x + 20, self._list_top))
        if self.status:
            # status / error line above the buttons (the version-guard message
            # from savegame.SaveError lands here on a bad restore)
            W._draw_accel_text(surf, self.status, self.panel.rect.x + 18,
                               self.panel.rect.bottom - 52, W.C_ACCEL, f)
        draw_cursor(surf)


class SaveScreen(_FileListScreen):
    """System Menu -> Save Game (catalog 04 s.5d).  Type a filename (or click an
    existing one), ~Save writes the GameState via savegame.save; ~Cancel / Esc /
    click-outside -> 'pop'.  On a successful save the dialog pops; an I/O failure
    is shown on the status line and the dialog stays open (the save did NOT
    happen, so it must not silently report success).

    Overwrite guard (REMAINING_GAPS.md GAP 4, faithful to FUN_400b_04ab.c:31-37):
    saving onto an existing .sav no longer clobbers silently.  _commit tests
    os.path.exists; if the file exists it raises a two-button yes/no confirm
    (mirroring FUN_4891_062b's two-button modal, FUN_4891_062b.c:31-34) carrying
    the verbatim template 'File "%s" exists.  Delete it?' (file 0x58e3f, %s =
    basename).  YES overwrites; NO returns to the name field (does not pop)."""
    PRIMARY_LABEL = "~Save"
    PRIMARY_ACTION = "do_save"

    # Verbatim filesystem strings (binary-read; offsets in REMAINING_GAPS.md).
    # The port's savegame.save (savegame.py:283) does a single open(path,"wb")
    # write -- no temp+rename -- so the I/O failure it can hit is the CREATE/write
    # failure.  The original's rename string (0x58e5d) maps to a code path the
    # port does not take (no rename step); the "doesn't exist" string (0x58eb3) is
    # a Restore-side message (see RestoreScreen).  Reporting the create string for
    # a create failure is DTM-faithful; reporting rename for a non-rename op would
    # be a false signal.
    ERR_CREATE = 'Error trying to create file "%s"!'
    CONFIRM_TMPL = 'File "%s" exists.  Delete it?'

    def __init__(self, state, w, h):
        super().__init__(state, w, h, "Save Game")
        self._confirm = None            # active overwrite-confirm Panel, or None
        self._pending_path = None       # path awaiting YES/NO

    def _do_save(self, path):
        """Perform the actual write.  Returns 'pop' on success; on OSError sets
        the verbatim create-error status and returns None (dialog stays open --
        the save did NOT happen, so it MUST NOT report success; DTM s6.8)."""
        try:
            os.makedirs(SAVE_DIR, exist_ok=True)
            savegame.save(self.state, path)
        except OSError as exc:
            detail = exc.strerror or exc
            self.status = (self.ERR_CREATE % os.path.basename(path)) + f"  ({detail})"
            return None
        return "pop"

    def _commit(self):
        if self.state is None:
            self.status = "No game in progress."
            return None
        path = _save_path(self.name)
        if path is None:
            self.status = "Enter a file name."
            return None
        if os.path.exists(path):
            # Existing file: raise the yes/no confirm instead of clobbering.
            self._pending_path = path
            self._confirm = self._build_confirm(os.path.basename(path))
            return None
        return self._do_save(path)

    def _build_confirm(self, basename):
        """Two-button yes/no modal carrying 'File "%s" exists.  Delete it?'.
        Esc / click-outside behave as NO (cancel_action -> back to name field)."""
        cw, ch = 360, 110
        p = Panel(self.w // 2 - cw // 2, self.h // 2 - ch // 2, cw, ch,
                  "Save Game", cancel_action="cancel_overwrite")
        p.add(Label(p.rect.x + 16, p.rect.y + 34, self.CONFIRM_TMPL % basename))
        by = p.rect.bottom - 30
        p.add(Button(p.rect.x + 40, by, "~Yes", "confirm_overwrite", default=True))
        p.add(Button(p.rect.right - 90, by, "~No", "cancel_overwrite"))
        return p

    def handle(self, e):
        if self._confirm is not None:
            act = self._confirm.handle(e)
            if act == "confirm_overwrite":
                path, self._pending_path, self._confirm = self._pending_path, None, None
                return self._do_save(path)          # 'pop' on success, None on failure
            if act == "cancel_overwrite":
                self._confirm = self._pending_path = None
                return None                          # back to the name field, no pop
            return None
        return super().handle(e)

    def draw(self, surf):
        super().draw(surf)
        if self._confirm is not None:
            self._confirm.draw(surf, dim_bg=True)
            draw_cursor(surf)


class RestoreScreen(_FileListScreen):
    """System Menu -> Restore Game (catalog 04 s.5e).  Pick / type a saved file;
    ~Restore loads + validates it (savegame.load) and, on success, restores it
    into the live GameState (savegame.apply) and pops.  A bad magic / version /
    corrupt file raises savegame.SaveError, whose message (the version-guard
    text, catalog 18 s3.1) is shown on the status line; the dialog stays open."""
    PRIMARY_LABEL = "~Restore"
    PRIMARY_ACTION = "do_restore"

    # Verbatim missing-file string (file 0x58eb3; REMAINING_GAPS.md GAP 4).  This
    # is the Restore-side filesystem message in the original's set.
    ERR_MISSING = 'File "%s" doesn\'t exist!'

    def __init__(self, state, w, h):
        super().__init__(state, w, h, "Restore Game")
        self.restored = None        # the GameState produced on success (driver reads it)

    def _commit(self):
        path = _save_path(self.name)
        if path is None:
            self.status = "Pick a saved game."
            return None
        try:
            data = savegame.load(path)
        except savegame.SaveError as exc:
            # the version-guard / not-a-saved-game message (catalog 18 s3.1)
            self.status = str(exc)
            return None
        except FileNotFoundError:
            # verbatim missing-file message (subclass of OSError; caught first)
            self.status = self.ERR_MISSING % os.path.basename(path)
            return None
        except OSError as exc:
            self.status = f"Cannot read: {exc.strerror or exc}"
            return None
        self.restored = savegame.apply(data, self.state)
        return "pop"
