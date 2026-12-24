"""Write the claim and import-row conformance vectors of 0.2 step 2 (spec 7.2): receipt files of import plans.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_claim_vectors.py
Each case gets receipt.tallylock.json and expected.json; see tests/vectors/claims/README.md.
"""
from __future__ import annotations

import base64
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

import make_receipt_vectors as base  # noqa: E402
from tallylock import canonical, claims, ledger, receipt, records, started  # noqa: E402
from tallylock.imports import lock as locks, run as run_import  # noqa: E402


OUT = HERE/"claims"
FILE = base.FILE
CASES = ["c1", "c2", "c3"]
IMPORT_ARGV = ["tallylock", "import", "deepeval-test-run-v1"]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def make_lock(profile="deepeval-test-run-v1", case_ids=CASES, *, cost="lock_declared", scope="task",
              interventions=True, tolerance=None):
    options = {"case_id_attribute": "tl.case_id", "cost_attribute": "tl.cost"} if profile == "otlp-json-v1" else None
    return locks.build(profile, list(case_ids), "golden set",
                       {"conditions": [{"name": "acc", "source": "any", "test": ">=", "value": "1"}]},
                       cost=None if cost is None else {"currency": "USD", "basis": cost, "scope": scope},
                       interventions={"matchers": [{"field": "tag", "equals": "human"}]} if interventions else None,
                       options=options, tolerance=tolerance)


def plan(lock, n, *, argv=IMPORT_ARGV, raw_lock=None):
    """An import plan manifest as ledger.start_plan writes it: the lock in the identity and the plan metadata."""
    manifest = base.plan(n)
    identity = {"format": ledger.KEY_FORMAT, "head": base.GIT_HEAD, "diff_sha256": sha(b""), "argv": argv,
                "configs": {}, "max_attempts": n, "lock": raw_lock if raw_lock is not None else lock}
    identity["key"] = canonical.digest(identity)
    manifest["metadata"]["tallylock_plan"] = {"format": ledger.PLAN_FORMAT, "plan_number": 1,
                                              **{k: v for k, v in identity.items() if k != "format"}}
    return manifest


def results(lock, verdict, *, cost=None, interventions=None, exports=(b"{}",), run_ref=None, errors=None,
            human=None, aggregate=None, extra=0, disagreements=0):
    """A case-results object consistent with its lock and the export bytes it names."""
    k = lock["set"]["case_count"]
    assert len(verdict) == k
    if cost is None and lock["cost"] is not None:
        cost = ["0.001" if v != "missing" else None for v in verdict]
    if interventions is None and lock["interventions"] is not None:
        interventions = [None if v == "missing" else 0 for v in verdict]
    return {"format": "tallylock.case-results.v1", "lock_sha256": locks.digest(lock), "profile": lock["profile"],
            "importer": "0.2.0b1",
            "source": {"files": [{"path": path, "sha256": sha(data), "bytes": len(data)} for path, data in
                                 zip(["import/1-export.json", locks.PROFILES[lock["profile"]]["second"]], exports)],
                       "declared": {"tool_version": None, "run_ref": run_ref, "dataset_ref": None},
                       "ignored_keys": []},
            "verdict": list(verdict),
            "error": errors or [("score_missing" if v == "error" else None) for v in verdict],
            "human": human or [False] * k, "cost": None if lock["cost"] is None else cost,
            "interventions": None if lock["interventions"] is None else interventions,
            "extra_rows": extra, "tool_disagreements": disagreements,
            "aggregate": aggregate or {"numerator": list(verdict).count("pass"), "denominator": k}}


