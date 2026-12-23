"""Helpers that let one test check the same thing on Linux and on macOS."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import pty
import resource
import select
import subprocess
import time

import pytest


_FULL = 1024 * 1024
HANG = 300  # Seconds. No result depends on it: it only ends what would never end. A busy machine may need long for anything.
LONG = 3600  # Seconds. For a wait that must not be waited out: whoever does is caught by HANG.


def patiently(attempt, reached):
    """Give attempt more and more seconds until reached says that it got to the point of the test. On a quiet machine the
    first try does; a busy one may need that long only to start a process."""
    for seconds in (.6, 3, 15, 75):
        attempt(seconds)
        if reached():
            return
    pytest.fail("it never got to the point of the test")


def said_why(stdout):
    """What stands on standard error beside this output: one line with the reason, when it is the JSON report of a command
    that failed, and nothing else."""
    try:
        errors = json.loads(stdout).get("errors")
    except (ValueError, AttributeError):
        errors = None
    if not errors:
        return ""
    more = f" (and {len(errors) - 1} more)" if len(errors) > 1 else ""
    return f"tallylock: {'' if errors[0]['stage'] == 'interrupt' else 'error: '}{errors[0]['message']}{more}\n"


def open_fds():
    """Names of the descriptors this process holds; Linux and macOS both list them in /dev/fd."""
    return set(os.listdir("/dev/fd"))


@contextmanager
def full_stdout(folder):
    """Popen options that give a child a standard output with no room left.

    Linux has /dev/full. macOS has no such device, so the child gets a file that is already at its size limit."""
    if os.access("/dev/full", os.W_OK) and os.uname().sysname == "Linux":
        with open("/dev/full", "wb") as sink:
            yield {"stdout": sink}
        return
    with open(Path(folder)/"full-stdout", "wb") as sink:
        sink.seek(_FULL)
        yield {"stdout": sink, "preexec_fn": lambda: resource.setrlimit(resource.RLIMIT_FSIZE, (_FULL, _FULL))}


def run_on_tty(command, *, timeout=HANG, **options):
    """Run a command with a terminal as its standard output; return the finished process and what it printed.

    macOS throws away what is still in the terminal when its last user closes it, so this reads while the child runs."""
    master, slave = pty.openpty()
    chunks, end = [], time.monotonic() + timeout
    try:
        child = subprocess.Popen(command, stdout=slave, stderr=subprocess.PIPE, **options)
        try:
            while child.poll() is None or select.select([master], [], [], 0)[0]:
                assert time.monotonic() < end, "the command did not finish in time"
                if select.select([master], [], [], 0.05)[0]:
                    chunks.append(os.read(master, 65536))
            stderr = child.stderr.read()
        finally:
            child.kill()
            child.wait()
            child.stderr.close()
    finally:
        os.close(slave)
        os.close(master)
    done = subprocess.CompletedProcess(command, child.returncode, b"".join(chunks), stderr)
    return done, done.stdout.decode().replace("\r\n", "\n")


@contextmanager
def deep_directory(root, parts, *, create=False):
    """Open root/parts... one name at a time, because macOS refuses a path over 1024 bytes."""
    current = os.open(root, os.O_RDONLY | os.O_DIRECTORY)
    try:
        for part in parts:
            if create:
                os.mkdir(part, dir_fd=current)
            following = os.open(part, os.O_RDONLY | os.O_DIRECTORY, dir_fd=current)
            os.close(current)
            current = following
        yield current
    finally:
        os.close(current)


def deep_write(root, path, data):
    *parents, name = path.split("/")
    with deep_directory(root, parents, create=True) as parent:
        fd = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600, dir_fd=parent)
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)


def deep_read(root, path):
    *parents, name = path.split("/")
    with deep_directory(root, parents) as parent:
        with os.fdopen(os.open(name, os.O_RDONLY, dir_fd=parent), "rb") as handle:
            return handle.read()


def needs_case_twins(folder):
    """Skip when this file system cannot hold two names that differ only by case (the macOS default)."""
    probe = Path(folder)/"Case-Probe"
    probe.mkdir()
    twin = (Path(folder)/"case-probe").exists()
    probe.rmdir()
    if twin:
        pytest.skip("this file system treats names that differ only by case as one name, so no collision can exist")
