"""One-file receipts: export a plan as tallylock.receipt-file.v1 and verify such a file."""
from __future__ import annotations

import base64
import binascii
from datetime import datetime
import errno
import hashlib
import json
import os
from pathlib import Path
import re
import stat

import rfc8785

from . import anchors, canonical, chain, claims, importrow, ledger, records, rfc3161, schema, tally
from .errors import TallyLockError
from .terminal import located, named


FORMAT = "tallylock.receipt-file.v1"
REPORT_FORMAT = "tallylock.receipt-verification.v1"
MAX_FILE_BYTES = 16 * 1024 * 1024
MAX_CORE_BYTES = canonical.MAX_JSON_BYTES
MAX_SCORE_BYTES = 1024 * 1024
MAX_OTS_BYTES = anchors.MAX_PROOF_BYTES
MAX_TSR_BYTES = rfc3161.TOKEN_LIMIT
MAX_TOKENS = 8
EXIT_FOUR = ("too_large", "unsupported")
PLANS_NOTE = "Number of plans in the repository: not checkable from one file."
CONSISTENT = ("Every hash in this file agrees. That is consistent with this file's hashes only: "
              "it does not show when the file was made, or that it was not rebuilt from scratch.")
NOT_INCLUDED = "committed, bytes not included"
_TOP = (("format", str), ("plan_id", str), ("plan", str), ("ledger", list), ("attempts", list),
        ("heads", list), ("claim", (str, type(None))), ("label", dict))
_ATTEMPT = (("attempt_id", str), ("result", str), ("records", str), ("score_artifact", (str, type(None))),
            ("outputs", (dict, type(None))))
_HEAD = {"seq", "ots", "tsr"}
_LABEL = {"title", "submitted_by", "links"}
_HEX = re.compile(r"[0-9a-f]{64}\Z")
_LINK = re.compile(r"https?://[\x21\x23-\x26\x28-\x3B\x3D\x3F-\x7E]{1,500}\Z")
# The text rule: controls, invisible formatting, spaces other than U+0020, and surrogates.
_FORBIDDEN = re.compile("[\x00-\x1f\x7f-\x9f\u00ad\u061c\u180e\u200b-\u200f\u2028-\u202e\u2060-\u206f"
                        "\ufeff\ufff9-\ufffb\U000e0000-\U000e007f\u00a0\u1680\u2000-\u200a\u202f\u205f"
                        "\u3000\ud800-\udfff]")
_CLAIM_ORDER = ("best", "runs", "mean", "half", "completed", "failed", "unscored", "plan", "plan_number", "ledger")
_DECIMALS = ("best", "mean", "half")


class _Broken(Exception):
    """The first failing integrity stage, with its reason code."""

    def __init__(self, stage: int, reason: str, message: str, *, seq: int | None = None, field: str | None = None):
        super().__init__(message)
        self.stage, self.reason, self.message, self.seq, self.field = stage, reason, message, seq, field


def _check(condition, stage, reason, message, **where):
    if not condition:
        raise _Broken(stage, reason, message, **where)


def text_ok(value, limit: int) -> bool:
    """The text rule: 1 to limit scalar values, no forbidden code point, no leading or trailing space."""
    return (isinstance(value, str) and 1 <= len(value) <= limit and _FORBIDDEN.search(value) is None
            and not value.startswith(" ") and not value.endswith(" "))


def label_problem(value) -> str | None:
    """Name the first label field that fails its row, or None."""
    if not isinstance(value, dict) or set(value) != _LABEL:
        return "label"
    if not text_ok(value["title"], 200):
        return "title"
    if not text_ok(value["submitted_by"], 100):
        return "submitted_by"
    links = value["links"]
    if not (isinstance(links, list) and len(links) <= 10
            and all(isinstance(link, str) and _LINK.match(link) for link in links)):
        return "links"
    return None


def _base64(value) -> bytes | None:
    """Decode canonical RFC 4648 base64 with padding; None for anything else."""
    if not isinstance(value, str):
        return None
    try:
        raw = value.encode("ascii")
        decoded = base64.b64decode(raw, validate=True)
    except (UnicodeEncodeError, ValueError, binascii.Error):
        return None
    return decoded if base64.b64encode(decoded) == raw else None


def _core(text: str, limit: int = MAX_CORE_BYTES):
    """Parse an embedded core string that must re-encode to its exact bytes."""
    data = text.encode("utf-8")
    if len(data) > limit:
        return None, data
    try:
        value = canonical.loads(data, limit=limit)
        encoded = rfc8785.dumps(value)
    except (TallyLockError, TypeError, ValueError, OverflowError):
        return None, data
    return (value if encoded == data else None), data


def output_paths(result: dict) -> list[str]:
    """The paths an attempt's outputs carry: every inventory path but the score file, in UTF-8 byte order."""
    score = result["score"]["path"] if result["score"] is not None else None
    return sorted((path for path in result["inventory"] if path != score), key=lambda path: path.encode("utf-8"))


WRITES_ONE = "tallylock export PLAN_ID --format receipt writes one."


def recognized(data: bytes) -> bool:
    """Whether a file that failed its check is a receipt file at all: it names the format, or has the fields under another
    name. A lock, a results file or a web page is none, and nobody should read there that something was changed."""
    if FORMAT.encode("ascii") in data:
        return True
    try:
        doc = canonical.loads(data, limit=MAX_FILE_BYTES)
    except TallyLockError:
        return False
    return isinstance(doc, dict) and {"plan", "ledger", "attempts"} <= set(doc)


