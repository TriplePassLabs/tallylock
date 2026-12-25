"""Timestamps for ledger heads, asked for in the background while the next attempt runs (0.3, F-2 and F-2a).

Every service has one thread, so it never has two requests of ours at once. One more thread checks and writes what
comes back. What did not come back is on a list on disk, written before the head itself, so `refresh` can finish it
after a time limit, Ctrl-C or a crash."""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import partial
import os
from pathlib import Path
import queue
import re
import secrets
import threading
import time

from . import _http, anchors, canonical, rfc3161, timestamping, transport
from .errors import TallyLockError
from .filesystem import read_regular, write_file


FINAL_WAIT = 30     # Seconds a run waits, in all, for the stamps still on the way after its last attempt.
REFRESH_WAIT = 120  # The same for one plan of `refresh`.
REQUEST_LIMIT = 30  # Seconds for one request, retries included.
GIVE_WAY = 5        # Seconds of that wait after which a request for an older head makes room for the newest head.
PENDING_FILE = "stamps-pending.json"
PENDING_FORMAT = "tallylock.stamps-pending.v1"
_PENDING_LIMIT = 4 * 1024 * 1024
HOST = re.compile(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?\Z")


def proof_path(directory: Path, seq: int) -> Path:
    return directory/f"ledger-head-{seq}.ots"


def token_path(directory: Path, seq: int, host: str) -> Path:
    return directory/f"ledger-head-{seq}.{host}.tsr"


class Pending:
    """The stamps a plan still waits for, by ledger sequence number. The caller holds the plan's run lock.

    The file names services by host only: it is committed with the plan, so it must neither leak an address with a key
    in it nor tell `refresh` where to connect."""

    def __init__(self, directory: Path):
        self.path = directory/PENDING_FILE
        self._saved = self.heads = self._load()

    def _load(self) -> dict:
        try:
            if (data := read_regular(self.path, _PENDING_LIMIT, follow=True)) is None:
                return {}
            value = canonical.loads(data)
            heads = {int(seq): (item["calendars"] is True, tuple(item["services"]))
                     for seq, item in value["heads"].items()}
        except (OSError, TallyLockError, AttributeError, KeyError, TypeError, ValueError):
            return {}
        return heads if value.get("format") == PENDING_FORMAT and all(
            seq > 0 and all(isinstance(host, str) and HOST.fullmatch(host) for host in hosts) for seq, (_, hosts) in heads.items()) else {}

    def _missing(self) -> dict:
        found = {}
        for seq, (calendars, hosts) in self.heads.items():
            calendars = calendars and not os.path.exists(proof_path(self.path.parent, seq))
            hosts = tuple(host for host in hosts if not os.path.exists(token_path(self.path.parent, seq, host)))
            if calendars or hosts:
                found[seq] = (calendars, hosts)
        return found

    def want(self, seq: int, calendars: bool, hosts) -> None:
        """Note what head seq needs, before that head exists."""
        self.heads = {**self.heads, seq: (calendars, tuple(hosts))}
        self.settle()

    def settle(self, last: int | None = None) -> dict:
        """Drop what has arrived, and with last every head the ledger does not have; return what is left."""
        self.heads = {seq: item for seq, item in self._missing().items() if last is None or seq <= last}
        if self.heads != self._saved:
            heads = {str(seq): {"calendars": calendars, "services": list(hosts)}
                     for seq, (calendars, hosts) in self.heads.items()}
            if heads:
                write_file(self.path, canonical.dumps({"format": PENDING_FORMAT, "heads": heads}))
            else:
                self.path.unlink(missing_ok=True)
            self._saved = self.heads
        return self.heads


@dataclass
class _Head:
    """What the services said about one ledger head. Only the writer thread changes it."""
    seq: int
    digest: str
    nonce: str = field(default_factory=lambda: secrets.token_hex(16))
    waiting: set = field(default_factory=set)
    failed: set = field(default_factory=set)
    proof: bytes | None = None
    stored: bool = False
    tokens: list = field(default_factory=list)


@dataclass
class _Request:
    seq: int
    ask: object    # Called by the service's own thread with the lane's cancel; may take long.
    store: object  # Called by the writer thread with the answer or a TallyLockError.


@dataclass
class _Lane:
    """One service: the requests it has not got yet, the one under way, and what stops that one."""
    waiting: list = field(default_factory=list)
    busy: _Request | None = None
    cancel: _http.Cancel = field(default_factory=_http.Cancel)

    def newest(self) -> _Request:
        return max(self.waiting, key=lambda request: request.seq)


class Stamper:
    """Ask each service for each head, newest head first, because it also covers every head before it."""

    def __init__(self, directory: Path, *, submit=None, post=None, limit: float = FINAL_WAIT):
        self.directory, self.limit = Path(directory), limit
        self._submit, self._post = submit, post
        self._changed = threading.Condition()
        self._lanes: dict[str, _Lane] = {}
        self._threads: list[threading.Thread] = []
        self._answers = queue.SimpleQueue()
        self._writer = None
        self._open = 0
        self._finishing = self._stopping = False
        self.heads: dict[int, _Head] = {}

    def __enter__(self) -> "Stamper":
        return self

    def __exit__(self, kind, error, traceback) -> None:
        try:
            if kind is None or issubclass(kind, Exception):
                try:
                    self._wait()
                except RuntimeError as hidden:
                    # A signal between Python's release of the lock and its wait: leaving the block then fails, and hides it.
                    if isinstance(hidden.__context__, KeyboardInterrupt):
                        raise hidden.__context__ from None
                    raise
        finally:
            self.close()

    def ask(self, seq: int, digest: str, *, origins=(), services=()) -> None:
        """Queue one head for the calendars in origins and for the (url, host) timestamp services."""
        head = self.heads[seq] = _Head(seq, digest)
        head.waiting.update(origins)
        _, commitment = timestamping._fresh_stamp(digest, head.nonce)
        for origin in origins:
            self._queue(origin, _Request(seq, partial(self._ask_calendar, origin, commitment),
                                         partial(self._store_calendar, head, origin, commitment)))
        for url, host in services:
            item = {"url": url, "tsa": host, "state": "pending", "token": None, "time": None, "signer": None,
                    "reason": None}
            head.tokens.append(item)
            self._queue(host, _Request(seq, partial(self._ask_service, url, bytes.fromhex(digest)),
                                       partial(self._store_token, head, item)))

    def _queue(self, service: str, request: _Request) -> None:
        with self._changed:
            if service not in self._lanes:
                self._lanes[service] = _Lane()
                self._start(partial(self._serve, self._lanes[service]))
            if self._writer is None:
                self._writer = self._start(self._write_answers)
            self._lanes[service].waiting.append(request)
            self._open += 1
            self._changed.notify_all()

    def _start(self, target) -> threading.Thread:
        thread = threading.Thread(target=target, daemon=True)
        self._threads.append(thread)
        thread.start()
        return thread

    def _serve(self, lane: _Lane) -> None:
        while True:
            with self._changed:
                self._changed.wait_for(lambda: lane.waiting or self._stopping)
                if self._stopping:
                    return
                request = lane.busy = lane.newest()
                lane.waiting.remove(request)
            try:
                answer = request.ask(lane.cancel)
            except TallyLockError as error:
                answer = error
            except Exception:
                answer = TallyLockError("the timestamp request failed", code=5)
            with self._changed:
                lane.busy = None
                if isinstance(answer, _http.Cancelled) and not self._stopping:
                    # It made room for a newer head and gets another turn after that.
                    lane.cancel.close()
                    lane.cancel = _http.Cancel()
                    lane.waiting.append(request)
                    continue
                if self._finishing and isinstance(answer, TallyLockError) and lane.waiting:
                    # The run is only waiting now. Do not wait again on a service that just failed, except for the
                    # newest head, which covers every other.
                    keep = [newest] if (newest := lane.newest()).seq > request.seq else []
                    self._open -= len(lane.waiting) - len(keep)
                    lane.waiting = keep
            self._answers.put((request, answer))

    def _write_answers(self) -> None:
        while (item := self._answers.get()) is not None:
            request, answer = item
            try:
                request.store(answer)
            except Exception:
                pass  # The file is not there, so the stamp stays on the pending list.
            with self._changed:
                self._open -= 1
                self._changed.notify_all()

    def _ask_calendar(self, origin: str, commitment: bytes, cancel) -> bytes:
        submit = partial(transport.submit, cancel=cancel) if self._submit is None else self._submit
        return submit(origin, commitment, deadline=time.monotonic() + REQUEST_LIMIT)

    def _store_calendar(self, head: _Head, origin: str, commitment: bytes, answer) -> None:
        if isinstance(answer, _http.Cancelled):
            return
        head.waiting.discard(origin)
        try:
            if isinstance(answer, TallyLockError):
                raise answer
            head.proof = timestamping._merge(head.proof, head.digest, head.nonce, commitment, answer)
        except TallyLockError:
            head.failed.add(origin)
        if not head.waiting:
            self._write_proof(head)

    def _write_proof(self, head: _Head) -> None:
        if head.proof is not None and not head.stored:
            write_file(proof_path(self.directory, head.seq), head.proof, replace=False)
            head.stored = True

    def _ask_service(self, url: str, digest: bytes, cancel) -> tuple[bytes, dict]:
        # The reply is checked in full before it is returned.
        post = partial(rfc3161._post, cancel=cancel) if self._post is None else self._post
        return rfc3161.request(url, digest, post=post, deadline=time.monotonic() + REQUEST_LIMIT)

    def _store_token(self, head: _Head, item: dict, answer) -> None:
        if isinstance(answer, _http.Cancelled):
            return
        if isinstance(answer, TallyLockError):
            item.update(state="failed", reason=answer.message)
            return
        data, checked = answer
        path = token_path(self.directory, head.seq, item["tsa"])
        try:
            write_file(path, data, replace=False)
        except (TallyLockError, OSError):
            item.update(state="failed", reason="the timestamp could not be written")
            return
        item.update(state="stamped", token=f".tallylock/plans/{self.directory.name}/{path.name}",
                    time=checked["time"], signer=checked["tsa"])

    def _wait(self) -> None:
        """Wait until every answer is written, but no longer than the limit."""
        with self._changed:
            self._finishing = True
            first = min(GIVE_WAY, self.limit)
            if self._changed.wait_for(lambda: self._open <= 0, timeout=first) or self.limit <= first:
                return
            for lane in self._lanes.values():
                if lane.busy is not None and lane.waiting and lane.newest().seq > lane.busy.seq:
                    lane.cancel.set()
            self._changed.wait_for(lambda: self._open <= 0, timeout=self.limit - first)

    def close(self) -> None:
        """Stop every request now and write what had already arrived."""
        with self._changed:
            self._stopping = True
            for lane in self._lanes.values():
                lane.cancel.set()
            self._changed.notify_all()
        end = time.monotonic() + 2
        for thread in self._threads:
            if thread is not self._writer:
                thread.join(max(0, end - time.monotonic()))
        self._answers.put(None)
        if self._writer is not None:
            self._writer.join(max(1, end - time.monotonic()))
        for head in self.heads.values():
            try:
                self._write_proof(head)
            except (TallyLockError, OSError):
                pass
        if not any(thread.is_alive() for thread in self._threads):
            for lane in self._lanes.values():
                lane.cancel.close()

    def anchor_report(self, seq: int) -> dict:
        """The `anchor` part of a run report. Call it after close."""
        head = self.heads[seq]
        if head.stored:
            state = "attestation_present" if anchors.inspect(head.proof, head.digest)["bitcoin_heights"] else "pending"
            return {"state": state, "submitted": True, "seq": seq,
                    "proof": f".tallylock/plans/{self.directory.name}/{proof_path(self.directory, seq).name}"}
        warning = ("every calendar request failed. The ledger head is not anchored yet." if not head.waiting else
                   "no calendar has answered yet. Run tallylock refresh to finish it.")
        return {"state": "pending", "submitted": False, "seq": seq, "proof": None, "warning": warning}


def overall(items: list[dict]) -> str:
    """One word for the timestamp services of one head."""
    states = [item["state"] for item in items]
    if "pending" in states:
        return "pending"
    good = sum(state != "failed" for state in states)
    return "stamped" if good == len(states) else "partial" if good else "failed"
