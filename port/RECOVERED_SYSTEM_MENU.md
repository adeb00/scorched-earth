# RECOVERED_SYSTEM_MENU.md - The in-game System Menu (F1 / Alt-S)

Scorched Earth v1.5 (DOS, Wendell Hicken, 1995). Static RE only; SCORCH.EXE was
never executed. This documents the in-round System Menu: every item's behaviour
(from primary sources), what the port had wrong, and exactly what was wired to
fix it.

## Sources (primary, with locators)

- **Behaviour (authoritative):** `scorch-re/catalogs/SCORCH_clean.doc:L1449-1545`
  ("System Menu" + "Reassigning Players" + "Reassigning Teams" sections). This is
  the manual's per-item description, read directly.
- **Labels + confirm strings (authoritative):** binary string table
  `scorch-re/catalogs/strings_clean.txt:L1323-1336` (verbatim from
  `SCORCH_FP.EXE`, DATA off = 0x55d80 + seg_off).
- **Menu tree + order:** `scorch-re/catalogs/04_menus_ui.md:324-336`.
- **Builder/handler functions:** `scorch-re/catalogs/17_input_ui.md:323,333,336`.
  The System Menu is built by the SubMenu driver family `FUN_3fbd_027b` +
  `FUN_2917_*`/`FUN_2975_*`/etc. (`17_input_ui.md:336`). The item labels are
  referenced through far-pointer {off,seg} tables, not inline `push offset`
  literals, so the decompiles do not contain the label strings textually
  (documented limitation in `STRING_AUDIT_SYSTEM.md:§10`). Behaviour is therefore
  taken from the manual (primary) cross-checked against the binary label/confirm
  strings (primary), which agree.

## The complete item list (order, label, confirm, behaviour)

Order and labels match the binary table and `04_menus_ui.md:327-335` exactly. The
port's `SystemMenuScreen.ITEMS` (`scorch/ingame.py:896-905`) already had the
correct labels, order, and confirm strings; verified byte-for-byte against
`strings_clean.txt` below. The bug was purely unhandled actions in
`main.py._act`, not the menu definition.

| # | Label (strings_clean.txt) | Action string | Confirm (binary) | Behaviour (SCORCH.DOC primary) |
|---|---|---|---|---|
| 1 | `~Clear Screen` (L1323) | `clear_screen` | none | L1455-1460: erases whatever traces are currently on the screen. Only significant with traces enabled or Smoke Tracers. |
| 2 | `~Mass Kill` (L1324) | `mass_kill` | `Mass kill everyone?` (L1336) | L1461-1469: kills EVERYONE on screen; gives them all an EQUAL portion of the points remaining to be won in the round; gives NO single tank credit for surviving. Ends the round. |
| 3 | `~Quit Game` (L1325) | `quit_game` | `Do you want to quit?` (L1334) | L1504-1509: quit the game in progress. (DOS: back to DOS. Port: back to main menu - no DOS to return to.) |
| 4 | `Reassign ~Players` (L1327) | `reassign_players` | none | L1519-1530: list of players + who controls them; change who controls each tank and its name, IN PLACE (existing tanks, mid-match). |
| 5 | `Reassign ~Teams` (L1328) | `reassign_teams` | none | L1532-1538: Configure Teams dialog; change which team each tank is on. |
| 6 | `Save ~Game` (L1329) | `save_game` | none | L1490-1493: save the game in progress to a file. (Manual: "only from the buying menu.") |
| 7 | `~Restore Game` (L1330) | `restore_game` | none | L1494-1495: continue a previously saved game. |
| 8 | `~New Game` (L1331) | `new_game` | `Do you really want to restart the game?` (L1335) | L1499-1503: stop the game in progress, start over at the main menu. |

