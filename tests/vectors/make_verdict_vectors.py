"""Write display/verdict.json: the words that open the check of a receipt file, for this code and for the page.

Run it after make_receipt_vectors.py and make_claim_vectors.py. What a receipt gets follows from the rows in the expected.json of
its case, so no receipt is checked again here.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
if str(HERE.parent.parent/"src") not in sys.path:
    sys.path.insert(0, str(HERE.parent.parent/"src"))

from tallylock import render  # noqa: E402


OUT = HERE/"display"/"verdict.json"
FOLDERS = ("claims", "receipt-file")


def said(expected: dict, proofs: dict) -> dict:
    """What the rows in the expected.json of a case give: which sentence, and the lines of a file with nothing wrong."""
    report = {"import": {"state": expected.get("import")}, "claim": {"state": expected["claim"]}, "time": proofs["time"],
              "bitcoin": proofs["bitcoin"], "proof_mismatch_kind": proofs["proof_mismatch_kind"]}
    verdict = render._verdict(report)
    return {"says": verdict, **({} if verdict in render._VERDICTS else render._opening(
        expected["attempts_in_file"], expected["max_attempts"], expected["claim"], *render._checked(report)))}


def examples() -> list[dict]:
    """The lines for every kind of file with nothing wrong. seq: the newest run that the signature or the block covers."""
    cases = [(1, allowed, token, block) for allowed in (1, 2) for token in (None, 1) for block in (None, 1)]
    cases += [(2, 2, token, block) for token in (None, 1, 2) for block in (None, 1, 2)]
    cases += [(5, 100, *pair) for pair in ((None, None), (5, None), (None, 5), (5, 5), (5, 4), (4, 5), (3, None), (None, 1), (2, 4),
                                           (4, 2), (3, 3))]
    found = []
    for number, (runs, allowed, token, block) in enumerate(cases):
        # Another month each time, always near midnight: the days are those in UTC.
        month, day = number % 12 + 1, number % 28 + 1
        signed = None if token is None else {"seq": token, "time": f"2026-{month:02}-{day:02}T23:59:59.5Z", "signer": "tsa.example"}
        after = datetime(2026, month, day, 23, 59, 59 if number % 2 else 0, tzinfo=timezone.utc) + timedelta(minutes=number % 2)
        chain = None if block is None else {"seq": block, "height": 900000 + number, "time": int(after.timestamp())}
        claim = "no_claim" if number % 5 == 0 else "match"
        found.append({"runs": runs, "allowed": allowed, "claim": claim, "signed": signed, "block": chain,
                      "lines": render._opening(runs, allowed, claim, signed, chain)})
    return found


def generate() -> str:
    receipts, online = {}, {}
    for folder in FOLDERS:
        for path in sorted((HERE/folder).glob("*/expected.json")):
            expected = json.loads(path.read_text(encoding="utf-8"))
            if expected["integrity"] == "intact":
                name = f"{folder}/{path.parent.name}"
                receipts[name] = said(expected, expected["proofs"])
                if "proofs_online" in expected:
                    online[name] = said(expected, expected["proofs_online"])
    broken = {reason: {"opening": opening, "why": why} for reason, (opening, why) in render._BROKEN.items()}
    value = {"sentences": render._VERDICTS, "bitcoin_not_finished": render._NOT_FINISHED, "label": render._LABEL_WORDS,
             "label_signed": render._LABEL_WORDS_SIGNED, "broken": broken,
             "other_format": dict(zip(("opening", "why"), render._OTHER_FORMAT)), "unsupported": render._UNSUPPORTED,
             "examples": examples(), "receipts": receipts, "receipts_online": online}
    return json.dumps(value, indent=1, ensure_ascii=False) + "\n"


if __name__ == "__main__":
    OUT.write_text(generate(), encoding="utf-8")
    print(f"wrote {OUT}")
