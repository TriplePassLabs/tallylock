# Receipt check page

This folder is the browser page at `triplepasslabs.com/tallylock/verify/`. It is plain JS modules with no build step. Deploy copies this folder as is, so `sample.tallylock.json` sits next to `index.html` and the page loads it from its own directory.

The page checks a receipt file in the browser: integrity, completeness, the claim, the RFC 3161 timestamp tokens and the OpenTimestamps proofs. These checks make no requests. Bitcoin blocks are checked online only when the reader presses "Check Bitcoin online". The rules are in `docs/PROTOCOL.md` ("Receipt file") and in full in `docs/roadmap/V0.2_STEP1B_PROOFS.md`.

Signed labels (0.2 step 5) are not checked here. A dropped file that is strict JSON with `mediaType` `application/vnd.dev.sigstore.bundle.v0.3+json` gets one fixed block that says so and points to `tallylock label verify`; the page shows no identity, time, subject or other field from it (spec V0.2_STEP5_SIGNED_LABELS.md, Part 5). `label.js` holds the check.

## Modules

Page shell and 1A checks:

- `index.html`: the page, its Content Security Policy and the buttons.
- `verify.css`: the styles for both themes and the 320 px layout.
- `label.js`: recognizes a signed label (step 5, P-1), so the page shows its fixed block instead of a receipt check.
- `ui.js`: page wiring. File text reaches the page only through `textContent`. It holds the sample request and hands the browser `fetch` to `headers.js` for the button.
- `verify.js`: the receipt-file verifier. Integrity stages 1 to 21 in spec order (stage 18 checks outputs), completeness wording, the claim row and the proof rows.
- `strict-json.js`: the strict JSON reader. Byte checks first, then a small parser. `JSON.parse` is never used.
- `protocol.js`: protocol v1 checks: manifest and result schemas, inventory path rules and the records binding.
- `canonical.js`: RFC 8785 canonical form for integer-only JSON.
- `base64.js`: canonical RFC 4648 base64.
- `text.js`: the receipt-file text rule.
- `casefold.js`: Unicode 15.0.0 case folding and unassigned code points. Generated.
- `claim.js`: the claim math, in exact BigInt arithmetic. Since step 2 also the pass rate, cost per finished task and human intervention rate grammars, the ` | ` claim set and its comparison.
- `sha256.js`: SHA-256 through WebCrypto, and the RFC 9162 tree.
- `tamper.js`: "Tamper with it".

Proof checks, added in 1B:

- `der.js`: the DER subset (rules R1 to R10 of spec 2.2).
- `rfc3161.js`: the RFC 3161 token check. Certificates, WebCrypto signatures, the checklist, binding, chain and the 4,000-check signature budget.
- `tsa-roots.js`: the two pinned TSA roots as base64, with their SHA-256 digests. Generated.
- `ots.js`: OpenTimestamps grammar, limits, the framing and evaluation passes, the per-run budget and evaluation.
- `ots-hash.js`: synchronous pure-JS SHA-256, SHA-1, RIPEMD-160 and Keccak-256 for OpenTimestamps evaluation.
- `headers.js`: the online Bitcoin header check. Requests, ranges and acceptance against the difficulty table.
- `difficulty.js`: the bundled Bitcoin difficulty table. Generated.
- `proofs.js`: the time row and the Bitcoin row, their precedence, the report code and the page sentences.

Import checks, added in step 2:

- `imports.js`: the import row. The lock table with each profile's Supports line, the case-results shape, checks I1 to I8 in seq order and `identical_case_results`. The page never runs an importer, so it shows "Not re-derived in this page."

## Generated modules

Do not edit these three by hand. Regenerate them from the repository root:

```sh
node tests/js/gen/make_tsa_roots.mjs          # web/verify/tsa-roots.js from src/tallylock/data/tsa/
node tests/js/gen/make_difficulty.mjs         # web/verify/difficulty.js from src/tallylock/data/difficulty.json
python tests/vectors/make_casefold_table.py   # web/verify/casefold.js (needs Python 3.12)
```

Add `--check` to either Node command to compare the file with the generator without writing. The Node tests do the same check. The page also checks each pinned root's SHA-256 at load. If one differs, the time row says "The page's pinned roots are damaged. Reload the page."

## Size

Budget: 225 KB for all page code and tables (`.js`, `.html` and `.css`), raised from the 200 KB of 1B for the step 2 import row and claim checks. This README and the sample are not served as code and do not count. Measured on this branch: 220,134 bytes (step 5 added 1,223 bytes: `label.js` and the signed-label block). `tests/js/page.test.mjs` fails at 225,000 bytes or more.

## Content Security Policy

```
default-src 'none'; script-src 'self'; style-src 'self'; img-src data:; font-src 'none';
connect-src 'self' https://blockstream.info https://mempool.space; media-src 'none'; object-src 'none';
frame-src 'none'; worker-src 'none'; manifest-src 'none'; base-uri 'none'; form-action 'none'
```

1B changed only `connect-src`. `'self'` is for the sample. The two servers are for the online check.

## What "Check Bitcoin online" sends

Dropping a file and checking it makes no request. "Try a sample" makes one request to the page's own site. Only the "Check Bitcoin online" button talks to other servers.

The button appears when the file passed its checks and its proofs name Bitcoin blocks. Before anything is sent, the page lists the block heights and the most requests it will make. It then asks `https://blockstream.info/api` and `https://mempool.space/api`, one request at a time, for their tip heights and hashes, block hashes at those heights, and block headers. A request path holds only a block height from the proofs, or a block hash the same server returned. No part of your file is sent: no digest, plan ID, file name or file byte. The servers do see your IP address and the heights, and the heights show roughly when the proof was made.

The page sends no cookies and no referrer, and follows no redirect. It stops after 120 seconds. "Stop" cancels the requests and returns the row to its offline state. The check fails at once, sending nothing, when the proofs name more than 16 blocks or need more than 303 headers. When it succeeds, the Bitcoin row ends with "Two public servers agreed on this block. That is not the same as checking the chain yourself."

## The sample

`sample.tallylock.json` is a real receipt from the Receipts Board, not a made-up file. It is plan `de3de50a` (Grace, Granite 4.0 H 350M, on Colony Zero sealed set 4, board subset), written on 2026-12-16 by `tallylock board` from a copy of the live board registry, so it is byte for byte the board's own `receipts/de3de50a.tallylock.json`, with the entry's title and submitter as its label. It holds 5 of the 100 attempts its plan allows.

- Size: 134081 bytes
- SHA256: `428c11448aeaba6902cbca41aa7a544ae8807112f19f96630f00e7dd744e83a9`
- `tallylock verify sample.tallylock.json` reports integrity intact and a matching claim.

The page fetches it only when someone presses "Try a sample". It is data, so it does not count toward the page's 225 KB code budget. To replace it, copy a file from the built board's `receipts/` folder, check it with `tallylock verify FILE`, and update the size and digest above.

"Tamper with it" changes one digit in a copy of the last file checked (the first digit in the first ledger line) and checks the copy. The logic is in `tamper.js`.
