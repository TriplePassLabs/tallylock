"""score --all: which version was the best, when and from which commit. And a commit in place of an ID."""
from datetime import datetime, timedelta, timezone
import json
import re
import shutil
import subprocess
import sys

import pytest

from tallylock import cli, folder, ledger, ledgerstore, local
from test_cli_tally import call
from test_first_day import commit, human, locked, repo  # noqa: F401 - repo and locked are fixtures
from test_stamps import SCORE
from test_ledger import Project


EVAL = "import sys\nprint('tallylock: score=0.' + sys.argv[1])\n"
CASES = """
import json, sys
with open("results.jsonl", "w") as out:
    for n in range(12):
        out.write(json.dumps({"case": n, "pass": n >= int(sys.argv[1])}) + chr(10))
"""
START = datetime(2026, 12, 2, 9, 30, tzinfo=timezone.utc)


@pytest.fixture
def clock(monkeypatch):
    """The computer's clock: it goes on by a day with every record."""
    days = iter(range(100))
    return lambda: monkeypatch.setattr(local, "now", lambda moment=START + timedelta(days=next(days)): moment)


def made(capsys, *command, options=(), repeat=2):
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--repeat", str(repeat), *options, "--", sys.executable, *command)
    assert code == 0, report
    return report["plan_id"]


def listed(capsys, code=0):
    found, out, _ = human(capsys, "score", "--all")
    assert found == code
    return out.splitlines()


def shown(moment):
    """As the computer's clock shows it."""
    return f"{moment.astimezone():%Y-%m-%d %H:%M}"


def test_the_list_says_when_which_commit_and_what_ran(repo, capsys, clock):
    (repo/"eval.py").write_text(EVAL)
    heads, plans = [], []
    for title in ("First version", "Shorter prompt for refunds"):
        heads.append(commit(title))
        clock()
        plans.append(made(capsys, "eval.py", "7"))
        (repo/"eval.py").write_text((repo/"eval.py").read_text() + "\n")
    clock()
    plans.append(made(capsys, "eval.py", "7", repeat=1))
    command = f"{sys.executable} eval.py 7"
    assert listed(capsys) == [
        "3 records, the one that ran last first:",
        f'{plans[2][:8]}  {shown(START + timedelta(days=2))}  1 run   score 0.700  commit {heads[1]} and changes  "Shorter prompt for refunds"',
        f'{plans[1][:8]}  {shown(START + timedelta(days=1))}  2 runs  score 0.700  commit {heads[1]}              "Shorter prompt for refunds"',
        f'{plans[0][:8]}  {shown(START)}  2 runs  score 0.700  commit {heads[0]}              "First version"',
        f"All have the same command: {command if len(command) <= 100 else command[:97] + '...'}",
        f"To compare two of them, the older one first: tallylock compare {plans[0][:8]} {plans[1][:8]}"]
    rows = call(capsys, "score", "--all", "--json")[1]["plans"]
    assert [(row["last_run_at"], row["commit_title"], row["lock8"], row["case_count"]) for row in rows] == [
        ("2026-12-04T09:30:00Z", "Shorter prompt for refunds", None, None), ("2026-12-03T09:30:00Z", "Shorter prompt for refunds", None, None),
        ("2026-12-02T09:30:00Z", "First version", None, None)]
    # The older record runs again: it ran last now, and it is still the older version.
    subprocess.run(["git", "checkout", "-q", "-f", heads[0]], check=True)
    clock()
    assert made(capsys, "eval.py", "7") == plans[0]
    lines = listed(capsys)
    assert lines[1].startswith(f"{plans[0][:8]}  {shown(START + timedelta(days=3))}  4 runs") and lines[-1].endswith(
        f" the older one first: tallylock compare {plans[0][:8]} {plans[1][:8]}")
    assert call(capsys, "score", "--json")[1]["plan"]["plan_id"] == plans[0]


