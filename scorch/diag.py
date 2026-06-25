"""Diagnostics + logging for the Python port (modern-hardware instrumentation).

NOT part of the original game: this is port-only tooling to capture ground
truth the next time the game misbehaves.  Three jobs:

  1. Crashes with context  -- log_exception() records the full traceback plus a
     one-line GameState snapshot, and the boundary in main.py re-raises.
  2. Hangs / 100% CPU busy-spins  -- faulthandler.dump_traceback_later() arms a
     watchdog timer; if any frame blocks past the timeout, every thread's stack
     is dumped to logs/faulthandler.log, pinpointing the loop.  Reset each frame
     (heartbeat) so a slow-but-progressing frame does not false-positive.
  3. Structured logs  -- stdlib logging to BOTH stderr and logs/scorch.log.

The hang hypothesis is live: the user reports the game may "crash" or peg the
CPU when lightning strikes, and we cannot reproduce an exception headless.  A
busy-loop would show up as a faulthandler stack dump pointing straight at the
frame that never returned.

Design rule (DTM 6.x): nothing here suppresses an error.  The boundary layer
re-raises; the soft watchdog thread only OBSERVES and logs, never altering
control flow.  Logging never raises (state reads are defensive getattr).
"""
import faulthandler
import logging
import os
import sys
import threading
import time
import traceback

log = logging.getLogger("scorch")

# scorch-py/ root (this file is scorch-py/scorch/diag.py).
_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _logs_dir(logdir=None):
    """Resolve and create the logs directory (scorch-py/logs by default)."""
    d = logdir or os.path.join(_ROOT, "logs")
    os.makedirs(d, exist_ok=True)
    return d


# ---------------------------------------------------------------------------
# 1. stdlib logging -> stderr + logs/scorch.log  (idempotent)
# ---------------------------------------------------------------------------
_LOG_CONFIGURED = False
_LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s.%(module)s: %(message)s"
_LOG_DATEFMT = "%H:%M:%S"


def setup_logging(level=None, logdir=None):
    """Configure the 'scorch' logger to write to stderr AND logs/scorch.log.

    Level: arg, else env SCORCH_LOG (DEBUG/INFO/...), else INFO.  Repeated calls
    are idempotent (handlers are added once); a later call only updates the
    level.  Returns the logs directory path."""
    global _LOG_CONFIGURED
    lvl = _resolve_level(level)
    d = _logs_dir(logdir)

    if _LOG_CONFIGURED:
        log.setLevel(lvl)              # re-call just adjusts the level
        return d

    log.setLevel(lvl)
    log.propagate = False              # do not double-emit through the root logger
    fmt = logging.Formatter(_LOG_FORMAT, datefmt=_LOG_DATEFMT)

    sh = logging.StreamHandler(sys.stderr)
    sh.setFormatter(fmt)
    log.addHandler(sh)

    fh = logging.FileHandler(os.path.join(d, "scorch.log"), encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)

    _LOG_CONFIGURED = True
    log.info("logging started -> stderr + %s (level=%s)",
             os.path.join(d, "scorch.log"), logging.getLevelName(lvl))
    return d


def _resolve_level(level):
    if level is not None:
        return level if isinstance(level, int) else _level_from_name(level)
    return _level_from_name(os.environ.get("SCORCH_LOG", "INFO"))


def _level_from_name(name):
    # logging.getLevelName("INFO") -> 20; an unknown name yields a non-int, so
    # fall back to INFO rather than crashing the game on a typo'd env var.
    lvl = logging.getLevelName(str(name).upper())
    return lvl if isinstance(lvl, int) else logging.INFO


# ---------------------------------------------------------------------------
# 2. faulthandler hang detector  (PRIMARY 100%-CPU / busy-spin detector)
# ---------------------------------------------------------------------------
_fault_fp = None                       # kept open for faulthandler's lifetime
_hang_timeout = None                   # cached so heartbeat() needs no env read
_hang_armed = False


