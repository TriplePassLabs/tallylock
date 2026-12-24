"""Text on its way to a person. File names and values may come from a stranger, so none of them may move the cursor, hide
text, make a line of its own or give a command to a CI runner."""
from __future__ import annotations

import os
import re


_ORDINARY = re.compile(r"[A-Za-z0-9._/-]+")
_COMMAND = re.compile(r"^([^\S\n]*)::", re.MULTILINE)
# What can be taken for a straight quotation mark: curly ones, primes, accents and the like. The list is fixed and does not depend on
# a Unicode version (tests/vectors/display/quotation-marks.json).
_LIKE_A_MARK = ("\u00a8\u00b4\u02b9-\u02bd\u02c8\u02ca\u02dd\u02ee\u02f5-\u02f6\u0374\u0384\u055a-\u055b\u055d\u05f3-\u05f4"
                "\u07f4-\u07f5\u1cd3\u1fbd\u1fbf\u1ffd-\u1ffe\u2018-\u201f\u2032-\u2037\u2057\u275b-\u2760\u2e42\u3003"
                "\u301d-\u301f\u309b\ua78b-\ua78c\uff02\uff07\U0001f676-\U0001f678")
_MARKS = re.compile(f"[\"'{_LIKE_A_MARK}]+")
# A letter of an alphabet that has marks inside its words. Chinese, Japanese or Thai have none, and no space beside a quote.
_LETTER = rf"(?![{_LIKE_A_MARK}])[^\W\d_\u0800-\u1dff\u2000-\U0010ffff]"
_SEEMS_TO_END = re.compile(f"(?<!{_LETTER})[{_LIKE_A_MARK}]|[{_LIKE_A_MARK}](?!{_LETTER})")


def in_quotes(text) -> str:
    """Somebody else's words in a sentence of ours: quoted and escaped, so nothing in them ends the quote. What only looks like a
    quotation mark is escaped too, but for an apostrophe between two letters."""
    return _SEEMS_TO_END.sub(lambda mark: _escape(mark[0]), repr(str(text)))


def inside_quotes(text) -> str:
    """The same for a place where double quotation marks of ours stand already. Each run of marks becomes one ', as in a quote inside
    a quote."""
    return _MARKS.sub("'", str(text))


def quoted(path) -> str:
    """A file name for a diagnostic: escaped, and without the colon that ends what the report keeps."""
    return in_quotes(path).replace(":", "\\x3a")


def named(path) -> str:
    """A name or path inside a message: as it is when all its characters are ordinary, else quoted and escaped. Of its colons
    only two in a row are, because they can be a command for a CI runner."""
    return str(path) if _ORDINARY.fullmatch(str(path)) else in_quotes(path).replace("::", "\\x3a\\x3a")


def example(names: list[str], limit: int = 60) -> str:
    """One name out of many inside a sentence, cut when it is long. A digest does not show what the others hold."""
    name = next((name for name in names if not re.fullmatch(r"sha256-[0-9a-f]{32}", name)), names[0])
    return named(name if len(name) <= limit else name[:limit - 3] + "...")


def located(path) -> str:
    """A path inside a message: as seen from the current folder, or in full where that is shorter."""
    return named(min(os.path.relpath(path), os.path.abspath(path), key=len))


def _escape(char: str) -> str:
    code = ord(char)
    return f"\\x{code:02x}" if code < 0x100 else f"\\u{code:04x}" if code < 0x10000 else f"\\U{code:08x}"


def no_command(text: str) -> str:
    """The GitHub runner obeys ##[name] wherever it stands in a line of a log, and ::name:: at the start of a line, where it
    drops the spaces in front first."""
    return _COMMAND.sub(r"\1\\x3a:", text.replace("##[", "##\\x5b"))


def printable(line: str) -> str:
    """One line for the terminal. A line break in it came from a value, so it is escaped like all that is not printable."""
    return no_command("".join(char if char.isprintable() else _escape(char) for char in line))
