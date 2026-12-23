# Receipt files

A receipt file is one JSON file named `<plan8>.tallylock.json`. It holds a plan, its ledger, each attempt's result and records, and any timestamp proofs. You can check it on its own, without the repository.

```sh
tallylock export PLAN_ID --format receipt
tallylock verify FILE
```

`export` writes `<plan8>.tallylock.json`. With `--with-outputs` it also puts the bytes of every output file in it. `verify` checks the file, and with `--online` also the Bitcoin blocks that its proofs name.

A sample is in this repository at [web/verify/sample.tallylock.json](../web/verify/sample.tallylock.json), and you can download the same file from https://triplepasslabs.com/tallylock/verify/sample.tallylock.json. It is a real entry from the Receipts Board. Use the path of your copy in the commands below. On a terminal, `tallylock verify web/verify/sample.tallylock.json` prints the text below. When the output is piped, it prints the same result as one JSON line instead; add `--human` to get this text:

```text
These 5 runs have not changed since 8 November 2026.
Signed at 2026-11-08 04:16 UTC by www.freetsa.org. The date is that service's word.
This record has room for 100 runs, and 5 are in this file. Later runs may have been left out.
This file does not show who ran this, what really ran, or how many other tries there were.
The claim in this file matches its runs.
5 runs, 5 completed, 0 failed. Best 0.260. Real score 0.246 ± 0.013.
Label supplied by the file, not checked: 'Grace (Granite 4.0 H 350M, Q8_0) on Colony Zero sealed set 4, board subset' from 'TriplePass Labs (Colony Zero founders)'. Title and submitter are the words of whoever made the file, and a change in them would not show here.
Plan de3de50abeb724ad03d772eda72945aa17a3a818af12c84feb49090da27f6150.
This record is number 3 in the folder that it comes from, and a new folder starts at 1.
Time (RFC 3161): Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by www.freetsa.org.
Bitcoin: The OpenTimestamps proofs in this file were not checked, and a change in them would not show here. --online or --chain-cache FILE checks them.
Other output files: committed, bytes not included.
Committed in the plan, not proof it is true: ./eval.sh grace {seed}
```

What each line means:

- **The first line** is the answer in one sentence. "These 5 runs have not changed since 8 November 2026" needs two things: every hash in the file agrees (the plan, attempts 1 to M in order, their results and records), and a time on the newest run was checked. Without a checked time it says "5 runs that fit together, but with no checked time", because a file that somebody rewrote from start to end would look the same. "This file was changed after it was made" and "This file is damaged or not complete" name the first check that failed, such as `edited at attempt 1`. "The recorded runs are intact, but" says what else is wrong, the worst thing first. Exit codes: 0 intact, 2 broken or a proof that does not match its attempt, 3 the claim line does not match, a timestamp is damaged or not genuine, or a requested Bitcoin check found no anchor, 4 unsupported or a proof too large to check.
- **The numbers** are computed from the runs in the file, in the words of `tallylock score`. When the claim says something else, a line says what.
- **The label** is the title and the submitter, as free text. No hash covers them, so anyone who has the file can change them, and the check still passes. A [signed label](SIGNED_LABELS.md) adds a name that can be checked.
- **What the date rests on.** The second line names the service that signed the time, or the Bitcoin block after an online check.
- **Runs that were left out.** A record is one plan with its runs. A file can hold fewer runs than its plan allows, and a shorter file is still valid. The sample holds 5 of 100, so later runs could exist that are not in it, and the third line says so. When a file holds all the runs that its plan allows, the first line says so, as in "All 5 runs of this record are here". So for a result that you publish, let the plan allow exactly the runs that you make: `tallylock run --repeat 5 --max-attempts 5 -- python eval.py`. `export` and `share` tell you when a file has room for more. Runs made outside TallyLock can never be ruled out.
- **What the file does not show.** This line is the same for every file with nothing wrong. A score can be the best of many tries that were made in another folder or without TallyLock, and the file would look the same.
- **Claim.** The claim line is checked field by field against what the file recomputes: best, runs, mean, range, completed, failed, unscored, plan, plan number and ledger.
- **Other records.** One file cannot show how many other records were made. Number 3 means that the folder `.tallylock` held two before this one. Number 1 says little, because a new folder starts at 1.
- **Time (RFC 3161) and Bitcoin.** These are the proof rows, checked on the latest attempt, head M. Without a proof, a file only shows that it agrees with itself, and anyone can build a fresh file that does. A proof on head M shows that attempts 1 to M existed by the time it states. If only an older head K has a proof, the row says that attempts after K have no checked proof in the file. A Bitcoin proof is checked only with `--online` or `--chain-cache FILE`. Without one of them, a changed byte in it can stay unseen. For some hours after a run no Bitcoin block holds the proof yet. Then `--online` gives exit code 3, and one of the first lines says that the proof is not finished yet.
- **Other output files.** Without `--with-outputs`, the file holds only the hashes of the output files, so this line says `committed, bytes not included`. With it, the file also holds their bytes, stdout and stderr included, and `verify` checks each one against its hash. The file must still fit in 16 MiB.

