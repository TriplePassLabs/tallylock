"""When the eval does not run: a side without results, with too few or with mostly errors (0.3.7)."""
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

from gate_receipts import A, B, C, GATES, GENERATOR, HERE, ON_MAIN, STORED, WORKFLOW, codes, first, judged, made, paragraphs, rows
from tallylock import cli, gate, gatewords


MISSING = "the results file{} was missing, was older than the run, or could not be read"
LATEST = " `.latest_run_full.json`"


# No results at all.

OPTIONS = [{}, {"max_failed_runs": 5}, {"max_failed_runs": 99, "on_no_baseline": "pass", "on_unclear": "note", "on_lock_change": "accept",
                                        "allow_unknown": ("pass_rate", "cost", "interventions")},
           {"record_only": True, "max_failed_runs": 5}, {"baseline": "not_requested", "max_failed_runs": 5}]


@pytest.mark.parametrize("rule", ["noise", "exact"])
@pytest.mark.parametrize("before", [True, False], ids=["with-a-baseline", "without"])
@pytest.mark.parametrize("options", OPTIONS, ids=lambda options: "-".join(options) or "defaults")
def test_without_a_single_result_the_check_is_red_whatever_an_option_says(options, before, rule):
    """max-failed-runs: 5 was the advice after five runs that died, and it made the check green."""
    report = judged(made(C, [], dead=5), made(B) if before else None, rule=rule, **options)
    assert (report["verdict"], report["code"]) == ("blocked", 3)
    if rule == "noise":
        assert codes(report) == {"no_results": "block"} and report["compare"] is report["baseline"] is report["no_baseline"] is None
    else:  # The older rule keeps the reasons that it always had, and has a new one where it had none.
        assert "block" in {codes(report).get(code) for code in ("no_results", "too_many_failed_runs", "claim_unknown", "no_baseline")}
        assert ("no_results" in codes(report)) is ([item["code"] for item in report["reasons"] if item["severity"] == "block"] == ["no_results"])


def test_an_eval_that_only_gave_errors_is_red_in_the_same_way():
    dead = made(C, rows(*["eeeee"] * 16))
    for rule in ("noise", "exact"):
        for options in OPTIONS:
            report = judged(dead, None, rule=rule, **options)
            assert report["verdict"] == "blocked" and codes(report)["mostly_errors"] == "block", (rule, options)
    # The rule of 0.2 has no other reason: before, this was green as a first adoption and as a recorded run.
    assert [item["code"] for item in judged(dead, None, rule="exact", record_only=True)["reasons"]] == ["mostly_errors"]


def test_the_exact_rule_does_not_say_that_it_compared_them():
    said = "One side has too few results that can be compared, so this check does not say whether anything got worse."
    for bad in ([], rows(*["eeeee"] * 16)):
        for report in (judged(made(C, bad, dead=5), None, rule="exact", record_only=True), judged(made(C, bad, dead=5), made(B), rule="exact", max_failed_runs=9),
                       judged(made(C), made(B, bad, dead=5), rule="exact")):
            assert report["verdict"] == "blocked"
            assert report["trust"][0] == said or {"no_results", "mostly_errors", "baseline_no_results", "baseline_mostly_errors"}.isdisjoint(codes(report))
    assert judged(made(C, [], dead=5), None, rule="exact", record_only=True)["trust"][0] == said


@pytest.mark.parametrize("cases, most", [
    # Exactly half is enough since 0.3.10, and one result less is not.
    (["eeeee"] * 8 + ["11111"] * 8, True), (["eeeee"] * 7 + ["eeee1"] + ["11111"] * 8, False), (["eeeee"] * 8 + ["e1111"] + ["11111"] * 7, True),
    # With 1 of 16 cases in every results file, a first check was green and a later version was "better".
    (["mmmmm"] * 15 + ["11111"], True), (["mmmmm"] * 8 + ["11111"] * 8, True), (["mmmmm"] * 7 + ["mmmm1"] + ["11111"] * 8, False), (["mmmmm"] * 8 + ["m1111"] + ["11111"] * 7, True),
    # Both together.
    (["mmmmm"] * 4 + ["eeeee"] * 4 + ["11111"] * 8, True), (["mmmmm"] * 4 + ["eeeee"] * 3 + ["eeee1"] + ["11111"] * 8, False), (["mmmmm"] * 4 + ["eeeee"] * 4 + ["m0000"] + ["11111"] * 7, True),
    (["mmmmm"] * 15 + ["eeeee"], True)])
def test_half_of_the_results_decides(cases, most):
    for rule in ("noise", "exact"):
        now, before = judged(made(C, rows(*cases)), None, rule=rule, baseline="not_requested"), judged(made(C), made(B, rows(*cases)), rule=rule)
        assert ("mostly_errors" in codes(now)) is most
        others = {code for code, severity in codes(before).items() if severity == "block"} - {"baseline_mostly_errors"}
        assert ("baseline_mostly_errors" in codes(before)) is (most and (rule == "noise" or not others))
        assert not most or now["verdict"] == before["verdict"] == "blocked"


def test_a_baseline_full_of_errors_makes_nothing_better():
    """Every candidate looked better beside it, with a warning only."""
    old = made(B, rows(*["eeeee"] * 9, *["11111"] * 7))
    for rule, words in (("noise", "45 of 80 baseline results are errors, so there is nothing to compare with: the eval got no answer or no score there."),
                        ("exact", "Half or more of the baseline's case results are errors or missing, so there is nothing to compare with.")):
        report = judged(made(C), old, rule=rule)
        assert report["verdict"] == "blocked"
        assert [item["detail"] for item in report["reasons"] if item["code"] == "baseline_mostly_errors"] == [words]
    report = judged(made(C), old)
    assert report["compare"] is None and report["baseline"]["results"]["errors"] == 45
    assert first(report) == "### TallyLock: most results before are errors (45 of 80), so the check fails"
    # And so does an anchor, with a code of its own.
    report = judged(made(C), made(B), anchor=made(A, [], dead=5))
    assert codes(report)["anchor_baseline_no_results"] == "block" and report["anchor"]["compare"] is None
    assert report["anchor"]["failures"][0]["runs"] == report["anchor"]["runs"] == 5
    assert [item["detail"] for item in report["reasons"] if item["code"] == "anchor_baseline_no_results"] == [
        f"None of the 5 anchor runs gave results, so there is nothing to compare with. In 5 of 5 anchor runs, {MISSING.format('')}."]


