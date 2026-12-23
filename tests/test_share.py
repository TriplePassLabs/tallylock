"""0.3 Part 5: tallylock share, its link grammar and its badge."""
from base64 import b64decode
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from xml.etree import ElementTree

import pytest

from tallylock import cli, share
from test_first_day import repo  # noqa: F401  A real git repository, and the user in it.


FILES = Path(__file__).parent/"vectors"/"receipt-file"
GATE = Path(__file__).parent/"vectors"/"gate"
SHA = "0123456789abcdef0123456789abcdef01234567"
HERE = ["--github", "Some-Org/evals", "--commit", SHA, "--path", "receipts/a.tallylock.json"]
needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="git is not installed")


def run(capsys, *argv):
    code = cli.main(["share", *map(str, argv), "--json"])
    return code, json.loads(capsys.readouterr().out)


def valid(name="valid-full-plan"):
    return FILES/name/"receipt.tallylock.json"


def test_link_and_markdown(capsys):
    code, report = run(capsys, valid(), *HERE)
    assert code == 0 and report["format"] == "tallylock.share.v1"
    assert report["link"] == ("https://triplepasslabs.com/tallylock/verify/#gh=Some-Org/evals/" + SHA
                              + "/receipts/a.tallylock.json")
    assert report["markdown"].startswith("[TallyLock: ") and report["markdown"].endswith(f"]({report['link']})")
    assert report["badge"] is None


# The largest vectors take up to a minute each and are covered by the receipt tests.
@pytest.mark.parametrize("path", sorted(path for path in FILES.glob("*/expected.json")
                                        if not path.parent.name.startswith(("budget-", "claim-df-500"))),
                         ids=lambda path: path.parent.name)
def test_only_receipts_that_pass_are_shared(path, capsys):
    from tallylock import receipt
    file = path.parent/"receipt.tallylock.json"
    if not file.is_file():
        pytest.skip("no receipt file in this vector")
    report = receipt.verify_data(file.read_bytes(), check_proofs=True)
    good = report["code"] == 0 and report["claim"]["state"] in ("match", "no_claim")
    code, out = run(capsys, file, *HERE)
    assert (code == 0) == good
    if not good:
        assert "link" not in out


def test_a_receipt_with_a_damaged_timestamp_is_not_shared(tmp_path, capsys):
    data = (Path(__file__).parents[1]/"web"/"verify"/"sample.tallylock.json").read_text()
    file, doc = tmp_path/"damaged.tallylock.json", json.loads(data)
    file.write_text(data)
    assert run(capsys, file, *HERE)[0] == 0
    doc["heads"][0]["tsr"][0] = "AAAA"
    file.write_text(json.dumps(doc))
    code, out = run(capsys, file, *HERE)
    assert code == 3 and "link" not in out and "does not pass its own check" in out["errors"][0]["message"]


@pytest.mark.parametrize("option, value", [
    ("--github", "owner"), ("--github", "a/b/c"), ("--github", "-a/b"), ("--github", "a/.."), ("--github", "a b/c"),
    ("--github", "a/b#x"), ("--github", "é/b"), ("--commit", "main"), ("--commit", SHA[:12]), ("--commit", SHA.upper()),
    ("--commit", SHA + "\n"), ("--path", "../a.json"), ("--path", "a/../b.json"), ("--path", "/a.json"),
    ("--path", "a//b.json"), ("--path", "a%2fb.json"), ("--path", "a b.json"), ("--path", "a.txt"),
    ("--path", "a?x=.json"), ("--path", "a#.json"), ("--path", "\"><img>.json"), ("--path", "a/" * 16 + "b.json"),
    ("--path", "a" * 396 + ".json"), ("--path", "a.json\n")])
def test_parts_that_cannot_be_in_a_link(option, value, capsys):
    argv = list(HERE)
    argv[argv.index(option) + 1] = value
    code, _ = run(capsys, valid(), *argv)
    assert code == 2