def _integrity(data: bytes) -> dict:
    """Run the ordered predicate table; the first failing stage raises _Broken."""
    _check(len(data) <= MAX_FILE_BYTES, 1, "too_large", f"the file is {len(data)} bytes, over the 16 MiB limit")
    try:
        doc = canonical.loads(data, limit=MAX_FILE_BYTES)
    except TallyLockError as error:
        raise _Broken(2, "malformed", f"not strict JSON: {error.message}") from None
    _check(isinstance(doc, dict) and set(doc) == {name for name, _ in _TOP}, 3, "malformed",
           "the top level must be an object with exactly the 8 receipt-file fields")
    for name, kind in _TOP:
        _check(isinstance(doc[name], kind), 3, "malformed", f"{name} has the wrong JSON kind", field=name)
    _check(doc["format"] == FORMAT, 4, "malformed", f"format must be {FORMAT}", field="format")
    _check(_HEX.match(doc["plan_id"]) is not None, 4, "malformed", "plan_id must be 64 lowercase hex", field="plan_id")
    plan_id = doc["plan_id"]

    manifest, plan_bytes = _core(doc["plan"])
    _check(manifest is not None, 5, "plan_invalid", "the plan is not canonical JSON", field="plan")
    _check(hashlib.sha256(plan_bytes).hexdigest() == plan_id, 5, "plan_invalid", "sha256(plan) differs from plan_id",
           field="plan")
    try:
        schema.validate_manifest(manifest)
    except TallyLockError as error:
        raise _Broken(5, "plan_invalid", f"the plan is not a valid v1 manifest: {error.message}", field="plan") from None
    problem = ledger.plan_problem(manifest)
    name = "tallylock_plan" if problem == "tallylock_plan" else f"tallylock_plan.{problem}"
    _check(problem is None, 5, "plan_invalid", f"{name} fails its type", field=name)
    info = manifest["metadata"]["tallylock_plan"]
    _check(manifest["profile"] == "artifacts-v1" and manifest["scorer"]["profile"] == "recorded-only-v1", 6,
           "unsupported", "receipt files hold only artifacts-v1 plans with recorded-only-v1 scoring", field="profile")
    count = len(manifest["attempts"])
    _check([item["id"] for item in manifest["attempts"]] == [f"run-{n}" for n in range(1, count + 1)], 7,
           "plan_invalid", "the plan's attempts are not run-1 to run-N in order", field="attempts")
    _check(info["max_attempts"] == count, 7, "plan_invalid", "max_attempts differs from the attempt array",
           field="tallylock_plan.max_attempts")

    lines = doc["ledger"]
    _check(bool(lines), 8, "malformed", "the ledger is empty", field="ledger")
    entries = []
    for number, line in enumerate(lines, 1):
        _check(isinstance(line, str), 8, "malformed", f"ledger line {number} is not a string", field="ledger")
        entry, _ = _core(line, MAX_FILE_BYTES)
        _check(entry is not None, 8, "malformed", f"ledger line {number} is not canonical JSON", field="ledger")
        problem = ledger.entry_problem(entry, plan_id)
        seq = entry.get("seq") if isinstance(entry, dict) and ledger.is_int(entry.get("seq"), 1) else None
        _check(problem is None, 8, "malformed", f"ledger line {number} does not have exactly the ledger-line fields"
               if problem == "fields" else f"ledger line {number} field {problem} fails its type",
               seq=seq, field=None if problem == "fields" else problem)
        entries.append(entry)
    seqs = [entry["seq"] for entry in entries]
    _check(len(set(seqs)) == len(seqs), 9, "duplicated", "two ledger lines share a seq")
    _check(sorted(seqs) == list(range(1, len(seqs) + 1)), 10, "removed", "the ledger is missing an attempt")
    _check(seqs == sorted(seqs), 11, "reordered", "ledger attempts are out of order")
    previous = None
    for entry, line in zip(entries, lines):
        _check(entry["prev_sha256"] == previous, 12, "edited", f"ledger entry {entry['seq']} does not chain to the one before",
               seq=entry["seq"], field="prev_sha256")
        _check(entry["attempt_id"] == f"run-{entry['seq']}", 12, "edited",
               f"ledger entry {entry['seq']} names a different attempt", seq=entry["seq"], field="attempt_id")
        previous = hashlib.sha256(line.encode("utf-8")).hexdigest()
    m = len(entries)
    _check(m <= count, 13, "too_many", f"the ledger has {m} lines but the plan allows {count}")

    items = doc["attempts"]
    _check(len(items) == m, 14, "malformed", "attempts must have one item per ledger line", field="attempts")
    for seq, item in enumerate(items, 1):
        _check(isinstance(item, dict) and set(item) == {name for name, _ in _ATTEMPT}, 14, "malformed",
               f"attempt {seq} must have exactly attempt_id, result, records, score_artifact and outputs", seq=seq)
        for name, kind in _ATTEMPT:
            _check(isinstance(item[name], kind), 14, "malformed", f"attempt {seq} {name} has the wrong JSON kind",
                   seq=seq, field=name)
        _check(item["attempt_id"] == entries[seq - 1]["attempt_id"], 14, "malformed",
               f"attempt {seq} differs from its ledger line", seq=seq, field="attempt_id")

    results, registration = [], schema.Registration(manifest)
    for seq, item in enumerate(items, 1):
        result, result_bytes = _core(item["result"])
        _check(result is not None, 15, "receipt_invalid", f"attempt {seq} result is not canonical JSON",
               seq=seq, field="result")
        try:
            records.check(manifest, result, item["records"].encode("utf-8"), registration)
        except (TallyLockError, KeyError, TypeError, ValueError) as error:
            detail = error.message if isinstance(error, TallyLockError) else "invalid result"
            raise _Broken(15, "receipt_invalid", f"attempt {seq} result fails protocol v1 checks: {detail}",
                          seq=seq, field="result") from None
        problem = ledger.attempt_problem(result["metadata"].get("tallylock_attempt"))
        _check(problem is None, 15, "receipt_invalid", f"attempt {seq} tallylock_attempt.{problem} fails its type",
               seq=seq, field=f"tallylock_attempt.{problem}")
        results.append((result, result_bytes))

    for seq, (entry, (result, result_bytes)) in enumerate(zip(entries, results), 1):
        attempt = result["metadata"]["tallylock_attempt"]
        aggregate = result["score"]["aggregate"] if result["score"] is not None else None
        comparisons = (("receipt_id", hashlib.sha256(result_bytes).hexdigest() == entry["receipt_id"]),
                       ("attempt_id", result["attempt_id"] == entry["attempt_id"]),
                       ("outcome", result["outcome"] == entry["outcome"]),
                       *((f"tallylock_attempt.{name}", ledger.same(attempt[name], entry[name]))
                         for name in ("exit_code", "duration_ms", "score", "argv")),
                       ("score.aggregate", ledger.same(aggregate, entry["score"])),
                       ("argv", ledger.same(entry["argv"], info["argv"])))
        for name, ok in comparisons:
            _check(ok, 16, "edited", f"ledger entry {seq} differs from its result at {name}", seq=seq, field=name)

    for seq, (item, (result, _)) in enumerate(zip(items, results), 1):
        artifact = item["score_artifact"]
        decoded = None
        if artifact is not None:
            decoded = _base64(artifact)
            _check(decoded is not None, 17, "artifact_mismatch", f"attempt {seq} score artifact is not canonical base64",
                   seq=seq, field="score_artifact")
            _check(len(decoded) <= MAX_SCORE_BYTES, 17, "artifact_mismatch",
                   f"attempt {seq} score artifact is over 1 MiB", seq=seq, field="score_artifact")
        _check((artifact is None) == (result["score"] is None), 17, "artifact_mismatch",
               f"attempt {seq} score artifact is {'missing' if artifact is None else 'present'} but the result score "
               f"is {'set' if artifact is None else 'null'}", seq=seq, field="score_artifact")
        if decoded is not None:
            _check(hashlib.sha256(decoded).hexdigest() == result["score"]["sha256"]
                   and len(decoded) == result["score"]["bytes"], 17, "artifact_mismatch",
                   f"attempt {seq} score artifact differs from its digest or length", seq=seq, field="score_artifact")

    for seq, (item, (result, _)) in enumerate(zip(items, results), 1):
        outputs = item["outputs"]
        if outputs is None:
            continue
        expected = output_paths(result)
        _check(set(outputs) == set(expected), 18, "artifact_mismatch",
               f"attempt {seq} outputs must name exactly the output files of its inventory", seq=seq, field="outputs")
        for path in expected:
            entry = result["inventory"][path]
            decoded = _base64(outputs[path])
            _check(decoded is not None, 18, "artifact_mismatch", f"attempt {seq} output {named(path)} is not canonical base64",
                   seq=seq, field="outputs")
            _check(len(decoded) == entry["bytes"], 18, "artifact_mismatch",
                   f"attempt {seq} output {named(path)} differs from its inventory length", seq=seq, field="outputs")
            _check(hashlib.sha256(decoded).hexdigest() == entry["sha256"], 18, "artifact_mismatch",
                   f"attempt {seq} output {named(path)} differs from its inventory digest", seq=seq, field="outputs")

    seen = set()
    heads = []
    for number, head in enumerate(doc["heads"], 1):
        where = {"field": f"heads[{number}]"}
        _check(isinstance(head, dict) and set(head) == _HEAD, 19, "head_invalid",
               f"head entry {number} must have exactly seq, ots and tsr", **where)
        seq = head["seq"]
        _check(ledger.is_int(seq, 1, m), 19, "head_invalid", f"head entry {number} seq is not from 1 to {m}", **where)
        _check(seq not in seen, 19, "head_invalid", f"head seq {seq} appears twice", seq=seq, **where)
        seen.add(seq)
        ots = None
        if head["ots"] is not None:
            ots = _base64(head["ots"])
            _check(ots is not None, 19, "head_invalid", f"head {seq} ots is not canonical base64", seq=seq, **where)
            _check(len(ots) <= MAX_OTS_BYTES, 19, "head_invalid", f"head {seq} ots is over its size limit", seq=seq, **where)
        tokens = head["tsr"]
        _check(isinstance(tokens, list) and len(tokens) <= MAX_TOKENS, 19, "head_invalid",
               f"head {seq} tsr must be a list of at most 8 tokens", seq=seq, **where)
        decoded = []
        for token in tokens:
            raw = _base64(token)
            _check(raw is not None, 19, "head_invalid", f"head {seq} has a token that is not canonical base64", seq=seq, **where)
            _check(len(raw) <= MAX_TSR_BYTES, 19, "head_invalid", f"head {seq} has a token over 128 KiB", seq=seq, **where)
            decoded.append(raw)
        _check(ots is not None or decoded, 19, "head_invalid", f"head {seq} has no proof", seq=seq, **where)
        heads.append({"seq": seq, "ots": ots, "tsr": decoded})

    claim = doc["claim"]
    if claim is not None:
        _check(text_ok(claim, 1000), 20, "malformed", "claim fails its field row", field="claim")
    problem = label_problem(doc["label"])
    name = "label" if problem == "label" else f"label.{problem}"
    _check(problem is None, 21, "label_invalid", f"{name} fails its field row", field=name)
    return {"doc": doc, "manifest": manifest, "entries": entries, "results": results, "heads": heads}


