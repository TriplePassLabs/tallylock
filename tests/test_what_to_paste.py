"""What a person can paste from the pull request comment: the line that accepts one changed lock, and the command that writes a new lock (0.3.7)."""
import json
import re
import shlex
import subprocess
import sys

import pytest

from gate_receipts import A, B, C, GATES, GENERATOR, VECTORS, HERE, ON_MAIN, STORED, WORKFLOW, codes, first, judged, made, paragraphs, rows, said
from tallylock import __version__, cli, filesystem, gate, gatecomment, gatewords, imports
from tallylock.imports import lock as locks
from test_cli_tally import call
from test_first_day import locked, repo, run  # noqa: F401


PULL = {**ON_MAIN, "event": "pull_request"}
FEWER, SCORES = rows(*["11111"] * 15), [(90, 100)] * 5
CHANGED = "The lock changed since the baseline (1 case is gone), so nothing was compared."
DECIDE, NEXT = "That can hide a drop, so a person has to decide.", (
    "Or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline.")
STAYS = "The line can stay in the file: it accepts this lock only, also later."


def digest(data):
    """The digest of the lock in a receipt file."""
    return locks.digest(json.loads(json.loads(data)["plan"])["metadata"]["tallylock_plan"]["lock"])


def pasted(report):
    """The lines and commands of the comment that are ready to paste."""
    return re.findall(r"^```(yaml|sh)\n([^`]*)\n```$", gate.comment(report).partition("<details>")[0], re.MULTILINE)


# One changed lock.

@pytest.mark.parametrize("rule", ["noise", "exact"])
def test_one_lock_is_accepted_and_no_other(rule):
    """With a plain accept in the workflow file, every later change of the lock passed too, so somebody had to take it out again."""
    old, new = made(B), made(C, FEWER)
    accept = f"accept:{digest(new)}"
    report = judged(new, old, rule=rule, on_lock_change=accept)
    assert report["verdict"] == "pass" and codes(report) == {"lock_changed": "warn"} and report["policy"]["on_lock_change"] == accept
    for other in (f"accept:{digest(old)}", "accept:none", "block"):
        assert codes(judged(new, old, rule=rule, on_lock_change=other))["lock_changed"] == "block"
    # In the file it does nothing for any other pull request.
    plain, still = judged(made(C), old, rule=rule), judged(made(C), old, rule=rule, on_lock_change=accept)
    assert {**still, "policy": None} == {**plain, "policy": None}


def test_the_sentences_about_a_lock_that_is_accepted_or_not():
    old, new = made(B), made(C, FEWER)
    accept = f"accept:{digest(new)}"
    assert said(judged(new, old, on_lock_change=accept), "lock_changed") == [f"{CHANGED} The option on-lock-change accepts this lock."]
    assert said(judged(new, old, on_lock_change="accept"), "lock_changed") == [f"{CHANGED} on-lock-change: accept allows that."]
    again = f"To compare, record {gatewords.AGAIN}."
    way = f"To let the change pass without a comparison, use --on-lock-change {accept}, which accepts this lock and no other. In the action, the option "
    assert said(judged(new, old), "lock_changed") == [f"{CHANGED} {again} {way}on-lock-change takes the same value."]
    merge = (f"set on-lock-change: {accept}, which accepts this lock and no other, or let somebody who may bypass the check merge it. The next run of the base "
             "branch then records the new baseline.")
    assert said(judged(new, old, PULL), "lock_changed") == [f"{CHANGED} {DECIDE} If the pull request is meant to change the lock, {merge}"]
    another = "The option on-lock-change accepts another lock than this one."
    assert said(judged(new, old, PULL, on_lock_change=f"accept:{digest(old)}"), "lock_changed") == [
        f"{CHANGED} {DECIDE} {another} If the pull request is meant to change the lock, {merge}"]
    assert f" {another} To let the change pass " in said(judged(new, old, on_lock_change=f"accept:{digest(old)}"), "lock_changed")[0]
    # The one that is accepted has no lock, and this one has.
    assert " The option on-lock-change does not accept that. If the pull request" in said(judged(new, old, PULL, on_lock_change="accept:none"), "lock_changed")[0]


def test_a_lock_that_is_gone_is_accepted_with_a_word_of_its_own():
    old, new = made(B), made(C, scores=SCORES)
    start = "The baseline has a lock and the candidate has none, so nothing was compared."
    report = judged(new, old, PULL, score_direction="higher")
    assert codes(report)["lock_changed"] == "block" and said(report, "lock_changed") == [
        f"{start} {DECIDE} If the pull request is meant to take away the lock, set on-lock-change: accept:none, which accepts a version without a lock and no "
        "other change, or let somebody who may bypass the check merge it. The next run of the base branch then records the new baseline."]
    report = judged(new, old, PULL, score_direction="higher", on_lock_change="accept:none")
    assert report["verdict"] == "pass" and said(report, "lock_changed") == [f"{start} The option on-lock-change accepts a version without a lock."]
    report = judged(new, old, score_direction="higher", on_lock_change=f"accept:{digest(old)}")
    assert " The option on-lock-change does not accept that. To let the change pass" in said(report, "lock_changed")[0]
    # The first lock is a lock like any other.
    first_one, plain = made(C), made(B, scores=SCORES)
    accept = f"accept:{digest(first_one)}"
    assert codes(judged(first_one, plain, score_direction="higher"))["lock_changed"] == "block"
    assert f"set on-lock-change: {accept}, which accepts this lock" in said(judged(first_one, plain, PULL, score_direction="higher"), "lock_changed")[0]
    assert judged(first_one, plain, score_direction="higher", on_lock_change=accept)["verdict"] == "pass"


def test_one_line_accepts_the_lock_for_the_baseline_and_for_the_anchor():
    new, older = made(C, FEWER), made(A)
    accept = f"accept:{digest(new)}"
    report = judged(new, made(B, FEWER), PULL, anchor=older)
    [reason] = [item for item in report["reasons"] if item["code"] == "anchor_lock_changed"]
    assert (reason["severity"], reason["accept"]) == ("block", accept) and reason["detail"] == (
        "The lock changed since the anchor (1 case is gone), so nothing was compared with it. To let the change pass without this comparison, use "
        f"--on-lock-change {accept}, which accepts this lock and no other. In the action, the option on-lock-change takes the same value.")
    assert codes(judged(new, made(B, FEWER), PULL, anchor=older, on_lock_change=accept))["anchor_lock_changed"] == "warn"
    # Both: two sentences and one line.
    report = judged(new, made(B), PULL, anchor=older)
    assert codes(report) == {**codes(report), "lock_changed": "block", "anchor_lock_changed": "block"}
    assert pasted(report) == [("yaml", f"on-lock-change: {accept}")]
    assert codes(judged(new, made(B), PULL, anchor=older, on_lock_change=accept)) == {"lock_changed": "warn", "anchor_lock_changed": "warn"}


