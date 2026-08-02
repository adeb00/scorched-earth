"""In-game (in-round) mouse/keyboard input, faithful to the original v1.5 model
reconstructed in port/INTERACTION.md (pickers FUN_1a69_0002 + FUN_54e7_0533 and
the manual SCORCH.DOC), and the two direct-from-round modal dialogs (Tank Control
Panel, System Menu).

BUTTON CONVENTION (INTERACTION.md "The button-bit convention"; FUN_54e7_0533 ->
INT 33h fn 03h: bit0=LEFT, bit1=RIGHT).  The whole UI follows:
  LEFT click  = decrease / previous          (pygame event.button == 1)
  RIGHT click = increase / next              (pygame event.button == 3)
  BOTH buttons down at once = FIRE           (mask == 3; via mouse.get_pressed())

Top control bar (INTERACTION.md TABLE A):
  Power word : LEFT = power-1, RIGHT = power+1, PRESS-AND-HOLD auto-repeats
               (reuses ui.HumanController.update_continuous's ramp via a key
               proxy, so the hold ramps exactly like the UP/DOWN arrow keys).
  Angle word : LEFT = angle CCW (arrow LEFT), RIGHT = angle CW (arrow RIGHT),
               same hold-repeat.
  Player name: LEFT = open Tank Control Panel ('open_control_panel'),
               RIGHT = open Inventory ('open_inventory').
  Weapon readout (top-right): RIGHT = next weapon, LEFT = previous.

Playfield (INTERACTION.md TABLE B):
  LEFT-click a tank body = show that tank's INFO BOX (state.info_box), NOT the
    control panel.
  BOTH buttons = FIRE (state.fire()).

Choose Target sub-mode (INTERACTION.md TABLE E; the one fully-decompiled in-round
mouse path, FUN_1a69_0002.c:49-89).  Active only when a guided weapon is armed
(guidance slots 33-37 -> Tank.selected_guidance) and play mode is not
Simultaneous:
  RIGHT-click  = snap to nearest tank within 100 px (FUN_1a69_0002.c:49 ELSE,
                 i.e. (button&1)==0); FUN_2fa0_0091(x,y,100).
  LEFT-click   = aim at the raw click point (FUN_1a69_0002.c:69-76).
  digit 1..9/0 = pick that tank by number (FUN_1a69_0002.c:81-89).

REMOVED vs the prior port: the left-drag-to-aim helper and the mouse-wheel weapon
cycle (neither exists in the original; INTERACTION.md "WHAT THE PORT IS LIKELY
MISSING" items 1 and 4).  Aim is keyboard arrows (the SLOW ramp in ui.py, kept)
PLUS clicking the Power/Angle words.

The two Screen classes conform to the project Screen protocol assumed by the main
loop: handle(event)->action|None, update(dt), draw(surf).

Public surface (what the main loop calls):
  handle_game_event(state, e)  -> action string | None
  update_game_input(state, dt, keys)
  ControlPanelScreen(state, tank)
  SystemMenuScreen()

Action strings returned by handle_game_event:
  "open_control_panel" - LEFT-click on the player's name (or 't').
  "open_inventory"     - RIGHT-click on the player's name (or 'i').
  "target_set"         - a Choose Target pick was stored.
  "target_cancel"      - target mode left without a pick.
  None                 - nothing actionable for the caller (the input was
                         applied in place: power/angle/weapon change, info box,
                         or fire).
Action strings returned by ControlPanelScreen.handle:
  "fire"  - ~Launch pressed (the caller should run state.fire())
  "back"  - Engage / ~Quit / Esc (leave the panel without firing)
Action strings returned by SystemMenuScreen.handle:
  "clear_screen", "mass_kill", "quit_game", "reassign_players",
  "reassign_teams", "save_game", "restore_game", "new_game", "back"
"""
import math

import pygame

from . import constants as C
from . import movement
from . import weapons
from . import widgets
from .ui import HumanController


# --------------------------------------------------------------------------
# In-round HUD hit-boxes (faithful to FUN_38b5_096e + section 8a/5b)
# --------------------------------------------------------------------------
# render.py records the rects it actually draws into state._hud_hitboxes each
# frame (keys: name, weapon, status_batt/para/shld/guid/trig/fuel).  The mouse
# layer tests against those live rects so clicks line up at any resolution.
# When no frame has been drawn yet (headless / pre-first-render), the rects are
# computed from the SAME formulas render.py uses, with a font built to match the
# renderer's (SysFont consolas/couriernew/monospace size 14, NOT the widgets
# default 15) so the fallback geometry is identical.
_HUD_FONT = None
_BAR_H = 22                          # mirrors render.Renderer.BAR_H


def _hud_font():
    global _HUD_FONT
    if _HUD_FONT is None:
        _HUD_FONT = pygame.font.SysFont("consolas,couriernew,monospace", 14)
    return _HUD_FONT


def _weapon_label(t):
    """The readout text render.py draws.  FUN_38b5_1298.c:26-35 picks the format
    by slot: slot 0 (Baby Missile) is the NAME ALONE ("%s", DS 0x57d8); every
    other slot is "<count>: <name>" ("%d: %s", DS 0x57db).  Kept in sync with
    render._draw_weapon_readout."""
    slot = t.selected_weapon
    item = weapons.ITEMS[slot]
    if slot == weapons.SLOT_BABY_MISSILE:
        return item.name
    return f"{t.inventory[slot]}: {item.name}"


