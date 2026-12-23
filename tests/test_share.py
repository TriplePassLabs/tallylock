"""0.3 Part 5: tallylock share, its link grammar and its badge."""
from base64 import b64decode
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
                    "the names of your files and the title. Not in it: what the eval printed, and the files themselves.")
    assert all(word in text for word in ("CASE-A", "CASE-B", "SET-NAME", "IN-COMMAND", "NAME-OF-RESULTS.jsonl"))
    assert [word for word in INSIDE if word in text] == []

    (repo/"NAME-OF-CONFIG.yaml").write_text("INSIDE-CONFIG")
    (repo/"NAME-OF-DATASET.jsonl").write_text("INSIDE-DATASET")
    (repo/"setup.json").write_text(json.dumps({"format": ledger.SETUP_FORMAT, "notes": "SETUP-NOTES"}))
    text, note = exported("score", "--label-title", "TITLE", "--label-submitted-by", "SUBMITTER", "--label-link", "https://example.com/x",
                          run=["--score-file", "half.json", "--config", "NAME-OF-CONFIG.yaml", "--setup", "setup.json", "--dataset",
                               "NAME-OF-DATASET.jsonl", "--outputs", "out"])
    assert note == ("Whoever has this file can read every result, the command, the names of your files, the setup, the title, the submitter "
                    "and the links. Not in it: what the eval printed, and the files themselves.")
    assert all(word in text for word in ("IN-COMMAND", "NAME-OF-CONFIG.yaml", "NAME-OF-DATASET.jsonl", "NAME-OF-OUTPUT.txt", "SETUP-NOTES",
                                         "TITLE", "SUBMITTER", "https://example.com/x"))
    assert [word for word in INSIDE if word in text] == []


@pytest.mark.parametrize("options, listed", [
    ([], "every result, the command and the title"), (["--outputs", "out"], "every result, the command, the names of your files and the title"),
    (["--config", "names.json"], "every result, the command, the names of your files and the title"),
    (["--dataset", "names.json"], "every result, the command, the setup and the title")])
def test_each_part_is_named_only_when_the_file_has_it(exported, options, listed):
    note = exported("plan", run=options)[1]
    files = ", and the files themselves" if "your files" in listed else ""
    assert note == f"Whoever has this file can read {listed}. Not in it: what the eval printed{files}."


def test_a_receipt_with_the_outputs_says_that_they_are_in_it(exported):
    text, note = exported("whole", "--with-outputs", cases=['{"question":"I forgot my password"}'])
    assert note == ("Whoever has this file can read the lock with the name of its case ('{\"question\":\"I forgot my password\"}'), every "
                    "result, the command, the title and every output file, with all that the eval printed. Read them before you publish.")
    outputs = json.loads(text)["attempts"][0]["outputs"]
    assert b64decode(outputs["stdout.log"]) == b"PRINTED\n" and b"INSIDE-RESULTS" in b64decode(outputs["import/1-export.json"])
    # The names of config files are in it, and their text is not.
    text, note = exported("config", "--with-outputs", run=["--config", "names.json"])
    assert "the command, the names of your files, the title and every output file" in note and "names.json" in text


def test_share_says_it_too(capsys):
    file = next(GATE.glob("pass-equal/candidate*"))
    code, report = run(capsys, file, *HERE)
    assert code == 0 and re.match(r"Whoever has the link can read the lock with the names of its \d+ cases \(such as [\w-]+\), every result, ",
                                  report["readable"])
    assert cli.main(["share", str(file), *HERE, "--human"]) == 0
    assert report["readable"] in capsys.readouterr().out.splitlines()


def test_human_output(capsys):
    assert cli.main(["share", str(valid()), *HERE, "--human"]) == 0
    out = capsys.readouterr().out
    assert "Share link:" in out and "once that commit is on GitHub" in out and "only a picture" in out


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
