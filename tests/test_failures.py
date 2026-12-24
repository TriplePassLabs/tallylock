"""Why runs gave no results: one list of sentences for gate, compare, score and the check page."""
import importlib.util
import json
from pathlib import Path
import re

import pytest

from tallylock import failures
from tallylock.imports.engine import REASONS


VECTORS = Path(__file__).parent/"vectors"
SHARED = json.loads((VECTORS/"display"/"failures.json").read_text(encoding="utf-8"))
UNREAD = "the results file{} was missing, was older than the run, or could not be read"


def _generator():
    spec = importlib.util.spec_from_file_location("make_failure_vectors", VECTORS/"make_failure_vectors.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def side(*runs):
    """The ledger lines and the results of (outcome, exit code, score, reason, names) runs."""
    entries = [{"outcome": outcome, "exit_code": code, "score": score} for outcome, code, score, _, _ in runs]
    return entries, [{"reason": reason, "metadata": {"tallylock_attempt": {} if names is None else {"import_names": names}}}
                     for _, _, _, reason, names in runs]


def unread(code=1, names=("results.jsonl",)):
    return "failed", code, None, "import import_unreadable", [*names] if isinstance(names, tuple) else names


GOOD = "completed", 0, {"numerator": 1, "denominator": 2}, None, ["results.jsonl"]


def test_the_shared_file_is_what_the_code_says():
    assert _generator().generate() == (VECTORS/"display"/"failures.json").read_text(encoding="utf-8")
    kinds = {group["reason"] for item in SHARED for group in _groups(item)}
    assert kinds == {*failures._FILE, *failures._RUN, "exit_code"}


def _groups(item):
    return failures.groups(*side(*((run["outcome"], run["exit_code"], GOOD[2] if run["scored"] else None, run["reason"], run["files"])
                                   for run in item["runs"])), scores=not item["lock"])


def test_every_code_of_an_import_has_a_sentence():
    for code in REASONS:
        found = failures.groups(*side(("failed", 0, None, f"import {code}", ["a.json"])))
        assert found[0]["import"] == code and found[0]["reason"] in failures._FILE, code
        said = failures.sentences(found, 1)[0]
        # The code stands there where the sentence alone would not say what is wrong.
        assert (f"({code})" in said) is (found[0]["reason"] == "results_file_refused"), code


def test_a_group_holds_what_the_record_says():
    found = failures.groups(*side(GOOD, unread(), unread(0), unread(127), unread(names=("a.json", "b.json"))), profile="cases-jsonl-v1")
    assert found == [
        {"reason": "results_file", "runs": 2, "exit_code": None, "files": ["results.jsonl"], "import": "import_unreadable", "profile": "cases-jsonl-v1"},
        {"reason": "results_file", "runs": 1, "exit_code": 127, "files": ["results.jsonl"], "import": "import_unreadable", "profile": "cases-jsonl-v1"},
        {"reason": "results_file", "runs": 1, "exit_code": None, "files": ["a.json", "b.json"], "import": "import_unreadable", "profile": "cases-jsonl-v1"}]
    assert failures.groups(*side(GOOD, GOOD)) == []


def test_an_exit_code_is_named_only_where_it_says_something():
    """Eval tools end with 1 when a case fails, so with a lock 1 is no news. Without a lock it is why the run does not count."""
    assert [failures.sentences(failures.groups(*side(unread(code))), 1)[0].endswith("could not be read.") for code in (0, 1, 2, 127, -9)] == [
        True, True, False, False, False]
    assert failures.sentences(failures.groups(*side(unread(-9))), 1) == [f"{UNREAD.format('')[0].upper()}{UNREAD.format('')[1:]}, and signal 9 ended the command."]
    assert failures.sentences(failures.groups(*side(("failed", 1, None, "exit code 1", None))), 1) == ["The command ended with exit code 1."]


def test_a_finished_run_needs_a_score_only_where_scores_are_compared():
    runs = side(("completed", 0, None, None, None), GOOD)
    assert failures.groups(*runs) == []
    assert [(group["reason"], group["runs"]) for group in failures.groups(*runs, scores=True)] == [("no_score", 1)]


@pytest.mark.parametrize("reason, kind", [
    ("exit code 7", "exit_code"), ("exit code 8", "other"), ("exit code 7 and <b>more</b>", "other"), ("interrupted by SIGTERM", "stopped"),
    ("interrupted by SIGTERM\nand more", "other"), ("interrupted by me", "other"), ("import import_new_code", "other"), ("import_unreadable", "other"),
    ("recording failed", "not_recorded"), ("outputs refused", "not_recorded"), ("TallyLock was stopped before this run could be recorded", "not_recorded"),
    ("OPENAI_API_KEY=sk-1234 is wrong", "other")])
def test_only_what_tallylock_itself_writes_is_taken_for_a_reason(reason, kind):
    """A receipt can come from anybody, and its reason can be any text. No sentence quotes it."""
    found = failures.groups(*side(("failed", 7, None, reason, None)))
    assert [group["reason"] for group in found] == [kind]
    said = failures.sentences(found, 1, show=lambda name: f"`{name}`")[0]
    assert re.fullmatch(r"[A-Z][A-Za-z ,]*( 7)?\.", said), said


@pytest.mark.parametrize("names", [None, [], "results.jsonl", ["a", "b", "c"], [1], ["a", None], {"a": 1}])
def test_names_in_another_form_are_left_out(names):
    said = failures.sentences(failures.groups(*side(unread(names=names))), 1, show=str)
    assert said == [f"{UNREAD.format('')[0].upper()}{UNREAD.format('')[1:]}."]


def test_a_name_is_written_only_by_the_caller():
    one, two = (failures.groups(*side(unread(names=names))) for names in ((".latest_run_full.json",), ("runs.json", "feedback.json")))
    assert failures.sentences(one, 5, show="<{}>".format) == [f"In 1 of 5 runs, {UNREAD.format(' <.latest_run_full.json>')}."]
    assert failures.sentences(two, 5, show="<{}>".format)[0].startswith("In 1 of 5 runs, one of the results files <runs.json> and <feedback.json> was missing")
    assert failures.sentences(two, 5)[0].startswith("In 1 of 5 runs, one of the two results files was missing")


def test_with_a_name_of_its_own_in_each_run_no_file_is_named():
    """--import cases-jsonl-v1:results-{seed}.jsonl: five missing files are one reason and not five."""
    found = failures.groups(*side(*(unread(names=(f"results-{seed}.jsonl",)) for seed in range(1, 6))))
    assert [(group["runs"], group["files"]) for group in found] == [(5, [None])]
    assert failures.sentences(found, 5, show=str) == [f"In 5 of 5 runs, {UNREAD.format('')}."]
    pairs = failures.groups(*side(*(unread(names=(f"runs-{seed}.json", "feedback.json")) for seed in (1, 2))))
    assert pairs[0]["files"] == [None, "feedback.json"]
    assert failures.sentences(pairs, 2, show=str)[0].startswith("In both runs, one of the two results files was missing")


def test_the_start_says_how_many_runs_and_of_which_side():
    found = failures.groups(*side(unread(), unread()))
    assert [failures.sentences(found, of, who=who, when=when)[0].partition(", ")[0] for of, who, when in (
        (5, "", ""), (5, "candidate ", ""), (5, "", " before"), (2, "", ""), (2, "baseline ", ""), (2, "", " now"))] == [
        "In 2 of 5 runs", "In 2 of 5 candidate runs", "In 2 of 5 runs before", "In both runs", "In both baseline runs", "In both runs now"]
    one = failures.groups(*side(unread()))
    assert [failures.sentences(one, of, who=who, when=when)[0].partition(", ")[0] for of, who, when in (
        (1, "", ""), (1, "candidate ", ""), (1, "", " before"), (2, "", ""))] == [
        "The results file was missing", "In the one candidate run", "In the one run before", "In 1 of 2 runs"]


def test_a_hint_is_for_an_eval_that_ended_by_itself():
    """From 126 on the shell or a signal says why it ended, and then its exit code is not what has to change."""
    found = [failures.hint(failures.groups(*side(("failed", code, None, f"exit code {code}", None)))) for code in (1, 125, 126, 127, 137, -9)]
    assert found == [*["An eval that prints its score must end with exit code 0, also when cases fail."] * 2, *[None] * 4]


def test_a_finished_run_without_a_score_did_not_fail():
    found = failures.groups(*side(("completed", 0, None, None, None), unread()), scores=True)
    assert {group["reason"] for group in found} == {"no_score", "results_file"}
    assert [group["reason"] for group in failures.failed({"failures": found})] == ["results_file"]


def test_more_than_three_reasons_are_counted_together():
    found = failures.groups(*side(*(unread(code) for code in (2, 3, 4, 5, 6, 6))))
    said = failures.sentences(found, 6)
    assert len(said) == 4 and said[0].endswith("exit code 6.") and said[3] == "In 2 of 6 runs, there were other reasons."
    assert len(failures.sentences(found[:3], 6)) == 3