def test_the_comment_has_the_line_ready_to_paste():
    old, new = made(B), made(C, FEWER)
    line = f"on-lock-change: accept:{digest(new)}"
    gone = ["Case that is gone since the baseline (1):", "- `case-016`", "Your 15 cases ran 5 times: 100.0% passed."]
    report = judged(new, old, PULL)
    fails = "- Fails the check: The lock changed since the baseline \\(1 case is gone\\), so nothing was compared."
    paste = "If the change of the lock is meant, accept this lock and no other. For that, {}:"
    assert paragraphs(report) == [
        "### TallyLock: not compared, so the check fails", f"{fails} {DECIDE}", *gone, paste.format("add this line"), f"```yaml\n{line}\n```", f"{STAYS} {NEXT}"]
    # The line in the file, and the same check again.
    [(_, text)] = pasted(report)
    assert judged(new, old, PULL, on_lock_change=text.partition(": ")[2])["verdict"] == "pass"
    # Where a pull request does not decide, the old version can be recorded again, and no run of a base branch follows.
    for context in (WORKFLOW, STORED, HERE, {**ON_MAIN, "event": "push"}):
        assert paragraphs(judged(new, old, context)) == [
            "### TallyLock: not compared, so the check fails", f"{fails} To compare, record {gatewords.AGAIN}.".replace("(the", "\\(the").replace("code)", "code\\)"),
            *gone, paste.format("add this line"), f"```yaml\n{line}\n```", STAYS]
    # A second line with the name of the same option would be an error in the workflow file.
    report = judged(new, old, PULL, on_lock_change=f"accept:{digest(old)}")
    assert paragraphs(report)[5:] == [
        f"The option on-lock-change accepts another lock than this one. {paste.format('change the line with `on-lock-change` to this one')}",
        f"```yaml\n{line}\n```", f"{STAYS} {NEXT}"]


def test_the_comment_when_the_lock_is_gone_or_the_anchor_has_another_one():
    report = judged(made(C, scores=SCORES), made(B), PULL, score_direction="higher")
    assert paragraphs(report)[1:] == [
        f"- Fails the check: The baseline has a lock and the candidate has none, so nothing was compared. {DECIDE}", "The score was 0.900 on average over 5 runs.",
        "If the change of the lock is meant, accept that there is no lock any more. For that, add this line:", "```yaml\non-lock-change: accept:none\n```",
        f"The line can stay in the file: it does not accept another lock. {NEXT}"]
    report = judged(made(C, scores=SCORES), made(B), PULL, score_direction="higher", on_lock_change=f"accept:{'0' * 64}")
    assert "\nThe option on-lock-change does not accept that. If the change of the lock is meant, accept that there is no lock any more. For that, change the line " in gate.comment(report)
    new = made(C, FEWER)
    report = judged(new, made(B, FEWER), PULL, anchor=made(A))
    text = gate.comment(report)
    assert "- Fails the check: The lock changed since the older release \\(1 case is gone\\), so nothing was compared with it.\n" in text
    assert "\nCase that is gone since the older release (1):\n" in text
    assert pasted(report) == [("yaml", f"on-lock-change: accept:{digest(new)}")] and f"\n{STAYS}\n" in text and NEXT not in text


def test_two_lines_to_paste_in_one_comment():
    old, new = made(B), made(C, FEWER, dead=2)
    report = judged(new, old, PULL)
    assert pasted(report) == [("yaml", f"on-lock-change: accept:{digest(new)}"), ("yaml", "max-failed-runs: 2")]
    options = dict(line.split(": ") for _, line in pasted(report))
    assert judged(new, old, PULL, on_lock_change=options["on-lock-change"], max_failed_runs=int(options["max-failed-runs"]))["verdict"] == "pass"
    # The one that is there already.
    assert "\nTo let 2 failed runs pass, add this line:\n" in gate.comment(report)
    assert "\nTo let 2 failed runs pass, change the line with `max-failed-runs` to this one:\n" in gate.comment(judged(new, old, PULL, max_failed_runs=1))


@pytest.mark.parametrize("value", [
    "accept:", "accept:9e72e5c3", f"accept:{'a' * 63}", f"accept:{'a' * 65}", f"accept:{'g' * 64}", "accept:NONE", f"accept: {'a' * 64}", f"accept:{'a' * 64}\n"])
def test_a_digest_that_is_not_whole_is_refused(value, capsys):
    """Another lock with the same first 8 characters is found in seconds."""
    code, report, _ = call(capsys, "gate", "x.json", "--baseline", "y.json", "--on-lock-change", value, "--json")
    assert code == 2 and report["errors"][0]["message"] == (
        "accept: needs the whole digest of the lock, 64 characters. tallylock lock new prints it, and so does a gate that stops because of the lock.")


def test_other_words_are_refused_and_not_repeated(capsys):
    for value in ("yes", "", "Accept", "block:x", "secret"):
        code, report, _ = call(capsys, "gate", "x.json", "--baseline", "y.json", "--on-lock-change", value, "--json")
        assert code == 2 and report["errors"][0]["message"] == "--on-lock-change must be block, accept, accept:DIGEST or accept:none"


def test_a_digest_may_be_written_in_capitals(tmp_path, capsys):
    old, new = made(B), made(C, FEWER)
    (tmp_path/"old.json").write_bytes(old)
    (tmp_path/"new.json").write_bytes(new)
    for value in (digest(new), digest(new).upper()):
        for rule in ("noise", "exact"):
            code, report, _ = call(capsys, "gate", str(tmp_path/"new.json"), "--baseline", str(tmp_path/"old.json"), "--no-require-timestamp", "--rule", rule,
                                   "--on-lock-change", f"accept:{value}", "--json")
            assert code == 0 and report["policy"]["on_lock_change"] == f"accept:{digest(new)}"


# Cases that are not in the lock.

