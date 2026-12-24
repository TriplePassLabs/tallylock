"""Write the release gate vectors of 0.2 step 3 (spec 9.1): receipt files, arguments and the expected verdict.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_gate_vectors.py
See tests/vectors/gate/README.md. The cases are built from the DeepEval-shaped claim vectors of step 2 and the real
0.2.0b1 receipt in tests/fixtures/receipts, with no clock and no network.
"""
from __future__ import annotations

from contextlib import contextmanager, redirect_stdout
import copy
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent, HERE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import make_claim_vectors as build  # noqa: E402
import make_compare_vectors as pairs  # noqa: E402
import make_receipt_vectors as base  # noqa: E402
from tallylock import canonical, cli, gate, ledger, receipt, rfc3161  # noqa: E402
from tallylock.imports import lock as locks  # noqa: E402


OUT = HERE/"gate"
ROOTS = OUT/"roots"
BASE_HEAD, CAND_HEAD, ANCHOR_HEAD, EARLIER_HEAD = "b0" * 20, "c0" * 20, "a0" * 20, "e0" * 20
EMPTY = hashlib.sha256(b"").hexdigest()
FIXTURE = HERE.parent/"fixtures"/"receipts"/"deepeval-0.2.0b1.tallylock.json"
FUTURE = HERE/"receipt-file"/"unsupported-trace-plan"/"receipt.tallylock.json"
C1 = pairs.C1
CONTEXT = {"repository": "example/agent", "ref": "refs/tags/v1.4.0", "event": "push", "run_id": "101",
           "run_attempt": "1", "baseline_tag": "v1.3.0", "baseline_immutable": "true",
           "ledger_store": "branch, redacted"}
RELEASE_ARGS = ["./candidate.tallylock.json", "--baseline", "./baseline.tallylock.json", "--candidate-commit",
                CAND_HEAD, "--baseline-commit", BASE_HEAD, "--context", "./context.json"]
NO_BASELINE_ARGS = ["./candidate.tallylock.json", "--releases", "./releases.json", "--candidate-commit", CAND_HEAD,
                    "--context", "./context.json"]


def plan(lock, n, head, *, diff=EMPTY):
    """An import plan manifest as ledger.start_plan writes it, at a given commit and tracked diff."""
    manifest = base.plan(n)
    identity = {"format": ledger.KEY_FORMAT, "head": head, "diff_sha256": diff, "argv": build.IMPORT_ARGV,
                "configs": {}, "max_attempts": n, "lock": lock}
    identity["key"] = canonical.digest(identity)
    manifest["metadata"]["tallylock_plan"] = {"format": ledger.PLAN_FORMAT, "plan_number": 1,
                                              **{k: v for k, v in identity.items() if k != "format"}}
    return manifest


class Sides:
    """Receipt files of import plans, each with a checked RFC 3161 token on head M unless stamp is False."""

    def __init__(self, forge):
        self.builder = base.Builder(forge)

    def doc(self, lock, specs, head, *, n=None, diff=EMPTY, stamp=True, outputs=False, manifest=None):
        n = n or 3
        made = build.doc(lock, specs, n=n, manifest=manifest or plan(lock, n, head, diff=diff), outputs=outputs)
        if stamp:
            m = len(made["ledger"])
            made["heads"] = [self.builder.head(m, made["ledger"][m - 1].encode())]
        return made

    def file(self, *args, **options) -> bytes:
        return build.encode(self.doc(*args, **options))


def lock(*, tolerance=None, case_ids=build.CASES, name="golden set"):
    made = build.make_lock(case_ids=case_ids, tolerance=tolerance)
    if name != "golden set":
        made = copy.deepcopy(made)
        made["set"]["name"] = name
        made = locks.validate(made)
    return made


