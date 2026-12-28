"""Rendering (pygame).  The original VGA blit is excluded by request; this draws
the recovered world: the terrain index-plane composited through the palette,
tanks, projectiles, the explosion color band (ring = 0xDD - curR*20/maxR), laser
beams, and the HUD.  Renders to a fixed logical surface; main.py scales it to
the window / fullscreen.
"""
import numpy as np
import pygame

from . import constants as C
from . import weapons
from . import widgets
from . import sprites
from . import ingame
from . import napalm
from .palette import build_palette
from . import palette as _pal

# Map a weapon to one of the real extracted sprite names (sprites.py tables).
WEAPON_ICON = {
    "explosive": "shell_a", "nuclear": "ball_big", "multi": "mirv_split",
    "fire": "napalm_a", "tracer": "shell_tail", "roller": "ball_5",
    "riot": "spray", "digger": "fork", "sandhog": "fork", "dirt": "clod_a",
    "energy": "bolt_a", "special": "spark_star",
    "guidance": "guidance_cross", "shield": "shield_ring_a", "utility": "supply_box",
}


def weapon_icon_name(item):
    return WEAPON_ICON.get(item.category, "shell_a")


# Explosion SHRINK-phase length (FUN_4d1e_015a.c:75 `for iVar2=0; iVar2<0x19`).
# Mirrors game.GameState.EXPLO_SHRINK_FRAMES; kept here so the fade math in
# _draw_explosion does not reach across modules for a draw-only constant.
_EXPLO_SHRINK_FRAMES = 25


# ---------------------------------------------------------------------------
# Main-menu title backdrop: the right-panel title art (gradient sky + the
# digitized granite mountain from 1.5/*.MTN), faithful to the v1.5 menu builder
# FUN_4755_0283 (it draws an .MTN "picture" object, then the title text on top;
# see sprites.load_title_mountain for the full byte-level provenance).
#
# FACT: the mountain is a real .MTN bitmap (byte-exact via port.mtn).
# RECONSTRUCTED: the purple->magenta vertical gradient (the original's runtime
# DAC sky color is not statically recoverable as RGB, 16_video.md s.2) and the
# aspect-preserving placement/scale for the 1024x768 port (the original is 640x
# 480).  Endpoints are chosen to match the supplied v1.5 title screenshot.
# ---------------------------------------------------------------------------

# Gradient sky endpoints (RECONSTRUCTED to match the supplied title screenshot):
# deep blue/purple at the top fading to pink/magenta at the bottom.
TITLE_SKY_TOP = (40, 24, 96)        # purple-blue
TITLE_SKY_BOTTOM = (208, 96, 150)   # pink/magenta


def _vertical_gradient(w, h, top_rgb, bottom_rgb):
    """An (w, h, 3) uint8 vertical gradient from top_rgb (row 0) to bottom_rgb.

    Per-row linear interpolation, matching the per-scanline ramp the engine uses
    for its gradient skies (FUN_42c2 sky builders; see Renderer._make_sky)."""
    t = np.linspace(0.0, 1.0, h, dtype=np.float32).reshape(h, 1)
    top = np.array(top_rgb, dtype=np.float32)
    bot = np.array(bottom_rgb, dtype=np.float32)
    ramp = (top * (1.0 - t) + bot * t).astype(np.uint8)     # (h, 3)
    plane = np.broadcast_to(ramp[None, :, :], (w, h, 3))     # (w, h, 3)
    return np.ascontiguousarray(plane)


def make_title_backdrop(w, h, mtn_name=None,
                        sky_top=TITLE_SKY_TOP, sky_bottom=TITLE_SKY_BOTTOM):
    """Build the menu's right-panel title art as an (w, h) opaque pygame Surface.

    Layout (faithful to the v1.5 menu's right title panel): a full vertical
    gradient sky with the digitized granite mountain anchored to the lower-right
    and rising into the gradient.  The mountain is scaled ASPECT-PRESERVING (no
    photo distortion): it is fit to the panel width, and if that would overflow
    the panel height it is instead fit to height; it is then anchored bottom and
    right.  Returns a gradient-only surface when no .MTN is available.
    """
    surf = pygame.Surface((w, h))
    grad = _vertical_gradient(w, h, sky_top, sky_bottom)
    pygame.surfarray.blit_array(surf, grad)

    mtn_surf = sprites.load_title_mountain(mtn_name)
    if mtn_surf is None:
        return surf
    mw, mh = mtn_surf.get_size()
    # Aspect-preserving scale: fit to width; if too tall, fit to height instead.
    # The mountain occupies the lower ~62% of the panel height at most so the
    # title text above it stays clear (the original stacks text over the peak).
    max_h = int(h * 0.62)
    scale = w / mw
    if mh * scale > max_h:
        scale = max_h / mh
    sw, sh = max(1, int(round(mw * scale))), max(1, int(round(mh * scale)))
    scaled = pygame.transform.smoothscale(mtn_surf, (sw, sh))
    # Anchor bottom-right (the cliff fills the lower-right of the panel).
    surf.blit(scaled, (w - sw, h - sh))
    return surf