# What the first line says.

KEY = "That can be the key, the service, or a version that stops at these cases."
CUT = "That can be a run that stopped early or ran only some of the cases."
# The comment has the commands for that instead (0.3.8).
RUN = f"{CUT} If the others were taken out of the eval or have another name now, write a new lock."


@pytest.mark.parametrize("cases, line, words, detail", [
    (["mmmmm"] * 15 + ["11111"], "most results are missing (75 of 80)", f"The results file had no result for these cases. {CUT}",
     f"75 of 80 candidate results are missing, so there is nothing to compare: the results file had no result for these cases. {RUN}"),
    (["mmmmm"] * 5 + ["eeeee"] * 5 + ["11111"] * 6, "most results are errors or missing (50 of 80)",
     f"25 are errors: the eval got no answer or no score there. {KEY} 25 are missing: the results file had no result for these cases. {CUT}",
     "50 of 80 candidate results are errors or missing, so there is nothing to compare. 25 are errors: the eval got no answer or no score there. "
     f"{KEY} 25 are missing: the results file had no result for these cases. {RUN}"),
    # At exactly half, "most" would not be true. Half of them are missing here, and with the errors it is most of them.
    (["mmmmm"] * 8 + ["11111"] * 8, "half of the results are missing (40 of 80)", f"The results file had no result for these cases. {CUT}",
     f"40 of 80 candidate results are missing, so there is nothing to compare: the results file had no result for these cases. {RUN}"),
    (["mmmmm"] * 4 + ["eeeee"] * 4 + ["11111"] * 8, "half of the results are errors or missing (40 of 80)",
     f"20 are errors: the eval got no answer or no score there. {KEY} 20 are missing: the results file had no result for these cases. {CUT}",
     "40 of 80 candidate results are errors or missing, so there is nothing to compare. 20 are errors: the eval got no answer or no score there. "
     f"{KEY} 20 are missing: the results file had no result for these cases. {RUN}"),
    (["mmmmm"] * 8 + ["1111e", *["11111"] * 7], "most results are errors or missing (41 of 80)",
     f"1 is an error: the eval got no answer or no score there. {KEY} 40 are missing: the results file had no result for these cases. {CUT}",
     "41 of 80 candidate results are errors or missing, so there is nothing to compare. 1 is an error: the eval got no answer or no score there. "
     f"{KEY} 40 are missing: the results file had no result for these cases. {RUN}"),
    # One kind alone is more than half, so it is the one to look at.
    (["mmmmm"] * 14 + ["1111e", "11111"], "most results are missing (70 of 80)", f"The results file had no result for these cases. {CUT}",
     f"70 of 80 candidate results are missing, so there is nothing to compare: the results file had no result for these cases. {RUN}"),
    (["mmmmm"] * 15 + ["1111e"], "most results are missing (75 of 80)", f"The results file had no result for these cases. {CUT}",
     f"75 of 80 candidate results are missing, so there is nothing to compare: the results file had no result for these cases. {RUN}"),
    # Nothing but errors and holes.
    (["mmmmm"] * 15 + ["eeeee"], "no case passed or failed in any of the 5 runs",
     f"5 are errors: the eval got no answer or no score there. {KEY} 75 are missing: the results file had no result for these cases. {CUT}",
     "80 of 80 candidate results are errors or missing, so there is nothing to compare. 5 are errors: the eval got no answer or no score there. "
     f"{KEY} 75 are missing: the results file had no result for these cases. {RUN}"),
    (["m"] * 15 + ["e"], "no case passed or failed in the only run",
     f"1 is an error: the eval got no answer or no score there. {KEY} 15 are missing: the results file had no result for these cases. {CUT}",
     "16 of 16 candidate results are errors or missing, so there is nothing to compare. 1 is an error: the eval got no answer or no score there. "
     f"{KEY} 15 are missing: the results file had no result for these cases. {RUN}")])
def test_results_that_are_missing_are_no_results(cases, line, words, detail, monkeypatch):
    """A run that pytest -x or -k cut short."""
    # What the eval said about its errors, in a way that is no pass rule.
    monkeypatch.setattr(gate._Side, "results", _with_task_errors(gate._Side.results))
    report = judged(made(C, rows(*cases)), None, on_no_baseline="pass")
    assert first(report) == f"### TallyLock: {line}, so the check fails" and paragraphs(report)[1] == words
    assert [item["detail"] for item in report["reasons"] if item["code"] == "mostly_errors"] == [detail]
    before = judged(made(C), made(B, rows(*cases)))
    old = line.replace("results are", "results before are") if "results are" in line else f"{line} before"
    assert first(before) == f"### TallyLock: {old}, so the check fails" and before["compare"] is None
    assert paragraphs(before)[1] == f"There is nothing to compare with. {words.replace(f' {KEY}', '').replace(f' {CUT}', '')}"


def _with_task_errors(real):
    def results(side):
        found = real(side)
        return {**found, "error_codes": {"task_error": found["errors"]}} if found and found.get("errors") else found
    return results


def side(runs, gave, errors=0, results=0, missing=0):
    return {"runs": runs, "failures": [{"reason": "results_file", "runs": runs - gave}] if runs > gave else [],
            "results": {"runs": gave, "results": results, "errors": errors, "missing": missing}}


@pytest.mark.parametrize("runs, plain, before, terminal", [
    (1, "the only run", "the only run before", "the only candidate run"), (2, "either of the 2 runs", "either of the 2 runs before", "either of the 2 candidate runs"),
    (5, "any of the 5 runs", "any of the 5 runs before", "any of the 5 candidate runs")])
