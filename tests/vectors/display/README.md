# Text from a file, as a reader sees it (0.3)

`invisible.json` holds the characters that are never shown as they are, because a reader sees nothing, or sees text in another order. `escape` lists them as ranges of code points in hex, both ends included. Everything else is shown unchanged.

The list is the text rule of `docs/PROTOCOL.md` (controls, format characters, spaces other than U+0020, surrogates), every `Default_Ignorable_Code_Point` of Unicode, and the blank Braille pattern U+2800. It is fixed and does not depend on a Unicode version. It says how text is shown. It does not change which text a file may hold.

Each character is shown as `\u{` + its code point in upper case hex, at least 4 digits + `}`. `examples` has pairs. A place that needs other escapes too, such as Markdown, applies them after this one, and may write the escape in its own form, but the set of characters is this one.

## A file that is no receipt file

`no-receipt.json` holds small files that fail the check with `malformed`. `receipt_file` says whether such a file is a damaged receipt file: it holds the text `tallylock.receipt-file.v1`, or it is a strict JSON object with the fields `plan`, `ledger` and `attempts`. Every other one is no receipt file at all, and then `tallylock verify FILE`, `gate`, `compare --claims` and the page say `sentence` and `writes_one` in place of the words about a broken receipt. The codes stay. This file is written by hand.

## The first line of a receipt check

`verdict.json` holds the words that open the check of a receipt file, in `tallylock verify FILE` and on the page. It is written by `tests/vectors/make_verdict_vectors.py`.

- `sentences`: the eight sentences for a file whose recorded runs are intact.
- `bitcoin_not_finished`: the second sentence after an online Bitcoin check, when the first one names no problem (`good` or `no_claim`) and the proof of the newest attempt is still `pending` or has too few confirmations.
- `label`: what stands beside the title and the submitter. `label_signed` stands there instead when a signed label was checked against the file, because the signature covers the whole file.
- `receipts`: which of them each intact receipt file of `tests/vectors/receipt-file` and `tests/vectors/claims` gets, when it is checked offline, with the test roots in its folder if there are any. `export` is missing here, because it needs `--reimport`: `claims/reimport-cases-jsonl-differs` gets it then.
- `broken` and `unsupported`: the reason in words, for each reason code of a file that is not intact.

The order in which the sentences are chosen is in `docs/PROTOCOL.md`, "The first line".
