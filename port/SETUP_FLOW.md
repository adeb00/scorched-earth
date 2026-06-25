# Scorched Earth v1.5 - PLAYER / TANK / TEAM SETUP FLOW (faithful)

How the original sequences player setup, tank-icon selection, team assignment,
and the pre-round shop, and how `main.py` MUST wire `screens.py` to match.

**SCORCH.EXE was NOT executed.** Everything here is from the reverse-engineering
decompiles + the manual `1.5/SCORCH.DOC`. Cites are `FUN_<seg>_<off>.c:Lnn`,
`SCORCH.DOC:Lnnn`, or `port/SCREENS.md s<n>`.

---

## 1. The exact ordered flow (ground truth)

Driver chain, in call order:

```
START (Main Menu ~Start)
  -> FUN_33a1_001d           new-game driver (the do/while at :135-184)
       loop body, MODE != Simultaneous-resume path (the `else` at :161):
         FUN_44ed_1870()     Tank Initialization Panel        (:163)   <-- per player? see note
         FUN_3014_00d2()     player + team setup driver       (:175)
       LAB_33a1_04db (:146-160):
         FUN_323a_02bd()     terrain / placement
         if (cash gate)  FUN_1dbc_0306()  pre-round shop       (:154)
         FUN_33a1_05ee()     play the round                    (:157)
```

### 1.1 Per-player loop lives in FUN_3014_00d2, not FUN_33a1_001d

`FUN_33a1_001d` calls `FUN_44ed_1870()` (the Tank Init *panel builder*) once at
`:163`, then `FUN_3014_00d2()` at `:175`. The **per-player iteration** is inside
`FUN_3014_00d2`:

- `FUN_3014_00d2.c:25-30` loops `iVar5 < DAT_5f38_50d4` (player count) calling
  `FUN_3a16_0320(player_i)` to initialise each tank.
- `FUN_3014_00d2.c:59-95` is a second loop (over the `FUN_3a16_1606` player
  iterator) that, per player, sets `DAT_5f38_5182` (current player) and calls
  `FUN_3014_0cee()` at `:86` - the per-player loadout/inventory + tank-icon
  panel (Inventory builder `FUN_3014_14cb`, SCREENS.md s6).

So the original's structure is: **build the Tank Init panel, then iterate
players through init + the loadout/icon panel, then (if teams) Configure Teams.**

For the port (which has no shared 4f19 retained-mode dialog), the faithful and
simplest equivalent is a **per-player `TankInitScreen` loop**: one panel per
player carrying type + name + computer-type + **tank-icon** + (sim keys), then
the team step, then the shop. The port already loops `TankInitScreen` per player
in `main.App._tank_done` (`main.py:147-154`); keep that. The only correction is
the **team rule** and the **result-tuple shape** (below).

### 1.2 Team assignment - THE CORRECTED RULE

`FUN_3014_00d2.c:70-73`:

```c
if (DAT_5f38_50ea != 0) {            /* TEAM_MODE != NONE */
    ...
    FUN_4a4c_0152();                 /* pre-fill default team per player */
    FUN_4a4c_0646();                 /* Configure Teams dialog (user assigns) */
    ...
}
```

`FUN_4a4c_0152.c:11-14` (the pre-fill, runs immediately before the dialog):

```c
for (iVar1 = 0; iVar1 < DAT_5f38_50d4; iVar1 = iVar1 + 1) {
    ((undefined2 *)&DAT_5f38_d598)[iVar1 * 0x65] = iVar1;   /* team_id = player_index */
    ...
}
```

**The default team assignment is `team_id = player_index`** (0-indexed: each
player starts on their OWN team), and then the **Configure Teams dialog is
shown so the user chooses** the real assignment. Teams are NOT auto-alternated.

> `main.py` / `ui.py` currently use `team = (i % 2) + 1`. THAT IS WRONG on two
> counts: (a) the default is per-player-index (`i`), not alternating 0/1; (b) it
> is 0-based, not 1-based; (c) the original then *prompts* via Configure Teams
> rather than committing a silent alternation.
>
> CORRECT default rule: `team_id = i` when `TEAM_MODE != NONE`, else `0`. Then
> show `ConfigureTeamsScreen` once, before the shop, so the user can reassign.