def hud_hitboxes(state):
    """Return {control: pygame.Rect} for the clickable in-round HUD controls.

    Prefers the rects render.py recorded this frame (state._hud_hitboxes); falls
    back to computing them from render.py's layout formulas when nothing has been
    drawn yet.  Status-bar cells are present only when cfg STATUS_BAR is ON (the
    renderer only draws them then)."""
    rec = getattr(state, "_hud_hitboxes", None)
    if rec:
        return rec
    t = state.current_shooter
    boxes = {}
    if t is None:
        return boxes
    f = _hud_font()
    w = state.w
    # Power word (left cluster) - render.py: f"Power: {int(t.power)}" at x=6,y=4
    elev = t.angle if t.angle <= 90 else 180 - t.angle
    side = "R" if t.angle <= 90 else "L"
    pw_txt = f"Power: {int(t.power)}"
    boxes["power"] = pygame.Rect(6, 4, f.size(pw_txt)[0], f.get_height())
    # Angle word - render.py: f"Angle: {elev}{side}" at x=150,y=4
    an_txt = f"Angle: {elev}{side}"
    boxes["angle"] = pygame.Rect(150, 4, f.size(an_txt)[0], f.get_height())
    # name (centre of the top bar) - render.py: w//2 - nr.w//2, y=4
    nr = f.size(t.name)
    nx = w // 2 - nr[0] // 2
    boxes["name"] = pygame.Rect(nx, 4, nr[0], f.get_height())
    # weapon readout (far right) - render.py: x_icon = w-8-tw-icon_w-4, icon_w=14
    label = _weapon_label(t)
    tw = f.size(label)[0]
    icon_w = 14
    x_icon = w - 8 - tw - icon_w - 4
    boxes["weapon"] = pygame.Rect(x_icon, 2, (w - 8) - x_icon, f.get_height() + 2)
    # status-bar cells (only when enabled) - mirror render._draw_status_bar
    if state.cfg.is_on("STATUS_BAR"):
        maxv = 0 if t.health <= 0 else int(t.power) * 10
        batt = t.inventory[weapons.SLOT_BATTERY]
        para = t.inventory[weapons.SLOT_PARACHUTE]
        shld_n = sum(t.inventory[s] for s in weapons.SHIELD_SLOTS)
        shld_pct = _shield_pct(t)
        guid = sum(t.inventory[i] for i in range(weapons.NUM_ITEMS)
                   if weapons.ITEMS[i].category == "guidance")
        trig = t.inventory[weapons.SLOT_CONTACT_TRIGGER]
        fuel = t.inventory[weapons.SLOT_FUEL]
        cells = [
            (None, f"Max: {maxv}"),
            ("status_batt", f"{batt} [batt]"),
            ("status_para", f"{para} [para]"),
            ("status_shld", f"{shld_n} [shlds] {shld_pct}%"),
            ("status_guid", f"{guid} [guid]"),
            ("status_trig", f"{trig} [trig]"),
            ("status_fuel", f"{fuel} [fuel]"),
        ]
        sep_w = f.size("   ")[0]
        x = 6
        ty = _BAR_H + 2
        for key, text in cells:
            cw = f.size(text)[0]
            if key is not None:
                boxes[key] = pygame.Rect(x, ty, cw, f.get_height())
            x += cw + sep_w
    return boxes


def _shield_pct(t):
    """Active shield HP as a percent of full (mirrors render._shield_pct)."""
    if t.shield_hp <= 0 or not t.shield_item:
        return 0
    full = weapons.ITEMS[t.shield_item].params.get("hp", 100)
    return int(max(0, min(100, t.shield_hp * 100 / max(1, full))))


# --------------------------------------------------------------------------
# Button-mask helpers (INTERACTION.md "The button-bit convention")
# --------------------------------------------------------------------------
# pygame mouse buttons: 1 = left, 2 = middle, 3 = right.  The original's bit0 is
# LEFT, bit1 is RIGHT (FUN_54e7_0533 -> INT 33h fn 03h).  Detect both-buttons via
# pygame.mouse.get_pressed(), since a single MOUSEBUTTONDOWN event carries only
# one button.

def _both_buttons_down():
    """True when LEFT and RIGHT are held simultaneously (= FIRE, mask 3)."""
    pressed = pygame.mouse.get_pressed(num_buttons=3)
    return bool(pressed[0]) and bool(pressed[2])


def _is_decrease(event):
    """LEFT button (event.button == 1) = decrease / previous (bit0)."""
    return event.button == 1


def _is_increase(event):
    """RIGHT button (event.button == 3) = increase / next (bit1)."""
    return event.button == 3


# --------------------------------------------------------------------------
# Mouse hold-repeat for the Power / Angle words (INTERACTION.md TABLE A)
# --------------------------------------------------------------------------
# "As long as you hold the key or button, the number will continue to increase"
# (DOC:L451-463, cited in TABLE A).  The ramp is NOT reimplemented: a held mouse
# button over the Power/Angle word is mapped to the matching arrow key, and the
# existing ui.HumanController.update_continuous ramp consumes it.  Mapping:
#   Power word: RIGHT button -> UP arrow (power+), LEFT button -> DOWN arrow.
#   Angle word: RIGHT button -> RIGHT arrow (CW),  LEFT button -> LEFT arrow.
# So a press-and-hold accelerates exactly like the keyboard hold.

class _MouseKeyProxy:
    """Wraps pygame.key.get_pressed() and reports the synthesized arrow keys as
    held while a mouse button is held over the Power/Angle word.  Immutable
    ScancodeWrapper cannot be edited, so update_continuous reads through this
    proxy: one ramp, one state._aim_hold, identical acceleration to the keys."""

    def __init__(self, real_keys, extra):
        self._real = real_keys
        self._extra = extra          # {keycode: True} forced-down synthetic keys

    def __getitem__(self, key):
        if self._extra.get(key):
            return True
        return self._real[key]


def _mouse_hold_keys(state):
    """Return the dict of arrow keys the currently-held mouse button maps to,
    given where the cursor is over the bar.  Empty when no relevant hold."""
    pressed = pygame.mouse.get_pressed(num_buttons=3)
    left, right = bool(pressed[0]), bool(pressed[2])
    if left == right:                 # neither, or both (both = FIRE, not a ramp)
        return {}
    boxes = hud_hitboxes(state)
    # POINTER=Joystick: read the software cursor drawn by widgets.draw_cursor
    # (joystick.peek_pointer_pos), so panel hits track the joystick cursor.
    from . import joystick
    pos = (joystick.peek_pointer_pos()
           if joystick.active() else pygame.mouse.get_pos())
    extra = {}
    r = boxes.get("power")
    if r is not None and r.collidepoint(pos):
        # RIGHT = power+ (UP), LEFT = power- (DOWN)
        extra[pygame.K_UP if right else pygame.K_DOWN] = True
    r = boxes.get("angle")
    if r is not None and r.collidepoint(pos):
        # RIGHT = CW (RIGHT arrow), LEFT = CCW (LEFT arrow)
        extra[pygame.K_RIGHT if right else pygame.K_LEFT] = True
    return extra


