# Scorched Earth v1.5 - Mouse Interaction Model (in-round + HUD)

Implementation-ready reconstruction for the Python port. Goal: match the
original's every (location x button x context) -> action exactly.

## Provenance and the one hard gap

Two source classes are used and labelled per row:

- **DOC** = `/home/user/Scorched Earth/1.5/SCORCH.DOC` (plain text, DOS
  form-feeds). Cited `DOC:Lnnn`. This is the original author's documentation and
  is treated as primary for behaviour.
- **decompile** = `/home/user/Scorched Earth/scorch-re/decompiles/FUN_*.c`.
  Cited `file:Lnn`.

**HARD GAP (must be stated up front):** the central in-round input dispatcher,
`caseD_1e` at segment `38b5:0000`, **did not decompile** - the manifest records
`caseD_1e  38b5:0000  3741  fail`
(`/home/user/Scorched Earth/scorch-re/decompiles/_manifest.tsv:652`). There is
no `caseD_1e.c`. That function is the big in-round switch that (a) reads the
keyboard, (b) reads the mouse via `FUN_54e7_0533`, and (c) hit-tests the cursor
against the HUD hit-box array. Its callee list in the call graph
(`_callgraph.tsv:652`) names `FUN_54e7_0533`, `FUN_54e7_0213`, the HUD builders,
the Tank Control Panel, the Inventory runner `FUN_3014_10bd`, the Automatic
Defense prompt `FUN_2fa0_041d`, and the targeting flow `FUN_38b5_145b`, so the
set of reachable actions is known, but the **exact cell->action wiring inside it
is NOT recoverable from decompiled C.** It is reconstructed below from:

1. the HUD hit-box builder `FUN_38b5_096e` (which writes the boxes), and
2. the DOC, which documents every in-round click verbatim (DOC:L445-594).

Confidence is marked per row. The DOC and the two decompiled pickers
(`FUN_1a69_0002`, `FUN_4755_06b5`) agree everywhere they overlap, which is why
the DOC is treated as authoritative for the cells `caseD_1e` would have wired.

## The button-bit convention (load-bearing, verified)

