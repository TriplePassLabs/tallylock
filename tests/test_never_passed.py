"""The cases that passed none of the runs, and the numbers of a version that was compared with nothing (0.3.8). Only a list says which cases these
are: the first comment had a rate and no name, and a comparison that found no change said nothing of the cases that fail in every run."""
import re

import pytest

from gate_receipts import A, B, C, GATES, GENERATOR, HERE, ON_MAIN, VECTORS, WORKFLOW, codes, first, judged, made, paragraphs, rows
from tallylock import gate, gatecomment


PULL = {**ON_MAIN, "event": "pull_request"}
SAME = " This pull request did not change that."
FINE, BAD = ["11111"] * 15, "00000"


def pair(now, before=None, context=PULL, **options):
    """The report on two versions, each given case by case, or as a receipt file."""
    files = [side if isinstance(side, bytes) else made(head, rows(*side)) for side, head in ((now, C), (now if before is None else before, B))]
    return judged(files[0], files[1], context, **options)


def begun(*cases, **more):
    return judged(made(C, rows(*cases), **more), None, ON_MAIN, on_no_baseline="first-only")


def names(*places):
    return [f"case-{place:03d}" for place in places]


# The first comment.

@pytest.mark.parametrize("cases, said", [
    ([*FINE, BAD], "Your 16 cases ran 5 times: 93.8% passed. Passed none of the 5 runs: `case-016`."),
    ([BAD, *FINE, BAD], "Your 17 cases ran 5 times: 88.2% passed. Passed none of the 5 runs: `case-001` and `case-017`."),
    ([*FINE, *[BAD] * 5], "Your 20 cases ran 5 times: 75.0% passed. Passed none of the 5 runs: `case-016`, `case-017`, `case-018`, `case-019` and `case-020`."),
    ([*FINE, *[BAD] * 6], "Your 21 cases ran 5 times: 71.4% passed. 6 cases passed none of the 5 runs."),
    # One that passed once is not one of them. Three runs are enough, and two are not: then most of them only had no time to pass.
    ([*FINE, "00001"], "Your 16 cases ran 5 times: 95.0% passed."), (["111"] * 15 + ["000"], "Your 16 cases ran 3 times: 93.8% passed. Passed none of the 3 runs: `case-016`."),
    (["11"] * 15 + ["00"], "Your 16 cases ran 2 times: 93.8% passed."), (["1"] * 15 + ["0"], "Your 16 cases ran once: 93.8% passed."),
    # An error is no pass, and neither is a missing result.
    ([*FINE, "e0e00"], "Your 16 cases ran 5 times: 93.8% passed. Passed none of the 5 runs: `case-016`. 2 of 80 results are errors and count as failed."),
    ([*FINE, "mmmmm"], "In 5 runs of your 16 cases, 93.8% passed. 5 of 80 results are missing and count as failed. Passed none of the 5 runs: `case-016`.")])
def test_the_first_comment_names_the_cases_that_passed_no_run(cases, said):
    report = begun(*cases)
    assert first(report) == "### TallyLock: nothing to compare with yet, so the check passes" and paragraphs(report)[1] == said
    bad = names(*[place for place, case in enumerate(cases, 1) if "1" not in case]) if len(cases[0]) >= 3 else []
    assert report.get("never_passed") == ({"count": len(bad), "cases": bad, "left_out": 0, "unanswered": cases.count("mmmmm")} if bad else None)
    fold = gate.comment(report).partition("<details>")[2]
    assert ("Cases that passed none of the runs (6):\n\n- `case-016`\n- `case-017`\n" in fold) is (len(bad) > 5) is ("cases that passed none of the runs" in fold.splitlines()[0])


def test_a_long_list_is_cut_and_counted():
    report = begun(*["11111"] * 70, *[BAD] * 53)
    assert report["never_passed"] == {"count": 53, "cases": names(*range(71, 121)), "left_out": 3, "unanswered": 0}
    seen, _, fold = gate.comment(report).partition("<details>")
    assert " 53 cases passed none of the 5 runs.\n" in seen and "Cases that passed none of the runs (53):\n\n- `case-071`\n" in fold
    assert "- `case-080`\n- and 43 more\n" in fold and "`case-081`" not in fold


