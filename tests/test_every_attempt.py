"""Once the command has run its attempt goes on record, whatever it left behind and however TallyLock is told to stop."""
import io
import json
import os
from pathlib import Path
import pty
import select
import signal
import subprocess
import sys
import time

import pytest

from tallylock import canonical, command, filesystem, ledger, receipt, store
from tallylock.errors import TallyLockError
from tallylock.imports import lock as locks
from portable import HANG, LONG
from test_import_cli import FakeGit, call, deepeval_run, repo  # noqa: F401 - repo is a fixture
from test_stamps import lines, until


ENVIRONMENT = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1]/"src")}
PATIENT = f"command.STOP_WAIT = {LONG}"  # No test can wait that long, so what ends did not use the wait up.
SECRET = "refused-content-7f3a"
# git is a stub, because some test images have none. The first argument is code to run before TallyLock starts.
STUB = '''
import os, signal, sys, threading
from pathlib import Path
from tallylock import _http, cli, command, errors, ledger, store
cli._repo = Path.cwd
def offline(*_, **__):
    raise errors.TallyLockError("tests use no network", code=5)
_http.request = offline
ledger._git = lambda repo, args: {"rev-parse --is-inside-work-tree": b"true\\n",
                                  "rev-parse --verify HEAD": b"a1" * 20 + b"\\n"}.get(" ".join(args), b"")
exec(sys.argv[1])
raise SystemExit(cli.main(sys.argv[2:]))
'''


def intact(repo, plan_id, attempts):
    """The ledger and a receipt file made from it both check."""
    assert ledger.verify_ledger(repo, plan_id)["entries"] == attempts
    out = repo.parent/f"receipt-{attempts}.json"
    receipt.export(repo, plan_id, out)
    report = receipt.verify_file(out)
    assert (report["integrity"], report["code"]) == ("intact", 0)
    return report


@pytest.fixture
def program(tmp_path):
    folder = tmp_path/"work"
    folder.mkdir()
    (tmp_path/"stub.py").write_text(STUB)
    started = []

    def start(*argv, before=""):
        child = subprocess.Popen(tallylock(folder, *argv, before=before), cwd=folder, env=ENVIRONMENT,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True)
        started.append(child)
        return child
    yield folder, start
    for child in started:
        child.kill()
        child.wait()
        child.stdout.close()
        child.stderr.close()


def tallylock(folder, *argv, before=""):
    return [sys.executable, str(folder.parent/"stub.py"), before, *argv]


class Eval:
    """A repository whose eval is one line of Python."""

    def __init__(self, root, script):
        self.repo = root/"repo"
        self.repo.mkdir()
        self.outputs = self.repo/"out"
        self.git = FakeGit()
        self.argv = [sys.executable, "-c", f"import os, shutil, sys\n"
                     f"shutil.rmtree('out', ignore_errors=True); os.mkdir('out')\n{script}"]

    def plan(self, **options):
        return ledger.start_plan(self.repo, self.argv, git=self.git, **options)

    def run(self, **options):
        options = {"anchor": False, "tsa": False, "stdout": io.BytesIO(), "stderr": io.BytesIO(),
                   "outputs": self.outputs, **options}
        return ledger.run_attempt(self.plan(), **options)

    def stored(self):
        """Every byte TallyLock keeps, file names included."""
        root = self.repo/".tallylock"
        return b"\n".join(os.fsencode(path) + (path.read_bytes() if path.is_file() else b"") for path in root.rglob("*"))

    def intact(self, attempts):
        assert not list((self.repo/".tallylock/staging").glob("*"))
        intact(self.repo, self.plan().plan_id, attempts)