def attempt(manifest, seq, spec):
    """One sealed import attempt: export files as import-source, case results as the score artifact."""
    if spec.get("unrecorded"):
        return unrecorded(manifest, seq)
    lock = manifest["metadata"]["tallylock_plan"]["lock"]
    exports = spec.get("exports", [f'{{"attempt": {seq}}}'.encode()])
    failed = spec.get("failed")
    files, roles, media = {}, {}, {}
    for path, data in zip(["import/1-export.json", locks.PROFILES[lock["profile"]]["second"]], exports):
        files[path], roles[path], media[path] = data, "import-source", "application/json"
    value = spec.get("results")
    if value is None and failed is None and not spec.get("no_results"):
        value = results(lock, spec["verdict"], cost=spec.get("cost"), interventions=spec.get("interventions"),
                        exports=exports, run_ref=spec.get("run_ref"))
    if callable(spec.get("edit")):
        value = copy.deepcopy(value)
        spec["edit"](value)
    raw = spec.get("raw") or (None if value is None else canonical.dumps(value))
    if raw is not None:
        files["case-results.json"], roles["case-results.json"], media["case-results.json"] = raw, "score", "application/json"
    score = spec.get("score", None if value is None else dict(value["aggregate"]))
    outcome = "completed" if failed is None else "failed"
    reason = None if failed is None else f"import {failed}"
    inventory = {path: {"sha256": sha(data), "bytes": len(data), "role": roles[path], "media_type": media[path]}
                 for path, data in files.items()}
    built = records.build(manifest, f"run-{seq}", inventory, outcome, reason)
    argv = manifest["metadata"]["tallylock_plan"]["argv"]
    info = {"format": ledger.ATTEMPT_FORMAT, "argv": argv, "executed_argv": argv, "seed": seq, "exit_code": spec.get("exit", 0),
            "duration_ms": 10 + seq, "score": score,
            "score_source": None if score is None else f"import:{lock['profile']}", "streams": None,
            "outputs": None, "mode": "file", "import_names": spec.get("names", ["export.json"])}
    score_entry = None if raw is None else {"path": "case-results.json", "sha256": sha(raw), "bytes": len(raw),
                                            "profile": "recorded-only-v1", "aggregate": score}
    result = {"format": "prove.result.v1", "registration_id": canonical.digest(manifest), "attempt_id": f"run-{seq}",
              "profile": "artifacts-v1", "outcome": outcome, "reason": reason, "inventory": inventory,
              "records": built.metadata, "resources": built.resources, "score": score_entry,
              "metadata": {"tallylock_attempt": info}}
    return {"result": canonical.dumps(result), "records": built.data, "score": raw, "files": files,
            "outcome": outcome, "value": value, "score_value": score, "entry": {"exit_code": spec.get("exit", 0)}}


def unrecorded(manifest, seq):
    """0.3: a run that TallyLock could not record, because it was killed. The next run seals it, with no file at all."""
    built = records.build(manifest, f"run-{seq}", {}, "aborted", started.REASON)
    info = ledger.unrecorded(manifest["metadata"]["tallylock_plan"]["argv"], seq)
    result = {"format": "prove.result.v1", "registration_id": canonical.digest(manifest), "attempt_id": f"run-{seq}",
              "profile": "artifacts-v1", "outcome": "aborted", "reason": started.REASON, "inventory": {},
              "records": built.metadata, "resources": built.resources, "score": None,
              "metadata": {"tallylock_attempt": info}}
    return {"result": canonical.dumps(result), "records": built.data, "score": None, "files": {}, "outcome": "aborted",
            "value": None, "score_value": None,
            "entry": {"format": ledger.RECOVERED_FORMAT, "exit_code": started.EXIT_CODE, "duration_ms": 0}}


def doc(lock, specs, *, n=None, claim=base.AUTO, manifest=None, outputs=False, plans=1):
    """A receipt file of an import plan; the claim is the set export writes unless given."""
    n = n or max(len(specs), 1)
    manifest = manifest or plan(lock, n)
    plan_bytes = canonical.dumps(manifest)
    plan_id = sha(plan_bytes)
    attempts, lines, previous, found = [], [], None, {}
    for seq, spec in enumerate(specs, 1):
        built = attempt(manifest, seq, spec)
        entry = {"format": ledger.LEDGER_FORMAT, "plan_id": plan_id, "seq": seq, "attempt_id": f"run-{seq}",
                 "receipt_id": sha(built["result"]), "outcome": built["outcome"], "exit_code": 0,
                 "duration_ms": 10 + seq, "score": built["score_value"], "argv": manifest["metadata"]["tallylock_plan"]["argv"],
                 "prev_sha256": previous, **built.get("entry", {})}
        data = canonical.dumps(entry)
        previous = sha(data)
        lines.append(data)
        if built["outcome"] == "completed" and built["value"] is not None:
            found[seq] = built["value"]
        paths = receipt.output_paths(canonical.loads(built["result"])) if outputs else None
        attempts.append({"attempt_id": f"run-{seq}", "result": built["result"].decode(),
                         "records": built["records"].decode(),
                         "score_artifact": None if built["score"] is None else base.b64(built["score"]),
                         "outputs": None if paths is None else {p: base.b64(built["files"][p]) for p in paths}})
    if claim is base.AUTO:
        entries = [canonical.loads(item) for item in lines]
        data = claims.Attempts(lock, entries, found)
        claim = claims.claim_set(data, data.tail(plan_id, 1, plans, sha(lines[-1])))
    return {"format": receipt.FORMAT, "plan_id": plan_id, "plan": plan_bytes.decode(),
            "ledger": [item.decode() for item in lines], "attempts": attempts, "heads": [], "claim": claim,
            "label": {"title": "Import receipt", "submitted_by": "TallyLock vectors", "links": []}}


