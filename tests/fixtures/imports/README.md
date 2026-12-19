# Import fixtures (0.2 step 2)

One folder per import profile. Each README says exactly how its files were made: tool versions, commands, date,
and which fields of the profile's table in `docs/roadmap/V0.2_STEP2_IMPORTS_CLAIMS.md` (Part 2) the files hold.

| Folder | Profile | Source |
|---|---|---|
| `phoenix/` | `phoenix-experiment-v1` | Recorded from Arize Phoenix 23.0.0 on 2026-12-17 |
| `deepeval/` | `deepeval-test-run-v1` | Recorded from DeepEval 4.3.7 on 2026-12-17 |
| `otlp/` | `otlp-json-v1` | Recorded through the OpenTelemetry Collector contrib 0.167.0 on 2026-12-17 |
| `langsmith/` | `langsmith-runs-v1` | Provisional: hand-built to the langsmith 0.17.0 SDK schemas, not yet checked against a real export |
| `braintrust/` | `braintrust-events-v1` | Provisional: hand-built to the Braintrust OpenAPI spec at 2caa006, not yet checked against a real export |

The recordings ran on a Mac (Apple silicon, macOS, Python 3.12.16) with local servers only: no LLM calls, no API
keys and no paid services. The "agents" are tiny arithmetic functions over 5 to 8 cases with deliberate failures,
and every evaluator is code. The importer vectors under `tests/vectors/import/` use these files as their
`pos-real-...` cases.
