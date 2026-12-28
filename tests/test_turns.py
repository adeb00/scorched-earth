"""Tests for the turn runner used by the online version.

Run from the project root:  python -m unittest tests.test_turns
"""
import base64
import json
import random
import subprocess
import sys
import unittest
import zlib
from pathlib import Path
from unittest import mock

import numpy as np

from scorch import ai, constants as C, hazard, napalm, turns, weapons
from scorch.config import Config
from scorch.game import AIM, GAME_OVER, ROUND_END, SHOP

ROOT = Path(__file__).resolve().parent.parent
ROUND_TURNS = 40


def make_game(seed, humans=2, ais=3, rounds=2, **settings):
    cfg = Config()
    cfg.MAXROUNDS, cfg.INITIAL_CASH = rounds, 50000
    for key, value in settings.items():
        setattr(cfg, key, value)
    players = [{"name": f"H{i}"} for i in range(humans)]
    players += [{"name": f"C{i}", "ai_class": 3 + i} for i in range(ais)]
    return turns.new_game(cfg, 960, 440, players, seed)


def play(seed, reload=False, **kw):
    """Play a whole game as a generator, yielding (game, replay) per turn.

    The humans shoot at random and mostly miss, so a round is ended after
    ROUND_TURNS turns."""
    gs, choose = make_game(seed, **kw), random.Random(seed)
    turns_left = ROUND_TURNS
    while True:
        if reload:
            gs = turns.load_game(turns.dump_game(gs))
        if gs.phase == GAME_OVER:
            return
        if gs.phase == SHOP:
            gs.run_ai_buys()
            gs.begin_next_round()
            turns_left = ROUND_TURNS
        elif gs.phase == ROUND_END:
            gs.proceed_after_round()
        elif turns_left == 0:
            gs.mass_kill()
        else:
            turns_left -= 1
            if gs.phase == AIM:
                turns.take_shot(gs, gs.current_shooter.player_index,
                                choose.randrange(20, 161), choose.randrange(200, 900), 0)
            yield gs, turns.play_turn(gs)


def fingerprint(gs, replay):
    return zlib.crc32(json.dumps(replay).encode()), [t.cash for t in gs.tanks]