def classic_claim(value) -> str:
    entries = [canonical.loads(line.encode()) for line in value["ledger"]]
    return base.tally.format_claim(base.tally._summary(value["plan_id"], 1, entries), {"count": 1})


def encode(value) -> bytes:
    return base.encode(value)


def ok(n=1, *, verdict=("pass", "fail", "pass"), **extra):
    return [{"verdict": list(verdict), "exports": [f'{{"run": {seq}}}'.encode()], **extra} for seq in range(1, n + 1)]


def segment(text: str, kind: str) -> str:
    return next(part for part in text.split(" | ") if claims.GRAMMARS[kind].fullmatch(part))


def mutate(line: str, kind: str, group: str) -> str:
    """Change one group of a claim line so the line still fits its grammar."""
    match = claims.GRAMMARS[kind].fullmatch(line)
    value = match.group(group)
    if value is None:
        if group in ("pbound", "wbound", "tbound"):
            target = {"pbound": "per", "wbound": "worst", "tbound": "total"}[group]
            start = match.start(target)
            return line[:start] + "at least " + line[start:]
        if group == "half":
            return line.replace("(no interval)", "± 0.001 (95% CI)")
        if group == "pernone":
            start, end = match.span("per")
            begin = match.start("pbound") if match.group("pbound") else start
            return line[:begin] + "none" + line[end:]
        if group == "wnone":
            start, end = match.span("worst")
            begin = match.start("wbound") if match.group("wbound") else start
            return line[:begin] + "unbounded" + line[end:]
        if group in ("per", "worst"):
            other = {"per": "pernone", "worst": "wnone"}[group]
            start, end = match.span(other)
            return line[:start] + "0.000001" + line[end:]
        raise ValueError(group)
    start, end = match.span(group)
    if group in ("pbound", "wbound", "tbound"):
        return line[:start] + line[end:]
    if group == "profile":
        new = "phoenix-experiment-v1" if value != "phoenix-experiment-v1" else "otlp-json-v1"
    elif group in ("currency", "currency2", "currency3"):
        new = "USD" if value == "USD as declared" else "USD as declared"
    elif group == "scope":
        new = "task and eval" if value == "task" else "task"
    elif group == "wnone":
        new = "unbounded" if value == "none" else "none"
    elif group == "pernone":
        new = "0.000001"
    elif re.fullmatch(r"[0-9a-f]{8}", value) and group in ("lock", "plan", "ledger", "rule"):
        new = ("1" if value[0] != "1" else "2") + value[1:]
    elif value == "none":
        new = "0.000"
    elif "." in value:
        new = value[:-1] + str((int(value[-1]) + 1) % 10)
    else:
        new = str(int(value) + 1)
    return line[:start] + new + line[end:]


