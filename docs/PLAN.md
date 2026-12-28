# Plan: Scorched Earth in the browser, for phones and friends

Goal: play this game with friends over the internet, on phones in landscape.
Private, invite-only and non-commercial.

## Decisions

- **Engine:** keep the Python game engine and run it on the server.
- **Screen:** replace the pygame UI with a web page built for phones.
- **Login:** nickname plus room code. No passwords or accounts. Each player has a permanent
  number, and a phone proves who it belongs to with a secret (`people` and `devices` in
  `server/store.py`). A login could be added later as one more secret for the same number.
- **Hosting:** a small Debian VM on Proxmox at home, with rooms in a SQLite file.
- **Access:** a free tunnel (Tailscale Funnel), so no router ports are opened and no
  domain or DNS changes are needed.
- **Mode:** turn-based (Sequential) first. Real-time mode comes later, if at all.
- **World size:** 960x440 for everyone, scaled to fit each phone.

## How a turn works

The server handles one turn at a time and saves the room after each one. Games
survive a server restart, and reconnecting is simple.

1. A player presses Fire. The phone sends angle, power and weapon.
2. The server loads the room and checks that it is that player's turn.
3. It computes the whole shot at once and records it as a replay.
4. It saves the room and its new version number.
5. Every phone receives the replay and plays it at normal speed.

A phone that drops out fetches the latest saved room and carries on.

Measured on a Mac in two games at 960x440 with 6 tanks (2 human, 4 AI):

| Per turn | Typical | Largest |
|---|---|---|
| Time to compute and record | 40 ms | 73 ms |
| Replay sent to each phone | 3-6 KB | 21 KB |
| Saved room | 10-13 KB | 14 KB |

## Step 0: Prepare the engine

- [x] Run the engine without pygame.
- [x] Give each game its own random numbers, so rooms cannot affect each other.
- [x] Save a game completely, with compressed terrain.
- [x] Compute a turn in one call and return a replay, including sound events.
- [x] Tests: saving and reloading every turn gives exactly the same game.
- [x] Fix the free shot a computer tank could get when a new round starts.

The code is in `scorch/turns.py`. Run its tests with
`python -m unittest tests.test_turns`.

## Step 1: Phone UI, landscape

- [x] Battlefield canvas: terrain, tanks, shots, explosions and wind.
- [x] Touch controls: drag anywhere to move the tip of the aim line (direction is the angle, length the power), a faint line for your previous shot, +/- buttons, weapon picker, Fire button.
- [x] Touch-sized shop, inventory, shields, rankings and game setup.
- [x] Notch-safe layout, rotate prompt, sound after first tap, home-screen install.

- [x] It runs on a real phone.

Done when a full game against the AI can be finished on a phone.

The server is in `server/` and the page in `web/`. The README says how to run them.
Two rules differ from the desktop version:

- Once every person is out, the computers get 12 more turns and then the round ends.
  They can otherwise miss each other for hundreds of turns.
- Shields must be bought before they can be raised, and guidance is used up.

## Step 2: Join and play together

- [x] Create a game; share a link or code; join with a nickname.
- [x] Lobby: player list, tank choice, AI opponents, host settings.
- [x] The server accepts actions only from the player whose turn it is.
- [x] A private key on each phone lets a player come back to their tank, also on
      another device.
- [x] Invite people you have played with from inside the game.
- [x] A time limit of one day, so one absent player cannot block the game.
- [x] Everyone shops at the same time.
- [x] People who were away see the turns they missed (up to 30). If the round has ended
  meanwhile, they see only its last turn and then the results.
- [x] Limit code guessing; delete games after 14 idle days (2 if never started).
- [x] Install script and hosting guide: [HOSTING.md](HOSTING.md).
- [ ] Install it on Proxmox and open the tunnel. The script has not been run on
      Debian yet.

Done when 3-4 friends on separate networks finish a match, including one
disconnect and rejoin.

How the time limit works:

- It counts only while somebody else is waiting, so solo games have no limit.
- A player who runs out of time counts as away. Their turns are skipped at once until
  they open the game again.
- When everybody is away the game pauses.

## Credit

Scorched Earth is copyright Wendell Hicken. This repo is based on the Python port
by [DigitalCyberSoft](https://github.com/DigitalCyberSoft/scorchedearth-python).
See the README for the full credits and terms.