PATHS = {"lock_path": "evals/lock.json", "import_path": ".deepeval/.latest_run_full.json"}
PLAIN = locks.build("cases-jsonl-v1", ["a"], "golden set", {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]})


def grown(count=2, context=None, **more):
    """A version whose eval has more cases than its lock."""
    return judged(made(C, unlocked=count, **more), made(B), {**PULL, **PATHS} if context is None else context)


INSTALL = f"pipx install --force 'tallylock=={__version__}'"
BEHIND = ("The second command says which cases are gone and which are new. Look at those that are gone: after a run that stopped halfway, a new lock would lose "
          "the rest. Without pipx, `uv tool install` works as well, or `pip install` in a virtual environment.")
END = "run your eval once, write a new lock with these commands, and commit it in this pull request:"


def test_the_comment_has_the_command_for_a_new_lock():
    report = grown()
    [reason] = [item for item in report["reasons"] if item["code"] == "cases_not_locked"]
    command = ("tallylock lock new --replace --profile 'deepeval-test-run-v1' --cases-from '.deepeval/.latest_run_full.json' --name 'golden set' "
               "--pass-rule 'PASS_RULE_FILE' --cost 'COST_FILE' --interventions 'INTERVENTIONS_FILE' --out 'evals/lock.json'")
    assert reason["new_lock"] == {"cases": 2, "command": command, "fill_in": ["PASS_RULE_FILE", "COST_FILE", "INTERVENTIONS_FILE"]}
    assert report["new_lock"] == {key: value for key, value in reason["new_lock"].items() if key != "cases"}
    seen = paragraphs(report)
    assert "- Warning: 2 cases in the results are not in the lock, so they were not compared. The log of this check says which." in seen
    place = seen.index(f"To count the 2 cases that are not in the lock, {END}")
    assert seen[place + 1:place + 3] == [
        f"```sh\n{INSTALL}\n{command}\n```", f"Put your own values in place of `PASS_RULE_FILE`, `COST_FILE` and `INTERVENTIONS_FILE`. {BEHIND}"]
    # The terminal and the summary speak of the candidate, and hold no command.
    detail = "2 cases in the candidate's results are not in the lock, so they were not compared. To count them, write a new lock."
    assert said(report, "cases_not_locked") == [detail] and detail in gate.summary(report, {}) and "```sh" not in gate.summary(report, {})


def test_the_log_names_no_more_than_ten():
    """As run and import do. Some results have no name at all, so it can be fewer."""
    for count, log in ((10, "says which"), (11, "names up to ten of them")):
        assert f"are not in the lock, so they were not compared. The log of this check {log}.\n" in gate.comment(grown(count))
        assert f"The log of the check that ran them {log}.\n" in gate.comment(grown(count, {**STORED, **PATHS}))


def test_one_case_and_where_its_name_is():
    text = gate.comment(grown(1))
    assert "- Warning: 1 case in the results is not in the lock, so it was not compared. The log of this check says which." in text
    assert "\nTo count the case that is not in the lock, run your eval once, " in text
    # A stored record can hold runs of an earlier check, and on a computer there is no log of a check.
    assert "so it was not compared. The log of the check that ran it says which.\n" in gate.comment(grown(1, {**STORED, **PATHS}))
    assert "so they were not compared. The log of the check that ran them says which.\n" in gate.comment(grown(2, {**STORED, **PATHS}))
    text = gate.comment(grown(1, PATHS))
    assert "so it was not compared.\n" in text and "The log" not in text and "write a new lock with these commands, and commit it:\n" in text


@pytest.mark.parametrize("lock_path, import_path, out, file", [
    ("lock.json", "results.jsonl", "lock.json", "results.jsonl"), ("my evals/a+b,c=d%e@f:g.json", "x y/z.json", "my evals/a+b,c=d%e@f:g.json", "x y/z.json"),
    (None, None, "LOCK_FILE", "RESULTS_FILE"), ("", "", "LOCK_FILE", "RESULTS_FILE"), ("/tmp/lock.json", "/tmp/r.json", "LOCK_FILE", "RESULTS_FILE"),
    ("../lock.json", "a/../r.json", "LOCK_FILE", "RESULTS_FILE"), ("C:/lock.json", "C:\\\\r.json", "LOCK_FILE", "RESULTS_FILE"),
    ("lock.txt", "results-{seed}.json", "LOCK_FILE", "RESULTS_FILE"), ("-lock.json", "--out", "LOCK_FILE", "RESULTS_FILE"),
    ("a'; rm -rf x; '.json", "$(x).json", "LOCK_FILE", "RESULTS_FILE"), ("a\nb.json", "`x`", "LOCK_FILE", "RESULTS_FILE"),
    ("a" * 196 + ".json", "b" * 201, "LOCK_FILE", "RESULTS_FILE"), ("a" * 195 + ".json", "b" * 200, "a" * 195 + ".json", "b" * 200),
    (" lock.json", "\u00e9.json", "LOCK_FILE", "RESULTS_FILE")])
def test_a_value_that_is_not_plain_is_left_to_the_reader(lock_path, import_path, out, file):
    found = gatewords.new_lock(PLAIN, {"lock_path": lock_path, "import_path": import_path})
    assert found["command"] == f"tallylock lock new --replace --profile 'cases-jsonl-v1' --cases-from '{file}' --name 'golden set' --out '{out}'"
    assert found["fill_in"] == [word for word in (file, out) if word in ("RESULTS_FILE", "LOCK_FILE")]
    assert re.fullmatch(r"[A-Za-z0-9 _.,:/@%+='-]+", found["command"]) and shlex.split(found["command"])[-1] == out