def cases():
    lock = make_lock()
    yield "valid-one-attempt", doc(lock, ok(1)), {}
    twenty = [{"verdict": ["pass", "pass" if seq % 3 else "fail", "error" if seq % 7 == 0 else "pass"],
               "exports": [f'{{"run": {seq}}}'.encode()],
               "cost": [f"0.00{seq % 9 + 1}", "0.002", None if seq % 5 == 0 else "0.0004"],
               "interventions": [seq % 2, 0, 3 if seq % 4 == 0 else 0]} for seq in range(1, 21)]
    yield "valid-twenty-attempts", doc(lock, twenty), {}
    mixed = ok(3)
    mixed[1] = {"failed": "import_malformed_json", "exports": [b"{"]}
    yield "valid-failed-import-among-completed", doc(lock, mixed), {}
    killed = ok(3)
    killed[1] = {"unrecorded": True}
    aborted = doc(lock, killed)
    yield "valid-attempt-never-recorded", aborted, {}
    yield "valid-attempt-never-recorded-classic-claim", dict(aborted, claim=classic_claim(aborted)), {}
    yield "valid-all-attempts-failed", doc(lock, [{"failed": "import_no_rows", "exports": [b"[]"]},
                                                  {"failed": "import_unreadable", "exports": []}]), {}
    unknown = ok(2, cost=["0.00421", None, "0.0012"])
    yield "valid-cost-unknown-at-least", doc(lock, unknown), {}
    zero = [{"verdict": ["fail", "error", "fail"], "exports": [b'{"run": 1}']},
            {"verdict": ["pass", "fail", "fail"], "exports": [b'{"run": 2}']}]
    yield "valid-cost-finished-zero-in-one-attempt", doc(lock, zero), {}
    yield "valid-cost-finished-zero-everywhere", doc(lock, [{"verdict": ["fail", "fail", "error"],
                                                             "exports": [b"{}"]}]), {}
    tool_docs = make_lock("langsmith-runs-v1", cost="tool_docs")
    yield "valid-usd-tool-docs", doc(tool_docs, [{"verdict": ["pass", "pass", "fail"],
                                                  "exports": [b'{"a": 1}', b"[]"]}]), {}
    yield "valid-task-and-eval", doc(make_lock(scope="task_and_eval"), ok(2)), {}
    missing = ok(2, verdict=("pass", "missing", "pass"), interventions=[2, None, 0])
    yield "valid-interventions-with-missing", doc(lock, missing), {}
    full = doc(lock, ok(3))
    parts = full["claim"].split(" | ")
    yield "valid-set-of-one", dict(full, claim=parts[0]), {}
    yield "valid-set-of-two", dict(full, claim=" | ".join(parts[:2])), {}
    yield "valid-set-of-three", dict(full, claim=" | ".join(parts)), {}
    classic = classic_claim(full)
    yield "valid-set-of-four", dict(full, claim=" | ".join([classic, *parts])), {}
    yield "valid-classic-alone-on-import-plan", dict(full, claim=classic), {}
    yield "valid-no-cost-no-interventions", doc(make_lock(cost=None, interventions=False), ok(2)), {}
    # Boundaries: a rate exactly on .0005 rounds half to even; money on .0000005 too, and down when a lower bound.
    k2000 = make_lock(case_ids=[f"k{n:04d}" for n in range(2000)], cost=None, interventions=False)
    for name, passes in (("rate-half-even-down", 1), ("rate-half-even-up", 3)):
        verdict = ["pass"] * passes + ["fail"] * (2000 - passes)
        yield f"valid-boundary-{name}", doc(k2000, [{"verdict": verdict, "exports": [b"{}"]}]), {}
    for name, cost, verdict in (("money-half-even-down", ["0.0000005", "0", "0"], ("pass", "fail", "fail")),
                                ("money-half-even-up", ["0.0000015", "0", "0"], ("pass", "fail", "fail")),
                                ("money-lower-bound-rounds-down", ["0.0000019", "0", None], ("pass", "fail", "fail"))):
        yield f"valid-boundary-{name}", doc(lock, [{"verdict": list(verdict), "exports": [b"{}"], "cost": cost}]), {}
    for count in (2, 31, 32, 41, 121, 501):
        specs = [{"verdict": ["pass", "pass" if seq % 2 else "fail", "pass" if seq % 3 else "error"],
                  "exports": [f'{{"run": {seq}}}'.encode()]} for seq in range(1, count + 1)]
        yield f"valid-t-table-c{count}", doc(make_lock(cost=None, interventions=False), specs), {}
    yield from import_row_cases(lock)
    yield from identical_cases(lock)
    yield from claim_cases(lock)
    yield from alignment_cases(lock)
    yield from profile_cases()


