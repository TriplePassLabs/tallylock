# promptfoo fixture: `promptfoo-results-v1`

Recorded on 2026-12-21 from promptfoo 0.128.0 (`npx promptfoo@0.128.0`) with providers and graders that are small local
files: no key, no paid call. Telemetry, update checks, sharing and remote generation were switched off, and the two
servers listened on 127.0.0.1 only.

How: `bash run_promptfoo.sh PROMPTFOO OUT` from an empty working folder. It ends with `../scrub.py`, which replaces the
home folder, the user name and the host name and changes nothing else. The files here, and every hash of them, are the
scrubbed ones.

| File | What it is |
|---|---|
| `one-run-1.json` | `one.yaml`: eight tests, one provider, one prompt |
| `one-run-2.json` | the same again; `arith-2` is answered wrong |
| `rated.json` | run 2 exported again after `arith-2` was marked as passed by hand. `rate.js` sends the request that promptfoo's web viewer sends. Its `evalId` is still run 2's |
| `first-five.json` | `--filter-first-n 5` |
| `repeat-2.json` | `--repeat 2`: refused with `import_wrong_shape` |
| `grid.json` | `grid.yaml`: two providers, two prompts, and tests with no description |
| `cached.json` | the second run of `cached.yaml` with the cache on, as it is by default: refused with `import_bad_value` |

What the tests show: `arith-3` a grading model whose answer is not a verdict (`graderError`); `arith-4` an assertion
set; `arith-5` a JavaScript assertion that throws, which promptfoo records as a failed assertion; `arith-6` no cost;
`arith-7` metadata from the provider, `{"handoff": "human"}`; `arith-8` a provider error (`failureReason` 2).

Not recorded, covered by hand-made vectors: other results versions, and rows with an object left out.
