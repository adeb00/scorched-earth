"""Screen protocol for the mouse-driven out-of-game UI.

main.py drives a STACK of screens.  Each screen:
  - handle(event) -> None, or an action string the driver acts on
        ('pop', 'push:sound', 'start_game', 'shop_done', ...).
        The convention for opening a submenu screen is 'push:<name>'.
        A panel screen returns 'pop' on Done/Esc/click-outside.
  - update(dt)    -> advance any animation/timers (no-op for static panels).
  - draw(surf)    -> render onto the logical surface, dimming/overlaying the
        background as appropriate (a modal panel dims behind itself).

The action string is a thin contract; the driver (main.py) owns stack
push/pop and any data hand-off.  Screens never call back into main directly.
"""


class Screen:
    """Base screen.  Subclasses override handle/update/draw.

    `opaque` tells the driver whether the screens beneath need redrawing first:
    a full-bleed screen (Main Menu) is opaque; a modal dialog is not (it dims
    whatever is under it).
    """

    opaque = True

    def handle(self, event):
        """Process one pygame event.  Return None or an action string."""
        return None

    def update(self, dt):
        """Advance time-based state.  dt is seconds since last frame."""
        return None

    def draw(self, surf):
        """Render onto the logical surface `surf`."""
        return None
