"""F-4: the start guide of a bare command and the grouped help."""
import re

from tallylock import cli, start


def commands():
    return cli._parser().commands.help


def test_every_command_is_in_exactly_one_group():
    names = [name for _, group in start.GROUPS for name in group]
    assert len(names) == len(set(names))
    assert set(names) == set(commands())


def test_bare_command_prints_a_short_guide_and_succeeds(capsys):
    assert cli.main([]) == 0
    out, err = capsys.readouterr()
    assert out == start.GUIDE and err == ""
    assert len(out.splitlines()) <= 20 and max(map(len, out.splitlines())) <= 100
    for named in re.findall(r"tallylock ([a-z]+) ?", out):
        assert named in commands()


def test_help_lists_common_tasks_first_and_every_command_once(capsys, monkeypatch):
    monkeypatch.setenv("COLUMNS", "80")
    assert cli.main(["--help"]) == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: tallylock COMMAND") and max(map(len, out.splitlines())) <= 80
    listed = re.findall(r"^  ([a-z-]+) ", out, re.MULTILINE)
    assert sorted(listed) == sorted(commands()) and listed[:4] == ["demo", "run", "score", "check"]
    assert "Other:" not in out
    assert "Other:\n  brand-new" in start.help_text({"brand-new": "A command nobody grouped yet"})


def test_the_help_of_one_command_is_unchanged(capsys):
    assert cli.main(["gate", "--help"]) == 0
    assert capsys.readouterr().out.startswith("usage: tallylock gate ")
