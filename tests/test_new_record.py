"""run --new-record: a way out after a bad run, the count in the claim line, and what is said about several records of one version."""
import json
from pathlib import Path
import re
import shutil
import sys

import pytest

from tallylock import canonical, cli, ledger, ledgerstore, local, receipt, registry, tally
from tallylock.imports import lock as locks
from test_import_cli import call, deepeval_run, repo  # noqa: F401 - repo is a fixture
from test_ledger import FakeGit, Project
from test_stamps import SCORE


def numbers(root):
    return [ledger.load_plan(root, plan)["metadata"]["tallylock_plan"]["plan_number"] for plan in ledger.list_plans(root)]


def count(project, plan):
    return len(ledger._read(project.repo, plan.plan_id)[0])


class Git(FakeGit):
    """It knows where the repository is, and every file in it is in the last commit."""

    def __init__(self, root):
        super().__init__()
        self.root = root

    def __call__(self, repo, args):
        if Path(repo).is_relative_to(self.root) and args[:2] in (["rev-parse", "--show-toplevel"], ["log", "-1"], ["cat-file", "blob"]):
            return (f"{self.root}\n".encode() if args[0] == "rev-parse" else b"a" * 40 if args[0] == "log" else
                    (self.root/args[2].partition(":")[2]).read_bytes())
        return super().__call__(repo, args)


@pytest.fixture
def folder(tmp_path, monkeypatch):
    """A repository for the command line, with a git that says what the test wants."""
    root = tmp_path/"repo"
    root.mkdir()
    monkeypatch.chdir(root)
    monkeypatch.setattr(cli, "_repo", lambda: root)
    monkeypatch.setattr(ledger, "_git", Git(root))
    (root/"eval.py").write_text("import sys\nprint('tallylock: score=0.' + sys.argv[1])\nsys.exit(sys.argv[1] == '0')\n")
    return root


def human(capsys, *argv):
    code = cli.main([argv[0], "--human", *argv[1:]])
    found = capsys.readouterr()
    return code, found.out.splitlines(), found.err


def run(capsys, *options, score="5"):
    return human(capsys, "run", "--no-anchor", "--no-tsa", *options, "--", sys.executable, "eval.py", score)


def test_a_new_record_has_the_same_key_the_next_number_and_no_new_field(tmp_path):
    project = Project(tmp_path, [SCORE] * 5)
    first = project.plan()
    project.run(first)
    second = project.plan(new_record=True)
    assert second.created and second.plan_id != first.plan_id and second.key == first.key
    old, new = (ledger.load_plan(project.repo, plan.plan_id)["metadata"]["tallylock_plan"] for plan in (first, second))
    assert {**old, "plan_number": 2} == new
    assert [local.read(project.repo, plan.plan_id)["new_record"] for plan in (first, second)] == [False, True]
    # A plain run adds to the newest of them, also when the older one was used later.
    project.run(second)
    project.run(first)
    assert project.plan().plan_id == second.plan_id and not project.plan().created
    assert project.plan(new_record=True).plan_id not in (first.plan_id, second.plan_id) and numbers(project.repo) == [1, 2, 3]


def test_the_first_record_can_be_a_new_one_too(tmp_path):
    project = Project(tmp_path, [SCORE])
    plan = project.plan(new_record=True)
    assert plan.created and numbers(project.repo) == [1] and project.plan().plan_id == plan.plan_id


def test_the_newest_record_is_the_one_with_the_highest_number_and_not_the_one_with_the_latest_file(tmp_path):
    project = Project(tmp_path, [SCORE] * 3)
    plans = [project.plan(new_record=True) for _ in range(12)]
    project.run(plans[1])
    assert project.plan().plan_id == plans[-1].plan_id


def held(root):
    return [len(ledger._read(root, plan)[0]) for plan in ledger.list_plans(root)]