# The command line is recorded, so the content must not be readable in it.
WRITE = f"open({{}}, 'w').write(bytes.fromhex('{SECRET.encode().hex()}').decode())"
REFUSED = {
    "backslash": (WRITE.format(r"'out/a\\b.txt'"), "'outputs/a\\\\b.txt'"),
    "newline": (WRITE.format(r"'out/a\nb.txt'"), "'outputs/a\\nb.txt'"),
    "colon": (WRITE.format("'out/a:b.txt'"), "'outputs/a:b.txt'"),
    "trailing dot": (WRITE.format("'out/name.'"), "'outputs/name.'"),
    "split accent": (WRITE.format(r"'out/cafe\u0301.txt'"),
                     "'cafe\u0301.txt' is not NFC: its accents are separate characters, 'cafe\\u0301.txt'. Give the file the "
                     "composed name, for example with unicodedata.normalize('NFC', name) in Python"),
    "link": ("os.symlink('/elsewhere', 'out/latest')", "'latest' is a link"),
    "folder link": ("os.mkdir('out/a')\nos.symlink('a', 'out/b')", "'b' is a link"),
    "pipe": ("os.mkfifo('out/pipe')", "'pipe' is not a regular file"),
}


@pytest.mark.parametrize("name", REFUSED)
def test_refused_outputs_leave_a_failed_attempt_with_a_reason(tmp_path, name):
    script, message = REFUSED[name]
    project = Eval(tmp_path, f"open('out/good.txt', 'w').write('good')\n{script}\nprint('tallylock: score=0.5')")
    report = project.run()
    assert (report["outcome"], report["reason"], report["exit_code"]) == ("failed", "outputs refused", 0)
    assert message in report["message"] and "\n" not in report["message"]
    # The score it printed stays visible, but a failed attempt never counts toward the real score.
    assert report["score"] == {"numerator": 5, "denominator": 10}
    sealed = project.repo/report["receipt"]
    result = json.loads((sealed/"result.json").read_bytes())
    assert set(result["inventory"]) == {"stdout.log", "stderr.log", "score.json"}
    assert result["metadata"]["tallylock_attempt"]["outputs"] == "refused"
    assert SECRET.encode() not in project.stored()
    project.intact(1)
    second = project.run(outputs=None)
    assert (second["seq"], second["outcome"], second["recovered"]) == (2, "completed", [])
    project.intact(2)


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read every file")
def test_unreadable_outputs_and_score_file(tmp_path):
    project = Eval(tmp_path, f"{WRITE.format(repr('out/f'))}\nos.chmod('out/f', 0)\nprint('tallylock: score=0.5')")
    report = project.run()
    assert report["reason"] == "outputs refused" and report["message"] == "'f' could not be copied: Permission denied"
    (project.repo/"score.json").write_text('{"numerator": 1, "denominator": 2}')
    (project.repo/"score.json").chmod(0)
    report = project.run(outputs=None, score_file=project.repo/"score.json")
    assert (report["outcome"], report["score"]) == ("completed", None)
    project.intact(2)


@pytest.mark.skipif(sys.platform == "darwin", reason="macOS itself refuses a file name that is not UTF-8")
def test_an_output_name_that_is_not_utf8(tmp_path):
    report = Eval(tmp_path, "open(b'out/\\xff', 'w').close()").run()
    assert report["reason"] == "outputs refused" and report["message"].isascii()


def test_a_failing_command_keeps_its_own_reason(tmp_path):
    project = Eval(tmp_path, "os.symlink('x', 'out/l')\nsys.exit(3)")
    report = project.run()
    assert (report["outcome"], report["reason"], report["exit_code"]) == ("failed", "exit code 3", 3)
    assert "'l' is a link" in report["message"]
    project.intact(1)


@pytest.mark.parametrize("folder", [".", "..", ".tallylock", ".tallylock/plans"])
def test_an_outputs_folder_that_holds_the_record_is_refused_before_the_command_runs(tmp_path, folder):
    project = Eval(tmp_path, "open('ran', 'w').close()")
    with pytest.raises(TallyLockError, match="--outputs") as caught:
        project.run(outputs=project.repo/folder)
    assert caught.value.code == 2 and not (project.repo/"ran").exists()


@pytest.mark.parametrize("error", [TallyLockError("a limit was passed"), OSError(28, "No space left on device"),
                                   RuntimeError("a bug")])
@pytest.mark.parametrize("failures,files", [(1, 2), (2, 0)])
def test_any_failure_to_seal_still_leaves_a_failed_attempt(tmp_path, monkeypatch, error, failures, files):
    project, real, left = Eval(tmp_path, "print('hello')"), store.seal, [error] * failures

    def seal(*arguments, **options):
        if left:
            raise left.pop()
        return real(*arguments, **options)
    monkeypatch.setattr(store, "seal", seal)
    report = project.run(outputs=None)
    assert (report["outcome"], report["reason"]) == ("failed", "recording failed") and report["message"]
    result = json.loads((project.repo/report["receipt"]/"result.json").read_bytes())
    assert len(result["inventory"]) == files
    project.intact(1)


