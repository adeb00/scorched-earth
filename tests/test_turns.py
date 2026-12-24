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

import numpy as np

from scorch import turns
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

    def test_saving_with_talking_tanks_and_changing_wind(self):
        self.check_saving(3, TALKING_TANKS="ON", CHANGING_WIND="ON")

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

    def test_old_saves_are_refused(self):
        with self.assertRaises(turns.SaveFormatError):
            turns.load_game(b"\x00old")


if __name__ == "__main__":
    unittest.main()
