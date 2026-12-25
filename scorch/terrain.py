"""Terrain: the destructible dirt layer as a pixel framebuffer.

Key architectural finding (catalog 11 section 2.1): there is NO height array.
Terrain lives as pixels; "dirt" is any pixel whose palette index is in the dirt
band (0x50, 0x58..0x68).  Here the framebuffer is a numpy (W,H) uint8 index
plane - exactly the VGA framebuffer - and read/write-pixel are array indexing
(the DAT_5f38_eef8/eef4 indirection).

Generation = 1D midpoint displacement (MECHANICS addenda), optionally replaced
by a scanned .MTN range with probability MTN_PERCENT.  One filled-circle
primitive both carves craters (clears dirt) and deposits dirt, switched by color
(catalog 11 section 2.3/2.4).  Dirt settle = per-column gravity (section 2.5).
"""
import numpy as np

from . import constants as C


class Terrain:
    def __init__(self, width, height):
        self.w = width
        self.h = height
        # grid[x, y] = palette index.  Matches pygame surfarray.pixels2d layout.
        self.grid = np.zeros((width, height), dtype=np.uint8)
        self.has_roof = False       # CAVERN rock ceiling: attached, so it never falls

    # ---- pixel access (DAT_5f38_eef8 / eef4) ----
    def read(self, x, y):
        if 0 <= x < self.w and 0 <= y < self.h:
            return int(self.grid[x, y])
        return C.COL_SKY

    def write(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            self.grid[x, y] = color

    def is_dirt(self, x, y):
        return C.is_dirt(self.read(x, y))

    def is_solid(self, x, y):
        return C.is_solid(self.read(x, y))

    def drop_to_footprint(self, cx, half_width):
        """Seat row for a tank at column `cx`.  FACT, FUN_33a1_08e7 (the conform that
        actually WRITES the placed tank's y at tank+0x10, 08e7:36): it seats on the
        CENTER column -- scan UP from the floor DAT_5f38_ef38 at x=tank+0xe to the
        first non-dirt row (08e7:20-36), i.e. column_top(cx)-1 -- then level_under_tank
        flattens the [-half_width..+half_width] footprint to that height (the carve /
        fill loops 08e7:38-75).  So the placed y is the center-column surface, NOT a
        full-footprint support test.  column_top() already skips a top-attached CAVERN
        ceiling, so this seats on the floor below the roof, never inside it.

        REGRESSION FIXED (user Image #1): a prior rewrite required the ENTIRE footprint
        be dirt-below AND sky-at-row simultaneously.  Those two clauses are
        unsatisfiable on any non-flat footprint -- a column over a peak is solid at
        every row below its own surface -- so the scan fell through to `self.h - 2`
        and every tank spawned on the screen floor under a full column of dirt.
        FUN_4a4c_0fbf's full-footprint drop is the post-fall SETTLE, not the placement
        y-setter; conform overwrites that y with the center seat regardless."""
        return max(2, min(self.h - 2, self.column_top(cx) - 1))

    def column_top(self, x):
        """GROUND surface row of a column: the topmost dirt that has open sky
        ABOVE it.  A top-attached solid band (the CAVERN ceiling stamped by
        hazard.install_cavern_ceiling) is SKIPPED, so tanks and shells use the
        floor below it, not the roof -- otherwise placement dropped tanks at y=2
        INSIDE the cavern ceiling (a round could start with an instant loss).
        Returns self.h for an empty or fully-filled column."""
        if not (0 <= x < self.w):
            return self.h
        col = self.grid[x]
        solid = (col == C.COL_DIRT) | ((col >= C.DIRT_SHADE_LO) & (col <= C.DIRT_SHADE_HI))
        if not solid[0]:                          # normal: sky at the top
            idx = int(np.argmax(solid))
            return idx if solid[idx] else self.h
        # column starts solid (cavern ceiling): skip it + the sky gap to the ground
        gap = int(np.argmax(~solid))              # first sky row below the ceiling
        if solid[gap]:                            # no sky at all -> fully filled
            return self.h
        sub = solid[gap:]
        idx = int(np.argmax(sub))
        return gap + idx if sub[idx] else self.h

    def roof_bottom(self, x, y):
        """First open row below the cavern roof if (x, y) is part of the roof, else None."""
        if not self.has_roof or not (0 <= x < self.w and 0 <= y < self.h):
            return None
        col = self.grid[x]
        solid = (col == C.COL_DIRT) | ((col >= C.DIRT_SHADE_LO) & (col <= C.DIRT_SHADE_HI))
        if solid.all() or not solid[:y + 1].all():
            return None
        return int(np.argmin(solid))

    # ---- generation ----
    def generate(self, cfg, rng, mtn_files=None):
        self.grid[:] = C.COL_SKY
        self.has_roof = False
        # Use the real scanned .MTN mountains when available (the user-chosen
        # terrain source); MTN_PERCENT gates the blend with procedural land, but
        # default to mountains-present when files exist.
        heights = None
        if mtn_files:
            pct = max(int(cfg.MTN_PERCENT), 60)     # favor real mountains
            if rng.chance(pct, 100):
                path = mtn_files[rng.pick(len(mtn_files))]
                heights = self._from_mtn(path, rng)
        if heights is None:
            heights = self._midpoint(cfg, rng)
        self._rasterize(heights, rng)

    def _midpoint(self, cfg, rng):
        w, h = self.w, self.h
        heights = [0.0] * w
        # Slope (LAND2): endpoint height difference; Bumpiness (LAND1): roughness.
        if cfg.is_on("RANDOM_LAND"):
            bump, slope, flat = 100, 50, False
        else:
            bump, slope, flat = cfg.LAND1, cfg.LAND2, cfg.is_on("FLATLAND")
        # FULL MOUNTAINS: large vertical relief so peaks reach the top of the
        # (tall 360x480) screen and valleys drop near the floor.  Bumpiness adds
        # amplitude; Slope tilts the baseline.
        base = h * 0.55
        amp = (0.45 + (bump / 100.0) * 0.45) * h   # peak-to-baseline relief
        # EQUAL endpoints: the binary builds the heightfield with
        # FUN_2d4f_0645(iVar1, iVar1, ...), so cf60[0] == cf60[last] -- the recovered
        # midpoint generator (FUN_2d4f_071d/_0645) has NO slope/tilt term.  The prior
        # slope_amt (driven by LAND2, FORCED to 50 under RANDOM_LAND) invented the
        # near-monotonic sky-to-dirt diagonal ramp the binary cannot produce (the
        # user's Image #4).  FLAG: LAND2/Slope's real effect, if any, lives in the
        # unrecovered terrain-style layer (FUN_323a_* vtable build); this matches the
        # recovered generator core only.  `slope` is left bound but no longer tilts.
        heights[0] = base
        heights[-1] = base
        rough = amp

        def disp(l, r, rgh):
            if r - l < 2:
                return
            m = (l + r) // 2
            heights[m] = (heights[l] + heights[r]) / 2.0 + rng.uniform(-1.0, 1.0) * rgh
            disp(l, m, rgh * 0.58)                  # >0.5 keeps rugged mountain detail
            disp(m, r, rgh * 0.58)

        disp(0, w - 1, rough)

        if cfg.is_on("RANDOM_LAND"):
            # Scale the land to fit, instead of cutting tall peaks off flat at the
            # top.  Each round picks its own height, from low hills to mountains.
            peak, valley = rng.uniform(0.25, 0.6) * h, 0.9 * h
            lo, hi = min(heights), max(heights)
            stretch = (valley - peak) / max(hi - lo, 1.0)
            return [peak + (y - lo) * stretch for y in heights]

        top_margin = h * 0.05                       # peaks may climb near the top
        floor = h - 2
        peak_cap = h * 0.28                         # FLATLAND clamps peaks
        for x in range(w):
            hh = heights[x]
            if flat and hh < peak_cap:
                hh = peak_cap
            heights[x] = min(floor, max(top_margin, hh))
        return heights

    def _from_mtn(self, path, rng):
        """Surface heights from a real scanned .MTN file (port.mtn decoder).
        The .MTN silhouette (surface row per column, 0..mtn_height) is windowed
        / scaled to the playfield width and mapped into the screen's vertical
        play area so peaks rise high and valleys drop toward the floor."""
        from port import mtn
        prof = mtn.surface_profile(path)
        surf = prof["surface"].astype(float)          # native per-column top row
        mw, mh = prof["width"], prof["height"]
        if mw >= self.w:                               # wide range -> random slice
            start = rng.pick(mw - self.w + 1)
            samp = surf[start:start + self.w]
        else:                                          # narrow -> scale up
            xs = np.linspace(0, mw - 1, self.w)
            samp = np.interp(xs, np.arange(mw), surf)
        samp = np.asarray(samp, dtype=float)
        # NORMALIZE the slice into the screen's play band.  The raw .MTN
        # surface_row (= mtn height - column count) is tiny or even NEGATIVE for
        # very tall columns; the old absolute map (samp / mh) turned those into
        # dirt from row 0, so tanks spawned at y=2 on an 80%-dirt wall and a round
        # could start with an instant loss.  Per-slice min(tallest)->peak near the
        # top, max(shortest)->valley near the floor, guaranteeing a varied,
        # playable surface every round with sky headroom at the top.
        top = self.h * 0.12
        floor = self.h - 2
        lo, hi = float(samp.min()), float(samp.max())
        if hi - lo < 1e-6:
            norm = np.full_like(samp, 0.6)             # flat slice -> low plateau
        else:
            norm = (samp - lo) / (hi - lo)
        heights = top + norm * (floor - top)
        return [float(v) for v in heights]

    def _rasterize(self, heights, rng):
        """Fill SOLID dirt from each column's surface down to the floor, shaded
        by depth (light crust -> mid body -> darker base).  Not per-pixel random
        (that rendered as noise); the original fills solid earth with a crust."""
        h = self.h
        crust = C.DIRT_SHADE_HI            # 0x68 bright surface crust
        body = C.DIRT_SHADE_LO + 8         # 0x60 mid dirt
        deep = C.DIRT_SHADE_LO + 3         # 0x5b darker at depth
        for x in range(self.w):
            top = max(0, min(h - 1, int(round(heights[x]))))
            n = h - top
            if n <= 0:
                continue
            col = self.grid[x]
            col[top:h] = body
            # darken the lower third
            mid = top + (n * 2) // 3
            if mid < h:
                col[mid:h] = deep
            # 2px bright crust at the surface
            col[top:min(h, top + 2)] = crust

    # ---- destruction primitives (shared filled circle, switched by color) ----
    def _circle_mask(self, cx, cy, r):
        x0, x1 = max(0, cx - r), min(self.w, cx + r + 1)
        y0, y1 = max(0, cy - r), min(self.h, cy + r + 1)
        if x0 >= x1 or y0 >= y1:
            return None
        ys, xs = np.ogrid[y0:y1, x0:x1]
        mask = (xs - cx) ** 2 + (ys - cy) ** 2 <= r * r
        return x0, x1, y0, y1, mask.T  # transpose to (x,y) order

    def clear_index_band(self, lo, hi, fill=None):
        """Reset every pixel whose index is in [lo..hi] back to `fill` (default
        sky).  Used to retire the digger trail glow band (0xAF..0xB8) once its
        palette cycle ends: FUN_352c_00c9.c:143-152 sweeps the bored columns and
        restores the carved cells via the background renderer (FUN_42c2_1519), so
        the tunnel reads as empty bore, not as a solid glow band, afterwards."""
        if fill is None:
            fill = C.COL_SKY
        band = (self.grid >= lo) & (self.grid <= hi)
        if band.any():
            self.grid[band] = fill

    def carve_circle(self, cx, cy, r):
        """Crater: clear dirt pixels in the circle (set to sky)."""
        m = self._circle_mask(cx, cy, int(r))
        if not m:
            return
        x0, x1, y0, y1, mask = m
        sub = self.grid[x0:x1, y0:y1]
        dirt = (sub == C.COL_DIRT) | ((sub >= C.DIRT_SHADE_LO) & (sub <= C.DIRT_SHADE_HI))
        sub[mask & dirt] = C.COL_SKY

    def deposit_circle(self, cx, cy, r):
        """Dirt weapon: stamp a sphere of dirt (same circle, dirt color)."""
        m = self._circle_mask(cx, cy, int(r))
        if not m:
            return
        x0, x1, y0, y1, mask = m
        sub = self.grid[x0:x1, y0:y1]
        sub[mask] = C.DIRT_SHADE_LO + 8     # solid mid dirt (not per-pixel noise)

    def level_under_tank(self, cx, seat_y, half_width):
        """Conform the terrain to the tank: carve a flat seat so the tank body
        sits level even on a slope (the "notch" under each tank).  FACT, byte
        for byte from FUN_33a1_08e7 ("conform tank to terrain"), called from the
        per-round placement FUN_33a1_0a43 after the drop-settle FUN_4a4c_0fbf:

          - seat_y = ground top under the tank CENTER column (08e7:21-36 scans up
            from the floor at x=cx while dirt 0x50..0x68; the first sky row is the
            seat).  The port already computes this as column_top(cx)-1, passed in.
          - CARVE: across the footprint [cx-half_width .. cx+half_width], every
            dirt pixel AT OR ABOVE seat_y is erased to sky (08e7:37-56, the
            FUN_42c2_1519 sky-restore loop walking iVar7 up to (ef40+ef38)/2).
            This removes the high-side dirt that would otherwise bury the level
            base.  Upper bound = mid of the clip rect; here ef40=0, ef38=h, so
            self.h//2.
          - FILL: across the same span, every sky pixel BELOW seat_y down to the
            floor is filled with dirt (08e7:57-75, the FUN_323a_0c20 dirt-plotter
            loop walking iVar7 down to ef38=floor).  This plugs the low-side gap
            so the shelf is solid up to the seat.

        Net end state: every column in the span has its surface at seat_y+1, a flat
        shelf at the center-column height -- the tank rests flat.  The binary's two
        loops SHORT-CIRCUIT on the first all-clear (carve) / all-solid (fill) row,
        so the carve never reaches a detached cavern ceiling and the fill never
        runs past the existing surface to the floor.  An earlier vectorised form
        ignored that short-circuit -- it carved every dirt row up to row 0 and
        filled every sky row down to the floor, which cut a SLOT to the screen top
        and a PILLAR to the floor for a tank seated above a cavern void / under a
        ceiling (the reported "spire" + vertical-line artifacts).  The per-column
        form below restores the short-circuit.  half_width = 7 (objects.py:78,
        tank+0x08), so the footprint is 15px -- the same width as the 15px min tank
        spacing (FUN_4a4c_0ee9, +0xf)."""
        x0 = max(0, cx - half_width)
        x1 = min(self.w, cx + half_width + 1)
        if x0 >= x1:
            return
        h = self.h
        seat = max(0, min(h - 1, int(seat_y)))
        DIRT = C.DIRT_SHADE_LO + 8
        reach = max(8, 2 * half_width + 2)        # bound: only the immediate notch

        def _is_dirt(v):
            return v == C.COL_DIRT or (C.DIRT_SHADE_LO <= v <= C.DIRT_SHADE_HI)

        for x in range(x0, x1):
            col = self.grid[x]
            # carve the high-side bump down to the shelf: walk UP from the seat
            # erasing CONTIGUOUS dirt, stopping at the first sky (08e7's all-clear
            # short-circuit -> never punches a detached ceiling), bounded by reach.
            yy = seat
            lo = max(0, seat - reach)
            while yy >= lo and _is_dirt(col[yy]):
                col[yy] = C.COL_SKY
                yy -= 1
            # fill the low-side gap up to the shelf: walk DOWN from seat+1 depositing
            # over CONTIGUOUS sky, stopping at the first dirt (08e7's all-solid
            # short-circuit -> never pillars past the surface), bounded by reach.
            yy = seat + 1
            hi = min(h, seat + 1 + reach)
            while yy < hi and not _is_dirt(col[yy]):
                col[yy] = DIRT
                yy += 1

    def carve_wedge(self, cx, cy, r, half_angle_deg=45, aim_deg=90):
        """Riot Charge/Blast: clear a wedge of dirt CENTERED ON THE TURRET AIM.
        Byte-exact geometry (RECOVERED_FP.md T1, FUN_3f76_000d + tables
        5f38:60f8/60fc): angular span [aim-H, aim+H], radial extent r rings.
        H = 45deg (Riot Charge) / 60deg (Riot Blast); aim_deg = the firing tank's
        turret angle (0=E, 90=up, 180=W).  Default aim 90 = straight up.  (The old
        version hardcoded 35deg straight up, ignoring the turret.)"""
        import math
        a0 = math.radians(aim_deg - half_angle_deg)
        a1 = math.radians(aim_deg + half_angle_deg)
        steps = max(1, int(math.degrees(a1 - a0)))      # ~1deg spokes (DAT_5f38_6108)
        for k in range(steps + 1):
            ang = a0 + (a1 - a0) * k / steps
            dxu, dyu = math.cos(ang), -math.sin(ang)    # screen-up = -sin (y grows down)
            for rr in range(1, int(r) + 1):
                px, py = int(cx + dxu * rr), int(cy + dyu * rr)
                if self.is_dirt(px, py):
                    self.write(px, py, C.COL_SKY)

    # ---- dirt settle / collapse (catalog 11 section 2.5) ----
    def settle(self, cfg, rng, x_lo=0, x_hi=None):
        """Per-column gravity: unsupported dirt falls.  Gated by SUSPEND_DIRT
        (DAT_5f38_5158 = 100 - SUSPEND_DIRT; settle prob = 5158/100)."""
        s5158 = 100 - cfg.SUSPEND_DIRT
        if s5158 <= 0:
            return
        if s5158 != 100 and not rng.chance(s5158, 100):
            return
        if x_hi is None:
            x_hi = self.w
        x_lo = max(0, x_lo)
        x_hi = min(self.w, x_hi)
        for x in range(x_lo, x_hi):
            self._settle_column(x)

    def _settle_column(self, x):
        """Drop the single topmost SUSPENDED dirt run in column x onto the solid
        below it, preserving every other void (caves, tunnels, overhangs) and any
        dirt already resting on dirt/floor.

        Model (FACT, catalog 11 section 2.5 lines 284-286, fully recovered):
        FUN_2a1e_0007 starts the scan at the top, FUN_2a1e_0059 detects one
        contiguous dirt run (0x50..0x68) sitting ABOVE a `<0x50` gap = "suspended
        dirt" and records its top + landing row (FUN_2a1e_0059.c:14-40); the
        animate loop drops THAT run one pixel per pass until it rests on solid
        (FUN_2a1e_0107.c:29-78).  Only ONE record exists per column per settle
        (FUN_2a1e_0107.c:33 increments the record count once per column), and the
        loop re-checks only the runs found at scan time (FUN_2a1e_0107.c:42-64) --
        it does NOT rescan for runs that become suspended after a lower run lands.
        INTERP: the terminal state of that one-pixel animation for a single run is
        the run translated down to rest on the next solid; a deeper second gap is
        left untouched, which is what keeps a bored channel / cave standing rather
        than full-column compaction (the prior port behavior, which erased voids).

        Encoding (catalog 11 line 243): `<0x50` = sky/gap, `0x50..0x68` = dirt,
        `>=0x69` = object; here the bottom boundary (self.h) is the solid floor."""
        col = self.grid[x]
        h = self.h
        is_d = (col == C.COL_DIRT) | ((col >= C.DIRT_SHADE_LO) & (col <= C.DIRT_SHADE_HI))
        # Scan DOWN from the top (FUN_2a1e_0007 default start = DAT_5f38_ef40) for
        # the first dirt run; record it iff a gap sits directly below it.
        y = 0
        while y < h:
            if not is_d[y]:                        # skip sky/gap above the run
                y += 1
                continue
            top = y                                # FUN_2a1e_0059: run start (dirt)
            while y < h and is_d[y]:               # walk through the dirt body
                y += 1
            run_bottom = y                         # first non-dirt row below the run
            if top == 0 and self.has_roof:         # the cavern ceiling holds itself up
                continue
            if run_bottom >= h:
                return                             # run rests on the floor: not suspended
            # run_bottom is a gap (sky).  Find the landing: the next solid below the
            # gap (FUN_2a1e_0059 records top + landing); the floor (h) is solid.
            gap = run_bottom
            land = gap
            while land < h and not is_d[land]:     # descend the gap to the next dirt
                land += 1
            drop = land - run_bottom               # rows of empty gap to fall through
            if drop <= 0:                          # no gap (defensive): not suspended
                return
            run_len = run_bottom - top
            vals = col[top:run_bottom].copy()       # preserve the per-pixel shades
            col[top:run_bottom] = C.COL_SKY         # erase the old run (gap opens above)
            col[top + drop:run_bottom + drop] = vals  # re-plot it `drop` rows lower
            return                                  # ONE run per column per settle

    def support_count(self, cx, base_y, half_width):
        """Count of SOLID-DIRT pixels directly under the tank footprint, one row
        below (FUN_2975_0318:28-40 / FUN_2975_01a6:32-41: '< 3 support => fall').

        The engine's predicate reads `pixel < 0x69` against ITS framebuffer
        encoding (where the freshly-cleared crater and out-of-band values are
        >= 0x69 and tank bodies decode from the < 0x50 band).  This port encodes
        the plane differently -- dirt in [0x50..0x68], sky = 0x00 -- so the
        behaviorally-faithful support test here is "is the pixel below DIRT"
        (is_solid: dirt or an object pixel >= 0x69).  Carving dirt drops the
        count below 3 and the tank falls, matching the feature."""
        cnt = 0
        y = base_y + 1
        for dx in range(-half_width, half_width + 1):
            if self.is_solid(cx + dx, y):
                cnt += 1
        return cnt

    def is_supported(self, cx, base_y, half_width):
        """Negation of the will-fall scan (FUN_2975_0318:41-43 /
        FUN_2975_01a6:34-51): a tank rests when >= 3 support pixels under the
        footprint, OR any of the three center columns (dx in {-1,0,+1}) is solid
        one row below.  Stop-falling predicate used by the per-pixel fall walk."""
        y = base_y + 1
        cnt = 0
        for dx in range(-half_width, half_width + 1):
            if self.is_solid(cx + dx, y):
                cnt += 1
        if cnt >= C.TANK_FALL_SUPPORT_PIXELS:             # 3+ support
            return True
        for dx in (-1, 0, 1):                             # any center column solid
            if self.is_solid(cx + dx, y):
                return True
        return False
