"""Every weapon and piece of gear, fired in a real room on level ground.
Run:  python -m unittest tests.test_weapons"""
import json
import math
import unittest

from scorch import ai, constants as C, damage, physics, weapons
from scorch.game import AIM
from scorch.objects import Projectile
from scorch.weapon_behaviors import fire_laser
from server.rooms import Room

GROUND = 300
TARGET = 500
SHOTS = [i.idx for i in weapons.ITEMS if i.offensive]
slot_of = {i.name: i.idx for i in weapons.ITEMS}


def make_range(wind=0, shield=None):
    """A room where player 0 is about to shoot at player 1, 300 pixels to the right."""
    people = ("Ann", "Bob", "Cy")
    room = Room.create({"name": "Ann", "icon": 1, "opponents": [0, 0], "rounds": 1, "cash": 0},
                       "Ann", "ABCDE")
    for name in people[1:]:
        room.join({"name": name, "icon": 1}, name)
    room.start(1)
    while room.advance():
        pass
    gs = room.gs
    assert gs.phase == AIM
    gs.terrain.grid[:] = C.COL_SKY
    gs.terrain.grid[:, GROUND:] = C.DIRT_SHADE_LO + 8
    for tank, x in zip(gs.tanks, (200, TARGET, 800)):
        tank.x, tank.y = x, GROUND - 1
    gs.current_shooter, gs.cfg.wind, gs.cfg.CHANGING_WIND = gs.tanks[0], wind, "OFF"
    gs.tanks[0].inventory = [5] * weapons.NUM_ITEMS
    if shield is not None:
        gs.tanks[1].inventory[shield] = 1
        gs._arm_best_shield(gs.tanks[1], announce=False)
    return room


def fire(room, weapon, angle=45, power=500):
    room.handle(0, {"type": "fire", "angle": angle, "power": power, "weapon": weapon})
    while replay := room.advance():
        json.dumps(replay)


def aim(room, x, angle=45):
    """The power that brings an unguided shot down at column x."""
    gs = room.gs
    return min(range(200, 1000, 5), key=lambda p: abs(
        (ai._simulate_landing(gs, gs.tanks[0], angle, p, GROUND - 5) or 1e9) - x))


def guide(room, name, **target):
    room.handle(0, {"type": "gear", "do": "guidance", "item": slot_of[name]})
    room.handle(0, {"type": "gear", "do": "target", **target})