def import_row_cases(lock):
    bad_lock = copy.deepcopy(lock)
    bad_lock["set"]["case_ids"] = ["c2", "c1", "c3"]
    manifest = plan(lock, 1, raw_lock=bad_lock)
    yield "import-i1-lock-invalid", doc(lock, ok(1), manifest=manifest), {}
    unsupported = copy.deepcopy(lock)
    unsupported["cost"]["basis"] = "tool_docs"
    yield "import-i1-lock-outside-supports-line", doc(lock, ok(1), manifest=plan(lock, 1, raw_lock=unsupported)), {}
    yield "import-i2-completed-without-case-results", doc(lock, [ok(1)[0], {"verdict": ["pass"] * 3,
                                                                             "exports": [b'{"run": 2}'],
                                                                             "no_results": True}], claim=None), {}
    yield "import-i3-malformed", doc(lock, [{**ok(1)[0], "edit": lambda v: v["verdict"].pop()}],
                                    claim=None), {}
    yield "import-i3-not-canonical", doc(lock, [{**ok(1)[0], "raw": json.dumps(
        results(lock, ["pass", "fail", "pass"], exports=[b'{"run": 1}']), indent=1).encode()}], claim=None), {}
    yield "import-i3-error-not-where-verdict-error", doc(lock, [{**ok(1)[0], "edit": lambda v: v["error"].__setitem__(
        0, "task_error")}], claim=None), {}
    yield "import-i4-lock-digest", doc(lock, [{**ok(1)[0], "edit": lambda v: v.__setitem__("lock_sha256", "0" * 64)}],
                                       claim=None), {}
    yield "import-i4-profile", doc(lock, [{**ok(1)[0], "edit": lambda v: v.__setitem__("profile", "otlp-json-v1")}],
                                   claim=None), {}
    yield "import-i5-aggregate", doc(lock, [{**ok(1)[0], "edit": lambda v: v.__setitem__(
        "aggregate", {"numerator": 3, "denominator": 3})}], claim=None), {}
    yield "import-i6-cost-not-canonical", doc(lock, [{**ok(1)[0], "cost": ["0.10", "0.1", "0.1"]}], claim=None), {}
    yield "import-i6-cost-too-large", doc(lock, [{**ok(1)[0], "cost": ["1000000000", "0", "0"]}], claim=None), {}
    yield "import-i6-interventions-null-for-present", doc(lock, [{**ok(1)[0], "interventions": [None, 0, 0]}],
                                                          claim=None), {}
    yield "import-i6-interventions-for-missing", doc(lock, [{"verdict": ["pass", "missing", "pass"],
                                                             "exports": [b"{}"], "interventions": [0, 0, 0]}],
                                                     claim=None), {}
    yield "import-i7-failed-with-case-results", doc(lock, [{"failed": "import_no_rows", "exports": [b"{}"],
                                                            "raw": canonical.dumps(results(lock, ["pass"] * 3,
                                                                                           exports=[b"{}"])),
                                                            "score": {"numerator": 3, "denominator": 3}}],
                                                    claim=None), {}
    yield "import-i8-source-differs", doc(lock, [{**ok(1)[0], "edit": lambda v: v["source"]["files"][0].__setitem__(
        "bytes", 99)}], claim=None), {}
    same = [{"verdict": ["pass", "fail", "pass"], "exports": [b'{"same": true}' if seq in (2, 4) else
                                                             f'{{"run": {seq}}}'.encode()]} for seq in range(1, 5)]
    yield "import-i8-same-export-in-attempts-2-and-4", doc(lock, same), {}
    five = [{"verdict": ["pass", "fail", "pass"], "exports": [b'{"replayed": 1}']} for _ in range(5)]
    yield "import-i8-five-attempts-one-export", doc(lock, five), {}
    refs = make_lock("braintrust-events-v1", cost="tool_docs")
    yield "import-i8-same-run-ref", doc(refs, [{"verdict": ["pass", "pass", "fail"], "exports": [b'{"a": 1}'],
                                                "run_ref": "exp-1"},
                                               {"verdict": ["pass", "fail", "fail"], "exports": [b'{"a": 2}'],
                                                "run_ref": "exp-1"}]), {}
    replay_failed = [{"verdict": ["pass", "fail", "pass"], "exports": [b'{"run": 1}']},
                     {"failed": "import_duplicate_export", "exports": [b'{"run": 1}']}]
    yield "import-replay-in-failed-attempt-allowed", doc(lock, replay_failed), {}
    pair = [{**ok(1)[0], "edit": lambda v: (v["verdict"].pop(), v.__setitem__("aggregate", {"numerator": 3,
                                                                                         "denominator": 3}))}]
    yield "import-pair-i3-and-i5-in-one-attempt", doc(lock, pair, claim=None), {}
    pair = [{**ok(1)[0], "edit": lambda v: v.__setitem__("aggregate", {"numerator": 3, "denominator": 3})},
            {"verdict": ["pass", "fail", "pass"], "exports": [b'{"run": 2}'], "edit": lambda v: v["verdict"].pop()}]
    yield "import-pair-i5-then-i3", doc(lock, pair, claim=None), {}


def identical_cases(lock):
    equal = [{"verdict": ["pass", "fail", "pass"], "exports": [f'{{"run": {seq}}}'.encode()]} for seq in (1, 2)]
    yield "identical-two-attempts-equal-columns", doc(lock, equal), {}
    three = [{"verdict": ["pass", "fail", "pass"], "exports": [b'{"run": 1}']},
             {"verdict": ["pass", "pass", "pass"], "exports": [b'{"run": 2}']},
             {"verdict": ["pass", "fail", "pass"], "exports": [b'{"run": 3}']}]
    yield "identical-third-equals-first", doc(lock, three), {}
    costs = [{"verdict": ["pass", "fail", "pass"], "exports": [b'{"run": 1}'], "cost": ["0.001", "0.002", "0.003"]},
             {"verdict": ["pass", "fail", "pass"], "exports": [b'{"run": 2}'], "cost": ["0.001", "0.002", "0.004"]}]
    yield "identical-equal-verdicts-different-costs", doc(lock, costs), {}