def _thousandths(value: str | None) -> int | None:
    """A claim decimal as an integer count of thousandths; None for unscored or no interval."""
    return None if value is None or value == "unscored" else int(value.replace(".", ""))


def _same(name: str, claimed, actual) -> bool:
    if name in _DECIMALS:
        return _thousandths(claimed) == _thousandths(actual)
    return claimed == actual


def _classic(state: dict, claimed: dict) -> list[dict]:
    doc, entries = state["doc"], state["entries"]
    info = state["manifest"]["metadata"]["tallylock_plan"]
    actual = tally._fields(tally._summary(doc["plan_id"], info["plan_number"], entries), claimed["plans"])
    actual["ledger"] = hashlib.sha256(doc["ledger"][-1].encode("utf-8")).hexdigest()[:8]
    return [{"field": name, "claimed": tally._text(claimed[name]), "actual": tally._text(actual[name])}
            for name in _CLAIM_ORDER if not _same(name, claimed[name], actual[name])]


def _claim(state: dict, row: dict) -> dict:
    """The claim row: receipt fields only, recomputed from the ledger and the case results; never part of
    integrity. One classic line behaves exactly as in 1A; a claim set is checked segment by segment (3.4, 3.5)."""
    doc = state["doc"]
    base = {"state": "no_claim", "reasons": [], "note": PLANS_NOTE, "segments": []}
    if doc["claim"] is None:
        return base
    segments = claims.parse_set(doc["claim"])
    if segments is None:
        return {**base, "state": "not_a_claim"}
    if len(segments) == 1 and segments[0][0] == "classic":
        reasons = _classic(state, segments[0][1])
        state_name = "mismatch" if reasons else "match"
        return {**base, "state": state_name, "reasons": reasons,
                "segments": [{"segment": 1, "type": "classic", "state": state_name, "reasons": reasons}]}
    info = state["manifest"]["metadata"]["tallylock_plan"]
    lock = info.get("lock")
    if lock is not None and row["state"] != "consistent":
        return {**base, "state": "not_checked",
                "segments": [{"segment": n, "type": kind, "state": "not_checked", "reasons": []}
                             for n, (kind, _) in enumerate(segments, 1)]}
    out, reasons = [], []
    data = None if lock is None else claims.Attempts(lock, state["entries"], row["case_results"])
    head = hashlib.sha256(doc["ledger"][-1].encode("utf-8")).hexdigest()
    for number, (kind, claimed) in enumerate(segments, 1):
        if kind == "classic":
            found = _classic(state, claimed)
        elif lock is None:
            found = [{"field": "lock", "claimed": claimed["lock"], "actual": "none"}]
        elif (field := claims.enabled(kind, lock)) is not None:
            found = [{"field": field, "claimed": claims._shown(claimed.get(field)), "actual": "none"}]
        else:
            tail = data.tail(doc["plan_id"], info["plan_number"], int(claimed["plans"]), head)
            found = claims.compare(kind, claimed, claims.actual(kind, data, tail))
        out.append({"segment": number, "type": kind, "state": "mismatch" if found else "match", "reasons": found})
        reasons.extend({"segment": number, **item} for item in found)
    return {**base, "state": "mismatch" if reasons else "match", "reasons": reasons, "segments": out}