def handle_game_event(state, event):
    """Route one in-round input event, faithful to INTERACTION.md.

    MOUSE (button: 1=LEFT=decrease/previous, 3=RIGHT=increase/next; both=FIRE):
      0. Both buttons down  -> FIRE (state.fire()).
      1. Choose Target mode -> RIGHT=nearest tank, LEFT=raw point, digit=number.
      2. HUD bar clicks      -> Power/Angle words (-/+), weapon readout (prev/
         next), name (LEFT=control panel / RIGHT=inventory), status-bar cells.
      3. Tank body click     -> LEFT shows that tank's info box.

    KEYBOARD (secondary): 't' = Tank Control Panel, 'i' = Inventory; the rest
    (space/Enter = fire, Tab/[/] weapon cycle, p/b/- toggles) delegate to
    ui.HumanController.handle, unchanged.  Power/Angle HOLD-repeat is driven from
    update_game_input (the per-frame ramp), not from discrete events.

    Returns an action string ('open_control_panel', 'open_inventory',
    'target_set', 'target_cancel') or None.
    """
    if state.phase != "aim" or state.current_shooter is None:
        return None
    if state.current_shooter.ai_class != C.AI_HUMAN:
        return None

    if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
        # 0. BOTH buttons at once = FIRE (mask 3; DOC:L201,L491).  Checked first
        #    so the second of the two presses fires rather than aiming.
        if _both_buttons_down():
            state.fire()
            return None
        # 1. Choose Target picker owns clicks for guided weapons (TABLE E)
        if _in_choose_target(state):
            return _handle_target_click(state, event)
        # 2. HUD bar clicks (Power/Angle/name/weapon/status)
        hud = _handle_hud_click(state, event)
        if hud is not None:
            return None if hud == "_consumed" else hud
        # 3. tank body click -> info box (LEFT only; TABLE B, DOC:L538-541).  A
        #    LEFT-click off any tank dismisses an open box (the identify window
        #    closes on a click outside it, not on a timer).
        if _is_decrease(event):
            tank = _tank_at(state, event.pos)
            if tank is not None:
                show_info_box(state, tank)
            elif getattr(state, "info_box", None) is not None:
                show_info_box(state, None)
        return None

    if event.type == pygame.KEYDOWN:
        if event.key == pygame.K_ESCAPE and getattr(state, "info_box", None) is not None:
            show_info_box(state, None)              # Esc closes the identify window
            return None
        if event.key == pygame.K_t:                 # 't' = Tank Control Panel
            return "open_control_panel"
        if event.key == pygame.K_i:                 # 'i' = Inventory
            return "open_inventory"
        if event.key == pygame.K_r:                 # 'r' = retreat (SCORCH.DOC L520-528)
            return "retreat"
        # 'f' = fuel-move sub-mode (manual DOC L1430 / INTERACTION.md TABLE F).
        # Inside it the bare LEFT/RIGHT arrows MOVE the tank (the move strip),
        # not aim; 'f'/Esc/Enter leave.  Outside it the arrows still aim.
        m = _handle_move_key(state, event)
        if m is not None:
            return None if m == "_consumed" else m
        if _in_choose_target(state):
            if event.key == pygame.K_ESCAPE:
                exit_target_mode(state)
                return "target_cancel"
            if pygame.K_1 <= event.key <= pygame.K_9:  # press a tank's number
                return target_by_number(state, event.key - pygame.K_0)
            if event.key == pygame.K_0:
                return target_by_number(state, 10)
            return None
        HumanController.handle(state, event)
    return None


def update_game_input(state, dt, keys):
    """Per-frame held-input aim.  Reuses ui.HumanController.update_continuous
    (the SLOW, gently-accelerating ramp is the authority and is not duplicated):
    a mouse button held over the Power/Angle word is folded in via a key proxy so
    the bar's press-and-hold ramps identically to the arrow keys (TABLE A)."""
    if state.phase != "aim" or state.current_shooter is None:
        return
    if state.current_shooter.ai_class != C.AI_HUMAN:
        return
    extra = _mouse_hold_keys(state)
    if extra:
        keys = _MouseKeyProxy(keys, extra)
    HumanController.update_continuous(state, keys, dt)


# --------------------------------------------------------------------------
# Weapon cycling (click the weapon readout; INTERACTION.md TABLE A)
# --------------------------------------------------------------------------
# Faithful to section 8a (weapon readout `%s %d %s`) + the Tab/SHIFT-TAB
# accelerators in ui.HumanController.  Cycle over OWNED OFFENSIVE weapons only
# (guidance, shields and utilities are not weapons; Baby Missile is always
# owned).  RIGHT-click = next (= TAB); LEFT-click = previous (= SHIFT-TAB).
# DOC:L210-211, L483-488.  There is no mouse-wheel cycle in the original.

def _owned_offensive(t):
    return [i for i in range(weapons.NUM_ITEMS)
            if weapons.ITEMS[i].offensive and t.has_ammo(i)]


def cycle_weapon(state, direction):
    """Step the current shooter's selected weapon by +1 (next) or -1 (prev) over
    the owned offensive set.  Returns the new slot, or None if nothing to do."""
    t = state.current_shooter
    if t is None:
        return None
    owned = _owned_offensive(t)
    if not owned:
        return None
    if t.selected_weapon in owned:
        i = owned.index(t.selected_weapon)
        t.selected_weapon = owned[(i + direction) % len(owned)]
    else:
        t.selected_weapon = owned[0]
    return t.selected_weapon


# --------------------------------------------------------------------------
# Fuel-move sub-mode  (manual DOC L1430; INTERACTION.md TABLE F: the move strip)
# --------------------------------------------------------------------------
# 'f' from the in-round HUD (or the Tank Control Panel) opens the move strip:
# a left-arrow / "Fuel Left" / right-arrow cell row (FUN_3667_0004).  While it is
# open the bare LEFT/RIGHT arrows step the tank 1px (FUN_3667_0443), consuming
# fuel; 'f'/Esc/Enter close it.  Gated on movement.can_move (FUN_27a8_00f2: mobile
# AND has fuel); a wheelless emplacement or an empty tank can't enter (beep).
# Move mode is transient round state on GameState (state.move_mode), so it cannot
# leak across GameStates and the renderer MAY draw the strip when it is set.

def in_move_mode(state):
    return bool(getattr(state, "move_mode", False))


def _handle_move_key(state, event):
    """Handle 'f' (toggle the move strip) and, while it is open, the LEFT/RIGHT
    arrows (= move 1px) and 'f'/Esc/Enter (= leave).  Returns '_consumed' when the
    key was a move-strip key (caller treats it as None), or None to fall through
    to the normal aim/weapon handlers."""
    t = state.current_shooter
    if event.key == pygame.K_f:
        if in_move_mode(state):
            state.move_mode = False             # 'f' again = leave the strip
        elif movement.can_move(t):              # FUN_27a8_00f2 gate
            state.move_mode = True
        return "_consumed"                      # 'f' is always a move-strip key
    if not in_move_mode(state):
        return None                             # arrows aim normally outside it
    if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
        state.move_mode = False                 # "Fuel Left" / finish moving
        return "_consumed"
    if event.key == pygame.K_LEFT:
        movement.move_tank(state, t, -1)        # 1px left (beeps via False = no-op)
        return "_consumed"
    if event.key == pygame.K_RIGHT:
        movement.move_tank(state, t, +1)        # 1px right
        return "_consumed"
    return None                                 # other keys: ignore in move mode


# --------------------------------------------------------------------------
# Choose Target  (faithful to FUN_1a69_0002, SCREENS.md section 15)
# --------------------------------------------------------------------------
# The original Choose Target picker: click an enemy tank (hit-test) or press its
# number; it stores the target into player +0xae/+0xb0 (the target tank ptr) and
# +0x3a/+0x3c (the click x/y).  Here the equivalents are Tank.guidance_target
# (the target tank) and Tank.guidance_target_pt (the stored click point).  Target
# mode is transient round state held on GameState (not a module global) so it
# cannot leak across GameStates.
#
# Which weapons NEED a target: the guidance items Heat/Bal/Horz/Vert/Lazy Boy
# (category 'guidance'); selecting one via the control panel arms a guidance, and
# a guided weapon is then aimed at the chosen tank.

