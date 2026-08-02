"""Entry point + the top-level state machine (FLOW.md section 2), driven as a
STACK of mouse-driven Screens (the 4f19 modal model).

c0 -> main(): load scorch.cfg, init video, then:
  MainMenuScreen (+ option submenus)  ->  per-player TankInitScreen sequence
  ->  GameScreen (round/turn loop, mouse aim, HUD)  with overlays pushed on top:
      ControlPanelScreen, SystemMenuScreen, ShopScreen/SellScreen, RankingsScreen.
Full screen: SCALED display + F11 / Alt+Enter toggle.
"""
import os
import sys

import pygame

from .config import Config
from .game import (GameState, AIM, ROUND_END, SHOP, GAME_OVER, SIM_LIVE)
from .render import Renderer
from .screen import Screen
from .screens import (MainMenuScreen, OptionsScreen, TankInitScreen,
                      ShopScreen, SellScreen, ConfigureTeamsScreen,
                      InventoryScreen, SaveScreen, RestoreScreen,
                      RegistrationScreen, CalibrateScreen)
from . import ingame
from . import ui
from . import talk
from . import sprites
from . import constants as C
from . import diag
from . import palette as _pal
from .sound import sfx


# --------------------------------------------------------- dialog zoom-wipe
# Missing animation #3 (RECOVERED_ANIMATIONS.md:55-57,528-548,566): v1.5 plays a
# zoom-wipe + speaker sweep when a popup dialog opens/closes; the port pops
# instantly.  This is an App-level overlay -- it never touches the Screen
# subclasses (screens.py / ingame.py are read-only here).
#
# GEOMETRY (FACT, from the recovered wipes):
#   * FUN_2917_0319.c:17-18 computes the dialog-rect CENTER
#       (iVar1,iVar2) = ((w+1)/2 + x0, (h+1)/2 + y0)
#     and FUN_2917_0319.c:19-39 sweeps concentric rect edges from
#     local_c = max(half_w, half_h)+2 inward to 0 over 3 passes (step -3) ->
#     a center-origin box wipe.  Reversed, that is a box that grows from the
#     center point out to the full rect: the OPEN zoom.  CLOSE is the forward
#     (full -> center) direction.  Origin = the dialog-rect center. **FACT.**
#   * FUN_2917_041d.c:12 runs the companion line-interlace wipe over exactly
#     0x14 == 20 outer steps; we reuse that recovered count as the frame budget.
#     The scale schedule is LINEAR (the RE inner loops advance by a constant:
#     +0x14 per outer step in _041d, -3 per inner step in _0319). **FACT.**
#
# WALL-CLOCK (RECONSTRUCTED, BLOCKED in RE -- same MIPS-adaptive busy-wait that
# forces the port to a fixed dt, RECOVERED_ANIMATIONS.md:21-23,606-607 / C.DT):
#   the per-step pace is FUN_1000_9af6(10) for _041d and (1) for _0319, both PIT
#   tick budgets, not ms.  20 frames * _FRAME_DT below ~= 0.32 s -- a watchable
#   value chosen the way C.DT is, FLAGGED RECONSTRUCTED.  Skippable so it never
#   blocks input.
TRANSITION_FRAMES = 20                 # FACT: 0x14 outer steps, FUN_2917_041d.c:12
_FRAME_DT = 1.0 / 60.0                 # RECONSTRUCTED per-step wall-clock (see above)


def _wants_zoom_wipe(screen):
    """True iff `screen` is a popup DIALOG that should get the zoom-wipe.

    Scoping matches the original (RECOVERED_ANIMATIONS.md:534,566: the wipe is
    invoked with the DIALOG rect on the popup class).  screen.py:20-22 defines a
    modal dialog as the NON-opaque screen (it dims behind itself); a boxed popup
    also exposes its dialog rect as `.panel.rect`.  So: non-opaque AND has a
    panel rect.  This captures OptionsScreen / CalibrateScreen /
    ConfigureTeamsScreen / SellScreen / RetreatScreen / ReassignPlayersScreen and
    EXCLUDES the full-bleed roots (MainMenu/Registration/TankInit/Shop/Inventory,
    all opaque=True), the in-play GameScreen (opaque, no panel), and the
    full-screen scoreboards (Rankings/GameOver, no `.panel`)."""
    if getattr(screen, "opaque", True):
        return False
    panel = getattr(screen, "panel", None)
    rect = getattr(panel, "rect", None)
    return rect is not None