Validation: team-id must be in `0..9` (`FUN_4a4c_018c.c:12-13`); `FUN_4a4c_018c`
also recomputes the live team count `DAT_5f38_50e8` from the assignments. The
`ConfigureTeamsScreen` spinner clamps `0..9` to match.

### 1.3 Pre-round shop gate

`FUN_33a1_001d.c:151-155`: the pre-round shop (`FUN_1dbc_0306`) runs only when
the cash gate passes (`-1 < DAT_5f38_516c && (0 < DAT_5f38_516c || 3000 <
DAT_5f38_516a)`), i.e. when starting cash is set. Manual `SCORCH.DOC:L243`: "If
you are starting with initial cash, then each player will have a chance to buy
things." So: **shop appears iff `INITIAL_CASH > 0`**, AFTER setup + team
assignment, BEFORE the first round. The port already gates this via
`GameState.new_game` -> `phase == SHOP` (`main.py:167`).

---

## 2. The faithful per-player Tank Initialization Panel

`FUN_44ed_1870` (SCREENS.md s3). Modal/no-cancel (`dialog[5]=1`, `dialog[6]=1`;
`FUN_44ed_1870.c:138-139`): Esc and click-outside do NOT dismiss; exit only via
`~Done`. Manual procedure: `SCORCH.DOC:L221-347`.

Widgets, in order (manual L233-347):

1. **Person/Computer toggle** - TAB switches (manual L233-236). Stored as the
   tank's AI class (`+0x22`; 0 = human, `FUN_3a16_0320.c:25`).
2. **Name** - text field; human players must enter a name (manual L247-251);
   press `N` to focus the field if no caret. Charset letters+digits+space,
   max ~8 (the `8 0123456789` validator, SCREENS.md s3 CORRECTION).
3. **Computer Type** - the 8-cell radio group, meaningful only when Computer
   (manual L271-318): Moron, Shooter, Poolshark, Tosser, Chooser, Spoiler,
   Cyborg, Unknown. Class id = radio index + 1 (`FUN_3014_10bd.c:67`).
4. **TANK ICON selection** - the icon strip (tag 4 / `FUN_44ed_1789`). Manual
   `SCORCH.DOC:L332-347`:
   - "you will need to select an icon ... that will represent the tank."
   - Icons without wheels/treads are a **fixed emplacement**: cannot buy/use
     fuel, immobile for the round (manual L336-340).
   - One icon (the largest on the right, the **Triple-turreted tank**) is
     **Computer-only** and **registered-only**; it grays while choosing human
     players (manual L341-347). In this shareware-faithful port it is
     selectable only when the player type is Computer.
5. **Simultaneous 6-key bind block** (humans only, when
   `PLAY_MODE==SIMULTANEOUS`; SCREENS.md s3.1, manual L262-268): six keys for
   CW turret, CCW turret, power up, power down, fire, change weapon. Each MUST
   be unique (a duplicate beeps and is rejected, manual L264-266).
6. **~Done** - default button; confirm this player (ENTER equivalent, manual
   L242).

---

## 3. Result-tuple change (what main.py reads)

`TankInitScreen` on `~Done` returns action `'tank_done'` and sets `.result`.

**OLD:** `(name, ai_class, team)`
**NEW:** `(name, ai_class, team, tank_icon)`