def install_faulthandler():
    """Enable faulthandler and arm the periodic hang dump.

    faulthandler.enable() dumps all thread stacks to logs/faulthandler.log on a
    fatal signal (SIGSEGV etc.).  dump_traceback_later(timeout, repeat=True)
    additionally dumps every `timeout` seconds UNLESS the timer is reset first;
    main.py resets it once per frame (heartbeat()), so the dump only fires when a
    frame blocks longer than the timeout -- i.e. a hang or a busy-spin.  The dump
    lands in logs/faulthandler.log and names the exact frame stuck on the CPU.

    Timeout default 5s, override via env SCORCH_HANG_SECS.  Returns the path of
    the faulthandler log file."""
    global _fault_fp, _hang_timeout, _hang_armed
    d = _logs_dir()
    path = os.path.join(d, "faulthandler.log")

    if _fault_fp is None:
        # opened once and held open: faulthandler writes to this fd from a signal
        # / timer context, so the file object must outlive this call.
        _fault_fp = open(path, "a", buffering=1, encoding="utf-8")
        _fault_fp.write("\n===== faulthandler armed %s =====\n"
                        % time.strftime("%Y-%m-%d %H:%M:%S"))
        faulthandler.enable(file=_fault_fp, all_threads=True)

    _hang_timeout = _resolve_hang_secs()
    faulthandler.dump_traceback_later(_hang_timeout, repeat=True,
                                      file=_fault_fp, exit=False)
    _hang_armed = True
    log.info("faulthandler armed: hang dump after %.1fs of no heartbeat -> %s",
             _hang_timeout, path)
    return path


def _resolve_hang_secs():
    raw = os.environ.get("SCORCH_HANG_SECS")
    if raw is None:
        return 5.0
    try:
        v = float(raw)
    except ValueError:
        log.warning("SCORCH_HANG_SECS=%r is not a number; using 5s", raw)
        return 5.0
    return v if v > 0 else 5.0


def heartbeat():
    """Reset the faulthandler hang countdown.  Call once per frame.

    dump_traceback_later() cancels any previous timer when re-armed (CPython
    faulthandler docs), so this is O(1): it pushes the dump deadline forward by
    the timeout.  A frame that returns within the timeout therefore never dumps;
    a frame that blocks past it leaves the previous deadline standing and the
    dump fires.  No-op if the watchdog was never installed."""
    if _hang_armed:
        faulthandler.dump_traceback_later(_hang_timeout, repeat=True,
                                          file=_fault_fp, exit=False)


def cancel_hang_watchdog():
    """Cancel the periodic hang dump (clean shutdown).  Idempotent."""
    global _hang_armed
    if _hang_armed:
        faulthandler.cancel_dump_traceback_later()
        _hang_armed = False
        log.info("faulthandler hang watchdog cancelled (clean shutdown)")


# ---------------------------------------------------------------------------
# 3. FrameWatchdog  (soft, Python-level slow-frame detector)
# ---------------------------------------------------------------------------
# Complements faulthandler: faulthandler fires only when a frame blocks PAST the
# (multi-second) hang timeout, killing nothing.  FrameWatchdog catches merely
# SLOW frames (default 250ms) and logs a main-thread stack so a stutter that is
# not yet a full hang is still visible.  A background daemon thread captures the
# main thread's stack via sys._current_frames(); it only OBSERVES and logs.
def _slowframe_ms():
    raw = os.environ.get("SCORCH_SLOWFRAME_MS")
    if raw is None:
        return 250.0
    try:
        v = float(raw)
    except ValueError:
        log.warning("SCORCH_SLOWFRAME_MS=%r is not a number; using 250ms", raw)
        return 250.0
    return v if v > 0 else 250.0


