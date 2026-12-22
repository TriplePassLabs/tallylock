"""Every link between files in the public docs points at something that exists."""
from pathlib import Path
import re

import pytest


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