def test_run_new_record_leaves_the_bad_run_behind(folder, capsys):
    (folder/"broken").write_text("the service is down")
    (folder/"eval.py").write_text("from pathlib import Path\nprint('tallylock: score=0.7')\nraise SystemExit(Path('broken').exists())\n")
    assert run(capsys)[0] == 1
    (folder/"broken").unlink()
    code, lines, _ = run(capsys, "--new-record", "--repeat", "2")
    assert code == 0 and "Ran 2 times: 2 finished, 0 failed." in lines and held(folder) == [1, 2]
    # The next plain run adds to the new record, and the old one keeps its bad run.
    assert "Run 3 of this record finished." in run(capsys)[1] and held(folder) == [1, 3]


def test_a_full_record_names_the_way_on_and_it_works(folder, capsys):
    options = ("--max-attempts", "2", "--repeat", "2")
    assert run(capsys, *options)[0] == 0
    code, lines, err = run(capsys, *options)
    # The action looks for the first four words.
    assert code == 2 and lines[1] == ("Detail: this plan has used all 2 attempts that it allows. To start again at run 1, add "
                                      "--new-record")
    assert run(capsys, "--new-record", *options)[0] == 0 and numbers(folder) == [1, 2] and held(folder) == [2, 2]


@pytest.mark.parametrize("before, repeat, most, note, end", [
    (1, 3, 3, "This record is limited to 3 runs and has 1, so only 2 of these 3 can run. For all 3 in one record, start a new one with "
              "--new-record.",
     "Only 2 of the 3 runs that you asked for fit into this record, which is limited to 3. For all 3 in one record, start a new one with "
     "--new-record."),
    (0, 3, 2, "This record is limited to 2 runs, so only 2 of these 3 can run. For all 3 in one record, use --max-attempts 3.",
     "Only 2 of the 3 runs that you asked for fit into this record, which is limited to 2. For all 3 in one record, use --max-attempts 3."),
    (0, 2, 1, "This record is limited to 1 run, so only 1 of these 2 can run. For all 2 in one record, use --max-attempts 2.",
     "Only 1 of the 2 runs that you asked for fit into this record, which is limited to 1. For all 2 in one record, use --max-attempts 2."),
])
def test_when_not_all_runs_fit_the_way_to_make_all_of_them_works(folder, capsys, before, repeat, most, note, end):
    options = ("--max-attempts", str(most))
    for _ in range(before):
        run(capsys, *options)
    code, lines, err = run(capsys, *options, "--repeat", str(repeat))
    assert code == 0 and f"tallylock: note: {note}\n" in err and end in lines
    way = note.split("one record, ")[1].rstrip(".").split(" with ")[-1].removeprefix("use ").split()
    code, lines, err = run(capsys, *(options if way == ["--new-record"] else ()), *way, "--repeat", str(repeat))
    assert code == 0 and err == "" and f"Ran {repeat} times: {repeat} finished, 0 failed." in lines and held(folder)[-1] == repeat


def test_more_runs_than_any_record_takes_get_no_advice(folder, capsys):
    from tallylock.cli import _all_in_one
    assert _all_in_one(ledger.MAX_ATTEMPTS, 5).endswith(f" use --max-attempts {ledger.MAX_ATTEMPTS}.")
    assert _all_in_one(ledger.MAX_ATTEMPTS + 1, 5) == ""


def test_a_new_record_does_not_forget_what_the_older_ones_imported(repo, capsys):
    """Else the good exports could be recorded once more, beside or without the bad one."""
    (repo/"a.json").write_bytes(data := deepeval_run({"c1": 1, "c2": 1, "c3": 1}))
    (repo/"same.json").write_bytes(json.dumps(json.loads(data), indent=2).encode())
    (repo/"b.json").write_bytes(deepeval_run({"c1": 1, "c2": 0, "c3": 1}, identifier="another"))
    args = ("--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")

    def record(name, *more):
        return call(capsys, "import", "deepeval-test-run-v1", str(repo/name), *args, *more)
    first = record("a.json")[1]["plan_id"]
    for name in ("a.json", "same.json"):
        code, report = record(name, "--check")
        assert code == 2 and "attempt 1" in report["message"] and "of record" not in report["message"]
    for name in ("a.json", "same.json"):
        code, report = record(name, "--check", "--new-record")
        assert (code, report["reason"]) == (2, "import_duplicate_export") and f"attempt 1 of record {first[:8]}" in report["message"]
        code, report = record(name, "--new-record")
        assert (code, report["reason"]) == (3, "import import_duplicate_export"), report
        assert f"attempt 1 of record {first[:8]}" in report["import_message"]
    assert len(ledger.list_plans(repo/"repo")) == 3
    code, report = record("b.json")
    assert (code, report["seq"], report["plan_id"]) == (0, 2, ledger.list_plans(repo/"repo")[-1])
    code, report = record("b.json")
    assert code == 3 and "as attempt 2, " in report["import_message"] or "as attempt 2." in report["import_message"]


