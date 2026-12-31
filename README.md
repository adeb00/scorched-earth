# Scorched Earth - Python Port

A faithful Python and pygame reimplementation of **Scorched Earth v1.5** (1995, DOS),
the turn-based artillery game written by **Wendell Hicken**. It runs the original's
tank combat on modern hardware, reconstructed from a static reverse-engineering of
the original DOS binary.

## Credit: the original game and its author

Scorched Earth, subtitled "The Mother of All Games," was created by **Wendell Hicken**
and distributed as shareware for DOS. The original game is Copyright (c) 1991-1995
Wendell Hicken. All rights to Scorched Earth, including its name, artwork, sound, and
original source code, belong to him. His site is `whicken.com`.

This project is an independent, non-commercial tribute. It is **not affiliated with,
endorsed by, or supported by Wendell Hicken**. Apart from the lines that the tanks say
(`scorch/talk1.cfg` and `scorch/talk2.cfg`, copied from v1.5), it contains none of the
original game's code, sprites, sound files, or data; it reimplements the game's behavior from
analysis of how the original works. The game design is entirely his. This port only
re-expresses it in Python so the game can run natively today.

If you want the genuine article, seek out Wendell Hicken's original.

## Credit: the Python port

The Python port was created by **DigitalCyberSoft**:
[DigitalCyberSoft/scorchedearth-python](https://github.com/DigitalCyberSoft/scorchedearth-python).
They did the reverse-engineering, and wrote the game engine, the pygame version and the
research notes in `port/`. This repository is based on their work, and nearly all of the
engine in `scorch/` is still their code.

Added here: the phone browser version with multiplayer (`web/` and `server/`), the turn and
replay layer it runs on (`scorch/turns.py`), and various fixes and changes to the engine.

The browser version uses the font VT323 by Peter Hull, under the
[SIL Open Font License](web/vt323-LICENSE.txt), with its ligatures and other optional glyph
substitutions removed.

## What this port is

A function-for-function reconstruction. The program flow, physics force model, damage
rules, terrain model, weapon table, economy, scoring, and AI follow the recovered
originals. Modules carry the `FUN_<seg>_<off>` and `DAT_<seg>_<off>` provenance of the
routines they reverse in their comments, and an equivalence test suite
(`tests/test_re_equivalence.py`) cross-checks the port against the recovered reference
for the core systems.

The original binary is **never executed**. The port was built entirely from static
analysis (decompiles and byte reads). Nothing in this repository runs the DOS program.

## Screenshots

For the phone version, see [Playing in a phone browser](#playing-in-a-phone-browser).
Screenshots of the desktop version are in
[DigitalCyberSoft's repository](https://github.com/DigitalCyberSoft/scorchedearth-python#screenshots).

## Requirements

- Python 3
- `pygame >= 2.6`
- `numpy >= 1.26`

```bash
pip install -r requirements.txt
```

### macOS

On CPython 3.9 through 3.13, `pip` installs a prebuilt pygame wheel and no extra
steps are needed. On newer interpreters (3.14+) PyPI has no pygame wheel yet, so
`pip` builds pygame from source, which needs the SDL2 headers first (roughly
450 to 600 MB, per the [official build guide](https://www.pygame.org/wiki/MacCompile)):

```bash
brew install sdl2 sdl2_image sdl2_mixer sdl2_ttf pkg-config
```

Thanks to @js-compilatrum for reporting this
([#1](https://github.com/DigitalCyberSoft/scorchedearth-python/issues/1)).

## Running

```bash
python play.py                # windowed
python play.py --fullscreen   # full screen
```

`play.py` re-execs into the project virtual environment (`../.venv`) automatically if
pygame and numpy are not present on the current interpreter. The `./scorch.sh` launcher
does the same.

## Playing in a phone browser

Play with friends and the computer in a browser, on a phone held sideways. One person
makes a game, chooses the opponents (human or computer), and shares its link or code; the others
join from their own phones. The game can start once everyone has joined.

On Android the game goes full screen when you start or join one. On an iPhone, add it to the
Home Screen for that. Links still open in the iPhone's browser, so to join from the Home Screen,
tap Join game and type the code or paste the link.

To play against somebody without sending a link, tap **Players** on the start screen, choose them
from the people you have played with or search their name, and tap Start game. You can find
everybody who has started or joined a game on the server, also if you have not played together. To
invite more people you have played with, tap Invite next to a human opponent before the game
starts. They see it on the start screen the next time they open the game.

**Players** also shows your score against each person: how many games you won and lost, and the
latest ones. Every finished game with the two of you and no other people counts, with or without
computer players. The higher final score wins, and whoever quits for good loses.

There are no accounts. Each phone keeps a secret that tells the server who it is, so another
browser, or the Home Screen version on an iPhone, counts as a different player.

Computer players need a few shots to find the range, and start again every round. The better
ones find it more exactly.

Computer players say something before every shot and when they are destroyed, with the
lines of the original game. To change them, edit `scorch/talk1.cfg` (attack) and
`scorch/talk2.cfg` (last words), one line each.

Lining up a shot, with the weapon, angle and power at the top:

![Aiming on a phone](screenshots/phone_aiming.png)

A Death's Head blowing a hole in the mountain:

![Death's Head explosions](screenshots/phone_deaths_head.png)

Napalm pouring down inside a cave:

![Napalm in a cave](screenshots/phone_napalm.png)

The weapons shop:

![Weapons shop on a phone](screenshots/phone_shop.png)

To start the server:

```
python3 -m venv .venv
.venv/bin/pip install -r server/requirements.txt
.venv/bin/python -m server --host 0.0.0.0
```

Then open `http://<address of this computer>:8080` on a phone on the same Wi-Fi.
Leave out `--host 0.0.0.0` to allow only this computer. Pygame is not needed.

To follow the game, open the menu (☰) and tap **Show shot log**. A pane beside the battle then
lists every shot after it has landed: who fired what, and what it hit. You see the power of
your own shots only.

The best scores of people who finished a game are at `/highscores`, a top 10 for each number
of rounds. Everybody who can open the game can see them, with the names players chose.

To see all games on the server, and look into bugs with the full shot log of each, start it with
a password and open `/admin`; click a game's code for its log:
`ADMIN_PASSWORD=<password> .venv/bin/python -m server`.

To play over the internet, see [docs/HOSTING.md](docs/HOSTING.md). To update the server, see
[docs/DEPLOYING.md](docs/DEPLOYING.md). The plan and design
are in [docs/PLAN.md](docs/PLAN.md). Every weapon and its numbers are in
[docs/WEAPONS.md](docs/WEAPONS.md).

## Controls

| Input | Action |
|-------|--------|
| Left / Right arrows | aim the turret (0 = east, 90 = up, 180 = west) |
| Up / Down arrows | adjust firing power |
| Tab | cycle to the next weapon |
| Space or Enter | fire |
| Number keys | select a tank by number |
| F11 or Alt+Enter | toggle full screen |
| Esc | back out of a screen / dismiss a panel |
| Mouse | menus, the shop, and the in-game control panel (battery, parachute, shield) |

Menus: Up/Down to select, Left/Right to change a value, Enter to start. The shop
(between rounds, when starting cash is enabled) buys and sells with the mouse or the
keyboard.

## How the code is organized

| Module | Reverses |
|--------|----------|
| `constants.py` | byte-verified constants (physics, damage, scoring, color bands) |
| `config.py` | the `scorch.cfg` keys and the enum orderings |
| `terrain.py` | the pixel framebuffer, terrain generation, and carve / deposit / settle |
| `physics.py` | the projectile integrator (gravity, wind, viscosity, speed clamp) |
| `weapons.py` | the 48-item equipment table (costs, bundles, blast values) |
| `weapon_behaviors.py` | rollers, diggers, sandhogs, MIRV split, laser, funky, dirt, riot |
| `damage.py` | the radial damage law, direct-hit kill, shield gate, fall damage |
| `ai.py` | the seven computer types, the aiming oracle, and the buyers |
| `economy.py` | the shop, the free-market pricing, sell-back, interest, and annuity |
| `scoring.py` | the scoring modes and the end-of-round rankings |
| `game.py` | the round loop, turn loop, fire / impact pipeline, and win test |
| `render.py`, `ui.py`, `screens.py`, `ingame.py` | rendering, HUD, menus, shop, dialogs |
| `sprites.py`, `palette.py`, `sound.py` | the recovered art, color tables, and PC-speaker audio |
| `main.py` | the application state machine and input handling |

## Fidelity

Most systems are reconstructed from byte-level analysis and confirmed against the
original's behavior: the physics force model and integration order, the linear damage
falloff and fall damage, the destructible pixel terrain, the 48-item weapon table, the
free-market economy and scoring, the AI type bindings, the per-tier shield values, the
`.MTN` terrain decoder, and the per-design tank sprites. The equivalence suite reports
12 of 12 core systems matching the recovered reference.

Values that do not appear anywhere in the binary or the original manual are
reconstructed and flagged as such in the code comments. A few effect handlers sit in
the original's floating-point-emulator regions, where the decompile is unreliable;
those are noted at their call sites and reconstructed from the surrounding code.

## License and use

The Python code in this repository is the authors' own work and does not grant any
rights to Scorched Earth itself. Game mechanics and rules, as distinct from a specific
implementation, artwork, and audio, are generally understood not to be protected by
copyright in the US; this port reimplements only the mechanics and ships none of the
original's protected assets. Scorched Earth and all of its assets remain the property
of Wendell Hicken. Please treat this as a personal, non-commercial tribute for play and
study.
