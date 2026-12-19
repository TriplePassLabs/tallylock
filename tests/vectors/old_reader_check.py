"""Build step 11 of 0.2 step 2: the published 0.2.0a2 verifier on every 7.2 vector.

Run in the worker: bash .planning/worker.sh script tests/vectors/old_reader_check.py
It makes a fresh venv with tallylock==0.2.0a2 from PyPI and runs it with no PYTHONPATH, so the old wheel, not
this tree, verifies each file. Every vector the current verifier finds intact must read as intact to the old
reader too; a claim with a new segment must give not_a_claim (exit 3), and a classic-only claim that matches today
must still match (exit 0).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
VENV = HERE.parent.parent/".worker"/"venv-a2"
CHECK = r"""
import json, sys
import tallylock
from tallylock import receipt
out = {"version": tallylock.__version__, "file": tallylock.__file__, "cases": {}}
for path in sys.argv[1:]:
    report = receipt.verify_bytes(open(path, "rb").read())
    out["cases"][path] = {"integrity": report["integrity"], "code": report["code"],
                          "claim": None if report["claim"] is None else report["claim"]["state"]}
print(json.dumps(out))
"""


def main() -> int:
    python = VENV/"bin"/"python"
    # No PYTHONPATH anywhere: with this tree on the path, pip would take 0.2.0a2 as already installed.
    env = {key: value for key, value in os.environ.items() if key != "PYTHONPATH"}
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(VENV)], check=True, env=env)
        subprocess.run([str(python), "-m", "pip", "install", "--disable-pip-version-check", "-q",
                        "tallylock==0.2.0a2"], check=True, env=env, cwd="/tmp")
    cases = sorted((HERE/"claims").glob("*/receipt.tallylock.json"))
    done = subprocess.run([str(python), "-I", "-c", CHECK, *map(str, cases)], capture_output=True, env=env,
                          cwd="/tmp")
    if done.returncode:
        print(done.stderr.decode(errors="replace")[-3000:])
        return 1
    old = json.loads(done.stdout)
    problems, counts = [], {"classic_match": 0, "not_a_claim": 0, "other_intact": 0, "skipped": 0}
    for path in cases:
        expected = json.loads((path.parent/"expected.json").read_text())
        got = old["cases"][str(path)]
        if expected["integrity"] != "intact":
            counts["skipped"] += 1
            continue
        if got["integrity"] != "intact":
            problems.append(f"{path.parent.name}: old reader says {got['integrity']}")
            continue
        segments = expected["claim_segments"]
        classic_only = len(segments) == 1 and segments[0]["type"] == "classic"
        valid = expected["import"] == "consistent" and expected["claim"] == "match"
        if valid and classic_only:
            ok = got["claim"] == "match" and got["code"] == 0
            counts["classic_match"] += ok
        elif segments and not classic_only:
            ok = got["claim"] == "not_a_claim" and got["code"] == 3
            counts["not_a_claim"] += ok
        else:
            ok = got["claim"] != "match" or classic_only
            counts["other_intact"] += ok
        if not ok:
            problems.append(f"{path.parent.name}: old reader gave {got}")
    print(json.dumps({"reader": old["version"], "reader_file": old["file"], "vectors": len(cases), **counts,
                      "problems": problems}, indent=1))
    return 1 if problems or not old["file"].startswith(str(VENV)) else 0


if __name__ == "__main__":
    sys.exit(main())
