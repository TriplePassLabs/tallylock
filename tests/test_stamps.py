"""Background timestamps: local fake services that are slow, failing, hanging or wrong, and kills in the middle."""
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import io
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

import pytest

from tallylock import _http, canonical, cli, command, ledger, ledgerstore, registry, rfc3161, stamps
from tallylock.errors import TallyLockError
from portable import HANG, LONG
from test_ledger import Project
from test_rfc3161 import Forge
from test_transport import reply


SCORE = {"stdout": "tallylock: score=0.5\n"}
SRC = Path(__file__).resolve().parents[1]/"src"
# Every kind that makes the check of a receipt file fail, and what a run says when a service sends it.
DAMAGED = {"malformed": "ends early", "rejected": "refused the request", "digest": "changed after signing",
           "binding": "names a different signing certificate", "signature": "signature is not valid",
           "expired": "not valid at the stamped time"}


class Service:
    """A fake timestamp service. The path says how it behaves and may change between requests."""

    def __init__(self, forge):
        self.forge, self.released = forge, threading.Event()
        self.behavior, self.calls, self.active, self.most = {}, [], {}, {}
        self.lock = threading.Lock()
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["Content-Length"]))
                name = self.path.strip("/")
                with service.lock:
                    service.calls.append(name)
                    service.active[name] = service.active.get(name, 0) + 1
                    service.most[name] = max(service.most.get(name, 0), service.active[name])
                try:
                    service.answer(self, service.behavior.get(name, name), body)
                except OSError:
                    pass  # The client went away.
                finally:
                    with service.lock:
                        service.active[name] -= 1

            def log_message(self, *args):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def let_go(self):
        """End every silent request, and wait until the server is done with it."""
        self.released.set()
        until(lambda: not any(self.active.values()))
        self.released.clear()

    def answer(self, handler, behavior, body):
        if behavior == "hang":
            self.released.wait(2 * HANG)
        if behavior == "slow":
            time.sleep(.6)
        if behavior in ("hang", "refuse"):
            handler.send_response(400)
            handler.end_headers()
            return
        digest, size = body[24:56], body[57]
        nonce = int.from_bytes(body[58:58 + size], "big")
        data = (self.forge.failing(behavior, digest, nonce=nonce) if behavior in DAMAGED else
                self.forge.reply(digest, nonce=nonce + (behavior == "wrong")))
        handler.send_response(200)
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)

    def url(self, name, host="127.0.0.1"):
        return f"http://{host}:{self.port}/{name}"


@pytest.fixture
def service(monkeypatch):
    # No answer is late here, however busy the machine is. A test of a limit sets its own.
    monkeypatch.setitem(_http.request.__kwdefaults__, "timeout_seconds", HANG)
    monkeypatch.setattr(stamps, "REQUEST_LIMIT", HANG)
    monkeypatch.setattr(stamps, "REFRESH_WAIT", HANG)
    monkeypatch.setitem(stamps.Stamper.__init__.__kwdefaults__, "limit", HANG)
    forge = Forge(label="Local")
    monkeypatch.setattr(rfc3161, "trusted_roots", lambda: (forge.root,))
    found = Service(forge)
    yield found
    found.released.set()
    found.server.shutdown()
    found.server.server_close()


def attempts(project, plan, count, **options):
    options.setdefault("anchor", False)
    return ledger.run_attempts(plan, count, stdout=io.BytesIO(), stderr=io.BytesIO(), tsa=True, **options)


def pending(plan):
    path = plan.directory/stamps.PENDING_FILE
    return json.loads(path.read_bytes())["heads"] if path.exists() else {}


def tokens(project, plan):
    return [(item["seq"], item["tsa"], item["state"]) for item in
            ledger.verify_ledger(project.repo, plan.plan_id)["instant_timestamps"]]