@pytest.mark.parametrize("which", [1, 2])
def test_no_thread_left_after_the_start_stops_the_command_and_records_it(tmp_path, monkeypatch, which):
    project = Eval(tmp_path, f"import time\nopen('eval.pid', 'w').write(str(os.getpid()))\ntime.sleep({2 * HANG})")
    calls, real = [], command.threading.Thread

    class Thread(real):
        def start(self):
            calls.append(self)
            if len(calls) == which:
                until(lambda: (project.repo/"eval.pid").exists() and (project.repo/"eval.pid").read_text())
                raise RuntimeError("can't start new thread")
            super().start()
    monkeypatch.setattr(command.threading, "Thread", Thread)
    began = time.monotonic()
    report = project.run(outputs=None)
    assert time.monotonic() - began < HANG / 3 and gone(pid(project.repo, "eval"))
    assert (report["outcome"], report["exit_code"]) == ("failed", -signal.SIGKILL)
    project.intact(1)


def broken_disk(monkeypatch, project, first, last):
    """Let the flushes numbered first to last after the end of the command fail; return a run's report or error."""
    ran, calls = command.run, []

    def sync(fd):
        if calls:
            calls.append(fd)
            if first < len(calls) <= last + 1:
                raise OSError(5, "Input/output error")

    def run(*arguments, **options):
        done = ran(*arguments, **options)
        calls.append(None)
        return done
    with monkeypatch.context() as patch:
        patch.setattr(filesystem, "sync", sync)
        patch.setattr(command, "run", run)
        try:
            return project.run(outputs=None), len(calls) - 1
        except TallyLockError as error:
            return error, len(calls) - 1


@pytest.mark.parametrize("lasting", [False, True])
def test_whichever_flush_fails_after_the_command_nothing_is_lost_silently(tmp_path, monkeypatch, lasting):
    monkeypatch.setattr(filesystem, "DURABLE", False)
    (tmp_path/"whole").mkdir()
    _, flushes = broken_disk(monkeypatch, Eval(tmp_path/"whole", "pass"), 0, 0)
    assert flushes > 40
    ends = set()
    # A lasting failure is the same from one step to the next, so fewer of those will do.
    for number in range(1, flushes + 1, 4 if lasting else 1):
        folder = tmp_path/str(number)
        folder.mkdir()
        project = Eval(folder, "pass")
        found, _ = broken_disk(monkeypatch, project, number, 10**6 if lasting else number)
        plan_id = project.plan().plan_id
        ledger.recover(project.repo, plan_id)
        checked = ledger.verify_ledger(project.repo, plan_id)
        assert checked["entries"] == 1, (number, found)
        if isinstance(found, dict):
            ends.add(found["outcome"])
        elif "could not be recorded" in found.message:
            assert lasting and checked["ledger"][0]["outcome"] == "aborted"
            ends.add("counted later, and said so")
        else:
            ends.add("finished by refresh")
        after = project.run(outputs=None)
        assert (after["seq"], after["outcome"]) == (2, "completed"), number
        project.intact(2)
    assert ends == ({"counted later, and said so", "finished by refresh"} if lasting else
                    {"completed", "failed", "finished by refresh"}), ends


