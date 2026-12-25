# Receipt check page

This folder is the browser page at `triplepasslabs.com/tallylock/verify/`. It is plain JS modules with no build step. Deploy copies this folder as is, so `sample.tallylock.json` sits next to `index.html` and the page loads it from its own directory.

The page checks a receipt file in the browser: integrity, completeness, the claim, the RFC 3161 timestamp tokens and the OpenTimestamps proofs. These checks make no requests. Bitcoin blocks are checked online only when the reader presses "Check Bitcoin online". The rules are in `docs/PROTOCOL.md` ("Receipt file") and in full in `docs/roadmap/V0.2_STEP1B_PROOFS.md`.

Since 0.3 the page also compares two receipts, opens a receipt from a share link, reads the exports of three import profiles again, works on phones and works offline. The rules are in `docs/roadmap/V0.3_FLAGSHIP.md` (Parts 1, 3 and 4B) and `docs/roadmap/V0.3_IMPORT_PROFILES.md`.

Signed labels (0.2 step 5) are not checked here. A dropped file that is strict JSON with `mediaType` `application/vnd.dev.sigstore.bundle.v0.3+json` gets one fixed block that says so and points to `tallylock label verify`; the page shows no identity, time, subject or other field from it (spec V0.2_STEP5_SIGNED_LABELS.md, Part 5). `label.js` holds the check.

## Modules

Page shell and 1A checks:

- `index.html`: the page, its Content Security Policy and the buttons. The two links at the top lead back to the site. They are whole addresses, because the saved copy and a downloaded one stand somewhere else. The installed app does not show them, because it has no Back button.
- `verify.css`: the styles, from 320 px up, with safe areas, text that follows the system size on phones, and touch targets of at least 44 px. The page is dark for everyone, like the rest of the site. It is light on paper, and for a reader whose system asks for light with more contrast.
- `label.js`: recognizes a signed label (step 5, P-1), so the page shows its fixed block instead of a receipt check.
- `ui.js`: page wiring. File text reaches the page only through `textContent`. It holds the sample request and hands the browser `fetch` to `headers.js` for the button.
- `verify.js`: the receipt-file verifier. Integrity stages 1 to 21 in spec order (stage 18 checks outputs), completeness wording, the claim row and the proof rows.
- `strict-json.js`: the strict JSON reader. Byte checks first, then a small parser. `JSON.parse` is never used.
- `protocol.js`: protocol v1 checks: manifest and result schemas, inventory path rules and the records binding.
- `canonical.js`: RFC 8785 canonical form for integer-only JSON.
- `base64.js`: canonical RFC 4648 base64.
- `text.js`: the receipt-file text rule.
- `casefold.js`: Unicode 15.0.0 case folding and unassigned code points, packed as steps, with a check sum over both tables. Generated.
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

- `imports.js`: the import row. The lock table with each profile's Supports line, the case-results shape, checks I1 to I8 in seq order and `identical_case_results`.

Added in 0.3:

- `reimport.js`: reads the exports of `cases-jsonl-v1`, `inspect-log-v1`, `promptfoo-results-v1` and `deepeval-test-run-v2` again and compares the result with the committed case results, byte for byte. It is written from the profile documents, apart from the Python importers, so the two check each other. For the five profiles of 0.2 the page still says "Not re-derived in this page".
- `noise.js`: the noise rule, and which two receipts can be compared. Exact BigInt integers and fractions only, written from the spec apart from `src/tallylock/noise.py`.
- `words.js`: the answer about a receipt (its first line and the lines below it), the number, and the sentences of a comparison. The first lines are those of `tallylock verify`, in `tests/vectors/display/verdict.json`.
- `share.js`: the share link grammar, the other links that the link field takes, and the requests it allows.
- `zip.js`: finds the one receipt in a `.zip` and unpacks it.
- `check.js`, `worker.js`, `jobs.js`: a check runs in a web worker, so the page stays usable while it reads a large file. When a worker does not start within 4 seconds, or says nothing for 20 seconds while a job waits, the same code runs in the page.
- `sw.js`: the service worker that keeps the offline copy. Partly generated.
- `version.js`: asks every module for the stamp of this page, so that files of two versions never run together. Generated.
- `manifest.webmanifest`, `icon-192.png`, `icon-512.png`, `apple-touch-icon.png`: for "Add to Home Screen".

