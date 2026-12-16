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
for _path in (HERE.parent.parent/"src", HERE.parent):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from Cryptodome.Hash import SHA256  # noqa: E402
from Cryptodome.PublicKey import ECC  # noqa: E402
from Cryptodome.Signature import DSS  # noqa: E402
import rfc8785  # noqa: E402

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
            "streams": {name: {"bytes": len(files[f"{name}.log"]), "captured": len(files[f"{name}.log"]),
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
    return {"result": canonical.dumps(result), "records": built.data, "score": files.get("score.json")}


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
            overrides=None, lines_changes=None):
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
            attempts.append({"attempt_id": f"run-{seq}", "result": built["result"].decode(),
                             "records": built["records"].decode(),
                             "score_artifact": None if built["score"] is None else b64(built["score"]),
                             "outputs": None})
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
    yield bad("invalid-outputs-not-null", changed(fn=lambda d: d["attempts"][0].update(outputs={})), "unsupported", 18,
              integrity="unsupported")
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


def _write_case(directory: Path, data, verdict: dict) -> None:
    directory.mkdir(parents=True)
    if isinstance(data, dict):
        (directory/"recipe.json").write_text(json.dumps(data["recipe"], indent=2) + "\n")
    else:
        (directory/FILE).write_bytes(data)
    (directory/"expected.json").write_text(json.dumps(verdict, indent=2, ensure_ascii=False) + "\n")


def expected(report: dict) -> dict:
    """The rows another verifier must reproduce exactly, from the Python reference report."""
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


def generate(out: Path = OUT) -> list[str]:
    """Write every case under out, replacing old cases; each verdict is checked against the intended result first."""
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    with fixed_forge() as forge:
        for name, data, intent in cases(Builder(forge)):
            assert name not in names, name
            names.append(name)
            if isinstance(data, dict) and "recipe" in data:
                _write_case(out/name, data, {})
                report = receipt.verify_bytes(materialize(out/name))
            else:
                report = receipt.verify_bytes(data)
            got = {"integrity": report["integrity"], "reason": report["reason"], "stage": report["stage"],
                   "claim": None if report["claim"] is None else report["claim"]["state"]}
            if got != intent:
                raise SystemExit(f"{name}: expected {intent}, got {got}: {report['message']}")
            if isinstance(data, dict):
                (out/name/"expected.json").write_text(json.dumps(expected(report), indent=2, ensure_ascii=False) + "\n")
            else:
                _write_case(out/name, data, expected(report))
    return names


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} receipt-file cases to {OUT}")
