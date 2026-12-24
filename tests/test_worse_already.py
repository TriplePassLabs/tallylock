"""When the base branch was worse than the release before a pull request (0.3.7): the pull request is not what caused it."""
import json
from pathlib import Path

import pytest

from gate_receipts import A, B, C, GATES, GENERATOR, ON_MAIN, WORKFLOW, codes, first, judged, made, paragraphs, rows, said
from tallylock import gate, gatecomment, noisecompare


CASES = Path(__file__).parent/"vectors"/"gate-noise"
TAGGED = {**ON_MAIN, "anchor_tag": "v1.0.1"}
HELD, SIX = ["11111"] * 24, ["11111"] * 6
GOOD, BAD = rows(*HELD, *SIX), rows(*HELD, *["00000"] * 6)
TAIL = ", but still worse than release `v1.0.1`, as `main` already was"


def against(now, main, then=GOOD, context=TAGGED, **options):
    """The report on a version, the base branch and the release, each given by its runs or as a receipt file."""
    files = [side if isinstance(side, bytes) else made(head, side) for side, head in ((now, C), (main, B), (then, A))]
    return judged(files[0], files[1], context, anchor=files[2], **options)


def test_a_pull_request_passes_beside_a_base_branch_that_was_worse_before():
    """The release was better than the base branch, so every pull request was red until the next release, whatever it changed."""
    report = against(BAD, BAD)
    assert report["verdict"] == "pass" and codes(report)["anchor_claim_worse"] == "warn"
    assert report["anchor"]["baseline"]["already_worse"] == ["pass_rate", "cost"]
    assert report["anchor"]["baseline"]["claims"] == {"pass_rate": "worse", "cost": "worse", "interventions": "not_worse", "score": "disabled"}
    assert first(report) == f"### TallyLock: no clear change, so the check passes{TAIL}"
    assert [line.partition(". 6 of ")[0] for line in said(report, "anchor_claim_worse")][0].startswith("Compared with the anchor: The pass rate fell from 100.0% to 80.0%.")
    assert said(report, "anchor_claim_worse")[0].endswith(" The baseline is worse than the anchor too (80.0%), so this is a warning and not a block.")
    seen = paragraphs(report)
    place = next(number for number, text in enumerate(seen) if text.startswith("`main` was already worse"))
    assert seen[place:place + 4] == [
        "`main` was already worse than release `v1.0.1` before this pull request: the pass rate fell from 100.0% to 80.0%. That is more than noise: with "
        "nothing changed, a drop this large shows up at most 1 time in 10,000. Now it is 80.0%.",
        "On `main` the cost per finished task rose from 0.001000 to 0.001250 USD. Every run on each side gave the same value, so noise does not explain the "
        "rise. Now it is 0.001250 USD.",
        "Broken cases on `main` (6). They passed all 5 runs in release `v1.0.1` and none of the 5 runs on `main`:",
        "\n".join(f"- `case-{number:03d}`" for number in range(25, 31))]
    assert seen[place + 4] == ("Look for the cause in what changed on `main` since commit `a0a0a0a0`, or in something outside the code, such as the model "
                               "itself.")
    # The answer about the base branch comes before it, and the cases are not named twice.
    assert seen[1] == "No average got worse." and gate.comment(report).count("`case-025`") == 1 and "Next: " not in gate.comment(report)
    assert "- Warning: Compared with the anchor" not in gate.comment(report)
    assert "At least one claim is still worse than the anchor, as the baseline already was." in gate.summary(report, {})


def test_the_summary_does_not_say_that_nothing_was_worse():
    """Something was: than the release. It stands before what the comparison with the base branch showed."""
    older, noise = "is still worse than the anchor, as the baseline already was.", "shown to be worse by more than run-to-run noise and the tolerance."
    assert f". At least one claim {older} Against the baseline, none was {noise} Read the reasons" in against(BAD, BAD)["trust"][0]
    high, low = [(90, 100)] * 5, [(60, 100)] * 5
    plain = [made(head, scores=scores) for head, scores in ((C, low), (B, low), (A, high))]
    report = judged(*plain[:2], TAGGED, anchor=plain[2], score_direction="higher")
    assert report["verdict"] == "pass" and f". The candidate {older} Against the baseline, it was not {noise} Read the reasons" in report["trust"][0]
    # A check that fails for another reason, and one that did not see enough runs.
    [first_one] = against(BAD, BAD, max_failed_runs=0, candidate_commit=B)["trust"][:1]
    assert f". At least one claim {older} Against the baseline, none was {noise} It blocks for another reason" in first_one
    few = against(rows(*["11"] * 24, *["00"] * 6), BAD)
    assert "Against the baseline, none" not in few["trust"][0]
    # Cases broke as well, and an average is worse: than the release.
    codes = {"all": {"anchor_claim_worse", "cases_broken"}, "block": set()}
    assert gate._noise_first("pass", False, True, codes) == (
        "This check compared the claims in two receipt files under the locked rules. At least one claim is still worse than the anchor, as the baseline already "
        "was. It found cases that got worse, more than chance explains. Read the reasons, and what the check could have seen. It treats the recorded runs as "
        "independent of each other.")
    codes["all"].add("earlier_plans_blocked")
    assert "than chance explains. At least one earlier plan since the baseline was blocked. Read the reasons" in gate._noise_first("pass", False, True, codes)