def test_it_counts_the_runs_that_gave_results():
    """A run that crashed gave no results, so it is not one of the three."""
    report = begun(*["111"] * 15, "000", dead=0)
    assert "never_passed" in report
    few = judged(made(C, rows(*["11"] * 15, "00"), dead=3), None, ON_MAIN, on_no_baseline="first-only", max_failed_runs=3)
    assert "never_passed" not in few and "assed none of" not in gate.comment(few)
    four = judged(made(C, rows(*["1111"] * 15, "0000"), dead=1), None, ON_MAIN, on_no_baseline="first-only", max_failed_runs=1)
    assert paragraphs(four)[1].startswith("Your 16 cases ran 4 times: 93.8% passed. Passed none of the 4 runs: `case-016`. 4 of 5 runs gave results. In 1 of 5 runs, ")


# Whenever nothing was compared.

NUMBERS = "Your 16 cases ran 5 times: 92.5% passed. Passed none of the 5 runs: `case-016`."
SOME = rows(*["11111"] * 14, "11110", BAD)
OTHER = made(B, rows(*["11111"] * 17))


@pytest.mark.parametrize("before, options, line, reason", [
    (OTHER, {}, "not compared, so the check fails", "- Fails the check: The lock changed since the baseline "),
    (OTHER, {"on_lock_change": "accept"}, "not compared, but the check passes", "- Warning: The lock changed since the baseline "),
    (OTHER, {"on_lock_change": GENERATOR.accepts(made(C, SOME))}, "not compared, but the check passes", "- Warning: The lock changed since the baseline "),
    (made(B, dead=5, good=()), {}, "no results from any of the 5 runs before, so the check fails", "There is nothing to compare with. In 5 of 5 runs before, "),
    (made(B, rows(*["eeeee"] * 16)), {}, "every case ended in an error in all 5 runs before, so the check fails", "There is nothing to compare with. "),
    (b"no receipt", {}, "not compared, so the check fails", "- Fails the check: The baseline is not a receipt file, "),
    (None, {"on_no_baseline": "block"}, "not compared, so the check fails", "- Fails the check: There is no receipt "),
    (None, {"baseline": "not_requested"}, "not compared, but the check passes", "- Warning: "),
    (None, {"record_only": True}, "recorded, not compared, so the check passes", "")])
def test_the_numbers_stand_there_whenever_nothing_was_compared(before, options, line, reason):
    """The first comment had them. The same check after a lock change had a warning and no number."""
    report = judged(made(C, SOME), before, PULL, **options)
    assert first(report) == f"### TallyLock: {line}"
    seen = paragraphs(report)
    assert seen.count(NUMBERS) == 1 and gate.comment(report).count("ran 5 times") == 1
    if reason:
        assert next(place for place, text in enumerate(seen) if text.startswith(reason)) < seen.index(NUMBERS)
    assert report["candidate"]["results"] == {"runs": 5, "cases": 16, "results": 80, "passed": 74, "errors": 0, "missing": 0, "error_codes": {}}
    assert report["never_passed"] == {"count": 1, "cases": ["case-016"], "left_out": 0, "unanswered": 0}
    # What an accepted lock leaves to say is what the first comment said, word for word.
    assert paragraphs(judged(made(C, SOME), None, PULL, on_no_baseline="first-only"))[1] == NUMBERS


def test_runs_that_gave_no_results_are_said_once_and_beside_the_numbers():
    now = made(C, rows(*["1111"] * 15, "0000"), dead=1)
    why = "In 1 of 5 runs{}, the results file `.latest_run_full.json` was missing, was older than the run, or could not be read."
    report = judged(now, OTHER, PULL, on_lock_change="accept", max_failed_runs=1)
    assert f"Your 16 cases ran 4 times: 93.8% passed. Passed none of the 4 runs: `case-016`. 4 of 5 runs gave results. {why.format('')}" in paragraphs(report)
    report = judged(now, made(B, (), dead=5), PULL, max_failed_runs=1)
    assert paragraphs(report)[2] == f"Your 16 cases ran 4 times: 93.8% passed. Passed none of the 4 runs: `case-016`. 4 of 5 runs now gave results. {why.format(' now')}"
    # When that stops the check, the list says it, and the numbers stand alone.
    report = judged(now, OTHER, PULL, on_lock_change="accept")
    assert "Your 16 cases ran 4 times: 93.8% passed. Passed none of the 4 runs: `case-016`." in paragraphs(report) and gate.comment(report).count("In 1 of 5 runs") == 1


