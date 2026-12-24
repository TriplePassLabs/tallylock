"""0.3.5: the numbers of the gate, and its pull request comment for somebody who typed no command and holds a phone."""
import base64
import copy
from fractions import Fraction
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

import pytest

from tallylock import gate, gatecomment, gatewords, noise, noisecompare
from test_rfc3161 import Forge


ROOT = Path(__file__).parents[1]
VECTORS = ROOT/"tests/vectors"
CASES = VECTORS/"gate-noise"
COMMENTS = {path.parent.name: path.read_text() for path in sorted(CASES.glob("*/expected-comment.md"))}
STOPS = gate._NOT_VALID | gate._NOT_COMPARABLE | {"no_baseline"}
RELEASE = r"(?:release `[^`]+`|the older release)"
FIRST = re.compile(r"### TallyLock(?: \(([a-z0-9][a-z0-9-]{0,31})\))?: ([a-z][a-z0-9 ,()]*?" + f"(?:{RELEASE}(?: disagree with each other)?)?" + r"), (so|but|and) the check (passes|fails)"
                   r"(?: for another reason)?" + f"(?:, (?:but|and) still worse than {RELEASE}, as `[^`]+` already was)?"
                   r"(?:, (?:but|and) [0-9]+ new cases? (?:is|are) not in the lock)?")


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_noise_vectors")
GATES = GENERATOR.gates


@pytest.fixture
def whole(tmp_path):
    """The whole report of a case; its expected.json has only some keys of it."""
    def report(name):
        (tmp_path/name).mkdir()
        return GATES.run(CASES/name, tmp_path/name, "noise")[0]
    report.folder = tmp_path
    return report


def expected(name):
    return json.loads((CASES/name/"expected.json").read_text())


def parts(text):
    """(what is in sight, what the fold holds)."""
    seen, start, fold = text.partition("<details>")
    return seen, start + fold


# The numbers.

@pytest.mark.parametrize("values, shown", [
    ((Fraction(29, 30), Fraction(17, 20)), ("96.7%", "85.0%")), ((Fraction(1), Fraction(0)), ("100.0%", "0.0%")),
    ((Fraction(1, 2), Fraction(1, 2)), ("50.0%", "50.0%")),
    # Two that differ never look the same.
    ((Fraction(9000, 10000), Fraction(9001, 10000)), ("90.00%", "90.01%")),
    # Only all or nothing reads as all or nothing.
    ((Fraction(1999, 2000), Fraction(1, 2)), ("99.95%", "50.00%")), ((Fraction(1), Fraction(1999, 2000)), ("100.00%", "99.95%")),
    ((Fraction(1, 2500),), ("0.04%",)), ((Fraction(99999, 100000),), ("99.999%",)), ((Fraction(1, 2000), Fraction(0)), ("0.05%", "0.00%"))])
def test_a_rate_is_a_percentage(values, shown):
    assert gatewords.rates(*values) == shown


@pytest.mark.parametrize("p, words", [
    ("0.0001", "1 time in 10,000"), ("0.0002", "2 times in 10,000"), ("0.0049", "49 times in 10,000"), ("0.0050", "5 times in 1,000"),
    ("0.0123", "13 times in 1,000"), ("0.025", "25 times in 1,000"), ("0.0500", "5 times in 100"), ("0.0991", "10 times in 100"),
    ("0.1000", "10 times in 100"), ("0.3412", "35 times in 100"), ("0.9999", "100 times in 100"), ("1.0000", "100 times in 100")])
def test_a_chance_is_a_count_and_not_a_percentage(p, words):
    assert gatewords.chance(p) == words


def test_a_chance_is_rounded_up_and_has_one_or_two_digits():
    for parts_of in range(1, 10001):
        count, base = re.fullmatch(r"(\d+) times? in ([\d,]+)", gatewords.chance(f"{parts_of // 10**4}.{parts_of % 10**4:04d}")).groups()
        count, base = int(count), int(base.replace(",", ""))
        assert 0 <= Fraction(count, base) - Fraction(parts_of, 10**4) < Fraction(1, base) and (count < 100 or base == 100), parts_of


@pytest.mark.parametrize("name, typed, shown", [
    ("pass_rate", "0.02", "0.02 (2.0 points)"), ("interventions", "0.0125", "0.0125 (1.25 points)"), ("pass_rate", "0.10", "0.10 (10.0 points)"),
    ("cost", "0.02", "0.02 (2% of the cost)"), ("cost", "0.125", "0.125 (12.5% of the cost)"), ("score", "0.02", "0.02"),
    ("pass_rate", "0", "0"), ("cost", "0.0", "0.0"), ("cost", "1", "1 (100% of the cost)")])
def test_a_tolerance_stands_as_it_was_typed(name, typed, shown):
    assert gatewords.allowed(name, typed) == shown


def test_losses_of_a_rate_are_points_and_costs_and_scores_stay():
    assert gatewords._up("0.074999", "pass_rate") == "7.5 points" and gatewords._up("0.075001", "interventions") == "7.6 points"
    assert gatewords._up("0.0002381", "cost") == "0.000239 USD" and gatewords._up("0.0121", "score") == "0.013"
    between = {"observed": {"baseline": "29/30", "candidate": "17/20"}}
    assert gatewords.between("pass_rate", between) == ("96.7%", "85.0%") and gatewords.between("score", between) == ("0.967", "0.850")


def test_the_lines_of_the_terminal_show_rates_in_percent(whole):
    report = whole("tolerance-holds-a-real-drop")
    figures = {"candidate": {"pass_rate": ("67.3%", "63.3%")}, "baseline": {"pass_rate": ("90.7%", "86.7%")}}
    assert gate.human_lines(report, figures)[1] == (
        "pass rate: not worse; candidate 67.3%, worst 63.3%; baseline 90.7%, worst 86.7%; tolerance 0.25 (25.0 points).")
    # Two averages that differ do not look the same there either.
    report["compare"]["pass_rate"]["observed"].update(baseline="9001/10000", candidate="9/10")
    assert "candidate 90.00%, worst 63.3%; baseline 90.01%, worst 86.7%" in gate.human_lines(report, figures)[1]
    assert "| pass rate | not worse | 67.3%, worst 63.3% | 90.7%, worst 86.7% | 0.25 (25.0 points) |" in (
        (CASES/"tolerance-holds-a-real-drop"/"expected-summary.md").read_text().replace("\\", ""))
    # With new cases, the rate of the candidate is that of the old ones.
    assert "| pass rate | not worse | 86.0%, worst 80.0% | 86.0%, worst 80.0% | 0 |" in (CASES/"added-cases"/"expected-summary.md").read_text()
    # A side without a finished run has no rate.
    report["compare"]["pass_rate"]["observed"]["candidate"] = None
    assert "candidate 67.3%" in gate.human_lines(report, figures)[1]


def test_a_changed_tolerance_is_said_in_both_forms():
    details = {item["code"]: item["detail"] for item in expected_of("compare-noise/added-cases-and-a-wider-tolerance")["reasons"]}
    assert details["tolerance_widened"] == "The candidate's pass rate tolerance 0.05 (5.0 points) is wider than the baseline's 0."


def expected_of(folder):
    """The report of the gate for a pair of compare --claims."""
    options, files = gate.Options(), [(VECTORS/folder/f"{side}.tallylock.json").read_bytes() for side in ("candidate", "baseline")]
    options.require_timestamp = False
    return gate.evaluate(files[0], options, baseline=files[1])


# The first line.

@pytest.mark.parametrize("answer, blocks, line", [
    ("worse", {"claim_worse"}, "worse, so the check fails"),
    ("worse than the anchor", {"anchor_claim_worse"}, "worse than the older release, so the check fails"),
    ("better", set(), "better, so the check passes"), ("no clear change", set(), "no clear change, so the check passes"),
    ("a real drop, inside your tolerance", set(), "a real drop, inside the tolerance, so the check passes"),
    ("recorded, not compared", set(), "recorded, not compared, so the check passes"),
    ("not compared", {"lock_changed"}, "not compared, so the check fails"), ("not compared", {"no_baseline"}, "not compared, so the check fails"),
    ("not compared", {"candidate_not_valid"}, "not compared, so the check fails"), ("not compared", set(), "not compared, but the check passes"),
    ("not enough runs", {"too_few_runs"}, "not enough runs, so the check fails"), ("not enough runs", {"claim_unknown"}, "not enough runs, so the check fails"),
    ("not enough runs", set(), "not enough runs, but the check passes"), ("the cost is not known", {"claim_unknown"}, "the cost is not known, so the check fails"),
    ("the runs disagree with each other", set(), "the runs disagree with each other, but the check passes"),
    ("the runs disagree with each other", {"claim_unclear"}, "the runs disagree with each other, so the check fails"),
    ("the anchor runs disagree with each other", {"anchor_claim_unclear"}, "the runs of the older release disagree with each other, so the check fails"),
    ("better overall, but 3 cases broke", set(), "better overall, but 3 cases broke, and the check passes"),
    # An option makes the check fail on a drop that may be noise. "No clear change" would be no reason for that.
    ("no clear change", {"claim_unclear"}, "it may be worse, so the check fails"), ("better", {"anchor_claim_unclear"}, "it may be worse than the older release, so the check fails"),
    ("no clear change overall, but 1 case broke", {"claim_unclear"}, "it may be worse, so the check fails"),
    ("a real drop, inside your tolerance", {"claim_unclear"}, "it may be worse, so the check fails"), ("worse", {"claim_worse", "claim_unclear"}, "worse, so the check fails"),
    # What fails the check is not what was found.
    ("better", {"candidate_dirty"}, "better, but the check fails for another reason"), ("no clear change", {"too_many_failed_runs"}, "no clear change, but the check fails for another reason"),
    ("a real rise, inside your tolerance", {"earlier_plans_blocked"}, "a real rise, inside the tolerance, but the check fails for another reason"),
    ("not compared", {"candidate_dirty"}, "not compared, but the check fails for another reason"), ("not enough runs", {"candidate_dirty"}, "not enough runs, but the check fails for another reason"),
    ("the runs disagree with each other", {"candidate_dirty"}, "the runs disagree with each other, but the check fails for another reason"),
    ("better overall, but 1 case broke", {"candidate_dirty"}, "better overall, but 1 case broke, and the check fails for another reason")])
