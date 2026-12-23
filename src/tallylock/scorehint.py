"""Help for a run without a score: how to import the results file of a tool that TallyLock reads, or else the line of the
output that looks like a score and what to print in its place (F-3)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from itertools import dropwhile, islice
import os
from pathlib import Path
import re
import shlex

from . import imports
from .imports.lock import DEFAULT_PASS_SCORE, PROFILES
from .terminal import located


EXAMPLE = "tallylock: score=0.74"
_PAGE = "https://github.com/TriplePassLabs/tallylock/blob/main/docs/IMPORTS.md#"
# Name: import profile, the results file when the command does not name it, and the section of docs/IMPORTS.md.
TOOLS = {"promptfoo": ("promptfoo-results-v1", "results.json", "promptfoo-promptfoo-results-v1"),
         "Inspect AI": ("inspect-log-v1", "inspect.json", "inspect-ai-inspect-log-v1"),
         "DeepEval": ("deepeval-test-run-v2", ".deepeval/.latest_run_full.json", "deepeval-deepeval-test-run-v2")}
# For a tool whose file has no score that is 1 on a pass.
_RULE = '{"conditions": [{"name": "SCORER", "source": "any", "test": ">=", "value": "1"}]}'
# What a program to run can stand behind, with options in between, and the endings of a script whose arguments are its own.
_STARTERS = frozenset("if then elif else do while until ! { exec command env time nice ionice nohup timeout gtimeout caffeinate stdbuf setsid sudo "
                      "xvfb-run sh bash zsh dash python pypy node npx npm pnpm pnpx yarn bun bunx uv uvx pipx poetry pipenv pdm hatch rye conda "
                      "mamba micromamba pixi dotenv doppler op infisical direnv mise".split())
_SCRIPTS = (".py", ".js", ".mjs", ".cjs", ".ts")
_SCRIPT_LIMIT = 64 * 1024
_TAIL = 1024 * 1024
_COLOR = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_NAMES = (r"accuracy|acc|score|pass[ _-]?rate|success[ _-]?rate|win[ _-]?rate|f1|exact[ _-]?match|em|bleu|rouge[-\w]*|auc|"
          r"precision|recall|correct|passed|solved|resolved|average|avg|mean|total|result|reward")
_NUMBER = r"(?P<value>[0-9]{1,15}(?:\.[0-9]{1,38})?(?:[eE][+-]?[0-9]{1,2})?)(?![0-9eE]|\.[0-9])"
_OF = r"(?:\s*(?P<percent>%)|\s*(?:/|of|out of)\s*(?P<whole>[0-9]{1,15})(?![0-9]|\.[0-9]))?"
# "accuracy: 0.8", "F1 = 81.5%", "passed 37 of 50", then "37/50 passed".
_PATTERNS = (re.compile(rf"(?<![\w-])(?:{_NAMES})(?:@\w+)?[\"'`*]*\s*(?:\([^()]*\)\s*)?(?::|=|\bis\b|\s)\s*[\"'`*]*{_NUMBER}{_OF}",
                        re.IGNORECASE),
             re.compile(rf"(?<![\w.-]){_NUMBER}{_OF}\s*(?:\w+\s+){{0,2}}(?:{_NAMES})(?![\w-])", re.IGNORECASE))


@dataclass(frozen=True)
class Tool:
    """An eval tool whose results file TallyLock reads, as one command uses it."""
    name: str
    path: str | None      # The results file as seen from the top folder of the repository, or None: the command does not name one.
    needs: str = ""       # What it takes before that file is there.
    cached: bool = False  # The command may repeat old answers, which the import refuses.

    @property
    def profile(self) -> str:
        return TOOLS[self.name][0]


def _shell_text(argv: list[str]) -> str | None:
    """COMMAND of sh -c COMMAND, also behind options such as -euo pipefail."""
    for place, word in enumerate(argv):
        if Path(word).name in ("sh", "bash", "zsh", "dash"):
            for before, option, text in zip(argv[place:], argv[place + 1:], argv[place + 2:]):
                if re.fullmatch(r"-[a-z]*c", option):
                    return text
                if not (option.startswith("-") or before.startswith("-") and before.endswith("o")):
                    break
    return None


def _starts(before: list[str]) -> bool:
    """Whether the next word is a program that runs. echo, docker or a script of the user only get it as an argument."""
    words = list(dropwhile(re.compile(r"\w+=").match, before))
    return not words or not any(word.endswith(_SCRIPTS) for word in words) and (
        words[0].endswith(".sh") or re.sub(r"[0-9.]+$", "", words[0].rpartition("/")[2]) in _STARTERS)


def _script(argv: list[str], repo: Path) -> str | None:
    """What the shell script holds that this command starts, or the first part of it."""
    for place, word in enumerate(argv):
        if word.endswith(".sh") and _starts(argv[:place]):
            try:
                with open(repo/word, "rb") as file:
                    return file.read(_SCRIPT_LIMIT).decode("utf-8", "replace")
            except (OSError, ValueError):  # No such file, or no name of one.
                break
    return None


def _words(text: str) -> list[str]:
    """The words of shell text without its comments, with ; for the end of a line."""
    text = re.sub(r"(?m)(?:^|(?<=\s))#.*$", "", text).replace("\\\n", " ").replace("\n", " ; ")
    words = shlex.shlex(text, posix=True, punctuation_chars=True)
    words.whitespace_split, words.commenters = True, ""
    try:
        return list(words)
    except ValueError:  # A quote that never ends.
        return []


def _commands(argv: list[str], repo: Path) -> list[tuple[str, list[str]]]:
    """The simple commands behind this one, those of a short script first."""
    script, inside = _script(argv, repo), _shell_text(argv)
    return [*(_simple(_words(script)) if script is not None else ()), *_simple(argv if inside is None else _words(inside))]


def _simple(words: list[str]) -> list[tuple[str, list[str]]]:
    """The words of each simple command with the folder it runs in: cd FOLDER && COMMAND."""
    found, command, folder = [], [], ""
    for word in [*words, ";"]:
        if word and set(word) <= set(";&|()"):
            if command[:1] == ["cd"]:
                folder = os.path.join(folder, *command[1:2])
            elif command:
                found.append((folder, command))
            command = []
        else:
            command.append(word)
    return found


def _json_output(words: list[str]) -> str | None:
    """The first JSON file that -o or --output of promptfoo names. It takes several files."""
    taking = False
    for word in words:
        if word and set(word) <= set("<>&"):  # What follows is a file of the shell.
            break
        option, given, value = word.partition("=")
        taking = option in ("-o", "--output") or taking and not word.startswith("-")
        path = value if given and option in ("-o", "--output") else word
        if taking and path.lower().endswith(".json") and not path.startswith("-"):
            return path
    return None


def _tests_deepeval(words: list[str], folder: Path) -> bool:
    """Whether a test file that this pytest command names imports DeepEval, itself or as one of a folder."""
    for word in words:
        path = folder/word.partition("::")[0]
        for file in islice(path.rglob("test_*.py"), 200) if os.path.isdir(path) else [path] if path.suffix == ".py" else []:
            try:
                if re.search(r"^\s*(?:from|import)\s+deepeval\b", file.read_text("utf-8", "replace"), re.MULTILINE):
                    return True
            except (OSError, ValueError):  # No such file, or no name of one.
                continue
    return False


def known(argv: list[str], repo: Path) -> Tool | None:
    """The tool that this command runs an eval of, if TallyLock reads its results file."""
    for folder, command in _commands(argv, repo):
        for place, word in enumerate(command):
            if not _starts(command[:place]):
                break
            program, rest = word.rpartition("/")[2].partition("@")[0], command[place + 1:]
            module = place > 0 and command[place - 1] == "-m"
            if word == "inspect_ai" and module or program == "inspect" and not module:
                if "eval" in rest or "eval-set" in rest:
                    return Tool("Inspect AI", TOOLS["Inspect AI"][1],
                                "Inspect gives every log a new name, so a short script has to leave it at that path.")
                continue
            name, path, needs = "DeepEval", TOOLS["DeepEval"][1], ""
            if (program in ("promptfoo", "pf") or "/promptfoo/dist/" in word) and "eval" in rest:
                name, path = "promptfoo", _json_output(rest)
            elif program in ("pytest", "py.test") and _tests_deepeval(rest, repo/folder):
                needs = ("With pytest alone, DeepEval does not write that file for assert_test. Start your tests with deepeval test run "
                         "in place of pytest.")
            elif program != "deepeval" or "test" not in rest:
                continue
            if path is not None:  # Only the shell knows what $OUT is.
                path = None if re.search(r"[$`*?~]", folder + path) else os.path.normpath(os.path.join(folder, path))
            return Tool(name, path, needs, name == "promptfoo" and "--no-cache" not in rest)
    return None


def how(tool: Tool, repo: Path, seq: int, said: tuple = ()) -> list[str]:
    """What to tell someone who runs a known tool without an import. seq is the run whose file is there, and said stands behind
    the first line."""
    profile, usual, section = TOOLS[tool.name]
    path = first = usual
    if tool.path is not None:
        path, first = located(repo/tool.path), located(repo/tool.path.replace("{seed}", str(seq)))
    what = ("its log as JSON" if tool.name == "Inspect AI" else "its results file" if tool.path is not None else
            f"the file that {tool.name} writes with -o {usual}")
    fresh = ("Add --no-cache to the command as well. TallyLock refuses answers from promptfoo's cache, because they are not from a new "
             "run." if tool.cached else "")
    rule = profile not in DEFAULT_PASS_SCORE
    return [f"This looks like {tool.name}. TallyLock reads {what}: add --import {profile}:{path}", *said, *filter(None, (tool.needs, fresh)),
            *([f"First say what a pass is, with the name of your scorer for SCORER:  echo '{_RULE}' > rule.json"] if rule else []),
            f"{'Then' if rule else 'First'} lock the cases:  tallylock lock new --profile {profile} --cases-from {first} --name \"my cases\""
            f"{' --pass-rule rule.json' if rule else ''} --out lock.json",
            f"Then record the runs:  tallylock run --repeat 5 --lock lock.json --import {profile}:{path} -- YOUR COMMAND",
            f"Step by step: {_PAGE}{section}"]


def place(argv: list[str], repo: Path, profile: str, paths: tuple) -> tuple[str, bool]:
    """The way on when a command came to its end and left no results at the paths of --import, and whether it is another --import."""
    looked, tool = f"TallyLock looked for {' and '.join(map(located, paths))}.", known(argv, repo)
    if tool is None or tool.name != PROFILES[profile]["tool"]:
        return f"{looked} Give --import the {'file' if len(paths) == 1 else 'files'} that your command writes.", True
    if tool.needs:
        return f"{looked} {tool.needs} Step by step: {_PAGE}{TOOLS[tool.name][2]}", False
    if tool.path is None or located(repo/tool.path) == located(paths[0]):
        return f"{looked} {tool.name} did not write that file." + (" It writes its results where -o says." if tool.name == "promptfoo" else ""), False
    return f"{looked} {tool.name} writes {located(repo/tool.path)}, so give --import {profile}:{located(repo/tool.path)}", True


def score_line(text: str) -> str | None:
    """The TallyLock line for a line that looks like a score, or None."""
    for pattern in _PATTERNS:
        found = None
        for found in pattern.finditer(text):
            pass
        if found is None:
            continue
        value, whole = found["value"], found["whole"]
        if whole is not None:
            if not value.isdigit() or int(whole) == 0 or int(value) > int(whole):
                continue
            return f"tallylock: score={int(value)}/{int(whole)}"
        if found["percent"]:
            value = f"{Decimal(value).scaleb(-2):f}"
        return f"tallylock: score={value}"
    return None


def likely(folder: Path) -> tuple[str, str] | None:
    """The last score-like line of an attempt's sealed output, and the line to print instead."""
    for name in ("stdout.log", "stderr.log"):
        try:
            with open(folder/name, "rb") as handle:
                handle.seek(max(0, handle.seek(0, 2) - _TAIL))
                lines = _COLOR.sub("", handle.read().decode("utf-8", "replace")).splitlines()
        except OSError:
            continue
        for line in reversed(lines):
            wanted = score_line(line[:1000])
            if wanted is not None:
                shown = "".join(char if char.isprintable() else " " for char in line).strip()
                return shown if len(shown) <= 120 else shown[:117] + "...", wanted
    return None


