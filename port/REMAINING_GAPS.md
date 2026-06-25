# REMAINING_GAPS.md - next-wave UI/feature fidelity gaps (ready to apply)

Scorched Earth v1.5 (Wendell Hicken, 1995; Borland C++, 16-bit large model) vs
the Python/pygame port at `scorch-py/`. **Static RE only; SCORCH.EXE was never
run; no DOSBox.** This document specifies five gaps for the next port wave. It
does NOT edit the port.

## Method / provenance

Every load-bearing fact below is promoted to a PRIMARY source (DTM s3.11): a
decompile in `scorch-re/decompiles/` read directly, or a byte read of the
FP-patched image `scorch-re/patched-binary/SCORCH_FP.EXE`. Offset maps used:

- CODE `file_off = 0x6a00 + (ghidra_seg - 0x1000)*0x10 + off`
- DATA `file_off = 0x55d80 + seg_off`
- FP escape (code only): `CD 34..3B -> 9B D8..DF` (does not touch any string here)

NOTE on the Ghidra DATA offset vs the file map. The decompiles name far-pointer
string args by the Ghidra-segment offset (e.g. `FUN_4891_062b(0xe05e,0x5f38)`),
which is NOT the `0x55d80 + seg_off` file offset. The constant delta is
`0xe05e (ghidra) - 0x30bf (file_seg_off) = 0xaf9f`. Both resolve to the same
byte run; verbatim strings below are confirmed by a direct binary read at the
file offset.

FACT = read from a primary source with a locator. INTERP = labelled inference.

### Strings re-confirmed by direct binary read (this pass)

| String | file_off | read result |
|---|---|---|
| `Choose Target` | 0x58a4e | `b'Choose Target'` FACT |
| `Batteries to discharge:` | 0x58c86 | `b'Batteries to discharge:'` FACT |
| `%s activating %s\n` | 0x5bf7e | `b'%s activating %s\n'` FACT |
| `File "%s" exists.  Delete it?` | 0x58e3f | FACT (ds_seg_off 0x30bf; ghidra 0xe05e) |
| `Error trying to rename file "%s" to "%s"!` | 0x58e5d | FACT (ds_seg_off 0x30dd) |
| `Error trying to create file "%s"!` | 0x58e87 | FACT (ds_seg_off 0x3107) |
| `File "%s" doesn't exist!` | 0x58eb3 | FACT (ds_seg_off 0x3133) |
| `Calibrate Joystick` | 0x58b0b | FACT (ds_seg_off 0x2d8b) |
| `Center joystick and press` | 0x58dad | FACT (ds_seg_off 0x302d) |
| `the fire button.` | 0x58dc7 | FACT (ds_seg_off 0x3047) |
| `(Press any key to cancel.)` | 0x58dd8 | FACT (ds_seg_off 0x3058) |

### Already-closed since the three STRING_AUDIT_* files were written (do NOT re-fix)

Verified against current port source this pass; the audits predate these fixes:

- `%s activating %s` defense narration: CLOSED. `game._announce_defense`
  (`game.py:294-307`) emits `"{} activating {}".format(tank.name, name)` via the
  speech channel; battery discharge calls it (`game.py:527-528`).
- Weapon readout `%d: %s`: CLOSED. `render.py:446` `label = f"{count_s}: {name}"`.
- Rankings titles `Player Rankings`/`Team Rankings`/`Final Scoring`/`No Winner`:
  CLOSED. `main.py:112` and `main.py:168-174` (`_rankings_title`).
- Registration/About screen: CLOSED. `RegistrationScreen` reachable from the main
  menu `~About` button (`main.py:242-251`, `screens.py:348`).
- System-Menu stubs `~Clear Screen`/`~Mass Kill`/`Reassign ~Players`: CLOSED
  (`main.py:335-351`).

---

## Scheduling / collision map

Which port file each gap touches, so they can be parallelized without write
collisions. Files that appear in two gaps are the contention points.

