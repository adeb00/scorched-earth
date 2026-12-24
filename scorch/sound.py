"""PC-speaker sound emulation for the Scorched Earth port.

GROUND TRUTH (scorch-re/catalogs/19_sound_runtime.md + the caller decompiles in
scorch-re/decompiles/FUN_*.c):
  The original drives the IBM PC speaker via the 8253/8254 PIT.  The canonical
  tone primitive is FUN_5571_0007(freq, dur) (seg 0x5571, the dedicated SOUND
  module): a *gated one-shot square-wave tone*.  Mechanism (catalog 19 s.1.1):
    out(0x43, 0xb6)              # PIT command: channel 2, lo/hi, MODE 3 (square)
    out(0x42, lo); out(0x42, hi) # ch2 reload = divisor
    out(0x61, x | 3)             # speaker gate ON  -> tone sounds
    out(0x61, x & 0xfc)          # speaker gate OFF -> silence
  divisor = 1193181 / freqHz (PIT input clock 0x1234dd; catalog 19 s.1.1).  Mode
  3 = SQUARE WAVE in hardware, so the faithful waveform is a square wave -- this
  module synthesises that with numpy and plays it through pygame.mixer.

  FUN_5571_0007 body (catalog 19 s.1.3): `if (DAT_5f38_ef46 == 0) return;` then
  a281(freq) tone-on, 9af6(dur) busy-wait, 0168() tone-off.  DAT_5f38_ef46 is the
  master SOUND gate (0 = silent); `beep` below is the one-to-one analog.

  Frequency clamp (FACT): FUN_1000_a281 skips freq <= 0x12 (18); FUN_5571_0111
  clamps freq < 0x13 (19) up to 19.  Below ~19 Hz the original emits nothing
  audible, so synthesis drops freq < MIN_FREQ_HZ rather than making sub-audio.

PER-EVENT TONES -- RECOVERED FROM THE CALLER DECOMPILES (this is the new work).
  Catalog 19 s.1.7 declined to map events (it scopes only the primitives and
  says the per-event triggers are game logic in other catalogs).  The freq/dur
  below were read directly from the caller bodies in scorch-re/decompiles/.
  FACT == the literal (freq,dur) is present in the decompile; cites are file:line.

  | event           | original tone (freq Hz, dur is a PIT-tick unit)     | cite (decompile)              |
  |-----------------|-----------------------------------------------------|-------------------------------|
  | ui_beep         | 0007(200, 0x28)  steady 200 Hz                      | FUN_1a69_0002.c:58 (+~25 more)|
  | fire/launch     | a281 stepped UP for(i=0;i<100;i+=0xf): 0,15..90 Hz  | FUN_2a4a_02f2.c:39-43         |
  | explosion(big)  | a281 ALTERNATING 100/200 Hz (grow + flash loop)     | FUN_4d1e_03e3.c:30,44-49      |
  | explosion(std)  | a281() -- freq arg DROPPED by Ghidra (BLOCKED); same| FUN_4d1e_015a.c:34,46,60,63   |
  |                 |   loop shape as _03e3, so 100/200 by sibling x-ref  |   (freq = INTERP, not FACT)   |
  | nuke            | a281() -- freq arg DROPPED (BLOCKED); 100/200 x-ref  | FUN_3770_041d.c:39,48,51      |
  | plasma          | 0007(i*1000,10) UP then 0007((10-i)*1000,10) DOWN    | FUN_3f76_03bd.c:18,22         |
  | shield_collapse | 51x 0007(f,0x14) f=6000 step -100 -> ~4900, then    | FUN_4191_0034.c:41-46         |
  |                 |   0007(1000,10)   (descending sweep + thud)         |                               |
  | shield_deploy   | 51x 0007(f,0x14) f=1000 step +100 -> ~6000  (UP)    | FUN_4191_0455.c:58-62         |
  | battery         | 0007(100,0xf),0007(200,10),0007(100,0x14) arpeggio  | FUN_3a16_0f44.c:17-21         |
  | parachute       | 0007(2000,0x1e)  steady 2000 Hz                     | FUN_2975_048c.c:165           |
  | dirt_settle     | 0007(0x1e,0)=30 Hz per drop, 0007(0x14,5)=20 settle | FUN_3667_06d1.c:39,52         |
  | death           | 20 Hz rumble 0007(0x14,0) x N + debris ticks        | FUN_3ef5_029a.c:54-77,96      |
  | teleport        | a281(rand%100*100+1000) random 1000..10900 Hz x100  | FUN_262c_013e.c:19            |
  | turn/confirm    | 0007(0x14,100)  steady 20 Hz (next-player/select)   | FUN_38b5_13c0.c:30; _145b.c:27|
  | lightning       | a281(2000)  steady 2000 Hz strike                   | FUN_480f_0219.c:20            |
  | victory         | 5571_0111 sweep UP 5000->15000 Hz (divide variant)  | FUN_352c_00c9.c:90-119        |
  | shield_hit      | NO original tone -- shield ABSORB path is SILENT     | FUN_4191_0034.c (no 5571 call |
  |                 |   (only collapse makes sound); port-added blip      |   on the absorb branch)       |
  | bounce          | 0007() in restitution branch -- freq arg DROPPED     | FUN_2a4a_0b1f.c (BLOCKED)     |
  | fizzle/mirv     | 0007() one tick -- freq arg DROPPED (BLOCKED)        | FUN_35d5_041b.c:29           |

  FLY_SOUND (continuous in-flight whine), recovered byte-exact:
  | VEL (cfg==1) | a281(|v|): pitch = sqrt(vx^2+vy^2)            | FUN_2a4a_0b1f.c:~ (5146==1)   |
  | POS (cfg==2) | a281((launch_y - y)*8 + 1000, floored at 50) | FUN_2a4a_1349.c:163 (5146==2) |
  DAT_5f38_5146 is the FLY_SOUND gate; 1=VEL, 2=POS (catalog 19 s.1.4 / s.1.7).

DURATION CALIBRATION (NOT byte-pinned -- labelled RECONSTRUCTED):
  The `dur` argument is a PIT-tick budget consumed by the busy-wait FUN_1000_9af6,
  NOT milliseconds.  Its absolute wall-clock length depends on the MIPS-adaptive
  tick (catalog 19 s.1.5) which is a measured runtime quantity, not statically
  determinable -- it is the BLOCKED value.  This port keeps the FREQUENCIES and
  the SHAPE (sweep direction, alternation, step sign, ordering) byte-exact and
  picks watchable millisecond durations whose RELATIVE order matches the dur
  units (0x28>0x1e>0x14>0xf).  Each reconstructed ms is marked RECON below.

The original also has a software-toggle square (FUN_5571_0033), a noise effect
(FUN_5571_0067), and a smooth glide (FUN_5571_00c8) reached via fn-pointer
dispatch (catalog 19 s.1.3); none has a static caller in the decompiles.  Stepped
multi-blip events (fire, shield sweeps, arpeggios, alternating rumbles) are built
here as a SEQUENCE of discrete square blips -- which is exactly what the original
does (it reprograms a281/0007 per step), not a continuous chirp.

This module imports with NO audio device.  pygame.mixer is initialised lazily on
the first play; if the device or numpy is unavailable, every call degrades to a
silent no-op (audio is never load-bearing for game state).
"""
import math