`tallylock verify FILE --online` asks two public servers, blockstream.info and mempool.space, for the Bitcoin block headers at the heights the proofs name. It sends block heights, and block hashes those servers sent back, never any part of the file. It checks each header's proof of work against a difficulty table built into TallyLock and checks that the headers link. Both servers must agree. A positive Bitcoin line then ends with this sentence: "Two public servers agreed on this block. That is not the same as checking the chain yourself." To check against your own node's data instead, use `--chain-cache FILE`.

**What others can read in it.** The names of the cases, the results, the command, the commit, the duration and exit code of each run, the names of your files, the setup and the title stand in the file as plain text. So do the names and thresholds of your DeepEval metrics, when the lock has the profile `deepeval-test-run-v2`. `export` and `share` list what your file holds. Case names need a look: a promptfoo test without a description is named after its variables, and those are often the question itself. What the eval printed, and the files themselves, are only in a file made with `--with-outputs`. That is also the whole results file of your eval tool. For promptfoo it holds every prompt, every answer and your config, with a key if one stands in it.

What it does not prove: who made the file, who ran the evaluation, or that it ran honestly. It cannot rule out runs made outside TallyLock. When the plan allows more runs than the file holds, it cannot rule out runs that were cut off at the end either. The label in the file (title, submitter, links) is shown but not checked.

You can also check a file in your browser at [triplepasslabs.com/tallylock/verify/](https://triplepasslabs.com/tallylock/verify/). The page does not send your file anywhere. Press **Choose a file**, drop the file on the page, or press **Try a sample** to load the sample above from the same site. The page also takes the `.zip` that GitHub gives you for the files of a check, and opens the one receipt in it. For a receipt in a public repository on GitHub, paste the address of the file. It needs the full commit in it: open the file there, choose **Copy permalink** in its menu, and paste that.

The answer stands first, in the same words that `verify` uses. Below it stand the number, what the maker says it is, and what the file does not show. **Every detail** opens the rest: integrity, completeness, the claim, the times, the whole setup and each run. Press **Tamper with it** to see that a change does not go unseen: the page changes one digit in a copy, checks the copy again, and the answer is "This file was changed after it was made."

The page checks the timestamp proofs on its own, with no requests. The time row shows when the latest attempt was signed and by which service, and the Bitcoin row names the blocks the proofs point to. To check those blocks, press **Check Bitcoin online**. Before it sends anything, the page lists the block heights it will ask about. It sends only block heights, and block hashes those servers sent back, to blockstream.info and mempool.space. It never sends any part of your file. Those servers see your IP address and the heights. When the check passes, the Bitcoin row says: "Two public servers agreed on this block. That is not the same as checking the chain yourself." Every entry on the Receipts Board links to its receipt file, and opens it on this page.

## Receipts for any output files

TallyLock can also freeze a plan and ordinary output files into a standalone receipt that verifies offline:

```sh
tallylock init --out manifest.json --name "My evaluation"
tallylock pre-register manifest.json --receipt receipt
mkdir outputs
printf 'ordinary external output\n' > outputs/result.txt
tallylock seal receipt --artifacts outputs
tallylock verify receipt
```

Run your evaluation yourself and pass its output directory to `seal`. TallyLock never launches a model or runs a scorer named in a receipt. Anchoring is explicit: `tallylock anchor receipt`, then `tallylock upgrade receipt` as calendars confirm. Plain `verify` checks integrity offline and reports the timestamp as not checked. Add `--online` to check it against public block headers, or `--policy anchored --chain-cache FILE` to check against your own node's data. See [generic integration](INTEGRATION.md) for score and trace options, reports and recovery.