def test_no_results_in_words(runs, plain, before, terminal):
    assert gatewords.nothing(runs, "", "") == f"no results from {plain}"
    assert gatewords.nothing(runs, "", " before") == f"no results from {before}"
    assert gatewords.nothing(runs, "candidate ", "") == f"no results from {terminal}"


@pytest.mark.parametrize("found, words", [
    (side(5, 5, 80, 80), "every case ended in an error in all 5 runs"), (side(2, 2, 32, 32), "every case ended in an error in both runs"),
    (side(1, 1, 16, 16), "every case ended in an error in the only run"),
    # Not all runs finished.
    (side(5, 3, 48, 48), "every case ended in an error in all 3 runs that finished"), (side(5, 2, 32, 32), "every case ended in an error in both runs that finished"),
    (side(5, 1, 16, 16), "every case ended in an error in the one run that finished"),
    # A case without a result did not end in an error.
    (side(5, 5, 60, 80, 20), "no case passed or failed in any of the 5 runs"), (side(2, 2, 30, 32, 2), "no case passed or failed in either of the 2 runs"),
    (side(1, 1, 15, 16, 1), "no case passed or failed in the only run"), (side(5, 1, 15, 16, 1), "no case passed or failed in the one run that finished"),
    (side(5, 5, 0, 80, 75), "most results are missing (75 of 80)"), (side(5, 5, 30, 80, 20), "most results are errors or missing (50 of 80)"),
    (side(5, 5, 41, 80, 20), "most results are errors (41 of 80)"),
    (side(5, 5, 48, 80), "most results are errors (48 of 80)"), (side(5, 3, 47, 48), "most results are errors (47 of 48)")])
def test_errors_in_words(found, words):
    assert gatewords.erring(found, "", "") == words
    last = words.replace(" that finished", " before that finished") if "that finished" in words else words.replace("results are", "results before are")
    assert gatewords.erring(found, "", " before") == (last if last != words else f"{words} before")


def test_every_answer_without_results_fits_the_first_line_and_the_heading():
    """The action reads both. A parenthesis is new, for the number of errors."""
    word = r"[a-z][a-z0-9 ,()]*"
    seen = set()
    for now, before in ((made(C, [], dead=5), None), (made(C, rows(*["eeeee"] * 16)), None), (made(C, rows(*["eeeee"] * 9, *["11111"] * 7)), None),
                        (made(C, rows(*["11"] * 16), dead=3), made(B)), (made(C), made(B, rows(*["11"] * 16), dead=3)), (made(C), made(B, [], dead=5))):
        report = judged(now, before)
        seen.add(re.fullmatch(rf"### TallyLock: ({word}), so the check fails", first(report))[1])
        assert re.fullmatch(rf"## TallyLock release check: blocked, {word}\.", gate.summary(report, {}).splitlines()[0])
        assert gate.human_lines(report)[0] == gate.summary(report, {}).splitlines()[0].removeprefix("## ")
    assert seen == {"no results from any of the 5 runs", "every case ended in an error in all 5 runs", "most results are errors (45 of 80)",
                    "only 2 of the 5 runs gave results", "only 2 of the 5 runs before gave results", "no results from any of the 5 runs before"}


def test_beside_an_anchor_the_side_before_is_the_baseline():
    report = judged(made(C), made(B, rows(*["11"] * 16), dead=3), anchor=made(A))
    assert first(report) == "### TallyLock: only 2 of the 5 runs in the baseline gave results, so the check fails"
    assert f"In 3 of 5 runs in the baseline, {MISSING.format(LATEST)}." in gate.comment(report)


# One or two runs with results.

def test_too_few_runs_with_results_are_not_too_few_runs():
    """Five runs were asked for and two gave results. "Record 5 runs of each version" was no help."""
    now, why = made(C, rows(*["11"] * 16), dead=3), f"In 3 of 5 {{}}runs{{}}, {MISSING}."
    report = judged(now, made(B))
    said = f"Only 2 of the 5 candidate runs gave results, and an answer needs at least 3 on each side. {why.format('candidate ', '', '')}"
    assert {item["detail"] for item in report["reasons"] if item["code"] == "too_few_runs"} == {said}
    assert first(report) == "### TallyLock: only 2 of the 5 runs gave results, so the check fails"
    assert paragraphs(report)[1] == ("An answer needs at least 3 runs with results on each side, and there are 5 before and 2 now. "
                                     + why.format("", " now", LATEST))
    assert "Record 5 runs of each version" not in "\n".join([gate.comment(report), gate.summary(report, {}), *gate.human_lines(report)])
    # The other side.
    report = judged(made(C), made(B, rows(*["11"] * 16), dead=3))
    assert paragraphs(report)[1] == ("An answer needs at least 3 runs with results on each side, and there are 2 before and 5 now. "
                                     + why.format("", " before", LATEST))
    # Nobody asked for more, on the other side: then that is said too.
    report = judged(now, made(B, rows(*["11"] * 16)))
    assert paragraphs(report)[1].endswith(f"{why.format('', ' now', LATEST)} Record 5 runs of each version.")
    assert next(item["detail"] for item in report["reasons"] if item["code"] == "too_few_runs") == (
        f"{said} There are only 2 baseline runs, and an answer needs at least 3 on each side. Record 5 runs of each version.")
    # And where nothing failed, the old words stay.
    report = judged(made(C, rows(*["11"] * 16)), made(B))
    assert paragraphs(report)[1] == "Too few runs to judge: 5 completed runs before and 2 now, and each side needs at least 3. Record 5 runs of each version."


@pytest.mark.parametrize("options, lost, severity", [
    ({}, 3, "block"), ({"on_no_baseline": "pass"}, 3, "block"), ({"baseline": "not_requested"}, 3, "warn"), ({"record_only": True}, 3, "warn"),
    # So few were asked for, so nothing is wrong yet.
    ({}, 0, "warn"), ({"on_no_baseline": "pass"}, 0, "warn"), ({"record_only": True}, 0, "warn")])
