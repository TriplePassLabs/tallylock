# TallyLock threat model

Design review, 2026-11-05. This is a protocol threat analysis, not an implementation audit.

The receipt author, harness, model endpoint, network transport, artifacts, proof files and any embedded metadata can be malicious. The auditor's chosen verifier implementation, independent local trust store and validated chain acquisition are trusted. Cryptographic assumptions include SHA-256 collision and preimage resistance. The verifier reports its cached view instead of assuming Bitcoin is permanently final.

| Attack | Required defense | Remaining limit |
|---|---|---|
| Fabricate an impressive run, then timestamp it | Label execution and model identity as assertions | OTS does not attest execution |
| Run privately before preregistering | Never infer chronology or no rehearsal from anchor ordering | Independent witnesses or task-release mechanisms are separate work |
| Register many plans and publish the best | Publish declared schedule and all scheduled dispositions | Hidden registrations/runs remain undetectable |
| Modify prompt, scorer or dataset after freeze | Bind effective configuration and content digests in manifest | Incorrect initial declarations may still be committed |
| Seal a wrong score | Separate score integrity from independent recomputation | Opaque judges or private labels may prevent recomputation |
| Substitute another result or registration | Typed cores, explicit manifest digest and attempt IDs | Author can deliberately issue another honest-looking receipt |
| Delete/reorder/duplicate visible records | Ordered domain-separated tree, contiguous indices, bound tree size and sample reconciliation | Never-observed calls cannot be recovered |
| Show one passing record as a complete evaluation | Scope labeled inclusion; no full-integrity verdict | Inclusion establishes only the selected leaf |
| Supply fake matching header and Merkle root | Use verifier-owned independently validated chain cache | Compromising local trust data compromises assurance |
| Present pending calendar acknowledgement as confirmed | Separate submission and completed Bitcoin checks | Calendar availability affects completion |
| Present a stale/reorganized anchor | Cached tip/provenance and confirmation policy in output; refresh separately | Offline verifier cannot learn new chain state |
| Replace local artifacts during finalization | Immutable snapshot, one writer, atomic commit, consistency checks | A hostile host can fabricate all writer inputs |
| Crash after sealing but before timestamp request | Durable core before network I/O, the wanted stamps noted before the head exists, idempotent resume | Remote submission may have happened even if response was lost |
| Trigger requests to attacker-selected servers | Offline network prohibition; no artifact URL fetch; online calendar allowlist; the list of pending stamps names services by host only, and `refresh` connects only to its standard services or the ones on its command line | Configured calendars still see submission metadata |
| Execute code from a scorer or imported log | Verify data only; rescore only in an explicit isolated action | Receipt integrity says nothing about scorer safety |
| Read files outside bundle | Reject traversal, links, absolute and colliding paths; regular files only | Local OS and verifier permissions remain trusted |
| Exhaust parser memory/CPU | Documented limits, bounded proof parsing and streamed artifacts | Operational policy may reject unusually large valid receipts |
| Recover private tasks from guessable digests | Randomized commitment preimages and deliberate reveal policy | A public disclosure cannot later be revoked |
| Misattribute a receipt to a person or institution | Label unsigned authorship as unverified. A signed label (0.2.0b3, step 5) names the Sigstore identity that signed the exact receipt-file bytes, checked offline against an exact identity or `--github` policy | A signed label names a sign-in or workflow identity, not a person or institution: the reader must know whose identity it is. It adds nothing to what the receipt proves, and keyless signing has no revocation |
| Re-run a red check until chance makes it green | The comment keeps one line for each earlier verdict of the same commit (`--earlier-verdicts`); stored plans and gate reports of earlier runs stay in the ledger store and are counted (`earlier_plans_blocked`); when both files hold the same plan, only runs after the baseline's last one count | Runs that were never stored or reported cannot be counted. Each new comparison has its own 5% false alarm budget, and its own chance to miss |
| Hide a regression behind too few runs or cases | Fewer than 3 runs a side, or a check that would not usually notice a loss of `--min-detectable` of the cases, is `too_few_runs` and blocks. No option waives the 3 runs | The team can raise `--min-detectable` or the tolerance, or waive the rest with `--allow-unknown`. All are shown in the report's policy |
| Break some cases and fix others so the average holds | Test B names the cases that passed every baseline run and no candidate run, and `cases_broken` warns | It is a warning. A flaky case that broke may not show |
| Loosen a plain-score policy between releases (direction, tolerance) | The policy is in every report; `policy_changed` warns against the earlier reports in the ledger store | Without a store there is nothing to compare with. A plain score has no lock, so a lock is the stronger choice |
| Swap the test set behind a plain score | `run --dataset FILE` puts the file's SHA-256 in the plan and hashes the file again before every repeat and after the last one. A different digest is `setup_changed` and blocks, and so does one that only the baseline recorded. When neither side has one, or only the candidate, `dataset_unknown` warns | The command can read another file than the one it names |
| Put a mention, a link or HTML in a case name to reach a pull request comment | File text stands only inside code spans whose fence is longer than any backtick run in it, with every character a reader cannot see written as an escape (`tests/vectors/display/invisible.json`); declared URLs must match a closed pattern | The comment is only as honest as the receipt, which was made by a job that ran the pull request's code |
| Make whole runs bad together so that noise looks like a regression, or the reverse | The run guard needs the run totals to agree before a drop over the whole set counts. It may leave out up to half of the candidate's runs, the worst ones first, so a few ruined runs do not hide a real drop. When the runs still disagree, `runs_disagree` warns | Test B has no such guard. With strong shared noise the rule calls 7% of unchanged releases worse in simulation (docs/METHODS.md). When most of the candidate's runs are ruined, a drop can still end as `unclear` |
| Treat a service change as model-weight drift | Fixed protocol, uncertainty, calibration and attribution limits | Provider internals remain unknown |

Required verifier invariants and their test cases are listed in [acceptance tests](history/ACCEPTANCE.md). These defenses become implementation claims only after their tests and independent review pass.