| Gap | config.py | screens.py | ingame.py | game.py | render.py | main.py |
|---|---|---|---|---|---|---|
| 1 Hardware submenu + Calibrate | (no new keys) | YES (SUBMENUS + new CalibrateScreen) | - | - | - | YES (`calibrate` branch) |
| 2 Choose Target prompt | - | - | - | - | YES (`_draw_hud`) | - |
| 3 Batteries to discharge | - | YES (numeric modal) | YES (`ControlPanelScreen`) | YES (plasma auto-pick) | - | YES (battery-count branch) |
| 4 Save overwrite-confirm | - | YES (`SaveScreen._commit`) | - | - | - | - |
| 5 Icon Bar toggle | YES (`ICON_BAR` key) | YES (SUBMENUS row) | - | - | YES (`_draw_hud` gate) | - |

Contention points:
- `screens.py` is touched by gaps 1, 3, 4, 5. The edits are in DISJOINT regions:
  gap 1 = `SUBMENUS["hardware"]` (L144-155) + a new screen class; gap 3 = a new
  numeric modal class + (optionally) `ControlPanelScreen._discharge_battery`
  (L743); gap 4 = `SaveScreen._commit` (L1528-1544); gap 5 =
  `SUBMENUS["play_options"]` (L184-199). One agent per region, or serialize the
  two SUBMENUS edits (gaps 1 and 5 both append to a SUBMENUS table; trivially
  mergeable but same dict).
- `render.py._draw_hud` is touched by gaps 2 and 5. BOTH edit the same method
  (L392-429). Schedule these two TOGETHER (one agent) or serialize: gap 5 wraps
  the bar-draw block (L400-404) in an `is_on("ICON_BAR")` gate; gap 2 adds a
  prompt-text draw near L426. They do not overlap line-for-line but share the
  function body.
- `main.py._act` is touched by gaps 1 and 3 (both add a new `elif action ==`
  branch at L235-351). Append-only, mergeable; same function.

Independent (no shared file): gap 4 (save) is isolated to `screens.py:1528-1544`
and can run fully parallel to everything except other `screens.py` regions.

---

## GAP 1 - HARDWARE submenu: 4 missing fields + Calibrate dialog

### Original behavior

The Hardware options panel is built by `FUN_4891_01e8` (read directly,
`FUN_4891_01e8.c`). It is the numeric/Pointer sub-panel reached from the
Hardware SubMenu list. Panel title id `0x145` (data-image "Hardware" ptr,
`FUN_4891_01e8.c:27`). Layout (`FUN_4891_01e8.c:28-57`): a LEFT column of four
`FUN_4f19_2a9b` numeric spin-fields at x=10 (rows 1-4), then one
`FUN_4f19_2f39` selector at row 5 (the Pointer), then a RIGHT column of four
more `FUN_4f19_2a9b` spin-fields at x=`iVar6` (max-battery-width + 10). That is
nine spinners + one selector, confirmed by catalog `17_input_ui.md:326`
("nine `2a9b` numeric spin-fields + one `2f39` selector").

Verbatim layout and cfg backing (catalog `04_menus_ui.md:184-196`, manual p.41):

```
~Firing Delay:   <n>                      [cfg FIRE_DELAY]
~Hardware Delay:  <n>                      (no cfg key)
~Pointer:        Mouse / Joystick / None   [cfg POINTER]
~Mouse Rate:     <n>                        [cfg MOUSE_RATE]
~Joystick Rate:  <n>                        (no cfg key)
Joystick ~Threshold:  <n>                   (no cfg key)
Falling ~Delay:  <n>                        [cfg FALLING_DELAY]
~Calibrate Joystick   (opens calibration)
~Fast Computers       (toggle)             [cfg FAST_COMPUTERS]
```

Plus `~Mouse Enabled` (`strings_clean.txt:1276`, file 0x58... ds), a toggle the
audit lists in the Hardware set.

