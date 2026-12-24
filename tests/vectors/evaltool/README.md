# What a receipt holds of DeepEval itself

Two lists for the profile `deepeval-test-run-v2` (docs/PROTOCOL.md, "The profile deepeval-test-run-v2"). `tallylock` and the
check page read both, and both were typed by hand.

`metrics-changed.json` pins two sentences: what `tallylock gate`, `tallylock compare` and the page say when the metrics
that decide about the cases of both sides are not the same, and what they say when the metrics of a run are not on record.
Each entry has `before` and `now`, one side each: `case_ids` as in its lock, and `runs`, the `metrics` and `case_metrics` of
each completed run's `tool` part. A run can also have the `verdict` of each case. Without it, a case is missing where
`case_metrics` has null, and passed otherwise. `text` is the sentence of the command line, or null when there is nothing to
say. The page writes "the" in place of "your", because its reader is not always the person whose eval it is.

`tool-part.json` pins the closed form of the `tool` part. Each entry has three columns of the case results of a lock with
three cases, and `field`: the name of the first thing that is wrong, or null when nothing is.
