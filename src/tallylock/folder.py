"""The records of a folder: which of them ran last, what `score --all` says about each, and which one an ID or a commit names."""
from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path
import re

from . import compare, ledger, local, share, tally
from .errors import TallyLockError
from .imports import lock as locks
from .render import _day


SHOWN = 10  # The most records to name in a message.
PAIRED = 20  # Among so many of the records that ran last, two are looked for that can be compared.
_COMMIT = re.compile(r"[0-9a-f]{7,64}")


def last_run(repo: Path, plan_id: str):
    """When the last run of a record started, by the clock of the computer that ran it, or None when no time was kept."""
    entries = ledger._read(repo, plan_id)[0]
    return local.when(local.runs(repo, plan_id, entries[-1:]).get(len(entries), {}))


def newest_first(repo: Path, plans: list[str]) -> list[str]:
    """These records, the one that ran last first. Where no time was kept, the time of the file has to do, and the record comes
    after the others: a copy of a folder has files with new times."""
    def key(plan_id):
        path = Path(repo)/".tallylock"/"plans"/plan_id/"ledger.jsonl"
        try:
            when = last_run(repo, plan_id)
        except TallyLockError:  # Damaged. The list says so.
            when = None
        return when is not None, when and when.timestamp(), path.stat().st_mtime_ns if path.exists() else 0
    return sorted(reversed(plans), key=key, reverse=True)


def from_before(repo: Path, plan_id: str) -> str | None:
    """What to say before new runs go to a record whose last run is more than a day old, by the clock of this computer. Where no
    time was kept, the signed time of that run counts, when it has one."""
    entries = ledger._read(repo, plan_id)[0]
    when, signed = last_run(repo, plan_id), False
    if when is None and entries:
        times = [item["time"] for item in ledger.verify_ledger(repo, plan_id)["instant_timestamps"]
                 if item["seq"] == len(entries) and item["state"] == "verified"]
        when, signed = local.when({"started_at": min(times, default=None)}), True
    if when is None or local.now() - when <= timedelta(days=1):
        return None
    day = _day(f"{when if signed else when.astimezone():%Y-%m-%d}")
    has = f"{len(entries)} runs already, the last one" if len(entries) > 1 else "1 run already,"
    return (f"This record has {has} {'signed ' if signed else ''}on {day}. TallyLock adds to it, because the commit, the tracked files and the "
            "command are the same. If the model or another service behind your eval has changed since then, start a new record: with "
            "--new-record, or with a new commit.")


def listed(repo: Path) -> tuple[dict, str | None]:
    """The report of `score --all`: every record with what tells it from the others, the one that ran last first. And the
    comparison that can be made next."""
    kept, alike = dict(ledger._listed(repo)), {}
    found = {plan["plan_id"]: plan for plan in tally.repo_summary(repo)["plans"]}
    rows, titles = [], _titles(repo, [info["head"] for info in kept.values()])
    for plan_id in newest_first(repo, list(found)):
        plan, info = found[plan_id], kept[plan_id]
        when = last_run(repo, plan_id) if plan["state"] == "valid" else None
        lock = locks.digest(info["lock"])[:8] if "lock" in info else None
        rows.append({**plan, "command": info["argv"], "commit": info["head"], "uncommitted_changes": compare.changed(info),
                     "lock": info["lock"]["set"]["name"] if lock else None,
                     "half_display": tally._fields(plan, 0)["half"] if plan.get("attempts") else None, "differs": [],
                     "last_run_at": when and f"{when:%Y-%m-%dT%H:%M:%SZ}", "commit_title": titles.get(info["head"]),
                     "lock8": lock, "case_count": info["lock"]["set"]["case_count"] if lock else None})
        alike.setdefault((info["head"], compare.changed(info), *info["argv"]), []).append(rows[-1])
    # Records that look the same in the list: name what differs between them.
    for group in alike.values():
        for row, words in zip(group, compare.apart([kept[row["plan_id"]] for row in group])):
            row["differs"] = words
    report = {"format": "tallylock.plan-list.v1", "code": 2 if any(row["state"] != "valid" for row in rows) else 0, "plans": rows}
    return report, _next(repo, [(row["plan_id"], kept[row["plan_id"]]) for row in rows if row["state"] == "valid" and row["scored"] > 1])


