"""The comment names the release that a version is compared with, and says nothing of an "anchor" (0.3.8). That is the word of the option and of
the codes, and whoever reads a comment never typed it."""
import json
import re

import pytest

from gate_receipts import A, B, C, GENERATOR, HERE, ON_MAIN, VECTORS, codes, first, judged, made, paragraphs, rows, said
from tallylock import gate, gatewords
from tallylock.imports import lock as locks


TAGGED = {**ON_MAIN, "event": "pull_request", "anchor_tag": "v1.1.1"}
RELEASE, FAILS, WARNS = "release `v1.1.1`", "- Fails the check: ", "- Warning: "
SCORES, CASES = [(90, 100)] * 5, rows(*["11111"] * 16)
WIDER = GENERATOR.pairs.tol("0.05")
LOST = "the results file `.latest_run_full.json` was missing, was older than the run, or could not be read."


def plain(text):
    """A line of the list without the backslashes that keep it plain in Markdown."""
    return text.replace("\\", "")


def setup(digit):
    return {"dataset": {"name": "x.yaml", "sha256": digit * 64}}


def lines(anchor, now=None, main=None, context=TAGGED, **options):
    """The list of reasons in the comment, a line each."""
    report = judged(now or made(C), main or made(B), context, anchor=anchor, **options)
    return [plain(line) for part in paragraphs(report) for line in part.splitlines() if line.startswith((FAILS, WARNS))]


PLAIN = {"now": made(C, scores=SCORES), "main": made(B, scores=SCORES), "score_direction": "higher"}
MANY = [*["11111"] * 30, *["00000"] * 5, *["11111"] * 6]


@pytest.mark.parametrize("anchor, more, line", [
    (b"nothing", {}, f"{FAILS}The file of {RELEASE} is not a receipt file, so nothing was compared with it. tallylock export PLAN_ID --format receipt writes one."),
    (made(A, (), dead=5), {}, f"{FAILS}None of the 5 runs of {RELEASE} gave results, so there is nothing to compare with. In 5 of 5 runs of that release, {LOST.replace('`', '').replace(' .latest_run_full.json', '')}"),
    (made(A, rows(*["eeeee"] * 16)), {}, f"{FAILS}80 of 80 results of {RELEASE} are errors, so there is nothing to compare with: the eval got no answer or no score there."),
    (made(A, rows(*["11111"] * 17)), {}, f"{FAILS}The lock changed since {RELEASE} (1 case is gone), so nothing was compared with it."),
    (made(A, rows(*["11111"] * 17)), {"on_lock_change": "accept", "main": made(B, rows(*["11111"] * 18))}, f"{WARNS}The lock changed since {RELEASE} (1 case is gone), so nothing was compared with it. on-lock-change: accept allows that."),
    (made(A, scores=SCORES), {}, f"{FAILS}The candidate has a lock and {RELEASE} has none, so nothing was compared with it."),
    (made(B), {}, f"{FAILS}The runs of {RELEASE} were not shown to be recorded at the commit of that release, or that commit was not shown to be an ancestor of the candidate commit, "
                  "so nothing was compared with them."),
    (made(A, rows(*["11"] * 16)), {}, f"{FAILS}Compared with {RELEASE}: Too few runs to judge: that release has 2 completed runs and the candidate has 5, and each side needs at least 3. "
                                      "Record 5 runs of each version."),
    (made(A), {"now": made(C, tolerance=WIDER), "main": made(B, tolerance=WIDER)}, f"{FAILS}The candidate's pass rate tolerance 0.05 (5.0 points) is wider than 0 in {RELEASE}."),
    (made(A), {"on_identical": "warn"}, f"{WARNS}5 candidate runs gave the same results as a run of {RELEASE}, case by case. {gatewords.same_results(5, 'anchor').partition('. ')[2]}"),
    (made(A, tag="c"), {}, f"{FAILS}Candidate attempt 1 imported the same primary export, byte for byte, as attempt 1 of {RELEASE}."),
    (made(A, rows(*["11111"] * 35, *["00000"] * 6)), {"now": made(C, rows(*MANY)), "main": made(B, rows(*MANY))},
     f"{WARNS}Compared with {RELEASE}: 5 of 41 cases passed every run of that release and no candidate run, more than chance explains. The pass rate did not fall, because other cases improved, "
     "so this is a warning and not a block. Look at these cases."),
    (made(A, rows(*["00000"] * 16)), {}, f"{FAILS}Compared with {RELEASE}: The cost per finished task could not be compared: no run of that release finished a task."),
    (made(A, rows(*["11111"] * 15, "1111m")), {}, f"{FAILS}Compared with {RELEASE}: The cost per finished task could not be compared: the cost of that release is only a lower bound, because some "
                                                  "tasks have no recorded cost."),
    (made(A, rows(*["10000"] * 16)), {}, f"{FAILS}Compared with {RELEASE}: Too few runs to judge the cost per finished task: 1 run of that release and 5 candidate runs finished a task with every cost "
                                         "known, and each side needs at least 3. "),
    (made(A, rows(*["11000"] * 16)), {}, f"{FAILS}Compared with {RELEASE}: Too few runs to judge the cost per finished task: 2 runs of that release and 5 candidate runs finished "),
    (made(A, scores=[*SCORES[:4], None]), PLAIN, f"{FAILS}1 completed run of {RELEASE} and 0 completed candidate runs carry no score, so an average would leave them out."),
    (made(A, scores=SCORES, argv=["python", "other.py"]), PLAIN, f"{FAILS}The candidate ran a different command than {RELEASE}, so the two scores may not measure the same thing."),
    (made(A, scores=SCORES, setup=setup("1")), PLAIN, f"{FAILS}Release `v1.1.1` recorded its dataset and the candidate did not, so their scores cannot be compared."),
    # The reason itself does not say which two.
    (made(A, scores=SCORES, setup=setup("1")), {"now": made(C, scores=SCORES, setup=setup("2")), "main": made(B, scores=SCORES, setup=setup("2")), "score_direction": "higher"},
     f"{FAILS}Compared with {RELEASE}: The two plans record a different dataset, so their scores cannot be compared.")])
