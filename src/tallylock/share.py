"""Share a receipt file: a link that opens it in the browser verifier, alone or beside an older one, and a badge that points
there (0.3, Part 5)."""
from __future__ import annotations

from base64 import b64decode
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re

from . import claims, compare, gatewords, ledger, noisecompare, receipt, tally
from .errors import TallyLockError
from .terminal import example, located


FORMAT = "tallylock.share.v1"
PAGE = "https://triplepasslabs.com/tallylock/verify/"
OWNER = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?\Z")
REPO = re.compile(r"[A-Za-z0-9._-]{1,100}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
SEGMENT = re.compile(r"[A-Za-z0-9._@+=-]{1,128}\Z")
MAX_PATH = 400
MAX_SEGMENTS = 16
_REMOTE = re.compile(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)([^/]+)/([^/]+?)(?:\.git)?/?\Z")
NOTE = ("The badge is only a picture. The link is the check: it loads the receipt file from GitHub and recomputes "
        "the numbers in the reader's browser. It does not show that the eval ran honestly.")
COMPARES = ("The link loads both receipt files from GitHub, recomputes the numbers and compares them in the reader's browser. "
            "It does not show that the evals ran honestly.")
ONE = "the receipt file"


@dataclass
class Source:
    """Where the receipt file is on GitHub. A missing part is read from the local git repository."""
    github: str | None = None
    commit: str | None = None
    path: str | None = None


def _require(condition, message, code=2):
    if not condition:
        raise TallyLockError(message, code=code)


def link(owner: str, repo: str, commit: str, path: str) -> str:
    """The share link for one file at one commit, or an error naming the part that cannot be in a link."""
    _require(OWNER.match(owner) and REPO.match(repo) and repo not in (".", ".."),
             "--github must be OWNER/REPO, as GitHub writes it")
    _require(COMMIT.match(commit), "--commit must be the full 40-character commit, not a branch or a short form")
    parts = path.split("/")
    _require(len(path) <= MAX_PATH and len(parts) <= MAX_SEGMENTS and path.endswith(".json")
             and all(SEGMENT.match(part) and part not in (".", "..") for part in parts),
             "the path in the repository can use only letters, digits and . _ @ + = - between slashes, "
             "and must end in .json")
    return f"{PAGE}#gh={owner}/{repo}/{commit}/{path}"


def _from_git(file: Path, data: bytes, source: Source, what: str) -> tuple[str, str, str]:
    """Fill the missing parts of source from the repository that holds file; the committed bytes must be these."""
    root = None
    if source.github is None or source.commit is None or source.path is None:
        try:
            root = Path(ledger._git(file.parent, ["rev-parse", "--show-toplevel"]).decode().rstrip("\n"))
        except (TallyLockError, UnicodeDecodeError):
            raise TallyLockError(f"{what} is not in a git repository" + (
                ". Give --github OWNER/REPO, --commit SHA and --path PATH" if what == ONE else
                ", and a share link names the commit that holds it"), code=2) from None
    github, commit, path = source.github, source.commit, source.path
    if path is None:
        path = file.resolve().relative_to(root.resolve()).as_posix()
    if commit is None:
        try:
            commit = ledger._git(root, ["log", "-1", "--format=%H", "--", f":(top,literal){path}"]).decode().strip()
        except TallyLockError:  # A repository without any commit.
            commit = ""
        _require(commit, f"commit {what} first: a share link names the commit that holds it")
    if github is None:
        try:
            remote = ledger._git(root, ["remote", "get-url", "origin"]).decode().strip()
        except TallyLockError:
            remote = ""
        match = _REMOTE.match(remote)
        _require(match, "the origin remote is not a GitHub repository, and a link needs a public one. Give --github OWNER/REPO, "
                        "or send the file itself: the reader opens it at https://triplepasslabs.com/tallylock/verify/")
        github = f"{match[1]}/{match[2]}"
    if root is not None and COMMIT.match(commit):
        try:
            committed = ledger._git(root, ["cat-file", "blob", f"{commit}:{path}"])
        except TallyLockError:
            raise TallyLockError(f"{what} is not in that commit at that path", code=2) from None
        _require(committed == data, f"{what} differs from the one in that commit. Commit it first")
    return github, commit, path


def _runs(report: dict, line: str | None) -> tuple[str, str]:
    """(short text for the badge, full text for screen readers) from a claim the receipt check has matched."""
    count = report["attempts_in_file"]
    failed = None
    headline = None
    for kind, groups in claims.parse_set(line) or [] if line is not None else []:
        failed = int(groups["failed"])
        if kind == "pass_rate" and groups["mean"] != "none":
            half = f" ± {groups['half']}" if groups["half"] is not None else ""
            headline = f"pass rate {groups['mean']}{half}"
        elif kind == "classic" and headline is None and groups["mean"] != "unscored":
            half = f" ± {groups['half']}" if groups["half"] is not None else ""
            headline = f"score {groups['mean']}{half}"
    runs = f"{count} run{'' if count == 1 else 's'}" + (f", {failed} failed" if failed else "")
    text = f"{headline} · {runs}" if headline else f"{runs} recorded"
    return text, f"TallyLock: {text}. Open the receipt to check it."


def _width(text: str) -> int:
    """A generous width in pixels at 11 px sans-serif, so the text never leaves its box."""
    return round(sum(4.2 if char in " .,:·" else 7.0 for char in text)) + 12


def badge(text: str, alt: str) -> str:
    """A static SVG: no script, no link, no font file. Both arguments are made by this module from checked digits. Blue, because
    the badge says what a receipt holds and not that something passed."""
    left, right = _width("TallyLock"), _width(text)
    total = left + right
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{total}" height="20" viewBox="0 0 {total} 20" role="img" '
            f'aria-label="{alt}"><title>{alt}</title><rect width="{total}" height="20" rx="3" fill="#1b2430"/>'
            f'<path d="M{left} 0h{right - 3}a3 3 0 0 1 3 3v14a3 3 0 0 1-3 3h-{right - 3}z" fill="#0969da"/>'
            '<g fill="#fff" font-family="Verdana,DejaVu Sans,sans-serif" font-size="11" text-anchor="middle">'
            f'<text x="{left / 2:g}" y="14">TallyLock</text><text x="{left + right / 2:g}" y="14">{text}</text>'
            "</g></svg>\n")