def test_alone_one_or_two_runs_with_results_stop_it_only_when_others_failed(options, lost, severity):
    now = made(C, rows(*["11"] * 16), dead=lost)
    report = judged(now, None, max_failed_runs=lost, **{"on_no_baseline": "first-only", **options})
    assert codes(report)["few_results"] == severity and (report["verdict"] == "blocked") is (severity == "block")
    [item] = [item for item in report["reasons"] if item["code"] == "few_results"]
    words = (f"Only 2 of the 5 candidate runs gave results, and an answer needs at least 3 on each side. In 3 of 5 candidate runs, {MISSING.format('')}."
             if lost else "There are only 2 candidate runs, and an answer needs at least 3 on each side. Record 5 runs of each version.")
    assert item["detail"] == words
    if options == {"record_only": True}:  # A warning is not the answer.
        assert first(report) == "### TallyLock: recorded, not compared, so the check passes"
    # Beside another reason that stops the check, it is no news that so few were asked for.
    assert ("few_results" in codes(judged(now, None, max_failed_runs=lost, on_no_baseline="block"))) is (lost > 0)
    # Enough of them, or none: then it is not this.
    for other in (made(C, rows(*["111"] * 16), dead=2), made(C, [], dead=5)):
        assert "few_results" not in codes(judged(other, None, max_failed_runs=5, **options))


def test_one_reason_is_enough_for_a_version_without_usable_results():
    report = judged(made(C, rows(*["ee"] * 16), dead=3), made(B), max_failed_runs=3)
    assert codes(report) == {"mostly_errors": "block"} and "Only 2 of the 5" not in "\n".join(gate.human_lines(report))
    # What it says of the runs that failed is not said again below it.
    for now, before, side in ((made(C, [], dead=5), made(B), "candidate"), (made(C), made(B, [], dead=5), "baseline")):
        report = judged(now, before)
        for text in ("\n".join(gate.human_lines(report)), gate.summary(report, {})):
            assert text.count(f"In 5 of 5 {side} runs, ") == 1 and f"0 of 5 {side} runs" not in text


def test_after_a_lock_change_that_is_accepted_too_few_results_still_stop_it():
    now = made(C, rows(*["11"] * 15), dead=3)  # One case is gone.
    report = judged(now, made(B), on_lock_change="accept", max_failed_runs=3)
    assert codes(report)["lock_changed"] == "warn" and codes(report)["few_results"] == "block"
    assert codes(judged(made(C, rows(*["11111"] * 15)), made(B), on_lock_change="accept")).keys() == {"lock_changed"}


# Plain scores.

def test_a_run_without_a_score_is_no_result_once_a_direction_is_given():
    none, some = made(C, scores=[None] * 5), made(C, scores=[(9, 10), (8, 10), None, None], dead=1)
    old = made(B, scores=[(9, 10)] * 4)
    for before in (None, old):
        report = judged(none, before, score_direction="higher", max_failed_runs=5)
        assert codes(report) == {"no_results": "block"} and report["candidate"]["completed"] == 5
    # It can have printed one that is none, such as -0.5 or nan.
    assert "In 5 of 5 candidate runs, the command gave no score that TallyLock can read." in report["reasons"][0]["detail"]
    assert "Let your eval print its score on a line of its own, for example `tallylock: score=0.74`. A score is 0 or more." in paragraphs(report)
    # Without a direction nobody compares scores.
    assert "no_results" not in codes(judged(none, None, record_only=True))
    assert "few_results" not in codes(judged(made(C, scores=[(9, 10)] * 2, dead=3), None, record_only=True))
    # A lock says itself what passes, so the runs under it need no score.
    assert codes(judged(made(C), made(B), score_direction="higher")).keys() == codes(judged(made(C), made(B))).keys()
    report = judged(some, old, score_direction="higher", max_failed_runs=1)
    assert first(report) == "### TallyLock: only 2 of the 5 runs gave results, so the check fails"
    assert ("In 2 of 5 runs now, the command gave no score that TallyLock can read. In 1 of 5 runs now, the command ended with exit code 1."
            in gate.comment(report))
    dead = judged(made(C, scores=[], dead=2), None, score_direction="higher")
    assert paragraphs(dead)[1:3] == ["In both runs, the command ended with exit code 1.",
                                     "An eval that prints its score must end with exit code 0, also when cases fail."]


# What to do.

@pytest.mark.parametrize("context, log, errors", [
    (HERE, *["Next: repair it and record the runs again, as a new record (tallylock run --new-record)."] * 2),
    (WORKFLOW, "Next: open the log of this check. It says for each run what was wrong. Repair it and push again, or run the workflow again if it was an outage.",
     "Next: open the log of this check. It holds what your eval printed. Repair it and push again, or run the workflow again if it was an outage."),
    # A stored record can hold the runs of an earlier workflow run, whose log is another one.
    (STORED, "Next: open the log of this check. It says what was wrong in each run that it made. These runs stay in the stored record when the workflow "
             "runs again, so repair it and make a new commit.",
     "Next: open the log of this check. It holds what your eval printed. These runs stay in the stored record when the workflow runs again, so repair "
     "it and make a new commit.")])
def test_the_step_after_a_version_without_results(context, log, errors):
    few = made(C, rows(*["11"] * 16), dead=3)
    for now, before, step in ((made(C, [], dead=5), None, log), (few, None, log), (few, made(B), log), (made(C, rows(*["eeeee"] * 16)), None, errors)):
        report = judged(now, before, context=context, on_no_baseline="pass")
        assert paragraphs(report).count(step) == gate.summary(report, {}).splitlines().count(step) == gate.human_lines(report).count(step) == 1
    # When the side before is the one, that has to be recorded again. The terminal and the summary say it in the sentence about that side.
    old = "Record the baseline again, as a new record (tallylock run --new-record)."
    for before in (made(B, [], dead=5), made(B, rows(*["11"] * 16), dead=3), made(B, rows(*["eeeee"] * 16)), made(B, rows(*["mmmmm"] * 15, "11111"))):
        for branch, again in ((None, "Next: record the baseline again, or compare with another one."),
                              ("main", "Next: run the workflow again on `main`. That records the baseline again.")):
            report = judged(made(C), before, context=context and {**context, "baseline_branch": branch})
            texts = [gate.comment(report), gate.summary(report, {}), "\n".join(gate.human_lines(report)).replace("on main.", "on `main`.")]
            step, there = again if context else "Next: record the baseline again, or compare with another one.", [1, *[int(context is not None)] * 2]
            assert [text.count(step) for text in texts] == there == [text.count("Next: ") for text in texts]
            assert (old in texts[2]) is (context is None)
    # A branch says nothing about a workflow when no workflow made this check.
    assert "Next: record the baseline again, or compare with another one." in gate.comment(judged(made(C), made(B, [], dead=5), context={"baseline_branch": "main"}))
    # And nothing when too few were asked for.
    assert "Next: " not in gate.comment(judged(made(C, rows(*["11"] * 16)), made(B), context=context))


