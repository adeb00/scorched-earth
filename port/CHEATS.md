# Scorched Earth v1.5 - Hidden Commands, Cheats, and Debug Inputs

Static RE result. Scope: every cheat code, debug key, hidden keyboard command, and
easter-egg input recoverable from the decompiles at
`/home/user/Scorched Earth/scorch-re/`. The binary was NOT executed.

**Headline finding:** there are **no in-game cheat KEYSTROKES** in any decompilable
handler. Every backdoor in this build is a **command-line argument** or an
**environment variable** read once at startup. Four are developer/debug facilities;
exactly one (`mayhem`) is a gameplay cheat (give-all-weapons). Two further env vars
(`FIREWALL_FATAL`, `TZ`) are a C-runtime exception toggle and timezone parsing, not
cheats. This is consistent with the documented "mayhem" / "ASGARD" lore but is now
pinned to the code.

Notation: `FUN_seg_off.c:line`. FACT = decompile-cited. INFER = reasoned, marked.
"getenv" = `FUN_1000_4c6f` (env-array walk for `NAME=`, returns value ptr -
`FUN_1000_4c6f.c`). "stricmp" = `FUN_1000_58c1` (case-folding compare -
`FUN_1000_58c1.c`). "strncmp" = `FUN_1000_581d` (`FUN_1000_581d.c`).

---

## 1. The startup parser (where the backdoors live): `FUN_33a1_001d`

`FUN_33a1_001d(argc, argv)` (`33a1:001d`) is the program init / command-line
bootstrap (FACT; `param_1` is `argc`, `param_2` is walked as `argv[i]` for
`1 <= i < argc` at `FUN_33a1_001d.c:39,46-48,58`). It does three relevant things:

1. **Env-var debug-mode select** (`FUN_33a1_001d.c:23-31`):
   ```c
   iVar2 = FUN_1000_4c6f(s_ASGARD_5f38_51aa, 0x5f38);        // getenv("ASGARD")
   if ((iVar2==0 && DX==0) ||
       strncmp(env, s_frondheim_5f38_51b1) != 0)  DAT_5f38_6e64 = 0;
   if (strncmp(env, s_ragnarok_5f38_51bb) == 0)   DAT_5f38_6e64 = 2;
   ```
2. **argv token scan** (`FUN_33a1_001d.c:39-76`): each arg is stricmp'd against
   (a) the config-option key table `DAT_5f38_6b66` (stride `0x22` words), then
   (b) the literal at `5f38:0x5202`, then (c) `nofloat`; anything else is taken
   as an alternate **config filename** (`local_8 = argv[i]`, `:71-72`).
3. Calls the cfg parser `FUN_22a5_0005(cfgname, ...)` (`:79`).

The string at `5f38:0x5202` is **`mayhem`** (see §2.1 for the byte proof).

---

## 2. Command-line arguments

### 2.1 `mayhem` - give-all-weapons cheat  (the only gameplay cheat)

- **Trigger (FACT):** pass `mayhem` as a command-line argument, e.g.
  `SCORCH.EXE mayhem`. Case-insensitive (matched via stricmp `FUN_1000_58c1`).
  Position-independent; coexists with an alternate-cfg arg.
- **Match site (FACT):** `FUN_33a1_001d.c:59-61`
  ```c
  iVar3 = FUN_1000_58c1(argv[i], 0x5202, 0x5f38);   // stricmp(arg, "mayhem")
  if (iVar3 == 0) { DAT_5f38_50f2 = 1; }
  ```
- **String proof (FACT):** the literal `mayhem\0` sits at EXE file offset 372610,
  immediately before `nofloat\0` at 372617. `nofloat` is Ghidra-symboled
  `s_nofloat_5f38_5209` (seg 5f38, off `0x5209`); `0x5209 - 7 = 0x5202`, the exact
  operand at `:59`. So `0x5202` = `mayhem`. (`strings_clean.txt:1457`;
  `grep -abo` on the EXE.)
