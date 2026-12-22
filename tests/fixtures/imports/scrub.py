"""Copy recorded exports and take this machine out of them: python3 scrub.py FROM TO

Replaces the home folder with ~, the user name with "user" and the host name with "host", as plain text, so nothing
else in a file changes. The names are read from the machine and never written down here. Every hash in this
repository is of the scrubbed file.
"""
import getpass
from pathlib import Path
import platform
import re
import sys


def scrub(text: str) -> str:
    text = text.replace(str(Path.home()), "~")
    host = platform.node()
    for name, word in ((host, "host"), (host.split(".")[0], "host"), (getpass.getuser(), "user")):
        if name:
            text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", word, text, flags=re.IGNORECASE)
    return text


if __name__ == "__main__":
    source, target = Path(sys.argv[1]), Path(sys.argv[2])
    target.mkdir(parents=True, exist_ok=True)
    for path in sorted(source.glob("*.json")):
        (target/path.name).write_bytes(scrub(path.read_bytes().decode("utf-8")).encode("utf-8"))
        print(path.name)