def test_the_first_line_says_so_only_where_one_follows_from_the_other(answer, blocks, line, monkeypatch):
    monkeypatch.setattr(gatewords, "headline", lambda report: answer)
    report = {"policy": {"name": "release"}, "verdict": "blocked" if blocks else "recorded" if answer.startswith("recorded") else "pass",
              "reasons": [{"code": code, "severity": "block"} for code in sorted(blocks)] + [{"code": "claim_worse", "severity": "warn"}],
              "candidate": {"runs": 5}, "baseline": {"runs": 5}, "anchor": {"tag": None}, "no_baseline": None, "compare": {"same_plan": False}}
    assert gatecomment._first_line(report, STOPS) == f"### TallyLock: {line}"
    assert FIRST.fullmatch(f"### TallyLock: {line}")
    report["policy"]["name"] = "safety"
    assert gatecomment._first_line(report, STOPS) == f"### TallyLock (safety): {line}"


def test_the_first_line_of_every_vector_can_be_read_by_a_caller():
    assert gate.Options().name == "release"  # The name that a comment leaves out.
    for name, text in COMMENTS.items():
        lines = text.splitlines()
        found = FIRST.fullmatch(lines[0])
        assert found and lines[1] == "" and not any(line.startswith("#") for line in lines[1:]), name
        assert (found[4] == "fails") is (expected(name)["verdict"] == "blocked"), name


# What came out.

def test_not_shown_to_be_worse_stands_only_under_a_plain_no_clear_change():
    said = {name for name, text in COMMENTS.items() if "Not shown to be worse." in text}
    plain = {name for name, text in COMMENTS.items() if text.startswith("### TallyLock: no clear change, ")}
    unknown = {name for name in plain if "unknown" in expected(name)["claims"].values()}
    assert unknown == {"cost-baseline-lower-bound-allowed", "nothing-can-get-worse", "errors-in-one-of-ten", "many-cases-that-moved"}
    warned = {"errors-in-the-anchor", "dataset-changed-with-added-cases", "plain-dataset-unknown", "cases-that-the-lock-does-not-have", "new-cases-in-every-run"}
    failed = {"all-passed-beside-a-failed-run", "all-passed-beside-a-failed-baseline-run", "a-failed-run", "failed-runs-that-are-allowed"}
    before = {"worse-than-the-release-as-the-base-branch-was", "worse-than-the-release-on-the-same-commit", "the-release-has-another-lock"}
    assert said < plain and plain - said == unknown | warned | failed | before
    assert all(COMMENTS[name].splitlines()[2].startswith("Not shown to be worse. ") and "Warning: " not in COMMENTS[name].replace("Warning: The cost", "") for name in said)


@pytest.mark.parametrize("code, severity, plain", [
    ("identical_case_results", "note", True), ("setup_differs", "note", True), ("cases_added", "note", True), ("anchor_dataset_changed", "note", True),
    # It looks worse, and noise explains that: these are the words for it.
    ("claim_unclear", "warn", True), ("anchor_claim_unclear", "warn", True),
    ("dataset_changed", "warn", False), ("dataset_unknown", "warn", False), ("errors", "warn", False), ("anchor_errors", "warn", False),
    ("tolerance_widened", "warn", False), ("cases_broken", "warn", False), ("anchor_cases_broken", "warn", False), ("runs_disagree", "warn", False),
    ("anchor_runs_disagree", "warn", False), ("anchor_too_few_runs", "warn", False), ("claim_unknown", "warn", False), ("candidate_dirty", "block", False),
    ("anchor_too_few_runs", "block", False), ("drop_within_tolerance", "note", False), ("anchor_drop_within_tolerance", "note", False)])
def test_what_speaks_against_it(code, severity, plain, whole, monkeypatch):
    report = whole("not-worse")
    report["anchor"] = {"compare": report["compare"]}
    monkeypatch.setattr(gatecomment, "_sentence", lambda *_: "Something.")
    report["reasons"].append({"code": code, "severity": severity, "claim": "pass_rate", "detail": "x"})
    assert gatecomment._answer(report, "before")[0][0].startswith("Not shown to be worse. ") is plain


@pytest.mark.parametrize("side, when", [("baseline", "before"), ("candidate", "now")])
def test_a_run_that_failed_speaks_against_it_and_is_in_sight(side, when, whole):
    """The run that crashed can be the bad one, and it stood only in the fold."""
    line = f"\n1 run {when} failed, so it was not compared, and these numbers do not show it.\n"
    for name in ("not-worse", "worse"):
        report = whole(name)
        assert ("Not shown to be worse. " in gate.comment(report)) == (name == "not-worse")
        report["compare"][side]["failed"] = 1
        seen, fold = parts(gate.comment(report))
        assert "Not shown to be worse. " not in seen and ("No average got worse." in seen) == (name == "not-worse")
        assert line in seen and " failed, so" not in fold
        order = [seen.index(words) for words in (["Broken cases (4).", "Next: ", line, "| | Result |"] if name == "worse" else ["No case broke. ", line, "A drop of", "| | Result |"])]
        assert order == sorted(order)


def test_the_anchor_is_explained_where_it_is_named():
    start = "\nCompared with the older release, the "
    assert COMMENTS["anchor-worse"].count(start) == 2 and f"{start}pass rate fell from 90.7% to 67.3%. That is more" in COMMENTS["anchor-worse"]


def against_an_anchor(report, name, *found):
    """The report with the comparison of another vector as the one with the anchor, and its reasons."""
    report["anchor"] = {"compare": expected(name)["compare"], "head": "a0" * 20, "diff_clean": True, "plan_id": "a" * 64, "tag": None}
    report["reasons"] += [{"code": code, "severity": severity, "claim": "pass_rate", "detail": "Compared with the anchor: Detail."} for code, severity in found]
    report["verdict"] = "blocked" if any(item["severity"] == "block" for item in report["reasons"]) else "pass"
    return [line for line in gate.comment(report).splitlines() if line]


def test_beside_a_lock_that_changed_the_anchor_can_still_be_compared(whole):
    changed = "- Fails the check: The lock changed since the baseline"
    lines = against_an_anchor(whole("case-gone"), "worse", ("anchor_claim_worse", "block"))
    assert lines[0] == "### TallyLock: worse than the older release, so the check fails"
    assert lines[1].startswith("Compared with the older release, the pass rate fell from 90.7% to 67.3%. ")
    places = [next(place for place, line in enumerate(lines) if line.startswith(words)) for words in ("Broken cases (4).", "Next: ", changed)]
    assert places == sorted(places)
    # When the first line is about the lock, so is the next one.
    lines = against_an_anchor(whole("case-gone-in-a-pull-request"), "unclear", ("anchor_claim_unclear", "block"))
    assert lines[0] == "### TallyLock: not compared, so the check fails" and lines[1].startswith(changed)
    assert any(line.startswith("Compared with the older release, the pass rate went from 86.0% to 84.7%") for line in lines)


def test_what_the_anchor_says_stands_under_a_first_line_about_it(whole):
    """on-unclear: block. The reason stood below what the check can see, and "no average got worse" was the first thing to read."""
    unclear = ("Compared with the older release, the pass rate went from 86.0% to 84.7%, and this check cannot tell that from noise: with "
               "nothing changed, a drop this large shows up as often as 42 times in 100.")
    lines = against_an_anchor(whole("not-worse"), "unclear", ("anchor_claim_unclear", "block"))
    assert lines[:3] == ["### TallyLock: it may be worse than the older release, so the check fails", unclear, "Compared with the baseline, no average got worse."]
    assert not any(line.startswith("- Fails the check: ") for line in lines)
    # As a warning it stood far below "No average got worse." and seemed to say the opposite.
    lines = against_an_anchor(whole("eight-cases-and-five-runs"), "unclear", ("anchor_claim_unclear", "warn"))
    assert lines[:3] == ["### TallyLock: no clear change, so the check passes", f"Not shown to be worse. {unclear}", "Compared with the baseline, no average got worse."]
    assert not any(line.startswith("- Warning: ") or "No average got worse." in line for line in lines)
    # Under a first line about the baseline, the baseline comes first.
    lines = against_an_anchor(whole("better"), "unclear", ("anchor_claim_unclear", "warn"))
    assert lines[:4] == ["### TallyLock: better, so the check passes", "The pass rate rose from 77.3% to 90.7%, more than noise explains.",
                         "The cost per finished task fell from 0.001293 to 0.001103 USD, more than noise explains.", unclear]


def test_a_bad_run_of_the_anchor_is_said_with_what_it_hides(whole):
    pulled = "Compared with the older release, the pass rate rose from 86.6% to 90.2%, but run 1 of the runs in the older release pulls their average down."
    look = ("Compared with the older release, run 1 of the runs in the older release is far below the others. Without it, this comparison would say that the "
            "pass rate got worse. Check that run, or record that side again.")
    for severity, first in (("warn", "the runs of the older release disagree with each other, but the check passes"), ("block", "the runs of the older release disagree with each other, so the check fails")):
        name = "better" if severity == "warn" else "not-worse"
        lines = against_an_anchor(whole(name), "baseline-run-far-below", ("anchor_claim_unclear", severity), ("anchor_runs_disagree", "warn"))
        assert lines[0] == f"### TallyLock: {first}" and lines[1:3] == [pulled, look]
        assert lines[3] == ("The pass rate rose from 77.3% to 90.7%, more than noise explains." if name == "better" else "Compared with the baseline, no average got worse.")
        assert not any(line.startswith(("- Warning: ", "- Fails")) for line in lines)