def import_row(state: dict) -> dict:
    """The import row (5.1) of an intact receipt file, with each completed attempt's parsed case results."""
    artifacts = [None if item["score_artifact"] is None else _base64(item["score_artifact"])
                 for item in state["doc"]["attempts"]]
    return importrow.check(state["manifest"], state["entries"], [result for result, _ in state["results"]],
                           artifacts)


def claim_inputs(state: dict) -> tuple[dict, dict, claims.Attempts | None]:
    """What claims.repo_attempts gives for a plan folder, from an intact receipt file of a plan with a lock."""
    manifest, row = state["manifest"], state["import"]
    lock = manifest["metadata"]["tallylock_plan"]["lock"]
    return manifest, row, (claims.Attempts(lock, state["entries"], row["case_results"]) if row["state"] == "consistent" else None)


def completeness(m: int, n: int) -> str:
    if m < n:
        return (f"This file holds {m} of the {n} attempts this plan allows. "
                "It cannot rule out later attempts left out of the file.")
    return f"This file holds all {n} attempts this plan allows. Runs made outside TallyLock can never be ruled out."


def plan_holds(m: int, n: int) -> str:
    """The same for a plan in its repository, where there is no file that could leave runs out."""
    count = f"{m} of the {n} attempts" if m < n else f"all {n} attempts" if n > 1 else "the 1 attempt"
    return f"This plan holds {count} that it allows. Runs made outside TallyLock can never be ruled out."


def one_attempt(sentence: str) -> str:
    """The singular for a plan of one attempt. The check report and the verify page keep the 0.2 sentence."""
    return sentence.replace("holds all 1 attempts", "holds the 1 attempt")


def _committed(manifest: dict) -> dict:
    info = manifest["metadata"]["tallylock_plan"]
    committed = {"name": manifest["name"], "git_head": info.get("head"), "argv": info["argv"],
                 "model": manifest["model"], "dataset": manifest["dataset"], "setup": info.get("setup"),
                 "note": "Who made this file and what actually ran are not proven."}
    lock = info.get("lock")
    if isinstance(lock, dict) and importrow.locks.lock_problem(lock) is None:
        committed["lock"] = importrow.committed_lock(lock)
    return committed


def _inspect(data: bytes) -> tuple[dict, dict | None]:
    report = {"format": REPORT_FORMAT, "code": 0, "integrity": "intact", "reason": None, "stage": None,
              "seq": None, "field": None, "message": None, "plan_id": None, "attempts_in_file": None,
              "max_attempts": None, "completeness": None, "consistency": None, "recovered": [],
              "claim": None, "committed": None, "label": None, "artifacts": None,
              "time": {"state": "not_checked"}, "bitcoin": {"state": "not_checked"},
              "import": None, "identical_case_results": [], "trust": None}
    try:
        state = _integrity(data)
    except _Broken as broken:
        code = 4 if broken.reason in EXIT_FOUR else 2
        report.update(code=code, integrity="unsupported" if code == 4 else "broken", reason=broken.reason,
                      stage=broken.stage, seq=broken.seq, field=broken.field, message=broken.message)
        return report, None
    doc, manifest, entries = state["doc"], state["manifest"], state["entries"]
    m, n = len(entries), len(manifest["attempts"])
    row = import_row(state)
    state["import"] = row
    claim = _claim(state, row)
    others = sum(len(result["inventory"]) - (result["score"] is not None) for result, _ in state["results"])
    included = sum(len(output_paths(result)) for item, (result, _) in zip(doc["attempts"], state["results"])
                   if item["outputs"] is not None)
    other = ("checked" if included == others else NOT_INCLUDED if included == 0
             else f"{included} of {others} checked; the rest {NOT_INCLUDED}")
    report.update(plan_id=doc["plan_id"], attempts_in_file=m, max_attempts=n, completeness=completeness(m, n),
                  consistency=CONSISTENT, claim=claim, committed=_committed(manifest), label=doc["label"],
                  recovered=[entry["seq"] for entry in entries if entry["format"] == ledger.RECOVERED_FORMAT],
                  artifacts={"score": "checked", "other": other, "other_count": others, "other_checked": included},
                  code=3 if claim["state"] in ("mismatch", "not_a_claim") else 0,
                  identical_case_results=row["identical"],
                  **{"import": {key: row[key] for key in ("state", "reason", "seq", "field")}})
    lock = manifest["metadata"]["tallylock_plan"].get("lock")
    if row["state"] != "not_an_import_plan":
        report["trust"] = importrow.trust(lock, row["state"] == "consistent") + [report["completeness"]]
    if row["state"] == "inconsistent":
        report["code"] = 2
    return report, state


def verify_bytes(data: bytes) -> dict:
    """Integrity and claim rows for one receipt file's bytes; proofs are not checked."""
    return _inspect(data)[0]