def test_a_lock_with_rules_of_its_own_needs_their_files():
    assert gatewords.new_lock(PLAIN, PATHS)["fill_in"] == []
    more = {"pass_rule": {"conditions": [{"name": "exact", "source": "any", "test": ">=", "value": "0.8"}]}, "options": {"case_id_attribute": "x"},
            "tolerance": {**PLAIN["tolerance"], "pass_rate": "0.05"}, "cost": {}, "interventions": {}}
    found = gatewords.new_lock({**PLAIN, **more, "set": {**PLAIN["set"], "name": "a \"b\"", "tool_ref": "ds/42", "content_sha256": "0" * 64}}, PATHS)
    assert found == {"command": (
        "tallylock lock new --replace --profile 'cases-jsonl-v1' --cases-from '.deepeval/.latest_run_full.json' --name 'NAME' --pass-rule 'PASS_RULE_FILE' "
        "--cost 'COST_FILE' --interventions 'INTERVENTIONS_FILE' --options 'OPTIONS_FILE' --tolerance 'TOLERANCE_FILE' --tool-ref 'ds/42' "
        "--content-sha256 'SHA256' --out 'evals/lock.json'"),
        "fill_in": ["NAME", "PASS_RULE_FILE", "COST_FILE", "INTERVENTIONS_FILE", "OPTIONS_FILE", "TOLERANCE_FILE", "SHA256"]}
    # On one line of a workflow file, "run: tallylock ... --name 'nightly: support'" is not valid YAML.
    for name, plain in (("nightly: support", False), ("nightly:support", True), ("nightly :support", True), ("nightly:", True)):
        assert (f"--name '{name}'" in gatewords.new_lock({**PLAIN, "set": {**PLAIN["set"], "name": name}}, PATHS)["command"]) is plain


# The first line of a check that passes says it when cases are new (0.3.8).

@pytest.mark.parametrize("count, tail", [(1, "1 new case is not in the lock"), (2, "2 new cases are not in the lock")])
def test_a_green_first_line_says_that_new_cases_are_not_in_the_lock(count, tail):
    """Whoever added them saw a green check, and a warning far below."""
    report = grown([count] * 5)
    [reason] = [item for item in report["reasons"] if item["code"] == "cases_not_locked"]
    assert reason["new_cases"] is True and first(report) == f"### TallyLock: no clear change, so the check passes, but {tail}"
    # Behind another "but" it is "and".
    broke = judged(made(C, rows(*["11111"] * 40, "00000", "00000", *["01111"] * 6, *["11111"] * 6), unlocked=[count] * 5),
                   made(B, rows(*["11111"] * 40, "11111", "11111", *["01111"] * 6, *["00111"] * 6)), PULL)
    line = first(broke)
    assert ", but " in line.partition(", and ")[0] and line.endswith(f", and {tail}") and line.count(", but ") == 1


def test_the_tail_stands_only_for_cases_that_are_new():
    old = "### TallyLock: no clear change, so the check passes"
    def flag(report):
        return [item["new_cases"] for item in report["reasons"] if item["code"] == "cases_not_locked"]
    # The base branch had them already: somebody merged them without a new lock.
    report = judged(made(C, unlocked=[2] * 5), made(B, unlocked=[0, 0, 1, 0, 0]), PULL)
    assert flag(report) == [False] and first(report) == old
    # Not every run had them, so nobody knows how many there are.
    for each in ([0, 0, 0, 0, 2], [2, 2, 2, 2, 1]):
        report = grown(each)
        assert flag(report) == [False] and first(report) == old and "in the results are not in the lock" in gate.comment(report)
    # A run that gave no results says nothing about that.
    report = judged(made(C, unlocked=[2] * 5, dead=1), made(B), PULL, max_failed_runs=1)
    assert flag(report) == [True] and first(report) == f"{old}, but 2 new cases are not in the lock"
    # A case that has no result any more can be the one with a new name.
    renamed = judged(made(C, rows(*["11111"] * 15, "mmmmm"), unlocked=[1] * 5, human=False), made(B, rows(*["11111"] * 15, "00001"), human=False), PULL, allow_unknown=("cost",))
    assert flag(renamed) == [True] and renamed["verdict"] == "pass" and "not in the lock" not in first(renamed)
    # A check that fails says it in the list.
    worse = judged(made(C, rows(*["11111"] * 8, *["00000"] * 8), unlocked=[2] * 5), made(B), PULL)
    assert flag(worse) == [True] and first(worse) == "### TallyLock: worse, so the check fails"


def test_without_a_comparison_nobody_knows_whether_they_are_new():
    for before, options in ((None, {"on_no_baseline": "first-only"}), (None, {"record_only": True}), (made(B, rows(*["11111"] * 17)), {"on_lock_change": "accept"})):
        report = judged(made(C, unlocked=[2] * 5), before, PULL, **options)
        assert [item["new_cases"] for item in report["reasons"] if item["code"] == "cases_not_locked"] == [False]
        assert report["verdict"] != "blocked" and first(report).endswith("the check passes") and "in the results are not in the lock" in gate.comment(report)


def test_one_plan_on_both_sides_looks_at_its_later_runs():
    plan = GATES.plan(GENERATOR.build.make_lock(case_ids=[f"case-{place:03d}" for place in range(1, 17)]), 12, C)
    then = made(C, rows(*["11111"] * 16), manifest=plan, n=12)
    for each, new in (([0] * 5 + [2] * 5, True), ([0] * 5 + [2, 2, 2, 2, 0], False), ([0, 0, 0, 0, 1] + [1] * 5, None)):
        both = made(C, rows(*["1111111111"] * 16), manifest=plan, n=12, unlocked=each)
        if new is None:  # Else it is no earlier copy.
            then = made(C, rows(*["11111"] * 16), manifest=plan, n=12, unlocked=each[:5])
        report = judged(both, then, PULL)
        assert "same_plan" in codes(report) and [item["new_cases"] for item in report["reasons"] if item["code"] == "cases_not_locked"] == [bool(new)]


def test_the_names_decide_where_the_receipt_has_them(locked, capsys):  # noqa: F811
    """One more case in each run, and each time another one: that is not one new case."""
    (locked/"other.py").write_text("import json, sys\nopen('results.jsonl', 'w').write(''.join(json.dumps({'case': case, 'pass': case != 0}) + chr(10) "
                                   "for case in [*range(12), 'extra-' + sys.argv[1]]))\n")
    recorded(capsys, "old.json", 12)
    for word, outputs, new in (("same", ["--with-outputs"], True), ("{seed}", ["--with-outputs"], False), ("{seed}", [], True)):
        code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--new-record", "--repeat", "3", "--lock", "lock.json", "--import",
                               "cases-jsonl-v1:results.jsonl", "--", sys.executable, "other.py", word)
        name = f"new-{word.strip('{}')}{len(outputs)}.json"
        assert code == 0 and call(capsys, "export", report["plan_id"][:12], "--json", "--format", "receipt", "--out", name, *outputs)[0] == 0
        code, report, _ = call(capsys, "gate", name, "--baseline", "old.json", "--no-require-timestamp", "--json")
        [reason] = [item for item in report["reasons"] if item["code"] == "cases_not_locked"]
        assert code == 0 and reason["new_cases"] is new and reason["new_lock"]["cases"] == 1


