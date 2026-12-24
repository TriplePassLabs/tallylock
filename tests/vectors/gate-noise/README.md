# Release gate vectors for the noise rule (0.3, spec Parts 1, 2.1 and A-5)

`tallylock gate` with the default `--rule noise` and its `tallylock.release-gate.v2` report. Written by `tests/vectors/make_noise_vectors.py`; `tests/test_gate_noise.py` runs every case through the real command line and checks byte-identical regeneration. The folders have the layout of `tests/vectors/gate/`, which holds the 0.2 cases and runs with `--rule exact`.

`expected.json` holds the verdict, the exit code, every reason with its sentence, the claim states and the whole `compare` object. For a plan without a lock, `compare.score` is the claim object of `tests/vectors/noise/README.md` with `unscored` added (completed runs without a score, per side), and `compare.setup` names what differs by field name only: `command_changed`, `blocking`, `baseline_only` (recorded by the baseline and not by the candidate, which blocks), `changed` and `dataset_known`.

A `lock_changed` between two locks also holds `cases`, the names of the cases that only one of them has. `metrics_changed` and `tool_disagrees` can hold `parts`: the sentence with its names, where text and name take turns. No sentence in `detail` ever holds a name.

`never_passed` lists the cases that passed in no run, and `new_lock` is there when the comment gives the commands for a new lock. A reason `cases_not_locked` says in `new_cases` whether these cases are new.

`baseline_days_older` is there when the baseline's last run is more than a week older than the candidate's, by checked timestamps on both sides.

`expected-summary.md` and `expected-comment.md` are the exact bytes of `--summary-md` and `--comment-md` where the case asks for them. In the comment, text from a file stands only inside code spans. A command that installs TallyLock names version `0.0.0` in these files, so that they stay the same from one release to the next.
