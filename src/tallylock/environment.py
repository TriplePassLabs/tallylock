"""Variables of the environment that may choose the version, such as SUPPORT_MODEL (0.3.6). TallyLock records the command and the
code. When the model comes from the environment, two versions can stand in one record, and nothing in it shows that.

This looks for the names in the files that the command names and in the code files beside them, and compares the values of the
runs of one record. No value is ever shown or kept: the local file has a fingerprint of each. A name is not seen when it stands in
a module of another folder, in a settings class, in a .env file that a library reads, or in the settings of a CI. Nothing that
this finds stops a run."""
from __future__ import annotations

from itertools import islice
import os
from pathlib import Path
import re
import shlex

from . import local, scorehint, unseen
from .terminal import named


FILES, BYTES, LISTED, NAMES = 200, 1024 * 1024, 5000, 3
_CHOICE = re.compile("MODEL|PROVIDER|TEMPERATURE|PROMPT|VARIANT")
_SECRET = re.compile("KEY|TOKEN|SECRET|PASS|PWD|CREDENTIAL|AUTH")
_NAME, _NOT_SET = r"([A-Za-z_][A-Za-z0-9_]*)", r"(?!\s*=(?!=))"  # Giving the variable a value reads none.
_PYTHON = (rf"\benviron\[\s*[\"']{_NAME}[\"']\s*\]{_NOT_SET}", rf"\b(?:environ\.(?:get|setdefault|pop)|getenv)\(\s*[\"']{_NAME}[\"']")
_NODE = (rf"\bprocess\.env\.{_NAME}\b{_NOT_SET}", rf"\bprocess\.env\[\s*[\"'`]{_NAME}[\"'`]\s*\]{_NOT_SET}")
_PROMPTFOO = (rf"\{{\{{-?\s*env\.{_NAME}\b",)
# By the ending of a file: what reads a variable there, and what makes the rest of a line a comment.
_CODE = {"py": (_PYTHON, "#"), **dict.fromkeys(("js", "mjs", "cjs", "ts", "mts", "cts", "jsx", "tsx"), (_NODE, r"//|^\s*/?\*"))}
_READS = {**_CODE, **dict.fromkeys(("yaml", "yml", "json"), (_PROMPTFOO, "#"))}


def look(repo: Path, argv: list[str]) -> list[dict]:
    """The variables that these files read, that look like a choice of version and not like a secret, and that the command does not
    set itself: each with the first place where it stands."""
    try:
        commands = scorehint._commands(list(argv), Path(repo))
        given = {word.partition("=")[0] for _, words in commands for word in words if "=" in word}
        found = {}
        for path in islice(_files(Path(repo), argv, commands), FILES):
            for name, line in _names(path):
                if name not in given and _chooses(name):
                    found.setdefault(name, {"name": name, "path": unseen._readable(os.path.relpath(path, repo)), "line": line})
        return list(found.values())
    except (OSError, ValueError):
        return []


def _chooses(name: str) -> bool:
    name = name.upper().replace("PROMPTFOO", "")  # Its own switches, such as PROMPTFOO_CACHE_ENABLED.
    return _CHOICE.search(name) is not None and _SECRET.search(name) is None


def _files(repo: Path, argv: list[str], commands: list):
    """The files in the repository that the command names, and then the code files beside each of them."""
    top, folders, seen = os.path.realpath(repo), {}, set()

    def inside(path):
        name = os.path.relpath(os.path.realpath(path), top)
        return name != ".." and not name.startswith("../") and unseen._TOOLS.isdisjoint(name.split("/")[:-1])

    def new(path):
        real = os.path.realpath(path)
        return real not in seen and not seen.add(real) and path.suffix[1:].lower() in _READS and os.path.isfile(path)
    for folder, words in commands:
        for before, word in zip(["", *words], words):
            for part in filter(None, (word, word.partition("=")[2])):
                paths = [repo/folder/part, *(repo/folder/part.partition(mark)[0] for mark in ("::", "@") if mark in part)]
                if before == "-m":
                    paths += [repo/folder/part.replace(".", "/")/"__main__.py", repo/folder/(part.replace(".", "/") + ".py")]
                for path in paths:
                    if os.path.isfile(path) and inside(path):
                        folders.setdefault(path.parent)
                        if new(path):
                            yield path
                    elif os.path.isdir(path) and inside(path/"x") and os.path.realpath(path) != top:
                        folders.setdefault(path)
        tool = scorehint.known(argv, repo)
        if tool is not None and tool.name == "promptfoo" and not {"-c", "--config"} & {word.partition("=")[0] for word in words}:
            for path in sorted((repo/folder).glob("promptfooconfig.*")):  # promptfoo finds it by itself.
                folders.setdefault(path.parent)
                if new(path):
                    yield path
    for folder in folders:
        with os.scandir(folder) as entries:
            names = sorted(entry.name for entry in islice(entries, LISTED))
        for name in names:
            if Path(name).suffix[1:].lower() in _CODE and new(folder/name):
                yield folder/name