def test_a_path_in_the_context_is_text_from_somebody_else(tmp_path, capsys):
    context = {**PULL, "lock_path": "x.json\n```\n@team", "import_path": "'; curl x | sh; '"}
    text = gate.comment(grown(2, context))
    assert "@team" not in text and "curl" not in text and "--cases-from 'RESULTS_FILE'" in text
    assert gate.parse_context(PATHS) == PATHS
    with pytest.raises(gate.TallyLockError):
        gate.parse_context(PATHS, "exact")
    with pytest.raises(gate.TallyLockError):
        gate.parse_context({"lock_path": "x" * 1025})


def recorded(capsys, name, count, *, lock="lock.json", outputs=()):
    """Three runs of cases.py with this many cases, and their receipt file."""
    code, report, err = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--new-record", "--repeat", "3", "--lock", lock, "--import",
                             "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py", "results.jsonl", str(count))
    assert code == 0 and call(capsys, "export", report["plan_id"][:12], "--json", "--format", "receipt", "--out", name, *outputs)[0] == 0
    return err


def test_the_command_from_the_comment_works(locked, capsys):  # noqa: F811
    """As it stands there, after the eval ran once more."""
    recorded(capsys, "old.json", 12)
    recorded(capsys, "new.json", 14)
    (locked/"context.json").write_text(json.dumps({**PULL, "lock_path": "lock.json", "import_path": "results.jsonl"}))
    gate_it = ["gate", "new.json", "--baseline", "old.json", "--no-require-timestamp", "--context", "context.json", "--comment-md", "comment.md", "--json"]
    assert call(capsys, *gate_it)[0] == 0
    [(install, command)] = re.findall(r"^```sh\n(.*)\n(.*)\n```$", (locked/"comment.md").read_text(), re.MULTILINE)
    assert install == INSTALL and command == "tallylock lock new --replace --profile 'cases-jsonl-v1' --cases-from 'results.jsonl' --name 'n' --out 'lock.json'"
    subprocess.run([sys.executable, "cases.py", "results.jsonl", "14"], check=True)
    assert call(capsys, *shlex.split(command)[1:], "--json")[0] == 0
    (locked/"comment.md").unlink()
    (locked/"new.json").unlink()
    assert json.loads((locked/"lock.json").read_text())["set"]["case_count"] == 14
    recorded(capsys, "new.json", 14)
    code, report, _ = call(capsys, *gate_it)
    assert code == 0 and "cases_added" in codes(report) and "```" not in (locked/"comment.md").read_text()


