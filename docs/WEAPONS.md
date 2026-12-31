# Weapons and equipment

The 48 items in the game, as they work in this version. The table itself is in
[scorch/weapons.py](../scorch/weapons.py), and what each weapon does is in
[scorch/weapon_behaviors.py](../scorch/weapon_behaviors.py). Update this page when you
change either.

## How to read the tables

- **Price** is the starting price in dollars for one bundle. With the free market on,
  prices change during the game.
- **Bundle** is how many you get for that price.
- **Arms** is the arms level needed to buy it. An item is for sale when its level is not
  above the `ARMS` setting (0 to 4).
- **Radius** is the size of the blast in pixels. The `EXPLOSION_SCALE` setting multiplies
  it by 1 (`NORMAL`), 1.5 (`MEDIUM`) or 2 (`LARGE`).

## Damage

A tank starts with 100 health. A blast does 100 damage at its centre and less further
out, down to nothing at the edge:

    damage = (radius - distance) * 100 / radius

The distance is measured to the middle of the tank's base. A blast that only touches the
side or top of a tank still does some damage: up to 30 right beside it, and less further
away.

- A direct hit on a tank without a shield destroys it, whatever the radius. Harmless
  weapons are the exception.
- A shield takes the damage first. What it cannot take goes to the tank.
- A direct hit on a shield counts as 100 damage, whatever the weapon. The weapon then
  explodes as usual, but that blast does not harm the same tank again. A Force Shield
  bounces the shot off instead.
- Falling does 2 damage per pixel, and a shield does not help. A weapon that digs the
  ground away can therefore hurt a tank more than its blast does.

## Weapons that do damage

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 0 | Baby Missile | $400 | 10 | 0 | 10 | Explodes where it lands. |
| 1 | Missile | $1,875 | 5 | 0 | 20 | Explodes where it lands. |
| 2 | Baby Nuke | $10,000 | 3 | 0 | 40 | A large explosion. |
| 3 | Nuke | $12,000 | 1 | 1 | 75 | A huge explosion. |
| 4 | LeapFrog | $10,000 | 2 | 3 | 20 | Explodes three times, hopping on each time: radius 20, 25, then 30. |
| 5 | Funky Bomb | $7,000 | 2 | 4 | 80 | Explodes where it lands (radius 22) and throws out 6 bomblets in high arcs. They come down at random on both sides, each with a radius of 18 to 26. Wind does not move them. |
| 6 | MIRV | $10,000 | 3 | 2 | 20 | Splits at the top of its flight into 4 warheads, each with this radius. |
| 7 | Death's Head | $20,000 | 1 | 4 | 35 | Splits at the top of its flight into 8 warheads, each with this radius. |
| 8 | Napalm | $10,000 | 10 | 2 | 15 | A small burst that does no digging, then burning liquid that flows downhill. The fire does up to 25 damage, or 30 in a deep pool. |
| 9 | Hot Napalm | $20,000 | 2 | 4 | 20 | The same, but the fire does up to 40 damage, or 50 in a deep pool. |

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 12 | Baby Roller | $5,000 | 10 | 2 | 10 | Rolls downhill, then explodes at a tank or in a valley. |
| 13 | Roller | $6,000 | 5 | 2 | 20 | Rolls downhill, then explodes at a tank or in a valley. |
| 14 | Heavy Roller | $6,750 | 2 | 3 | 45 | Rolls downhill, then explodes at a tank or in a valley. |

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 31 | Plasma Blast | $9,000 | 5 | 3 | 40 | A blast around your own tank. It harms everyone near you, but not you. |
| 32 | Laser | $5,000 | 5 | 2 | – | A straight beam through dirt and tanks. It does up to 2,000 damage at full power, and less with distance. A Super Mag stops it. |

## Sandhogs

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 22 | Baby Sandhog | $10,000 | 10 | 0 | 10 | 3 tunnels, up to 60 pixels long. 1 hunts. |
| 23 | Sandhog | $16,750 | 5 | 0 | 15 | 5 tunnels, up to 90 pixels long. 2 hunt. |
| 24 | Heavy Sandhog | $25,000 | 2 | 1 | 20 | 8 tunnels, up to 130 pixels long. 4 hunt. |

A Sandhog splits into tunnels where it hits the ground. Each tunnel ends in an explosion.

- If the nearest enemy is within 60 pixels of the impact, some of the tunnels hunt it.
  The others spread out at random.
- One explosion does at most 25 damage to a tank, but several can hit the same tank.
- The tank then falls into the hole, which usually adds about 15 damage and
  sometimes up to 45.

On flat ground, a tank with full health and no shield usually loses about 40 health to a
Baby Sandhog and about 80 to a Sandhog, which destroys it about one time in six. A Heavy
Sandhog that lands within range destroys it.