def test_a_damaged_older_record_does_not_stand_in_the_way_of_a_new_one(repo, capsys):
    (repo/"a.json").write_bytes(deepeval_run({"c1": 1, "c2": 1, "c3": 1}))
    args = ("import", "deepeval-test-run-v1", str(repo/"a.json"), "--lock", str(repo/"lock.json"), "--no-anchor", "--no-tsa")
    first = call(capsys, *args)[1]["plan_id"]
    path = repo/"repo/.tallylock/plans"/first/"ledger.jsonl"
    path.write_bytes(path.read_bytes()[:-9])
    assert call(capsys, *args)[0] == 2
    assert call(capsys, *args, "--new-record")[0] == 0


def line_of(project, plan):
    return tally.format_claim(tally.plan_summary(project.repo, plan.plan_id), tally.repo_summary(project.repo))


def place(line):
    return tuple(int(number) for number in re.search(r"\(([0-9]+) of ([0-9]+) in repo\)", line).groups())


def test_the_second_number_of_a_line_is_never_below_the_first(tmp_path):
    project = Project(tmp_path, [SCORE] * 6)
    plans = [project.plan(new_record=True) for _ in range(5)]
    for plan in plans:
        project.run(plan)
    assert [place(line_of(project, plan)) for plan in plans] == [(n, 5) for n in range(1, 6)]
    # Two are deleted by hand, the newest one too. The folder still knows that it gave five numbers.
    for plan in (plans[1], plans[4]):
        shutil.rmtree(plan.directory)
    assert ledger.numbered(project.repo) == 5 and tally.repo_summary(project.repo)["count"] == 3
    assert place(line_of(project, plans[3])) == (4, 5)
    built = json.loads(receipt.build(project.repo, plans[3].plan_id)[0])
    assert place(built["claim"]) == (4, 5) and receipt.verify_bytes(json.dumps(built).encode())["claim"]["state"] == "match"
    # So the next one does not get a number for the second time.
    assert numbers(project.repo) == [1, 3, 4] and project.plan(new_record=True).created and numbers(project.repo) == [1, 3, 4, 6]
    shutil.rmtree(project.repo/".tallylock/local")
    assert ledger.numbered(project.repo) == 6


def test_a_record_alone_in_its_folder_keeps_its_place(tmp_path):
    """registry add said (10 of 1 in repo) for a record from a bundle."""
    project = Project(tmp_path, [SCORE] * 2)
    plan = [project.plan(new_record=True) for _ in range(4)][-1]
    project.run(plan)
    registry.export(project.repo, plan.plan_id, tmp_path/"bundle")
    entry = registry.add_entry(tmp_path/"registry", tmp_path/"bundle", plan.plan_id,
                               {"source": "tallylock", "trust": "declared", "title": "An eval", "submitted_by": "me"})
    assert place(entry["claim"]) == (4, 4) and registry.verify_registry(tmp_path/"registry")["entries"][0]["ok"]


def test_a_merged_folder_counts_what_it_holds(tmp_path):
    (tmp_path/"a").mkdir()
    (tmp_path/"b").mkdir()
    mine, theirs = Project(tmp_path/"a", [SCORE] * 4), Project(tmp_path/"b", [SCORE] * 4)
    for project, count_ in ((mine, 2), (theirs, 3)):
        for _ in range(count_):
            project.run(project.plan(new_record=True))
    ledgerstore.merge(theirs.repo, mine.repo)
    assert numbers(mine.repo) == [1, 1, 2, 2, 3] and ledger.numbered(mine.repo) == 5
    plan = mine.plan(new_record=True)
    mine.run(plan)
    line = line_of(mine, plan)
    assert place(line) == (6, 6) and tally.check_claim(mine.repo, line)["verdict"] == "match"