def test_a_plain_score_has_its_number_there_too():
    low = {"score_direction": "higher"}
    report = judged(made(C, scores=[(9, 10)] * 5), None, PULL, record_only=True, **low)
    assert "The score was 0.900 on average over 5 runs." in paragraphs(report) and "never_passed" not in report
    dropped = judged(made(C, scores=[(9, 10)] * 5), made(B), PULL, on_lock_change="accept", **low)
    assert first(dropped) == "### TallyLock: not compared, but the check passes" and "The score was 0.900 on average over 5 runs." in paragraphs(dropped)
    # Nobody said which way is better, so nobody looked at the scores.
    unknown = judged(made(C, scores=[(9, 10)] * 5), None, PULL)
    assert "results" not in unknown["candidate"] and "The score was" not in gate.comment(unknown)


@pytest.mark.parametrize("now", [made(C, (), dead=5), made(C, rows(*["eeeee"] * 16)), made(C, rows(*["mmmmm"] * 12, *["00000"] * 4)), made(C, rows(*["11"] * 15, "00"), dead=3),
                                 b"no receipt"])
def test_runs_without_enough_results_have_no_numbers(now):
    """The answer is that they are missing."""
    for before, options in ((OTHER, {"on_lock_change": "accept"}), (None, {"on_no_baseline": "pass"}), (made(B, (), dead=5), {})):
        report = judged(now, before, PULL, max_failed_runs=5, **options)
        assert report["verdict"] == "blocked" and "never_passed" not in report
        assert " passed" not in paragraphs(report)[1] and "Your 16 cases" not in gate.comment(report) and "assed none of" not in gate.comment(report)


def test_one_run_after_a_lock_change_has_its_numbers_and_the_warning():
    report = judged(made(C, rows(*["1"] * 15, "0")), OTHER, PULL, on_lock_change="accept")
    seen = paragraphs(report)
    place = seen.index("Your 16 cases ran once: 93.8% passed.")
    assert seen[place + 1] == "Warning: There is only 1 run, and an answer needs at least 3 on each side. Record 5 runs of each version."


def test_too_few_runs_where_that_is_no_reason_to_stop():
    """A run that is only recorded. When it stops the check, the answer is what is missing."""
    now = made(C, rows(*["11"] * 15, "00"), dead=1)
    seen = paragraphs(judged(now, None, PULL, record_only=True))
    assert seen[1] == "Your 16 cases ran 2 times: 93.8% passed." and seen[2].startswith("Warning: Only 2 of the 3 runs gave results, and an answer needs at least 3 on each side. In 1 of 3 runs, ")
    text = gate.comment(judged(now, None, PULL, on_no_baseline="pass", max_failed_runs=1))
    assert "### TallyLock: only 2 of the 3 runs gave results, so the check fails" in text and "Your 16 cases" not in text


def test_a_release_that_could_be_compared_is_still_the_answer():
    """The lock changed since the base branch, and not since the release. One failed run hid what the check failed for."""
    now, then = made(C, rows(*["1111"] * 10, *["0000"] * 6), dead=1), made(A)
    context = {**PULL, "anchor_tag": "v1.0.1"}
    report = judged(now, OTHER, context, anchor=then, on_lock_change="accept", max_failed_runs=1)
    assert codes(report)["anchor_claim_worse"] == "block" and "worse than" in first(report)
    text = "\n".join(paragraphs(report))
    assert text.count("the pass rate fell from 100.0% to 62.5%") == 1 and "Broken cases (6)." in text and "4 of 5 runs gave results." in text
    # The sentence has the numbers.
    assert "ran 4 times" not in text


# Beside a comparison.

NONE, THERE = (f"Passed none of the 5 runs {was} and none of the 5 runs now" for was in ("before", "in the baseline"))


def test_a_comparison_names_the_cases_that_passed_on_neither_side():
    """0.3.8 said "Never passed, before or now". The two had passed every run on the base branch a quarter of an hour earlier, and then another
    merge broke them. So it says which runs these are (0.3.9)."""
    report = pair([*FINE, BAD, BAD])
    assert first(report) == "### TallyLock: no clear change, so the check passes"
    seen = paragraphs(report)
    place = seen.index("No case broke. 15 of 17 cases passed all 5 runs before, and each of them passed all 5 runs now.")
    assert seen[place + 1] == f"{NONE}: `case-016` and `case-017`.{SAME}"
    assert report["never_passed"] == {"count": 2, "cases": names(16, 17), "left_out": 0, "unanswered": 0} and "results" not in report["candidate"]
    # One pass on one side, and it is another kind of case.
    for now, before in (([*FINE, BAD, "00100"], [*FINE, BAD, BAD]), ([*FINE, BAD, BAD], [*FINE, BAD, "00001"])):
        assert "`case-016`." in "".join(text for text in paragraphs(pair(now, before)) if text.startswith(f"{NONE}: "))
    assert "never_passed" not in pair([*FINE, "00100"], [*FINE, BAD]) and "never_passed" not in pair(FINE)


