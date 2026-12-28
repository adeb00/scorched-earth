"""Tests for the online server.  Run:  python -m unittest tests.test_server"""
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from aiohttp import BasicAuth
from aiohttp.test_utils import TestClient, TestServer

from scorch import movement, sprites, weapons
from scorch.game import AIM, GAME_OVER, SHOP
from scorch.tank_icons import tank_icon_mobile
from scorch.turns import TurnError
from server import app as server_app
from server.rooms import COMPUTER_NAMES, MAX_NAME, TURN_SECONDS, Room
from server.store import KEEP_LOBBY_SECONDS, KEEP_REPLAYS, KEEP_SECONDS, TOP, Store

NEW = {"type": "create", "name": "Ann", "icon": 3, "opponents": [6, 4], "rounds": 1,
       "cash": 50000}


def make_room(seed=1, **changes):
    room = Room.create(dict(NEW, **changes), "key", "ABCDE")
    room.start(seed)
    return room


def make_group(*names, seed=1, **changes):
    """A started game with several people and, unless changed, no computers."""
    room = Room.create(dict(NEW, name=names[0], **{"opponents": [0] * (len(names) - 1), **changes}),
                       names[0], "ABCDE")
    for name in names[1:]:
        room.join({"name": name, "icon": 1}, name)
    room.start(seed)
    return room