def test_the_next_attempt_does_not_wait_for_stamps_and_every_head_gets_its_own(tmp_path, service):
    project = Project(tmp_path, [SCORE] * 4)
    plan = project.plan()
    recorded = threading.Event()

    def after_the_last_attempt(origin, commitment, **_):
        # A run that waits for its stamps before the next attempt can never get past this.
        assert recorded.wait(HANG)
        return reply(commitment, origin)

    def watch():
        while not (plan.directory/"ledger.jsonl").exists() or len((plan.directory/"ledger.jsonl").read_bytes().splitlines()) < 4:
            time.sleep(.02)
        recorded.set()
    threading.Thread(target=watch, daemon=True).start()
    reports = attempts(project, plan, 4, anchor=True, calendar_submit=after_the_last_attempt,
                       tsas=[service.url("ok"), service.url("other", "localhost")])
    assert [item["seq"] for item in reports] == [1, 2, 3, 4]
    assert all(item["instant"]["state"] == "stamped" and item["anchor"]["submitted"] for item in reports)
    assert tokens(project, plan) == [(seq, host, "verified") for seq in (1, 2, 3, 4) for host in ("127.0.0.1", "localhost")]
    checked = ledger.verify_ledger(project.repo, plan.plan_id)
    assert [item["seq"] for item in checked["anchors"]] == [1, 2, 3, 4]
    assert pending(plan) == {}


def test_services_are_asked_together_but_each_has_one_request_at_a_time(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 3)
    plan = project.plan()
    together, state, most = threading.Barrier(4, timeout=HANG), {}, {}
    lock, order = threading.Lock(), []

    def submit(origin, commitment, **_):
        with lock:
            state[origin] = state.get(origin, 0) + 1
            most[origin] = max(most.get(origin, 0), state[origin])
        together.wait()  # Passes only while all four calendars are being asked.
        with lock:
            state[origin] -= 1
        return reply(commitment, origin)
    writers, real = set(), stamps.write_file

    def write(path, data, **options):
        if path.name != stamps.PENDING_FILE:
            writers.add(threading.get_ident())
            order.append(path.name)
        real(path, data, **options)
    monkeypatch.setattr(stamps, "write_file", write)
    ledger.run_attempts(plan, 3, stdout=io.BytesIO(), stderr=io.BytesIO(), tsa=False, calendar_submit=submit)
    assert set(most.values()) == {1} and len(most) == 4
    assert len(writers) == 1 and threading.get_ident() not in writers
    assert sorted(order) == ["ledger-head-1.ots", "ledger-head-2.ots", "ledger-head-3.ots"]


def test_the_newest_head_goes_first_because_it_covers_the_others(tmp_path):
    asked, first = [], threading.Event()

    def submit(origin, commitment, **_):
        asked.append(commitment)
        first.wait(HANG)
        return reply(commitment, origin)
    with stamps.Stamper(tmp_path, submit=submit) as stamper:
        stamper.ask(1, "11" * 32, origins=ledger.DEFAULT_AGGREGATORS[:1])
        while not asked:
            time.sleep(.01)
        stamper.ask(2, "22" * 32, origins=ledger.DEFAULT_AGGREGATORS[:1])
        stamper.ask(3, "33" * 32, origins=ledger.DEFAULT_AGGREGATORS[:1])
        first.set()
    order = {ledger.timestamping._fresh_stamp(head.digest, head.nonce)[1]: seq for seq, head in stamper.heads.items()}
    assert [order[commitment] for commitment in asked] == [1, 3, 2]


def test_the_wait_ends_and_a_hanging_service_stays_pending_until_refresh(tmp_path, service, monkeypatch):
    monkeypatch.setattr(stamps, "REQUEST_LIMIT", 2 * HANG)
    urls = [service.url("ok"), service.url("sometimes", "localhost")]
    service.behavior["sometimes"] = "hang"
    for limit in (1, 5, 25, 125):
        monkeypatch.setattr(stamps.Stamper.__init__, "__kwdefaults__", {"submit": None, "post": None, "limit": limit})
        (tmp_path/str(limit)).mkdir()
        project = Project(tmp_path/str(limit), [SCORE] * 3)
        plan = project.plan()
        started = time.monotonic()
        report = attempts(project, plan, 3, tsas=urls)[-1]
        # The silent service is silent for much longer than that.
        assert time.monotonic() - started < limit + HANG / 3
        if len(tokens(project, plan)) == 3:
            break
        service.let_go()  # A busy machine may need longer for the service that does answer.
    assert report["outcome"] == "completed" and report["instant"]["state"] == "pending"
    assert [(item["tsa"], item["state"], item["reason"]) for item in report["instant"]["tsas"]] == [
        ("127.0.0.1", "stamped", None), ("localhost", "pending", None)]
    assert tokens(project, plan) == [(seq, "127.0.0.1", "verified") for seq in (1, 2, 3)]
    assert pending(plan) == {str(seq): {"calendars": False, "services": ["localhost"]} for seq in (1, 2, 3)}
    assert b"http" not in (plan.directory/stamps.PENDING_FILE).read_bytes()
    # The standard services are not the ones this run named, so a plain refresh connects to nobody.
    before = len(service.calls)
    assert set(ledger.finish_stamps(project.repo, plan.plan_id)) == {1, 2, 3}
    assert len(service.calls) == before
    service.behavior["sometimes"] = "ok"
    service.let_go()
    assert ledger.finish_stamps(project.repo, plan.plan_id, tsas=urls) == {}
    assert tokens(project, plan) == [(seq, host, "verified") for seq in (1, 2, 3) for host in ("127.0.0.1", "localhost")]
    assert not (plan.directory/stamps.PENDING_FILE).exists()
    assert service.most["sometimes"] == 1


