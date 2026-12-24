"""A variable of the environment that chooses the version: TallyLock does not see its value, so it says where one is read, and
when the runs of one record did not all have the same. And a record that goes on after more than a day."""
from datetime import datetime, timedelta, timezone
import json
import subprocess
import sys
import time

import pytest

from tallylock import cli, environment, folder, ledger, local
from test_cli_tally import call
from test_first_day import commit, human, repo, run  # noqa: F401 - repo is a fixture
from test_ledger import Project
from test_stamps import SCORE, attempts, service  # noqa: F401 - service is a fixture


EVAL = """
import os
# os.environ["OLD_MODEL"] is gone
model = os.environ.get("SUPPORT_MODEL", "small")
print("tallylock: score=0.5")
"""
VALUE = "a-model-name-that-nobody-may-see"
READ = ("tallylock: note: SUPPORT_MODEL (eval.py, line 4) is read from the environment, and TallyLock does not record its value. If it "
        "chooses the version, put it into the command, and every value gets a record of its own. The command is part of every receipt, so "
        "never put a secret there. As in: env SUPPORT_MODEL=... {}\n")


def found(repo, *argv):
    return [(item["name"], item["path"], item["line"]) for item in environment.look(repo, list(argv))]


@pytest.mark.parametrize("line, name", [
    ('os.environ["A_MODEL"]', "A_MODEL"), ("os.environ['A_MODEL']", "A_MODEL"), ('environ.get("A_MODEL")', "A_MODEL"),
    ('os.environ.get(\n    "A_MODEL", "x")', "A_MODEL"), ('os.getenv("A_MODEL", "x")', "A_MODEL"), ('getenv("A_MODEL")', "A_MODEL"),
    ('os.environ.setdefault("A_MODEL", "x")', "A_MODEL"), ('if os.environ["A_MODEL"] == "x": pass', "A_MODEL"), ('os.getenv("llm_model")', "llm_model"),
    ('os.environ["A_MODEL"] = "x"', None), ('# os.environ["A_MODEL"]', None), ('x = 1  # os.getenv("A_MODEL")', None),
    ('os.environ[name]', None), ('mygetenv("A_MODEL")', None),
])
def test_what_reads_a_variable_in_python(tmp_path, line, name):
    (tmp_path/"eval.py").write_text(f"import os\n{line}\n")
    assert [item[0] for item in found(tmp_path, "python", "eval.py")] == ([name] if name else [])


@pytest.mark.parametrize("line, name", [
    ("const m = process.env.A_MODEL;", "A_MODEL"), ("const m = process.env['A_MODEL'] ?? 'x'", "A_MODEL"), ("process.env[`A_MODEL`]", "A_MODEL"),
    ("if (process.env.A_MODEL === 'x') {}", "A_MODEL"), ("process.env.A_MODEL = 'x'", None), ("process.env.A_MODEL_2 = 'x'", None), ("process.env['A_MODEL'] = 'x'", None),
    ("// process.env.A_MODEL", None), (" * process.env.A_MODEL", None), ("/* process.env.A_MODEL */", None), ("env.A_MODEL", None),
])
def test_what_reads_a_variable_in_javascript(tmp_path, line, name):
    for ending in ("js", "mjs", "ts", "tsx"):
        (tmp_path/f"eval.{ending}").write_text(f"{line}\n")
        assert [item[0] for item in found(tmp_path, "node", f"eval.{ending}")] == ([name] if name else [])
        (tmp_path/f"eval.{ending}").unlink()


@pytest.mark.parametrize("name, chooses", [
    ("MODEL", True), ("OPENAI_MODEL_NAME", True), ("LLM_PROVIDER", True), ("TEMPERATURE", True), ("SYSTEM_PROMPT", True), ("PROMPT_VARIANT", True),
    ("model", True), ("PATH", False), ("CI", False), ("OPENAI_BASE_URL", False), ("MODEL_API_KEY", False), ("PROVIDER_TOKEN", False),
    ("MODEL_SECRET", False), ("MODEL_PASSWORD", False), ("PROVIDER_CREDENTIALS", False), ("PROVIDER_AUTH", False), ("PROMPT_DB_PWD", False),
    ("PROMPTFOO_CACHE_ENABLED", False), ("PROMPTFOO_DISABLE_TELEMETRY", False), ("PROMPTFOO_MODEL", True),
])
def test_only_names_that_look_like_a_choice_and_not_like_a_secret(name, chooses):
    assert environment._chooses(name) == chooses