def claim_cases(lock):
    full = doc(lock, ok(3, cost=["0.00421", None, "0.0012"], interventions=[1, 0, 2]))
    parts = full["claim"].split(" | ")
    kinds = ["pass_rate", "cost", "intervention"]
    for kind, part in zip(kinds, parts):
        for group in claims.group_order(kind):
            if kind == "cost" and group in ("pernone", "wnone"):
                continue
            changed = [mutate(item, kind, group) if item is part else item for item in parts]
            yield f"claim-{kind.replace('_', '-')}-{group}", dict(full, claim=" | ".join(changed)), {}
    unbounded = doc(lock, [{"verdict": ["fail", "fail", "error"], "exports": [b'{"r": 1}']},
                           {"verdict": ["pass", "fail", "pass"], "exports": [b'{"r": 2}']}])
    cost = segment(unbounded["claim"], "cost")
    yield "claim-cost-worst-unbounded-match", unbounded, {}
    yield "claim-cost-worst-unbounded-claimed-none", dict(unbounded, claim=unbounded["claim"].replace(
        "worst unbounded", "worst none")), {}
    yield "claim-cost-pernone-claimed-number", doc(lock, [{"verdict": ["fail", "fail", "fail"], "exports": [b"{}"]}],
                                                   claim=None), {"claim_from": "cost-none-as-number"}
    yield "claim-cost-at-least-dropped", dict(full, claim=full["claim"].replace("at least ", "", 1)), {}
    yield "claim-segment-out-of-order", dict(full, claim=" | ".join([parts[1], parts[0], parts[2]])), {}
    yield "claim-segment-twice", dict(full, claim=" | ".join([parts[0], parts[0]])), {}
    yield "claim-separator-missing-space", dict(full, claim=parts[0] + " |" + parts[1]), {}
    yield "claim-trailing-separator", dict(full, claim=" | ".join(parts) + " | "), {}
    yield "claim-trailing-bar", dict(full, claim=" | ".join(parts) + " |"), {}
    yield "claim-leading-zeros-match", dict(full, claim=" | ".join(parts).replace(" of 9 case runs passed",
                                                                                   " of 009 case runs passed")), {}
    money = re.search(r"cost per finished task (?:at least )?([0-9]+\.[0-9]{6})", full["claim"]).group(1)
    yield "claim-leading-zeros-money-match", dict(full, claim=full["claim"].replace(
        f"task at least {money}", f"task at least 00{money}", 1)), {}
    no_lock = base.Builder(None).doc([{"score": (3, 4)}, {"score": (1, 2)}])
    rate = parts[0].replace(full["plan_id"][:8], no_lock["plan_id"][:8])
    yield "claim-new-segment-on-plan-without-lock", dict(no_lock, claim=no_lock["claim"] + " | " + rate), {}
    no_cost = doc(make_lock(cost=None, interventions=False), ok(2))
    yield "claim-cost-segment-on-lock-without-cost", dict(no_cost, claim=no_cost["claim"] + " | " + parts[1].replace(
        full["plan_id"][:8], no_cost["plan_id"][:8])), {}
    realistic = doc(lock, ok(5))
    yield "claim-realistic-set-fits", realistic, {}


def alignment_cases(lock):
    """Readings the spec leaves open, pinned where the Python and JS builds first disagreed (spec Build notes)."""
    full = doc(lock, ok(3))
    parts = full["claim"].split(" | ")
    no_rule = doc(make_lock(interventions=False), ok(2))
    yield "claim-intervention-segment-on-lock-without-interventions", dict(no_rule, claim=no_rule["claim"] + " | " + (
        parts[2].replace(full["plan_id"][:8], no_rule["plan_id"][:8]))), {}
    bad_lock = copy.deepcopy(lock)
    bad_lock["set"]["case_ids"] = ["c2", "c1", "c3"]
    broken = doc(lock, ok(1), manifest=plan(lock, 1, raw_lock=bad_lock))
    entries = [canonical.loads(line.encode()) for line in broken["ledger"]]
    classic = base.tally.format_claim(base.tally._summary(broken["plan_id"], 1, entries), {"count": 1})
    yield "import-inconsistent-classic-alone-still-checked", dict(broken, claim=classic), {}
    yield "import-inconsistent-set-with-classic-not-checked", dict(broken, claim=classic + " | " + broken["claim"]), {}

    def raw_lock(edit):
        changed = copy.deepcopy(lock)
        edit(changed)
        return plan(lock, 1, raw_lock=changed)
    yield "import-i1-set-name-leading-space", doc(lock, ok(1), manifest=raw_lock(
        lambda v: v["set"].__setitem__("name", " golden set"))), {}
    yield "import-i1-condition-name-trailing-space", doc(lock, ok(1), manifest=raw_lock(
        lambda v: v["pass_rule"]["conditions"][0].__setitem__("name", "acc "))), {}
    yield "import-i1-matcher-equals-empty", doc(lock, ok(1), manifest=raw_lock(
        lambda v: v["interventions"]["matchers"][0].__setitem__("equals", ""))), {}
    yield "import-i1-matcher-equals-201", doc(lock, ok(1), manifest=raw_lock(
        lambda v: v["interventions"]["matchers"][0].__setitem__("equals", "h" * 201))), {}
    yield "import-i1-matcher-key-empty", doc(lock, ok(1), manifest=raw_lock(
        lambda v: v["interventions"]["matchers"].__setitem__(0, {"field": "metadata", "key": "", "equals": "x"}))), {}
    long_equals = copy.deepcopy(lock)
    long_equals["interventions"]["matchers"][0]["equals"] = "h" * 200
    yield "valid-matcher-equals-200", doc(long_equals, ok(1)), {}
    yield "import-i3-importer-201", doc(lock, [{**ok(1)[0], "edit": lambda v: v.__setitem__("importer", "v" * 201)}],
                                       claim=None), {}
    yield "import-i3-importer-trailing-space", doc(lock, [{**ok(1)[0], "edit": lambda v: v.__setitem__(
        "importer", "0.2.0b1 ")}], claim=None), {}
    yield "import-i3-declared-leading-space", doc(lock, [{**ok(1)[0], "edit": lambda v: v["source"]["declared"].__setitem__(
        "tool_version", " 4.3.7")}], claim=None), {}
    yield "import-i3-source-path-empty", doc(lock, [{**ok(1)[0], "edit": lambda v: v["source"]["files"][0].__setitem__(
        "path", "")}], claim=None), {}