def test_beside_an_anchor_the_first_line_is_explained_first():
    """Too few runs of the baseline gave results, this version is worse than the release, and one of its cases did not run."""
    report = judged(made(C, rows(*["11111"] * 10, *["00000"] * 5, "mmmmm")), made(B, rows(*["11"] * 16), dead=3), ON_MAIN, anchor=made(A))
    seen = paragraphs(report)
    assert first(report) == "### TallyLock: only 2 of the 5 runs in the baseline gave results, so the check fails"
    assert seen[1].startswith("An answer needs at least 3 runs with results on each side, and there are 2 in the baseline and 5 now. In 3 of 5 runs in the baseline, ")
    assert seen[2].startswith("Compared with the older release, the pass rate fell from 100.0% to 62.5%.")
    place = seen.index("Next: run the workflow again on `main`. That records the baseline again.")
    assert seen[place + 1].startswith("1 case has no result now. Did you take it out on purpose? ") and gate.comment(report).count("Next: ") == 1


def test_an_old_release_is_not_recorded_again():
    report = judged(made(C), made(B), HERE, anchor=made(A, rows(*["11"] * 16), dead=3))
    detail = next(item["detail"] for item in report["reasons"] if item["code"] == "anchor_too_few_runs")
    assert "Only 2 of the 5 anchor runs gave results" in detail and "again" not in detail
    # When enough of its runs gave results, the others are said where nobody has to do anything about them.
    report = judged(made(C), made(B), anchor=made(A, dead=1))
    line = f"5 of 6 anchor runs gave results. In 1 of 6 anchor runs, {MISSING.format(LATEST)}."
    assert report["verdict"] == "pass" and line in gate.summary(report, {}).splitlines() and line.replace("`", "") in gate.human_lines(report)


def test_too_few_runs_now_are_said_once_beside_an_anchor():
    few, line = made(C, rows(*["11"] * 16), dead=3), "- Fails the check: Compared with the older release: Only 2 of the 5 candidate runs gave results"
    report = judged(few, made(B), anchor=made(A))
    text = gate.comment(report)
    assert codes(report)["anchor_too_few_runs"] == "block" and "Compared with the older release" not in text and text.count("In 3 of 5 runs now, ") == 1
    # What is wrong with the anchor nobody else says.
    old = made(A, rows(*["11"] * 16), dead=3)
    text = gate.comment(judged(few, made(B), anchor=old))
    assert text.count(line) == 1 and "Only 2 of the 5 runs of that release gave results, and an answer needs at least 3 on each side. In 3 of 5 runs of that release, " in text
    assert gate.comment(judged(made(C), made(B), anchor=old)).count("- Fails the check: Compared with the older release: Only 2 of the 5 runs of that release gave results") == 1


@pytest.mark.parametrize("before", [([], 5), (rows(*["11"] * 16), 3), (rows(*["eeeee"] * 16), 0)])
def test_a_failed_run_now_is_named_beside_a_baseline_without_results(before):
    """It stops the check too, and nobody should learn that only after the baseline is repaired."""
    text = gate.comment(judged(made(C, dead=1), made(B, before[0], dead=before[1])))
    assert text.count("- Fails the check: 1 of the 6 runs of this version failed, and none may fail.") == text.count(f"n 1 of 6 runs{' now' if len(before[0]) == 2 else ''}, ") == 1
    assert text.count("To let 1 failed run pass, add this line:") == 1


@pytest.mark.parametrize("before", [([], 5), (rows(*["eeeee"] * 16), 0)])
def test_a_baseline_without_results_does_not_hide_what_is_wrong_now(before):
    """The step is about the newer version, and the comment has to say what is wrong with that."""
    before, two = made(B, before[0], dead=before[1]), rows(*["11"] * 16)
    text = paragraphs(judged(made(C, two, dead=3), before))
    assert text[1].startswith("There is nothing to compare with. ") and text[2] == (
        f"Only 2 of the 5 runs now gave results, and an answer needs at least 3 on each side. In 3 of 5 runs now, {MISSING.format(' `.latest_run_full.json`')}.")
    assert text[3].startswith("Next: open the log of this check. ") and len(text) == 4
    # And so are failed runs beside others that gave only errors.
    [dead] = [part for part in paragraphs(judged(made(C), made(B, rows(*["eeeee"] * 16), dead=1))) if part.startswith("There is nothing to compare with. ")]
    assert dead.endswith(f" In 1 of 6 runs before, {MISSING.format(' `.latest_run_full.json`')}.")
    # An option lets them pass, and they are named all the same.
    for now, option, said in ((made(C, dead=1), 1, "Your 16 cases ran 5 times: 100.0% passed. 5 of 6 runs now gave results. In 1 of 6 runs now, "),
                              (made(C, two, dead=3), 3, "Only 2 of the 5 runs now gave results, and an answer needs at least 3 on each side. In 3 of 5 runs now, ")):
        assert [part for part in paragraphs(judged(now, before, max_failed_runs=option)) if part.startswith(said)] != []


