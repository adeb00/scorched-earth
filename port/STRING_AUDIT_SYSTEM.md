# STRING_AUDIT_SYSTEM.md - System / IO / Meta string coverage audit

Scorched Earth v1.5 (DOS, Wendell Hicken, 1995; Borland C++ 1993, 16-bit large
model) vs the Python port at `scorch-py/`. **Static RE only; SCORCH.EXE was
never executed.**

## Scope of THIS audit (one of three)

This audit covers the **system / IO / meta** string category:

- SAVE/RESTORE file-dialog text; filename / extension / path strings.
- ERROR / ABORT / WARNING / assert messages, incl. the Borland C runtime ones.
- CREDITS / version / copyright / about / shareware-registration text.
- SOUND / MUSIC / HARDWARE strings (sound flags, video-mode list, joystick).
- HELP / instruction text.
- `scorch.cfg` KEY strings + cfg parser/writer messages.
- Any data-segment 5f38 string not plausibly owned by the **menus/shop chrome**
  audit or the **in-game/weapon-name** audit (the other two agents). Overlaps
  are flagged, not duplicated.

**Conventions (DTM §3.2):** *Fact* = verbatim from a decompile, the binary, or
`strings_clean.txt` with a locator. *Inference* = labelled construction.
*[overlap]* marks a string another agent owns. Line numbers `strings:Lnnnn`
index `scorch-re/catalogs/strings_clean.txt`; data offsets `5f38:xxxx` are
verified by reading `scorch-re/patched-binary/SCORCH_FP.EXE` at
`file_off = 0x55d80 + seg_off` (DATA) per the task's mapping. Code citations
`FUN_seg_off`.

---

## 0. Headline findings (the gaps that are real subsystems)

1. **Shareware REGISTRATION SCREEN is entirely absent from the port.** The DOS
   build has a full registration panel (`strings:L1086-1100`, `5f38:0bfe`):
   "Thank you for playing the shareware version...", $20/$30 tiers, "25 new
   mountains", the triple-turret note, README/ORDER.FRM, and Wendell Hicken's
   postal/Internet/FTP/Web contact. The port renders only the title-screen
   "** Shareware Version **" tag and the bottom copyright; there is no
   reachable registration/about screen and **none of the contact text exists in
   the port.** MISSING (whole screen).

2. **Ten rotating shareware NAG taunts are absent.** `strings:L955-964`
   (`5f38:0156`+): "Register Scorch!", "Pay for Scorch!", "Support Shareware!",
   "Send a check to Sprig!", "Buy now, play later!", "Don't forget to
   register!", "What more do you want for $20?", "Wow, only 20 bucks!", "A
   registered user is a happy user... be happy!", "Registering shareware is
   cool." These are a far-pointer array of 10 strings (offsets 0x156, 0x167,
   0x177, 0x18a, 0x1a1, 0x1ca, 0x1e4, 0x203, 0x217, 0x246 - verified contiguous
   in the data seg, referenced as {off,seg} far pointers, which is why no bare
   LE-word array matches). MISSING.

3. **The Save/Restore DOS FILENAME-DIALOG flow + its error strings are not
   ported.** The port reimplements Save/Restore as a `saves/*.sav` file-list
   picker (a defensible modern UX), but it drops the DOS dialog's confirm /
   error strings: `File "%s" exists.  Delete it?` (`strings:L1423`),
   `Error trying to rename file "%s" to "%s"!` (L1424),
   `Error trying to create file "%s"!` (L1425),
   `File "%s" doesn't exist!` (L1426), and the panel titles
   `Save Game in Progress` (L1429) / `Restore a Previous Game` (L1430). PARTIAL.

4. **Joystick is unimplemented beyond a dead menu button.** `~Calibrate
   Joystick` (`strings:L1367`) is a button that emits an unhandled action
   (no-op). The calibration DIALOG (`Calibrate Joystick` L1415, `Center
   joystick and press` L1416, `the fire button.` L1417, `(Press any key to
   cancel.)` L1418) is absent, and the `~Joystick Rate:` (L1364) and `Joystick
   ~Threshold:` (L1365) spinners are missing from the Hardware submenu. MISSING.

5. **Several runtime/transition strings are absent (mostly correctly).**
   `Initializing code... one moment.` (L1309), `Preparing Next Level...`
   (L1380), `NO KIBITZING!!` (L1381), `Saving Configuration` / `Please Wait...`
   (L1404-1405), `@Graphics mode changed!` (L1641), `Internal Error... sorry!`
   (L1406), `Out of memory... needed %ld byte%s.` (L1407), `Unable to open file
   "%s".` (L1411). The MIPS-calibration debug strings (`Getting MIPS`,
   `BogoMips: %ld %ld`, `Bd=%lf FireDelay=%d WarheadsLeft=%d`, L1121-1124) and
   the FIREWALL exception block (L1128-1140) belong to subsystems the port
   deliberately does not reproduce. Per-string verdicts in §3-§9.