def test_a_number_that_this_folder_cannot_have_given_is_passed_over(tmp_path):
    """Two new records got the number 9007199254740991, and receipts have it."""
    project = Project(tmp_path, [SCORE] * 2)
    plans = [project.plan(new_record=True) for _ in range(3)]

    def planted(number, name="0" * 64):
        (project.repo/".tallylock/local"/f"{name}.json").write_bytes(canonical.dumps(
            {"format": local.FORMAT, "plan_id": name, "plan_number": number, "new_record": False, "runs": {}}))
        return ledger.numbered(project.repo)
    assert planted(canonical.MAX_SAFE_INTEGER) == 3
    assert project.run(project.plan(new_record=True))["seq"] == 1 and numbers(project.repo) == [1, 2, 3, 4]
    # Four are here and one is gone, and there is room for a thousand that an older version made.
    assert planted(4 + 1 + 1000) == 1005 and planted(4 + 1 + 1000 + 1) == 4 and planted(5) == 5
    # For a record that is here, its manifest says the number.
    assert planted(4) == 4 == planted(900, plans[0].plan_id)


def test_the_highest_number_does_not_stop_the_next_record(tmp_path, monkeypatch):
    """A record with such a number can come from a folder that somebody merges."""
    project = Project(tmp_path, [SCORE])
    monkeypatch.setattr(ledger, "numbered", lambda _: canonical.MAX_SAFE_INTEGER)
    assert project.run(project.plan())["seq"] == 1 and numbers(project.repo) == [canonical.MAX_SAFE_INTEGER]


def test_records_of_an_older_version_that_were_deleted_leave_no_file(tmp_path):
    project = Project(tmp_path, [])
    plans = [project.plan(new_record=True) for _ in range(12)]
    for plan in plans[:10]:
        (project.repo/".tallylock/local"/f"{plan.plan_id}.json").unlink()
    for plan in plans[7:]:
        shutil.rmtree(plan.directory)
    assert numbers(project.repo) == [1, 2, 3, 4, 5, 6, 7] and ledger.numbered(project.repo) == 12
    project.plan(new_record=True)
    assert numbers(project.repo)[-1] == 13


@pytest.mark.parametrize("place, said", [(1, "1st"), (2, "2nd"), (3, "3rd"), (4, "4th"), (10, "10th"), (11, "11th"), (12, "12th"), (13, "13th"),
                                         (21, "21st"), (22, "22nd"), (23, "23rd"), (100, "100th"), (101, "101st"), (111, "111th"), (112, "112th")])
def test_the_place_among_the_records_of_a_version(monkeypatch, place, said):
    """It is not the number of the record, which verify and gate give."""
    monkeypatch.setattr(ledger, "alike", lambda *_: [str(n) for n in range(1, 113)])
    monkeypatch.setattr(ledger, "load_plan", lambda *_: {"metadata": {"tallylock_plan": {}}})
    assert tally.other_records(None, str(place)) == f"This folder holds 112 records of this code and command, and this is the {said} of them."


def test_check_says_what_a_count_that_differs_can_mean(folder, capsys):
    for score in "567":
        run(capsys, score=score)
    cli.main(["score", "--json"])
    line = json.loads(capsys.readouterr().out)["claim"]
    shutil.rmtree(folder/".tallylock/plans"/ledger.list_plans(folder)[0])
    code, lines, _ = human(capsys, "check", line)
    assert (code, lines) == (3, ["Claim does not match the recorded runs:", "- plans: claimed 3, recorded 2",
                                 "Everything else in this line matches. The count of records can differ because one was deleted or is in "
                                 "another folder, or after a merge of two folders."])
    code, lines, _ = human(capsys, "check", line.replace("0.700 best", "0.800 best"))
    assert code == 3 and lines[1:] == ["- best: claimed 0.800, recorded 0.700", "- plans: claimed 3, recorded 2"]