- **Effect (FACT):** sets the global flag `DAT_5f38_50f2`. The flag is read in
  exactly ONE place, the per-tank reset `FUN_3a16_0320` (`3a16:0320`), which
  stocks the tank's inventory array (ptr at tank `+0xb2`, 2 bytes/entry):
  ```c
  // FUN_3a16_0320.c:30-38
  for (i = 1; i < DAT_5f38_1bb6 /* weapon count */; i++) {
    if (DAT_5f38_50f2 == 0 || ((u16*)&DAT_5f38_1216)[i*0x1a] == 0)
        inventory[i] = 0;          // normal: empty
    else
        inventory[i] = 99;         // MAYHEM: 99 of weapon i
  }
  ```
  When the flag is set, **every weapon whose catalog entry
  `DAT_5f38_1216[i*0x1a]` is nonzero (i.e. an enabled/real item) is stocked to 99**
  on each tank build. `inventory[0]` is set to 99 unconditionally a few lines up
  (`FUN_3a16_0320.c:29`, `*(+0xb2)[0] = 99`).
- **Scope of the cheat (FACT):** weapons/items only. Shields (tank `+0x52`
  array) are zeroed for all players immediately after
  (`FUN_3a16_0320.c:39-40`). Cash, energy/health, and fuel are NOT touched by this
  flag.
- **Write/read audit (FACT):** `DAT_5f38_50f2` is written only at
  `FUN_33a1_001d.c:61` and read only at `FUN_3a16_0320.c:32,36`
  (`grep DAT_5f38_50f2` over all decompiles -> those two files). There is no
  keystroke or menu path that sets it.

### 2.2 `nofloat` - FPU-bypass / CPU-speed flag  (not a gameplay cheat)

- **Trigger (FACT):** command-line arg `nofloat` (`FUN_33a1_001d.c:65`,
  stricmp vs `s_nofloat_5f38_5209`). Sets `DAT_5f38_1c84 = 1` (`:67`).
- **Effect (FACT):** read only in `FUN_2a4a_00c3` (`2a4a:00c3`), the CPU-speed /
  BogoMips calibration ("Getting MIPS", `strings_clean.txt:1122-1123`). With
  `nofloat` set it logs `BogoMips=...` via the debug printer and returns early
  (`FUN_2a4a_00c3.c:43-47`, `return local_a*2`); otherwise it runs the busy-loop
  calibration. INFER: skips the floating-point timing path (a 387-less / FPU
  workaround). Not a resource or gameplay cheat.
- **Audit (FACT):** `DAT_5f38_1c84` written only at `FUN_33a1_001d.c:67`, read only
  at `FUN_2a4a_00c3.c:42`.

### 2.3 Alternate config file  (documented, not hidden)

Any argv token not matching the option table / `mayhem` / `nofloat` is used as the
cfg filename (`FUN_33a1_001d.c:71-72`), replacing the default `scorch.cfg`
(`s_scorch_cfg_5f38_51c4`). This is the documented `SCORCH myconfig.cfg` feature
(`SCORCH.DOC`; `catalogs/18_fileio_strings.md:243-265`). Listed for completeness.

---

## 3. Environment variables

### 3.1 `ASGARD` / `frondheim` / `ragnarok` - debug-log mode

- **Trigger (FACT):** the environment variable **`ASGARD`** (read via getenv at
  `FUN_33a1_001d.c:23`). Its value is then compared:
  - matches/empty path involving `frondheim` -> `DAT_5f38_6e64 = 0` (log OFF),
    `FUN_33a1_001d.c:24-27`.
  - value `ragnarok` -> `DAT_5f38_6e64 = 2` (log to FILE), `:28-31`.
  INFER (from the strncmp structure): set `ASGARD=ragnarok` to enable file
  logging; `ASGARD=frondheim` (or unset) leaves it off. The exact token-to-mode
  table beyond `{0,2}` is partly obscured by the corrupted compare chain at
  `:24-25`; mode values 0 and 2 are FACT, the precise string each requires is
  INFER.
- **Effect (FACT):** `DAT_5f38_6e64` gates the debug printer `FUN_4e60_000d`
  (`4e60:000d`): `if (DAT_5f38_6e64 == 0) return;` (`FUN_4e60_000d.c:7`). Mode 2
  opens debug file `scorch.dbg` (`s_scorch_dbg_5f38_6e68`, fopen `FUN_1000_45a2`)
  and fprintf's records (`FUN_4e60_000d.c:13,25`); the non-file mode routes
  on-screen via `FUN_4e60_0181` (`:20,29`). Developer trace facility, no gameplay
  effect.