def test_each_reason_about_it_names_the_release(anchor, more, line):
    found = lines(anchor, **more)
    assert any(item.startswith(line) for item in found), found
    nameless = lines(anchor, **more, context={**TAGGED, "anchor_tag": None})
    instead = line.replace(RELEASE, "the older release").replace("Release `v1.1.1`", "The older release")
    assert any(item.startswith(instead) for item in nameless), nameless


def test_a_reason_that_both_comparisons_have_stands_once():
    """TallyLock was not told which test set was used, now or ever."""
    found = lines(made(A, scores=SCORES), **PLAIN)
    assert found == [f"{WARNS}TallyLock was not told which test set was used, so it cannot see if it changed. Record it with tallylock run --dataset FILE."]


def test_no_comment_says_anchor():
    seen = 0
    for path in (VECTORS/"gate-noise").glob("*/expected-comment.md"):
        text = path.read_text()
        assert "anchor" not in text.lower(), path.parent.name
        seen += "release `v1.0.1`" in text or "older release" in text
    assert seen >= 9


GOOD, WORSE = rows(*["11111"] * 30), rows(*["11111"] * 24, *["00000"] * 6)
SHAKY = made(A, rows(*["11111"] * 28, "11110", "11110"))


def test_every_place_in_the_comment_has_the_name():
    report = judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "baseline_branch": None}, anchor=made(A, GOOD))
    text = gate.comment(report)
    assert first(report) == f"### TallyLock: worse than {RELEASE}, so the check fails"
    for part in (f"\n\nCompared with {RELEASE}, the pass rate fell from 100.0% to 80.0%. ", f"\n\nBroken cases (6). They passed all 5 runs in {RELEASE} and none of the 5 runs now:\n",
                 " The older release: `v1.1.1` at commit a0a0a0a0.\n"):
        assert text.count(part) == 1, part
    # A release of its own for the baseline keeps the word before the tag.
    both = gate.comment(judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "baseline_branch": None, "baseline_tag": "v1.2.0"}, anchor=made(A, GOOD)))
    assert "The baseline: release `v1.2.0` at commit b0b0b0b0. Now (the candidate): plan " in both and " The older release: `v1.1.1` at commit a0a0a0a0.\n" in both


def test_an_older_release_with_changes_that_nobody_committed():
    dirty = judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "baseline_branch": None}, anchor=made(A, GOOD, diff="0" * 64))
    assert f"Next: look for the cause in what changed since {RELEASE} (commit `a0a0a0a0` and uncommitted changes), or " in gate.comment(dirty)
    for text in (gate.summary(dirty, {}), "\n".join(gate.human_lines(dirty)).replace("release v1.1.1", RELEASE)):
        assert f"what changed since the anchor, {RELEASE} (commit " in text


