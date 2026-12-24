"""When the eval does not run: a side without results, with too few or with mostly errors (0.3.7)."""
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys

import pytest

from tallylock import cli, failures, gate, gatewords


VECTORS = Path(__file__).parent/"vectors"
CASES = VECTORS/"gate-noise"
HERE, WORKFLOW, STORED = None, {"run_id": "7", "ledger_store": "not used by this check"}, {"run_id": "7", "ledger_store": "branch, redacted"}
ON_MAIN = {**WORKFLOW, "baseline_branch": "main"}
MISSING = "the results file{} was missing, was older than the run, or could not be read"
LATEST = " `.latest_run_full.json`"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


GENERATOR = _load("make_noise_vectors")
GATES = GENERATOR.gates
B, C, A = GATES.BASE_HEAD, GATES.CAND_HEAD, GATES.ANCHOR_HEAD


def rows(*cases):
    """One side as GENERATOR.rows gives two of them."""
    return GENERATOR.rows(*(f"{case}/{case}" for case in cases))[0]


GOOD = rows(*["11111"] * 16)


@pytest.fixture(scope="module")
def made():
    """Receipt files by what they hold: finished runs, runs that failed, and the verdicts of the finished ones."""
    kept = {}

    def receipt(head, good=GOOD, *, dead=0, scores=None, **more):
        key = repr((head, good, dead, scores, sorted(more.items())))
        if key not in kept:
            with GENERATOR.base.fixed_forge() as forge:
                files, tag = GENERATOR.Files(forge), {B: "b", C: "c", A: "a"}[head]
                kept[key] = (files.plain(scores, head, extra=[{"exit": 1}] * dead, **more) if scores is not None else
                             files.imports(good, head, tag=tag, extra=GENERATOR.lost(dead), **more))
        return kept[key]
    return receipt


def judged(now, before=None, context=WORKFLOW, **options):
    return gate.evaluate(now, gate.Options(require_timestamp=False, **options), baseline=before, context=context)


def codes(report):
    return {item["code"]: item["severity"] for item in report["reasons"]}


def first(report):
    return gate.comment(report).splitlines()[0]


def paragraphs(report):
    return gate.comment(report).partition("<details>")[0].strip().split("\n\n")


# No results at all.

OPTIONS = [{}, {"max_failed_runs": 5}, {"max_failed_runs": 99, "on_no_baseline": "pass", "on_unclear": "note", "on_lock_change": "accept",
                                        "allow_unknown": ("pass_rate", "cost", "interventions")},
           {"record_only": True, "max_failed_runs": 5}, {"baseline": "not_requested", "max_failed_runs": 5}]


@pytest.mark.parametrize("rule", ["noise", "exact"])
@pytest.mark.parametrize("before", [True, False], ids=["with-a-baseline", "without"])
@pytest.mark.parametrize("options", OPTIONS, ids=lambda options: "-".join(options) or "defaults")
def test_without_a_single_result_the_check_is_red_whatever_an_option_says(made, options, before, rule):
    """max-failed-runs: 5 was the advice after five runs that died, and it made the check green."""
    report = judged(made(C, [], dead=5), made(B) if before else None, rule=rule, **options)
    assert (report["verdict"], report["code"]) == ("blocked", 3)
    if rule == "noise":
        assert codes(report) == {"no_results": "block"} and report["compare"] is report["baseline"] is report["no_baseline"] is None
    else:  # The older rule keeps the reasons that it always had, and has a new one where it had none.
        assert "block" in {codes(report).get(code) for code in ("no_results", "too_many_failed_runs", "claim_unknown", "no_baseline")}
        assert ("no_results" in codes(report)) is ([item["code"] for item in report["reasons"] if item["severity"] == "block"] == ["no_results"])


def test_an_eval_that_only_gave_errors_is_red_in_the_same_way(made):
    dead = made(C, rows(*["eeeee"] * 16))
    for rule in ("noise", "exact"):
        for options in OPTIONS:
            report = judged(dead, None, rule=rule, **options)
            assert report["verdict"] == "blocked" and codes(report)["mostly_errors"] == "block", (rule, options)
    # The rule of 0.2 has no other reason: before, this was green as a first adoption and as a recorded run.
    assert [item["code"] for item in judged(dead, None, rule="exact", record_only=True)["reasons"]] == ["mostly_errors"]