def test_the_answer_in_the_words_of_the_comment():
    for name, words in (
            ("worse", "\nThe pass rate fell from 90.7% to 67.3%. That is more than noise: with nothing changed, a drop this large shows up at most 1 time "
                      "in 10,000.\n"),
            ("unclear", "\nNot shown to be worse. The pass rate went from 86.0% to 84.7%, and this check cannot tell that from noise: with nothing changed, a "
                        "drop this large shows up as often as 42 times in 100.\n\nThe cost per finished task went from 0.001163 to 0.001181 USD, and this "),
            ("broken-cases-only", "\nThe pass rate fell from 84.0% to 80.7%. 3 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains: with "
                                  "nothing changed, that many show up at most 1 time in 10,000.\n"),
            ("work-bound-normal-form", "a drop this large shows up more than 25 times in 1,000.\n"),
            ("better", "\nThe pass rate rose from 77.3% to 90.7%, more than noise explains.\n"),
            ("tolerance-passed", "\nThe pass rate fell from 90.7% to 67.3%, beyond the tolerance of 0.1 (10.0 points). That is more than noise: "),
            ("tolerance-holds-a-real-drop", "\nThe pass rate fell from 90.7% to 67.3%. This is a real drop, more than chance explains, but inside the "
                                            "tolerance of 0.25 (25.0 points).\n"),
            ("no-task-finished", "\nNone of the 5 runs now finished a task, so the cost per finished task has no upper limit. The runs before finished some.\n"),
            ("cost-baseline-lower-bound-unknown", "\nThe cost per finished task could not be compared: the cost before is only a lower bound, because some "
                                                  "tasks have no recorded cost.\n"),
            ("case-without-a-result", "\nThe cost per finished task could not be compared: the cost now is only a lower bound, "),
            ("nothing-can-get-worse", "\nThe cost per finished task could not be compared: none of the 5 runs before finished a task.\n"),
            ("one-run-a-side", "\nToo few runs to judge: 1 completed run before and 1 now, and each side needs at least 3. Record 5 runs of each version.\n"),
            ("plain-too-few-runs", "\nToo few runs to judge: 4 scored runs before and 1 now, and each side needs at least 3. Record 5 runs of each version.\n"),
            ("same-plan-one-later-run", " 1 now, and each side needs at least 3. Both sides are one plan, so only its later runs count as now. Record 5 "),
            ("too-few-cases", "\nThis check is too weak to say that the pass rate held. That is not a finding that it got worse. If 1 of 10 cases broke "
                              "outright, it might not notice, and this project asks it to. Record at least 5 runs of each version to notice that.\n"),
            ("run-guard-disagrees", "more than case noise explains, but only some of the runs show it.\n"),
            ("run-guard-disagrees", "\nThe runs disagree with each other about the pass rate, even when the worst runs now are left out. Something such as an outage "
                                    "may have hit some of them. Run it again.\n"),
            ("broken-cases-hidden", "\n3 of 30 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate did not fall, because "
                                    "other cases improved, so this is only a warning. Look at these cases.\n"),
            ("tolerance-hides-broken-cases", "The pass rate fell by no more than the tolerance of 0.05 (5.0 points), so this is only a warning."),
            ("a-broken-case-inside-the-tolerance", "\n1 of 40 cases passed all 5 runs before and none of the 5 runs now, more than chance explains. The pass rate fell by no more "
                                                   "than the tolerance of 0.05 (5.0 points), so this is only a warning. Look at this case.\n")):
        assert words in COMMENTS[name], (name, words)


def test_one_case_or_more_of_them():
    def said(name, count, was="before", **more):
        compare = claims(**more)
        compare[name]["broken"]["count"] = count
        return gatecomment._lost(name, compare[name], gatecomment._Runs(compare, was))
    assert said("pass_rate", 3) == "3 of 30 cases passed all 5 runs before and none of the 5 runs now" and said("pass_rate", 1) == "1 of 30 cases passed all 5 runs before and none of the 5 runs now"
    assert said("interventions", 3) == "3 of 30 cases needed a human in none of the 5 runs before and in all 5 runs now"
    assert said("interventions", 1, "in the older release") == "1 of 30 cases needed a human in none of the 5 runs in the older release and in all 5 runs now"
    # A run that failed is not one of them.
    assert said("pass_rate", 3, pass_rate__runs__candidate=4, candidate__failed=1) == "3 of 30 cases passed all 5 runs before and none of the 4 compared runs now"


def test_errors_beside_an_anchor_say_of_which_side_they_are(whole):
    report = whole("anchor-with-fewer-cases")
    many, few = {"errors": 9, "results": 50}, {"errors": 0, "results": 50}
    report["compare"]["error_results"] = {"baseline": many, "candidate": few}
    assert gate.comment(report).splitlines()[2] == (
        "Warning: 9 of 50 results in the baseline are errors and count as failed, so that side may look worse than it was. Record it again before you trust this "
        "answer.")


def test_a_cost_with_too_few_known_runs_says_which(whole):
    report = whole("one-run-a-side")
    item = report["compare"]["cost"]
    item.update(runs={"baseline": 5, "candidate": 5}, compared_runs={"baseline": 1, "candidate": 2})
    said = "Too few runs to judge the cost per finished task: 1 run before and 2 now finished a task with every cost known, and each side needs at least 3. Record more runs"
    reason = {"code": "too_few_runs", "severity": "block", "claim": "cost"}
    assert gatecomment._sentence(report, reason, "before") == f"{said}."
    # Alone in the way, and not allowed yet: the option that lets the check pass without it.
    for claim in ("pass_rate", "interventions"):
        report["compare"][claim]["reason"] = None
    way = ", or pass --allow-unknown cost when the cost is not something to block on."
    assert gatecomment._sentence(report, reason, "before") == said + way
    assert gatecomment._sentence(report, {**reason, "severity": "warn"}, "before") == f"{said}."
    item.update(compared_runs={"baseline": 3, "candidate": 3}, test={"half_width": "0.000500"})
    assert gatecomment._sentence(report, reason, "before").endswith(" would look like noise. Record more runs" + way)


def test_what_only_the_wrong_runs_explain(whole):
    """N-8c: the average of the runs before is not one to compare with."""
    seen = parts(COMMENTS["two-baseline-runs-far-below"])[0]
    assert "but runs 2 and 4 of the runs before pull their average down.\n" in seen
    assert ("\nRuns 2 and 4 of the runs before are far below the others. Without them, this comparison would say that the pass rate got worse. Check "
            "those runs, or record that side again.\n") in seen
    assert "but run 2 of the runs before pulls their average up.\n" in COMMENTS["baseline-run-far-above"]
    report = whole("baseline-run-far-below")
    report["anchor"] = {"compare": None, "plan_id": None, "head": None, "tag": None}
    assert "but run 1 of the runs in the baseline pulls their average down.\n" in gate.comment(report)


# The cases.

def claims(name="worse", **changes):
    """The comparison of a vector with some of its evidence changed."""
    compare = expected(name)["compare"]
    for path, value in changes.items():
        *way, last = path.split("__")
        item = compare
        for key in way:
            item = item[key]
        item[last] = value
    return compare


def cases(compare, was="before"):
    """Those of the claims that are worse, and then those of the others."""
    return [found for worse in (True, False)
            for found in gatecomment._cases(compare, gatecomment._Runs(compare, was), gatewords.code_span, worse)]


def test_broken_cases_are_counted_by_the_compared_runs_of_each_side():
    def title(baseline, candidate, lost=(0, 0), was="before", claim="pass_rate", **broken):
        compare = claims(baseline__failed=lost[0], candidate__failed=lost[1])
        item = compare[claim]
        item.update(runs={"baseline": baseline, "candidate": candidate}, broken={**item["broken"], "count": 3, "significant": True, **broken})
        return gatecomment._title(claim, item, gatecomment._Runs(compare, was))
    assert title(5, 5) == "Broken cases (3). They passed all 5 runs before and none of the 5 runs now:"
    assert title(5, 4, (0, 1)) == "Broken cases (3). They passed all 5 runs before and none of the 4 compared runs now:"
    assert title(4, 5, (2, 0)) == "Broken cases (3). They passed all 4 compared runs before and none of the 5 runs now:"
    assert title(10, 3, count=1) == "Broken case (1). It passed all 10 runs before and none of the 3 runs now:"
    assert title(5, 5, was="in the baseline") == "Broken cases (3). They passed all 5 runs in the baseline and none of the 5 runs now:"
    chance = ", which chance can do with this many runs:"
    assert title(1, 1, significant=False) == f"Possibly broken cases (3). They passed the one run before and not the one run now{chance}"
    assert title(2, 1, (0, 4), count=1, significant=False) == f"Possibly broken case (1). It passed both runs before and not the one compared run now{chance}"
    human = {"claim": "interventions"}
    assert title(5, 4, (0, 1), **human) == ("Cases that now always need a human (3). They needed one in all 4 compared runs now and in none of the 5 runs "
                                            "before:")
    assert title(1, 1, count=1, significant=False, **human) == (
        f"Case that now always needs a human (1). It needed one in the one run now and not in the one run before{chance}")


def test_the_broken_cases_come_first_and_the_others_are_counted():
    broken, more = cases(claims())
    assert broken == "\n".join(["Broken cases (4). They passed all 5 runs before and none of the 5 runs now:", "",
                                *[f"- `case-{number:03d}`" for number in range(1, 5)]])
    assert more == "6 other cases passed less often than before."
    # The drop is explained above, or there is none.
    assert cases(claims(pass_rate__fell__count=0)) == [broken] == cases(claims(pass_rate__state="unclear"))
    assert cases(claims(pass_rate__fell__count=1))[1] == "1 other case passed less often than before."
    assert cases(claims(), "in the baseline")[1] == "6 other cases passed less often than in the baseline."