def test_records_under_another_lock_stand_in_a_group_of_their_own(locked, capsys, clock):
    (locked/"eval.py").write_text(CASES)
    (locked/"score.py").write_text(EVAL)
    commit("Lock the cases")
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl"]
    clock()
    first = made(capsys, "eval.py", "1", options=options)
    lock = json.loads((locked/"lock.json").read_bytes())
    (locked/"other.json").write_text(json.dumps({**lock, "set": {**lock["set"], "name": "The \"other\" cases"}}))
    clock()
    second = made(capsys, "eval.py", "1", options=["--lock", "other.json", *options[2:]], repeat=3)
    clock()
    third = made(capsys, "score.py", "7")
    clock()
    fourth = made(capsys, "eval.py", "0", options=options)
    lines = listed(capsys)
    digest = [folder.locks.digest(folder.locks.loads((locked/name).read_bytes()))[:8] for name in ("lock.json", "other.json")]
    assert lines[0] == "4 records, grouped by their lock. In each group, the one that ran last comes first:"
    assert [line if line[0] != " " else line.split()[0] for line in lines[1:8]] == [
        f'Lock {digest[0]} "n", 12 cases:', fourth[:8], first[:8], "Without a lock:", third[:8],
        f'Lock {digest[1]} "The \'other\' cases", 12 cases:', second[:8]]
    assert "  2 runs  pass rate 100.0%  " in lines[2] and "  2 runs  pass rate 91.7%  " in lines[3] and "  score 0.700  " in lines[5]
    assert "  3 runs  pass rate 91.7% ± 0.0 points  " in lines[7]
    # The words that tell equal looking records apart do not say it again.
    assert [row["differs"] for row in call(capsys, "score", "--all", "--json")[1]["plans"]] == [[], [], [f"lock {digest[1]}"], [f"lock {digest[0]}"]]
    assert ", lock " not in "\n".join(lines) and ", no lock" not in "\n".join(lines) and lines[2].endswith(" eval.py 0")
    # Two of one lock can be compared. Git does not know which one is older: both were made from one commit.
    assert lines[-1] == "To compare two of them, put the version from before first: tallylock compare BEFORE NOW --claims"


def test_a_ready_command_needs_an_order_that_git_shows(repo, capsys, clock):
    """Recording the old version again, as the advice for changed cases says, led to "better" for a version that was worse."""
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    old = made(capsys, "eval.py", "7")
    (repo/"eval.py").write_text(EVAL + "\n")
    commit("two")
    new = made(capsys, "eval.py", "7", repeat=1)
    assert not listed(capsys)[-1].startswith("To compare")  # One run is too few for a comparison.
    made(capsys, "eval.py", "7")
    ready = f"To compare two of them, the older one first: tallylock compare {old[:8]} {new[:8]}"
    assert listed(capsys)[-1] == ready
    # A damaged record cannot be compared.
    path = repo/".tallylock/plans"/new/"ledger.jsonl"
    whole = path.read_text()
    path.write_text(whole.replace('"exit_code":0', '"exit_code":7', 1))
    assert not listed(capsys, 2)[-1].startswith("To compare")
    path.write_text(whole)
    (repo/"eval.py").write_text(EVAL)
    made(capsys, "eval.py", "7")
    assert listed(capsys)[-1] == "To compare two of them, put the version from before first: tallylock compare BEFORE NOW"


def test_no_pair_that_compare_cannot_take_is_offered(locked, capsys):
    (locked/"eval.py").write_text(CASES)
    (locked/"score.py").write_text(EVAL)
    commit("Lock the cases")
    options = ["--lock", "lock.json", "--import", "cases-jsonl-v1:results.jsonl"]
    made(capsys, "score.py", "7", repeat=1)
    made(capsys, "eval.py", "1", options=options)
    made(capsys, "score.py", "7")
    assert "To compare" not in listed(capsys)[-1]
    # A lock that only adds cases can be compared with the one before, in one direction.
    lock = json.loads((locked/"lock.json").read_bytes())
    ids = sorted([*lock["set"]["case_ids"], "12"], key=str.encode)
    (locked/"more.json").write_text(json.dumps({**lock, "set": {**lock["set"], "case_ids": ids, "case_count": 13}}))
    made(capsys, "eval.py", "2", options=["--lock", "more.json", *options[2:]])
    assert listed(capsys)[-1] == "To compare two of them, put the version from before first: tallylock compare BEFORE NOW --claims"
    first, second = (folder.ledger._listed(locked)[place][1] for place in (1, 2))
    assert folder._fit(first, second) and not folder._fit(second, first)


