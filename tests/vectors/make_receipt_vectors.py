"""Write the tallylock.receipt-file.v1 conformance vectors with fixed nonces, keys and times and no network.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_receipt_vectors.py
Each case gets receipt.tallylock.json (or recipe.json) and expected.json; see receipt-file/README.md.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
import copy
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent, HERE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from Cryptodome.Hash import SHA256  # noqa: E402
from Cryptodome.PublicKey import ECC  # noqa: E402
from Cryptodome.Signature import DSS  # noqa: E402
import rfc8785  # noqa: E402

from opentimestamps.core.notary import BitcoinBlockHeaderAttestation, PendingAttestation, UnknownAttestation  # noqa: E402
from opentimestamps.core.op import OpSHA256  # noqa: E402
from opentimestamps.core.serialize import BytesDeserializationContext, BytesSerializationContext  # noqa: E402
from opentimestamps.core.timestamp import DetachedTimestampFile, Timestamp  # noqa: E402

from tallylock import canonical, ledger, receipt, records, tally, timestamping  # noqa: E402
import test_rfc3161  # noqa: E402
from test_transport import ORIGIN, reply  # noqa: E402


OUT = HERE/"receipt-file"
FILE = "receipt.tallylock.json"
ARGV = ["python3", "eval.py", "--seed", "{seed}"]
GIT_HEAD = "a1" * 20
NONCE = "5eed" * 8
OTS_NONCE = "0a" * 16
AUTO = object()
_P256_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _key(label: str):
    secret = 1 + int(sha(f"tallylock receipt vectors {label}".encode()), 16) % (_P256_ORDER - 1)
    return ECC.construct(curve="P-256", d=secret)


@contextmanager
def fixed_forge():
    """The test TSA from test_rfc3161 with fixed keys and RFC 6979 signatures, so every byte repeats."""
    keys = iter([_key("root"), _key("signer")])
    saved = test_rfc3161.ECC, test_rfc3161.sign
    test_rfc3161.ECC = type("FixedKeys", (), {"generate": staticmethod(lambda curve: next(keys))})
    test_rfc3161.sign = lambda key, data: DSS.new(key, "deterministic-rfc6979", encoding="der").sign(SHA256.new(data))
    try:
        yield test_rfc3161.Forge(label="Receipt Vectors")
    finally:
        test_rfc3161.ECC, test_rfc3161.sign = saved


def plan(n=3, *, number=1, metadata=None, setup=None, profile="artifacts-v1", scorer="recorded-only-v1",
         info=None, ids=None, drop_info=False):
    """A TallyLock plan manifest shaped exactly as ledger.start_plan writes it, with a fixed nonce."""
    ids = ids or [f"run-{k}" for k in range(1, n + 1)]
    manifest = {
        "format": "prove.manifest.v1", "nonce": NONCE, "name": "TallyLock plan",
        "description": "Repeated attempts of one fixed command and configuration.", "profile": profile,
        "attempts": [{"id": item, "sample_ids": ["s1"] if profile == "trace-v1" else []} for item in ids],
        "dataset": {"name": "unspecified", "sha256": "d" * 64 if scorer == "fixture-exact-v1" else None},
        "model": {"id": "unspecified", "evidence": "self_declared", "sha256": None},
        "harness": {"name": "external", "revision": "unspecified", "config": {}},
        "generation": {"prompt_sha256": None, "parameters": {}},
        "scorer": {"profile": scorer, "revision": "unspecified"},
        "analysis": {"revision": "unspecified", "plan_sha256": None},
        "budget": {"max_calls": None, "max_input_tokens": None, "max_output_tokens": None},
        "stopping_rule": f"at most {n} attempts; every attempt is recorded in the plan ledger", "metadata": {}}
    identity = {"format": ledger.KEY_FORMAT, "head": GIT_HEAD, "diff_sha256": sha(b""), "argv": ARGV,
                "configs": {}, "max_attempts": n}
    if setup is not None:
        identity["setup"] = {**setup, "format": ledger.SETUP_FORMAT}
    identity["key"] = canonical.digest(identity)
    if not drop_info:
        manifest["metadata"]["tallylock_plan"] = {"format": ledger.PLAN_FORMAT, "plan_number": number,
                                                  **{k: v for k, v in identity.items() if k != "format"},
                                                  **(info or {})}
    manifest["metadata"].update(metadata or {})
    return manifest


def attempt(manifest, seq, spec, *, attempt_id=None, outcome=None, meta=None, aggregate=AUTO, registration=None):
    """One sealed attempt's result, records and score bytes, built the way ledger.run_attempt seals them."""
    attempt_id = attempt_id or f"run-{seq}"
    exit_code, score = spec.get("exit", 0), spec.get("score")
    outcome = outcome or ("completed" if exit_code == 0 else "failed")
    reason = None if outcome == "completed" else f"exit code {exit_code}"
    score_value = None if score is None else {"numerator": score[0], "denominator": score[1]}
    stdout = f"attempt {seq}\n" + ("" if score is None else f"tallylock: score={score[0]}/{score[1]}\n")
    files = {"stdout.log": stdout.encode(), "stderr.log": b"" if exit_code == 0 else b"failed\n"}
    roles = {"stdout.log": "stdout", "stderr.log": "stderr"}
    media = {"stdout.log": "text/plain", "stderr.log": "text/plain"}
    for path, data in spec.get("extra_files", {}).items():
        files[path], roles[path], media[path] = data, "output", "application/octet-stream"
    if spec.get("no_logs"):
        for path in ("stdout.log", "stderr.log"):
            del files[path], roles[path], media[path]
    if score is not None:
        files["score.json"] = canonical.dumps({"format": "tallylock.score.v1", "source": "stdout", **score_value})
        roles["score.json"], media["score.json"] = "score", "application/json"
    inventory = {path: {"sha256": sha(data), "bytes": len(data), "role": roles[path], "media_type": media[path]}
                 for path, data in files.items()}
    built = records.build(manifest, attempt_id, inventory, outcome, reason)
    duration = spec.get("duration", 1000 + 7 * seq)
    info = {"format": ledger.ATTEMPT_FORMAT, "argv": ARGV,
            "executed_argv": [arg.replace("{seed}", str(seq)) for arg in ARGV], "seed": seq,
            "exit_code": exit_code, "duration_ms": duration, "score": score_value,
            "score_source": None if score is None else "stdout",
            "streams": {name: {"bytes": len(files.get(f"{name}.log", b"")), "captured": len(files.get(f"{name}.log", b"")),
                               "truncated": False} for name in ("stdout", "stderr")},
            "outputs": None}
    info.update(meta or {})
    score_entry = None if score is None else {
        "path": "score.json", "sha256": inventory["score.json"]["sha256"], "bytes": inventory["score.json"]["bytes"],
        "profile": "recorded-only-v1", "aggregate": score_value if aggregate is AUTO else aggregate}
    result = {"format": "prove.result.v1", "registration_id": registration or canonical.digest(manifest),
              "attempt_id": attempt_id, "profile": manifest["profile"], "outcome": outcome, "reason": reason,
              "inventory": inventory, "records": built.metadata, "resources": built.resources, "score": score_entry,
              "metadata": {"tallylock_attempt": info}}
    return {"result": canonical.dumps(result), "records": built.data, "score": files.get("score.json"), "files": files}


def line(plan_id, seq, spec, result: bytes, previous, **changes) -> bytes:
    exit_code, score = spec.get("exit", 0), spec.get("score")
    entry = {"format": ledger.RECOVERED_FORMAT if spec.get("recovered") else ledger.LEDGER_FORMAT,
             "plan_id": plan_id, "seq": seq, "attempt_id": f"run-{seq}", "receipt_id": sha(result),
             "outcome": "completed" if exit_code == 0 else "failed", "exit_code": exit_code,
             "duration_ms": spec.get("duration", 1000 + 7 * seq),
             "score": None if score is None else {"numerator": score[0], "denominator": score[1]},
             "argv": ARGV, "prev_sha256": previous}
    entry.update(changes)
    return canonical.dumps(entry)