def unpack(doc: dict, root: Path, gates: dict | None = None) -> None:
    """A receipt file built with every output, written back as the plan folder a ledger store holds."""
    plan_id = doc["plan_id"]
    folder = root/".tallylock"/"plans"/plan_id
    (folder/"attempts").mkdir(parents=True)
    (folder/"manifest.json").write_bytes(doc["plan"].encode())
    (folder/"ledger.jsonl").write_bytes(b"".join(line.encode() + b"\n" for line in doc["ledger"]))
    for item in doc["attempts"]:
        attempt = folder/"attempts"/item["attempt_id"]
        (attempt/"artifacts").mkdir(parents=True)
        (attempt/"manifest.json").write_bytes(doc["plan"].encode())
        (attempt/"result.json").write_bytes(item["result"].encode())
        (attempt/"records.jsonl").write_bytes(item["records"].encode())
        result = canonical.loads(item["result"].encode())
        files = dict(item["outputs"] or {})
        if item["score_artifact"] is not None:
            files[result["score"]["path"]] = item["score_artifact"]
        for path, value in files.items():
            target = attempt/"artifacts"/path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(base64_decode(value))
    for name, value in (gates or {}).items():
        (folder/"gates").mkdir(exist_ok=True)
        (folder/"gates"/name).write_bytes(canonical.dumps(value))


def base64_decode(value: str) -> bytes:
    import base64
    return base64.b64decode(value)


def stored_gate(verdict: str) -> dict:
    """A stored gate report as the store sub-action keeps it; only format and verdict are read back."""
    return {"format": "tallylock.release-gate.v1", "code": 0 if verdict == "pass" else 3, "verdict": verdict,
            "reasons": [], "store_tip": None}


def tampered(data: bytes) -> bytes:
    """Change one ledger line's duration, so the line no longer matches its attempt (integrity broken)."""
    doc = json.loads(data)
    entry = canonical.loads(doc["ledger"][0].encode())
    entry["duration_ms"] += 1
    doc["ledger"][0] = canonical.dumps(entry).decode()
    return build.encode(doc)


