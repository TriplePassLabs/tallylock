## TallyLock release check: passed.

This check compared the claims in two receipt files under the locked rules: none of the gated claims of this release's recorded runs was worse than the baseline's, by the baseline's tolerance.
It used only the runs recorded in these files. It does not show that the runs were honest, that the eval tool's numbers are true, or that no other runs happened.
The baseline is the receipt attached to release v1.3.0\\u202e\<b\>\|. TallyLock checked that it is intact and that it names that release's commit as its plan head. It cannot know whether that baseline was a fair one.

| Claim | State | Candidate | Baseline | Baseline tolerance |
|---|---|---|---|---|
| pass rate | not worse | 0.833, worst 0.667 | 0.833, worst 0.667 | 0 |
| cost per finished task | not worse | 0.001200, worst 0.001500 | 0.001200, worst 0.001500 | 0% |
| human intervention rate | not worse | 0.167, worst 0.333 | 0.167, worst 0.333 | 0 |

Baseline: receipt file from release v1.3.0\\u202e\<b\>\|, immutable; file SHA-256 84f8536e5ec15872ea627058aef9c37eeea6bc6d14246d34ed112f3cb54216df; plan affcdb94 at commit b0b0b0b0; 2 runs, 2 completed, 0 failed.

Candidate: plan 456c2586 at commit c0c0c0c0, set a\|b \<script\>alert\(1\)\</script\> \`\`\` \`x\` ::error::boom \[link\]\(http://x\) \*\_\#\~\!, lock d95c10dd; 2 runs, 2 completed, 0 failed; file SHA-256 5ce90afea6b372c65fbcbcad62443b7b90156982a4e324156c38c86612430cf1.

0 earlier plans since the baseline, 0 blocked.

Ledger store (declared): branch \| \<img src=x\>.

Run 1\\u000a::error::injected, attempt 1 (declared).

These numbers come from exports in the format of DeepEval. TallyLock checked that each export was committed with its attempt and that the claim math is right.
It did not check that the tool's scores, costs or human-intervention records are true.
Every case in the locked set counts. A case missing from an export counts as not passed, unknown cost and needing a human.
This file holds 2 of the 3 attempts this plan allows. It cannot rule out later attempts left out of the file.

Candidate claim set:

```text
pass rate 0.833 mean ± 2.118 (95% CI), worst 0.667; 5 of 6 case runs passed, 0 errors, 0 missing; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock d95c10dd (3 cases); plan 456c2586 (1 of 1 in repo); ledger 5f627841; tallylock check | cost per finished task 0.001200 USD as declared, worst 0.001500 USD as declared; total 0.006000 USD as declared, 5 finished of 6 case runs, 0 with unknown cost; scope task; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock d95c10dd (3 cases); plan 456c2586 (1 of 1 in repo); ledger 5f627841; tallylock check | human intervention rate 0.167 (1 of 6 case runs, 0 of them missing, 1 interventions), worst 0.333; rule f021c164; 2 runs, 2 completed, 0 failed; via deepeval-test-run-v1; lock d95c10dd (3 cases); plan 456c2586 (1 of 1 in repo); ledger 5f627841; tallylock check
```
