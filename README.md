# TallyLock

**Lock the plan. Tally every run. See the real score.**

When someone shares an AI evaluation result, readers ask three things. How many tries did it take? Is the difference just noise? Is it comparable to the other numbers? TallyLock records every attempt, including failures, and answers all three in one claim line that anyone can recheck:

```text
0.742 best of 14 runs; adjusted 0.712 ± 0.011 (95% CI, 12 completed, 2 failed); plan 3f2a9c1d (1 of 3 in repo); ledger 9b1e04aa; tallylock check
```

Free and open source (Apache-2.0). Built by [TriplePass Labs](https://triplepasslabs.com/tallylock/). Created and maintained by [Christopher Ayers](https://github.com/BrianBoitano).

[Product page](https://triplepasslabs.com/tallylock/) · [PyPI](https://pypi.org/project/tallylock/) · [Releases](https://github.com/TriplePassLabs/tallylock/releases) · [GitHub organization](https://github.com/TriplePassLabs)

## Install

```sh
pipx install tallylock        # or: uv tool install tallylock
tallylock --version
```

Version `0.2.0a2` is an alpha for Linux with Python 3.11 through 3.14, published with trusted publishing and signed provenance. On Windows, use WSL or a Linux container: commands that write files need Linux, and `tallylock doctor` says so. For offline installs from a reviewed wheel or source checkout, see the [quickstart](docs/QUICKSTART.md). On Ubuntu or Debian, a plain venv needs the matching venv package, for example `python3.12-venv`.

## Record every run

Run it inside a git repository. Your eval prints a line such as `tallylock: score=0.74` so TallyLock can read the score.

```sh
tallylock run --repeat 5 -- python eval.py --seed {seed}   # records every attempt, failures included
tallylock score                                            # best score, real score with its 95% interval, claim line
tallylock check "<claim line>"                             # anyone recomputes it from the ledger
```

The first run locks the plan: the commit, the command and the config files. Changing any of them starts a new plan, and the old one stays visible. The ledger lives in `.tallylock/`. Commit it when you want others to check your claim. `run` exits with your command's own exit code, so a failing eval still fails your CI.

Each ledger update gets an instant RFC 3161 timestamp from two public services and a Bitcoin timestamp through OpenTimestamps a few hours later. `tallylock refresh` finishes pending proofs. See [the quickstart](docs/QUICKSTART.md#record-every-run-and-get-the-real-score) and [the method](docs/METHODS.md).

## More commands

- `tallylock compare A B` says whether two results used the same dataset, harness, prompt and decoding settings, and whether the gap is just noise. It never ranks across a mismatch.
- `tallylock verify RECEIPT --online` and `tallylock check --online` check Bitcoin timestamps without running a node. The block and the blocks after it are checked against Bitcoin's real difficulty, and two public services must agree.
- `tallylock export`, `registry` and `board` publish a static Receipts Board where every entry is rechecked.
- `tallylock adapters import` reads Inspect AI logs and proofbundle files. `tallylock export --format intoto` writes statements cosign can sign.
- `tallylock capabilities --json` and `tallylock agent-guide` let AI assistants drive the CLI safely.

Output is plain language on a terminal and one JSON object per line when piped. Force either with `--human` or `--json`. Exit codes: 0 success, 2 invalid input, 3 insufficient evidence, 4 unsupported evidence, 5 operational failure, 130 interrupted. See [how it compares](docs/COMPARISON.md) to other tools and the [receipt request](docs/RECEIPT_REQUEST.md) paragraph for reviewers.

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

Run your evaluation yourself and pass its output directory to `seal`. TallyLock never launches a model or runs a scorer named in a receipt. Anchoring is explicit: `tallylock anchor receipt`, then `tallylock upgrade receipt` as calendars confirm. Plain `verify` checks integrity offline and reports the timestamp as not checked. Add `--online` to check it against public block headers, or `--policy anchored --chain-cache FILE` to check against your own node's data. See [generic integration](docs/INTEGRATION.md) for score and trace options, reports and recovery.

## What a result proves

It proves that the plan, the attempts and their outputs existed by a stated time and were not changed later, and that the score counts every recorded attempt. It does not prove that the evaluation ran honestly, which model was used, or that no attempts happened outside the tool. TallyLock records evidence. It does not certify results.

## Check a receipt file

Receipt files arrived in TallyLock 0.2.0a1. Proof checks in the browser page, the **Check Bitcoin online** button and `export --with-outputs` arrive in 0.2.0a2. Earlier versions do not have these, so check `tallylock --version` first.

A receipt file is one JSON file named `<plan8>.tallylock.json`. It holds a plan, its ledger, each attempt's result and records, and any timestamp proofs. You can check it on its own, without the repository.

```sh
tallylock export PLAN_ID --format receipt                  # writes <plan8>.tallylock.json
tallylock export PLAN_ID --format receipt --with-outputs   # also puts the bytes of every output file in it
tallylock verify FILE                                      # checks it
tallylock verify FILE --online                             # also checks the Bitcoin blocks its proofs name
```

A sample is in this repository at [web/verify/sample.tallylock.json](web/verify/sample.tallylock.json), and you can download the same file from https://triplepasslabs.com/tallylock/verify/sample.tallylock.json. It is a real entry from the Receipts Board. Use the path of your copy in the commands below. On a terminal, `tallylock verify web/verify/sample.tallylock.json` prints the text below. When the output is piped, it prints the same result as one JSON line instead; add `--human` to get this text:

```text
Integrity: intact. Plan de3de50abeb724ad03d772eda72945aa17a3a818af12c84feb49090da27f6150.
This file holds 5 of the 100 attempts this plan allows. It cannot rule out later attempts left out of the file.
A timestamp proof on head 5 was checked, so attempts 1 to 5 existed by the time it shows.
Claim: receipt fields match.
Number of plans in the repository: not checkable from one file.
Time (RFC 3161): Attempts 1 to 5 signed at 2026-11-08T04:16:21Z by www.freetsa.org.
Bitcoin: Not checked against Bitcoin. Pass --chain-cache FILE or --online.
Other output files: committed, bytes not included.
Committed in the plan, not proof it is true: ./eval.sh grace {seed}
Label supplied by the file, not checked: 'Grace (Granite 4.0 H 350M, Q8_0) on Colony Zero sealed set 4, board subset' from 'TriplePass Labs (Colony Zero founders)'.
```

What each line means:

- **Integrity.** `intact` means every hash in the file agrees: the plan, attempts 1 to M in order, and their results and records. `broken` names the first check that failed, such as `edited at seq 1`. `unsupported` means this version cannot check that kind of plan. Exit codes: 0 intact, 2 broken or a proof that does not match its attempt, 3 the claim line does not match or a requested Bitcoin check found no anchor, 4 unsupported or a proof too large to check.
- **Completeness.** A file can hold fewer attempts than its plan allows, and a shorter file is still valid. So the result always says how many it holds, in one of two sentences. With M of N attempts: "This file holds M of the N attempts this plan allows. It cannot rule out later attempts left out of the file." With all N: "This file holds all N attempts this plan allows. Runs made outside TallyLock can never be ruled out." The sample holds 5 of 100, so later attempts could exist that are not in it.
- **Claim.** The claim line is checked field by field against what the file recomputes: best, runs, mean, range, completed, failed, unscored, plan, plan number and ledger. The number of plans in the repository cannot be checked from one file.
- **Time (RFC 3161) and Bitcoin.** These are the proof rows, checked on the latest attempt, head M. Without a proof, a file only shows that it agrees with itself, and anyone can build a fresh file that does. A proof on head M shows that attempts 1 to M existed by the time it states. If only an older head K has a proof, the row says that attempts after K have no proof in the file. Add `--online` or `--chain-cache FILE` to check the Bitcoin proof.
- **Other output files.** Without `--with-outputs`, the file holds only the hashes of the output files, so this line says `committed, bytes not included`. With it, the file also holds their bytes, stdout and stderr included, and `verify` checks each one against its hash. The file must still fit in 16 MiB.

`tallylock verify FILE --online` asks two public servers, blockstream.info and mempool.space, for the Bitcoin block headers at the heights the proofs name. It sends block heights, and block hashes those servers sent back, never any part of the file. It checks each header's proof of work against a difficulty table built into TallyLock and checks that the headers link. Both servers must agree. A positive Bitcoin line then ends with this sentence: "Two public servers agreed on this block. That is not the same as checking the chain yourself." To check against your own node's data instead, use `--chain-cache FILE`.

What it does not prove: who made the file, who ran the evaluation, or that it ran honestly. It cannot rule out runs made outside TallyLock. The label in the file (title, submitter, links) is shown but not checked.

You can also check a file in your browser at [triplepasslabs.com/tallylock/verify/](https://triplepasslabs.com/tallylock/verify/). The page does not send your file anywhere. Press **Try a sample** to load the sample above from the same site, or **Choose a file** for your own. Then press **Tamper with it**: the page changes one digit in a copy and checks the copy again, and the result turns to broken. The page checks integrity, completeness and the claim. It also checks the timestamp proofs on its own, with no requests: the time row shows when the latest attempt was signed and by which service, and the Bitcoin row names the blocks the proofs point to. To check those blocks, press **Check Bitcoin online**. Before it sends anything, the page lists the block heights it will ask about. It sends only block heights, and block hashes those servers sent back, to blockstream.info and mempool.space. It never sends any part of your file. Those servers see your IP address and the heights. When the check passes, the Bitcoin row says: "Two public servers agreed on this block. That is not the same as checking the chain yourself." Every entry on the Receipts Board links to its receipt file.

## Documentation

- [Quickstart](docs/QUICKSTART.md) and [method](docs/METHODS.md)
- [Protocol](docs/PROTOCOL.md), [threat model](docs/THREAT_MODEL.md) and [security policy](SECURITY.md)
- [Comparison with other tools](docs/COMPARISON.md) and [sources](docs/SOURCES.md)
- [Roadmap](docs/roadmap/README.md): Phase 1 is built ([Phase 1 plan](docs/roadmap/PHASE1_RECUT.md)). Later phases are proposals.
- [Readiness audit](docs/READINESS.md), [acceptance tests](docs/ACCEPTANCE.md), [project plan](PLAN.md) and [review log](docs/reviews/REVIEW_LOG.md)

## Name and license

TallyLock was named Prove until 2026-11-07. Protocol v1 wire identifiers keep their original `prove.` prefix (for example `prove.manifest.v1`), and receipts keep their `.prove/` state directory, so existing receipt IDs and timestamps stay valid.

Licensed under [Apache-2.0](LICENSE). Copyright 2026 Christopher Ayers.