def ots_proof(digest: str) -> bytes:
    """A real pending OpenTimestamps proof for one head, with a fixed nonce."""
    _, commitment = timestamping._fresh_stamp(digest, OTS_NONCE)
    return timestamping._merge(None, digest, OTS_NONCE, commitment, reply(commitment, ORIGIN))


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


class Builder:
    def __init__(self, forge):
        self.forge = forge

    def doc(self, specs, *, n=None, number=1, plans=1, heads=(), claim=AUTO, label=None, manifest=None,
            overrides=None, lines_changes=None, outputs=()):
        """A receipt file as a dict; overrides change one attempt's result, lines_changes one ledger line."""
        n = n or len(specs)
        manifest = manifest or plan(n, number=number)
        plan_bytes = canonical.dumps(manifest)
        plan_id = sha(plan_bytes)
        attempts, lines, previous = [], [], None
        for seq, spec in enumerate(specs, 1):
            built = attempt(manifest, seq, spec, **(overrides or {}).get(seq, {}))
            data = line(plan_id, seq, spec, built["result"], previous, **(lines_changes or {}).get(seq, {}))
            previous = sha(data)
            lines.append(data)
            paths = receipt.output_paths(canonical.loads(built["result"])) if seq in outputs else None
            attempts.append({"attempt_id": f"run-{seq}", "result": built["result"].decode(),
                             "records": built["records"].decode(),
                             "score_artifact": None if built["score"] is None else b64(built["score"]),
                             "outputs": None if paths is None else {path: b64(built["files"][path]) for path in paths}})
        if claim is AUTO:
            entries = [canonical.loads(item) for item in lines]
            claim = tally.format_claim(tally._summary(plan_id, number, entries), {"count": plans})
        return {"format": receipt.FORMAT, "plan_id": plan_id, "plan": plan_bytes.decode(),
                "ledger": [item.decode() for item in lines], "attempts": attempts,
                "heads": [self.head(seq, lines[seq - 1]) for seq in heads], "claim": claim,
                "label": label or {"title": "Sample receipt", "submitted_by": "TallyLock vectors",
                                   "links": ["https://example.com/tallylock"]}}

    def head(self, seq, data: bytes) -> dict:
        digest = sha(data)
        return {"seq": seq, "ots": b64(ots_proof(digest)), "tsr": [b64(self.forge.reply(bytes.fromhex(digest)))]}


def encode(doc, *, pretty=False) -> bytes:
    if pretty:
        return json.dumps(doc, ensure_ascii=False, indent=2).encode() + b"\n"
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


def rechain(doc):
    """Recompute every prev_sha256 so the chain stays intact after an edit."""
    previous = None
    lines = []
    for text in doc["ledger"]:
        entry = canonical.loads(text.encode())
        entry["prev_sha256"] = previous
        data = canonical.dumps(entry)
        previous = sha(data)
        lines.append(data.decode())
    doc["ledger"] = lines
    return doc


def edit_line(doc, index, **changes):
    entry = canonical.loads(doc["ledger"][index].encode())
    entry.update(changes)
    doc["ledger"][index] = canonical.dumps(entry).decode()
    return doc


def replan(doc, manifest, *, raw: bytes | None = None):
    """Swap in another plan and its ID; the ledger keeps its old plan_id."""
    data = raw if raw is not None else canonical.dumps(manifest)
    doc["plan"], doc["plan_id"] = data.decode(), sha(data)
    return doc


def artifact_events(result) -> list[dict]:
    """The artifacts-v1 records for a result, generated as protocol v1 does but without validating it."""
    base = {"format": "prove.event.v1", "registration_id": result["registration_id"],
            "attempt_id": result["attempt_id"]}
    ordered = sorted(result["inventory"].items(), key=lambda item: item[0].encode("utf-8"))
    events = [{**base, "index": index, "kind": "artifact", "path": path, "sha256": entry["sha256"],
               "bytes": entry["bytes"]} for index, (path, entry) in enumerate(ordered)]
    return events + [{**base, "index": len(events), "kind": "attempt_end", "outcome": result["outcome"],
                      "reason": result["reason"]}]


def reseal(doc, index, fn):
    """Edit one attempt's result, then redo every hash that depends on it: its records, the
    records metadata, receipt_id, the prev_sha256 chain and the claim, so only the edit is wrong."""
    item = doc["attempts"][index]
    result = canonical.loads(item["result"].encode())
    fn(result)
    events = artifact_events(result)
    data = records.encode(events)
    result["records"] = records._metadata(data, events)
    raw = canonical.dumps(result)
    item["result"], item["records"] = raw.decode(), data.decode()
    edit_line(doc, index, receipt_id=sha(raw), outcome=result["outcome"])
    rechain(doc)
    entries = [canonical.loads(text.encode()) for text in doc["ledger"]]
    doc["claim"] = tally.format_claim(tally._summary(doc["plan_id"], 1, entries), {"count": 1})
    return doc


def nested(depth_value: int, *, start: int):
    """Arrays nested so that the innermost scalar sits at depth_value, the outermost array at start."""
    value = 0
    for _ in range(depth_value - start):
        value = [value]
    return value


