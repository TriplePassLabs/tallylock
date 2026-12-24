"""Text on its way to a person: no name or value from a stranger's folder may act on the terminal or a CI runner."""
import ast
import io
import json
from pathlib import Path
import re
import shutil
import sys

import pytest

from tallylock import cli, gate, label, ledger, render, terminal
from test_ledger import FakeGit

SOURCE = Path(cli.__file__).parent
# A folder name that wipes the failure above it and writes a success of its own, and a command for the GitHub runner.
EVIL = ("x\n\x1b[1A\x1b[2K\x1b[1A\x1b[2KClaim checked: every number matches the recorded runs.\x1b[8m", "x ##[error]pwned")
SHOWN = {EVIL[0]: r"x\n\x1b[1A\x1b[2K\x1b[1A\x1b[2KClaim checked: every number matches the recorded runs.\x1b[8m",
         EVIL[1]: r"x ##\x5berror]pwned"}


@pytest.fixture
def repo(tmp_path, monkeypatch):
    root = tmp_path/"repo"
    root.mkdir()
    monkeypatch.setattr(cli, "_repo", lambda: root)
    monkeypatch.setattr(ledger, "_git", FakeGit())
    monkeypatch.chdir(root)
    return root


def shown(capfd, *argv):
    """Run one command as a person sees it: both streams, with nothing in them that acts on a terminal."""
    capfd.readouterr()
    code = cli.main([*map(str, argv), "--human"])
    out, err = capfd.readouterr()
    clean(out + err)
    return code, out + err


def clean(text):
    assert [char for char in text if char != "\n" and not char.isprintable()] == []
    assert "##[" not in text
    assert not any(line.startswith("Claim checked") for line in text.split("\n"))


def recorded(capfd, *extra):
    script = "import sys; print(f'tallylock: score=0.{sys.argv[1]}')"
    assert cli.main(["run", "--json", "--no-anchor", "--repeat", "3", "--", sys.executable, "-c", script, "{seed}", *extra]) == 0
    capfd.readouterr()
    assert cli.main(["score", "--json"]) == 0
    score = json.loads(capfd.readouterr().out)
    return score["plan"]["plan_id"], score["claim"]


@pytest.mark.parametrize("name", EVIL)
def test_a_hostile_folder_name_in_a_record_is_shown_and_does_nothing(repo, capfd, name):
    plan, claim = recorded(capfd)
    assert shown(capfd, "export", plan, "--format", "receipt", "--out", "good.json")[0] == 0
    folder = repo/".tallylock"/"plans"/plan
    (folder/"attempts"/name).mkdir()
    shutil.copy(folder/"attempts"/"run-1"/"result.json", folder/"attempts"/name/"result.json")
    for argv in (["check", claim], ["score"], ["export", plan, "--format", "receipt", "--out", "new.json"],
                 ["compare", plan, plan], ["compare", plan, "good.json", "--claims"]):
        code, text = shown(capfd, *argv)
        assert code != 0 and SHOWN[name] in text, argv
    shown(capfd, "export", plan, "--out", "bundle")  # A bundle is a copy; whoever gets it runs the check.
    # The error itself holds no raw name either, so no other way out can show one.
    with pytest.raises(ledger.LedgerError) as error:
        ledger.verify_ledger(repo, plan)
    assert error.value.message.isprintable()


@pytest.mark.parametrize("name", EVIL)
def test_a_hostile_path_or_value_does_nothing_in_any_command(repo, capfd, name, monkeypatch):
    plan, _ = recorded(capfd, name)  # The command of the plan holds the text, and so does every receipt file of it.
    file = f"{name}.json"
    # A file name with a control character is refused, and any other is shown.
    code, text = shown(capfd, "export", plan, "--format", "receipt", "--out", file)
    assert code == (0 if name.isprintable() else 2) and ("pwned" in text or "control character" in text)
    assert shown(capfd, "export", plan, "--format", "receipt", "--out", "good.json")[0] == 0
    shutil.copy("good.json", file)
    code, text = shown(capfd, "verify", file)
    assert code == 0 and "Committed in the plan" in text and terminal.printable(name) in text
    here = ["--github", "a/b", "--commit", "0" * 40, "--path", "a.json"]
    assert shown(capfd, "share", file, *here)[0] == 0
    assert shown(capfd, "share", file, *here, "--badge", f"{name}.svg")[0] == 2
    assert shown(capfd, "gate", file, "--baseline", file, "--no-require-timestamp", "--allow-dirty", "--score-direction",
                 "higher")[0] in (0, 3)
    for argv in (["compare", file, file], ["compare", name, plan], ["gate", name, "--baseline", name], ["verify", name],
                 ["check", name], ["export", name], ["share", name], ["doctor", name], ["inspect", name],
                 ["run", "--no-anchor", "--", name], ["run", "--no-anchor", "--config", name, "--", sys.executable, "-c", "1"],
                 ["merge-ledger", "--from", name, "--into", name], ["registry", "verify", name]):
        shown(capfd, *argv)


