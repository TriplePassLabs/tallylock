"""The first comment that anybody sees: there is no older version to compare with yet (0.3.7)."""
import re

import pytest

from gate_receipts import C, ON_MAIN, STORED, WORKFLOW, codes, first, judged, made, paragraphs, rows
from tallylock import gate


FIRST = "### TallyLock: nothing to compare with yet, so the check passes"
BASELINE = "When this workflow runs on `main`, that run records the baseline for the pull requests after it."
ASSET = [{"tag": "v1", "draft": False, "prerelease": False, "ancestor": True, "has_asset": True, "immutable": True}]


def begun(*cases, context=ON_MAIN, **more):
    options = {key: more.pop(key) for key in ("record_only", "max_failed_runs", "baseline", "score_direction", "on_no_baseline") if key in more}
    return judged(made(C, rows(*cases) if cases else rows(*["11111"] * 15, "11110"), **more), None, context=context,
                  **{"on_no_baseline": "first-only", **options})


@pytest.mark.parametrize("cases, said", [
    (["11111"] * 15 + ["11110"], "Your 16 cases ran 5 times: 98.8% passed."), (["1"] * 15 + ["0"], "Your 16 cases ran once: 93.8% passed."),
    (["11110"], "Your 1 case ran 5 times: 80.0% passed."), (["11111"] * 4, "Your 4 cases ran 5 times: 100.0% passed."),
    # Of 2,000 results one failed, and that is not all of them.
    (["11111"] * 399 + ["11110"], "Your 400 cases ran 5 times: 99.95% passed."),
    # A case without a result did not run, and counts as failed.
    (["11111"] * 15 + ["111mm"], "In 5 runs of your 16 cases, 97.5% passed. 2 of 80 results are missing and count as failed."),
    (["1"] * 15 + ["m"], "In 1 run of your 16 cases, 93.8% passed. 1 of 16 results is missing and counts as failed."),
    (["11111"] * 15 + ["1111e"], "Your 16 cases ran 5 times: 98.8% passed. 1 of 80 results is an error and counts as failed."),
    (["11111"] * 14 + ["mmmee", "11111"], "In 5 runs of your 16 cases, 93.8% passed. 3 of 80 results are missing and count as failed. 2 of 80 results are "
                                          "errors and count as failed.")])
def test_the_first_comment_has_the_numbers_that_there_are(cases, said):
    """It said "Warning: There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared.\""""
    report = begun(*cases)
    assert first(report) == FIRST and paragraphs(report)[1] == said
    assert paragraphs(report)[2:] == ([BASELINE] if len(cases[0]) > 1 else [
        "Warning: There is only 1 run, and an answer needs at least 3 on each side. Record 5 runs a side."])
    # The other two keep the reason. Whoever reads them knows the gate.
    for text in (gate.summary(report, {}), "\n".join(gate.human_lines(report))):
        assert "There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared." in text


def test_many_errors_stand_first_there_too():
    report = begun(*["11111"] * 13, *["11eee"] * 3)
    assert paragraphs(report)[1:] == [
        "Warning: 9 of 80 results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits "
        "before you look at the cases.", "Your 16 cases ran 5 times: 88.8% passed.", BASELINE]
    assert "candidate" not in gate.comment(report).partition("<details>")[0]


def test_the_number_is_that_of_the_runs_that_gave_results():
    report = begun(*["1111"] * 16, dead=1, max_failed_runs=1)
    assert paragraphs(report)[1] == ("Your 16 cases ran 4 times: 100.0% passed. 4 of 5 runs gave results. In 1 of 5 runs, the results file "
                                     "`.latest_run_full.json` was missing, was older than the run, or could not be read.")
    assert report["candidate"]["results"] == {"runs": 4, "cases": 16, "results": 64, "passed": 64, "errors": 0, "missing": 0, "error_codes": {}}
    # Too many failed, so the check fails, and that is what the first line is about.
    report = begun(*["1111"] * 16, dead=1)
    assert first(report) == "### TallyLock: not compared, but the check fails for another reason"


@pytest.mark.parametrize("scores, said", [
    ([(988, 1000)] * 5, "The score was 0.988 on average over 5 runs."), ([(9, 10), (8, 10), (7, 10)], "The score was 0.800 on average over 3 runs."),
    ([(9, 10)], "The score was 0.900 in 1 run."), ([(9, 10), (8, 10), (7, 10), None], "The score was 0.800 on average over 3 runs. 3 of 4 runs gave results. "
                                                   "In 1 of 4 runs, the command gave no score that TallyLock can read.")])
def test_a_plain_score_has_its_own_words(scores, said):
    report = begun(scores=scores, score_direction="higher")
    assert first(report) == FIRST and paragraphs(report)[1] == said
    assert [paragraph for paragraph in paragraphs(report) if paragraph == BASELINE] == [BASELINE] * (len(scores) > 1)


def test_it_is_said_only_where_nothing_older_was_found_and_nothing_stops_the_check():
    # The caller looked for a release: what it looked for is no longer left out.
    report = begun(context=WORKFLOW)
    assert first(report) == FIRST and BASELINE not in gate.comment(report)
    assert paragraphs(report)[2].startswith("- Warning: No release of any kind carries a receipt file for this gate")
    old = "### TallyLock: not compared, but the check passes"
    assert first(begun(baseline="not_requested")) == old
    assert first(begun(record_only=True)) == "### TallyLock: recorded, not compared, so the check passes"
    now = made(C)
    found = gate.evaluate(now, gate.Options(require_timestamp=False, on_no_baseline="pass"), releases=ASSET, context=WORKFLOW)
    assert first(found) == old and "so this is not a first adoption" in gate.comment(found) and "ran 5 times" not in gate.comment(found)
    blocked = gate.evaluate(now, gate.Options(require_timestamp=False, on_no_baseline="block"), context=ON_MAIN)
    assert first(blocked) == "### TallyLock: not compared, so the check fails" and "no_baseline" in codes(blocked)


def test_the_name_of_the_branch_is_text_from_somebody_else():
    report = begun(context={**ON_MAIN, "baseline_branch": "x`](https://example.com)@team"})
    [line] = [line for line in gate.comment(report).splitlines() if line.startswith("When this workflow runs on ")]
    assert line == "When this workflow runs on ``x`](https://example.com)@team``, that run records the baseline for the pull requests after it."


def test_what_a_person_never_saw_stays_out_of_other_comments():
    """The numbers of the first version stand in its own comment only."""
    for context in (WORKFLOW, STORED):
        for report in (judged(made(C), made(C, rows(*["11111"] * 16), dead=0), context=context), judged(made(C), None, record_only=True, context=context)):
            assert not re.search(r"ran \d+ times|records the baseline", gate.comment(report))
