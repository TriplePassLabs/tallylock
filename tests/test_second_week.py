"""What a developer missed in the second week: names after the first run, a title on a receipt, and one pass rate in percent."""
import json
import shlex
import subprocess
import sys

import pytest

from tallylock import cli, share
from test_cli_tally import call
from test_first_day import commit, human, locked, repo, run  # noqa: F401 - repo and locked are fixtures


LEAVES_OUT = """
import json, sys
missing, errors = json.loads(sys.argv[2]), json.loads(sys.argv[3])
with open("results.jsonl", "w") as out:
    for n in range(12):
        if n not in (missing if sys.argv[1] == "1" else []):
            out.write(json.dumps({"case": n, "pass": True, **({"error": "no answer"} if n in errors else {})}) + chr(10))
"""
GOES_ON = ("The other {} now. To stop here, press Ctrl-C. The run that is under way then counts as failed, so begin again with --new-record.\n")
OPTIONS = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl"]


@pytest.mark.parametrize("missing, errors, said", [
    ([3], [], "Run 1 gave no result for 1 case of the lock (3). It counts as failed."),
    ([3, 7], [], "Run 1 gave no result for 2 cases of the lock (3, 7). They count as failed."),
    ([1, 2, 3, 4], [], "Run 1 gave no result for 4 cases of the lock (1, 2, 3 and 1 more). They count as failed."),
    ([], [5], "Run 1 gave an error for 1 case of the lock (5). It counts as failed."),
    ([3], [5], "Run 1 gave no result for 1 case of the lock (3) and an error for 1 (5). They count as failed."),
    ([3], [4, 5], "Run 1 gave no result for 1 case of the lock (3) and an error for 2 (4, 5). They count as failed."),
    ([], [], None),
])
def test_after_the_first_run_the_cases_without_a_result_are_named(locked, capsys, missing, errors, said):
    """Before the others cost time and money."""
    command = [*OPTIONS, "--", sys.executable, "-c", LEAVES_OUT, "{seed}", json.dumps(missing), json.dumps(errors)]
    code, _, err = run(capsys, "--repeat", "3", *command)
    assert code == 0 and err.count("press Ctrl-C") == (said is not None)
    if said is not None:
        between = err[:err.index("The other ")]
        assert between.startswith(f"tallylock: warning: {said}\n") and GOES_ON.format("2 runs start") in err
    # The last run has no other one behind it, and one run alone none at all.
    err = run(capsys, *command)[2]
    assert "press Ctrl-C" not in err and " gave " not in err


def test_the_warning_between_two_runs_counts_one(locked, capsys):
    err = run(capsys, "--repeat", "2", *OPTIONS, "--", sys.executable, "-c", LEAVES_OUT, "{seed}", "[3]", "[]")[2]
    assert GOES_ON.format("run starts") in err


def test_after_a_first_run_that_failed_no_case_is_named(locked, capsys):
    script = f"import sys\nif sys.argv[1] == '1':\n    print('{{', file=open('results.jsonl', 'w'))\nelse:\n    exec({LEAVES_OUT!r})"
    code, out, err = run(capsys, "--repeat", "2", *OPTIONS, "--", sys.executable, "-c", script, "{seed}", "[]", "[]")
    assert code == 3 and "Ran 2 times: 1 finished, 1 failed." in out and " gave " not in err and "press Ctrl-C" not in err


def test_a_long_name_of_a_case_is_cut(repo, capsys):
    name = "is the refund paid within 14 days when the parcel came back damaged"
    script = ("import json, sys\nwith open('results.jsonl', 'w') as out:\n"
              f"    for case in ['a', {name!r}][:2 if sys.argv[1] == '0' else 1]:\n        out.write(json.dumps({{'case': case, 'pass': True}}) + chr(10))")
    subprocess.run([sys.executable, "-c", script, "0"], check=True)
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n", "--out", "lock.json")[0] == 0
    err = run(capsys, "--repeat", "2", *OPTIONS, "--", sys.executable, "-c", script, "{seed}")[2]
    assert f"Run 1 gave no result for 1 case of the lock ('{name[:57]}...')." in err


FAILS = "import sys\nif sys.argv[1] in sys.argv[2:]:\n    sys.exit(4)\nprint('tallylock: score=0.5')"