def cases(sides: Sides):
    """Yield (name, files, args, intent). files maps file names to bytes, a dict (JSON) or a store spec."""
    plain = lock()
    base_runs = pairs.runs("ppf", "ppp", costs=[C1, C1], counts=[[0, 1, 0], [0, 0, 0]])
    baseline = sides.file(plain, base_runs, BASE_HEAD)
    equal = pairs.runs("fpp", "ppp", costs=[C1, ["0.002", "0.0005", "0.0005"]], counts=[[1, 0, 0], [0, 0, 0]],
                       tag="c")
    candidate = sides.file(plain, equal, CAND_HEAD)
    release = {"baseline.tallylock.json": baseline, "context.json": CONTEXT}

    def pair(cand, base=baseline, **files):
        return {**release, "baseline.tallylock.json": base, "candidate.tallylock.json": cand, **files}

    yield "pass-equal", pair(candidate), RELEASE_ARGS, "pass"
    yield "pass-better", pair(sides.file(plain, pairs.runs("ppp", "ppp", costs=[C1, ["0.0005"] * 3], tag="c"),
                                         CAND_HEAD)), \
        RELEASE_ARGS, "pass"
    full = sides.file(plain, pairs.runs("ppp", "ppp", costs=[C1, C1], tag="b"), BASE_HEAD)
    cheap = [["0.0005", "0.0005", "0.001"], ["0.0005", "0.001", "0.0005"]]
    yield "worse-pass-rate-mean", pair(sides.file(plain, pairs.runs("ppf", "pfp", costs=cheap, tag="c"),
                                                  CAND_HEAD), full), RELEASE_ARGS, "blocked"
    two = sides.file(plain, pairs.runs("ppf", "ppf", costs=[C1, C1], tag="b"), BASE_HEAD)
    yield "worse-pass-rate-worst-only", pair(sides.file(
        plain, pairs.runs("ppp", "pff", costs=[C1, ["0.001", "0", "0"]], tag="c"), CAND_HEAD), two), \
        RELEASE_ARGS, "blocked"
    loose = lock(tolerance=pairs.tol(pass_rate="1"))
    yield "worse-cost-unbounded", pair(sides.file(loose, pairs.runs("ppp", "fff", costs=[["0.0005"] * 3, C1], tag="c"),
                                                  CAND_HEAD),
                                       sides.file(loose, pairs.runs("ppp", "ppp", costs=[C1, C1], tag="b"),
                                                  BASE_HEAD)), RELEASE_ARGS, "blocked"
    unknown_base = sides.file(plain, pairs.runs("ppf", costs=[["0.001", None, "0.001"]], tag="b"), BASE_HEAD)
    unknown_cand = sides.file(plain, pairs.runs("ppf", costs=[C1], tag="c"), CAND_HEAD)
    yield "unknown-cost-blocks", pair(unknown_cand, unknown_base), RELEASE_ARGS, "blocked"
    yield "unknown-cost-allowed", pair(unknown_cand, unknown_base), RELEASE_ARGS + ["--allow-unknown", "cost"], "pass"
    yield "candidate-tampered", pair(tampered(candidate)), RELEASE_ARGS, "blocked"
    yield "baseline-tampered", pair(candidate, tampered(baseline)), RELEASE_ARGS, "blocked"

    def bump(value):
        value["aggregate"]["numerator"] += 1

    inconsistent = pairs.runs("fpp", tag="c")
    inconsistent[0]["edit"] = bump
    yield "candidate-import-inconsistent", pair(sides.file(plain, inconsistent, CAND_HEAD)), RELEASE_ARGS, "blocked"
    classic = base.encode(base.Builder(None).doc([{"score": (3, 4)}]))
    yield "baseline-0.2.0a2-no-lock", pair(candidate, classic), RELEASE_ARGS, "blocked"
    yield "baseline-future-format", pair(candidate, FUTURE.read_bytes()), RELEASE_ARGS, "blocked"
    fixture = FIXTURE.read_bytes()
    fixture_doc = json.loads(fixture)
    fixture_lock = json.loads(fixture_doc["plan"])["metadata"]["tallylock_plan"]["lock"]
    seven = [{"verdict": ["pass"] * 7, "exports": [b'{"run": "candidate"}']}]
    yield "baseline-written-by-0.2.0b1", pair(sides.file(fixture_lock, seven, CAND_HEAD), fixture), [
        "./candidate.tallylock.json", "--baseline", "./baseline.tallylock.json", "--candidate-commit", CAND_HEAD,
        "--baseline-commit", base.GIT_HEAD, "--context", "./context.json", "--allow-unknown", "cost"], "pass"
    other_set = lock(case_ids=["c1", "c2", "c4"])
    changed = sides.file(other_set, pairs.runs("ppp", tag="c"), CAND_HEAD)
    yield "lock-changed-blocks", pair(changed), RELEASE_ARGS, "blocked"
    yield "lock-changed-accepted", pair(changed), RELEASE_ARGS + ["--on-lock-change", "accept"], "pass"
    wide = lock(tolerance=pairs.tol(pass_rate="0.1"))
    yield "tolerance-widened-blocks", pair(sides.file(wide, equal, CAND_HEAD)), RELEASE_ARGS, "blocked"
    yield "tolerance-narrowed-note", pair(candidate, sides.file(wide, base_runs, BASE_HEAD)), RELEASE_ARGS, "pass"
    with_failed = sides.file(plain, equal + pairs.failed(1), CAND_HEAD)
    yield "failed-run-over-limit", pair(with_failed), RELEASE_ARGS, "blocked"
    yield "failed-run-within-limit", pair(with_failed), RELEASE_ARGS + ["--max-failed-runs", "1"], "pass"
    yield "candidate-wrong-commit", pair(candidate), [
        *RELEASE_ARGS[:3], "--candidate-commit", "c1" * 20, *RELEASE_ARGS[5:]], "blocked"
    yield "baseline-wrong-commit", pair(candidate), [
        *RELEASE_ARGS[:5], "--baseline-commit", "b1" * 20, *RELEASE_ARGS[7:]], "blocked"
    dirty = sides.file(plain, equal, CAND_HEAD, diff=hashlib.sha256(b"diff --git a/x b/x\n").hexdigest())
    yield "candidate-dirty", pair(dirty), RELEASE_ARGS, "blocked"
    yield "candidate-dirty-allowed", pair(dirty), RELEASE_ARGS + ["--allow-dirty"], "pass"
    unstamped = sides.file(plain, equal, CAND_HEAD, stamp=False)
    yield "no-timestamp", pair(unstamped), RELEASE_ARGS, "blocked"
    yield "no-timestamp-not-required", pair(unstamped), RELEASE_ARGS + ["--no-require-timestamp"], "pass"

    # G-8 and B-1a: no baseline file; the gate decides from the release list and the store.
    def alone(releases, **files):
        return {"candidate.tallylock.json": candidate, "context.json": {**CONTEXT, "baseline_tag": None,
                                                                         "baseline_immutable": None},
                "releases.json": releases, **files}

    def release_entry(tag, *, draft=False, prerelease=False, ancestor=True, has_asset=False):
        return {"tag": tag, "draft": draft, "prerelease": prerelease, "ancestor": ancestor, "has_asset": has_asset}

    yield "no-baseline-first-adoption", alone([release_entry("v0.9.0")]), NO_BASELINE_ARGS, "pass"
    yield "no-baseline-not-found", alone([release_entry("v1.3.0"), release_entry("v1.2.0", has_asset=True)]), \
        NO_BASELINE_ARGS, "blocked"
    yield "no-baseline-not-requested", {"candidate.tallylock.json": candidate}, [
        "./candidate.tallylock.json", "--no-baseline", "not_requested", "--candidate-commit", CAND_HEAD], "pass"
    yield "no-baseline-prerelease-only", alone([release_entry("v0.4.0-rc1", prerelease=True, has_asset=True)]), \
        NO_BASELINE_ARGS, "blocked"
    yield "no-baseline-non-ancestor", alone([release_entry("v2.0.0", ancestor=False, has_asset=True),
                                             release_entry("v1.0.0")]), NO_BASELINE_ARGS, "blocked"
    stored = sides.doc(plain, pairs.runs("ppp", tag="s"), EARLIER_HEAD, outputs=True)
    yield "no-baseline-store-has-gate-report", alone(
        [release_entry("v0.9.0")], store=(stored, {"101-1-release.json": stored_gate("pass")})), \
        NO_BASELINE_ARGS + ["--store", "./store"], "blocked"
    yield "no-baseline-store-has-blocked-report-only", alone(
        [release_entry("v0.9.0")], store=(stored, {"101-1-release.json": stored_gate("blocked")})), \
        NO_BASELINE_ARGS + ["--store", "./store"], "pass"
    mutable = {**CONTEXT, "baseline_immutable": "false"}
    yield "baseline-mutable-required", pair(candidate, **{"context.json": mutable}), \
        RELEASE_ARGS + ["--require-immutable-baseline"], "blocked"
    yield "baseline-mutable-warn", pair(candidate, **{"context.json": mutable}), RELEASE_ARGS, "pass"
    unstated = {**CONTEXT, "baseline_immutable": None}
    yield "baseline-mutable-unstated-required", pair(candidate, **{"context.json": unstated}), \
        RELEASE_ARGS + ["--require-immutable-baseline", "--summary-md", "./summary.md"], "blocked"

    # G-17: a second, unchanged comparison against a fixed anchor release.
    anchor_args = RELEASE_ARGS + ["--anchor", "./anchor.tallylock.json", "--anchor-commit", ANCHOR_HEAD,
                                  "--anchor-ancestor"]
    anchored = {**CONTEXT, "anchor_tag": "v1.0.0"}
    better = sides.file(plain, pairs.runs("ppp", "ppp", costs=[C1, C1], tag="a"), ANCHOR_HEAD)
    same = sides.file(plain, pairs.runs("pfp", "ppp", costs=[C1, C1], counts=[[0, 0, 1], [0, 0, 0]], tag="a"),
                      ANCHOR_HEAD)
    yield "anchor-worse", pair(candidate, **{"anchor.tallylock.json": better, "context.json": anchored}), \
        anchor_args, "blocked"
    yield "anchor-not-worse", pair(candidate, **{"anchor.tallylock.json": same, "context.json": anchored}), \
        anchor_args, "pass"
    yield "anchor-wrong-commit", pair(candidate, **{"anchor.tallylock.json": same, "context.json": anchored}), \
        [*anchor_args[:-2], "a1" * 20, "--anchor-ancestor"], "blocked"
    older = sides.file(lock(case_ids=["c1", "c2", "c9"]), pairs.runs("ppp", tag="a"), ANCHOR_HEAD)
    yield "anchor-older-lock", pair(candidate, **{"anchor.tallylock.json": older, "context.json": anchored}), \
        anchor_args + ["--summary-md", "./summary.md"], "blocked"

    # G-18: earlier plans since the baseline, read from the store.
    earlier_args = RELEASE_ARGS + ["--store", "./store", "--earlier-plans", "./earlier-plans.json"]
    worse_earlier = sides.doc(plain, pairs.runs("pff", tag="e"), EARLIER_HEAD, outputs=True)
    other_lock = sides.doc(lock(case_ids=["c1", "c2", "c5"]), pairs.runs("pff", tag="e"), EARLIER_HEAD,
                           outputs=True)
    yield "earlier-plan-lock-differs", pair(candidate, **{
        "store": (other_lock, {}), "earlier-plans.json": [{"plan_id": other_lock["plan_id"],
                                                             "head": EARLIER_HEAD}]}), earlier_args, "pass"
    blocked_store = {"store": (worse_earlier, {"101-1-release.json": stored_gate("blocked")}),
                     "earlier-plans.json": [{"plan_id": worse_earlier["plan_id"], "head": EARLIER_HEAD}]}
    yield "earlier-plans-blocked-warn", pair(candidate, **blocked_store), earlier_args, "pass"
    yield "earlier-plans-blocked-block", pair(candidate, **blocked_store), \
        earlier_args + ["--on-earlier-blocked", "block"], "blocked"

    # G-14 and G-15: replays and identical columns.
    yield "replayed-baseline-export", pair(sides.file(plain, base_runs, CAND_HEAD)), RELEASE_ARGS, "blocked"
    twin = pairs.runs("ppf", "ppp", costs=[C1, C1], counts=[[0, 1, 0], [0, 0, 0]], tag="c")
    yield "identical-to-baseline-warn", pair(sides.file(plain, twin, CAND_HEAD)), RELEASE_ARGS, "pass"
    yield "identical-to-baseline-block", pair(sides.file(plain, twin, CAND_HEAD)), \
        RELEASE_ARGS + ["--on-identical", "block"], "blocked"
    longer = pairs.runs("ppf", "ppp", costs=[C1, C1], counts=[[0, 1, 0], [0, 0, 0]], tag="l")
    shared = plan(plain, 3, CAND_HEAD)
    yield "same-plan-longer-ledger", pair(sides.file(plain, longer, CAND_HEAD, manifest=shared),
                                          sides.file(plain, longer[:1], CAND_HEAD, manifest=shared)), [
        *RELEASE_ARGS[:5], "--baseline-commit", CAND_HEAD, *RELEASE_ARGS[7:]], "pass"
    # Build note 1: the same plan with a ledger that forks from the candidate's is not an earlier copy of it.
    same_args = [*RELEASE_ARGS[:5], "--baseline-commit", CAND_HEAD, *RELEASE_ARGS[7:]]
    yield "same-plan-forked", pair(sides.file(plain, pairs.runs("ppp", "ppp", costs=[C1, C1], tag="k"), CAND_HEAD,
                                              manifest=shared),
                                   sides.file(plain, pairs.runs("pff", tag="f"), CAND_HEAD, manifest=shared)), \
        same_args, "blocked"
    yield "same-plan-forked-replay", pair(sides.file(plain, pairs.runs("ppp", "ppp", costs=[C1, C1], tag="r"),
                                                     CAND_HEAD, manifest=shared),
                                          sides.file(plain, pairs.runs("pff", tag="r"), CAND_HEAD, manifest=shared)), \
        same_args, "blocked"

    # Record mode: recorded and never compared.
    classic_stamped = base.encode(sides.builder.doc([{"score": (3, 4)}], heads=(1,)))
    yield "record-only-classic-plan", {"candidate.tallylock.json": classic_stamped}, [
        "./candidate.tallylock.json", "--record-only", "--candidate-commit", base.GIT_HEAD], "recorded"
    yield "record-only-dirty", {"candidate.tallylock.json": dirty}, [
        "./candidate.tallylock.json", "--record-only", "--candidate-commit", CAND_HEAD], "recorded"

    # G-S2: hostile strings in the set name and the declared context.
    hostile = lock(name="a|b <script>alert(1)</script> ``` `x` ::error::boom [link](http://x) *_#~!")
    hostile_context = {**CONTEXT, "repository": "evil/\u202erepo\u2066", "baseline_tag": "v1.3.0\u202e<b>|",
                       "run_id": "1\n::error::injected", "ledger_store": "branch | <img src=x>"}
    yield "summary-hostile-strings", pair(sides.file(hostile, equal, CAND_HEAD),
                                          sides.file(hostile, base_runs, BASE_HEAD),
                                          **{"context.json": hostile_context}), \
        RELEASE_ARGS + ["--summary-md", "./summary.md"], "pass"
    # Build note 2: a plan head that is not a commit ID is never shown.
    bad_head = "<b>x</b>\x1b[2J\u202e[l](http://e)"
    yield "summary-hostile-head", pair(sides.file(plain, equal, bad_head)), \
        RELEASE_ARGS + ["--summary-md", "./summary.md"], "blocked"