The limit of 25 applies only underground. A direct hit still destroys a tank, and with a
Contact Trigger a Sandhog explodes at the surface like a normal shell.

To change the balance, edit `SANDHOG_RANGE`, `SANDHOG_CHARGE` and `TUNNELS` in
`weapon_behaviors.py`.

## Weapons that move dirt

These do no damage themselves, but a tank can still fall.

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 15 | Riot Charge | $2,000 | 10 | 2 | 36 | Clears a wedge of dirt around your own turret, 45 degrees to each side of your aim. Nothing is launched. |
| 16 | Riot Blast | $5,000 | 5 | 3 | 60 | The same, 60 degrees to each side. |
| 17 | Riot Bomb | $5,000 | 5 | 3 | 30 | Clears a ball of dirt where it lands. |
| 18 | Heavy Riot Bomb | $4,750 | 2 | 3 | 45 | Clears a larger ball of dirt. |
| 19 | Baby Digger | $3,000 | 10 | 0 | – | 3 tunnels, up to 50 pixels long. |
| 20 | Digger | $2,500 | 5 | 0 | – | 5 tunnels, up to 80 pixels long. |
| 21 | Heavy Digger | $6,750 | 2 | 1 | – | 8 tunnels, up to 120 pixels long. |

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 25 | Dirt Clod | $5,000 | 10 | 0 | 20 | Drops a ball of dirt. |
| 26 | Dirt Ball | $5,000 | 5 | 0 | 35 | Drops a larger ball of dirt. |
| 27 | Ton of Dirt | $6,750 | 2 | 1 | 70 | Drops a huge ball of dirt. |
| 28 | Liquid Dirt | $5,000 | 5 | 2 | 25 | Drops dirt that settles and fills holes. |
| 29 | Dirt Charge | $5,000 | 10 | 1 | 30 | Throws up a wedge of dirt where it lands. |
| 30 | Earth Disrupter | $5,000 | 10 | 0 | – | Makes all loose dirt on the map fall into place. |

## Tracers

| # | Name | Price | Bundle | Arms | Radius | What it does |
|--:|------|------:|-------:|-----:|-------:|--------------|
| 10 | Tracer | $10 | 20 | 0 | – | Harmless. Shows where a shot lands. |
| 11 | Smoke Tracer | $500 | 10 | 0 | – | Harmless. Leaves a trail along its path. |

## Shields

| # | Name | Price | Bundle | Arms | What it does |
|--:|------|------:|-------:|-----:|--------------|
| 40 | Mag Deflector | $10,000 | 2 | 2 | 55 health. Pushes shots away. |
| 41 | Shield | $20,000 | 3 | 3 | 100 health. |
| 42 | Force Shield | $25,000 | 3 | 3 | 100 health. Bounces shots off. |
| 43 | Heavy Shield | $30,000 | 2 | 4 | 150 health. |
| 44 | Super Mag | $40,000 | 2 | 4 | 200 health. Pushes shots away and stops the Laser. |

## Guidance and other equipment

| # | Name | Price | Bundle | Arms | What it does |
|--:|------|------:|-------:|-----:|--------------|
| 33 | Heat Guidance | $10,000 | 6 | 2 | Steers towards a tank it passes close to. |
| 34 | Bal Guidance | $10,000 | 2 | 2 | Works out the power needed to hit your target. |
| 35 | Horz Guidance | $15,000 | 5 | 1 | Flies level at your target once it is at the same height. |
| 36 | Vert Guidance | $20,000 | 5 | 1 | Drops straight down when it is above your target. |
| 37 | Lazy Boy | $20,000 | 2 | 3 | Flies to the exact spot you choose. |
| 38 | Parachute | $10,000 | 8 | 2 | Used up to land safely when you fall. |
| 39 | Battery | $5,000 | 10 | 2 | Repairs 10 health. |
| 45 | Auto Defense | $1,500 | 1 | 3 | Lets you use shields when everyone plays at the same time. Not needed when playing in turns. |
| 46 | Fuel Tank | $10,000 | 10 | 3 | Lets a tank with wheels drive. |
| 47 | Contact Trigger | $1,000 | 25 | 3 | The next shot explodes on first contact instead of rolling or tunnelling. |

## What comes from the original game

- **From the original program:** the prices, bundles, arms levels, shield health and the
  damage formula. The blast radii are recorded in the code as original values too, except
  the one for Plasma Blast.
- **Our own choice:** the damage of a blast that only touches a tank, the radius of
  Plasma Blast, how napalm flows, and how Diggers and Sandhogs tunnel. That includes the range and damage of a Sandhog. The original manual
  gives no numbers for those. It only says that each warhead has "a small but powerful
  charge, which can destroy an enemy tank from beneath".
