"""Tests for the online server.  Run:  python -m unittest tests.test_server"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from aiohttp.test_utils import TestClient, TestServer

from scorch import weapons
from scorch.game import AIM, GAME_OVER, ROUND_END, SHOP
from scorch.turns import TurnError
from server.app import make_app
from server.rooms import Room

NEW = {"type": "create", "name": "Ann", "icon": 3, "computers": [6, 4], "rounds": 1,
       "cash": 50000}


def make_room(seed=1, **changes):
    return Room.create(dict(NEW, **changes), "key", seed)


def to_my_turn(room):
    room.handle(0, {"type": "ready"})
    while room.advance():
        pass
    return room.gs.tanks[0]


class RoomTests(unittest.TestCase):
    def refuse(self, room, **msg):
        with self.assertRaises(TurnError, msg=msg):
            room.handle(0, msg)

    def test_bad_settings_are_refused(self):
        for bad in ({"icon": 6}, {"icon": "3"}, {"computers": []}, {"computers": [1] * 10},
                    {"computers": [9]}, {"computers": 3}, {"rounds": 2}, {"rounds": [1]},
                    {"cash": -5}):
            with self.subTest(bad=bad), self.assertRaises(TurnError):
                make_room(**bad)

    def test_shop(self):
        room = make_room()
        me = room.gs.tanks[0]
        room.handle(0, {"type": "buy", "item": 1})
        self.assertEqual((me.cash, me.inventory[1]), (50000 - 1875, 5))
        offer = next(r for r in room.status(0)["shop"] if r["item"] == 1)["sell"]
        room.handle(0, {"type": "sell", "item": 1})
        self.assertEqual((me.cash, me.inventory[1]), (50000 - 1875 + offer, 0))
        self.refuse(room, type="sell", item=1)
        self.refuse(room, type="sell", item=0)
        self.refuse(room, type="buy", item=48)
        self.refuse(room, type="buy", item=-1)
        me.cash = 100
        self.refuse(room, type="buy", item=1)
        self.refuse(room, type="fire", angle=45, power=500, weapon=0)

    def test_gear_needs_and_uses_supplies(self):
        room = make_room()
        me = to_my_turn(room)
        shield, lazy = weapons.SLOT_SHIELD, 37
        for do, item in (("shield", shield), ("battery", None), ("trigger", None),
                         ("guidance", lazy), ("shield", 0), ("guidance", 1),
                         ("move", None), ("nonsense", None)):
            self.refuse(room, type="gear", do=do, item=item, dir=1, steps=5)
        for slot in (shield, weapons.SLOT_BATTERY, weapons.SLOT_CONTACT_TRIGGER, lazy,
                     weapons.SLOT_FUEL):
            me.inventory[slot] = 1
        me.health = 50
        for do, item in (("shield", shield), ("battery", None), ("trigger", None),
                         ("guidance", lazy)):
            room.handle(0, {"type": "gear", "do": do, "item": item})
        self.assertEqual((me.shield_hp, me.health, me.contact_trigger), (100, 60, True))
        self.assertEqual([me.inventory[s] for s in (shield, weapons.SLOT_BATTERY,
                                                    weapons.SLOT_CONTACT_TRIGGER)], [0, 0, 0])
        self.refuse(room, type="fire", angle=45, power=500, weapon=0)      # no target yet
        self.refuse(room, type="gear", do="target", x=960, y=5)
        self.refuse(room, type="gear", do="target", player=0)
        room.handle(0, {"type": "gear", "do": "target", "player": 1})
        room.handle(0, {"type": "fire", "angle": 45, "power": 500, "weapon": 0})
        self.assertEqual((me.inventory[lazy], me.selected_guidance), (0, None))

    def test_moving_and_retreating(self):
        room = make_room()
        me = to_my_turn(room)
        me.inventory[weapons.SLOT_FUEL] = 5
        me.x = 480
        me.y = room.gs.terrain.drop_to_footprint(480, me.half_width)
        room.handle(0, {"type": "gear", "do": "move", "dir": 1, "steps": 3})
        self.assertEqual(me.x, 483)
        self.assertTrue(room.handle(0, {"type": "gear", "do": "retreat"}))
        while room.advance():
            pass
        self.assertFalse(me.alive)
        self.assertEqual(room.gs.phase, ROUND_END)

    def test_computers_cannot_duel_for_ever(self):
        for seed, computers in ((8, [6, 4]), (6, [7, 5]), (4, [6, 4])):
            room = make_room(seed, computers=computers)
            to_my_turn(room)
            room.handle(0, {"type": "gear", "do": "retreat"})
            replays = 0
            while room.advance():
                replays += 1
            self.assertLessEqual(replays, 14)
            self.assertEqual(room.gs.phase, ROUND_END)

    def test_whole_game(self):
        room = make_room(rounds=3, computers=[5])
        seen = set()
        shots = 0
        for _ in range(60):
            seen.add(room.gs.phase)
            json.dumps([room.snapshot(0), room.status(0)])
            if room.gs.phase == GAME_OVER:
                break
            if room.gs.phase == AIM:
                shots += 1
                room.handle(0, {"type": "fire", "angle": 60, "power": 600, "weapon": 0}
                            if shots % 4 else {"type": "gear", "do": "retreat"})
            else:
                room.handle(0, {"type": "ready"})
            while room.advance():
                pass
        self.assertEqual(seen, {SHOP, AIM, ROUND_END, GAME_OVER})

    def test_runs_without_pygame(self):
        code = "import sys; sys.modules['pygame'] = None; import server.app"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           cwd=Path(__file__).resolve().parent.parent)
        self.assertEqual(r.returncode, 0, r.stderr)


class WebTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.database = str(Path(self.folder.name) / "rooms.sqlite3")
        seed = mock.patch("server.app.secrets.randbits", return_value=1)
        seed.start()                        # a game where Ann survives until her turn
        self.addCleanup(seed.stop)
        self.client = await self.start()

    async def start(self):
        client = TestClient(TestServer(await make_app(self.database)))
        await client.start_server()
        return client

    async def asyncTearDown(self):
        await self.client.close()
        self.folder.cleanup()

    async def until(self, ws, kind):
        while True:
            msg = await ws.receive_json(timeout=20)
            if msg["type"] == kind:
                return msg

    async def test_game_survives_a_restart(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "fire"})
        self.assertIn("start or join", (await self.until(ws, "error"))["text"])
        await ws.send_json(NEW)
        key = (await self.until(ws, "key"))["key"]
        self.assertEqual((await self.until(ws, "status"))["phase"], SHOP)
        await ws.send_json({"type": "ready"})
        await self.until(ws, "replay")
        before = await self.until(ws, "status")
        self.assertTrue(before["your_turn"])
        self.assertNotIn(key.encode(), Path(self.database).read_bytes())
        await self.client.close()

        self.client = await self.start()
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "resume", "key": key})
        self.assertEqual((await self.until(ws, "game"))["you"], 0)
        self.assertEqual(await self.until(ws, "status"), before)
        await ws.send_json({"type": "fire", "angle": 60, "power": 400, "weapon": 0})
        self.assertTrue((await self.until(ws, "replay"))["frames"])

    async def test_round_ended_by_the_duel_limit_can_continue(self):
        ws = await self.client.ws_connect("/ws")
        with mock.patch("server.rooms.TURNS_WITHOUT_PEOPLE", 0):
            await ws.send_json(dict(NEW, cash=0))
            await self.until(ws, "status")
            await ws.send_json({"type": "gear", "do": "retreat"})
            self.assertEqual((await self.until(ws, "status"))["phase"], ROUND_END)
        await ws.send_json({"type": "ready"})
        self.assertEqual((await self.until(ws, "status"))["phase"], GAME_OVER)

    async def test_second_phone_takes_over_and_leaving_early_is_safe(self):
        first = await self.client.ws_connect("/ws")
        await first.send_json(dict(NEW, cash=0))
        key = (await self.until(first, "key"))["key"]
        second = await self.client.ws_connect("/ws")       # while turns are being sent
        await second.send_json({"type": "resume", "key": key})
        status = await self.until(second, "status")
        self.assertTrue(status["your_turn"])
        await self.until(first, "replaced")

    async def test_wrong_key_and_nonsense(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "resume", "key": "guess"})
        await self.until(ws, "gone")
        for bad in ("[]", "{", "x" * 5000):
            ws = await self.client.ws_connect("/ws")
            await ws.send_str(bad)
            await ws.receive(timeout=5)
            self.assertTrue(ws.closed)

    async def test_only_page_files_are_served(self):
        self.assertEqual((await self.client.get("/")).status, 200)
        self.assertEqual((await self.client.get("/assets.json")).status, 200)
        for path in ("/server/app.py", "/%2e%2e%2frooms.sqlite3", "/..%2fREADME.md", "/no.js"):
            self.assertEqual((await self.client.get(path)).status, 404, path)


if __name__ == "__main__":
    unittest.main()