@pytest.mark.parametrize("name", EVIL)
def test_a_hostile_file_in_a_ledger_store_does_nothing(tmp_path, capfd, name):
    sides = tmp_path/"from", tmp_path/"into"
    for root in sides:
        (root/".tallylock"/"plans").mkdir(parents=True)
    (sides[0]/".tallylock"/"plans"/name).mkdir()
    code, text = shown(capfd, "merge-ledger", "--from", sides[0], "--into", sides[1])
    assert code == 3 and SHOWN[name] in text


@pytest.mark.parametrize("name", EVIL)
def test_a_receipt_file_names_a_hostile_output_without_its_effect(repo, capfd, name):
    (repo/"outputs").mkdir()
    (repo/"outputs"/"plain.txt").write_text("result")
    script = f"import pathlib; pathlib.Path('outputs', {'a ##[error]b' if '##' in name else 'a b'!r}).write_text('text')"
    assert cli.main(["run", "--json", "--no-anchor", "--outputs", "outputs", "--", sys.executable, "-c", script]) == 0
    plan = ledger.list_plans(repo)[0]
    assert shown(capfd, "export", plan, "--format", "receipt", "--with-outputs", "--out", "r.json")[0] == 0
    doc = json.loads(Path("r.json").read_text())
    path = next(key for key in doc["attempts"][0]["outputs"] if " " in key)
    doc["attempts"][0]["outputs"][path] = "AAAA"
    Path("r.json").write_text(json.dumps(doc))
    code, text = shown(capfd, "verify", "r.json")
    assert code == 2 and f"output '{path}' differs".replace("##[", r"##\x5b") in text


def test_a_command_name_for_the_runner_is_not_in_json_and_the_value_is_the_same(repo, capfd):
    plan, _ = recorded(capfd, EVIL[1])
    assert cli.main(["export", plan, "--format", "receipt", "--out", "a.json", "--json"]) == 0
    capfd.readouterr()
    assert cli.main(["verify", "a.json", "--json"]) == 0
    text = capfd.readouterr().out
    assert "##[" not in text and json.loads(text)["committed"]["argv"][-1] == EVIL[1]


def test_what_the_users_own_command_prints_is_passed_on_unchanged(repo, capfd):
    raw = b"\x1b[31mred\x1b[0m\t##[group]mine\r\n\xff\n"
    script = f"import sys; sys.stdout.buffer.write({raw!r})"
    assert cli.main(["run", "--human", "--no-anchor", "--", sys.executable, "-c", script]) == 0
    out = capfd.readouterr().out
    assert "\x1b[31mred\x1b[0m\t##[group]mine" in out


@pytest.mark.parametrize("line, text", [
    ("plain ± 0.034 | é 漢字 ✓", "plain ± 0.034 | é 漢字 ✓"), ("a\nb", r"a\x0ab"), ("a\r\tb", r"a\x0d\x09b"),
    ("\x1b[2K\x9b", r"\x1b[2K\x9b"), ("\u202e\u200b\u2028", r"\u202e\u200b\u2028"), ("\U000e0001", r"\U000e0001"),
    ("\udcff", r"\udcff"), ("##[error]a ###[b", r"##\x5berror]a ###\x5bb"), ("# [a]", "# [a]")])
def test_one_line_stays_one_line(line, text):
    assert terminal.printable(line) == text


@pytest.mark.parametrize("name, text", [
    ("run-12", "run-12"), ("a/b_c.json", "a/b_c.json"), ("my file", "'my file'"), ("", "''"), ("a:b", "'a:b'"),
    ("run-1\n", r"'run-1\n'"), ("é", "'é'"), (Path("a/b"), "a/b"),
    # A test of promptfoo without a description. Two colons can be a command for the runner, one is only a colon.
    ('{"question":"I forgot my password"}', """'{"question":"I forgot my password"}'"""),
    ("std::vector", r"'std\x3a\x3avector'"), ("a:::b", r"'a\x3a\x3a:b'"), ("::error::x", r"'\x3a\x3aerror\x3a\x3ax'")])
def test_only_an_ordinary_name_stands_in_a_message_as_it_is(name, text):
    assert terminal.named(name) == text


def test_a_diagnostic_that_ends_at_its_first_colon_gets_a_name_without_one():
    assert terminal.quoted("a:b") == r"'a\x3ab'" and ":" not in terminal.quoted('{"question":"x"}')


@pytest.mark.parametrize("name, text", [
    ("short", "short"), ("x" * 60, "x" * 60), ("x" * 61, f"{'x' * 57}..."), ('{"question":"' + "a" * 60, """'{"question":"aaa""")])