def imported(lock, *files, edit=None):
    """Attempts whose case results come from the real importer, with a fixed importer version."""
    specs = []
    for data in files:
        outcome = run_import(lock, [data])
        assert outcome.reason is None, outcome.message
        value = canonical.loads(outcome.case_results)
        value["importer"] = "0.3.0"
        specs.append({"results": value, "exports": [data], **({} if edit is None else {"edit": edit})})
    return specs


def profile_cases():
    """The three profiles of 0.3 (V0.3_IMPORT_PROFILES.md): their locks, I8 and re-derivation from the export."""
    def rule(name, test="==", value="1", source="any"):
        return {"conditions": [{"name": name, "source": source, "test": test, "value": value}]}

    def lines(run, *rows):
        return b"".join(json.dumps({"run": run, **row}).encode() + b"\n" for row in rows)
    usd = {"currency": "USD", "basis": "tool_docs", "scope": "task"}
    cases_lock = locks.build("cases-jsonl-v1", CASES, "golden set", rule("pass"), cost=usd,
                             interventions={"matchers": [{"field": "event_name", "equals": "human"}]})
    rows = [{"case": "c1", "pass": True, "cost_usd": 0.1 + 0.2}, {"case": "c2", "pass": False, "cost_usd": 0, "human": 2},
            {"case": "c3", "error": "boom"}]
    files = [lines("r1", *rows), lines("r2", rows[0], dict(rows[1], **{"pass": True}))]
    good = doc(cases_lock, imported(cases_lock, *files), outputs=True)
    yield "reimport-cases-jsonl", good, {}
    named = [json.dumps({"run": f"r{n}"}).encode() + b"\n" + lines(None, *rows).replace(b'"run": null, ', b"") for n in (1, 2)]
    yield "reimport-cases-jsonl-header-line", doc(cases_lock, imported(cases_lock, *named), outputs=True), {}
    yield "reimport-cases-jsonl-without-exports", doc(cases_lock, imported(cases_lock, *files)), {}

    def flip(value):
        value["verdict"][2], value["error"][2] = "pass", None
        value["aggregate"]["numerator"] += 1
    yield "reimport-cases-jsonl-differs", doc(cases_lock, imported(cases_lock, files[0], edit=flip), outputs=True), {}
    twice = files[0] + files[0]
    planted = canonical.loads(run_import(cases_lock, [files[0]]).case_results)
    planted["importer"] = "0.3.0"
    planted["source"]["files"][0].update(sha256=sha(twice), bytes=len(twice))
    yield "reimport-export-the-importer-refuses", doc(cases_lock, [{"results": planted, "exports": [twice]}], outputs=True), {}
    yield "valid-cases-jsonl-run-repeats", doc(cases_lock, imported(cases_lock, files[0], files[1].replace(b"r2", b"r1"))), {}
    fixtures = HERE.parent/"fixtures"/"imports"
    log = (fixtures/"inspect"/"first-two.json").read_bytes()
    other = json.loads(log)
    other["eval"]["eval_id"] = "another-run"
    other["samples"][1]["scores"]["exact"]["value"] = "I"
    other["samples"][1]["scores"]["concise"]["value"] = float("nan")
    inspect_lock = locks.build("inspect-log-v1", ["arith-1", "arith-2", "arith-3"], "golden set", {"conditions": [
        *rule("exact")["conditions"], *rule("concise", ">=", "0.1")["conditions"]]}, cost=dict(usd, scope="task_and_eval"),
        interventions={"matchers": [{"field": "metadata", "key": "handoff", "equals": "human"}]})
    logs = [log, json.dumps(other).encode()]
    yield "reimport-inspect-log", doc(inspect_lock, imported(inspect_lock, *logs), outputs=True), {}
    yield "import-i8-inspect-eval-id-repeats", doc(inspect_lock, imported(
        inspect_lock, log, logs[1].replace(b"another-run", other_id(log)))), {}
    grid = json.loads((fixtures/"promptfoo"/"grid.json").read_text())
    again = copy.deepcopy(grid)
    again["evalId"] = "eval-new"
    again["results"]["results"].pop()
    names = [json.dumps([{"question": q}, p, r], separators=(",", ":")) for q in ("2+2", "3*3")
             for p in ("table-a", "table-b") for r in ("short", "polite")]
    foo_lock = locks.build("promptfoo-results-v1", names, "golden set", rule("success"), cost=usd)
    grids = [json.dumps(value).encode() for value in (grid, again)]
    yield "reimport-promptfoo", doc(foo_lock, imported(foo_lock, *grids), outputs=True), {}
    yield "import-i8-promptfoo-eval-id-repeats", doc(foo_lock, imported(
        foo_lock, grids[0], grids[1].replace(b"eval-new", grid["evalId"].encode()))), {}
    for name, lock, change in (("promptfoo-options", foo_lock, {"options": {"provider": None, "prompt": None}}),
                               ("inspect-scope-task", inspect_lock, {"cost": usd}),
                               ("cases-jsonl-human-source", cases_lock, {"pass_rule": rule("pass", source="human")})):
        yield f"import-i1-{name}", doc(lock, [{"failed": "import_no_rows"}], manifest=plan(lock, 1, raw_lock={**lock, **change}),
                                       claim=None), {}


