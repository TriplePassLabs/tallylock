"""Help for a run that finished without a score line: find the line that looks like one and say what to print (F-3)."""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path
import re


EXAMPLE = "tallylock: score=0.74"
_TAIL = 1024 * 1024
_COLOR = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")
_NAMES = (r"accuracy|acc|score|pass[ _-]?rate|success[ _-]?rate|win[ _-]?rate|f1|exact[ _-]?match|em|bleu|rouge[-\w]*|auc|"
          r"precision|recall|correct|passed|solved|resolved|average|avg|mean|total|result|reward")
_NUMBER = r"(?P<value>[0-9]{1,15}(?:\.[0-9]{1,13})?)(?![0-9.eE])"
_OF = r"(?:\s*(?P<percent>%)|\s*(?:/|of|out of)\s*(?P<whole>[0-9]{1,15})(?![0-9.]))?"
# "accuracy: 0.8", "F1 = 81.5%", "passed 37 of 50", then "37/50 passed".
_PATTERNS = (re.compile(rf"(?<![\w-])(?:{_NAMES})(?:@\w+)?[\"'`*]*\s*(?:\([^()]*\)\s*)?(?::|=|\bis\b|\s)\s*[\"'`*]*{_NUMBER}{_OF}",
                        re.IGNORECASE),
             re.compile(rf"(?<![\w.-]){_NUMBER}{_OF}\s*(?:\w+\s+){{0,2}}(?:{_NAMES})(?![\w-])", re.IGNORECASE))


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
            if "." in value or int(whole) == 0 or int(value) > int(whole):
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


def warning(reports: list[dict], repo: Path, score_file: Path | None = None) -> str | None:
    """What to tell someone whose completed runs have no score, or None when there is nothing to say."""
    missing = [item for item in reports if item["outcome"] == "completed" and item["score"] is None]
    if not missing:
        return None
    done = sum(item["outcome"] == "completed" for item in reports)
    who = "This run" if len(reports) == 1 else f"{len(missing)} of {done} finished runs"
    lines = [f"tallylock: warning: {who} printed no score, so it cannot count toward the real score." if len(missing) == 1
             else f"tallylock: warning: {who} printed no score, so they cannot count toward the real score."]
    if score_file is not None:
        lines[0] = lines[0].replace("printed no score", "left no usable score file")
        return "\n".join(lines + ["The file named by --score-file must hold exactly this shape: "
                                  '{"numerator": 74, "denominator": 100}']) + "\n"
    found = likely(repo/missing[-1]["receipt"]/"artifacts")
    if found is not None:
        lines += [f"Your eval printed:        {found[0]}", f"Make it print this line:  {found[1]}"]
    else:
        lines.append(f"Make your eval print a line like this one:  {EXAMPLE}")
    return "\n".join(lines + ["It must be on standard output, alone on its line. A decimal or a fraction such as "
                              "37/50 works."]) + "\n"