def test_records_that_were_begun_on_purpose_are_not_called_split(folder, capsys):
    for options in ((), ("--new-record",), ("--new-record",)):
        assert "same code" not in run(capsys, *options)[2]
    assert ledger.split_plans(folder) == [] and "split" not in human(capsys, "score")[2] and human(capsys, "score")[2] == ""


def test_records_from_a_merge_are_named_with_what_can_be_done(tmp_path, folder, capsys):
    run(capsys)
    other = tmp_path/"other"
    shutil.copytree(folder, other)
    shutil.rmtree(other/".tallylock")
    here = ledger.list_plans(folder)
    cli._repo, back = (lambda: other), cli._repo
    try:
        run(capsys)
        run(capsys, "--new-record")
    finally:
        cli._repo = back
    ledgerstore.merge(other, folder)
    listed = ledger.list_plans(folder)
    [twins] = ledger.split_plans(folder)
    assert len(listed) == 3 and set(twins) == {*here, *ledger.list_plans(other)[:1]}
    err = human(capsys, "score")[2]
    names = [plan[:8] for plan in twins]
    assert err == (f"tallylock: note: Records {names[0]} and {names[1]} have the same code and command. That can come from a merge of two "
                   "folders. Each score covers one record, and their runs cannot be put into one. For one score over all runs, make them "
                   f"again in a new record, with --new-record. Without it, new runs go to {listed[-1][:8]}.\n")
    run(capsys)
    assert held(folder)[-1] == 2


def test_a_record_that_both_copies_went_on_with_and_the_way_for_the_others(tmp_path, folder, capsys, monkeypatch):
    run(capsys)
    other = tmp_path/"other"
    shutil.copytree(folder, other, ignore=shutil.ignore_patterns("run.lock"))
    # Another score there. Else the two second runs are the same bytes when both take as many milliseconds, and nothing is refused.
    (other/"eval.py").write_text((folder/"eval.py").read_text().replace("sys.argv[1])\nsys", "sys.argv[1] + '1')\nsys"))
    run(capsys)
    monkeypatch.setattr(cli, "_repo", lambda: other)
    run(capsys)
    run(capsys, score="7")
    monkeypatch.chdir(other)
    shared, theirs = ledger.list_plans(other)
    code, lines, _ = human(capsys, "merge-ledger", "--from", str(other), "--into", str(folder))
    assert code == 3 and lines[0].startswith("Refused (ledger_conflict, ledger_not_prefix): plan ") and lines[1:] == [
        "Nothing was written.", "Both folders hold this record, with different runs, and no command puts them together. Other records can be "
        "taken over one at a time: tallylock export RECORD_ID --out one, in the folder that they come from. Then: tallylock merge-ledger --from one "
        "--into FOLDER", "Exit code 3."]
    assert human(capsys, "export", theirs[:8], "--out", "one")[0] == 0
    assert human(capsys, "merge-ledger", "--from", "one", "--into", str(folder))[0] == 0
    assert ledger.list_plans(folder) == [shared, theirs]
    # A check of a store against an older state of it has another reason to fail.
    code, lines, _ = human(capsys, "merge-ledger", "--check", "--from", str(other), "--into", str(folder))
    assert code == 3 and lines[1:] == ["The later store is not an append-only extension of the earlier one.", "Exit code 3."]


@pytest.mark.parametrize("which", [0, 1, 2])
def test_who_gives_a_result_away_hears_of_the_other_records_of_this_version(folder, capsys, which):
    run(capsys, score="9")  # Another command, so it is not counted.
    for options in ((), ("--new-record",), ("--max-attempts", "7")):  # Another limit begins a new record too.
        run(capsys, *options)
    plan = ledger.list_plans(folder)[1 + which]
    said = f"This folder holds 3 records of this code and command, and this is the {('1st', '2nd', '3rd')[which]} of them."
    assert said in human(capsys, "score", plan)[1]
    code, lines, _ = human(capsys, "export", plan, "--format", "receipt", "--out", f"{which}.json")
    assert code == 0 and said in lines
    here = ("--github", "a/b", "--commit", "a" * 40, "--path", "x.json")
    assert said in human(capsys, "share", f"{which}.json", *here)[1]
    for argv in (("score", plan), ("share", f"{which}.json", *here), ("export", plan, "--format", "receipt", "--out", "again.json")):
        cli.main([*argv, "--json"])
        assert json.loads(capsys.readouterr().out)["records_note"] == said