# Tools that end with a code of their own when a test failed: who, with what, and when.
_FAILED_TEST = {"promptfoo": ("promptfoo ends with", "exit code 100", "when not every test passed."),
                "DeepEval": ("pytest and deepeval test run end with", "exit code 1", "when a test failed.")}


def exit_code(profile: str, code: int) -> str:
    """Why the command of a finished import ended with this code, where its tool says so."""
    name = PROFILES[profile]["tool"]
    if name not in _FAILED_TEST or _FAILED_TEST[name][1] != f"exit code {code}":
        return "."
    who, _, when = _FAILED_TEST[name]
    return f": {who} it {when}" + (" To end with 0, put PROMPTFOO_FAILED_TEST_EXIT_CODE=0 in front of tallylock." if name == "promptfoo" else "")


def warning(reports: list[dict], repo: Path, score_file: Path | None = None, argv: list[str] = ()) -> str | None:
    """What to tell someone whose completed runs have no score, or None when there is nothing to say. A run that a known tool
    ended with its code for a failed test is one of them: only an import makes it a completed one."""
    missing = [item for item in reports if item["outcome"] == "completed" and item["score"] is None]
    tool = known(argv, repo) if score_file is None and all(item["score"] is None for item in reports) else None
    ended = [item for item in reports if tool is not None and item["exit_code"] and imports.ended(tool.profile, item["exit_code"], True)]
    if not missing and not ended:
        return None
    done = sum(item["outcome"] == "completed" for item in reports)
    who = "This run" if len(reports) == 1 else "The finished run" if done == 1 else f"{len(missing)} of {done} finished runs"
    what = "printed no score that TallyLock can read" if score_file is None else "left no usable score file"
    lines = [f"{who} {what}, so {'it' if len(missing) == 1 else 'they'} cannot count toward the real score."] if missing else []
    if tool is not None:
        if ended:
            lines.append(f"{' '.join(_FAILED_TEST[tool.name])} With --import, a run is finished when its results could be read, whatever the "
                         "exit code.")
        return "tallylock: warning: " + "\n".join(how(tool, repo, reports[-1]["seq"], tuple(lines))) + "\n"
    lines = [f"tallylock: warning: {lines[0]}"]
    if score_file is not None:
        return "\n".join(lines + ["The file named by --score-file must hold exactly this shape: "
                                  '{"numerator": 74, "denominator": 100}']) + "\n"
    found = likely(repo/missing[-1]["receipt"]/"artifacts")
    if found is not None:
        lines += [f"Your eval printed:        {found[0]}", f"Make it print this line:  {found[1]}"]
    else:
        lines.append(f"Make your eval print a line like this one:  {EXAMPLE}")
    return "\n".join(lines + ["It must be on standard output, alone on its line. A score is 0 or more: a decimal or a "
                              "fraction such as 37/50."]) + "\n"