def cases(build: Builder):
    """Yield (name, data or recipe, intent) for every 1A case."""
    three = [{"score": (371, 500)}, {"exit": 1}, {"score": (74, 100)}]
    base = build.doc(three, heads=(3,))
    plain = build.doc(three)

    def case(name, value, integrity="intact", reason=None, stage=None, claim=None):
        data = value if isinstance(value, bytes) else encode(value)
        return name, data, {"integrity": integrity, "reason": reason, "stage": stage, "claim": claim}

    def bad(name, value, reason, stage, integrity="broken"):
        return case(name, value, integrity, reason, stage)

    def changed(doc=base, fn=None):
        clone = copy.deepcopy(doc)
        fn(clone)
        return clone

    # Valid files.
    yield case("valid-one-attempt", build.doc([{"score": (3, 4)}], n=5), claim="match")
    yield case("valid-twenty-attempts", build.doc([{"score": (k, 20)} for k in range(1, 21)], heads=(20,)), claim="match")
    yield case("valid-failed-attempt", base, claim="match")
    yield case("valid-completed-unscored", build.doc([{"score": (1, 2)}, {}, {"score": (2, 3)}]), claim="match")
    yield case("valid-all-unscored", build.doc([{}, {}]), claim="match")
    yield case("valid-recovered-line", build.doc([{"score": (1, 2), "recovered": True}]), claim="match")
    yield case("valid-normal-recovered-normal", build.doc([{"score": (1, 2)}, {"score": (2, 3), "recovered": True},
                                                          {"score": (3, 4)}]), claim="match")
    yield case("valid-truncated-prefix", build.doc(three, n=5), claim="match")
    yield case("valid-full-plan", plain, claim="match")
    yield case("valid-failed-with-score", build.doc([{"score": (1, 2)}, {"exit": 2, "score": (9, 10)},
                                                    {"score": (3, 5)}]), claim="match")
    yield case("valid-heads-none", plain, claim="match")
    yield case("valid-heads-older-only", build.doc(three, heads=(1,)), claim="match")
    yield case("valid-heads-latest", base, claim="match")
    yield case("valid-pretty-printed", encode(base, pretty=True), claim="match")
    notes = build.doc(three, manifest=plan(3, setup={"notes": "line one\u2028line two\u2029end"}))
    yield case("valid-text-u2028-in-setup-notes", notes, claim="match")
    keyed = build.doc(three, manifest=plan(3, metadata={"order": {"\ue000": 1, "\U0001f600": 2, "z": 3}}))
    yield case("valid-key-order-utf16", keyed, claim="match")
    yield case("valid-plan-depth-64", build.doc(three, manifest=plan(3, metadata={"deep": nested(64, start=2)})),
               claim="match")
    yield case("valid-label-astral-200", changed(fn=lambda d: d["label"].update(title="\U0001f600" * 200)),
               claim="match")
    yield case("valid-label-no-links", changed(fn=lambda d: d["label"].update(links=[])), claim="match")

    # Plan and ledger.
    yield bad("invalid-plan-changed", changed(fn=lambda d: d.update(plan=d["plan"].replace("TallyLock plan",
                                                                                           "TallyLock plan!"))),
              "plan_invalid", 5)
    yield bad("invalid-plan-tallylock-plan-missing", changed(fn=lambda d: replan(d, plan(3, drop_info=True))),
              "plan_invalid", 5)
    yield bad("invalid-plan-max-attempts-differs", changed(fn=lambda d: replan(d, plan(3, info={"max_attempts": 4}))),
              "plan_invalid", 7)
    yield bad("invalid-plan-attempt-ids-nonsequential",
              changed(fn=lambda d: replan(d, plan(3, ids=["run-1", "run-3", "run-2"]))), "plan_invalid", 7)
    yield bad("invalid-plan-noncanonical", changed(fn=lambda d: d.update(plan=d["plan"].replace(",", ", ", 1))),
              "plan_invalid", 5)
    order = plan(3, metadata={"order": {"\ue000": 1, "\U0001f600": 2}})
    codepoint = json.dumps(order, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    assert codepoint != canonical.dumps(order)
    yield bad("invalid-plan-key-order-codepoint", changed(fn=lambda d: replan(d, None, raw=codepoint)), "plan_invalid", 5)
    deep = rfc8785.dumps(plan(3, metadata={"deep": nested(65, start=2)}))
    yield bad("invalid-plan-depth-65", changed(fn=lambda d: replan(d, None, raw=deep)), "plan_invalid", 5)
    yield bad("invalid-plan-max-attempts-boolean",
              changed(fn=lambda d: replan(d, plan(1, info={"max_attempts": True}, ids=["run-1"]))), "plan_invalid", 5)
    yield bad("invalid-plan-number-boolean", changed(fn=lambda d: replan(d, plan(3, info={"plan_number": True}))),
              "plan_invalid", 5)
    yield bad("invalid-ledger-empty", changed(fn=lambda d: d.update(ledger=[], attempts=[], heads=[])), "malformed", 8)
    yield bad("invalid-ledger-edited-middle", changed(fn=lambda d: edit_line(d, 1, duration_ms=1)), "edited", 12)
    yield bad("invalid-ledger-edited-last", changed(fn=lambda d: edit_line(d, 2, exit_code=3)), "edited", 16)
    yield bad("invalid-ledger-reordered", changed(fn=lambda d: d.update(ledger=[d["ledger"][0], d["ledger"][2],
                                                                                d["ledger"][1]])), "reordered", 11)
    yield bad("invalid-ledger-duplicated", changed(fn=lambda d: d.update(ledger=[d["ledger"][0], d["ledger"][1],
                                                                                 d["ledger"][1], d["ledger"][2]])),
              "duplicated", 9)
    yield bad("invalid-ledger-prev-sha-break", changed(fn=lambda d: edit_line(d, 1, prev_sha256="0" * 64)), "edited", 12)
    yield bad("invalid-ledger-seq-gap", changed(fn=lambda d: d.update(ledger=[d["ledger"][0], d["ledger"][2]])),
              "removed", 10)
    yield bad("invalid-ledger-noncanonical", changed(fn=lambda d: d["ledger"].__setitem__(
        0, d["ledger"][0].replace(",", ", ", 1))), "malformed", 8)
    yield bad("invalid-ledger-line-not-object", changed(fn=lambda d: d["ledger"].__setitem__(0, "[]")), "malformed", 8)
    yield bad("invalid-plan-not-object", changed(fn=lambda d: replan(d, None, raw=b"[]")), "plan_invalid", 5)
    yield bad("invalid-ledger-unknown-field", changed(fn=lambda d: edit_line(d, 0, note="x")), "malformed", 8)
    yield bad("invalid-ledger-exit-code-boolean", changed(fn=lambda d: edit_line(d, 0, exit_code=False)), "malformed", 8)
    yield bad("invalid-ledger-seq-boolean", changed(fn=lambda d: edit_line(d, 0, seq=True)), "malformed", 8)
    yield bad("invalid-ledger-duration-boolean", changed(fn=lambda d: edit_line(d, 0, duration_ms=True)), "malformed", 8)
    yield bad("invalid-pair-8-and-12", changed(fn=lambda d: edit_line(d, 1, attempt_id="run-02", prev_sha256="0" * 64)),
              "malformed", 8)
    too_many = build.doc(three[:2], n=2)
    extra = attempt(plan(3), 3, three[2])
    too_many["ledger"].append(line(too_many["plan_id"], 3, three[2], extra["result"],
                                   sha(too_many["ledger"][1].encode())).decode())
    too_many["attempts"].append({"attempt_id": "run-3", "result": extra["result"].decode(),
                                 "records": extra["records"].decode(), "score_artifact": b64(extra["score"]),
                                 "outputs": None})
    yield bad("invalid-ledger-too-many", too_many, "too_many", 13)

    # Attempts, results and bindings.
    yield bad("invalid-attempts-length", changed(fn=lambda d: d["attempts"].pop()), "malformed", 14)
    yield bad("invalid-attempt-missing-field", changed(fn=lambda d: d["attempts"][0].pop("outputs")), "malformed", 14)
    yield bad("invalid-attempt-extra-field", changed(fn=lambda d: d["attempts"][0].update(note="x")), "malformed", 14)
    yield bad("invalid-attempt-wrong-kind", changed(fn=lambda d: d["attempts"][0].update(records=[])), "malformed", 14)
    yield bad("invalid-attempt-id-differs", changed(fn=lambda d: d["attempts"][0].update(attempt_id="run-2")),
              "malformed", 14)
    yield bad("invalid-receipt-id-mismatch", changed(fn=lambda d: edit_line(d, 2, receipt_id="e" * 64)), "edited", 16)
    yield bad("invalid-result-noncanonical", changed(fn=lambda d: d["attempts"][1].update(
        result=d["attempts"][1]["result"] + " ")), "receipt_invalid", 15)
    yield bad("invalid-pair-15-and-16", changed(fn=lambda d: (d["attempts"][2].update(
        result=d["attempts"][2]["result"].replace(",", ", ", 1)), edit_line(d, 2, receipt_id="e" * 64))),
              "receipt_invalid", 15)

    def records_root(d):
        result = canonical.loads(d["attempts"][0]["result"].encode())
        result["records"]["root"] = "f" * 64
        data = canonical.dumps(result)
        d["attempts"][0]["result"] = data.decode()
        edit_line(d, 0, receipt_id=sha(data))
        return rechain(d)
    yield bad("invalid-records-root-changed", changed(fn=records_root), "receipt_invalid", 15)
    yield bad("invalid-records-text-changed", changed(fn=lambda d: d["attempts"][0].update(
        records=d["attempts"][0]["records"].replace("attempt_end", "attempt_end ", 1))), "receipt_invalid", 15)
    binding = {
        "registration-id": ({"registration": "c" * 64}, "receipt_invalid", 15),
        "attempt-id": ({"attempt_id": "run-1"}, "edited", 16),
        "outcome": ({"outcome": "failed"}, "edited", 16),
        "exit-code": ({"meta": {"exit_code": 7}}, "edited", 16),
        "duration-ms": ({"meta": {"duration_ms": 5}}, "edited", 16),
        "score": ({"meta": {"score": {"numerator": 1, "denominator": 1}}}, "edited", 16),
        "argv": ({"meta": {"argv": ["python3", "other.py"]}}, "edited", 16),
        "score-aggregate": ({"aggregate": {"numerator": 1, "denominator": 1}}, "edited", 16),
        "attempt-format": ({"meta": {"format": "tallylock.attempt.v0"}}, "receipt_invalid", 15),
        "attempt-exit-code-boolean": ({"meta": {"exit_code": False}}, "receipt_invalid", 15),
    }
    for name, (override, reason, stage) in binding.items():
        yield bad(f"invalid-binding-{name}", build.doc(three, overrides={3: override}), reason, stage)
    other_argv = ["python3", "other.py"]
    yield bad("invalid-binding-plan-argv", build.doc(three, overrides={3: {"meta": {"argv": other_argv}}},
                                                     lines_changes={3: {"argv": other_argv}}), "edited", 16)

    # Protocol v1 result and path rules, each reached with every dependent hash redone.
    def result_case(*edits, index=0):
        return changed(plain, lambda d: reseal(d, index, lambda r: [edit(r) for edit in edits]))

    def add(path, source="stderr.log"):
        return lambda r: r["inventory"].__setitem__(path, dict(r["inventory"][source]))
    yield case("valid-result-resealed", result_case(), claim="match")
    yield bad("invalid-result-completed-with-reason", result_case(lambda r: r.update(reason="note")),
              "receipt_invalid", 15)
    yield bad("invalid-result-completed-empty-reason", result_case(lambda r: r.update(reason="")), "receipt_invalid", 15)
    yield bad("invalid-result-failed-null-reason", result_case(lambda r: r.update(reason=None), index=1),
              "receipt_invalid", 15)
    yield bad("invalid-result-failed-empty-reason", result_case(lambda r: r.update(reason=""), index=1),
              "receipt_invalid", 15)
    yield bad("invalid-result-two-score-roles", result_case(add("extra-score.json", "score.json")), "receipt_invalid", 15)
    yield bad("invalid-result-not-object", changed(plain, lambda d: d["attempts"][0].update(result="[]")),
              "receipt_invalid", 15)
    paths = {
        "colon": ["stderr.log:alt"], "file-and-directory": ["stderr.log/x"], "prefix-case": ["Logs/a.log", "logs/b.log"],
        "casefold-sharp-s": ["STRASSE.log", "stra\u00dfe.log"], "casefold-capital-sharp-s": ["STRA\u1e9eE.log", "strasse.log"],
        "not-nfc": ["e\u0301.log"], "control": ["a\u0085.log"], "backslash": ["a\\b.log"], "trailing-dot": ["a.log."],
        "trailing-space": ["logs /a.log"], "dot-dot": ["../a.log"], "leading-slash": ["/a.log"],
        "empty-component": ["a//b.log"], "component-256-bytes": ["x" * 256],
        "1025-bytes": ["/".join(["x" * 255] * 4 + ["x"])],
        "not-nfc-unicode15": ["x\U0001e08f\u0316.log"],
    }
    for name, added in paths.items():
        yield bad(f"invalid-result-path-{name}", result_case(*map(add, added)), "receipt_invalid", 15)
    yield case("valid-result-path-dotless-i", result_case(add("\u0131.log"), add("I.log")), claim="match")
    yield case("valid-result-path-unicode15-mark", result_case(add("x\u0316\U0001e08f.log")), claim="match")
    yield case("valid-result-path-unicode16-pair", result_case(add("\U00010d50.log"), add("\U00010d70.log")),
               claim="match")

    # Score artifacts and outputs.
    yield bad("invalid-score-artifact-changed", changed(fn=lambda d: d["attempts"][0].update(
        score_artifact=b64(b"{}"))), "artifact_mismatch", 17)
    yield bad("invalid-score-artifact-null-with-score", changed(fn=lambda d: d["attempts"][0].update(score_artifact=None)),
              "artifact_mismatch", 17)
    yield bad("invalid-score-artifact-without-score", changed(fn=lambda d: d["attempts"][1].update(
        score_artifact=b64(b"x"))), "artifact_mismatch", 17)
    yield bad("invalid-score-artifact-oversize", changed(fn=lambda d: d["attempts"][0].update(
        score_artifact=b64(b"x" * (receipt.MAX_SCORE_BYTES + 1)))), "artifact_mismatch", 17)
    yield bad("invalid-pair-17-base64-and-size", changed(fn=lambda d: d["attempts"][0].update(
        score_artifact=b64(b"x" * (receipt.MAX_SCORE_BYTES + 1)) + " ")), "artifact_mismatch", 17)
    yield bad("invalid-base64-noncanonical", changed(fn=lambda d: d["attempts"][0].update(score_artifact="QR==")),
              "artifact_mismatch", 17)
    yield bad("invalid-base64-whitespace", changed(fn=lambda d: d["attempts"][0].update(
        score_artifact=d["attempts"][0]["score_artifact"][:4] + "\n" + d["attempts"][0]["score_artifact"][4:])),
              "artifact_mismatch", 17)
    yield bad("invalid-base64-bad-padding", changed(fn=lambda d: d["attempts"][0].update(score_artifact="QQ=")),
              "artifact_mismatch", 17)
    # 1A refused any outputs as unsupported; from 1B an empty object for an attempt with output files fails stage 18.
    yield bad("invalid-outputs-not-null", changed(fn=lambda d: d["attempts"][0].update(outputs={})), "artifact_mismatch",
              18)
    for name, value in (("number", 1), ("list", []), ("string", "x"), ("boolean", True)):
        yield bad(f"invalid-outputs-{name}", changed(fn=lambda d, v=value: d["attempts"][0].update(outputs=v)),
                  "malformed", 14)

    # Heads.
    def head(fn):
        return changed(fn=lambda d: fn(d["heads"]))
    yield bad("invalid-head-duplicate-seq", head(lambda h: h.append(copy.deepcopy(h[0]))), "head_invalid", 19)
    yield bad("invalid-head-seq-zero", head(lambda h: h[0].update(seq=0)), "head_invalid", 19)
    yield bad("invalid-head-seq-beyond", head(lambda h: h[0].update(seq=4)), "head_invalid", 19)
    yield bad("invalid-head-seq-boolean", head(lambda h: h[0].update(seq=True)), "head_invalid", 19)
    yield bad("invalid-head-no-proof", head(lambda h: h[0].update(ots=None, tsr=[])), "head_invalid", 19)
    yield bad("invalid-head-oversize-token", head(lambda h: h[0].update(tsr=[b64(b"\x30" * (receipt.MAX_TSR_BYTES + 1))])),
              "head_invalid", 19)
    yield bad("invalid-head-too-many-tokens", head(lambda h: h[0].update(tsr=h[0]["tsr"] * 9)), "head_invalid", 19)
    yield bad("invalid-head-ots-not-string", head(lambda h: h[0].update(ots=5)), "head_invalid", 19)
    yield bad("invalid-head-ots-base64", head(lambda h: h[0].update(ots=h[0]["ots"] + "=")), "head_invalid", 19)
    yield bad("invalid-head-unknown-field", head(lambda h: h[0].update(note="x")), "head_invalid", 19)

    # Claim field (stage 20) and label (stage 21).
    yield bad("invalid-claim-leading-space", changed(fn=lambda d: d.update(claim=" " + d["claim"])), "malformed", 20)
    yield bad("invalid-claim-trailing-space", changed(fn=lambda d: d.update(claim=d["claim"] + " ")), "malformed", 20)
    yield bad("invalid-claim-u2028", changed(fn=lambda d: d.update(claim=d["claim"] + "\u2028x")), "malformed", 20)
    yield bad("invalid-claim-empty", changed(fn=lambda d: d.update(claim="")), "malformed", 20)
    yield bad("invalid-claim-too-long", changed(fn=lambda d: d.update(claim="x" * 1001)), "malformed", 20)
    yield bad("invalid-label-title-u2028", changed(fn=lambda d: d["label"].update(title="A\u2028B")), "label_invalid", 21)
    yield bad("invalid-label-title-u2029", changed(fn=lambda d: d["label"].update(title="A\u2029B")), "label_invalid", 21)
    yield bad("invalid-label-submitted-by-u2028", changed(fn=lambda d: d["label"].update(submitted_by="A\u2028B")),
              "label_invalid", 21)
    yield bad("invalid-label-astral-201", changed(fn=lambda d: d["label"].update(title="\U0001f600" * 201)),
              "label_invalid", 21)
    yield bad("invalid-label-javascript-link", changed(fn=lambda d: d["label"].update(links=["javascript:alert(1)"])),
              "label_invalid", 21)
    yield bad("invalid-label-link-quote", changed(fn=lambda d: d["label"].update(links=['https://example.com/"x'])),
              "label_invalid", 21)
    yield bad("invalid-label-unknown-field", changed(fn=lambda d: d["label"].update(note="x")), "label_invalid", 21)
    yield bad("invalid-label-title-space", changed(fn=lambda d: d["label"].update(title="Title ")), "label_invalid", 21)
    forbidden = [("c0-first", "\u0000"), ("c0-last", "\u001f"), ("c1-first", "\u007f"), ("c1-last", "\u009f"),
                 ("u00ad", "\u00ad"), ("u061c", "\u061c"), ("u180e", "\u180e"), ("u200b", "\u200b"),
                 ("u200f", "\u200f"), ("u2028", "\u2028"), ("u202e", "\u202e"), ("u2060", "\u2060"),
                 ("u206f", "\u206f"), ("ufeff", "\ufeff"), ("ufff9", "\ufff9"), ("ufffb", "\ufffb"),
                 ("ue0000", "\U000e0000"), ("ue007f", "\U000e007f"), ("u00a0", "\u00a0"), ("u1680", "\u1680"),
                 ("u2000", "\u2000"), ("u200a", "\u200a"), ("u202f", "\u202f"), ("u205f", "\u205f"),
                 ("u3000", "\u3000")]
    for name, char in forbidden:
        yield bad(f"invalid-text-title-{name}", changed(fn=lambda d, c=char: d["label"].update(title=f"A{c}B")),
                  "label_invalid", 21)
    yield case("valid-text-title-allowed-neighbours", changed(fn=lambda d: d["label"].update(
        title="A\u00a1\u00ac\u061b\u061d\u180d\u2027\u2030\u205e\u2070\u3001\ufefe\ufff8\ufffc\U000e0080B")),
               claim="match")

    # Strict JSON, shape and precedence.
    data = encode(base)
    yield bad("invalid-json-duplicate-key-depth-1", data.replace(b"{", b'{"label":{},', 1), "malformed", 2)
    yield bad("invalid-json-duplicate-key-depth-5", data.replace(b"{", b'{"x":{"a":{"b":{"c":{"k":1,"k":2}}}},', 1),
              "malformed", 2)
    for name, token in (("float", b"3.0"), ("exponent", b"1e2"), ("negative-zero", b"-0"),
                        ("unsafe-integer", b"9007199254740992")):
        assert data.count(b'{"seq":3,') == 1
        yield bad(f"invalid-json-number-{name}", data.replace(b'{"seq":3,', b'{"seq":' + token + b",", 1), "malformed", 2)
    yield bad("invalid-json-bom", b"\xef\xbb\xbf" + data, "malformed", 2)
    marked = encode(changed(fn=lambda d: d["label"].update(title="MARKER")))
    yield bad("invalid-json-malformed-utf8", marked.replace(b"MARKER", b"MA\xc3\x28ER"), "malformed", 2)
    yield bad("invalid-json-lone-surrogate", marked.replace(b"MARKER", b"MA\\ud800ER"), "malformed", 2)
    yield bad("invalid-json-outer-depth-64", data.replace(b"{", b'{"x":' + json.dumps(nested(64, start=1)).encode() + b",",
                                                          1), "malformed", 3)
    yield bad("invalid-json-outer-depth-65", data.replace(b"{", b'{"x":' + json.dumps(nested(65, start=1)).encode() + b",",
                                                          1), "malformed", 2)
    yield bad("invalid-json-trailing-data", data + b"{}", "malformed", 2)
    yield bad("invalid-top-level-array", b"[]", "malformed", 3)
    yield bad("invalid-unknown-field", changed(fn=lambda d: d.update(extra=None)), "malformed", 3)
    yield bad("invalid-missing-field", changed(fn=lambda d: d.pop("label")), "malformed", 3)
    yield bad("invalid-claim-wrong-kind", changed(fn=lambda d: d.update(claim=5)), "malformed", 3)
    yield bad("invalid-label-null", changed(fn=lambda d: d.update(label=None)), "malformed", 3)
    yield bad("invalid-format-wrong", changed(fn=lambda d: d.update(format="tallylock.receipt-file.v2")), "malformed", 4)
    yield bad("invalid-plan-id-not-hex", changed(fn=lambda d: d.update(plan_id=d["plan_id"].upper())), "malformed", 4)

    def three_faults(d):
        d["label"]["title"] = ""
        d["attempts"][0]["outputs"] = {}
        edit_line(d, 2, receipt_id="e" * 64)
    yield bad("invalid-precedence-three-faults", changed(fn=three_faults), "edited", 16)
    yield "invalid-file-too-large", {"recipe": {"base": "valid-heads-latest", "pad_spaces_to": receipt.MAX_FILE_BYTES + 1}}, \
        {"integrity": "unsupported", "reason": "too_large", "stage": 1, "claim": None}

    # Unsupported plans.
    yield bad("unsupported-trace-plan", changed(fn=lambda d: replan(d, plan(3, profile="trace-v1"))), "unsupported", 6,
              integrity="unsupported")
    yield bad("unsupported-fixture-exact-plan",
              changed(fn=lambda d: replan(d, plan(3, profile="trace-v1", scorer="fixture-exact-v1"))), "unsupported", 6,
              integrity="unsupported")

    # Claim row.
    yield case("claim-mismatch", changed(fn=lambda d: d.update(claim=d["claim"].replace("0.742 best", "0.750 best"))),
               claim="mismatch")
    yield case("claim-leading-zero-decimals", changed(fn=lambda d: d.update(
        claim=re.sub(r"[0-9]+\.[0-9]{3}", lambda m: "00" + m.group(0), d["claim"]))), claim="match")
    yield case("claim-mismatch-half-only", changed(fn=lambda d: d.update(claim=re.sub(
        r"± ([0-9]+)\.([0-9]{3})", lambda m: f"± {m.group(1)}.{(int(m.group(2)) + 1) % 1000:03d}", d["claim"]))),
               claim="mismatch")
    yield case("claim-not-a-claim-line", changed(fn=lambda d: d.update(claim="best score ever")), claim="not_a_claim")
    yield case("claim-null", changed(fn=lambda d: d.update(claim=None)), claim="no_claim")
    yield case("claim-plan-count-not-compared", changed(fn=lambda d: d.update(
        claim=d["claim"].replace("(1 of 1 in repo)", "(1 of 7 in repo)"))), claim="match")
    yield case("claim-ledger-prefix-differs", changed(fn=lambda d: d.update(
        claim=d["claim"][:-len("xxxxxxxx; tallylock check")] + "00000000; tallylock check")), claim="mismatch")
    yield case("claim-one-scored-attempt", build.doc([{"score": (2, 3)}, {"exit": 1}]), claim="match")
    yield case("claim-unscored-group-present", build.doc([{"score": (1, 2)}, {}, {"score": (1, 3)}]), claim="match")
    yield case("claim-unscored-group-absent", build.doc([{"score": (1, 2)}, {"score": (1, 3)}]), claim="match")
    yield case("claim-boundary-half-even-down", build.doc([{"score": (1, 2000)}]), claim="match")
    yield case("claim-boundary-mean-half-even", build.doc([{"score": (2, 1000)}, {"score": (3, 1000)}]), claim="match")
    yield case("claim-boundary-best-half-even-up", build.doc([{"score": (5, 2000)}, {"score": (7, 2000)}]), claim="match")
    for df in (30, 31, 39, 40, 120, 500):
        scores = [{"score": ((k * 37) % 101, 100)} for k in range(1, df + 2)]
        yield case(f"claim-df-{df}", build.doc(scores), claim="match")


SAMPLE = HERE.parent/"fixtures"/"receipts"/"de3de50a.tallylock.json"
SAMPLE_REPLIES = HERE.parent/"fixtures"/"headers"/"sample-replies.json"
MAGIC = DetachedTimestampFile.HEADER_MAGIC


def _detached(digest: str, attestations=(), message=None) -> bytes:
    stamp = Timestamp(bytes.fromhex(digest) if message is None else message)
    for item in attestations:
        stamp.attestations.add(item)
    ctx = BytesSerializationContext()
    DetachedTimestampFile(OpSHA256(), stamp).serialize(ctx)
    return ctx.getbytes()


def _varuint(value: int) -> bytes:
    out = bytearray()
    while True:
        byte, value = value & 0x7f, value >> 7
        out.append(byte | (0x80 if value else 0))
        if not value:
            return bytes(out)


_LEAF = b"\x00" + PendingAttestation.TAG + _varuint(2) + _varuint(1) + b"a"


def _tree(digest: str, branches) -> bytes:
    """A detached proof: the root node's entries are the given (op bytes, chain bytes) branches, each ending in a
    pending attestation."""
    entries = [op + chain + _LEAF for op, chain in branches]
    return MAGIC + b"\x01\x08" + bytes.fromhex(digest) + b"".join(b"\xff" + e for e in entries[:-1]) + entries[-1]


def bytes_budget_proof(digest: str, last: int) -> bytes:
    """65 branches: append a distinct 4064-byte argument to the 32-byte digest, then reverse the 4096-byte message
    254 times (63 or 64 on the last branch). Every op reads 4096 bytes; 16384 ops read exactly 64 MiB."""
    rounds = [254] * 64 + [last]
    return _tree(digest, [(b"\xf0" + _varuint(4064) + bytes([i]) * 4064, b"\xf2" * r) for i, r in enumerate(rounds)])


def ops_budget_proof(digest: str, ops: int, op: bytes = b"\x08") -> bytes:
    """Branches of one 2-byte append and up to 254 SHA-256 ops (or op), ops op entries in all."""
    branches, left = [], ops
    while left:
        size = min(255, left)
        branches.append((b"\xf0\x02" + len(branches).to_bytes(2, "big"), op * (size - 1)))
        left -= size
    return _tree(digest, branches)


def budget_tokens(build, label: str, digests: list[str], count: int) -> list[list[str]]:
    """count tokens over the heads, 8 per head: each signed by a fresh signer whose pool also holds 31 CA
    certificates named as its issuer, none of which signed it. Each token costs 32 counted checks."""
    rfc = test_rfc3161
    issuer = rfc.name(f"{label} Budget Issuer")
    signer_issuer_key = _key(f"{label} issuer")
    cas = [rfc.certificate(100 + j, issuer, issuer, ("210101000000Z", "391231235959Z"),
                           _key(f"{label} ca {j}").public_key(), _key(f"{label} ca {j}"), [rfc.CA]) for j in range(31)]
    heads = [[] for _ in digests]
    for number in range(count):
        key = _key(f"{label} signer {number}")
        tsa = rfc.Forge.__new__(rfc.Forge)
        tsa.signer_key, tsa.issuer_name, tsa.ski, tsa.serial, tsa.intermediates = key, issuer, None, 100, []
        tsa.root = b""
        tsa.signer = rfc.certificate(2, issuer, rfc.name(f"{label} TSA {number}"), ("210101000000Z", "391231235959Z"),
                                     key.public_key(), signer_issuer_key,
                                     [rfc.extension("2.5.29.19", rfc.seq()), rfc.STAMPING])
        index = number // 8
        heads[index].append(b64(tsa.reply(bytes.fromhex(digests[index]), certs=(tsa.signer, *cas))))
    return heads


def _walk_cases(case, now, sample):
    """0.3.2: more blocks than one online check can ask for. These are the heads of the real sample with made-up blocks beside
    the real ones. Every real proof names 975020, 975023 and 975026, and the first of them decides its head. The made-up blocks
    are above the recorded tip, so they count and nothing asks for them."""
    import make_header_vectors
    base = json.loads(SAMPLE.read_bytes())
    replies = make_header_vectors.script(sample["providers"], sample["heights"], 100)
    far, farther = 1_000_000, 2_000_000

    def proof(head, blocks, real=True):
        file = DetachedTimestampFile.deserialize(BytesDeserializationContext(base64.b64decode(head["ots"])))
        stamp = file.timestamp if real else Timestamp(file.timestamp.msg)
        stamp.attestations.update(BitcoinBlockHeaderAttestation(height) for height in blocks)
        ctx = BytesSerializationContext()
        DetachedTimestampFile(OpSHA256(), stamp).serialize(ctx)
        return b64(ctx.getbytes())

    def walk(name, blocks, wanted, heads=(), change=None):
        """blocks: the made-up blocks of head 5, 4 and so on. heads: the states of head 1 to 5; without them nothing may be sent."""
        doc = copy.deepcopy(base)
        for head, more in zip(reversed(doc["heads"]), [*blocks, *[()] * 5]):
            head.update(tsr=[], ots=proof(head, more))
        if change is not None:
            change({head["seq"]: head for head in doc["heads"]})
        wanted = {**wanted, **{f"bitcoin.heads.{index}.state": state for index, state in enumerate(heads)}}
        return case(f"proofs-ots-walk-{name}", doc, {"online": {"now": now, "replies": replies if heads else {}}},
                    proofs_online=wanted)

    def some(first, count):
        return range(first, first + count)

    def newest_pending(heads):
        digest = sha(base["ledger"][4].encode())
        heads[5].update(ots=b64(_detached(digest, [PendingAttestation("https://calendar.example")])))

    good, held = {"bitcoin.state": "anchored", "bitcoin.seq": 5, "code": 0}, "anchored"
    # 6, 10 and 16 blocks. The next head brings the 17th, and the last one names only blocks that are asked for already.
    yield walk("17-blocks", [some(far, 3), some(far + 3, 4), some(far + 7, 6), [far + 13]], good,
               [held, "skipped", held, held, held])
    # The real blocks need 107 headers, so this is 208, then 304, which is one too many, then 303. The last two heads name a
    # block far from all others. Head 1 has no real proof: next to the header of 975020 it would be a mismatch.
    yield walk("304-headers", [[far], [far + 96], [far + 95], [farther]], good, ["skipped", "skipped", held, "skipped", held],
               lambda heads: heads[1].update(ots=proof(heads[1], [975020, farther], real=False)))
    yield walk("newest-pending", [[], some(far, 13), [far + 13]], {"bitcoin.state": "older_head", "bitcoin.seq": 4, "code": 3},
               [held, held, "skipped", held, "pending"], newest_pending)
    # The newest head that names a block has too many of its own, or too far apart.
    failed = {"bitcoin.state": "failed", "code": 3}
    yield walk("newest-alone-17-blocks", [some(far, 14)], failed)
    yield walk("newest-alone-309-headers", [[far, farther]], failed)
    yield walk("newest-pending-next-alone-17-blocks", [[], some(far, 14)], failed, change=newest_pending)
    # Every proof is read before the walk.
    yield walk("damaged-proof-in-a-skipped-head", [some(far, 13)],
               {"proof_mismatch_kind": "ots_digest", "proof_mismatch_seq": 2, "code": 2},
               change=lambda heads: heads[2].update(ots=proof(heads[1], [far + 13])))


def cases_1b(build: Builder):
    """Yield (name, data, intent, extras) for the 1B receipt-file additions (spec 8.5)."""
    forge = build.forge
    three = [{"score": (371, 500)}, {"exit": 1}, {"score": (74, 100)}]
    base = build.doc(three, heads=(3,))
    digests = [sha(line.encode()) for line in base["ledger"]]
    roots = {"roots": [forge.root]}

    def case(name, value, extras=None, **expect):
        data = value if isinstance(value, bytes) else encode(value)
        intent = {"integrity": "intact", "reason": None, "stage": None, "claim": "match"}
        for key, paths in expect.items():
            intent[key] = paths
        return name, data, intent, extras

    def changed(doc, fn):
        clone = copy.deepcopy(doc)
        fn(clone)
        return clone

    sample = json.loads(SAMPLE_REPLIES.read_text())
    from datetime import datetime, timezone
    import make_header_vectors
    now = int(datetime.strptime(sample["recorded_at"], "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=timezone.utc).timestamp())
    sample_online = {"now": now, "replies": make_header_vectors.script(sample["providers"], sample["heights"], 100)}
    yield case("proofs-sample-real", SAMPLE.read_bytes(), {"online": sample_online},
               proofs={"time.state": "checked", "time.seq": 5, "bitcoin.state": "insufficient_chain", "code": 0},
               proofs_online={"bitcoin.state": "anchored", "bitcoin.seq": 5, "code": 0})

    # Time row with the test TSA's own root.
    yield case("proofs-time-checked-head-m", base, roots, proofs={"time.state": "checked", "time.seq": 3})
    yield case("proofs-time-older-head-only", build.doc(three, heads=(1,)), roots,
               proofs={"time.state": "older_head", "time.seq": 1, "code": 0})
    broken = b64(forge.reply(bytes.fromhex(digests[2]), break_signature=True))
    yield case("proofs-time-verified-and-rejected-on-head-m", changed(base, lambda d: d["heads"][0]["tsr"].append(broken)),
               roots, proofs={"time.state": "checked", "time.tokens.1.reason": "signature", "code": 3})
    other = b64(forge.reply(bytes.fromhex(digests[1])))
    yield case("proofs-time-token-for-another-head", changed(base, lambda d: d["heads"][0].update(tsr=[other])), roots,
               proofs={"time.state": "mismatch", "proof_mismatch_kind": "tsr_imprint", "proof_mismatch_seq": 3, "code": 2})
    yield case("proofs-time-broken-signature-only", changed(base, lambda d: d["heads"][0].update(tsr=[broken])), roots,
               proofs={"time.state": "not_verified", "bitcoin.state": "pending", "code": 3})

    # Bitcoin row.
    yield case("proofs-ots-pending-on-head-m", base, proofs={"bitcoin.state": "pending", "time.state": "not_verified"})
    yield case("proofs-ots-pending-on-older-head-only", build.doc(three, heads=(1,)),
               proofs={"bitcoin.state": "not_anchored", "code": 0})
    moved = changed(base, lambda d: d["heads"][0].update(seq=2, tsr=[]))
    yield case("proofs-ots-moved-to-another-head", moved,
               proofs={"proof_mismatch_kind": "ots_digest", "proof_mismatch_seq": 2, "code": 2})
    yield case("proofs-ots-unreadable", changed(base, lambda d: d["heads"][0].update(ots=b64(b"not a proof"))),
               proofs={"proof_mismatch_kind": "ots_unreadable", "proof_mismatch_seq": 3, "code": 2})
    unknown = _detached(digests[2], [UnknownAttestation(b"unknown!", b"x")])
    yield case("proofs-ots-unsupported-attestations-only", changed(base, lambda d: d["heads"][0].update(ots=b64(unknown))),
               proofs={"proof_mismatch_kind": "ots_unreadable", "code": 2})
    wrong = _detached(digests[2], [BitcoinBlockHeaderAttestation(975020), BitcoinBlockHeaderAttestation(975026)])
    yield case("proofs-ots-wrong-recorded-header-online", changed(base, lambda d: d["heads"][0].update(ots=b64(wrong))),
               {"online": {"now": now, "replies": make_header_vectors.script(sample["providers"], [975020, 975026], 100)}},
               proofs={"bitcoin.state": "insufficient_chain"},
               proofs_online={"proof_mismatch_kind": "ots_unreadable", "proof_mismatch_seq": 3, "code": 2})

    yield from _walk_cases(case, now, sample)

    # Outputs (Part 5).
    every = build.doc(three, outputs=(1, 2, 3))
    artifacts_checked = {"artifacts.other": "checked"}
    yield case("outputs-valid-every-attempt", every, proofs=artifacts_checked)
    extra = [{"score": (1, 2), "extra_files": {"out/answers.jsonl": b'{"a":1}\n', "z\u00e9.bin": b"\x00\xff"}},
             {"exit": 1}, {"score": (3, 4)}]
    yield case("outputs-valid-nested-and-non-ascii-paths", build.doc(extra, outputs=(1, 2, 3)), proofs=artifacts_checked)
    bare = [{"score": (1, 2), "no_logs": True}, {"exit": 1}, {"score": (3, 4)}]
    yield case("outputs-empty-object-for-attempt-without-output-files", build.doc(bare, outputs=(1, 2, 3)),
               proofs=artifacts_checked)
    yield case("outputs-some-attempts-only", build.doc(three, outputs=(1, 3)),
               proofs={"artifacts.other": "4 of 6 checked; the rest committed, bytes not included"})

    def broken(name, fn, stage=18, reason="artifact_mismatch"):
        intent = {"integrity": "broken", "reason": reason, "stage": stage, "claim": None}
        return name, encode(changed(every, fn)), intent, None
    first = lambda d: d["attempts"][0]["outputs"]
    yield broken("outputs-missing-key", lambda d: first(d).pop("stdout.log"))
    yield broken("outputs-extra-key", lambda d: first(d).update({"extra.log": b64(b"")}))
    yield broken("outputs-score-path-as-key", lambda d: first(d).update({"score.json": d["attempts"][0]["score_artifact"]}))
    yield broken("outputs-empty-object", lambda d: d["attempts"][0].update(outputs={}))
    yield broken("outputs-non-canonical-base64", lambda d: first(d).update({"stdout.log": first(d)["stdout.log"].rstrip("=")
                                                                           + "A="}))
    yield broken("outputs-wrong-length", lambda d: first(d).update({"stdout.log": b64(b"attempt 1\n")}))
    yield broken("outputs-wrong-digest", lambda d: first(d).update(
        {"stdout.log": b64(base64.b64decode(first(d)["stdout.log"])[:-1] + b"?")}))
    for label, value in (("number", 1), ("null", None), ("object", {})):
        yield broken(f"outputs-value-{label}", lambda d, v=value: first(d).update({"stdout.log": v}))

    def two_stages(d):
        first(d).update({"stdout.log": b64(b"wrong")})
        d["attempts"][2]["score_artifact"] = b64(b"not the score")
    yield broken("outputs-stage-17-before-stage-18", two_stages, stage=17)

    # Signature budget (2.8a).
    def time_budget(n_heads, count, label):
        doc = build.doc([{"score": (k, 20)} for k in range(1, n_heads + 1)], heads=())
        lines = [sha(line.encode()) for line in doc["ledger"]]
        tokens = budget_tokens(build, label, lines, count)
        doc["heads"] = [{"seq": seq, "ots": None, "tsr": tokens[seq - 1]} for seq in range(1, n_heads + 1)]
        return doc, lines
    exceeded, lines = time_budget(17, 130, "exceeded")
    yield case("budget-time-signature-exceeded", exceeded,
               proofs={"time.state": "unsupported", "code": 4, "bitcoin.state": "no_proof"})
    at_limit, _ = time_budget(16, 125, "at-limit")
    yield case("budget-time-signature-at-limit", at_limit, proofs={"time.state": "not_verified", "code": 0})
    wrong_ots = b64(_detached(lines[15], [PendingAttestation("https://a.example")]))
    yield case("budget-time-stop-then-ots-mismatch", changed(exceeded, lambda d: d["heads"][16].update(ots=wrong_ots)),
               proofs={"time.state": "mismatch", "proof_mismatch_kind": "ots_digest", "proof_mismatch_seq": 17,
                       "code": 2})
    good_ots = b64(_detached(lines[16], [PendingAttestation("https://a.example")]))
    yield case("budget-time-stop-with-bitcoin-row", changed(exceeded, lambda d: d["heads"][16].update(ots=good_ots)),
               proofs={"time.state": "unsupported", "bitcoin.state": "pending", "code": 4})

    # OpenTimestamps evaluation budget (3.3a).
    def ots_budget(n_heads, make):
        doc = build.doc([{"score": (k, 20)} for k in range(1, n_heads + 1)], heads=())
        lines = [sha(line.encode()) for line in doc["ledger"]]
        doc["heads"] = [{"seq": seq, "ots": b64(make(seq, lines[seq - 1])), "tsr": []} for seq in range(1, n_heads + 1)]
        return doc
    yield case("budget-ots-bytes-exceeded", ots_budget(1, lambda seq, d: bytes_budget_proof(d, 64)),
               proofs={"bitcoin.state": "unsupported", "code": 4})
    yield case("budget-ots-bytes-at-limit", ots_budget(1, lambda seq, d: bytes_budget_proof(d, 63)),
               proofs={"bitcoin.state": "pending", "code": 0})
    no_requests = {"online": {"now": now, "replies": {}}}
    yield case("budget-ots-ops-exceeded", ots_budget(11, lambda seq, d: ops_budget_proof(d, 91000)), no_requests,
               proofs={"bitcoin.state": "unsupported", "code": 4},
               proofs_online={"bitcoin.state": "unsupported", "code": 4})
    yield case("budget-ots-ops-at-limit", ots_budget(11, lambda seq, d: ops_budget_proof(d, 91000 if seq < 11 else 90000)),
               proofs={"bitcoin.state": "pending", "code": 0})
    # 2 x (357 appends + 90643 Keccak-256 ops): 182000 entries, but 1088430 counted ops at weight 6.
    yield case("budget-ots-keccak-weight-exceeded", ots_budget(2, lambda seq, d: ops_budget_proof(d, 91000, b"\x67")),
               no_requests, proofs={"bitcoin.state": "unsupported", "code": 4},
               proofs_online={"bitcoin.state": "unsupported", "code": 4})

    # A damaged or forged token fails the check, also beside a good one (0.3). Last, so older cases keep their bytes.
    def beside(token, claim=None):
        def add(doc):
            doc["heads"][0]["tsr"].append(b64(token))
            doc["claim"] = claim or doc["claim"]
        return changed(base, add)

    head = bytes.fromhex(digests[2])
    yield case("proofs-time-malformed-beside-a-good-token", beside(forge.failing("malformed", head)), roots,
               proofs={"time.state": "checked", "time.tokens.1.reason": "malformed", "code": 3})
    yield case("proofs-time-digest-beside-a-good-token", beside(forge.failing("digest", head)), roots,
               proofs={"time.state": "checked", "time.tokens.1.reason": "digest", "code": 3})
    unknown_service = test_rfc3161.Forge(label="Unknown", root_key=_key("unknown root"), signer_key=_key("unknown signer"))
    yield case("proofs-time-untrusted-beside-a-good-token", beside(unknown_service.reply(head)), roots,
               proofs={"time.state": "checked", "time.tokens.1.reason": "untrusted", "code": 0})
    yield case("proofs-time-damaged-token-and-changed-claim",
               beside(forge.failing("signature", head), base["claim"].replace("0.742 best", "0.743 best")), roots,
               claim="mismatch", proofs={"time.state": "checked", "time.tokens.1.reason": "signature", "code": 3})


def _write_case(directory: Path, data, extras: dict | None = None) -> None:
    directory.mkdir(parents=True)
    if isinstance(data, dict):
        (directory/"recipe.json").write_text(json.dumps(data["recipe"], indent=2) + "\n")
    else:
        (directory/FILE).write_bytes(data)
    extras = extras or {}
    if extras.get("roots") is not None:
        (directory/"roots").mkdir()
        (directory/"roots"/"ROOTS").write_text(f"{len(extras['roots'])}\n")
        for number, root in enumerate(extras["roots"], 1):
            (directory/"roots"/f"{number}.der").write_bytes(root)
    if extras.get("online") is not None:
        (directory/"request.json").write_text(json.dumps({"now": extras["online"]["now"]}, indent=1) + "\n")
        (directory/"replies.json").write_text(json.dumps(extras["online"]["replies"], indent=1, sort_keys=True) + "\n")


def proofs(report: dict) -> dict:
    """The proof rows another verifier must reproduce: states and fields, never texts (spec 1B, 8.1)."""
    time, bitcoin = report["time"], report["bitcoin"]
    return {"code": report["code"],
            "time": {"state": time["state"], "seq": time.get("seq"),
                     "tokens": [{key: item[key] for key in ("seq", "state", "time", "signer", "root_sha256", "reason")}
                                for item in time.get("tokens", [])]},
            "bitcoin": {"state": bitcoin["state"], "seq": bitcoin.get("seq"),
                        "checked_against": bitcoin.get("checked_against"),
                        "heads": [{key: item[key] for key in ("seq", "state", "height", "confirmations", "time")}
                                  for item in bitcoin.get("heads", [])],
                        "providers": bitcoin.get("providers")},
            "proof_mismatch_kind": report.get("proof_mismatch_kind"),
            "proof_mismatch_seq": report.get("proof_mismatch_seq"), "artifacts": report["artifacts"]}


def expected(report: dict) -> dict:
    """The integrity and claim rows another verifier must reproduce exactly, from the Python reference report."""
    claim = report["claim"]
    return {"integrity": report["integrity"], "reason": report["reason"], "stage": report["stage"],
            "exit_code": report["code"], "claim": None if claim is None else claim["state"],
            "claim_fields": [] if claim is None else [item["field"] for item in claim["reasons"]],
            "completeness": report["completeness"], "attempts_in_file": report["attempts_in_file"],
            "max_attempts": report["max_attempts"], "recovered": report["recovered"]}


def materialize(case_dir: Path) -> bytes:
    """The bytes a case stands for: its receipt file, or its recipe applied to another case."""
    if (case_dir/"recipe.json").exists():
        recipe = json.loads((case_dir/"recipe.json").read_text())
        data = (case_dir.parent/recipe["base"]/FILE).read_bytes()
        return data + b" " * (recipe["pad_spaces_to"] - len(data))
    return (case_dir/FILE).read_bytes()


def roots_of(case_dir: Path):
    if not (case_dir/"roots").is_dir():
        return None
    count = int((case_dir/"roots"/"ROOTS").read_text())
    return [(case_dir/"roots"/f"{number}.der").read_bytes() for number in range(1, count + 1)]


def verdict(case_dir: Path) -> dict:
    """Every expected.json field for one case, from the Python reference."""
    data = materialize(case_dir)
    result = expected(receipt.verify_bytes(data))
    roots = roots_of(case_dir)
    result["proofs"] = proofs(receipt.verify_data(data, check_proofs=True, roots=roots))
    if (case_dir/"replies.json").exists():
        result["proofs_online"] = proofs(receipt.verify_data(data, check_proofs=True, online=True, roots=roots,
                                                             observe_options=recorded(case_dir)))
    return result


def recorded(case_dir: Path) -> dict:
    """What an online check of this case sees in place of the two providers and the clock."""
    import make_header_vectors
    replay = make_header_vectors.Replay(json.loads((case_dir/"replies.json").read_text()))
    now = json.loads((case_dir/"request.json").read_text())["now"]
    return {"fetch": replay.fetch, "sleep": replay.sleep, "clock": replay.clock, "now": lambda: now}


def generate(out: Path = OUT) -> list[str]:
    """Write every case under out, replacing old cases; each verdict is checked against the intended result first."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    with fixed_forge() as forge:
        build = Builder(forge)
        for name, data, intent, *rest in (*cases(build), *cases_1b(build)):
            extras = rest[0] if rest else None
            assert name not in names, name
            names.append(name)
            _write_case(out/name, data, extras)
            result = verdict(out/name)
            got = {"integrity": result["integrity"], "reason": result["reason"], "stage": result["stage"],
                   "claim": result["claim"]}
            want = {key: intent[key] for key in got}
            if got != want:
                raise SystemExit(f"{name}: expected {want}, got {got}")
            for key in ("proofs", "proofs_online"):
                for path, value in (intent.get(key) or {}).items():
                    found = result[key]
                    for part in path.split("."):
                        found = found[int(part)] if isinstance(found, list) else found[part]
                    if found != value:
                        raise SystemExit(f"{name}: expected {key}.{path} = {value!r}, got {found!r}")
            (out/name/"expected.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n")
    return names


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} receipt-file cases to {OUT}")