def test_more_than_five_are_counted_and_stand_in_the_fold():
    report = pair([*FINE, *[BAD] * 12])
    seen, _, fold = gate.comment(report).partition("<details>")
    assert f"\n12 cases p{NONE[1:]}.{SAME}\n" in seen and "`case-016`" not in seen
    assert ", cases that passed none of the runs," in fold.splitlines()[0] and "\nCases that passed none of the runs, before or now (12):\n\n- `case-016`\n" in fold
    assert "- `case-025`\n- and 2 more\n" in fold
    report = pair([*FINE, *[BAD] * 5])
    assert "cases that passed none of the runs" not in gate.comment(report) and "`case-019` and `case-020`." in gate.comment(report)


def test_it_counts_the_runs_that_were_compared():
    """A run that failed gave no results, and the sentence does not count it."""
    lost, now = made(B, rows(*[case[:4] for case in (*FINE, BAD)]), dead=1), made(C, rows(*[case[:3] for case in (*FINE, BAD)]))
    assert f"\nPassed none of the 4 compared runs before and none of the 3 runs now: `case-016`.{SAME}\n" in gate.comment(judged(now, lost, PULL))


@pytest.mark.parametrize("now, before, there", [("000", "000", True), ("00", "000", False), ("000", "00", False), ("00000", "00", False)])
def test_it_needs_three_runs_on_each_side(now, before, there):
    """Two runs say little about a case."""
    report = pair([*["1" * len(now)] * 15, now], [*["1" * len(before)] * 15, before])
    assert ("never_passed" in report) is there is ("Passed none of the 3 runs before and none of the 3 runs now: " in gate.comment(report))


def test_the_pull_request_is_named_only_where_there_is_one():
    for event, there in (("pull_request", True), ("pull_request_target", True), ("push", False), ("workflow_dispatch", False), ("merge_group", False), (None, False)):
        text = gate.comment(pair([*FINE, BAD], context={**ON_MAIN, "event": event}))
        assert f"\n{NONE}: `case-016`." in text and (SAME in text) is there
    for context in (HERE, WORKFLOW):
        text = gate.comment(pair([*FINE, BAD], context=context))
        assert f"\n{NONE}: `case-016`.\n" in text


def test_it_does_not_say_that_nothing_changed_beside_a_change():
    """The metrics, the test data or the tolerance are not the same, so what failed before and now need not be the same thing."""
    setup = [{"dataset": {"name": "cases.jsonl", "sha256": digit * 64}} for digit in "12"]
    old, new = (made(head, rows(*FINE, BAD), setup=what) for head, what in ((B, setup[0]), (C, setup[1])))
    data = judged(new, old, PULL)
    metric = judged(made(C, rows(*FINE, BAD), own=("0.7",)), made(B, rows(*FINE, BAD), own=("0.5",)), PULL)
    wider = judged(made(C, rows(*FINE, BAD), tolerance=GENERATOR.pairs.tol("0.05")), made(B, rows(*FINE, BAD)), PULL, on_tolerance_widen="accept")
    unknown = pair([*FINE, BAD])
    unknown["reasons"].append({"code": "metrics_unknown", "severity": "warn", "claim": None, "detail": "Nobody knows."})
    for report, code in ((data, "dataset_changed"), (metric, "metrics_changed"), (wider, "tolerance_widened"), (unknown, "metrics_unknown")):
        assert codes(report)[code] == "warn", code
        assert f"\n{NONE}: `case-016`.\n" in gate.comment(report), code
    # A warning about something else does not change that.
    assert SAME in gate.comment(judged(made(C, rows(*FINE, BAD), unlocked=2), made(B, rows(*FINE, BAD)), PULL))


@pytest.mark.parametrize("before, now, known", [("0e0me", "00000", True), ("00000", "em0ee", True), ("eeeee", "00000", False), ("mmmmm", "00000", False), ("00000", "eeeee", False),
                                                ("00000", "mmmmm", False), ("eemee", "mmeee", False)])