- **Audit (FACT):** `DAT_5f38_6e64` written only at `FUN_33a1_001d.c:26,30`, read
  only at `FUN_33a1_001d.c` and `FUN_4e60_000d.c:7,12,24`.

### 3.2 `DEBUG_OPT` - debug category / verbosity selector

- **Trigger (FACT):** environment variable **`DEBUG_OPT`** (`s_DEBUG_OPT_5f38_1f4d`,
  getenv at `FUN_2d0b_03c2.c:18`).
- **Effect (FACT):** `FUN_2d0b_03c2` (`2d0b:03c2`) is the debug-subsystem init. It
  opens `scorch.dbg` (`FUN_2d0b_03c2.c:13`, fopen). If `DEBUG_OPT` is unset it
  returns (`:19-21`). It strncmp's the value against a token at `5f38:0x1f57`
  (`FUN_2d0b_03c2.c:22`); on match sets `DAT_5f38_1d70 = 1` (`:24`), else passes
  the value to a category parser `FUN_2d0b_0284` (`:27`).
  - `DAT_5f38_1d70` is read in `FUN_2d0b_0148` (`2d0b:0148`), the
    per-message **category filter** (`FUN_2d0b_0148.c:17`: `if (DAT_5f38_1d70==0)`
    do the category-name lookup; `==1` => log everything). Category-name validation
    emits `Bad category %s: must start with alphabetic char`
    (`strings_clean.txt:1136`).
- **The compared token at `5f38:0x1f57` could NOT be read verbatim** (FLAG): seg
  5f38 string data is FP-encoded in the patched image, so a raw byte read at that
  offset yields ciphertext, and Ghidra rendered it as the bare offset `0x1f57`
  rather than an `s_` symbol. INFER (from the `FIREWALL_FATAL`/`ALL`/`FATAL`
  vocabulary nearby and the "log everything" effect): it is a catch-all token such
  as `ALL`. Mechanism is FACT; the literal string is unresolved. Not a gameplay
  cheat regardless.
- **Audit (FACT):** `DAT_5f38_1d70` written only at `FUN_2d0b_03c2.c:24`, read at
  `FUN_2d0b_0148.c:17` and `FUN_2d0b_03c2.c`.

### 3.3 `FIREWALL_FATAL` - make caught exceptions fatal (debug)

- **Trigger (FACT):** environment variable **`FIREWALL_FATAL`**
  (`s_FIREWALL_FATAL_5f38_1d7c`, getenv at `FUN_2d0b_0009.c:14`).
- **Effect (FACT):** `FUN_2d0b_0009` (`2d0b:0009`) is the "firewall" (exception
  guard) handler. It increments a trigger counter `DAT_5f38_1d7a` (`:11`); if the
  firewall is armed (`DAT_5f38_1d74 != 0`, `:12`) it checks `getenv("FIREWALL_FATAL")`:
  if **unset** it disarms (`DAT_5f38_1d74 = 0`, `:16`); if **set** it calls
  `FUN_1000_1563` (`:18`) - abort/terminate. Matches the strings
  `** %d firewall%s triggered!`, `### FIREWALL: Exception caught at "%s", line %ld.`
  (`strings_clean.txt:1128-1133`). Developer assertion-fatality toggle, no gameplay
  effect.

### 3.4 `TZ` - timezone (C runtime, not a cheat; listed to bound the getenv set)

- `FUN_1000_5b46` (`1000:5b46`) getenv's the var at `5f38:0xc8f4`
  (`FUN_1000_5b46.c:14`) and parses a value of the form `<3-letter zone>[+/-]<offset>
  [<3-letter DST zone>]`, defaulting the offset to `18000` seconds (= 5h = EST) when
  the value is absent/malformed (`FUN_1000_5b46.c:24-28`). Two zone names are stored
  (`DAT_5f38_c8e6`, `DAT_5f38_c8ea`). INFER (high confidence): this is the Borland
  C++ runtime `TZ` parser (`EST5EDT`-style); the strings `EST`/`EDT`/`DST`/`DST2`
  appear in `catalogs/config_keys.txt:31-39`. Called only from other seg-1000
  runtime functions (`FUN_1000_3d28`, `FUN_1000_3bfb`). Not game logic.

