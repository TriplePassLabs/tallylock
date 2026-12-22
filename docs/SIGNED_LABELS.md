# Sign a receipt

`tallylock label sign`, `tallylock label verify` and `tallylock verify --signed-label` need the `sign` extra: `pipx install 'tallylock[sign]'`. A signed label is a second file next to a receipt file, named like the receipt with `.json` replaced by `.label.sigstore.json`. It says who signed those exact bytes, and when, under the statement "tested by the builder". It uses Sigstore's keyless signing: a short-lived certificate for your sign-in or CI identity, recorded in Sigstore's public transparency log. The receipt file does not change, and old versions of TallyLock never read the label.

```sh
pipx install 'tallylock[sign]'                                   # the extra pins sigstore 4.6.0
tallylock label sign FILE                                        # writes <name>.tallylock.label.sigstore.json
tallylock label verify FILE LABEL --github OWNER/REPO            # signed by that repository's workflow on a tag push
tallylock label verify FILE LABEL --identity ID --issuer ISSUER  # signed by exactly this identity
tallylock verify FILE --signed-label LABEL --github OWNER/REPO   # the normal check plus a signed-label block
```

Signing writes your identity, the time and the receipt file's SHA-256 to Sigstore's public log, where they stay forever. The identity is an email address for a browser sign-in, or, in GitHub Actions, the workflow file, the tag and the repository. Before it asks for a token, `label sign` checks that the statement it built passes the label rules (for example, the receipt file's name) and that the label's folder takes a new file, so a problem on your side exits 2 and leaves nothing in the log. `label sign` prints the identity first and asks; without a terminal, it needs `--public-log-ok`. It takes the identity token from `--identity-token-file PATH`, then the `TALLYLOCK_IDENTITY_TOKEN` variable, then the GitHub Actions token (the job needs `permissions: id-token: write`), then a browser sign-in when it runs in a terminal. It never takes a token as an argument. It signs only a receipt file that passes its integrity check. `--git-tag REF` adds the tag the release was made from, whose commit must be the plan's commit. `--staging` signs with Sigstore's test instance, for trying it out. After signing, it checks the label it wrote and deletes it if that check fails.

To sign in a release workflow on a tag push:

```yaml
    permissions:
      contents: read
      id-token: write
    steps:
      - run: pipx install 'tallylock[sign]'
      - run: tallylock label sign "$RECEIPT" --git-tag "$GITHUB_REF" --public-log-ok
```

The action does this for you with `sign: 'true'` on `attach`.

`label verify` needs exactly one policy, because a default would either trust everyone or guess:

- `--github OWNER/REPO` accepts a label signed by a workflow file of that repository that ran on a tag push, from that tag. It refuses pull request triggers, reusable workflows from other repositories, and a workflow called at another ref. Add `--workflow FILE`, `--repository-id N` or `--trigger EVENT` to narrow it. It also binds the certificate's commit to the plan's commit. A tag object that the signer declared to point to the plan's commit is exit 3 unless you pass `--allow-declared-tag`, because only the signer says so. Any other commit is exit 3 unless you pass `--allow-commit-unverified`.
- `--identity ID --issuer ISSUER` compares the certificate's one identity and its issuer exactly: no patterns, no case folding. Use it for an email identity, for example `--identity you@example.com --issuer https://accounts.google.com`, or for a reusable workflow.
- `--any-identity` shows the signer without comparing it. Never use it as a gate.

The check is offline. It uses the Sigstore trust root that ships with TallyLock. `--tuf` fetches the current root through Sigstore's TUF repository (the only network use), and `--trusted-root FILE` uses your own. A label signed with `--staging` needs `--staging --tuf`. A label from a Sigstore log newer than your TallyLock reports `trust_root_outdated` (exit 4): update TallyLock or pass `--tuf`.

On a terminal, `label verify` prints:

```text
Signed label: tested by the builder.
Signer      https://github.com/acme/agent/.github/workflows/release.yml@refs/tags/v1.4.0
Issuer      https://token.actions.githubusercontent.com
Repository  https://github.com/acme/agent (ID 812345678), tag push of refs/tags/v1.4.0, commit 1d2e3f40 = the plan's commit
Covers      receipt file SHA-256 9b71...e2c0, plan 7c01aa52, 3 attempts, claim line included
Signed      between 2027-01-12 14:03:11 and 14:13:11 UTC; time from https://rekor.sigstore.dev (signed log promise): 2027-01-12 14:03:12 UTC. Entry 912345678.
This shows who signed these exact bytes and when. It does not show that the tests were honest or complete, that anyone independent ran them, or that this identity belongs to who you think it does.
```

Exit codes of `label verify`: 0 signed; 2 the label is broken, does not cover this receipt file, or misdescribes it; 3 signed, but not by the signer you named; 4 unsupported (an `independent` label, an outdated trust root, or the extra not installed); 5 operational. `tallylock verify FILE --signed-label LABEL` keeps the receipt's own exit code when it is not 0, and otherwise uses the label's code by the same meanings. Without `--signed-label`, `verify` only notes a label file that sits next to the receipt. The gate and `tallylock check` never read labels.

A signed label adds a name to a receipt. It adds nothing to what the receipt proves: not that the tests were honest or complete, not that anyone independent ran them, and not who is behind an identity. `acme/agent` and `acme-ai/agent` are different identities, and only the project can tell you which one it uses. The receipt's own label (title, submitter, links) is a different thing: it stays unsigned and is never compared with the signer. The browser page does not check signed labels yet.
