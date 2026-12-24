# Text from a file, as a reader sees it (0.3)

`invisible.json` holds the characters that are never shown as they are, because a reader sees nothing, or sees text in another order. `escape` lists them as ranges of code points in hex, both ends included. Everything else is shown unchanged.

The list is the text rule of `docs/PROTOCOL.md` (controls, format characters, spaces other than U+0020, surrogates), every `Default_Ignorable_Code_Point` of Unicode, and the blank Braille pattern U+2800. It is fixed and does not depend on a Unicode version. It says how text is shown. It does not change which text a file may hold.

Each character is shown as `\u{` + its code point in upper case hex, at least 4 digits + `}`. `examples` has pairs. A place that needs other escapes too, such as Markdown, applies them after this one, and may write the escape in its own form, but the set of characters is this one.

## Quotation marks

`quotation-marks.json` holds the characters that can look like the end of a quote. `marks` lists them as ranges of code points in hex, both ends included: straight and curly marks, primes, accents and the like. The backtick is not one of them, and neither are guillemets and the corner brackets of Japanese, which nobody takes for the end of `“`, nor the voiced sound mark of half-width Japanese (U+FF9E), which is part of words. The list is fixed and does not depend on a Unicode version.

The page and the board put the words of others between `“` and `”`. In such a text each run of these characters is shown as one `'`, and everything else as it is, so that the quote ends where the text ends. `examples` has pairs. The full text of a title stands under "Every detail" on the page, unchanged.

## A file that is no receipt file

`no-receipt.json` holds small files that fail the check with `malformed`. `receipt_file` says whether such a file is a damaged receipt file: it holds the text `tallylock.receipt-file.v1`, or it is a strict JSON object with the fields `plan`, `ledger` and `attempts`. Every other one is no receipt file at all, and then `tallylock verify FILE`, `gate`, `compare --claims` and the page say `sentence` and `writes_one` in place of the words about a broken receipt. The codes stay. This file is written by hand.

## The first line of a receipt check

`verdict.json` holds the words that open the check of a receipt file, in `tallylock verify FILE` and on the page. It is written by `tests/vectors/make_verdict_vectors.py`.

- `sentences`: the six first lines for a file whose recorded runs are intact and where something else is wrong.
- `examples`: the first line and the lines right below it for a file with nothing wrong, for every combination that changes a word. `runs` are in the file and `allowed` by its plan. `signed` and `block` are the timestamp and the Bitcoin block that count, each with the newest run that it covers (`seq`), or null. In `lines`, `first` is the first line, `time` and `block` say what the date rests on, `left_out` is there only when the plan allows more runs, `limits` is the same for every file, and `claim` is the last one. They stand in this order.
- `bitcoin_not_finished`: one more line after `time` and `block`. It is there after an online Bitcoin check, when nothing is wrong and the proof of the newest attempt is still `pending` or has too few confirmations.
- `label`: what stands beside the title and the submitter. `label_signed` stands there instead when a signed label was checked against the file, because the signature covers the whole file.
- `receipts`: what each intact receipt file of `tests/vectors/receipt-file` and `tests/vectors/claims` gets, when it is checked offline, with the test roots in its folder if there are any. `says` is a key of `sentences`, or `good` or `no_claim` with the lines as in `examples`. `export` is missing here, because it needs `--reimport`: `claims/reimport-cases-jsonl-differs` gets it then. `receipts_online` has the same for the cases with recorded answers of the block servers.
- `broken`: for each reason code of a file that is broken, the `opening` and the reason in words (`why`). `other_format` takes the place of both when the field that failed is a `format`.
- `unsupported`: the reason in words, for each reason code of a file that this version cannot check.

The order in which the sentences are chosen is in `docs/PROTOCOL.md`, "The first line".

`full-plan.tallylock.json` is a real receipt of a toy eval, recorded with `tallylock run --repeat 5 --max-attempts 5` and signed by two public timestamp services. It is the only one here that has all of it: a lock, every run that its record has room for, and a checked time on the newest one. So its first line can say that all runs are here and since when they have not changed.

## Why runs gave no results

`failures.json` holds what `tallylock gate`, `compare --claims`, `score` and the page say about runs that gave no results, as far as the record knows the reason. It is written by `tests/vectors/make_failure_vectors.py`. Each case has the runs of one side:

- `lock`: whether the plan has one. Without a lock a finished run needs a score.
- `runs`: `outcome` and `exit_code` of the ledger line, `reason` of the result, `scored`, and `files`, the names of the results files as the run was asked for them.
- `when`: the word behind the runs, such as `before`, or null.
- `says`: one sentence for each reason, the most frequent one first. From the fourth on they are put together. The name of a results file is left out here. A reader who shows it puts it behind "the results file", but only when all runs of that reason have the same one.
