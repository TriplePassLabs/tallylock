"""The first comment that anybody sees: there is no older version to compare with yet (0.3.7)."""
import re

import pytest

from gate_receipts import C, ON_MAIN, STORED, WORKFLOW, codes, first, judged, made, paragraphs, rows
from tallylock import canonical, gate
from tallylock.errors import TallyLockError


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
    (["11111"] * 14 + ["mmmee", "11111"], "In 5 runs of your 16 cases, 93.8% passed. 3 of 80 results are missing and count as failed. Had no result or never "
                                          "passed: `case-015`. "
                                          "2 of 77 results are errors and count as failed.")])
def test_the_first_comment_has_the_numbers_that_there_are(cases, said):
    """It said "Warning: There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared.\""""
    report = begun(*cases)
    assert first(report) == FIRST and paragraphs(report)[1] == said
    assert paragraphs(report)[2:] == ([BASELINE] if len(cases[0]) > 1 else [
        "Warning: There is only 1 run, and an answer needs at least 3 on each side. Record 5 runs of each version."])
    # The other two keep the reason. Whoever reads them knows the gate.
    for text in (gate.summary(report, {}), "\n".join(gate.human_lines(report))):
        assert "There is no receipt recorded by this repository's own run on main for this gate, so nothing was compared." in text


def test_many_errors_stand_first_there_too():
    report = begun(*["11111"] * 13, *["11eee"] * 3)
    assert paragraphs(report)[1:] == [
        "Warning: 9 of 80 results are errors: the eval got no answer or no score there. They count as failed. Check the key, the service and its limits "
        "before you look at the cases.", "Your 16 cases ran 5 times: 88.8% passed.", BASELINE]
    assert "candidate" not in gate.comment(report).partition("<details>")[0]


def test_errors_are_counted_among_the_results_that_are_there():
    """As in a comparison. Else a few errors beside missing results were said twice, with two numbers."""
    text = gate.comment(begun(*["1111"] * 4, "emmm", "emmm"))
    assert "Warning: 2 of 18 results are errors: " in text and "6 of 24 results are missing and count as failed." in text and text.count(" results are errors") == 1
    assert "2 of 80 results are missing and count as failed. 1 of 78 results is an error and counts as failed." in gate.comment(
        begun(*["11111"] * 14, "1111e", "111mm"))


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
    assert first(found) == old and "so this is not a first adoption" in gate.comment(found) and "Your 16 cases ran 5 times: 100.0% passed." in paragraphs(found)
    blocked = gate.evaluate(now, gate.Options(require_timestamp=False, on_no_baseline="block"), context=ON_MAIN)
    assert first(blocked) == "### TallyLock: not compared, so the check fails" and "no_baseline" in codes(blocked)


# Releases without results (a check up to 0.3.6 could pass one when max-failed-runs allowed it).

NO_RESULTS = {"tag": "v1", "draft": False, "prerelease": False, "ancestor": True, "has_asset": True, "no_results": True}


def stored(folder, *reports):
    """A ledger store with these gate reports, one for each plan: what is on record about the runs, and the verdict."""
    for number, (verdict, candidate) in enumerate(reports, 1):
        gates = folder/".tallylock"/"plans"/(f"{number:x}" * 64)/"gates"
        gates.mkdir(parents=True)
        (gates/f"{number}-1-release.json").write_bytes(canonical.dumps({"format": gate.NOISE_FORMAT, "verdict": verdict, "candidate": candidate}))
    return folder


def looked(releases, store=None, rule="noise", **options):
    report = gate.evaluate(made(C), gate.Options(require_timestamp=False, rule=rule, **options), releases=releases, store=store, context=WORKFLOW)
    [reason] = [item for item in report["reasons"] if item["code"] == "no_baseline"]
    return report, reason["detail"]


@pytest.mark.parametrize("rule, last", [("noise", "Nothing was compared."), ("exact", "No claim was compared.")])
def test_a_release_without_results_is_no_earlier_one(rule, last, tmp_path):
    """Its receipt cannot be a baseline, and the check said that a baseline was missing: no way out for the first real one."""
    said = ("No release of any kind carries a receipt file with results for this gate and the ledger store holds no passing gate report with results for it, "
            f"so this is a first adoption. {last}")
    report, detail = looked([NO_RESULTS], rule=rule)
    assert (report["verdict"], report["no_baseline"]["value"], detail) == ("pass", "first_adoption", said)
    assert report["no_baseline"]["releases"] == [NO_RESULTS]
    # The same for a report in the store. One that was blocked says nothing about a release.
    empty, good = {"runs": 5, "completed": 0, "failed": 5}, {"runs": 5, "completed": 5, "failed": 0}
    store = stored(tmp_path/"one", ("pass", empty), ("blocked", good))
    report, detail = looked([], store, rule)
    assert (report["verdict"], detail, report["no_baseline"]["stored_passing_reports"]) == ("pass", said, [])
    # Nothing was passed over: the words of before.
    for releases, folder in (([], None), ([{**NO_RESULTS, "has_asset": False}], None), ([], stored(tmp_path/"two", ("blocked", empty)))):
        assert looked(releases, folder, rule)[1] == said.replace(" with results", "")


def test_a_release_with_results_is_one():
    plain = {key: value for key, value in NO_RESULTS.items() if key != "no_results"}
    for older in (plain, {**plain, "no_results": False}):
        report, detail = looked([NO_RESULTS, {**older, "tag": "v0.9"}])
        assert report["verdict"] == "blocked" and detail.startswith("No baseline was found, but release v0.9 carries a receipt file for this gate")


def test_a_stored_report_with_results_is_one(tmp_path):
    report, detail = looked([NO_RESULTS], stored(tmp_path, ("pass", {"completed": 0}), ("pass", {"completed": 4}), ("pass", {"completed": 0})))
    assert report["verdict"] == "blocked" and "a passing gate report for this gate (plan 22222222, run 2 attempt 1)" in detail
    # Reports that do not say it count as before.
    for number, candidate in enumerate((None, {}, {"completed": None}, [], {"completed": "0"})):
        assert looked([], stored(tmp_path/str(number), ("pass", candidate)))[0]["verdict"] == "blocked"


@pytest.mark.parametrize("value", ["yes", 1, None, {}])
def test_the_release_list_stays_closed(value):
    assert gate.parse_releases([NO_RESULTS]) == [NO_RESULTS]
    for item in ({**NO_RESULTS, "no_results": value}, {**NO_RESULTS, "results": False}):
        with pytest.raises(TallyLockError, match="each --releases entry must be"):
            gate.parse_releases([item])


def test_the_name_of_the_branch_is_text_from_somebody_else():
    report = begun(context={**ON_MAIN, "baseline_branch": "x`](https://example.com)@team"})
    [line] = [line for line in gate.comment(report).splitlines() if line.startswith("When this workflow runs on ")]
    assert line == "When this workflow runs on ``x`](https://example.com)@team``, that run records the baseline for the pull requests after it."


def test_what_a_person_never_saw_stays_out_of_other_comments():
    """What a later run will record stands in the first comment only, and the numbers where nothing was compared."""
    for context in (WORKFLOW, STORED):
        assert not re.search(r"ran \d+ times|records the baseline", gate.comment(judged(made(C), made(C, rows(*["11111"] * 16), dead=0), context=context)))
        assert "records the baseline" not in gate.comment(judged(made(C), None, record_only=True, context=context))