@pytest.mark.parametrize("behavior,reason", [("wrong", "does not answer this request"), ("refuse", "unsuccessful status"),
                                             *DAMAGED.items()])
def test_a_wrong_or_refused_stamp_is_never_stored_and_can_be_finished(tmp_path, service, behavior, reason):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    service.behavior["one"] = behavior
    report = attempts(project, plan, 1, tsas=[service.url("one")])[0]
    assert report["instant"]["state"] == "failed" and reason in report["instant"]["tsas"][0]["reason"]
    assert not list(plan.directory.glob("*.tsr"))
    assert pending(plan) == {"1": {"calendars": False, "services": ["127.0.0.1"]}}
    service.behavior["one"] = "ok"
    assert ledger.finish_stamps(project.repo, plan.plan_id, tsas=[service.url("one")]) == {}
    assert tokens(project, plan) == [(1, "127.0.0.1", "verified")]


@pytest.mark.parametrize("limit", [3, 30, 120])
def test_the_final_wait_is_never_longer_than_its_limit(tmp_path, monkeypatch, limit):
    assert stamps.Stamper.__init__.__kwdefaults__["limit"] == stamps.FINAL_WAIT == 30
    release = threading.Event()
    stamper = stamps.Stamper(tmp_path, submit=lambda *_, **__: release.wait(HANG), limit=limit)
    stamper.ask(1, "11" * 32, origins=ledger.DEFAULT_AGGREGATORS[:1])
    waited, wait_for = [], stamper._changed.wait_for

    def at_once(condition, timeout=None):
        if timeout is None:
            return wait_for(condition)
        waited.append(timeout)
        return condition()
    monkeypatch.setattr(stamper._changed, "wait_for", at_once)
    stamper._wait()
    release.set()
    stamper.close()
    assert sum(waited) == limit


def test_every_step_waits_as_long_as_it_is_told(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 4)
    plan, limits = project.plan(), []
    monkeypatch.setattr(stamps.Stamper, "_wait", lambda self: limits.append(self.limit))

    def down(*_, **__):
        raise TallyLockError("down", code=5)

    def steps(**wait):
        limits.clear()
        quiet = {"stdout": io.BytesIO(), "stderr": io.BytesIO(), "anchor": False, **wait}
        ledger.run_attempts(plan, 1, **quiet)
        ledger.run_attempt(plan, **quiet)
        ledger.finish_stamps(project.repo, plan.plan_id, tsas=["http://one.test"], post=down, **wait)
        ledger.timestamp_head(project.repo, plan.plan_id, tsas=["http://one.test"], post=down, **wait)
        return list(limits)
    assert steps() == [30, 30, 120, 30]
    assert steps(wait=7) == [7] * 4


def test_a_service_that_fails_while_the_run_waits_is_not_asked_for_every_older_head(tmp_path):
    asked = []

    def post(url, body, **_):
        asked.append(url)
        until(lambda: stamper._finishing)
        raise TallyLockError("down", code=5)
    stamper = stamps.Stamper(tmp_path, post=post)
    for seq in range(1, 6):
        stamper.ask(seq, f"{seq:064x}", services=[("http://one.test", "one.test")])
        until(lambda: asked)
    stamper.__exit__(None, None, None)
    # The first head was under way already. The newest covers it and the others, so only that one is still asked for.
    assert len(asked) == 2
    assert [stamper.heads[seq].tokens[0]["state"] for seq in range(1, 6)] == ["failed", "pending", "pending", "pending", "failed"]