6. **The Borland C runtime strings (errno table, FP-exception names, "Abnormal
   program termination", "Divide error", etc., L1727-1774) are correctly NOT
   ported.** They are the C runtime's, not game content; Python's own runtime
   covers the equivalent failure surface. NOT-APPLICABLE (documented in §9).

7. **Undecodable-string bound: empty for the ASCII layer.** A full scan of
   `SCORCH_FP.EXE` (data region 0x55d80..EOF AND code region 0x6a00..0x55d80)
   found **zero** ASCII runs >= 6 chars with meaningful letter content that are
   not already in `strings_clean.txt`. The clean catalog is an exhaustive ASCII
   extraction. There is no hidden / FP-obscured string data in my category to
   report. The only FP-irreducibility in the image is in *code* (two unpatched
   FP-escape functions), which is out of this category's scope (§10).

---

## 1. scorch.cfg KEY strings + parser/writer

### 1.1 The 49 cfg keys and KEY=fmt format strings

Fact (`strings:L1030-1081`, the contiguous writer-format block at
`5f38:0x5652c..`; key-name block `strings:L967-1020`). All 49 keys:
`MAXPLAYERS MAXROUNDS SOUND FLY_SOUND GRAPHICS_MODE BIOS_KEYBOARD LOWMEM POINTER
MOUSE_RATE FIRE_DELAY FALLING_DELAY INTEREST_RATE INITIAL_CASH COMPUTERS_BUY
FREE_MARKET SCORING AIR_VISCOSITY GRAVITY SUSPEND_DIRT FALLING_TANKS
EDGES_EXTEND ELASTIC SKY MAX_WIND CHANGING_WIND HOSTILE_ENVIRONMENT LAND1 LAND2
FLATLAND RANDOM_LAND MTN_PERCENT FAST_COMPUTERS TALKING_TANKS TALK_PROBABILITY
TALK_DELAY ATTACK_COMMENTS DIE_COMMENTS PLAY_MODE STATUS_BAR PLAY_ORDER
TEAM_MODE ARMS BOMB_ICON TUNNELLING EXPLOSION_SCALE TRACE EXTRA_DIRT
USELESS_ITEMS DAMAGE_TANKS_ON_IMPACT`. Enum value tokens `mouse joystick none`
(L1038-1040).

**Port (`scorch/config.py`):** PRESENT. All 49 keys are dataclass fields
(`config.py:29-84`). `Config.load` (config.py:122-139) reads `KEY=value`,
skips `;` comments and `=`-less lines, splits on the first `=`, upper-cases the
key, case-insensitive match - behaviourally equivalent to the original parser
`FUN_246a_00d4` / `FUN_22a5_0005` (catalog 18 §2.1-2.2). Enum tokens resolved
via `SCORING`/`TEAM_MODE`/`PLAY_MODE`/`PLAY_ORDER`/`ELASTIC`/`EXPLOSION_SCALE`
dicts (config.py:16-23). The `mouse`/`joystick`/`none` POINTER tokens are
handled by the Hardware menu selector (screens.py: `enum_hw_pointer`,
`["None","Mouse","Joystick"]`). Verdict: **PRESENT.**

### 1.2 cfg header block (the comment preamble)

Fact (`strings:L1021-1029`, `5f38:0x5c7`, binary-verified):
```
; Configuration File for Scorched Earth Version %s
1.50
; Copyright (c) 1991-1995 Wendell Hicken
; Feel free to copy and modify this file for your own use.
; Lines beginning with a semicolon (like this one) are comments.
; Numbers in brackets, like [3] represent the default value of a given
; option, numbers like 2..10 represent the valid range (2 thru 10 inclusive)
; You don't need to know this, though, just use the Scorched Earth menus!
```
There is a SECOND short header `; scorch.cfg` at `strings:L1021`.

**Port (`scorch/config.py:141-148`):** PARTIAL. `Config.save` writes ONE
comment line: `"; Configuration File for Scorched Earth Version 1.5-py"` and
then `KEY=value` lines. It does not emit the copyright line, the
"feel free to copy" line, the comment-syntax note, or the bracket/range legend.
It writes the port version string `1.5-py`, not `1.50`.

**Gap + fix.** The dropped header is cosmetic but is a faithful artifact the
"function-for-function" goal would reproduce. Fix: emit the full 8-line header
verbatim (substituting the version), e.g.:
```python
def save(self, path):
    with open(path, "w") as fh:
        fh.write("; scorch.cfg\n")
        fh.write("; Configuration File for Scorched Earth Version 1.50\n")
        fh.write("; Copyright (c) 1991-1995 Wendell Hicken\n")
        fh.write("; Feel free to copy and modify this file for your own use.\n")
        fh.write("; Lines beginning with a semicolon (like this one) are comments.\n")
        fh.write("; Numbers in brackets, like [3] represent the default value of a given\n")
        fh.write("; option, numbers like 2..10 represent the valid range (2 thru 10 inclusive)\n")
        fh.write("; You don't need to know this, though, just use the Scorched Earth menus!\n")
        for f in fields(self):
            ...
```
Inference: low priority; the cfg is machine-read on load and the header is
ignored by `Config.load` (it is `;`-prefixed). Cosmetic fidelity only.

### 1.3 cfg WRITER `.bak` backup

Fact (catalog 18 §2.4, `FUN_246a_049d`; `.bak` at `5f38:0xac7`, verified;
`w+t` mode at `5f38:0xad1`, verified): writing the cfg renames the existing
file to `<name>.bak` first, then opens `w+t`. So a cfg write always leaves one
backup.

**Port (`scorch/config.py:141-148`):** MISSING. `Config.save` opens `path` in
`"w"` (truncate) with no `.bak` rename. A faithful reimpl that persists cfg to a
writable store SHOULD keep one backup.

**Gap + fix.** Before opening for write, if `path` exists rename it to
`path` with the extension swapped to `.bak` (mirror `FUN_246a_049d`). Low
priority (no data loss in practice; the values are all menu-editable).

### 1.4 cfg parser ERROR messages

Fact: there are **no** cfg-parser error strings in the binary. The parser
(`FUN_246a_00d4`, catalog 18 §2.1) silently falls back to the built-in default
for any absent / unparseable key. NOT-APPLICABLE - nothing to port. The port
matches this (config.py `_coerce` returns 0/0.0 on `ValueError`, no message).
Verdict: **PRESENT (parity by absence).**

---

## 2. SAVE / RESTORE - file framing strings

### 2.1 Save-file magic signature

Fact (binary-verified at `5f38:0x611e`):
`48 42 24 61 38 4f 73 63 6f 72 63 68 00` = **`HB$a8Oscorch`** (NUL-terminated,
12 chars; the DOS magic the catalog 18 §3.1 FLAG asked to re-dump - confirmed
exactly, middle byte `4f`='O'). Re-checked on load via `FUN_1000_5923`
(memcmp). Version word `0x18` = **24** required equal on restore
(`FUN_400b_0686`, catalog 18 §3.2). Dimension words `0x96`/`0xca` (150/202).

**Port (`scorch/savegame.py`):** PRESENT, with a **documented intentional
divergence** (savegame.py:18-23, 50-54): the port uses its own 6-byte magic
`b"SCORPY"` + `SAVE_VERSION=1` + a JSON body, NOT the DOS byte layout. The
docstring states this is deliberate (a `.sav` is a port save, not DOS-format).
The version-guard SEMANTICS are preserved: restore rejects a wrong magic
("not a saved game") and a wrong version ("different version"). Verdict:
**PRESENT (divergence documented).** This is sound: byte-format DOS save
compatibility is not a goal and the security note (JSON over pickle,
savegame.py:35-37) is correct.

### 2.2 Restore version-guard strings

Fact (`strings:L1433-1434`, binary-verified at `5f38:0x3195` / `0x31af`):
- `"%s" is not a saved game.` (signature/version-word mismatch branch).
- `File "%s" was created by a different version.` (dimension-mismatch branch;
  catalog 18 §3.2 note: this branch ALSO catches dim mismatch).

**Port (`scorch/savegame.py:300-309`):** PRESENT. `load()` raises
`SaveError('"%s" is not a saved game.')` on bad/short magic and
`SaveError('File "%s" was created by a different version.')` on version
mismatch - the two guard strings verbatim (modulo the `%s` -> path
substitution). `RestoreScreen._commit` (screens.py:1453-1467) shows the message
on the dialog status line. Verdict: **PRESENT.**

### 2.3 Save overwrite-confirm + filesystem error strings

Fact (`strings:L1423-1426`):
- `File "%s" exists.  Delete it?` (`5f38:0xe05e`; overwrite-confirm before save,
  catalog 18 §3.3; renderer `FUN_4891_062b`).
- `Error trying to rename file "%s" to "%s"!` (the cfg/save `.bak` rename
  failure).
- `Error trying to create file "%s"!` (fopen-for-write failure).
- `File "%s" doesn't exist!` (restore of a missing file).

**Port:** PARTIAL / MISSING.
- Overwrite confirm: MISSING. `SaveScreen._commit` (screens.py:1421-1437)
  overwrites an existing `.sav` with no "Delete it?" prompt. Clicking an
  existing name fills the field and ~Save overwrites silently.
- rename / create errors: the port surfaces I/O failure generically
  (`self.status = f"Save failed: {exc.strerror or exc}"`, screens.py:1435) and
  keeps the dialog open (correct: it does NOT silently report success, DTM
  §6.8). But it uses Python's `OSError.strerror`, not the original's templated
  messages.
- missing-file on restore: the port catches `OSError` in `RestoreScreen`
  (screens.py:1464-1465) and shows `f"Cannot read: ..."`, not `File "%s"
  doesn't exist!`.

**Gap + fix (medium priority).** Add an overwrite-confirm step to `SaveScreen`
when `_save_path(self.name)` already exists (a yes/no panel using the existing
`Panel`/`Button` widgets), with the verbatim text `File "%s" exists.  Delete
it?`. Optionally template the create/rename/missing errors with the original
strings for fidelity. The overwrite-confirm is the load-bearing one (it
prevents accidental save clobber, which the original guarded against).

### 2.4 Save/Restore dialog chrome strings

Fact (`strings:L1422,L1427-1432,L1435-1436`):
- `~File:` (L1422), `~Cancel` (L1427), `Error Message` (L1428),
  `Save Game in Progress` (L1429), `Restore a Previous Game` (L1430),
  `~Save` (L1431), `~Restore` (L1432), `Version` (L1435), `(of %d)` (L1436).

**Port (`scorch/screens.py:1317-1468`):** PARTIAL.
- PRESENT: `~File:` (screens.py:1345), `~Save` (1415), `~Restore` (1446),
  `~Cancel` (1364).
- DIVERGENT titles: the port's panels are titled `"Save Game"` / `"Restore
  Game"` (screens.py:1419, 1450), not the original `Save Game in Progress` /
  `Restore a Previous Game`.
- MISSING: `Error Message` (the original's error-box title), `Version` /
  `(of %d)` (these label the version column the original shows next to a saved
  game; the port's list shows only the filename + `.sav`).

**Gap + fix (low priority).** Rename the panel titles to the verbatim strings;
optionally show a "Version" column. Cosmetic; the list-picker UX is otherwise a
reasonable modern substitute for the DOS type-a-filename prompt
(`FUN_400b_012e`).

### 2.5 Save filename / extension / path

Fact: the DOS build prompts for a free-form filename (`FUN_400b_012e`); there
is no fixed save extension string in the binary (saves are arbitrary names).
The cfg default name is `scorch.cfg` (`strings:L1454`, `5f38:0x51c4`,
verified). Market file `scorch.mkt` (`strings:L1462-1464`, verified). Talk
files `talk1.cfg` / `talk2.cfg` (`strings:L1006,L1008`) [overlap: talk-file
names are referenced by the in-game/world audit too].

**Port:** PRESENT with divergence. The port fixes a `.sav` extension and a
`saves/` directory (screens.py:1289-1314) and `basename()`s the typed name to
prevent path traversal (screens.py:1305-1314) - a security hardening the DOS
build lacks. `CFG_PATH` is `scorch.cfg` in the cwd (main.py:28). Verdict:
**PRESENT (sensible divergence; the traversal guard is an improvement).**

---

## 3. CREDITS / VERSION / COPYRIGHT / ABOUT / SHAREWARE

### 3.1 Title / about text

Fact (`strings:L1218-1219,L1455-1456,L1642-1649`):
- `Scorched Earth` (L1218), `The Mother of All Games` (L1219).
- `%s %s Copyright (c) 1991-1995 Wendell Hicken` (L1455), `1.50` (L1456/L1649).
- `Copyright (c) 1991-1995 Wendell Hicken` (L1642/L1645), `** Shareware Version
  **` (L1643-1644), `Copyright (c) 1991-1995` + `Wendell Hicken` split form
  (L1646-1647), `%s %s` (L1648), `%d%%` (L1650).

**Port (`scorch/screens.py:285-409`, MainMenuScreen):** PRESENT.
Title art panel renders `"Scorched Earth"` (3D, mirroring `FUN_5589_0c6d`),
`"The Mother of All Games"` (screens.py:392), `"** Shareware Version **"`
(397), `"Version 1.50"` (404), `"Copyright (c) 1991-1995 Wendell Hicken"`
(405). The DAC bevel-shade colors are runtime-generated and noted as not
statically recoverable (screens.py:298-307, consistent with catalog 16 §2).
Verdict: **PRESENT** for the title block.

### 3.2 Registration / order screen

Fact (`strings:L1086-1100`, `5f38:0x0bfe`, binary-verified the head):
```
 Thank you for playing the shareware version of Scorched Earth.  If you enjoy
 this game (and don't we all?), you are encouraged to register it.
 [blank]
 Basic registration costs $20, and includes a disk with the registered
 version - including 25 new mountains and enabling the triple-turreted tank.
 Deluxe registration costs $30, and includes the above, plus a printed,
 illustrated copy of the manual.
 [blank]
 For more information, consult the files README and ORDER.FRM
 Scorch HQ can be reached at:
 [blank]
      Wendell Hicken                Internet  : whicken@itis.com
      P.O. Box 1215                 Ftp Site  : tower.itis.com/pub/scorch
      Whittier, CA 90609-1215       Web Site  : http://tower.itis.com/scorch
```
Plus the layout templates `  %s%*s ` / ` %*s - %s   ` (L1102-1111) used to
right-justify the contact rows.

**Port:** **MISSING (whole screen).** Grep of the port tree for
`sprig|order|itis|box 1215|whittier|ftp|tower\.|ORDER.FRM|whicken@` returns
nothing. There is no reachable "about"/"register" screen. The title screen tag
"** Shareware Version **" is the only shareware acknowledgement.

**Gap + fix (HIGH priority for completeness, LOW for gameplay).** This is a
genuine missing SUBSYSTEM: a static info/registration panel reachable from the
main menu (the DOS build shows it via the menu builder `FUN_4755_0283` family;
exact trigger not pinned here). Reproduce as a scrollable `Panel` with the 14
lines verbatim. Note (Inference): a faithful PORT of a *shareware* artifact
should keep the registration text even though registration is moot in 2026; it
is part of what the binary *is*. If the maintainer judges it vestigial, document
the omission rather than dropping it silently.

### 3.3 Shareware NAG taunts (the 10-string rotating set)

Fact: see §0 item 2 (`strings:L955-964`). The status-bar/HUD periodically shows
one of these; `Some dumb tank: %s` (`strings:L966`, `5f38:0x300`) and
`comments.cpp` (L965, `5f38:0x265`) sit in the same module
(`CommentGenerator`, `strings:L199`). `$%ld/%d` (L954, `5f38:0x011c`) is the
cash/round status format adjacent to them.

**Port:** **MISSING.** The port's status bar (render.py:494,
`_draw_status_bar`) and rankings (ui.py:276) show cash/score but never a
shareware nag.

**Gap + fix (LOW priority).** If §3.2's registration screen is added, the 10
nag strings naturally belong with it. Reproduce as a list the HUD draws from
occasionally. Inference (the exact trigger cadence is not pinned in the
material I read): the DOS build shows them on level transitions / status-bar
refreshes. Mark any cadence as inference.

### 3.4 "Thanks for registering!"

Fact (`strings:L1412`, `5f38:0x2fe4`): shown when a registration code is
accepted (the shareware->registered unlock path).

**Port:** MISSING. No registration-code entry exists, so this is moot. Verdict:
**MISSING (correctly, given no registration flow).** If §3.2 is added without a
code path, omit this string.

---

## 4. SOUND / MUSIC / HARDWARE strings

### 4.1 Sound flags

Fact (`strings:L143-144,L54-55`): `SOUND=%s`, `FLY_SOUND=%s`. Display labels
`~Sound:` (L1271), `~Flight Sounds:` (L1272). `FLY_SOUND` enum tokens are not
separate strings in this block (the values are OFF/POS/VEL per catalog 04).

**Port (`scorch/sound.py`, `scorch/screens.py:138-141`):** PRESENT. `SOUND` is
the master gate (`sfx.enabled`, the `DAT_5f38_ef46` analog, sound.py:15-18,
93-95). `FLY_SOUND` OFF/POS/VEL drives the continuous flight tone
(sound.py:306-388). The UI-beep `FUN_5571_0007(200, 0x28)` is reproduced
verbatim (sound.py:76-77, 296-298 - FACT). The Sound submenu binds `SOUND` and
`FLY_SOUND` (screens.py:139-140). Verdict: **PRESENT.** [Note: there is **no
MUSIC** in v1.5 - audio is PC-speaker only, gated by the single SOUND flag,
catalog 18 §7.4. No music strings exist; nothing to port. NOT-APPLICABLE.]

### 4.2 Video / graphics-mode strings

Fact (`strings:L1666-1674`): the 9 resolution tokens `320x200 320x240 320x400
320x480 360x480 640x400 640x480 800x600 1024x768`. `GRAPHICS_MODE=%s` (L67).
Display label `~Graphics Mode:` (L1273). Error strings: `Unable to initialize
svga graphics mode: %s.` (L1677), `Unable to initialize graphics mode: %s.`
(L1678), `@Graphics mode changed!` (L1641, `5f38:0x63a4`), `Fastgraph V4.02`
(L1689, the graphics-library banner).

**Port (`scorch/screens.py:73-76,141`):** PARTIAL.
- The 9 resolution tokens are PRESENT verbatim as the `GRAPHICS_MODE` selector
  (screens.py:73-76). The port honours `cfg.resolution` to size the window
  (main.py:126-128, config.py:110-113).
- `@Graphics mode changed!` MISSING: changing `GRAPHICS_MODE` in the menu does
  NOT re-init the display or show this message; the new resolution takes effect
  only on next launch (App reads `cfg.resolution` once at startup). The DOS
  build re-inits video live and flashes "Graphics mode changed!".
- The two video-INIT-FAILURE strings + `Fastgraph V4.02` are NOT-APPLICABLE
  (Fastgraph is the DOS graphics lib; pygame replaces the whole layer).

**Gap + fix (medium priority).** Either (a) re-create the display on
`GRAPHICS_MODE` change (call `pygame.display.set_mode` with the new
`cfg.resolution`, rebuild the `Renderer`, and flash a transient "Graphics mode
changed!" message - matching the binary), or (b) document that the port applies
resolution only at launch. Currently it is (b) by default with no note in the
menu. Recommend (a) for fidelity since the string and the live-reinit are part
of the original behaviour.

### 4.3 Pointer / mouse / joystick

Fact (`strings:L113,L1360-1365,L975-976,L1002`): `POINTER=%s` (L113), display
`~Pointer:` (L1362). Tokens `mouse joystick none` (L1038-1040) and the proper-
case `Mouse` (L1360) / `Joystick` (L1361) / `Computers` (L1359). Hardware-menu
spinners `~Mouse Rate:` (L1363), `~Joystick Rate:` (L1364), `Joystick
~Threshold:` (L1365), `Falling ~Delay:` (L1366), `~Calibrate Joystick` (L1367),
`~Fast Computers` (L1368). `MOUSE_RATE=%.2lf` (L96).

**Port (`scorch/screens.py:144-155`):** PARTIAL.
- PRESENT: Pointer selector `None/Mouse/Joystick` (screens.py:154, 470-471),
  `~Mouse Rate:` spinner (152), `Falling ~Delay:` (153), `~Fast Computers`
  (149), `~Bios Keyboard` (146), `~Small Memory` (147).
- MISSING: `~Joystick Rate:` and `Joystick ~Threshold:` spinners - absent from
  the Hardware submenu. No `JOYSTICK_RATE` / threshold cfg key exists in the
  string table either (those two are dialog labels for a joystick sub-panel),
  so this is a menu-completeness gap, not a cfg-key gap.
- DEAD BUTTON: `~Calibrate Joystick` is wired (screens.py:148) but its action
  `"calibrate"` is **not handled** in `App._act` (main.py:221-295) - it falls
  through to the no-op comment at main.py:294. So the button does nothing.

### 4.4 Joystick calibration DIALOG

Fact (`strings:L1415-1418`): `Calibrate Joystick` (title), `Center joystick and
press`, `the fire button.`, `(Press any key to cancel.)`.

**Port:** **MISSING.** No calibration screen exists.

**Gap + fix (LOW priority - joystick is rare on modern setups).** Either
implement a real joystick path (pygame.joystick) with a calibration dialog
using the 4 verbatim strings, OR remove/grey the `~Calibrate Joystick` button
and the Joystick pointer option so the menu does not present dead controls.
Right now the menu offers "Joystick" as a pointer and a Calibrate button that
silently do nothing - the worse of both (a control that lies). Recommend the
remove-or-grey path unless joystick support is a goal. This is a real (small)
SUBSYSTEM the port lacks.

---

## 5. HELP / INSTRUCTION text

Fact: there is **no in-binary help/instruction screen** in v1.5. The cfg header
legend (§1.2: "just use the Scorched Earth menus!") and the "consult the files
README and ORDER.FRM" line (§3.2) are the only "help" pointers, and both point
*out* of the program to external doc files (`SCORCH.DOC`/README). The
`<<Press any key>>` prompt (`strings:L1459`, `5f38` verified) is a generic
between-screen continue, not help.

**Port:** NOT-APPLICABLE for an in-game help screen (none exists to port). The
`<<Press any key>>` continue prompt is functionally covered by the port's
key/click-to-continue handlers (e.g. `RankingsScreen.handle`, main.py:84-88).
Verdict: **PRESENT (parity by absence of a help subsystem).** Note: the port
ships its own `README.md` (out of scope for this audit).

---

## 6. ERROR / ABORT / WARNING / ASSERT (game-code)

These are the game's own assert/error strings (distinct from the Borland
runtime ones in §9).

| String | strings: | 5f38 | Using-fn (catalog/inference) | Port | Verdict |
|---|---|---|---|---|---|
| `Internal Error... sorry!` | L1406 | 0x2f5d | generic fatal box | none | MISSING* |
| `Out of memory... needed %ld byte%s.` | L1407 | 0x2f77 | xalloc fail | none | MISSING* |
| `Unable to open file "%s".` | L1411 | 0x2fca | generic fopen fail | none | MISSING* |
| `bad case in find_mtn_file` | L1611 | 0x5fe6 | `FUN_3c44_0676` assert | n/a | NOT-APPL |
| `N mtn files: %d` | L1612 | 0x6011 | `FUN_3c44_0676` log | n/a | NOT-APPL |
| `ranges.cpp` | L1610 | 0x5fdb | assert file token | n/a | NOT-APPL |
| `Current weapon <= 0 in TankPlays` | L1530 | - | `play.cpp` assert | none | MISSING(assert) |
| `Failed to identify item` | L1115 | - | `equip.cpp` assert | none | MISSING(assert) |
| `Bad arg to MenuSlider: %d (0..%d)` | L1687 | - | `FUN_4891` slider assert | none | MISSING(assert) |
| `Buffer passed to dotext too long!` | L1688 | 0x94ec | `FUN_5589_0684` 128B cap | n/a | NOT-APPL |
| `Too many drivers in SubMenu.` | L1638 | - | submenu-build assert | none | MISSING(assert) |
| `Bad category %s: must start with alphabetic char` | L1136/1139 | - | `extras.cpp`/`CommentGenerator` | none | MISSING(assert) |
| `Unable to allocate memory.` | L1138/1140 | - | alloc fail | none | MISSING* |

`*` = a user-facing error box. The port handles these failure surfaces
DIFFERENTLY but soundly:
- **Memory / internal fatal:** the port has no fixed memory pool, so "out of
  memory needed N bytes" / "internal error" do not arise the same way; an
  unexpected exception is caught at the main-loop boundary (main.py:303-326),
  logged WITH a GameState snapshot (`diag.log_exception`), and **re-raised**
  (not suppressed - DTM §6.x compliant, diag.py:19-21). So the port's failure
  signal is a logged traceback + crash, not a "sorry!" box. Verdict for these:
  **DIVERGENT (sound).** A faithful touch would show an `Internal Error...
  sorry!` panel before exit, but the current behaviour is louder, not quieter.
- **Asserts (`bad case`, `Current weapon <= 0`, `Bad arg to MenuSlider`, etc.):**
  these are programmer-error guards. The port relies on Python exceptions /
  value clamping for the equivalent invariants (e.g. selectors clamp index
  modulo length, screens.py:95). The DOS asserts wrote `file.cpp` + line via the
  FIREWALL path (§7). Reproducing the exact assert text is unnecessary; the
  invariants are enforced structurally. Verdict: **NOT-APPLICABLE / DIVERGENT.**
- **`Unable to open file "%s".`:** covered generically by the Save/Restore I/O
  error path (§2.3) and `Config.load`'s `OSError` -> defaults (config.py:128).

**Gap + fix (LOW priority).** If exact parity is wanted, add an `Internal
Error... sorry!` panel at the boundary before re-raising (show, then re-raise).
Not load-bearing; the diagnostic logging is the better behaviour.

---

## 7. FIREWALL exception subsystem (game-code error framework)

Fact (`strings:L1127-1140`, `5f38:0x1e08`+): the DOS build has an exception
framework called "FIREWALL":
```
****************************************
** %d firewall%s triggered!
### FIREWALL: Exception caught at "%s", line %ld.
          %s
Bad category %s: must start with alphabetic char
### DEBUG INFO:
Unable to allocate memory.
```
plus the cfg key `FIREWALL_FATAL` (`strings:L51,L1127`) and `### FIREWALL:
Exception caught at "%s", line %ld.` used by `FUN_2d0b_00da`/`FUN_2d0b_0108`
(the assert/throw helpers, e.g. called from `FUN_3c44_0676`'s bad-case path,
catalog 18 §4.1). `was` / ` s were` (L1130-1131) are the singular/plural
suffixes for the trigger count.

**Port:** **MISSING as a subsystem**, but functionally superseded.
`scorch/diag.py` is the port's error/crash framework (logging + faulthandler
hang watchdog + boundary re-raise). It is explicitly port-only modern tooling
(diag.py:1-22), NOT a port of FIREWALL. The `FIREWALL_FATAL` cfg key is **not**
a Config field (config.py has no `FIREWALL_FATAL`), and `DEBUG_OPT` (§8) is also
absent.

**Gap (LOW priority, INFORMATIONAL).** FIREWALL is C++ exception scaffolding
(catch-at-frame, count-and-report). Python's exception model + diag.py cover the
same ground better (real tracebacks, a hang detector the DOS build lacked).
There is no gameplay behaviour behind FIREWALL to reproduce. Recommend:
document `FIREWALL_FATAL` and `DEBUG_OPT` as deliberately-unported diagnostic
cfg keys (they are the only two cfg-ish tokens with no Config field; see §8).
Note: `FIREWALL_FATAL` is NOT in the canonical 49-key writer block
(`strings:L1030-1081`) - it is a separate debug toggle, so omitting it from the
49-key Config is correct.

---

## 8. DEBUG / MIPS-calibration strings

Fact (`strings:L1119-1124,L1141-1143,L1676,L137`):
- `extras.cpp` (L1119), `Getting MIPS` (L1122, `5f38:0x1cb9`),
  `?BogoMips: %ld %ld` (L1121, `5f38:0x1ca6`),
  `Bd=%lf  FireDelay=%d  WarheadsLeft=%d ` (L1123), `?done` (L1124).
- `scorch.dbg` (L1141-1142, L1676), `DEBUG_OPT` (L27, L1143), `### DEBUG INFO:`
  (L1137), `TRACE=%s` (L161 - this one IS a real gameplay cfg key, [overlap:
  physics/render audit owns the trace-paths feature]).

**Using-fn (FACT):** `FUN_2a4a_01c4` emits `Getting MIPS`, `Bd=%lf
FireDelay=%d WarheadsLeft=%d`, and `done` (read directly: `FUN_2a4a_01c4.c`
calls `FUN_4e60_000d(s_Getting_MIPS_5f38_1cb9, ...)` then computes a CPU-speed
normalizer `local_a = (mips * 5140) / (1c78 * 1cc8)` and prints the `Bd=`
debug line). This is the **MIPS-adaptive dt timer** that the port already
documents as BLOCKED/irreducible.

**Port:** NOT-APPLICABLE (correctly). The MIPS calibration exists only to make
the DOS game frame-rate-independent on varying CPUs; the port runs a fixed
real-time dt (physics.py:31, 53-55; constants.py:20-27, 51-54; game.py:26,75 -
all cite `FUN_2a4a_01c4.c` as the BLOCKED MIPS dt that "cancels out" and is
"not statically determinable"). `scorch.dbg` / `DEBUG_OPT` / `### DEBUG INFO:`
are a debug-log facility superseded by diag.py's `logs/scorch.log`
(diag.py:52-81). Verdict: **NOT-APPLICABLE / superseded.** No gap.
(`DEBUG_OPT`, like `FIREWALL_FATAL` in §7, is a debug cfg token correctly
absent from Config.)

---

## 9. Borland C RUNTIME strings (NOT game content)

Fact (`strings:L947-948,L1727-1774`, `tag runtime`): these are emitted by the
Borland C++ 1993 runtime, not the game:
- `Borland C++ - Copyright 1993 Borland Intl.` (L947), `Divide error` (L948),
  `Abnormal program termination` (L1727), `Stack overflow!` (L139),
  `Pure virtual function called` (L1732-1733), `Out of memory` (L1731),
  `(null)` (L1739), `Floating point error: %s.` (L1723) + the x87 condition
  names `DOMAIN SING OVERFLOW UNDERFLOW TLOSS PLOSS` / `Domain Denormal
  Divide by 0 Overflow Underflow Partial loss of precision Stack fault`
  (L1710-1722), `sqrt`/`atan2` (L1724/1726).
- The DOS errno table (L1740-1766): `Error 0`, `Invalid function number`,
  `No such file or directory`, `Path not found`, `Too many open files`,
  `Permission denied`, ... `Unknown error`.
- `print scanf : floating point formats not linked` (L1771),
  `String reference out of range` (L1772-1774), `xalloc`/`xmsg`/`string`/
  `arbint`/`Bad_cast`/`Bad_typeid`/`typeinfo`/`<notype>` (C++ RTTI/string
  library internals scattered through `strings_clean.txt`).

**Port:** **NOT-APPLICABLE.** These belong to the C/C++ runtime. Python's own
runtime (and diag.py) cover the equivalent failure surface: division-by-zero,
domain errors, memory errors, and bad file access all raise Python exceptions
caught + logged + re-raised at the boundary (main.py:303-326). There is nothing
to port. Verdict: **NOT-APPLICABLE (correctly absent).** Listing them here
completes the table so the three audits jointly cover every line of
`strings_clean.txt`.

---

## 10. Coverage / undecodable-string bound (DTM §3.12)

**Claim:** every ASCII string in `SCORCH_FP.EXE` of length >= 4-6 with
meaningful content is already in `strings_clean.txt`, so there are no
undecoded / FP-obscured strings in this (or any) category to report.

**Evidence (runnable, /tmp scripts):**
1. Extracted all printable-ASCII runs >= 4 chars from the DATA region
   (`0x55d80`..EOF, 63840 bytes): **826 runs.** Diffed against
   `strings_clean.txt` (substring / 8-char-prefix match): **0 runs** not
   represented in the clean catalog.
2. Extracted all printable-ASCII runs >= 6 chars from the CODE region
   (`0x6a00`..`0x55d80`) with alpha-ratio > 0.6 and a 4-letter run: **0 runs**
   not in the clean catalog.
3. Verified my category's cited data offsets decode to clean ASCII directly from
   the binary (§1.2, §2.1, §2.2, §3.2, §4.2, §8 all show verbatim reads).

**Therefore the bounded list of strings I could not decode is EMPTY for the
ASCII layer.** The FP-patch (`CD 34..3B -> 9B D8..DF`) touches *x87 escape
opcodes in code*, not string data; it does not obscure any string in my
category. The only FP-irreducibility in the image is two unpatched FP-escape
*functions* (per `port/RECOVERED_FP.md`), which are code, not strings, and out
of this category's scope. Confidence: HIGH (exhaustive byte scan of both
regions; the clean catalog is a complete ASCII extraction).