class FrameWatchdog:
    """Times each frame; logs a WARNING + main-thread stack when a frame exceeds
    the threshold (default 250ms, env SCORCH_SLOWFRAME_MS).

    Usage in the loop:
        wd = FrameWatchdog()
        ...
        wd.begin_frame()
        ... per-frame work ...
        wd.end_frame("loop")

    or as a context manager:
        with wd.frame("loop"):
            ... per-frame work ...

    The stack is captured by a background daemon thread the instant the
    threshold is crossed, so the snapshot shows where the main thread is STUCK,
    not where it ended up.  That thread never touches control flow."""

    def __init__(self, threshold_ms=None):
        self.threshold_ms = threshold_ms if threshold_ms is not None else _slowframe_ms()
        self._main_tid = threading.get_ident()
        self._frame_start = None
        self._phase = None
        self._deadline = None          # monotonic time the current frame is "slow"
        self._captured = False         # snapshot already taken for this frame
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._thread = threading.Thread(
            target=self._observe, name="scorch-framewatch", daemon=True)
        self._thread.start()
        log.info("FrameWatchdog: slow-frame threshold %.0fms", self.threshold_ms)

    # -- frame markers --
    def begin_frame(self):
        now = time.monotonic()
        with self._lock:
            self._frame_start = now
            self._deadline = now + self.threshold_ms / 1000.0
            self._captured = False
        self._wake.set()               # tell the observer a new frame is timing

    def end_frame(self, phase="frame"):
        if self._frame_start is None:
            return
        elapsed_ms = (time.monotonic() - self._frame_start) * 1000.0
        with self._lock:
            self._deadline = None      # stop the observer watching this frame
            captured = self._captured
        if elapsed_ms >= self.threshold_ms and not captured:
            # The frame was slow but the observer had not yet captured (it polls);
            # log without a live stack -- the frame is already done so a stack now
            # would be useless.  The observer's mid-frame snapshot is preferred.
            log.warning("slow frame: %s took %.0fms (no live stack captured)",
                        phase, elapsed_ms)
        elif elapsed_ms >= self.threshold_ms:
            log.warning("slow frame: %s took %.0fms", phase, elapsed_ms)

    # -- context-manager sugar --
    def frame(self, phase="frame"):
        return _FrameCtx(self, phase)

    def stop(self):
        self._stop.set()
        self._wake.set()

    # -- background observer (OBSERVE-ONLY) --
    def _observe(self):
        """Daemon loop: when the in-flight frame passes its deadline, grab the
        main thread's stack ONCE and log it.  Never alters game state."""
        while not self._stop.is_set():
            with self._lock:
                deadline = self._deadline
                captured = self._captured
            if deadline is None:
                # no frame in flight: sleep until begin_frame wakes us.
                self._wake.wait(timeout=1.0)
                self._wake.clear()
                continue
            remaining = deadline - time.monotonic()
            if remaining > 0:
                # wake right when the frame would become slow.
                self._stop.wait(timeout=remaining)
                continue
            if not captured:
                self._capture_main_stack()
                with self._lock:
                    self._captured = True
            # frame already over deadline and captured: poll until end_frame.
            self._stop.wait(timeout=0.05)

    def _capture_main_stack(self):
        frames = sys._current_frames()
        frame = frames.get(self._main_tid)
        if frame is None:
            log.warning("slow frame in progress (>%.0fms): main thread "
                        "stack unavailable", self.threshold_ms)
            return
        stack = "".join(traceback.format_stack(frame))
        log.warning("slow frame in progress (>%.0fms) -- main thread stack:\n%s",
                    self.threshold_ms, stack)


class _FrameCtx:
    def __init__(self, wd, phase):
        self._wd = wd
        self._phase = phase

    def __enter__(self):
        self._wd.begin_frame()
        return self._wd

    def __exit__(self, exc_type, exc, tb):
        self._wd.end_frame(self._phase)
        return False                   # never suppress an exception (DTM 6.x)