def test_a_case_that_had_no_answer_on_one_side_can_have_changed(before, now, known):
    """An outage on the base branch hid whether it passed there, and the pull request can be what broke it."""
    report = pair([*FINE, BAD, now], [*FINE, BAD, before])
    assert report["never_passed"] == {"count": 2, "cases": names(16, 17), "left_out": 0, "unanswered": 0 if known else 1}
    text = gate.comment(report)
    assert f"\n{NONE}: `case-016` and `case-017`.{SAME if known else ''}\n" in text


def test_the_sentence_is_true_of_errors_too():
    """An outage of the service: some of these cases got an answer and failed, and the rest of their runs ended in errors. None of that is a pass."""
    few, many = [*FINE[:10], "0000e", "0000e"], [*FINE[:10], "0eeee", "0eeee"]
    for now, before in ((few, few), (many, few), (few, many)):
        report = pair(now, before)
        assert ("errors" in codes(report)) is (many in (now, before)) and report["never_passed"]["unanswered"] == 0
        assert f"\n{NONE}: `case-011` and `case-012`.{SAME}\n" in gate.comment(report)
    for cases in (few, many):
        assert "Your 12 cases ran 5 times: 83.3% passed. Passed none of the 5 runs: `case-011` and `case-012`." in gate.comment(begun(*cases))


def test_a_side_that_finished_no_task_has_its_own_number_of_runs():
    good, bad = ["1111"] * 16, ["00000"] * 16
    assert "\nThe cost per finished task could not be compared: none of the 5 runs before finished a task.\n" in gate.comment(pair(good, bad))
    assert ("\nNone of the 5 runs now finished a task, so the cost per finished task has no upper limit. The runs before finished some.\n"
            in gate.comment(pair(bad, good)))


# A case that passed none before and all now (0.3.9).

NOW = "passed none of the 5 runs before and all 5 runs now"


def test_a_repaired_case_stands_in_sight_with_its_name():
    """Whether the repair worked is the one question of a pull request that repairs a case. The comment had "1 case failed all 5 runs before and
    passed all 5 runs now" in the fold, and no name."""
    report = pair([*FINE, "11111", BAD], [*FINE, BAD, BAD])
    seen, fold = paragraphs(report), gate.comment(report).partition("<details>")[2]
    place = seen.index("No case broke. 15 of 17 cases passed all 5 runs before, and each of them passed all 5 runs now.")
    assert seen[place + 1:place + 3] == [f"1 case {NOW}: `case-016`.", f"{NONE}: `case-017`.{SAME}"]
    assert "case-016" not in fold and "and passed all" not in fold
    # One that passes most of the runs is no such case, and neither is one that passed once before.
    for now, before in (("11110", BAD), ("11111", "00001")):
        assert "and all 5 runs now:" not in gate.comment(pair([*FINE, now], [*FINE, before]))


def test_up_to_five_repaired_cases_are_named():
    five, six = (pair([*FINE, *["11111"] * count], [*FINE, *[BAD] * count]) for count in (5, 6))
    assert f"\n5 cases {NOW}: `case-016`, `case-017`, `case-018`, `case-019` and `case-020`.\n" in gate.comment(five) and f"Cases that {NOW}" not in gate.comment(five)
    seen, _, fold = gate.comment(six).partition("<details>")
    assert f"\n6 cases {NOW}.\n" in seen and "`case-016`" not in seen and f"\nCases that {NOW} (6):\n\n- `case-016`\n- `case-017`\n" in fold
    many = gate.comment(pair([*FINE, *["11111"] * 13], [*FINE, *[BAD] * 13])).partition("<details>")[2]
    assert "- `case-025`\n- and 3 more\n" in many


