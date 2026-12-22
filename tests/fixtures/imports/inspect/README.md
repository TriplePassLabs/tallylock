# Inspect AI fixture: `inspect-log-v1`

Recorded on 2026-12-21 from Inspect AI 0.3.298 (`pip install inspect-ai==0.3.298`) with Inspect's own mock model:
no network, no key, no paid call.

How: `bash run_inspect.sh PYTHON OUT` from an empty working folder. It runs `record.py`, which evaluates the task in
`arith.py` (eight sums with a fixed table of answers), converts one `.eval` log, and then runs `../scrub.py`. The
scrubber replaces the home folder, the user name and the host name and changes nothing else. The files here, and every
hash of them, are the scrubbed ones.

| File | What it is |
|---|---|
| `run-1.json` | the eight samples |
| `run-2.json` | the same task again; `arith-2` is answered wrong |
| `edited.json` | run 2 after a person changed `arith-2` from `I` to `C` (`edit_score`) and marked `arith-1` as not valid (`invalidate_samples`). Its `eval_id` is still run 2's |
| `first-two.json` | a run with `sample_id` set to the first two samples: every other case is missing |
| `two-epochs.json` | `epochs=2`: refused with `import_wrong_shape` |
| `no-samples.json` | `log_samples=False`, so the file has no `samples`: refused with `import_wrong_shape` |

What the samples show: `arith-1` metadata `{"handoff": "human"}`; `arith-3` a scorer that gave no verdict (`NaN`);
`arith-4` the value `P`; `arith-5` a tool call with an approval event; `arith-6` the value `N` and a second model with
no price, so an unknown cost; `arith-7` a scorer that raised, which Inspect records as the sample's `error`, and an
`info` event with the source `human-handoff`; `arith-8` a solver that raised. The scorer `rubric` gives an object value.

The run also wrote the same task as a `.eval` archive and converted it with `inspect log convert --to json`. That file
is a run of its own, so it is not kept here. It gave the same verdicts, errors, costs and interventions as `run-1.json`.

Not recorded, covered by hand-made vectors: `error_retries`, log version 1, the status `started`, and infinite scores.