def test_when_none_broke_for_sure_the_largest_moves_are_named():
    found = cases(claims(pass_rate__broken__significant=False))
    assert found[0].startswith("Possibly broken cases (4).") and found[1].splitlines()[:3] == [
        "Other cases that passed less often (6). The largest moves come first, and one case alone can also move by chance:", "",
        "- `case-005`: 5 of 5 runs before, 2 of 5 now"]
    assert found[1].count("- `") == 5 and found[1].endswith("\n- and 1 more")
    none = cases(claims(pass_rate__broken__count=0, pass_rate__broken__cases=[], pass_rate__broken__significant=False), "in the baseline")
    assert none[0].startswith("No case broke against the baseline. ") and none[1].startswith("Cases that passed less often (6).")
    assert "- `case-005`: 5 of 5 runs in the baseline, 2 of 5 now" in none[1]


def test_no_case_broke_says_how_many_could_have():
    def said(was="before", **changes):
        return [text for text in cases(claims("not-worse", **changes), was) if " passed all " in text]
    assert said() == ["No case broke. 21 of 30 cases passed all 5 runs before, and each of them passed all 5 runs now."]
    assert said("in the baseline") == ["No case broke against the baseline. 21 of 30 cases passed all 5 runs in the baseline, and each of them passed all 5 runs now."]
    assert said(pass_rate__broken__steady=30) == ["No case broke. All 30 cases passed all 5 runs before and all 5 runs now."]
    assert said("in the baseline", pass_rate__broken__steady=30) == ["No case broke against the baseline. All 30 cases passed all 5 runs in the baseline and all 5 runs now."]
    assert said(pass_rate__broken__steady=1) == ["No case broke. 1 of 30 cases passed all 5 runs before, and it passed all 5 runs now."]
    fell = {"count": 1, "left_out": 0, "cases": [{"case": "x", "baseline": 5, "candidate": 3}]}
    assert said(pass_rate__fell=fell) == ["No case broke. 21 of 30 cases passed all 5 runs before, and each of them passed at least one of the 5 runs now."]
    assert said(baseline__failed=1) == ["No case broke. 21 of 30 cases passed all 5 compared runs before, and each of them passed at least one of the 5 runs now."]
    # A case that now always needs a human did not hold. And nothing is said when nothing could have broken, or when it is not known.
    assert said(interventions__broken__count=1)[0].startswith("21 of 30 cases passed all 5 runs before")
    assert said(pass_rate__broken__steady=0) == said(pass_rate__runs__candidate=2) == said(pass_rate__runs_disagree={"side": "candidate", "runs": []}) == []


def test_worse_than_the_anchor_names_the_cases_that_broke_since_then():
    seen = parts(COMMENTS["anchor-worse"])[0]
    assert "Broken cases (4). They passed all 5 runs in the older release and none of the 5 runs now:\n\n- `case-001`\n" in seen
    assert "\n6 other cases passed less often than in the older release.\n" in seen and "No case broke against the baseline." in seen
    # Cases that broke since the anchor inside the tolerance are not the reason.
    compare = claims(pass_rate__state="not_worse")
    assert gatecomment._cases(compare, gatecomment._Runs(compare, "in the anchor"), gatewords.code_span, True) == []


# What to do.

NEXT = "Next: look for the cause in what changed since {}, or in something outside the code, such as the model itself."
SAME = "Next: the code is the same on both sides, so look for the cause outside the code, such as the model itself."


def test_the_next_step_stands_where_the_cause_is_not_known(whole):
    known = {"errors-in-every-result", "errors-among-others", "case-without-a-result", "cases-without-a-result-among-others", "cases-that-need-a-new-lock",
             "errors-another-dataset-file-and-another-threshold"}
    for name, text in COMMENTS.items():
        worse = text.startswith("### TallyLock: worse")
        # In a code span: of a bare number GitHub makes a link to that one commit, which is not what changed since then.
        since = {**dict.fromkeys(("anchor-worse", "a-slow-decline", "worse-than-the-release-and-errors-on-the-base-branch"), "commit `a0a0a0a0`"),
                 "a-baseline-with-uncommitted-changes": "the baseline (commit `c0c0c0c0` and uncommitted changes)"}
        words = SAME if name.startswith("same-plan") else NEXT.format(since.get(name, "commit `b0b0b0b0`"))
        assert (words in parts(text)[0]) is (worse and name not in known), name
        repair = re.search(r"\n\nNext: (open the log of this check\. It |run the workflow again on `main`\. |record the baseline again, )", text) is not None
        assert text.count("Next: ") == (worse and name not in known or repair) and not (worse and repair), name
    # One commit on both sides, such as a run every night: nothing changed since then, unless it is in no commit.
    first = whole("worse")
    report = copy.deepcopy(first)
    report["candidate"]["head"] = report["baseline"]["head"]
    assert SAME in gate.comment(report)
    report["candidate"]["diff_clean"] = False
    assert NEXT.format("commit `b0b0b0b0`") in gate.comment(report)
    # The commit is not all that the baseline was, whichever commit the new version has. In one plan both sides have the same changes.
    report["baseline"]["diff_clean"] = False
    changed = NEXT.format("the baseline (commit `b0b0b0b0` and uncommitted changes)")
    assert changed in gate.comment(report)
    report["compare"]["same_plan"] = True
    assert SAME in gate.comment(report)
    report["compare"]["same_plan"], report["candidate"]["diff_clean"] = False, True
    assert changed in gate.comment(report)
    report["candidate"]["head"] = "c0" * 20
    assert changed in gate.comment(report)
    report["candidate"]["head"] = report["baseline"]["head"] = None
    assert NEXT.format("the baseline") in gate.comment(report)
    report["baseline"]["diff_clean"] = True
    assert NEXT.format("the baseline") in gate.comment(report)
    report = first
    report["baseline"]["head"] = None
    assert NEXT.format("the baseline") in gate.comment(report)
    # Errors before do not explain a drop now. Errors now do.
    many = {"errors": 9, "results": 50}
    report["compare"]["error_results"] = {"baseline": many, "candidate": {"errors": 0, "results": 50}}
    assert "Next: " in gate.comment(report)
    report["compare"]["error_results"] = {"baseline": {"errors": 0, "results": 50}, "candidate": many}
    assert "Next: " not in gate.comment(report)
    report = whole("anchor-worse")
    report["anchor"]["diff_clean"] = False
    assert NEXT.format("the older release (commit `a0a0a0a0` and uncommitted changes)") in gate.comment(report)
    report["anchor"]["compare"]["error_results"] = {"baseline": {"errors": 0, "results": 50}, "candidate": many}
    assert "Next: " not in gate.comment(report)


def test_the_terminal_and_the_summary_have_the_same_next_step(whole):
    """Only the comment named a cause outside the code."""
    said = 0
    for name, text in COMMENTS.items():
        if not (CASES/name/"expected-summary.md").exists():
            continue
        step = [line for line in text.splitlines() if line.startswith("Next: ")]
        lines = (CASES/name/"expected-summary.md").read_text().splitlines()
        assert [line for line in lines if line.startswith("Next: ")] == step, name
        if step:
            assert lines.index(step[0]) < next(place for place, line in enumerate(lines) if line.startswith(("Baseline: ", "Candidate: ")))
            said += 1
    assert said > 10
    report = whole("worse")
    lines = gate.human_lines(report)
    place = lines.index(NEXT.format("commit b0b0b0b0"))
    assert lines[place - 1].startswith("What this check could see: ") and lines[place + 1].startswith("Baseline: ")
    assert not any(line.startswith("Next: ") for line in gate.human_lines(whole("not-worse")))
    # What the reasons say of cases that nobody ran comes first there too.
    assert not any(line.startswith("Next: ") for line in gate.human_lines(whole("case-without-a-result")))


def test_the_next_step_after_a_loss_against_the_anchor_is_about_the_anchor(whole):
    """The baseline can be the candidate's own first runs, and then the code is the same on those two sides only."""
    report = whole("anchor-worse")
    report["compare"]["same_plan"] = True
    assert "Next: look for the cause in what changed since commit `a0a0a0a0`, or in " in gate.comment(report)
    assert any(line.startswith("Next: look for the cause in what changed since commit a0a0a0a0, or in ") for line in gate.human_lines(report))