def _titles(repo: Path, commits: list[str]) -> dict[str, str]:
    """The first line of the message of each commit that git has here."""
    if not commits:
        return {}
    try:
        told = ledger._git(repo, ["log", "--no-walk=unsorted", "--ignore-missing", "--no-show-signature", "--format=%H %s",
                                  *dict.fromkeys(commits)])
    except TallyLockError:
        return {}
    return dict(line.split(" ", 1) for line in told.decode("utf-8", "replace").split("\n") if " " in line)


def _fit(before: dict, now: dict) -> bool:
    """Whether compare can take two records: neither has a lock, or the lock of the second one only adds cases."""
    held = [info.get("lock") for info in (before, now)]
    return held == [None, None] or None not in held and locks.added_cases(*held) is not None


def _next(repo: Path, plans: list[tuple[str, dict]]) -> str | None:
    """How to compare two records. It is a ready command only when git shows which of the two is the older version. The order of
    their runs does not: somebody may have recorded the old version again."""
    plans = plans[:PAIRED]
    for place, new in enumerate(plans):
        for old in plans[place + 1:]:
            ways = [(before, now) for before, now in ((old, new), (new, old)) if _fit(before[1], now[1])]
            if ways:
                claims = " --claims" if "lock" in new[1] else ""
                for before, now in ways:
                    if share.comes_before(repo, before[1], now[1]):
                        return f"To compare two of them, the older one first: tallylock compare {before[0][:8]} {now[0][:8]}{claims}"
                return f"To compare two of them, put the version from before first: tallylock compare BEFORE NOW{claims}"
    return None


def find(repo: Path, text: str) -> tuple[str, str | None]:
    """The record that an ID or the first digits of one name. Else the one that was made from the commit with these digits, when it
    is the only one that was made from it without changes, and a sentence that says so."""
    plans = ledger._listed(repo)
    named = [plan_id for plan_id, _ in plans if plan_id.startswith(text)]
    if len(named) == 1:
        return named[0], None
    if named:
        raise TallyLockError(f"{len(named)} records have an ID that begins with {text!r}: {_some(repo, named)}. Give more digits", code=3)
    made = [(plan_id, info) for plan_id, info in plans if _COMMIT.fullmatch(text) and info["head"].startswith(text)]
    if not made:
        raise TallyLockError(f"No record here has the ID or the commit {text!r}. To list them: tallylock score --all", code=3)
    clean = [plan_id for plan_id, info in made if not compare.changed(info)]
    commit = made[0][1]["head"][:8]
    if len(clean) == 1:
        return clean[0], f"This is record {clean[0][:8]}, by its commit {commit}."
    if not clean:
        raise TallyLockError(f"Every record of commit {commit} was made with changes that are in no commit: "
                             f"{_some(repo, [plan_id for plan_id, _ in made])}. Give the ID of the record that you mean", code=3)
    raise TallyLockError(f"{len(clean)} records were made from commit {commit}: {_some(repo, clean)}. Give the ID of one", code=3)


def _some(repo: Path, plans: list[str]) -> str:
    """The IDs of some records, each with its number of runs."""
    shown = []
    for plan_id in newest_first(repo, plans)[:SHOWN]:
        count = len(ledger._read(repo, plan_id)[0])
        shown.append(f"{plan_id[:8]} ({count} run{'' if count == 1 else 's'})")
    return ", ".join(shown) + (f" and {len(plans) - SHOWN} more" if len(plans) > SHOWN else "")