def test_when_nothing_can_be_sealed_the_error_says_the_command_ran(tmp_path, monkeypatch):
    project = Eval(tmp_path, "print('hello')")
    monkeypatch.setattr(store, "seal", lambda *a, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")))
    with pytest.raises(TallyLockError, match="The command ran, but its attempt could not be recorded") as caught:
        project.run()
    assert "No space left on device" in caught.value.message and caught.value.code == 5


@pytest.mark.parametrize("target", [".tallylock/staging", ".tallylock/plans/*/attempts/run-1"])
def test_a_command_that_deletes_our_working_files_is_still_recorded(tmp_path, target):
    project = Eval(tmp_path, f"import glob, shutil\nfor path in glob.glob('{target}'): shutil.rmtree(path)")
    report = project.run(outputs=None)
    assert (report["outcome"], report["reason"]) == ("failed", "recording failed")
    project.intact(1)


def test_a_command_that_deletes_the_whole_record_is_named(tmp_path):
    project = Eval(tmp_path, "import shutil\nshutil.rmtree('.tallylock')")
    with pytest.raises(TallyLockError, match="the command deleted TallyLock's own files") as caught:
        project.run()
    assert caught.value.code == 5


def test_an_import_with_refused_outputs_is_a_failed_import_attempt(repo, capsys):
    (repo/"repo/out").mkdir()
    (repo/"repo/out/l").symlink_to("x")
    data = deepeval_run({"c1": 1, "c2": 1, "c3": 0}).decode()
    script = f"open({str(repo/'export.json')!r}, 'w').write({data!r})"
    code, report = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", str(repo/"lock.json"), "--import",
                        f"deepeval-test-run-v1:{repo/'export.json'}", "--outputs", str(repo/"repo/out"), "--",
                        sys.executable, "-c", script)
    assert "outcome" in report, report["errors"]
    assert (code, report["outcome"], report["reason"], report["score"]) == (3, "failed", "outputs refused", None)
    result = json.loads((repo/"repo"/report["receipt"]/"result.json").read_bytes())
    assert "import-source" in {item["role"] for item in result["inventory"].values()}
    assert intact(repo/"repo", report["plan_id"], 1)["import"]["state"] == "consistent"


def test_the_terminal_says_what_was_refused_and_exits_3(program):
    repo, start = program
    child = start("run", "--human", "--no-anchor", "--outputs", "out", "--", sys.executable, "-c",
                  "import os; os.mkdir('out'); os.symlink('x', 'out/l'); print('tallylock: score=0.5')")
    out, _ = child.communicate(timeout=HANG)
    assert child.returncode == 3
    assert b"failed (outputs refused)" in out and b"The outputs were not stored: 'l' is a link" in out


@pytest.mark.parametrize("where", ["_stage", "_finalize"])
def test_a_kill_while_sealing_never_blocks_the_plan(program, where):
    repo, start = program
    argv = ["run", "--json", "--no-anchor", "--", sys.executable, "-c", "print('tallylock: score=0.5')"]
    killed = start(*argv, before=f"store.{where} = lambda *a: os._exit(9)")
    killed.communicate(timeout=HANG)
    assert killed.returncode == 9 and lines(repo) == 0
    out, _ = start(*argv).communicate(timeout=HANG)
    report = json.loads(out)
    assert (report["code"], report["recovered"], report["seq"]) == (0, [1], 2)
    # A seal with a journal is finished; an attempt cut before that is counted without what it left.
    entry = json.loads(next(repo.glob(".tallylock/plans/*/ledger.jsonl")).read_bytes().splitlines()[0])
    assert (entry["outcome"], entry["score"] is None) == (("completed", False) if where == "_finalize" else ("aborted", True))
    intact(repo, report["plan_id"], 2)


def test_a_reader_that_goes_away_does_not_stop_the_eval(program):
    repo, _ = program
    script = "for i in range(60000): print('row', i)\nprint('tallylock: score=0.5')"
    argv = tallylock(repo, "run", "--human", "--no-anchor", "--", sys.executable, "-c", script)
    done = subprocess.run(["sh", "-c", '"$@" | head -1', "sh", *argv], cwd=repo, capture_output=True, timeout=HANG,
                          env=ENVIRONMENT)
    assert done.stdout == b"row 0\n" and b"Traceback" not in done.stderr
    entry = json.loads(next(repo.glob(".tallylock/plans/*/ledger.jsonl")).read_bytes())
    assert entry["outcome"] == "completed" and entry["score"] == {"numerator": 5, "denominator": 10}
    log = next(repo.glob(".tallylock/plans/*/attempts/run-1/artifacts/stdout.log")).read_bytes()
    assert log.count(b"\n") == 60001