def test_changes_that_are_in_no_commit_are_said_beside_it(whole):
    """After the advice for changed test cases, both sides name one commit, and the baseline had the old prompt in it."""
    report = whole("anchor-worse")
    for changed in ((), ("baseline",), ("candidate",), ("anchor",), ("baseline", "candidate", "anchor")):
        for side in ("baseline", "candidate", "anchor"):
            report[side]["diff_clean"] = side not in changed
        after = {side: " and changes" if side in changed else "" for side in ("baseline", "candidate", "anchor")}
        [line] = [line for line in gate.comment(report).splitlines() if line.startswith("The baseline: ")]
        assert line == (f"The baseline: release `v1.3.0` at commit a0a0a0a0{after['baseline']}. Now (the candidate): plan "
                        f"{report['candidate']['plan_id'][:8]} at commit c0c0c0c0{after['candidate']}. The older release: plan "
                        f"{report['anchor']['plan_id'][:8]} at commit a0a0a0a0{after['anchor']}.")
        for lines in (gate.human_lines(report), gate.summary(report, {}).splitlines()):
            assert [f" at commit {head}{after[side]}{end}" in line for side, head, end in (("baseline", "a0a0a0a0", ";"), ("candidate", "c0c0c0c0", ", set"))
                    for line in lines if line.startswith(f"{side.capitalize()}: ")] == [True, True]
    # The report itself knows it of all three.
    with GENERATOR.base.fixed_forge() as forge:
        files, options = GENERATOR.Files(forge), gate.Options(require_timestamp=False, allow_dirty=True, anchor_commit=GATES.ANCHOR_HEAD, anchor_ancestor=True)
        for diff, clean in ((GATES.EMPTY, True), ("d1" * 32, False)):
            old, new, first = (files.imports(GENERATOR.QUIET[place], head, tag=tag, diff=diff) for place, head, tag in (
                (0, GATES.BASE_HEAD, "b"), (1, GATES.CAND_HEAD, "c"), (0, GATES.ANCHOR_HEAD, "a")))
            found = gate.evaluate(new, options, baseline=old, anchor=first)
            assert [found[side]["diff_clean"] for side in ("baseline", "candidate", "anchor")] == [clean] * 3
            assert gate.comment(found).count(" and changes.") == (0 if clean else 3)
    # A baseline of a branch has words of its own, and the summary says them twice.
    report = whole("branch-baseline")
    report["baseline"]["diff_clean"] = False
    assert "own run on `main` at b0b0b0b0 and changes. Now " in gate.comment(report)
    assert "own run on `main` at b0b0b0b0 and changes; file SHA-256" in gate.summary(report, {})
    # Text of the rule of 0.2 stays as it was.
    report, _ = GATES.run(VECTORS/"gate"/"candidate-dirty", whole.folder, "exact")
    assert report["candidate"]["diff_clean"] is False and not any("and changes" in line for line in gate.human_lines(report))
    (whole.folder/"anchor").mkdir()
    report, _ = GATES.run(VECTORS/"gate"/"anchor-worse", whole.folder/"anchor", "exact")
    assert set(report["anchor"]) == {"file_sha256", "plan_id", "head", "tag", "lock8", "compare", "claims"}


def test_the_number_of_a_record_is_said_when_others_came_before_it(whole):
    """After tallylock run --new-record nothing in the answer said that the same version had a record before."""
    for number, said in ((1, ""), (2, ", number 2 in its folder,"), (4, ", number 4 in its folder,")):
        report = numbered(number)
        assert report["candidate"]["plan_number"] == number and "plan_number" not in report["baseline"]
        plan = report["candidate"]["plan_id"][:8]
        assert f" Now (the candidate): plan {plan}{said} at commit c0c0c0c0." in gate.comment(report).partition("<details>")[2]
        for lines in (gate.human_lines(report), gate.summary(report, {}).splitlines()):
            assert [line.partition("; ")[0] for line in lines if line.startswith("Candidate: ")] == [
                f"Candidate: plan {plan}{said} at commit c0c0c0c0, set {'`golden set`' if lines[0].startswith('#') else 'golden set'}, lock "
                f"{report['candidate']['lock8']}"]
        report["candidate"]["head"] = None
        assert f" Now (the candidate): plan {plan}{said.removesuffix(',')}.\n" in gate.comment(report)
    assert "plan_number" not in numbered(4, rule="exact")["candidate"]
    broken = gate.evaluate(b"{}", gate.Options(require_timestamp=False), baseline=None)
    assert broken["candidate"]["plan_number"] is None and "in its folder" not in gate.summary(broken, {}) + gate.comment(broken)


def numbered(number, **options):
    """The gate's report on a pair without a loss, whose candidate is the record with this number in its folder."""
    with GENERATOR.base.fixed_forge() as forge:
        files = GENERATOR.Files(forge)
        lock = GENERATOR.build.make_lock(case_ids=[f"case-{place + 1:03d}" for place in range(30)])
        plan = GATES.plan(lock, 5, GATES.CAND_HEAD)
        plan["metadata"]["tallylock_plan"]["plan_number"] = number
        old, new = files.imports(GENERATOR.QUIET[0], GATES.BASE_HEAD), files.imports(GENERATOR.QUIET[1], GATES.CAND_HEAD, tag="c", manifest=plan)
    new = new.replace(b"(1 of 1 in repo)", f"({number} of {number} in repo)".encode())
    return gate.evaluate(new, gate.Options(require_timestamp=False, **options), baseline=old)


# An old baseline.

# A timestamp says that a run had been made by then, and not when.
OLDER = "The baseline's runs were timestamped {} days before the new ones"
BESIDE = f"{OLDER}, so any such change since then can be in this comparison too."
ALONE = f"{OLDER}. A change outside the code since then, such as the model behind an API, can be in this comparison too."
LEAVE_OUT = "To leave that out, record the baseline again now."


def aged(name, before, now, **options):
    """The gate's report on a pair of compare --claims whose last runs were signed at these times: one, several, or None for no
    timestamp. A number in front of a time says that another run was signed then, and "x" that nobody trusts who signed."""
    forge, other = Forge(), Forge()
    sides = []
    for side, times in (("candidate", now), ("baseline", before)):
        doc, heads = json.loads((VECTORS/"compare-noise"/name/f"{side}.tallylock.json").read_bytes()), {}
        for item in [] if times is None else [times] if isinstance(times, str) else times:
            mark, time = item if isinstance(item, tuple) else (len(doc["ledger"]), item)
            seq = len(doc["ledger"]) if mark == "x" else mark
            reply = (other if mark == "x" else forge).reply(hashlib.sha256(doc["ledger"][seq - 1].encode()).digest(), gen_time=time)
            heads.setdefault(seq, []).append(base64.b64encode(reply).decode())
        doc["heads"] = [{"seq": seq, "ots": None, "tsr": tokens} for seq, tokens in sorted(heads.items())]
        sides.append(json.dumps(doc).encode())
    return gate.evaluate(sides[0], gate.Options(require_timestamp=False, **options), baseline=sides[1], roots=(forge.root,))


def test_how_much_older_a_baseline_is():
    """Compared with a baseline of November, nothing said how old it was, and the model behind the API had changed since."""
    now = "20261222120000Z"
    for before, days in (("20261107120000Z", 45), ("20261215115959Z", 7), ("20261215120000Z", None), ("20261215120001Z", None),
                         ("20261222120000Z", None), ("20270301120000Z", None), ("20251222120000.5Z", 364), ("20251222120000Z", 365), (None, None),
                         # Two services signed one head: it was there at the earlier time.
                         (["20261214110000Z", "20261216120000Z"], 8), (["20261216120000Z", "20261214110000Z"], 8),
                         # Only the last run counts, and only a signature that passes its check.
                         ([(1, "20261001120000Z"), "20261220120000Z"], None), ([("x", "20261001120000Z"), "20261220120000Z"], None),
                         ([("x", "20261220120000Z"), "20261001120000Z"], 82)):
        report = aged("not-worse", before, now)
        assert report["baseline"]["time"] == ("no_proof" if before is None else "checked"), before
        assert report.get("baseline_days_older") == days, before
        assert any("timestamped" in line for line in gate.human_lines(report)) == ("timestamped" in gate.comment(report)) == (days is not None)
    for times in ((None, now), ("20261107120000Z", None), ([(1, "20261107120000Z")], now), ("20261107120000Z", [(1, now)])):
        assert "baseline_days_older" not in aged("not-worse", *times), times
    # Without a comparison, nothing is in it. The rule of 0.2 has a report of its own.
    for name, options in (("case-gone", {}), ("same-plan-forked", {}), ("not-worse", {"record_only": True}), ("not-worse", {"rule": "exact"})):
        assert "baseline_days_older" not in aged(name, "20261107120000Z", now, **options), name


def test_an_old_baseline_is_a_part_of_the_next_step_beside_a_loss():
    report = aged("worse", "20261107120000Z", "20261222120000Z")
    more = f"{BESIDE.format(45)} {LEAVE_OUT}"
    text = gate.comment(report)
    assert f"\n{NEXT.format('commit `b0b0b0b0`')} {more}\n" in parts(text)[0] and text.count("timestamped") == 1
    here = f"{more[:-1]}, as a new record (tallylock run --new-record)."
    assert f"{NEXT.format('commit b0b0b0b0')} {here}" in gate.human_lines(report)
    summary = gate.summary(report, {})
    assert f"\n{NEXT.format('commit `b0b0b0b0`')} {here}\n" in summary and summary.count("timestamped") == 1
    # A workflow makes a new record each time.
    report["context"] = {"run_id": "7"}
    assert f"{NEXT.format('commit b0b0b0b0')} {more}" in gate.human_lines(report)
    assert f"\n{NEXT.format('commit `b0b0b0b0`')} {more}\n" in gate.summary(report, {}) and f" {more}\n" in gate.comment(report)
    # Without that line, it stands where it does beside any other answer.
    report["compare"]["error_results"] = {"baseline": {"errors": 0, "results": 50}, "candidate": {"errors": 9, "results": 50}}
    seen, fold = parts(gate.comment(report))
    assert "Next: " not in seen and "timestamped" not in seen and f"\n{ALONE.format(45)} {LEAVE_OUT}\n" in fold


def test_an_old_baseline_beside_another_answer_waits_in_the_fold():
    for name in ("not-worse", "better", "unclear"):
        report = aged(name, "20261107120000Z", "20261222120000Z")
        seen, fold = parts(gate.comment(report))
        words = f"{ALONE.format(45)} {LEAVE_OUT}"
        assert "timestamped" not in seen and f"\n{words}\n" in fold.partition(" runs before and ")[2] and fold.count("timestamped") == 1, name
        assert "<summary>More: the runs, " in fold
        here = f"{words[:-1]}, as a new record (tallylock run --new-record)."
        lines = gate.human_lines(report)
        assert lines[lines.index(here) - 1].startswith("Candidate: ") and f"\n{here}\n" in gate.summary(report, {})
        report["context"] = {"run_id": "7"}
        assert words in gate.human_lines(report) and f"\n{words}\n" in gate.summary(report, {})
    # One record on both sides: nobody can record its first runs again.
    report = aged("same-plan-later-runs-worse", "20261107120000Z", "20261222120000Z")
    assert f"\n{SAME} {BESIDE.format(45)}\n" in gate.comment(report) and f"{SAME} {BESIDE.format(45)}" in gate.human_lines(report)
    # An anchor is an old release, and is meant to be old.
    report = aged("not-worse", "20261107120000Z", "20261222120000Z")
    report["claims"], report["anchor"] = {"pass_rate": "not_worse"}, {**report["baseline"], "compare": aged("worse", None, None)["compare"],
                                                                         "claims": {"pass_rate": "worse"}, "tag": None}
    report["reasons"].append({"code": "anchor_claim_worse", "severity": "block", "claim": "pass_rate", "detail": "x"})
    seen, fold = parts(gate.comment(report))
    assert NEXT.format("commit `b0b0b0b0`") in seen and "timestamped" not in seen and f"\n{ALONE.format(45)} {LEAVE_OUT}\n" in fold