class _ZoomWipe:
    """One in-flight dialog open/close animation: a frozen BACKGROUND (the stack
    under the dialog) with the dialog CARD (just the dialog rect, cropped out of
    the fully-drawn dialog frame) scaled about the dialog-rect center.  OPEN grows
    the card from a point to full size; CLOSE shrinks it.

    Cropping to the rect (FUN_2917_0319 wipes the dialog RECT, not the screen)
    means only the box zooms while the real background shows through everywhere
    else -- the full-screen dim the popup's draw() bakes in does NOT scale."""

    def __init__(self, background, foreground, rect, opening):
        self.bg = background          # Surface: everything behind the dialog
        self.rect = pygame.Rect(rect) # the dialog rect (the zoom origin/extent)
        # the dialog CARD = just the rect region of the drawn dialog frame.
        self.card = foreground.subsurface(self.rect.clip(
            foreground.get_rect())).copy()
        self.opening = opening
        self.frame = 0                # 0 .. TRANSITION_FRAMES
        self._accum = 0.0
        # Dialog open/close palette flash: the binary ramps DAC band 0xAA,0x1e
        # via (*ef04)(0xaa,0x1e) per wipe frame (FUN_2d4f_0258 cluster; RECOVERED_
        # INTERRUPT_ANIMATIONS.md row L).  The port's wipe composites pre-rendered
        # SURFACES (not palette-indexed pixels), so we keep the faithful band ramp
        # on a LiveLUT (rolled per frame below) AND surface its level as a brief
        # brightness flash on the wipe frame -- the visible stand-in, since the
        # frozen surfaces cannot be recolored by a DAC band.  FACT: band 0xAA,0x1e,
        # ramp over the transition.  RECONSTRUCTED: the brightness mapping.
        self._lut = _pal.LiveLUT()
        self._dlg_lo, self._dlg_hi = _pal.DIALOG_BAND_LO, _pal.DIALOG_BAND_HI
        self._lut_base = self._lut.copy_table()

    @property
    def done(self):
        return self.frame >= TRANSITION_FRAMES

    def skip(self):
        """Complete instantly (any key/click): jump to the last frame."""
        self.frame = TRANSITION_FRAMES

    def advance(self, dt):
        # consume real time in _FRAME_DT steps so the animation runs at the
        # recovered 20-frame length regardless of the host frame rate.
        self._accum += dt
        while self._accum >= _FRAME_DT and not self.done:
            self._accum -= _FRAME_DT
            self.frame += 1
            # step the dialog flash band one entry per wipe frame (the (*ef04)
            # (0xaa,0x1e) step, FUN_2d4f_0258 cluster).  Restore on completion.
            self._lut.rotate_band(self._dlg_lo, self._dlg_hi, 1)
        if self.done:
            self._lut.set_band(self._dlg_lo, self._dlg_hi,
                               self._lut_base[self._dlg_lo:self._dlg_hi + 1])

    def _flash_level(self):
        """Brightness-flash level (0..1) tracking the band ramp: a brief pulse
        that peaks mid-transition and falls to 0 at the ends, so the dialog open/
        close reads as a flash, not a steady tint.  RECONSTRUCTED mapping of the
        DAC band ramp's energy onto the pre-rendered wipe frame."""
        t = self.frame / float(TRANSITION_FRAMES)      # 0..1
        t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
        # triangular pulse, peak at the midpoint, zero at both ends.
        return 1.0 - abs(2.0 * t - 1.0)

    def _scale(self):
        """Linear scale in (0,1].  OPEN: small->1.  CLOSE: 1->small."""
        t = self.frame / float(TRANSITION_FRAMES)      # 0..1
        t = 0.0 if t < 0.0 else 1.0 if t > 1.0 else t
        s = t if self.opening else (1.0 - t)
        # never zero (a 0x0 smoothscale is undefined); start at one device pixel.
        return max(1.0 / max(1, self.rect.w), s)

    # Dialog-flash peak additive lift (RECONSTRUCTED), capped well below
    # saturation so the open/close pulse reads without blowing out the card.
    _FLASH_PEAK = 60

    def draw(self, dst):
        dst.blit(self.bg, (0, 0))
        if self.done and self.opening:
            dst.blit(self.card, self.rect.topleft)      # settled: exact dialog
            return
        s = self._scale()
        rw, rh = self.rect.w, self.rect.h
        sw, sh = max(1, int(rw * s)), max(1, int(rh * s))
        small = _pygame_smoothscale(self.card, (sw, sh))
        # keep the card centered on the dialog-rect center as it scales
        # (FUN_2917_0319.c:17-18 sweeps symmetrically about that center).
        dst.blit(small, (self.rect.centerx - sw // 2,
                         self.rect.centery - sh // 2))
        # palette flash (band 0xAA,0x1e ramp): a brief scene-wide brightness pulse
        # peaking mid-transition.  Under BLEND_RGB_ADD set_alpha is ignored, so the
        # level is baked into the fill color (cf. render._draw_flash).
        lvl = self._flash_level()
        if lvl > 0.0:
            amt = int(self._FLASH_PEAK * lvl)
            ov = pygame.Surface(dst.get_size())
            ov.fill((amt, amt, amt))
            dst.blit(ov, (0, 0), special_flags=pygame.BLEND_RGB_ADD)


def _pygame_smoothscale(surf, size):
    try:
        return pygame.transform.smoothscale(surf, size)
    except Exception:
        return pygame.transform.scale(surf, size)

def _game_dir():
    """The original game directory (1.5/, where SCORCH.EXE + the .MTN/.CFG data
    live), resolved relative to this package."""
    here = os.path.dirname(os.path.abspath(__file__))
    return os.path.join(os.path.dirname(os.path.dirname(here)), "1.5")


def _cfg_load_path():
    """Where to READ scorch.cfg.  The original keeps it in its GAME directory
    (1.5/, next to SCORCH.EXE), so honor a config there first, then the cwd, else
    fall through to the built-in defaults.  v1.5 ships NO scorch.cfg (FIX.BAT does
    `del scorch.cfg` to reset; README L76-77), so absent one this lands on the
    faithful default settings (which mirror the binary's no-cfg parser)."""
    for cand in (os.path.join(_game_dir(), "scorch.cfg"),
                 os.path.join(_game_dir(), "SCORCH.CFG"),
                 os.path.join(os.getcwd(), "scorch.cfg")):
        if os.path.exists(cand):
            return cand
    return os.path.join(os.getcwd(), "scorch.cfg")


# Save target: the port's own working dir, so Save Changes never writes into the
# original 1.5/ data directory.
CFG_PATH = os.path.join(os.getcwd(), "scorch.cfg")
SUBMENUS = ("sound", "hardware", "economics", "landscape",
            "physics", "play_options", "weapons")


# ---------------------------------------------------------------- game screen
class GameScreen(Screen):
    """The live battlefield: renders the world + HUD, routes in-game input,
    advances the GameState, and signals phase transitions to the App."""
    opaque = True

    def __init__(self, app, gs):
        self.app = app
        self.gs = gs

    def _is_human_turn(self):
        gs = self.gs
        return (gs.phase == AIM and gs.current_shooter is not None
                and gs.current_shooter.ai_class == C.AI_HUMAN)

    def handle(self, event):
        gs = self.gs
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_F1, pygame.K_ESCAPE):
            return "push:system"
        # SIMULTANEOUS: the local human acts in real time via the 6 captured SIM
        # keys -- fire + cycle-weapon are edge-triggered here (aim/power are held,
        # in update()).  The Sequential AIM-phase path below does not apply (the
        # phase is SIM_LIVE, not AIM), so route the keypress to the SIM handler.
        if gs.phase == SIM_LIVE:
            if event.type == pygame.KEYDOWN:
                gs._sim_human_keydown(event.key)
            return None
        if self._is_human_turn():
            act = ingame.handle_game_event(gs, event)
            if act == "open_control_panel":
                return "push:control"
            if act == "open_inventory":          # 'i' key or right-click name
                return "open_inventory"
            if act == "retreat":                 # 'r' key -> two-step retreat confirm
                return "retreat"
        return None

    def update(self, dt):
        gs = self.gs
        if gs.phase == SIM_LIVE:
            gs._sim_human_input(pygame.key.get_pressed(), dt)   # held SIM aim/power
        elif self._is_human_turn():
            keys = pygame.key.get_pressed()
            ingame.update_game_input(gs, dt, keys)
        gs.update(dt)
        if gs.phase == ROUND_END:
            return "round_end"
        if gs.phase == GAME_OVER:
            return "game_over"
        return None

    def draw(self, surf):
        self.app.renderer.render(surf, self.gs)


# ----------------------------------------------------------- rankings panel
# STATIC by ground truth.  The real v1.5 interim-rankings and final-scoring
# screens do NOT animate the player colors (user played the game; memory
# [[scorch-real-screenshots]]: "#N Name Wins $Cash" rows + static red bars
# flanking the TITLE only).  An earlier port fabricated a per-row cycling
# rainbow: _make_rankings_lut() built a sin()-based ramp into band 0xB4..0xDB
# (admitted BLOCKED) and update() rotate_band'd it every frame, which read on
# screen as "animation on the player colors".  That was a guess with the wrong
# scope and wrong colors; it is removed.
#
# What the decompile actually says about band 0xB4..0xDB: FUN_3cc4_1666.c:9 and
# FUN_3014_0860.c:9-13 do step that band off the modal idle hook, but the
# band's accent RGB (FUN_3014_0029 ramp builder) is BLOCKED and the band is NOT
# the team band (0x6e..0x77, palette.py:41) that carries the player colors.  No
# byte-recovered ramp exists to drive a faithful cycle here, and the user
# reports the panel is static, so the panel renders static.  The only retained
# 0xB4-band element is the pair of STATIC red bars flanking the title, drawn in
# ui.draw_rankings (not per-row, not player-colored).


class RankingsScreen(Screen):
    opaque = False

    def __init__(self, app, title):
        self.app = app
        self.title = title

    def handle(self, event):
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_RETURN, pygame.K_SPACE):
            return "rankings_done"
        if event.type == pygame.MOUSEBUTTONDOWN:
            return "rankings_done"
        return None

    def update(self, dt):
        return None        # static panel: nothing animates (see preamble)

    def draw(self, surf):
        gs = self.app.gs
        # interim rankings shows "N rounds remain." (the game-end GameOverScreen
        # omits it); same formula as the shop top bar (screens.py:1579).
        remain = (gs.cfg.MAXROUNDS - gs.round_index) if gs else None
        ui.draw_rankings(surf, self.app.renderer, gs, self.title, rounds_left=remain)