def test_the_other_first_lines_about_it():
    blocks = judged(made(C, rows(*["11111"] * 28, "11110", "11110")), made(B, rows(*["11111"] * 28, "11110", "11110")), {**TAGGED, "baseline_branch": None}, anchor=made(A, GOOD),
                    on_unclear="block")
    assert codes(blocks)["anchor_claim_unclear"] == "block" and first(blocks) == f"### TallyLock: it may be worse than {RELEASE}, so the check fails"


# The answer and the release do not say two things (0.3.8).

def test_a_drop_against_the_release_that_may_be_noise_is_a_part_of_the_answer():
    """"Not shown to be worse. No average got worse." stood above "The pass rate went from 100.0% to 98.7%"."""
    now = rows(*["11111"] * 28, "11110", "11110")
    report = judged(made(C, now), made(B, now), TAGGED, anchor=made(A, GOOD))
    seen = paragraphs(report)
    assert codes(report)["anchor_claim_unclear"] == "warn" and seen[0] == "### TallyLock: no clear change, so the check passes"
    assert seen[1].startswith(f"Not shown to be worse. Compared with {RELEASE}, the pass rate went from 100.0% to 98.7%, and this check cannot tell that from noise: with nothing changed, ")
    assert "\nNo average got worse." not in gate.comment(report) and "Compared with the baseline, no average got worse." in seen
    assert not any(line.startswith(WARNS) for line in gate.comment(report).splitlines()) and " On `main` the " not in gate.comment(report)
    # Without a drop it is the whole answer, as before.
    alone = judged(made(C, now), made(B, now), TAGGED, anchor=made(A, now))
    assert paragraphs(alone)[1] == "Not shown to be worse. No average got worse."


# The terminal and the summary keep the word, and say once in a sentence which release it is.

def test_the_terminal_says_which_release_the_anchor_is():
    report = judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "baseline_branch": None}, anchor=made(A, GOOD))
    text, terminal = gate.summary(report, {}), "\n".join(gate.human_lines(report))
    assert "`anchor_claim_worse`. Compared with the anchor, release `v1.1.1`: The pass rate fell from 100.0% to 80.0%." in text
    assert "(anchor_claim_worse): Compared with the anchor, release v1.1.1: The pass rate fell from 100.0% to 80.0%." in terminal
    # Not in the report, whose sentences hold no names.
    assert said(report, "anchor_claim_worse")[0].startswith("Compared with the anchor: The pass rate fell") and "v1.1.1" not in str(report["reasons"])
    changed = judged(made(C), made(B), TAGGED, anchor=made(A, rows(*["11111"] * 17)))
    assert "The lock changed since the anchor, release v1.1.1 (1 case is gone), so nothing" in "\n".join(gate.human_lines(changed))
    assert "Case that is gone since the anchor, release v1.1.1 (1):" in "\n".join(gate.human_lines(changed))
    assert "\nCase that is gone since the anchor, release `v1.1.1` (1):\n" in gate.summary(changed, {})
    # Nobody said which one it is.
    nameless = judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "anchor_tag": None, "baseline_branch": None}, anchor=made(A, GOOD))
    assert "Compared with the anchor: The pass rate fell" in gate.summary(nameless, {})


def test_the_exact_rule_keeps_its_words():
    """Its report and its texts are the ones of 0.2."""
    report = judged(made(C), made(B), {"anchor_tag": "v1.1.1"}, anchor=made(B), rule="exact")
    [detail] = said(report, "anchor_wrong_commit")
    assert detail.endswith(", so the anchor was not compared.") and detail in gate.summary(report, {}) and detail in "\n".join(gate.human_lines(report))


@pytest.mark.parametrize("detail, told", [
    ("Compared with the anchor: The pass rate fell. The baseline is worse than the anchor too.", "Compared with the anchor, release X: The pass rate fell. The baseline is worse than the anchor too."),
    ("The anchor has a lock and the candidate has none.", "The anchor, release X, has a lock and the candidate has none."),
    ("The anchor receipt file is not valid.", "The anchor receipt file is not valid."), ("wider than the anchor's 0.", "wider than the anchor's 0."),
    ("The anchor plan was not at the anchor release commit, so the anchor was not compared.", "The anchor plan was not at the anchor release commit, so the anchor, release X, was not compared."),
    ("None of the 5 anchor runs gave results.", "None of the 5 anchor runs gave results.")])
def test_where_the_name_can_stand(detail, told):
    reason = {"code": "anchor_x", "detail": detail}
    assert gatewords.told(reason, str, release="X") == told and gatewords.told(reason, str) == detail
    assert gatewords.told({**reason, "code": "x"}, str, release="X") == detail
    # Names from a file stand where they stood, and only what stands around them is written by text.
    parts = {**reason, "parts": ["In ", "f(1)", f" it says: {detail}"]}
    assert gatewords.told(parts, lambda name: f"<{name}>", str.upper, "X").startswith("IN <f(1)> IT SAYS: ")


