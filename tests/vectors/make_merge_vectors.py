"""Write the merge-ledger vectors of 0.2 step 3 (spec 9.1): ledger folders, arguments and the expected merge.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_merge_vectors.py
See tests/vectors/merge/README.md. Each case holds from/ and into/, folders with .tallylock/plans/<plan_id>/ as a
work tree or a ledger store branch holds them.
"""
from __future__ import annotations

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent, HERE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import make_claim_vectors as build  # noqa: E402
import make_compare_vectors as pairs  # noqa: E402
import make_gate_vectors as gates  # noqa: E402
import make_receipt_vectors as base  # noqa: E402
from tallylock import canonical, cli, ledger, ledgerstore  # noqa: E402


OUT = HERE/"merge"


def classic(*scores, n=3):
    """A classic plan with stdout.log, stderr.log and score.json in every attempt; same n means the same plan."""
    specs = [{"score": score} for score in scores]
    return base.Builder(None).doc(specs, n=n, outputs=tuple(range(1, len(specs) + 1)))


def imported(count):
    """An import plan whose attempts each commit one DeepEval-shaped export."""
    lock = build.make_lock()
    return build.doc(lock, pairs.runs(*(["ppf"] * count), tag="m"), n=5, outputs=True)


def folder(root: Path, *docs, gate_files=None, redacted=()):
    """Write each doc as a plan folder; attempts named in redacted are stored as a redacted store keeps them."""
    root.mkdir(parents=True, exist_ok=True)
    for doc in docs:
        gates.unpack(doc, root, (gate_files or {}).get(doc["plan_id"]))
        plan = root/".tallylock"/"plans"/doc["plan_id"]
        for attempt in redacted:
            target = plan/"attempts"/attempt
            result = canonical.loads((target/"result.json").read_bytes())
            left_out = ledger.redacted_paths(result)
            for path in left_out:
                (target/"artifacts"/path).unlink()
            for path in sorted((target/"artifacts").rglob("*"), reverse=True):
                if path.is_dir() and not any(path.iterdir()):
                    path.rmdir()
            (target/"redacted.json").write_bytes(canonical.dumps(
                {"format": ledger.REDACTED_FORMAT, "attempt_id": attempt, "paths": left_out}))
    if not any(root.iterdir()):
        (root/"EMPTY").write_text("An empty work tree or store.\n")


def plan_dir(root: Path, doc) -> Path:
    return root/".tallylock"/"plans"/doc["plan_id"]


def cases():
    """Yield (name, build(case_dir), args)."""
    one, two, three = classic((3, 4)), classic((3, 4), (2, 4)), classic((3, 4), (2, 4), (4, 4))

    def make(source_docs, into_docs, *, source_redacted=(), into_redacted=(), source_gates=None, edit=None):
        def write(case: Path):
            folder(case/"from", *source_docs, redacted=source_redacted, gate_files=source_gates)
            folder(case/"into", *into_docs, redacted=into_redacted)
            if edit is not None:
                edit(case)
        return write

    plain = {"check": False, "redact": False}
    yield "new-plan-added", make([two], []), plain
    yield "append", make([two], [one]), plain
    yield "identical-no-op", make([two], [two]), plain
    yield "changed-line", make([classic((1, 4), (2, 4))], [two]), plain
    yield "removed-line", make([one], [two]), plain

    def reorder(case):
        path = plan_dir(case/"from", two)/"ledger.jsonl"
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(lines[1] + lines[0])

    yield "reordered-line", make([two], [one], edit=reorder), plain

    def manifest(case):
        path = plan_dir(case/"from", two)/"manifest.json"
        path.write_bytes(path.read_bytes().replace(b'"TallyLock plan"', b'"TallyLock plan 2"'))

    yield "changed-manifest", make([two], [one], edit=manifest), plain

    def stdout(case):
        path = plan_dir(case/"from", two)/"attempts"/"run-1"/"artifacts"/"stdout.log"
        path.write_bytes(path.read_bytes() + b"edited\n")

    yield "changed-attempt-file", make([two], [one], edit=stdout), plain

    def stderr(case):
        (plan_dir(case/"from", two)/"attempts"/"run-1"/"artifacts"/"stderr.log").unlink()

    yield "deleted-attempt-file", make([two], [one], edit=stderr), plain
    other = classic((1, 4), n=4)
    yield "removed-plan", make([two], [one, other]), {"check": True, "redact": False}
    yield "check-append-passes", make([two], [one]), {"check": True, "redact": False}

    def staging(case):
        path = case/"from"/".tallylock"/"staging"/"0f1e"/"stdout.log"
        path.parent.mkdir(parents=True)
        path.write_bytes(b"a half-written attempt\n")

    yield "staging-ignored", make([two], [], edit=staging), plain
    yield "first-store-redacted", make([two], []), {"check": False, "redact": True}
    yield "full-into-redacted-stays-redacted", make([two], [one], into_redacted=("run-1",)), plain
    yield "redacted-into-full-refused", make([two], [one], source_redacted=("run-1",)), plain
    yield "new-gates-file", make([two], [two], source_gates={two["plan_id"]: {
        "101-1-release.json": gates.stored_gate("pass")}}), plain
    stored, restored = imported(2), imported(3)
    yield "second-redacted-append", make([restored], [stored], source_redacted=("run-1", "run-2"),
                                         into_redacted=("run-1", "run-2")), {"check": False, "redact": True,
                                                                             "check_after": True}


def run_cli(argv: list[str]) -> dict:
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = cli.main([*argv, "--json"])
    report = json.loads(buffer.getvalue())
    assert report["code"] == code
    return report


def outcome(case_dir: Path) -> dict:
    """Merge from/ into a copy of into/ through the real CLI and describe what happened (see README.md)."""
    args = json.loads((case_dir/"args.json").read_text())
    with tempfile.TemporaryDirectory() as scratch:
        target = Path(scratch)/"into"
        shutil.copytree(case_dir/"into", target)
        argv = ["merge-ledger", "--from", str(case_dir/"from"), "--into", str(target)]
        argv += ["--check"] if args["check"] else []
        argv += ["--redact"] if args["redact"] else []
        report = run_cli(argv)
        out = {"code": report["code"], "reason": report["reason"]}
        if report["code"] == 0:
            out["plans"] = [{key: item[key] for key in ("plan_id", "state", "attempts_added", "redacted")}
                            for item in report["plans"]]
            out["into_after"] = ledgerstore.digest_tree(target)
        else:
            out.update(kind=report.get("kind"), plan_id=report.get("plan_id"), path=report.get("path"))
        if args.get("check_after"):
            out["check_after"] = run_cli(["merge-ledger", "--check", "--from", str(target), "--into",
                                          str(case_dir/"into")])["code"]
    return out


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    for name, write, args in cases():
        assert name not in names, name
        names.append(name)
        (out/name).mkdir()
        write(out/name)
        (out/name/"args.json").write_text(json.dumps(args, indent=2) + "\n")
        (out/name/"expected.json").write_text(json.dumps(outcome(out/name), indent=2) + "\n")
    return names


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} merge cases to {OUT}")