_TARGETABLE_GUIDANCE = {i for i, it in enumerate(weapons.ITEMS)
                        if it.category == "guidance"}


def weapon_needs_target(state):
    """True when the current shooter has a guidance armed that wants a target."""
    t = state.current_shooter
    if t is None:
        return False
    return t.selected_guidance in _TARGETABLE_GUIDANCE


# Choose Target box bounds: the original tests the cursor against the playfield
# rect (FUN_1a69_0002.c:47, ef42<=x<=ef3c / ef40<=y<=ef38).  Here the playfield
# is the screen below the top bar; a click in the bar is handled as a bar click
# before we ever reach the picker, so the picker accepts anything in-window.

def in_target_mode(state):
    return bool(getattr(state, "target_mode", False))


def _in_choose_target(state):
    """True while the Choose Target sub-mode is live: either a caller explicitly
    entered it, OR a guided weapon is armed and play mode is not Simultaneous
    (the entry gate in FUN_38b5_0fe1.c:15-24, INTERACTION.md TABLE E).  Auto-gate
    so a guided shot routes clicks to the picker without a separate main.py call."""
    if in_target_mode(state):
        return True
    if state.cfg.play_mode == C.PLAYMODE_SIMULTANEOUS:
        return False
    return weapon_needs_target(state)


def enter_target_mode(state):
    """Begin the Choose Target picker explicitly.  Returns True if a human shooter
    is active (so a caller can show the prompt), else False."""
    t = state.current_shooter
    if t is None or t.ai_class != C.AI_HUMAN or state.phase != "aim":
        return False
    state.target_mode = True
    return True


def exit_target_mode(state):
    state.target_mode = False


def _tank_at(state, pos):
    """The enemy tank whose body the point lands on, or None.  Mirrors the tank
    collision bbox used in game._check_collision (half_width wide, 0..10 tall up
    from the base) widened a little for a comfortable click target."""
    x, y = pos
    shooter = state.current_shooter
    for t in state.tanks:
        if not t.alive or t is shooter:
            continue
        if abs(x - t.x) <= t.half_width + 4 and -16 <= (y - t.y) <= 4:
            return t
    return None


def _nearest_tank_within(state, x, y, radius):
    """Nearest LIVE tank (excluding the shooter) whose centre-of-base is within
    `radius` px of (x, y), or None.  Faithful to FUN_2fa0_0091(x,y,100): it scans
    the tanks and returns the closest within the radius (FUN_2fa0_0091.c:18-30)."""
    shooter = state.current_shooter
    best = None
    best_d = radius
    for t in state.tanks:
        if not t.alive or t is shooter:
            continue
        d = math.hypot(t.x - x, (t.y - 4) - y)     # centre of base (+0x3a/+0x3c)
        if d <= best_d:
            best_d = d
            best = t
    return best


def set_target(state, tank, pos):
    """Store the chosen target on the shooter (player +0xae/+0xb0 and +0x3a/+0x3c
    analogs) and leave target mode."""
    shooter = state.current_shooter
    if shooter is None:
        return
    shooter.guidance_target = tank                 # +0xae/+0xb0 (target ptr)
    shooter.guidance_target_pt = (int(pos[0]), int(pos[1]))   # +0x3a/+0x3c (x/y)
    exit_target_mode(state)


def _handle_target_click(state, e):
    """Choose Target sub-mode click handler, matching FUN_1a69_0002.c:49 exactly:

      (button & 1) == 0  (RIGHT) -> nearest tank within 100 px is the homing
                                    target; its base x/y is stored; beep if none.
      else               (LEFT)  -> aim at the raw click point; tank-target is
                                    cleared (+0xae=0, +0xb0=0).

    Returns 'target_set' (RIGHT found a tank, or LEFT stored a point) or None
    (RIGHT with no tank in range -> the original beeps and waits)."""
    if e.type != pygame.MOUSEBUTTONDOWN or e.button not in (1, 3):
        return None
    if _is_increase(e):                            # RIGHT: (button & 1) == 0
        tank = _nearest_tank_within(state, e.pos[0], e.pos[1], 100)
        if tank is not None:
            set_target(state, tank, (tank.x, tank.y - 4))   # base centre
            return "target_set"
        return None                                # no tank in range: beep, wait
    # LEFT: raw point; clear the tank target (+0xae/+0xb0 = 0)
    set_target(state, None, e.pos)
    return "target_set"


def target_by_number(state, n):
    """Press a tank's number to target it (faithful to the digit-key path in
    FUN_1a69_0002.c:81-89).  n is 1-based player number.  Returns 'target_set'
    or None."""
    idx = n - 1
    shooter = state.current_shooter
    if 0 <= idx < len(state.tanks):
        tank = state.tanks[idx]
        if tank.alive and tank is not shooter:
            set_target(state, tank, (tank.x, tank.y - 4))
            return "target_set"
    return None


# --------------------------------------------------------------------------
# Tank info box  (INTERACTION.md TABLE B; DOC:L538-541)
# --------------------------------------------------------------------------
# LEFT-click on a tank in the playfield shows that tank's info box: a small popup
# with name / owner / score / shield.  It is NOT the control panel.  The data is
# parked on state.info_box so the renderer can draw it.  The binary's identify
# window (DOC L534-541) dismisses on a click off the tank or Esc, NOT on a timer,
# so no expiry is recorded; the input layer + Clear Screen own the dismiss.


def show_info_box(state, tank):
    """Park a tank's info box on the GameState for the renderer to draw.  Set to
    None to clear.  Shape: {tank, name, ai_class, score, shield, power}."""
    if tank is None:
        state.info_box = None
        return
    shield_name = (weapons.ITEMS[tank.shield_item].name
                   if tank.shield_item else "None")
    state.info_box = {
        "tank": tank,
        "name": tank.name,
        "ai_class": tank.ai_class,
        "score": tank.score,
        "shield": shield_name,
        "power": int(tank.power),
    }


# --------------------------------------------------------------------------
# Status-bar cell clicks  (section 5b: fast access to control-panel items)
# --------------------------------------------------------------------------
# Each cell performs the same action as its Tank Control Panel control:
#   battery cell  -> discharge one battery for +10 health (section 7)
#   parachute     -> toggle parachute_deployed
#   trigger       -> toggle contact_trigger
#   shield/guid/fuel cells are read-only here (no single-click toggle in the
#     panel: shield is a selector, guidance a selector, fuel a count) -> opening
#     the control panel is the faithful path, so a click there opens it.