def test_a_full_disk_while_the_eval_prints_does_not_stop_it(tmp_path):
    class Full(io.FileIO):
        def write(self, data):
            if self.tell() >= 100_000:
                raise OSError(28, "No space left on device")
            return super().write(bytes(data[:7000]))
    seen, stats = io.BytesIO(), {"bytes": 0, "captured": 0, "truncated": False}
    with Full(tmp_path/"log", "w") as log:
        code, stopped = command.run([sys.executable, "-c", "print('x' * 999_999)"], cwd=tmp_path, env=dict(os.environ),
                                    streams=[command.Stream(seen, log, stats), command.Stream(None, io.BytesIO(), dict(stats))],
                                    signals=command.Signals())
    assert (code, stopped, len(seen.getvalue())) == (0, None, 1_000_000)
    assert stats == {"bytes": 1_000_000, "captured": (tmp_path/"log").stat().st_size, "truncated": True}


# Signals. Each eval below writes one line to `signals` for each signal it gets, and starts a child of its own.

EVAL = f"""
import os, signal, subprocess, sys, time
name, stubborn, pause = sys.argv[1], 'stubborn' in sys.argv, 3 if 'slow' in sys.argv else .3
def note(number, frame):
    with open('signals', 'a') as log: log.write(f'{{name}} {{signal.Signals(number).name}}\\n')
    if not stubborn:
        time.sleep(pause)
        with open('signals', 'a') as log: log.write(f'{{name}} done\\n')
        os._exit(7)
for number in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP): signal.signal(number, note)
if name == 'eval':
    print('tallylock: score=0.5', flush=True)
    subprocess.Popen([sys.executable, __file__, 'helper', *sys.argv[2:]])
with open(f'{{name}}.pid', 'w') as mark: mark.write(str(os.getpid()))
end = time.monotonic() + {2 * HANG}
while time.monotonic() < end: time.sleep(.05)
"""


def pid(repo, name):
    path = repo/f"{name}.pid"
    until(lambda: path.exists() and path.read_text())
    return int(path.read_text())


def gone(number):
    """Not running. A dead process that nobody has collected yet (a zombie) still has its number."""
    state = subprocess.run(["ps", "-o", "state=", "-p", str(number)], capture_output=True, text=True).stdout.strip() \
        if sys.platform == "darwin" else process_state(number)
    return state[:1] in ("", "Z")


def process_state(number):
    try:
        return Path(f"/proc/{number}/stat").read_text().rpartition(")")[2].split()[0]
    except (FileNotFoundError, ProcessLookupError):
        return ""


def eval_command(repo, *options):
    (repo/"eval.py").write_text(EVAL)
    return ["run", "--json", "--no-anchor", "--repeat", "3", "--", sys.executable, "eval.py", "eval", *options]


def recorded(repo):
    entries = [json.loads(line) for line in next(repo.glob(".tallylock/plans/*/ledger.jsonl")).read_bytes().splitlines()]
    result = json.loads(next(repo.glob(f".tallylock/plans/*/attempts/run-{len(entries)}/result.json")).read_bytes())
    return entries, result