## Generated modules

Do not edit the tables, `version.js` and the icons by hand, or the block between the two "Generated" lines of `sw.js`, or a stamp such as `P_1a2b3c4d`. Regenerate them from the repository root:

| Command | What it writes |
|---|---|
| `node tests/js/gen/make_tsa_roots.mjs` | `tsa-roots.js`, from `src/tallylock/data/tsa/` |
| `node tests/js/gen/make_difficulty.mjs` | `difficulty.js`, from `src/tallylock/data/difficulty.json` |
| `python tests/vectors/make_casefold_table.py` | `casefold.js` (needs Python 3.12) |
| `node tests/js/gen/make_icons.mjs` | the three icons |
| `node tests/js/gen/make_sw.mjs` | the stamps, `version.js`, and the version, policy and file digests in `sw.js` |

**After any change to a file in this folder, run `make_sw.mjs`, last of all.** The Node tests fail until you do, and a stale list would leave readers without an offline copy. It also changes one line in every other module, so two branches that both changed the page always conflict there. Take either side of those lines and run it again.

Add `--check` to any of the Node commands to compare the file with the generator without writing. The Node tests do the same check. The page also checks each pinned root's SHA-256 at load. If one differs, the time row says "The page's pinned roots are damaged. Reload the page." With a wrong number in the tables of `casefold.js` the page does not start at all, because it could then accept a file that the rules refuse.

## Size

Budget: 375 KB for everything the page serves except the sample: `.js`, `.html`, `.css`, the manifest and the icons. This README does not count. It was 220 KB in 0.2.0, 320 KB until 0.3.4, 352 KB in 0.3.5, 364 KB in 0.3.6, 372 KB in 0.3.7 and 373 KB in 0.3.8. The last three came in 0.3.10 and 0.3.11, mostly with share links that GitHub refuses. Measured on this branch: 374,996 bytes. `tests/js/page.test.mjs` fails at the budget.

The largest files are the sentences (`words.js`, 52 KB), the view (`ui.js`, 37 KB), the noise rule (`noise.js`, 33 KB), the readers of three profiles (`reimport.js`, 29 KB) and the checks (`verify.js`, 23 KB). Nothing is minified, because people should be able to read a checker. The server sends the files compressed.

## Content Security Policy

`index.html` holds this policy. `sw.js` repeats it on the pages it serves, with `frame-ancestors 'none'` and the site's own `Cross-Origin-Opener-Policy` and `Permissions-Policy`. When the site changes one of those, change it in `sw.js` too:

```
default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'none';
connect-src 'self' https://blockstream.info https://mempool.space https://api.github.com https://raw.githubusercontent.com;
media-src 'none'; object-src 'none'; frame-src 'none'; worker-src 'self'; manifest-src 'self';
base-uri 'none'; form-action 'none'
```

A browser applies this policy and the one in the server's header together, so the header must allow the same things. **The site must change before this version is deployed.** The block for `/tallylock/verify/*` in the site's `_headers` needs `raw.githubusercontent.com` and `api.github.com` in `connect-src`, and `'self'` in `img-src`, `worker-src` and `manifest-src`:

```
/tallylock/verify/*
  ! Content-Security-Policy
  Content-Security-Policy: default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; font-src 'none'; connect-src 'self' https://blockstream.info https://mempool.space https://api.github.com https://raw.githubusercontent.com; media-src 'none'; object-src 'none'; frame-src 'none'; worker-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'
  Cache-Control: private, no-cache, no-transform
```

