"""Every link between files in the public docs points at something that exists, and the examples made from the test vectors
show what the tool prints today."""
from pathlib import Path
import re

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
