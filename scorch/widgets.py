"""Mouse-driven widget / dialog engine.

Mirrors the recovered 4f19 dialog framework (catalog 17 section 2): a panel is a
box of widgets, drawn each frame, hit-tested on click, with `~`-accelerator keys,
Enter = default, Esc = cancel.  Widget types map to the recovered constructor
tags: Button(0), Label(1), Spinner(2), Selector/Toggle(5/8), TextField(2-edit),
Slider(6), IconStrip(4).  A software-style arrow cursor is drawn over everything.
"""
import pygame

# palette-ish UI colors (Borland-dialog gray look)
# Dialog/shop DESKTOP clear color.  The real Scorch dialog desktop is GREY, not
# the dark blue this was (the user reported the shop/dialog backdrop blue from the
# real game).  RGB is byte-recovered: the engine's general-purpose UI grey is DAC
# idx 0x96 = (0x32,0x32,0x32) 6-bit -> (200,200,200) 8-bit, written at boot in
# FUN_33a1_001d.c:118 `FUN_556b_0005(0x96,0x32,0x32,0x32)`.  RECONSTRUCTED: that
# 0x96 is specifically the dialog-DESKTOP index is not provable from the available
# decompiles (the 4f19 framework's full-screen clear is in FUN_400b_08ba, which
# disassembles to bad-instruction garbage); the desktop-clear index is BLOCKED.
# A faithful DOS grey from this binary is used, distinct from the (170,170,170)
# panel so the panel reads against it.
C_BG = (200, 200, 200)
C_PANEL = (170, 170, 170)
C_PANEL_HI = (210, 210, 210)
C_PANEL_LO = (110, 110, 110)
C_TEXT = (0, 0, 0)
C_TEXT_LT = (255, 255, 255)
# Accelerator hot-letter color.  RE (FACT): the real game draws the `~`-marked
# letter in the dotext SECONDARY color DAT_5f38_f2d8, set once at boot to palette
# index 0xa1 (FUN_33a1_001d.c:121 `FUN_5589_0679(0xa1)`).  DAC index 0xa1 is
# written 6-bit (10,63,63) at FUN_33a1_001d.c:120 -> 8-bit (40,252,252), bright
# cyan.  (Was (200,0,0) red, which the binary never uses for accelerators.)
C_ACCEL = (40, 252, 252)
C_SEL = (0, 0, 160)
C_BTN = (0, 0, 150)
C_FIELD = (255, 255, 255)

_fonts = {}


def font(size=15, bold=False):
    key = (size, bold)
    if key not in _fonts:
        _fonts[key] = pygame.font.SysFont("consolas,couriernew,monospace", size, bold=bold)
    return _fonts[key]


def _draw_accel_text(surf, text, x, y, color=C_TEXT, fnt=None):
    """Render a label, drawing the char after '~' underlined/red (accelerator)."""
    fnt = fnt or font()
    cx = x
    i = 0
    while i < len(text):
        ch = text[i]
        if ch == "~" and i + 1 < len(text):
            nxt = text[i + 1]
            r = fnt.render(nxt, True, C_ACCEL)
            surf.blit(r, (cx, y))
            pygame.draw.line(surf, C_ACCEL, (cx, y + r.get_height() - 2),
                             (cx + r.get_width(), y + r.get_height() - 2))
            cx += r.get_width()
            i += 2
        else:
            r = fnt.render(ch, True, color)
            surf.blit(r, (cx, y))
            cx += r.get_width()
            i += 1
    return cx


def accel_of(label):
    j = label.find("~")
    if 0 <= j < len(label) - 1:
        return label[j + 1].lower()
    return None


def plain(label):
    return label.replace("~", "")


class Widget:
    def __init__(self, x, y, w, h, label="", action=None):
        self.rect = pygame.Rect(x, y, w, h)
        self.label = label
        self.action = action
        self.accel = accel_of(label)
        self.enabled = True

    def hit(self, pos):
        return self.enabled and self.rect.collidepoint(pos)

    def on_click(self, pos, button):
        return self.action            # default: fire the action

    def on_accel(self):
        return self.action

    def draw(self, surf, focused=False):
        pass