def _read(path: Path) -> bytes:
    """Read a regular file without following a final link; more than the limit returns limit + 1 bytes."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
    except OSError as error:
        name = located(path)
        raise TallyLockError(f"there is no file {name}" if error.errno == errno.ENOENT else
                             f"{name} is a link. Give the file itself" if error.errno == errno.ELOOP else
                             f"cannot open the receipt file {name}: {error.strerror}", code=5) from None
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise TallyLockError("a receipt file must be a regular file", code=2)
        chunks, size = [], 0
        while size <= MAX_FILE_BYTES and (chunk := os.read(fd, min(1 << 20, MAX_FILE_BYTES + 1 - size))):
            chunks.append(chunk)
            size += len(chunk)
        return b"".join(chunks)
    finally:
        os.close(fd)


def _heads(state: dict) -> list[dict]:
    lines = state["doc"]["ledger"]
    return [{**head, "digest": hashlib.sha256(lines[head["seq"] - 1].encode("utf-8")).hexdigest()}
            for head in sorted(state["heads"], key=lambda item: item["seq"])]


class _Mismatch(Exception):
    """A proof that contradicts the ledger or cannot be read; kind is tsr_imprint, ots_digest or ots_unreadable."""

    def __init__(self, message: str, kind: str, seq: int):
        super().__init__(message)
        self.kind, self.seq = kind, seq


def _ots_problem(seq: int, error: TallyLockError) -> _Mismatch:
    """Name a digest mismatch as one; every other proof error could not be checked. Both exit 2, as in 0.1."""
    if error.message == anchors.DIGEST_MISMATCH:
        return _Mismatch(f"the OpenTimestamps proof on head {seq} does not match the ledger", "ots_digest", seq)
    return _Mismatch(f"the OpenTimestamps proof on head {seq} could not be checked: {error.message}", "ots_unreadable", seq)


def _moment(item: dict) -> tuple[str, int]:
    """A token time as fixed-width seconds and integer microseconds, so 18.5Z sorts after 18Z."""
    seconds, _, fraction = item["time"][:-1].partition(".")
    return seconds, int(fraction.ljust(6, "0"))


MAX_ONLINE_HEADERS = 303
TOO_MANY_HEADERS = ("the proofs name blocks too far apart to check in one run. Check them with "
                    "`tallylock verify FILE --chain-cache CACHE` (the command does not take `--online` and "
                    "`--chain-cache` together), or one head at a time.")
SIGNATURE_BUDGET_TEXT = ("Not checked: this file needs more than 4,000 signature checks, more than any real receipt. "
                         "Tokens checked before the limit are listed.")
OTS_BUDGET_TEXT = ("Not checked: proof too large to evaluate. The OpenTimestamps proofs in this file need more than "
                   "1,000,000 operations or 64 MiB of hashing.")


def _time_row(heads: list[dict], m: int, roots, budget: rfc3161.SignatureBudget | None = None) -> dict:
    """RFC 3161 tokens checked offline as directory verification does; positive only for head M.

    One signature budget covers the whole file; when it runs out the row is unsupported and later tokens are not read.
    """
    budget = rfc3161.SignatureBudget() if budget is None else budget
    stamps = []
    for head in heads:
        for token in head["tsr"]:
            item = {"seq": head["seq"], "state": "verified", "time": None, "signer": None, "root_sha256": None,
                    "reason": None}
            try:
                checked = rfc3161.verify(token, bytes.fromhex(head["digest"]), roots=roots, budget=budget)
                item.update(time=checked["time"], signer=checked["tsa"], root_sha256=checked["root_sha256"])
            except rfc3161.TSAError as error:
                if error.kind == "imprint":
                    raise _Mismatch(f"the timestamp token on head {head['seq']} does not match the ledger",
                                    "tsr_imprint", head["seq"]) from None
                item.update(state="rejected", reason=error.kind)
            except rfc3161.SignatureBudgetExceeded:
                return {"state": "unsupported", "reason": "signature_budget", "text": SIGNATURE_BUDGET_TEXT,
                        "tokens": stamps}
            stamps.append(item)
    good = [item for item in stamps if item["state"] == "verified"]
    latest = [item for item in good if item["seq"] == m]
    row = {"state": "no_proof", "text": "No RFC 3161 timestamp in this file.", "tokens": stamps}
    if latest:
        first = min(latest, key=_moment)
        return {**row, "state": "checked", "seq": m,
                "text": f"Attempts 1 to {m} signed at {first['time']} by {first['signer']}."}
    if good:
        k = max(item["seq"] for item in good)
        first = min((item for item in good if item["seq"] == k), key=_moment)
        return {**row, "state": "older_head", "seq": k,
                "text": f"Attempts 1 to {k} signed at {first['time']}. {_later(k, m)}"}
    if stamps:
        return {**row, "state": "not_verified", "text": "No timestamp token in this file passed its check."}
    return row


def signed_at(time: dict) -> datetime | None:
    """When the newest run was signed, by the earliest of its checked timestamps; None without one."""
    if time["state"] != "checked":
        return None
    newest = [item for item in time["tokens"] if item["state"] == "verified" and item["seq"] == time["seq"]]
    return datetime.fromisoformat(min(newest, key=_moment)["time"])


def damaged(time: dict) -> bool:
    """Whether the time row holds a token that fails its check: damaged, or not genuine. A token from a service
    that this check does not trust, or in a form that it does not support, is not judged."""
    return any(item["reason"] not in (None, "untrusted", "unsupported") for item in time.get("tokens", []))


def _too_much(heights, blocks_on_top: int) -> tuple[str, str] | None:
    """Why one online check cannot ask for all these blocks, as (kind, message); None when it can."""
    from . import headers
    heights = sorted(set(heights))
    if len(heights) > headers.MAX_HEIGHTS:
        return "too_many_heights", "too many separate blocks to check at once"
    # Request limit: with no tip every range runs to height + blocks on top; more headers than three full ranges
    # cannot be fetched serially within the deadline.
    ranges = headers._ranges(heights, blocks_on_top, heights[-1] + blocks_on_top)
    if sum(top - start + 1 for start, top in ranges) > MAX_ONLINE_HEADERS:
        return "too_many_headers", TOO_MANY_HEADERS
    return None


def _one_check(stamps: dict, blocks_on_top: int) -> tuple[set, set]:
    """The blocks one online check asks for, and the heads it leaves out. The newest head covers every run before it, so the
    walk starts there. After a head that did not fit an older one still can: its blocks may be asked for already. The first
    head that names a block is always taken, so what is too much for it alone fails the check."""
    asked, skipped = set(), set()
    for seq in sorted(stamps, reverse=True):
        wanted = asked.union(anchors.heights(stamps[seq]))
        if asked and _too_much(wanted, blocks_on_top) is not None:
            skipped.add(seq)
        else:
            asked = wanted
    return asked, skipped


def observe_online(heights, **options):
    """The online header check of a receipt file: the height and request limits, then observe and check. Beyond a limit
    nothing is sent.

    options go to headers.observe (blocks_on_top, fetch, sleep, clock, now); the page uses the defaults.
    """
    from . import headers
    kind, message = _too_much(heights, options.get("blocks_on_top", headers.BLOCKS_ON_TOP)) or (None, None)
    _require(kind is None, message, code=3, kind=kind)
    return headers.check(headers.observe(sorted(set(heights)), **options))


def _later(k: int, m: int) -> str:
    """The attempts after head k, the newest one whose proof counts. Theirs can be missing, unfinished or bad."""
    return f"{f'Attempt {m} has' if k + 1 == m else f'Attempts {k + 1} to {m} have'} no checked proof in this file."


def _unchecked(count: int, m: int, state: str) -> str:
    """The Bitcoin row with no chain to check against. It must not read as a success: a changed byte can stay unseen."""
    what, was, it = ("proof", "was", "it") if count == 1 else ("proofs", "were", "them")
    way = (f"No Bitcoin block holds the proof of attempt {m} yet. Later, run tallylock refresh in the repository of the runs, "
           "export the file again, and verify it with --online." if state == "pending" else
           f"--online or --chain-cache FILE checks {it}.")
    return f"The OpenTimestamps {what} in this file {was} not checked, and a change in {it} would not show here. {way}"


def _bitcoin_row(heads: list[dict], m: int, chain_cache, online: bool, minimum_confirmations: int,
                 observe_options: dict | None = None) -> dict:
    """OpenTimestamps proofs checked as directory verification does; positive only for head M. An online check leaves out
    older heads that are too much for it."""
    proofs = [head for head in heads if head["ots"] is not None]
    checked_against = "chain_cache" if chain_cache is not None else "online" if online else None
    row = {"state": "no_proof", "checked_against": checked_against, "providers": None, "heads": [],
           "text": "No OpenTimestamps proof in this file."}
    if not proofs:
        return row
    view = None if chain_cache is None else chain.prepare(chain_cache)
    # Every proof is read and evaluated once, in seq order, under one budget for the run, before any request.
    budget, stamps = anchors.EvaluationBudget(), {}
    for head in proofs:
        try:
            stamps[head["seq"]] = anchors.evaluate(head["ots"], head["digest"], budget)
        except TallyLockError as error:
            raise _ots_problem(head["seq"], error) from None
        except anchors.BudgetExceeded:
            return {**row, "state": "unsupported", "reason": "ots_budget", "text": OTS_BUDGET_TEXT}
    skipped = set()
    if online:
        from .headers import BLOCKS_ON_TOP
        heights, skipped = _one_check(stamps, (observe_options or {}).get("blocks_on_top", BLOCKS_ON_TOP))
        try:
            if heights:
                observed = observe_online(heights, **(observe_options or {}))
                view, row["providers"] = observed.view, observed.summary
        except TallyLockError as error:
            return {**row, "state": "failed", "text": f"The online check failed: {error.message}"}
    results = {}
    for head in proofs:
        if head["seq"] in skipped:
            # Not compared at all, also when another head asked for one of its blocks.
            row["heads"].append({"seq": head["seq"], "state": "skipped", "height": None, "confirmations": None, "time": None,
                                 "required_heights": anchors.heights(stamps[head["seq"]])})
            continue
        try:
            result = anchors.verify_evaluated(stamps[head["seq"]], view, minimum_confirmations=minimum_confirmations)
        except TallyLockError as error:
            raise _ots_problem(head["seq"], error) from None
        results[head["seq"]] = result
        row["heads"].append({"seq": head["seq"], "state": result["state"], "height": result["height"],
                             "confirmations": result["confirmations"], "time": result["time"],
                             "required_heights": result["required_heights"]})
    anchored = [seq for seq, result in results.items() if result["state"] == "anchored"]
    online_note = (" Two public servers agreed on this block. That is not the same as checking the chain yourself."
                   if checked_against == "online" else "")
    left_out = (f" {len(skipped)} older {'proof was' if len(skipped) == 1 else 'proofs were'} not checked, because one check "
                "can ask only for a limited number of blocks.") if skipped else ""
    if m in anchored:
        covers = " The newest proof covers every run." if skipped else ""
        return {**row, "state": "anchored", "seq": m,
                "text": f"Attempts 1 to {m} are in Bitcoin block {results[m]['height']}.{online_note}{left_out}{covers}"}
    if anchored:
        k = max(anchored)
        return {**row, "state": "older_head", "seq": k,
                "text": f"Attempts 1 to {k} are in Bitcoin block {results[k]['height']}. {_later(k, m)}{online_note}{left_out}"}
    latest = results.get(m)
    state = latest["state"] if latest is not None else "not_anchored"
    if checked_against is None:
        text = _unchecked(len(proofs), m, state)
    else:
        text = f"Head {m} has no Bitcoin proof." if latest is None else (
            f"The proof on head {m} is not in a Bitcoin block yet (pending). This is normal for some hours after a run. Later, "
            "run tallylock refresh in the repository of the runs and export the file again." if state == "pending" else
            f"The proof on head {m} is not anchored yet ({state}).")
    return {**row, "state": state, "text": text + left_out}


def _require(condition, message, code=2, kind=None):
    if not condition:
        error = TallyLockError(message, code=code)
        error.kind = kind
        raise error


def verify_file(path, **options) -> dict:
    """Verify one receipt file; with check_proofs, also check its timestamp proofs on head M."""
    return verify_data(_read(Path(path)), **options)


def exports(state: dict, seq: int) -> list[bytes] | None:
    """The export files of one attempt, when the file was exported with its outputs."""
    outputs, inventory = state["doc"]["attempts"][seq - 1]["outputs"], state["results"][seq - 1][0]["inventory"]
    names = sorted((path for path, value in inventory.items() if value["role"] == "import-source"), key=lambda path: path.encode("utf-8"))
    return None if outputs is None or not names or any(name not in outputs for name in names) else [_base64(outputs[name]) for name in names]


def reimport(state: dict) -> list[dict]:
    """--reimport (5.2): rerun the importer on the export bytes in the file and compare the result with
    the committed case results byte for byte. The importer version field is shown, never compared."""
    from . import imports
    lock = state["manifest"]["metadata"]["tallylock_plan"]["lock"]
    rows = []
    for seq, entry in enumerate(state["entries"], 1):
        if entry["outcome"] != "completed":
            continue
        files = exports(state, seq)
        if files is None:
            rows.append({"seq": seq, "state": "not_re_derived", "text": "not re-derived (export bytes not in file)"})
            continue
        committed = state["import"]["case_results"][seq]
        outcome = imports.run(lock, files)
        same = False
        if outcome.case_results is not None:
            fresh = canonical.loads(outcome.case_results)
            fresh["importer"] = committed["importer"]
            same = canonical.dumps(fresh) == canonical.dumps(committed)
        rows.append({"seq": seq, "state": "matches" if same else "differs",
                     "text": "re-derived: matches" if same else f"re-derived: differs at seq {seq}"})
    return rows


def verify_data(data: bytes, *, check_proofs: bool = False, chain_cache: dict | None = None, online: bool = False,
                minimum_confirmations: int = 6, roots=None, observe_options: dict | None = None,
                reimport_exports: bool = False) -> dict:
    """verify_file for bytes already read. roots replaces the pinned TSA roots and observe_options go to the
    online header check; both exist for conformance vectors only."""
    return verify_state(data, check_proofs=check_proofs, chain_cache=chain_cache, online=online,
                        minimum_confirmations=minimum_confirmations, roots=roots, observe_options=observe_options,
                        reimport_exports=reimport_exports)[0]


def verify_state(data: bytes, *, check_proofs: bool = False, chain_cache: dict | None = None, online: bool = False,
                 minimum_confirmations: int = 6, roots=None, observe_options: dict | None = None,
                 reimport_exports: bool = False) -> tuple[dict, dict | None]:
    """verify_data's report and the parsed state behind it, None unless the integrity is intact."""
    report, state = _inspect(data)
    if state is not None and reimport_exports and report["import"]["state"] == "consistent":
        report["reimport"] = reimport(state)
        if any(row["state"] == "differs" for row in report["reimport"]):
            report["code"] = 2
    if state is None or not check_proofs:
        return report, state
    inconsistent = report["code"] == 2
    heads, m = _heads(state), report["attempts_in_file"]
    try:
        report["time"] = _time_row(heads, m, roots)
        report["bitcoin"] = _bitcoin_row(heads, m, chain_cache, online, minimum_confirmations, observe_options)
    except _Mismatch as error:
        report.update(code=2, time={"state": "mismatch", "text": str(error)}, bitcoin={"state": "not_checked"})
        report.update(proof_mismatch=str(error), proof_mismatch_kind=error.kind, proof_mismatch_seq=error.seq)
        return report, state
    # Precedence (1B): a mismatch wins; then an unsupported row (a budget stop) makes the code at least 4.
    if "unsupported" in (report["time"]["state"], report["bitcoin"]["state"]):
        report["code"] = max(report["code"], 4)
    # An unsupported row never sets the consistency line (spec 1B Part 1, precedence).
    elif report["time"]["state"] == "checked" or report["bitcoin"]["state"] == "anchored":
        report["consistency"] = (f"A timestamp proof on head {m} was checked, so attempts 1 to {m} "
                                 "existed by the time it shows.")
    if report["bitcoin"]["checked_against"] is not None and report["bitcoin"]["state"] != "anchored":
        report["code"] = max(report["code"], 3)
    if damaged(report["time"]):
        report["code"] = max(report["code"], 3)
    if inconsistent:
        # Precedence (5.3): an inconsistent import row or a re-derivation difference stays exit 2.
        report["code"] = 2
    return report, state


