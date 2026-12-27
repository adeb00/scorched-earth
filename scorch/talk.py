"""Talking Tanks: attack/die taunts + end-of-game war quotes (talk.cpp, seg 2144;
war-quote display FUN_269a_0001 / picker FUN_3bf3_000b).

Ground truth (catalog 06_messages_world.md s.1, catalog 18 s.10; the talk files
1.5/TALK1.CFG + 1.5/TALK2.CFG read in full):

  File format (06:21-30, authoritative from the files): plain ASCII, ONE taunt
  per line, CRLF-terminated.  No section/key/header/comment syntax INSIDE a talk
  file (the `;`-comment convention is scorch.cfg-only, 06:73).  Two rules the DOC
  states (SCORCH.DOC:L2102-2104) and a reimplementation MUST honor:
    * duplicate lines bias the draw: a line appearing N times is N times as
      likely (so DO NOT de-duplicate),
    * a blank line is a valid entry meaning "say nothing" (so DO NOT strip
      interior blanks; a drawn blank shows no bubble).
  The shipped files: TALK1.CFG = 54 attack lines, TALK2.CFG = 60 die lines, each
  with a trailing CRLF (verified `od -c`), and no intentional blank line.

  Categories (06:38-45): exactly two in v1.5, attack (ATTACK_COMMENTS ->
  talk1.cfg) and die (DIE_COMMENTS -> talk2.cfg).  The files are interchangeable;
  only the cfg slot pointing at a file decides attack-vs-die.

  Gate TALKING_TANKS (06:76, SCORCH.DOC:L2079-2085): OFF = no taunts;
  COMPUTERS = AI tanks only; ALL = every tank.  Human = Tank.ai_class == 0
  (constants.AI_HUMAN; objects.Tank.ai_class).

  Probability (06:77, SCORCH.DOC:L2095-2097/L2110): before a tank FIRES, roll
  0..99; if < TALK_PROBABILITY draw one uniform-random ATTACK line and flash it.
  On death, draw one uniform-random DIE line (same TALKING_TANKS gate).

  TALK_DELAY (06:65 FLAG): present in the binary (parse key strings:56270,
  writer strings:56732) but UNDOCUMENTED -- no menu label, no DOC entry.  The
  catalog's non-load-bearing inference is "on-screen taunt duration, same tick
  units as FIRE_DELAY/FALLING_DELAY".  Treated here as a tunable: the bubble's
  on-screen lifetime in FRAMES (port runs physics at 60fps, constants.DT).  The
  exact unit is BLOCKED until the taunt-display dispatch (FUN_2144_04bd) is read;
  do not treat the frame interpretation as byte-derived.

  War quotes (catalog 18 s.10, FUN_3bf3_000b picks rand%15 from a 15-entry
  {text,author} table at 5f38:0x5864; FUN_269a_0001 splits the text on '\n' into
  up to 3 centered lines and prints text + author).  These are a between-screen
  flavor element shown by the title/game-over routine FUN_33a1_054a, NOT a taunt
  category -- they MUST NOT be fed through the talk pool (catalog 18:777-779).
  WAR_QUOTES below is the verbatim 15-entry table recovered from the strings dump
  (strings:5b659-5bc4e); the multi-line source text is joined with a space here
  (the engine's '\n' split is display wrapping, not separate quotes).
"""
import os

from . import constants as C
from .rng import rng as global_rng


# ---------------------------------------------------------------------------
# War-quote table (FACT: verbatim from /tmp/scorch15/strings_all.txt, the 15
# {text, author} pairs at strings:5b659-5bc4e; table base 5f38:0x5864, 0xf=15
# entries, catalog 18 s.10).  Multi-line quote bodies are joined with a single
# space (FUN_269a_0001 splits on '\n' only to wrap for display).
# ---------------------------------------------------------------------------
WAR_QUOTES = [
    ("There's many a boy here today who looks on war as all glory, "
     "but, boys, it is all hell.", "Gen. William T. Sherman"),
    ("The essence of war is violence.  Moderation in war is imbecility.",
     "Fisher"),
    ("War is the science of destruction.", "John Abbott"),
    ("Providence is always on the side of the big battalions.", "Sevigne"),
    ("War is a matter of vital importance to the State; the province of "
     "life or death; the road to survival or ruin.  It is mandatory that "
     "it be throughly studied.", "Sun Tzu"),
    ("War should be the only study of a prince.  He should consider "
     "peace only as a breathing-time, which gives him leisure to "
     "contrive, and furnishes as ability to execute, military plans.",
     "Macchiavelli"),
    ("Not with dreams but with blood and iron, "
     "Shall a nation be moulded at last.", "Swinburne"),
    ("No one can guarantee success in war, but only deserve it.",
     "Winston Churchill"),
    ("The grim fact is that we prepare for war like precocious giants "
     "and for peace like retarded pygmies.", "Lester Pearson"),
    ("We cannot live by power, and a culture that seeks to live "
     "by it becomes brutal and sterile.  But we can die without it.",
     "Max Lerner"),
    ("No man is wise enough, nor good enough to be trusted with "
     "unlimited power.", "Charles Colton"),
    ("Nothing good ever comes of violence.", "Martin Luther"),
    ("Give me the money that has been spent in war, and ... I will "
     "clothe every man, woman and child in attire of which kings and "
     "queens would be proud.", "Henry Richard"),
    ("That mad game the world so loves to play.", "Jonathon Swift"),
    ("Nearly all men can stand adversity, but if you want to test a man's "
     "character, give him power.", "Abraham Lincoln"),
]


