# Plan: Scorched Earth in the browser, for phones and friends

Goal: play this game with friends over the internet, on phones in landscape.
Private, invite-only and non-commercial.

## Decisions

- **Engine:** keep the Python game engine and run it on the server.
- **Screen:** replace the pygame UI with a web page built for phones.
- **Login:** nickname plus room code. No passwords or accounts.
- **Hosting:** Vercel free (Hobby) plan, with a small Redis store for rooms.
- **Mode:** turn-based (Sequential) first. Real-time mode comes later, if at all.
- **World size:** 960x440 for everyone, scaled to fit each phone.

## How a turn works

Vercel free closes connections after 5 minutes and does not keep rooms in
memory. The server therefore handles one turn per request:

1. A player presses Fire. The phone sends angle, power and weapon.
2. The server loads the room and checks that it is that player's turn.
3. It computes the whole shot at once and records it as a replay.
4. It saves the room and its new version number.
5. Every phone fetches the replay and plays it at normal speed.

A phone that drops out fetches the latest saved room and carries on.

Measured on a Mac in three 6-tank AI games at 960x440: a turn takes about 25 ms
to compute, 70 ms at worst. A saved game is about 560 KB as JSON, nearly all of
it terrain, which compresses to about 5 KB. Not yet tested on Vercel.

## Step 0: Prepare the engine

- [ ] Remove the pygame imports the engine reaches indirectly.
- [ ] Make a saved game complete: add the random-number state and weapon settings.
- [ ] Reset shared globals for each request, so rooms cannot affect each other.
- [ ] Compute a turn in one call and return a replay, including sound events.
- [ ] Compress terrain in saved rooms.
- [ ] Tests: a seeded full game; save and reload every turn gives the same result.
- [ ] Deploy one test turn to Vercel to confirm speed and limits.

## Step 1: Phone UI, landscape

- [ ] Battlefield canvas: terrain, tanks, shots, explosions and wind.
- [ ] Touch controls: drag to aim, +/- buttons, weapon picker, Fire button.
- [ ] Touch-sized shop, inventory, shields, rankings and game setup.
- [ ] Notch-safe layout, rotate prompt, sound after first tap, home-screen install.

Done when a full game against the AI can be finished on a phone.

## Step 2: Join and play together

- [ ] Create a room; share a link or code; join with a nickname.
- [ ] Lobby: player list, tank choice, AI opponents, host settings.
- [ ] The server accepts actions only from the player whose turn it is.
- [ ] A private token on each phone lets a player reclaim their tank.
- [ ] Turn timer, so one absent player cannot block the game.
- [ ] Everyone shops at the same time.
- [ ] Limit code guessing; delete rooms after they have been idle.

Done when 3-4 friends on separate networks finish a match, including one
disconnect and rejoin.

## Credit

Scorched Earth is copyright Wendell Hicken. This repo is based on the Python port
by [DigitalCyberSoft](https://github.com/DigitalCyberSoft/scorchedearth-python).
See the README for the full credits and terms.