class GameOverScreen(Screen):
    opaque = False

    def __init__(self, app):
        self.app = app
        # End-of-game war quote (FUN_33a1_054a -> FUN_269a_0001, talk.WAR_QUOTES):
        # pick ONCE at construction so it is stable while shown (the binary picks
        # once per game-end), after the round/scoring RNG has already run.
        gs = app.gs
        self.quote = talk.war_quote(gs.rng) if gs is not None else None

    def handle(self, event):
        if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            return "to_menu"
        return None

    def update(self, dt):
        return None        # static panel: nothing animates (see preamble)

    def draw(self, surf):
        # Game-end screen title "Final Scoring" [V 1308]; when no tank survives to
        # win, the banner is "No Winner" [V 1354] (STRING_AUDIT_MENUS P0 #1 / s9;
        # was the non-verbatim "{winner} WINS!").  The winner, when there is one,
        # appears as rank 1 in the rows below.
        gs = self.app.gs
        title = "Final Scoring" if (gs and gs.winner) else "No Winner"
        ui.draw_rankings(surf, self.app.renderer, gs, title, quote=self.quote)


# ----------------------------------------------------------------------- App
class App:
    def __init__(self, fullscreen=False, mayhem=False):
        # diagnostics first: logging + the faulthandler hang watchdog must be
        # live before anything that could hang/crash (DIAGNOSTICS.md / diag.py).
        diag.setup_logging()
        diag.install_faulthandler()
        self.watchdog = diag.FrameWatchdog()       # soft slow-frame detector
        self.sampler = diag.FrameSampler()         # env-gated FPS log (off by default)
        pygame.init()
        pygame.display.set_caption("Scorched Earth - Python port")
        self.cfg = Config.load(_cfg_load_path())
        # Sync the joystick pointer mode from the saved config (the Hardware
        # menu selector keeps it live afterwards; joystick.set_pointer_mode).
        from . import joystick
        joystick.set_pointer_mode(self.cfg.POINTER)
        # `mayhem` give-all-weapons cheat (RECOVERED, port/CHEATS.md): a runtime
        # attribute, NOT a saved field, so it never leaks into scorch.cfg (save()
        # writes only declared dataclass fields).  GameState.new_game reads it.
        self.cfg.mayhem = mayhem
        self.w, self.h = self.cfg.resolution
        flags = pygame.SCALED | (pygame.FULLSCREEN if fullscreen else 0)
        self.screen = pygame.display.set_mode((self.w, self.h), flags)
        diag.log.info("app start: resolution=%dx%d fullscreen=%s",
                      self.w, self.h, fullscreen)
        try:
            pygame.display.set_icon(sprites.get_window_icon())   # real SCORCH.ICO
        except Exception:
            pass
        self.fullscreen = fullscreen
        self.clock = pygame.time.Clock()
        self.renderer = Renderer(self.cfg, self.w, self.h)
        self.gs = None
        self.stack = [MainMenuScreen(self.cfg, self.w, self.h)]
        # player-setup + shop sequencing
        self._setup = []
        self._setup_i = 0
        self._shop_humans = []
        self._shop_i = 0
        self.running = True
        # in-flight dialog zoom-wipe (None when no dialog is animating).  Set the
        # mixer gate from cfg.SOUND so the open/close sweep honors it like every
        # other sfx (sound.py header: `enabled` == DAT_5f38_ef46 analog).
        self._wipe = None
        try:
            sfx.enabled = self.cfg.is_on("SOUND")
        except Exception:
            pass

    # ---- stack helpers ----
    @property
    def top(self):
        return self.stack[-1]

    def _compose(self, stack):
        """Render `stack` (lowest opaque screen upward, exactly like _draw) onto a
        fresh Surface and return it -- used to freeze the background/foreground
        for a zoom-wipe without disturbing self.screen."""
        out = pygame.Surface((self.w, self.h))
        start = 0
        for i in range(len(stack) - 1, -1, -1):
            if getattr(stack[i], "opaque", True):
                start = i
                break
        for s in stack[start:]:
            s.draw(out)
        return out

    def push(self, screen):
        # Capture the frozen background BEFORE the dialog goes on the stack, then
        # start an OPEN zoom-wipe if this screen is a popup dialog.
        wipe = _wants_zoom_wipe(screen)
        bg = self._compose(self.stack) if wipe else None
        self.stack.append(screen)
        if wipe:
            self._begin_wipe(screen, bg, opening=True)

    def pop(self):
        if len(self.stack) > 1:
            leaving = self.stack[-1]
            if _wants_zoom_wipe(leaving):
                # foreground = the leaving dialog drawn over the stack beneath it;
                # background = that same under-stack with the dialog removed.
                fg = self._compose(self.stack)
                self.stack.pop()
                bg = self._compose(self.stack)
                self._begin_wipe(leaving, bg, opening=False, foreground=fg)
            else:
                self.stack.pop()

    def _begin_wipe(self, screen, background, opening, foreground=None):
        """Arm a _ZoomWipe for `screen`.  Degrades to no-op (no transition) if the
        frozen surfaces cannot be built, so a dialog never fails to appear."""
        try:
            if foreground is None:
                foreground = self._compose(self.stack)
            rect = screen.panel.rect
            self._wipe = _ZoomWipe(background, foreground, rect, opening)
        except Exception:
            self._wipe = None            # graceful: just show the dialog instantly
            return
        # speaker sweep: rising on open, falling on close (read cfg.SOUND at the
        # site like the other effects).
        try:
            sfx.play("dialog_open" if opening else "dialog_close",
                     enabled=self.cfg.is_on("SOUND"))
        except Exception:
            pass

    def _make_submenu(self, name):
        return OptionsScreen(self.cfg, self.w, self.h, name)

    def _rankings_title(self):
        """The interim per-round rankings title: "Team Rankings" [V 1618] when
        teams are on, else "Player Rankings" [V 1616] (STRING_AUDIT_MENUS P0 #1 /
        s9; was the non-verbatim "ROUND OVER")."""
        if self.gs and self.gs.cfg.team_mode != C.TEAM_NONE:
            return "Team Rankings"
        return "Player Rankings"

    # ---- player setup sequence ----
    def _start_setup(self):
        self._setup = []
        self._setup_i = 0
        self.push(TankInitScreen(self.cfg, self.w, self.h, 0))

    def _tank_done(self):
        self._setup.append(self.top.result)
        self.pop()
        self._setup_i += 1
        if self._setup_i < self.cfg.MAXPLAYERS:
            self.push(TankInitScreen(self.cfg, self.w, self.h, self._setup_i))
        else:
            self._build_game()

    def _build_game(self):
        import random
        from .rng import rng as grng
        seed = pygame.time.get_ticks()
        random.seed(seed)
        grng.seed(seed)
        self.gs = GameState(self.cfg, self.w, self.h)
        for (name, ai_class, team, tank_icon) in self._setup:
            self.gs.add_player(name, ai_class, team, tank_icon)
        self.gs.new_game()
        diag.log.info("new game: players=%d rounds=%s seed=%d sky=%s phase=%s",
                      len(self.gs.tanks), self.cfg.MAXROUNDS, seed,
                      getattr(self.gs, "live_sky", "?"), self.gs.phase)
        self.stack = [GameScreen(self, self.gs)]
        # FUN_3014_00d2.c:70 - if teams on, Configure Teams before the shop
        if self.cfg.team_mode != C.TEAM_NONE:
            self.push(ConfigureTeamsScreen(self.gs, self.w, self.h))
        elif self.gs.phase == SHOP:               # pre-round shop (cash > 0)
            self._enter_shop()

    # ---- shop sequence ----
    def _enter_shop(self):
        self._shop_humans = [t for t in self.gs.tanks if t.ai_class == C.AI_HUMAN]
        self._shop_i = 0
        self._advance_shop()

    def _advance_shop(self):
        if self._shop_i < len(self._shop_humans):
            tank = self._shop_humans[self._shop_i]
            self._shop_i += 1
            self.push(ShopScreen(self.gs, tank, self.w, self.h))
        else:
            self.gs.run_ai_buys()
            self.gs.begin_next_round()             # start_round (arms bought shields)
            diag.log.info("round start: round=%s/%s sky=%s phase=%s",
                          getattr(self.gs, "round_index", "?"), self.cfg.MAXROUNDS,
                          getattr(self.gs, "live_sky", "?"), self.gs.phase)

    # ---- fullscreen ----
    def _toggle_fullscreen(self):
        self.fullscreen = not self.fullscreen
        pygame.display.toggle_fullscreen()

    # ---- action dispatch (from the top screen's handle/update) ----
    def _act(self, action):
        if not action:
            return
        if action == "start_game":
            self._start_setup()
        elif action == "save_changes":
            self.cfg.save(CFG_PATH)
        elif action == "register":
            # Main Menu ~Register: the shareware registration / about panel
            # (STRING_AUDIT_SYSTEM #1).  Static; ~OK/Esc -> 'pop'.
            self.push(RegistrationScreen(self.cfg, self.w, self.h))
        elif action == "calibrate":
            # Hardware submenu ~Calibrate Joystick -> calibration dialog (any key
            # / ~Cancel / Esc -> 'pop').
            self.push(CalibrateScreen(self.cfg, self.w, self.h))
        elif action == "tank_done":
            self._tank_done()
        elif action.startswith("push:"):
            name = action.split(":", 1)[1]
            if name in SUBMENUS:
                self.push(self._make_submenu(name))
            elif name == "control" and self.gs:
                self.push(ingame.ControlPanelScreen(self.gs, self.gs.current_shooter))
            elif name == "system":
                self.push(ingame.SystemMenuScreen(self.gs))
            elif name == "sell" and self.gs:
                slot = getattr(self.top, "sell_slot", None)
                if slot is not None:
                    self.push(SellScreen(self.gs, self.top.tank, slot, self.w, self.h))
        elif action == "open_inventory" and self.gs:
            self.push(InventoryScreen(self.gs, self.gs.current_shooter, self.w, self.h))
        elif action == "shop_inventory" and self.gs:
            # Shop ~Inventory: open the loadout panel for the SHOP's tank (the
            # human currently shopping), pushed over the ShopScreen.  Popping the
            # inventory returns to the shop (the 'pop' branch sees the inventory,
            # not a ShopScreen, so it does not advance the shop sequence).
            if isinstance(self.top, ShopScreen):
                self.push(InventoryScreen(self.gs, self.top.tank, self.w, self.h))
        elif action == "retreat" and self.gs:
            # 'r' = retreat: the two-step confirm (RetreatScreen) calls gs.retreat()
            # on the final Yes; 'retreat_done' then pops back to the round, now at
            # SETTLE/ROUND_END.  Esc at either prompt -> 'back' -> pop back to AIM.
            self.push(ingame.RetreatScreen(self.gs))
        elif action == "retreat_done":
            self.pop()                              # retreat() already advanced the phase
        elif action == "save_game" and self.gs:
            if isinstance(self.top, ingame.SystemMenuScreen):
                self.pop()                          # drop the menu before the dialog
            self.push(SaveScreen(self.gs, self.w, self.h))
        elif action == "restore_game":
            if isinstance(self.top, ingame.SystemMenuScreen):
                self.pop()
            self.push(RestoreScreen(self.gs, self.w, self.h))
        elif action == "pop":
            was_shop = isinstance(self.top, ShopScreen)
            was_teams = isinstance(self.top, ConfigureTeamsScreen)
            restored = self.top.restored if isinstance(self.top, RestoreScreen) \
                else None
            self.pop()
            if was_shop:
                self._advance_shop()
            elif was_teams and self.gs and self.gs.phase == SHOP:
                self._enter_shop()         # teams assigned -> pre-round shop
            elif restored is not None:
                # Restore Game succeeded: adopt the rebuilt GameState and resume
                # the round on a fresh GameScreen (drop any overlay stack).
                self.gs = restored
                self.renderer = Renderer(self.gs.cfg, self.gs.w, self.gs.h)
                self.stack = [GameScreen(self, self.gs)]
        elif action == "fire":                     # control panel ~Launch
            self.pop()
            if self.gs and self.gs.phase == AIM:
                self.gs.fire()
        elif action == "back":
            self.pop()
        elif action == "round_end":
            diag.log.info("round end: round=%s/%s",
                          getattr(self.gs, "round_index", "?"),
                          getattr(self.cfg, "MAXROUNDS", "?"))
            self.push(RankingsScreen(self, self._rankings_title()))
        elif action == "rankings_done":
            self.pop()
            self.gs.proceed_after_round()
            if self.gs.phase == GAME_OVER:
                self.push(GameOverScreen(self))
            elif self.gs.phase == SHOP:
                self._enter_shop()
        elif action == "game_over":
            w = self.gs.winner.name if self.gs and self.gs.winner else "?"
            diag.log.info("game over: winner=%s", w)
            self.push(GameOverScreen(self))
        elif action in ("to_menu", "quit_game"):
            self.gs = None
            self.stack = [MainMenuScreen(self.cfg, self.w, self.h)]
        elif action == "new_game":
            self.stack = [MainMenuScreen(self.cfg, self.w, self.h)]
            self.gs = None
        elif action == "reassign_teams" and self.gs:
            if isinstance(self.top, ingame.SystemMenuScreen):
                self.pop()                          # drop the System Menu overlay
            self.push(ConfigureTeamsScreen(self.gs, self.w, self.h))
        # ---- remaining System Menu items (were no-ops; now wired) -------------
        # The System Menu is an overlay pushed over GameScreen; pop it first, then
        # run the item.  Behaviours are RE'd from SCORCH.DOC:L1449-1545 (see
        # port/RECOVERED_SYSTEM_MENU.md); the effects live in scorch/ingame.py.
        elif action == "clear_screen" and self.gs:
            if isinstance(self.top, ingame.SystemMenuScreen):
                self.pop()                          # leave the menu, back to round
            ingame.clear_screen_effect(self.gs)     # drop lingering HUD overlays
        elif action == "mass_kill" and self.gs:
            if isinstance(self.top, ingame.SystemMenuScreen):
                self.pop()
            ingame.do_mass_kill(self.gs)            # state.mass_kill(): even split,
            #                                         no survival credit, ends round.
            # mass_kill ends the round -> phase ROUND_END; show the rankings like a
            # normal round end (mirrors the FIRING/SETTLE -> _end_round path).
            if self.gs.phase == ROUND_END:
                self.push(RankingsScreen(self, self._rankings_title()))
        elif action == "reassign_players" and self.gs:
            if isinstance(self.top, ingame.SystemMenuScreen):
                self.pop()
            self.push(ingame.ReassignPlayersScreen(self.gs, self.w, self.h))

    # ---- main loop ----
    def run(self):
        # Boundary layer (DTM 6.3b): the per-frame work is wrapped so a crash is
        # logged WITH the game-state snapshot and then RE-RAISED -- this is not
        # suppression.  Each frame resets the faulthandler hang timer (heartbeat)
        # and is timed by the soft watchdog; both are O(1) when nothing is wrong.
        try:
            while self.running:
                dt = min(self.clock.tick(60) / 1000.0, 1 / 30.0)
                diag.heartbeat()                   # reset the hang countdown
                self.sampler.tick(dt)              # env-gated FPS sampler
                self.watchdog.begin_frame()
                try:
                    for e in pygame.event.get():
                        if e.type == pygame.QUIT:
                            self.running = False
                        elif e.type == pygame.KEYDOWN and (
                                e.key == pygame.K_F11 or
                                (e.key == pygame.K_RETURN and (e.mod & pygame.KMOD_ALT))):
                            self._toggle_fullscreen()
                        elif self._wipe is not None:
                            # A dialog is animating: any key/click COMPLETES it
                            # instantly (never blocks input); the event is then
                            # consumed by the transition, not the screen beneath.
                            if e.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
                                self._wipe.skip()
                        else:
                            self._act(self.top.handle(e))
                    if self._wipe is not None:
                        self._wipe.advance(dt)
                        if self._wipe.done:
                            self._wipe = None     # settle onto the live screen
                    else:
                        self._act(self.top.update(dt))
                    self._draw()
                    pygame.display.flip()
                finally:
                    self.watchdog.end_frame(type(self.top).__name__)
        except Exception as e:                     # boundary: log + RE-RAISE
            diag.log_exception(e, self.gs)
            raise
        finally:
            diag.cancel_hang_watchdog()            # clean shutdown / on the way out
            self.watchdog.stop()
        pygame.quit()

    def _draw(self):
        # A dialog zoom-wipe owns the frame while it runs (it composites its own
        # frozen background + scaled foreground); otherwise draw the live stack.
        if self._wipe is not None:
            self._wipe.draw(self.screen)
            return
        # draw from the lowest opaque screen up to the top (overlays dim behind)
        start = 0
        for i in range(len(self.stack) - 1, -1, -1):
            if getattr(self.stack[i], "opaque", True):
                start = i
                break
        for s in self.stack[start:]:
            s.draw(self.screen)


def main():
    fs = "--fullscreen" in sys.argv or "-f" in sys.argv
    # `mayhem` cheat token, case-insensitive like the original's stricmp
    # (FUN_33a1_001d.c:59-61, argv compared to "mayhem" at 5f38:0x5202).
    mayhem = any(a.lower() == "mayhem" for a in sys.argv[1:])
    App(fullscreen=fs, mayhem=mayhem).run()


if __name__ == "__main__":
    main()