@pytest.mark.parametrize("good, dead", [(good, dead) for good in range(6) for dead in range(1, 5)])
def test_max_failed_runs_is_named_only_where_it_helps(good, dead):
    """With the option as it is named, the check has to pass. The first repository that used it had a green check without a single result."""
    now, before = made(C, rows(*["1" * good] * 16) if good else [], dead=dead), made(B)
    report = judged(now, before)
    texts = [gate.comment(report), gate.summary(report, {}), "\n".join(gate.human_lines(report))]
    named = [f"max-failed-runs: {dead}" in text for text in texts]
    assert named == [good >= 3] * 3 and report["verdict"] == "blocked"
    after = judged(now, before, max_failed_runs=dead)
    assert ("too_many_failed_runs" not in codes(after)) and (after["verdict"] == "pass") is (good >= 3)
    if good >= 3:
        times = "Then one failed run passes" if dead == 1 else f"Then up to {dead} failed runs pass"
        place = paragraphs(report).index(f"To let {gatewords.counted(dead, 'failed run')} pass, add this line:")
        assert paragraphs(report)[place + 1:place + 3] == [f"```yaml\nmax-failed-runs: {dead}\n```", f"{times} in every later pull request too."]
        assert paragraphs(report)[place - 1] == (f"- Fails the check: {dead} of the {good + dead} runs of this version failed, and none may fail. If that was "
                                                 "an outage, run the workflow again.")


def test_no_option_is_named_for_too_few_scores_that_nobody_compares():
    report = judged(made(C, scores=[(9, 10)], dead=5), made(B))
    text = gate.comment(report)
    assert codes(report) == {"too_many_failed_runs": "block", "candidate_no_lock": "block"}
    assert "- Fails the check: 5 of the 6 runs of this version failed, and none may fail." in text
    assert "max-failed-runs" not in text + gate.summary(report, {}) + "\n".join(gate.human_lines(report))


def test_the_hint_stands_behind_the_runs_that_failed():
    text = gate.comment(judged(made(C, dead=1, profile="cases-jsonl-v1"), made(B, profile="cases-jsonl-v1")))
    assert text.index("1 run now failed, ") < text.index("That file needs one line for each case, ") < text.index("| | Result |")


def test_the_reasons_stand_beside_the_number_of_failed_runs():
    why = f"In 1 of 6 runs{{}}, {MISSING.format(LATEST)}."
    now = made(C, dead=1)
    assert f"1 run now failed, so it was not compared, and these numbers do not show it. {why.format(' now')}" in gate.comment(judged(now, made(B)))
    # Nothing was compared, so there are no numbers to stand beside.
    report = judged(now, None, record_only=True)
    assert paragraphs(report)[1] == f"- Warning: 1 of the 6 runs of this version failed. {why.format('')}"
    assert paragraphs(judged(now, None, max_failed_runs=0, on_no_baseline="pass"))[1].startswith(
        f"- Fails the check: 1 of the 6 runs of this version failed, and none may fail. {why.format('')} If that was an outage, ")


@pytest.mark.parametrize("options", [{}, {"record_only": True}, {"baseline": "not_requested"}, {"on_no_baseline": "pass"}, {"on_lock_change": "accept"}])
def test_runs_that_failed_are_said_in_every_answer_also_where_they_are_allowed(options):
    """With max-failed-runs: 5 and five dead runs of ten, the summary said nothing about them."""
    now = made(C, rows(*["11111"] * (15 if "on_lock_change" in options else 16)), dead=5)
    report = judged(now, made(B) if options.keys() <= {"on_lock_change"} else None, max_failed_runs=5, **options)
    assert report["verdict"] != "blocked"
    why = f"In 5 of 10 {{}}runs{{}}, {MISSING.format(LATEST)}."
    assert why.format("", " now") in gate.comment(report) or f"5 of 10 runs gave results. {why.format('', '')}" in gate.comment(report)
    assert f"5 of 10 candidate runs gave results. {why.format('candidate ', '')}" in gate.summary(report, {}).splitlines()
    plain = why.format("candidate ", "").replace("`", "")
    assert f"5 of 10 candidate runs gave results. {plain}" in gate.human_lines(report)
    # Said once, and not beside a reason that says it.
    blocked = judged(now, None, max_failed_runs=0, on_no_baseline="pass")
    for text in (gate.summary(blocked, {}), "\n".join(gate.human_lines(blocked)), gate.summary(report, {})):
        assert text.count("In 5 of 10 candidate runs, ") == 1
    # The side before.
    report = judged(made(C), made(B, dead=5))
    assert f"5 of 10 baseline runs gave results. {why.format('baseline ', '')}" in gate.summary(report, {}).splitlines()


def test_a_later_copy_of_the_record_is_judged_by_its_later_runs():
    """The runs that failed before belong to the side before."""
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 17)]), 10, C)
    before = made(C, rows(*["1111"] * 16), manifest=plan, n=10, dead=1)
    report = judged(made(C, rows(*["1111"] * 16), manifest=plan, n=10, dead=4), before, max_failed_runs=9)
    assert report["compare"]["same_plan"] and report["candidate"]["failures"][0]["runs"] == 3 and report["baseline"]["failures"][0]["runs"] == 1
    assert first(report) == "### TallyLock: no results from any of the 3 runs, so the check fails"
    assert paragraphs(report)[1] == ("An answer needs at least 3 runs with results on each side, and there are 4 before and 0 now. Both sides are one plan, so "
                                     f"only its later runs count as now. In 3 of 3 runs now, {MISSING.format(LATEST)}.")


def test_the_sentences_about_a_later_copy_count_its_later_runs(tmp_path, capsys):
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 17)]), 12, C)

    def copy(runs, dead=0):
        return made(C, rows(*["1" * runs] * 16), manifest=plan, n=12, first=GENERATOR.lost(1), dead=dead)
    before, why = copy(4), "In {} of 5 candidate runs, " + MISSING.format("") + "."
    # Behind five older runs, one of them dead, there are two with results and three without.
    [few] = {item["detail"] for item in judged(copy(6, 3), before)["reasons"] if item["code"] == "too_few_runs"}
    one = "Both files hold the same plan, so only its runs after the baseline's last one count for the candidate."
    assert few == f"Only 2 of the 5 candidate runs gave results, and an answer needs at least 3 on each side. {why.format(3)} {one}"
    # And four with results and one without.
    lines = gate.human_lines(judged(copy(8, 1), before, max_failed_runs=2))
    assert f"4 of 5 candidate runs gave results. {why.format(1)}".replace("file was", "file .latest_run_full.json was") in lines
    for name, data in (("old.json", before), ("new.json", copy(6, 3))):
        (tmp_path/name).write_bytes(data)
    assert cli.main(["compare", str(tmp_path/"old.json"), str(tmp_path/"new.json"), "--claims", "--human"]) == 3
    assert capsys.readouterr().out.splitlines()[1:3] == [few.replace("file was", "file .latest_run_full.json was").removesuffix(f" {one}"), one]