def test_cases_that_were_not_run_have_advice_of_their_own():
    lock = "Then look first whether anything else got worse, because a new lock would hide that. After that, run your eval once, "
    for name, words in (("case-without-a-result", f"\n1 case has no result now. Did you take it out on purpose? {lock}"),
                        ("cases-without-a-result-among-others", f"\n3 cases have no result now. Did you take them out on purpose? {lock}"),
                        ("case-without-a-result-hidden", f"\n1 case has no result now. Did you take it out on purpose? {lock}")):
        assert parts(COMMENTS[name])[0].count(words) == 1, name
    assert "no result now" not in COMMENTS["case-without-a-result-on-either-side"]


def test_cases_that_ran_for_the_anchor_and_not_now_have_that_advice_too(whole):
    report = whole("anchor-worse")
    report["anchor"]["compare"]["pass_rate"]["no_result"] = {"count": 2, "broken": 2, "cases": ["case-001", "case-002"]}
    report["new_lock"] = {"command": "tallylock lock new", "fill_in": []}
    text = gate.comment(report)
    assert "\n2 cases have no result now. Did you take them out on purpose? " in text and "Next: " not in text
    assert "- `case-002`: no result now\n- `case-003`\n" in text


# How small a drop the check can see.

def limits(*names, more=True, **changes):
    compare = claims("not-worse", **changes)
    return gatecomment._limits([(name, compare[name]) for name in names], gatecomment._Runs(compare, "before"), more)


def test_how_small_a_drop_it_can_see_is_in_sight_unless_the_answer_is_worse():
    for name, text in COMMENTS.items():
        seen, fold = parts(text)
        limit = "can look like noise" in text
        assert (("can look like noise" in fold) is limit and "can look like noise" not in seen) if text.startswith("### TallyLock: worse") else (
            "can look like noise" not in fold), name
        assert "would usually notice" not in seen, name
    assert sum("can look like noise" in text for text in COMMENTS.values()) > 40
    for name in ("worse", "cost-worse", "a-broken-case-inside-the-tolerance", "plain-higher-worse"):
        assert "can look like noise" in parts(COMMENTS[name])[1], name
    # Costs without any noise have no such limit.
    assert "of less than 0.000000" not in "".join(COMMENTS.values()) and "of the cost per finished task" not in parts(COMMENTS["a-broken-case-inside-the-tolerance"])[1]


def test_the_limits_say_what_they_are_about():
    drop = " of less than 8.0 points can look like noise when it is spread over many cases. More runs find smaller drops: with 20 runs of each version the limit would be about 3.5 points."
    assert limits("pass_rate") == [f"A drop{drop}"] and limits("pass_rate", "cost") == [
        f"A drop of the pass rate{drop}", "A rise of the cost per finished task of less than 0.000227 USD can look like noise."]
    # A drop of any size, when the rate cannot fall so far or when no drop would do.
    any_size = "Spread over many cases, a drop of any size can look like noise."
    assert limits("pass_rate", pass_rate__test__half_width=None) == [f"{any_size} More runs help: with 20 runs of each version, only one of less than about 3.5 points could."]
    assert limits("pass_rate", pass_rate__test__half_width=None, pass_rate__test__half_width_4x=None) == [any_size]
    # What more runs could see is of no use beside a clear answer.
    assert limits("pass_rate", more=False) == [f"A drop{drop.partition(' More runs')[0]}"]
    assert limits("pass_rate", more=False, pass_rate__test__half_width=None) == [any_size]
    assert limits("pass_rate", pass_rate__test__half_width=None, pass_rate__state="worse") == [] == limits("pass_rate", pass_rate__runs__candidate=2)
    assert limits("pass_rate", pass_rate__observed__baseline="0") == []
    # Where all that could break may break unseen, that is said too.
    few = {"pass_rate__broken__steady": 1, "pass_rate__test__would_notice": 2, "interventions__broken__steady": 1, "interventions__test__would_notice": 2}
    assert limits("pass_rate", "interventions", **few)[-1] == (
        "This check might not notice if 1 case broke, the only one that passed all 5 runs before, or if 1 case needed a human in all 5 runs now, the only one that needed none "
        "in the 5 runs before.")
    score = expected("plain-unclear")["compare"]
    assert gatecomment._limits([("score", score["score"])], gatecomment._Runs(score, "before")) == ["A drop of less than 0.013 can look like noise. More runs find smaller drops: with 16 runs of each version the limit would be about 0.007."]
    assert gatecomment._limits([("score", score["score"])], gatecomment._Runs(score, "before"), False) == ["A drop of less than 0.013 can look like noise."]
    assert "Five runs of each version can see smaller changes than three.\n" in parts(COMMENTS["plain-unclear"])[0]


def test_what_more_runs_could_see_stands_only_beside_an_answer_that_is_open(whole):
    """0.3.10: the sentence stood nearly everywhere, and nobody knew what to do with it."""
    seen = {True: 0, False: 0}
    for name, text in COMMENTS.items():
        line = text.partition("\n")[0]
        there, wanted = bool(re.search("More runs (?:find smaller|help)", text)), ": no clear change" in line or ": not enough runs" in line
        assert wanted or not there, name
        assert "With 20 runs" not in text and "With four times" not in text, name
        seen[wanted] += "can look like noise" in text and there is wanted
    assert min(seen.values()) > 10, seen
    # The terminal and the summary do the same, and the anchor counts as well.
    for name, there in (("better", False), ("worse", False), ("not-worse", True), ("anchor-worse", False), ("tolerance-holds-a-real-drop", False)):
        report = whole(name)
        for text in (gate.summary(report, {}), "\n".join(gate.human_lines(report))):
            assert "can look like noise" in text and ("More runs find smaller drops: with " in text) is there, name


# The table.

def test_a_cost_with_too_few_runs_is_not_said_twice(whole):
    for name, limit in (("baseline-run-far-below", "0.001871"), ("one-very-bad-run", "0.001411")):
        text = gate.comment(whole(name))
        assert text.count(limit) == 1 and f"The runs differ so much that a rise of {limit} USD would look like noise." in text, name
    # Of a score there is more to say: what more runs would do.
    text = gate.comment(whole("plain-too-uneven"))
    assert re.search(r"so much that a (drop|rise) of ([0-9.]+) would look like noise\. .*\n\nA \1 of less than \2 can look like noise\. More runs find smaller \1s: with .* the limit would be about", text)


def test_the_table_is_narrow_enough_for_a_phone():
    """Four columns, the result in the second one. With five the last one was cut, and the last one was the result."""
    for name, rows in (
            ("worse", ["| | Result | Before | Now |", "|---|---|---|---|", "| pass rate | worse | 90.7% | 67.3% |",
                       "| cost per finished task | worse | 0.001103 | 0.001485 |", "| human help | not worse | 0.0% | 0.0% |\n"]),
            ("anchor-worse", ["| | Result | Baseline | Now |"]), ("plain-unclear", ["| score | unclear | 0.900 | 0.892 |\n"]),
            ("no-task-finished", ["| cost per finished task | worse | 0.001000 | none |"]),
            ("cost-baseline-lower-bound-unknown", ["| cost per finished task | unknown | at least 0.001975 | 0.002000 |"]),
            ("errors-among-others", ["| cost per finished task | worse | 0.001056 | at least 0.001294 |"]),
            ("too-few-cases", ["| pass rate | not enough runs |"])):
        assert "\n" + "\n".join(rows) in COMMENTS[name], name
    assert not any(line.startswith("|") for line in COMMENTS["case-gone"].splitlines())


@pytest.mark.parametrize("name, before, now, least, cells", [
    # As in the sentences: two that differ do not look the same.
    ("pass_rate", "9001/10000", "9/10", (0, 0), ["90.01%", "90.00%"]), ("pass_rate", "1", "1999/2000", (0, 0), ["100.00%", "99.95%"]),
    ("score", "0.5", "0.5004", (0, 0), ["0.5000", "0.5004"]), ("cost", "0.001", "0.0010001", (0, 0), ["0.0010000", "0.0010001"]),
    # Only a lower bound is rounded down.
    ("cost", "0.0010009", "0.0020009", (1, 1), ["at least 0.001000", "at least 0.002000"]), ("cost", "0.0010009", "0.0020009", (0, 0), ["0.001001", "0.002001"]),
    ("cost", None, "0.0010009", (0, 1), ["none", "at least 0.001000"]), ("cost", "0.0010009", None, (0, 0), ["0.001001", "none"]),
    # A side whose runs all failed has no rate, and the other one is a rate as everywhere: "0.988" stood beside "98.8%".
    ("pass_rate", "79/80", None, (0, 0), ["98.8%", "none"]), ("pass_rate", None, "1999/2000", (0, 0), ["none", "99.95%"]),
    ("interventions", None, "1/16", (0, 0), ["none", "6.2%"]), ("interventions", "0", None, (0, 0), ["0.0%", "none"]),
    ("score", None, "0.9", (0, 0), ["none", "0.900"])])