def test_which_files_are_looked_at(repo, monkeypatch):
    reads = "import os\nos.getenv({!r})\n"
    for name in ("tests/test_a.py", "tests/helper.py", "tests/deep/far.py", "src/app/__main__.py", "src/app/models.py", "src/one.py", "top.py", "notes.txt"):
        (repo/name).parent.mkdir(parents=True, exist_ok=True)
        (repo/name).write_text(reads.format(name.rpartition("/")[2].partition(".")[0].upper().strip("_") + "_MODEL"))

    def names(*argv):
        return [name.removesuffix("_MODEL") for name, *_ in found(repo, *argv)]
    # The file that is named comes first, then the code beside it. Nothing below or above.
    assert names("pytest", "tests/test_a.py::test_one") == ["TEST_A", "HELPER"] == names("inspect", "eval", "tests/test_a.py@task")
    assert names("pytest", "tests") == ["HELPER", "TEST_A"] == names("sh", "-c", "cd tests && pytest --file=test_a.py")[::-1]
    assert names("python", "-m", "src.app") == ["MAIN", "MODELS"] and names("python", "-m", "src.one") == ["ONE"]
    assert names("python", "notes.txt") == ["TOP"] and names("python", "missing.py") == [] == names("pytest") == names("pytest", ".")
    # Folders of tools and files outside the repository are not its code.
    (repo/"node_modules/x").mkdir(parents=True)
    (repo/"node_modules/x/run.js").write_text("process.env.X_MODEL")
    (repo.parent/"outside.py").write_text(reads.format("OUTSIDE_MODEL"))
    assert names("node", "node_modules/x/run.js") == [] == names("python", "../outside.py") == names("python", str(repo.parent/"outside.py"))
    # Large files, and more files than the limit, are left out.
    monkeypatch.setattr(environment, "BYTES", 10)
    assert names("pytest", "tests") == []
    monkeypatch.undo()
    monkeypatch.setattr(environment, "FILES", 1)
    assert names("pytest", "tests") == ["HELPER"]


def test_the_names_stand_in_the_order_of_the_file(repo):
    (repo/"eval.py").write_text('import os\nos.getenv("C_MODEL")\nos.environ["B_MODEL"]\nos.getenv("A_MODEL")\nos.getenv("C_MODEL")\n')
    assert found(repo, "python", "eval.py") == [("C_MODEL", "eval.py", 2), ("B_MODEL", "eval.py", 3), ("A_MODEL", "eval.py", 4)]


def test_the_config_that_promptfoo_finds_by_itself(repo):
    (repo/"promptfooconfig.yaml").write_text("providers:\n  - '{{env.A_MODEL}}'\n  - \"{{ env.B_MODEL }}\"\n# {{env.C_MODEL}}\n")
    (repo/"other.yaml").write_text("providers: ['{{env.D_MODEL}}']\n")
    assert found(repo, "promptfoo", "eval", "-o", "x.json") == [("A_MODEL", "promptfooconfig.yaml", 2), ("B_MODEL", "promptfooconfig.yaml", 3)]
    assert found(repo, "npx", "promptfoo", "eval", "-c", "other.yaml") == [("D_MODEL", "other.yaml", 1)] == found(repo, "promptfoo", "eval", "--config=other.yaml")
    assert found(repo, "python", "x.py") == []


def test_a_variable_that_the_command_sets_is_in_the_record_already(repo):
    (repo/"eval.py").write_text(EVAL)
    (repo/"run.sh").write_text("export SUPPORT_MODEL=small\npython eval.py\n")
    assert [item[0] for item in found(repo, "python", "eval.py")] == ["SUPPORT_MODEL"]
    for argv in (["env", "SUPPORT_MODEL=small", "python", "eval.py"], ["sh", "-c", "SUPPORT_MODEL=small python eval.py"], ["./run.sh"], ["sh", "run.sh"]):
        assert found(repo, *argv) == [], argv
    assert [item[0] for item in found(repo, "env", "OTHER=small", "python", "eval.py")] == ["SUPPORT_MODEL"]


def test_a_new_record_says_which_variables_it_does_not_see(repo, capsys, monkeypatch):
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    command = f"{sys.executable} eval.py"
    command = command if len(command) <= 100 else command[:97] + "..."
    monkeypatch.delenv("SUPPORT_MODEL", raising=False)
    code, out, err = run(capsys, "--", sys.executable, "eval.py")
    assert code == 0 and err == READ.format(command) and "SUPPORT_MODEL" not in out
    # Not again for the next runs, and again for the next record, set or not.
    assert run(capsys, "--", sys.executable, "eval.py")[2] == ""
    monkeypatch.setenv("SUPPORT_MODEL", VALUE)
    code, report, err = call(capsys, "run", "--new-record", "--no-anchor", "--no-tsa", "--json", "--", sys.executable, "eval.py")
    assert READ.format(command) in err and report["environment"] == [{"name": "SUPPORT_MODEL", "path": "eval.py", "line": 4, "changed_after": None}]