@pytest.mark.parametrize("sent", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_a_signal_to_tallylock_alone_stops_the_eval_and_is_recorded(program, sent):
    repo, start = program
    # The two seconds for the terminal's own Ctrl-C must not apply here, or this would never end.
    child = start(*eval_command(repo), before=f"{PATIENT}; command.TERMINAL_WAIT = {LONG}")
    processes = [pid(repo, name) for name in ("eval", "helper")]
    child.send_signal(sent)
    out, _ = child.communicate(timeout=HANG)
    assert child.returncode == 128 + sent and all(map(gone, processes))
    # Each process gets the signal once and has time to finish what it does.
    assert sorted((repo/"signals").read_text().splitlines()) == sorted(
        f"{name} {what}" for name in ("eval", "helper") for what in (sent.name, "done"))
    entries, result = recorded(repo)
    assert [(item["outcome"], item["exit_code"]) for item in entries] == [("aborted", 7)]
    assert result["reason"] == f"interrupted by {sent.name}" and result["score"]["aggregate"]["numerator"] == 5
    report = json.loads(out)
    assert report["code"] == 128 + sent
    assert report["errors"][0]["message"] == (
        "Command interrupted. It is recorded as attempt 1 of this plan. 2 of the 3 runs were not started. To do them, give the "
        "same command with --repeat 2")
    intact(repo, entries[0]["plan_id"], 1)
    out, _ = start("score", "--json").communicate(timeout=HANG)
    assert json.loads(out)["plan"]["completed"] == 0


def test_an_eval_that_does_not_listen_is_killed_after_the_stated_time(program):
    repo, start = program
    child = start(*eval_command(repo, "stubborn"))
    processes = [pid(repo, name) for name in ("eval", "helper")]
    began = time.monotonic()
    child.send_signal(signal.SIGTERM)
    child.communicate(timeout=HANG)
    assert time.monotonic() - began >= command.STOP_WAIT
    assert child.returncode == 143 and all(map(gone, processes))
    assert [(item["outcome"], item["exit_code"]) for item in recorded(repo)[0]] == [("aborted", -signal.SIGKILL)]


def test_a_second_signal_does_not_wait(program):
    repo, start = program
    child = start(*eval_command(repo, "stubborn"), before=PATIENT)
    processes = [pid(repo, name) for name in ("eval", "helper")]
    child.send_signal(signal.SIGINT)
    until(lambda: (repo/"signals").exists() and len((repo/"signals").read_text().splitlines()) == 2)
    assert child.poll() is None and not any(map(gone, processes))
    # TallyLock noted the time before it passed the first one on, so now this is long enough at any speed.
    time.sleep(command.AGAIN)
    child.send_signal(signal.SIGINT)
    child.communicate(timeout=HANG)
    assert child.returncode == 130 and all(map(gone, processes))
    assert recorded(repo)[0][0]["outcome"] == "aborted"


class Terminal:
    """TallyLock in the foreground of a terminal of its own, as a shell starts it."""

    def __init__(self, repo, arguments, before=""):
        self.pid, self.master = pty.fork()
        if self.pid == 0:
            os.chdir(repo)
            os.execve(sys.executable, tallylock(Path(repo), *arguments, before=before), ENVIRONMENT)
        self.text, self.code = b"", None

    def read(self, condition, limit=HANG):
        end = time.monotonic() + limit
        while not condition():
            assert time.monotonic() < end, self.text
            if select.select([self.master], [], [], .05)[0]:
                try:
                    self.text += os.read(self.master, 65536)
                except OSError:
                    pass  # Linux says so when the last user of the terminal is gone.

    def ended(self):
        if self.code is None:
            found, status = os.waitpid(self.pid, os.WNOHANG)
            self.code = os.waitstatus_to_exitcode(status) if found else None
        return self.code is not None

    def close(self):
        if not self.ended():
            os.kill(self.pid, signal.SIGKILL)
            os.waitpid(self.pid, 0)
        os.close(self.master)


@pytest.fixture
def terminal():
    opened = []

    def start(*arguments):
        opened.append(Terminal(*arguments))
        return opened[-1]
    yield start
    for item in opened:
        item.close()


def test_ctrl_c_in_a_terminal_reaches_the_eval_once(program, terminal):
    repo, _ = program
    # The eval takes its time to stop, so a second signal from TallyLock would still find it.
    run = terminal(repo, eval_command(repo, "slow"), f"{PATIENT}; command.TERMINAL_WAIT = {LONG}")
    run.read(lambda: (repo/"helper.pid").exists() and (repo/"eval.pid").exists())
    processes = [pid(repo, name) for name in ("eval", "helper")]
    os.write(run.master, b"\x03")
    run.read(run.ended)
    assert run.code == 130 and all(map(gone, processes))
    assert sorted((repo/"signals").read_text().splitlines()) == [
        "eval SIGINT", "eval done", "helper SIGINT", "helper done"]
    entries, result = recorded(repo)
    assert len(entries) == 1 and result["reason"] == "interrupted by SIGINT"


@pytest.mark.parametrize("sent", [signal.SIGINT, signal.SIGTERM])
def test_a_signal_to_tallylock_alone_in_a_terminal_stops_the_eval_too(program, terminal, sent):
    repo, _ = program
    run = terminal(repo, eval_command(repo), PATIENT)
    run.read(lambda: (repo/"helper.pid").exists() and (repo/"eval.pid").exists())
    processes = [pid(repo, name) for name in ("eval", "helper")]
    os.kill(run.pid, sent)
    run.read(run.ended)
    assert run.code == 128 + sent and all(map(gone, processes))
    assert f"eval {sent.name}" in (repo/"signals").read_text()
    assert recorded(repo)[1]["reason"] == f"interrupted by {sent.name}"


def test_an_eval_can_still_read_the_keyboard(program, terminal):
    repo, _ = program
    run = terminal(repo, ["run", "--human", "--no-anchor", "--", sys.executable, "-c",
                          "print('name?', flush=True); print('hello', input()); print('tallylock: score=1')"])
    run.read(lambda: b"name?" in run.text)
    os.write(run.master, b"world\n")
    run.read(run.ended)
    assert run.code == 0 and b"hello world" in run.text


RAW = "import os, sys, time, tty; tty.setraw(0); open('raw', 'w').close(); "
# TallyLock itself compares the settings at its end, while the terminal is still open. macOS sets PENDIN by itself.
COMPARE = """
import atexit, termios
def settings():
    found = termios.tcgetattr(0)
    found[3] &= ~getattr(termios, 'PENDIN', 0)
    return found
atexit.register(lambda before: open('after', 'w').write(str(settings() == before)), settings())
"""


@pytest.mark.parametrize("end,code", [(f"time.sleep({2 * HANG})", 143), ("os.kill(os.getpid(), 9)", 137), ("sys.exit(0)", 0)])
def test_the_terminal_gets_its_settings_back_however_the_command_ends(program, terminal, end, code):
    repo, _ = program
    run = terminal(repo, ["run", "--json", "--no-anchor", "--", sys.executable, "-c", RAW + end], COMPARE)
    run.read((repo/"raw").exists)
    if code == 143:
        os.kill(run.pid, signal.SIGTERM)
    run.read(run.ended)
    assert run.code == code and (repo/"after").read_text() == "True"
    assert recorded(repo)[0]


def test_a_program_left_behind_that_holds_the_output_is_named_and_ctrl_c_ends_the_wait(program):
    repo, start = program
    run = start("run", "--json", "--no-anchor", "--", "sh", "-c", f"sleep {2 * HANG} & echo $! > helper.pid; echo done",
                before="command.HELD_WAIT, command.LOOK = 1, .2")
    text = b""
    while b"Ctrl-C" not in text:
        assert select.select([run.stderr], [], [], HANG)[0]
        text += os.read(run.stderr.fileno(), 65536)
    assert b"The command has ended, but a program that it started still holds its output open" in text
    helper = pid(repo, "helper")
    run.send_signal(signal.SIGINT)
    run.communicate(timeout=HANG)
    assert run.returncode == 130 and gone(helper)
    entries, result = recorded(repo)
    assert len(entries) == 1 and (result["outcome"], result["reason"]) == ("aborted", "interrupted by SIGINT")


def test_a_short_wait_for_a_program_left_behind_says_nothing(program):
    repo, start = program
    run = start("run", "--json", "--no-anchor", "--", "sh", "-c", "sleep .2 & echo done", before="command.LOOK = .1")
    _, err = run.communicate(timeout=HANG)
    assert run.returncode == 0 and b"note" not in err


LEFT = "Command interrupted. 2 of the 3 runs were not started. To do them, give the same command with --repeat 2"


@pytest.mark.parametrize("options, message", [
    (["--no-anchor", "--repeat", "3"], LEFT), (["--repeat", "3"], LEFT), (["--no-anchor"], "Command interrupted"),
    ([], "Stopped waiting for timestamps. Every finished run is recorded")])
def test_a_signal_while_a_finished_run_is_recorded_waits_for_the_record(program, options, message):
    repo, start = program
    run = start("run", "--json", *options, "--", sys.executable, "-c",
                "print('tallylock: score=0.5')", before="real = store.seal\n"
                "def seal(*a, **k): os.kill(os.getpid(), signal.SIGINT); return real(*a, **k)\nstore.seal = seal")
    out, _ = run.communicate(timeout=HANG)
    assert run.returncode == 130 and json.loads(out)["errors"][0]["message"] == message
    assert [(item["outcome"], item["exit_code"]) for item in recorded(repo)[0]] == [("completed", 0)]


def test_a_signal_before_the_command_starts_records_nothing_and_runs_nothing(program):
    repo, start = program
    run = start("run", "--json", "--no-anchor", "--", sys.executable, "-c", "open('ran', 'w')",
                before="real = command.run\n"
                "def run(*a, **k): os.kill(os.getpid(), signal.SIGTERM); return real(*a, **k)\ncommand.run = run")
    run.communicate(timeout=HANG)
    assert run.returncode == 143 and not (repo/"ran").exists() and lines(repo) == 0


def test_a_program_whose_parent_is_gone_is_stopped_with_its_group(program):
    repo, start = program
    child = start("run", "--json", "--no-anchor", "--", "sh", "-c",
                  f"(sleep {2 * HANG} & echo $! > helper.pid); echo $$ > eval.pid; exec sleep {2 * HANG}")
    processes = [pid(repo, name) for name in ("eval", "helper")]
    until(lambda: parent(processes[1]) != processes[0])
    child.send_signal(signal.SIGTERM)
    child.communicate(timeout=HANG)
    assert child.returncode == 143 and all(map(gone, processes))


def parent(number):
    return int(subprocess.run(["ps", "-o", "ppid=", "-p", str(number)], capture_output=True, text=True, check=True).stdout)


def test_a_dead_command_does_not_use_up_the_wait(program):
    # A program with a session of its own holds the output, so the dead command is not collected yet. It must not count as
    # alive.
    repo, start = program
    child = start("run", "--json", "--no-anchor", "--", sys.executable, "-c", "import os, subprocess\n"
                  f"helper = subprocess.Popen(['sleep', '{2 * HANG}'], start_new_session=True)\n"
                  "open('helper.pid', 'w').write(str(helper.pid)); open('eval.pid', 'w').write(str(os.getpid()))", before=PATIENT)
    number, helper = (pid(repo, name) for name in ("eval", "helper"))
    try:
        until(lambda: gone(number))
        child.send_signal(signal.SIGTERM)
        child.communicate(timeout=HANG)
    finally:
        os.kill(helper, signal.SIGKILL)
    assert child.returncode == 143 and recorded(repo)[1]["reason"] == "interrupted by SIGTERM"


def test_an_interrupted_import_run_is_not_imported(program):
    # The export is complete when the signal comes. A run that was stopped must not count with it.
    repo, start = program
    lock = locks.build("deepeval-test-run-v1", ["c1"], "golden", {"conditions": [
        {"name": "Exact Match", "source": "any", "test": ">=", "value": "1"}]})
    (repo/"lock.json").write_bytes(canonical.dumps(lock))
    (repo/"ready.json").write_bytes(deepeval_run({"c1": 1}))
    child = start("run", "--json", "--no-anchor", "--lock", "lock.json", "--import", "deepeval-test-run-v1:export.json", "--",
                  "sh", "-c", "cat ready.json > export.json; echo $$ > eval.pid; exec sleep " + str(2 * HANG))
    pid(repo, "eval")
    child.send_signal(signal.SIGINT)
    child.communicate(timeout=HANG)
    assert child.returncode == 130
    entries, result = recorded(repo)
    assert (entries[0]["outcome"], entries[0]["score"], result["reason"]) == ("aborted", None, "interrupted by SIGINT")
    assert set(result["inventory"]) == {"stdout.log", "stderr.log"}
    assert "import_normalized_sha256" not in result["metadata"]["tallylock_attempt"]


def test_an_ignored_signal_stays_ignored(program):
    repo, start = program
    run = start("run", "--json", "--no-anchor", "--", sys.executable, "-c",
                "import os, signal, time; os.kill(os.getppid(), signal.SIGHUP); time.sleep(.5)",
                before="signal.signal(signal.SIGHUP, signal.SIG_IGN)")
    run.communicate(timeout=HANG)
    assert run.returncode == 0 and recorded(repo)[0][0]["outcome"] == "completed"


def test_the_handlers_are_put_back(tmp_path):
    before = [signal.getsignal(number) for number in command.SIGNALS]
    Eval(tmp_path, "pass").run()
    assert [signal.getsignal(number) for number in command.SIGNALS] == before