def test_a_repaired_case_that_had_no_answer_before_says_so():
    """An outage on the base branch is over then, and nobody repaired the case."""
    before = [*FINE, "mmmmm", "emeem", "0em0e"]
    text = gate.comment(pair([*FINE, *["11111"] * 3], before))
    assert f"\n3 cases {NOW}: `case-016` (no result before), `case-017` (only errors or no result before) and `case-018`.\n" in text
    text = gate.comment(pair([*FINE, *["11111"] * 6], [*before, BAD, BAD, BAD]))
    assert "- `case-016`: no result before\n- `case-017`: only errors or no result before\n- `case-018`\n" in text
    assert f"\n6 cases {NOW}. 1 of them had no result before. 1 of them had only errors or no result before.\n" in text
    # What is true of all of them stands there once.
    for count, names_ in ((2, ": `case-016` and `case-017`"), (6, "")):
        for silent, had in (("mmmmm", "no result"), ("eeeee", "only errors or no result")):
            text = gate.comment(pair([*FINE, *["11111"] * count], [*FINE, *[silent] * count]))
            assert f"\n{count} cases {NOW}{names_}. They had {had} before.\n" in text and " result before)" not in text
    alone = gate.comment(pair([*FINE, "11111"], [*FINE, "mmmmm"], anchor=made(A, rows(*FINE, BAD))))
    assert "\n1 case passed none of the 5 runs in the baseline and all 5 runs now: `case-016` (no result in the baseline).\n" in alone


def test_beside_a_worse_answer_a_repaired_case_waits_too():
    report = pair([*["11111"] * 10, *["00000"] * 5, "11111"], [*FINE, BAD])
    seen = paragraphs(report)
    order = [next(place for place, text in enumerate(seen) if text.startswith(start)) for start in ("The pass rate fell ", "Broken cases (5).", "Next: ", f"1 case {NOW}: `case-016`.")]
    assert first(report) == "### TallyLock: worse, so the check fails" and order == sorted(order)


def test_a_repaired_case_beside_a_release_and_beside_failed_runs():
    release = pair([*FINE, "11111"], [*FINE, BAD], anchor=made(A, rows(*FINE, BAD)))
    assert "\n1 case passed none of the 5 runs in the baseline and all 5 runs now: `case-016`.\n" in gate.comment(release)
    lost, now = made(B, rows(*[case[:4] for case in (*FINE, BAD)]), dead=1), made(C, rows(*["111"] * 16))
    assert "\n1 case passed none of the 4 compared runs before and all 3 runs now: `case-016`.\n" in gate.comment(judged(now, lost, PULL))


@pytest.mark.parametrize("now, before, said", [("11", "00", "1 case failed both runs before and passed both runs now."), ("1", "0", "1 case failed the one run before and passed the one run now."),
                                               ("11", "000", "1 case failed all 3 runs before and passed both runs now."),
                                               ("1", "m", "1 case had no result in the one run before and passed the one run now."),
                                               ("11", "mm", "1 case had no result in either of the 2 runs before and passed both runs now."),
                                               ("11", "mmm", "1 case had no result in any of the 3 runs before and passed both runs now."),
                                               ("11", "em", "1 case had an error or no result in both runs before and passed both runs now.")])
def test_with_fewer_than_three_runs_on_a_side_it_stays_in_the_fold(now, before, said):
    """So few can be chance, and the check gives no answer then."""
    seen, _, fold = gate.comment(pair([*["1" * len(now)] * 15, now], [*["1" * len(before)] * 15, before])).partition("<details>")
    assert "case-016" not in seen and f"\n{said}\n" in fold


PAST = re.compile(r"(?<!now )\b([Nn]ever|[Aa]lways) (pass|need)|\b([Ee]very|[Nn]o|[Aa]ny)( compared| completed)? runs? (before|in the baseline|in release|in the older release|on `)")


def test_no_text_speaks_of_more_than_the_runs_that_it_compares():
    """"Always", "never", "every run before": a reader takes that for all that ever happened."""
    texts = {path: path.read_text() for path in (VECTORS/"gate-noise").glob("*/expected-*.md")}
    assert len(texts) > 200 and [path.parent.name for path, text in texts.items() if PAST.search(text)] == []
    # "Case that now always needs a human" speaks of now, and the runs stand behind it. The words are looked for at all.
    assert PAST.search("Never passed, before or now: `x`.") and PAST.search("1 of 30 cases that always passed") and PAST.search("passed every compared run before")


def test_beside_a_worse_answer_it_waits_for_the_next_step():
    report = pair([*["11111"] * 10, *["00000"] * 5, BAD], [*FINE, BAD])
    seen = paragraphs(report)
    order = [next(place for place, text in enumerate(seen) if text.startswith(start)) for start in ("The pass rate fell ", "Broken cases (5).", "Next: ", f"{NONE}: ", "| | Result |")]
    assert first(report) == "### TallyLock: worse, so the check fails" and order == sorted(order)
    assert seen[order[3]] == f"{NONE}: `case-016`.{SAME}"