def test_two_values_in_one_record_are_noticed_and_never_shown(repo, capsys, monkeypatch):
    (repo/"eval.py").write_text(EVAL)
    commit("one")
    told = []

    def go(value, *options):
        monkeypatch.delenv("SUPPORT_MODEL", raising=False) if value is None else monkeypatch.setenv("SUPPORT_MODEL", value)
        code, out, err = run(capsys, *options, "--", sys.executable, "eval.py")
        assert code == 0
        told.extend((out, err))
        return out, err

    def scored():
        out = human(capsys, "score")[1]
        report = call(capsys, "score", "--json")[1]
        told.extend((out, json.dumps(report)))
        return out, report["environment"]
    go("small", "--repeat", "2")
    out, err = go("small")
    assert err == "" and "SUPPORT_MODEL" not in out and scored()[1] == [] and "SUPPORT_MODEL" not in scored()[0]
    out, err = go(VALUE)
    assert err.startswith("tallylock: warning: SUPPORT_MODEL is not what it was in run 3 of this record. If that makes another version, the score "
                          "of this record will mix versions. Press Ctrl-C to stop, and put the value into the command, so that every value gets a "
                          "record of its own. As in: env SUPPORT_MODEL=... ")
    after = ("SUPPORT_MODEL changed after run 3 of this record. If that made another version, the score mixes versions. Then put the value into the "
             "command, so that every value gets a record of its own, and record again. As in: env SUPPORT_MODEL=... ")
    assert after in out and after in scored()[0] and scored()[1] == [{"name": "SUPPORT_MODEL", "changed_after": 3}]
    # With the same value again there is no new change, but the record stays mixed. A variable that is not set any more is a change.
    out, err = go(VALUE)
    assert err == "" and after in out
    out, err = go(None)
    assert "SUPPORT_MODEL is not what it was in run 5 of this record." in err and after in out
    code, report, _ = call(capsys, "run", "--no-anchor", "--no-tsa", "--json", "--", sys.executable, "eval.py")
    assert report["environment"] == [{"name": "SUPPORT_MODEL", "path": "eval.py", "line": 4, "changed_after": 3}]
    [plan] = ledger.list_plans(repo)
    kept = [item["environment"]["SUPPORT_MODEL"] for item in local.runs(repo, plan, ledger._read(repo, plan)[0]).values()]
    assert len(set(kept[:3])) == 1 == len(set(kept[3:5])) and kept[0] != kept[3] and kept[5:] == [None, None]
    # A new record begins without a past.
    out, err = go("large", "--new-record")
    assert "is not what it was" not in err and "changed after" not in out
    assert VALUE not in "\n".join(told) and "large" not in "\n".join(told)
    data = [path.read_bytes() for path in (repo/".tallylock").rglob("*") if path.is_file()]
    assert data and not [item for item in data if VALUE.encode() in item]


def test_a_run_whose_environment_is_not_known_says_nothing():
    first, second = {"environment": {"A_MODEL": "1", "B_MODEL": None}}, {"environment": {"A_MODEL": "2", "B_MODEL": None}}
    assert environment.changed({1: first, 2: {"environment": None}, 3: {}, 4: {"environment": "x"}, 5: first}) == {}
    assert environment.changed({1: first, 2: {"environment": None}, 3: second, 4: first}) == {"A_MODEL": 1}
    assert environment.changed({}, {"A_MODEL": "1"}) == {} == environment.changed({1: {"environment": {}}}, {"A_MODEL": "1"})
    assert environment.changed({1: first, 2: second}, {"A_MODEL": "2", "B_MODEL": "3"}) == {"B_MODEL": 2}


