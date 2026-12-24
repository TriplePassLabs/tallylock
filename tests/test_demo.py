"""F-5: the demo runs offline, touches nothing of the user's, keeps nothing, and its gate stops the regression."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

import pytest

from tallylock import cli, demo, filesystem, ledger
from tallylock.errors import TallyLockError


pytestmark = pytest.mark.skipif(shutil.which("git") is None, reason="worker image has no git binary")
HANG = 600  # Seconds. How fast the demo is depends on the machine; this only catches one that never ends.
SRC = Path(__file__).resolve().parents[1]/"src"
OFFLINE = """
import sys
def refuse(event, arguments):
    if event in ("socket.connect", "socket.getaddrinfo", "socket.sendto"):
        raise SystemExit("the demo used the network")
sys.addaudithook(refuse)
from tallylock.cli import main
raise SystemExit(main(sys.argv[1:]))
"""


def tree(root):
    return {str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest() if path.is_file() else None
            for path in sorted(root.rglob("*"))}


@pytest.fixture
def user(tmp_path):
    """A user in their own repository, inside a git hook, with a broken git setup and no identity."""
    home, repo, temporary = tmp_path/"home", tmp_path/"their repo", tmp_path/"tmp"
    for folder in (home, repo, temporary):
        folder.mkdir()
    subprocess.run(["git", "init", "-q", str(repo)], check=True, env={"PATH": os.environ["PATH"], "HOME": str(home)})
    (repo/"work.txt").write_text("unfinished")
    (home/".gitconfig").write_text("[commit]\n\tgpgsign = true\n[core]\n\thooksPath = /nonexistent\n[gpg]\n\tprogram = false\n")
    environment = {"PATH": os.environ["PATH"], "HOME": str(home), "TMPDIR": str(temporary), "PYTHONPATH": str(SRC),
                   "PYTHONDONTWRITEBYTECODE": "1", "GIT_DIR": str(repo/".git"), "GIT_WORK_TREE": str(repo),
                   "GIT_INDEX_FILE": str(repo/".git/index")}

    def play(*arguments, cwd=repo):
        return subprocess.run([sys.executable, "-c", OFFLINE, "demo", *arguments], cwd=cwd, env=environment,
                              capture_output=True, text=True, timeout=HANG)
    play.environment = environment
    return tmp_path, repo, play


def test_the_demo_plays_offline_and_leaves_no_trace(user):
    root, _, play = user
    before = tree(root)
    done = play("--human")
    assert done.returncode == 0, (done.stdout, done.stderr)
    assert done.stderr == "" and tree(root) == before
    text = done.stdout
    for part in ("$ tallylock run --repeat 5", "-- python3 eval.py", "$ tallylock score", "Real pass rate 91.0% ± 4.2 points",
                 '$ tallylock check "pass rate 0.910 mean ± 0.042 ', "every number matches", "- mean: claimed 0.950, recorded 0.910", "$ tallylock gate version-b.json", "passed, no clear change",
                 "$ tallylock gate version-c.json", "blocked, worse", "- dates-01", "gone now"):
        assert part in text, part
    # The line that is checked is the one that score printed last.
    report = json.loads(play().stdout)["steps"]
    assert [step["command"] for step in report[2:4]] == ["tallylock score", f'tallylock check "{report[2]["output"].splitlines()[-1]}"']
    # The harmless version really scores a little lower, and it comes first.
    assert "candidate 88.0%" in text and "baseline 91.0%" in text
    assert text.index("passed, no clear change") < text.index("blocked, worse")
    assert not re.search(r"\([12] more lines?\)", text)
    assert sys.executable not in text and "tallylock-demo-" not in text
    assert len(text.splitlines()) <= 105


def test_the_json_report_is_one_line_with_every_step(user):
    _, _, play = user
    done = play()
    assert done.returncode == 0 and done.stderr == "" and done.stdout.count("\n") == 1
    report = json.loads(done.stdout)
    assert report["format"] == demo.FORMAT and report["kept"] is None
    assert [step["code"] for step in report["steps"]] == [0, 0, 0, 0, 3, 0, 0, 0, 0, 0, 0, 3]
    assert report["steps"][-1]["command"].startswith("tallylock gate")


def test_keep_leaves_a_working_repository_and_refuses_a_used_folder(user):
    root, _, play = user
    done = play("--human", "--keep", str(root/"kept"))
    assert done.returncode == 0 and str(root/"kept") in done.stdout
    plans = ledger.list_plans(root/"kept")
    assert [ledger.verify_ledger(root/"kept", plan)["entries"] for plan in plans] == [5, 5, 5]
    log = subprocess.run(["git", "-C", str(root/"kept"), "log", "--format=%an %s"], capture_output=True, text=True)
    assert log.stdout.splitlines() == ["TallyLock demo Model C", "TallyLock demo Model B", "TallyLock demo Toy eval, model A"]
    before = tree(root)
    again = play("--json", "--keep", str(root/"kept"))
    assert again.returncode == 2 and "new or empty folder" in json.loads(again.stdout)["errors"][0]["message"]
    assert tree(root) == before


def test_a_later_version_can_be_compared_with_the_first(user):
    root, _, play = user
    play("--keep", str(root/"kept"))
    environment = {name: value for name, value in play.environment.items() if not name.startswith("GIT_")}
    environment["GIT_CONFIG_GLOBAL"] = os.devnull

    def tallylock(*arguments):
        return subprocess.run([sys.executable, "-c", OFFLINE, *arguments], cwd=root/"kept", env=environment,
                              capture_output=True, text=True, timeout=HANG)
    (root/"kept/model.json").write_text('{"version": "D"}\n')
    subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.invalid", "commit", "-qam", "Model D"],
                   cwd=root/"kept", env=environment, check=True)
    done = tallylock("run", "--json", "--repeat", "5", "--no-anchor", "--lock", "lock.json", "--import",
                     "cases-jsonl-v1:results.jsonl", "--", sys.executable, "eval.py")
    assert done.returncode == 0, done.stdout
    assert tallylock("export", ledger.list_plans(root/"kept")[-1][:8], "--format", "receipt", "--out", "version-d.json").returncode == 0
    gate = tallylock("gate", "version-d.json", "--baseline", "version-a.json", "--no-require-timestamp", "--json")
    assert "replayed" not in gate.stdout and json.loads(gate.stdout)["verdict"] == "pass", gate.stdout


def test_a_failed_demo_puts_everything_back(tmp_path, monkeypatch):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(demo.tempfile, "tempdir", None)
    monkeypatch.setattr(cli, "main", lambda argv: 5)
    before = os.getcwd(), dict(os.environ), sys.stdout, sys.stderr
    with pytest.raises(TallyLockError, match="The demo stopped"):
        demo.run()
    assert (os.getcwd(), dict(os.environ), sys.stdout, sys.stderr) == before
    assert filesystem.DURABLE and list(tmp_path.iterdir()) == []


def test_ctrl_c_in_a_step_stops_the_demo_as_an_interrupt(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr(demo.tempfile, "tempdir", None)
    real = cli._hub

    def hub(command, *rest):
        if command == "lock.new":
            raise KeyboardInterrupt
        return real(command, *rest)
    monkeypatch.setattr(cli, "_hub", hub)
    assert cli.main(["demo", "--json"]) == 130
    assert list(tmp_path.iterdir()) == [] and filesystem.DURABLE


def test_a_reader_that_stops_early_gets_no_traceback_and_nothing_is_left(user):
    root, repo, play = user
    before = tree(root)
    done = subprocess.run(["sh", "-c", '"$0" -c "$1" demo --human | head -3', sys.executable, OFFLINE], cwd=repo,
                          env=play.environment, capture_output=True, text=True, timeout=HANG)
    assert "Traceback" not in done.stderr and len(done.stdout.splitlines()) == 3 and tree(root) == before


def test_without_git_the_demo_says_what_it_needs(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("PATH", str(tmp_path))
    assert cli.main(["demo", "--json"]) == 2
    assert "Install git" in capsys.readouterr().out
