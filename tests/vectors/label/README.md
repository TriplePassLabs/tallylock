# Signed-label vectors (0.2 step 5, spec 8.1)

Each case folder holds:

- `receipt.tallylock.json`: the receipt file.
- `label.sigstore.json`: the signed label (a Sigstore bundle v0.3), recorded or derived from a recording.
- `args.json`: `argv`, the policy options given to `tallylock label verify RECEIPT LABEL`, and `root_argv`, the trust root options (`--trusted-root ../roots/production.json`, `../roots/staging.json`, the case's own `root.json`, or nothing for the bundled root).
- `expected.json`: what the Python reference gives, reviewed by hand.
- `root.json` (some cases): a deliberately changed trust root.

## expected.json

| Key | Meaning |
|---|---|
| `code` | The exit code of `tallylock label verify`. |
| `state` | The state of spec 3.2, or null when the arguments were refused (exit 2 before any check). |
| `field` | The field the state names (`statement_invalid`, `label_mismatch`, and `receipt_broken`, where it is the receipt's own field), else null. |
| `identity`, `issuer`, `log_index`, `time`, `commit_binding` | Only for `signed` and `signed_identity_not_checked`: the certificate's identity and issuer, the log index, the `time` object of 3.4 and, with `--github`, the commit binding of V-2a. |
| `signer`, `statement`, `trust` | Only for `kind_unsupported`: null, null, and R-T3's one sentence. |

## Where the files come from

`recorded/` holds the raw recordings, never re-recorded by CI:

- `prod-github-builder` and `prod-annotated-git-tag`: production labels made by `tallylock label sign` itself (branch build of 0.2.0b2 with step 5) in a throwaway workflow of the public demo repository `TriplePassLabs/tallylock-action-demo` on the tags `sigtest/s3-light` (lightweight) and `sigtest/s3-annot` (annotated, signed with `--git-tag`). Rekor v1 entries with an integrated time and a promise.
- Every `staging-*`, `statement-*`, `mismatch-*`, `binding-*` and `independent-*` folder and `pretty-statement`: staging labels (`sigstage.dev`) signed by `make_label_vectors.py --record` with the job's GitHub Actions identity. Rekor v1, except `staging-rekor-v2`, which is a Rekor v2 entry with one timestamp-authority token. `staging-reusable-branch-ref` was signed by a reusable workflow of the demo repository called at `@refs/heads/sigtest/step5` from a tag push, and `staging-dispatch` by a `workflow_dispatch` run on that branch.
- `step0-message-signature`: a production message-signature bundle (`hashedrekord`) from build step 0, used as the wrong kind of bundle and as the source of a swapped certificate.

The receipt files were made in the same jobs with `tallylock run --no-anchor --no-tsa` and `tallylock export --format receipt`, at the tagged commit (C) or its parent (D). `record.json` names the run. Everything in the recordings is public already: the demo repository's workflow identities, its repository ID, the tags and the commits.

GitHub gives no pull request event to this kind of recording job, so `github_trigger_not_allowed` is covered by `dispatch-trigger` (a `workflow_dispatch` run) and by `github-trigger-excluded` (`--trigger` without `push`); `--trigger pull_request` is refused at argument parsing (`github-trigger-pull-request`).

Build step 0 found that GitHub puts the peeled commit in `.1.13` for annotated tags, so a real annotated tag gives `matched` (`staging-annotated-git-tag`, `prod-annotated-git-tag`). The `tag_declared` and `unverified` cases are deliberate statements over a receipt whose plan head is the parent commit D. `tag_declared` is exit 3 (`github_commit_tag_declared`) unless the reader passes `--allow-declared-tag` (`binding-tag-declared-allowed`).

The `malformed-snake-*` cases rename a field of the production label to the snake_case name that Sigstore's parser also accepts. Each is `label_malformed`, because TallyLock reads only the camelCase names.

## Regenerating

`bash .planning/worker.sh script tests/vectors/make_label_vectors.py` rebuilds every case folder from `recorded/` and `roots/` and checks each state against the table in the script. `tests/test_label.py` checks that this is byte-identical and runs every case with sockets blocked.