@pytest.mark.parametrize("cases, most", [
    (["eeeee"] * 8 + ["11111"] * 8, False), (["eeeee"] * 8 + ["e1111"] + ["11111"] * 7, True),
    # A case without a result is not among the results: 40 errors of 75 are more than half.
    (["eeeee"] * 8 + ["mmmmm"] + ["11111"] * 7, True), (["mmmmm"] * 15 + ["11111"], False), (["mmmmm"] * 15 + ["eeeee"], True)])
def test_more_than_half_of_the_results_decide(made, cases, most):
    for rule in ("noise", "exact"):
        now, before = judged(made(C, rows(*cases)), None, rule=rule, baseline="not_requested"), judged(made(C), made(B, rows(*cases)), rule=rule)
        assert ("mostly_errors" in codes(now)) is most
        others = {code for code, severity in codes(before).items() if severity == "block"} - {"baseline_mostly_errors"}
        assert ("baseline_mostly_errors" in codes(before)) is (most and (rule == "noise" or not others))
        assert not most or now["verdict"] == before["verdict"] == "blocked"


def test_a_baseline_full_of_errors_makes_nothing_better(made):
    """Every candidate looked better beside it, with a warning only."""
    old = made(B, rows(*["eeeee"] * 9, *["11111"] * 7))
    for rule, words in (("noise", "45 of 80 baseline results are errors, so there is nothing to compare with: the eval got no answer or no score there."),
                        ("exact", "More than half of the baseline's case results are errors, so there is nothing to compare with.")):
        report = judged(made(C), old, rule=rule)
        assert report["verdict"] == "blocked"
        assert [item["detail"] for item in report["reasons"] if item["code"] == "baseline_mostly_errors"] == [words]
    report = judged(made(C), old)
    assert report["compare"] is None and report["baseline"]["results"]["errors"] == 45
    assert first(report) == "### TallyLock: most results before are errors (45 of 80), so the check fails"
    # And so does an anchor, with a code of its own.
    report = gate.evaluate(made(C), gate.Options(require_timestamp=False, anchor_commit=A, anchor_ancestor=True), baseline=made(B),
                           anchor=made(A, [], dead=5), context=WORKFLOW)
    assert codes(report)["anchor_baseline_no_results"] == "block" and report["anchor"]["compare"] is None
    assert report["anchor"]["failures"][0]["runs"] == report["anchor"]["runs"] == 5
    assert [item["detail"] for item in report["reasons"] if item["code"] == "anchor_baseline_no_results"] == [
        f"None of the 5 anchor runs gave results, so there is nothing to compare with. In 5 of 5 anchor runs, {MISSING.format('')}."]


# What the first line says.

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
    (side(5, 5, 60, 60, 20), "no case passed or failed in any of the 5 runs"), (side(2, 2, 30, 30, 2), "no case passed or failed in either of the 2 runs"),
    (side(1, 1, 15, 15, 1), "no case passed or failed in the only run"), (side(5, 1, 15, 15, 1), "no case passed or failed in the one run that finished"),
    (side(5, 5, 48, 80), "most results are errors (48 of 80)"), (side(5, 3, 47, 48), "most results are errors (47 of 48)")])
def test_errors_in_words(found, words):
    assert gatewords.erring(found, "", "") == words
    last = words.replace(" that finished", " before that finished") if "that finished" in words else words.replace("results are", "results before are")
    assert gatewords.erring(found, "", " before") == (last if last != words else f"{words} before")


def test_every_answer_without_results_fits_the_first_line_and_the_heading(made):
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


def test_beside_an_anchor_the_side_before_is_the_baseline(made):
    report = gate.evaluate(made(C), gate.Options(require_timestamp=False, anchor_commit=A, anchor_ancestor=True),
                           baseline=made(B, rows(*["11"] * 16), dead=3), anchor=made(A), context=WORKFLOW)
    assert first(report) == "### TallyLock: only 2 of the 5 runs in the baseline gave results, so the check fails"
    assert f"In 3 of 5 runs in the baseline, {MISSING.format(LATEST)}." in gate.comment(report)