def _discharge_battery(t):
    """One battery -> +10 health, capped at full (matches ControlPanelScreen and
    ui.HumanController._use_battery)."""
    if t.inventory[weapons.SLOT_BATTERY] > 0 and t.health < C.TANK_DEFAULT_HEALTH:
        t.inventory[weapons.SLOT_BATTERY] -= 1
        t.health = min(C.TANK_DEFAULT_HEALTH, t.health + 10)
        return True
    return False


def _handle_status_click(state, key):
    """Run the control mapped to a status-bar cell.  Returns an action string
    ('open_control_panel' for the selector-backed cells) or None."""
    t = state.current_shooter
    if t is None:
        return None
    if key == "status_batt":
        _discharge_battery(t)
        return None
    if key == "status_para":
        t.parachute_deployed = not t.parachute_deployed
        return None
    if key == "status_trig":
        t.contact_trigger = not t.contact_trigger
        return None
    # shield / guidance / fuel: panel-only controls -> open the panel
    return "open_control_panel"


def _handle_hud_click(state, e):
    """Route a single LEFT/RIGHT click that landed on a top-bar / status-bar
    control, faithful to INTERACTION.md TABLE A.  Returns:
      'open_control_panel' / 'open_inventory'  - name clicks,
      '_consumed'  - the click was applied to a bar value in place (Power/Angle/
                     weapon/status); the caller treats this as None,
      None         - the click was not on any HUD control (fall through).

    Press-and-hold auto-repeat for Power/Angle is NOT here; it is driven by
    update_game_input's ramp (a single click is one step of 1)."""
    if e.type != pygame.MOUSEBUTTONDOWN or e.button not in (1, 3):
        return None
    t = state.current_shooter
    if t is None:
        return None
    boxes = hud_hitboxes(state)
    pos = e.pos
    inc = _is_increase(e)                     # RIGHT = increase/next
    # Power word: LEFT = power-1, RIGHT = power+1 (DOC:L451-463)
    r = boxes.get("power")
    if r is not None and r.collidepoint(pos):
        t.power = int(max(0, min(1000, t.power + (1 if inc else -1))))
        return "_consumed"
    # Angle word: RIGHT = CW (arrow RIGHT, internal angle -1), LEFT = CCW (+1)
    r = boxes.get("angle")
    if r is not None and r.collidepoint(pos):
        t.angle = int(max(0, min(180, t.angle + (-1 if inc else 1))))
        return "_consumed"
    # weapon readout: RIGHT = next (TAB), LEFT = previous (SHIFT-TAB)
    r = boxes.get("weapon")
    if r is not None and r.collidepoint(pos):
        cycle_weapon(state, 1 if inc else -1)
        return "_consumed"
    # player name: LEFT = Tank Control Panel ('t'), RIGHT = Inventory ('i')
    r = boxes.get("name")
    if r is not None and r.collidepoint(pos):
        return "open_inventory" if inc else "open_control_panel"
    # status-bar cells (any button; one keyed action per cell, TABLE C)
    for key in ("status_batt", "status_para", "status_shld",
                "status_guid", "status_trig", "status_fuel"):
        r = boxes.get(key)
        if r is not None and r.collidepoint(pos):
            act = _handle_status_click(state, key)
            return act if act is not None else "_consumed"
    return None


# --------------------------------------------------------------------------
# Tank Control Panel  (SCREENS.md section 7)
# --------------------------------------------------------------------------
# Verbatim control pool [V] (strings_clean.txt): Remaining Power:[1343],
# Energy Left[1344]/~Energy Left[1409], ~Fuel Remaining:[1347], Guidance[1346]/
# ~Guidance[1388] (None[1345] when off), ~Parachutes[1386], ~Triggers[1387],
# ~Batteries:[1205], Shields[1399], ~Launch[1410], Engage[1401], ~Quit[1402].
# CORRECTION (section 7 / section 18.3): the exit buttons are ~Launch / Engage /
# ~Quit.  There is NO "~Go" button (catalog 04 section 5c is wrong; verified).
# This panel is buying-free: it selects/toggles the tank's current defenses and
# guidance and can fire (~Launch).  Not available in Simultaneous mode.

_GUIDANCE_SLOTS = [i for i, it in enumerate(weapons.ITEMS) if it.category == "guidance"]


class _BatteryDischargeScreen:
    """Numeric modal for the manual battery discharge: "Batteries to discharge:"
    (DS 0x58c86, verbatim binary read; REMAINING_GAPS.md gap 3).  A Spinner
    bounded 1..owned + ~Ok / ~Cancel.  On Ok, spends `count` batteries and adds
    +10 health each, capped at full (TANK_DEFAULT_HEALTH=100, the binary cap
    DAT_5f38_50e4=100; recharge applier FUN_3a16_0fe8 += 10 at +0xa2, manual
    DOC L555/L621).  The discharge-count PROMPT builder is absent from the
    decompile corpus (no fn references 5f38:2f06; RECOVERED_BATTERY.md), so this
    reproduces the documented mechanic + verbatim label, not lifted layout.

    Returns 'done' on Ok (after applying), 'back' on cancel/Esc, None otherwise."""

    PROMPT = "Batteries to discharge:"

    def __init__(self, state, tank):
        self.state = state
        self.tank = tank
        self.count = 1
        self.panel = self._build()

    def _owned(self):
        return self.tank.inventory[weapons.SLOT_BATTERY]

    def _build(self):
        w, h = self.state.w, self.state.h
        pw = max(300, widgets.font(15).size(self.PROMPT)[0] + 60)
        ph = 110
        px, py = (w - pw) // 2, (h - ph) // 2
        p = widgets.Panel(px, py, pw, ph, title="")
        p.add(widgets.Label(px + 16, py + 16, self.PROMPT))
        owned = max(1, self._owned())
        p.add(widgets.Spinner(px + 16, py + 44, "",
                              lambda: self.count,
                              lambda v: setattr(self, "count", int(v)),
                              1, owned, step=1, w=pw - 32))
        p.add(widgets.Button(px + 16, py + ph - 30, "~Ok", "ok", default=True))
        p.add(widgets.Button(px + pw - 90, py + ph - 30, "~Cancel", "back"))
        return p

    def _apply(self):
        t = self.tank
        n = max(1, min(self.count, self._owned()))
        for _ in range(n):
            if t.inventory[weapons.SLOT_BATTERY] <= 0:
                break
            if t.health >= C.TANK_DEFAULT_HEALTH:
                break                            # full: stop spending (no waste)
            t.inventory[weapons.SLOT_BATTERY] -= 1
            t.health = min(C.TANK_DEFAULT_HEALTH, t.health + 10)

    def handle(self, event):
        act = self.panel.handle(event)
        if act == "ok":
            self._apply()
            return "done"
        if act == "back":
            return "back"
        return None

    def update(self, dt):
        pass

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        widgets.draw_cursor(surf)