@contextmanager
def fixed_version():
    """The comment names the version that wrote it, and these vectors stay the same from one release to the next."""
    saved, gate.__version__ = gate.__version__, "0.0.0"
    try:
        yield
    finally:
        gate.__version__ = saved


@contextmanager
def vector_roots(case_dir: Path):
    """The synthetic TSA root of these vectors stands in for the pinned roots while one case runs."""
    roots_dir = case_dir.parent/"roots"
    count = int((roots_dir/"ROOTS").read_text())
    roots = tuple((roots_dir/f"{number}.der").read_bytes() for number in range(1, count + 1))
    saved = rfc3161.trusted_roots
    rfc3161.trusted_roots = lambda: roots
    try:
        yield
    finally:
        rfc3161.trusted_roots = saved


def run(case_dir: Path, out_dir: Path, rule: str = "exact") -> tuple[dict, bytes | None]:
    """Run tallylock gate on one case through the real CLI; the summary, when asked for, goes to out_dir.

    These are the 0.2 vectors. Since 0.3 the 0.2 rule is asked for by name, so --rule exact is added here and the
    committed args.json files stay as they were."""
    args = json.loads((case_dir/"args.json").read_text())
    argv = ["gate", "--rule", rule]
    for item in args:
        if item in ("./summary.md", "./comment.md"):
            argv.append(str(out_dir/item[2:]))
        elif item.startswith("./"):
            argv.append(str(case_dir/item[2:]))
        else:
            argv.append(item)
    buffer = io.StringIO()
    with vector_roots(case_dir), fixed_version(), redirect_stdout(buffer):
        code = cli.main([*argv, "--json"])
    report = json.loads(buffer.getvalue())
    assert report["code"] == code
    summary = (out_dir/"summary.md").read_bytes() if (out_dir/"summary.md").exists() else None
    return report, summary