Verbatim labels (`strings_clean.txt`):
- `~Mouse Enabled` [1276]
- `~Hardware Delay:` [1278]
- `~Joystick Rate:` [1364]
- `Joystick ~Threshold:` [1365]
- `~Calibrate Joystick` [1367]

cfg-backing FACT (`03_config_schema.md:147-150,211-212`; `config_keys.txt` grep):
the four missing numeric/toggle fields have NO cfg key in the original either.
`HARDWARE_DELAY` = "no (0 hits) -> dropped" (`03_config_schema.md:211`).
`MOUSE=on` = "no standalone key ... folded into POINTER" (`:212`). There is no
`JOYSTICK_RATE` or `JOYSTICK_THRESHOLD` token anywhere in `config_keys.txt`.
CONSEQUENCE: these are MENU-only runtime fields. The port MUST NOT invent
`HARDWARE_DELAY`/`JOYSTICK_RATE`/`JOYSTICK_THRESHOLD`/`MOUSE_ENABLED` cfg keys -
the original persists none of them. Back them with plain instance attributes (or
render them as inert/display-only spinners), NOT scorch.cfg fields.

Value ranges that ARE pinned (cfg-backed fields, `03_config_schema.md:147-150`):

| Field | cfg key | type | default | range |
|---|---|---|---|---|
| `~Firing Delay:` | FIRE_DELAY | int | 100 | 0-500 |
| `~Mouse Rate:` | MOUSE_RATE | double 2dp | 0.5 | 0.5 - 5.0 |
| `Falling ~Delay:` | FALLING_DELAY | int | 10 | 0-1000 |
| `~Pointer:` | POINTER | enum | Mouse | None/Mouse/Joystick |

Ranges for the four cfg-less fields are NOT pinned by a single verbatim table.
INTERP: the `FUN_4f19_2a9b` calls carry per-field literal operands (cursor
widths 0x79/0xa0/0x3d, not the spinner values, which come from bound `DAT_`
globals), so the numeric default/range of `~Hardware Delay:` etc. is not cleanly
recoverable statically. Use a benign placeholder range (e.g. 0..100) and label
the choice INTERP; do not claim a verbatim value.

The Calibrate Joystick dialog (verbatim text, `04_menus_ui.md:194-195`,
`strings_clean.txt:1415-1418`, all binary-read above):
```
Calibrate Joystick           (title)
Center joystick and press
the fire button.
(Press any key to cancel.)
```
INTERP/CORRECTION: catalog `17_input_ui.md:431` attributes the Calibrate
builder to `FUN_1000_05ef`. That is WRONG. `FUN_1000_05ef.c` read directly is a
float-to-ASCII formatter; it only references `s_Center_joystick_and_press` as a
base pointer for digit-table arithmetic (`FUN_1000_05ef.c:190-192`), not as a
drawn dialog string. The true Calibrate dialog builder is not cleanly pinned in
a single decompile this pass. The four strings and the layout are verbatim; the
using-function is unresolved. Flag as such; do not cite `FUN_1000_05ef` as the
builder.

### Current port state (FACT)

`screens.py:144-155` `SUBMENUS["hardware"]` has only: `BIOS_KEYBOARD`,
`LOWMEM`, `calibrate` action (L148), `FAST_COMPUTERS`, `FIRE_DELAY`,
`MOUSE_RATE`, `FALLING_DELAY`, `POINTER`. Missing: `~Mouse Enabled`,
`~Hardware Delay:`, `~Joystick Rate:`, `Joystick ~Threshold:`. The
`~Calibrate Joystick` button emits action `"calibrate"` (L148); `main.py._act`
(L235-351) has NO `calibrate` branch (grep: the only `calibrate` hit in the
whole port is `screens.py:148`), so the button is DEAD - clicking it returns an
unhandled action that falls through to None.

`OptionsScreen._build` (`screens.py:547-583`) dispatches kinds
`toggle/enum/enum_hw_pointer/int/float/action/weapon_list`. There is NO `text`
kind; not needed for this gap (all four new fields are toggle/int).