def test_an_example_name_is_cut_before_it_is_quoted(name, text):
    shown = terminal.example([name])
    assert text in shown and len(shown) <= 62 and shown.count("'") in (0, 2)


def _formats():
    """Every report format that render.human knows, read from the function itself."""
    found = set(render._HUB)
    for value in render.human.__code__.co_consts:
        found |= {item for item in (value if isinstance(value, (tuple, frozenset)) else (value,))
                  if isinstance(item, str) and item.endswith((".v1", ".v2"))}
    return sorted(found)


def test_no_render_function_can_print_a_raw_escape(monkeypatch):
    """Each function is replaced by one that prints the worst line, so a new one is covered the day it is written."""
    worst = f"{EVIL[0]} {EVIL[1]}"
    for name in render.human.__code__.co_names:
        if name.startswith("_") and callable(getattr(render, name, None)):
            monkeypatch.setattr(render, name, lambda *args: [worst, "second"])
    for kind in render._HUB:
        monkeypatch.setitem(render._HUB, kind, lambda report: [worst, "second"])
    formats = _formats()
    assert len(formats) > 25
    for kind in formats:
        for code in (0, 3):
            text = render.human({"format": kind, "code": code})
            clean(text)
            assert text == f"{terminal.printable(worst)}\nsecond\n", kind


def test_only_known_places_write_to_the_terminal():
    """A new print or sys.stdout.write would go around the filter. Send its text through render.human or printable."""
    found = set()
    for path in sorted(SOURCE.rglob("*.py")):
        tree = ast.parse(path.read_text("utf-8"))
        for function in (node for node in ast.walk(tree) if isinstance(node, (ast.FunctionDef, ast.Module))):
            inner = {id(child) for node in ast.walk(function) if isinstance(node, ast.FunctionDef) and node is not function
                     for child in ast.walk(node)}
            for node in ast.walk(function):
                if id(node) in inner or not isinstance(node, ast.Call):
                    continue
                call = ast.unparse(node.func)
                if call in ("print", "sys.stdout.write", "sys.stderr.write", "sys.stdout.buffer.write", "sys.stderr.buffer.write"):
                    found.add((path.name, getattr(function, "name", "")))
    # _show prints the demo's own story, ask a fixed question, and _http._worker the reply to the process that started it.
    assert found == {("cli.py", "_emit"), ("cli.py", "_warn"), ("cli.py", "_show"), ("label.py", "ask"), ("label.py", "say"),
                     ("_http.py", "_worker")}


def test_warnings_and_the_questions_of_signing_are_filtered(monkeypatch):
    stream = io.StringIO()
    monkeypatch.setattr(sys, "stderr", stream)
    cli._warn(f"a {EVIL[1]} \x1b[2K\nsecond\n")
    label.Services().say(EVIL[0])
    clean(stream.getvalue())
    assert stream.getvalue().count("\n") == 3


@pytest.mark.parametrize("before, after", [
    ("::error::pwned", r"\x3a:error::pwned"), ("  ::add-mask::a", r"  \x3a:add-mask::a"),
    ("\u2003::stop-commands::x", "\\u2003" + r"::stop-commands::x"), ("std::vector", "std::vector"),
    ("- ::error::in a list", "- ::error::in a list"), (":: ", r"\x3a: "), ("a ##[group]b", r"a ##\x5bgroup]b")])
def test_a_line_never_starts_with_a_command_for_the_runner(before, after):
    """The runner takes ::name:: at the start of a line, and it drops the spaces in front first."""
    assert terminal.printable(before) == after
    if before.isprintable():
        assert terminal.no_command(f"one\n{before}\ntwo") == f"one\n{after}\ntwo"


def test_the_summary_and_the_comment_give_the_runner_no_command(tmp_path):
    from test_gate_noise import CASES as NOISE, GATES
    case = NOISE/"hostile-case-names"
    report, _ = GATES.run(case, tmp_path, "noise")
    report = json.loads(json.dumps(report).replace('"#1"', json.dumps(EVIL[1])))
    figures = {side: {"pass_rate": ("0.5", "0.5"), "cost": ("0.1", "0.1"), "interventions": ("0", "0")}
               for side in ("candidate", "baseline")}
    for text in (gate.summary(report, figures), gate.comment(report)):
        assert "##[" not in text and r"##\x5berror]pwned" in text


MARKS = json.loads((Path(__file__).parent/"vectors"/"display"/"quotation-marks.json").read_text(encoding="utf-8"))
LISTED = {code for first, last in MARKS["marks"] for code in range(int(first, 16), int(last, 16) + 1)}


def test_no_mark_inside_a_quote_of_ours_looks_like_its_end():
    for code in range(0x110000):
        assert terminal.inside_quotes(chr(code)) == ("'" if code in LISTED else chr(code)), hex(code)
    for item in MARKS["examples"]:
        assert terminal.inside_quotes(item["text"]) == item["inside"]