class Renderer:
    def __init__(self, cfg, width, height):
        self.cfg = cfg
        self.w = width
        self.h = height
        # `self.pal` is the at-rest fallback table (used before a frame's state
        # LUT is available, e.g. screen renders that pass no GameState).  In-frame
        # the renderer composites through state.lut (the live, per-frame-rotated
        # DAC LUT, palette.LiveLUT) -- see render()/_composite_terrain.
        self.pal = build_palette().astype(np.uint8)
        self._lut = None                 # the live LiveLUT for the frame in flight
        self.font = pygame.font.SysFont("consolas,couriernew,monospace", 14)
        self.bigfont = pygame.font.SysFont("consolas,couriernew,monospace", 28, bold=True)
        # The sky is keyed by the resolved sky mode so a per-round re-resolve (a
        # RANDOM sky picks a new type each round; see sync_sky) rebuilds it.  The
        # build is lazy of the display surface (a plain numpy RGB array), so
        # importing/constructing the Renderer needs no video mode.
        self._sky_mode = (cfg.SKY or "PLAIN").upper()
        # Sky composite model: a gradient sky is stored as a per-pixel INDEX plane
        # into the DAC sky band 0x78..0x95 (sky_idx), and recolored each frame by
        # mapping those indices through the live LUT -- so when game._tick_palette
        # rotates the band, the gradient scrolls (FUN_42c2_0ba5 + FUN_4d9b_003b,
        # RECOVERED_INTERRUPT_ANIMATIONS.md s.1).  Non-gradient skies (STARS,
        # STORMY, CAVERN, BLACK) carry structure (noise/ceiling/stars) the binary
        # does NOT palette-cycle, so they stay a baked RGB plane (sky_rgb).  Exactly
        # one of (sky_idx, sky_rgb) is set per mode.  `_sky_ramp` is the band's
        # (top,bottom) ramp endpoints, seeded into the live LUT by sync_sky.
        self.sky_idx = None              # (W,H) int index plane, or None
        self.sky_rgb = None              # (W,H,3) baked plane, or None
        self._sky_ramp = None            # (top_rgb, bottom_rgb) for the band, or None
        self._sky_lut_seeded = False     # has this sky's ramp been loaded into a LUT?
        self._make_sky(self._sky_mode)
        # explosion palette band as an RGB lookup for quick ring coloring
        self._dirt_lo, self._dirt_hi = C.DIRT_SHADE_LO, C.DIRT_SHADE_HI

    def sync_sky(self, state):
        """Rebuild the sky from the round's resolved sky (state.live_sky) when it
        changed since the last build, and seed the round's gradient ramp into the
        live DAC LUT so the sky band rotates the right colors.

        hazard.resolve_round_sky is the single site that turns SKY=RANDOM into a
        concrete type per round; both this renderer and hazard.maybe_strike read
        state.live_sky, so a STORMY round renders the storm sky AND fires
        lightning, consistently."""
        mode = getattr(state, "live_sky", None)
        if mode is None:
            return
        mode = mode.upper()
        if mode != self._sky_mode:
            self._sky_mode = mode
            self._make_sky(mode)
            self._sky_lut_seeded = False
        # Seed the gradient ramp into the live LUT's sky band once per (re)build.
        # The band base the rotation cycles is build_palette()'s single boot color
        # at 0x78 only; a gradient sky needs the whole 0x78..0x95 band filled with
        # its ramp, and the game's rotation BASE (_lut_base) updated to match so the
        # march cycles the gradient, not the boot color.  Done here because the
        # round's sky type is known only at render time (resolved per round).
        if (not self._sky_lut_seeded) and self._sky_ramp is not None \
                and getattr(state, "lut", None) is not None:
            top, bot = self._sky_ramp
            lo, hi = _pal.SKY_BAND_LO, _pal.SKY_BAND_HI
            state.lut.reramp_band(lo, hi, top, bot)
            if hasattr(state, "_lut_base"):
                state._lut_base[lo:hi + 1] = state.lut.table[lo:hi + 1]
            self._sky_lut_seeded = True

    # Gradient-sky band endpoints (RGB at the TOP=index lo, BOTTOM=index hi of the
    # 0x78..0x95 band).  These reproduce the per-mode vertical ramps the prior
    # baked-RGB sky used, now routed through the rotating DAC band so they scroll.
    # SHADED + _DEFAULT use the BYTE-EXACT engine ramp recovered from FUN_42c2_0ba5
    # (sky band 0x78..0x95 = (0x1d-k, 0x1d-k, 0x3f) -> _pal.SKY_RAMP_TOP/BOTTOM,
    # palette.py:154-162).  PLAIN (a flat single color) is a distinct 42c2 builder
    # not yet byte-recovered, so its endpoints stay RECONSTRUCTED.
    #
    # SUNSET is NOT here: its builder FUN_42c2_101c writes the sky band ONCE per
    # round (direct DAC write of 0x78 + one eefc block-upload of 0x79..0x95 via
    # FUN_42c2_1140) and NO code rotates band 0x78..0x95 in steady state (the only
    # ef04-rotate call sites target 0xaa/0xb4/0xaf/0xc8 -- dialog/rankings/digger/
    # explosion, never the sky).  So the real SUNSET sky is STATIC; routing it
    # through the cycling sky_idx plane (which game._tick_palette rotates per frame)
    # animated it incorrectly.  SUNSET is now a baked sky_rgb plane (see _make_sky).
    _SKY_GRADIENTS = {
        "SHADED": (_pal.SKY_RAMP_TOP, _pal.SKY_RAMP_BOTTOM),   # byte-exact (FUN_42c2_0ba5)
        "PLAIN":  ((30, 80, 170), (30, 80, 170)),     # RECONSTRUCTED flat single sky color
        "_DEFAULT": (_pal.SKY_RAMP_TOP, _pal.SKY_RAMP_BOTTOM),  # byte-exact recovered gradient
    }

    # SUNSET baked-gradient endpoints.  TOP is BYTE-EXACT: FUN_42c2_101c.c:17 writes
    # DAC index 0x78 = 6-bit (0x3f,0x3f,0) via FUN_556b_0005 -> 8-bit (252,252,0), a
    # hot yellow at the horizon top.  The BOTTOM and the body shades come from the
    # FPU gradient FUN_42c2_1140 fills into 0x79..0x95, whose per-channel float math
    # is elided from the decompile (FUN_1000_14df only returns ROUND(ST0)); that
    # value is BLOCKED, so the bottom endpoint is RECONSTRUCTED (a warm orange-red
    # dusk grading down from the recovered yellow top -- the canonical Scorch
    # sunset).  Stored 8-bit.
    _SUNSET_TOP_RGB = (252, 252, 0)        # BYTE-EXACT: DAC 0x78 (FUN_42c2_101c.c:17)
    _SUNSET_BOTTOM_RGB = (150, 40, 60)     # RECONSTRUCTED dusk (FUN_42c2_1140 FP body BLOCKED)

    def _make_sky(self, mode):
        """Resolve a sky type into either an INDEX plane (gradient skies, cycled
        through the DAC sky band 0x78..0x95) or a baked RGB plane (skies with
        non-cycling structure: stars/clouds/ceiling).  Sets exactly one of
        self.sky_idx / self.sky_rgb and (for gradient skies) self._sky_ramp.

        Faithful to the segment-42c2 sky builders (catalog 20_inventory_ac.md
        "Segment 42c2 = the sky / background renderer"): a CYCLING sky (SHADED,
        PLAIN) writes a per-row index ramp into the sky band 0x78..0x95 and the
        port's game._tick_palette rotates that band.  A STATIC sky (SUNSET; and the
        structured BLACK/STARS/STORMY/CAVERN) is a baked RGB plane the rotation
        cannot touch.  SUNSET is baked because its builder FUN_42c2_101c writes the
        band ONCE and nothing rotates it (no ef04 sky-band caller; see
        _SKY_GRADIENTS).  All eight enum types are handled (PLAIN STORMY STARS
        SHADED SUNSET CAVERN BLACK; RANDOM is resolved upstream by
        hazard.resolve_round_sky)."""
        m = (mode or "PLAIN").upper()
        if m == "RANDOM":                       # defensive: should be pre-resolved
            m = "SHADED"
        self.sky_idx = None
        self.sky_rgb = None
        self._sky_ramp = None

        # --- gradient (cycling) skies: build a (W,H) index plane into the sky band.
        if m in ("SHADED", "PLAIN"):
            self._sky_ramp = self._SKY_GRADIENTS[m]
            self.sky_idx = self._gradient_index_plane()
            return
        if m not in ("BLACK", "STARS", "STORMY", "CAVERN", "SUNSET"):
            # unknown -> safe blue gradient (still cycles through the band)
            self._sky_ramp = self._SKY_GRADIENTS["_DEFAULT"]
            self.sky_idx = self._gradient_index_plane()
            return

        # --- baked skies: structure the binary does not palette-cycle. ----------
        sky = np.zeros((self.w, self.h, 3), dtype=np.uint8)
        ys = np.arange(self.h, dtype=np.float32)
        t = (ys / max(1, self.h - 1))[None, :]  # 0..1 down the screen, broadcast over x

        if m == "BLACK":
            # "Pitch black... test your skills at night" (06_messages_world.md:113).
            sky[:] = (0, 0, 0)

        elif m == "SUNSET":
            # STATIC sunset gradient (FUN_42c2_101c writes the band once; nothing
            # rotates it -- see _SKY_GRADIENTS).  TOP byte-exact (DAC 0x78 yellow);
            # the body grades down to a RECONSTRUCTED dusk (the FP gradient body is
            # BLOCKED).  Per-row linear interp top->bottom, like the engine's
            # row-index ramp -- but baked to RGB so the per-frame band rotation in
            # game._tick_palette cannot scroll it.
            # BANDED into 30 steps (the sky DAC band is 30 entries) -- the real
            # sunset is not a smooth gradient; the VGA mode has only ~30 sky colours.
            ramp = self._banded_vertical_ramp(self._SUNSET_TOP_RGB,
                                              self._SUNSET_BOTTOM_RGB)   # (H,3)
            sky[:] = np.broadcast_to(ramp[None, :, :], (self.w, self.h, 3))

        elif m == "STARS":
            # Starfield (FUN_42c2_0c43): near-black blue field + scattered stars.
            sky[:] = (4, 4, 16)
            n = max(60, (self.w * self.h) // 1400)
            sx = np.random.randint(0, self.w, n)
            sy = np.random.randint(0, self.h, n)
            bright = np.random.randint(160, 256, (n, 1))
            sky[sx, sy] = np.repeat(bright, 3, axis=1).astype(np.uint8) \
                * np.array([1, 1, 1], dtype=np.uint8) // 1
            # a few brighter blue-white stars
            for _ in range(max(6, n // 30)):
                px, py = np.random.randint(0, self.w), np.random.randint(0, self.h)
                sky[px, py] = (255, 255, 255)

        elif m == "STORMY":
            # Smooth dark-slate gradient.  The coarse value-noise "cloud" field the
            # port used to stamp here was FABRICATED and is REMOVED 2026-06-25: the
            # only sky-fill builder in the binary (FUN_42c2_0ba5) is weather-
            # independent (gradient + palette ramp, calls NO pixel plotter), and the
            # segment-3869 "cloud" the old comment cited is the explosion smoke puff
            # (clips to a circle), not a sky field.  STORMY's exact builder/colours
            # are NOT cleanly recovered (the sky-style dispatch FUN_42c2_1519 is
            # decompiler-corrupt), so these dark endpoints are RECONSTRUCTED, not
            # byte-exact; the storm reads as the hostile dark sky + the lightning
            # band-flash (hazard / game._tick_lightning_band), not a cloud texture.
            base_r = (24 + 26 * t).astype(np.uint8)
            base_g = (26 + 28 * t).astype(np.uint8)
            base_b = (38 + 34 * t).astype(np.uint8)
            sky[:] = np.stack([np.broadcast_to(base_r, (self.w, self.h)),
                               np.broadcast_to(base_g, (self.w, self.h)),
                               np.broadcast_to(base_b, (self.w, self.h))], axis=2)

        elif m == "CAVERN":
            # Cavern: a dark, near-black underground sky; the solid dirt CEILING
            # itself is written into the terrain plane (hazard.install_cavern_
            # ceiling), so it composites as dirt over this dim background.  The
            # background darkens toward the top (toward the rock ceiling).
            r = (10 + 26 * t).astype(np.uint8)
            g = (8 + 20 * t).astype(np.uint8)
            b = (6 + 16 * t).astype(np.uint8)
            sky[:] = np.stack([np.broadcast_to(r, (self.w, self.h)),
                               np.broadcast_to(g, (self.w, self.h)),
                               np.broadcast_to(b, (self.w, self.h))], axis=2)
        self.sky_rgb = sky

    def _gradient_index_plane(self):
        """A (W,H) int plane mapping each screen row to an index in the sky band
        0x78..0x95 (top row -> band lo, bottom row -> band hi).  Composited each
        frame through the live LUT, so rotating the band scrolls the gradient
        (FUN_42c2_0ba5 maps rows to band indices the same way)."""
        lo, hi = _pal.SKY_BAND_LO, _pal.SKY_BAND_HI
        n = hi - lo + 1
        ys = np.arange(self.h)
        row_idx = lo + (ys * (n - 1) // max(1, self.h - 1))     # (H,) in [lo..hi]
        plane = np.broadcast_to(row_idx[None, :], (self.w, self.h))
        return np.ascontiguousarray(plane.astype(np.int32))

    def _banded_vertical_ramp(self, top_rgb, bot_rgb):
        """An (H,3) top->bottom gradient QUANTISED to the 30-entry sky band.  The
        real VGA skies have only SKY_RAMP_LEN(=0x1e=30) sky colours (DAC band
        0x78..0x95), so a sky gradient shows ~30 DISCRETE horizontal bands, never a
        smooth per-pixel ramp.  The binary's row->colour map is
        ((ef38-y)*0x1d)/height + 0x78 (FUN_42c2_0ba5.c:14, FUN_42c2_101c) -- 0x1d=29
        => 30 distinct indices down the screen.  Baked (static) skies must reproduce
        that banding; a smooth interpolation is wrong (uses hundreds of colours the
        256-colour VGA mode never had in the sky)."""
        n = _pal.SKY_RAMP_LEN                                  # 30
        top = np.array(top_rgb, dtype=np.float32)
        bot = np.array(bot_rgb, dtype=np.float32)
        band_k = np.minimum(n - 1, np.arange(self.h) * n // self.h)   # 0..29 per row
        tq = (band_k / (n - 1)).astype(np.float32)[:, None]   # quantised t, 30 levels
        return (top[None, :] * (1.0 - tq) + bot[None, :] * tq).astype(np.uint8)  # (H,3)

    # (_stamp_storm_clouds was removed 2026-06-25 -- it stamped a fabricated coarse
    #  value-noise checkerboard with no decompile basis; see the STORMY branch.)

    # -------------------------------------------------------------- top level
    def render(self, surf, state):
        # Latch the frame's live DAC LUT: every per-frame color lookup composites
        # through it (so a rotated/re-ramped band shows on screen), falling back to
        # the at-rest table when a caller passes no LUT.  palette.LiveLUT proxies
        # __getitem__, so `self._active[idx]` works for either.
        self._lut = getattr(state, "lut", None)
        self._active = self._lut if self._lut is not None else self.pal
        # rebuild the sky if the round resolved a new sky type (RANDOM per round)
        self.sync_sky(state)
        self._composite_terrain(surf, state)
        # persistent TRACE marks (TRACE=ON; FUN_2a4a_0763 framebuffer trail that
        # survives impact).  Drawn over terrain, under everything else.  Empty when
        # TRACE is OFF, so nothing is stroked then.
        self._draw_trace_marks(surf, state)
        # active hostile-sky lightning bolts (hazard.maybe_strike populated
        # state.active_bolts); drawn over the terrain, under tanks/effects.
        self._draw_bolts(surf, state)
        for ring in getattr(state, "plasma_rings", ()):
            self._draw_plasma_ring(surf, ring)
        for fw in getattr(state, "firewalls", ()):
            self._draw_firewall(surf, fw)
        for b in state.beams:
            self._draw_beam(surf, b)
        for t in state.tanks:
            if t.alive:
                self._draw_tank(surf, t, state)
            else:
                self._draw_wreck(surf, t)
        for p in state.projectiles:
            self._draw_projectile(surf, p)
        self._draw_napalm(surf, state)
        for arc in getattr(state, "arcs", ()):      # drawn by the Funky Bomb
            if len(arc) > 1:
                pygame.draw.lines(surf, (128, 128, 255), False, arc)
        for e in state.explosions:
            self._draw_explosion(surf, e)
        self._draw_death_tiles(surf, state)  # rising tank-death/retreat ascension tile
        self._draw_throe_fx(surf, state)     # death-throe animations (#21)
        self._draw_speech(surf, state)       # tank taunt bubble (talk)
        self._draw_wind(surf, state)
        self._draw_hud(surf, state)
        self._draw_info_box(surf, state)     # tank identify window (LEFT-click)
        # full-screen lightning palette flash (FUN_480f_0219/_0148): drawn over the
        # whole composited frame, including the HUD, like the binary's DAC ramp.
        for f in getattr(state, "flashes", ()):
            self._draw_flash(surf, f)
        # software arrow cursor over the playfield while a human is aiming
        # (the original 54e7 pointer; faithful to mouse-first aim, §8a)
        if getattr(state, "awaiting_human", False) and state.phase == "aim":
            t = state.current_shooter
            if t is not None and t.ai_class == C.AI_HUMAN:
                widgets.draw_cursor(surf)

    def _draw_speech(self, surf, state):
        """Tank taunt bubble (talk.set_speech parks state.speech)."""
        sp = getattr(state, "speech", None)
        if not sp or not sp.get("text"):
            return
        t = sp["tank"]
        r = self.font.render(sp["text"], True, (0, 0, 0))
        bw, bh = r.get_width() + 8, r.get_height() + 6
        bx = max(2, min(self.w - bw - 2, t.x - bw // 2))
        by = max(2, t.y - t.half_width - 20 - bh)
        pygame.draw.rect(surf, (245, 245, 245), (bx, by, bw, bh))
        pygame.draw.rect(surf, (0, 0, 0), (bx, by, bw, bh), 1)
        pygame.draw.polygon(surf, (245, 245, 245),
                            [(t.x - 3, by + bh), (t.x + 3, by + bh), (t.x, by + bh + 5)])
        surf.blit(r, (bx + 4, by + 3))

    def _draw_info_box(self, surf, state):
        """Tank identify window (DOC L534-541): LEFT-click a tank body shows its
        Name / type / Score / Shield / Power in a small bordered box beside it.
        Parked on state.info_box by ingame.show_info_box; dismissed on a click off
        the tank or Esc (ingame), not on a timer.  Records state._info_box_rect for
        the input layer (currently any-off-tank click dismisses; the rect is kept
        for future click-inside-the-box handling)."""
        box = getattr(state, "info_box", None)
        if not box:
            state._info_box_rect = None
            return
        t = box["tank"]
        ai = box["ai_class"]
        kind = "Human" if ai == C.AI_HUMAN else C.AI_NAMES.get(ai, "Computer")
        lines = [box["name"], f"Type: {kind}", f"Score: {box['score']}",
                 f"Shield: {box['shield']}", f"Power: {box['power']}"]
        rends = [self.font.render(s, True, (235, 235, 235)) for s in lines]
        bw = max(r.get_width() for r in rends) + 12
        bh = sum(r.get_height() for r in rends) + 10
        bx = max(2, min(self.w - bw - 2, t.x + t.half_width + 6))
        by = max(2, min(self.h - bh - 2, t.y - bh))
        pygame.draw.rect(surf, (20, 20, 40), (bx, by, bw, bh))
        pygame.draw.rect(surf, (235, 235, 235), (bx, by, bw, bh), 1)
        # title line (name) in the tank's own colour; the rest white
        yy = by + 5
        title = self.font.render(box["name"], True,
                                 tuple(int(c) for c in self._active[t.color]))
        surf.blit(title, (bx + 6, yy))
        yy += title.get_height()
        for r in rends[1:]:
            surf.blit(r, (bx + 6, yy))
            yy += r.get_height()
        state._info_box_rect = pygame.Rect(bx, by, bw, bh)

    def _composite_terrain(self, surf, state):
        grid = state.terrain.grid
        rgb = self._sky_plane()
        dirt = (grid == C.COL_DIRT) | ((grid >= self._dirt_lo) & (grid <= self._dirt_hi))
        rgb[dirt] = self._active[grid[dirt]]
        # Digger/tunneler trail glow band (0xAF..0xB8): weapon_behaviors.
        # _stamp_digger_trail writes these indices into the terrain plane along a
        # freshly-bored channel (FUN_352c_00c9.c:107,111 writes iVar2+0xaf into
        # the carved cells).  They are not in the dirt band, so composite them
        # here -- through the live LUT, so game._tick_digger_band's rotation of the
        # band makes the trail glow cycle on screen.
        trail = (grid >= _pal.DIGGER_BAND_LO) & (grid <= _pal.DIGGER_BAND_HI)
        if trail.any():
            rgb[trail] = self._active[grid[trail]]
        pygame.surfarray.blit_array(surf, rgb)

    def _sky_plane(self):
        """The sky as a fresh (W,H,3) RGB plane for this frame.

        A gradient sky (sky_idx set) is recolored by mapping its band-index plane
        through the live LUT -- so when game._tick_palette rotated the sky band,
        the gradient has scrolled.  This is a single (W,H) gather into the 256-row
        LUT (the recolor-only-the-cycling-pixels path: the index plane itself is
        cached, only the per-frame LUT lookup is redone).  A baked sky (sky_rgb)
        is a plain copy (its structure does not cycle in the binary)."""
        if self.sky_idx is not None:
            tbl = self._active.table if hasattr(self._active, "table") else self._active
            return tbl[self.sky_idx]                 # (W,H,3) gather through the LUT
        return self.sky_rgb.copy()

    # ------------------------------------------------------------------ tanks
    def _draw_tank(self, surf, t, state):
        col = tuple(int(c) for c in self._active[t.color])
        x, y = t.x, t.y
        hw = t.half_width
        # parachute descent (#33): while a recorded chute descent replays, draw the
        # tank at the descent's on-screen position with the canopy above it (the
        # logical t.x/t.y is already the landed spot; game._step_chute_anims drives
        # cd["i"], SETTLE waits for it).  Skip shield/health/marker mid-air.
        cd = getattr(t, "chute_descent", None)
        if cd:
            pth = cd["path"]
            x, y = pth[max(0, min(len(pth) - 1, int(cd["i"])))]
            sprites.draw_tank(surf, x, y, getattr(t, "tank_icon", 0), col, t.angle)
            self._draw_parachute(surf, x, y - hw, col)
            return
        # real procedural hull + rotating barrel (FUN_4912_0526), color-remapped
        sprites.draw_tank(surf, x, y, getattr(t, "tank_icon", 0), col, t.angle)
        # shield ring -- STATIC outline, single colour (FUN_4912_09a9.c:24-44 draws
        # a fixed-radius midpoint-circle outline; the 4th arg is the plot-callback
        # offset, NOT a cycling colour, so there is NO time term / pulse / recolor;
        # RECOVERED_ANIMATIONS.md s.7).  The Mag Deflector draws TWO concentric
        # rings (r=13 and r=16, :28-31); Force/Super Mag a ring + an inner ring at
        # radius-1 (:36-38); every other shield one ring (:43).  The real shield
        # ANIMATION is the status-bar swatch fade (_draw_shield_swatch), not the ring.
        if t.shield_hp > 0:
            self._draw_shield_ring(surf, t, x, y, hw)
        # health bar
        self._health_bar(surf, t)
        # active-shooter marker
        if state.current_shooter is t and state.phase in ("aim", "turn_start"):
            pygame.draw.polygon(surf, (255, 255, 0),
                                [(x, y - hw - 18), (x - 4, y - hw - 11), (x + 4, y - hw - 11)])

    # Parachute canopy geometry (FUN_4912_0526, decoded byte-exact 2026-06-25): a
    # 17w x 10h domed canopy (rows -9/-8/-7 = 5/11/15px), rim wings at y=-6 (x in
    # [-8,-5] & [5,8]), a 1px centre seam (x=0, y 0..-6), and two V-shrouds splaying
    # x +-2..+-7 down to the tank.  Anchored at the tank top.
    _PARACHUTE = tuple(
        [(dx, -9) for dx in range(-2, 3)] +
        [(dx, -8) for dx in range(-5, 6)] +
        [(dx, -7) for dx in range(-7, 8)] +
        [(dx, -6) for dx in range(-8, -4)] + [(dx, -6) for dx in range(5, 9)] +
        [(0, dy) for dy in range(-6, 1)] +
        [(2 + k, -k) for k in range(6)] + [(-2 - k, -k) for k in range(6)]
    )

    def _draw_parachute(self, surf, cx, cy, col):
        """Draw the parachute canopy (FUN_4912_0526) anchored above the tank at
        (cx, cy=tank top).  The binary draws it in the owner's colour band (+6)
        over sky; the port tints the owner colour lighter so you can tell whose
        chute it is.  Drawn over the recomposited frame, so no terrain mask needed."""
        canopy = tuple(min(255, c + 70) for c in col)
        W, H = self.w, self.h
        for dx, dy in self._PARACHUTE:
            X, Y = cx + dx, cy + dy
            if 0 <= X < W and 0 <= Y < H:
                surf.set_at((X, Y), canopy)

    # Static shield ring colour (single fixed colour via the plot callback in
    # FUN_4912_09a9; no recolor on hit/push).  Cool blue-white outline.
    SHIELD_RING_RGB = (120, 200, 255)

    def _draw_shield_ring(self, surf, t, x, y, hw):
        """Static shield ring(s) (FUN_4912_09a9.c:24-44).  Mag Deflector = two
        concentric rings; Force / Super Mag = a ring plus an inner ring; all other
        shields = one ring.  No pulse, no recolor (the binary ring is static)."""
        from . import weapons
        cy = y - 4
        base = hw + 8                            # port's *(item+4) stand-in radius
        col = self.SHIELD_RING_RGB
        if t.shield_item == weapons.SLOT_MAG_DEFLECTOR:
            # two concentric rings (binary r=13 and r=16 -> base and base+3)
            pygame.draw.circle(surf, col, (x, cy), base, 1)
            pygame.draw.circle(surf, col, (x, cy), base + 3, 1)
        elif t.shield_item in (weapons.SLOT_FORCE_SHIELD, weapons.SLOT_SUPER_MAG):
            # ring + inner ring at radius-1 (binary :36-38)
            pygame.draw.circle(surf, col, (x, cy), base, 1)
            pygame.draw.circle(surf, col, (x, cy), max(1, base - 1), 1)
        else:
            pygame.draw.circle(surf, col, (x, cy), base, 1)

    def _health_bar(self, surf, t):
        w = 22
        x = t.x - w // 2
        y = t.y - t.half_width - 9
        pygame.draw.rect(surf, (60, 0, 0), (x, y, w, 3))
        hp = max(0, min(C.TANK_DEFAULT_HEALTH, t.health))
        pygame.draw.rect(surf, (0, 220, 0), (x, y, int(w * hp / C.TANK_DEFAULT_HEALTH), 3))

    def _draw_wreck(self, surf, t):
        pygame.draw.rect(surf, (40, 40, 40), (t.x - t.half_width, t.y - 3, t.half_width * 2, 3))

    # The UFO-ABDUCTION sprite, byte-verified from the 6x5 grid at data 0x60c3 /
    # file 0x5be43 (FUN_3ef5_067b blit, columns dx in [-2,3], rows dy in [0,4], row
    # stride 8; nonzero byte = palette byte+199).  Per FUN_3ef5_029a.c:21,27-31 the
    # bytes map: 1 -> pal200 grey60 (the cap), 2 -> pal201 computed-grey (the 1px
    # neck; FUN_1000_14df is FP-mangled so the exact shade is APPROXIMATED grey50),
    # 3 -> pal202 = the OWNER'S OWN colour (the body), 4 -> pal203 grey40 (left
    # edge).  Per the user (real-game authority): a UFO tractor-beams up the dead
    # tank's occupant -- the grey cap/edges are the beam/craft, the owner-coloured
    # body is the small abducted figure (colour-coded so you can tell whose it was).
    # FUN_3ef5_029a:60-77 climbs this one tile from the tank UP off the top of the
    # playfield (it rises, so NOT a tombstone).  This sprite IS the whole UFO; there
    # is no separate saucer bitmap.  (The conditional block at FUN_3ef5_029a:84-95 is
    # gated on PLAY_MODE==1=Synchronous (DAT_5f38_5188, key seg-off 0x52c) and just
    # redraws the status-bar player boxes via FUN_3ef5_0742 -- same coords/drawer as
    # FUN_27a8_13dd -- not a craft.)  kind: 0=cap grey60, 1=neck grey50, 2=body,
    # 3=edge grey40.
    _DEATH_TILE = (
        (-2, 0, 0), (-1, 0, 0), (0, 0, 0), (1, 0, 0), (2, 0, 0),
        (0, 1, 1),
        (-1, 2, 3), (0, 2, 2), (1, 2, 2), (3, 2, 2),
        (-2, 3, 3), (-1, 3, 3), (0, 3, 2), (1, 3, 2), (2, 3, 2), (3, 3, 2),
        (-2, 4, 2), (-1, 4, 2), (0, 4, 2), (1, 4, 2),
    )
    _DEATH_TILE_GREY = {0: (60, 60, 60), 1: (50, 50, 50), 3: (40, 40, 40)}

    def _draw_death_tiles(self, surf, state):
        """Draw the climbing tank-death / retreat ascension tile(s) (the 0x60c3
        sprite via FUN_3ef5_067b, driven by FUN_3ef5_029a:60-77).  One 6x5 tile per
        fountain, blitted at its current (col, y); the body pixels (kind 2) use the
        dying tank's own colour, the cap/neck/edge are fixed grey.  The frame is
        recomposited from terrain every render, so the prior position is erased for
        free -- a single tile ascends with no trail, matching the binary's
        stamp-erase-move loop (:65-77)."""
        fountains = getattr(state, "death_fountains", None)
        if not fountains:
            return
        W, H = self.w, self.h
        for f in fountains:
            body = tuple(int(c) for c in self._active[f["color"]])
            cx, cy = f["col"], f["y"]
            for (dx, dy, kind) in self._DEATH_TILE:
                px, py = cx + dx, cy + dy
                if 0 <= px < W and 0 <= py < H:
                    surf.set_at((px, py), body if kind == 2 else self._DEATH_TILE_GREY[kind])

    def _draw_throe_fx(self, surf, state):
        """Draw the death-throe animations (#21): ball / ring / fireworks / sink,
        each computed from its frame.  Kinds re-anchored to the byte decode
        (scorch-re/notes_death_throe_roulette.md s.2.4: case 4 expanding
        blue-white ball, case 7 fireworks 6-launches+shimmer, case 8 sink, case 9
        expanding trig rings); the case bodies live in undecompiled segments, so
        the stroke GEOMETRY is RECONSTRUCTED to those decoded entries/labels."""
        import math
        fx = getattr(state, "throe_fx", None)
        if not fx:
            return
        W, H = self.w, self.h

        def put(px, py, c):
            # RECONSTRUCTED stroke weight: 2x2 blocks.  The pattern geometry is
            # unchanged; a lone set_at on the port's 1024-wide field subtends a
            # third of a mode-13h pixel and the strokes read as noise (the
            # reported "only one death animation" -- throes drawn but illegible).
            ix, iy = int(px), int(py)
            for ox in (0, 1):
                for oy in (0, 1):
                    x2, y2 = ix + ox, iy + oy
                    if 0 <= x2 < W and 0 <= y2 < H:
                        surf.set_at((x2, y2), c)

        for e in fx:
            kind, f, cx, cy = e["kind"], e["frame"], e["x"], e["y"]
            base = tuple(int(c) for c in self._active[e["color"]])
            hot = tuple(min(255, c + 90) for c in base)
            if kind == "spiral":                          # case 5: stroke spiral
                # 271b:0543 disassembled: Archimedean sweep via the cos/sin pair
                # + vector strokes + particles.  Stroke geometry RECONSTRUCTED.
                tmax = f * 0.5
                th = 0.0
                while th < tmax:
                    r = 2.0 + 1.6 * th
                    put(cx + r * math.cos(th), cy - r * math.sin(th),
                        hot if int(th * 2) % 2 else base)
                    th += 0.32
            elif kind == "sparkle":                       # case 6: dissolve shower
                for p in e["parts"]:
                    put(p[0], p[1], hot)
                    put(p[0], p[1] - 1, base)
            elif kind == "debris":                        # case 10: hull pieces
                # chunky 2-stack fragments in the tank's colour over grey (the
                # 49d4:0177 stroke buffer scattered by 37d2:0392; RECONSTRUCTED).
                grey = (110, 110, 110)
                for p in e["parts"]:
                    put(p[0], p[1], base)
                    put(p[0] + 1, p[1], grey)
                    put(p[0], p[1] - 2, hot if (f + int(p[0])) % 3 == 0 else base)
            elif kind == "ball":                          # case 4: expanding ball
                # blue-white swatch per the decoded DAC setup 556b:0005(0xfe,
                # 0x1e,0x1e,0x3f); radius grows with frame (rand(6)+5 steps drive
                # `life`), soft filled disc.
                rad = 2 + f * 0.9
                bw_hot = (200, 200, 255)
                bw_base = (120, 130, 220)
                rr = 1
                while rr <= int(rad):
                    steps = max(8, int(rr * 4))
                    for k in range(steps):
                        a = k * 2 * math.pi / steps
                        put(cx + rr * math.cos(a), cy - rr * math.sin(a),
                            bw_hot if rr > rad - 3 else bw_base)
                    rr += 2
            elif kind == "ring":                          # case 9: expanding trig rings
                rad = 3 + f * 1.7
                for k in range(12):
                    a = k * math.pi / 6 + f * 0.04
                    ca, sa = math.cos(a), math.sin(a)
                    for rr in range(3, int(rad), 2):
                        put(cx + rr * ca, cy - rr * sa, hot if rr > rad - 6 else base)
            elif kind == "fireworks":                     # case 7: 6 launches + shimmer
                # first half of life: 6 rising launch streaks; second half: the
                # shimmer particle burst (parts fall under game-side gravity).
                half = e["life"] // 2
                if f <= half:
                    top = cy - f * 4
                    for j in range(6):
                        ox = int((j - 2.5) * 6)
                        yy = cy
                        while yy > top:
                            put(cx + ox, yy, hot if yy < top + 8 else base)
                            yy -= 3
                else:
                    for p in e["parts"]:
                        put(p[0], p[1], hot)
                        put(p[0], p[1] - 1, base)
            elif kind == "sink":                          # case 8: sink into ground
                for k in range(16):
                    sx = cx + (k - 8) * 2
                    sy = cy - 6 + ((f + k * 3) % 14)
                    put(sx, sy, hot if (f + k) % 2 else base)

    # ------------------------------------------------------------ projectiles
    def _draw_projectile(self, surf, p):
        # Persistent ballistic trail, gated by TRACE (FUN_2a4a_0763.c:90-97): the
        # path is collected on the projectile ONLY when TRACE is ON or the weapon is
        # the tracer class (game._step_flight), in which case it is a PERSISTENT
        # coloured path (binary: player-colour band + 110).  With TRACE OFF and a
        # non-tracer weapon the path is transient -- the binary leaves no lasting
        # mark, only the moving marker -- so trace_path is empty and nothing is
        # stroked here.  The laser BEAM is drawn separately via state.beams, not
        # here, so p.trail (the laser's internal beam-pixel list) is not drawn as a
        # trail.
        tp = p.state.get("trace_path") if getattr(p, "state", None) else None
        if tp:
            col = self._trace_color(p)
            for (tx, ty) in tp:
                surf.set_at((max(0, min(self.w - 1, tx)),
                            max(0, min(self.h - 1, ty))), col)
        icon = self.cfg.BOMB_ICON.upper()
        if icon == "INVISIBLE":
            return
        # The in-flight marker is a WHITE (pal 0xff) dot, NOT a weapon bitmap -- the
        # binary has no in-flight weapon sprite (Table-A icons are HUD/shop only).
        # ~Bomb Icon picks the SHAPE: Small = a 1px dot (FUN_2a4a_1a3b:11
        # putpixel(x,y,0xff)); Big = a 5px plus (FUN_2a4a_1b74:23-54, centre + the
        # 4 edge-neighbours, all 0xff).  Invisible = nothing (handled above).  Both
        # binary markers are gated on the playfield bounds + DAT_5f38_514e==0 (the
        # runtime no-draw flag); the port recomposites each frame, so the marker is
        # transient here without that flag.
        white = tuple(int(c) for c in self._active[0xff])
        x, y, W, H = p.sx, p.sy, self.w, self.h
        if 0 <= x < W and 0 <= y < H:
            surf.set_at((x, y), white)
        if icon == "BIG":
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx, ny = x + dx, y + dy
                if 0 <= nx < W and 0 <= ny < H:
                    surf.set_at((nx, ny), white)

    def _draw_trace_marks(self, surf, state):
        """Stroke the persistent TRACE marks flushed by game._flush_trace.  Only
        populated when TRACE is ON (FUN_2a4a_0763.c:90-97 persistent path); empty
        otherwise, so TRACE=OFF leaves no lasting trail here either."""
        marks = getattr(state, "trace_marks", None)
        if not marks:
            return
        w, h = self.w, self.h
        for (x, y, cidx) in marks:
            if 0 <= x < w and 0 <= y < h:
                surf.set_at((x, y), tuple(int(c) for c in self._active[cidx]))

    def _trace_color(self, p):
        """Persistent-trail colour.  Binary FUN_2a4a_0763.c:95 latches the trail
        colour as `*(tank+0xa0) + 0x6e` = the player's colour-band base + 110.  The
        port stores one palette index per player (t.color), not a band base, so the
        trail index is t.color + 110 clamped into the palette; INTERP on the exact
        shade (the band-base arithmetic is not 1:1 with the port's single-index
        colours), FACT that it is a persistent player-keyed colour, not grey."""
        owner = getattr(p, "owner", None)
        base = owner.color if owner is not None else C.COL_TRACER
        idx = max(0, min(0xff, int(base) + 110))
        return tuple(int(c) for c in self._active[idx])

    def _draw_explosion(self, surf, e):
        """Draw one explosion at its current animation phase.  The two paths mirror
        the binary's two explosion routines (RECOVERED_ANIMATIONS.md s.2):

          STAMP (dirt_only / riot / dirt-charge / debris): one full-radius draw,
            no grow -- FUN_4c70_09ca is a single octant pass (FUN_4c70_09ca.c:21).
          GROW  (generic explosive / missile / nuke / tank-death): EXPAND the
            radius 1..R (FUN_4d1e_015a.c:44-50), then a FLASH hold at full radius
            (white-hot DAC band, :57-67), then a SHRINK fade-out as the colour
            band cycles DOWN (:75-77).  The ring colour is the recovered index
            0xDD - curR*20/R (FUN_4d1e_015a.c:48, catalog 09 s.1.4).

        The flash and fade are now the DAC BAND animation, not a synthetic pulse:
        game._tick_explosion_band ramps band 0xC8..0xEF hot, HOLDS it through the
        flash, then scales it down during the shrink (FUN_4d1e_00ae +
        FUN_4d1e_015a).  Every color below is sampled THROUGH that live band, so
        the on-screen fireball flashes bright then fades as the band cycles -- the
        circle radius stays full (the binary's flat-fill FUN_4c70_07f6), the
        COLOR carries the animation.  The lasting mark is the carved/deposited
        terrain (the paired FUN_4c70_09ca erase leaves only the crater)."""
        cx, cy, maxr = e["x"], e["y"], e["maxr"]
        if e["style"] == "stamp":
            col = (90, 60, 30) if e.get("dirt") else self._explosion_rgb(maxr, maxr)
            pygame.draw.circle(surf, col, (cx, cy), maxr)
            return
        if e["style"] == "nuke":
            self._draw_nuke(surf, e)
            return
        if "rgb" in e:                               # Funky Bomb: rings, black to bright
            r = min(maxr, max(1, e["frame"] * e["step"])) if e["phase"] == 0 else maxr
            fade = 1 - 0.9 * min(1, e["frame"] / 25) if e["phase"] == 2 else 1
            for k in range(6):
                shade = tuple(int(c * fade * k / 5) for c in e["rgb"])
                pygame.draw.circle(surf, shade, (cx, cy), max(1, int(r * (1 - k / 6))))
            return
        phase = e["phase"]
        # The band's hot-end (ring base 0xDD) and inner core (top of band) sampled
        # through the live LUT -- bright while the band is ramped, dim once it has
        # cycled down.  The fireball thus flashes/fades with the band, no synthetic
        # pulse (the band IS the (*ef04) animation).
        core = self._band_rgb(C.EXPLOSION_RING_BASE)
        inner = self._band_rgb(C.EXPLOSION_HI)
        if phase == 0:                               # EXPAND: radius grows by step
            r = min(maxr, max(1, e["frame"] * e["step"]))
            pygame.draw.circle(surf, self._explosion_rgb(r, maxr), (cx, cy), r)
            pygame.draw.circle(surf, inner, (cx, cy), max(1, r // 3))
        elif phase == 1:                             # FLASH: full radius, band-hot
            pygame.draw.circle(surf, self._explosion_rgb(maxr, maxr), (cx, cy), maxr)
            pygame.draw.circle(surf, core, (cx, cy), max(2, int(maxr * 0.45)))
            pygame.draw.circle(surf, inner, (cx, cy), max(1, int(maxr * 0.22)))
        else:                                        # SHRINK: full radius, band fades
            # The band is being cycled DOWN (game._tick_explosion_band), so sampling
            # it gives the fade directly -- the circle stays full radius and dims.
            pygame.draw.circle(surf, self._explosion_rgb(maxr, maxr), (cx, cy), maxr)
            pygame.draw.circle(surf, core, (cx, cy), max(1, int(maxr * 0.45)))

    def _band_rgb(self, idx):
        """One explosion-band entry sampled through the live LUT (so it carries the
        per-frame flash/fade game._tick_explosion_band loaded into 0xC8..0xEF)."""
        idx = max(C.EXPLOSION_LO, min(C.EXPLOSION_HI, int(idx)))
        return tuple(int(c) for c in self._active[idx])

    def _explosion_rgb(self, r, maxr):
        """Recovered explosion ring colour: index 0xDD - curR*20/maxR mapped through
        the live DAC band (FUN_4d1e_015a.c:48; catalog 09 s.1.4).  Because the band
        is rotated/re-ramped per frame by game._tick_explosion_band, this lookup
        flows with the fireball flash and fade."""
        idx = int(C.EXPLOSION_RING_BASE - r * 20 / max(1, maxr))
        idx = max(C.EXPLOSION_LO, min(C.EXPLOSION_HI, idx))
        return tuple(int(c) for c in self._active[idx])

    # Nuclear fireball colours, BYTE-EXACT from FUN_4d1e_00ae.c:11-17: the explosion
    # band 200..239 is PURE RED (ef08(i, R, 0, 0), G=B=0), R ramping black -> 0x3f ->
    # black.  The nuke disk is filled with band index 200 (FUN_3770_041d.c:41
    # FUN_4c70_07f6(...,200)) and the band cycles, so the disk pulses RED -- NOT the
    # white/yellow/orange "mushroom flash" the port previously faked.  These are the
    # at-rest fallback (still render, no live LUT); 6-bit << 2 to 8-bit.
    NUKE_CORE = (252, 0, 0)          # bright red core (0x3f red)
    NUKE_MID = (168, 0, 0)           # mid red
    NUKE_EDGE = (72, 0, 0)           # dark red rim

    def _draw_nuke(self, surf, e):
        """Nuke fireball (FUN_3770_041d): a large bright SOLID disk that grows
        1..R (flat fill, :39-43), holds a 129-frame white-hot flash (:48), then
        a shrink fade (:64).  Unlike the standard ring-grow, every radius is a full
        filled disk, and the colour is the nuclear white->yellow->orange.

        The flash/fade is the DAC band animation (game._tick_explosion_band ramps
        band 0xC8..0xEF hot, holds it 129 frames, then cycles it down): the disk's
        three concentric colours are sampled THROUGH the live band, so the nuke
        whitens then fades as the band cycles.  The NUKE_* constants are the at-rest
        fallback (used when no live LUT is present, e.g. a still test render)."""
        cx, cy, maxr = e["x"], e["y"], e["maxr"]
        phase = e["phase"]
        if phase == 0:                               # EXPAND: solid disk grows by 1
            r = min(maxr, max(1, e["frame"] * e["step"]))
        else:
            r = maxr
        if self._lut is not None:
            # sample rim / body / core from the live band (low -> high index = rim
            # -> white-hot core), so the disk carries the band's flash and fade.
            edge = self._band_rgb(C.EXPLOSION_LO + 8)
            mid = self._band_rgb(C.EXPLOSION_LO + 22)
            core = self._band_rgb(C.EXPLOSION_HI)
        elif phase == 2:                             # fallback fade (no live LUT)
            t = min(1.0, e["frame"] / float(_EXPLO_SHRINK_FRAMES))
            dim = 1.0 - 0.9 * t
            edge = tuple(int(c * dim) for c in self.NUKE_EDGE)
            mid = tuple(int(c * dim) for c in self.NUKE_MID)
            core = tuple(int(c * dim) for c in self.NUKE_CORE)
        else:
            edge, mid, core = self.NUKE_EDGE, self.NUKE_MID, self.NUKE_CORE
        # concentric solid bands: dim rim, body, white-hot core.
        pygame.draw.circle(surf, edge, (cx, cy), r)
        pygame.draw.circle(surf, mid, (cx, cy), max(1, int(r * 0.7)))
        pygame.draw.circle(surf, core, (cx, cy), max(1, int(r * 0.4)))

    def _draw_beam(self, surf, b):
        pts = b["pts"]
        if len(pts) >= 2:
            col = tuple(int(c) for c in self._active[C.COL_LASER])
            pygame.draw.lines(surf, col, False, pts, 2)

    # Plasma ring colour: FUN_3f76_03bd.c:15 sets DAC index 0xfe to 6-bit RGB
    # (0x28,0x0f,0x0f); scaled 6->8 bit that is (162, 60, 60).  The ring is a 360deg
    # 1px outline (FUN_3f76_01c1 stroke) at the current grow/shrink radius.
    PLASMA_RING_RGB = (162, 60, 60)

    def _draw_plasma_ring(self, surf, ring):
        r = ring["r"]
        if r < 1:
            return
        pygame.draw.circle(surf, self.PLASMA_RING_RGB, (ring["x"], ring["y"]), int(r), 1)

    def _draw_firewall(self, surf, fw):
        """Minimal vertical flame wall (firewall fire shimmer, FUN_1dbc_0874).

        SCAFFOLD per task #4: a narrow column of cells coloured FROM the cycling
        flame band (idx 8-11) and ember band (0xE-0x12), so when game._tick_
        firewall_band cycles those slots the wall flickers like fire.  The flame
        index per cell is chosen by row+x so adjacent cells differ, giving the
        wall a tongued look; sampled through the live LUT so it animates.  A full
        firewall effect (terrain ignition, per-tank burn, wall sized by blast)
        needs a Firewall weapon the recovered item table does not carry -- FLAGGED
        in game.add_firewall."""
        x, y0, y1 = fw["x"], fw["y0"], fw["y1"]
        if y1 < y0:
            return
        flo, fhi = _pal.FIREWALL_FLAME_LO, _pal.FIREWALL_FLAME_HI
        elo, ehi = _pal.FIREWALL_EMBER_LO, _pal.FIREWALL_EMBER_HI
        nflame = fhi - flo + 1
        nember = ehi - elo + 1
        half = 3                                  # wall half-width in px
        for yy in range(max(0, y0), min(self.h, y1 + 1)):
            # flame core, indexed into the cycling 8..11 band
            fi = flo + ((yy + x) % nflame)
            fcol = tuple(int(c) for c in self._active[fi])
            for dx in range(-half, half + 1):
                px = x + dx
                if 0 <= px < self.w:
                    surf.set_at((px, yy), fcol)
            # ember flecks at the edges, from the 0xE-0x12 band
            ei = elo + ((yy * 2 + x) % nember)
            ecol = tuple(int(c) for c in self._active[ei])
            for px in (x - half, x + half):
                if 0 <= px < self.w:
                    surf.set_at((px, yy), ecol)

    # Lightning flash overlay peak alpha (RECONSTRUCTED).  The binary's faithful
    # ground-strike flash is the DAC band ramp on band 0x78,0x1e (FUN_480f_0219.c:
    # 26-49) -- SKY-indexed pixels only; game._tick_lightning_band reproduces it,
    # so the sky carries the ramp on screen.  This additive overlay is a mild
    # scene-wide lift for the NON-sky pixels (terrain/HUD) the band does not cover.
    # It is capped well below saturation so it complements the band ramp instead of
    # blowing the whole frame to flat white (which masked the band ramp entirely:
    # at the old 200/255 peak every flash frame pinned to 255 and the ramp was
    # invisible on screen).
    FLASH_OVERLAY_PEAK = 70

    def _draw_flash(self, surf, f):
        """Mild additive scene-wide brightness lift tracking the flash ramp, layered
        UNDER the DAC band ramp (game._tick_lightning_band) which carries the real
        sky flash.  Rises over `up` frames then falls over `down` (FUN_480f_0219.c:
        25-49 ground strike; FUN_480f_0148.c:16-25 thunder flicker)."""
        fr = f["frame"]
        if fr < 0:                               # still in its stagger delay
            return
        up, down = f["up"], f["down"]
        if fr <= up:
            level = fr / float(up)
        else:
            level = max(0.0, 1.0 - (fr - up) / float(down))
        if level <= 0.0:
            return
        # Scale the ADDED rgb by the ramp level: under BLEND_RGB_ADD, Surface.
        # set_alpha is IGNORED (SDL adds the full source RGB regardless), so the
        # additive amount MUST be baked into the fill color or the overlay adds the
        # full rgb every frame and whites out the scene (the old set_alpha was a
        # silent no-op; a per-frame pixel-diff exposed it).  peak/255 caps the
        # contribution so the band ramp (the faithful sky flash) shows through.
        amt = (self.FLASH_OVERLAY_PEAK / 255.0) * level
        ov = pygame.Surface((self.w, self.h))
        ov.fill(tuple(int(c * amt) for c in f["rgb"]))
        surf.blit(ov, (0, 0), special_flags=pygame.BLEND_RGB_ADD)

    def _draw_bolts(self, surf, state):
        """Stroke active hostile-sky lightning bolts (hazard.active_bolts).  Each
        entry is one polyline (trunk or branch from hazard.lightning_bolt); drawn
        bright blue-white with a glow underlay, fading as its frame ages.  The
        flash colour mirrors FUN_480f_0219's (0xff,0x3f,0x3f) hot ramp tinting the
        bolt core white-hot."""
        bolts = getattr(state, "active_bolts", None)
        if not bolts:
            return
        for b in bolts:
            pts = b["pts"]
            if len(pts) < 2:
                continue
            fade = max(0, 6 - b.get("frame", 0))
            core = (255, 255, min(255, 200 + fade * 8))
            glow = (90, 120, 255)
            pygame.draw.lines(surf, glow, False, pts, 3)
            pygame.draw.lines(surf, core, False, pts, 1)

    def _draw_napalm(self, surf, state):
        spots = napalm.spots(state)
        for size, colour in ((4, (200, 30, 0)), (3, (255, 130, 0)), (1, (255, 240, 130))):
            for x, y in zip(spots[::2], spots[1::2]):
                pygame.draw.circle(surf, colour, (x, y), size)

    SHIELD_SWATCH = 16               # 16x16 swatch, matching the binary's cell
    _SHIELD_FADE_FRAMES = 51         # FUN_4191_0034.c:37 / _0455.c:50 (0x33)

    def _draw_shield_swatch(self, surf, state, t, x, y):
        """The status-bar shield swatch + its 51-frame fade (FUN_4191_0455.c:50-64
        fade-IN on activate, FUN_4191_0034.c:37-45 fade-OUT on collapse).  The
        swatch is the player's shield colour scaled by a brightness factor: the
        binary ramps it by iVar2/0x3f (activate, 0->full) and (0x3c-iVar2)/0x3c
        (collapse, full->dim) across 51 frames.  This is the real shield ANIMATION;
        the tank ring is static.  No fade and no shield up -> nothing drawn."""
        fades = getattr(state, "shield_fades", None)
        fade = fades.get(t.player_index) if fades else None
        if fade is not None:
            fr = min(self._SHIELD_FADE_FRAMES, fade["frame"])
            if fade["dir"] > 0:                  # activate: 0 -> full
                level = fr / float(self._SHIELD_FADE_FRAMES)
            else:                                # collapse: full -> dim
                level = max(0.0, 1.0 - fr / float(self._SHIELD_FADE_FRAMES))
        elif t.shield_hp > 0:
            level = 1.0                          # steady shield: full-brightness swatch
        else:
            return                               # no shield, no fade: nothing
        base = tuple(int(c) for c in self._active[t.color])
        col = tuple(int(c * level) for c in base)
        sz = self.SHIELD_SWATCH
        pygame.draw.rect(surf, col, (x, y, sz, sz))
        pygame.draw.rect(surf, (90, 90, 90), (x, y, sz, sz), 1)

    # -------------------------------------------------------------------- HUD
    # The faithful in-round HUD (SCREENS.md sections 8a-8c; catalog 04 section 5).
    # Top control bar layout (manual SCORCH.DOC:L360):
    #   Power: 345      Angle: 35                <name>           <icon> 3 Dirt Clod
    # The bar is direct-draw (not a 4f19 dialog).  The Wind indicator is drawn in
    # the sky upper-right (section 8b), NOT on the bar.  The Status Bar (section
    # 8c) is a second line, only when cfg STATUS_BAR is ON.
    BAR_H = 22

    def _hud_angle(self, angle):
        """Map the internal 0-180 angle (0=E, 90=up, 180=W) to the original's
        0-90 elevation plus a side letter.  Manual shows Angle 0..90 (section 8a)."""
        if angle <= 90:
            return angle, "R"           # pointing East (right)
        return 180 - angle, "L"         # pointing West (left)

    def _draw_hud(self, surf, state):
        t = state.current_shooter
        # in-round click hit-boxes are recorded here as they are drawn so the
        # ingame mouse layer (ingame.py) tests against the exact on-screen rects
        # at the live resolution (no duplicated layout constants).  Cleared every
        # frame; keyed by control name.  Faithful to FUN_38b5_096e (status-bar
        # hit-boxes) and section 8a (click the name -> Tank Control Panel).
        state._hud_hitboxes = {}
        # top control bar (~Icon Bar, strings_clean.txt:1351; cfg ICON_BAR, default
        # ON).  When OFF the player has hidden the bar, so both the bar surface AND
        # the Power/Angle/name/weapon clusters that live on it are skipped (they
        # have no home off the bar).  The Status Bar gate below is independent
        # (cfg STATUS_BAR); the Choose Target prompt below sits over the playfield,
        # not on the bar, so it is NOT gated on ICON_BAR.
        if state.cfg.is_on("ICON_BAR"):
            bar = pygame.Surface((self.w, self.BAR_H))
            bar.set_alpha(190)
            bar.fill((0, 0, 0))
            surf.blit(bar, (0, 0))
            if t is not None:
                elev, side = self._hud_angle(t.angle)
                # left cluster: Power and Angle (labels [V 1316/1317], value "%s: %d").
                # Record each word's drawn rect so the ingame mouse layer can click it
                # (Power/Angle: LEFT=-1, RIGHT=+1, hold-repeat; INTERACTION.md TABLE A).
                pw_txt = f"Power: {int(t.power)}"
                self._text(surf, pw_txt, 6, 4)
                state._hud_hitboxes["power"] = pygame.Rect(
                    6, 4, self.font.size(pw_txt)[0], self.font.get_height())
                an_txt = f"Angle: {elev}{side}"
                self._text(surf, an_txt, 150, 4)
                state._hud_hitboxes["angle"] = pygame.Rect(
                    150, 4, self.font.size(an_txt)[0], self.font.get_height())
                # centre: current player name (from the player record)
                ncol = tuple(int(c) for c in self._active[t.color])
                nr = self.font.render(t.name, True, ncol)
                nx = self.w // 2 - nr.get_width() // 2
                # shield SWATCH fade just left of the name (the binary's player
                # status-bar swatch; the 51-frame fade is the real shield animation,
                # FUN_4191_0034/_0455).  Drawn for the current shooter.
                self._draw_shield_swatch(surf, state, t, nx - 22, 3)
                surf.blit(nr, (nx, 4))
                # click the name -> open the Tank Control Panel (section 8a / 5c)
                state._hud_hitboxes["name"] = pygame.Rect(nx, 4, nr.get_width(), nr.get_height())
                # far right: weapon icon + remaining count + weapon name ("%s %d %s")
                self._draw_weapon_readout(surf, t, state)
        # Choose Target banner while the guided-shot picker is live (the prompt
        # the player clicks/keys an enemy under).  String [V] file 0x58a4e =
        # b'Choose Target' (FUN_1a69_0002; STRING_AUDIT_INGAME P2 #4).  Gated
        # strictly on the existing picker predicate; placement (centred just below
        # the bar) is INTERP -- the original's pixel origin is not pinned.
        if ingame._in_choose_target(state):
            ct = "Choose Target"
            ctw = self.font.size(ct)[0]
            self._text(surf, ct, self.w // 2 - ctw // 2, self.BAR_H + 6,
                       color=(255, 255, 120))
        # optional second-line status bar (cfg STATUS_BAR, default OFF)
        if state.cfg.is_on("STATUS_BAR") and t is not None:
            self._draw_status_bar(surf, state, t)

    def _draw_weapon_readout(self, surf, t, state=None):
        """Far-right of the bar: weapon icon glyph, then the weapon label.
        FUN_38b5_1298.c:26-35 picks the format by slot: slot 0 (Baby Missile)
        prints the NAME ALONE ("%s", DS 0x57d8); every other slot prints
        "<count>: <name>" ("%d: %s", DS 0x57db).  The unlimited Baby Missile shows
        no count here (the live 99 lives in the shop/inventory Owned column, not
        the HUD).  Clicking this readout cycles the selected weapon; the drawn rect
        is recorded for hit-testing."""
        slot = t.selected_weapon
        item = weapons.ITEMS[slot]
        name = item.name
        label = name if slot == weapons.SLOT_BABY_MISSILE else f"{t.inventory[slot]}: {name}"
        tw = self.font.size(label)[0]
        icon_w = 14
        x_icon = self.w - 8 - tw - icon_w - 4
        self._draw_weapon_icon(surf, x_icon, 3, icon_w, item)
        self._text(surf, label, x_icon + icon_w + 4, 4)
        if state is not None:
            # whole readout (icon + label) is the clickable weapon-cycle target
            state._hud_hitboxes["weapon"] = pygame.Rect(
                x_icon, 2, (self.w - 8) - x_icon, self.font.get_height() + 2)

    def _draw_weapon_icon(self, surf, x, y, sz, item):
        """Blit the real per-weapon Table-A icon by slot (FUN_2f71_01a3(x,y,
        weapon_index)) through the shop's authored band-0xAA palette -- the same
        icon the shop and inventory show, not a category-shared one."""
        try:
            spr = sprites.get_sprite("A", item.idx, color=sprites.WEAPON_ICON_BASE,
                                     pal=sprites.weapon_icon_palette(), scale=1)
            if spr is not None:
                surf.blit(spr, (x, y + 1))
        except Exception:
            pygame.draw.circle(surf, (235, 235, 235), (x + sz // 2, y + sz // 2), 3)

    def _hud_bottom(self, state):
        """Y of the bottom of the top HUD bars, so sky overlays (the wind readout)
        sit BELOW them instead of under the status row.  Icon bar occupies
        0..BAR_H; the optional status bar occupies BAR_H..BAR_H+18.  Mirrors the
        binary anchoring the wind to the playfield top ef40, which the status row
        PUSHES DOWN (FUN_323a_02bd: ef40 = rows*14 + 10)."""
        bottom = self.BAR_H if state.cfg.is_on("ICON_BAR") else 0
        if state.cfg.is_on("STATUS_BAR") and state.current_shooter is not None:
            bottom = max(bottom, self.BAR_H + 18)
        return bottom

    def _draw_wind(self, surf, state):
        """Wind indicator drawn in the sky, upper-right (section 8b): the word
        Wind + a left/right arrow + the speed; or 'No Wind' when zero."""
        wind = int(state.cfg.wind)
        margin = 8
        top = self._hud_bottom(state) + 6
        if wind == 0:
            r = self.font.render("No Wind", True, (235, 235, 235))
            surf.blit(r, (self.w - margin - r.get_width(), top))
            return
        speed = abs(wind)
        lbl = self.font.render("Wind", True, (235, 235, 235))
        num = self.font.render(str(speed), True, (235, 235, 235))
        arrow_w = 26
        total = lbl.get_width() + 6 + arrow_w + 6 + num.get_width()
        x = self.w - margin - total
        surf.blit(lbl, (x, top))
        ax = x + lbl.get_width() + 6
        ay = top + lbl.get_height() // 2
        self._draw_wind_arrow(surf, ax, ay, arrow_w, wind > 0)
        surf.blit(num, (ax + arrow_w + 6, top))

    def _draw_wind_arrow(self, surf, x, y, w, pointing_right):
        col = (255, 255, 120)
        if pointing_right:
            pygame.draw.line(surf, col, (x, y), (x + w, y), 2)
            pygame.draw.lines(surf, col, False,
                              [(x + w - 6, y - 5), (x + w, y), (x + w - 6, y + 5)], 2)
        else:
            pygame.draw.line(surf, col, (x, y), (x + w, y), 2)
            pygame.draw.lines(surf, col, False,
                              [(x + 6, y - 5), (x, y), (x + 6, y + 5)], 2)

    def _draw_status_bar(self, surf, state, t):
        """Optional second line (section 8c).  Manual layout (SCORCH.DOC:L394);
        none of the bracket tokens are binary strings, reproduced per manual:
          Max: 1000  N [batt]  N [para]  N [shlds] X%  N [guid]  N [trig]  N [fuel]
        Max = 10x remaining power (0 = dead)."""
        y = self.BAR_H
        bar = pygame.Surface((self.w, 18))
        bar.set_alpha(190)
        bar.fill((0, 0, 0))
        surf.blit(bar, (0, y))
        maxv = 0 if t.health <= 0 else int(t.power) * 10
        batt = t.inventory[weapons.SLOT_BATTERY]
        para = t.inventory[weapons.SLOT_PARACHUTE]
        shld_n = sum(t.inventory[s] for s in weapons.SHIELD_SLOTS)
        shld_pct = self._shield_pct(t)
        guid = sum(t.inventory[i] for i in range(weapons.NUM_ITEMS)
                   if weapons.ITEMS[i].category == "guidance")
        trig = t.inventory[weapons.SLOT_CONTACT_TRIGGER]
        fuel = t.inventory[weapons.SLOT_FUEL]
        # Drawn as segments (separated by three spaces, as before) so each cell
        # gets its own hit-box; the visible text is identical to the old single
        # string.  (key, text, clickable-control-name) - section 5b: the status
        # bar gives fast access to the control-panel items.
        cells = [
            (None,    f"Max: {maxv}"),
            ("batt",  f"{batt} [batt]"),
            ("para",  f"{para} [para]"),
            ("shld",  f"{shld_n} [shlds] {shld_pct}%"),
            ("guid",  f"{guid} [guid]"),
            ("trig",  f"{trig} [trig]"),
            ("fuel",  f"{fuel} [fuel]"),
        ]
        sep_w = self.font.size("   ")[0]
        x = 6
        ty = y + 2
        for key, text in cells:
            w = self.font.size(text)[0]
            self._text(surf, text, x, ty)
            if key is not None:
                state._hud_hitboxes["status_" + key] = pygame.Rect(
                    x, ty, w, self.font.get_height())
            x += w + sep_w

    def _shield_pct(self, t):
        """Active shield's remaining HP as a percent of its full HP."""
        if t.shield_hp <= 0 or not t.shield_item:
            return 0
        full = weapons.ITEMS[t.shield_item].params.get("hp", 100)
        return int(max(0, min(100, t.shield_hp * 100 / max(1, full))))

    def _text(self, surf, s, x, y, color=(230, 230, 230)):
        surf.blit(self.font.render(s, True, color), (x, y))

    def banner(self, surf, lines, sub=None):
        ov = pygame.Surface((self.w, self.h))
        ov.set_alpha(150)
        ov.fill((0, 0, 0))
        surf.blit(ov, (0, 0))
        y = self.h // 2 - 40
        for ln in lines:
            r = self.bigfont.render(ln, True, (255, 255, 120))
            surf.blit(r, (self.w // 2 - r.get_width() // 2, y))
            y += 34
        if sub:
            r = self.font.render(sub, True, (220, 220, 220))
            surf.blit(r, (self.w // 2 - r.get_width() // 2, y + 8))