# One or two runs with results.

def test_too_few_runs_with_results_are_not_too_few_runs(made):
    """Five runs were asked for and two gave results. "Record 5 runs a side" was no help."""
    now, why = made(C, rows(*["11"] * 16), dead=3), f"In 3 of 5 {{}}runs{{}}, {MISSING}."
    report = judged(now, made(B))
    said = f"Only 2 of the 5 candidate runs gave results, and an answer needs at least 3 on each side. {why.format('candidate ', '', '')}"
    assert {item["detail"] for item in report["reasons"] if item["code"] == "too_few_runs"} == {said}
    assert first(report) == "### TallyLock: only 2 of the 5 runs gave results, so the check fails"
    assert paragraphs(report)[1] == ("An answer needs at least 3 runs with results on each side, and there are 5 before and 2 now. "
                                     + why.format("", " now", LATEST))
    assert "Record 5 runs a side" not in "\n".join([gate.comment(report), gate.summary(report, {}), *gate.human_lines(report)])
    # The other side.
    report = judged(made(C), made(B, rows(*["11"] * 16), dead=3))
    assert paragraphs(report)[1] == ("An answer needs at least 3 runs with results on each side, and there are 2 before and 5 now. "
                                     + why.format("", " before", LATEST))
    # Nobody asked for more, on the other side: then that is said too.
    report = judged(now, made(B, rows(*["11"] * 16)))
    assert paragraphs(report)[1].endswith(f"{why.format('', ' now', LATEST)} Record 5 runs a side.")
    assert next(item["detail"] for item in report["reasons"] if item["code"] == "too_few_runs") == (
        f"{said} There are only 2 baseline runs, and an answer needs at least 3 on each side. Record 5 runs a side.")
    # And where nothing failed, the old words stay.
    report = judged(made(C, rows(*["11"] * 16)), made(B))
    assert paragraphs(report)[1] == "Too few runs to judge: 5 completed runs before and 2 now, and each side needs at least 3. Record 5 runs a side."


@pytest.mark.parametrize("options, lost, severity", [
    ({}, 3, "block"), ({"on_no_baseline": "pass"}, 3, "block"), ({"baseline": "not_requested"}, 3, "warn"), ({"record_only": True}, 3, "warn"),
    # So few were asked for, so nothing is wrong yet.
    ({}, 0, "warn"), ({"on_no_baseline": "pass"}, 0, "warn"), ({"record_only": True}, 0, "warn")])
def test_alone_one_or_two_runs_with_results_stop_it_only_when_others_failed(made, options, lost, severity):
    now = made(C, rows(*["11"] * 16), dead=lost)
    report = judged(now, None, max_failed_runs=lost, **{"on_no_baseline": "first-only", **options})
    assert codes(report)["few_results"] == severity and (report["verdict"] == "blocked") is (severity == "block")
    [item] = [item for item in report["reasons"] if item["code"] == "few_results"]
    words = (f"Only 2 of the 5 candidate runs gave results, and an answer needs at least 3 on each side. In 3 of 5 candidate runs, {MISSING.format('')}."
             if lost else "There are only 2 candidate runs, and an answer needs at least 3 on each side. Record 5 runs a side.")
    assert item["detail"] == words
    # Enough of them, or none: then it is not this.
    for other in (made(C, rows(*["111"] * 16), dead=2), made(C, [], dead=5)):
        assert "few_results" not in codes(judged(other, None, max_failed_runs=5, **options))


def test_after_a_lock_change_that_is_accepted_too_few_results_still_stop_it(made):
    now = made(C, rows(*["11"] * 15), dead=3)  # One case is gone.
    report = judged(now, made(B), on_lock_change="accept", max_failed_runs=3)
    assert codes(report)["lock_changed"] == "warn" and codes(report)["few_results"] == "block"
    assert codes(judged(made(C, rows(*["11111"] * 15)), made(B), on_lock_change="accept")).keys() == {"lock_changed"}


# Plain scores.

