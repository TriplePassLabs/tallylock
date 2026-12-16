"""Compare the JS verifier's rows (js.jsonl from fuzz_differential.mjs --dump DIR) with the Python reference.

Usage: python tests/vectors/fuzz_compare.py DIR
Writes DIR/disagreements.jsonl, deletes each agreeing input and exits 1 on any disagreement.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_receipt_vectors import expected  # noqa: E402
from tallylock import receipt  # noqa: E402


def main(directory: Path) -> int:
    compared = disagreements = 0
    with (directory/"js.jsonl").open(encoding="utf-8") as lines, \
            (directory/"disagreements.jsonl").open("w", encoding="utf-8") as out:
        for line in lines:
            js = json.loads(line)
            path = directory/js.pop("file")
            python = expected(receipt.verify_bytes(path.read_bytes()))
            diffs = {key: {"js": js.get(key), "python": value} for key, value in python.items() if js.get(key) != value}
            compared += 1
            if diffs:
                disagreements += 1
                out.write(json.dumps({"file": path.name, "diffs": diffs}) + "\n")
            else:
                path.unlink()
    print(f"{compared} inputs compared, {disagreements} disagreements")
    return 1 if disagreements else 0


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
