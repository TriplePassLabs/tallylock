"""Text on its way to a person. File names and values may come from a stranger, so none of them may move the cursor, hide
text, make a line of its own or give a command to a CI runner."""
from __future__ import annotations

import os
import re


_ORDINARY = re.compile(r"[A-Za-z0-9._/-]+")
_COMMAND = re.compile(r"^([^\S\n]*)::", re.MULTILINE)


def quoted(path) -> str:
    """A file name for a diagnostic: escaped, and without the colon that ends what the report keeps."""
    return repr(str(path)).replace(":", "\\x3a")


def named(path) -> str:
    """A name or path inside a message: as it is when all its characters are ordinary, else quoted and escaped. Of its colons
    only two in a row are, because they can be a command for a CI runner."""
    return str(path) if _ORDINARY.fullmatch(str(path)) else repr(str(path)).replace("::", "\\x3a\\x3a")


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