Keep the other headers of that block as they are. The page loads no `data:` address, so `img-src` no longer allows any. `no-transform` matters: a changed byte fails the digest check of the offline copy. `private` matters too: without it, an edge cache such as Cloudflare's may keep the scripts and give them a lifetime of its own, and then a returning visitor gets old ones. With the old header the page still checks files, but share links, the worker, the icons and the offline copy do not work.

## What a share link sends

`https://triplepasslabs.com/tallylock/verify/#gh=OWNER/REPO/COMMIT/PATH` opens one receipt from a public GitHub repository. `#gh=CANDIDATE&base=BASELINE` opens two and compares them.

- The part after `#` is never sent to the page's own server.
- The page makes one GET request for each file, to `https://raw.githubusercontent.com/OWNER/REPO/COMMIT/PATH`, with no cookies and no referrer, and follows no redirect. GitHub sees your IP address and which file you opened.
- When that host answers with 429 or a 5xx status, or not within 4 seconds, the page asks GitHub's API for the same file at the same commit, once: `https://api.github.com/repos/OWNER/REPO/contents/PATH?ref=COMMIT`. On 25 December 2026 the file host refused Firefox, and Safari in an iPad simulator, every file that was not in its cache, after ten seconds. The API gives 60 files an hour to one IP address. When it does not have the file either, the page says that it waits and asks the file host again, after 2 and after 6 seconds, and no more. "Stop" cancels it, also in a pause.
- COMMIT must be a full commit hash, so the file behind a link cannot change. Nothing in a link is decoded: a link with a percent sign, a space or any other character outside the grammar in `share.js` is refused before any request.
- The page says "Loaded from GitHub, addressed through OWNER/REPO. This does not show that OWNER published it.", because GitHub serves a commit of a fork under the name of the original repository.
- A file from a link gets the same checks and the same size limit as a dropped file.

The link field also takes the address of a file on GitHub (`/blob/`, `/raw/` or `raw.githubusercontent.com`) with a full commit, and makes a share link of it. For an address with a branch, a tag or a short commit it loads nothing and says how to get the permanent link. What was wrong with a link from the field stands right below the field, in the warning colour. The address of a receipt on our Receipts Board is loaded from this site itself.

## What stands where

The first two screens of a phone hold the answer for somebody who never installed anything:

1. The first line, and below it who says the time, what may be missing, and what no file shows. Good news has no colour: a stranger took a blue first line for a seal, and read "the score is proven". Red is for a file that was changed and for "worse", and the warning colour is for what may be missing.
2. The number, "as the eval reported it", with the spread and each run. For a plan with a lock it is the pass rate in percent, and with fewer than 30 cases the page says how much one case weighs. A score that was recorded as counts, such as 107/400, is given in percent too.
3. What it is: the title and the submitter as a quote of the maker, because no hash covers them, and the model and the test set from the plan or its setup, which hold since the first run. A field that nobody filled is not shown.
4. What else the file does not show.

"Tamper with it" changes one byte in a copy and checks that. The first line then says that the reader changed a copy and that the page noticed. Below it stands what the page could not notice, and a button shows the original again. It works only on a file that fits together.

Everything else is in one closed part, "Every detail". When a link opened the page, the result stands first and the form below it. The page moves the parts themselves and not only their look, so a screen reader and the Tab key follow the same order.

## A .zip

GitHub hands out the files of a check as a `.zip`. The page opens one that holds exactly one file whose name ends with `.tallylock.json`, stored or deflated, through the browser's own `DecompressionStream`. With none or with several it says so. It takes names and sizes only from the central directory, refuses a receipt over 16 MB before it unpacks it, stops when more comes out than the directory says, and checks the CRC-32. So a damaged download is called that, and not a changed receipt. The page names the file that it opened and says how many others there are. It opens none of them.

## Comparing two receipts

