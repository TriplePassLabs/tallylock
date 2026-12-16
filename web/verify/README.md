# Receipt check page

This folder is the browser page at `triplepasslabs.com/tallylock/verify/`. It is plain JS modules with no build step. Deploy copies this folder as is, so `sample.tallylock.json` sits next to `index.html` and the page loads it from its own directory.

## The sample

`sample.tallylock.json` is a real receipt from the Receipts Board, not a made-up file. It is plan `de3de50a` (Grace, Granite 4.0 H 350M, on Colony Zero sealed set 4, board subset), written on 2026-12-16 by `tallylock board` from a copy of the live board registry, so it is byte for byte the board's own `receipts/de3de50a.tallylock.json`, with the entry's title and submitter as its label. It holds 5 of the 100 attempts its plan allows.

- Size: 134081 bytes
- SHA256: `428c11448aeaba6902cbca41aa7a544ae8807112f19f96630f00e7dd744e83a9`
- `tallylock verify sample.tallylock.json` reports integrity intact and a matching claim.

The page fetches it only when someone presses "Try a sample". It is data, so it does not count toward the page's 150 KB code budget. To replace it, copy a file from the built board's `receipts/` folder, check it with `tallylock verify FILE`, and update the size and digest above.

"Tamper with it" changes one digit in a copy of the last file checked (the first digit in the first ledger line) and checks the copy. The logic is in `tamper.js`.