**One honest caveat (Inference):** "decoded the bytes" is not "identified the
using-function." Because nearly all game strings are referenced via far-pointer
{off,seg} data tables (catalog 18's note), not inline `push offset` literals,
the precise using-function for many individual strings (e.g. the 10 shareware
nags, the registration block) could not be pinned by grepping decompiles for the
offset - the offsets collide with unrelated constants and the references live in
pointer tables. The PRESENT/MISSING verdicts above do NOT depend on that: they
depend on whether the FEATURE exists in the port, which was checked directly
against the port source. Where a using-function IS pinned (cfg parser/writer,
save/restore, MIPS calibration, mtn loader), it is cited as Fact.

---

## 11. Overlaps with the other two audits (flagged, not duplicated)

- **Menu/shop chrome** (other agent): all `~`-prefixed menu labels
  (`~Sound:`, `~Calibrate Joystick`, `~File:`, `~Save`, `~Restore`, `~Cancel`,
  the submenu titles, AI-type labels, shop categories). I cite the ones that
  carry a *system/IO* function (file dialog, hardware/sound/video options,
  cfg keys) for the PRESENT/MISSING verdict but do not re-audit their menu
  placement.
- **In-game / weapon names** (other agent): weapon/defense names
  (`strings:L1160-1217`), tank-name list (L1468-1528), war quotes
  (L1550-1591), talk system. I touch `talk1.cfg`/`talk2.cfg`,
  `ATTACK_COMMENTS`/`DIE_COMMENTS` only as cfg keys (§1.1); `Some dumb tank:
  %s` and `comments.cpp` only as the shareware-nag module context (§3.3).
- **`TRACE`** (§8) is a real gameplay cfg key owned by the physics/render audit;
  I list it only to mark the boundary.
- Physics/weapon FP constants (`port/RECOVERED_FP.md`,
  `port/RECOVERED_MISC.md`) are entirely the other agents' / prior work; I cite
  them only to bound the FP-irreducibility claim (§10).

Jointly, §1-§9 of this audit plus the menus audit and the in-game audit cover
every line of `strings_clean.txt`.

---

## 12. Provenance index (absolute paths)

- Clean string catalog: `/home/user/Scorched Earth/scorch-re/catalogs/strings_clean.txt`
- File-IO catalog: `/home/user/Scorched Earth/scorch-re/catalogs/18_fileio_strings.md`
- cfg keys: `/home/user/Scorched Earth/scorch-re/catalogs/config_keys.txt`,
  `03_config_schema.md`
- Binary (read, not run): `/home/user/Scorched Earth/scorch-re/patched-binary/SCORCH_FP.EXE`
  (DATA off = 0x55d80 + seg_off; CODE off = 0x6a00 + (seg-0x1000)*0x10 + off)
- Decompiles: `/home/user/Scorched Earth/scorch-re/decompiles/` (cited:
  `FUN_2a4a_01c4.c`, `FUN_3c44_0676`, `FUN_400b_0686`/`_04ab`, `FUN_22a5_0005`,
  `FUN_246a_00d4`/`_049d`)
- Port modules: `scorch/config.py`, `scorch/savegame.py`, `scorch/sound.py`,
  `scorch/main.py`, `scorch/screens.py`, `scorch/render.py`, `scorch/ui.py`,
  `scorch/diag.py`
- Scan scripts (this audit): `/tmp/scan_strings.py`, `/tmp/data_runs.txt`