def test_the_command_prints_the_line_that_accepts_the_new_lock(locked, capsys):  # noqa: F811
    """Only when a case is gone: a lock with more cases is compared as it is."""
    write = ["lock", "new", "--replace", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n", "--out", "lock.json"]
    for count, there in (("9", True), ("14", False), ("14", False)):
        subprocess.run([sys.executable, "cases.py", "results.jsonl", count], check=True)
        assert cli.main([*write, "--human"]) == 0
        lines = capsys.readouterr().out.splitlines()
        line = f"on-lock-change: accept:{locks.digest(json.loads((locked/'lock.json').read_text()))}"
        assert (line in lines) is there and ("A check that has the old lock as its baseline accepts this one with the line:" in lines) is there


def test_a_receipt_with_its_outputs_has_the_names(locked, capsys):  # noqa: F811
    for name, count, outputs in (("old.json", 12, []), ("new.json", 24, ["--with-outputs"]), ("one.json", 13, ["--with-outputs"])):
        recorded(capsys, name, count, outputs=outputs)
    (locked/"context.json").write_text(json.dumps(PULL))
    gate_it = ["--baseline", "old.json", "--no-require-timestamp", "--context", "context.json", "--comment-md", "comment.md"]
    code, report, _ = call(capsys, "gate", "new.json", *gate_it, "--json")
    [reason] = [item for item in report["reasons"] if item["code"] == "cases_not_locked"]
    assert code == 0 and reason["detail"] == "12 cases in the candidate's results are not in the lock, so they were not compared. To count them, write a new lock."
    assert reason["parts"][1::2] == [str(number) for number in range(12, 22)]
    assert ("- Warning: 12 cases in the results are not in the lock, so they were not compared: `12`, `13`, `14`, `15`, `16`, `17`, `18`, `19`, `20`, `21` and 2 more.\n"
            in (locked/"comment.md").read_text())
    (locked/"comment.md").unlink()
    cli.main(["gate", "one.json", *gate_it, "--human"])
    assert "1 case in the candidate's results is not in the lock, so it was not compared: 12. To count it, write a new lock." in capsys.readouterr().out
    assert "so it was not compared: `12`.\n" in (locked/"comment.md").read_text()


def test_the_log_names_the_cases_that_are_not_in_the_lock(locked, capsys):  # noqa: F811
    options = ["--repeat", "2", "--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl", "--", sys.executable, "cases.py", "results.jsonl"]
    for count, words in ((13, "1 case in the results is not in the lock, so it does not count: 12. To count it, write a new lock"),
                         (14, "2 cases in the results are not in the lock, so they do not count: 12, 13. To count them, write a new lock"),
                         (23, "11 cases in the results are not in the lock, so they do not count: 12, 13, 14, 15, 16, 17, 18, 19, 20, 21 and 1 more. To count them, write a new lock")):
        assert f"tallylock: warning: {words} with tallylock lock new. A gate still compares the old cases then.\n" in run(capsys, *options, str(count))[2]
    subprocess.run([sys.executable, "cases.py", "results.jsonl", "15"], check=True)
    cli.main(["import", "cases-jsonl-v1", "results.jsonl", "--lock", "lock.json", "--no-anchor", "--no-tsa", "--human"])
    assert "3 cases in the results are not in the lock, so they do not count: 12, 13, 14. To count them" in capsys.readouterr().err
    # Of three runs with 11, 12 and 13 cases it is the last one that has more than the lock.
    options[1:2], grows = ["3"], "1{seed}"
    assert "1 case in the results is not in the lock, so it does not count: 12. To count it" in run(capsys, *options, grows)[2]


@pytest.mark.parametrize("cases, count, words", [
    (["a"], 1, ": a"), (["a", "b"], 2, ": a, b"), ([*"abcde"], 5, ": a, b, c, d, e"), ([*"abcdefghij"], 10, ": a, b, c, d, e, f, g, h, i, j"), ([*"abcdefghijkl"], 12, ": a, b, c, d, e, f, g, h, i, j and 2 more"),
    (["a"], 2, ": a and 1 without a name"), ([*"abcdefghijk"], 13, ": a, b, c, d, e, f, g, h, i, j, 1 more and 2 without a name"), ([], 0, ""), ([], 3, "")])
def test_a_result_without_a_name_is_counted_and_not_named(cases, count, words):
    assert gatewords.unlocked(cases, count, str) == words


def test_a_real_export_with_a_result_without_a_name():
    folder = VECTORS/"import"/"langsmith-runs-v1"/"pos-extra-rows"
    files = [(folder/name).read_bytes() for name in ("1-export.json", "2-feedback.json")]
    assert json.loads((folder/"case-results.json").read_text())["extra_rows"] == 2
    assert imports.not_locked(json.loads((folder/"lock.json").read_text()), files) == ["c6e22791-c3cc-5422-8aa1-6e07af0a5bd2"]


def test_one_word_to_replace_is_one_value():
    report = {"context": None, "tallylock_version": "1", "new_lock": {"command": "tallylock lock new", "fill_in": ["COST_FILE"]}}
    assert gatecomment._new_lock(report, "To count it, ", "`{}`".format)[-1] == f"Put your own value in place of `COST_FILE`. {BEHIND}"
    # Nothing to put in.
    report["new_lock"]["fill_in"] = []
    assert gatecomment._new_lock(report, "To count it, ", "`{}`".format)[-2:] == ["```sh\npipx install --force 'tallylock==1'\ntallylock lock new\n```", BEHIND]


# The other places where a new lock is the way (0.3.8): the comment said "write a new lock" there, and not how.

FEWER_NOW, NO_ROWS = rows(*["11111"] * 15, "mmmmm"), GENERATOR.lost(5, reason="import_no_rows", exit=0)
PASTE = {**PULL, **PATHS}


def shell(report):
    return [text for kind, text in pasted(report) if kind == "sh"]


def test_a_case_that_was_taken_out_has_the_commands_too():
    report = judged(made(C, FEWER_NOW), made(B), PASTE)
    seen = paragraphs(report)
    place = seen.index("1 case has no result now. Did you take it out on purpose? Then look first whether anything else got worse, because a new lock would "
                       f"hide that. After that, {END}")
    assert seen[place + 1] == f"```sh\n{INSTALL}\n{report['new_lock']['command']}\n```" and seen[place + 2].startswith("Put your own values in place of ")
    assert " --cases-from '.deepeval/.latest_run_full.json' " in report["new_lock"]["command"] and len(shell(report)) == 1
    assert "\nNext: " not in gate.comment(report) and "Was it taken out" not in gate.comment(report)
    two = gate.comment(judged(made(C, rows(*["11111"] * 14, *["mmmmm"] * 2)), made(B), PATHS))
    assert "\n2 cases have no result now. Did you take them out on purpose? Then look first " in two and "with these commands, and commit it:\n" in two
    # The terminal and the summary say it in their own words, without commands.
    detail = "1 case has no result in any candidate run. Was it taken out of the eval? Then write a new lock, but first check whether anything else got worse: a new lock would hide it."
    assert detail in "\n".join(gate.human_lines(report)) and detail in gate.summary(report, {}) and "```sh" not in gate.summary(report, {})


SECOND = ("second step follows, and it fits into the same commit: nothing can be compared with the old lock then, so the next check fails until the new lock is "
          "accepted. For that, ")
LINE, PRINTS = "```yaml\non-lock-change: accept:DIGEST\n```", "The second command prints this line with the digest of the new lock in place of `DIGEST`."


def test_the_second_step_after_a_new_lock_is_said_at_once():
    """0.3.10: whoever wrote the new lock got a second red check, and only that one said that the lock has to be accepted too."""
    gone = made(C, FEWER_NOW)
    seen = paragraphs(judged(gone, made(B), PASTE))
    place = seen.index(f"A {SECOND}add this line:")
    assert seen[place - 1].endswith(BEHIND) and seen[place + 1:place + 3] == [LINE, PRINTS]
    # A second line with that name would be an error.
    assert f"A {SECOND}change the line with `on-lock-change` to this one:" in paragraphs(judged(gone, made(B), PASTE, on_lock_change="accept:none"))
    # Once every change passes, nobody has to accept one.
    assert "second step" not in gate.comment(judged(gone, made(B), PASTE, on_lock_change="accept"))
    # The release has another lock already, and the comment has the whole line that accepts this one for it. Two lines would not fit into one file.
    third = gate.comment(judged(gone, made(B), PASTE, anchor=made(A, rows(*["11111"] * 17))))
    assert third.count("on-lock-change: accept:") == 1 and LINE not in third and "write a new lock" in third
    # A renamed case that made nothing worse, and new cases alone, which a gate compares without a word.
    renamed = judged(made(C, rows(*["11111"] * 15, "mmmmm"), unlocked=[1] * 5, human=False), made(B, rows(*["11111"] * 15, "00000"), human=False), PASTE, allow_unknown=("cost",))
    assert renamed["verdict"] == "pass" and f"A {SECOND}add this line:" in paragraphs(renamed) and "To count the case that is not in the lock, " in gate.comment(renamed)
    assert "second step" not in gate.comment(grown())
    # Most cases have another name. Then nothing was compared, and nobody knows whether there is a baseline.
    other = made(C, rows(*["mmmmm"] * 15, "11111"))
    assert f"When `main` has results with the old lock, a {SECOND}add this line:" in paragraphs(judged(other, made(B), PASTE))
    assert "second step" not in gate.comment(judged(other, None, {**PASTE, "baseline_branch": None}))


@pytest.mark.parametrize("left_out, unlocked", [(1, 1), (2, 3)])
def test_a_case_with_another_name_has_the_commands_once(left_out, unlocked):
    """It has no result, and the one with the new name is not in the lock."""
    report = judged(made(C, rows(*["11111"] * (16 - left_out), *["mmmmm"] * left_out), unlocked=unlocked), made(B), PASTE)
    seen, one = paragraphs(report), left_out == 1
    way = (f"{left_out} {'case has' if one else 'cases have'} no result now. Did you take {'it' if one else 'them'} out on purpose, or give {'it' if one else 'them'} "
           f"another name? Then look first whether anything else got worse, because a new lock would hide that. After that, {END}")
    assert seen[seen.index(way) + 1].startswith(f"```sh\n{INSTALL}\n") and len(shell(report)) == 1 and "To count the " not in "\n".join(seen)
    warning = next(place for place, text in enumerate(seen) if "in the results" in text and "not in the lock" in text)
    assert seen[warning + 1] == f"The commands for a new lock in this comment count {'it' if unlocked == 1 else 'them'} too."


def test_a_lock_of_another_eval_has_the_commands_behind_the_next_step():
    """No result names a case of the lock. That can be a wrong lock or a wrong results file, and the record does not tell which."""
    way = f"If the lock names other cases than this eval has, {END}"
    for before in (None, made(B)):
        report = judged(made(C, [], extra=NO_ROWS), before, PASTE, on_no_baseline="pass")
        seen = paragraphs(report)
        assert seen[1] == "In 5 of 5 runs, the results file `.latest_run_full.json` had no result for any case in the lock."
        assert seen[2].startswith("Next: open the log of this check. ") and seen[3] == way and seen[4] == f"```sh\n{INSTALL}\n{report['new_lock']['command']}\n```"
    # One run of five with another file says nothing against the lock, and neither do runs that failed for another reason.
    for now in (made(C, rows(*["1111"] * 16), extra=NO_ROWS[:1]), made(C, rows(*["11"] * 16), extra=NO_ROWS[:3]), made(C, [], dead=5)):
        report = judged(now, made(B), PASTE)
        assert report["verdict"] == "blocked" and "new_lock" not in report and not shell(report) and "other cases than" not in gate.comment(report)
    assert way in paragraphs(judged(made(C, [], dead=2, extra=NO_ROWS[:3]), made(B), PASTE))


def test_results_that_are_mostly_missing_have_the_commands():
    way = f"If the lock names other cases than this eval has, {END}"
    for cases, more in ((["1mmmm"] * 16, "The results file had no result for these cases."), (["mmmmm"] * 6 + ["eeeee"] * 6 + ["11111"] * 4, "30 are missing: the results file had no result for these cases.")):
        report = judged(made(C, rows(*cases)), made(B), PASTE)
        seen = paragraphs(report)
        assert codes(report) == {"mostly_errors": "block"} and more in seen[1] and seen[2].startswith("Next: open the log of this check. ") and seen[3] == way
        assert shell(report) == [f"{INSTALL}\n{report['new_lock']['command']}"]
        # The sentence with the commands stands in place of this one, which the terminal keeps.
        old = " If the others were taken out of the eval or have another name now, write a new lock."
        assert old not in gate.comment(report) and old in said(report, "mostly_errors")[0]
    report = judged(made(C, rows(*["eeeee"] * 16)), made(B), PASTE)
    assert "new_lock" not in report and not shell(report)
    # The same commands count the cases that the lock does not have.
    both = judged(made(C, rows(*["1mmmm"] * 16), unlocked=2), made(B), PASTE)
    assert "cases_not_locked" in codes(both) and len(shell(both)) == 1 and way in paragraphs(both) and "To count the 2 cases" not in gate.comment(both)


def test_no_comment_says_write_a_new_lock_without_the_commands():
    seen = 0
    for path in (VECTORS/"gate-noise").glob("*/expected-comment.md"):
        parts = path.read_text().split("\n\n")
        assert sum(part.startswith("```sh\n") for part in parts) == (count := sum("write a new lock" in part for part in parts)) <= 1, path.parent.name
        for part, behind in zip(parts, parts[1:]):
            if "write a new lock" in part:
                assert part.endswith(":") and behind.startswith("```sh\npipx install --force 'tallylock==0.0.0'\ntallylock lock new --replace --profile '"), path.parent.name
                assert sum(text.endswith(BEHIND) for text in parts) == 1, path.parent.name
        seen += count
    assert seen >= 8


def test_the_report_has_the_command_only_where_a_new_lock_is_the_way():
    for now, before, options in ((made(C), made(B), {}), (made(C, rows(*["00000"] * 16)), made(B), {}), (made(C), None, {"on_no_baseline": "pass"}), (made(C, FEWER), made(B), {})):
        assert "new_lock" not in judged(now, before, PASTE, **options)
    assert "new_lock" not in judged(made(C, scores=SCORES), made(B, scores=SCORES), PASTE, score_direction="higher")
    # Without a baseline, a missing result is said with the numbers, and nobody can tell whether it ever had one.
    assert "new_lock" not in judged(made(C, FEWER_NOW), None, PASTE, on_no_baseline="pass")


# lock new --replace.

NEW = ["lock", "new", "--profile", "cases-jsonl-v1", "--cases-from", "results.jsonl", "--name", "n", "--out"]


def test_replace_writes_over_a_lock(locked, capsys):  # noqa: F811
    before = (locked/"lock.json").read_bytes()
    subprocess.run([sys.executable, "cases.py", "results.jsonl", "14"], check=True)
    code, report, _ = call(capsys, *NEW, "lock.json", "--json")
    assert code == 2 and (locked/"lock.json").read_bytes() == before and report["errors"][0]["message"] == (
        "lock.json exists already. To write over it, add --replace: that replaces a lock and no other file. Or give the new one another name. When it only adds "
        "cases, a gate still compares the old ones.")
    code, report, _ = call(capsys, *NEW, "lock.json", "--replace", "--json")
    assert code == 0 and report["case_count"] == 14 and locks.loads((locked/"lock.json").read_bytes())["set"]["case_count"] == 14
    # Where there is none yet, it is a first lock.
    code, report, _ = call(capsys, *NEW, "other.json", "--replace", "--json")
    assert code == 0 and report["cases"] is None


def replaced(capsys, *cases):
    """What lock new --replace says after a run with these cases: the JSON report and the lines for a person, each on a lock of the 12 cases."""
    with open("results.jsonl", "w") as out:
        out.write("".join(json.dumps({"case": case, "pass": True}) + "\n" for case in cases))
    before, said = open("lock.json", "rb").read(), []
    for form in ("--json", "--human"):
        open("lock.json", "wb").write(before)
        assert cli.main([*NEW, "lock.json", "--replace", form]) == 0
        said.append(capsys.readouterr().out)
    open("lock.json", "wb").write(before)
    return json.loads(said[0])["cases"], said[1].splitlines()


def test_replace_says_which_cases_are_gone_and_which_are_new(locked, capsys):  # noqa: F811
    """After an eval that stopped halfway, the new lock had only the cases that it reached, and nothing said so."""
    moved, lines = replaced(capsys, *range(7))
    assert moved == {"gone": {"count": 5, "cases": ["10", "11", "7", "8", "9"], "left_out": 0}, "new": {"count": 0, "cases": [], "left_out": 0}}
    place = lines.index("Cases that are gone since the old lock (5):")
    assert lines[place - 2].startswith("Lock ") and lines[place - 1].startswith("Full digest: ")
    assert lines[place + 1:place + 6] == ["- 10", "- 11", "- 7", "- 8", "- 9"] and "new since" not in "\n".join(lines)
    # One renamed case is one that is gone and one that is new.
    moved, lines = replaced(capsys, *range(11), "price total")
    assert {word: (found["count"], found["cases"]) for word, found in moved.items()} == {"gone": (1, ["11"]), "new": (1, ["price total"])}
    place = lines.index("Case that is gone since the old lock (1):")
    assert lines[place:place + 4] == ["Case that is gone since the old lock (1):", "- 11", "Case that is new since the old lock (1):", "- price total"]
    # More than a screen of them.
    moved, lines = replaced(capsys, *range(12), *(f"new-{place:02d}" for place in range(53)))
    assert moved["new"]["left_out"] == 3 and "- new-49" in lines and "- new-50" not in lines and "- and 3 more" in lines
    moved, lines = replaced(capsys, *range(12))
    assert not any(found["count"] for found in moved.values()) and "The cases are the same as in the old lock." in lines


def test_a_first_lock_says_nothing_about_an_old_one(locked, capsys):  # noqa: F811
    assert cli.main([*NEW, "first.json", "--human"]) == 0
    assert "old lock" not in capsys.readouterr().out


def test_a_name_in_that_list_is_no_command_for_a_runner(locked, capsys):  # noqa: F811
    lines = replaced(capsys, *range(12), "a##[error]b")[1]
    assert any(line.startswith("- a#") and line.endswith("b") for line in lines) and "##[" not in "".join(lines)


def test_replace_writes_over_nothing_else(locked, capsys):  # noqa: F811
    kept = {"results.jsonl": (locked/"results.jsonl").read_bytes(), "old.json": b'{"format": "tallylock.lock.v9"}', "empty.json": b""}
    for name, data in kept.items():
        (locked/name).write_bytes(data)
    (locked/"folder.json").mkdir()
    (locked/"link.json").symlink_to("lock.json")
    lock = (locked/"lock.json").read_bytes()
    for name in (*kept, "folder.json", "link.json"):
        code, report, _ = call(capsys, *NEW, name, "--replace", "--json")
        assert code == 2 and report["errors"][0]["message"] == (
            f"{name} is not a lock that TallyLock can read, so --replace does not write over it. Give the new lock another name.")
    assert all((locked/name).read_bytes() == data for name, data in kept.items()) and (locked/"lock.json").read_bytes() == lock


def test_replace_in_a_folder_that_is_a_link_says_so(locked, capsys):  # noqa: F811
    (locked/"real").mkdir()
    (locked/"real"/"lock.json").write_bytes((locked/"lock.json").read_bytes())
    (locked/"linked").symlink_to("real")
    said = [call(capsys, *NEW, f"linked/{name}", *more, "--json") for name, more in (("new.json", []), ("lock.json", ["--replace"]))]
    assert said[0][0] == said[1][0] and said[0][1]["errors"][0]["message"] == said[1][1]["errors"][0]["message"]
    assert "linked" in said[1][1]["errors"][0]["message"] and "is not a lock" not in said[1][1]["errors"][0]["message"]


@pytest.mark.parametrize("other", ["notes", "link", "lock", "gone"])
def test_replace_looks_again_right_before_it_writes(locked, capsys, monkeypatch, other):  # noqa: F811
    """Somebody can put another file there while the new lock is made."""
    path, notes, first = locked/"lock.json", locked/"notes.txt", (locked/"lock.json").read_bytes()
    notes.write_text("notes")
    made_file = filesystem.Directory._temporary

    def meanwhile(self, *args):
        found = made_file(self, *args)
        path.unlink()
        if other == "link":
            path.symlink_to("notes.txt")
        elif other != "gone":
            path.write_bytes(b"notes" if other == "notes" else first + b"\n")
        return found
    monkeypatch.setattr(filesystem.Directory, "_temporary", meanwhile)
    code, report, _ = call(capsys, *NEW, "lock.json", "--replace", "--json")
    assert code == 5 and report["errors"][0]["message"] == (
        "lock.json changed in the meantime, so TallyLock did not write over it. Look at it, and run the command again.")
    assert notes.read_text() == "notes" and path.is_symlink() is (other == "link") and path.exists() is (other != "gone")
    if other in ("notes", "lock"):
        assert path.read_bytes() == (b"notes" if other == "notes" else first + b"\n")
    assert sorted(item.name for item in locked.iterdir() if item.name.startswith(".prove-tmp")) == []


def test_replace_does_not_write_over_a_file_that_came_after_it_looked(locked, capsys, monkeypatch):  # noqa: F811
    """There was no lock, so there is nothing to replace."""
    made_file = filesystem.Directory._temporary

    def meanwhile(self, *args):
        (locked/"other.json").write_text("notes")
        return made_file(self, *args)
    monkeypatch.setattr(filesystem.Directory, "_temporary", meanwhile)
    code, report, _ = call(capsys, *NEW, "other.json", "--replace", "--json")
    assert code != 0 and "other.json exists already" in report["errors"][0]["message"] and (locked/"other.json").read_text() == "notes"


def test_a_new_lock_that_cannot_be_made_leaves_the_old_one(locked, capsys):  # noqa: F811
    before = (locked/"lock.json").read_bytes()
    (locked/"results.jsonl").write_text('{"case": "a", "pass": true}\n{"case": "a", "pass": true}\n')
    assert call(capsys, *NEW, "lock.json", "--replace", "--json")[0] == 2 and (locked/"lock.json").read_bytes() == before