- `name`        : str (human's typed name; AI gets a placeholder).
- `ai_class`    : `C.AI_HUMAN` (0) for Person, else AI class id (radio idx + 1).
- `team`        : `player_index` when `TEAM_MODE != NONE`, else `0` (the
                  `FUN_4a4c_0152` default; user can reassign via Configure Teams).
- `tank_icon`   : chosen icon index (`0..screens.NUM_TANK_ICONS-1`).

`Tank` now carries `tank_icon` and `mobile` (`objects.py`); `mobile` is derived
from the icon via `screens.tank_icon_mobile(icon)`. `GameState.add_player` now
accepts `tank_icon` and sets `Tank.mobile` (`game.py`).

---

## 4. How main.py MUST wire it

Current `main.py` is close. Required edits:

### 4.1 Unpack the 4-tuple and pass the icon (main.py `_build_game`)

```python
# main.App._build_game (replace the add_player loop)
for (name, ai_class, team, tank_icon) in self._setup:
    self.gs.add_player(name, ai_class, team, tank_icon)
```

`add_player` sets `Tank.mobile` from the icon automatically.

### 4.2 Insert the team step before the shop (main.App)

Per FUN_3014_00d2: after the per-player panels, if `TEAM_MODE != NONE`, show
Configure Teams once (the default is already each player on team = index), THEN
the shop. Wire it in `_build_game`, after `add_player` + `new_game`, before the
`phase == SHOP` shop entry:

```python
from .screens import ConfigureTeamsScreen   # already importable
...
def _build_game(self):
    ...
    for (name, ai_class, team, tank_icon) in self._setup:
        self.gs.add_player(name, ai_class, team, tank_icon)
    self.gs.new_game()
    self.stack = [GameScreen(self, self.gs)]
    if self.cfg.team_mode != C.TEAM_NONE:        # FUN_3014_00d2.c:70
        self.push(ConfigureTeamsScreen(self.gs, self.w, self.h))
        # the shop is entered when Configure Teams pops (see 4.3)
    elif self.gs.phase == SHOP:
        self._enter_shop()
```

### 4.3 Enter the shop when Configure Teams pops

In `_act`, the `'pop'` branch already special-cases `ShopScreen`. Add a
symmetric case so popping `ConfigureTeamsScreen` enters the pre-round shop:

```python
elif action == "pop":
    was_shop = isinstance(self.top, ShopScreen)
    was_teams = isinstance(self.top, ConfigureTeamsScreen)
    self.pop()
    if was_shop:
        self._advance_shop()
    elif was_teams and self.gs and self.gs.phase == SHOP:
        self._enter_shop()
```

(If `INITIAL_CASH == 0`, `phase` is not `SHOP`, so popping Configure Teams
just drops to the live `GameScreen` - correct.)

### 4.4 System Menu -> Reassign Teams

`Reassign ~Teams` (System Menu, SCREENS.md s9 item 5) opens the SAME
`ConfigureTeamsScreen` mid-game. Wire it like the other `push:` overlays:

```python
elif name == "teams" and self.gs:
    self.push(ConfigureTeamsScreen(self.gs, self.w, self.h))
```

and have `SystemMenuScreen` return `'push:teams'` for that item. Popping it
mid-game needs no shop entry (the `was_teams` branch is guarded by
`phase == SHOP`, which is false mid-round).

### 4.5 ui.py is dead for setup

`ui.MainMenu.build_players` (`ui.py:102-108`) still encodes the wrong
`(i % 2) + 1` rule and a 3-tuple. The mouse-driven path uses `screens.py` +
`main.py`, not `ui.MainMenu`, for setup. Either delete `ui.MainMenu` or fix
`build_players` to `team = i if team_mode != NONE else 0` and a 4-tuple if it is
still referenced anywhere. (Grep shows `ui.MainMenu` is not imported by
`main.py`; it is legacy.)

---

## 5. Faithfulness notes / deviations (flagged)

- **Icon art/count** [I]: the engine's icon button-grid art and exact cell count
  live in the data image and are not statically recoverable (`FUN_44ed_1789`
  takes the count as `param_3`). The port renders a faithful *set* of distinct
  icons that covers both mobility classes (with/without wheels) plus the
  CPU-only triple-turret. `screens.TANK_ICONS` is the port's table; adjust the
  count/art freely - only the *semantics* (wheelless = immobile/no-fuel; one
  CPU-only icon) are load-bearing.
- **Triple-turret triple-shot** (manual L347, truncated: "fire three shots at a
  time if it is using Missiles or Baby [Missiles]") is NOT wired here - this
  change covers selection + mobility only. Tracked as a separate gameplay item.
- **`mobile` enforcement**: `Tank.mobile` is set but the fuel-purchase / movement
  systems are not yet gated on it. The shop's Fuel category and any tank-move
  code SHOULD check `tank.mobile` to honor the fixed-emplacement rule
  (manual L336-340). Out of scope for this screens change; flagged for the
  economy/movement owners.
- **Sim 6-key block**: captured into `TankInitScreen.sim_keys` with uniqueness
  enforced, but the in-round Simultaneous input loop is not wired to read them
  here (it reuses the sequential handler per `game.py` header). Flagged.