def test_a_run_without_a_score_is_no_result_once_a_direction_is_given(made):
    none, some = made(C, scores=[None] * 5), made(C, scores=[(9, 10), (8, 10), None, None], dead=1)
    old = made(B, scores=[(9, 10)] * 4)
    for before in (None, old):
        report = judged(none, before, score_direction="higher", max_failed_runs=5)
        assert codes(report) == {"no_results": "block"} and report["candidate"]["completed"] == 5
    assert "In 5 of 5 candidate runs, the command gave no score." in report["reasons"][0]["detail"]
    assert "Let your eval print the score on a line of its own, for example `tallylock: score=0.74`." in paragraphs(report)
    # Without a direction nobody compares scores.
    assert "no_results" not in codes(judged(none, None, record_only=True))
    report = judged(some, old, score_direction="higher", max_failed_runs=1)
    assert first(report) == "### TallyLock: only 2 of the 5 runs gave results, so the check fails"
    assert "In 2 of 5 runs now, the command gave no score. In 1 of 5 runs now, the command ended with exit code 1." in gate.comment(report)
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
def test_the_step_after_a_version_without_results(made, context, log, errors):
    few = made(C, rows(*["11"] * 16), dead=3)
    for now, before, step in ((made(C, [], dead=5), None, log), (few, None, log), (few, made(B), log), (made(C, rows(*["eeeee"] * 16)), None, errors)):
        report = judged(now, before, context=context, on_no_baseline="pass")
        assert paragraphs(report).count(step) == gate.summary(report, {}).splitlines().count(step) == gate.human_lines(report).count(step) == 1
    # Not when the other side is the one, and not when nobody failed.
    for now, before in ((made(C), made(B, [], dead=5)), (made(C), made(B, rows(*["11"] * 16), dead=3)), (made(C, rows(*["11"] * 16)), made(B))):
        assert "Next: " not in gate.comment(judged(now, before, context=context))


@pytest.mark.parametrize("good, dead", [(good, dead) for good in range(6) for dead in range(1, 5)])
def test_max_failed_runs_is_named_only_where_it_helps(made, good, dead):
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
        place = paragraphs(report).index(f"Or let {gatewords.counted(dead, 'failed run')} pass. For that, add this line:")
        assert paragraphs(report)[place + 1:place + 3] == [f"```yaml\nmax-failed-runs: {dead}\n```", f"{times} in every later pull request too."]
        assert paragraphs(report)[place - 1] == (f"- Fails the check: {dead} of the {good + dead} runs of this version failed, and none may fail. If that was "
                                                 "an outage, run the workflow again.")


def test_the_reasons_stand_beside_the_number_of_failed_runs(made):
    why = f"In 1 of 6 runs{{}}, {MISSING.format(LATEST)}."
    now = made(C, dead=1)
    assert f"1 run now failed, so it was not compared, and these numbers do not show it. {why.format(' now')}" in gate.comment(judged(now, made(B)))
    # Nothing was compared, so there are no numbers to stand beside.
    report = judged(now, None, record_only=True)
    assert paragraphs(report)[1] == f"- Warning: 1 of the 6 runs of this version failed. {why.format('')}"
    assert paragraphs(judged(now, None, max_failed_runs=0, on_no_baseline="pass"))[1].startswith(
        f"- Fails the check: 1 of the 6 runs of this version failed, and none may fail. {why.format('')} If that was an outage, ")


def test_a_later_copy_of_the_record_is_judged_by_its_later_runs(made):
    """The runs that failed before belong to the side before."""
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{number:03d}" for number in range(1, 17)]), 10, C)
    before = made(C, rows(*["1111"] * 16), manifest=plan, n=10, dead=1)
    report = judged(made(C, rows(*["1111"] * 16), manifest=plan, n=10, dead=4), before, max_failed_runs=9)
    assert report["compare"]["same_plan"] and report["candidate"]["failures"][0]["runs"] == 3 and report["baseline"]["failures"][0]["runs"] == 1
    assert first(report) == "### TallyLock: no results from any of the 3 runs, so the check fails"
    assert paragraphs(report)[1] == ("An answer needs at least 3 runs with results on each side, and there are 4 before and 0 now. Both sides are one plan, so "
                                     f"only its later runs count as now. In 3 of 3 runs now, {MISSING.format(LATEST)}.")


# The terminal: compare and score.

def test_compare_says_it_once_for_all_claims(made, tmp_path, capsys):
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