class Label(Widget):
    """Tag-1 static text.  Per SCREENS.md s0.1 NOTE: the tag-1 constructor
    (FUN_4f19_2a9b) is also used for CLICKABLE controls (Shop Inventory/Update/
    Done, Hardware spinner prompts) when a non-0xffff field-id/callback is
    passed.  So a Label takes an OPTIONAL action + accelerator: with action it
    behaves as a flat (borderless) button; without, it is pure static text and
    is not focusable/clickable.
    """

    def __init__(self, x, y, label, color=C_TEXT, size=15, bold=False, action=None):
        # measure so a clickable label still hit-tests over its glyphs
        fnt = font(size, bold)
        super().__init__(x, y, fnt.size(plain(label))[0] + 4, fnt.get_height(), label, action)
        self.color = color
        self.size = size
        self.bold = bold

    @property
    def clickable(self):
        return self.action is not None

    def hit(self, pos):
        return self.clickable and self.enabled and self.rect.collidepoint(pos)

    def on_click(self, pos, button):
        return self.action            # None for a pure label

    def on_accel(self):
        return self.action

    def draw(self, surf, focused=False):
        col = C_SEL if (self.clickable and focused) else self.color
        _draw_accel_text(surf, self.label, self.rect.x, self.rect.y, col, font(self.size, self.bold))