def test_badge_is_plain_and_safe(tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    code, report = run(capsys, valid(), *HERE, "--badge", "badge.svg")
    assert code == 0
    data = (tmp_path/"badge.svg").read_text("utf-8")
    root = ElementTree.fromstring(data)
    names = {element.tag.split("}")[1] for element in root.iter()}
    assert names == {"svg", "title", "rect", "path", "g", "text"}
    assert not re.search(r"script|href|on[a-z]+=|url\(|style=", data)
    assert report["text"] in data and report["markdown"].startswith("[![TallyLock: ")
    assert "](badge.svg)](https://triplepasslabs.com/" in report["markdown"]


@pytest.mark.parametrize("bad", ["badge.png", "a b.svg", "x).svg", "a\n.svg"])
def test_badge_path_rule(bad, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert run(capsys, valid(), *HERE, "--badge", bad)[0] == 2
    assert list(tmp_path.iterdir()) == []


def test_badge_text_counts_failures_and_names_the_claim():
    def text(name):
        from tallylock import receipt
        data = valid(name).read_bytes()
        return share._runs(receipt.verify_data(data), receipt._inspect(data)[1]["doc"]["claim"])[0]
    assert re.fullmatch(r"score \d\.\d{3}( ± \d\.\d{3})? · \d+ runs?(, \d+ failed)?", text("valid-full-plan"))
    assert "failed" in text("valid-failed-attempt")
    assert text("valid-all-unscored").endswith("recorded")
    data = next(GATE.glob("pass-equal/candidate*")).read_bytes()
    from tallylock import receipt
    shown = share._runs(receipt.verify_data(data), receipt._inspect(data)[1]["doc"]["claim"])[0]
    assert shown.startswith("pass rate ")


def git(folder, *args):
    return subprocess.run(["git", "-c", "user.name=a", "-c", "user.email=a@example.com", *args], cwd=folder, check=True,
                          capture_output=True, text=True).stdout.strip()


@needs_git
@pytest.mark.parametrize("remote", ["https://github.com/Some-Org/evals.git", "git@github.com:Some-Org/evals.git",
                                    "ssh://git@github.com/Some-Org/evals", "https://github.com/Some-Org/evals/"])
def test_parts_come_from_git(remote, tmp_path, capsys):
    git(tmp_path, "init", "-q")
    git(tmp_path, "remote", "add", "origin", remote)
    file = tmp_path/"receipts"/"a.tallylock.json"
    file.parent.mkdir()
    file.write_bytes(valid().read_bytes())
    assert run(capsys, file)[0] == 2
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "one")
    commit = git(tmp_path, "rev-parse", "HEAD")
    (tmp_path/"other").write_text("x")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "two")
    code, report = run(capsys, file)
    assert code == 0
    assert report["link"].endswith(f"#gh=Some-Org/evals/{commit}/receipts/a.tallylock.json")
    file.write_bytes(valid("valid-failed-attempt").read_bytes())
    assert run(capsys, file)[0] == 2


@needs_git
def test_other_hosts_need_the_option(tmp_path, capsys):
    git(tmp_path, "init", "-q")
    git(tmp_path, "remote", "add", "origin", "https://github.com.evil.example/Some-Org/evals")
    file = tmp_path/"a.json"
    file.write_bytes(valid().read_bytes())
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-qm", "one")
    assert run(capsys, file)[0] == 2
    assert run(capsys, file, "--github", "Some-Org/evals")[0] == 0


def test_outside_git_needs_every_part(tmp_path, capsys):
    file = tmp_path/"a.json"
    file.write_bytes(valid().read_bytes())
    code, _ = run(capsys, file, "--github", "a/b")
    assert code == 2


WRITES_EVERYTHING = """
import json, os
print("PRINTED")
os.makedirs("out", exist_ok=True)
open("out/NAME-OF-OUTPUT.txt", "w").write("INSIDE-OUTPUT")
json.dump({"numerator": 1, "denominator": 2}, open("half.json", "w"))
with open("NAME-OF-RESULTS.jsonl", "w") as file:
    for name in json.load(open("names.json")):
        file.write(json.dumps({"case": name, "pass": True, "metadata": {"answer": "INSIDE-RESULTS"}}) + chr(10))
"""
# What the eval above and the user's own files hold. A receipt file without outputs has none of it.
INSIDE = ("PRINTED", "INSIDE-OUTPUT", "INSIDE-RESULTS", "INSIDE-CONFIG", "INSIDE-DATASET")


