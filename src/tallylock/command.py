"""Run the eval: pass its output on, keep a copy, and stop it when TallyLock is told to stop (0.3, F-1).

Without a terminal the command gets a process group of its own, and a signal goes to all of it. With a terminal it stays
in TallyLock's group, so Ctrl-C and Ctrl-Z still reach it directly and it can read the keyboard."""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass
import os
from pathlib import Path
import select
import signal
import subprocess
import termios
import threading
import time

from ._http import Cancel


SIGNALS = (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)
STOP_WAIT = 5      # Seconds the command gets to end by itself after a signal. Then it is killed.
TERMINAL_WAIT = 2  # In a terminal Ctrl-C has reached the command already, so SIGINT is passed on only after this.
HELD_WAIT = 10     # Seconds after the end of the command before we say that something else holds its output open.
LOOK = 2           # Seconds between two looks at whether the command has ended.
AGAIN = 1          # A second signal this many seconds after the first one skips the wait.
_DRAIN = 1         # Seconds to read what is left in the pipes when everything is dead.


class Interrupted(KeyboardInterrupt):
    """TallyLock got a signal. The exit code is 128 plus its number, as a shell reports it."""

    def __init__(self, signum: int):
        super().__init__()
        self.signum, self.message = signum, "Command interrupted"
        self.waited = None  # The plan folder, when every run was done and only timestamps were on the way.


class Signals:
    """The signals of one `tallylock run`. Inside hold() they stop the command and wait for its record; anywhere else
    they raise Interrupted at once. A signal that was ignored, or that a caller handles itself, is left alone."""

    def __init__(self):
        self.signum, self.command = None, None
        self._held, self._before = False, {}

    def __enter__(self) -> "Signals":
        if threading.current_thread() is threading.main_thread():
            for signum in SIGNALS:
                before = signal.getsignal(signum)
                if before in (signal.SIG_DFL, signal.default_int_handler):
                    self._before[signum] = before
                    signal.signal(signum, self._handle)
        return self

    def __exit__(self, kind, error, traceback) -> None:
        self._held = True
        for signum, before in self._before.items():
            signal.signal(signum, before)
        if kind is None and self.signum is not None:
            raise Interrupted(self.signum)

    @contextmanager
    def hold(self):
        self._held = True
        try:
            yield
        finally:
            self._held = False
        if self.signum is not None:
            raise Interrupted(self.signum)

    def _handle(self, signum, frame) -> None:
        self.signum = self.signum or signum
        if not self._held:
            raise Interrupted(self.signum)
        if self.command is not None:
            self.command.stop(signum)


@dataclass
class Stream:
    """One output of the command: where it goes, the open file that keeps it, its counts and an optional reader."""
    sink: object
    capture: object
    stats: dict
    limit: int | None = None
    feed: object = None


def run(argv, *, cwd, env, streams, signals: Signals) -> tuple[int, int | None]:
    """Run argv to its end, with streams for its standard output and error. Return its exit code and the signal that
    made TallyLock stop it, or None. An OSError means it never started."""
    if signals.signum is not None:
        raise Interrupted(signals.signum)
    settings = _settings()
    command = _Command(argv, cwd, env)
    signals.command = command
    if signals.signum is not None and not command.stopping:
        command.stop(signals.signum)
    try:
        code = command.wait(streams)
    except Exception:
        # No thread left to read its output, for example. It must not run on alone.
        code = command.kill()
    finally:
        signals.command = None
        stopped = command.close()
        if settings is not None:
            _settings(settings)
    return code, signals.signum if stopped else None


def _settings(back=None):
    """The settings of the terminal, or None without one or in the background, where they are another program's. With back,
    put those back: a command that switched the echo off and was stopped, or crashed, would leave it off."""
    try:
        terminal = os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY)
    except OSError:
        return None
    try:
        if os.tcgetpgrp(terminal) != os.getpgrp():
            return None
        now = termios.tcgetattr(terminal)
        if back is not None and now != back:
            termios.tcsetattr(terminal, termios.TCSANOW, back)
        return now
    except (OSError, termios.error):
        return None  # It was closed. No setting is worth a lost record.
    finally:
        os.close(terminal)