def test_a_silent_request_for_an_older_head_gives_way_to_the_newest(tmp_path, service, monkeypatch):
    monkeypatch.setattr(stamps, "GIVE_WAY", .5)
    service.behavior["one"] = "hang"
    with stamps.Stamper(tmp_path, limit=HANG) as stamper:
        for seq in (1, 2, 3):
            stamper.ask(seq, f"{seq:064x}", services=[(service.url("one"), "127.0.0.1")])
            while not service.calls:
                time.sleep(.01)
        service.behavior["one"] = "ok"
    # A request that does not give way fails in the end, and then the oldest head has no stamp.
    assert [stamper.heads[seq].tokens[0]["state"] for seq in (1, 2, 3)] == ["stamped"] * 3
    assert len(service.calls) == 4
    times = [stamps.token_path(tmp_path, seq, "127.0.0.1").stat().st_mtime_ns for seq in (3, 2, 1)]
    assert times == sorted(times)


def test_refresh_asks_for_the_newest_head_first(tmp_path):
    project = Project(tmp_path, [SCORE] * 4)
    plan = project.plan()

    def down(url, body, **_):
        raise TallyLockError("down", code=5)
    attempts(project, plan, 4, tsas=["http://one.test"], tsa_post=down)
    asked = []

    def post(url, body, **_):
        asked.append(body[24:56])
        time.sleep(.1)
        return down(url, body)
    ledger.finish_stamps(project.repo, plan.plan_id, tsas=["http://one.test"], post=post)
    newest = hashlib.sha256((plan.directory/"ledger.jsonl").read_bytes().splitlines()[-1]).digest()
    assert asked[0] == newest


def test_three_calendars_are_enough_when_the_fourth_is_down(tmp_path):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()

    def submit(origin, commitment, **_):
        if origin == ledger.DEFAULT_AGGREGATORS[0]:
            raise TallyLockError("down", code=5)
        return reply(commitment, origin)
    report = ledger.run_attempts(plan, 1, stdout=io.BytesIO(), stderr=io.BytesIO(), tsa=False, calendar_submit=submit)[0]
    assert report["anchor"] == {"state": "pending", "submitted": True, "seq": 1,
                                "proof": f".tallylock/plans/{plan.plan_id}/ledger-head-1.ots"}
    head = ledger.ledger_head(project.repo, plan.plan_id)
    assert ledger.anchors.inspect((plan.directory/"ledger-head-1.ots").read_bytes(), head)["pending_count"] == 3
    assert pending(plan) == {}


def test_a_stop_does_not_wait_for_the_stamps_but_an_error_does(tmp_path):
    release = threading.Event()

    def submit(origin, commitment, **_):
        release.wait(2 * HANG)
        return reply(commitment, origin)
    began = time.monotonic()
    with pytest.raises(command.Interrupted), stamps.Stamper(tmp_path, submit=submit, limit=HANG) as stamper:
        stamper.ask(1, "11" * 32, origins=ledger.DEFAULT_AGGREGATORS[:1])
        raise command.Interrupted(signal.SIGINT)
    assert time.monotonic() - began < HANG / 3 and not stamps.proof_path(tmp_path, 1).exists()
    release.clear()
    with pytest.raises(TallyLockError), stamps.Stamper(tmp_path, submit=submit, limit=HANG) as stamper:
        stamper.ask(2, "22" * 32, origins=ledger.DEFAULT_AGGREGATORS[:1])
        # The answer comes only when the wait has begun.
        threading.Thread(target=lambda: (until(lambda: stamper._finishing), release.set()), daemon=True).start()
        raise TallyLockError("another attempt failed")
    assert stamps.proof_path(tmp_path, 2).exists()


def test_a_head_that_never_came_is_dropped_from_the_list(tmp_path):
    project = Project(tmp_path, [SCORE])
    project.argv = ["no-such-program"]
    plan = project.plan()
    with pytest.raises(TallyLockError, match="cannot start"):
        attempts(project, plan, 1, anchor=True, tsas=["http://one.test"])
    assert set(pending(plan)) == {"1"}

    def nobody(*_, **__):
        raise AssertionError("there is no head to ask for")
    assert ledger.finish_stamps(project.repo, plan.plan_id, submit=nobody, post=nobody) == {} and pending(plan) == {}