def play_on(room):
    replays = []
    while replay := room.advance():
        replays.append(replay)
    return replays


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
        for bad in ({"icon": 6}, {"icon": "3"}, {"opponents": []}, {"opponents": [1] * 10}, {"opponents": [True]},
                    {"opponents": [9]}, {"opponents": [-1]}, {"opponents": 3}, {"opponents": None}, {"rounds": 2}, {"rounds": [1]},
                    {"cash": -5}):
            with self.subTest(bad=bad), self.assertRaises(TurnError):
                make_room(**bad)

    def test_the_game_waits_for_the_chosen_number_of_people(self):
        room = Room.create(dict(NEW, opponents=[0, 6, 0, 4]), "a", "ABCDE")
        bob, cy = {"name": "Bob", "icon": 1}, {"name": "Cy", "icon": 1}
        room.join(bob, "b")
        with self.assertRaisesRegex(TurnError, "1 more person has"):
            room.start(1)
        with self.assertRaisesRegex(TurnError, "already joined"):
            room.configure(dict(NEW, opponents=[6, 4]))
        self.assertEqual(room.lobby(0)["opponents"], [0, 6, 0, 4])
        room.join(cy, "c")
        with self.assertRaisesRegex(TurnError, "full"):
            room.join(cy, "d")
        room.remove(2)
        with self.assertRaises(TurnError):
            room.start(1)
        room.configure(dict(NEW, opponents=[6, 4, 0]))
        room.start(1)
        self.assertEqual(len(room.gs.tanks), 4)

    def test_a_lobby_saved_with_the_older_settings_still_works(self):
        room = Room.create(NEW, "a", "ABCDE")
        room.settings = {"rounds": 1, "cash": 0, "computers": [6, 4]}
        self.assertEqual(room.lobby(0)["opponents"], [0, 6, 4])
        room.settings["people"] = 3
        self.assertEqual(room.lobby(0)["opponents"], [0, 0, 6, 4])
        room.settings["people"] = 2
        room.join({"name": "Bob", "icon": 1}, "b")
        room.start(1)
        self.assertEqual(len(room.gs.tanks), 4)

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

    def test_only_tanks_with_wheels_drive_and_buy_fuel(self):
        fuel = weapons.SLOT_FUEL
        for icon in range(6):
            room = make_room()
            me = room.gs.tanks[0]
            wheels = sprites.tank_design_wheels(icon)
            self.assertEqual(tank_icon_mobile(icon), wheels)
            me.mobile, me.cash = tank_icon_mobile(icon), 10 ** 6
            me.inventory[fuel] = 0
            self.assertEqual(fuel in [row["item"] for row in room._shop(me)], wheels)
            self.assertEqual(room.gs.economy.buy(me, fuel), wheels)
            self.assertEqual(me.cash < 10 ** 6, wheels)
            me.inventory[fuel] = 1
            self.assertEqual(movement.can_move(me), wheels)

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
        self.assertEqual(room.gs.phase, GAME_OVER)

    def test_computers_cannot_duel_for_ever(self):
        for seed, opponents in ((8, [6, 4]), (6, [7, 5]), (4, [6, 4])):
            room = make_room(seed, opponents=opponents)
            to_my_turn(room)
            room.handle(0, {"type": "gear", "do": "retreat"})
            replays = 0
            while room.advance():
                replays += 1
            self.assertLessEqual(replays, 14)
            self.assertEqual(room.gs.phase, GAME_OVER)

    def test_whole_game(self):
        room = make_room(rounds=3, opponents=[5])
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
        self.assertEqual(seen, {SHOP, AIM, GAME_OVER})
        self.assertEqual(room.status(0)["results"]["round"], 3)

    # ------------------------------------------------------------ several people
    def test_lobby(self):
        room = Room.create(dict(NEW, opponents=[0, 0] + [1] * 7), "a", "ABCDE")
        room.join({"name": "ann", "icon": 0}, "b")
        room.join({"name": "Bob", "icon": 0}, "c")
        self.assertEqual([p["name"] for p in room.lobby(1)["players"]], ["Ann", "ann 2", "Bob"])
        self.assertNotIn("key", json.dumps(room.lobby(1)))
        with self.assertRaises(TurnError):
            room.join({"name": "Cy", "icon": 0}, "d")                  # full
        with self.assertRaises(TurnError):
            room.configure(dict(NEW, opponents=[0, 0] + [1] * 8))
        self.assertFalse(room.remove(0))
        self.assertEqual((room.seat("a"), room.seat("b"), room.seat("c")), (None, 0, 1))
        room.configure(dict(NEW, opponents=[0] + [1] * 7))
        room.start(1)
        self.assertEqual([t.name for t in room.gs.tanks[:2]], ["ann 2", "Bob"])
        with self.assertRaises(TurnError):
            room.join({"name": "Cy", "icon": 0}, "d")                  # started
        with self.assertRaises(TurnError):
            room.start(1)

    def test_shop_leaves_out_what_does_nothing(self):
        room = Room.create(NEW, "a", "ABCDE")
        room.start(1)
        offered = {weapons.ITEMS[row["item"]].name for row in room.status(0)["shop"]}
        self.assertNotIn("Earth Disrupter", offered)
        self.assertLessEqual({"Laser", "Roller", "Smoke Tracer", "Liquid Dirt"}, offered)

    def test_computers_get_different_random_names(self):
        games = []
        for seed in range(60):
            room = Room.create(dict(NEW, name="max", opponents=[1] * 9), "a", "ABCDE")
            room.start(seed)
            names = [t.name for t in room.gs.tanks[1:]]
            self.assertEqual(len(set(names)), 9)
            self.assertLessEqual(set(names), set(COMPUTER_NAMES) - {"Max"})     # taken by a person
            games.append(tuple(names))
        self.assertGreater(len(set(games)), 50)
        self.assertEqual(len(set(COMPUTER_NAMES)), len(COMPUTER_NAMES))
        self.assertLessEqual(max(map(len, COMPUTER_NAMES)), MAX_NAME)

    def test_only_the_player_whose_turn_it_is_can_act(self):
        room = make_group("Ann", "Bob", "Cy", cash=0)
        play_on(room)
        turn = room.waiting()
        self.assertEqual(len(turn), 1)
        for other in {0, 1, 2} - set(turn):
            self.assertFalse(room.status(other)["your_turn"])
            for msg in ({"type": "fire", "angle": 90, "power": 100, "weapon": 0},
                        {"type": "gear", "do": "retreat"}, {"type": "ready"}):
                with self.assertRaises(TurnError):
                    room.handle(other, msg)

    def test_everyone_shops_at_the_same_time(self):
        room = make_group("Ann", "Bob")
        room.handle(1, {"type": "buy", "item": 1})
        room.handle(0, {"type": "buy", "item": 1})
        room.handle(0, {"type": "ready"})
        self.assertEqual((play_on(room), room.waiting()), ([], [1]))
        room.handle(0, {"type": "ready", "ready": False})
        room.handle(1, {"type": "ready"})
        self.assertEqual((play_on(room), room.waiting()), ([], [0]))
        room.handle(0, {"type": "ready"})
        self.assertTrue(play_on(room))
        self.assertEqual(room.gs.phase, AIM)

    def test_absent_players_are_skipped_after_a_day(self):
        room = make_group("Ann", "Bob", cash=0)
        play_on(room)
        slow, = room.waiting()
        room.update_deadline(1000)
        room.update_deadline(5000)                                      # does not restart
        self.assertEqual(room.status(0, 1060)["seconds"], TURN_SECONDS - 60)
        self.assertFalse(room.expire(999 + TURN_SECONDS))
        self.assertTrue(room.expire(1000 + TURN_SECONDS))
        self.assertTrue(play_on(room))
        self.assertEqual((room.away, room.waiting()), ([slow], [1 - slow]))
        room.update_deadline(9000)
        self.assertIsNone(room.deadline)                                # nobody else is here
        for _ in range(3):                                              # skipped at once now
            for tank in room.gs.tanks:
                tank.health = 100
            room.handle(1 - slow, {"type": "fire", "angle": 90, "power": 1000, "weapon": 0})
            play_on(room)
            self.assertEqual(room.gs.phase, AIM)
            self.assertEqual(room.waiting(), [1 - slow])
        self.assertTrue(room.back(slow))
        room.update_deadline(9500)
        self.assertEqual(room.deadline, 9500 + TURN_SECONDS)

    def test_game_pauses_when_everyone_is_away(self):
        room = make_group("Ann", "Bob")
        room.update_deadline(0)
        room.expire(TURN_SECONDS)
        self.assertEqual((play_on(room), room.waiting(), sorted(room.away)), ([], [0, 1], [0, 1]))
        room.update_deadline(TURN_SECONDS)
        self.assertIsNone(room.deadline)

    def test_quitting(self):
        room = make_group("Ann", "Bob", "Cy", rounds=3)
        self.assertFalse(room.remove(1))
        self.assertEqual((room.waiting(), room.seat("Bob")), ([0, 2], None))
        self.assertFalse(room.remove(0))
        room.handle(2, {"type": "ready"})
        play_on(room)
        self.assertEqual(room.waiting(), [2])
        self.assertTrue(room.remove(2))

    def test_runs_without_pygame(self):
        code = "import sys; sys.modules['pygame'] = None; import server.app"
        r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                           cwd=Path(__file__).resolve().parent.parent)
        self.assertEqual(r.returncode, 0, r.stderr)


