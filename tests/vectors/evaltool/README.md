# Metrics that are not the same on both sides

`metrics-changed.json` pins one sentence: what `tallylock gate`, `tallylock compare --claims` and the check page say when the
DeepEval metrics that decide about the cases of both sides are not the same (docs/PROTOCOL.md, "The profile
deepeval-test-run-v2"). Two programs have to say the same words, `tallylock.evaltool` and the page's `noise.js` and `words.js`.

Each entry has `before` and `now`, one side each: `case_ids` as in its lock, and `runs`, the `metrics` and `case_metrics` of
each completed run's `tool` part. `text` is the sentence, or null when there is nothing to say. The texts were typed by hand.