class Button(Widget):
    def __init__(self, x, y, label, action, w=None, default=False):
        fnt = font(15, bold=True)
        ww = w or fnt.size(plain(label))[0] + 18
        super().__init__(x, y, ww, 22, label, action)
        self.default = default

    def draw(self, surf, focused=False):
        r = self.rect
        col = C_PANEL_HI if focused else C_PANEL
        pygame.draw.rect(surf, col, r)
        pygame.draw.line(surf, C_PANEL_HI, r.topleft, r.topright)
        pygame.draw.line(surf, C_PANEL_HI, r.topleft, r.bottomleft)
        pygame.draw.line(surf, C_PANEL_LO, r.bottomleft, r.bottomright)
        pygame.draw.line(surf, C_PANEL_LO, r.topright, r.bottomright)
        if self.default:
            pygame.draw.rect(surf, (0, 0, 0), r, 1)
        tw = font(15, bold=True).size(plain(self.label))[0]
        _draw_accel_text(surf, self.label, r.centerx - tw // 2, r.y + 3, C_TEXT, font(15, bold=True))


class Spinner(Widget):
    """label: value  with < > click zones (left/right click or arrows)."""

    def __init__(self, x, y, label, get, set_, lo, hi, step=1, fmt=str, w=260):
        super().__init__(x, y, w, 20, label)
        self.get, self.set = get, set_
        self.lo, self.hi, self.step = lo, hi, step
        self.fmt = fmt

    def _clamp(self, v):
        return max(self.lo, min(self.hi, v))

    def adjust(self, d):
        self.set(self._clamp(self.get() + d * self.step))

    def on_click(self, pos, button):
        # right portion is "<value>"; click left of center decrements
        if button == 3:
            self.adjust(-1)
        elif pos[0] > self.rect.centerx:
            self.adjust(1)
        else:
            self.adjust(-1)
        return None

    def on_accel(self):
        self.adjust(1)
        return None

    def draw(self, surf, focused=False):
        r = self.rect
        if focused:
            pygame.draw.rect(surf, C_PANEL_HI, r)
        cx = _draw_accel_text(surf, self.label, r.x, r.y, C_TEXT)
        val = f"  < {self.fmt(self.get())} >"
        surf.blit(font().render(val, True, C_SEL), (r.x + 150, r.y))


class Selector(Widget):
    """label: OPTION  - left-click next, right-click prev."""

    def __init__(self, x, y, label, options, get_idx, set_idx, w=300):
        super().__init__(x, y, w, 20, label)
        self.options = options
        self.get_idx, self.set_idx = get_idx, set_idx

    def cycle(self, d):
        self.set_idx((self.get_idx() + d) % len(self.options))

    def on_click(self, pos, button):
        self.cycle(-1 if button == 3 else 1)
        return None

    def on_accel(self):
        self.cycle(1)
        return None

    def draw(self, surf, focused=False):
        r = self.rect
        if focused:
            pygame.draw.rect(surf, C_PANEL_HI, r)
        _draw_accel_text(surf, self.label, r.x, r.y, C_TEXT)
        val = self.options[self.get_idx() % len(self.options)]
        surf.blit(font().render(f"< {val} >", True, C_SEL), (r.x + 150, r.y))


class Toggle(Widget):
    def __init__(self, x, y, label, get, set_, w=300):
        super().__init__(x, y, w, 20, label)
        self.get, self.set = get, set_

    def on_click(self, pos, button):
        self.set(not self.get())
        return None

    def on_accel(self):
        self.set(not self.get())
        return None

    def draw(self, surf, focused=False):
        r = self.rect
        box = pygame.Rect(r.x, r.y + 2, 14, 14)
        pygame.draw.rect(surf, C_FIELD, box)
        pygame.draw.rect(surf, C_TEXT, box, 1)
        if self.get():
            pygame.draw.line(surf, C_TEXT, (box.x + 2, box.y + 7), (box.x + 6, box.y + 11), 2)
            pygame.draw.line(surf, C_TEXT, (box.x + 6, box.y + 11), (box.x + 12, box.y + 2), 2)
        _draw_accel_text(surf, self.label, r.x + 20, r.y, C_TEXT_LT if focused else C_TEXT)


class TextField(Widget):
    def __init__(self, x, y, label, get, set_, maxlen=12, w=240, label_w=60):
        super().__init__(x, y, w, 22, label)
        self.get, self.set = get, set_
        self.maxlen = maxlen
        self.label_w = label_w          # px reserved for the label before the box
        self.editing = False

    def on_click(self, pos, button):
        self.editing = True
        return "focus_text"

    def on_text_key(self, event):
        if event.key == pygame.K_BACKSPACE:
            self.set(self.get()[:-1])
        elif event.key in (pygame.K_RETURN, pygame.K_TAB, pygame.K_ESCAPE):
            self.editing = False
        elif event.unicode and event.unicode.isprintable() and len(self.get()) < self.maxlen:
            self.set(self.get() + event.unicode)

    def draw(self, surf, focused=False):
        r = self.rect
        _draw_accel_text(surf, self.label, r.x, r.y + 2, C_TEXT)
        box = pygame.Rect(r.x + self.label_w, r.y, r.w - self.label_w, r.h)
        pygame.draw.rect(surf, C_FIELD, box)
        pygame.draw.rect(surf, C_TEXT, box, 1)
        txt = self.get() + ("_" if self.editing else "")
        surf.blit(font().render(txt, True, C_TEXT), (box.x + 4, box.y + 3))


class IconStrip(Widget):
    """Row of selectable cells (tank-icon strip / weapon array)."""

    def __init__(self, x, y, cells, get_idx, set_idx, cell=34, draw_cell=None):
        super().__init__(x, y, cell * len(cells), cell, "")
        self.cells = cells
        self.get_idx, self.set_idx = get_idx, set_idx
        self.cell = cell
        self.draw_cell = draw_cell

    def on_click(self, pos, button):
        i = (pos[0] - self.rect.x) // self.cell
        if 0 <= i < len(self.cells):
            self.set_idx(i)
        return None

    def draw(self, surf, focused=False):
        for i, c in enumerate(self.cells):
            cx = self.rect.x + i * self.cell
            box = pygame.Rect(cx, self.rect.y, self.cell - 2, self.cell - 2)
            pygame.draw.rect(surf, C_PANEL, box)
            pygame.draw.rect(surf, C_SEL if i == self.get_idx() else C_PANEL_LO, box,
                             2 if i == self.get_idx() else 1)
            if self.draw_cell:
                self.draw_cell(surf, box, i, c)


class Slider(Widget):
    """Tag-6 value-array slider (FUN_4f19_3dfa builder / FUN_4f19_3ffd drag).

    Holds a discrete value list; the thumb snaps to ticks.  Click left/right of
    the thumb steps one tick (left mouse / drag) or back (right mouse); dragging
    snaps to the nearest tick.  Binds to the real value via get/set; the widget
    finds the nearest tick index for the current value on draw.
    """

    def __init__(self, x, y, label, values, get, set_, w=240, fmt=str):
        super().__init__(x, y, w, 30, label)
        self.values = list(values)
        self.get, self.set = get, set_
        self.fmt = fmt
        self.track_x = x + 8
        self.track_w = w - 16
        self.dragging = False

    def _cur_index(self):
        v = self.get()
        # nearest tick to the current value
        return min(range(len(self.values)), key=lambda i: abs(self.values[i] - v))

    def _set_index(self, i):
        i = max(0, min(len(self.values) - 1, i))
        self.set(self.values[i])

    def _x_to_index(self, x):
        if self.track_w <= 0 or len(self.values) <= 1:
            return 0
        frac = (x - self.track_x) / self.track_w
        return int(round(frac * (len(self.values) - 1)))

    def _thumb_x(self):
        if len(self.values) <= 1:
            return self.track_x
        return self.track_x + int(self.track_w * self._cur_index() / (len(self.values) - 1))

    def on_click(self, pos, button):
        if button == 3:
            self._set_index(self._cur_index() - 1)
            return None
        tx = self._thumb_x()
        if abs(pos[0] - tx) <= 6:
            self.dragging = True                 # grab the thumb
        else:
            self._set_index(self._x_to_index(pos[0]))   # jump to clicked tick
        return None

    def on_drag(self, pos):
        if self.dragging:
            self._set_index(self._x_to_index(pos[0]))

    def on_release(self):
        self.dragging = False

    def on_accel(self):
        self._set_index(self._cur_index() + 1)
        return None

    def draw(self, surf, focused=False):
        r = self.rect
        _draw_accel_text(surf, self.label, r.x, r.y, C_TEXT_LT if focused else C_TEXT)
        ty = r.y + 20
        pygame.draw.line(surf, C_PANEL_LO, (self.track_x, ty),
                         (self.track_x + self.track_w, ty), 2)
        # ticks
        n = len(self.values)
        if n > 1:
            for i in range(n):
                tx = self.track_x + int(self.track_w * i / (n - 1))
                pygame.draw.line(surf, C_PANEL_LO, (tx, ty - 2), (tx, ty + 2), 1)
        tx = self._thumb_x()
        thumb = pygame.Rect(tx - 4, ty - 6, 8, 12)
        pygame.draw.rect(surf, C_PANEL_HI if focused else C_PANEL, thumb)
        pygame.draw.rect(surf, C_TEXT, thumb, 1)
        val = self.fmt(self.get())
        surf.blit(font().render(str(val), True, C_SEL), (self.track_x + self.track_w + 8, r.y))


class RadioGroup(Widget):
    """Tag-8 multi-cell selector (FUN_4f19_3a81; hit-test FUN_4f19_4a2a).

    A column (or grid) of mutually-exclusive cells, each with its own
    `~`-accelerator from its label.  Exactly one is selected; click a cell or
    press its accel to select it.  Binds to an index via get_idx/set_idx.
    Labels keep the `~` marker so the hot letter renders underlined.
    """

    def __init__(self, x, y, labels, get_idx, set_idx, cols=1, cell_w=150, cell_h=20):
        rows = (len(labels) + cols - 1) // cols
        super().__init__(x, y, cell_w * cols, cell_h * rows, "")
        self.labels = list(labels)
        self.get_idx, self.set_idx = get_idx, set_idx
        self.cols = cols
        self.cell_w, self.cell_h = cell_w, cell_h
        self.cell_accels = [accel_of(l) for l in self.labels]

    def _cell_rect(self, i):
        col = i % self.cols
        row = i // self.cols
        return pygame.Rect(self.rect.x + col * self.cell_w,
                           self.rect.y + row * self.cell_h, self.cell_w, self.cell_h)

    def hit(self, pos):
        return self.enabled and self.rect.collidepoint(pos)

    def on_click(self, pos, button):
        for i in range(len(self.labels)):
            if self._cell_rect(i).collidepoint(pos):
                self.set_idx(i)
                break
        return None

    def accel_hit(self, ch):
        """A tag-8 group matches its per-cell key list (SCREENS.md s0.2)."""
        for i, a in enumerate(self.cell_accels):
            if a == ch:
                self.set_idx(i)
                return True
        return False

    def draw(self, surf, focused=False):
        for i, lbl in enumerate(self.labels):
            cr = self._cell_rect(i)
            sel = (i == self.get_idx())
            # radio bullet
            cy = cr.y + cr.h // 2
            pygame.draw.circle(surf, C_FIELD, (cr.x + 7, cy), 6)
            pygame.draw.circle(surf, C_TEXT, (cr.x + 7, cy), 6, 1)
            if sel:
                pygame.draw.circle(surf, C_TEXT, (cr.x + 7, cy), 3)
            _draw_accel_text(surf, lbl, cr.x + 18, cr.y + 1, C_TEXT)


class Frame(Widget):
    """Tag-0xA titled group-box (FUN_4f19_333b).  Used as a plain bordered group,
    and (Simultaneous 6-key block, SCREENS.md s3.1) as a single-keypress capture
    cell: when `capture` is set, clicking it arms capture and the next KEYDOWN is
    stored via set_key.
    """

    def __init__(self, x, y, w, h, title="", capture=False, get_key=None, set_key=None):
        super().__init__(x, y, w, h, title)
        self.title = title
        self.capture = capture
        self.get_key, self.set_key = get_key, set_key
        self.arming = False

    def hit(self, pos):
        return self.capture and self.enabled and self.rect.collidepoint(pos)

    def on_click(self, pos, button):
        if self.capture:
            self.arming = True
            return "capture_key"
        return None

    def take_key(self, event):
        if self.set_key:
            self.set_key(event.unicode.upper() if event.unicode else event.key)
        self.arming = False

    def draw(self, surf, focused=False):
        r = self.rect
        pygame.draw.rect(surf, C_PANEL_LO if not self.arming else C_SEL, r, 1)
        if self.title:
            t = font(13).render(plain(self.title), True, C_TEXT)
            surf.fill(C_PANEL, (r.x + 6, r.y - 7, t.get_width() + 4, 12))
            surf.blit(t, (r.x + 8, r.y - 7))
        if self.capture:
            keytxt = str(self.get_key()) if self.get_key else ""
            if self.arming:
                keytxt = "press a key..."
            kr = font(13).render(keytxt, True, C_SEL)
            surf.blit(kr, (r.centerx - kr.get_width() // 2, r.centery - 6))


class Panel:
    """A titled window of widgets with mouse + accelerator + Enter/Esc handling.
    Returns an action string from handle() when a Button is clicked or Esc/Enter."""

    def __init__(self, x, y, w, h, title="", no_cancel=False, cancel_action="back"):
        self.rect = pygame.Rect(x, y, w, h)
        self.title = title
        self.widgets = []
        self.focus = 0
        self.text_widget = None
        # dialog[5] flag (SCREENS.md s0.2): nonzero => Esc and click-outside do
        # NOT dismiss (Tank Control Panel, Tank Init, in-round Inventory).
        self.no_cancel = no_cancel
        self.cancel_action = cancel_action
        self.default_widget = None       # Enter (0x0D) activates this (tag-0 default button)
        self.capture_widget = None       # a Frame currently arming a key-capture

    def add(self, widget):
        self.widgets.append(widget)
        if isinstance(widget, Button) and widget.default:
            self.default_widget = widget
        return widget

    def _focusables(self):
        out = []
        for w in self.widgets:
            if isinstance(w, Label) and not w.clickable:
                continue                 # pure static text is not focusable
            if isinstance(w, Frame) and not w.capture:
                continue                 # decorative group-box
            out.append(w)
        return out

    def _resolve(self, act, w):
        """Route the special focus_text / capture_key sentinels; else pass act up."""
        if act == "focus_text":
            self.text_widget = w
            return None
        if act == "capture_key":
            self.capture_widget = w
            return None
        return act

    def handle(self, e):
        # text-field line editor owns the keyboard while editing (FUN_4f19_43c2)
        if self.text_widget and self.text_widget.editing and e.type == pygame.KEYDOWN:
            self.text_widget.on_text_key(e)
            if not self.text_widget.editing:
                self.text_widget = None
            return None
        # Frame key-capture (Simultaneous 6-key block): next KEYDOWN is the key
        if self.capture_widget and e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                self.capture_widget.arming = False
            else:
                self.capture_widget.take_key(e)
            self.capture_widget = None
            return None

        if e.type == pygame.MOUSEBUTTONDOWN:
            for w in self.widgets:
                if w.hit(e.pos):
                    # focus the widget that was clicked
                    fs = self._focusables()
                    if w in fs:
                        self.focus = fs.index(w)
                    return self._resolve(w.on_click(e.pos, e.button), w)
            # click outside any widget: cancel iff outside the panel and cancel allowed
            if not self.rect.collidepoint(e.pos) and not self.no_cancel:
                return self.cancel_action
            return None
        if e.type == pygame.MOUSEMOTION:
            for w in self.widgets:
                if isinstance(w, Slider) and w.dragging:
                    w.on_drag(e.pos)
            return None
        if e.type == pygame.MOUSEBUTTONUP:
            for w in self.widgets:
                if isinstance(w, Slider):
                    w.on_release()
            return None
        if e.type == pygame.KEYDOWN:
            if e.key == pygame.K_ESCAPE:
                return None if self.no_cancel else self.cancel_action
            if e.key in (pygame.K_DOWN, pygame.K_TAB):
                self.focus = (self.focus + 1) % max(1, len(self._focusables()))
                return None
            if e.key == pygame.K_UP:
                self.focus = (self.focus - 1) % max(1, len(self._focusables()))
                return None
            # Enter (0x0D) = activate the default button (SCREENS.md s0.2)
            if e.key == pygame.K_RETURN and self.default_widget is not None:
                return self._resolve(self.default_widget.on_accel(), self.default_widget)
            if e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_LEFT, pygame.K_RIGHT):
                fs = self._focusables()
                if fs:
                    w = fs[self.focus % len(fs)]
                    # left/right step value widgets (right mouse == prev, left == next)
                    if e.key in (pygame.K_LEFT, pygame.K_RIGHT):
                        d = 1 if e.key == pygame.K_RIGHT else -1
                        if isinstance(w, Spinner):
                            w.adjust(d); return None
                        if isinstance(w, Selector):
                            w.cycle(d); return None
                        if isinstance(w, Slider):
                            w._set_index(w._cur_index() + d); return None
                        if isinstance(w, RadioGroup):
                            w.set_idx((w.get_idx() + d) % len(w.labels)); return None
                    return self._resolve(w.on_accel(), w)
                return None
            # accelerator match: clickable labels/buttons/toggles + tag-8 cell key lists
            ch = e.unicode.lower() if e.unicode else None
            if ch:
                for w in self.widgets:
                    if isinstance(w, RadioGroup) and w.enabled and w.accel_hit(ch):
                        return None
                    if w.accel == ch and w.enabled:
                        return self._resolve(w.on_accel(), w)
        return None

    def draw(self, surf, dim_bg=True):
        if dim_bg:
            ov = pygame.Surface(surf.get_size())
            ov.set_alpha(140)
            ov.fill((0, 0, 0))
            surf.blit(ov, (0, 0))
        pygame.draw.rect(surf, C_PANEL, self.rect)
        pygame.draw.rect(surf, C_PANEL_HI, self.rect, 1)
        pygame.draw.line(surf, C_PANEL_LO, self.rect.bottomleft, self.rect.bottomright, 2)
        pygame.draw.line(surf, C_PANEL_LO, self.rect.topright, self.rect.bottomright, 2)
        if self.title:
            bar = pygame.Rect(self.rect.x, self.rect.y, self.rect.w, 20)
            pygame.draw.rect(surf, C_SEL, bar)
            t = font(15, bold=True).render(self.title, True, C_TEXT_LT)
            surf.blit(t, (bar.centerx - t.get_width() // 2, bar.y + 2))
        fs = self._focusables()
        for w in self.widgets:
            focused = fs and w is fs[self.focus % len(fs)]
            w.draw(surf, focused)


_CURSOR_CACHE = None       # (surface, hotspot); built once -- geometry is constant


def draw_cursor(surf):
    """Software arrow cursor at the mouse position (the 54e7 pointer).

    Blits the BYTE-EXACT extracted arrow (sprites.CURSOR_POINTS, the 28 (dx,dy)
    triplets from FUN_54e7_06c0 @ file 0x55d80+0x703a) rather than an ad-hoc
    polygon, so the one authentic cursor sprite is the single source for the
    pointer everywhere it is drawn.  Built once and cached (the shape is fixed)."""
    global _CURSOR_CACHE
    if _CURSOR_CACHE is None:
        from . import sprites
        _CURSOR_CACHE = sprites.get_cursor((255, 255, 255), scale=1)
    cur, hot = _CURSOR_CACHE
    # POINTER=Joystick: the software cursor moves from the calibrated stick
    # (joystick.advance_pointer, FUN_54e7_0213 poll-then-redraw); hit-tests in
    # ingame read peek_pointer_pos() so they track the drawn cursor.
    from . import joystick
    joystick.set_screen_size(surf.get_size())
    if joystick.active():
        joystick.advance_pointer()
        x, y = joystick.peek_pointer_pos()
    else:
        x, y = pygame.mouse.get_pos()     # SCALED surfaces report logical coords already
    surf.blit(cur, (x - hot[0], y - hot[1]))