### Precise port edit

`screens.py` `SUBMENUS["hardware"]` (L144-155): add rows for the four labels in
the verbatim panel order. For the three cfg-less numeric fields and the toggle,
DO NOT use `cfg.<KEY>` bindings (no key exists). Two options:

- (a) MINIMAL/faithful-label: add them as inert display rows. New widget kind
  `("display_int", attr_name, label, lo, hi)` bound to a plain attribute the
  Hardware screen holds (e.g. `self._hw_hardware_delay`), so the label/spinner
  renders but persists nothing - matching the original's non-persistence.
- (b) Add the rows + extend `OptionsScreen._build` with a `display_int` /
  `display_toggle` kind whose get/set hit a per-screen dict, not Config.

`main.py._act` (after L351): add `elif action == "calibrate":
self.push(CalibrateScreen(self.cfg, self.w, self.h))`.

New `CalibrateScreen` in `screens.py` (a `Panel` titled `Calibrate Joystick`
with three static `Label`s `Center joystick and press` / `the fire button.` /
`(Press any key to cancel.)` and a cancel-on-any-key handler returning `'pop'`).
This is a stub - the port has no real joystick path - but it makes the [V]
button live and shows the [V] text. Alternative (if joystick is out of scope):
remove the `calibrate` action row AND the Joystick Pointer option so the menu
presents no dead control. The audit (`STRING_AUDIT_SYSTEM.md:444-453`)
recommends remove-or-grey unless joystick support is a goal; pick one explicitly.

---

## GAP 2 - "Choose Target" prompt text

### Original behavior

String `Choose Target` (file 0x58a4e, binary-read `b'Choose Target'` above;
`strings_clean.txt:1352`). Using-function `FUN_1a69_0002` (INTERP/[inferred] per
catalog `17_input_ui.md:327,356-359`): the `Choose Target` string lives in the
unassigned-in-code label table and is bound to the picker via the caller chain
`FUN_38b5_0fe1` only; confidence MEDIUM. The picker is drawn while the guided-
shot target sub-mode is live: the prompt is shown, then the player clicks an
enemy tank (hit-test) or presses its number, and the target is stored into the
player record at +0xae/+0xb0 (target ptr) and +0x3a/+0x3c (x/y). Entry gate:
`FUN_38b5_0fe1.c:15-24` (a guidance is armed and play mode is not Simultaneous).

### Current port state (FACT)

The picker LOGIC is fully ported and faithful to `FUN_1a69_0002`
(`ingame.py:407-526`): `enter_target_mode`/`exit_target_mode`/`set_target`,
`_in_choose_target(state)` (the live-gate, `ingame.py:441-450`, mirrors
`FUN_38b5_0fe1.c:15-24`), `_handle_target_click` (`ingame.py:509-526`, RIGHT =
nearest tank within 100px, LEFT = raw point, matching `FUN_1a69_0002.c:49`).

The prompt TEXT is drawn NOWHERE. Grep for `Choose Target` as a rendered string
across the port returns only a COMMENT (`ingame.py:257`); no `blit`/`_text` call
draws it. CONSEQUENCE: a player arming a guided weapon enters a click-to-pick
mode with no on-screen label telling them to choose a target.

The in-round HUD is drawn by `Renderer._draw_hud` (`render.py:392-429`). The top
bar occupies `BAR_H = 22` px (`render.py:383`); the playfield is below it.

### Precise port edit

`render.py`: in `_draw_hud` (after the weapon-readout draw, ~L426, before the
optional status bar at L427-429), draw the `Choose Target` literal when the
picker is live. Pseudocode:
```python
# Choose Target banner while the guided-shot picker is active
# (FUN_1a69_0002; STRING_AUDIT_INGAME P2 #4).  Text [V] file 0x58a4e.
from . import ingame
if ingame._in_choose_target(state):
    self._text(surf, "Choose Target", self.w // 2 - <half>, self.BAR_H + 6)
```
Draw it centered just below the top bar (where the original's prompt sits over
the playfield) or as a banner; placement is INTERP (the original's exact pixel
origin is not pinned). Gate strictly on `ingame._in_choose_target(state)` so it
shows only during the picker. No new state needed - the predicate already
exists. Touches `render.py` only (shares `_draw_hud` with GAP 5 - schedule
together).