class ControlPanelScreen:
    """Modal Tank Control Panel built on widgets.Panel.  Conforms to the Screen
    protocol: handle(event)->action|None, update(dt), draw(surf)."""

    def __init__(self, state, tank):
        self.state = state
        self.tank = tank
        self.action = None
        # additive: set when the panel closes with a guidance armed that needs a
        # target (section 15 Choose Target).  The caller MAY read this after a
        # 'back' to decide whether to call enter_target_mode(state).  The existing
        # action strings ('fire'/'back'/None) are unchanged.
        self.wants_target = False
        # overlay numeric modal for multi-battery discharge (gap 3); None unless open
        self.discharge_modal = None
        self.panel = self._build()

    # ---- guidance options: [None] + the owned/known guidance items ----
    def _guidance_options(self):
        opts = ["None"]
        slots = [None]
        for slot in _GUIDANCE_SLOTS:
            opts.append(weapons.ITEMS[slot].name)
            slots.append(slot)
        self._g_slots = slots
        return opts

    def _g_index(self):
        cur = self.tank.selected_guidance
        return self._g_slots.index(cur) if cur in self._g_slots else 0

    def _g_set(self, i):
        self.tank.selected_guidance = self._g_slots[i % len(self._g_slots)]

    # ---- shields: cycle owned shield slots (+ None); arm the chosen one ----
    def _shield_options(self):
        opts = ["None"]
        slots = [0]
        for slot in weapons.SHIELD_SLOTS:
            opts.append(weapons.ITEMS[slot].name)
            slots.append(slot)
        self._s_slots = slots
        return opts

    def _s_index(self):
        cur = self.tank.shield_item
        return self._s_slots.index(cur) if cur in self._s_slots else 0

    def _s_set(self, i):
        slot = self._s_slots[i % len(self._s_slots)]
        t = self.tank
        if slot == 0:
            t.shield_item = 0
            t.shield_hp = 0
            return
        p = weapons.ITEMS[slot].params
        t.shield_item = slot
        t.shield_hp = p.get("hp", 100)
        t.shield_push = p.get("push", False)
        t.shield_deflect = p.get("deflect", False)
        t.shield_laserproof = p.get("laserproof", False)
        t.shield_failproof = p.get("failproof", False)

    # ---- battery discharge: spend one battery for +10 health (section 7) ----
    def _discharge_battery(self):
        t = self.tank
        if t.inventory[weapons.SLOT_BATTERY] > 0 and t.health < C.TANK_DEFAULT_HEALTH:
            t.inventory[weapons.SLOT_BATTERY] -= 1
            t.health = min(C.TANK_DEFAULT_HEALTH, t.health + 10)

    def _build(self):
        t = self.tank
        w, h = self.state.w, self.state.h
        pw, ph = 360, 320
        px, py = (w - pw) // 2, (h - ph) // 2
        p = widgets.Panel(px, py, pw, ph, title="Tank Control Panel")
        x = px + 16
        y = py + 32
        row = 26

        # Remaining Power: spinner (player power 0..1000, step 5)
        p.add(widgets.Spinner(x, y, "Remaining Power:",
                              lambda: t.power, lambda v: setattr(t, "power", int(v)),
                              0, 1000, step=5, w=pw - 32)); y += row
        # Energy Left: read-only (health); shown as a label
        p.add(widgets.Label(x, y, f"Energy Left: {max(0, int(t.health))}")); y += row
        # Fuel Remaining: live unit count (inventory*10 + remainder) + move strip.
        # 'f' from the panel (manual DOC L1430): a mobile tank with fuel gets left/
        # right move buttons calling movement.move_tank; a fixed emplacement or an
        # empty tank shows the count only (movement.can_move gates the buttons).
        p.add(widgets.Label(x, y, f"~Fuel Remaining: {t.fuel}"));
        if movement.can_move(t):
            bw = 40
            p.add(widgets.Button(px + pw - 16 - 2 * bw - 6, y - 2, "< Move", "move_left", w=bw))
            p.add(widgets.Button(px + pw - 16 - bw, y - 2, "Move >", "move_right", w=bw))
        y += row
        # Guidance: None + the guidance items
        p.add(widgets.Selector(x, y, "~Guidance", self._guidance_options(),
                               self._g_index, self._g_set, w=pw - 32)); y += row
        # Parachutes: toggle parachute_deployed (count shown)
        p.add(widgets.Toggle(x, y,
                             f"~Parachutes ({t.inventory[weapons.SLOT_PARACHUTE]})",
                             lambda: t.parachute_deployed,
                             lambda v: setattr(t, "parachute_deployed", bool(v)),
                             w=pw - 32)); y += row
        # Triggers: toggle contact_trigger (count shown)
        p.add(widgets.Toggle(x, y,
                             f"~Triggers ({t.inventory[weapons.SLOT_CONTACT_TRIGGER]})",
                             lambda: t.contact_trigger,
                             lambda v: setattr(t, "contact_trigger", bool(v)),
                             w=pw - 32)); y += row
        # Batteries: discharge button (one battery -> +10 health)
        p.add(widgets.Button(x, y,
                             f"~Batteries: {t.inventory[weapons.SLOT_BATTERY]} (discharge +10)",
                             "discharge", w=pw - 32)); y += row
        # Shields: cycle owned shields and arm the chosen one
        p.add(widgets.Selector(x, y, "Shields", self._shield_options(),
                               self._s_index, self._s_set, w=pw - 32)); y += row + 6

        # exit / commit buttons: ~Launch / Engage / ~Quit  (NO ~Go)
        by = py + ph - 30
        p.add(widgets.Button(px + 14, by, "~Launch", "fire", default=True))
        p.add(widgets.Button(px + 130, by, "Engage", "back"))
        p.add(widgets.Button(px + pw - 80, by, "~Quit", "back"))
        return p

    # ---- Screen protocol ----------------------------------------------
    def handle(self, event):
        # a discharge-count modal is open: route events to it until it closes
        if self.discharge_modal is not None:
            res = self.discharge_modal.handle(event)
            if res in ("done", "back"):         # applied or cancelled -> close + refresh
                self.discharge_modal = None
                self.panel = self._build()      # refresh the battery/health labels
            return None
        act = self.panel.handle(event)
        if act == "discharge":
            # >1 battery owned -> prompt for the count ("Batteries to discharge:");
            # exactly 1 (or none) -> discharge directly, no prompt needed (gap 3).
            if self.tank.inventory[weapons.SLOT_BATTERY] > 1:
                self.discharge_modal = _BatteryDischargeScreen(self.state, self.tank)
            else:
                self._discharge_battery()
                self.panel = self._build()      # refresh the battery/health labels
            return None
        if act in ("move_left", "move_right"):
            movement.move_tank(self.state, self.tank,
                               -1 if act == "move_left" else 1)
            self.panel = self._build()      # refresh fuel count / drop buttons if empty
            return None
        if act == "fire":
            self.action = "fire"
            self._note_target_need()
            return "fire"
        if act in ("back", None):
            if act == "back":
                self.action = "back"
                self._note_target_need()
            return act
        return act

    def _note_target_need(self):
        """On close, flag whether a guidance is armed that wants a target and none
        is set yet (additive; the caller MAY act on self.wants_target)."""
        g = self.tank.selected_guidance
        self.wants_target = (g in _TARGETABLE_GUIDANCE
                             and self.tank.guidance_target is None)

    def update(self, dt):
        pass

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        if self.discharge_modal is not None:    # overlay the count prompt on top
            self.discharge_modal.draw(surf)
        else:
            widgets.draw_cursor(surf)