def test_the_cells_of_a_row(name, before, now, least, cells):
    item = {"observed": {"baseline": before, "candidate": now}, "at_least": {"baseline": bool(least[0]), "candidate": bool(least[1])}}
    assert gatecomment._cells(name, item) == cells


# Everything else in sight.

def test_beside_a_worse_answer_the_other_claims_wait_until_the_next_step_is_said():
    """The cost was only unclear, and its three lines pushed the broken cases off the screen of a phone."""
    for name, *order in (
            ("broken-cases-only", "The pass rate fell", "Broken cases (3).", "Next: ", "The cost per finished task went from"),
            ("hostile-case-names", "Broken case", "Next: ", "This check is too weak"),
            ("case-without-a-result-on-either-side", "Broken case", "Next: ", "could not be compared"),
            # Two claims that are worse are both the answer.
            ("worse", "The pass rate fell", "The cost per finished task rose", "Broken cases (4).", "Next: "),
            # The cases of a claim that is not worse wait with it, and so does "no case broke".
            ("a-broken-case-inside-the-tolerance", "The cost per finished task rose", "Next: ", "1 of 40 cases passed all 5 runs before", "a real drop", "Broken case (1)."),
            ("cost-worse", "The cost per finished task rose", "Next: ", "No case broke."),
            ("anchor-worse", "Compared with the older release", "Broken cases (4).", "Next: ", "No case broke against the baseline."),
            # Its advice stands in the place of the next step.
            ("case-without-a-result", "The pass rate fell", "Broken case (1).", "1 case has no result now.", "could not be compared"),
            # When nothing is worse, the cases come before the advice.
            ("case-without-a-result-hidden", "1 of 20 cases passed all 5 runs before", "Broken case (1).", "1 case has no result now.")):
        text = parts(COMMENTS[name])[0]
        places = [text.index(words) for words in [*order, "| | Result |"]]
        assert places == sorted(places), name


def test_the_sample_in_the_docs_is_what_the_tool_writes(whole):
    """docs/RELEASE_CHECK.md quotes the comment of a live pull request: three of 24 cases broke, and one of three flaky ones got
    better. The action puts "this check is red" in place of "the check fails", makes a link of the commit, and adds the end."""
    names = [*(f"steady-{number:02d}" for number in range(18)), "date-launch", "date-outage", "date-renewal", "flaky-a", "flaky-b", "flaky-c"]
    def side(*last):
        return [[1] * 18 + [int(run < passed) for passed in last] for run in range(5)]
    report = whole("worse")
    report["reasons"] = [item for item in report["reasons"] if item["code"] == "claim_worse" and item["claim"] == "pass_rate"]
    report["compare"].update(cost=None, interventions=None, pass_rate=noise.pass_rate(side(5, 5, 5, 3, 4, 4), side(0, 0, 0, 4, 4, 4), "0", names))
    report["claims"] = {"pass_rate": "worse"}
    report["context"] = {"receipt_url": "https://github.com/a/b/actions/runs/1#artifacts"}
    docs = (ROOT/"docs/RELEASE_CHECK.md").read_text("utf-8")
    commit = re.search(r"in what changed since commit ([0-9a-f]{8}),", docs).group(1)
    report["baseline"]["head"] = commit + 32 * "0"
    seen, fold = parts(gate.comment(report))
    quote = "".join(f"{line[2:]}\n" for line in docs.splitlines() if line.startswith(">"))
    shown, _, rest = quote.partition("\u25b8 ")
    assert seen.replace(f"`{commit}`", commit) == shown.replace("**TallyLock: worse, so this check is red**", "### TallyLock: worse, so the check fails")
    assert f"<summary>{rest.splitlines()[0]}</summary>" in fold


def test_beside_a_loss_a_gain_is_said_too(whole):
    report = whole("broken-cases-only")
    report["compare"]["cost"] = expected("better")["compare"]["cost"]
    report["reasons"] = [item for item in report["reasons"] if item["claim"] != "cost"]
    lines = [line for line in gate.comment(report).splitlines() if line]
    [place] = [place for place, line in enumerate(lines) if line == "The cost per finished task fell from 0.001293 to 0.001103 USD, more than noise explains."]
    assert lines[place - 1].startswith("Next: ") and lines[0] == "### TallyLock: worse, so the check fails"