# ---------------------------------------------------------------------------
# Talk-file loading (FUN_2144_0110 generic line-array loader / FUN_2144_02c7
# loads both files).  Two-pass loader semantics: keep blanks, keep duplicates.
# ---------------------------------------------------------------------------
class TalkConfig:
    """The loaded taunt pools + the live talk settings pulled from the Config.

    attack / die are line LISTS (not sets): blanks and duplicates are preserved
    because duplication is the weighting mechanism and a blank is the "say
    nothing" entry (catalog 06:30/72).
    """

    __slots__ = ("attack", "die", "talking", "probability", "delay")

    def __init__(self, attack, die, cfg):
        self.attack = attack                       # ATTACK_COMMENTS pool (talk1.cfg)
        self.die = die                             # DIE_COMMENTS pool   (talk2.cfg)
        self.talking = str(cfg.TALKING_TANKS).upper()   # OFF / COMPUTERS / ALL
        self.probability = int(cfg.TALK_PROBABILITY)    # 0..100
        self.delay = int(cfg.TALK_DELAY)                # on-screen lifetime (frames)


def _parse(raw):
    """Split a talk-file's raw text into the taunt pool.

    Liberal terminator handling (catalog 06:70): normalize CRLF and bare CR to
    LF, then split on LF.  The shipped files end with a trailing terminator
    (verified `od -c`), which yields one empty trailing element -- that single
    element is the file's end, not a "say nothing" entry, so it is dropped.
    INTERIOR blank lines are kept (06:30): a blank is a valid taunt meaning the
    tank says nothing that draw.  Duplicates are kept (06:72): duplication is the
    frequency-weighting mechanism.
    """
    text = raw.replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    if lines and lines[-1] == "":
        lines.pop()                                # drop the final-terminator artifact only
    return lines


def _read(path):
    """Read a talk file as bytes and decode as latin-1.

    DOS text files are single-byte; latin-1 is the byte-faithful 1:1 decode (no
    UnicodeDecodeError on stray high bytes) -- the talk content is plain ASCII
    but latin-1 keeps any 8-bit char a user added to their own talk file.
    Returns "" if the file is absent (the engine simply has no taunts then).
    """
    try:
        with open(path, "rb") as fh:
            return fh.read().decode("latin-1")
    except OSError:
        return ""


def load(attack_path, die_path, cfg):
    """Load the attack + die taunt pools (FUN_2144_02c7) and snapshot the talk
    settings from `cfg`.  Returns a TalkConfig.  A missing file yields an empty
    pool for that category (no taunts), not an error.
    """
    attack = _parse(_read(attack_path))
    die = _parse(_read(die_path))
    return TalkConfig(attack, die, cfg)


def _resolve(base_dir, name):
    """Resolve a talk filename against base_dir case-INSENSITIVELY.

    The engine ran on DOS (case-insensitive FAT): the default cfg ships
    ATTACK_COMMENTS=talk1.cfg / DIE_COMMENTS=talk2.cfg (lowercase) while the data
    files ship as TALK1.CFG / TALK2.CFG (uppercase).  On a case-sensitive host
    (Linux) a literal join misses the file and the pool loads empty.  Match DOS
    semantics: try the literal path, then fall back to a case-insensitive scan of
    base_dir.  Returns the literal join when nothing matches (load() then yields
    an empty pool, the same as a genuinely absent file)."""
    literal = os.path.join(base_dir, name)
    if os.path.exists(literal):
        return literal
    try:
        lower = name.lower()
        for entry in os.listdir(base_dir):
            if entry.lower() == lower:
                return os.path.join(base_dir, entry)
    except OSError:
        pass
    return literal


def load_from_config(cfg, base_dir):
    """Convenience: resolve ATTACK_COMMENTS / DIE_COMMENTS filenames against
    `base_dir` (the directory the talk files ship in, e.g. the 1.5/ data dir),
    then load.  Filenames in the cfg are bare ("talk1.cfg"); the engine opens
    them relative to the game data directory, case-insensitively (see _resolve).
    A file that is not there comes from the copy of the v1.5 files in this package.
    """
    def find(name):
        path = _resolve(base_dir, name)
        return path if os.path.exists(path) else _resolve(os.path.dirname(__file__), name)
    return load(find(cfg.ATTACK_COMMENTS), find(cfg.DIE_COMMENTS), cfg)


# ---------------------------------------------------------------------------
# Gate + draws
# ---------------------------------------------------------------------------
def talks(tank, cfg):
    """TALKING_TANKS gate (catalog 06:76).  OFF -> never; COMPUTERS -> AI tanks
    only (ai_class != AI_HUMAN); ALL -> every tank."""
    mode = cfg.talking
    if mode == "ALL":
        return True
    if mode == "COMPUTERS":
        return tank.ai_class != C.AI_HUMAN
    return False                                   # OFF (and any unknown token)