def other_id(log: bytes) -> bytes:
    return json.loads(log)["eval"]["eval_id"].encode()


def fix(name, value, extras):
    """Cases whose claim is built from another case's actual values."""
    if extras.get("claim_from") == "cost-none-as-number":
        entries = [canonical.loads(line.encode()) for line in value["ledger"]]
        found = {1: canonical.loads(base64.b64decode(value["attempts"][0]["score_artifact"]))}
        lock = canonical.loads(value["plan"].encode())["metadata"]["tallylock_plan"]["lock"]
        data = claims.Attempts(lock, entries, found)
        text = claims.claim_set(data, data.tail(value["plan_id"], 1, 1, sha(value["ledger"][-1].encode())))
        value = dict(value, claim=text.replace("cost per finished task none", "cost per finished task 0.000000"))
    return value


def claim_rows(report: dict) -> dict:
    """The step 2 fields of expected.json (README) from a Python report: the import row, the claim segments,
    identical_case_results, and claim_fields as {segment, field} for any claim but one classic line."""
    row = report["import"] or {}
    claim = report["claim"] or {}
    single = claim.get("segments") and len(claim["segments"]) == 1 and claim["segments"][0]["type"] == "classic"
    out = {"import": row.get("state"), "import_reason": row.get("reason"), "import_seq": row.get("seq"),
           "import_field": row.get("field"),
           "claim_segments": [{"segment": item["segment"], "type": item["type"], "state": item["state"],
                               "fields": [reason["field"] for reason in item["reasons"]]}
                              for item in claim.get("segments", [])],
           "identical_case_results": report["identical_case_results"]}
    if claim and not single:
        out["claim_fields"] = [{"segment": item["segment"], "field": item["field"]} for item in claim["reasons"]]
    return out


def verdict(case_dir: Path) -> dict:
    """expected.json: the receipt-file rows of 1A and 1B plus the import row and claim segments (7.2)."""
    out = base.verdict(case_dir)
    out.update(claim_rows(receipt.verify_bytes(base.materialize(case_dir))))
    if case_dir.name.startswith("reimport-"):
        again = receipt.verify_data(base.materialize(case_dir), reimport_exports=True)
        out["reimport"] = [{"seq": row["seq"], "state": row["state"]} for row in again["reimport"]]
        out["reimport_exit_code"] = again["code"]
    return out


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    for name, value, extras in cases():
        assert name not in names, name
        names.append(name)
        value = fix(name, value, extras)
        (out/name).mkdir()
        (out/name/FILE).write_bytes(encode(value))
        (out/name/"expected.json").write_text(json.dumps(verdict(out/name), indent=2, ensure_ascii=False) + "\n")
    return names


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} claim and import-row cases to {OUT}")