# A tag is text from somebody else.

@pytest.mark.parametrize("tag", ["x`](https://example.com)@team\u202e", "not compared, y", "v1, but the check fails for another reason", "the anchor runs", "a\nb"])
def test_a_tag_stays_a_name(tag):
    report = judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "anchor_tag": tag, "baseline_branch": None}, anchor=made(A, GOOD))
    honest = judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "baseline_branch": None}, anchor=made(A, GOOD))
    span = gatewords.code_span(gate.plain(tag, visible=gatewords.visible))
    assert gate.comment(report) == gate.comment(honest).replace("`v1.1.1`", span)
    # It moves nothing: the other reasons stand where they stood.
    listed = [judged(made(C, WORSE), made(B, WORSE), {**TAGGED, "anchor_tag": name, "baseline_branch": None}, anchor=made(A, GOOD), on_identical="warn") for name in (tag, "v1.1.1")]
    assert WARNS in gate.comment(listed[0]) and gate.comment(listed[0]) == gate.comment(listed[1]).replace("`v1.1.1`", span)
    outside = re.sub(r"(`+)[^`].*?(?<!`)\1(?!`)", "", gate.comment(report).replace(span, ""))
    assert "@team" not in outside and "\u202e" not in gate.comment(report)


# A release with another lock (0.3.10). A pull request that changed one line of the README got a warning and six names.

def test_a_lock_that_changed_before_this_version_is_no_warning():
    accept = f"accept:{locks.digest(json.loads(json.loads(made(C))['plan'])['metadata']['tallylock_plan']['lock'])}"
    older = made(A, rows(*["11111"] * 17))
    report = judged(made(C), made(B), TAGGED, anchor=older, on_lock_change=accept)
    text = plain(gate.comment(report))
    assert "The lock changed" not in text and "case-017" not in text and "on-lock-change" not in text and WARNS not in text
    seen, _, fold = text.partition("<details>")
    assert " The older release: `v1.1.1` at commit a0a0a0a0. It has another lock, so nothing was compared with it.\n" in fold and "another lock" not in seen
    # The verdict and the report stay as they are, and the other texts call it a note.
    assert report["verdict"] == "pass" and codes(report)["anchor_lock_changed"] == "warn"
    said_there = "The lock changed since the anchor, release {} (1 case is gone), so nothing was compared with it. For that comparison, the option on-lock-change accepts this lock."
    assert f"- Note: `anchor_lock_changed`. {said_there.format('`v1.1.1`')}" in plain(gate.summary(report, {})) and "case-017" not in gate.summary(report, {})
    terminal = "\n".join(gate.human_lines(report))
    assert f"Note (anchor_lock_changed): {said_there.format('v1.1.1')}" in terminal and "case-017" not in terminal
    # When it stops the check, or when this version itself has another lock than its baseline, everything stands there as before.
    stops = judged(made(C), made(B), TAGGED, anchor=older)
    assert stops["verdict"] == "blocked" and f"{FAILS}The lock changed since {RELEASE} (1 case is gone), so nothing was compared with it." in plain(gate.comment(stops))
    assert "Case that is gone since release `v1.1.1` (1):" in gate.comment(stops) and "It has another lock" not in gate.comment(stops)
    own = judged(made(C), made(B, rows(*["11111"] * 18)), TAGGED, anchor=older, on_lock_change=accept)
    found = plain(gate.comment(own))
    assert f"{WARNS}The lock changed since the baseline (2 cases are gone), so nothing was compared. The option on-lock-change accepts this lock." in found
    assert (f"{WARNS}The lock changed since {RELEASE} (1 case is gone), so nothing was compared with it. For that comparison, the option on-lock-change accepts this lock.") in found
    assert "Case that is gone since release `v1.1.1` (1):" in found and "It has another lock" not in found


def test_a_version_without_a_lock_beside_a_release_with_one():
    """Nobody can say that its lock is the one of the baseline."""
    report = judged(made(C, scores=SCORES), made(B, scores=SCORES), TAGGED, anchor=made(A), on_lock_change="accept:none", score_direction="higher")
    assert codes(report)["anchor_lock_changed"] == "warn"
    assert f"{WARNS}{RELEASE[0].upper()}{RELEASE[1:]} has a lock and the candidate has none, so nothing was compared with it. For that comparison, the option on-lock-change accepts a version without a lock." in plain(gate.comment(report))