The comparison needs two valid receipts with the same lock (the tolerance may differ; the baseline's counts). The candidate's lock may also have new cases. The page says how many there are and how often they passed, leaves them out, and compares the baseline's cases. When both locks carry a digest of the test data and the two differ, it adds that it cannot see whether the old cases are still the same. It shows better, worse, no clear change or not enough runs. When a side has no results, too few because runs failed, or errors and missing results in half of them or more, the title says that in place of an answer. A warning below it says more, and for failed runs it gives the reasons on record in the words of the gate (`tests/vectors/display/failures.json`). The name of a results file stays out of them, because it is text of the file. Such a side leaves nothing to compare, or too little, so there the page says nothing about claims and cases. Rates are in percent and their differences in points, chances are times in 100, 1,000 or 10,000, always rounded to the careful side, and what a person typed as a tolerance stands as typed. The two sides are "before" and "now" in the sentences, and baseline and candidate where a file is meant. It says how many broken cases it would have noticed, and which drop can look like noise when it is spread over many cases, with these runs and with four times as many. Below the title it names its two files: the commit, the day of a checked signature on the newest run, and then the maker's title as a quote. When the one shown as now was signed earlier, it says that as a fact, because a baseline may well be recorded again later. When a tenth of a side's results or more are errors, when the two plans recorded different dataset files, or when the DeepEval metrics that decide are not the same or not on record, the title says so ("Better, but the file with the test cases differs"), and a warning below it says why. Fewer errors get a line further down, and so does a comparison in which nobody recorded a dataset file. When a record has room for more runs than its file holds, a line under the title says so, because the last ones can be cut off where that helps one side. It names the cases that broke, that were fixed, that passed less or more often, and last, with 3 or more runs on each side, those that passed none of the runs on either. It says so when none broke. A case that no run of a side has a result for counts as failed there, but nobody ran it. When only the candidate lacks it, the page says so beside its name, and asks once whether such cases were taken out of the eval. The question also says to check first whether anything else got worse, because a new lock would hide it. When only the baseline lacks it, it has a list of its own beside the fixed cases, and so do cases that gave only errors or no result there. A case that neither side ran explains nothing, so the page does not mention it. The rule and its numbers are those of `tallylock compare --claims`, and the cases that moved are those of the pull request comment. The page has no options: the smallest loss to notice is the default, 10% of the cases, rounded up to a whole case.

What the page leaves out: plain scores without a lock (Part 2.1; the page says so and names the `tallylock gate` command that compares them), the worst single run, the p of a cost, and which rise of a cost would look like noise. Its largest comparison depends on the browser. Safari and Firefox hold whole numbers of up to 2^20 bits, so with 10,000 cases and more than about 50 runs a side they say that they could not finish the comparison, and give no answer.

## Files of two versions

A checker made of files from two versions could give a wrong verdict. A browser can end up with such a mix when it kept some files from an earlier visit, or when a new version goes online while the page loads. So every version has a stamp, a name such as `P_1a2b3c4d`:

1. Every module exports the stamp, and `version.js` asks each of them for it. When one file comes from another version, that name is missing. A browser then runs none of the modules (see "When the page does not start").
2. `index.html` carries the stamp too. When it is not the one of the code, the page says "This page got files from two versions, so it checks nothing. Reload the page."
3. The worker sends its stamp first. When it is another one, the page checks the file itself.

`make_sw.mjs` makes the stamp from the contents of all code files except `verify.css`, with the stamps left out. The style sheet cannot change a verdict, so a new look leaves every module as it was.

## When the page does not start

No code runs when a module is missing, cannot be read or comes from another version, or when a number in the Unicode tables is wrong. Then the reader sees what `index.html` and the style sheet hold:

- Every button and field is off. `ui.js` turns them on once it runs. Firefox would give a button of a reloaded page the state that it had before, so they all have `autocomplete="off"`.
- The status line says "The code of this page has not started. If this line stays, reload the page."
- After five seconds a box at the top says the same and names the possible reasons. On a slow line it goes away when the code starts.
- Without JavaScript a `noscript` line at the top says that the page needs it, and names `tallylock verify`. The other two lines stay away then.

## The offline copy

On the first visit the browser saves the page's files. After that the page opens without a network, also from the Home Screen. A checker made of files from two versions could give a wrong verdict, so the copy follows four rules:

1. With a network, the service worker answers nothing.
2. Without one, a visit goes to `saved/VERSION/`, and only the saved copy answers there. The page then says that it is the saved copy and which version.
3. The copy is saved only when every file has the SHA-256 listed in `sw.js`. A half-finished update leaves the old copy in place.
4. Each file is checked against the list again when it is served. A changed or missing file gives an error, not a checker.

Nothing here may hold up the page, so every step has a time limit, and a step past it counts as failed:

| Step | Limit | Then |
|---|---|---|
| Saving the files | 60 seconds in all, one file at a time | nothing is saved; the next visit tries again |
| The server's answer to a visit | 20 seconds | the saved copy |
| The question whether a network is back | 5 seconds | the saved copy |
| Reading the cache | 10 seconds | an error page |
| Deleting an old copy | 10 seconds | the worker starts anyway |

Files are saved one at a time because a browser opens only about six connections to a server over HTTP/1.1. Thirty stuck requests at once would leave none for the page. The page never waits for the save: it registers the worker and goes on. Where a browser has static routes (Chromium, Safari 27), page files do not pass through the worker at all, and a visit takes the network's answer if it comes first.

On an iPhone or iPad the save can take long or stop half way, above all right after a start. Safari runs a service worker in a process of its own. It starts that process with background priority, and WebKit's log says that it suspends it while no page of the site is in use. In one recorded start of the iOS 27.2 Simulator the process needed 21 seconds before it ran the first line of `sw.js`, and then saved everything in 0.1 seconds. In another it came up after 18 seconds, and WebKit made the worker but never sent it the install event. Then no line of `sw.js` runs, not even its time limits, and four visits in two minutes did not bring a copy. No code here can prevent either, and the page waits for neither: between those visits its checks and comparisons gave the right answers as fast as before.

VERSION is the start of the SHA-256 of that list. Receipts, the sample and anything from other sites are never saved. The copy cannot be fresher than the last visit with a network.

## What "Check Bitcoin online" sends

Dropping a file and checking it makes no request. "Try a sample" makes one request to the page's own site. Only the "Check Bitcoin online" button talks to other servers.

The button appears when the file passed its checks and its proofs name Bitcoin blocks. Before anything is sent, the page lists the block heights and the most requests it will make. It then asks `https://blockstream.info/api` and `https://mempool.space/api`, one request at a time, for their tip heights and hashes, block hashes at those heights, and block headers. A request path holds only a block height from the proofs, or a block hash the same server returned. No part of your file is sent: no digest, plan ID, file name or file byte. The servers do see your IP address and the heights, and the heights show roughly when the proof was made.

The page sends no cookies and no referrer, and follows no redirect. It stops after 120 seconds. "Stop" cancels the requests and returns the row to its offline state. When a block contradicts a proof, the heading at the top changes too, and the file leaves the comparison below. One check asks for at most 16 blocks and 303 headers. It takes the newest proofs that fit, and says how many older ones it left out. When the newest proof that names a block does not fit alone, the check fails at once and sends nothing. When it succeeds, the Bitcoin row ends with "Two public servers agreed on this block. That is not the same as checking the chain yourself." When the proof of the newest run is still waiting for a block, or for more blocks on top of its own, the row says that this is normal for some hours after a run.

## The sample

`sample.tallylock.json` is a real receipt from the Receipts Board, not a made-up file. It is plan `de3de50a` (Grace, Granite 4.0 H 350M, on Colony Zero sealed set 4, board subset), written on 2026-12-16 by `tallylock board` from a copy of the live board registry, so it is byte for byte the board's own `receipts/de3de50a.tallylock.json`, with the entry's title and submitter as its label. It holds 5 of the 100 attempts its plan allows.

- Size: 134081 bytes
- SHA256: `428c11448aeaba6902cbca41aa7a544ae8807112f19f96630f00e7dd744e83a9`
- `tallylock verify sample.tallylock.json` reports integrity intact and a matching claim.

The page fetches it only when someone presses "Try a sample". It is data, so it does not count toward the page's size budget. To replace it, copy a file from the built board's `receipts/` folder, check it with `tallylock verify FILE`, and update the size and digest above.

"Tamper with it" changes one digit in a copy of the last file checked (the first digit in the first ledger line) and checks the copy. The logic is in `tamper.js`.

## Tests

| Command | What it tests |
|---|---|
| `node --test tests/js/*.test.mjs` | Every rule and vector, no browser |
| `node tests/js/browser/engines.mjs OUT [chromium\|firefox\|webkit]` | Playwright: verdicts, layouts, links, offline |
| `node tests/js/browser/ios.mjs OUT UDID...` | Mobile Safari in the iOS Simulator, without a window |
| `node tests/js/browser/touch.mjs OUT iPhone iPad` | Taps and the file field there, through safaridriver |

The browser tests serve the page from 127.0.0.1 with the headers above. Every shared receipt must give the same verdict there as in Node. They write screenshots to OUT. Look at them: a test finds text that is cut off, but not a page that looks wrong.

## Build notes

Choices where the spec was silent, for 0.3:

1. A share link outside the grammar is refused, never repaired. The paste field takes a share link of this page or its part from `#` on, nothing else.
2. Text pasted as a receipt is checked and never put in the link field or the address.
3. The saved copy has its own address, `saved/VERSION/`, so a page never mixes its files with those of the network.
4. A baseline with fewer than 3 usable cost runs is "not enough runs", also when the candidate's cost is a lower bound. N-7 names an exception for the candidate only.
5. A baseline that cost nothing has no share to measure, so the power floor of N-8a is skipped for it, as in the shared vectors.
6. A candidate run whose first export file is also in the baseline is named, because the gate blocks it (0.2, G-14).
7. A file whose case results do not follow from its own export keeps the exit code of `tallylock verify`, but its headline is red and it cannot be compared.
8. N-8b needs a drop over the tolerance, and the power floor of N-8a comes first.
9. "Better overall, but N cases broke" is said when test B is significant. Otherwise the headline says better, and the list calls the cases possibly broken. When none of these cases has a result in any candidate run, it says "but N cases have no result". When some of them gave errors and none gave an answer, it says "but N cases gave only errors or no result".
10. The better test of A-6 swaps the sides as a whole, so there the run guard may leave out up to half of the baseline's runs, the lowest ones.
11. Text from a file shows invisible characters as `\u{...}`. The list is `tests/vectors/display/invisible.json`.
12. A file decides how long its lists are, and a browser stands still over very many rows. The page shows the first 200 fields, attempts and lines, 50 numbers in a sentence and 20 copied runs, each with the number of the rest.
13. Text from a file stands in a `<bdi>` element, so that letters written from right to left cannot move the digits and words beside it. Copied text holds no extra characters.
14. The comparison has the same headline as the summary of `tallylock gate`, and behind it what speaks against the answer. The rows below it say which claim it is about. When a side has no results, too few, or errors and missing ones in half of them or more, there are no rows and no lists of cases, as in `tallylock compare --claims`: "Better" would help nobody below "Every case ended in an error in all 5 runs before".
15. When an online check contradicts a proof, the heading changes with the rows, and the file leaves the comparison. When only a server fails, the heading stays, because that says nothing about the file.
16. The label stands right under the claim, with the words that nobody checked it. No hash covers it, so the heading stays the same when somebody changes the title or the submitter.
17. A lock, a results file or a web page is no broken receipt. The page calls it no receipt file, in the color of a warning, and names the command that writes one. Which files these are is in `tests/vectors/display/no-receipt.json`, and `tallylock verify` has the same rule.
18. The words of others in a sentence of the page stand between `“` and `”` and are slanted. Each quotation mark in them is shown as one `'`, so nothing looks like the end of the quote. The list is `tests/vectors/display/quotation-marks.json`. Under "Every detail" the same words stand as they are, with nothing behind them.