**This is the complete getenv set.** `grep FUN_1000_4c6f` over all decompiles
returns exactly four call sites: `ASGARD` (§3.1), `DEBUG_OPT` (§3.2),
`FIREWALL_FATAL` (§3.3), and `TZ` (§3.4). No `getenv("CHEAT")`, no money/god env var.

---

## 4. In-game keys: why there is no keystroke cheat

The task's pointer to `caseD_6.c` as "the in-game key dispatcher" is **wrong**
(verified): `caseD_6.c` has zero `case` labels; its symbol is
`switchD_4000:f424::caseD_6` and its body is FP-decoded seg-5f38 string data
mis-disassembled as code (Ghidra "bad instruction data" banner;
`caseD_6.c:1-31`). It is the corrupt drag-handler residue the input catalog already
flags (`catalogs/17_input_ui.md:291,296-300`). `caseD_0.c` is a 13-line stub.

The real in-round input model (FACT, cross-checked against
`catalogs/17_input_ui.md` and the call graph):

- Keys are read through the far-ptr `DAT_5f38_6ff6 -> FUN_31e6_03ab` (getkey), but
  **command dispatch is not a monolithic switch.** The in-game commands
  (`t` = Tank Control Panel, `i` = Inventory, Esc = System Menu, digits = target,
  Tab = next weapon, Enter/Space = fire) are **dialog-widget ACCELERATORS** handled
  inside the modal dialog runner `FUN_4f19_045d` (`4f19:045d`): it scans each
  widget's accelerator byte `+0xc`, matches Enter to the default button, and treats
  Esc / click-outside as cancel (`catalogs/17_input_ui.md:240-281`). There is no
  character-accumulation-against-a-literal anywhere in that runner.
- The Tank Control Panel is opened per eligible human tank by `FUN_33a1_0f25`
  (`33a1:0f25`, sets modal ctx `DAT_5f38_5108=1`, calls builder `FUN_27a8_0930`),
  driven by the round loop `FUN_33a1_05ee`. The panel is a normal dialog; no hidden
  accelerator beyond Launch/Engage/Go/weapon/guidance/shields/power/batteries
  (`catalogs/17_input_ui.md:318`).
- `FUN_21b5_0003` (`21b5:0003`), reachable through the player-type vtable
  (`(tank+0x22)*0x10 + 0x26a`, `FUN_21b5_0003.c:60-61`), is an aim/auto-fire
  executor: it drives angle `+0x34` / power `+0x32` toward the stored target and
  fires (`FUN_4912_0ad4`). It only **drains** the key buffer to detect abort
  (`FUN_31e6_0220`; `DAT_5f38_e1e2` / `DAT_5f38_50f6` sentinels) and it
  **decrements** inventory on fire (`FUN_21b5_0003.c:54-56`, `*piVar1 += -1`) - the
  opposite of a grant. No key-to-resource branch.

**BOUNDED GAP (FACT):** the CPU/turn entry at `38b5:0000` (referred to as
`caseD_1e` in `FLOW.md`/`COVERAGE.md`) has **no standalone decompiled body**
(`FUN_38b5_0000.c` does not exist; Ghidra split the segment into the
`FUN_38b5_0447..15a0` aim/geometry fragments). I therefore cannot read its case
labels directly. It is bounded indirectly: its callees in
`decompiles/_callgraph.tsv` are all aim/target/draw/fire/cursor/dialog helpers plus
the Auto-Defense (`FUN_2fa0_041d`) and Inventory (`FUN_3014_10bd`) panels - none is
a cash/energy/give-all function, and the give-all `FUN_3a16_0320` is called only
from init `FUN_33a1_001d`, never from any dispatcher. To 100% close this, the
`38b5:0000` jump table must be re-disassembled (out of scope for these `.c` files).

---

## 5. What was searched and NOT found (bounded absence)

