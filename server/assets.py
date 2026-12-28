"""Art and tables the phone needs, taken from the engine so they never differ."""
import json

from scorch import palette, sprites, weapons
from scorch.tank_icons import TANK_ICONS, TANK_NAMES

from . import rooms


# One line per item for the shop, looked up by name first and then by category.
ABOUT = {
    "explosive": "Explodes where it lands.", "nuclear": "A huge blast.",
    "multi": "Splits into several warheads.", "special": "Scatters wild explosions.",
    "fire": "Burning liquid that flows downhill.", "tracer": "Harmless. Shows where a shot lands.",
    "roller": "Rolls downhill until it hits something.", "riot": "Clears dirt. Harmless to tanks.",
    "digger": "Digs several tunnels to remove dirt. Harmless to tanks.", "sandhog": "Splits into tunnels that hunt nearby tanks and explode underground.",
    "dirt": "Drops dirt to bury tanks or build cover.", "energy": "Hits at once. Ignores wind.",
    "shield": "Soaks up damage. The best one you own is raised for you.",
    "LeapFrog": "Bounces on and explodes three times.",
    "Earth Disrupter": "Makes loose dirt fall into place.",
    "Plasma Blast": "A burst of energy around your tank. Harms everyone near you, but not you.",
    "Laser": "A straight beam through dirt and tanks. More power reaches further.",
    "Riot Charge": "Clears a wedge of dirt around your own turret. Digs you out.",
    "Riot Blast": "Clears a large wedge of dirt around your own turret. Digs you out.",
    "Heat Guidance": "Steers towards a tank it passes close to.",
    "Bal Guidance": "Works out the power needed to hit your target.",
    "Horz Guidance": "Flies level at your target once it is at the same height.",
    "Vert Guidance": "Drops straight down when it is above your target.",
    "Lazy Boy": "Flies to the exact spot you tap.",
    "Mag Deflector": "A light shield that pushes shots away.",
    "Force Shield": "A shield that bounces shots off.",
    "Super Mag": "The strongest shield. Pushes shots away.",
    "utility": "A handy extra.",
    "Parachute": "Used up to land safely when you fall.",
    "Battery": "Repairs 10 health.",
    "Fuel Tank": "Lets a tank with wheels drive.",
    "Contact Trigger": "Your next shot explodes on first contact instead of tunnelling.",
}


def _icon(slot):
    """A weapon picture as [width, height, rows of colours]; "" is see-through."""
    _, _, w, h, pixels = sprites.decode_record(sprites._raw("A", slot))
    colours = sprites.weapon_icon_palette()
    cells = ["" if v == 0 else "#%02x%02x%02x" % tuple(
        int(c) for c in colours[min(255, sprites.WEAPON_ICON_BASE + abs(v))]) for v in pixels]
    return [w, h, cells]


def build():
    return json.dumps({
        "palette": [[int(c) for c in row] for row in palette.build_palette()],
        "digger": [[int(c) for c in row] for row in palette.digger_glow_rgb()],
        "diggerBase": palette.DIGGER_BAND_LO,
        "sky": {"SHADED": [list(palette.SKY_RAMP_TOP), list(palette.SKY_RAMP_BOTTOM)]},
        "tanks": [{"name": name, "strokes": d["strokes"], "turret": d["turret"], "barrel": d["word0"],
                   "mobile": wheels, "computerOnly": computer}
                  for name, d, (wheels, computer)
                  in zip(TANK_NAMES, sprites.TANK_DESIGNS, TANK_ICONS)],
        "items": [{"name": i.name, "bundle": i.bundle, "category": i.category,
                   "offensive": i.offensive,
                   "about": ABOUT.get(i.name) or ABOUT[i.category], "icon": _icon(i.idx)} for i in weapons.ITEMS],
        "computers": list(rooms.COMPUTER_TYPES),
        # In the order to choose from, weakest first: [kind, skill].
        "computerChoices": [[kind, rooms.SKILLS[rooms.COMPUTER_TYPES[kind - 1]]] for kind in rooms.COMPUTER_CHOICES],
        "rounds": list(rooms.ROUND_CHOICES), "cash": list(rooms.CASH_CHOICES),
        "colours": ["#%02x%02x%02x" % tuple(int(c) for c in palette.build_palette()[palette.tank_color_index(i)])
                    for i in range(rooms.MAX_TANKS)],
        "maxTanks": rooms.MAX_TANKS, "maxName": rooms.MAX_NAME,
        "heat": rooms.HEAT,
        "slots": {"parachute": weapons.SLOT_PARACHUTE, "battery": weapons.SLOT_BATTERY,
                  "trigger": weapons.SLOT_CONTACT_TRIGGER},
    }, separators=(",", ":"))
