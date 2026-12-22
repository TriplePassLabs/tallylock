"""Kill TallyLock before every single change that it makes to the drive, and see what the next command makes of it.

python kill_points.py FOLDER WORKERS [AGAIN [FIRST LAST]]   Prints one JSON line: the number of places and what went wrong.
A fork for each try keeps this quick: TallyLock is loaded once. The changes are the calls of os below, so a kill between
two of them, where nothing was flushed yet, is a place of its own. A kill inside one call is the drive's business."""
import json
import os
from pathlib import Path
import shutil
import signal
import sys
import time

from tallylock import _http, cli, errors, ledger, receipt

CHANGES = ("link", "unlink", "remove", "rename", "replace", "mkdir", "rmdir", "write", "fsync", "ftruncate", "utime")
RUN = ["run", "--json", *os.environ.get("KILL_OPTIONS", "--no-anchor").split(), "--",
       "sh", "-c", "echo x >> ran; echo 'tallylock: score=0.5'"]
GIT = {"rev-parse --is-inside-work-tree": b"true\n", "rev-parse --verify HEAD": b"a1" * 20 + b"\n"}


def offline(*_, **__):
    raise errors.TallyLockError("tests use no network", code=5)


def arm(stop, note):
    """Count the changes, end before number `stop`, and write the count down."""
    seen = [0]

    def watch(real, counts=lambda *_: True):
        def call(*args, **kwargs):
            if counts(*args):
                seen[0] += 1
                if seen[0] == stop:
                    os.kill(os.getpid(), signal.SIGKILL)
            return real(*args, **kwargs)
        return call
    for name in CHANGES:
        setattr(os, name, watch(getattr(os, name)))
    os.open = watch(os.open, lambda path, flags, *_: flags & (os.O_CREAT | os.O_TRUNC))
    return lambda: Path(note).write_text(str(seen[0]))


def command(folder, arguments, stop=None):
    """(exit code, standard output) of one TallyLock command in a process of its own."""
    out = folder.parent/"out.txt"
    pid = os.fork()
    if pid == 0:
        os.setsid()
        os.chdir(folder)
        for fd in (1, 2):
            os.dup2(os.open(out if fd == 1 else os.devnull, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), fd)
        done = arm(stop, folder.parent/"changes.txt") if stop is not None else lambda: None
        code = cli.main(arguments)
        sys.stdout.flush()
        done()
        os._exit(code)
    return os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]), out.read_text(errors="replace")


def wrong(folder, stop, again):
    """Kill at one place, with `again` a second time while the next run cleans up, go on, and say what is not as it
    should be."""
    folder.mkdir(parents=True)
    ran = lambda: (folder/"ran").read_text().count("x") if (folder/"ran").exists() else 0  # noqa: E731
    code, _ = command(folder, RUN, stop)
    if code != -signal.SIGKILL:
        return f"it was not killed, exit {code}"
    plans, kills = folder/".tallylock/plans", 1
    if again:
        code, out = command(folder, RUN, 1 + stop * 7 % 150)
        if code not in (0, -signal.SIGKILL):
            return f"the run to be killed, exit {code}: {json.loads(out)['errors']}"
        kills += code != 0
    code, out = command(folder, ["score", "--json"])
    if code and not (told := json.loads(out)["errors"][0]["message"]).count("tallylock run"):
        return f"score, exit {code}, does not say how to go on: {told}"
    if stop % 2 and plans.is_dir() and any(plans.glob("*/ledger.jsonl")):
        code, out = command(folder, ["refresh", "--json"])
        if code:
            return f"refresh, exit {code}: {json.loads(out)['errors']}"
    code, out = command(folder, RUN)
    if code:
        return f"run, exit {code}: {json.loads(out)['errors'] if out else out}"
    found = [path for path in plans.iterdir() if (path/"manifest.json").exists()]
    if len(found) != 1:
        return f"{len(found)} plans"
    listed, end = ledger.verify_ledger(folder, found[0].name)["entries"], time.monotonic() + 60
    # The killed run's command goes on alone for a moment. A kill just before its start counts a run that never began.
    while not listed - kills <= ran() <= listed and time.monotonic() < end:
        time.sleep(.01)
    if not listed - kills <= ran() <= listed:
        return f"{ran()} commands ran and {listed} are listed"
    receipt.export(folder, found[0].name, folder.parent/"receipt.json")
    if (report := receipt.verify_file(folder.parent/"receipt.json"))["code"]:
        return f"the receipt file: {report}"
    left = [str(path.relative_to(folder)) for path in folder.rglob("*")
            if path.name.startswith(".prove-tmp-") or path.name.endswith(".tmp") or path.name == "run-started.json"]
    left += [f"plan {path.name}" for path in plans.iterdir() if path not in found]
    return f"left behind: {left}" if left else None


def main(root, workers, again=0, first=1, last=None):
    cli._repo, _http.request = Path.cwd, offline
    ledger._git = lambda repo, args: GIT.get(" ".join(args), b"")
    root = Path(root)
    (root/"whole/work").mkdir(parents=True)
    code, out = command(root/"whole/work", RUN, 0)
    assert code == 0, out
    places = int((root/"whole/changes.txt").read_text())
    children = []
    for worker in range(workers):
        pid = os.fork()
        if pid == 0:
            bad = {}
            for stop in range(first + worker, (last or places) + 1, workers):
                if (problem := wrong(root/str(stop)/"work", stop, again)) is not None:
                    bad[stop] = problem
                shutil.rmtree(root/str(stop))
            (root/f"bad-{worker}.json").write_text(json.dumps(bad))
            os._exit(0)
        children.append(pid)
    ends = [os.waitstatus_to_exitcode(os.waitpid(pid, 0)[1]) for pid in children]
    bad = {int(key): value for path in root.glob("bad-*.json") for key, value in json.loads(path.read_text()).items()}
    print(json.dumps({"places": places, "workers": ends, "bad": dict(sorted(bad.items()))}))


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), *map(int, sys.argv[3:]))