def test_without_the_base_branch_s_own_run_it_stays_strict():
    """L6: a file that somebody chose, a release, and the terminal. The words stay the same too."""
    for context in (None, WORKFLOW, {**WORKFLOW, "anchor_tag": "v1.0.1"}, {**WORKFLOW, "baseline_tag": "v1.0.2"}):
        report = against(BAD, BAD, context=context)
        assert report["verdict"] == "blocked" and codes(report)["anchor_claim_worse"] == "block" and "baseline" not in report["anchor"]
        assert first(report) == f"### TallyLock: worse than {'release `v1.0.1`' if context and 'anchor_tag' in context else 'the older release'}, so the check fails"
        assert "already" not in gate.comment(report) and "The baseline is worse" not in gate.comment(report) + gate.summary(report, {})


def test_errors_on_the_base_branch_are_no_reason():
    """L7: an outage while the base branch recorded its runs would open the check for a version that is really worse."""
    report = against(BAD, rows(*HELD, *["eeeee"] * 6))
    assert report["verdict"] == "blocked" and report["anchor"]["baseline"]["claims"]["pass_rate"] == "worse"
    assert report["anchor"]["baseline"]["already_worse"] == [] and codes(report)["anchor_claim_worse"] == "block"
    assert said(report, "anchor_claim_worse")[0].endswith(" The baseline has 80.0%, but 30 of its 150 results are errors, so it is not shown to be worse than the anchor.")
    assert "On `main` the pass rate was 80.0%, but 30 of 150 results there are errors, so that does not show that `main` was worse already." in gate.comment(report)
    # Six cases failed and two gave errors: worse all the same.
    report = against(BAD, rows(*["11111"] * 22, *["eeeee"] * 2, *["00000"] * 6))
    assert report["anchor"]["baseline"]["already_worse"][0] == "pass_rate" and report["verdict"] == "pass"
    assert report["anchor"]["baseline"]["results"] == {"results": 150, "errors": 10, "missing": 0}
    assert "results" not in against(BAD, BAD)["anchor"]["baseline"]


@pytest.mark.parametrize("main, terminal, comment", [
    (["mmmmm"] * 6, "30 of its 150 results are missing", "30 of 150 results there are missing"),
    (["mmmmm"] * 3 + ["eeeee"] * 3, "30 of its 150 results are errors or missing", "30 of 150 results there are errors or missing")])
def test_a_run_of_the_base_branch_that_was_cut_short_is_no_reason(main, terminal, comment):
    """Its missing results count as failed, so the base branch looked worse than it was."""
    report = against(BAD, rows(*HELD, *main))
    assert report["verdict"] == "blocked" and report["anchor"]["baseline"]["claims"]["pass_rate"] == "worse"
    assert report["anchor"]["baseline"]["already_worse"] == [] and codes(report)["anchor_claim_worse"] == "block"
    assert said(report, "anchor_claim_worse")[0].endswith(f" The baseline has 80.0%, but {terminal}, so it is not shown to be worse than the anchor.")
    assert f"On `main` the pass rate was 80.0%, but {comment}, so that does not show that `main` was worse already." in gate.comment(report)


def test_the_results_of_the_base_branch_are_those_that_were_compared():
    """Of a later copy of the release's own record these are the later runs, and of a longer lock the release's cases."""
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 31)]), 12, A)
    then = made(A, GOOD, manifest=plan, n=12)
    main = made(A, [*GOOD, *rows(*HELD, *["eeeem"] * 6)], manifest=plan, n=12)
    found = judged(made(C, BAD), main, TAGGED, anchor=then)["anchor"]["baseline"]
    assert found["results"] == {"results": 150, "errors": 24, "missing": 6} and found["compare"]["same_plan"]
    main = made(B, rows(*HELD, *["eeeee"] * 6, *["mmmmm"] * 4))
    found = judged(made(C, BAD), main, TAGGED, anchor=made(A, GOOD))["anchor"]["baseline"]
    assert found["results"] == {"results": 150, "errors": 30, "missing": 0} and found["compare"]["added_cases"] == 4


