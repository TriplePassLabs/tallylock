"""Compare the JS verifier's rows (js.jsonl from fuzz_differential.mjs --dump DIR) with the Python reference.

Usage: python tests/vectors/fuzz_compare.py DIR [--claims | --tokens | --proofs]
Receipt mode compares the integrity and claim rows of expected.json; --claims adds the step 2 fields of
claims/README.md (import row, claim segments, identical_case_results); --tokens compares one RFC 3161 token
(rfc3161/README.md fields); --proofs compares OpenTimestamps inspect and verify (ots/README.md).
Writes DIR/disagreements.jsonl, deletes each agreeing input and exits 1 on any disagreement.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_claim_vectors import claim_rows  # noqa: E402
from make_receipt_vectors import expected  # noqa: E402
from tallylock import anchors, chain, receipt, rfc3161  # noqa: E402
from tallylock.errors import TallyLockError  # noqa: E402

OTS = Path(__file__).resolve().parent/"ots"
NOTHING = {"time": None, "tsa": None, "policy": None, "serial": None, "root_sha256": None}


def token(directory: Path, js: dict) -> dict:
    roots = None if js["roots"] is None else [(directory/name).read_bytes() for name in js["roots"]]
    data = (directory/js["file"]).read_bytes()
    try:
        found = rfc3161.verify(data, bytes.fromhex(js["digest"]), roots=roots)
    except rfc3161.TSAError as error:
        return {"ok": False, "kind": error.kind, **NOTHING}
    return {"ok": True, "kind": None, **{key: found[key] for key in NOTHING}}


_views: dict = {}


def proof(directory: Path, js: dict) -> dict:
    name = js["chain"]
    if name is not None and name not in _views:
        _views[name] = chain.prepare(json.loads((OTS/name/"chain.json").read_text()))
    data, digest = (directory/js["file"]).read_bytes(), js["digest"]

    def outcome(call):
        try:
            return call()
        except TallyLockError as error:
            return {"kind": error.kind, "code": error.code}
    return {"inspect": outcome(lambda: anchors.inspect(data, digest)),
            "verify": outcome(lambda: anchors.verify(data, digest, None if name is None else _views[name]))}


def main(directory: Path, mode: str) -> int:
    compared = disagreements = 0
    with (directory/"js.jsonl").open(encoding="utf-8") as lines, \
            (directory/"disagreements.jsonl").open("w", encoding="utf-8") as out:
        for line in lines:
            js = json.loads(line)
            path = directory/js["file"]
            try:
                if mode in ("receipt", "claims"):
                    js.pop("file")
                    report = receipt.verify_bytes(path.read_bytes())
                    python = expected(report)
                    if mode == "claims":
                        python.update(claim_rows(report))
                    diffs = {key: {"js": js.get(key), "python": value} for key, value in python.items() if js.get(key) != value}
                else:
                    python = (token if mode == "tokens" else proof)(directory, js)
                    python = json.loads(json.dumps(python))
                    diffs = {} if python == js["js"] else {"result": {"js": js["js"], "python": python}}
            except Exception as error:  # a Python crash is a disagreement to look at, not a stop
                diffs = {"python_crash": repr(error)}
            compared += 1
            if diffs:
                disagreements += 1
                out.write(json.dumps({"file": path.name, **{k: js[k] for k in ("digest", "roots", "chain") if k in js},
                                      "diffs": diffs}) + "\n")
            else:
                path.unlink()
    print(f"{compared} inputs compared, {disagreements} disagreements")
    return 1 if disagreements else 0


if __name__ == "__main__":
    flags = [a for a in sys.argv[1:] if a.startswith("--")]
    mode = ("tokens" if "--tokens" in flags else "proofs" if "--proofs" in flags else "claims" if "--claims" in flags
            else "receipt")
    raise SystemExit(main(Path([a for a in sys.argv[1:] if not a.startswith("--")][0]), mode))