def test_beside_a_release_it_names_the_baseline():
    report = pair([*FINE, BAD], anchor=made(A, rows(*FINE, BAD)))
    assert f"{THERE}: `case-016`.{SAME}" in paragraphs(report)
    many = pair([*FINE, *[BAD] * 6], anchor=made(A, rows(*FINE, *[BAD] * 6)))
    assert "Cases that passed none of the runs, in the baseline or now (6):\n" in gate.comment(many) and f"\n6 cases p{THERE[1:]}.{SAME}\n" in gate.comment(many)


@pytest.mark.parametrize("count", [2, 6])
def test_cases_that_broke_on_the_base_branch_are_not_named_twice(count):
    """The list of what broke there since the release has each of them."""
    release = made(A, rows(*FINE, *["11111"] * count))
    report = pair([*FINE, *[BAD] * count], anchor=release)
    text = gate.comment(report)
    assert f"\nBroken cases on `main` ({count}). " in text and text.count("`case-016`") == 1 and "passed none of the 5 runs in" not in text and THERE not in text
    assert report["never_passed"]["count"] == count
    # One more, which failed in the release too, is on no such list.
    release = made(A, rows(*FINE, *["11111"] * count, BAD))
    text = gate.comment(pair([*FINE, *[BAD] * (count + 1)], anchor=release))
    assert f"\nBroken cases on `main` ({count}). " in text
    assert (f"\n{THERE}: `case-016`, `case-017` and `case-018`.{SAME}\n" if count == 2 else
            f"\n7 cases p{THERE[1:]}.{SAME}\n") in text and ("Cases that passed none of the runs, in the baseline or now (7):" in text) is (count == 6)


def test_new_cases_are_not_among_them():
    """Nobody ran them before."""
    report = pair([*FINE, BAD, BAD, BAD], [*FINE, BAD])
    assert "cases_added" in codes(report) and report["never_passed"] == {"count": 1, "cases": ["case-016"], "left_out": 0, "unanswered": 0}
    # Also when the new one is the first in the lock.
    now = made(C, rows(BAD, *FINE, BAD), names=["a-new-one", *names(*range(1, 17))])
    assert judged(now, made(B, rows(*FINE, BAD)), PULL)["never_passed"]["cases"] == ["case-016"]


def test_one_plan_on_both_sides_counts_its_later_runs_as_now():
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=names(*range(1, 17))), 12, C)
    then, late, never = (made(C, rows(*[case[0]] * 15, case[1]), manifest=plan, n=12) for case in (("111", "000"), ("111111", "000001"), ("111111", "000000")))
    report = judged(late, then, PULL)
    assert "same_plan" in codes(report) and "never_passed" not in report
    assert judged(never, then, PULL)["never_passed"]["count"] == 1
    # Three runs in all are not three on each side.
    assert "never_passed" not in judged(made(C, rows(*["11111"] * 15, "00000"), manifest=plan, n=12), then, PULL)


def test_the_exact_rule_and_the_terminal_stay_as_they_are():
    report = judged(made(C, rows(*FINE, BAD)), made(B, rows(*FINE, BAD)), HERE, rule="exact")
    assert "never_passed" not in report and "results" not in report["candidate"]
    noisy = pair([*FINE, BAD])
    assert "`case-016`" not in gate.summary(noisy, {}) and "case-016" not in "\n".join(gate.human_lines(noisy))


def test_a_name_from_a_file_stays_a_name():
    odd = ["a`b](https://example.com)@team", *[f"c{place}" for place in range(15)]]
    receipt = made(C, rows(BAD, *FINE), names=odd)
    for report in (judged(receipt, None, ON_MAIN, on_no_baseline="first-only"), judged(receipt, made(B, rows(BAD, *FINE), names=odd), PULL)):
        assert "``a`b](https://example.com)@team``" in gate.comment(report)
    assert gatecomment.NAMED == 5
    # And the name of a repaired case, in the sentence and in the list of the fold.
    for more, said in ((0, f"1 case {NOW}: ``a`b](https://example.com)@team``."), (5, "- ``a`b](https://example.com)@team``")):
        before = made(B, rows(BAD, *[BAD] * more, *FINE[more:]), names=odd)
        assert f"\n{said}\n" in gate.comment(judged(made(C, rows("11111", *FINE), names=odd), before, PULL))