def _names_metrics(doc: dict, lock: dict | None) -> bool:
    """Whether the results name the metrics of the eval tool. Only those of deepeval-test-run-v2 can."""
    return lock is not None and lock["profile"] == "deepeval-test-run-v2" and any(
        json.loads(b64decode(item["score_artifact"]))["tool"]["metrics"] for item in doc["attempts"] if item["score_artifact"])


def readable(doc: dict, who: str = "Whoever has this file") -> str:
    """What stands in an intact receipt file for everyone to read, beside hashes, sizes and times. Case names are often the
    questions themselves."""
    info = json.loads(doc["plan"])["metadata"]["tallylock_plan"]
    results = [json.loads(item["result"]) for item in doc["attempts"]]
    found, lock, label = [], info.get("lock"), doc["label"]
    if lock is not None:
        names = lock["set"]["case_ids"]
        found.append(f"the lock with the name of its case ({example(names)})" if len(names) == 1 else
                     f"the lock with the names of its {len(names)} cases (such as {example(names)})")
    found += ["every result", *(["the names and thresholds of your DeepEval metrics"] if _names_metrics(doc, lock) else []),
              "the command", "the commit", "the duration and exit code of each run"]
    whole = any(item["outputs"] for item in doc["attempts"])
    files = info.get("configs") or not whole and any(
        result["metadata"]["tallylock_attempt"].get("import_names") or any(item["role"] == "output" for item in result["inventory"].values())
        for result in results)
    if files:
        found.append("the names of your files")
    found += ["the setup"] if info.get("setup") else []
    found += ["the title", *(["the submitter"] if label["submitted_by"] != "not stated" else []), *(["the links"] if label["links"] else [])]
    if whole:
        results_file = any(name.startswith("import/") for item in doc["attempts"] for name in item["outputs"] or ())
        return (f"{who} can read {', '.join(found)} and every output file, with all that the eval printed"
                f"{' and the whole results file of your eval' if results_file else ''}. Read them before you publish.")
    return (f"{who} can read {', '.join(found[:-1])} and {found[-1]}. Not in it: what the eval printed"
            f"{', and the files themselves' if files else ''}.")


def comes_before(folder: Path, first: dict, second: dict) -> bool:
    """Whether git shows that the first plan is of an older version than the second: the repository around folder has the commit
    of the one in the history of the other's, and neither was recorded with changes that are in no commit, of which git knows
    nothing. The plans may come from files."""
    commits = [plan.get("head") for plan in (first, second)]
    if (any(map(compare.changed, (first, second))) or commits[0] == commits[1]
            or not all(isinstance(commit, str) and COMMIT.match(commit) for commit in commits)):
        return False
    try:
        ledger._git(folder, ["merge-base", "--is-ancestor", *commits])
    except TallyLockError:
        return False
    return True


def missing_runs(doc: dict) -> str | None:
    """What an intact receipt file with fewer runs than its plan allows cannot show, and what to do about it."""
    held, most = len(doc["ledger"]), json.loads(doc["plan"])["metadata"]["tallylock_plan"]["max_attempts"]
    if held == most:
        return None
    return (f"This plan allows {most} runs, so nobody can tell from the file whether runs after {'this one' if held == 1 else f'these {held}'} "
            "were left out: for a result that you publish, let the plan allow exactly the runs that you make, as in "
            "tallylock run --repeat 5 --max-attempts 5 -- YOUR EVAL")


def untitled(doc: dict) -> str | None:
    """For a receipt with the title that export gives it when nobody wrote one. No file is ever overwritten, so the way to a title
    is a new one."""
    if doc["label"]["title"] != f"TallyLock plan {doc['plan_id'][:8]}":
        return None
    return ("This receipt has no title that says what was measured. To give it one, export it again: tallylock export "
            f'{doc["plan_id"][:8]} --format receipt --label-title "Support assistant, version B" --out titled.json')