class WeaponTests(unittest.TestCase):
    def test_every_weapon_can_be_fired(self):
        for slot in SHOTS:
            for power in (0, 480, 1000):
                with self.subTest(weapon=weapons.ITEMS[slot].name, power=power):
                    room = make_range()
                    fire(room, slot, 60, power)
                    self.assertEqual(room.gs.tanks[0].inventory[slot], 4)

    def test_harmless_weapons_leave_shields_alone(self):
        power = aim(make_range(), TARGET)
        for shield in weapons.SHIELD_SLOTS:
            for name in ("Tracer", "Dirt Clod", "Liquid Dirt", "Riot Bomb", "Digger"):
                with self.subTest(shield=weapons.ITEMS[shield].name, weapon=name):
                    room = make_range(shield=shield)
                    fire(room, slot_of[name], power=power)
                    self.assertEqual(room.gs.tanks[1].shield_hp, weapons.ITEMS[shield].params["hp"])

    def test_dirt_covers_a_shielded_tank(self):
        room = make_range(shield=weapons.SLOT_SHIELD)
        fire(room, slot_of["Dirt Ball"], power=aim(room, TARGET))
        self.assertLess(room.gs.terrain.column_top(TARGET), GROUND - 10)

    def test_shots_explode_on_a_shield(self):
        for shield, left, health in ((weapons.SLOT_SHIELD, 0, 100), (weapons.SLOT_HEAVY_SHIELD, 50, 100),
                                     (weapons.SLOT_MAG_DEFLECTOR, 0, 55)):
            for name in ("Missile", "Baby Nuke", "Nuke"):
                with self.subTest(shield=weapons.ITEMS[shield].name, weapon=name):
                    gs = make_range(shield=shield).gs
                    tank, near = gs.tanks[1:]
                    near.x = TARGET + 15
                    shot = Projectile(gs.tanks[0], weapons.ITEMS[slot_of[name]], tank.x, tank.y - 8, 0, -100)
                    gs._resolve_hit(shot, ("tank", tank, tank.x, tank.y - 8))
                    self.assertEqual((tank.shield_hp, tank.health), (left, health))
                    self.assertTrue(gs.explosions)
                    self.assertFalse(shot.active)
                    self.assertGreater(gs.terrain.column_top(TARGET), GROUND)
                    self.assertLess(near.health, 100)
                    self.assertIsNone(gs.spared)

    def test_force_shield_bounces_shots_away(self):
        gs = make_range(shield=weapons.SLOT_FORCE_SHIELD).gs
        tank = gs.tanks[1]
        for side in range(10, 180, 10):              # where on the ring it comes in
            with self.subTest(side=side):
                tank.shield_hp = 100
                out = math.cos(math.radians(side)), math.sin(math.radians(side))
                shot = Projectile(gs.tanks[0], weapons.ITEMS[0], tank.x + 14 * out[0],
                                  tank.y - 14 * out[1], -300 * out[0], -300 * out[1])
                gs._force_deflect(shot)
                self.assertGreater(shot.vx * out[0] + shot.vy * out[1], 200)
                self.assertEqual(tank.shield_hp, 0)

    def test_force_shield_saves_the_tank(self):
        room = make_range(shield=weapons.SLOT_FORCE_SHIELD)
        fire(room, 0, 45, aim(room, TARGET - 4))
        self.assertEqual(room.gs.tanks[1].health, 100)

    def test_laser_follows_the_barrel_without_power(self):
        room = make_range()
        room.gs.tanks[0].angle = 90
        shot = physics.launch(room.gs.tanks[0], room.gs.cfg, weapons.ITEMS[slot_of["Laser"]], 0)
        shot.state["energy"] = 2000
        fire_laser(room.gs, shot)
        self.assertLess(max(abs(x - 200) for x, _ in shot.trail), 2)

    def test_funky_bomb_throws_out_bomblets(self):
        room = make_range(wind=60)
        gs = room.gs
        power = aim(room, 350)
        room.handle(0, {"type": "fire", "angle": 45, "power": power, "weapon": slot_of["Funky Bomb"]})
        frames = room.advance()["frames"]
        arcs, blasts = {}, {}
        for frame in frames:
            for x, y, _, *n in frame.get("shots", []):
                if n:
                    arcs.setdefault(n[0], []).append((x, y))
            for e in frame.get("explosions", []):
                if "rgb" in e:
                    blasts[e["x"], e["y"]] = e
        self.assertEqual(sorted(arcs), [1, 2, 3, 4, 5, 6])
        tops = [min(y for _, y in arc) for arc in arcs.values()]
        self.assertLess(max(tops) - min(tops), 4)
        self.assertLess(max(tops), GROUND - 80)
        self.assertGreater(len(blasts), 4)
        first = next(iter(blasts))
        self.assertLess(math.dist(gs.last_landing, first), 2)      # not where a bomblet fell
        self.assertEqual(gs.arcs, [])

    def test_funky_bomblets_do_not_go_off_inside_the_tank_that_was_hit(self):
        gs = make_range(shield=weapons.SLOT_HEAVY_SHIELD).gs
        tank = gs.tanks[1]
        shot = Projectile(gs.tanks[0], weapons.ITEMS[slot_of["Funky Bomb"]], tank.x, tank.y - 8, 0, -100)
        gs.projectiles = [shot]
        gs._resolve_hit(shot, ("tank", tank, tank.x, tank.y - 8))
        for _ in range(200):
            gs._step_flight()
        self.assertTrue(tank.alive)
        self.assertEqual(len(gs.projectiles), 6)

    def test_digger_that_lands_beside_the_map(self):
        for name in ("Heavy Digger", "Heavy Sandhog"):
            for x, angle in ((950, 20), (10, 160)):
                with self.subTest(weapon=name, x=x):
                    room = make_range()
                    room.gs.terrain.grid[:, GROUND:] = C.COL_SKY
                    room.gs.tanks[0].x, room.gs.tanks[0].y = x, 430
                    fire(room, slot_of[name], angle, 150)


class NearMissTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gs = make_range().gs

    def blast(self, dx, dy, radius=10, **options):
        """The damage of a blast this far from the middle of the target's base."""
        gs, tank = self.gs, self.gs.tanks[1]
        tank.health, tank.alive = C.TANK_DEFAULT_HEALTH, True
        damage.explode(gs, tank.x + dx, tank.y + dy, radius, carve=False, **options)
        return C.TANK_DEFAULT_HEALTH - tank.health

    def test_a_blast_that_touches_a_tank_does_limited_damage(self):
        for dx, dy in ((8, 0), (-8, 0), (10, 0), (10, 1), (8, -8), (10, -17), (0, -19), (16, 0)):
            with self.subTest(dx=dx, dy=dy):
                self.assertGreater(self.blast(dx, dy), 0)
                self.assertLessEqual(self.blast(dx, dy), C.NEAR_MISS_MOST)

    def test_damage_falls_with_distance_until_the_blast_misses(self):
        found = [self.blast(dx, 0) for dx in range(8, 20)]
        self.assertEqual(found, sorted(found, reverse=True))
        self.assertEqual(self.blast(17, 0), 0)
        self.assertEqual(self.blast(0, -20), 0)

    def test_stronger_blasts_and_limits_stay_as_they_were(self):
        self.assertEqual(self.blast(0, 0), 100)
        self.assertEqual(self.blast(10, 0, radius=20), 50)
        self.assertEqual(self.blast(8, 0, most=5), 5)


class GuidanceTests(unittest.TestCase):
    def test_ballistic_guidance_allows_for_wind(self):
        for wind in (-60, 0, 60):
            for angle in (45, 60, 75):
                with self.subTest(wind=wind, angle=angle):
                    room = make_range(wind)
                    guide(room, "Bal Guidance", player=1)
                    fire(room, 0, angle, 100)
                    self.assertFalse(room.gs.tanks[1].alive)

    def test_lazy_boy_explodes_at_the_chosen_point(self):
        for x, y in ((500, 150), (350, 200), (60, 40), (900, 280)):
            with self.subTest(x=x, y=y):
                room = make_range(30)
                guide(room, "Lazy Boy", x=x, y=y)
                fire(room, 0, 60)
                self.assertLess(math.dist(room.gs.last_landing, (x, y)), 3)

    def test_weak_guided_shots_do_not_hover(self):
        for name in ("Horz Guidance", "Lazy Boy"):
            for power in (0, 100, 300):
                for wind in (-60, 60):
                    with self.subTest(guidance=name, power=power, wind=wind):
                        room = make_range(wind)
                        guide(room, name, x=500, y=150)
                        fire(room, 0, 60, power)
                        if name == "Lazy Boy":
                            self.assertLess(math.dist(room.gs.last_landing, (500, 150)), 3)

    def test_every_weapon_with_guidance_to_open_air(self):
        for name in ("Horz Guidance", "Vert Guidance", "Lazy Boy"):
            for slot in SHOTS:
                with self.subTest(guidance=name, weapon=weapons.ITEMS[slot].name):
                    room = make_range()
                    guide(room, name, x=350, y=200)
                    fire(room, slot, 60)

    def test_guided_shots_do_not_bounce_for_ever(self):
        for name in ("Horz Guidance", "Vert Guidance", "Lazy Boy"):
            with self.subTest(guidance=name):
                room = make_range(shield=weapons.SLOT_FORCE_SHIELD)
                guide(room, name, player=1)
                fire(room, slot_of["Tracer"], 60)


class GearTests(unittest.TestCase):
    def test_new_parachutes_work_after_running_out(self):
        gs = make_range().gs
        tank = gs.tanks[1]
        tank.inventory[weapons.SLOT_PARACHUTE], tank.cash = 1, 100000
        gs.terrain.grid[:, :GROUND + 40] = C.COL_SKY
        gs._settle_tank(tank)
        self.assertEqual((tank.parachutes, tank.health), (0, 100))
        self.assertTrue(gs.economy.buy(tank, weapons.SLOT_PARACHUTE))
        gs.terrain.grid[:, :GROUND + 80] = C.COL_SKY
        gs._settle_tank(tank)
        self.assertEqual(tank.health, 100)


if __name__ == "__main__":
    unittest.main()