def test_a_record_with_a_failed_run_says_what_gate_asks_for(repo, capsys):
    """The outage was days ago, and the runs after it went well. Only gate said that the version cannot pass like this."""
    said = " of {} failed, so tallylock gate needs --max-failed-runs {} to let this version pass."
    few = " of {} failed. tallylock gate needs at least 3 finished runs, and --max-failed-runs {}, to let this version pass."
    now = "\nThis record now has {} runs. {} 5 or more finished runs give a useful range.\n"
    command = ["--", sys.executable, "-c", FAILS, "{seed}", "1", "7"]
    code, out, _ = run(capsys, "--repeat", "2", *command)
    assert code == 4 and now.format(2, f"1{few.format('them', 1)}") in out
    code, out, _ = run(capsys, *command)
    assert code == 0 and f"\nRun 3 of this record finished. 1{few.format('its 3 runs', 1)}\n" in out
    # Five runs, four of them finished: too few for a range, as score says too.
    out = run(capsys, "--repeat", "2", *command)[1]
    assert now.format(5, f"1{said.format('them', 1)}") in out
    assert "The range comes from only 4 scored runs; 5 or more make it useful." in human(capsys, "score")[1]
    out = run(capsys, *command)[1]
    assert "Run 6 of this record finished. 1 of its 6 runs failed, so" in out
    # The run that fails itself says what it always said.
    code, out, _ = run(capsys, *command)
    assert code == 4 and "\nRun 7 of this record failed (exit code 4).\n" in f"\n{out}" and "--max-failed-runs" not in out
    out = run(capsys, "--repeat", "2", *command)[1]
    assert f"\nThis record now has 9 runs. 2{said.format('them', 2)}\nNext: tallylock score\n" in out
    # And gate does what it says.
    plan = call(capsys, "score", "--json")[1]["plan"]["plan_id"]
    assert human(capsys, "export", plan, "--format", "receipt", "--out", "new.json")[0] == 0
    for allowed, blocks in ((1, True), (2, False)):
        code, report, _ = call(capsys, "gate", "new.json", "--no-baseline", "not_requested", "--no-require-timestamp", "--score-direction", "higher",
                               "--max-failed-runs", str(allowed), "--json")
        assert ("too_many_failed_runs" in [item["code"] for item in report["reasons"]]) is blocks and (code == 3) is blocks
    assert "9 runs, 2 failed" in human(capsys, "score", "--all")[1]


def test_an_import_after_one_that_failed_says_it_too(locked, capsys):
    argv = ["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", "--no-anchor", "--no-tsa", "--human"]
    ends = []
    for missing in ("[3]", "[3]", "[4]"):  # The second file is the first one again.
        subprocess.run([sys.executable, "-c", LEAVES_OUT, "1", missing, "[]"], check=True)
        cli.main(argv)
        ends.append(capsys.readouterr().out.splitlines()[0])
    assert ends[0] == "Run 1 of this record finished." and ends[1].startswith("Import failed: import_duplicate_export.")
    assert ends[2] == ("Run 3 of this record finished. 1 of its 3 runs failed. tallylock gate needs at least 3 finished runs, and --max-failed-runs 1, "
                       "to let this version pass.")


@pytest.mark.parametrize("options, said", [
    (["--repeat", "2"], "This record now has 2 runs. All of them failed.\n"),
    (["--repeat", "2", "--max-attempts", "1"], "This record now has 1 run. It failed.\n")])
def test_where_all_runs_failed_there_is_nothing_for_gate(repo, capsys, options, said):
    out = run(capsys, *options, "--", sys.executable, "-c", FAILS, "{seed}", "1", "2")[1]
    assert f"\n{said}" in out and "--max-failed-runs" not in out and "useful range" not in out


RULED = """
import json, sys
with open("results.jsonl", "w") as out:
    for n in range(12):
        out.write(json.dumps({"case": n, "pass": True, "scores": {"right": 0.5 if n == 4 else 1}}) + chr(10))
"""
APART = "In 1 case your lock says fail and your eval says pass"


def test_where_the_lock_and_the_tool_do_not_agree_is_said(repo, capsys):
    (repo/"eval.py").write_text(RULED)
    subprocess.run([sys.executable, "eval.py"], check=True)
    (repo/"rule.json").write_text('{"conditions": [{"name": "right", "source": "any", "test": ">=", "value": "1"}]}')
    assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n", "--pass-rule",
                "rule.json", "--out", "lock.json")[0] == 0
    commit("one")
    err = run(capsys, "--repeat", "2", *OPTIONS, "--", sys.executable, "eval.py")[2]
    [line] = [line for line in err.splitlines() if "your lock says" in line]
    assert line.startswith(f"tallylock: note: {APART}, in every run: 4. ")
    out = human(capsys, "score")[1].splitlines()
    assert line.removeprefix("tallylock: note: ") in out
    assert call(capsys, "score", "--json")[1]["tool_note"] == line.removeprefix("tallylock: note: ")
    # An export that somebody imports has it too.
    code = cli.main(["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", "--no-anchor", "--no-tsa", "--human"])
    assert code == 0 and f"tallylock: note: {APART}: 4. " in capsys.readouterr().err


def test_where_they_agree_nothing_is_said(locked, capsys):
    err = run(capsys, *OPTIONS, "--", sys.executable, "cases.py", "results.jsonl", "12")[2]
    assert "your lock says" not in err and call(capsys, "score", "--json")[1]["tool_note"] is None


UNTITLED = 'This receipt has no title that says what was measured. '


