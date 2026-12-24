"""Machine-readable list of every TallyLock command, kept in step with the real parser by a test."""
from __future__ import annotations

import json


FORMAT = "tallylock.capabilities.v1"

_EXIT_CODES = [
    {"code": 0, "meaning": "The requested action or check succeeded."},
    {"code": 2, "meaning": "Invalid input or arguments."},
    {"code": 3, "meaning": "Not enough evidence, no matching plan, or a claim that does not match."},
    {"code": 4, "meaning": "Evidence of a kind this version does not support."},
    {"code": 5, "meaning": "Operational failure, such as a file or network error."},
    {"code": 130, "meaning": "Interrupted."},
]


def _opt(flag, summary, *, required=False, choices=None, value=True):
    option = {"flags": [flag], "required": required, "takes_value": value, "summary": summary}
    if choices:
        option["choices"] = list(choices)
    return option


def _arg(name, summary, *, required=True):
    return {"name": name, "required": required, "summary": summary}


def _command(name, summary, outputs, effects, *, arguments=(), options=(), status="available", note=None):
    command = {"name": name, "status": status, "summary": summary, "arguments": list(arguments),
               "options": list(options), "effects": effects, "outputs": outputs}
    if note:
        command["note"] = note
    return command


_RECEIPT = _arg("receipt", "Receipt directory")
_ANCHOR = _opt("--anchor", "Submit to OpenTimestamps calendars after writing", choices=["ots"])
_HEAD_ONLINE = _opt("--online", "Check Bitcoin proofs of ledger heads against two public providers", value=False)
_HEAD_NETWORK = "Only with --online: two public Bitcoin block header services."
_TARGET = _opt("--target", "Which frozen core to act on", choices=["all", "manifest", "result"])
_LABEL_POLICY = [
    _opt("--identity", "Signed label: the exact signer identity (the certificate's one SAN), with --issuer"),
    _opt("--issuer", "Signed label: the exact OIDC issuer, with --identity"),
    _opt("--github", "Signed label: OWNER/REPO, for labels signed by that repository's workflow on a tag push"),
    _opt("--workflow", "Signed label, with --github: the workflow file that must have signed"),
    _opt("--trigger", "Signed label, with --github: an allowed trigger event, repeatable; default push; never "
                      "pull_request or pull_request_target"),
    _opt("--repository-id", "Signed label, with --github: the repository's numeric ID"),
    _opt("--allow-commit-unverified", "Signed label, with --github: accept a certificate commit that is not the "
                                      "plan's commit, or a declared tag (exit 0, with the sentence)", value=False),
    _opt("--allow-declared-tag", "Signed label, with --github: accept a certificate that names a tag object the "
                                 "signer declared to point to the plan's commit (exit 0, with the sentence)",
         value=False),
    _opt("--any-identity", "Signed label: report the signer without comparing it; never use as a gate",
         value=False),
    _opt("--trusted-root", "Signed label: a Sigstore trusted root file instead of the bundled one"),
    _opt("--tuf", "Signed label: fetch the current trusted root through Sigstore's TUF repository (network)",
         value=False),
    _opt("--staging", "Sigstore's staging instance; label verify then needs --trusted-root or --tuf", value=False),
]
_LABEL_NETWORK = "Only with --tuf: Sigstore's TUF repository, to fetch the current trusted root."
_COMMANDS = [
    _command("init", "Create a fresh editable manifest.", {"stdout": ["prove.command.v1"], "files": ["manifest JSON at --out"]},
             {"writes": "The file named by --out."}, options=[_opt("--out", "Manifest file to create", required=True),
                                                           _opt("--name", "Name for the evaluation")]),
    _command("pre-register", "Freeze a data-only manifest into a receipt before any results exist.",
             {"stdout": ["prove.command.v1"], "files": ["receipt directory"]},
             {"reads": "The manifest file.", "writes": "The receipt directory.",
              "network": "Only with --anchor: OpenTimestamps calendars."},
             arguments=[_arg("manifest", "Manifest file to freeze")],
             options=[_opt("--receipt", "Receipt directory to create", required=True), _ANCHOR]),
    _command("seal", "Snapshot ordinary output files into a receipt.",
             {"stdout": ["prove.command.v1"], "files": ["sealed result inside the receipt directory"]},
             {"reads": "The receipt and the artifacts folder.", "writes": "The receipt directory.",
              "network": "Only with --anchor: OpenTimestamps calendars."},
             arguments=[_RECEIPT],
             options=[_opt("--artifacts", "Folder of output files"), _opt("--attempt", "Attempt name"),
                      _opt("--outcome", "How the attempt ended", choices=["completed", "failed", "aborted", "budget_exceeded"]),
                      _opt("--reason", "Why the attempt did not complete"), _opt("--events", "Events JSON file"),
                      _opt("--roles", "Roles JSON file"), _opt("--media-types", "Media types JSON file"),
                      _opt("--score-path", "Path of the score inside the artifacts"),
                      _opt("--aggregate", "Aggregate score JSON file"), _opt("--metadata", "Metadata JSON file"), _ANCHOR]),
    _command("anchor", "Submit frozen cores to timestamp calendars.", {"stdout": ["prove.command.v1"]},
             {"reads": "The receipt.", "writes": "Timestamp proof files in the receipt.",
              "network": "OpenTimestamps calendars."}, arguments=[_RECEIPT], options=[_TARGET]),
    _command("upgrade", "Fetch completed timestamp proofs for frozen cores.", {"stdout": ["prove.command.v1"]},
             {"reads": "The receipt.", "writes": "Updated timestamp proof files in the receipt.",
              "network": "OpenTimestamps calendars."}, arguments=[_RECEIPT], options=[_TARGET]),
    _command("verify", "Read-only verification of a receipt folder, receipt file or inclusion package. "
                       "Offline unless --online is given.",
             {"stdout": ["prove.verification.v1", "tallylock.receipt-verification.v1"]}, {"reads": "The receipt or package, and an optional chain cache.",
                                                       "network": _HEAD_NETWORK},
             arguments=[_arg("receipt", "Receipt directory, or a receipt file", required=False)],
             options=[_opt("--inclusion", "Inclusion package file to verify instead"),
                      _opt("--offline", "Make no network requests (the default)", value=False),
                      _opt("--policy", "Evidence policy", choices=["anchored", "integrity-only", "provider-pow"]),
                      _opt("--online", "Check timestamps against two public providers", value=False),
                      _opt("--evidence", "Saved provider evidence to re-check offline"),
                      _opt("--save-evidence", "Write the provider evidence used to this file"),
                      _opt("--chain-cache", "Saved chain evidence file"),
                      _opt("--min-confirmations", "Confirmations needed"),
                      _opt("--reimport", "Receipt files of import plans: rerun the importer on the export bytes in "
                           "the file and compare with the committed case results", value=False),
                      _opt("--signed-label", "Receipt files: also check this signed label, with exactly one policy "
                           "(needs tallylock[sign])"), *_LABEL_POLICY],
             note="Give exactly one of the receipt argument or --inclusion. A signed label sets the exit code only "
                  "when the receipt's own is 0, by meaning: 2 broken, 3 not the signer you named, 4 unsupported."),
    _command("inspect", "Bounded local presentation of a receipt without verifying it.",
             {"stdout": ["prove.inspection.v1"]}, {"reads": "The receipt."}, arguments=[_RECEIPT]),
    _command("proof create", "Record an inclusion package for one attempt.",
             {"stdout": ["prove.command.v1"], "files": ["prove.inclusion.v1 at --out"]},
             {"reads": "The receipt.", "writes": "The file named by --out."}, arguments=[_RECEIPT],
             options=[_opt("--index", "Index of the item to include", required=True),
                      _opt("--out", "Package file to create", required=True),
                      _opt("--without-proofs", "Leave timestamp proofs out", value=False)]),
    _command("evidence export", "Save chain evidence from a Bitcoin node you control.",
             {"stdout": ["prove.command.v1"], "files": ["prove.chain.v1 at --out"]},
             {"reads": "The node config file.", "writes": "The file named by --out.",
              "network": "The Bitcoin RPC endpoint in the config."},
             options=[_opt("--bitcoin-rpc", "Node config file", required=True),
                      _opt("--height", "Block height to save; repeat for more", required=True),
                      _opt("--out", "Evidence file to create", required=True)]),
    _command("recover-seal", "Resume an interrupted seal.", {"stdout": ["prove.command.v1"]},
             {"reads": "The receipt.", "writes": "The receipt directory."}, arguments=[_RECEIPT]),
    _command("recover-lock", "Clear one abandoned lock you have looked at.", {"stdout": ["prove.command.v1"]},
             {"reads": "The receipt.", "writes": "Removes the lock file in the receipt."}, arguments=[_RECEIPT],
             options=[_opt("--observed-sha256", "Hash of the lock you inspected", required=True)]),
    _command("doctor", "Read-only installation and receipt diagnostics.", {"stdout": ["tallylock.doctor.v1"]},
             {"reads": "The installation and the optional receipt."},
             arguments=[_arg("receipt", "Receipt directory", required=False)]),
    _command("run", "Run your command once and record the attempt in the plan ledger.",
             {"stdout": ["tallylock.run.v1", "tallylock.import-check.v1"],
              "files": [".tallylock/plans/<id>/ledger.jsonl", ".tallylock/plans/<id>/attempts/<n>/"]},
             {"reads": "The git repository, config files and score file.",
              "writes": ".tallylock/plans in the repository, plus whatever your command writes.",
              "network": "OpenTimestamps calendars and two RFC 3161 timestamp services, in the background, unless "
                         "--no-anchor is given. Services given with --tsa take the place of the two, and are asked also with "
                         "--no-anchor. Your command may use the network."},
             arguments=[_arg("argv", "The command to run, after --", required=False)],
             options=[_opt("--outputs", "Folder of output files to record"), _opt("--score-file", "File holding the score"),
                      _opt("--config", "Config file to include in the plan; repeat for more"),
                      _opt("--new-record", "Start a new record for the same code and command. The old one stays, and later runs go "
                           "to the new one", value=False),
                      _opt("--max-attempts", "How many runs the plan allows, 100 by default. With the number of --repeat, a receipt "
                                             "shows that no run is missing"),
                      _opt("--no-anchor", "Skip the timestamp request", value=False),
                      _opt("--repeat", "Number of attempts to run"),
                      _opt("--setup", "Setup file: dataset, harness, model and decoding settings"),
                      _opt("--dataset", "Test set file: its name and SHA-256 are recorded in the plan's setup"),
                      _opt("--no-tsa", "Skip the instant timestamp services, also those given with --tsa", value=False),
                      _opt("--tsa", "Timestamp service URL, asked also with --no-anchor; repeat for more"),
                      _opt("--wait", "Longest time to wait for timestamps after the last run, in all: 1 to 600 seconds, default 30"),
                      _opt("--lock", "Lock file of an import plan (tallylock lock new)"),
                      _opt("--import", "Import the export the command writes: PROFILE:PATH[,PATH2]"),
                      _opt("--check", "With --lock and --import: check the export already at PATH against this "
                                      "plan without running the command; record nothing", value=False)],
             note="This runs the command you give it. Run only commands you trust. Options stand before the --. "
                  "In the report, unversioned names files that can change without a new version. "
                  "When your command fails, TallyLock records it and then exits with the command's own exit code, "
                  "or 128 plus the signal number if a signal stopped it. With --repeat, every attempt runs and the "
                  "exit code is the first failing attempt's. TallyLock's own errors keep the codes listed above. "
                  "Only an import that would most likely fail in every further attempt too stops them, such as a file that names "
                  "no locked case, is not at PATH or is not of this format. Then stopped in the report says how many ran. "
                  "With --lock and --import the attempt is completed exactly when the import succeeds, whatever the "
                  "exit code; a failed import is recorded as a failed attempt and exits 3 when the command exited 0. "
                  "The command must write the export file: one it left untouched fails. A cases-jsonl-v1 file that names "
                  "no run is committed after one added line that names it. "
                  "With --check, 0 when the import would succeed and 2 when it would fail."),
    _command("import", "Record one attempt from an existing export of Phoenix, LangSmith, Braintrust, DeepEval, "
                       "OpenTelemetry, Inspect AI or promptfoo, or from a cases JSONL file of your own, without running a "
                       "command.",
             {"stdout": ["tallylock.run.v1", "tallylock.import-check.v1"],
              "files": [".tallylock/plans/<id>/ledger.jsonl", ".tallylock/plans/<id>/attempts/<n>/"]},
             {"reads": "The git repository, the lock and the export files.",
              "writes": ".tallylock/plans in the repository, unless --check.",
              "network": "OpenTimestamps calendars and two RFC 3161 timestamp services, unless --no-anchor or --check is given. "
                         "Services given with --tsa take the place of the two, and are asked also with --no-anchor."},
             arguments=[_arg("profile", "Import profile"), _arg("paths", "Export file, or two files separated by a comma")],
             options=[_opt("--lock", "Lock file (tallylock lock new)", required=True),
                      _opt("--check", "Parse and print the case results, record nothing", value=False),
                      _opt("--new-record", "Start a new record for the same lock and the same code. The old one stays, and later "
                           "imports go to the new one", value=False),
                      _opt("--max-attempts", "Plan attempt limit"),
                      _opt("--no-anchor", "Skip the timestamp request", value=False),
                      _opt("--no-tsa", "Skip the instant timestamp services, also those given with --tsa", value=False),
                      _opt("--tsa", "Timestamp service URL, asked also with --no-anchor; repeat for more"),
                      _opt("--wait", "Longest time to wait for timestamps, in all: 1 to 600 seconds, default 30")],
             note="Imported scores, costs and human-intervention records are declared by the export, never checked. "
                  "Exit 0 when the import succeeded, 3 when it was recorded as a failed attempt; with --check, "
                  "0 when the import would succeed and 2 when it would fail."),
    _command("score", "Show the real score and claim line for a plan.",
             {"stdout": ["tallylock.score.v1", "tallylock.plan-list.v1"]},
             {"reads": "The git repository's plans.", "network": _HEAD_NETWORK},
             arguments=[_arg("plan_id", "The plan: its ID or the first characters of it, or the commit of a plan (default: the plan that ran last)",
                             required=False)],
             options=[_opt("--plan", "The same, as an option"),
                      _opt("--all", "List every plan of the repository with its command, commit, runs and score, the one that ran "
                                    "last first", value=False), _HEAD_ONLINE],
             note="With --online, exit code 3 means a completed timestamp proof failed its check."),
    _command("check", "Check a pasted claim line against this repository.", {"stdout": ["tallylock.claim-check.v1"]},
             {"reads": "The git repository's plans.", "network": _HEAD_NETWORK},
             arguments=[_arg("claim", "The claim line, in quotes")], options=[_HEAD_ONLINE],
             note="Exit code 3 means the claim did not match, the plan was not found, or, with --online, "
                  "a completed timestamp proof failed its check."),
    _command("refresh", "Recover, re-stamp and upgrade the timestamps of ledger heads.", {"stdout": ["tallylock.refresh.v1"]},
             {"reads": "The repository's plans.", "writes": "Timestamp files in .tallylock/plans.",
              "network": "Timestamp services and OpenTimestamps calendars."},
             options=[_opt("--plan", "Plan ID prefix. Then a timestamp is asked for even when the runs asked for none"),
                      _opt("--tsa", "Timestamp service URL to ask instead of the two standard ones; repeat for more"),
                      _opt("--wait", "Longest time to wait for the timestamps of each plan, in all: 1 to 600 seconds")],
             note="Without --plan, only what an earlier run asked for is asked for again. asked in the report is false for a plan whose "
                  "last run asked for no timestamp and which waits for none."),
    _command("export", "Copy one plan into a bundle that verifies on its own, or write an in-toto statement or "
                       "a single receipt file.",
             {"stdout": ["tallylock.export.v1"], "files": ["bundle folder with .tallylock/plans/<id>", "in-toto Statement v1 JSON",
                                                           "tallylock.receipt-file.v1 JSON"]},
             {"reads": "The repository's plan folder.", "writes": "The bundle folder, statement file or receipt file at --out."},
             arguments=[_arg("plan", "Plan ID prefix")],
             options=[_opt("--out", "Bundle folder or file to create; receipt files default to <plan8>.tallylock.json"),
                      _opt("--format", "What to write", choices=["bundle", "intoto", "receipt"]),
                      _opt("--label-title", "Receipt file label title, shown as not checked"),
                      _opt("--label-submitted-by", "Receipt file label submitter, shown as not checked"),
                      _opt("--label-link", "Receipt file label link; repeat for more"),
                      _opt("--with-outputs", "Receipt files: also include the bytes of every output file", value=False)],
             note="Bundles include the full stdout and stderr of every run. Read them before you publish. "
                  "Receipt files hold the plan, ledger, results, records and score files, and with --with-outputs "
                  "every output file too. Whoever has one can read the command, the results and the names of the cases and "
                  "files. Exit code 4 means the plan is unsupported or too large for one file, and nothing was written."),
    _command("registry add", "Verify a plan and add it to a registry folder.",
             {"stdout": ["tallylock.registry-entry.v1"]},
             {"reads": "The bundle or repository.",
              "writes": "entries/<plan_id> in the registry: entry.json and a receipt file, or the plan folder when the "
                        "plan cannot be one file."},
             arguments=[_arg("registry", "Registry folder"), _arg("source", "Bundle or repository"), _arg("plan", "Plan ID prefix")],
             options=[_opt("--title", "Entry title", required=True), _opt("--trust", "Trust level", required=True,
                                                                       choices=["anchored", "signed", "declared"]),
                      _opt("--submitted-by", "Who submitted it", required=True)],
             note="The entry's claim is the one in the plan's receipt file: one line, or the claim set of a plan with a lock."),
    _command("registry verify", "Re-verify every entry in a registry.", {"stdout": ["tallylock.registry-verification.v1"]},
             {"reads": "The registry folder."}, arguments=[_arg("registry", "Registry folder")],
             note="Exit code 3 means at least one entry failed, or an unfinished migrate left folders in entries/."),
    _command("registry migrate", "Turn every plan-folder entry that verifies into a receipt-file entry.",
             {"stdout": ["tallylock.registry-migration.v1"]},
             {"reads": "The registry folder.", "writes": "entries/<plan_id>/receipt.tallylock.json in place of the plan "
                                                         "folder, unless --dry-run."},
             arguments=[_arg("registry", "Registry folder")],
             options=[_opt("--dry-run", "Check every entry and write nothing", value=False)],
             note="Exit code 3 means at least one entry stayed a plan folder; the report says why."),
    _command("board", "Build a static board from a registry.", {"stdout": ["tallylock.board.v1"],
                                                               "files": ["index.html", "entries.json", "receipts/<plan8>.tallylock.json"]},
             {"reads": "The registry folder.", "writes": "index.html, entries.json and one receipt file per entry in --out."},
             arguments=[_arg("registry", "Registry folder")], options=[_opt("--out", "Folder for the site", required=True)]),
    _command("share", "Print a link that opens a receipt file in the browser verifier, alone or compared with an older one, and a "
                      "badge.",
             {"stdout": ["tallylock.share.v1"], "files": ["A small SVG at --badge"]},
             {"reads": "The receipt file, and the local git repository for the parts not given.",
              "writes": "Only the --badge file."},
             arguments=[_arg("receipt", "Receipt file")],
             options=[_opt("--baseline", "Receipt file of the older version: the link then compares the two. Both need a lock"),
                      _opt("--github", "OWNER/REPO on GitHub, default from the origin remote"),
                      _opt("--commit", "Full commit that holds the file, default the last one that changed it"),
                      _opt("--path", "Path in the repository, default from the file"),
                      _opt("--badge", "Write a badge SVG to this path")],
             note="It checks the receipt first and refuses one that fails. Nothing is sent anywhere."),
    _command("compare", "Compare two plans: same setup, and is the gap just noise?",
             {"stdout": ["tallylock.compare.v1", "tallylock.claim-compare.v2", "tallylock.claim-compare.v1"]},
             {"reads": "The repository's plans, or two receipt files with --claims."},
             arguments=[_arg("left", "The older plan: its ID or the first characters of it. With --claims also a receipt "
                                     "file"),
                        _arg("right", "The newer plan, given the same way")],
             options=[_opt("--claims", "Is each import claim worse than the baseline's by more than run-to-run noise "
                                       "and the baseline's tolerance? worse, unclear, not_worse, unknown or "
                                       "not_comparable", value=False),
                      _opt("--rule", "With --claims: noise (default) asks whether chance explains the difference; "
                                     "exact is the 0.2 rule, where any drop is worse", choices=["noise", "exact"]),
                      _opt("--min-detectable", "With --claims: the share of the cases that may break outright without "
                                               "this check usually noticing (default 0.10)")],
             note="Without --claims the exit code is 0 whatever the scores say: compare informs, and tallylock gate "
                  "blocks. With --claims, exit 3 when a claim is worse, unknown or not comparable and 0 otherwise. unclear "
                  "exits 0: it looks worse, but not by more than noise. Fewer than 3 completed runs of a version is "
                  "unknown."),
    _command("gate", "Release check: compare a candidate receipt file with the baseline release's and block when a "
                     "claim is worse by more than run-to-run noise.",
             {"stdout": ["tallylock.release-gate.v2", "tallylock.release-gate.v1"],
              "files": ["Markdown job summary at --summary-md", "Markdown pull request comment at --comment-md"]},
             {"reads": "The candidate, baseline and anchor receipt files, the release list, context and earlier-plans "
                       "files, and the ledger store folder.",
              "writes": "Only the --summary-md and --comment-md files."},
             arguments=[_arg("candidate", "The new version's receipt file, not a plan ID. Write it with: tallylock export "
                                          "PLAN_ID --format receipt")],
             options=[_opt("--baseline", "The old version's receipt file, written the same way"),
                      _opt("--releases", "No baseline file: JSON list of {tag, draft, prerelease, ancestor, has_asset} "
                                         "to decide first adoption or not found. no_results true beside them: that receipt cannot be a "
                                         "baseline"),
                      _opt("--no-baseline", "Compare nothing, on purpose", choices=["not_requested"]),
                      _opt("--candidate-commit", "The release commit; the candidate plan head must equal it"),
                      _opt("--baseline-commit", "The baseline release commit; the baseline plan head must equal it"),
                      _opt("--baseline-ancestor", "Record that the caller checked a file baseline's ancestry",
                           value=False),
                      _opt("--require-immutable-baseline", "A mutable baseline release blocks", value=False),
                      _opt("--anchor", "Anchor receipt file: a second comparison that must also pass"),
                      _opt("--anchor-commit", "The anchor release commit; the anchor plan head must equal it"),
                      _opt("--anchor-ancestor", "Record that the caller checked the anchor commit is an ancestor of "
                                                "the candidate commit; without it the anchor blocks", value=False),
                      _opt("--store", "Restored ledger store folder (read only)"),
                      _opt("--earlier-plans", "JSON list of {plan_id, head}: stored plans since the baseline"),
                      _opt("--on-earlier-blocked", "What earlier blocked plans do", choices=["warn", "block"]),
                      _opt("--allow-unknown", "Comma list of claim types whose unknown state only warns; it never "
                                              "waives the 3 runs of each version"),
                      _opt("--on-lock-change", "What a lock change does: block (default), accept:DIGEST for this one lock of the candidate, with "
                                               "its whole SHA-256 as the gate and tallylock lock new print it, accept:none for a "
                                               "candidate without a lock, or accept for any change"),
                      _opt("--on-tolerance-widen", "What a wider candidate tolerance does", choices=["block", "accept"]),
                      _opt("--max-failed-runs", "Most failed attempts the candidate may hold (default 0)"),
                      _opt("--on-identical", "What identical case results do; default note, or warn with --rule exact",
                           choices=["note", "warn", "block"]),
                      _opt("--on-no-baseline", "What a missing baseline does", choices=["block", "first-only", "pass"]),
                      _opt("--no-require-timestamp", "Do not require a checked RFC 3161 token on the newest head",
                           value=False),
                      _opt("--allow-dirty", "Tracked changes in the candidate plan only warn", value=False),
                      _opt("--record-only", "Check the candidate file and record it; compare nothing", value=False),
                      _opt("--context", "JSON object of declared strings shown and never trusted (repository, ref, "
                                        "sha, run_id, run_attempt, run_url, event, baseline_tag, baseline_immutable, "
                                        "ledger_store, anchor_tag, baseline_branch, receipt_url, lock_path, import_path)"),
                      _opt("--summary-md", "Write the GitHub job summary to this file"),
                      _opt("--name", "The gate's name, a-z, 0-9 and -, default release"),
                      _opt("--rule", "noise (default) blocks only what run-to-run noise does not explain; exact is the "
                                     "0.2 rule and writes the v1 report", choices=["noise", "exact"]),
                      _opt("--min-detectable", "The share of the cases that may break outright without this check "
                                               "usually noticing (default 0.10); when it could be more, the claim is "
                                               "too_few_runs. For a plain score: how large a drop may look like noise, "
                                               "as a share of the baseline's score"),
                      _opt("--on-unclear", "What a claim does that looks worse but not by more than noise (default "
                                           "warn)", choices=["warn", "block"]),
                      _opt("--score-direction", "Gate the plain score of plans without a lock: which way is better",
                           choices=["higher", "lower"]),
                      _opt("--score-tolerance", "How far the mean plain score may move the wrong way, a decimal "
                                                "(default 0)"),
                      _opt("--on-command-change", "What a different command does to a plain-score comparison (default "
                                                  "block)", choices=["block", "accept"]),
                      _opt("--on-dataset-unknown", "What plain-score plans do that do not record the SHA-256 of their "
                                                   "dataset (default warn)", choices=["warn", "block"]),
                      _opt("--comment-md", "Write a one-screen pull request comment to this file"),
                      _opt("--earlier-verdicts", "JSON list of {run_id, run_attempt, verdict}: earlier checks of the "
                                                 "same commit, shown in the comment; verdict is pass, blocked, "
                                                 "recorded or no_answer")],
             note="Runs no git, no network and no eval. Exit 0 pass or recorded, 3 blocked, 2 invalid arguments, 5 a "
                  "file that cannot be read."),
    _command("merge-ledger", "Merge every plan of one ledger folder into another, append only.",
             {"stdout": ["tallylock.merge-ledger.v1"]},
             {"reads": "The .tallylock/plans folders under --from and --into.",
              "writes": "New plans, attempts, head proofs and gate reports under --into, the ledger last; nothing with "
                        "--check."},
             options=[_opt("--from", "Folder whose .tallylock/plans are merged in", required=True),
                      _opt("--into", "Work tree or ledger store folder to merge into", required=True),
                      _opt("--check", "Write nothing; also require every plan and file of --into to still be in "
                                      "--from (a later store commit against an earlier one)", value=False),
                      _opt("--redact", "Store new attempts redacted: no stdout, stderr or export files, listed in "
                                       "attempts/<id>/redacted.json", value=False)],
             note="Exit 3 with reason ledger_conflict when a ledger line, manifest or stored file would change or "
                  "disappear. .tallylock/staging is never copied."),
    _command("lock new", "Write a lock for imports: the locked regression set, the pass rule and the cost and "
                          "intervention rules.", {"stdout": ["tallylock.lock-new.v1"], "files": ["lock JSON at --out"]},
             {"reads": "The cases, pass rule and optional rule files.", "writes": "The file named by --out."},
             options=[_opt("--profile", "Import profile", required=True, choices=["phoenix-experiment-v1",
                      "langsmith-runs-v1", "braintrust-events-v1", "deepeval-test-run-v1", "otlp-json-v1", "cases-jsonl-v1",
                      "inspect-log-v1", "promptfoo-results-v1", "deepeval-test-run-v2"]),
                      _opt("--cases", "JSON array of case ID strings"),
                      _opt("--cases-from", "Take the case IDs from a reference export of the profile"),
                      _opt("--name", "Name of the regression set", required=True),
                      _opt("--pass-rule", "JSON file {conditions: [...]}. Needed, except for cases-jsonl-v1 (default: pass is "
                                          "true), promptfoo-results-v1 and deepeval-test-run-v2 (default: success is true)"),
                      _opt("--cost", "JSON file {currency, basis, scope}"),
                      _opt("--interventions", "JSON file {matchers: [...]}"),
                      _opt("--options", "JSON file of profile options (OpenTelemetry: case_id_attribute, cost_attribute)"),
                      _opt("--tolerance", "JSON file {pass_rate, cost_per_finished_task, intervention_rate}"),
                      _opt("--tool-ref", "The tool's dataset name, ID and version, shown as declared"),
                      _opt("--content-sha256", "SHA-256 of a dataset file you hold, shown as declared"),
                      _opt("--out", "Lock file to write", required=True),
                      _opt("--replace", "Write over the file at --out when it is a lock, and over no other file, and say which cases are gone "
                                        "and which are new", value=False)],
             note="Never reads the network and never runs a command. Write decimals as strings."),
    _command("adapters import", "Read another tool's records and label what they prove.",
             {"stdout": ["tallylock.adapter-import.v1"]}, {"reads": "The log or bundle file."},
             arguments=[_arg("kind", "inspect or proofbundle"), _arg("path", "Log or bundle file")],
             note="Inspect logs are declared records. proofbundle files are checked for signatures and anchors."),
    _command("label sign", "Sign a receipt file with a keyless Sigstore signature: a signed label that says "
             "'tested by the builder' (needs tallylock[sign]).",
             {"stdout": ["tallylock.label-sign.v1"], "files": ["<receipt>.label.sigstore.json, or --out"]},
             {"reads": "The receipt file, an identity token (a file, TALLYLOCK_IDENTITY_TOKEN, the CI token, or a "
                       "browser sign-in) and, with --git-tag, the git repository.",
              "writes": "The label file, never over an existing file.",
              "network": "Sigstore's TUF repository, Fulcio, Rekor and the timestamp authority. Signing writes the "
                         "identity, the time and the receipt file's SHA-256 to a public log forever."},
             arguments=[_arg("receipt", "Receipt file to sign")],
             options=[_opt("--out", "Label file to write"),
                      _opt("--identity-token-file", "File holding one OIDC token; never pass a token as an argument"),
                      _opt("--git-tag", "Tag in the current repository whose commit must be the plan head"),
                      _opt("--git-tag-ref", "refs/tags/NAME, with --git-tag-object, for callers without a checkout"),
                      _opt("--git-tag-object", "The tag object (or commit) that --git-tag-ref names"),
                      _opt("--staging", "Sign with Sigstore's staging instance", value=False),
                      _opt("--public-log-ok", "Consent to the public log without a terminal prompt", value=False)],
             note="Signs only receipt files that pass integrity and are supported. kind is always builder."),
    _command("label verify", "Check a signed label against a receipt file and the signer you name, offline.",
             {"stdout": ["tallylock.label-verify.v1"]},
             {"reads": "The receipt file, the label file and the trust root.", "network": _LABEL_NETWORK},
             arguments=[_arg("receipt", "Receipt file"), _arg("signed_label", "Signed label file")],
             options=list(_LABEL_POLICY),
             note="Exactly one policy: --identity with --issuer, --github, or --any-identity. Exit 3 means signed, "
                  "but not by the signer you named."),
    _command("demo", "Play a toy eval in a temporary git repository of its own: run, score, check and a gate that stops a "
                     "planted regression. No network.",
             {"stdout": ["tallylock.demo.v1"], "files": ["the whole demo folder, only with --keep"]},
             {"writes": "A temporary folder that is deleted at the end, or the folder named by --keep. Never your "
                        "repository or your git configuration."},
             options=[_opt("--keep", "New or empty folder to work in and leave behind")]),
    _command("capabilities", "Print every command as machine-readable JSON.", {"stdout": ["tallylock.capabilities.v1"]},
             {"reads": "Nothing."}),
    _command("agent-guide", "Print the guide for AI assistants.", {"stdout": ["tallylock.agent-guide.v1"]},
             {"reads": "The packaged guide."}),
]
_DATA = {"format": FORMAT, "tool": "tallylock",
         "common_options": [_opt("--json", "Print one JSON report line", value=False),
                            _opt("--human", "Print a short plain-language summary", value=False)],
         "exit_codes": _EXIT_CODES, "commands": _COMMANDS,
         "notes": ["Give at most one of --json and --human. Without either, output is JSON when piped.",
                   "With JSON output, a report that has errors also writes the first one to stderr, as one line of plain text. "
                   "A failed run, a receipt that does not pass and a blocked gate are answers, and write no such line.",
                   "Every listed command is available in this version."]}


def capabilities() -> dict:
    return json.loads(capabilities_json())


def capabilities_json() -> str:
    return json.dumps(_DATA, indent=2, ensure_ascii=True) + "\n"