class TurnTests(unittest.TestCase):
    def test_engine_runs_without_pygame(self):
        code = ("import sys; sys.modules['pygame'] = None\n"
                "from tests.test_turns import play\n"
                "assert sum(1 for _ in play(1)) > 5\n")
        r = subprocess.run([sys.executable, "-c", code], cwd=ROOT,
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def check_saving(self, seed, **settings):
        straight = [fingerprint(*x) for x in play(seed, **settings)]
        saved = [fingerprint(*x) for x in play(seed, reload=True, **settings)]
        self.assertGreater(len(straight), 5)
        self.assertEqual(straight, saved)

    def test_saving_every_turn_changes_nothing(self):
        self.check_saving(1)

    def test_saving_with_lightning(self):
        self.check_saving(2, SKY="STORMY")

    def test_lightning_damage_is_told_apart_from_the_shot(self):
        gs = make_game(5, humans=3, ais=0, SKY="STORMY", HOSTILE_ENVIRONMENT="ON", MAX_WIND=0)
        gs.begin_next_round()
        turns.play_turn(gs)
        for x in range(960):
            gs.terrain.grid[x, :300], gs.terrain.grid[x, 300:] = 0, 0x60
        me = gs.current_shooter
        up = gs.tanks[gs.firing_order[gs.fire_index]]
        near = next(t for t in gs.tanks if t not in (me, up))
        for tank, x in ((me, 100), (up, 600), (near, 604)):
            tank.x, tank.y, tank.health, tank.shield_hp = x, 299, 100, 0
        up.health = 5
        def strike(state):                         # hits the next player at the start of the turn
            if state.current_shooter is up:
                hazard._strike_damage(state, up.x, up.y - 4)
        with mock.patch.object(hazard, "maybe_strike", strike):
            turns.take_shot(gs, me.player_index, 90, 100, 0)       # falls back on the shooter
            replay = turns.play_turn(gs)
        self.assertFalse(up.alive)
        told, lost = {}, {}
        tanks = replay["start"]["tanks"]
        for frame in replay["frames"]:
            for i, health, shield in frame.get("lightning", []):
                told[i] = told.get(i, 0) + health + shield
            after = frame.get("tanks", tanks)
            for i, (a, b) in enumerate(zip(tanks, after)):
                lost[i] = lost.get(i, 0) + a["health"] - b["health"]
            tanks = after
        self.assertGreater(lost[me.player_index], 0)
        self.assertNotIn(me.player_index, told)
        self.assertEqual(told[up.player_index], 5)
        self.assertGreater(lost[near.player_index], 0)              # the tank that died blew up
        self.assertEqual(told[near.player_index], lost[near.player_index])

    def test_shot_log_explains_every_loss(self):
        shots = 0
        for seed in (1, 2):                              # with and without lightning
            gen = play(seed, rounds=1, SKY="STORMY" if seed == 2 else "PLAIN")
            for gs, replay in gen:
                entry = turns.take_log(gs)
                tanks, lost, shields = replay["start"]["tanks"], {}, {}
                for frame in replay["frames"]:
                    after = frame.get("tanks", tanks)
                    for i, (a, b) in enumerate(zip(tanks, after)):
                        lost[i] = lost.get(i, 0) + a["health"] - b["health"]
                    tanks = after
                hits = entry["hits"] if entry else []
                told = {}
                for h in hits:
                    told[h["player"]] = told.get(h["player"], 0) + h["health"]
                # Lasers and plasma do their damage before the replay starts.
                if entry and entry.get("weapon") not in (31, 32):
                    self.assertEqual({i: n for i, n in told.items() if n}, {i: n for i, n in lost.items() if n})
                self.assertEqual({h["player"] for h in hits if h["dead"]},
                                 {i for i, (a, b) in enumerate(zip(replay["start"]["tanks"], tanks))
                                  if a["alive"] and not b["alive"]})
                json.dumps(entry)
                shots += bool(entry and "weapon" in entry)
        self.assertGreater(shots, 10)

    def test_shot_log_of_one_shot(self):
        gs, me, (other,), _ = self.fire("Missile", 45, 500, others=(900,))
        entry = turns.take_log(gs)
        self.assertEqual({k: entry[k] for k in ("player", "weapon", "angle", "power", "x", "y", "wind", "hits")},
                         {"player": me.player_index, "weapon": weapons.by_name("Missile").idx, "angle": 45,
                          "power": 500, "x": 200, "y": 299, "wind": 0, "hits": []})
        self.assertEqual(entry["land"], list(gs.last_landing))
        self.assertIsNone(turns.take_log(gs))                    # told only once
        gs.retreat(me)
        self.assertEqual(turns.take_log(gs)["retreat"], True)

    def test_shot_log_tells_falls_apart(self):
        def lift(gs):
            next(t for t in gs.tanks if t is not gs.current_shooter).y = 279
        gs, me, (other,), _ = self.fire("Missile", 135, 300, setup=lift)
        self.assertEqual(turns.take_log(gs)["hits"], [{"player": other.player_index, "cause": "fall",
                                                      "health": 40, "shield": 0, "dead": False}])

    def test_shot_log_counts_direct_hits_on_shields(self):
        def shield(gs):
            for t in gs.tanks:
                t.shield_hp, t.shield_item = 150, weapons.SLOT_SHIELD
        gs, me, (other,), _ = self.fire("Missile", 90, 300, setup=shield)
        self.assertEqual(sum(h["shield"] for h in turns.take_log(gs)["hits"]), 150 - me.shield_hp)
        self.assertLess(me.shield_hp, 150)

    def test_shot_log_tells_what_is_left(self):
        def shield(gs):
            for t in gs.tanks:
                t.shield_hp, t.shield_item = 30, weapons.SLOT_SHIELD
                t.inventory[weapons.SLOT_SHIELD] = 1             # raised at its next turn
        gs, me, _, _ = self.fire("Baby Nuke", 90, 300, setup=shield)
        entry = turns.take_log(gs)
        lost = sum(h["health"] for h in entry["hits"] if h["player"] == me.player_index)
        self.assertIn([me.player_index, max(0, 100 - lost), 0], entry["left"])
        self.assertEqual({i for i, *_ in entry["left"]}, {h["player"] for h in entry["hits"]})

    def test_saving_with_talking_tanks_and_changing_wind(self):
        self.check_saving(3, TALKING_TANKS="ALL", CHANGING_WIND="ON")

    def test_computers_speak_before_they_fire_and_when_they_die(self):
        gs = make_game(3, humans=1, ais=4, TALKING_TANKS="COMPUTERS", TALK_DELAY=110)
        attack, die = set(gs.talk.attack), set(gs.talk.die)
        self.assertEqual((len(gs.talk.attack), len(gs.talk.die)), (54, 60))
        shots = deaths = 0
        for gs, replay in play(8, humans=1, ais=4, rounds=1, TALKING_TANKS="COMPUTERS", TALK_DELAY=110):
            pic, said = dict(replay["start"]), {}
            for frame in replay["frames"]:
                before = pic["phase"]
                pic.update(frame)
                if pic["speech"]:
                    said.setdefault(pic["speech"]["tank"], set()).add(pic["speech"]["text"])
                if before == "turn_start" and pic["phase"] == "firing":
                    self.assertTrue(said[pic["shooter"]] & attack)     # before the shot
                    shots += 1
            self.assertNotIn(0, said)                                   # people stay silent
            for i, (old, new) in enumerate(zip(replay["start"]["tanks"], pic["tanks"])):
                if i and old["alive"] and not new["alive"] and said.get(i, set()) & die:
                    deaths += 1
            if gs.phase == AIM:
                self.assertIsNone(pic["speech"])                       # nothing stays on screen
        self.assertGreater(shots, 5)
        self.assertGreater(deaths, 0)

    def test_games_do_not_affect_each_other(self):
        alone = [fingerprint(*x) for x in play(4)]
        mixed, other = [], play(5)
        for x in play(4):
            mixed.append(fingerprint(*x))
            next(other, None)
        self.assertEqual(alone, mixed)

    def test_replay_rebuilds_the_land(self):
        for gs, replay in play(6, rounds=1):
            land = np.zeros((gs.w, gs.h), dtype=np.uint8)
            for part in [replay["start"]] + replay["frames"]:
                if "land" in part:
                    x, y, w, h, data = part["land"]
                    raw = zlib.decompress(base64.b64decode(data))
                    land[x:x + w, y:y + h] = np.frombuffer(raw, np.uint8).reshape(w, h)
            self.assertTrue(np.array_equal(land, gs.terrain.grid))

    def test_illegal_shots_are_refused(self):
        gs = make_game(7, ais=0)
        gs.begin_next_round()
        with self.assertRaises(turns.TurnError):
            turns.take_shot(gs, 0, 45, 500, 0)
        turns.play_turn(gs)
        me = gs.current_shooter.player_index
        for shot in ((1 - me, 45, 500, 0), (me, 181, 500, 0), (me, 45, 1001, 0),
                     (me, 45, 500, 3), (me, 45, 500, 999), (me, 4.5, 500, 0),
                     (me, "45", 500, 0), (me, True, 500, 0)):
            with self.subTest(shot=shot), self.assertRaises(turns.TurnError):
                turns.take_shot(gs, *shot)
        self.assertEqual(gs.phase, AIM)
        turns.take_shot(gs, me, 45, 500, 0)
        self.assertTrue(any("sounds" in f for f in turns.play_turn(gs)["frames"]))

    def test_new_round_starts_with_the_first_tank_in_order(self):
        for seed in range(6):
            gs = make_game(seed, humans=0)
            gs.current_shooter = gs.tanks[-1]      # last to act in the round before
            gs.begin_next_round()
            gs.update(1 / 60)
            self.assertEqual(gs.projectiles, [])
            self.assertIs(gs.current_shooter, gs.tanks[gs.firing_order[0]])

    def test_cavern_roof_stays_up(self):
        for n, (gs, _) in enumerate(play(7, rounds=1, SKY="CAVERN")):
            if n == 5:
                break
        self.assertGreater(np.mean(gs.terrain.grid[:, 0] > 0), 0.5)

    def test_cave_leaves_room_to_shoot(self):
        for seed in range(8):
            gs = make_game(seed, SKY="CAVERN")
            gs.begin_next_round()
            land = gs.terrain
            for x in range(land.w):
                self.assertGreater(land.column_top(x) - land.roof_bottom(x, 0), 90)
            for tank in gs.tanks:
                self.assertGreater(tank.y, 200)

    def test_computers_shoot_under_the_roof(self):
        for seed in range(8):
            gs = make_game(seed, humans=1, ais=5, SKY="CAVERN")
            gs.begin_next_round()
            for tank in gs.tanks[1:]:
                if tank.ai_class in (C.AI_MORON, C.AI_UNKNOWN):
                    continue
                angle, power, _ = ai.take_turn(gs, tank)
                self.assertFalse(ai._fly(gs, tank, angle, power)[2], (seed, tank.ai_class))

    def test_every_weapon_goes_off_at_the_roof(self):
        def cave(gs):
            gs.terrain.grid[:, :60] = 0x60
            gs.terrain.has_roof = True
        for item in weapons.ITEMS:
            if not item.offensive or item.behavior in ("laser", "plasma", "plasma_laser", "riot_wedge"):
                continue                      # these do not fly
            with self.subTest(item.name):
                gs, me, (far,), replay = self.fire(item.name, 80, 900, others=(900,), setup=cave)
                if item.behavior != "leapfrog":           # it hops on, down to the ground
                    self.assertLess(gs.last_landing[1], 130)
                self.assertEqual(far.health, 100)
                self.assertLess(len(replay["frames"]), 1500)
                if item.behavior == "napalm":
                    drops = [f["napalm"] for f in replay["frames"] if f.get("napalm")]
                    self.assertGreater(max(max(d[1::2]) for d in drops), 250)

    # ------------------------------------------------------------------- weapons
    def fire(self, name, angle, power, ground=lambda x: 300, me=200, others=(600,), setup=None):
        """Fire one weapon on made-up ground.  Returns (game, shooter, other tanks, replay)."""
        gs = make_game(5, humans=1 + len(others), ais=0, SKY="PLAIN", MAX_WIND=0)
        gs.begin_next_round()
        turns.play_turn(gs)
        self.assertEqual(gs.phase, AIM)
        gs.cfg.wind = 0
        for x in range(960):
            top = ground(x)
            gs.terrain.grid[x, :top], gs.terrain.grid[x, top:] = 0, 0x60
        shooter = gs.current_shooter
        rest = [t for t in gs.tanks if t is not shooter]
        for tank, x in zip([shooter, *rest], [me, *others]):
            tank.x, tank.y = x, ground(x) - 1
        if setup:
            setup(gs)
        slot = weapons.by_name(name).idx
        shooter.inventory[slot] = 1
        turns.take_shot(gs, shooter.player_index, angle, power, slot)
        return gs, shooter, rest, turns.play_turn(gs)

    def test_plasma_blast_spares_the_tank_that_fires_it(self):
        gs, me, (near, far), _ = self.fire("Plasma Blast", 45, 500, others=(225, 600))
        self.assertEqual((me.health, me.y, far.health), (100, 299, 100))
        self.assertLess(near.health, 50)

    def test_rollers(self):
        # Level ground: on the way it was flying, up to the tank, in both directions.
        for me, other, angle in ((200, 600, 45), (600, 200, 135)):
            gs, shooter, (target,), _ = self.fire("Roller", angle, 380, me=me, others=(other,))
            self.assertEqual(shooter.health, 100)
            self.assertLess(target.health, 100)
        # Over small bumps to the bottom of a valley at x=600, also back down a slope.
        def valley(x):
            return 380 - abs(x - 600) // 3 - (3 if x % 20 < 4 else 0)
        for power in (380, 470):
            *_, replay = self.fire("Roller", 45, power, valley, others=(900,))
            blasts = [e["x"] for f in replay["frames"] for e in f.get("explosions", [])]
            self.assertTrue(blasts and all(abs(x - 600) < 25 for x in blasts), blasts)

    def test_rolling_and_tunnelling_are_slow_enough_to_see(self):
        for name, ground, least in (("Heavy Roller", lambda x: 300, 20), ("Heavy Digger", lambda x: 300, 40)):
            *_, replay = self.fire(name, 45, 380, ground)
            path = [f["shots"][0][:2] for f in replay["frames"] if f.get("shots")]
            under = [p for p in path if p[1] >= 299]          # on or in the ground
            self.assertGreater(len(under), least, name)
            for (x0, y0), (x1, y1) in zip(under, under[1:]):
                self.assertLessEqual(max(abs(x1 - x0), abs(y1 - y0)), 5)

    def test_riot_charge_digs_out_your_own_tank(self):
        def bury(gs):
            gs.terrain.grid[170:231, 240:300] = 0x60
        for name in ("Riot Charge", "Riot Blast"):
            gs, me, (other,), replay = self.fire(name, 90, 900, setup=bury)
            self.assertFalse(gs.terrain.is_dirt(me.x, me.y - 25))
            self.assertEqual((me.health, other.health), (100, 100))
            self.assertFalse(any(f.get("shots") for f in replay["frames"]))

    def test_laser_reaches_across_the_map_at_full_power(self):
        def hill(gs):
            gs.terrain.grid[400:500, 200:300] = 0x60
        for power, hit in ((1000, True), (300, False)):
            gs, me, (other,), replay = self.fire("Laser", 0, power, me=60, others=(880,), setup=hill)
            self.assertEqual(other.health < 100, hit)
            self.assertGreaterEqual(sum(bool(f.get("beams")) for f in replay["frames"]), 25)

    def test_sandhog_tunnels_in_several_directions_and_explodes(self):
        for name, tunnels in (("Baby Sandhog", 3), ("Sandhog", 5), ("Heavy Sandhog", 8)):
            for others in ((900, 560), (560, 900)):
                gs, me, rest, replay = self.fire(name, 45, 400, others=others)
                harmed = {t.x for t in rest if t.health < 100}
                self.assertEqual(harmed, {560}, name)               # the nearest one
                digging = max(len(f.get("shots", [])) for f in replay["frames"])
                self.assertEqual(digging, tunnels)
                blasts = {(e["x"], e["y"]) for f in replay["frames"] for e in f.get("explosions", [])}
                self.assertGreaterEqual(len(blasts), tunnels - 2)
                health = next(t.health for t in rest if t.x == 560)
                if name != "Sandhog":                   # how far the tank falls decides that one
                    self.assertEqual(health > 0, name == "Baby Sandhog", (name, health))
            gs, me, rest, _ = self.fire(name, 45, 400, others=(900,))      # nobody near
            self.assertEqual([t.health for t in gs.tanks], [100, 100])

    def test_diggers_only_remove_dirt(self):
        dug = []
        for name, tunnels in (("Baby Digger", 3), ("Digger", 5), ("Heavy Digger", 8)):
            before = []
            gs, me, rest, replay = self.fire(name, 45, 400, others=(900,),
                                             setup=lambda gs: before.append((gs.terrain.grid >= 0x50).sum()))
            dug.append(before[0] - (gs.terrain.grid >= 0x50).sum())
            self.assertEqual(max(len(f.get("shots", [])) for f in replay["frames"]), tunnels)
            self.assertFalse(any(f.get("explosions") for f in replay["frames"]))
            self.assertEqual([t.health for t in gs.tanks], [100, 100])
        self.assertTrue(500 < dug[0] < dug[1] < dug[2], dug)

    def test_napalm_flows_downhill_and_burns(self):
        gs = make_game(5, humans=2, ais=0, SKY="PLAIN")
        gs.begin_next_round() if gs.phase == SHOP else None
        # A valley with its lowest point at x=480, one tank in it and one on a hill.
        for x in range(960):
            top = 400 - abs(x - 480) // 2
            gs.terrain.grid[x, :top], gs.terrain.grid[x, top:] = 0, 0x60
        low, high = gs.tanks
        (low.x, low.y), (high.x, high.y) = (480, 399), (200, 259)
        weapon = weapons.by_name("Napalm")
        gs.napalm = ()
        napalm.add(gs, 420, 369, weapon)
        most = 0
        for _ in range(600):
            napalm.step(gs)
            spots = napalm.spots(gs)
            xs, ys = spots[::2], spots[1::2]
            self.assertEqual(len(set(zip(xs, ys))), len(xs))
            self.assertFalse(any(gs.terrain.is_solid(x, y) for x, y in zip(xs, ys)))
            most = max(most, len(xs))
            if len(xs) == napalm.BLOBS:
                self.assertGreater(max(xs), 450)                # on its way down
        self.assertEqual(most, napalm.BLOBS)
        self.assertEqual(gs.napalm, [])                         # burnt out
        self.assertTrue(25 <= 100 - low.health <= 30, low.health)
        self.assertEqual(high.health, 100)
        napalm.add(gs, 420, 439, weapon)                        # buried: must still end
        for _ in range(600):
            napalm.step(gs)
        self.assertEqual(gs.napalm, [])

    def test_napalm_can_be_saved_and_older_saves_still_load(self):
        gs = make_game(5, humans=2, ais=0)
        gs.__dict__.pop("napalm", None)
        gs = turns.load_game(turns.dump_game(gs))
        self.assertEqual(turns.picture(gs)["napalm"], [])
        napalm.add(gs, 420, 200, weapons.by_name("Hot Napalm"))
        for _ in range(20):
            napalm.step(gs)
        again = turns.load_game(turns.dump_game(gs))
        for _ in range(100):
            napalm.step(gs)
            napalm.step(again)
            self.assertEqual(napalm.spots(gs), napalm.spots(again))

    def test_old_saves_are_refused(self):
        with self.assertRaises(turns.SaveFormatError):
            turns.load_game(b"\x00old")


if __name__ == "__main__":
    unittest.main()