`FUN_54e7_0533` (`FUN_54e7_0533.c`) returns the pointer button mask: for a mouse
it returns `FUN_54e7_061c`'s result, which is INT 33h function 3's button word
(`FUN_54e7_061c.c:5-7`, `AX=3`). INT 33h fn 03h returns buttons in BX:
**bit 0 = LEFT, bit 1 = RIGHT** (Ralf Brown's Interrupt List, INT 33/AX=0003h).

Therefore in every call site:

- `(button & 1) != 0` => **LEFT** button is down.
- `(button & 1) == 0` with `button != 0` => **RIGHT** (or middle) button down.
- `button == 3` => both buttons down (= FIRE; see below).

The reusable dialog runner `FUN_4f19_045d` sets
`direction = (button & 1) ? -1 : +1` (catalog `17_input_ui.md` §2.4). That is the
general rule the whole UI follows:

> **LEFT click = decrease / previous.  RIGHT click = increase / next.**

The DOC states this rule directly for dialog buttons:

> "Left-clicking and right-clicking with the mouse on a button will cause the
> amount to decrease and increase, respectively." (DOC:L1581-1582)

CAUTION - the manual contradicts itself elsewhere: the "Counter/Cycle" summary
(DOC:L1620-1624) says left=increment / right=decrease, the OPPOSITE of L1581 and
of the decompiled runner. The Sell dialog text does both within nine lines
(DOC:L935 right=incr/left=decr vs DOC:L939-944 left=incr/right=decr). **Resolve
all such conflicts in favour of the decompiled runner: LEFT=-1, RIGHT=+1.** This
is also what the in-round Power text says (right=increase L453, left=decrease
L463), so the runner and the Power/Angle text agree; only the two summary
paragraphs are wrong.

---

## TABLE A - Top control bar (always present)

Layout/x-positions built by `FUN_38b5_096e` (640 mode) / `FUN_38b5_067b`
(Simultaneous). The bar reads `Power: <n>   Angle: <n>   <name>   <weapon icon>
<weapon name> <count>` (DOC:L360, catalog 04 §5a).

| Location | LEFT click | RIGHT click | Hold-repeat? | Cite | Conf |
|---|---|---|---|---|---|
| Word **`Power`** | power -= 1 (= DOWN ARROW) | power += 1 (= UP ARROW) | **Yes** - "As long as you hold the key or button, the number will continue to increase" | DOC:L451-463 | High (DOC verbatim) |
| Word **`Angle`** | turret CCW, angle adjust (= LEFT ARROW) | turret CW (= RIGHT ARROW) | Yes (same hold rule as Power) | DOC:L469-471; symmetry w/ Power L198-200 | High for left; RIGHT=CW inferred from L198-200 "left and right button ... do the same with angle" |
| **Player name** | open **Tank Control Panel** (= key `t`) | open **Inventory Panel** (= key `i`) | n/a (one-shot) | LEFT: DOC:L212, L504-505; RIGHT: DOC:L509, L748 | High (DOC verbatim, both buttons) |
| **Weapon readout** (icon+name+count, top-right) | weapon -> **previous** (= SHIFT-TAB) | weapon -> **next** (= TAB) | n/a | DOC:L210-211, L483-488 | High (DOC verbatim) |

Notes:
- Power/Angle hold-repeat is explicit (DOC:L453-454). The port MUST implement
  press-and-hold auto-repeat on these two words, accelerating while held.
- Step size: 1 per tick on the bar (DOC:L451 "Increase the power", arrow-key
  equivalent). PAGE UP/DOWN (fast) and SHIFT/ALT (fine) are keyboard-only
  modifiers on the same value (DOC:L457-481); there is no documented mouse
  equivalent for fast/fine on the bar.
- "Angle adjust" magnitude: DOC ties Angle-word-click to the LEFT ARROW
  (turret rotate) but does not give a per-click degree on the bar; treat as the
  same increment the arrow keys use.

---

## TABLE B - The playfield (sky / ground / tanks), NO panel open

Two distinct contexts. **In the normal aim context the in-round dispatcher does
NOT treat a playfield click as aim** (aim is the Power/Angle words and arrows).

| Context | LEFT click | RIGHT click | BOTH buttons | Cite | Conf |
|---|---|---|---|---|---|
| Click **on a tank** (any tank, normal context) | Show that **tank's info box** (same as pressing its number key) | (not separately documented; see below) | n/a | DOC:L538-541 ("clicking on the tank you are interested in with the left button") | High for LEFT |
| Click **empty playfield** (normal context) | nothing documented | nothing documented | **FIRE** the selected weapon | BOTH: DOC:L201, L491-492 "clicking both buttons simultaneously while positioned over the playing area" | High |
| **Anywhere on screen** | n/a | n/a | both-buttons = FIRE (= SPACEBAR/ENTER) | DOC:L201, L491 | High |

Notes:
- FIRE = both mouse buttons at once (button mask == 3), equivalent to
  SPACEBAR/ENTER (DOC:L491). The aim used is the current Power/Angle, NOT a
  click position.
- There is **no left-drag-to-aim in the original.** Aim is Power+Angle only.
  (The port currently implements a left-drag aim - see "WHAT THE PORT IS LIKELY
  MISSING".)
- Right-click on a tank in normal context: not documented as an action here;
  the right-button-picks-nearest-tank behaviour belongs to the **Choose Target**
  sub-mode (Table E), which is entered only when firing a guided weapon.

---

## TABLE C - Status Bar cells (optional second line; `Status Bar` ON)

The hit-boxes for these cells are built by `FUN_38b5_096e` into the array at
`DAT_5f38_56ae` and following (6-word stride per cell:
`FUN_38b5_096e.c:61-103`). The 320-vs-640 branch is `FUN_38b5_096e.c:53`
(`DAT_5f38_ef3e < 0x141`, i.e. width < 321): the fuel and contact-trigger cells
exist only at >=321 px (the `ea02/ea04` columns). The cell->action wiring lives
in the un-decompiled `caseD_1e`; the actions below are the DOC's verbatim
mouse equivalents of the status-bar keys (DOC:L611-594).

| Cell | Click action (any button) | Keyboard equiv | Cite | Conf |
|---|---|---|---|---|
| **battery** icon | discharge one battery (+10 power) | `b` | DOC:L613-615 | High |
| **parachute** icon | toggle parachute deploy/passive | `p` | DOC:L559-561 | High |
| **shield** icon | select (cycle) shield type | `s` | DOC:L567-569 | High |
| **`%` energized** number (right of shield) | engage current shield | `e` | DOC:L575-577 | High |
| **guidance** icon | select (cycle) guidance system | `g` | DOC:L580-582 | High |
| **fuel** canister icon (640 only) | open **Moving Control Panel** | `f` | DOC:L585-587 | High |
| **contact trigger** icon (far right, 640 only) | enable/disable contact triggers | `-` | DOC:L588-593 | High |

Notes:
- The status bar has **no documented LEFT-vs-RIGHT distinction** - clicking the
  cell performs the single keyed action (toggle/cycle/engage). Treat any button
  the same on these cells. **[inferred]** that left==right here, supported by the
  DOC describing one action per cell with no button qualifier.
- There is no mouse way to set the parachute safety threshold from the status
  bar (DOC:L547-548); that is keyboard-only (`v` on the Tank Control Panel).

---

## TABLE D - Tank Control Panel (opened by LEFT-click on name, or key `t`)

This panel is a `4f19` modal dialog built by `FUN_27a8_0930` and run by
`FUN_4f19_045d` (`FUN_27a8_0930.c:127`). Inside it, clicks follow the dialog
runner rules; the sliders are dragged by `FUN_4f19_3ffd` (hold-while-down,
snap-to-tick: `FUN_4f19_3ffd.c:43-44`). The panel is **disabled in Simultaneous
mode** (DOC, catalog 04 §5c). Mouse targets (DOC:L619-698):

| Control in panel | Mouse action | Key | Cite | Conf |
|---|---|---|---|---|
| word **`Batteries`** | discharge one battery | `b` | DOC:L618-624 | High |
| word **`Parachute`** | toggle parachute state | `p` | DOC:L626-629 | High |
| tiny **dial** right of `Parachutes` | set safety threshold (opens number entry) | `v` | DOC:L633-635 | High |
| words **`Energy Left`** OR the **power bar** to its right | engage selected shield | `e` | DOC:L649-652 | High |
| shield **slide bar** | change (cycle) selected shield type | `s` | DOC:L667-669 | High |
| box next to word **`Triggers`** | toggle triggers | `t` | DOC:L676-678 | High |
| **slide bar** beneath word `Guidance` | choose guidance system | `g` | DOC:L685-687 | High |
| words **`Fuel Remaining`** | open Moving Control Panel | `f` | DOC:L696-698 | High |
| **Launch / Engage / Go** buttons | commit/fire (built `FUN_4f19_26c2` x4 in `FUN_27a8_0930`) | ENTER | `FUN_27a8_0930.c:51,71,90,109`; fire `:134` | High |
| outside the panel | close (Esc / click-outside cancel, runner `dialog[5]==0`) | ESC | DOC:L752; runner 17_input_ui §2.4 | High |

Slider drag note: Power and Batteries are tag-6 sliders (`FUN_27a8_0930.c:96`,
`:103`); dragging follows `FUN_4f19_3ffd` (clamp thumb to `[box+3, box-3]`, snap
to nearest tick). Left/right click on the slider TICK LABELS maps to a discrete
value via `FUN_4f19_490e` (catalog 17 §2.3).

---

## TABLE E - Choose Target sub-mode (guided weapons only) - DECOMPILED

Entered from the targeting flow `FUN_38b5_0fe1` only when the selected weapon's
class is a guided type and not Simultaneous mode (`FUN_38b5_0fe1.c:15-24`): it
calls the picker `FUN_1a69_0002`. This is the one in-round mouse path that IS
fully decompiled, and it is the user's "click on tanks" behaviour.

| Input | Action | Cite (decompile) | Cite (DOC) | Conf |
|---|---|---|---|---|
| **LEFT** click anywhere on playfield | aim at that **exact point**: store click x->`player+0x3a`, y->`player+0x3c`; clear tank-target (`+0xae=0,+0xb0=0`) | `FUN_1a69_0002.c:49,69-76` (the `(uVar4 & 1) == 0` ELSE branch = left) | DOC:L1277-1278 "click the left button anywhere on the screen ... explode there" | High (verbatim + decompiled) |
| **RIGHT** click on playfield | snap to **nearest tank within 100 px**: `FUN_2fa0_0091(x,y,100)` returns nearest tank, stored as homing target (`+0xae/+0xb0`); its base x/y -> `+0x3a/+0x3c`; beep if none | `FUN_1a69_0002.c:49-67` (the `(uVar4 & 1) == 0` TRUE branch); `FUN_2fa0_0091.c:18-30` | DOC:L1280-1281 "If you right-click on your target ... center of the base of the nearest tank" | High (verbatim + decompiled) |
| digit **`1`..`9`/`0`** | select tank by number (`FUN_1a69_02b1(key-0x31)`) | `FUN_1a69_0002.c:81-89` | DOC:L1271-1276 | High |
| click outside playfield bounds | ignored (bounds test) | `FUN_1a69_0002.c:47` (`ef42<=x<=ef3c`, `ef40<=y<=ef38`) | DOC:L1270 box | High |

> Decompiled proof of the left/right split (`FUN_1a69_0002.c:49`):
> `if ((uVar4 & 1) == 0) { ...FUN_2fa0_0091... }  else { +0x3a=x; +0x3c=y; }`
> `uVar4` is the button mask; `&1`==left. So `==0` (right) = nearest-tank,
> `else` (left) = raw point. This EXACTLY matches DOC:L1277-1281.

Note the entry trigger: DOC:L1270 says "double-click the mouse to fire" brings
up the Choose Target box. The in-round fire is documented elsewhere as
both-buttons-at-once (DOC:L201, L491). **DISCREPANCY (flagged):** "double-click"
(L1270) vs "both buttons" (L201/L491) for firing a guided weapon. The decompile
that would settle it is `caseD_1e` (fire path), which did not decompile. Treat
FIRE = both-buttons (L491 is the explicit Controls entry; L1270 is prose), and
the Choose Target box then appears for guided weapons.

---

## TABLE F - Moving Control Panel (entered via `f` / fuel icon)

Three-cell strip (left arrow, fuel button, right arrow). Drawn/hit-tested by
`FUN_3667_0004` (cells at x, x+0x13 wide 0x48, x+0x5c; result codes 0x4b=left,
1=center, 0x4d=right -> `FUN_3667_0004.c:51-58`, dispatched via jump table `:62-73`).

| Cell | Action | Key | Cite | Conf |
|---|---|---|---|---|
| **left arrow** | move tank 1 px left | LEFT ARROW | DOC:L709-731; `FUN_3667_0004.c:54-55` (code 0x4b) | High |
| **right arrow** | move tank 1 px right | RIGHT ARROW | DOC:L735-736; `FUN_3667_0004.c:57-58` (code 0x4d) | High |
| **`Fuel Left`** button (center) | finish moving, return to game | ESCAPE | DOC:L723-740; `FUN_3667_0004.c:51-52` (code 1) | High |

Any button works on these cells; no left/right distinction documented. Each
move consumes fuel (1/px on flat, more uphill).

---

## TABLE G - Inventory Panel (entered via `i` / RIGHT-click on name)

In-round runner `FUN_3014_10bd` (called by `caseD_1e`, see `_callgraph.tsv:652`).
Clicking an icon takes the item's "obvious" action (DOC:L755-775):

| Icon clicked | Action | Cite | Conf |
|---|---|---|---|
| weapon | select that weapon | DOC:L760-761 | High |
| shield | choose AND energize it (one click) | DOC:L763-765 | High |
| parachute / trigger | toggle active/passive | DOC:L767-768 | High |
| guidance | select it (cannot de-select here) | DOC:L770-772 | High |
| battery | discharge to recharge energy | DOC:L774 | High |
| fuel | go directly to Moving Control Panel | DOC:L775 | High |
| outside box | close | DOC:L752 | High |

(No left/right distinction in-round; the buy-screen inventory IS different - see
Table H.)

---

## TABLE H - Shop / Sell (between rounds, NOT in-round) - reference only

Decompiled hit handler `FUN_4755_06b5`: grid cell = `(x - base)/0x1e` by
`(y-0x18)/0xf` (`FUN_4755_06b5.c:20-34`). Button split (`FUN_4755_06b5.c:16-18`):
`local_6 = FUN_54e7_0533(); if (local_6 != 1) local_6 = 2;` so **LEFT (mask 1) =
buy/use the item** (`FUN_4755_07db`, `:42-44`); **any other button = show buyback
price** (`FUN_2ff4_00ad`, `:46`). Buy-screen item click: DOC:L781, L798.

Sell dialog `Quantity` (DOC:L935-944): right-click = +1, left-click = -1 (per the
runner rule; the manual's L939/L944 wording is internally inconsistent, see the
button-convention section - defer to runner LEFT=-1/RIGHT=+1).

---

## TABLE I - Generic dialog widgets (all `4f19` panels) - DECOMPILED

For every dialog built on the `4f19` engine (Tank Control Panel, Shop, Sell,
Inventory, options panels), the runner `FUN_4f19_045d` applies:

| Input | Action | Cite | Conf |
|---|---|---|---|
| LEFT click on a value/cycle widget | value -= step / previous item (`direction=-1`) | 17_input_ui §2.4; DOC:L1581 | High |
| RIGHT click on a value/cycle widget | value += step / next item (`direction=+1`) | 17_input_ui §2.4; DOC:L1581 | High |
| click a push-button | invoke it | 17_input_ui §2.4 | High |
| drag a slider thumb | track + snap to tick (`FUN_4f19_3ffd`) | `FUN_4f19_3ffd.c` | High |
| click a slider tick label | jump to that value (`FUN_4f19_490e`) | 17_input_ui §2.3 | Med |
| click outside (when `dialog[5]==0`) | cancel (result -2) | 17_input_ui §2.4 | High |
| drag the title/frame | move the window (`FUN_4f19_4c20`) | `FUN_4f19_4c20.c` | Med |
| Esc | cancel; Enter | default button | 17_input_ui §2.4 | High |

---

## WHAT THE PORT IS LIKELY MISSING

Read of the concurrent port `scorch/ingame.py` (read-only) shows a mouse model
that diverges from the original in specific, fixable ways. Diagnosis per item:

1. **Top-bar Power/Angle clicks are absent.** The original's primary mouse aim is
   LEFT/RIGHT click on the WORDS `Power` and `Angle` (DOC:L451-471):
   left=decrease, right=increase, **with press-and-hold auto-repeat**
   (DOC:L453-454). The port (`ingame.py:142` `MouseAim`) instead implements a
   **left-button drag from the tank to set angle**, which **does not exist in the
   original** (DOC:L198-201 sets aim via the bar words and arrows only). FIX: add
   clickable Power/Angle hit-boxes with left=-1/right=+1 and hold-repeat; the bar
   hit-rects are already built in the port (`ingame.py:43,70`).

2. **The right mouse button is essentially unused on the HUD.** The port handles
   only `e.button == 1` for the open-panel/aim path (`ingame.py:203,217`). The
   original's entire bar is left-vs-right:
   - Power/Angle: right=increase, left=decrease (Table A).
   - Weapon readout: right=next, left=previous (Table A; DOC:L483-488).
   - **Player name: RIGHT-click = open Inventory** (DOC:L509, L748) - the
     headline behaviour the user called out. The port opens the panel on
     left-click of the tank/name but appears to have **no right-click = Inventory**.
   FIX: route right-button (button==3 in pygame) distinctly on every bar cell.

3. **Tank-click semantics are wrong.** The port opens the Tank Control Panel when
   you left-click the tank body (`ingame.py:183,223`). In the original:
   - LEFT-click on the **player's NAME** (top bar) opens the Tank Control Panel
     (DOC:L212, L504).
   - LEFT-click on a **tank in the playfield** shows that **tank's info box**
     (DOC:L538-541), it does NOT open the panel.
   - RIGHT-click a tank only matters inside **Choose Target** (guided weapons),
     where it snaps to nearest tank (Table E, fully decompiled in
     `FUN_1a69_0002.c:49-67`).
   FIX: separate "click name -> panel" from "click tank body -> info box", and
   keep right-click-nearest-tank scoped to the Choose Target sub-mode.

4. **Weapon cycle is bound to the mouse WHEEL.** Port uses `MOUSEWHEEL`
   (`ingame.py:265`). The original is a 2-button DOS mouse with no wheel; weapon
   cycle is **left/right click on the weapon readout** (DOC:L210-211, L483-488):
   right=next (=TAB), left=previous (=SHIFT-TAB). FIX: bind weapon cycle to
   left/right click on the weapon readout rect; the wheel may stay as a modern
   convenience but is not faithful.

5. **FIRE = both buttons at once is likely missing.** Original fires on
   button-mask==3 (both buttons), equivalent to SPACEBAR (DOC:L201, L491). A
   left-drag-release does NOT fire in the original (and the port's `MouseAim`
   docstring at `ingame.py:145` says release does not fire - good - but the
   both-buttons-fire path needs to exist).

6. **Status-bar cell clicks** (battery/parachute/shield/%energized/guidance/fuel/
   trigger) each perform one keyed action on click (Table C). If the port renders
   a status bar, confirm all seven cells are clickable and that the
   fuel+trigger cells are gated to >=321 px width (`FUN_38b5_096e.c:53`).

7. **Choose Target left/right split** must match `FUN_1a69_0002` exactly:
   left=raw aim point, right=nearest tank within 100 px, digits=tank by number
   (Table E). This is the only in-round mouse path with ground-truth decompiled
   code; it should be matched literally.

### Single most important corrections for the user's two callouts

- **Top-bar RIGHT-click:** RIGHT-click `Power`/`Angle` = INCREASE (hold to
  repeat); RIGHT-click the weapon readout = NEXT weapon; RIGHT-click the player
  NAME = open the **Inventory Panel**. (LEFT mirrors: decrease / previous / open
  Tank Control Panel.) DOC:L451-511, L748.
- **Clicking tanks:** LEFT-click a tank in the playfield = show its **info box**
  (DOC:L540); it is NOT how you open the control panel (that is left-click on the
  NAME). The "click a tank to choose it" the user remembers is the **Choose
  Target** sub-mode for guided weapons: LEFT = aim at point, RIGHT = nearest
  tank, decompiled verbatim in `FUN_1a69_0002.c:49-76`.