class WebTests(unittest.IsolatedAsyncioTestCase):
    admin_password = "sécret"

    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.database = str(Path(self.folder.name) / "rooms.sqlite3")
        seed = mock.patch("server.app.secrets.randbits", return_value=1)
        seed.start()                        # a game where Ann survives until her turn
        self.addCleanup(seed.stop)
        self.client = await self.start()

    async def start(self):
        client = TestClient(TestServer(await server_app.make_app(self.database, self.admin_password)))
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

    async def enter(self, **msg):
        """A new connection that has created, joined or resumed a game."""
        ws = await self.client.ws_connect("/ws")
        await ws.send_json(msg)
        return ws

    async def create(self, **changes):
        ws = await self.enter(**dict(NEW, **changes))
        key = await self.until(ws, "key")
        await self.until(ws, "lobby")
        return ws, key["key"], key["code"]

    async def test_game_survives_a_restart(self):
        ws = await self.enter(type="fire")
        self.assertIn("start or join", (await self.until(ws, "error"))["text"])
        ws, key, _ = await self.create()
        await ws.send_json({"type": "start"})
        self.assertEqual((await self.until(ws, "status"))["phase"], SHOP)
        await ws.send_json({"type": "ready"})
        await self.until(ws, "replay")
        before = await self.until(ws, "status")
        self.assertTrue(before["your_turn"])
        self.assertNotIn(key.encode(), Path(self.database).read_bytes())
        await self.client.close()

        self.client = await self.start()
        ws = await self.enter(type="resume", key=key)
        self.assertEqual((await self.until(ws, "game"))["you"], 0)
        self.assertEqual(await self.until(ws, "status"), before)
        await ws.send_json({"type": "fire", "angle": 60, "power": 400, "weapon": 0})
        self.assertTrue((await self.until(ws, "replay"))["frames"])

    async def test_round_ended_by_the_duel_limit_can_continue(self):
        with mock.patch("server.rooms.TURNS_WITHOUT_PEOPLE", 0):
            ws, *_ = await self.create(cash=0, rounds=3)
            await ws.send_json({"type": "start"})
            await self.until(ws, "status")
            await ws.send_json({"type": "gear", "do": "retreat"})
            status = await self.until(ws, "status")
        self.assertEqual((status["phase"], status["results"]["left"]), (SHOP, 2))
        await ws.send_json({"type": "ready"})
        self.assertEqual((await self.until(ws, "status"))["phase"], AIM)

    async def test_second_phone_takes_over(self):
        first, key, _ = await self.create(cash=0)
        await first.send_json({"type": "start"})
        second = await self.enter(type="resume", key=key)          # while turns are being sent
        self.assertTrue((await self.until(second, "status"))["your_turn"])
        await self.until(first, "replaced")

    async def test_friends_play_together(self):
        ann, ann_key, code = await self.create(cash=0, opponents=[0])
        await ann.send_json({"type": "start"})
        self.assertIn("1 more person", (await self.until(ann, "error"))["text"])
        bob = await self.enter(type="join", code=code.lower(), name="Bob", icon=1)
        bob_key = (await self.until(bob, "key"))["key"]
        for ws, you in ((ann, 0), (bob, 1)):
            lobby = await self.until(ws, "lobby")
            self.assertEqual((lobby["you"], len(lobby["players"])), (you, 2))
        for msg in ({"type": "start"}, {"type": "settings"}, {"type": "remove", "player": 0}):
            await bob.send_json(msg)
            self.assertIn("only the player", (await self.until(bob, "error"))["text"])
        await ann.send_json({"type": "start"})
        people = {0: ann, 1: bob}
        status = [await self.until(ws, "status") for ws in people.values()]
        self.assertEqual([s["your_turn"] for s in status].count(True), 1)
        turn, seen = status[0]["waiting"][0], status[0]["turn"]
        self.assertEqual(status[0]["seconds"], TURN_SECONDS)

        # The other player is offline for this shot, and sees it afterwards.
        other = 1 - turn
        await people[other].close()
        await people[turn].send_json({"type": "fire", "angle": 90, "power": 0, "weapon": 0})
        after = await self.until(people[turn], "status")
        ws = await self.enter(type="resume", key=(ann_key, bob_key)[other], seen=seen)
        self.assertEqual((await self.until(ws, "game"))["you"], other)
        self.assertEqual((await ws.receive_json())["n"], seen + 1)
        self.assertEqual((await self.until(ws, "status"))["turn"], after["turn"])

        await ws.send_json({"type": "mine", "keys": [ann_key, bob_key, "nonsense"]})
        games = (await self.until(ws, "mine"))["games"]
        self.assertEqual([g["names"] for g in games], [["Bob"], ["Ann"]])
        late = await self.enter(type="join", code=code, name="Cy", icon=1)
        self.assertIn("already started", (await self.until(late, "error"))["text"])

    async def test_the_clock_skips_somebody_who_stays_away(self):
        with mock.patch("server.app.CLOCK_SECONDS", 0.05), \
                mock.patch("server.rooms.TURN_SECONDS", 1):
            await self.client.close()
            self.client = await self.start()
            ann, _, code = await self.create(opponents=[0])
            bob = await self.enter(type="join", code=code, name="Bob", icon=1)
            await self.until(bob, "lobby")
            await ann.send_json({"type": "start"})
            await self.until(ann, "status")
            await ann.send_json({"type": "ready"})
            while (status := await self.until(ann, "status"))["phase"] == SHOP:
                pass
            self.assertEqual((status["phase"], status["away"]), (AIM, [1]))
            self.assertEqual(status["waiting"], [0])

    async def test_removed_from_the_lobby(self):
        ann, _, code = await self.create(opponents=[0, 6])
        bob = await self.enter(type="join", code=code, name="Bob", icon=1)
        await self.until(bob, "lobby")
        await ann.send_json({"type": "remove", "player": 1})
        await self.until(bob, "gone")
        await bob.send_json({"type": "start"})                      # has no effect
        await ann.send_json({"type": "quit"})
        ws = await self.enter(type="join", code=code, name="Bob", icon=1)
        self.assertIn("no game", (await self.until(ws, "error"))["text"])

    async def test_guessing_codes_and_making_games_is_limited(self):
        _, _, code = await self.create()
        ws = await self.client.ws_connect("/ws")
        for _ in range(31):
            await ws.send_json({"type": "join", "code": "AAAAA"})
            text = (await self.until(ws, "error"))["text"]
        self.assertIn("too many", text)
        await ws.send_json({"type": "join", "code": code, "name": "Bob", "icon": 1})
        self.assertIn("too many", (await self.until(ws, "error"))["text"])
        for _ in range(30):
            await ws.send_json(NEW)
        self.assertIn("too many", (await self.until(ws, "error"))["text"])

    async def test_wrong_key_and_nonsense(self):
        ws = await self.client.ws_connect("/ws")
        await ws.send_json({"type": "resume", "key": "guess"})
        await self.until(ws, "gone")
        for bad in ("[]", "{", "x" * 5000):
            ws = await self.client.ws_connect("/ws")
            await ws.send_str(bad)
            await ws.receive(timeout=5)
            self.assertTrue(ws.closed)

    async def admin(self, path="/admin.json", password="sécret"):
        return await self.client.get(path, auth=BasicAuth("", password, "utf-8"))

    async def test_admin_sees_all_games(self):
        self.assertEqual((await (await self.admin()).json())["games"], [])
        _, _, lobby = await self.create(opponents=[0, 6])
        ann, ann_key, code = await self.create(opponents=[0, 6], rounds=3)
        bob = await self.enter(type="join", code=code, name="Bob", icon=1)
        await self.until(bob, "lobby")
        await ann.send_json({"type": "start"})
        await self.until(ann, "status")
        await self.until(bob, "status")
        await bob.send_json({"type": "quit"})
        await ann.send_json({"type": "buy", "item": 1})
        await self.until(ann, "status")
        response = await self.admin()
        text = await response.text()
        playing, waiting = json.loads(text)["games"]
        self.assertEqual((playing["code"], playing["state"], playing["round"], playing["rounds"],
                          playing["computers"]), (code, "shop", 1, 3, 1))
        self.assertEqual([(p["name"], p["online"], p["waiting"], p["quit"]) for p in playing["people"]],
                         [("Ann", True, True, False), ("Bob", False, False, True)])
        self.assertEqual((waiting["code"], waiting["state"], waiting["missing"], waiting["computers"]),
                         (lobby, "lobby", 1, 1))
        self.assertNotIn(ann_key, text)
        self.assertNotIn(server_app.hashed(ann_key), text)

        with mock.patch("scorch.turns.SAVE_FORMAT", 255):       # made by another version
            games = (await (await self.admin()).json())["games"]
        self.assertEqual({g["code"]: g["state"] for g in games}, {code: "broken", lobby: "lobby"})

    async def test_shot_log(self):
        ann, _, code = await self.create(opponents=[0], rounds=3)
        bob = await self.enter(type="join", code=code, name="Bob", icon=1)
        await self.until(bob, "lobby")
        await ann.send_json({"type": "start"})
        sockets = (ann, bob)
        for ws in sockets:
            await self.until(ws, "status")
        for ws in sockets:
            await ws.send_json({"type": "ready"})
        async def turn():
            while (status := await self.until(ann, "status"))["phase"] != AIM:
                pass
            return 0 if status["your_turn"] else 1
        shooter = await turn()
        await sockets[shooter].send_json({"type": "fire", "angle": 90, "power": 123, "weapon": 0})
        await turn()
        async def ask(ws, **msg):
            await ws.send_json({"type": "log", **msg})
            return (await self.until(ws, "log"))["shots"]
        (mine,), (theirs,) = await ask(sockets[shooter]), await ask(sockets[1 - shooter])
        self.assertEqual((mine["player"], mine["angle"], mine["power"], mine["round"]), (shooter, 90, 123, 1))
        self.assertEqual(theirs["angle"], 90)
        self.assertNotIn("power", theirs)                       # it would give the aim away
        self.assertEqual(await ask(ann, after=mine["turn"]), [])
        self.assertEqual(len(await ask(ann, after="x")), 1)

        path = f"/admin/shots.json?code={code}"
        self.assertEqual((await self.client.get(path)).status, 401)
        log = await (await self.admin(path)).json()
        self.assertEqual([(s["name"], s["weapon_name"], s["power"]) for s in log["shots"]],
                         [(("Ann", "Bob")[shooter], "Baby Missile", 123)])
        self.assertEqual((await self.admin("/admin/shots.json?code=NOPE")).status, 404)

    async def test_highscores_are_public(self):
        self.assertEqual((await self.client.get("/highscores")).status, 200)
        response = await self.client.get("/highscores.json")
        self.assertEqual((response.status, await response.json()), (200, []))

    async def test_admin_needs_the_password(self):
        self.assertEqual((await self.client.get("/admin")).status, 200)      # the login form
        self.assertEqual((await self.admin()).status, 200)
        response = await self.client.get("/admin.json")
        self.assertEqual(response.status, 401)
        self.assertNotIn("WWW-Authenticate", response.headers)
        for bad in ("Basic", "Basic !", "Bearer x", "Basic /w=="):
            response = await self.client.get("/admin.json", headers={"Authorization": bad})
            self.assertEqual(response.status, 401, bad)
        for _ in range(6):
            self.assertEqual((await self.admin(password="guess")).status, 401)
        self.assertEqual((await self.admin()).status, 429)

    async def test_no_admin_page_without_a_password_on_the_server(self):
        await self.client.close()
        for self.admin_password in (None, ""):
            self.client = await self.start()
            self.assertEqual((await self.admin("/admin", "")).status, 404)
            self.assertEqual((await self.admin("/admin.json", "")).status, 404)
            await self.client.close()

    async def test_only_page_files_are_served(self):
        self.assertEqual((await self.client.get("/")).status, 200)
        self.assertEqual((await self.client.get("/assets.json")).status, 200)
        for path in ("/server/app.py", "/%2e%2e%2frooms.sqlite3", "/..%2fREADME.md", "/no.js"):
            self.assertEqual((await self.client.get(path)).status, 404, path)