def test_a_receipt_without_a_title_is_noticed(repo, capsys):
    plan = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--", sys.executable, "evals/mine.py")[1]["plan_id"]
    here = ["--github", "a/b", "--commit", "a" * 40, "--path", "x.json"]
    advice = f'{UNTITLED}To give it one, export it again: tallylock export {plan[:8]} --format receipt --label-title "Support assistant, version B" --out titled.json'
    code, out, _ = human(capsys, "export", plan, "--format", "receipt")
    assert code == 0 and advice in out.splitlines()
    code, out, _ = human(capsys, "share", f"{plan[:8]}.tallylock.json", *here)
    assert code == 0 and advice in out.splitlines()
    assert call(capsys, "share", f"{plan[:8]}.tallylock.json", *here, "--json")[1]["title_note"] == advice
    # The command works as it is printed, and then nothing is missing.
    code, out, _ = human(capsys, *shlex.split(advice.partition(": tallylock ")[2]))
    assert code == 0 and UNTITLED not in out
    assert UNTITLED not in human(capsys, "share", "titled.json", *here)[1]
    assert call(capsys, "export", plan, "--format", "receipt", "--label-submitted-by", "me", "--out", "b.json", "--json")[1]["title_note"].startswith(UNTITLED)
    # The title of another receipt, taken over by hand, is one.
    doc = json.loads((repo/"b.json").read_bytes())
    assert share.untitled(doc) and share.untitled({**doc, "label": {**doc["label"], "title": "TallyLock plan 00000000"}}) is None


def test_with_a_lock_score_is_a_pass_rate_in_percent_and_one_line_to_paste(locked, capsys):
    script = "import json, sys\nwith open('results.jsonl', 'w') as out:\n    for n in range(12):\n        out.write(json.dumps({'case': n, 'pass': n >= int(sys.argv[1])}) + chr(10))"
    for repeat, said in ((1, "Best 91.7%. Real pass rate 91.7% (one scored run, no range yet)."),
                         (1, "Best 91.7%. Real pass rate 87.5%. Two scored runs are too few to tell how far the pass rate moves; 5 or more make a useful range."),
                         (1, "Best 91.7%. Real pass rate 83.3% ± 20.8 points. The range comes from only 3 scored runs; 5 or more make it useful.")):
        assert run(capsys, *OPTIONS, "--", sys.executable, "-c", script, "{seed}")[0] == 0
        lines = human(capsys, "score")[1].splitlines()
        assert lines[1] == said
        assert [line for line in lines if line.startswith("Claim line to paste")] == [
            "Claim line to paste (values recorded in the export format, not checked as true):"]
        assert lines[-1].startswith("pass rate 0.") and not [line for line in lines if " best of " in line]
    report = call(capsys, "score", "--json")[1]
    assert report["claim"].startswith("0.917 best of 3 runs; adjusted 0.833 ") and report["claim_set"] == lines[-1]
    assert report["plan"]["mean_display"] == "0.833" and human(capsys, "check", report["claim"])[0] == 0 == human(capsys, "check", report["claim_set"])[0]


@pytest.mark.parametrize("segments, said", [(1, "- worst: claimed 0.9, recorded 0.8"), (2, "- segment 2 worst: claimed 0.9, recorded 0.8")])
def test_check_names_the_part_of_a_line_that_has_several(segments, said):
    from tallylock import render
    reasons = [{"segment": segments, "field": "worst", "claimed": "0.9", "actual": "0.8"}]
    assert render._check({"verdict": "mismatch", "reasons": reasons, "segments": [{}] * segments}) == ["Claim does not match the recorded runs:", said]


def test_only_all_or_nothing_reads_as_that(locked, capsys):
    from tallylock import render
    plan = {"best": {"numerator": 1, "denominator": 1}, "mean": {"numerator": 1999, "denominator": 2000}, "scored": 5, "interval": {},
            "best_display": "1.000", "mean_display": "1.000"}
    assert render._best({**plan, "interval": {"half_width": "0.01"}}, "0.010", locked=True) == "Best 100.00%. Real pass rate 99.95% ± 1.0 point."
    assert render._best({**plan, "interval": {"half_width": "0.01"}}, "0.010") == "Best 1.000. Real score 1.000 ± 0.010."


def test_without_a_lock_score_stays_as_it_was(repo, capsys):
    assert run(capsys, "--", sys.executable, "evals/mine.py")[0] == 0
    lines = human(capsys, "score")[1].splitlines()
    assert lines[1:3] == ["Best 0.500. Real score 0.500 (one scored run, no range yet).", "Claim line to paste:"]


def test_a_record_whose_imports_do_not_hold_keeps_the_plain_line(locked, capsys, monkeypatch):
    from tallylock import claims
    assert run(capsys, *OPTIONS, "--", sys.executable, "-c", LEAVES_OUT, "1", "[]", "[]")[0] == 0
    real = claims.repo_attempts
    monkeypatch.setattr(claims, "repo_attempts", lambda *args: (*real(*args)[:2], None))
    lines, report = human(capsys, "score")[1].splitlines(), call(capsys, "score", "--json")[1]
    assert report["claim_set"] is None and lines[lines.index("Claim line to paste:") + 1] == report["claim"]


def test_a_locked_record_without_a_finished_run_has_the_plain_line(locked, capsys):
    assert run(capsys, *OPTIONS, "--", sys.executable, "-c", "pass")[0] == 3
    lines = human(capsys, "score")[1].splitlines()
    assert lines.count("Claim line to paste:") + lines.count("Claim line to paste (values recorded in the export format, not checked as true):") == 1