# The terminal: compare and score.

def test_compare_says_it_once_for_all_claims(tmp_path, capsys):
    few, dead = made(C, rows(*["11"] * 16), dead=3), made(C, [], dead=5)
    why = f"In {{}} of 5 {{}} runs, {MISSING.format(' .latest_run_full.json')}."
    again = "Record the baseline again, as a new record (tallylock run --new-record)."
    step = "Next: repair it and record the runs again, as a new record (tallylock run --new-record)."

    def said(before, now):
        for name, data in (("old.json", before), ("new.json", now)):
            (tmp_path/name).write_bytes(data)
        code = cli.main(["compare", str(tmp_path/"old.json"), str(tmp_path/"new.json"), "--claims", "--human"])
        lines = capsys.readouterr().out.splitlines()
        assert code == 3 and lines[-1] == "Exit code 3: nothing was compared." and lines[0].startswith("Before (the baseline): ")
        assert not any(title in "\n".join(lines) for title in ("Pass rate", "Cost per", "Human intervention", "Record 5 runs"))
        return lines[1:-3]
    nothing = f"None of the 5 {{}} runs gave results, so there is nothing to compare{{}}. {why}"
    only = f"Only 2 of the 5 {{}} runs gave results, and an answer needs at least 3 on each side. {why}"
    assert said(made(B), dead) == [nothing.format("candidate", "", 5, "candidate"), step]
    assert said(dead, made(B)) == [f"{nothing.format('baseline', ' with', 5, 'baseline')} {again}"]
    assert said(made(B), few) == [only.format("candidate", 3, "candidate"), step]
    assert said(few, made(B)) == [f"{only.format('baseline', 3, 'baseline')} {again}"]
    assert said(few, made(B, [], dead=5)) == [nothing.format("candidate", "", 5, "candidate"), step, f"{only.format('baseline', 3, 'baseline')} {again}"]


def test_compare_answers_when_enough_runs_gave_results_beside_failed_ones(tmp_path, capsys):
    for name, data in (("old.json", made(B, dead=2)), ("new.json", made(C, rows(*["11111"] * 12, *["00000"] * 4), dead=1))):
        (tmp_path/name).write_bytes(data)
    argv = ["compare", str(tmp_path/"old.json"), str(tmp_path/"new.json"), "--claims"]
    assert cli.main([*argv, "--human"]) == 3
    lines = capsys.readouterr().out.splitlines()
    assert lines[1].startswith("Pass rate: worse. The pass rate fell from 100.0% to 75.0%. ") and lines[3] == "Human intervention rate: not worse. 0.0% before, 0.0% after."
    assert lines[-3:] == ["Baseline: 7 runs, 5 completed, 2 failed.", "Candidate: 6 runs, 5 completed, 1 failed.",
                          "Exit code 3: at least one result is worse or unknown."]
    assert cli.main([*argv, "--json"]) == 3
    report = json.loads(capsys.readouterr().out)
    assert report["reason"] is None and {side: found[0]["runs"] for side, found in report["failures"].items()} == {"baseline": 2, "candidate": 1}


def test_compare_says_nothing_of_the_claims_when_most_results_are_none(tmp_path, capsys):
    """Beside a baseline full of errors every claim was "better"."""
    def said(before, now, *more):
        for name, data in (("old.json", before), ("new.json", now)):
            (tmp_path/name).write_bytes(data)
        argv = ["compare", str(tmp_path/"old.json"), str(tmp_path/"new.json"), "--claims", *more]
        codes = [cli.main([*argv, "--json"])]
        report = json.loads(capsys.readouterr().out)
        codes.append(cli.main([*argv, "--human"]))
        return codes, report, capsys.readouterr().out.splitlines()
    wrong, cut = made(C, rows(*["eeeee"] * 9, *["11111"] * 7), dead=1), made(B, rows(*["mmmmm"] * 16))
    again, step = "Record the baseline again, as a new record (tallylock run --new-record).", (
        "Next: repair it and record the runs again, as a new record (tallylock run --new-record).")
    none = {"state": "not_comparable"}
    codes, report, lines = said(made(B), wrong)
    assert codes == [3, 3] and report["reason"] == "mostly_errors" and [report[name] for name in ("pass_rate", "cost", "interventions")] == [none] * 3
    assert report["results"] == {"candidate": {"runs": 5, "cases": 16, "results": 80, "passed": 35, "errors": 45, "missing": 0,
                                               "error_codes": report["results"]["candidate"]["error_codes"]}}
    assert report["failures"]["candidate"][0]["runs"] == 1 and "error_results" not in report and report["candidate"]["compared"] == 0
    assert lines[1:] == [
        "45 of 80 candidate results are errors, so there is nothing to compare: the eval got no answer or no score there. That can be the key, the service, "
        "a version that stops at these cases, or a pass rule in the lock that asks for another score.",
        f"5 of 6 candidate runs gave results. In 1 of 6 candidate runs, {MISSING.format(' .latest_run_full.json')}.", step,
        "Baseline: 5 runs, 5 completed, 0 failed.", "Candidate: 6 runs, 5 completed, 1 failed.", "Exit code 3: nothing was compared."]
    codes, report, lines = said(cut, made(C))
    assert codes == [3, 3] and report["results"].keys() == {"baseline"} and "better" not in "\n".join(lines) and "failures" not in report
    assert lines[1:-3] == [f"80 of 80 baseline results are missing, so there is nothing to compare with: the results file had no result for these cases. {again}"]
    # Both sides, and beside one without any results.
    lines = said(cut, wrong)[2]
    assert [line.partition(" results ")[0] for line in lines[1:-3]] == ["45 of 80 candidate", f"5 of 6 candidate runs gave results. In 1 of 6 candidate runs, the",
                                                                        step, "80 of 80 baseline"]
    lines = said(made(B, [], dead=5), wrong)[2]
    assert lines[1].startswith("45 of 80 candidate results are errors") and lines[4].startswith("None of the 5 baseline runs gave results, ")
    # Too few runs, and what they gave are errors: that is what the gate says first.
    lines = said(made(B), made(C, rows(*["ee"] * 16), dead=3))[2]
    assert lines[1].startswith("32 of 32 candidate results are errors") and lines[2].startswith("2 of 5 candidate runs gave results. In 3 of 5 candidate runs, ")
    # Half of them are enough (0.3.10), one less is not, and the exact rule stays as it is.
    codes, report, lines = said(made(B), made(C, rows(*["eeeee"] * 8, *["11111"] * 8)))
    assert codes == [3, 3] and report["reason"] == "mostly_errors" and lines[1].startswith("40 of 80 candidate results are errors, so there is nothing to compare: ")
    codes, report, lines = said(made(B), made(C, rows(*["eeeee"] * 7, "eeee1", *["11111"] * 8)))
    assert report["reason"] is None and report["pass_rate"]["state"] == "worse" and "results" not in report and codes == [3, 3]
    assert "results" not in said(made(B), wrong, "--rule", "exact")[1]