class _Command:
    def __init__(self, argv, cwd, env):
        self._own_group = not _terminal()
        self._cancel, self._hurry = Cancel(), threading.Event()
        try:
            self._process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=0, cwd=cwd,
                                             env=env, process_group=0 if self._own_group else None)
        except BaseException:
            self._cancel.close()
            raise
        self._pumps, self._seen = [], set()
        self._stopper, self._asked = None, 0.0

    @property
    def stopping(self) -> bool:
        return self._stopper is not None

    def wait(self, streams) -> int:
        self._pumps = [threading.Thread(target=_pump, args=(source, stream, self._cancel), daemon=True)
                       for source, stream in zip((self._process.stdout, self._process.stderr), streams)]
        for pump in self._pumps:
            pump.start()
        ended = None
        for pump in self._pumps:
            while pump.is_alive():
                pump.join(LOOK)
                if not pump.is_alive() or self.stopping:
                    continue
                if ended is None and self._ended():
                    ended = time.monotonic()
                elif ended is not None and time.monotonic() - ended >= HELD_WAIT:
                    ended = float("inf")  # Once is enough.
                    _say(streams[-1].sink, "The command has ended, but a program that it started still holds its output open. "
                                           "TallyLock waits for that program. Ctrl-C ends the wait and records the run as aborted.")
        return self._process.wait()

    def _ended(self) -> bool:
        """Whether the command itself is gone. It is not collected yet, or its number could go to another program."""
        if hasattr(os, "waitid"):
            try:
                return os.waitid(os.P_PID, self._process.pid, os.WEXITED | os.WNOHANG | os.WNOWAIT) is not None
            except ChildProcessError:
                return True
        table = _processes()  # Python 3.11 and 3.12 have no waitid on macOS.
        return bool(table) and self._process.pid not in {pid for pid, _, _ in table}

    def close(self) -> bool:
        """Finish a stop that is under way and say whether there was one. No signal can start another now."""
        if self._stopper is not None:
            self._stopper.join()
        self._cancel.close()
        self._process.stdout.close()
        self._process.stderr.close()
        return self._stopper is not None

    def stop(self, signum: int) -> None:
        """Called by the signal handler. The first call starts the stop; a later one ends its patience."""
        if self._stopper is None:
            self._asked = time.monotonic()
            self._stopper = threading.Thread(target=self._stop, args=(signum,), daemon=True)
            self._stopper.start()
        elif time.monotonic() - self._asked >= AGAIN:
            self._hurry.set()

    def _stop(self, signum: int) -> None:
        end = self._asked + STOP_WAIT
        if signum == signal.SIGINT and not self._own_group:
            self._gone(self._asked + TERMINAL_WAIT)
        self._send(signum)
        if not self._gone(end):
            self._end()
        end = time.monotonic() + _DRAIN
        for pump in self._pumps:
            pump.join(max(0, end - time.monotonic()))
        self._cancel.set()

    def kill(self) -> int:
        self._end()
        return self._process.wait()

    def _end(self) -> None:
        # Again and again, for a process that was being born.
        end = time.monotonic() + STOP_WAIT
        while self._send(signal.SIGKILL) and time.monotonic() < end:
            time.sleep(.02)

    def _gone(self, end: float) -> bool:
        """Wait until every process of the command is gone, the time is up or a second signal came."""
        while self._family():
            if time.monotonic() >= end or self._hurry.wait(.05):
                return False
        return True

    def _send(self, signum: int) -> bool:
        family = self._family()
        for pid, _ in family:
            try:
                os.kill(pid, signum)
            except (ProcessLookupError, PermissionError):
                pass
        return bool(family)

    def _family(self) -> set[tuple[int, int]]:
        """The command and everything it started, as (process, group). One whose parent died is remembered."""
        leader, table = self._process.pid, _processes()
        reaped = self._process.returncode is not None
        if not table:
            return set() if reaped or self._process.poll() is not None else {(leader, 0)}
        children = {}
        for pid, parent, group in table:
            children.setdefault(parent, []).append(pid)
        found, queue = set(), [] if reaped else [leader]
        while queue:
            pid = queue.pop()
            if pid not in found:
                found.add(pid)
                queue += children.get(pid, [])
        family = {(pid, group) for pid, _, group in table
                  if pid in found or (pid, group) in self._seen or (self._own_group and group == leader)}
        self._seen |= family
        return family


def _say(sink, text: str) -> None:
    try:
        sink.write(f"tallylock: note: {text}\n".encode())
        sink.flush()
    except (AttributeError, OSError, ValueError):
        pass


def _terminal() -> bool:
    try:
        os.close(os.open("/dev/tty", os.O_RDWR | os.O_NOCTTY))
    except OSError:
        return False
    return True


def _processes() -> list[tuple[int, int, int]]:
    """(process, parent, group) of every live process: from /proc, or from ps on macOS, which has no /proc."""
    rows = []
    if os.path.exists("/proc/self/stat"):
        for name in filter(str.isdigit, os.listdir("/proc")):
            try:
                # The second field is the program's name in brackets, and it may hold anything.
                rows.append([name, *Path("/proc", name, "stat").read_text("utf-8", "replace").rpartition(")")[2].split()[:3]])
            except OSError:
                pass  # It ended while we looked.
    else:
        try:
            done = subprocess.run(["/bin/ps", "-A", "-o", "pid=,state=,ppid=,pgid="], stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True)
            rows = [line.split() for line in done.stdout.splitlines()]
        except OSError:
            pass
    return [(int(row[0]), int(row[2]), int(row[3])) for row in rows if len(row) == 4 and row[1][0] != "Z"]


def _pump(source, stream: Stream, cancel: Cancel) -> None:
    """Pass one output on until it ends. A reader that went away or a full disk must not stop the command."""
    sink, keep, stats = stream.sink, True, stream.stats
    while True:
        ready = select.select([source, cancel], [], [])[0]
        if cancel in ready or not (chunk := source.read(65536)):
            break
        if sink is not None:
            try:
                sink.write(chunk)
                sink.flush()
            except (OSError, ValueError):
                sink = None
        stats["bytes"] += len(chunk)
        room = len(chunk) if stream.limit is None else stream.limit - stats["captured"]
        left = memoryview(chunk)[:max(0, room)] if keep else b""
        try:
            while left:
                written = stream.capture.write(left)
                stats["captured"] += written
                left = left[written:]
        except OSError:
            keep = False
        if stream.feed is not None:
            stream.feed(chunk)
    stats["truncated"] = stats["bytes"] > stats["captured"]