# numpy is the project's tone generator (per the brief).  Guard the import so a
# headless box with no numpy still imports this module and runs silently.
try:
    import numpy as _np
except Exception:                               # pragma: no cover - env without numpy
    _np = None

try:
    import pygame as _pygame
except Exception:                               # pragma: no cover - env without pygame
    _pygame = None


SAMPLE_RATE = 44100
CHANNELS = 2                                     # mixer default is stereo; match it
AMPLITUDE = 0.28                                 # square waves are loud; keep headroom
MIN_FREQ_HZ = 19                                 # FUN_1000_a281/0111 clamp (catalog 19 s.1.3)
MAX_FREQ_HZ = 12000                              # keep tones in a sane speaker-ish band

UI_BEEP_HZ = 200                                 # FUN_5571_0007(200, 0x28) -- FACT
UI_BEEP_MS = 64                                  # 0x28 dur -> RECON ms (see header)


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


class _Sfx:
    """Module-level singleton (`sfx`).  Square-wave PC-speaker emulation.

    Gating: `enabled` is the SOUND master gate (DAT_5f38_ef46 analog); `fly_mode`
    mirrors cfg.FLY_SOUND.  Both are also accepted per-call so a caller can read
    cfg.SOUND / cfg.FLY_SOUND at the site and pass it in, exactly as the brief
    requires.
    """

    def __init__(self):
        self.enabled = True                      # SOUND on/off (set from cfg.SOUND)
        self.recorder = None                     # callable(event, kw): capture, do not play
        self._ready = False                      # mixer init attempted + ok
        self._init_failed = False                # init attempted + failed (don't retry)
        self._tone_cache = {}                    # (freq_int, ms_int) -> pygame.Sound
        self._sweep_cache = {}                   # (f0, f1, ms) -> pygame.Sound
        self._seq_cache = {}                     # (tones tuple) -> pygame.Sound

        # Flight-tone state (continuous looped whine).
        self.fly_mode = "OFF"                    # cfg.FLY_SOUND: OFF / POS / VEL
        self.field_height = 480                  # set by the game once per round
        self._fly_channel = None                 # pygame.Channel playing the loop
        self._fly_sound = None                   # currently-looped pygame.Sound
        self._fly_freq = 0                       # last freq the loop was set to
        self._fly_launch_y = None                # launch y for POS pitch (DAT_5f38_ce96)

    # ---- lazy mixer init (FUN_5571_0007 has no init; pygame needs one) -------
    def init(self):
        """Initialise pygame.mixer if possible.  Idempotent; safe to call before
        any device exists.  Returns True when audio is usable.

        Degrades gracefully: if pygame/numpy is missing or the mixer cannot open
        (no device, dummy driver that rejects init), it records the failure and
        every later call is a silent no-op.  Never raises."""
        if self._ready:
            return True
        if self._init_failed or _pygame is None or _np is None:
            return False
        try:
            if _pygame.mixer.get_init() is None:
                _pygame.mixer.init(frequency=SAMPLE_RATE, size=-16,
                                   channels=CHANNELS)
            got = _pygame.mixer.get_init()
            if got is None:
                self._init_failed = True
                return False
            # honour whatever the mixer actually opened (driver may coerce these)
            self._mix_rate = got[0]
            self._mix_channels = got[2]
            self._ready = True
            return True
        except Exception:
            # pygame.error / SDL "No available audio device".  Mixer unusable;
            # do not retry (init is cheap to gate but error spam is not useful).
            self._init_failed = True
            return False

    # ---- square-wave synthesis (numpy) --------------------------------------
    def _square_wave(self, freq, n, rate, f_end=None):
        """Return an n-sample float array in [-1,1] for a square tone (or a
        linear-chirp sweep freq -> f_end).  No envelope/stacking; helper for the
        builders below so a multi-blip sequence shares one fade scheme."""
        t = _np.arange(n, dtype=_np.float64) / rate
        if f_end is None or f_end == freq:
            phase = 2.0 * math.pi * freq * t
        else:
            dur_s = n / float(rate)
            k = (f_end - freq) / dur_s if dur_s > 0 else 0.0
            phase = 2.0 * math.pi * (freq * t + 0.5 * k * t * t)
        return _np.sign(_np.sin(phase))          # square: +/-1

    def _envelope(self, wave, n, rate):
        """3 ms linear fade in/out to kill the click at gate on/off."""
        fade = max(1, int(rate * 0.003))
        if n > 2 * fade:
            env = _np.ones(n)
            env[:fade] = _np.linspace(0.0, 1.0, fade)
            env[-fade:] = _np.linspace(1.0, 0.0, fade)
            wave = wave * env
        return wave

    def _finish(self, wave, n):
        """Apply amplitude, int16, stereo-stack, contiguous-ify."""
        samples = _np.int16(wave * AMPLITUDE * 32767)
        ch = getattr(self, "_mix_channels", CHANNELS)
        if ch == 2:
            samples = _np.column_stack((samples, samples))
        return _np.ascontiguousarray(samples)

    def _square_array(self, freq, ms, f_end=None):
        """int16 sample array for a square tone (or sweep when f_end is given) of
        `ms` milliseconds.  Stereo if the mixer opened stereo."""
        rate = getattr(self, "_mix_rate", SAMPLE_RATE)
        n = max(1, int(rate * ms / 1000.0))
        wave = self._envelope(self._square_wave(freq, n, rate, f_end), n, rate)
        return self._finish(wave, n)

    def _seq_array(self, tones):
        """int16 sample array for a SEQUENCE of square blips played back-to-back.

        `tones` is a tuple of (freq_hz, ms[, f_end_hz]) triples -- the faithful
        analog of the original reprogramming a281/0007 once per step.  Sub-19 Hz
        blips become silence of the same length (a281 skips freq<=18, so the
        original is silent for that span but the timing is preserved)."""
        rate = getattr(self, "_mix_rate", SAMPLE_RATE)
        parts = []
        for tn in tones:
            f0 = tn[0]
            ms = tn[1]
            f1 = tn[2] if len(tn) > 2 else None
            n = max(1, int(rate * ms / 1000.0))
            if f0 < MIN_FREQ_HZ and (f1 is None or f1 < MIN_FREQ_HZ):
                parts.append(_np.zeros(n))       # original emits nothing here
                continue
            f0c = _clamp(f0, MIN_FREQ_HZ, MAX_FREQ_HZ)
            f1c = None if f1 is None else _clamp(f1, MIN_FREQ_HZ, MAX_FREQ_HZ)
            parts.append(self._envelope(self._square_wave(f0c, n, rate, f1c), n, rate))
        wave = _np.concatenate(parts) if parts else _np.zeros(1)
        return self._finish(wave, len(wave))

    def _tone(self, freq, ms):
        """Return a cached pygame.Sound for a steady square tone, or None."""
        if not self.init():
            return None
        freq = int(_clamp(freq, MIN_FREQ_HZ, MAX_FREQ_HZ))
        ms = int(max(1, ms))
        key = (freq, ms)
        snd = self._tone_cache.get(key)
        if snd is None:
            try:
                snd = _pygame.sndarray.make_sound(self._square_array(freq, ms))
            except Exception:
                return None
            self._tone_cache[key] = snd
        return snd

    def _sweep(self, f0, f1, ms):
        """Return a cached pygame.Sound for a square frequency sweep, or None."""
        if not self.init():
            return None
        f0 = int(_clamp(f0, MIN_FREQ_HZ, MAX_FREQ_HZ))
        f1 = int(_clamp(f1, MIN_FREQ_HZ, MAX_FREQ_HZ))
        ms = int(max(1, ms))
        key = (f0, f1, ms)
        snd = self._sweep_cache.get(key)
        if snd is None:
            try:
                snd = _pygame.sndarray.make_sound(self._square_array(f0, ms, f_end=f1))
            except Exception:
                return None
            self._sweep_cache[key] = snd
        return snd

    def _seq(self, tones):
        """Return a cached pygame.Sound for a back-to-back blip sequence, or None.
        `tones` is a tuple of (freq, ms[, f_end]) triples."""
        if not self.init():
            return None
        key = tuple(tones)
        snd = self._seq_cache.get(key)
        if snd is None:
            try:
                snd = _pygame.sndarray.make_sound(self._seq_array(tones))
            except Exception:
                return None
            self._seq_cache[key] = snd
        return snd

    # ---- FUN_5571_0007 analog -----------------------------------------------
    def beep(self, freq, ms, enabled=None):
        """Gated one-shot square tone == FUN_5571_0007(freq, dur).

        `freq` in Hz, `ms` in milliseconds (see header: the original `dur` is PIT
        ticks, this port uses ms).  Sub-19 Hz is dropped (the original's clamp).
        `enabled` overrides the master gate for this call (pass cfg.is_on('SOUND')
        at the site); when None the persistent `self.enabled` gate applies.

        Returns the pygame.Channel it played on, or None (gated off / no audio).
        Never raises."""
        gate = self.enabled if enabled is None else enabled
        if not gate or freq < MIN_FREQ_HZ:
            return None
        snd = self._tone(freq, ms)
        if snd is None:
            return None
        try:
            return snd.play()
        except Exception:
            return None

    def _play_sweep(self, f0, f1, ms):
        snd = self._sweep(f0, f1, ms)
        if snd is None:
            return None
        try:
            return snd.play()
        except Exception:
            return None

    def _play_tones(self, tones, gate):
        """Play a SEQUENCE of square blips (the original's per-step a281/0007
        reprogramming).  `tones` = iterable of (freq, ms[, f_end]).  Gated."""
        if not gate:
            return None
        snd = self._seq(tuple(tones))
        if snd is None:
            return None
        try:
            return snd.play()
        except Exception:
            return None

    # ---- named events --------------------------------------------------------
    def play(self, event, enabled=None, **kw):
        """Play a named game-event sound.  Frequencies and shapes are byte-exact
        to the caller decompiles where recoverable (see module header table);
        durations are RECONSTRUCTED watchable ms (the original dur is the BLOCKED
        MIPS-adaptive PIT-tick budget).

        kw:
          size  (explosion): blast radius in px -> more/longer alternations.

        `enabled` overrides the SOUND gate for this call (read cfg.is_on('SOUND')
        at the call site).  Returns a pygame.Channel or None; never raises."""
        gate = self.enabled if enabled is None else enabled
        if not gate:
            return None
        if self.recorder is not None:
            self.recorder(event, kw)
            return None

        if event == "fire":
            # FUN_2a4a_02f2.c:39-43 -- a281 stepped UP for(i=0;i<100;i+=0xf):
            # 0,15,30,45,60,75,90 Hz (0 and 15 are sub-19, silent in a281).  FACT
            # for the frequencies; ms per step RECON (~14 ms ~= one 9af6 tick).
            steps = [(f, 14) for f in range(0, 100, 0xf)]   # 0,15,30,45,60,75,90
            return self._play_tones(steps, gate)

        if event in ("explosion", "nuke"):
            # FUN_4d1e_03e3.c:30,44-49 (large) -- a281 ALTERNATING 100/200 Hz over
            # the grow + flash loop.  Standard blast FUN_4d1e_015a.c uses the same
            # loop shape with the freq args DROPPED by Ghidra (BLOCKED); 100/200
            # is the sibling-verified vocabulary (INTERP for the std/nuke literal,
            # FACT for _03e3).  Bigger size -> more alternations + longer.  RECON
            # durations.
            size = float(kw.get("size", 20) or 20)
            reps = int(_clamp(4 + size / 8.0, 4, 14))       # grow-ring count proxy
            ms = int(_clamp(22 + size * 0.4, 22, 60))       # RECON per-blip ms
            seq = [(200 if i % 2 == 0 else 100, ms) for i in range(reps)]
            return self._play_tones(seq, gate)

        if event == "plasma":
            # FUN_3f76_03bd.c:18,22 -- 0007(i*1000,10) rising for i=1..9 then
            # 0007((10-i)*1000,10) falling: a 1000->9000->1000 Hz siren.  FACT
            # freqs; 10-ms RECON per blip.
            up = [(i * 1000, 16) for i in range(1, 10)]     # 1000..9000
            down = [((10 - i) * 1000, 16) for i in range(1, 10)]  # 9000..1000
            return self._play_tones(up + down, gate)

        if event == "shield_collapse":
            # FUN_4191_0034.c:41-46 -- 51x 0007(f,0x14), f=6000 stepping -100
            # (down to ~4900), then 0007(1000,10): a descending sweep + low thud.
            # FACT (start 6000, step -100, 0x33=51 steps, final 1000).  ms per
            # step RECON (6 ms keeps 51 blips watchable; the 0x14 dur is BLOCKED).
            seq = self._sweep_steps(6000, -100, 0x33, 6) + [(1000, 40)]
            return self._play_tones(seq, gate)

        if event == "shield_deploy":
            # FUN_4191_0455.c:58-62 -- 51x 0007(f,0x14), f=1000 stepping +100 (up
            # to ~6000): a rising sweep.  FACT (start 1000, step +100, 0x33=51).
            # RECON ms per step.
            return self._play_tones(self._sweep_steps(1000, 100, 0x33, 6), gate)

        if event == "shield_hit":
            # NO original tone: the shield-ABSORB branch of FUN_4191_0034 makes no
            # 5571 call (only the collapse branch does).  This is a PORT-ADDED
            # cue (a brief metallic chink) so a non-breaking hit is audible; it is
            # NOT byte-exact and has no decompile cite.  RECON.
            return self.beep(900, 40, enabled=gate)

        if event == "throe_front":
            # FUN_271b_03b5 (file 0x1df65): 40 loop ticks, tone starts 1000 Hz,
            # += 200 per tick, wrapping to 1000 past 4000 (0xfa0) -- the kill
            # roulette's rising lead-in for cases 0-5.  FACT freqs/steps/count
            # (notes_death_throe_roulette.md s.2.3); ms per blip RECON.
            seq = []
            f = 1000
            for _ in range(40):
                seq.append((f, 12))
                f += 200
                if f > 4000:
                    f = 1000
            return self._play_tones(seq, gate)

        if event == "throe_thud":
            # Roulette case 0 (file 0x1dcce): 5571:0007(0x64, 0xa) -- a single
            # 100 Hz thud.  FACT freq; RECON ms.
            return self._play_tones([(100, 90)], gate)

        if event == "sink":
            # Roulette case 8, FUN_352c_00c9: falling tones 5000 -> 300 Hz while
            # the corpse sinks.  FACT endpoints; step/ms RECON.
            return self._play_tones(self._sweep_steps(5000, -200, 24, 10), gate)

        if event == "death":
            # FUN_3ef5_029a.c:54-77 -- 20 Hz rumble: 0007(0x14,0) repeated with a
            # growing 9af6 delay, plus debris ticks at 0007(0x14,0).  FACT (20 Hz).
            # 20 Hz is just above the 19 Hz clamp -> a low sub-bass buzz.  RECON
            # the rumble as a run of 20 Hz blips with lengthening gaps.
            seq = []
            for i in range(10, 0x14):                       # the for(iVar6=10;<0x14) loop
                seq.append((0x14, 22))                      # 20 Hz blip
                seq.append((0, (i - 10) * -2 + 0x19))       # the decreasing 9af6 gap
            return self._play_tones(seq, gate)

        if event == "battery":
            # FUN_3a16_0f44.c:17-21 -- 0007(100,0xf),0007(200,10),0007(100,0x14):
            # a 100/200/100 Hz arpeggio (health/power gain; same +0xa2 accumulator
            # helper FUN_3a16_0fe8 drives battery use).  FACT freqs; dur order
            # 0xf<10<0x14 preserved as RECON ms 22<28<34.
            return self._play_tones([(100, 22), (200, 28), (100, 34)], gate)

        if event == "parachute":
            # FUN_2975_048c.c:165 -- 0007(2000,0x1e): a steady 2000 Hz, dur 0x1e.
            # FACT.  RECON ms.
            return self.beep(2000, 48, enabled=gate)

        if event == "dirt_settle":
            # FUN_3667_06d1.c:39,52 -- 0007(0x1e,0)=30 Hz per gravity drop step,
            # then 0007(0x14,5)=20 Hz at settle.  FACT.  RECON ms.
            return self._play_tones([(0x1e, 18), (0x1e, 18), (0x14, 30)], gate)

        if event == "teleport":
            # FUN_262c_013e.c:19 -- a281(rand%100*100 + 1000): random 1000..10900
            # Hz, 100 iterations (a warble), gated.  FACT formula.  RECON: a short
            # run of pseudo-random blips (a fixed pattern so the buffer caches).
            seq = []
            f = 1000
            for i in range(12):
                f = (f * 1103515245 + 12345) & 0x7fffffff   # deterministic LCG
                seq.append(((f % 100) * 100 + 1000, 10))
            return self._play_tones(seq, gate)

        if event == "lightning":
            # FUN_480f_0219.c:20 -- a281(2000) ground strike (STORMY gate).  FACT.
            return self.beep(2000, 70, enabled=gate)

        if event == "thunder":
            # FUN_480f_0148.c -- 0007(rand 100) heat-lightning flicker, 2-5 flashes
            # (rand(4)+2).  FACT (freq is a rand(100) low tone).  RECON pattern.
            return self._play_tones([(70, 24), (40, 30), (90, 22), (50, 28)], gate)

        if event == "laser":
            # FUN_3581_00d4.c:67-72 -- a281(local_2c) rising, start 1000 +0x96(150)
            # per pixel, capped 20000.  FACT (rising, start/step/cap).  RECON the
            # beam as a fast rising chirp 1000 -> ~6000.
            return self._play_sweep(1000, 6000, 90)

        if event in ("bounce", "fizzle", "mirv"):
            # FUN_2a4a_0b1f.c (bounce, restitution branch) and FUN_35d5_041b.c:29
            # (mirv split) call 0007() with the freq arg DROPPED by Ghidra ->
            # BLOCKED.  These are PORT-CHOSEN placeholders (a short blip), NOT
            # byte-exact, flagged because the original literal is unrecoverable
            # from the available decompiles.  RECON.
            if event == "bounce":
                return self.beep(520, 36, enabled=gate)     # mid ricochet tick
            if event == "mirv":
                return self.beep(700, 30, enabled=gate)     # cluster-split tick
            return self.beep(300, 40, enabled=gate)         # fizzle dud

        if event == "victory":
            # FUN_352c_00c9.c:90-119 -- FUN_5571_0111(5000) then (300), then a ramp
            # local_a 5000 -> 15000 (rising fanfare via the divide-variant tone).
            # FACT (rising sweep, endpoints).  RECON ms.
            return self._play_sweep(5000, 15000, 260)

        if event == "ui_beep":
            # FUN_5571_0007(200,0x28) -- the buy-fail / menu-reject / select-empty
            # beep, reused at ~25 call sites.  FACT.
            return self.beep(UI_BEEP_HZ, UI_BEEP_MS, enabled=gate)

        if event in ("turn", "menu_move", "select"):
            # FUN_38b5_13c0.c:30 / FUN_38b5_145b.c:27 -- 0007(0x14,100): a steady
            # 20 Hz, dur 100, on next-player / weapon-select-confirm.  FACT (20 Hz,
            # long dur).  20 Hz is a near-sub-bass buzz.  RECON ms.
            return self.beep(0x14, 70, enabled=gate)

        if event in ("dialog_open", "dialog_close"):
            # Dialog OPEN/CLOSE zoom-wipe sweep (RECOVERED_ANIMATIONS.md:530-537
            # / #18; the speaker side of missing-animation #3).
            #
            # GROUND TRUTH of the v1.5 dialog audio (FACT): the open/close wipe
            # families do NOT call the smooth-glide primitive FUN_5571_00c8.
            # The 2917 line/box wipes (FUN_2917_041d/_0319) carry NO tone at all
            # (callgraph: only FUN_1000_9af6).  The 2d4f option-dialog wipe emits
            # one FUN_5571_0007(rand(0x32)) per drawn frame (FUN_2d4f_014e.c:17-30,
            # FUN_2d4f_0258.c:30/36/42/57) -- a burst of tones at a RANDOM freq in
            # [0,0x32)=[0,50) Hz.  Every one of those is at/below this module's
            # MIN_FREQ_HZ=19 audible clamp (FUN_1000_a281 skips freq<=18), so the
            # raw v1.5 dialog "sound" is a near-inaudible sub-bass speaker buzz,
            # not a melodic chirp.
            #
            # RECONSTRUCTED (labelled): rather than synthesise an inaudible buzz,
            # play the *direction* the wipe implies as an audible square glide via
            # _play_sweep -- which IS the numpy analog of the real sliding-delay
            # sweep primitive FUN_5571_00c8 (sound.py header; FUN_5571_00c8.c walks
            # the inner-delay count start->end +/-1, so UP if end>start else DOWN).
            # Open = rising (box scales OUT), close = falling (box collapses IN).
            # The freqs/durations are a port choice (catalog 19 s.1.7 does not pin
            # any event but ui_beep); they are NOT byte-exact.
            if event == "dialog_open":
                return self._play_sweep(260, 720, 150)   # rising "zoom-out"
            return self._play_sweep(720, 260, 150)        # falling "zoom-in"

        return None

    # ---- stepped-sweep helpers (shield sweeps) ------------------------------
    def _sweep_steps(self, start, step, count, blip_ms):
        """Build the (freq, ms) blip list for the shield sweeps: `count` blips,
        freq = start + step*i, clamped to the audible band.  This mirrors the
        original's per-step 0007(f,0x14) reprogramming (FUN_4191_0034/_0455).
        `blip_ms` is RECON (the 0x14 dur is the BLOCKED PIT budget)."""
        out = []
        f = start
        for _ in range(count):
            out.append((int(_clamp(f, MIN_FREQ_HZ, MAX_FREQ_HZ)), blip_ms))
            f += step
        return out

    # ---- continuous flight tone (FLY_SOUND) ---------------------------------
    def set_launch_y(self, y):
        """Record the projectile launch height for POS-mode pitch (the original
        stashes it in DAT_5f38_ce96 in FUN_2a4a_02f2 before the flight loop)."""
        self._fly_launch_y = y

    def _fly_freq_for(self, mode, proj):
        """Compute the flight-tone frequency for the current projectile state,
        byte-exact to the original.

        POS (DAT_5f38_5146==2, FUN_2a4a_1349.c:163):
            pitch = (launch_y - cur_y)*8 + 1000, floored at 0x32 (50).
        VEL (DAT_5f38_5146==1, FUN_2a4a_0b1f.c):
            pitch = |v| = sqrt(vx^2 + vy^2).
        (The port maps cfg.FLY_SOUND strings POS/VEL onto modes 2/1.)"""
        if mode == "POS":
            sy = getattr(proj, "sy", 0)
            # launch_y: prefer the recorded value; fall back to field top so the
            # formula degrades sanely if the game has not called set_launch_y.
            launch_y = self._fly_launch_y if self._fly_launch_y is not None else 0
            pitch = (launch_y - sy) * 8 + 1000
            if pitch < 0x32:
                pitch = 0x32                        # the original's floor
            return int(_clamp(pitch, MIN_FREQ_HZ, MAX_FREQ_HZ))
        # VEL (default for any non-OFF, non-POS value): pitch = speed magnitude.
        speed = math.hypot(getattr(proj, "vx", 0.0), getattr(proj, "vy", 0.0))
        return int(_clamp(speed, MIN_FREQ_HZ, MAX_FREQ_HZ))

    def start_fly(self, mode=None, enabled=None):
        """Begin the continuous flight whine if FLY_SOUND is POS/VEL and SOUND is
        on.  `mode` overrides self.fly_mode for this flight (pass cfg.FLY_SOUND);
        `enabled` overrides the SOUND gate (pass cfg.is_on('SOUND')).  No-op when
        gated off or audio is down.  Idempotent: a second call does not stack."""
        gate = self.enabled if enabled is None else enabled
        m = (mode if mode is not None else self.fly_mode) or "OFF"
        self.fly_mode = m
        if not gate or m == "OFF" or self.recorder is not None or not self.init():
            return
        # a short looped tone re-pitched every frame by fly_tone(); seed at a mid
        # pitch so there is sound even before the first fly_tone() update.
        snd = self._tone(300, 60)
        if snd is None:
            return
        try:
            self._fly_channel = snd.play(loops=-1)
            self._fly_sound = snd
            self._fly_freq = 300
        except Exception:
            self._fly_channel = None

    def fly_tone(self, mode, proj, enabled=None):
        """Update the in-flight whine to match `proj` (call once per physics
        frame while a shell is airborne).  `mode` in OFF / POS / VEL (read
        cfg.FLY_SOUND); `proj` is the live Projectile.

        Lazily starts the loop if it is not running yet, re-pitches it (swaps the
        looped Sound only when the integer frequency actually changes, so the
        cache does the work and we are not rebuilding buffers every frame), and
        stops it when mode is OFF.  No-op / silent when gated off."""
        gate = self.enabled if enabled is None else enabled
        m = mode or "OFF"
        self.fly_mode = m
        if not gate or m == "OFF":
            self.stop_fly()
            return
        if self.recorder is not None or not self.init():
            return
        if self._fly_channel is None:
            self.start_fly(mode=m, enabled=gate)
            if self._fly_channel is None:
                return
        freq = self._fly_freq_for(m, proj)
        if freq != self._fly_freq:
            snd = self._tone(freq, 60)
            if snd is not None:
                try:
                    self._fly_channel.play(snd, loops=-1)  # reuse the channel
                    self._fly_sound = snd
                    self._fly_freq = freq
                except Exception:
                    pass

    def stop_fly(self):
        """Stop the flight whine (call on impact / when no shell is airborne).
        Safe to call when nothing is playing."""
        if self._fly_channel is not None:
            try:
                self._fly_channel.stop()
            except Exception:
                pass
        self._fly_channel = None
        self._fly_sound = None
        self._fly_freq = 0


# Module-level singleton.  Import as `from .sound import sfx`.
sfx = _Sfx()
