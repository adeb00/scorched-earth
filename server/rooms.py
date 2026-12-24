"""One game room: who sits where, and what each player may do.

This file knows the rules but nothing about networking.  handle() applies one
request from a player and advance() plays out whatever follows.  Both return
messages as plain dictionaries.
"""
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
HEAT = weapons.by_name("Heat Guidance").idx
MAX_MOVE_STEPS = 20
# Computer tanks can duel for hundreds of turns.  Once every person is out, they get
# this many more; then the round ends and whoever is left has survived it.
TURNS_WITHOUT_PEOPLE = 12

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
    """`seats` maps a player's secret key to their tank number."""

    def __init__(self, gs, seats):
        self.gs = gs
        self.seats = seats

    @classmethod
    def create(cls, msg, key, seed):
        icon = _whole(msg, "icon", 0, len(TANK_ICONS) - 1)
        if TANK_ICONS[icon][1]:
            raise TurnError("that tank is for computer players")
        computers = msg.get("computers")
        if (not isinstance(computers, list) or not 1 <= len(computers) < MAX_TANKS
                or any(type(c) is not int or not 1 <= c <= len(COMPUTER_TYPES)
                       for c in computers)):
            raise TurnError("choose 1 to 9 computer opponents")
        if msg.get("rounds") not in ROUND_CHOICES or msg.get("cash") not in CASH_CHOICES:
            raise TurnError("choose the rounds and starting cash from the list")
        cfg = Config()
        cfg.MAXROUNDS, cfg.INITIAL_CASH = int(msg["rounds"]), int(msg["cash"])
        players = [{"name": clean_name(msg.get("name")), "tank_icon": icon}]
        for n, kind in enumerate(computers, 1):
            players.append({"name": f"{COMPUTER_TYPES[kind - 1]} {n}", "ai_class": kind,
                            "tank_icon": (icon + n) % len(TANK_ICONS)})
        cfg.MAXPLAYERS = len(players)
        gs = turns.new_game(cfg, *WORLD, players, seed)
        gs.turns_without_people = 0
        return cls(gs, {key: 0})

    # -------------------------------------------------------------- requests
    def handle(self, player, msg):
        """Apply one request.  Returns True when the game may now move on."""
        action = {"fire": self._fire, "gear": self._gear, "buy": self._buy,
                  "sell": self._sell, "ready": self._ready}.get(msg.get("type"))
        if action is None:
            raise TurnError("unknown request")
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
        gs = self.gs
        if gs.phase == SHOP:
            gs.run_ai_buys()
            gs.begin_next_round()
            gs.turns_without_people = 0
            return True
        if gs.phase != ROUND_END:
            raise TurnError("there is nothing to continue")
        gs.proceed_after_round()
        return True

    # -------------------------------------------------------------- messages
    def advance(self):
        """Play one turn if the game can move on.  Returns its replay, or None."""
        gs = self.gs
        if gs.phase == TURN_START and not any(
                t.alive and t.ai_class == C.AI_HUMAN for t in gs.tanks):
            if gs.turns_without_people >= TURNS_WITHOUT_PEOPLE:
                gs.finish_round()
            gs.turns_without_people += 1
        if not turns.needs_play(gs):
            return None
        return dict(turns.play_turn(self.gs), type="replay")

    def snapshot(self, player):
        """Everything a phone needs to show the room from scratch."""
        gs = self.gs
        return {
            "type": "game", "you": player, "size": [gs.w, gs.h],
            "rounds": gs.cfg.MAXROUNDS, "picture": turns.full_picture(gs),
            "players": [{"name": t.name, "icon": t.tank_icon, "human": t.ai_class == C.AI_HUMAN}
                        for t in gs.tanks],
        }

    def status(self, player):
        """What the player can do next, including their private supplies."""
        gs, t = self.gs, self.gs.tanks[player]
        out = {
            "type": "status", "phase": gs.phase,
            "your_turn": gs.phase == AIM and gs.current_shooter is t,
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
        if gs.phase in (ROUND_END, GAME_OVER):
            out["rankings"] = self._rankings()
        return out

    def _shop(self, tank):
        eco = self.gs.economy
        rate = (C.SELLBACK_MULT_FREEMARKET if eco.cfg.is_on("FREE_MARKET")
                else C.SELLBACK_MULT_NORMAL)
        rows = []
        for slot, item in enumerate(weapons.ITEMS):
            if slot == weapons.SLOT_AUTO_DEFENSE:      # does nothing in turn-based play
                continue
            if not eco.available[slot] and not tank.inventory[slot]:
                continue
            sold = min(item.bundle, tank.inventory[slot])
            rows.append({"item": slot, "price": int(eco.price[slot]),
                         "buy": bool(eco.available[slot] and tank.cash >= eco.price[slot]
                                     and tank.inventory[slot] < C.INVENTORY_CAP),
                         "sell": 0 if slot == weapons.SLOT_BABY_MISSILE else
                         round(eco.price[slot] * sold * rate / item.bundle)})
        return rows

    def _rankings(self):
        gs = self.gs
        ranked = gs.ranking or scoring.rank(gs)
        out = {"left": gs.cfg.MAXROUNDS - gs.round_index, "over": gs.phase == GAME_OVER,
               "rows": [{"player": t.player_index, "wins": t.win_counter, "cash": t.cash,
                         "score": t.score} for t in ranked]}
        if out["over"]:
            out["quote"] = list(talk.WAR_QUOTES[abs(sum(t.score for t in ranked))
                                                % len(talk.WAR_QUOTES)])
        return out
