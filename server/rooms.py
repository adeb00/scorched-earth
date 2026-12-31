"""One game room: the lobby, who sits where, and what each player may do.

This file knows the rules but nothing about networking.  handle() applies one
request from a player and advance() plays out whatever follows.  Messages are plain
dictionaries.
"""
import random

from scorch import constants as C, movement, scoring, talk, turns, weapons
from scorch.config import Config
from scorch.game import AIM, GAME_OVER, ROUND_END, SETTLE, SHOP, TURN_START
from scorch.sound import sfx
from scorch.tank_icons import TANK_ICONS
from scorch.turns import TurnError

WORLD = (960, 440)
MAX_TANKS = 10
MAX_NAME = 12
ROUND_CHOICES = (1, 3, 5, 10, 20)
CASH_CHOICES = (0, 10000, 50000, 200000)
COMPUTER_TYPES = ("Moron", "Shooter", "Poolshark", "Tosser", "Chooser", "Spoiler",
                  "Cyborg", "Unknown")          # list position + 1 = engine class
# How good each type is, from 1 to 5; 0 = a surprise.  The other types are no longer offered:
# they were too much like these.  Games that still have them get the nearest one.
SKILLS = {"Moron": 1, "Tosser": 2, "Spoiler": 3, "Chooser": 4, "Cyborg": 5, "Unknown": 0}
COMPUTER_CHOICES = tuple(COMPUTER_TYPES.index(name) + 1 for name in SKILLS)
RETIRED = {2: 5, 3: 5}                          # Shooter and Poolshark -> Chooser
# First names of Formula 1 drivers.  Every computer gets a different one.
COMPUTER_NAMES = (
    "Max", "Lewis", "Charles", "Lando", "Oscar", "George", "Carlos", "Fernando", "Sergio",
    "Pierre", "Esteban", "Lance", "Yuki", "Alex", "Nico", "Kimi", "Valtteri", "Daniel",
    "Sebastian", "Jenson", "Mika", "Michael", "Ayrton", "Alain", "Niki", "Nigel", "Damon",
    "Jacques", "Juan Pablo", "Rubens", "Felipe", "Mark", "David", "Gerhard", "Nelson",
    "Emerson", "Jackie", "Graham", "Jim", "Gilles", "Jody", "Mario", "Jochen", "Stirling",
    "Romain", "Kevin", "Jos", "Liam", "Isack", "Gabriel", "Franco", "Oliver")
HUMAN = 0                                       # an opponent who still has to join
HEAT = weapons.by_name("Heat Guidance").idx
MAX_MOVE_STEPS = 20
TALK_FRAMES = 110                               # how long a speech bubble stays, at 60 a second
# Computer tanks can duel for hundreds of turns.  Once every person is out, they get
# this many more; then the round ends and whoever is left has survived it.
TURNS_WITHOUT_PEOPLE = 12
# How long the others wait for somebody.  After that the player counts as away: their
# turns are skipped until they open the game again.
TURN_SECONDS = 24 * 3600

# Turns record their own sounds.  Everything else on the server stays silent.
sfx.recorder = lambda event, kw: None


def clean_name(value):
    name = "".join(ch for ch in str(value or "") if ch.isprintable()).strip()
    return name[:MAX_NAME] or "Player"


def _whole(msg, key, low, high):
    value = msg.get(key)
    if type(value) is not int or not low <= value <= high:
        raise TurnError(f"{key} must be a whole number from {low} to {high}")
    return value


