# How TallyLock compares

Checked 2026-11-07 against each project's own repository, package page or documentation, and on 2026-12-22 for the pull request checks. Star counts and versions change fast. Where a claim comes from a project's own words, it is quoted or tied to a file. Anything we could not read is marked as unread.

The short version: several small projects now cover parts of "lock the claim, seal the result". TallyLock's own piece is the complete record of attempts. It locks one plan before the first run, records every attempt (failed ones too) in an append-only ledger, and anchors the ledger head to an outside clock. It is meant to sit beside these tools, and to read their records, not to replace them.

## At a glance

| Tool | Strong at | Records every attempt? | Time evidence | Who you must trust |
|---|---|---|---|---|
| TallyLock | One plan locked before the run; attempt ledger with failures; offline check | Yes, by design | OpenTimestamps on the ledger head, plus instant RFC 3161 timestamps from two time authorities | Nobody's server. Your own git history and the outside clocks |
| K-Veritas | One-command sealed runs, hardware and energy measurement, signed report | Yes, but through its server | The server's own clock | The K-Veritas server holds the signing key |
| proofbundle | Signed offline receipts with an inclusion proof, many optional layers | Not claimed | Optional anchors (RFC 3161, OpenTimestamps) | The signer's key. You supply the time-authority trust |
| falsify (PRML) | Fix the pass bar before a test, then check it later | Not claimed | RFC 3161 plus a public transparency log | The time authority and the log |
| NoCherry | Sealed test items with a public random beacon choosing what to reveal | No | Multi-operator timestamp servers | The operators and the beacon |
| Sigstore | Signing any file or statement with an identity and a public log | No | Public log time | Sigstore, the identity provider, the log |
| OSF, AsPredicted | Human pre-registration of a study plan | Partly (withdrawals show) | Their own records | The service |
| W&B, MLflow | Tracking runs day to day | No, runs can be deleted | None | Whoever runs the server |

## Checking a pull request or a release

Checked 2026-12-22 from each project's own docs and code. No tool was run. "Not found" means not found in what we read.