def figures(state: dict) -> dict:
    """What tallylock score says about these runs, computed from the data of an intact file. claims is None unless
    the import check holds."""
    info, row = state["manifest"]["metadata"]["tallylock_plan"], state["import"]
    plan = tally._summary(state["doc"]["plan_id"], info["plan_number"], state["entries"])
    return {"plan": plan, "half_display": tally._fields(plan, 1)["half"],
            "aborted": sum(entry["outcome"] == "aborted" for entry in state["entries"]),
            "claims": claims.numbers(claims.Attempts(info["lock"], state["entries"], row["case_results"]))
            if row["state"] == "consistent" else None}


def make_label(title: str | None, submitted_by: str | None, links=()) -> dict:
    """A label for export; title and submitter default to plain statements."""
    label = {"title": title, "submitted_by": submitted_by if submitted_by is not None else "not stated",
             "links": list(links)}
    return label


def _read_limited(path: Path, limit: int, what: str) -> bytes:
    _require(path.is_file() and not path.is_symlink(), f"{what} is missing", code=2)
    _require(path.stat().st_size <= limit, f"too_large: {what} is over its size limit", code=4)
    return path.read_bytes()


def _read_artifact(receipt: Path, path: str, limit: int, what: str) -> bytes:
    """Read artifacts/<path> of one attempt with the no-follow directory reader that verify.full uses."""
    from .filesystem import Directory
    try:
        with Directory(receipt) as directory:
            return directory.read(f"artifacts/{path}", limit)
    except TallyLockError as error:
        _require("exceeds read limit" not in error.message, f"too_large: {what} is over its size limit", code=4)
        raise TallyLockError(f"{what} could not be read: {error.message}", code=error.code) from None