def _draw(pool, rng):
    """Uniform-random line from a pool (FUN_2144_00c9: rand % count, index the
    far-ptr array).  Returns None for an empty pool; returns the drawn line
    verbatim otherwise -- including an empty string when a blank line is drawn
    (the roll "succeeded" but the tank says nothing, catalog 06:79)."""
    if not pool:
        return None
    return pool[rng.pick(len(pool))]


def maybe_attack_taunt(tank, cfg, rng=None):
    """Pre-fire attack taunt (catalog 06:77).  Returns a taunt string if this
    tank talks AND the probability roll passes, else None.

    Gate then roll: TALKING_TANKS must apply to this tank, then roll 0..99 and
    talk iff < TALK_PROBABILITY.  A drawn blank line returns "" (a successful
    roll that shows no bubble) -- distinct from None (did not talk).
    """
    rng = rng or global_rng
    if not talks(tank, cfg):
        return None
    if rng.pick(100) >= cfg.probability:           # roll 0..99 < TALK_PROBABILITY
        return None
    return _draw(cfg.attack, rng)


def die_taunt(tank, cfg, rng=None):
    """Death taunt (catalog 06:78).  Returns a die-pool line when the tank is
    destroyed, subject to the SAME gate-then-roll as the attack taunt.

    The die driver FUN_2144_0315 (talk2.cfg pool) and the attack driver
    FUN_2144_0361 (talk1.cfg pool) read SEPARATE pools but call the SAME display
    function FUN_2144_04bd, and the TALK_PROBABILITY roll lives there
    (FUN_2144_04bd.c:12-13: `5118!=0 && 511a!=0 && 50f0==0 && rand(100) < 511a`).
    So the death taunt IS probability-gated, exactly like the attack taunt.  A
    prior port note guessed it was not (an unverified DOC-scope reading); reading
    FUN_2144_0315 -> FUN_2144_04bd resolved that against the guess.  Fixed
    2026-06-25.  (FAST_COMPUTERS speech suppression, the 50f0==0 term, is still
    unported on BOTH paths -- a separate lower-severity gap.)
    """
    rng = rng or global_rng
    if not talks(tank, cfg):
        return None
    if rng.pick(100) >= cfg.probability:           # FUN_2144_04bd.c:13 shared roll
        return None
    return _draw(cfg.die, rng)


def war_quote(rng=None):
    """End-of-game war quote (FUN_3bf3_000b picker + FUN_269a_0001 display).
    Returns (text, author) drawn uniformly from the 15-entry table.  FACT: the
    table text is verbatim from the binary (strings:5b659-5bc4e); not
    reconstructed.  Display splits `text` for centering (see WAR_QUOTES note)."""
    rng = rng or global_rng
    return WAR_QUOTES[rng.pick(len(WAR_QUOTES))]


# ---------------------------------------------------------------------------
# Display model: a single active speech bubble parked on the GameState for the
# renderer to draw over the firing/dying tank, expiring after TALK_DELAY frames.
#
# Mirrors the existing effect-animation convention in game.py (explosions/beams
# carry an integer `frame` advanced once per _animate_effects call).  One bubble
# at a time is sufficient for SEQUENTIAL (one shooter) and is the simplest
# faithful model; SIMULTANEOUS could show several at once -- see the hook notes.
# ---------------------------------------------------------------------------
def set_speech(state, tank, text, cfg=None):
    """Park a speech bubble {tank, text, until_frame} on state.speech.

    `until_frame` is an absolute frame index = state._speech_frame + delay, where
    delay is TALK_DELAY frames (cfg.delay if a TalkConfig is passed, else the
    Config's TALK_DELAY, else a sane default).  A None/empty `text` clears any
    bubble (a drawn blank taunt shows nothing, catalog 06:79).
    """
    if not text:
        state.speech = None
        return
    if not hasattr(state, "_speech_frame"):
        state._speech_frame = 0
    if cfg is not None and hasattr(cfg, "delay"):
        delay = cfg.delay
    elif cfg is not None:
        delay = int(getattr(cfg, "TALK_DELAY", 50))
    else:
        delay = int(getattr(getattr(state, "cfg", None), "TALK_DELAY", 50))
    delay = max(1, int(delay))
    state.speech = {"tank": tank, "text": text,
                    "until_frame": state._speech_frame + delay}


def tick(state, dt):
    """Advance the speech-bubble clock by `dt` seconds and expire the bubble when
    its TALK_DELAY frames have elapsed.  Frame advance = dt / DT (physics runs at
    1/DT = 60fps), accumulated so sub-frame dt does not stall the timer.  Drops a
    bubble whose tank has since died (the wreck should not keep talking)."""
    if not hasattr(state, "_speech_frame"):
        state._speech_frame = 0
    state._speech_frame += dt / C.DT
    sp = getattr(state, "speech", None)
    if sp is None:
        return
    if state._speech_frame >= sp["until_frame"]:
        state.speech = None