| Tool | What fails the check | Repeats | PR comment | Account |
|---|---|---|---|---|
| TallyLock | Worse than main beyond run-to-run noise, or too few runs | Yes, with a test | Yes | None |
| [promptfoo](https://github.com/promptfoo/promptfoo-action) | A failed test or a pass rate floor | Yes, N of M | Yes | None to run |
| [Braintrust](https://github.com/braintrustdata/eval-action) | Any score regression, if turned on | Trials | Yes | Required |
| [LangSmith](https://docs.langchain.com/langsmith/pytest) | Your assertions | Repetitions | Not found | To store results |
| [DeepEval](https://deepeval.com/docs/evaluation-unit-testing-in-ci-cd) | Metric thresholds; hosted gate: average drop over a tolerance | Yes | Check run | For the gate |
| [Langfuse](https://github.com/langfuse/experiment-action) | Rules you write | Not found | Yes | Required |
| [Phoenix](https://arize.com/docs/phoenix/datasets-and-experiments/how-to-experiments/eval-ci-with-pytest) | Your assertions | Repetitions | Not found | Your own server |

Several of these tools do more than TallyLock. Braintrust and LangSmith show outputs side by side and keep a hosted history. DeepEval and promptfoo ship many ready graders. promptfoo can require each test to pass N of M runs, which is easy to explain. Braintrust and Confident AI find a baseline for you.

[Inspect AI](https://inspect.aisi.org.uk/metrics.html) reports confidence intervals over repeated epochs. We found no pull request check in it. Its [tamper-evident logs](https://inspect.aisi.org.uk/tamper-evident-logs.html), still experimental, record events while the eval runs. TallyLock does not do that. The OpenAI Evals API and dashboard [shut down](https://developers.openai.com/api/docs/guides/evals) on November 30, 2026, and OpenAI points to promptfoo.

What TallyLock adds: a statistical test for whether a drop is more than noise, an answer that says when there are too few runs, and a receipt file anyone can recheck offline without an account. We found no built-in version of that test in the pull request checks above. You can script your own rules in several of them.

TallyLock has limits here. It needs a baseline and at least three runs of each version, better five, which costs more model calls. Its test assumes runs do not affect each other.

It reads results from Inspect AI, promptfoo, DeepEval, Phoenix, LangSmith and Braintrust, so it can run beside them.

## K-Veritas

What it does well: `kveritas run --seal -- <command>` is a very short path from a run to a signed report. It measures time, CPU, memory, GPU and energy. Its README says "every run is recorded, failed ones too, so an attempt shows" and "Every run anchored at the server when it ends." Link: https://github.com/27-GROUP/kveritas-go (Apache-2.0 CLI, 13 stars when checked).

What TallyLock adds: a plan frozen before any run, and no vendor in the trust path. In K-Veritas a report signed by a trusted K-Veritas key is `VERIFIED`, any other key is `SELF-ATTESTED`, and `verify --offline` skips the server audit, so the completeness check needs the server. TallyLock's ledger is checked on your own machine. We found no outside timestamp in K-Veritas. We did not read all of its server code.

## proofbundle

What it does well: portable receipts that verify offline, with an Ed25519 signature, an RFC 6962 inclusion proof, optional selective disclosure, optional time anchors, and plugins for Inspect AI and pytest. It states its limits plainly: a bundle does not attest "the absence of cherry-picking in an eval it carries" (SPEC.md, section 7a). Link: https://github.com/b7n0de/proofbundle (MIT, 3 stars; PyPI 6.4.0 and a 6.5.0 README on the main branch when checked).

What TallyLock adds: the attempt ledger. That is the missing piece proofbundle says it leaves open. TallyLock can read a proofbundle receipt with `verify_proofbundle`. That checks the signature and the inclusion proof only, and reports the receipt as "signed". A receipt only counts as "anchored" when you confirm its time anchor yourself, because proofbundle's own rule is that anchor trust must come from the relying party, never from the bundle.

## falsify (PRML)

What it does well: it hashes the pass bar (metric, comparator, threshold, dataset hash, seed) before a test, gets an RFC 3161 timestamp and a public log entry, and checks the receipt offline. It has Inspect and MLflow integrations. Its README says what it does not show: "that the run happened after that time, or that any reported result is true." Link: https://github.com/falsify-dev/falsify (MIT, 8 stars, version 0.5.3 on PyPI).

What TallyLock adds: every attempt of a run, not one claim. A pre-registered bar with ten tries behind it looks the same as one with a single try. The ledger makes the number of tries visible. The last ones can be cut off before a receipt is given away, so a plan for a published result should allow no more runs than were made. Its receipt then shows that none is missing. Another plan can still hold other runs.

## NoCherry

What it does well: it commits to hashes of all test items, then a public random beacon (drand) chosen after the commit picks which items must be revealed, so the test set can stay private and still be audited. Link: https://github.com/peerbench/nocherry (MIT, 0 stars).

What TallyLock adds: it does not do sealed test sets. It covers the other half, how many times the model was tried. The two ideas fit together. We did not read its spec in full.

## Sigstore (cosign, Rekor)

What it does well: signs any file or statement with a short-lived identity or your own key and records it in a public log. It is the standard way to attach a signed statement to a build. Link: https://github.com/sigstore/cosign (Apache-2.0, release v3.1.4 when checked).

What TallyLock adds: the content of the statement. Sigstore proves who signed something and when it was logged. It has no idea what an attempt is. TallyLock exports its ledger as an in-toto Statement so Sigstore can sign it. See the next section.

### Signing a TallyLock ledger with cosign

`tallylock.adapters.to_intoto(repo, plan_id)` returns an in-toto Statement v1. It re-verifies the ledger first and refuses to export a ledger that fails. Each attempt receipt is a subject, named `attempt/<id>`, with its SHA-256 digest. The predicate type is `https://triplepasslabs.com/tallylock/attempt-ledger/v1`.

```
python -c "import json,sys; from tallylock.adapters import to_intoto; print(json.dumps(to_intoto('.', sys.argv[1])))" PLAN_ID > statement.json
cosign attest-blob --statement statement.json --key cosign.key --bundle ledger.sigstore.json
```

Leave out `--key` and `cosign` signs with your identity through its browser sign-in. `--statement` is how cosign takes a ready-made statement. Without it cosign builds its own statement around one blob, which cannot hold one subject per attempt. We checked that flag in the cosign v3.1.4 source and docs. To check the result against one receipt:

```
cosign verify-blob-attestation --bundle ledger.sigstore.json --key cosign.pub --type https://triplepasslabs.com/tallylock/attempt-ledger/v1 --check-claims .tallylock/plans/PLAN_ID/attempts/run-1/result.json
```

The statement is checked by cosign against the receipt's digest. We have not run this command against a live cosign here. The flags come from the cosign docs.

### Signed labels: Sigstore on one receipt file

Since 0.2.0b3, `tallylock label sign` signs one receipt file with Sigstore's keyless signing and writes a plain Sigstore bundle next to it: an in-toto Statement whose one subject is the receipt file's SHA-256 and whose predicate type is `https://triplepasslabs.com/tallylock/label/v1` (see [Sign a receipt](SIGNED_LABELS.md)). `tallylock label verify` checks it offline. Because the format is standard, tools that know nothing about TallyLock check the same file. This was run live on 2026-12-19 against a label made by `tallylock label sign` in GitHub Actions (spec V0.2_STEP5_SIGNED_LABELS.md, build notes, step 6): `cosign verify-blob-attestation --bundle LABEL --certificate-identity ID --certificate-oidc-issuer ISSUER --type https://triplepasslabs.com/tallylock/label/v1 RECEIPT` (cosign v3.1.7), `sigstore verify identity --bundle LABEL --cert-identity ID --cert-oidc-issuer ISSUER RECEIPT` (sigstore 4.6.0) and `gh attestation verify RECEIPT --bundle LABEL --repo OWNER/REPO --predicate-type https://triplepasslabs.com/tallylock/label/v1` all exit 0, and all three fail on a receipt with one byte changed. The ledger statement above was still not run live.

## OSF and AsPredicted

What they do well: they are the accepted home of human pre-registration. AsPredicted says "All pre-registrations PDFs at AsPredicted are permanent, authors may not delete them or hide them after they are created," and a registration stays private to its authors until one makes a PDF. OSF says a withdrawn registration keeps its title and justification while the form and files are removed. Links: https://aspredicted.org/help and https://help.osf.io/article/330-welcome-to-registrations.

What TallyLock adds: a machine-checkable link between the plan and the actual runs. A private AsPredicted registration can stay private, so a lab can register several plans and publish one. A TallyLock plan is named by its own hash, and each plan's ledger shows its attempts. You can paste a TallyLock plan hash into an OSF registration as a public mirror.

## W&B and MLflow

What they do well: they are where runs actually get tracked, with good tables and charts. W&B's own docs say a deleted run with its artifacts is permanently removed. MLflow's `delete_run` leaves the run readable with its stage set to deleted, and its `delete_experiment` docs call that a soft delete. Links: https://docs.coreweave.com/products/wandb/runs/delete-runs and https://mlflow.org/docs/latest/api_reference/python_api/mlflow.client.html.

What TallyLock adds: tamper evidence. A tracker can be edited by whoever runs it. TallyLock does not replace a tracker. A later release may read a tracker's run list to find gaps.

## What we import

TallyLock records the exports of these tools as attempts under a lock fixed before the first run (`tallylock lock new`, then `tallylock import` or `tallylock run --import`). It reads files only and never calls a tool's API. It checks that each export was committed with its attempt and that the claim math is right. It does not check that the tool's numbers are true. Worked examples: [IMPORTS.md](IMPORTS.md). Full rules: [the step 2 spec](roadmap/V0.2_STEP2_IMPORTS_CLAIMS.md), Part 2, and [the three profiles of 0.3](roadmap/V0.3_IMPORT_PROFILES.md) (the last three rows).

| Tool | Profile | Version pinned | Fixture | What maps to pass | Cost | Interventions |
|---|---|---|---|---|---|---|
| Arize Phoenix | `phoenix-experiment-v1` | Phoenix 23.0.0, `arize-phoenix-client` 5.0.0, OpenInference conventions 0.1.48 | Recorded | Annotations on each experiment record (score or label), by `annotator_kind` (`HUMAN` is human); a record `error` is a task error | `llm.cost.total` on LLM spans from the optional spans file, USD by the conventions; scorer traces too with `task_and_eval` | Span names, span attributes and span events in the record's trace |
| LangSmith | `langsmith-runs-v1` | `langsmith` SDK 0.17.0 and the OpenAPI document of 2026-12-17 | Provisional: built from the published API schema, not yet checked against a real export | Feedback on each root run (`score`, booleans allowed, or a string `value` as label); `app` is taken as human | The root run's `total_cost` (`task` only) | Run names, tags and `extra.metadata` on the root and its child runs |
| Braintrust | `braintrust-events-v1` | OpenAPI spec commit 2caa006, `braintrust` SDK 0.58.0 | Provisional: built from the published API schema, not yet checked against a real export | The root span's `scores` (numbers only); human when a `review` span holds that score | `metrics.estimated_cost` on LLM spans, documented in USD; scorer spans too with `task_and_eval` | Span names, span types, tags and metadata on non-scorer spans |
| DeepEval | `deepeval-test-run-v2`; `deepeval-test-run-v1` for older locks | `deepeval` 4.3.7 (PyPI sdist) | Recorded | DeepEval's own `success`, or `metricsData` scores by name (automated only); a metric that gave no answer is `metric_error`; v1 has no `success` and counts it as a disagreement when it differs | `tokenCost`, plus `evaluationCost` with `task_and_eval`; unit declared by the lock | Test case tags and metadata |
| OpenTelemetry | `otlp-json-v1` | opentelemetry-proto 1.12.0; GenAI `gen_ai.evaluation.result` (Development status) | Recorded (Collector contrib 0.167.0 `fileexporter`) | `gen_ai.evaluation.result` log records (or span events when no logs file is given), score or label; root span status code 2 is a task error; source `any` only | The attribute named in the lock, summed over the trace; unit declared by the lock | Span names, span attributes and span events in the trace |
| Any eval | `cases-jsonl-v1` | A format of TallyLock's own: one JSON object a line, one line a case | Hand-made vectors | `pass`, or named numbers in `scores`; a text in `error` is a task error; source `any` only | `cost_usd`, documented in USD by its name | The `human` field, tags and metadata |
| Inspect AI | `inspect-log-v1` | Inspect AI 0.3.298, log version 2 | Recorded, scrubbed | Sample scores (numbers, `C`, `I`, `P`, `N`, or labels), and members of an object score as `scorer/key`; edited scores are human; a sample `error` is a task error | The sum of `model_usage` `total_cost`, documented in dollars; `task_and_eval` only, because the log mixes both | Transcript events and sample metadata |
| promptfoo | `promptfoo-results-v1` | promptfoo 0.128.0, results version 3 | Recorded, scrubbed | `success`, `score` or `namedScores`; a grader error is `metric_error`; a provider error is a task error; a rating by hand is human | `response.cost`, documented in USD (`task` only) | Result metadata |

Every profile names the tool version it was written against. A change in a tool's format gets a new profile ID, and old profiles stay so old receipts can be checked again. UI CSV downloads, Parquet bulk exports and other REST shapes are refused.

## Other adapters: what we import and export today

| Direction | Function | What it gives you |
|---|---|---|
| In | `import_inspect(log_path)` | Attempts from an Inspect AI `.json` or `.eval` log, labeled "declared". TallyLock records what the log says and nothing more: it does not check Inspect's experimental tamper-evident record. To count an Inspect log under a lock, use `inspect-log-v1` above |
| In | `verify_proofbundle(path)` | A proofbundle receipt checked for signature and inclusion. Result is "signed", or "anchored" once you confirm an anchor |
| Out | `to_intoto(repo, plan_id)` | An in-toto Statement for cosign |

Formats were read from these upstream versions: inspect_ai commit da64cc6 (release 0.3.288), proofbundle commit 65bd4b7 (release 6.5.0 notes), in-toto attestation commit 50bf017, cosign v3.1.4. Full commit IDs are in the source headers under `src/tallylock/adapters/` and in `tests/fixtures/adapters/README.md`.