# --------------------------------------------------------------------------
# System Menu  (SCREENS.md section 9)
# --------------------------------------------------------------------------
# Verbatim labels [V]: ~Clear Screen[1323], ~Mass Kill[1324], ~Quit Game[1325],
# Reassign ~Players[1327], Reassign ~Teams[1328], Save ~Game[1329],
# ~Restore Game[1330], ~New Game[1331].  Confirms use only ~Yes[1333] (no ~No).

class _ConfirmScreen:
    """Small modal confirm box: one prompt + a single ~Yes affirmative (the only
    confirm string in the binary).  Esc / click-outside cancels.  Returns the
    supplied action on Yes, 'back' on cancel."""

    def __init__(self, state, prompt, on_yes_action):
        self.state = state
        self.prompt = prompt
        self.on_yes = on_yes_action
        self.panel = self._build()

    def _build(self):
        w, h = self.state.w, self.state.h
        pw = max(260, widgets.font(15).size(self.prompt)[0] + 40)
        ph = 90
        px, py = (w - pw) // 2, (h - ph) // 2
        p = widgets.Panel(px, py, pw, ph, title="")
        p.add(widgets.Label(px + 16, py + 18, self.prompt))
        p.add(widgets.Button(px + pw // 2 - 30, py + ph - 30, "~Yes", "yes", default=True))
        return p

    def handle(self, event):
        act = self.panel.handle(event)
        if act == "yes":
            return self.on_yes
        if act == "back":
            return "back"
        return None

    def update(self, dt):
        pass

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        widgets.draw_cursor(surf)


class RetreatScreen:
    """Two-step retreat confirm (the r-key).  Prompt 1 'Do you want to retreat?'
    (DS 0x58928) -> prompt 2 'You seriously want to disgrace and humiliate yourself
    by retreating?' (DS 0x58df3) -> state.retreat().  Single ~Yes at each step (the
    only confirm string in the binary); Esc / click-outside aborts.  opaque=False so
    the battlefield shows dimmed behind it (SCORCH.DOC L520-528)."""
    opaque = False

    def __init__(self, state):
        self.state = state
        self.step = 0
        self.confirm = _ConfirmScreen(state, "Do you want to retreat?", "yes")

    def handle(self, event):
        res = self.confirm.handle(event)
        if res is None:
            return None
        if res == "back":
            return "back"                       # cancelled -> App pops back to AIM
        if self.step == 0:                      # prompt 1 confirmed -> prompt 2
            self.step = 1
            self.confirm = _ConfirmScreen(
                self.state,
                "You seriously want to disgrace and humiliate yourself by retreating?",
                "yes")
            return None
        self.state.retreat(self.state.current_shooter)   # prompt 2 confirmed
        return "retreat_done"

    def update(self, dt):
        pass

    def draw(self, surf):
        self.confirm.draw(surf)


class SystemMenuScreen:
    """The System Menu dropdown (Alt-S / F1).  Conforms to the Screen protocol.
    Returns action strings the main loop handles; confirmed items raise an inner
    confirm box first (only ~Yes), and the confirmed action string is returned
    when the box is accepted.

    Action strings: clear_screen, mass_kill, quit_game, reassign_players,
    reassign_teams, save_game, restore_game, new_game, back."""

    # (label, action, confirm_prompt_or_None)
    # Real System Menu layout, byte-resolved from the binary builder FUN_4891_01e8:
    # TWO columns.  LEFT: Clear Screen, Mass Kill, Reassign Players, Reassign Teams,
    # Sound(toggle).  RIGHT: Save Game, Restore Game, New Game, Quit Game.  (The port
    # previously had ONE column of 9 with a port-added "~About Scorch" and Quit Game
    # 3rd -- both WRONG: the real menu's left-column row 5 is a Sound TOGGLE, not
    # About; Quit Game is LAST in the right column.  About lives on the Main Menu
    # ~Register only -- FUN_4891_01e8 has no About entry.)
    LEFT = [
        ("~Clear Screen",      "clear_screen",      None),
        ("~Mass Kill",         "mass_kill",         "Mass kill everyone?"),
        ("Reassign ~Players",  "reassign_players",  None),
        ("Reassign ~Teams",    "reassign_teams",    None),
    ]
    RIGHT = [
        ("Save ~Game",         "save_game",         None),
        ("~Restore Game",      "restore_game",      None),
        ("~New Game",          "new_game",          "Do you really want to restart the game?"),
        ("~Quit Game",         "quit_game",         "Do you want to quit?"),
    ]

    def __init__(self, state=None):
        # state is optional; only used to centre confirm boxes.  A tiny stub is
        # used for sizing if the caller omits it.
        self.state = state
        self._w = getattr(state, "w", 640)
        self._h = getattr(state, "h", 480)
        self.confirm = None
        self.panel = self._build()

    def _build(self):
        colw, gap = 190, 12
        pw = 16 + colw * 2 + gap + 16
        ph = 26 * 5 + 36                        # 5 rows (left column is the tallest)
        px, py = (self._w - pw) // 2, (self._h - ph) // 2
        p = widgets.Panel(px, py, pw, ph, title="System Menu")
        self._action_by_label = {}
        lx, rx, y0 = px + 16, px + 16 + colw + gap, py + 28
        for i, (label, action, prompt) in enumerate(self.LEFT):
            self._action_by_label[label] = (action, prompt)
            p.add(widgets.Button(lx, y0 + i * 26, label, label, w=colw))
        # Sound TOGGLE: left column row 5 (FUN_4891_01e8 L row5 = FUN_4f19_2f39).
        cfg = getattr(self.state, "cfg", None)
        if cfg is not None:
            p.add(widgets.Toggle(lx, y0 + 4 * 26, "~Sound:",
                                 (lambda: cfg.is_on("SOUND")),
                                 (lambda v: setattr(cfg, "SOUND", "ON" if v else "OFF")),
                                 w=colw))
        for i, (label, action, prompt) in enumerate(self.RIGHT):
            self._action_by_label[label] = (action, prompt)
            p.add(widgets.Button(rx, y0 + i * 26, label, label, w=colw))
        return p

    # ---- Screen protocol ----------------------------------------------
    def handle(self, event):
        # if a confirm box is up, route to it first
        if self.confirm is not None:
            res = self.confirm.handle(event)
            if res is None:
                return None
            self.confirm = None
            if res == "back":
                return None                 # cancelled the confirm; stay in menu
            return res                       # confirmed action string
        act = self.panel.handle(event)
        if act is None:
            return None
        if act == "back":
            return "back"
        action, prompt = self._action_by_label.get(act, (act, None))
        if prompt is not None:
            self.confirm = _ConfirmScreen(self.state if self.state is not None
                                          else _SizeStub(self._w, self._h),
                                          prompt, action)
            return None
        return action

    def update(self, dt):
        pass

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        if self.confirm is not None:
            self.confirm.draw(surf)
        else:
            widgets.draw_cursor(surf)


class _SizeStub:
    """Minimal stand-in carrying just w/h so a confirm box can centre itself when
    SystemMenuScreen was built without a GameState."""
    def __init__(self, w, h):
        self.w = w
        self.h = h


# --------------------------------------------------------------------------
# System Menu action effects  (SCORCH.DOC:L1449-1545, the primary source for
# each item's behaviour; binary labels strings_clean.txt:L1323-1336)
# --------------------------------------------------------------------------
# These are the in-place effects the App._act System-Menu branch runs after it
# pops the menu overlay.  Each one is faithful to the manual's description of the
# item and signals through its return value / observable state mutation (DTM
# 6.7/6.8: no silent no-ops).  Items that open another modal (Reassign Players /
# Teams, Save, Restore) are handled by App._act pushing that screen instead.

def clear_screen_effect(state):
    """~Clear Screen (SCORCH.DOC:L1455-1460): "erase whatever traces are currently
    on the screen", meaningful only with traces / Smoke Tracers.

    PORT DIVERGENCE (faithful intent, different mechanism).  The DOS build draws
    trace pixels straight into the persistent VGA framebuffer, so a wipe is needed
    to remove them.  The port's renderer re-composites terrain+sky from
    `state.terrain.grid` every frame (render.py:286-291) and projectile trails
    live on the live projectile (render.py:324, `p.trail`), so there is NO
    burned-in trace layer to erase: the battlefield is already redrawn clean each
    frame.  What DOES linger on the GameState between frames are the transient HUD
    overlays (the tank info box and the talk speech bubble); those are the port's
    on-screen residue, so Clear Screen drops them.  Returns True (an effect ran)
    so the caller can confirm the action completed rather than no-op silently."""
    cleared = False
    if getattr(state, "info_box", None) is not None:
        state.info_box = None
        cleared = True
    if getattr(state, "speech", None) is not None:
        state.speech = None
        cleared = True
    return cleared


def do_mass_kill(state):
    """~Mass Kill (SCORCH.DOC:L1461-1469): "kills everyone on the screen, giving
    them all an equal portion of whatever points remained to be won in the round,
    but giving no single tank credit for surviving the round."  Ends the round.

    The end-of-round path the port already runs (game._end_round ->
    scoring.survival_award) credits the SURVIVORS, which is the opposite of Mass
    Kill (nobody survives; the pool is split evenly with no win credit).  That is
    a distinct scoring path, and game.py / scoring.py are owned by the
    orchestrator (out of bounds here), so this calls a state.mass_kill() the
    orchestrator MUST add (documented in RECOVERED_SYSTEM_MENU.md).  We assume it
    exists and call it; if it is absent this raises AttributeError (a loud signal,
    DTM 6.8) rather than silently doing nothing."""
    state.mass_kill()
    return "mass_kill"


# --------------------------------------------------------------------------
# Reassign Players  (SCORCH.DOC:L1519-1530; System Menu -> Reassign ~Players)
# --------------------------------------------------------------------------
# Manual: "you will be given a list of player names, and who controls them.  You
# may change any of the settings you selected when choosing the players...  You
# can change who is controlling each tank, and what their name is."  The original
# re-opens the Player Initialization Panel per tank.  The change is applied to the
# EXISTING tanks in place (names/scores/positions are preserved mid-match); it is
# NOT a rebuild (that would wipe the round).  This screen edits the live
# state.tanks list directly via Tank.name / Tank.ai_class -- both plain settable
# attributes (objects.py:65-66) -- so no game.py method is needed.
#
# Built here (not in screens.py) because screens.py is owned by the orchestrator;
# it reuses the shared widgets (Panel/TextField/Selector/Button), matching the
# Tank Control Panel idiom in this file.

# Controller options in firing order: Human(0) then the 8 AI classes (1..8),
# matching constants.AI_HUMAN / AI_NAMES.  index in this list == ai_class.
_CONTROLLER_OPTIONS = ["Human"] + [C.AI_NAMES[i] for i in range(1, 9)]


class ReassignPlayersScreen:
    """System Menu -> Reassign ~Players.  Lists every tank with an editable name
    field and a controller selector (Human / the 8 AI types), applied in place to
    the live GameState tanks.  Conforms to the Screen protocol.

    Returns: 'back' on ~Done / Esc (changes are already applied live)."""

    opaque = False

    def __init__(self, state, w=None, h=None):
        self.state = state
        self.w = w if w is not None else getattr(state, "w", 640)
        self.h = h if h is not None else getattr(state, "h", 480)
        self.panel = self._build()

    def _build(self):
        tanks = self.state.tanks
        rows = max(1, len(tanks))
        row_h = 30
        pw = 420
        ph = 60 + rows * row_h + 40
        px, py = (self.w - pw) // 2, max(8, (self.h - ph) // 2)
        p = widgets.Panel(px, py, pw, ph, title="Reassign Players")
        y = py + 28
        for i, t in enumerate(tanks):
            # editable name (faithful to the Player-Init name field, max ~8)
            p.add(widgets.TextField(
                px + 16, y, f"{i + 1}:",
                (lambda tk=t: tk.name),
                (lambda v, tk=t: setattr(tk, "name", v)),
                maxlen=8, w=200))
            # controller selector: index == ai_class (Human=0, AI 1..8)
            p.add(widgets.Selector(
                px + 224, y, "",
                _CONTROLLER_OPTIONS,
                (lambda tk=t: tk.ai_class),
                (lambda idx, tk=t: setattr(tk, "ai_class", idx)),
                w=pw - 240))
            y += row_h
        p.add(widgets.Button(px + pw // 2 - 30, py + ph - 30, "~Done", "back",
                             default=True))
        return p

    # ---- Screen protocol ----------------------------------------------
    def handle(self, event):
        act = self.panel.handle(event)
        if act == "back":
            return "back"
        return None

    def update(self, dt):
        pass

    def draw(self, surf):
        self.panel.draw(surf, dim_bg=True)
        widgets.draw_cursor(surf)