@pytest.mark.parametrize("name", ["not_shown", "better", "same"])
def test_a_slow_decline_stays_red_and_has_the_third_number(name):
    then = ["11111"] * 30
    main, now = {"not_shown": (["11111"] * 25 + ["11011", "11110", "11110", "11111", "11111"], ["11111"] * 25 + ["11010", "10011", "01110", "01101", "01011"]),
                 "better": (["11111"] * 30, ["11111"] * 24 + ["00000"] * 6), "same": (["11111"] * 30, ["11111"] * 24 + ["00000"] * 6)}[name]
    if name == "better":  # The release was not perfect, and the base branch was.
        then = ["11111"] * 28 + ["01111", "11011"]
    report = against(rows(*now), rows(*main), rows(*then))
    assert report["verdict"] == "blocked" and codes(report)["anchor_claim_worse"] == "block" and report["anchor"]["baseline"]["already_worse"] == []
    value = {"not_shown": "98.0%", "better": "100.0%", "same": "100.0%"}[name]
    [line] = [text for text in paragraphs(report) if text.startswith("Compared with release `v1.0.1`, the pass rate fell")]
    slow = " So this can be a slow decline, in steps too small to see one by one."
    assert line.endswith(f" On `main` the pass rate was {value}, which is not shown to be worse than release `v1.0.1`.{slow if name == 'not_shown' else ''}")
    assert said(report, "anchor_claim_worse")[0].endswith(f" The baseline has {value}, which is not shown to be worse than the anchor.")


def test_a_decline_in_one_step_is_no_slow_one():
    """The base branch gave the same as the release, and only too few runs keep the loss of this version from showing beside it."""
    lost = rows(*["11111"] * 13, "00111", "11001", "01110")
    report = judged(made(C, lost), made(B, rows(*["111"] * 16)), TAGGED, anchor=made(A, rows(*["1" * 10] * 16)))
    assert codes(report)["claim_unclear"] == "warn" and codes(report)["anchor_claim_worse"] == "block"
    assert "On `main` the pass rate was 100.0%, which is not shown to be worse than release `v1.0.1`." in gate.comment(report)
    assert "slow decline" not in gate.comment(report)


def test_what_was_worse_already_is_asked_for_each_claim():
    """The pass rate was worse before. That is no excuse for the human help, which got worse in two steps."""
    def helped(count):
        return [[1 if case < count and (run + case) % 5 < 2 else 0 for case in range(30)] for run in range(5)]
    report = judged(made(C, BAD, counts=helped(6)), made(B, BAD, counts=helped(3)), TAGGED, anchor=made(A, GOOD))
    assert codes(report).keys() >= {"claim_unclear", "anchor_claim_worse"} and "claim_worse" not in codes(report)
    assert {item["claim"]: item["severity"] for item in report["reasons"] if item["code"] == "anchor_claim_worse"} == {
        "pass_rate": "warn", "cost": "warn", "interventions": "block"}
    assert report["verdict"] == "blocked" and first(report) == "### TallyLock: worse than release `v1.0.1`, so the check fails"


def test_a_loss_against_the_base_branch_stays_red():
    worse = rows(*["11111"] * 18, *["00000"] * 12)
    report = against(worse, BAD)
    assert report["verdict"] == "blocked" and codes(report)["claim_worse"] == "block" and codes(report)["anchor_claim_worse"] == "warn"
    # No tail beside a red check, and what was worse before is still said.
    assert first(report) == "### TallyLock: worse, so the check fails" and "`main` was already worse than release `v1.0.1`" in gate.comment(report)
    assert "Now it is 60.0%." in gate.comment(report)


def test_with_on_unclear_block_a_better_version_is_not_red_where_a_worse_one_is_green():
    repaired = rows(*HELD, "11110", "11110", "11011", "11111", "01111", "11111")
    report = against(repaired, BAD, on_unclear="block")
    assert codes(report)["anchor_claim_unclear"] == "warn" and "anchor_claim_worse" not in codes(report) and report["verdict"] == "pass"
    # It is not shown to be worse than the release, so nothing says "still worse".
    assert first(report) == "### TallyLock: better, so the check passes" and "still worse" not in gate.comment(report) + gate.summary(report, {})
    assert "`main` was already worse than release `v1.0.1` before this pull request: the pass rate fell from 100.0% to 80.0%." in gate.comment(report)
    assert "Now it is 97.3%." in gate.comment(report)
    # Without the option it is a part of the answer, in its own words.
    report = against(repaired, BAD)
    assert "baseline" not in report["anchor"] and "\nCompared with release `v1.0.1`, the pass rate went from 100.0% to 97.3%, and this check cannot tell that from noise: " in gate.comment(report)


