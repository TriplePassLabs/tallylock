"""Write display/verdict.json: the words that open the check of a receipt file, for this code and for the page.

Run it after make_receipt_vectors.py and make_claim_vectors.py. Which sentence a receipt gets follows from the rows in the
expected.json of its case, so no receipt is checked again here.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE.parent.parent/"src") not in sys.path:
    sys.path.insert(0, str(HERE.parent.parent/"src"))

from tallylock import render  # noqa: E402


OUT = HERE/"display"/"verdict.json"
FOLDERS = ("claims", "receipt-file")


def rows(expected: dict) -> dict:
    """The rows of the report that decide the sentence, as the case's expected.json has them."""
    proofs = expected["proofs"]
    return {"import": {"state": expected.get("import")}, "claim": {"state": expected["claim"]}, "time": proofs["time"],
            "bitcoin": proofs["bitcoin"], "proof_mismatch_kind": proofs["proof_mismatch_kind"]}


def generate() -> str:
    receipts = {}
    for folder in FOLDERS:
        for path in sorted((HERE/folder).glob("*/expected.json")):
            expected = json.loads(path.read_text(encoding="utf-8"))
            if expected["integrity"] == "intact":
                receipts[f"{folder}/{path.parent.name}"] = render._verdict(rows(expected))
    value = {"sentences": render._VERDICTS, "bitcoin_not_finished": render._NOT_FINISHED, "label": render._LABEL_WORDS,
             "label_signed": render._LABEL_WORDS_SIGNED, "broken": render._BROKEN, "unsupported": render._UNSUPPORTED,
             "receipts": receipts}
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(generate(), encoding="utf-8")
    print(f"wrote {OUT}")