---

## GAP 3 - "Batteries to discharge:" prompt

### Original behavior

String `Batteries to discharge:` (file 0x58c86, binary-read
`b'Batteries to discharge:'` above; `strings_clean.txt:1400`,
`06_messages_world.md:199`, `02_defenses.md:120`). Battery semantics
(`02_defenses.md:122-123`, manual L1373/L555/L621): each battery discharged
restores 10 power (= 10% of max 100). Dual use - (a) recharge the tank, (b) power
Plasma Blast attacks (more batteries = stronger energy attack, DOC L1200). The
prompt asks the player HOW MANY batteries to discharge. Input range is 1..owned
(you cannot discharge more than you hold). Simultaneous-mode auto-trigger
(verbatim DOC L2254): when power falls below 91 and the tank is intact, "as many
batteries will trigger as necessary to bring your power above 90" - i.e. the
auto-path picks the count, the manual-path prompts for it.

### Current port state (FACT)

Two discharge paths, both skip the prompt:
- Control-panel button: `ControlPanelScreen._discharge_battery`
  (`ingame.py:743-747`) and the status-cell helper `_discharge_battery`
  (`ingame.py:590-597`) each spend EXACTLY ONE battery per press (+10 health,
  capped). No quantity prompt. The button label is
  `~Batteries: N (discharge +10)` (`ingame.py:792`).
- Plasma weapon fire: `game.py:470` `batts = min(t.batteries, 10)` then
  `self._discharge_batteries(t, batts)` (`game.py:471`). Auto-picks
  `min(owned, 10)`; no prompt. (This is the auto-pick the brief references; it
  is at `game.py:470`, near the cited ~397.)
- SIM auto-trigger: `game._battery_auto_trigger` (`game.py:526`, called
  `game.py:794`) - faithful to the DOC L2254 auto-path; correct as-is.

CONSEQUENCE: a human can only recharge one battery at a time via the panel, with
no labelled prompt; and plasma battery count is auto-chosen, never asked.

### Precise port edit

`screens.py`: add a small numeric-input modal (reuse `Panel` + a `Spinner`
1..owned + `~Ok`/`~Cancel`) titled/labelled `Batteries to discharge:`. Two wiring
sites:

1. Control-panel manual recharge. `ingame.py` `ControlPanelScreen`: when the
   `~Batteries:` button is pressed (the `"discharge"` action, `ingame.py:808`)
   AND `t.inventory[SLOT_BATTERY] > 1`, push the modal instead of discharging
   one; on Ok, apply `+10*n` health capped at full (replace the single-step in
   `_discharge_battery`, `ingame.py:743`). If count == 1, discharge directly (no
   prompt needed).
2. (Optional) Plasma manual fire for human shooters. `game.py:470`: for a human
   shooter, prompt for the battery count via the same modal instead of
   auto-picking `min(batteries,10)`; keep the auto-pick for AI. If deferred,
   DOCUMENT the auto-pick as an intentional simplification (the audit
   `STRING_AUDIT_INGAME.md:248` allows either).

`main.py._act`: a branch to push the modal and route its result back (if the
modal returns an action rather than being self-contained). Touches `screens.py`
(new class), `ingame.py` (`ControlPanelScreen`), `game.py` (plasma path),
`main.py` (dispatch). The control-panel-only subset (sites 1) avoids `game.py`
and `main.py` entirely and is the smaller, collision-light increment.

---

## GAP 4 - Save overwrite-confirm + filesystem error strings

### Original behavior