def _names(path: Path):
    """Each name that a file reads, with its line. What stands in a comment is not read."""
    if path.stat().st_size > BYTES:
        return
    data = path.read_bytes()
    if b"env" not in data:
        return
    text, (patterns, comment), found = data.decode("utf-8", "replace"), _READS[path.suffix[1:].lower()], []
    for pattern in patterns:
        for match in re.finditer(pattern, text):
            if not re.search(comment, text[text.rfind("\n", 0, match.start()) + 1:match.start()]):
                found.append((match.start(1), match[1]))
    for start, name in sorted(found):
        yield name, text.count("\n", 0, start) + 1


def values(plan_id: str, found: list[dict]) -> dict:
    """What the local file keeps for a run: a fingerprint of the value of each variable now, or None for one that is not set."""
    return {item["name"]: None if (value := os.environ.get(item["name"])) is None else local.fingerprint(plan_id, item["name"], value)
            for item in found}


def changed(runs: dict[int, dict], now: dict | None = None) -> dict[str, int]:
    """The variables whose value was not the same in all runs of a record, each with the run after which it first was another one.
    With now, those that have another value now than in the last run that is known."""
    found, last = {}, {}
    for seq, item in sorted(runs.items()):
        kept = item.get("environment")
        for name, value in kept.items() if isinstance(kept, dict) else ():
            if name in last and last[name][1] != value:
                found.setdefault(name, last[name][0])
            last[name] = (seq, value)
    if now is None:
        return found
    return {name: last[name][0] for name, value in now.items() if name in last and last[name][1] != value}


def _way(argv: list[str], name: str) -> str:
    command = shlex.join(argv).replace("'{seed}'", "{seed}")
    return f"As in: env {name}=... {command if len(command) <= 100 else command[:97] + '...'}"


def _listed(names: list[str]) -> str:
    names = names if len(names) <= NAMES else [*names[:NAMES], f"{len(names) - NAMES} more"]
    return f"{', '.join(names[:-1])} and {names[-1]}" if len(names) > 1 else names[0]


def at_the_start(found: list[dict], argv: list[str]) -> str | None:
    """What to say before the first run of a record, whether the variables are set or not."""
    if not found:
        return None
    one, places = len(found) == 1, [f"{named(item['path'])}, line {item['line']}" for item in found]
    first = (f"{found[0]['name']} is read from the environment ({places[0]}), and TallyLock does not record its value. If it chooses" if one else
             f"{_listed([f'{item["name"]} ({place})' for item, place in zip(found, places)])} are read from the environment, and TallyLock "
             "does not record their values. If one of them chooses")
    return (f"{first} the version, put it into the command, and every value gets a record of its own. The command is part of every "
            f"receipt, so never put a secret there. {_way(argv, found[0]['name'])}")


def before(names: dict[str, int], argv: list[str]) -> str | None:
    """What to say before runs with another value than the last one had."""
    if not names:
        return None
    first, one = next(iter(names)), len(names) == 1
    what = (f"{first} has another value now than in run {names[first]} of this record. If it" if one else
            f"{_listed([f'{name} (run {seq})' for name, seq in names.items()])} have other values now than in earlier runs of this record. "
            "If one of them")
    return (f"{what} chooses the version, the score of this record will mix versions. Press Ctrl-C to stop, and put it into the "
            f"command, so that every value gets a record of its own. {_way(argv, first)}")


def after(names: dict[str, int], argv: list[str]) -> str | None:
    """What to say about a record whose runs did not all have the same value."""
    if not names:
        return None
    first, one = next(iter(names)), len(names) == 1
    what = (f"{first} changed after run {names[first]} of this record. If it" if one else
            f"{_listed([f'{name} (after run {seq})' for name, seq in names.items()])} changed within this record. If one of them")
    return (f"{what} chooses the version, the score mixes versions. Then put it into the command, so that every value gets a record of "
            f"its own, and record again. {_way(argv, first)}")
