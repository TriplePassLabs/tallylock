"""Every link between files in the public docs points at something that exists, and the examples made from the test vectors
show what the tool prints today."""
from pathlib import Path
import re
import shutil
import subprocess

import pytest

from tallylock import cli


ROOT = Path(__file__).parent.parent
PAGES = sorted([*ROOT.glob("*.md"), *(ROOT/"docs").rglob("*.md"), *(ROOT/"web").rglob("*.md"), *(ROOT/"conformance").glob("*.md")])
CURRENT = [path for path in PAGES if not {"history", "roadmap"} & set(path.relative_to(ROOT).parts)]


def _links(text):
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    return [target.split(" ")[0] for target in re.findall(r"\]\(([^)\s]+(?: \"[^\"]*\")?)\)", re.sub(r"`[^`\n]*`", "", text))]


def _anchors(path):
    text = re.sub(r"```.*?```", "", path.read_text("utf-8"), flags=re.S)
    heads = re.findall(r"^#{1,6} (.+)$", text, flags=re.M)
    return {re.sub(r"[^\w\- ]", "", head.lower()).strip().replace(" ", "-") for head in heads}


@pytest.mark.parametrize("page", PAGES, ids=lambda path: str(path.relative_to(ROOT)))
def test_links_between_files_resolve(page):
    broken = []
    for link in _links(page.read_text("utf-8")):
        if re.match(r"[a-z]+:", link):
            continue
        name, _, anchor = link.partition("#")
        target = page if not name else (page.parent/name)
        if not target.exists() or (anchor and target.suffix == ".md" and anchor not in _anchors(target)):
            broken.append(link)
    assert broken == []


def _command_blocks(page):
    return re.findall(r"^ *```(?:sh|bash|zsh|shell|console)\n(.*?)^ *```", page.read_text("utf-8"), flags=re.S | re.M)


@pytest.mark.parametrize("page", CURRENT, ids=lambda path: str(path.relative_to(ROOT)))
def test_no_command_has_a_comment_behind_it(page):
    """zsh, the shell of a Mac, takes no comments in a terminal: it hands a # and the words behind it to the command."""
    lines = [line for block in _command_blocks(page) for line in block.splitlines() if not line.lstrip().startswith("#")]
    assert [line for line in lines if re.search(r"\s#", line)] == []


PROGRAMS = ("cosign", "deepeval", "gh", "git", "inspect", "mkdir", "mv", "node", "npm", "pip", "pipx", "promptfoo", "python", "python3", "rm", "sh",
            "sudo", "tallylock", "uv", "uvx")


@pytest.mark.skipif(shutil.which("zsh") is None, reason="needs zsh")
def test_a_terminal_of_a_mac_reads_every_command_as_sh_does(tmp_path):
    """Each line, as pasted: zsh -f -i has the settings of a new Mac. The programs here only write down what they were given."""
    (tmp_path/"bin").mkdir()
    for name in PROGRAMS:
        (tmp_path/"bin"/name).write_text('#!/bin/sh\n{ basename "$0"; printf "  %s\\n" "$@"; } >> "$SAID"\n')
        (tmp_path/"bin"/name).chmod(0o755)
    lines = sorted({line.strip() for page in CURRENT for block in _command_blocks(page) for line in block.splitlines()
                    if line.strip() and not re.match(r"\s*(#|cd |\. |/)", line)})
    assert len(lines) > 60
    different, unknown = [], []
    for number, line in enumerate(lines):
        said = {}
        for shell, options in (("sh", {"args": ["/bin/sh", "-c", line]}), ("zsh", {"args": [shutil.which("zsh"), "-f", "-i"], "input": line + "\n"})):
            folder = tmp_path/f"{shell}-{number}"
            for name in ("inspect-logs", "outputs"):
                (folder/name).mkdir(parents=True)
            (folder/"inspect-logs"/"one.json").write_text("{}")
            env = {"PATH": f"{tmp_path/'bin'}:/bin:/usr/bin", "SAID": str(folder/"said"), "HOME": str(tmp_path)}
            subprocess.run(cwd=folder, env=env, capture_output=True, text=True, timeout=30, **options)
            said[shell] = {str(path.relative_to(folder)): path.read_text() for path in sorted(folder.rglob("*")) if path.is_file()}
        if said["sh"] != said["zsh"]:
            different.append(line)
        if "said" not in said["sh"] and len(said["sh"]) == 1:  # No program ran and no file was written.
            unknown.append(line)
    assert different == [] and unknown == []


@pytest.mark.parametrize("page", CURRENT, ids=lambda path: str(path.relative_to(ROOT)))
def test_current_docs_do_not_talk_about_old_betas_arriving(page):
    assert not re.search(r"[Aa]rrives? in|earlier versions do not have", page.read_text("utf-8"))


def test_readme_links_work_on_pypi_too():
    """PyPI shows the README without the repository, so its links must be full URLs or anchors in the page."""
    readme = ROOT/"README.md"
    assert [link for link in _links(readme.read_text("utf-8")) if not re.match(r"https://|#", link)] == []


EXAMPLE = re.compile(r"`(tests/vectors/(?:compare|gate)-noise/[a-z-]+)/`[^`]*?(?:`[^`]*`[^`]*?)*?```text\n\$ (tallylock (?:gate|compare) [^\n]+)\n(.*?)```", re.S)


@pytest.mark.parametrize("name, count", [("RELEASE_CHECK.md", 2), ("IMPORTS.md", 1)])
def test_examples_from_the_vectors_are_what_the_tool_prints(name, count, capsys):
    found = EXAMPLE.findall((ROOT/"docs"/name).read_text("utf-8"))
    assert len(found) == count
    for folder, command, shown in found:
        words = command.split()[1:]
        files = [index for index, word in enumerate(words) if word.endswith(".tallylock.json")]
        order = ("candidate", "baseline") if words[0] == "gate" else ("baseline", "candidate")
        for index, side in zip(files, order):
            words[index] = str(ROOT/folder/f"{side}.tallylock.json")
        cli.main(words)
        printed = capsys.readouterr().out
        kept = [line for line in shown.splitlines() if not line.startswith("(trimmed")]
        # Every line of the page, in this order; nothing is missing unless the page says that it was cut.
        lines = iter(printed.splitlines())
        assert [line for line in kept if line not in lines] == [], f"{name}: {command}"
        assert "(trimmed" in shown or shown == printed, f"{name}: {command}"