class Room:
    """A lobby first, and a running game once `gs` is set.

    Each seat is {"key", "name", "icon", "person"}: a hash of the player's secret key,
    how they look, and their permanent number in the store.  The number is missing in
    older games and on phones that still have the old page.  Seat numbers are tank numbers.  Computers come after the people."""

    # Saved as JSON next to the engine's own data.
    FIELDS = ("code", "seats", "settings", "turn", "ready", "away", "quit",
              "results", "turns_without_people", "deadline", "deadline_turn")

    def __init__(self, gs=None, **info):
        self.gs = gs
        self.code = ""
        self.seats = []
        self.settings = {}
        self.turn = 0                  # how many replays there have been
        self.ready = []                # seats that have finished shopping
        self.away = []                 # seats that ran out of time and are skipped
        self.quit = []                 # seats that left for good
        self.results = None            # rankings of the last finished round
        self.turns_without_people = 0
        self.deadline = None           # when the people we wait for run out of time
        self.deadline_turn = None
        self.entry = None              # what the last turn adds to the shot log
        vars(self).update(info)

    def info(self):
        return {name: getattr(self, name) for name in self.FIELDS}

    @classmethod
    def create(cls, msg, key, code):
        room = cls(code=code)
        room.configure(msg)
        room.join(msg, key)
        return room

    # ----------------------------------------------------------------- lobby
    def configure(self, msg):
        opponents = msg.get("opponents")
        if (not isinstance(opponents, list)
                or not all(type(kind) is int and HUMAN <= kind <= len(COMPUTER_TYPES)
                           for kind in opponents)):
            raise TurnError("choose the opponents from the list")
        if len(opponents) >= MAX_TANKS:
            raise TurnError(f"a game has room for {MAX_TANKS} tanks")
        if opponents.count(HUMAN) + 1 < len(self.seats):
            raise TurnError(f"{len(self.seats)} people have already joined")
        if msg.get("rounds") not in ROUND_CHOICES or msg.get("cash") not in CASH_CHOICES:
            raise TurnError("choose the rounds and starting cash from the list")
        self.settings = {"rounds": int(msg["rounds"]), "cash": int(msg["cash"]),
                         "opponents": [RETIRED.get(kind, kind) for kind in opponents]}

    @property
    def opponents(self):
        """Everyone but the player who made the game: HUMAN or a computer type each."""
        if "opponents" in self.settings:
            return [RETIRED.get(kind, kind) for kind in self.settings["opponents"]]
        # A lobby saved before there was one list.
        people = self.settings.get("people", max(2, len(self.seats)))
        return [HUMAN] * (people - 1) + [RETIRED.get(kind, kind) for kind in self.settings["computers"]]

    @property
    def people(self):
        """How many people play, whether or not they have joined yet."""
        return self.opponents.count(HUMAN) + 1

    def open(self):
        """Whether somebody can still join."""
        return not self.gs and len(self.seats) < self.people

    def join(self, msg, key):
        if self.gs:
            raise TurnError("that game has already started")
        if len(self.seats) >= self.people:
            raise TurnError("that game is full")
        icon = _whole(msg, "icon", 0, len(TANK_ICONS) - 1)
        if TANK_ICONS[icon][1]:
            raise TurnError("that tank is for computer players")
        name = wanted = clean_name(msg.get("name"))
        taken = {s["name"].lower() for s in self.seats}
        n = 1
        while name.lower() in taken:
            n += 1
            name = f"{wanted[:MAX_NAME - 3]} {n}"
        self.seats.append({"key": key, "name": name, "icon": icon})

    def seat(self, key):
        """The seat number for a hashed key, or None."""
        return next((i for i, s in enumerate(self.seats) if s["key"] == key), None)

    def remove(self, seat):
        """Take a player out for good.  Returns True when nobody is left."""
        if not self.gs:
            del self.seats[seat]               # the next player becomes the host
            return not self.seats
        self.seats[seat]["key"] = None
        self.quit.append(seat)
        if seat in self.away:
            self.away.remove(seat)
        return len(self.quit) == len(self.seats)

    def start(self, seed):
        if self.gs:
            raise TurnError("the game has already started")
        computers = [kind for kind in self.opponents if kind != HUMAN]
        if not self.opponents:
            raise TurnError("you need at least one opponent")
        if missing := self.people - len(self.seats):
            raise TurnError(f"{missing} more {'person has' if missing == 1 else 'people have'} to join first")
        cfg = Config()
        cfg.MAXROUNDS, cfg.INITIAL_CASH = self.settings["rounds"], self.settings["cash"]
        cfg.USELESS_ITEMS = "OFF"
        cfg.TALKING_TANKS, cfg.TALK_DELAY = "COMPUTERS", TALK_FRAMES
        players = [{"name": s["name"], "tank_icon": s["icon"]} for s in self.seats]
        taken = {s["name"].lower() for s in self.seats}
        # A separate generator, so that picking names does not change the game itself.
        names = random.Random(seed).sample([n for n in COMPUTER_NAMES if n.lower() not in taken], len(computers))
        for n, (kind, name) in enumerate(zip(computers, names), 1):
            players.append({"name": name, "ai_class": kind,
                            "tank_icon": (self.seats[0]["icon"] + n) % len(TANK_ICONS)})
        cfg.MAXPLAYERS = len(players)
        self.gs = turns.new_game(cfg, *WORLD, players, seed)
        for tank, kind in zip(self.gs.tanks[len(self.seats):], computers):
            tank.skill = SKILLS[COMPUTER_TYPES[kind - 1]] or self.gs.rng.pick(5) + 1

    # --------------------------------------------------------- who we wait for
    def present(self):
        return [i for i in range(len(self.seats)) if i not in self.quit and i not in self.away]

    def _playing(self):
        """The people the game waits for.  When everyone is away it simply pauses."""
        return self.present() or [i for i in range(len(self.seats)) if i not in self.quit]

    def waiting(self):
        """Seats that have to do something before the game can go on."""
        if not self.gs:
            return []
        if self.gs.phase == AIM:
            return [i for i in self._playing() if i == self.gs.current_shooter.player_index]
        if self.gs.phase == SHOP:
            return [i for i in self._playing() if i not in self.ready]
        return []

    def update_deadline(self, now):
        """Give people TURN_SECONDS, counted from when the game started waiting.

        There is no limit for somebody who keeps nobody else waiting."""
        if not self.waiting() or len(self.present()) < 2:
            self.deadline = None
        elif self.deadline is None or self.deadline_turn != self.turn:
            self.deadline, self.deadline_turn = now + TURN_SECONDS, self.turn

    def expire(self, now):
        """Mark the people whose time has run out.  Returns True if there were any."""
        if self.deadline is None or now < self.deadline:
            return False
        self.away += self.waiting()
        self.deadline = None
        return True

    def back(self, seat):
        """A player shows up again.  Returns True if they had been marked away."""
        if seat not in self.away:
            return False
        self.away.remove(seat)
        return True

    # -------------------------------------------------------------- requests
    def handle(self, player, msg):
        """Apply one request.  Returns True when the game may now move on."""
        if not self.gs:
            raise TurnError("the game has not started yet")
        action = {"fire": self._fire, "gear": self._gear, "buy": self._buy,
                  "sell": self._sell, "ready": self._ready,
                  "back": lambda tank, msg: False}.get(msg.get("type"))
        if action is None:
            raise TurnError("unknown request")
        self.back(player)
        return bool(action(self.gs.tanks[player], msg))

    def _my_turn(self, tank):
        if self.gs.phase != AIM or self.gs.current_shooter is not tank:
            raise TurnError("it is not your turn")

    def _fire(self, tank, msg):
        self._my_turn(tank)
        guidance = tank.selected_guidance
        if guidance not in (None, HEAT) and tank.guidance_target_pt is None:
            raise TurnError("choose a target first")
        turns.take_shot(self.gs, tank.player_index, msg.get("angle"), msg.get("power"),
                        msg.get("weapon"))
        if guidance is not None and any(p.guidance for p in self.gs.projectiles):
            tank.inventory[guidance] -= 1
        self._aim_at(tank, None, None)
        return True

    @staticmethod
    def _aim_at(tank, guidance, target, point=None):
        tank.selected_guidance = guidance
        tank.guidance_target, tank.guidance_target_pt = target, point

    def _gear(self, tank, msg):
        self._my_turn(tank)
        do, have = msg.get("do"), tank.inventory
        if do == "shield":
            slot = msg.get("item")
            if slot not in weapons.SHIELD_SLOTS or have[slot] < 1:
                raise TurnError("you do not have that shield")
            spec = weapons.ITEMS[slot].params
            have[slot] -= 1
            tank.shield_item, tank.shield_hp = slot, spec["hp"]
            for name in ("push", "deflect", "laserproof", "failproof"):
                setattr(tank, "shield_" + name, spec.get(name, False))
        elif do == "battery":
            if have[weapons.SLOT_BATTERY] < 1:
                raise TurnError("you have no batteries")
            if tank.health >= C.TANK_DEFAULT_HEALTH:
                raise TurnError("your tank is already at full health")
            have[weapons.SLOT_BATTERY] -= 1
            tank.health = min(C.TANK_DEFAULT_HEALTH, tank.health + 10)
        elif do == "parachute":
            tank.parachute_deployed = not tank.parachute_deployed
        elif do == "trigger":
            if not tank.contact_trigger and have[weapons.SLOT_CONTACT_TRIGGER] < 1:
                raise TurnError("you have no contact triggers")
            have[weapons.SLOT_CONTACT_TRIGGER] += 1 if tank.contact_trigger else -1
            tank.contact_trigger = not tank.contact_trigger
        elif do == "guidance":
            slot = msg.get("item")
            if slot is not None and (type(slot) is not int
                                     or not 0 <= slot < weapons.NUM_ITEMS
                                     or weapons.ITEMS[slot].category != "guidance"
                                     or have[slot] < 1):
                raise TurnError("you do not have that guidance system")
            self._aim_at(tank, slot, None)
        elif do == "target":
            self._target(tank, msg)
        elif do == "move":
            return self._move(tank, msg)
        elif do == "retreat":
            self.gs.retreat(tank)
            return True
        else:
            raise TurnError("unknown request")
        return False

    def _target(self, tank, msg):
        if tank.selected_guidance is None:
            raise TurnError("choose a guidance system first")
        if msg.get("player") is not None:
            other = self.gs.tanks[_whole(msg, "player", 0, len(self.gs.tanks) - 1)]
            if other is tank or not other.alive:
                raise TurnError("choose an enemy tank")
            self._aim_at(tank, tank.selected_guidance, other, (other.x, other.y - 4))
        else:
            point = (_whole(msg, "x", 0, self.gs.w - 1), _whole(msg, "y", 0, self.gs.h - 1))
            self._aim_at(tank, tank.selected_guidance, None, point)

    def _move(self, tank, msg):
        direction = _whole(msg, "dir", -1, 1)
        steps = _whole(msg, "steps", 1, MAX_MOVE_STEPS)
        moved = 0
        while moved < steps and tank.alive and movement.move_tank(self.gs, tank, direction):
            moved += 1
        tank.chute_descent = None          # already landed; there is no replay to show it
        if not tank.alive:                 # drove off a cliff
            self.gs.awaiting_human = False
            self.gs.phase = SETTLE
            return True
        if not moved:
            raise TurnError("your tank cannot move any further")
        return False

    def _shop_item(self, msg):
        if self.gs.phase != SHOP:
            raise TurnError("the shop is closed")
        return _whole(msg, "item", 0, weapons.NUM_ITEMS - 1)

    def _buy(self, tank, msg):
        slot = self._shop_item(msg)
        if not self.gs.economy.buy(tank, slot):
            raise TurnError("you cannot buy that right now")

    def _sell(self, tank, msg):
        slot = self._shop_item(msg)
        if slot == weapons.SLOT_BABY_MISSILE or tank.inventory[slot] < 1:
            raise TurnError("you cannot sell that")
        self.gs.economy.sell(tank, slot, weapons.ITEMS[slot].bundle)

    def _ready(self, tank, msg):
        if self.gs.phase != SHOP:
            raise TurnError("the shop is closed")
        seat = tank.player_index
        if msg.get("ready") is False:
            self.ready = [i for i in self.ready if i != seat]
        elif seat not in self.ready:
            self.ready.append(seat)
        return True

    # ----------------------------------------------------------------- playing
    def advance(self):
        """Play one turn if the game can move on.  Returns its replay, or None."""
        gs = self.gs
        self.entry = None
        while not turns.needs_play(gs):
            if gs.phase == GAME_OVER or self.waiting():
                return None
            if gs.phase == ROUND_END:
                self.results = self._rankings()
                gs.proceed_after_round()
            elif gs.phase == SHOP:
                gs.run_ai_buys()
                gs.begin_next_round()
                self.ready, self.turns_without_people = [], 0
            elif gs.phase == AIM:              # this player is away: skip their turn
                gs.current_shooter = None
                gs.awaiting_human = False
                gs.phase = SETTLE
        if gs.phase == TURN_START and not any(gs.tanks[i].alive for i in self._playing()):
            if self.turns_without_people >= TURNS_WITHOUT_PEOPLE:
                gs.finish_round()
                return self.advance()
            self.turns_without_people += 1
        self.turn += 1
        now_round = gs.round_index + 1
        replay = turns.play_turn(gs)
        if entry := turns.take_log(gs):
            self.entry = {"turn": self.turn, "round": now_round,
                          "seconds": round(len(replay["frames"]) / turns.FPS, 1), **entry}
        return dict(replay, type="replay", n=self.turn)

    # -------------------------------------------------------------- messages
    def lobby(self, player):
        return {"type": "lobby", "code": self.code, "you": player,
                "players": [{"name": s["name"], "icon": s["icon"]} for s in self.seats],
                "rounds": self.settings["rounds"], "cash": self.settings["cash"],
                "opponents": self.opponents}

    def summary(self, player):
        """One line for the list of games on the first screen."""
        names = [s["name"] for i, s in enumerate(self.seats) if i != player]
        state = ("lobby" if not self.gs else "over" if self.gs.phase == GAME_OVER else
                 "you" if player in self.waiting() else "others")
        return {"code": self.code, "names": names, "state": state, "people": self.people}

    def highscores(self):
        """(name, score, other people, computers) of everyone who finished the game.
        Only people count: no computers, and nobody who left early."""
        if not self.gs or self.gs.phase != GAME_OVER:
            return []
        people = len(self.seats)
        return [(s["name"], self.gs.tanks[i].score, people - 1, len(self.gs.tanks) - people)
                for i, s in enumerate(self.seats)
                if i not in self.quit and self.gs.tanks[i].score > 0]

    def duel(self):
        """The result between two people who finished a game without other people, whatever the
        computers did: [(person, score, result), ...] with result 1 = won, 0 = draw, -1 = lost.
        The higher score wins, but whoever left for good has lost.  None for other games."""
        if not self.gs or self.gs.phase != GAME_OVER or len(self.seats) != 2:
            return None
        people = [s.get("person") for s in self.seats]
        if None in people or people[0] == people[1]:
            return None
        a, b = (self.gs.tanks[i].score for i in range(2))
        won = (1 in self.quit) - (0 in self.quit) or (a > b) - (a < b)
        return [(people[0], a, won), (people[1], b, -won)]

    def overview(self, online):
        """What the admin page shows.  `online` holds the hashed keys now connected."""
        gs, waiting = self.gs, self.waiting()
        return {
            "state": "lobby" if not gs else "over" if gs.phase == GAME_OVER else
                     "shop" if gs.phase == SHOP else "playing",
            "people": [{"name": s["name"], "online": s["key"] in online, "waiting": i in waiting,
                        "away": i in self.away, "quit": i in self.quit}
                       for i, s in enumerate(self.seats)],
            "missing": 0 if gs else self.people - len(self.seats),
            "computers": len(gs.tanks) - len(self.seats) if gs else
                         len(self.opponents) - self.opponents.count(HUMAN),
            "round": min(gs.round_index + 1, gs.cfg.MAXROUNDS) if gs else 0,
            "rounds": self.settings["rounds"],
        }

    def snapshot(self, player):
        """Everything a phone needs to show the room from scratch."""
        gs = self.gs
        # The type each computer was chosen as: an Unknown one stays unknown.
        kinds = [HUMAN] * len(self.seats) + [kind for kind in self.opponents if kind != HUMAN]
        return {
            "type": "game", "code": self.code, "turn": self.turn, "you": player, "size": [gs.w, gs.h],
            "rounds": gs.cfg.MAXROUNDS, "picture": turns.full_picture(gs),
            "players": [{"name": t.name, "icon": t.tank_icon, "human": i < len(self.seats),
                         "computer": kinds[i]}
                        for i, t in enumerate(gs.tanks)],
        }

    @staticmethod
    def visible(entry, player):
        """A line of the shot log as this player may see it.  What others chose in
        secret stays secret, such as their power: it would give their aim away."""
        if entry["player"] == player:
            return entry
        return {k: v for k, v in entry.items() if k not in ("power", "guidance", "trigger")}

    def status(self, player, now=0):
        """What the player can do next, including their private supplies."""
        gs, t = self.gs, self.gs.tanks[player]
        out = {
            "type": "status", "phase": gs.phase, "turn": self.turn,
            "your_turn": gs.phase == AIM and gs.current_shooter is t,
            "waiting": self.waiting(), "away": self.away + self.quit,
            "seconds": max(0, round(self.deadline - now)) if self.deadline else None,
            "tanks": turns.picture(gs)["tanks"],
            "angle": t.angle, "power": t.power, "weapon": t.selected_weapon,
            "cash": t.cash, "items": list(t.inventory), "health": max(0, int(t.health)),
            "shield": t.shield_item if t.shield_hp > 0 else None,
            "shield_hp": int(t.shield_hp), "parachute": t.parachute_deployed,
            "trigger": t.contact_trigger, "guidance": t.selected_guidance,
            "target": list(t.guidance_target_pt) if t.guidance_target_pt else None,
            "fuel": t.fuel, "can_move": bool(movement.can_move(t)),
        }
        if gs.phase == SHOP:
            out["shop"] = self._shop(t)
            out["ready"] = player in self.ready
        if gs.phase in (SHOP, GAME_OVER) and self.results:
            out["results"] = self.results
        return out

    def _shop(self, tank):
        eco = self.gs.economy
        rate = (C.SELLBACK_MULT_FREEMARKET if eco.cfg.is_on("FREE_MARKET")
                else C.SELLBACK_MULT_NORMAL)
        rows = []
        for slot, item in enumerate(weapons.ITEMS):
            if slot == weapons.SLOT_AUTO_DEFENSE:      # does nothing in turn-based play
                continue
            usable = eco.available[slot] and (tank.mobile or slot != weapons.SLOT_FUEL)
            if not usable and not tank.inventory[slot]:
                continue
            sold = min(item.bundle, tank.inventory[slot])
            rows.append({"item": slot, "price": int(eco.price[slot]),
                         "buy": eco.can_buy(tank, slot),
                         "sell": 0 if slot == weapons.SLOT_BABY_MISSILE else
                         round(eco.price[slot] * sold * rate / item.bundle)})
        return rows

    def _rankings(self):
        gs = self.gs
        ranked = gs.ranking or scoring.rank(gs)
        left = gs.cfg.MAXROUNDS - gs.round_index
        out = {"round": gs.round_index, "left": left, "over": left <= 0,
               "rows": [{"player": t.player_index, "wins": t.win_counter, "cash": t.cash,
                         "score": t.score} for t in ranked]}
        if out["over"]:
            out["quote"] = list(talk.WAR_QUOTES[abs(sum(t.score for t in ranked))
                                                % len(talk.WAR_QUOTES)])
        return out