def build(repo, plan_id: str, *, label: dict | None = None, plans: int | None = None,
          with_outputs: bool = False, claim: bool = True) -> tuple[bytes, dict]:
    """Build the receipt-file bytes for one verified plan; nothing is written.

    plans is the number of plans in the source repository for the claim line, counted in repo when None.
    with_outputs includes the bytes of every output file of every attempt.
    """
    repo = Path(repo)
    manifest = ledger.load_plan(repo, plan_id)
    _require(manifest["profile"] == "artifacts-v1" and manifest["scorer"]["profile"] == "recorded-only-v1",
             "unsupported: receipt files hold only TallyLock artifacts-v1 plans with recorded-only scoring. "
             "Export a bundle instead.", code=4)
    entries, lines = ledger._read(repo, plan_id)
    _require(entries, "this plan has no attempts yet", code=3)
    checked = ledger.verify_ledger(repo, plan_id)
    _require(checked["entries"] == len(entries), "the ledger changed during export", code=5)
    directory = repo/".tallylock"/"plans"/plan_id
    label = make_label(f"TallyLock plan {plan_id[:8]}", None) if label is None else label
    if label.get("title") is None:
        label = {**label, "title": f"TallyLock plan {plan_id[:8]}"}
    problem = label_problem(label)
    _require(problem is None, f"the label {problem} is not valid: plain text on one line, http or https links")
    total = sum((directory/"attempts"/entry["attempt_id"]/"records.jsonl").stat().st_size for entry in entries)
    _require(total <= MAX_FILE_BYTES, f"too_large: the records alone are {total} bytes, over the 16 MiB file limit. "
                                      "Export a bundle instead.", code=4)
    too_large = ("Export without --with-outputs, or as a bundle." if with_outputs else "Export a bundle instead.")
    if with_outputs:
        # 0.2 step 3, S-7: a plan restored from a redacted ledger store does not hold its output bytes.
        _require(not any((directory/"attempts"/entry["attempt_id"]/"redacted.json").exists() for entry in entries),
                 "redacted: this plan comes from a redacted ledger store, so its output files are not here. "
                 "Export without --with-outputs.", code=4)
    attempts = []
    for entry in entries:
        receipt = directory/"attempts"/entry["attempt_id"]
        result_bytes = _read_limited(receipt/"result.json", MAX_CORE_BYTES, f"{entry['attempt_id']} result")
        result = canonical.loads(result_bytes)
        artifact = None
        if result["score"] is not None:
            _require(result["score"]["bytes"] <= MAX_SCORE_BYTES,
                     f"too_large: the score file of {entry['attempt_id']} is over 1 MiB", code=4)
            raw = _read_artifact(receipt, result["score"]["path"], MAX_SCORE_BYTES, "a score file")
            artifact = base64.b64encode(raw).decode("ascii")
        outputs = None
        if with_outputs:
            paths = output_paths(result)
            total += sum(4 * -(-result["inventory"][path]["bytes"] // 3) for path in paths)
            _require(total <= MAX_FILE_BYTES, f"too_large: the records and outputs are over {total} bytes, over the "
                                              f"16 MiB file limit. {too_large}", code=4)
            outputs = {path: base64.b64encode(_read_artifact(receipt, path, MAX_FILE_BYTES, f"output {named(path)}"))
                       .decode("ascii") for path in paths}
        attempts.append({"attempt_id": entry["attempt_id"], "result": result_bytes.decode("utf-8"),
                         "records": _read_limited(receipt/"records.jsonl", MAX_FILE_BYTES, "records").decode("utf-8"),
                         "score_artifact": artifact, "outputs": outputs})
    heads = []
    for seq in range(1, len(lines) + 1):
        ots = directory/f"ledger-head-{seq}.ots"
        tokens = sorted(path for path in directory.iterdir()
                        if (match := ledger._TOKEN.fullmatch(path.name)) and int(match.group(1)) == seq)
        _require(len(tokens) <= MAX_TOKENS, f"head {seq} has more than {MAX_TOKENS} timestamp tokens", code=4)
        proof = (base64.b64encode(_read_limited(ots, MAX_OTS_BYTES, "a ledger-head proof")).decode("ascii")
                 if ots.is_file() else None)
        tsr = [base64.b64encode(_read_limited(path, MAX_TSR_BYTES, "a timestamp token")).decode("ascii")
               for path in tokens]
        if proof is not None or tsr:
            heads.append({"seq": seq, "ots": proof, "tsr": tsr})
    info = manifest["metadata"]["tallylock_plan"]
    count = len(ledger.list_plans(repo)) if plans is None else plans
    if not claim:
        claim = None
    elif "lock" in info:
        # 3.4: a plan with a lock exports the pass rate, cost and intervention set, never the classic line.
        _, row, data = claims.repo_attempts(repo, plan_id, entries)
        _require(data is not None, f"the plan's case results are not consistent with its lock: {row['reason']}",
                 code=2)
        claim = claims.claim_set(data, data.tail(plan_id, info["plan_number"], count,
                                                 hashlib.sha256(lines[-1]).hexdigest()))
        _require(len(claim) <= 1000, f"claim_too_long: the claim set is {len(claim)} characters, over the 1000 the "
                                     "receipt-file claim field holds. Nothing was written.", code=4)
    else:
        claim = tally.format_claim(tally._summary(plan_id, info["plan_number"], entries), {"count": count})
    doc = {"format": FORMAT, "plan_id": plan_id,
           "plan": (directory/"manifest.json").read_bytes().decode("utf-8"),
           "ledger": [line.decode("utf-8") for line in lines], "attempts": attempts, "heads": heads,
           "claim": claim, "label": label}
    data = json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n"
    _require(len(data) <= MAX_FILE_BYTES, f"too_large: the receipt file would be {len(data)} bytes, over the "
                                          f"16 MiB limit. {too_large}", code=4)
    report = verify_bytes(data)
    _require(report["integrity"] == "intact" and report["claim"]["state"] in ("match", "no_claim")
             and (claim is None) == (report["claim"]["state"] == "no_claim"),
             "the exported receipt file did not verify", code=5)
    return data, {"plan_id": plan_id, "bytes": len(data), "attempts_in_file": report["attempts_in_file"],
                  "max_attempts": report["max_attempts"], "claim": claim}


def default_name(plan_id: str) -> str:
    return f"{plan_id[:8]}.tallylock.json"


def export(repo, plan_id: str, out_file=None, *, label: dict | None = None, with_outputs: bool = False) -> dict:
    """Write one plan as a receipt file; nothing is written when it is unsupported or too large."""
    from .filesystem import Directory
    data, info = build(repo, plan_id, label=label, with_outputs=with_outputs)
    out = Path(out_file if out_file is not None else default_name(plan_id)).absolute()
    with Directory(out.parent) as parent:
        parent.atomic_write(out.name, data)
    return {"format": "tallylock.export.v1", "code": 0, "kind": "receipt", "out": str(out), **info}