def test_several_variables_are_named_with_their_places():
    found = [{"name": f"{letter}_MODEL", "path": "a file.py" if letter == "B" else "eval.py", "line": line} for line, letter in enumerate("ABCDE", 1)]
    argv = ["python", "eval.py", "{seed}"]
    assert environment.at_the_start(found[:2], argv).startswith(
        "A_MODEL (eval.py, line 1) and B_MODEL ('a file.py', line 2) are read from the environment, and TallyLock does not record their values. If one "
        "of them chooses the version, put it into the command")
    said = environment.at_the_start(found, argv)
    assert said.startswith("A_MODEL (eval.py, line 1), B_MODEL ('a file.py', line 2), C_MODEL (eval.py, line 3) and 2 more are read ")
    assert said.endswith(" As in: env A_MODEL=... python eval.py {seed}")
    assert environment.before({"A_MODEL": 5, "B_MODEL": 7}, argv).startswith(
        "A_MODEL (run 5) and B_MODEL (run 7) are not what they were in those runs of this record. If that makes another version, ")
    assert environment.after({"A_MODEL": 5, "B_MODEL": 7}, argv).startswith(
        "A_MODEL (after run 5) and B_MODEL (after run 7) changed within this record. If that made another version, ")
    assert environment.at_the_start([], argv) is environment.before({}, argv) is environment.after({}, argv) is None
    assert environment.after({"A_MODEL": 5}, ["python", "x" * 200]).endswith("x" * 90 + "...")


@pytest.mark.parametrize("age, said", [(timedelta(hours=24), False), (timedelta(hours=24, seconds=1), True), (timedelta(days=60), True), (-timedelta(days=2), False)])
def test_a_record_that_goes_on_after_more_than_a_day(repo, capsys, monkeypatch, age, said):
    """The code is the same, and the model behind an API may not be."""
    now = datetime(2026, 12, 23, 20, tzinfo=timezone.utc)
    monkeypatch.setattr(local, "now", lambda: now - age)
    script = ["--", sys.executable, "-c", "print('tallylock: score=0.5')"]
    assert run(capsys, "--repeat", "2", *script)[2] == ""
    monkeypatch.setattr(local, "now", lambda: now)
    day = (now - age).astimezone()
    err = run(capsys, *script)[2]
    assert err == ("" if not said else f"tallylock: note: This record has 2 runs already, the last one on {day.day} {day:%B %Y}. TallyLock adds to it, "
                   "because the commit, the tracked files and the command are the same. If the model or another service behind your eval has "
                   "changed since then, start a new record: with --new-record, or with a new commit.\n")
    # Now the last run is from today, and a new record has no past.
    assert run(capsys, *script)[2] == "" == run(capsys, "--new-record", *script)[2]


def test_without_a_kept_time_the_signed_one_counts(tmp_path, service, monkeypatch):
    project = Project(tmp_path, [SCORE] * 4)
    plan = project.plan()
    assert folder.from_before(project.repo, plan.plan_id) is None
    attempts(project, plan, 1, tsas=[service.url("good")])
    signed = ledger.verify_ledger(project.repo, plan.plan_id)["instant_timestamps"][0]["time"]
    later = local.when({"started_at": signed}) + timedelta(days=3)
    monkeypatch.setattr(local, "now", lambda: later)
    (project.repo/".tallylock/local"/f"{plan.plan_id}.json").unlink()
    assert folder.from_before(project.repo, plan.plan_id).startswith(f"This record has 1 run already, signed on {folder._day(signed)}. TallyLock adds")
    # A signature on an older run says nothing about the last one.
    project.run(plan)
    (project.repo/".tallylock/local"/f"{plan.plan_id}.json").unlink()
    assert folder.from_before(project.repo, plan.plan_id) is None


def test_the_day_is_that_of_the_computer(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE])
    monkeypatch.setattr(local, "now", lambda: datetime(2026, 12, 2, 20, tzinfo=timezone.utc))
    plan = project.plan()
    project.run(plan)
    monkeypatch.setattr(local, "now", lambda: datetime(2026, 12, 23, 20, tzinfo=timezone.utc))
    for zone, day in (("Asia/Tokyo", 3), ("America/New_York", 2)):
        monkeypatch.setenv("TZ", zone)
        time.tzset()
        assert f" 1 run already, on {day} December 2026. " in folder.from_before(project.repo, plan.plan_id)
    monkeypatch.undo()
    time.tzset()


def test_a_record_with_one_old_run(tmp_path, monkeypatch):
    project = Project(tmp_path, [SCORE] * 2)
    monkeypatch.setattr(local, "now", lambda: datetime(2026, 12, 2, 12, tzinfo=timezone.utc))
    plan = project.plan()
    project.run(plan)
    monkeypatch.setattr(local, "now", lambda: datetime(2027, 1, 5, 12, tzinfo=timezone.utc))
    assert folder.from_before(project.repo, plan.plan_id).startswith("This record has 1 run already, on 2 December 2026. TallyLock adds to it, because")