def finished(code, scores, rounds=1, left=(), cash=50000):
    room = make_group(*scores, rounds=rounds, cash=cash, opponents=[0] * (len(scores) - 1) + [6])
    room.code, room.gs.phase = code, GAME_OVER
    for tank, score in zip(room.gs.tanks, [*scores.values(), 99999]):       # the computer wins
        tank.score = score
    for seat in room.seats:
        seat["key"] += code                # keys are never the same in two games
    for seat in left:
        room.remove(seat)
    return room


class StoreTests(unittest.TestCase):
    def names(self, store):
        return [(s["rounds"], s["name"], s["score"]) for s in store.highscores()]

    def test_highscores_are_for_people_who_finished(self):
        store = Store(":memory:")
        playing = make_group("Ann", "Bob")
        playing.gs.tanks[0].score = 500
        store.add(playing)
        self.assertEqual(store.highscores(), [])
        room = finished("AAAAA", {"Ann": 100, "Bob": 300, "Cy": 900, "Di": -5}, left=[2])
        game = store.add(room)
        store.save(game, room)                                  # is not counted twice
        store.add(finished("BBBBB", {"Ann": 200, "Eve": 0}, rounds=3, cash=0))
        expected = [(1, "Bob", 300), (1, "Ann", 100), (3, "Ann", 200)]
        self.assertEqual(self.names(store), expected)
        self.assertEqual([(s["cash"], s["people"], s["computers"]) for s in store.highscores()],
                         [(50000, 3, 1), (50000, 3, 1), (0, 1, 1)])
        store.delete(game)
        self.assertEqual(self.names(store), expected)

    def test_only_the_best_highscores_are_kept(self):
        store = Store(":memory:")
        for n in range(1, TOP + 4):
            store.add(finished(f"CODE{n}", {"Ann": n}))
        self.assertEqual([s["score"] for s in store.highscores()], list(range(TOP + 3, 3, -1)))

    def test_games_finished_before_there_were_highscores_count(self):
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "rooms.sqlite3")
            store = Store(path)
            store.add(finished("AAAAA", {"Ann": 100}))
            with store.db:
                store.db.execute("DROP TABLE highscores")
            store.db.close()
            store = Store(path)
            self.assertEqual(self.names(store), [(1, "Ann", 100)])
            store.db.close()

    def test_old_games_and_replays_are_deleted(self):
        store = Store(":memory:")
        lobby = store.add(Room.create(NEW, "a", "AAAAA"))
        game = store.add(Room.create(NEW, "b", "BBBBB"))
        room = store.load(game)
        room.start(1)
        for room.turn in range(1, KEEP_REPLAYS + 6):
            room.entry = {"turn": room.turn}
            store.save(game, room, f"{room.turn}")
        self.assertEqual(len(store.shots_after(game, 0)), KEEP_REPLAYS + 5)     # all of them
        self.assertEqual(store.replays_after(game, 0)[0], "6")
        now = time.time()
        store.clean(now)
        self.assertEqual(store.count(), 2)
        store.clean(now + KEEP_LOBBY_SECONDS + 60)
        self.assertEqual((store.load(lobby), store.find("a"), store.count()), (None, None, 1))
        store.clean(now + KEEP_SECONDS + 60)
        self.assertEqual((store.count(), store.replays_after(game, 0), store.shots_after(game, 0)), (0, [], []))


if __name__ == "__main__":
    unittest.main()