# The same plan on both sides (L5).

def copies(then, later):
    """The record of the release, and a later copy of it with more runs."""
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 31)]), 12, A)
    return made(A, then, manifest=plan, n=12), made(A, [*then, *later], manifest=plan, n=12)


@pytest.mark.parametrize("later, already", [(5, True), (3, True), (2, False), (0, False)])
def test_a_later_copy_of_the_release_s_record_is_judged_by_its_later_runs(later, already):
    then, main = copies(GOOD, BAD[:later])
    report = judged(made(C, BAD), main, TAGGED, anchor=then)
    found = report["anchor"]["baseline"]
    assert found["compare"]["same_plan"] and found["compare"]["candidate"]["compared"] == later
    assert (found["already_worse"] != []) is already and (codes(report)["anchor_claim_worse"] == "warn") is already
    if already:
        assert f"none of the {later} runs on `main`" in gate.comment(report)
        assert "The code is the same there, so look for the cause outside the code, such as the model itself." in paragraphs(report)


def test_two_records_of_the_release_s_commit_are_two_samples_only_when_they_share_no_run():
    then, main = made(A, GOOD), made(A, BAD, tag="b")
    report = judged(made(C, BAD), main, TAGGED, anchor=then)
    found = report["anchor"]["baseline"]
    assert json.loads(then)["plan_id"] == json.loads(main)["plan_id"] and not found["compare"]["same_plan"] and report["verdict"] == "pass"
    # The same first runs and other ones behind them: neither a later copy nor a second sample.
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 31)]), 12, A)
    one, other = (made(A, side, manifest=plan, n=12, extra=GENERATOR.pairs.runs(*GENERATOR.verdicts(rest), tag=tag))
                  for side, rest, tag in ((GOOD[:3], GOOD, "x"), (GOOD[:3], BAD, "y")))
    report = judged(made(C, BAD), other, TAGGED, anchor=one)
    assert report["anchor"]["baseline"]["compare"]["reason"] == "forked_ledger" and codes(report)["anchor_claim_worse"] == "block"
    # And a release that went on with the record of the base branch.
    then, main = copies(GOOD[:2], GOOD)
    report = judged(made(C, BAD), then, TAGGED, anchor=main)
    assert report["anchor"]["baseline"]["compare"]["reason"] == "forked_ledger" and codes(report)["anchor_claim_worse"] == "block"
    assert "On `main`" not in gate.comment(report)


def test_plain_scores_of_one_commit_follow_the_same_rule():
    high, low = [(90, 100), (91, 100), (89, 100), (90, 100)], [(70, 100), (71, 100), (69, 100), (70, 100)]
    then, main = (made(A, scores=scores) for scores in (high, low))
    now = made(C, scores=low)
    report = judged(now, main, TAGGED, anchor=then, score_direction="higher")
    assert json.loads(then)["plan_id"] == json.loads(main)["plan_id"] and report["verdict"] == "pass"
    assert report["anchor"]["baseline"]["already_worse"] == ["score"] and not report["anchor"]["baseline"]["compare"]["same_plan"]
    # The same first run and other ones behind it.
    then, main = (made(A, scores=[high[0], *rest]) for rest in (high, low))
    now = made(C, scores=low)
    report = judged(now, main, TAGGED, anchor=then, score_direction="higher")
    assert report["anchor"]["baseline"]["compare"]["reason"] == "forked_ledger" and report["verdict"] == "blocked"


def test_a_baseline_and_its_candidate_are_never_two_samples_of_one_plan():
    states = [gate._Side(made(A, side, tag=tag)).checked() for side, tag in ((GOOD, "a"), (BAD, "b"))]
    assert noisecompare.compare_sides(*states, None, "0", "0.10")["reason"] == "forked_ledger"
    assert noisecompare.compare_sides(*states, None, "0", "0.10", apart=True)["pass_rate"]["state"] == "worse"


# The rest of the words.

@pytest.mark.parametrize("word, line", [
    ("no clear change", "no clear change, so the check passes, but still worse than {}, as `main` already was"),
    ("a real drop, inside your tolerance", "a real drop, inside the tolerance, so the check passes, but still worse than {}, as `main` already was"),
    ("the runs disagree with each other", "the runs disagree with each other, but the check passes, and still worse than {}, as `main` already was"),
    ("better overall, but 3 cases broke", "better overall, but 3 cases broke, and the check passes, and still worse than {}, as `main` already was")])