def test_a_record_from_before_keeps_no_time_and_never_shows_that_of_a_file(repo, capsys, clock):
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    old = made(capsys, "eval.py", "5")
    older = made(capsys, "eval.py", "4")
    shutil.rmtree(repo/".tallylock/local")
    clock()
    new = made(capsys, "eval.py", "6")
    # A copy, a clone or a merge gives files a new time.
    for plan in (old, older):
        (repo/".tallylock/plans"/plan/"ledger.jsonl").touch()
    lines = listed(capsys)
    assert [line[:28].rstrip() for line in lines[1:4]] == [f"{new[:8]}  {shown(START)}", f"{older[:8]}  time not kept", f"{old[:8]}  time not kept"]
    assert lines[4] == ("Time not kept: the last run was made with a version before 0.3.6, or the file with its time is not here. Records without a "
                        "time stand last, by the time of their files.")
    assert [row["last_run_at"] for row in call(capsys, "score", "--all", "--json")[1]["plans"]] == ["2026-12-02T09:30:00Z", None, None]
    assert call(capsys, "score", "--json")[1]["plan"]["plan_id"] == new
    # The last run counts, not an earlier one whose time is known.
    note = json.loads((repo/".tallylock/local"/f"{new}.json").read_bytes())
    del note["runs"]["2"]
    (repo/".tallylock/local"/f"{new}.json").write_text(json.dumps(note))
    assert {line[10:23] for line in listed(capsys)[1:4]} == {"time not kept"}


def test_runs_in_one_second_keep_their_order(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 4)
    monkeypatch.setattr(local, "now", lambda: START)
    plans = [project.plan(new_record=True) for _ in range(3)]
    for number in (1, 0, 2, 1):
        project.run(plans[number])
    assert folder.newest_first(project.repo, ledger.list_plans(project.repo)) == [plans[n].plan_id for n in (1, 2, 0)]


def test_a_record_without_a_run_or_with_damage_shows_no_time(tmp_path, repo, capsys):
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    plan = made(capsys, "eval.py", "7")
    ledger.start_plan(repo, ["nothing"])
    path = repo/".tallylock/plans"/plan/"ledger.jsonl"
    path.write_text(path.read_text().replace('"exit_code":0', '"exit_code":7', 1))
    lines = listed(capsys, 2)
    assert re.fullmatch(rf"{plan[:8]} +its record fails its check +\S+ +commit .*", next(line for line in lines if line.startswith(plan[:8])))
    assert re.search(r"^[0-9a-f]{8} +0 runs +no score ", "\n".join(lines), re.M) and "ime not kept" not in "\n".join(lines)


def test_a_title_cannot_do_anything_and_a_long_one_is_cut(repo, capsys):
    (repo/"eval.py").write_text(EVAL)
    commit("::error::\x1b[31m" + "x" * 80)
    made(capsys, "eval.py", "7")
    [line] = listed(capsys)[1:]
    assert '"::error::\\x1b[31m' + "x" * 33 + '..."' in line and "\x1b" not in line and listed(capsys)[0] == "1 record:"


def test_a_commit_that_git_does_not_have_has_no_title(repo, capsys, tmp_path, monkeypatch):
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    made(capsys, "eval.py", "7")
    (tmp_path/"other").mkdir()
    subprocess.run(["git", "init", "-q", str(tmp_path/"other")], check=True)
    ledgerstore.merge(repo, tmp_path/"other")
    report = folder.listed(tmp_path/"other")[0]
    assert [row["commit_title"] for row in report["plans"]] == [None]
    monkeypatch.setattr(cli, "_repo", lambda: tmp_path/"other")
    assert f"  commit {report['plans'][0]['commit'][:8]}  {sys.executable} eval.py 7"[:80] in listed(capsys)[1]
    assert folder._titles(repo, []) == {} == folder._titles(tmp_path, ["a" * 40])
    # Only the titles that were asked for, and one that is missing does not hide the others.
    head = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    assert folder._titles(repo, ["a" * 40, head]) == {head: "one"}