def verdict(report: dict) -> dict:
    """The expected.json fields another implementation must reproduce (see README.md)."""
    out = {"verdict": report["verdict"], "code": report["code"],
           "reasons": [{key: item[key] for key in ("code", "severity", "claim")} for item in report["reasons"]],
           "claims": report["claims"]}
    if report["no_baseline"] is not None:
        out["no_baseline"] = report["no_baseline"]["value"]
    if report["earlier_plans"]["count"]:
        out["earlier_plans"] = {"count": report["earlier_plans"]["count"],
                                "blocked": report["earlier_plans"]["blocked"],
                                "lock_differs": [item["lock_differs"] for item in report["earlier_plans"]["plans"]]}
    if report["anchor"] is not None:
        out["anchor_claims"] = report["anchor"]["claims"]
    return out


def _write(case_dir: Path, files: dict, args: list) -> None:
    case_dir.mkdir(parents=True)
    for name, value in files.items():
        if name == "store":
            doc, gates = value
            unpack(doc, case_dir/"store", gates)
        elif isinstance(value, bytes):
            (case_dir/name).write_bytes(value)
        else:
            (case_dir/name).write_text(json.dumps(value, indent=2, ensure_ascii=True) + "\n")
    (case_dir/"args.json").write_text(json.dumps(args, indent=2) + "\n")


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    with base.fixed_forge() as forge:
        (out/"roots").mkdir()
        (out/"roots"/"ROOTS").write_text("1\n")
        (out/"roots"/"1.der").write_bytes(forge.root)
        sides = Sides(forge)
        scratch = out/".scratch"
        for name, files, args, intent in cases(sides):
            assert name not in names, name
            names.append(name)
            _write(out/name, files, args)
            scratch.mkdir()
            try:
                report, summary = run(out/name, scratch)
            finally:
                pass
            if report.get("verdict") != intent:
                shutil.rmtree(scratch)
                raise SystemExit(f"{name}: expected {intent}, got {report.get('verdict')}: {report.get('reasons', report)}")
            (out/name/"expected.json").write_text(json.dumps(verdict(report), indent=2) + "\n")
            if summary is not None:
                (out/name/"expected-summary.md").write_bytes(summary)
            shutil.rmtree(scratch)
    return names


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} gate cases to {OUT}")