@pytest.fixture
def exported(repo, capsys):
    """Records one run and exports it: the text of the file, and what export says about it."""
    from test_cli_tally import call
    (repo/"eval.py").write_text(WRITES_EVERYTHING)

    def export(name, *options, cases=None, run=()):
        (repo/"names.json").write_text(json.dumps(cases or ["x"]))
        if cases:
            subprocess.run([sys.executable, "eval.py"], check=True, capture_output=True)
            assert call(capsys, "lock", "new", "--json", "--profile", "cases-jsonl-v1", "--cases-from", "NAME-OF-RESULTS.jsonl", "--name",
                        "SET-NAME", "--out", f"{name}.lock")[0] == 0
            run = [*run, "--lock", f"{name}.lock", "--import", "cases-jsonl-v1:NAME-OF-RESULTS.jsonl"]
        code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", *run, "--", sys.executable, "eval.py", "IN-COMMAND")
        assert code == 0 and report["outcome"] == "completed", report
        code, said, _ = call(capsys, "export", "--json", report["plan_id"], "--format", "receipt", "--out", f"{name}.json", *options)
        assert code == 0
        return (repo/f"{name}.json").read_text("utf-8"), said["note"]
    return export


def test_export_says_what_a_reader_of_the_file_can_read(repo, exported):
    """A word of the sentence covers each text that stands in the file, and what the sentence rules out is not there."""
    from tallylock import ledger
    text, note = exported("lock", cases=["CASE-B", "CASE-A"])
    assert note == ("Whoever has this file can read the lock with the names of its 2 cases (such as CASE-A), every result, the command, "
                    "the commit, the duration and exit code of each run, the names of your files and the title. Not in it: what the eval "
                    "printed, and the files themselves.")
    head = subprocess.run(["git", "rev-parse", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
    assert all(word in text for word in ("CASE-A", "CASE-B", "SET-NAME", "IN-COMMAND", "NAME-OF-RESULTS.jsonl", head, "duration_ms", "exit_code"))
    assert [word for word in INSIDE if word in text] == []

    (repo/"NAME-OF-CONFIG.yaml").write_text("INSIDE-CONFIG")
    (repo/"NAME-OF-DATASET.jsonl").write_text("INSIDE-DATASET")
    (repo/"setup.json").write_text(json.dumps({"format": ledger.SETUP_FORMAT, "notes": "SETUP-NOTES"}))
    text, note = exported("score", "--label-title", "TITLE", "--label-submitted-by", "SUBMITTER", "--label-link", "https://example.com/x",
                          run=["--score-file", "half.json", "--config", "NAME-OF-CONFIG.yaml", "--setup", "setup.json", "--dataset",
                               "NAME-OF-DATASET.jsonl", "--outputs", "out"])
    assert note == ("Whoever has this file can read every result, the command, the commit, the duration and exit code of each run, the names "
                    "of your files, the setup, the title, the submitter and the links. Not in it: what the eval printed, and the files "
                    "themselves.")
    assert all(word in text for word in ("IN-COMMAND", "NAME-OF-CONFIG.yaml", "NAME-OF-DATASET.jsonl", "NAME-OF-OUTPUT.txt", "SETUP-NOTES",
                                         "TITLE", "SUBMITTER", "https://example.com/x"))
    assert [word for word in INSIDE if word in text] == []


@pytest.mark.parametrize("options, listed", [
    ([], " and the title"), (["--outputs", "out"], ", the names of your files and the title"),
    (["--config", "names.json"], ", the names of your files and the title"), (["--dataset", "names.json"], ", the setup and the title")])
def test_each_part_is_named_only_when_the_file_has_it(exported, options, listed):
    note = exported("plan", run=options)[1]
    files = ", and the files themselves" if "your files" in listed else ""
    assert note == ("Whoever has this file can read every result, the command, the commit, the duration and exit code of each run"
                    f"{listed}. Not in it: what the eval printed{files}.")


def test_a_receipt_with_the_outputs_says_that_they_are_in_it(exported):
    text, note = exported("whole", "--with-outputs", cases=['{"question":"I forgot my password"}'])
    assert note == ("Whoever has this file can read the lock with the name of its case ('{\"question\":\"I forgot my password\"}'), every "
                    "result, the command, the commit, the duration and exit code of each run, the title and every output file, with all that "
                    "the eval printed and the whole results file of your eval. Read them before you publish.")
    outputs = json.loads(text)["attempts"][0]["outputs"]
    assert b64decode(outputs["stdout.log"]) == b"PRINTED\n" and b"INSIDE-RESULTS" in b64decode(outputs["import/1-export.json"])
    # The names of config files are in it, and their text is not.
    text, note = exported("config", "--with-outputs", run=["--config", "names.json"])
    assert ", the names of your files, the title and every output file, with all that the eval printed. Read" in note and "names.json" in text


def test_the_metrics_of_deepeval_are_named_when_the_file_has_them(repo, capsys):
    """Their names and thresholds stand in the results of deepeval-test-run-v2, and nowhere in those of the other profiles."""
    from test_cli_tally import call
    metric = {"name": "NAME-OF-METRIC", "threshold": 0.625, "score": 1, "success": True}
    (repo/"eval.py").write_text("import shutil, sys\nshutil.copyfile(sys.argv[1], 'results.json')\n")
    for name, metrics in (("with", [metric]), ("without", [])):
        (repo/f"{name}.json").write_text(json.dumps({"testCases": [{"name": "CASE-A", "success": True, "metricsData": metrics}]}))
    (repo/"rule.json").write_text('{"conditions": [{"name": "NAME-OF-METRIC", "source": "any", "test": ">=", "value": "1"}]}')

    def note(profile, name, *rule):
        lock = f"{profile}-{name}.lock"
        assert call(capsys, "lock", "new", "--json", "--profile", profile, "--cases-from", "with.json", "--name", "s", *rule, "--out", lock)[0] == 0
        code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", "--lock", lock, "--import",
                               f"{profile}:results.json", "--", sys.executable, "eval.py", f"{name}.json")
        assert (code, report["outcome"]) == (0, "completed")
        code, said, _ = call(capsys, "export", "--json", report["plan_id"], "--format", "receipt", "--out", f"{profile}-{name}.json")
        assert code == 0
        results = json.loads((repo/f"{profile}-{name}.json").read_text("utf-8"))["attempts"][0]["score_artifact"]
        return said["note"].partition("every result, ")[2].partition("the command, ")[0], b"0.625" in b64decode(results)
    assert note("deepeval-test-run-v2", "with") == ("the names and thresholds of your DeepEval metrics, ", True)
    assert note("deepeval-test-run-v2", "without") == ("", False)
    assert note("deepeval-test-run-v1", "with", "--pass-rule", "rule.json") == ("", False)


def test_the_name_that_is_shown_is_not_a_digest(exported):
    """promptfoo's long names are digests. Beside them stood a question, and the sentence showed the digest."""
    digests = [f"sha256-{n:032x}" for n in range(3)]
    assert "with the names of its 4 cases (such as '{\"question\":\"x\"}')" in exported("one", cases=[*digests, '{"question":"x"}'])[1]
    assert f"with the names of its 3 cases (such as {digests[0]})" in exported("all", cases=digests)[1]


ROOM = ("This plan allows {} runs, so nobody can tell from the file whether runs after {} were left out: for a result that you publish, let the "
        "plan allow exactly the runs that you make, as in tallylock run --repeat 5 --max-attempts 5 -- YOUR EVAL")


@pytest.mark.parametrize("options, said", [
    ([], ROOM.format(100, "this one")), (["--repeat", "2"], ROOM.format(100, "these 2")),
    (["--repeat", "2", "--max-attempts", "3"], ROOM.format(3, "these 2")), (["--repeat", "2", "--max-attempts", "2"], None),
    (["--max-attempts", "1"], None)])
def test_export_says_what_a_file_with_room_for_more_runs_cannot_show(repo, capsys, options, said):
    """The last two runs, the worst ones, were cut from a receipt, and only the number that the plan allows told of it."""
    from test_cli_tally import call
    (repo/"eval.py").write_text("print('tallylock: score=0.5')")
    code, report, _ = call(capsys, "run", "--json", "--no-anchor", "--no-tsa", *options, "--", sys.executable, "eval.py")
    argv = ["export", report["plan_id"], "--format", "receipt", "--out"]
    code, exported, _ = call(capsys, *argv, "plan.json", "--json")
    assert (code, exported["missing_runs_note"]) == (0, said)
    assert cli.main([*argv, "again.json", "--human"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[2:] == [exported["note"], *([said] if said else [])]
    # The advice does what it says: such a file shows that nothing is missing.
    if said is None:
        assert cli.main(["verify", "plan.json", "--human"]) == 0
        assert " of this record " in capsys.readouterr().out.splitlines()[0]


def test_share_says_what_a_file_with_room_for_more_runs_cannot_show(capsys):
    sample = Path(__file__).parents[1]/"web"/"verify"/"sample.tallylock.json"
    for file, said in ((sample, ROOM.format(100, "these 5")), (valid(), None)):
        code, report = run(capsys, file, *HERE)
        assert (code, report["missing_runs_note"], report["baseline"]) == (0, said, None)
        assert cli.main(["share", str(file), *HERE, "--human"]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert lines[-3:] == [report["readable"], said, report["note"]] if said else lines[-2:] == [report["readable"], report["note"]]


def test_share_says_it_too(capsys):
    file = next(GATE.glob("pass-equal/candidate*"))
    code, report = run(capsys, file, *HERE)
    assert code == 0 and re.match(r"Whoever has the link can read the lock with the names of its \d+ cases \(such as [\w-]+\), every result, ",
                                  report["readable"])
    assert cli.main(["share", str(file), *HERE, "--human"]) == 0
    assert report["readable"] in capsys.readouterr().out.splitlines()


@pytest.fixture
def pair(tmp_path, capsys):
    """Commits the two receipt files of a gate vector, each in a commit of its own, and shares them as one comparison."""
    git(tmp_path, "init", "-q")
    git(tmp_path, "remote", "add", "origin", "https://github.com/Some-Org/evals.git")
    commits = []

    def put(name, data):
        (tmp_path/name).write_bytes(data)
        git(tmp_path, "add", name)
        git(tmp_path, "commit", "-qm", name)
        commits.append(git(tmp_path, "rev-parse", "HEAD"))
        return tmp_path/name

    def share_pair(vector, *options, commit=("old.json", "new.json")):
        for name, side in (("old.json", "baseline"), ("new.json", "candidate")):
            data = (GATE/vector/f"{side}.tallylock.json").read_bytes()
            if name in commit:
                put(name, data)
            else:
                (tmp_path/name).write_bytes(data)
        return run(capsys, tmp_path/"new.json", "--baseline", tmp_path/"old.json", *options)
    share_pair.folder, share_pair.commits, share_pair.put = tmp_path, commits, put
    return share_pair


@needs_git
def test_a_link_for_two_versions_opens_their_comparison(pair, capsys):
    code, report = pair("pass-better")
    old, new = pair.commits
    assert code == 0 and report["format"] == "tallylock.share.v1"
    # The form that web/verify/share.js reads: the new file first, and nothing encoded.
    assert report["link"] == ("https://triplepasslabs.com/tallylock/verify/"
                              f"#gh=Some-Org/evals/{new}/new.json&base=Some-Org/evals/{old}/old.json")
    alone = {name: run(capsys, pair.folder/f"{name}.json")[1] for name in ("old", "new")}
    assert alone["old"]["text"] != alone["new"]["text"] and alone["new"]["baseline"] is None
    assert report["markdown"] == (f"[TallyLock: {alone['old']['text']} before, {alone['new']['text']} now. Open the link to compare them.]"
                                  f"({report['link']})")
    assert {name: report[name] for name in ("text", "plan_id", "file_sha256", "readable", "missing_runs_note", "badge")} == {
        name: alone["new"][name] for name in ("text", "plan_id", "file_sha256", "readable", "missing_runs_note", "badge")}
    assert report["baseline"] == {name: alone["old"][name] for name in ("text", "plan_id", "file_sha256", "readable", "missing_runs_note")}
    # One repository for both, where it is not the origin of this one.
    git(pair.folder, "remote", "set-url", "origin", "https://example.com/x.git")
    assert run(capsys, pair.folder/"new.json", "--baseline", pair.folder/"old.json")[0] == 2
    code, report = run(capsys, pair.folder/"new.json", "--baseline", pair.folder/"old.json", "--github", "a/b")
    assert code == 0 and report["link"].endswith(f"#gh=a/b/{new}/new.json&base=a/b/{old}/old.json")


@needs_git
def test_a_comparison_says_what_others_can_read_in_both_files(pair, capsys, exported, repo):
    def lines(*argv):
        assert cli.main(["share", *map(str, argv), "--human"]) == 0
        return capsys.readouterr().out.splitlines()
    pair("pass-better")
    said = lines(pair.folder/"new.json", "--baseline", pair.folder/"old.json")
    assert said[4:] == ["The link works once both files are on GitHub in a public repository.",
                        run(capsys, pair.folder/"new.json")[1]["readable"], "The same is true of the baseline.",
                        ROOM.format(3, "these 2"), "The link loads both receipt files from GitHub, recomputes the numbers and compares them in the reader's browser. It does "
                        "not show that the evals ran honestly."]
    # The baseline holds everything that the eval printed, and the new file does not.
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/Some-Org/evals"], cwd=repo, check=True)
    names = ["CASE-A", "CASE-B"]
    exported("before", "--with-outputs", cases=names)
    exported("after", cases=names, run=["--config", "eval.py"])
    exported("closed", cases=names, run=["--config", "eval.py", "--max-attempts", "1"])
    git(repo, "add", "before.json", "after.json", "closed.json")
    git(repo, "commit", "-qm", "Receipts")
    # The advice for a file with room for more runs stands once, and says when it is only about the baseline.
    room = ROOM.format(100, "this one")
    assert lines("after.json", "--baseline", "closed.json")[-2] == room and lines("closed.json", "--baseline", "after.json")[-2] == (
        f"In the baseline: {room}")
    said = lines("after.json", "--baseline", "before.json")
    assert said[-2] == room and "\n".join(said).count("--max-attempts") == 1
    assert said[5].startswith("Whoever has the link can read the lock with") and "what the eval printed, and the files themselves" in said[5]
    assert said[6].startswith("In the baseline: Whoever has the link can read the lock with") and "with all that the eval printed and the whole results file" in said[6]


@needs_git
def test_two_files_the_wrong_way_round_are_noticed(repo, exported, capsys, monkeypatch):
    """The link said "before" for the new version and "now" for the old one. The commits of the two plans tell which came first."""
    subprocess.run(["git", "remote", "add", "origin", "https://github.com/Some-Org/evals"], cwd=repo, check=True)
    names, heads = ["CASE-A", "CASE-B"], []
    for name in ("v1", "v2", "v3"):
        if heads:
            git(repo, "commit", "-q", "--allow-empty", "-m", name)
        heads.append(git(repo, "rev-parse", "HEAD"))
        exported(name, cases=names, run=["--config", "names.json"])
        # A plan of the same commit, with a change that nobody committed.
        if name != "v2":
            (repo/"evals"/"mine.py").write_text("changed")
            exported(f"{name}-dirty", cases=names)
            git(repo, "checkout", "evals/mine.py")
    git(repo, "add", "v1.json", "v2.json", "v3.json", "v1-dirty.json", "v3-dirty.json")
    git(repo, "commit", "-qm", "Receipts")

    def order(new, old):
        code, report = run(capsys, f"{new}.json", "--baseline", f"{old}.json")
        assert code == 0
        assert cli.main(["share", f"{new}.json", "--baseline", f"{old}.json", "--human"]) == 0
        assert capsys.readouterr().out.splitlines()[0] == (report["order"] or "Share link:")
        return report["order"]
    assert order("v2", "v1") is order("v3", "v1") is order("v3", "v3-dirty") is order("v3-dirty", "v3") is None
    # Of changes that are in no commit git knows nothing. To compare fairly after a new test case, people put the old prompt back
    # into the newest commit and record that: then the new version stands at the older commit, and it is no mistake.
    assert order("v1", "v3-dirty") is order("v1-dirty", "v3") is order("v1-dirty", "v3-dirty") is None
    assert order("v1", "v3") == (
        f"The new receipt was recorded at commit {heads[0][:8]}, which comes before commit {heads[2][:8]} of the baseline. If the two files are "
        "the wrong way round, swap them: tallylock share v3.json --baseline v1.json")
    assert order("v2", "v3").startswith(f"The new receipt was recorded at commit {heads[1][:8]}, which comes before commit {heads[2][:8]} ")
    # One file alone has no order. In another folder, the command is as it can be typed there.
    assert run(capsys, "v1.json")[1]["order"] is None
    monkeypatch.chdir(repo/"evals")
    assert order("../v1", "../v3").endswith(" tallylock share ../v3.json --baseline ../v1.json")


@needs_git
def test_the_order_is_only_told_by_commits_that_this_repository_has(pair, capsys):
    """Receipts of another repository, or a file whose commit is no commit at all."""
    code, report = pair("pass-better")
    assert code == 0 and report["order"] is None

    def before(first, second, **more):
        clean = {"diff_sha256": hashlib.sha256(b"").hexdigest()}
        return share.comes_before(pair.folder, {"head": first, **clean}, {"head": second, **clean, **more})
    for head in ("--output=x", "HEAD", "a" * 40, "", None, 7):
        assert before(head, pair.commits[1]) is before(pair.commits[0], head) is False
    assert before(*pair.commits) and not before(*reversed(pair.commits))
    assert not before(pair.commits[0], pair.commits[0]) and not (pair.folder/"x").exists()
    # A plan that says nothing of its tree is not taken for a clean one.
    assert not before(*pair.commits, diff_sha256=None) and not share.comes_before(pair.folder, *({"head": commit} for commit in pair.commits))


@needs_git
@pytest.mark.parametrize("vector, code, words", [
    ("lock-changed-blocks", 3, "the two receipt files were built from different locks"),
    ("baseline-0.2.0a2-no-lock", 3, "a receipt file has no lock"),
    ("same-plan-forked", 3, "both files hold the same plan, and the baseline's ledger is not an earlier copy of the candidate's"),
    ("baseline-tampered", 3, "the baseline does not pass its own check"),
    ("candidate-tampered", 3, "the new receipt file does not pass its own check")])
def test_two_files_that_the_page_cannot_compare_get_no_link(pair, vector, code, words):
    got, report = pair(vector)
    said = report["errors"][0]["message"]
    assert got == code and "link" not in report and words in said
    assert ("the page cannot compare these two" in said) == ("tallylock gate NEW.json --baseline OLD.json" in said) == ("tampered" not in vector)


@needs_git
def test_the_older_file_is_the_baseline(pair, capsys):
    """Later runs of the same plan can be compared with the earlier ones, and not the other way round."""
    code, report = pair("same-plan-longer-ledger")
    assert code == 0 and report["link"].count("/new.json&base=") == 1
    code, report = run(capsys, pair.folder/"old.json", "--baseline", pair.folder/"new.json")
    assert code == 3 and "is not an earlier copy" in report["errors"][0]["message"]


@needs_git
@pytest.mark.parametrize("commit, words", [
    (["new.json"], "commit the baseline first: a share link names the commit that holds it"),
    (["old.json"], "commit the new receipt file first: a share link names the commit that holds it")])
def test_both_files_of_a_comparison_are_in_a_commit(pair, commit, words, capsys):
    code, report = pair("pass-better", commit=commit)
    assert code == 2 and report["errors"][0]["message"] == words
    # One that was changed after its commit.
    name = ({"old.json", "new.json"} - set(commit)).pop()
    pair.put(name, b"{}")
    side = "baseline" if name == "old.json" else "candidate"
    (pair.folder/name).write_bytes((GATE/"pass-better"/f"{side}.tallylock.json").read_bytes())
    code, report = run(capsys, pair.folder/"new.json", "--baseline", pair.folder/"old.json")
    who = "the baseline" if name == "old.json" else "the new receipt file"
    assert code == 2 and report["errors"][0]["message"] == f"{who} differs from the one in that commit. Commit it first"


def test_a_comparison_outside_of_git_gets_no_advice_that_does_not_work(tmp_path, capsys):
    for name, side in (("old.json", "baseline"), ("new.json", "candidate")):
        (tmp_path/name).write_bytes((GATE/"pass-better"/f"{side}.tallylock.json").read_bytes())
    code, report = run(capsys, tmp_path/"new.json", "--baseline", tmp_path/"old.json", "--github", "a/b")
    said = report["errors"][0]["message"]
    assert code == 2 and "is not in a git repository" in said and "--commit" not in said


@pytest.mark.parametrize("options", [["--commit", SHA], ["--path", "a.json"], ["--badge", "badge.svg"]])
def test_options_for_one_receipt_do_not_go_with_two(options, tmp_path, capsys, monkeypatch):
    monkeypatch.chdir(tmp_path)
    new, old = (GATE/"pass-better"/f"{side}.tallylock.json" for side in ("candidate", "baseline"))
    code, report = run(capsys, new, "--baseline", old, *options)
    assert code == 2 and "--commit, --path and --badge are for one receipt" in report["errors"][0]["message"]
    assert list(tmp_path.iterdir()) == []


@needs_git
def test_a_receipt_is_not_compared_with_itself(pair, capsys):
    pair("pass-better")
    code, report = run(capsys, pair.folder/"new.json", "--baseline", pair.folder/"new.json")
    assert code == 2 and report["errors"][0]["message"] == "the baseline is the same receipt. Give the file of the older version"


def test_human_output(capsys):
    assert cli.main(["share", str(valid()), *HERE, "--human"]) == 0
    out = capsys.readouterr().out
    assert "Share link:" in out and "once that commit is on GitHub" in out and "only a picture" in out


def test_the_badge_is_information_and_can_be_read():
    """It was green, and a reader took a score of 0.246 for passed. White text needs 4.5 to 1 on each colour behind it."""
    def light(color):
        parts = [int(color[at:at + 2], 16) / 255 for at in (1, 3, 5)]
        return sum(weight * (part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4)
                   for weight, part in zip((0.2126, 0.7152, 0.0722), parts))
    picture = ElementTree.fromstring(share.badge("score 0.246 · 5 runs", "alt"))
    behind = [item.get("fill") for item in picture if item.tag.endswith(("rect", "path"))]
    assert len(behind) == 2 and picture.find("{http://www.w3.org/2000/svg}g").get("fill") == "#fff"
    assert all(1.05 / (light(color) + 0.05) >= 4.5 for color in behind)
    red, green, blue = (int(behind[1][at:at + 2], 16) for at in (1, 3, 5))
    assert blue > 1.5 * green > 1.5 * red


def test_the_badge_in_the_readme_is_what_share_writes(tmp_path, capsys):
    """The README's own badge and link are those of the sample receipt, as anybody would make them."""
    root = Path(__file__).resolve().parents[1]
    shown, picture, link = re.search(r"\[!\[([^\]]+)\]\((https://raw[^)]+/docs/images/receipt-badge\.svg)\)\]\(([^)]+)\)",
                                     (root/"README.md").read_text(encoding="utf-8")).groups()
    commit = re.fullmatch(r".*#gh=TriplePassLabs/tallylock/([0-9a-f]{40})/web/verify/sample\.tallylock\.json", link)[1]
    code, report = run(capsys, root/"web"/"verify"/"sample.tallylock.json", "--github", "TriplePassLabs/tallylock", "--commit",
                       commit, "--path", "web/verify/sample.tallylock.json", "--badge", tmp_path/"badge.svg")
    assert code == 0 and report["link"] == link and report["markdown"].startswith(f"[![{shown}](")
    assert (tmp_path/"badge.svg").read_bytes() == (root/"docs"/"images"/"receipt-badge.svg").read_bytes()