Save driver `FUN_400b_04ab` (read directly, `FUN_400b_04ab.c`). Flow:
- L25: prompt for a filename (`FUN_400b_012e`).
- L31: `iVar1 = FUN_246a_0470(lVar4)` - test whether the file already exists.
- L33: if it exists, `FUN_1000_5754(0xe05e, 0x5f38, ...)` formats the confirm
  message into the message buffer using template `0xe05e` =
  `File "%s" exists.  Delete it?` (binary-read above) + the filename.
- L34: `iVar1 = FUN_4891_062b(0xe05e, 0x5f38)` - render the yes/no confirm box.
  `FUN_4891_062b` (read directly, `FUN_4891_062b.c`) is the generic two-button
  modal: `local_a`/`local_8` are two `FUN_4f19_2a9b` buttons with flags 1 and 0
  (`FUN_4891_062b.c:31-34`); it returns `DAT_5f38_ee46` (the chosen flag).
- L35-37: if yes (`iVar1 != 0`), `FUN_1000_2212(local_a)` deletes the existing
  file; the `do/while` loop then re-prompts (so "no" returns to the name field).
- L42+: writes the magic `HB$a8Oscorch` (`s_HB_a8_scorch_5f38_611e`,
  `FUN_400b_04ab.c:49`) + version + dims.

Verbatim strings (`strings_clean.txt:1423-1426`, all binary-read above):
- `File "%s" exists.  Delete it?` (overwrite confirm)
- `Error trying to rename file "%s" to "%s"!`
- `Error trying to create file "%s"!`
- `File "%s" doesn't exist!`

### Current port state (FACT)

`SaveScreen._commit` (`screens.py:1528-1544`): `path = _save_path(self.name)`
(L1532) then `savegame.save(self.state, path)` (L1538) with NO existence check.
Clicking an existing name in the list fills the field (`_FileListScreen.handle`,
`screens.py:1481-1482`) and `~Save` overwrites it SILENTLY. The port DOES surface
I/O failure correctly (`self.status = f"Save failed: {exc.strerror or exc}"`,
L1542, keeps the dialog open - DTM s6.8 compliant) but uses Python's
`OSError.strerror`, not the templated original strings. `RestoreScreen._commit`
(`screens.py:1560-1572`) shows `f"Cannot read: ..."`, not
`File "%s" doesn't exist!`.

CONSEQUENCE: accidental save clobber. The original guarded against it with the
confirm; the port does not.

### Precise port edit

`screens.py` `SaveScreen._commit` (L1528-1544): between `path = _save_path(...)`
(L1532) and `savegame.save(...)` (L1538), check `os.path.exists(path)`. If it
exists, instead of saving, push a yes/no confirm panel with the verbatim text
`File "%s" exists.  Delete it?` (substitute the basename for `%s`). On YES,
proceed with the save (overwrite); on NO, return to the name field (do not pop).
Reuse the existing `Panel`/`Button` widgets for the confirm, mirroring
`FUN_4891_062b`'s two-button shape. The confirm is the load-bearing edit
(prevents clobber). Optional fidelity: template the create/rename/missing-file
errors with the three other verbatim strings instead of `OSError.strerror`.
Touches `screens.py:1528-1544` ONLY - fully parallel to all non-`screens.py`
work.

---

## GAP 5 - Play Options "~Icon Bar" toggle

### Original behavior

String `~Icon Bar` (`strings_clean.txt:1351`), a Play-Options toggle sitting
directly after `Status ~Bar` [1350] in the verbatim label block
(`strings_clean.txt:1350-1351`). It backs cfg... NOTE: there is NO `ICON_BAR`
key in the canonical 49-key writer block (`config_keys.txt`; the 49 keys are
listed in `STRING_AUDIT_SYSTEM.md:99-106` and none is `ICON_BAR`). So the toggle
controls the top icon/control bar's visibility as a runtime/menu setting; the
original's persistence of it is not pinned to a writer-block key this pass
(INTERP). Turning it OFF hides the top control bar (the Power/Angle/name/weapon
strip drawn across the top of the playfield); turning it ON shows it. The port's
own render comment already names this behavior ("always on unless toggled off",
`render.py:400`).