def test_a_link_for_two_versions_speaks_of_both(repo, capsys, monkeypatch):
    root = repo/"repo"
    monkeypatch.setattr(ledger, "_git", Git(root))
    monkeypatch.chdir(root)
    names = ["old.json", "new.json"]
    for name, passed in zip(names, (0, 1)):
        (repo/name).write_bytes(deepeval_run({"c1": 1, "c2": passed, "c3": 1}, identifier=name))
        code, report = call(capsys, "import", "deepeval-test-run-v1", str(repo/name), "--lock", str(repo/"lock.json"), "--no-anchor",
                            "--no-tsa", "--new-record")
        assert code == 0 and human(capsys, "export", report["plan_id"], "--format", "receipt", "--out", name)[0] == 0
    code, lines, _ = human(capsys, "share", "new.json", "--baseline", "old.json", "--github", "a/b")
    said = "his folder holds 2 records of this code, command and lock, and this is the {} of them."
    place, untitled = lines.index("T" + said.format("2nd")), "his receipt has no title that says what was measured. To give it one, export it again: "
    assert code == 0 and lines[place + 2] == "About the baseline: t" + said.format("1st")
    old, new = ledger.list_plans(root)
    assert lines[place + 1].startswith(f"T{untitled}tallylock export {new[:8]} ")
    assert lines[place + 3].startswith(f"About the baseline: t{untitled}tallylock export {old[:8]} ")


def test_a_record_that_is_the_only_one_of_its_version_says_nothing(folder, capsys, tmp_path, monkeypatch):
    run(capsys)
    run(capsys, score="9")
    plan = ledger.list_plans(folder)[0]
    assert not any("records of this code" in line for line in human(capsys, "score", plan)[1])
    assert human(capsys, "export", plan, "--format", "receipt", "--out", "one.json")[0] == 0
    here = ("--github", "a/b", "--commit", "a" * 40, "--path", "x.json")
    assert not any("records of this code" in line for line in human(capsys, "share", "one.json", *here)[1])
    # "This folder" is the one where the person stands, wherever the file is.
    run(capsys, "--new-record")
    (tmp_path/"alone").mkdir()
    shutil.move(folder/"one.json", tmp_path/"alone"/"one.json")
    said = "This folder holds 2 records of this code and command, and this is the 1st of them."
    assert said in human(capsys, "share", "../alone/one.json", *here)[1]
    monkeypatch.chdir(tmp_path/"alone")
    code, lines, _ = human(capsys, "share", "one.json", *here)
    assert code == 0 and not any("records of this code" in line for line in lines)


def test_a_lock_is_part_of_the_version(tmp_path):
    project = Project(tmp_path, [SCORE])
    lock = locks.build("cases-jsonl-v1", ["a"], "one", {"conditions": [{"name": "pass", "source": "any", "test": "==", "value": "1"}]})
    other = {**lock, "set": {**lock["set"], "name": "two"}}
    plans = [project.plan(lock=item, new_record=True) for item in (lock, other, lock)]
    assert ledger.alike(project.repo, plans[2].plan_id) == [plans[0].plan_id, plans[2].plan_id]
    assert ledger.alike(project.repo, plans[1].plan_id) == [plans[1].plan_id] and ledger.alike(project.repo, "0" * 64) == []
    assert tally.other_records(project.repo, plans[2].plan_id) == (
        "This folder holds 2 records of this code, command and lock, and this is the 2nd of them.")
    assert tally.other_records(project.repo, plans[1].plan_id) is None
