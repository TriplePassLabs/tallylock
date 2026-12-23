# Import fixtures

One folder per import profile. Each README says exactly how its files were made: tool versions, commands, date,
and which fields of the profile the files hold. The profiles are in `docs/roadmap/V0.2_STEP2_IMPORTS_CLAIMS.md` (Part 2)
and `docs/roadmap/V0.3_IMPORT_PROFILES.md`.

| Folder | Profile | Source |
|---|---|---|
| `phoenix/` | `phoenix-experiment-v1` | Recorded from Arize Phoenix 23.0.0 on 2026-12-17 |
| `deepeval/` | `deepeval-test-run-v1`, `deepeval-test-run-v2` | Recorded from DeepEval 4.3.7 on 2026-12-17 and, in `v2/`, on 2026-12-23 |
| `otlp/` | `otlp-json-v1` | Recorded through the OpenTelemetry Collector contrib 0.167.0 on 2026-12-17 |
| `langsmith/` | `langsmith-runs-v1` | Provisional: hand-built to the langsmith 0.17.0 SDK schemas, not yet checked against a real export |
| `braintrust/` | `braintrust-events-v1` | Provisional: hand-built to the Braintrust OpenAPI spec at 2caa006, not yet checked against a real export |
| `inspect/` | `inspect-log-v1` | Recorded from Inspect AI 0.3.298 on 2026-12-21, scrubbed |
| `promptfoo/` | `promptfoo-results-v1` | Recorded from promptfoo 0.128.0 on 2026-12-21, scrubbed |

`cases-jsonl-v1` needs no fixture: any script can write it, and its vectors are written by hand.

Scrubbed means that `scrub.py` replaced the home folder, the user name and the host name of the recording machine. Hashes
are of the scrubbed files.

The recordings ran on a Mac (Apple silicon, macOS, Python 3.12.16) with local servers only: no LLM calls, no API
keys and no paid services. The "agents" are tiny arithmetic functions over 5 to 8 cases with deliberate failures,
and every evaluator is code or a mock model. The importer vectors under `tests/vectors/import/` use these files as their
`pos-real-...` cases.
