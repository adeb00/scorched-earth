# Server load

How much work the game server does, and whether the phones could take over more of it.
Measured in December 2026 at commit `ed9bc5a`. Nothing was changed as a result.

**In short:** the load is very light. A game that plays turns nonstop uses about 2% of one
CPU core. Keep the simulation on the server; if it ever needs more room, make the engine
faster first, starting with falling dirt.

## How it was measured

On a cloud machine (2.3 GHz Xeon, Python 3.13), not on the live server. A script played
about 8,200 turns directly through `server/rooms.py` and `server/store.py`, without
network connections. People fired Baby Missiles with random aim. The games had 1 person
with 1 computer, 3 people with 2 computers, and 1 person with 8 or 9 computers.

Not tested: many people connected at once, the cost of the connections themselves, and
people firing heavier weapons.

## Results

| | Measured |
|---|---|
| CPU when idle, no phones connected | None measurable over 60 seconds |
| Memory when idle | About 64 MB (the service is capped at 600 MB) |
| CPU per turn | 45-54 ms on average, 95% under 73-86 ms, slowest 1.3 s |
| Loading a game | About 1 ms |
| Saving a game | About 3 ms |
| Size of a saved game | About 14 KB, plus up to 30 replays |
| Replay sent to each phone per turn | 12-22 KB on average, about 6 KB if compressed |
| Time a phone takes to show a turn | About 3 s on average |

The load is low because the server only works when somebody acts. It calculates a whole
turn at once and sends it as a replay, which the phones draw.

## Capacity

These are estimates from the numbers above, not load tests.

- One turn costs about 55 ms and takes about 3 s to watch, so a nonstop game uses about 2%
  of a core. The 1-core VM from [HOSTING.md](HOSTING.md) should handle dozens of busy games.
- 300 saved games with all their replays would take 100-200 MB of disk.

What would slow down first:

- **One turn at a time.** All games share one engine lock (`Game.engine` in
  `server/app.py`), so more cores barely help, and a slow turn holds up every other game.
- **Bursts.** Turns of computer players are calculated back to back, without waiting for
  the animation.
- **Built-in limits.** 300 saved games, 300 connections and 30 new games an hour.

## Where the time goes

From about 470 turns with 1 person and 2 computers, roughly 43 ms per turn:

| Work | Time per turn |
|---|---|
| Simulation: shots, falling dirt, damage, computer players | 35 ms (about 80%) |
| Finding which land changed in each frame | 4 ms |
| Building the rest of the replay | 2-3 ms |
| Converting the replay to JSON | 0.2 ms |

In a separate profile, `_settle_column` in `scorch/terrain.py` (falling dirt) was the most
expensive single function, with about 22% of the time. `_step_flight` and
`_check_collision` in `scorch/game.py` (shots in flight) came next.

## Moving work to the phones

The phones already do all drawing, sound and animation. Only the simulation is worth moving:

| Option | Gain | Problem |
|---|---|---|
| The phone of the player who shoots calculates the turn | Removes most server work | A modified phone can fake hits, cash and highscores. Another device must take over if it drops out. |
| Every phone calculates the same turn from the shot and the random seed | Less server work and less traffic | All phones must get exactly the same result. Preventing cheating means checking turns on the server, which takes back much of the gain. |

Both need the engine in the browser. Rewriting it in JavaScript means keeping two versions
in step. Running the Python engine with Pyodide avoids that, but adds a download of
several MB, a slower start and more battery use.

**Recommendation:** do not do this at the current scale. Simulating on the server prevents
cheating and makes reconnecting simple.

## Making the server faster instead

In this order, if it is ever needed:

1. **Falling dirt.** `_settle_column` handles one column at a time. Handling columns
   together may be much faster, and players would not notice the change.
2. **Shots in flight.** `_step_flight` and its collision checks repeat small lookups
   hundreds of thousands of times.
3. **More cores.** Run games in separate processes, so a slow turn does not hold up the
   others. This needs a VM with more than one core.

## Checking the live server

On the VM:

```
systemctl status scorched-earth --no-pager                    # memory and total CPU time
top -p $(systemctl show -p MainPID --value scorched-earth)    # live CPU
```

The `/admin` page shows the games and the number of connections, if a password is set.