def test_a_commit_in_place_of_an_id(repo, capsys, monkeypatch):
    (repo/"eval.py").write_text(EVAL)
    heads = [commit("one")]
    first = made(capsys, "eval.py", "7")
    (repo/"eval.py").write_text(EVAL + "\n")
    heads.append(commit("two"))
    second = made(capsys, "eval.py", "7")
    (repo/"eval.py").write_text(EVAL)
    dirty = made(capsys, "eval.py", "7")
    said = f"tallylock: note: This is record {first[:8]}, by its commit {heads[0]}.\n"
    for text in (heads[0], heads[0][:7]):
        code, report, err = call(capsys, "score", text, "--json")
        assert (code, report["plan"]["plan_id"], err) == (0, first, said)
    # A record with changes is another version than its commit.
    code, report, err = call(capsys, "score", heads[1], "--json")
    assert (code, report["plan"]["plan_id"], err.count("note: This is record")) == (0, second, 1)
    code, out, err = human(capsys, "compare", *heads)
    assert out.startswith(f"Before: record {first[:8]}, commit {heads[0]}. Now: record {second[:8]}, commit {heads[1]}.\n")
    assert err == said + f"tallylock: note: This is record {second[:8]}, by its commit {heads[1]}.\n"
    code, report, err = call(capsys, "export", heads[0], "--format", "receipt", "--out", "one.json", "--json")
    assert (code, report["plan_id"], err) == (0, first, said)
    asked = []
    monkeypatch.setattr(ledger, "timestamp_head", lambda repo, plan_id, **_: asked.append(plan_id) or {"state": "failed"})
    assert call(capsys, "refresh", "--plan", heads[0], "--json")[0] == 0 and asked == [first]
    # The first digits of an ID win.
    assert folder.find(repo, first[:7]) == (first, None)
    assert dirty not in (first, second)


def refused(repo, text):
    with pytest.raises(folder.TallyLockError) as error:
        folder.find(repo, text)
    assert error.value.code == 3
    return error.value.message


def test_a_commit_that_does_not_say_which_record(repo, capsys):
    (repo/"eval.py").write_text(EVAL)
    head = commit("one")
    plans = [made(capsys, "eval.py", score, repeat=repeat) for score, repeat in (("7", 1), ("8", 2))]
    assert refused(repo, head) == f"2 records were made from commit {head}: {plans[1][:8]} (2 runs), {plans[0][:8]} (1 run). Give the ID of one"
    (repo/"eval.py").write_text(EVAL + "\n")
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "--allow-empty", "-m", "two"], check=True)
    head = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout[:8]
    dirty = made(capsys, "eval.py", "7")
    assert refused(repo, head) == (f"Every record of commit {head} was made with changes that are in no commit: {dirty[:8]} (2 runs). "
                                   "Give the ID of the record that you mean")
    for text in ("deadbeef", head[:6], "main", "HEAD", head.upper() if head.upper() != head else "XYZ"):
        assert refused(repo, text) == f"No record here has the ID or the commit {text!r}. To list them: tallylock score --all"


def test_an_id_that_several_records_begin_with(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 14)
    plans = [project.plan(new_record=True) for _ in range(12)]
    for plan in plans:
        project.run(plan)
    text = refused(project.repo, "")
    assert text.startswith(f"12 records have an ID that begins with '': {plans[-1].plan_id[:8]} (1 run), ")
    assert text.endswith(f"{plans[2].plan_id[:8]} (1 run) and 2 more. Give more digits")


def test_an_unknown_id_in_every_command(repo, capsys):
    said = "tallylock: error: No record here has the ID or the commit 'deadbeef'. To list them: tallylock score --all\n"
    for argv in (("score", "deadbeef"), ("compare", "deadbeef", "deadbeef"), ("compare", "deadbeef", "deadbeef", "--claims"),
                 ("export", "deadbeef", "--format", "receipt"), ("refresh", "--plan", "deadbeef")):
        code, _, err = call(capsys, *argv, "--json")
        assert (code, err) == (3, said), argv
    assert cli.main(["score", "deadbeef", "--human"]) == 3 and "the commit 'deadbeef'" in capsys.readouterr().out


def test_one_record_alone_and_an_empty_folder(repo, capsys):
    assert listed(capsys) == ["No runs recorded yet. Start with: tallylock run -- YOUR_COMMAND"]
    code, out, _ = human(capsys, "score")
    assert code == 3 and "No runs recorded yet. Start with: tallylock run -- YOUR_COMMAND" in out
    code, out, _ = human(capsys, "score", "1a2b3c4d")
    assert code == 3 and "No record here has the ID or the commit '1a2b3c4d'." in out
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    made(capsys, "eval.py", "7")
    shutil.rmtree(repo/".tallylock/local")
    lines = listed(capsys)
    assert lines[0] == "1 record:" and lines[2:] == [
        "Time not kept: the last run was made with a version before 0.3.6, or the file with its time is not here."]