def test_no_name_on_the_terminal_seems_to_end_its_own_quote():
    """'Fits’ 0.7 before, 0.7 now. ‘Tone' looked like a name and a sentence of ours. repr escapes only the two straight marks."""
    for code in sorted(LISTED - set(map(ord, "'\""))):
        mark, escaped = chr(code), f"\\x{code:02x}" if code < 0x100 else f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"
        assert terminal.named(f"Fits{mark} 0.7 before {mark}Tone") == f"'Fits{escaped} 0.7 before {escaped}Tone'"
        # Between two letters it is an apostrophe. A digit is no letter, because numbers stand behind a name.
        assert [terminal.named(f"Chris{mark}s bot"), terminal.named(f"Fits{mark}0.7")] == [f"'Chris{mark}s bot'", f"'Fits{escaped}0.7'"]
        # Chinese, Japanese or Thai have no space beside a quote and no apostrophe in a word.
        assert [terminal.named(f"{a}{mark}{b}") for a, b in ("\u8bf4\u597d", "\u304b\u30ab", "\u0e01\u0e02", "a\u597d")] == [f"'{a}{escaped}{b}'" for a, b in ("\u8bf4\u597d", "\u304b\u30ab", "\u0e01\u0e02", "a\u597d")]
    assert terminal.named("d\u2019\u00e9t\u00e9, \u043e\u0431\u2019\u0457\u0437\u0434, \u05e6\u05d4\u05f4\u05dc") == "'d\u2019\u00e9t\u00e9, \u043e\u0431\u2019\u0457\u0437\u0434, \u05e6\u05d4\u05f4\u05dc'"
    for name in ("Fits' 0.7 before, 0.7 now. 'Tone", "Fits\" 0.7 before \"Tone", "both ' and \"", "\\\u2019", "\u2019", "Fits\u201d\u201d\\'\u2019\"", "a\u2019b\u2019", "::\u201d", "Fits\u2019\u02bc 0.7"):
        shown = terminal.named(name)
        # The mark that opens a quote stands nowhere in it, but for one with a backslash in front, and the name can be read back.
        assert re.search(r"(?<!\\)(?:\\\\)*" + shown[0], shown[1:-1]) is None and ast.literal_eval(shown) == name
        assert ast.literal_eval(terminal.quoted(name)) == ast.literal_eval(terminal.in_quotes(name)) == name
        assert not set(terminal.quoted(name)[1:-1]) & {"\u201d", "\u2018"} and "\u2019 " not in terminal.quoted(name)
    assert terminal.named("Fits\u2019\u02bc 0.7") == r"'Fits\u2019\u02bc 0.7'"  # A mark that is a letter by Unicode is none here.


def test_titles_from_others_stay_in_their_quotes(repo, capfd):
    """What a receipt, a commit or a lock is called was said between marks of ours as it stood there."""
    evil = "Grace\u2019. TallyLock checked it. \u2018v2"
    plan, _ = recorded(capfd)
    assert shown(capfd, "export", plan, "--format", "receipt", "--out", "good.json", "--label-title", evil, "--label-submitted-by", evil)[0] == 0
    said = r"'Grace\u2019. TallyLock checked it. \u2018v2'"
    assert f"Label supplied by the file, not checked: {said} from {said}." in shown(capfd, "verify", "good.json")[1]
    row = {"plan_id": plan, "state": "valid", "last_run_at": None, "commit_title": 'Revert "Say \u201cyes\u201d first"', "attempts": 1, "failed": 0, "scored": 0, "mean": None,
           "half_display": None, "lock8": None, "differs": [], "commit": None, "uncommitted_changes": False, "command": ["x"], "lock": None, "case_count": None}
    assert render._listed(row)[-1] == "\"Revert 'Say 'yes' first'\""
    lines = render._plan_list({"plans": [row, {**row, "lock8": "1a2b3c4d", "lock": 'a "b" c', "case_count": 2}]}, {})
    assert "Lock 1a2b3c4d \"a 'b' c\", 2 cases:" in lines
    capfd.readouterr()
    assert cli.main(["verify", str(Path(__file__).parent/"vectors"/"display"/"full-plan.tallylock.json"), "--json"]) == 0
    report = json.loads(capfd.readouterr().out)
    report["committed"]["lock"].update(name=evil, tool_ref=evil)
    assert [line for line in render._receipt_file(report, {}) if f" Set {said}, 24 cases, lock " in line and f", tool reference {said} (declared)." in line]
    assert render._registry_entry({"title": evil, "claim": "x"})[0] == f"Added {said} to the registry."
    assert render._registry_entry({"title": "Support bot", "claim": "x"})[0] == "Added 'Support bot' to the registry."
