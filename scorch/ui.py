"""Menus, shop, rankings, and human in-game input.

Mirrors the main-menu / config screen (FUN_44ed_1870), the interactive shop
(FUN_1dbc_1aa8 buy / FUN_40f5_* sell), and the rankings screen (FUN_3cc4_0983).
Keyboard-driven.
"""
import pygame

from . import constants as C
from . import weapons

AI_TYPE_NAMES = ["Human", "Moron", "Shooter", "Poolshark", "Tosser",
                 "Chooser", "Spoiler", "Cyborg", "Unknown"]
SCORING_NAMES = ["BASIC", "STANDARD", "GREEDY"]
TEAM_NAMES = ["NONE", "STANDARD", "CORPORATE", "VICIOUS"]
PLAYMODE_NAMES = ["SEQUENTIAL", "SYNCHRONOUS", "SIMULTANEOUS"]


class MainMenu:
    """Config + player-setup screen.  Returns (player_specs) on START."""

    def __init__(self, cfg, w, h):
        self.cfg = cfg
        self.w, self.h = w, h
        self.num_players = max(2, cfg.MAXPLAYERS)
        # default roster: P1 human, rest Spoiler
        self.types = [0] + [6] * 9
        self.sel = 0
        self.start = False
        self.quit = False
        self.font = pygame.font.SysFont("consolas,couriernew,monospace", 18)
        self.big = pygame.font.SysFont("consolas,couriernew,monospace", 34, bold=True)
        self._rebuild_rows()

    def _rebuild_rows(self):
        rows = [("players", "Players", lambda d: self._chg_players(d))]
        for i in range(self.num_players):
            rows.append((f"ptype{i}", f"  Player {i + 1}", self._chg_type(i)))
        rows += [
            ("rounds", "Rounds", lambda d: self._set("MAXROUNDS", d, 1, 1000)),
            ("cash", "Cash at Start", lambda d: self._set("INITIAL_CASH", d * 1000, 0, 1000000)),
            ("scoring", "Scoring", lambda d: self._cycle_enum("SCORING", SCORING_NAMES, d)),
            ("teams", "Teams", lambda d: self._cycle_enum("TEAM_MODE", TEAM_NAMES, d)),
            ("mode", "Play Mode", lambda d: self._cycle_enum("PLAY_MODE", PLAYMODE_NAMES, d)),
            ("gravity", "Gravity x100", lambda d: self._set_f("GRAVITY", d * 0.05, 0.05, 10.0)),
            ("wind", "Max Wind", lambda d: self._set("MAX_WIND", d * 25, 0, 500)),
            ("visc", "Air Viscosity", lambda d: self._set("AIR_VISCOSITY", d, 0, 20)),
            ("start", "START GAME", None),
            ("quit", "Quit", None),
        ]
        self.rows = rows
        self.sel = min(self.sel, len(rows) - 1)

    def _chg_players(self, d):
        self.num_players = max(2, min(10, self.num_players + d))
        self.cfg.MAXPLAYERS = self.num_players
        self._rebuild_rows()

    def _chg_type(self, i):
        def f(d):
            self.types[i] = (self.types[i] + d) % len(AI_TYPE_NAMES)
        return f

    def _set(self, key, d, lo, hi):
        setattr(self.cfg, key, max(lo, min(hi, getattr(self.cfg, key) + d)))

    def _set_f(self, key, d, lo, hi):
        setattr(self.cfg, key, round(max(lo, min(hi, getattr(self.cfg, key) + d)), 2))

    def _cycle_enum(self, key, names, d):
        cur = names.index(getattr(self.cfg, key).upper()) if getattr(self.cfg, key).upper() in names else 0
        setattr(self.cfg, key, names[(cur + d) % len(names)])

    def handle(self, e):
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_UP, pygame.K_w):
            self.sel = (self.sel - 1) % len(self.rows)
        elif e.key in (pygame.K_DOWN, pygame.K_s):
            self.sel = (self.sel + 1) % len(self.rows)
        elif e.key in (pygame.K_LEFT, pygame.K_a):
            self._activate(-1)
        elif e.key in (pygame.K_RIGHT, pygame.K_d):
            self._activate(1)
        elif e.key in (pygame.K_RETURN, pygame.K_SPACE):
            self._activate(0)

    def _activate(self, d):
        key = self.rows[self.sel][0]
        if key == "start":
            if d == 0:
                self.start = True
            return
        if key == "quit":
            if d == 0:
                self.quit = True
            return
        if d == 0:
            d = 1
        self.rows[self.sel][2](d)

    def build_players(self):
        specs = []
        for i in range(self.num_players):
            t = self.types[i]
            team = (i % 2) + 1 if self.cfg.team_mode != C.TEAM_NONE else 0
            specs.append((f"P{i + 1}", t, team))
        return specs

    def draw(self, surf):
        surf.fill((10, 12, 30))
        title = self.big.render("SCORCHED  EARTH", True, (255, 210, 80))
        surf.blit(title, (self.w // 2 - title.get_width() // 2, 18))
        sub = self.font.render("Python port - true to the v1.5 reverse-engineering", True, (170, 170, 200))
        surf.blit(sub, (self.w // 2 - sub.get_width() // 2, 60))
        y = 96
        for i, (key, label, _) in enumerate(self.rows):
            val = self._value_str(key)
            selc = (255, 255, 120) if i == self.sel else (210, 210, 210)
            txt = f"{label:<16} {val}" if val else label
            r = self.font.render(("> " if i == self.sel else "  ") + txt, True, selc)
            surf.blit(r, (self.w // 2 - 200, y))
            y += 22
        hint = self.font.render("Up/Down select   Left/Right change   Enter activate   F11 fullscreen",
                                True, (150, 150, 170))
        surf.blit(hint, (self.w // 2 - hint.get_width() // 2, self.h - 28))

    def _value_str(self, key):
        if key == "players":
            return str(self.num_players)
        if key.startswith("ptype"):
            i = int(key[5:])
            return AI_TYPE_NAMES[self.types[i]]
        if key == "rounds":
            return str(self.cfg.MAXROUNDS)
        if key == "cash":
            return f"${self.cfg.INITIAL_CASH}"
        if key == "scoring":
            return self.cfg.SCORING
        if key == "teams":
            return self.cfg.TEAM_MODE
        if key == "mode":
            return self.cfg.PLAY_MODE
        if key == "gravity":
            return f"{self.cfg.GRAVITY:.2f}"
        if key == "wind":
            return str(self.cfg.MAX_WIND)
        if key == "visc":
            return str(self.cfg.AIR_VISCOSITY)
        return ""


class HumanController:
    """In-game aim/fire input for the active human tank (caseD_1e human arm)."""

    @staticmethod
    def update_continuous(state, keys, dt=1 / 60.0):
        """Slow, gently-accelerating power/angle change while a key is held
        (the original ramps from a slow tap-rate up to a faster hold-rate)."""
        t = state.current_shooter
        if not t:
            return
        hold = getattr(state, "_aim_hold", None)
        if hold is None:
            hold = state._aim_hold = {"a": 0.0, "p": 0.0, "af": 0.0, "pf": 0.0}
        left = keys[pygame.K_LEFT] or keys[pygame.K_a]
        right = keys[pygame.K_RIGHT] or keys[pygame.K_d]
        up = keys[pygame.K_UP] or keys[pygame.K_w]
        down = keys[pygame.K_DOWN] or keys[pygame.K_s]

        # A single tap is the KEYDOWN +1 in handle(); update_continuous is ONLY the
        # hold-repeat ramp, so it MUST contribute nothing until the key is held past
        # the initial repeat delay.  Without the gate a brief tap (physically several
        # frames) double-counts: +1 from handle plus the ramp's whole unit once the
        # accumulator crosses 1.  REPEAT_DELAY is the keyboard auto-repeat initial
        # delay (RECONSTRUCTED wall-clock; the binary's pacing is BLOCKED MIPS-adaptive).
        REPEAT_DELAY = 0.22
        if left or right:
            hold["a"] += dt
            if hold["a"] >= REPEAT_DELAY:
                rate = min(55.0, 6.0 + (hold["a"] - REPEAT_DELAY) * 35.0)   # deg/sec
                hold["af"] += rate * dt * (1 if left else -1)
                whole = int(hold["af"]); hold["af"] -= whole
                t.angle = max(0, min(180, t.angle + whole))
        else:
            hold["a"] = hold["af"] = 0.0
        if up or down:
            hold["p"] += dt
            if hold["p"] >= REPEAT_DELAY:
                rate = min(350.0, 25.0 + (hold["p"] - REPEAT_DELAY) * 220.0)  # power/sec
                hold["pf"] += rate * dt * (1 if up else -1)
                whole = int(hold["pf"]); hold["pf"] -= whole
                t.power = max(0, min(1000, t.power + whole))
        else:
            hold["p"] = hold["pf"] = 0.0

    @staticmethod
    def handle(state, e):
        t = state.current_shooter
        if not t or e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_SPACE, pygame.K_RETURN):
            state.fire()
        elif e.key in (pygame.K_LEFT, pygame.K_a):    # tap = +1 deg (hold ramps via
            t.angle = max(0, min(180, t.angle + 1))   #   update_continuous); matches the
        elif e.key in (pygame.K_RIGHT, pygame.K_d):   #   original's 1-unit tap + hold-repeat.
            t.angle = max(0, min(180, t.angle - 1))   #   left/right convention follows the ramp.
        elif e.key in (pygame.K_UP, pygame.K_w):      # tap = +1 power
            t.power = max(0, min(1000, t.power + 1))
        elif e.key in (pygame.K_DOWN, pygame.K_s):
            t.power = max(0, min(1000, t.power - 1))
        elif e.key == pygame.K_TAB or e.key == pygame.K_RIGHTBRACKET:
            HumanController._cycle_weapon(state, t, 1)
        elif e.key == pygame.K_LEFTBRACKET:
            HumanController._cycle_weapon(state, t, -1)
        elif e.key == pygame.K_p:
            t.parachute_deployed = not t.parachute_deployed
        elif e.key == pygame.K_b:
            HumanController._use_battery(t)
        elif e.key == pygame.K_MINUS:
            t.contact_trigger = not t.contact_trigger

    @staticmethod
    def _cycle_weapon(state, t, d):
        owned = [i for i in range(weapons.NUM_ITEMS)
                 if weapons.ITEMS[i].offensive and t.has_ammo(i)]
        if not owned:
            return
        if t.selected_weapon in owned:
            idx = owned.index(t.selected_weapon)
            t.selected_weapon = owned[(idx + d) % len(owned)]
        else:
            t.selected_weapon = owned[0]

    @staticmethod
    def _use_battery(t):
        if t.batteries > 0 and t.health < C.TANK_DEFAULT_HEALTH:
            t.inventory[weapons.SLOT_BATTERY] -= 1
            t.health = min(C.TANK_DEFAULT_HEALTH, t.health + 10)


class Shop:
    """Interactive buy/sell for one human tank between rounds."""

    def __init__(self, state, tank, w, h):
        self.state = state
        self.tank = tank
        self.w, self.h = w, h
        self.sel = 0
        self.done = False
        self.font = pygame.font.SysFont("consolas,couriernew,monospace", 15)
        self.big = pygame.font.SysFont("consolas,couriernew,monospace", 26, bold=True)
        self.items = [i for i in range(weapons.NUM_ITEMS) if state.economy.available[i]]

    def handle(self, e):
        if e.type != pygame.KEYDOWN:
            return
        if e.key in (pygame.K_UP, pygame.K_w):
            self.sel = (self.sel - 1) % len(self.items)
        elif e.key in (pygame.K_DOWN, pygame.K_s):
            self.sel = (self.sel + 1) % len(self.items)
        elif e.key in (pygame.K_RETURN, pygame.K_SPACE, pygame.K_b):
            self.state.economy.buy(self.tank, self.items[self.sel])
        elif e.key in (pygame.K_BACKSPACE, pygame.K_x):
            self.state.economy.sell(self.tank, self.items[self.sel], 1)
        elif e.key in (pygame.K_ESCAPE, pygame.K_TAB):
            self.done = True

    def draw(self, surf):
        surf.fill((12, 12, 28))
        title = self.big.render(f"SHOP - {self.tank.name}   Cash ${self.tank.cash}", True, (255, 220, 100))
        surf.blit(title, (20, 12))
        col_x = [20, 240, 320, 400, 470]
        hdr = ["Item", "Cost", "Bundle", "Owned", "Arms"]
        for x, hh in zip(col_x, hdr):
            surf.blit(self.font.render(hh, True, (180, 180, 200)), (x, 48))
        top = max(0, self.sel - 12)
        y = 70
        for vi in range(top, min(len(self.items), top + 24)):
            slot = self.items[vi]
            it = weapons.ITEMS[slot]
            price = self.state.economy.price[slot]
            owned = self.tank.inventory[slot]
            c = (255, 255, 120) if vi == self.sel else (200, 200, 200)
            row = [it.name, f"${price}", str(it.bundle), str(owned), str(it.arms)]
            for x, cell in zip(col_x, row):
                surf.blit(self.font.render(cell, True, c), (x, y))
            y += 16
        hint = self.font.render("Up/Down  Enter=Buy  X=Sell  Tab/Esc=Done", True, (160, 160, 180))
        surf.blit(hint, (20, self.h - 26))


def draw_rankings(surf, renderer, state, title="Player Rankings", rounds_left=None, quote=None):
    """Score/rankings panel rendered as the real 4f19 GREY BEVELED DIALOG (how
    FUN_3cc4_0983 interim / FUN_33a1_054a final build it via the 4f19 widget
    toolkit), NOT bare bright text on the terrain.  One `#N  Name  N wins  $Cash`
    row per player inside a centered raised-bevel grey panel, the title in dark text
    with red flanking bars, a "N rounds remain." line (interim only), and a dismiss
    button.  Panel chrome = widgets.C_PANEL/_HI/_LO (the recovered Borland dialog
    grey, widgets.py:22-25).

    `quote` = (text, author): the end-of-game WAR QUOTE that FUN_33a1_054a renders
    via FUN_269a_0001 above the final scoreboard (15-entry table, strings
    5b659..5bc5a, in talk.WAR_QUOTES).  Pass it on the game-over screen only; None on
    the interim rankings.  `rounds_left` (int) draws the rounds-remaining line
    (interim); None omits it (game end)."""
    import pygame as _pg
    from . import widgets as _w
    sfont = renderer.font
    bigfont = renderer.bigfont
    cx = state.w // 2

    ranked = state.ranking or sorted(state.tanks, key=lambda t: -t.score)

    # wrap the war quote (game end) to the panel width
    qlines = []
    if quote:
        qtext, qauthor = quote
        cur = ""
        for wd in str(qtext).split():
            if len(cur) + len(wd) + 1 > 48:
                qlines.append(cur)
                cur = wd
            else:
                cur = (cur + " " + wd).strip()
        if cur:
            qlines.append(cur)
        qlines.append(f"- {qauthor}")

    # ---- measure + place the grey panel ----
    title_h = bigfont.size(title)[1]
    row_h = 22
    pad = 22
    btn_h = bigfont.size("Go")[1] + 10
    body_h = (title_h + 14 + row_h * len(ranked)
              + (26 if rounds_left is not None else 0)
              + ((8 + 18 * len(qlines)) if qlines else 0)
              + 14 + btn_h)
    pw = 480
    ph = body_h + pad * 2
    px = cx - pw // 2
    py = max(16, state.h // 2 - ph // 2)

    # ---- 4f19 grey beveled panel (raised: HI top/left, LO bottom/right) ----
    _pg.draw.rect(surf, _w.C_PANEL, (px, py, pw, ph))
    _pg.draw.line(surf, _w.C_PANEL_HI, (px, py), (px + pw - 1, py))
    _pg.draw.line(surf, _w.C_PANEL_HI, (px, py), (px, py + ph - 1))
    _pg.draw.line(surf, _w.C_PANEL_LO, (px + pw - 1, py), (px + pw - 1, py + ph - 1))
    _pg.draw.line(surf, _w.C_PANEL_LO, (px, py + ph - 1), (px + pw - 1, py + ph - 1))

    y = py + pad

    # ---- title (dark on grey) + red flanking bars (recovered team-red slot 0x6e) ----
    tsurf = bigfont.render(title, True, (24, 24, 32))
    tw = tsurf.get_width()
    surf.blit(tsurf, (cx - tw // 2, y))
    bar_rgb = tuple(int(c) for c in renderer.pal[0x6E])
    bh = max(8, title_h - 10)
    bw = 13
    by = y + (title_h - bh) // 2
    _pg.draw.rect(surf, bar_rgb, (cx - tw // 2 - 12 - bw, by, bw, bh))
    _pg.draw.rect(surf, bar_rgb, (cx + tw // 2 + 12, by, bw, bh))
    y += title_h + 14

    # ---- rows: #N  Name  N wins  $cash ; tank colour darkened for the light grey ----
    col_x = [px + 44, px + 96, px + 250, px + 366]
    for i, t in enumerate(ranked):
        col = tuple(int(c) for c in renderer.pal[t.color])
        lum = 0.299 * col[0] + 0.587 * col[1] + 0.114 * col[2]
        rc = col if lum < 150 else tuple(max(0, c - 90) for c in col)
        cells = (f"#{i + 1}", str(t.name), f"{t.win_counter} wins", f"${t.cash}")
        for x, cell in zip(col_x, cells):
            surf.blit(sfont.render(cell, True, rc), (x, y))
        y += row_h

    # ---- "N rounds remain." (interim only) ----
    if rounds_left is not None:
        rtxt = "1 round remains" if rounds_left == 1 else f"{rounds_left} rounds remain"
        rr = sfont.render(rtxt, True, (40, 40, 40))
        surf.blit(rr, (cx - rr.get_width() // 2, y + 4))
        y += 26

    # ---- war quote (game end only): centered, author dimmed ----
    if qlines:
        y += 8
        for j, ql in enumerate(qlines):
            qc = (70, 70, 70) if j == len(qlines) - 1 else (24, 24, 24)
            qs = sfont.render(ql, True, qc)
            surf.blit(qs, (cx - qs.get_width() // 2, y))
            y += 18

    # ---- dismiss button (raised bevel) ----
    go = bigfont.render("Go", True, (20, 20, 30))
    bw2, bh2 = go.get_width() + 30, btn_h
    bx, by2 = cx - bw2 // 2, py + ph - pad - bh2
    _pg.draw.rect(surf, _w.C_PANEL_HI, (bx, by2, bw2, bh2))
    _pg.draw.line(surf, _w.C_TEXT_LT, (bx, by2), (bx + bw2 - 1, by2))
    _pg.draw.line(surf, _w.C_TEXT_LT, (bx, by2), (bx, by2 + bh2 - 1))
    _pg.draw.line(surf, _w.C_PANEL_LO, (bx + bw2 - 1, by2), (bx + bw2 - 1, by2 + bh2 - 1))
    _pg.draw.line(surf, _w.C_PANEL_LO, (bx, by2 + bh2 - 1), (bx + bw2 - 1, by2 + bh2 - 1))
    surf.blit(go, (bx + 15, by2 + 5))
    state._rankings_go_rect = _pg.Rect(bx, by2, bw2, bh2)