def test_a_plan_without_stamps_asks_nobody_and_clears_an_old_note(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    note = stamps.Pending(plan.directory)
    note.want(1, True, ["one.test"])
    assert pending(plan) == {"1": {"calendars": True, "services": ["one.test"]}}
    monkeypatch.setattr(stamps.Stamper, "_start", lambda *a: pytest.fail("no thread without a request"))
    project.run(plan)
    assert not (plan.directory/stamps.PENDING_FILE).exists()


@pytest.mark.parametrize("data", [b"", b"[]", b"{}", b'{"format":"tallylock.stamps-pending.v1","heads":{"x":1}}',
                                  b'{"format":"other","heads":{"1":{"calendars":true,"services":[]}}}',
                                  b'{"format":"tallylock.stamps-pending.v1","heads":{"1":{"calendars":true,"services":[7]}}}',
                                  b'{"format":"tallylock.stamps-pending.v1","heads":{"1":{"calendars":true,"services":["../../x"]}}}',
                                  b'{"format":"tallylock.stamps-pending.v1","heads":{"1":{"calendars":true,"services":["' + b"x" * 300 + b'"]}}}'])
def test_a_broken_note_is_ignored(tmp_path, data):
    (tmp_path/stamps.PENDING_FILE).write_bytes(data)
    assert stamps.Pending(tmp_path).heads == {}


def test_a_host_name_too_long_for_a_file_name_stays_pending(tmp_path):
    note = stamps.Pending(tmp_path)
    note.want(1, False, ["x" * 250])
    assert stamps.Pending(tmp_path).settle(1) == {1: (False, ("x" * 250,))}


def test_a_note_from_someone_else_cannot_choose_where_refresh_connects(tmp_path):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    project.run(plan)
    (plan.directory/stamps.PENDING_FILE).write_bytes(canonical.dumps(
        {"format": stamps.PENDING_FORMAT, "heads": {"1": {"calendars": False, "services": ["attacker.test"]}}}))
    left = ledger.finish_stamps(project.repo, plan.plan_id, post=lambda *a, **k: pytest.fail("no request"))
    assert set(left) == {1}


def test_only_one_run_uses_a_plan_until_its_stamps_are_done(tmp_path):
    project = Project(tmp_path, [SCORE] * 2)
    plan = project.plan()
    seen = []

    def submit(origin, commitment, **_):
        with pytest.raises(TallyLockError) as caught:
            project.run(plan)
        seen.append(caught.value.message)
        return reply(commitment, origin)
    ledger.run_attempts(plan, 1, stdout=io.BytesIO(), stderr=io.BytesIO(), tsa=False, calendar_submit=submit)
    assert seen == ["another tallylock run is using this plan"] * 4


def test_a_crash_before_the_ledger_line_keeps_the_note_and_refresh_stamps_the_recovered_head(tmp_path, monkeypatch, service):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    real = ledger._write

    def crash(path, data, **options):
        if path.name == "ledger.jsonl":
            raise RuntimeError("power cut")
        real(path, data, **options)
    monkeypatch.setattr(ledger, "_write", crash)
    with pytest.raises(RuntimeError):
        attempts(project, plan, 1, tsas=[service.url("ok")])
    monkeypatch.setattr(ledger, "_write", real)
    (plan.directory/".ledger-head-1.127.0.0.1.tsr.0123456789abcdef.tmp").write_bytes(b"half")
    assert ledger.recover(project.repo, plan.plan_id)["recovered"] == [1]
    assert ledger.finish_stamps(project.repo, plan.plan_id, tsas=[service.url("ok")]) == {}
    assert tokens(project, plan) == [(1, "127.0.0.1", "verified")]
    assert sorted(path.name for path in plan.directory.iterdir()) == [
        "attempts", "ledger-head-1.127.0.0.1.tsr", "ledger.jsonl", "manifest.json", "run.lock"]


def test_the_note_stays_home(tmp_path):
    project = Project(tmp_path, [SCORE])
    plan = project.plan()
    project.run(plan)
    stamps.Pending(plan.directory).want(1, True, [])
    (tmp_path/"store").mkdir()
    ledgerstore.merge(project.repo, tmp_path/"store")
    registry.export(project.repo, plan.plan_id, tmp_path/"bundle")
    assert not [path for folder in ("store", "bundle") for path in (tmp_path/folder).rglob(stamps.PENDING_FILE)]
    assert ledgerstore.merge(project.repo, tmp_path/"store", check=True)["code"] == 0


def test_cancel_ends_a_request_and_a_pause_at_once(service):
    pausing = threading.Event()
    for wait, begun in ((lambda cancel: _http.request("POST", service.url("hang"), body=b"x" * 60, headers={},
                                                      response_limit=100, timeout_seconds=HANG, cancel=cancel),
                         lambda: "hang" in service.calls),
                        (lambda cancel: (pausing.set(), _http.pause(HANG, cancel)), pausing.is_set)):
        cancel = _http.Cancel()
        threading.Thread(target=lambda: (until(begun), cancel.set()), daemon=True).start()
        started = time.monotonic()
        with pytest.raises(_http.Cancelled):
            wait(cancel)
        assert time.monotonic() - started < HANG / 3
        with pytest.raises(_http.Cancelled):
            wait(cancel)
        cancel.close()


CHILD = r'''
import base64, os, sys
from pathlib import Path
from tallylock import cli, ledger, rfc3161, stamps, _http
from test_transport import reply
port, root, repo = int(sys.argv[1]), base64.b64decode(sys.argv[2]), Path(sys.argv[3])
rfc3161.trusted_roots = lambda: (root,)
rfc3161.DEFAULT_TSAS = tuple(f"http://{host}:{port}/{name}" for name, host in (("one", "127.0.0.1"), ("two", "localhost")))[:int(os.environ.get("TEST_DEFAULT_TSAS", 2))]
ledger.transport.submit = lambda origin, commitment, **_: reply(commitment, origin)
ledger.transport.upgrade = lambda *_, **__: None  # Or refresh would ask the real calendars.
# No test can wait that long: a run that ends beside a silent service did not wait for it, and no answer is late.
stamps.REQUEST_LIMIT = stamps.REFRESH_WAIT = stamps.Stamper.__init__.__kwdefaults__["limit"] = LONG
_http.request.__kwdefaults__["timeout_seconds"] = LONG
cli._repo = lambda: repo
def git(repo, args):
    return {"rev-parse --is-inside-work-tree": b"true\n", "rev-parse --verify HEAD": b"a1" * 20 + b"\n"}.get(" ".join(args), b"")
ledger._git = git
raise SystemExit(cli.main(sys.argv[4:]))
'''.replace("LONG", str(LONG))


@pytest.fixture
def program(tmp_path, service):
    import base64
    repo = tmp_path/"repo"
    repo.mkdir()
    script = tmp_path/"child.py"
    script.write_text(CHILD)
    started = []

    def start(*argv):
        child = subprocess.Popen([sys.executable, str(script), str(service.port),
                                  base64.b64encode(service.forge.root).decode(), str(repo), *argv], cwd=repo,
                                 env={**os.environ, "PYTHONPATH": f"{SRC}{os.pathsep}{Path(__file__).parent}"}, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE)
        started.append(child)
        return child
    yield repo, start
    for child in started:
        child.kill()
        child.wait()
        child.stdout.close()
        child.stderr.close()


def lines(repo):
    found = list(repo.glob(".tallylock/plans/*/ledger.jsonl"))
    return found[0].read_bytes().count(b"\n") if found else 0


def until(condition, limit=HANG):
    end = time.monotonic() + limit
    while not condition():
        assert time.monotonic() < end, "it did not happen in time"
        time.sleep(.02)


@pytest.mark.parametrize("stop", [signal.SIGKILL, signal.SIGINT])
def test_stopped_in_the_middle_leaves_a_valid_ledger_that_refresh_completes(program, service, stop):
    repo, start = program
    service.behavior.update(one="slow", two="hang")
    child = start("run", "--json", "--repeat", "3", "--", sys.executable, "-c", "print('tallylock: score=0.5')")
    # Every attempt is recorded and one service is still silent, so the run is waiting when the stop comes.
    until(lambda: lines(repo) == 3 and "two" in service.calls)
    child.send_signal(stop)
    out, _ = child.communicate(timeout=HANG)
    if stop == signal.SIGINT:
        assert child.returncode == 130 and json.loads(out)["code"] == 130
        until(lambda: service.active["one"] == 0)
    plan_id = next(repo.glob(".tallylock/plans/*")).name
    assert ledger.verify_ledger(repo, plan_id)["entries"] == 3
    note = json.loads((repo/".tallylock/plans"/plan_id/stamps.PENDING_FILE).read_bytes())["heads"]
    assert set(note) == {"1", "2", "3"} and all("localhost" in item["services"] for item in note.values())
    service.behavior.update(one="ok", two="ok")
    service.released.set()
    refresh = start("refresh", "--json")
    out, err = refresh.communicate(timeout=HANG)
    assert refresh.returncode == 0, (out, err)
    assert json.loads(out)["plans"][0]["instant"]["state"] == "stamped"
    checked = ledger.verify_ledger(repo, plan_id)["instant_timestamps"]
    assert [(item["seq"], item["tsa"], item["state"]) for item in checked] == [
        (seq, host, "verified") for seq in (1, 2, 3) for host in ("127.0.0.1", "localhost")]
    assert not (repo/".tallylock/plans"/plan_id/stamps.PENDING_FILE).exists()


@pytest.mark.parametrize("moment", ["_release_save", "_acquire_restore"])
def test_a_stop_between_the_lock_and_the_wait_is_still_a_stop(tmp_path, moment):
    """Python leaves the lock open at these two places, and the end of the block then hid the signal behind an error of its own."""
    from tallylock import command
    stamper = stamps.Stamper(tmp_path, limit=.05)
    stamper._open, real = 1, getattr(stamper._changed, moment)

    def stopped(*args):
        setattr(stamper._changed, moment, real)
        if moment == "_release_save":
            real(*args)
        raise command.Interrupted(signal.SIGINT)
    setattr(stamper._changed, moment, stopped)
    with pytest.raises(command.Interrupted) as caught, stamper:
        pass
    assert caught.value.signum == signal.SIGINT and stamper._stopping


def test_with_wait_a_silent_service_does_not_hold_up_a_run_or_a_refresh(program, service):
    """Without --wait the limit is LONG here, so a command that ends did not go by it."""
    repo, start = program
    service.behavior.update(one="ok", two="hang")

    def states(name, *argv):
        out, err = start(name, "--json", *argv).communicate(timeout=HANG)
        report = json.loads(out)
        assert report["code"] == 0, (out, err)
        instant = report["instant"] if name == "run" else report["plans"][0]["instant"]
        return {item["tsa"]: item["state"] for item in instant["tsas"]}
    for wait in ("1", "5", "25", "125"):  # A busy machine may need longer for the service that does answer.
        found = states("run", "--wait", wait, "--", sys.executable, "-c", "print('tallylock: score=0.5')")
        if found["127.0.0.1"] == "stamped":
            break
        service.let_go()
    assert found == {"127.0.0.1": "stamped", "localhost": "pending"}
    plan = next(repo.glob(".tallylock/plans/*"))
    before = json.loads((plan/stamps.PENDING_FILE).read_bytes())["heads"]
    assert "localhost" in before[str(lines(repo))]["services"]
    assert states("refresh", "--wait", "1") == {"127.0.0.1": "unchanged", "localhost": "pending"}
    assert "localhost" in json.loads((plan/stamps.PENDING_FILE).read_bytes())["heads"][str(lines(repo))]["services"]


@pytest.mark.parametrize("human", [True, False])
def test_a_stop_while_only_stamps_are_missing_is_no_failure(program, service, human):
    """QUICKSTART tells people to press Ctrl-C there, and it once said "Failed"."""
    repo, start = program
    service.behavior.update(one="ok", two="hang")
    child = start("run", "--human" if human else "--json", "--repeat", "2", "--", sys.executable, "-c", "print('tallylock: score=0.5')")
    until(lambda: lines(repo) == 2 and "two" in service.calls)
    child.send_signal(signal.SIGINT)
    out, _ = child.communicate(timeout=HANG)
    assert child.returncode == 130
    if human:
        assert out.decode() == ("tallylock: score=0.5\n" * 2 + "Stopped waiting (exit 130). Every finished run is recorded.\n"
                                "2 recorded runs still wait for a timestamp. Finish it with: tallylock refresh\n")
    else:
        assert [item["message"] for item in json.loads(out)["errors"]] == [
            "Stopped waiting for timestamps. Every finished run is recorded"]


# A release check does ask for one, and whoever deletes the list has to know that.
LEAVE = ("No score depends on it, but tallylock gate asks for a timestamp unless you pass --no-require-timestamp. To go without it "
         "and stop this reminder, delete .tallylock/plans/")


def test_the_human_summary_names_what_is_missing_and_how_to_finish_it(program, service):
    repo, start = program
    service.behavior.update(one="ok", two="refuse")
    child = start("run", "--human", "--repeat", "2", "--", sys.executable, "-c", "print('tallylock: score=0.5')")
    out, _ = child.communicate(timeout=HANG)
    assert child.returncode == 0 and b"2 recorded runs still wait for a timestamp" in out and b"tallylock refresh" in out
    assert b"No score depends on it" not in out  # First there is a way to get it.
    child = start("refresh", "--human", "--wait", "1")
    out, _ = child.communicate(timeout=HANG)
    assert child.returncode == 0 and LEAVE.encode() in out
    service.behavior.update(two="ok")
    child = start("refresh", "--human")
    out, _ = child.communicate(timeout=HANG)
    assert child.returncode == 0 and b"still wait" not in out


def test_the_lists_of_several_plans_are_named_in_one(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    plans = [tmp_path/".tallylock"/"plans"/(letter * 64) for letter in "abc"]
    for path in plans:
        path.mkdir(parents=True)
    for path in plans[:2]:
        stamps.Pending(path).want(1, True, ["localhost"])
    for waiting, again, shown in ((plans, True, "stamps-pending.json in each folder of .tallylock/plans"), (plans[2:], True, None),
                                  (plans[1:], True, f".tallylock/plans/{'b' * 64}/stamps-pending.json"),
                                  (plans[:1], False, f".tallylock/plans/{'a' * 64}/stamps-pending.json")):
        args = SimpleNamespace(render_context={})
        cli._note_pending(args, waiting, again)
        assert args.render_context["stamps_list"] == shown


def test_the_human_summary_knows_a_service_of_the_users_own(program, service, monkeypatch):
    """After --no-anchor --tsa URL it once said "not requested", and named a refresh that asks two other services."""
    monkeypatch.setenv("TEST_DEFAULT_TSAS", "1")  # So "localhost" is not one of TallyLock's own services.
    repo, start = program
    named = ("--tsa", service.url("two", "localhost"))

    def said(*argv):
        child = start(*argv)
        out, err = child.communicate(timeout=HANG)
        assert child.returncode == 0, (out, err)
        return out.decode().splitlines()

    run = ("run", "--human", "--no-anchor", *named, "--", sys.executable, "-c", "print('tallylock: score=0.5')")
    waits = ("1 recorded run still waits for a timestamp. Finish it with: tallylock refresh, with --tsa URL for each of these "
             "services: localhost")
    service.behavior.update(one="ok", two="refuse")
    out = said(*run)
    assert "Timestamp: could not be requested now. The run is still recorded." in out and waits in out
    assert set(service.calls) == {"two"}
    # It asks the other service, and cannot finish this one. Without a way out, this reminder came back for ever.
    [folder] = (Path(repo)/".tallylock"/"plans").iterdir()
    leave = f"{LEAVE}{folder.name}/stamps-pending.json"
    for lines_shown in (out, said("refresh", "--human")):
        assert lines_shown[lines_shown.index(waits) + 1] == leave
    kept = (folder/stamps.PENDING_FILE).read_bytes()
    (folder/stamps.PENDING_FILE).unlink()
    assert not [line for line in said("refresh", "--human") if "still wait" in line or "No score depends" in line]
    (folder/stamps.PENDING_FILE).write_bytes(kept)
    service.behavior.update(two="ok")
    assert not [line for line in said("refresh", "--human", *named) if "still wait" in line]
    out = said(*run)
    assert "Timestamp: requested." in out and not [line for line in out if "still wait" in line]