@pytest.mark.parametrize("tag, release", [("v1.0.1", "release `v1.0.1`"), (None, "the older release"), ("x`y", "release ``x`y``")])
def test_the_tail_of_the_first_line(word, line, tag, release, monkeypatch):
    monkeypatch.setattr(gatecomment.gatewords, "headline", lambda report: word)
    report = {"policy": {"name": "release"}, "verdict": "pass", "candidate": {"runs": 5}, "baseline": {"runs": 5}, "no_baseline": None, "compare": None,
              "anchor": {"tag": tag, "baseline": {"already_worse": ["cost"]}}, "context": {"baseline_branch": "main"},
              "reasons": [{"code": "anchor_claim_worse", "severity": "warn", "claim": "cost"}]}
    assert gatecomment._first_line(report, set()) == f"### TallyLock: {line.format(release)}"


def test_names_from_the_caller_stay_in_code_spans():
    hostile = "x`](https://example.com)@team\u202e"
    report = against(BAD, BAD, context={**ON_MAIN, "anchor_tag": hostile, "baseline_branch": hostile})
    span = "``x`](https://example.com)@team\\u{202E}``"
    assert first(report) == f"### TallyLock: no clear change, so the check passes, but still worse than release {span}, as {span} already was"
    assert "\u202e" not in gate.comment(report) and f"Look for the cause in what changed on {span} since commit `a0a0a0a0`, or" in gate.comment(report)


def test_changes_that_were_never_committed_are_named():
    dirty = made(A, GOOD, diff="0" * 64)
    report = judged(made(C, BAD), made(B, BAD), TAGGED, anchor=dirty)
    assert "Look for the cause in what changed on `main` since release `v1.0.1` (commit `a0a0a0a0` and uncommitted changes), or in" in gate.comment(report)


def test_the_code_is_the_same_only_without_changes_that_nobody_committed():
    for diff, same in (({}, True), ({"diff": "0" * 64}, False)):
        report = judged(made(C, BAD), made(A, BAD, tag="b", **diff), TAGGED, anchor=made(A, GOOD))
        assert ("The code is the same there, so look for the cause outside the code" in gate.comment(report)) is same
        assert ("Look for the cause in what changed on `main` since commit `a0a0a0a0`, or in" in gate.comment(report)) is not same


def test_human_help_and_plain_scores():
    names = [[1 if case < 6 else 0 for case in range(30)] for _ in range(5)]
    report = judged(made(C, GOOD, counts=names), made(B, GOOD, counts=names), TAGGED, anchor=made(A, GOOD))
    assert report["verdict"] == "pass" and report["anchor"]["baseline"]["already_worse"] == ["interventions"]
    assert "Cases that always need a human on `main` (6). They needed one in all 5 runs on `main` and in none of the 5 runs in release `v1.0.1`:" in paragraphs(report)
    high, low = [(90, 100), (91, 100), (89, 100), (90, 100)], [(70, 100), (71, 100), (69, 100), (70, 100)]
    report = judged(made(C, scores=low), made(B, scores=low), TAGGED, anchor=made(A, scores=high), score_direction="higher")
    assert report["verdict"] == "pass" and first(report).endswith(TAIL) and "Now it is 0.700." in gate.comment(report)
    report = judged(made(C, scores=low), made(B, scores=[*low, None]), TAGGED, anchor=made(A, scores=high), score_direction="higher")
    assert report["verdict"] == "blocked"


def test_a_base_branch_that_never_finished_a_task():
    """A cost without an upper limit has no number to name."""
    none, few = rows(*["00000"] * 16), rows(*["11111"] * 16)
    report = judged(made(C, none), made(B, none), TAGGED, anchor=made(A, few), allow_unknown=("cost",))
    text = gate.comment(report)
    assert "No run on `main` finished a task, so the cost per finished task has no upper limit. The runs in release `v1.0.1` finished some. Now no run finished a task." in text
    assert " The baseline is worse than the anchor too, so this is a warning and not a block." in said(report, "anchor_claim_worse")[1]


def test_a_reason_that_two_claims_share_stands_once():
    report = against(GOOD, GOOD, rows(*["11"] * 30))
    assert codes(report)["anchor_too_few_runs"] == "block" and len(said(report, "anchor_too_few_runs")) > 1
    assert gate.comment(report).count("- Fails the check: Compared with release `v1.0.1`: Too few runs to judge: that release has 2 completed runs") == 1