def test_compare_counts_only_the_later_runs_of_one_record(tmp_path, capsys):
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 17)]), 12, C)
    good, bad = rows(*["11111"] * 16), rows(*["eee"] * 16)
    for name, runs in (("old.json", good), ("new.json", [*good, *bad])):
        (tmp_path/name).write_bytes(made(C, runs, manifest=plan, n=12))
    assert cli.main(["compare", str(tmp_path/"old.json"), str(tmp_path/"new.json"), "--claims", "--human"]) == 3
    lines = capsys.readouterr().out.splitlines()
    assert lines[1].startswith("48 of 48 candidate results are errors") and lines[2:4] == [
        "Both files hold the same plan, so only its runs after the baseline's last one count for the candidate.",
        "Next: repair it and record the runs again, as a new record (tallylock run --new-record)."]


def test_compare_has_no_step_where_only_two_runs_were_asked_for(tmp_path, capsys):
    for name, data in (("old.json", made(B, [], dead=5)), ("new.json", made(C, rows(*["11"] * 16)))):
        (tmp_path/name).write_bytes(data)
    assert cli.main(["compare", str(tmp_path/"old.json"), str(tmp_path/"new.json"), "--claims", "--human"]) == 3
    lines = capsys.readouterr().out.splitlines()
    assert lines[1] == "There are only 2 candidate runs, and an answer needs at least 3 on each side. Record 5 runs of each version."
    assert lines[2].startswith("None of the 5 baseline runs gave results, ") and "Next: " not in "\n".join(lines)


def test_compare_says_why_a_plan_has_too_few_scores(tmp_path, capsys, monkeypatch):
    """Without --claims it compares the scores of two plans of this folder."""
    (tmp_path/"eval.py").write_text("import sys\nif sys.argv[1] in sys.argv[3:]:\n    sys.exit(1)\nprint('tallylock: score=0.' + sys.argv[1])\n")
    for argv in (["init", "-q"], ["add", "-A"], ["commit", "-qm", "one"]):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=T", "-c", "user.email=t@example.com", *argv], check=True, capture_output=True)
    monkeypatch.chdir(tmp_path)

    def plan(name, *dead):
        cli.main(["run", "--no-anchor", "--no-tsa", "--json", "--repeat", "4", "--", sys.executable, "eval.py", "{seed}", name, *dead])
        return json.loads(capsys.readouterr().out)["plan_id"][:8]
    few, enough = plan("few", "1", "2", "3"), plan("enough", "4")
    cli.main(["compare", few, enough, "--human"])
    out = capsys.readouterr().out
    assert f"In 3 of 4 runs of plan {few}, the command ended with exit code 1." in out and f"of plan {enough}, the command" not in out


def test_score_says_why_runs_gave_no_results(tmp_path, capsys, monkeypatch):
    def git(*argv):
        subprocess.run(["git", "-C", str(tmp_path), "-c", "user.name=T", "-c", "user.email=t@example.com", *argv], check=True, capture_output=True)
    git("init", "-q")
    (tmp_path/"cases.jsonl").write_text('{"case": "a", "pass": true}\n')
    (tmp_path/"eval.py").write_text("import sys\nif sys.argv[1] in sys.argv[2:]:\n    sys.exit(1)\nopen('results.jsonl', 'w').write(open('cases.jsonl').read())\n")
    git("add", "-A"), git("commit", "-qm", "one")
    monkeypatch.chdir(tmp_path)
    assert cli.main(["lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", "cases.jsonl", "--name", "n", "--out", "lock.json"]) == 0
    git("add", "-A"), git("commit", "-qm", "two")

    def score(*dead, options=("--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl")):
        for number in "12":
            (tmp_path/"results.jsonl").unlink(missing_ok=True)
            cli.main(["run", "--no-anchor", "--no-tsa", "--human", *options, "--", sys.executable, "eval.py", "{seed}", *dead])
        capsys.readouterr()
        assert cli.main(["score", "--json"]) == 0
        report = json.loads(capsys.readouterr().out)
        assert cli.main(["score", "--human"]) == 0
        return report, capsys.readouterr().out.splitlines()
    why = MISSING.format(" results.jsonl")
    report, lines = score("1", "2")
    assert report["failures"][0]["runs"] == 2 and lines[1] == f"None of these runs gave results. In both runs, {why}."
    report, lines = score("1")
    assert lines[2] == f"In 1 of 2 runs, {why}."
    report, lines = score()
    assert "failures" not in report and not any(" results.jsonl was " in line for line in lines)
    report, lines = score("1", "2", options=())
    assert lines[1] == "In both runs, the command ended with exit code 1." and "None of these runs" not in "\n".join(lines)
