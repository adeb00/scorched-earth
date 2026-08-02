"""Joystick input + calibration (catalog 17 s.1.3; FUN_583d_0005 detect).

The binary's device layer: FUN_583d_0005 detects/calibrates the stick (times
pot-charge decay via FUN_5834/FUN_5838, stores the center at [-0x65ee]/
[-0x65ea]), returning 0 present / 0xffff absent; the unified pointer
(FUN_54e7_0213) polls the axes and moves the software cursor.  Calibration is
runtime-only -- the original persists no joystick calibration to scorch.cfg
(config schema: HARDWARE_DELAY / joystick keys 0 hits), so neither does this
module.

The port has no DOS pot-charge hardware; pygame exposes normalized -1..1
axes.  The protocol (detect -> measure center -> measure range -> deflect)
is faithful; the raw units are pygame's.  The device is wrapped so tests can
inject a fake (same interface: axes(), fire_down(), name()).

Cursor movement mirrors FUN_54e7_0213's poll-then-redraw: one advance per
frame, done at the cursor draw site; hit-tests read peek_pointer_pos() so
they track the drawn cursor.
"""
import pygame

# Pointer mode, synced from cfg POINTER by the Hardware menu selector and at
# boot (screens.sp / main).  "Joystick" enables the joystick pointer path.
POINTER = "Mouse"

# Cursor pixels per full-deflection poll.  The binary moves the cursor a fixed
# amount per poll proportional to the axis reading; this is the port constant.
PX_PER_POLL = 5.0


class Calibration:
    """Center + range of the stick in raw (pygame -1..1) units.

    deflect() maps a raw read to a normalized (-1..1) deflection, the port
    equivalent of the binary's (pot_read - center) / range cursor step."""

    def __init__(self, center_x=0.0, center_y=0.0, range_x=1.0, range_y=1.0,
                 present=False):
        self.center_x = center_x
        self.center_y = center_y
        self.range_x = range_x if range_x > 0 else 1.0
        self.range_y = range_y if range_y > 0 else 1.0
        self.present = present

    def deflect(self, x, y):
        dx = max(-1.0, min(1.0, (x - self.center_x) / self.range_x))
        dy = max(-1.0, min(1.0, (y - self.center_y) / self.range_y))
        return dx, dy


class Joystick:
    """Wraps a pygame joystick (or a test fake with the same three methods)."""

    def __init__(self, device):
        self.device = device

    def axes(self):
        return self.device.get_axis(0), self.device.get_axis(1)

    def fire_down(self):
        return bool(self.device.get_button(0))

    def name(self):
        try:
            return self.device.get_name()
        except Exception:
            return "?"


_joy = None            # detected Joystick (cached)
_cal = Calibration()   # active calibration (runtime-only, no cfg key)
_cursor = [640, 384]   # software cursor position (joystick mode)
_screen = (1024, 768)


def detect():
    """FUN_583d_0005 detect: init the stick and wrap it; None if absent."""
    global _joy
    if _joy is None:
        try:
            pygame.joystick.init()
            if pygame.joystick.get_count() > 0:
                _joy = Joystick(pygame.joystick.Joystick(0))
                _joy.device.init()
        except Exception:
            _joy = None
    return _joy


def set_pointer_mode(mode):
    global POINTER
    POINTER = str(mode or "Mouse")


def active():
    """Joystick pointer path is live (mode + a detected, calibrated stick)."""
    return (POINTER == "Joystick" and _joy is not None
            and _cal.present)


def set_calibration(cal):
    global _cal
    _cal = cal
    if not cal.present:
        return
    # Reset the cursor to screen center on a fresh calibration, matching the
    # binary's recenter-on-calibration behavior (FUN_54e7_0575 warp).
    global _cursor
    _cursor = [_screen[0] // 2, _screen[1] // 2]


def advance_pointer():
    """FUN_54e7_0213 poll: move the software cursor by the deflected axis
    reading, clamped to the screen.  One call per frame, at the draw site."""
    if not active():
        return
    dx, dy = _cal.deflect(*_joy.axes())
    _cursor[0] = max(0, min(_screen[0] - 1, _cursor[0] + dx * PX_PER_POLL))
    _cursor[1] = max(0, min(_screen[1] - 1, _cursor[1] + dy * PX_PER_POLL))


def peek_pointer_pos():
    """Position the drawn cursor / hit-tests should use (advance first)."""
    if active():
        return _cursor[0], _cursor[1]
    return pygame.mouse.get_pos()


def set_device(joy):
    """Inject a Joystick (test seam; the module otherwise auto-detects)."""
    global _joy
    _joy = joy


def set_screen_size(size):
    global _screen
    _screen = size


def reset_for_tests():
    """Reset module state (test seam)."""
    global _joy, _cal, _cursor, POINTER, _screen
    _joy = None
    _cal = Calibration()
    _cursor = [640, 384]
    _screen = (1024, 768)
    POINTER = "Mouse"
