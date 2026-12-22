"""The start guide of a bare `tallylock` and the grouped command list of `tallylock --help` (F-4)."""
from __future__ import annotations

import shutil
import textwrap


GUIDE = """\
TallyLock records every run of your AI eval, failed ones too, and shows the real score.

See it work first. Nothing to set up, no network, nothing kept:
  tallylock demo

Then use your own eval, inside a git repository:
  1. Make the eval print its score on a line of its own:  tallylock: score=0.74
  2. tallylock run --repeat 5 -- python3 eval.py          record five runs
  3. tallylock score                                      the real score, with its range
  4. tallylock check "CLAIM LINE"                         recheck a line someone pasted

To stop a worse version before release, compare the receipt files that tallylock export writes:
  tallylock gate NEW.json --baseline OLD.json

usage: tallylock COMMAND ...    All commands: tallylock --help
Guide: https://github.com/TriplePassLabs/tallylock
"""
GROUPS = (
    ("Start here", ("demo", "run", "score", "check")),
    ("Compare and release", ("compare", "gate", "export", "share", "verify", "label")),
    ("Results from another eval tool", ("lock", "import", "adapters")),
    ("Keep and publish the record", ("refresh", "merge-ledger", "registry", "board")),
    ("Receipts by hand", ("init", "pre-register", "seal", "inspect", "anchor", "upgrade", "proof", "evidence",
                          "recover-seal", "recover-lock")),
    ("This installation", ("doctor", "capabilities", "agent-guide")),
)


def help_text(commands: dict[str, str]) -> str:
    """Every command under its task, common tasks first; commands maps a name to its one-line help."""
    width = max(60, min(shutil.get_terminal_size().columns - 2, 110))
    lines = ["usage: tallylock COMMAND [options]", "",
             "Record every run of an AI eval, see the real score, and check anyone's claim.", ""]
    known = {name for _, names in GROUPS for name in names}
    for title, names in (*GROUPS, ("Other", tuple(name for name in commands if name not in known))):
        rows = [name for name in names if name in commands]
        if not rows:
            continue
        lines.append(f"{title}:")
        for name in rows:
            lines += textwrap.wrap(commands[name], width, initial_indent=f"  {name:<14}", subsequent_indent=" " * 16)
        lines.append("")
    lines += ["Options of one command:  tallylock COMMAND --help", "Every command takes --json and --human.",
              "Version:  tallylock --version"]
    return "\n".join(lines) + "\n"