### Current port state (FACT)

No `ICON_BAR` anywhere in the port. Grep across `scorch/*.py` for
`ICON_BAR`/`icon_bar`/`Icon Bar` returns ONE hit: the comment at
`render.py:400`. No cfg field (`config.py:29-84` has no `ICON_BAR`), no widget
(`SUBMENUS["play_options"]`, `screens.py:184-199`, has no `~Icon Bar` row). The
top bar is drawn UNCONDITIONALLY in `_draw_hud` (`render.py:400-404`: build a
`BAR_H`-tall surface, `set_alpha(190)`, fill black, blit at (0,0)). The player
cannot turn it off.

CONSEQUENCE: a documented Play-Options toggle is absent; the icon bar is
hard-on.

### Precise port edit

Three coordinated changes:

1. `config.py` (after `STATUS_BAR`, ~L68): add `ICON_BAR: str = "ON"`. NOTE this
   adds a 50th persisted key; since the original's 49-key writer block has no
   `ICON_BAR`, persisting it is a port choice (faithful to the toggle EXISTING,
   not to the writer block). Acceptable; flag it INTERP in the field comment. If
   strict writer-block parity is wanted, back it with a non-dataclass attribute
   like `wind`/`live_elastic` (`config.py:90-91`) so it is not written to
   scorch.cfg.
2. `screens.py` `SUBMENUS["play_options"]` (L184-199): insert
   `("toggle", "ICON_BAR", "~Icon Bar")` immediately after the `STATUS_BAR` row
   (L188), matching the verbatim adjacency `Status ~Bar` then `~Icon Bar`.
3. `render.py` `_draw_hud` (L400-404): wrap the bar-draw block in
   `if state.cfg.is_on("ICON_BAR"):`. When OFF, skip the bar surface AND the
   left/right cluster draws (Power/Angle/name/weapon, L405-426) since they live
   on the bar; the status-bar gate at L427-429 is independent (`STATUS_BAR`).

Touches `config.py`, `screens.py` (SUBMENUS - same dict as GAP 1), `render.py`
(`_draw_hud` - same method as GAP 2). Schedule the `render.py` edit with GAP 2;
schedule the `SUBMENUS` edit aware of GAP 1's `SUBMENUS["hardware"]` edit (same
dict literal, disjoint keys).

---

## Confidence summary

| Gap | Verbatim string | Using-fn | Confidence |
|---|---|---|---|
| 1 Hardware fields | FACT (binary-read) | `FUN_4891_01e8` panel FACT; Calibrate builder UNRESOLVED | HIGH (labels+cfg), MED (Calibrate builder) |
| 2 Choose Target | FACT (binary-read 0x58a4e) | `FUN_1a69_0002` [inferred via caller] | MED (binding is caller-chain only per catalog 17 s4.1) |
| 3 Batteries to discharge | FACT (binary-read 0x58c86) | recharge=+10/batt FACT (DOC L555/L621); prompt's exact builder not pinned | HIGH (string+mechanic), MED (prompt builder) |
| 4 Save overwrite-confirm | FACT (binary-read) | `FUN_400b_04ab` -> `FUN_4891_062b` FACT (both read) | HIGH |
| 5 Icon Bar | FACT (`strings_clean.txt:1351`) | toggle, no writer-block key | HIGH (string+port-absence), MED (original persistence) |

Adversarial note (DTM s3.10) on the cfg-key claims: the strongest counter to
"these four Hardware fields have no cfg key" would be a key hiding under a
different spelling. Checked: `config_keys.txt` has no `JOYSTICK*`, no
`HARDWARE*`, and `MOUSE` appears only as a substring of `MOUSE_RATE`
(`03_config_schema.md:212`). `ICON_BAR` likewise absent from the 49-key block.
The absence claims hold against that attack.