# ---------------------------------------------------------------------------
# 4. Exception + GameState snapshot
# ---------------------------------------------------------------------------
def log_exception(exc, state=None):
    """Log `exc` at ERROR with full traceback plus a one-line GameState snapshot.

    Defensive throughout (getattr with defaults): logging an exception MUST NOT
    itself raise.  Does NOT suppress -- the caller (boundary layer) re-raises."""
    log.error("unhandled exception: %s: %s", type(exc).__name__, exc,
              exc_info=exc)
    if state is not None:
        log.error("game state at crash: %s", state_snapshot(state))


def state_snapshot(state):
    """One-line GameState summary for crash/hang context.  Never raises."""
    try:
        phase = getattr(state, "phase", "?")
        rnd = getattr(state, "round_index", getattr(state, "round", "?"))
        maxr = getattr(getattr(state, "cfg", None), "MAXROUNDS", "?")
        sky = getattr(state, "live_sky", "?")
        cs = getattr(state, "current_shooter", None)
        cs_name = getattr(cs, "name", None) if cs is not None else None
        tanks = getattr(state, "tanks", []) or []
        tinfo = []
        for t in tanks:
            tinfo.append("%s(hp=%s,alive=%s)" % (
                getattr(t, "name", "?"),
                getattr(t, "health", "?"),
                getattr(t, "alive", "?")))
        return ("phase=%s round=%s/%s sky=%s shooter=%s | tanks[%s] | "
                "proj=%d bolts=%d expl=%d" % (
                    phase, rnd, maxr, sky, cs_name,
                    ", ".join(tinfo),
                    len(getattr(state, "projectiles", []) or []),
                    len(getattr(state, "active_bolts", []) or []),
                    len(getattr(state, "explosions", []) or [])))
    except Exception as snap_err:           # noqa: BLE001 - snapshot must never
        # raise out of a crash handler; report the snapshot failure instead.
        return "<state_snapshot failed: %r>" % (snap_err,)


# ---------------------------------------------------------------------------
# 5. Optional FPS / frame-time sampler  (env-gated, default OFF)
# ---------------------------------------------------------------------------
# Off unless SCORCH_FPS_SECS is set to a positive number of seconds.  When on,
# logs mean/max frame time over each window at INFO so a sustained low-FPS /
# CPU-bound stretch is visible in the log.  Cheap: O(1) per frame.
class FrameSampler:
    """Accumulates frame times; logs an INFO summary every N seconds.

    Enabled only when env SCORCH_FPS_SECS is a positive float.  Call tick(dt)
    once per frame with the frame's dt in seconds (the value main.py already
    computes from the clock)."""

    def __init__(self, interval_s=None):
        if interval_s is None:
            raw = os.environ.get("SCORCH_FPS_SECS")
            interval_s = _parse_pos_float(raw) if raw is not None else 0.0
        self.interval_s = interval_s
        self.enabled = interval_s > 0
        self._reset(time.monotonic())
        if self.enabled:
            log.info("FrameSampler: logging FPS every %.1fs", self.interval_s)

    def _reset(self, now):
        self._window_start = now
        self._n = 0
        self._sum_ms = 0.0
        self._max_ms = 0.0

    def tick(self, dt):
        if not self.enabled:
            return
        ms = dt * 1000.0
        self._n += 1
        self._sum_ms += ms
        if ms > self._max_ms:
            self._max_ms = ms
        now = time.monotonic()
        elapsed = now - self._window_start
        if elapsed >= self.interval_s and self._n:
            mean = self._sum_ms / self._n
            fps = self._n / elapsed if elapsed > 0 else 0.0
            log.info("fps=%.1f frames=%d mean=%.1fms max=%.1fms (%.1fs window)",
                     fps, self._n, mean, self._max_ms, elapsed)
            self._reset(now)


def _parse_pos_float(raw):
    try:
        v = float(raw)
    except (TypeError, ValueError):
        return 0.0
    return v if v > 0 else 0.0