def test_the_first_screen_holds_the_answer_the_broken_cases_and_the_next_step(whole):
    order = ["The pass rate fell", "Broken cases (4).", "6 other cases", "Next: ", "| | Result |", "<details>"]
    places = [COMMENTS["worse"].index(text) for text in order]
    assert places == sorted(places)
    # The claim of a pull request that broke three of 24 cases, as wide as a phone shows it: 46 letters a line, 21 pixels each,
    # and 16 between two paragraphs. The browser leaves about 600.
    report = whole("worse")
    report["reasons"] = [item for item in report["reasons"] if item["claim"] == "pass_rate"]
    report["compare"].update(cost=None, interventions=None)
    report["compare"]["pass_rate"].update(broken={**report["compare"]["pass_rate"]["broken"], "count": 3, "cases": ["date-launch", "date-outage", "date-renewal"]})
    report["compare"]["pass_rate"]["fell"]["count"] = 0
    text = gate.comment(report)
    screen = text[:text.index("| | Result |")]
    assert "Broken cases (3)." in screen and "Next: " in screen
    lines = sum(-(-len(line) // 46) for line in screen.splitlines())
    assert 21 * lines + 16 * screen.count("\n\n") < 450


def test_what_blocks_or_warns_is_never_in_the_fold():
    """D11. The reasons that are the answer have sentences of their own, and all the others stand there as they are."""
    listed = 0
    for name, text in COMMENTS.items():
        seen, fold = parts(text.replace("\\", ""))
        assert not re.search(r"Warning|Fails the check|ossibly broken|Earlier checks|is new in|are new in", fold), name
        # What a first line says of runs without results is not said again, and neither is that there is nothing to compare with yet.
        answer = {*gatecomment._LEAD, *gate._NO_RESULTS, *(["no_baseline"] if ": nothing to compare with yet, so " in text else [])}
        if any(item["code"] == "few_results" for item in expected(name)["reasons"]) or re.match(r"### TallyLock: (no results|only \d)", text):
            answer.add("too_many_failed_runs")
        tag = re.search(r"The older release: (`.*?`) at commit", fold)
        for item in expected(name)["reasons"]:
            if item["code"] not in (*answer, *gatewords.FIRST, "too_many_failed_runs") and item["severity"] != "note":
                label = {"block": "Fails the check", "warn": "Warning"}[item["severity"]]
                # What to paste stands below these lines (tests/test_what_to_paste.py).
                detail = item["detail"] if "accept" not in item and "new_lock" not in item else item["detail"].partition(", so ")[0].replace("candidate's ", "")
                detail = detail.replace("the anchor", f"release {tag[1]}" if tag else "the older release")
                assert f"\n- {label}: {detail}{'' if 'accept' in item or 'new_lock' in item else chr(10)}" in seen, name
                listed += 1
        assert text.count("Fails the check: ") == sum(item["severity"] == "block" and item["code"] not in answer for item in expected(name)["reasons"])
    assert listed > 10


def test_what_stops_the_check_for_another_reason_comes_before_the_answer(whole):
    dirty = {"code": "candidate_dirty", "severity": "block", "claim": None, "detail": "The candidate plan was recorded with uncommitted changes."}
    report = whole("not-worse")
    report.update(verdict="blocked", reasons=[*report["reasons"], dirty])
    lines = [line for line in gate.comment(report).splitlines() if line]
    assert lines[:3] == ["### TallyLock: no clear change, but the check fails for another reason", f"- Fails the check: {dirty['detail']}",
                         "No average got worse."]
    # Beside a worse answer it waits until the cases and the next step are said.
    report = whole("worse")
    report["reasons"].append(dirty)
    text = gate.comment(report)
    assert text.index("Next: ") < text.index("- Fails the check: ") < text.index("| | Result |")
    warned = [{**dirty, "severity": "warn", "detail": f"Reason {number}."} for number in range(6)]
    report["reasons"] += warned
    assert "- Warning: Reason 3.\n- and 2 more in the job summary\n" in gate.comment(report)
    report["reasons"].pop()
    assert "- Warning: Reason 3.\n- and 1 more in the job summary\n" in gate.comment(report)


def test_new_cases_are_in_sight_with_how_they_did():
    said = [item["detail"] for item in expected("added-cases")["reasons"] if item["code"] == "cases_added"]
    assert said[0].startswith("2 cases are new in the candidate's lock and passed 2 of 10 times.")
    assert f"\n{said[0]}\n" in parts(COMMENTS["added-cases"])[0]


def test_a_new_version_that_may_never_have_run_is_named_in_the_fold(whole):
    """It is normal most of the time, and in a green comment it made people doubt."""
    words = ("5 runs now gave the same results as a run before, case by case. That is normal when most cases give the same answer every time. If it "
             "surprises you, check that the new version really ran and wrote a new results file.")
    report = whole("eight-cases-and-five-runs")
    seen, fold = parts(gate.comment(report))
    assert fold.startswith(f"<details><summary>More: the runs, what this check can see, the commits, and the receipt</summary>\n\n5 runs before and 5 now, with 8 "
                           f"cases each.\n\n{words}\n\n") and "same results as" not in seen
    report["identical_to_baseline"].pop()
    assert "same results as" not in gate.comment(report)  # One run gave something else, so the new version ran.
    # As a warning it stands among the others in sight, once.
    report = whole("one-case-that-always-passed")
    for item in report["reasons"]:
        item["severity"] = "warn"
    assert parts(gate.comment(report))[0].count("same results as") == gate.comment(report).count("same results as") == 1
    said = {name for name, text in COMMENTS.items() if "the same results as a run" in text}
    assert len(said) > 5 and all(COMMENTS[name].startswith("### TallyLock: no clear change, ") for name in said)
    assert "5 runs now gave the same results as a run in the baseline" in COMMENTS["errors-in-the-anchor"]


def test_in_one_plan_only_the_later_runs_are_the_ones_now(whole):
    """The file of the candidate holds the runs before too, and they can be equal to each other."""
    report = whole("eight-cases-and-five-runs")
    report["compare"].update(same_plan=True)
    report["compare"]["baseline"].update(runs=5)
    report["compare"]["candidate"].update(runs=8, completed=8, compared=3)
    report["identical_to_baseline"] = [{"seq": seq, "same_as": {"side": "baseline", "seq": 1 if seq > 1 else 2}} for seq in range(1, 9)]
    assert "\n3 runs now gave the same results as a run before, case by case." in gate.comment(report)


def test_earlier_checks_of_the_commit_stay_in_sight():
    assert parts(COMMENTS["earlier-verdicts"])[0].endswith("\n\nEarlier checks of this commit:\n\n- run 99, attempt 1: **failed**\n"
                                                           "- run 99, attempt 2: passed\n- run 100, attempt 1: no answer\n\n")


# The fold.

def test_a_caller_can_add_lines_to_the_one_fold():
    for name, text in COMMENTS.items():
        lines = text.splitlines()
        assert text.count("<details>") == text.count("</details>") == text.count("<summary>") == 1, name
        start = lines.index(next(line for line in lines if line.startswith("<details>")))
        assert re.fullmatch(r"<details><summary>More: [a-z ,]+</summary>", lines[start]), name
        assert lines[start - 1] == lines[start + 1] == lines[-2] == "" and lines[-1] == "</details>" and text.endswith("\n"), name


def test_the_fold_says_what_is_in_it(whole):
    def said(name):
        return re.search(r"<summary>More: (.*)</summary>", COMMENTS[name])[1]
    assert said("worse") == "the runs, cases that moved, what this check can see, the commits, and the receipt"
    assert said("not-worse") == "the runs, what this check can see, the commits, and the receipt" and said("case-gone") == "the commits and the receipt"
    assert said("one-run-a-side") == "the runs, cases that moved, the commits, and the receipt"
    report = whole("case-gone")
    report["context"]["receipt_url"] = None
    assert "<summary>More: the commits and the log</summary>" in gate.comment(report)
    report["context"]["run_url"] = None
    assert "<summary>More: the commits</summary>" in gate.comment(report)
    report["baseline"]["plan_id"] = report["candidate"]["plan_id"] = None
    assert "<details>" not in gate.comment(report) and gate.comment(report).endswith("\n```\n\nThe line can stay in the file: it accepts this lock only, also later.\n")


def test_the_receipt_can_be_opened_by_somebody_who_gets_the_link(whole):
    """A run of GitHub shows its files only to who is signed in, at the bottom of a page that this reader has never seen."""
    run = "https://github.com/example/agent/actions/runs/101"
    page, gone = "Then open it on [the check page](https://triplepasslabs.com/tallylock/verify/), which uploads nothing.", " GitHub deletes the file, usually after 90 days."
    for name, text in COMMENTS.items():
        fold = parts(text)[1]
        assert (f'\nReceipt file: sign in to GitHub, open [this run]({run}/attempts/1#artifacts), and take the file from "Artifacts" at the bottom. {page}{gone}\n'
                in fold), name
        assert f"\n[The run of this check]({run}/attempts/1) has its log.\n" in fold, name
        assert len(re.findall(r"\]\(", re.sub(r"`[^`]*`", "", text))) == 3, name  # No other link.
    report = whole("worse")
    for url, words in ((run, f'sign in to GitHub, open [this run]({run}), and take the file from "Artifacts" at the bottom. {page}{gone}'),
                       (f"{run}/artifacts/7", f"sign in to GitHub and [download it]({run}/artifacts/7). {page}{gone}"),
                       # A company can have GitHub at an address of its own. Only GitHub has an attempt in the address of a run.
                       *((there, f'sign in to GitHub, open [this run]({there}), and take the file from "Artifacts" at the bottom. {page}{gone}')
                         for there in ("https://octo.ghe.com/a/b/actions/runs/7/attempts/2#artifacts", "https://git.example.com:8443/a/b/actions/runs/7/attempts/1")),
                       # Elsewhere nothing is known: the link can be a file, or a page that has it.
                       *((there, f"[get it here]({there}). {page}")
                         for there in ("https://github.com/a/b/releases/download/v1/a.json", "https://git.example.com/a/b/actions/runs/1",
                                       "https://git.example.com/a/b/actions/runs/1/attempts/1/jobs/2", "https://ci.example.com/a.zip"))):
        report["context"]["receipt_url"] = url
        assert f"\nReceipt file: {words}\n" in gate.comment(report), url


def test_the_fold_names_what_before_and_now_are():
    now = "Now (the candidate): plan d291afba at commit c0c0c0c0."
    for name, words in (("worse", f"\nBefore (the baseline): release `v1.3.0` at commit b0b0b0b0. {now}\n"),
                        ("branch-baseline", f"\nBefore (the baseline): the receipt recorded by this repository's own run on `main` at b0b0b0b0. {now}\n"),
                        ("anchor-worse", f"\nThe baseline: release `v1.3.0` at commit a0a0a0a0. {now} The older release: plan "),
                        ("errors-in-a-recorded-run", "\nThe candidate: plan e647459e at commit c0c0c0c0.\n")):
        assert words in parts(COMMENTS[name])[1], name


def test_the_runs_are_counted():
    def said(baseline=0, candidate=0, same_plan=False):
        return gatecomment._failed(claims(baseline__failed=baseline, candidate__failed=candidate, same_plan=same_plan), "before")
    assert said() == [] and said(1, 2) == ["1 run before failed, so it was not compared, and these numbers do not show it. 2 runs now failed, so they were "
                                           "not compared, and these numbers do not show them."]
    # The file of one plan holds the runs before too, with the one that failed there.
    assert said(1, 1, True) == ["1 run before failed, so it was not compared, and these numbers do not show it."]
    for name, words in (("plain-unclear", "4 runs before and 4 now."), ("one-run-a-side", "1 run before and 1 now, with 20 cases each."),
                        ("all-passed-beside-a-failed-run", "5 runs before and 5 now, with 8 cases each.")):
        assert f"\n\n{words}\n\n" in parts(COMMENTS[name])[1], name


def folded(**moves):
    """The cases that moved, for claims given as (fell, rose): how many each way, with 5 runs before and 4 now."""
    def evidence(fell, rose, state="unclear", broken=0, fixed=0, significant=False):
        def side(letter, count, before, now):
            return {"count": count, "left_out": max(0, count - 50),
                    "cases": [{"case": f"{letter}{place}", "baseline": before, "candidate": now} for place in range(min(count, 50))]}
        return {"state": state, "runs": {"baseline": 5, "candidate": 4}, "broken": {"count": broken, "significant": significant},
                "fixed": {"count": fixed, "cases": [f"g{place}" for place in range(fixed)]}, "fell": side("f", fell, 5, 3), "rose": side("r", rose, 1, 2)}
    compare = {"reason": None, "baseline": {"failed": 0}, "candidate": {"failed": 0}, **{name: None for name in noisecompare.CLAIMS}}
    compare.update({name: evidence(*values[:2], **(values[2] if len(values) > 2 else {})) for name, values in moves.items()})
    return gatecomment._moved(compare, gatecomment._Runs(compare, "before"), gatewords.code_span)


CHANCE = " that moved. One case alone can move by chance."


def test_the_fold_lists_the_cases_that_moved():
    assert folded(pass_rate=(1, 2)) == ["Cases" + CHANCE, "Passed less often:\n\n- `f0`: 5 of 5 runs before, 3 of 4 now",
                                        "Passed more often:\n\n- `r0`: 1 of 5 runs before, 2 of 4 now\n- `r1`: 1 of 5 runs before, 2 of 4 now"]
    for moves, heads in (({"pass_rate": (3, 0)}, ["Passed less often:"]), ({"pass_rate": (0, 1)}, ["Passed more often:"]),
                         ({"interventions": (1, 2)}, ["Needed a human more often:", "Needed a human less often:"]),
                         ({"pass_rate": (3, 2), "interventions": (0, 1)}, ["Passed less often:", "Passed more often:", "Needed a human less often:"])):
        assert [text.splitlines()[0] for text in folded(**moves)] == ["Cases" + CHANCE, *heads]
    # At most ten names each, and how many more there are.
    less, more = folded(pass_rate=(11, 70))[1:]
    assert less.count("- `f") == more.count("- `r") == 10 and less.endswith("\n- and 1 more") and more.endswith("\n- and 60 more")
    assert folded(pass_rate=(0, 0), interventions=(0, 0)) == folded() == []


def test_the_fold_leaves_out_what_is_named_above():
    # Worse, and no case broke for sure: the cases that fell stand open above.
    assert folded(pass_rate=(3, 0, {"state": "worse"})) == []
    assert folded(pass_rate=(3, 1, {"state": "worse"}))[0] == "Other cases" + CHANCE and len(folded(pass_rate=(3, 1, {"state": "worse"}))) == 2
    # With broken cases they do not, but the broken ones do.
    assert [text.splitlines()[0] for text in folded(pass_rate=(3, 1, {"state": "worse", "broken": 2, "significant": True}))] == [
        "Other cases" + CHANCE, "Passed less often:", "Passed more often:"]
    fixed = folded(pass_rate=(3, 1, {"fixed": 1}))
    assert fixed[0] == "Other cases" + CHANCE  # The one that was repaired stands in sight (tests/test_never_passed.py).
    assert folded(interventions=(0, 0, {"fixed": 2})) == ["2 cases needed a human in all 5 runs before and in none of the 4 runs now."]
    # A case that broke or was fixed is no other case.
    assert "`case-001`" not in parts(COMMENTS["errors-among-others"])[1]