Confirm boxes use only `~Yes` (`strings_clean.txt:L1333`); there is no `~No` in
the binary (`STRING_AUDIT_SYSTEM.md` / `ingame.py:_ConfirmScreen`). Esc or
click-outside cancels (SCORCH.DOC:L1513 "press ESCAPE to return... or click
anywhere outside the menu").

Note on the manual vs the binary for the Quit confirm: the manual PROSE
(SCORCH.DOC:L1507) loosely says "Do you really want to quit?", but the actual
compiled-in string is `Do you want to quit?` (`strings_clean.txt:L1334`). The
binary string is authoritative; the port matches the binary.

## What was broken

`GameScreen.handle` correctly returns `"push:system"` on F1/Esc
(`main.py:50-51`), and `_act` pushes `SystemMenuScreen(self.gs)`
(`main.py:236-237`), so the menu opened and the labels were right. But in
`App._act`:

- `clear_screen`, `mass_kill`, `reassign_players` fell through the dispatch chain
  to the no-op comment (old `main.py:294-295`: "fall through... nothing further
  for now"). Clicking them did nothing. This is the user-reported "the system
  menu does not work."
- LATENT stacking bug: `save_game` / `restore_game` pushed their dialog WITHOUT
  popping the System Menu first, so after the dialog closed the user was dumped
  back on the System Menu instead of the round. (`quit_game` / `new_game` /
  `reassign_teams` replaced or popped the stack so they happened to work.)

## What was wired (file + line refs)

Boundaries respected: only `scorch/ingame.py` (SystemMenuScreen + handlers) and
the System-Menu branch of `scorch/main.py:App._act` were edited. No edit to
game.py, economy.py, scoring.py, weapons.py, constants.py, objects.py, damage.py,
screens.py, config.py, ai.py, physics.py, hazard.py.

### scorch/ingame.py

- `clear_screen_effect(state)` (`ingame.py:981-1003`): drops the port's lingering
  on-screen HUD overlays (`state.info_box`, `state.speech`). Returns `True` when
  something was cleared. See "Clear Screen: port divergence" below for why this is
  the faithful analog.
- `do_mass_kill(state)` (`ingame.py:1005-1023`): calls `state.mass_kill()` (the
  method the orchestrator must add, below) and returns `"mass_kill"`. If the
  method is absent it raises `AttributeError` LOUDLY (DTM §6.8) rather than
  silently no-op'ing.
- `_CONTROLLER_OPTIONS` (`ingame.py:1040`) + `ReassignPlayersScreen`
  (`ingame.py:1043-1098`): a modal that lists every live tank with an editable
  name `TextField` and a controller `Selector` (Human + the 8 AI classes; the
  selector index == `Tank.ai_class`), applied IN PLACE to `state.tanks` (no
  rebuild, so scores/positions/round survive). Built here because `screens.py` is
  owned by the orchestrator; reuses the shared `widgets` (Panel/TextField/
  Selector/Button), matching the Tank Control Panel idiom already in this file.
  Returns `"back"` on `~Done`/Esc (changes are already live).

### scorch/main.py (App._act System-Menu branch)

Each handler pops the System Menu overlay first (`isinstance(self.top,
ingame.SystemMenuScreen)` guard) so the round resumes underneath, then runs the
item:

- `clear_screen` (`main.py:304-307`): pop menu, `ingame.clear_screen_effect`.
- `mass_kill` (`main.py:308-316`): pop menu, `ingame.do_mass_kill` (which calls
  `state.mass_kill()`), then push `RankingsScreen(self, "ROUND OVER")` because
  mass_kill ends the round (mirrors the normal FIRING/SETTLE -> `_end_round` ->
  round-end rankings flow in `main.py:270-274`).
- `reassign_players` (`main.py:317-320`): pop menu, push
  `ingame.ReassignPlayersScreen`.
- `save_game` (`main.py:244-247`) / `restore_game` (`main.py:248-251`): now pop
  the menu before pushing the dialog (fixes the latent stacking bug).
- `reassign_teams` (`main.py:296-298`): now pops the menu before pushing
  `ConfigureTeamsScreen` (was already wired but left the menu on the stack).

## REQUIRED orchestrator change: GameState.mass_kill()

`scorch/game.py` must add this method (it is the ONLY new game.py method this
feature needs; ingame.py calls `state.mass_kill()` assuming it exists):

```python
def mass_kill(self):
    """System Menu -> Mass Kill (SCORCH.DOC:L1461-1469).  Kill every tank, split
    the round's survival pool EQUALLY across ALL tanks, credit NO win/survival to
    anyone, then end the round.  This is NOT scoring.survival_award (that credits
    survivors); Mass Kill explicitly gives no survival credit."""
    n = len(self.tanks)
    if n == 0:
        return
    # same pool scoring.survival_award computes, but split over ALL tanks and with
    # NO win_counter increment (no survival credit) and NO team weighting:
    if self.cfg.scoring == C.SCORING_BASIC:
        pool = n * C.SCORE_SURVIVAL_BASIC_PER
    else:
        pool = C.SCORE_SURVIVAL_STD
    share = pool // n
    for t in self.tanks:
        t.alive = False
        t.health = 0
        t.score += share                      # equal portion; NO win_counter++
    self.round_index += 1
    self.ranking = scoring.rank(self)
    self.phase = ROUND_END
```

This mirrors the structure of `GameState._end_round` (`game.py:1011-1015`) but
swaps `scoring.survival_award(self)` (survivor credit) for the even no-credit
split, and forces every tank dead first. After it returns with
`phase == ROUND_END`, `App._act` pushes the rankings screen, and the existing
`rankings_done` -> `proceed_after_round` path (`main.py:275-281`) carries on to
the shop / next round / game-over exactly as a normal round end does.

Pool figures (FACT, `constants.py:124-129`): BASIC pool = `players *
SCORE_SURVIVAL_BASIC_PER (1000)`; STANDARD/GREEDY pool = `SCORE_SURVIVAL_STD
(5000)`. With 3 tanks STANDARD: share = 5000 // 3 = 1666 each (verified in the
harness, deltas `[1666, 1666, 1666]`).

## Clear Screen: port divergence (faithful intent, different mechanism)

The DOS build draws trace pixels (TRACE option / Smoke Tracers) directly into the
persistent VGA framebuffer, so a wipe is needed to remove them. The port's
renderer re-composites terrain + sky from `state.terrain.grid` EVERY frame
(`render.py:286-291`) and projectile trails live on the live projectile
(`render.py:324`, `p.trail`), so there is no burned-in trace layer to erase: the
battlefield is already redrawn clean each frame. The genuine port-side on-screen
residue that LINGERS between frames is the transient HUD overlay state on the
GameState (`info_box`, `speech`), so Clear Screen drops those. `clear_screen_effect`
returns `True` when it cleared something so the action is observable, not a silent
no-op. If the orchestrator later adds a persistent trace/trail surface to the
renderer, `clear_screen_effect` is the single place to also clear it.

## Verification (headless, SDL_VIDEODRIVER=dummy)

`/tmp/verify_system_menu.py` constructs a real `GameState` + `SystemMenuScreen`,
synthesizes a click on each menu button, and confirms the returned action string
and the effect. All 26 checks PASS:

- item list + order == the binary table.
- Clear Screen returns `clear_screen` and drops info_box/speech.
- Mass Kill defers to its confirm box, the `~Yes` yields `mass_kill`,
  `do_mass_kill` raises loudly when `state.mass_kill()` is absent, and against a
  faithful stub of the documented contract: kills all tanks, ends the round,
  splits the pool EQUALLY (`[1666,1666,1666]`), credits no win/survival.
- Reassign Players returns `reassign_players`; the screen edits `ai_class` and
  `name` in place, preserves tank identity (no rebuild), and `~Done` returns
  `back`.
- The already-wired items (Quit/New Game via confirm; Reassign Teams/Save/Restore
  direct) yield their correct action strings.

A second harness drives `App._act` directly and confirms each branch pops the
System Menu overlay and lands on the right screen (GameScreen after clear_screen;
ReassignPlayersScreen; RankingsScreen after mass_kill; SaveScreen after
save_game), including the save_game stacking-bug fix.
```
$ PYTHONPATH=. SDL_VIDEODRIVER=dummy python /tmp/verify_system_menu.py
... ==== ALL PASS
```