def _other_records(file: Path, plan_id: str) -> str | None:
    """What the repository around the file has to say, when the file comes from there."""
    try:
        root = Path(ledger._git(file.resolve().parent, ["rev-parse", "--show-toplevel"]).decode().rstrip("\n"))
        return tally.other_records(root, plan_id)
    except (TallyLockError, OSError, UnicodeDecodeError):
        return None


def _checked(file: Path, source: Source, what: str = ONE) -> tuple[bytes, str, dict]:
    """The bytes of a receipt file that passes its own check, the text for screen readers, and what the report says of it."""
    data = receipt._read(file)
    report = receipt.verify_data(data, check_proofs=True)
    _require(report["code"] == 0 and report["claim"]["state"] in ("match", "no_claim"),
             f"{what} does not pass its own check, so there is nothing to share. "
             "Run tallylock verify on it to see why", code=3)
    _, state = receipt._inspect(data)
    text, alt = _runs(report, state["doc"]["claim"])
    github, commit, path = _from_git(file, data, source, what)
    _require(github.count("/") == 1, "--github must be OWNER/REPO, as GitHub writes it")
    return data, alt, {"link": link(*github.split("/"), commit, path), "text": text, "plan_id": report["plan_id"],
                       "file_sha256": hashlib.sha256(data).hexdigest(), "readable": readable(state["doc"], "Whoever has the link"),
                       "missing_runs_note": missing_runs(state["doc"]), "records_note": _other_records(file, report["plan_id"]),
                       "title_note": untitled(state["doc"])}


def share(file: Path, source: Source, *, badge_path: str | None = None, baseline: Path | None = None) -> tuple[dict, bytes | None]:
    """Check the receipt file, then give the tallylock.share.v1 report and the badge bytes to write. With a baseline, the link
    opens the comparison of both files, which the page has for receipts with a lock."""
    _require(baseline is None or (source.commit, source.path, badge_path) == (None, None, None),
             "--commit, --path and --badge are for one receipt. With --baseline, both files come from their git repository")
    data, alt, found = _checked(file, source, ONE if baseline is None else "the new receipt file")
    url, text, old, order = found.pop("link"), found["text"], None, None
    if baseline is not None:
        earlier, _, old = _checked(baseline, Source(source.github), "the baseline")
        _require(earlier != data, "the baseline is the same receipt. Give the file of the older version")
        reason = noisecompare.compare(earlier, data)["reason"]
        _require(reason is None, f"the page cannot compare these two, so there is no link: {gatewords._REASONS.get(reason)}. To see what "
                                 "can be compared here: tallylock gate NEW.json --baseline OLD.json", code=3)
        url += "&base=" + old.pop("link").partition("#gh=")[2]
        now, before = (compare.plan_in(item)[1] for item in (data, earlier))
        if comes_before(file.resolve().parent, now, before):
            order = (f"The new receipt was recorded at commit {now['head'][:8]}, which comes before commit {before['head'][:8]} of the baseline. If the two "
                     f"files are the wrong way round, swap them: tallylock share {located(baseline)} --baseline {located(file)}")
        alt = f"TallyLock: {old['text']} before, {text} now. Open the link to compare them."
    markdown = f"[{alt}]({url})"
    picture = None
    if badge_path is not None:
        _require(all(SEGMENT.match(part) for part in badge_path.split("/") if part) and badge_path.endswith(".svg"),
                 "--badge must be a relative or absolute .svg path without spaces")
        picture = badge(text, alt).encode("utf-8")
        markdown = f"[![{alt}]({badge_path})]({url})"
    return {"format": FORMAT, "code": 0, "link": url, "markdown": markdown, "badge": badge_path, **found, "baseline": old,
            "order": order, "note": NOTE if old is None else COMPARES}, picture


def human_lines(report: dict) -> list[str]:
    lines = [*([report["order"]] if report["order"] else []), "Share link:", report["link"], "Markdown to paste:", report["markdown"]]
    if report["badge"] is not None:
        lines.append(f"Badge written: {report['badge']}. Commit it next to the file that shows it.")
    old, room, others = report["baseline"], report["missing_runs_note"], report["records_note"]
    others = [others] if others else []
    if old is None:
        lines += ["The link works once that commit is on GitHub in a public repository.", report["readable"]]
    else:
        lines += ["The link works once both files are on GitHub in a public repository.", report["readable"],
                  "The same is true of the baseline." if old["readable"] == report["readable"] else f"In the baseline: {old['readable']}"]
        room = room or (old["missing_runs_note"] and f"In the baseline: {old['missing_runs_note']}")
        others += [f"About the baseline: {old['records_note'][0].lower()}{old['records_note'][1:]}"] if old["records_note"] else []
    return lines + others + [text for text in (report["title_note"], room) if text] + [report["note"]]