- **No typed cheat phrase** (character buffer compared to a fixed string) anywhere
  in the round / input / aim / init paths. Every fixed-string compare in those
  paths is one of: the four startup tokens (§1-3); the cfg parser's yes/no and
  enum-value matches (`FUN_22a5_0005.c:48-110`, stricmp vs option table
  `DAT_5f38_6b66` and boolean strings `DAT_5f38_20c8/20cc`); the `.mtn` mountain
  filename match in `find_mtn_file` (`FUN_3c44_0676.c:49`); and a player **name**
  comparison `tank+0xb6` vs `+0xb8` (`FUN_3014_1b47.c:22`, team/dup grouping). None
  is a cheat.
- **No direct cash-grant** key or menu item. Player cash (long `DAT_5f38_20bc/20be`,
  label `Cash` `strings_clean.txt:1238`) is only READ for display (`%ld` via
  `FUN_1000_5754`) in shop/sell/rankings. No code writes a large constant to it.
- **No god-mode / invulnerability / health-set, no kill-all, no skip-level / win,
  no RNG/wind/gravity-altering input.** (`Mass Kill` exists but is a documented
  System-Menu item - `strings_clean.txt:1324,1353` - that kills everyone including
  you; not a cheat.)
- **No `god`/`nuke`/`cash`/`win`/`kill` cheat string.** "Nuke"/"Baby Nuke" are
  weapon names (`strings_clean.txt:1165-1166`); "Mass Kill" is the menu item above.
  Grep for those words finds only those legitimate uses.
- **The name table** (`Bob, Ralph, ... Saddam, Cleopatra, Guineverre, Madonna ...`,
  `strings_clean.txt:1468-1528`) is the random computer-player **name pool**, not
  cheat codes (consumed by player setup). Author/quote strings
  (`Wendell Hicken`, the war-quote block `strings_clean.txt:1550-1591`) are
  credits/flavor, not codes.
- **`761295520`** (`strings_clean.txt:1699`, adjacent to `AHEAD`) and **`AHEAD`**
  (`s_AHEAD_5f38_bd70`, used in a 5-byte compare loop at `FUN_5a21_0003.c:325-340`
  inside the Save/Restore file dialog) are part of save-file / list handling, not a
  gameplay cheat. INFER. Bounded, not chased further.

---

## 6. Wiring into the Python port

Targets are concrete files in `scorch-py/`.

| Backdoor | Port hook |
|---|---|
| **`mayhem` (give-all)** | Add a `mayhem` flag. Parse it in `scorch/main.py` (already reads `sys.argv` at `scorch/main.py:303`) into `Config` (`scorch/config.py`, the `Config` dataclass; keep it a runtime field like the `__post_init__` non-cfg fields at `scorch/config.py:83-90`, NOT a persisted cfg key). Apply it in `scorch/objects.py:104`, where each tank does `self.inventory = [0] * weapons.NUM_ITEMS` - this is the exact mirror of `FUN_3a16_0320`. When the flag is set, fill enabled item slots with `99` (mirror the `DAT_5f38_1216[i*0x1a] != 0` "is real item" guard using `weapons`' item table; set index 0 to 99 unconditionally). Do NOT touch shields/cash/fuel (matches `FUN_3a16_0320.c:39-40`). |
| **`nofloat`** | No-op in Python (there is no 387 timing path / BogoMips loop to skip). Optionally accept and ignore the arg in `scorch/main.py` so the original command line still launches. |
| **alt cfg file** | If the port supports a cfg path, accept a non-flag argv token as the path in `scorch/main.py` and pass it to `Config.load` (`scorch/config.py:120`), replacing the default `scorch.cfg`. |
| **`ASGARD`/`DEBUG_OPT`/`FIREWALL_FATAL` (debug)** | Optional. Map to a verbose-logging switch (env var or `--debug`) writing to a `scorch.dbg`-equivalent; gate log output on it. No gameplay effect, low priority. |
| **`TZ`** | Ignore. C-runtime artifact, irrelevant to the port. |

INFER on faithfulness: `mayhem` is the only one a player would notice. If the port
aims for behavioral parity, implement `mayhem` exactly (99 of every enabled item,
weapons-only); the rest are developer plumbing and can be stubbed.
