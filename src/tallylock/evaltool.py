"""What the eval tool itself said, beside TallyLock's lock: where the two do not agree about a case (`run`, `score` and `gate`), and
where DeepEval's metrics are not the same on the two sides of a comparison."""
from __future__ import annotations

from collections import Counter
from pathlib import Path

from .imports import lock as locks
from .terminal import named


SHOWN_CASES, SHOWN_METRICS = 5, 5
# In how many results of all cases together a metric has to be gone or new before that is said. The noise rule does not call a version
# better for fewer, and in a small eval an agent that takes another path would often give a warning.
FEWEST_RESULTS = 5
# What the lock counts and what the tool says, in the order in which a person needs to hear it.
_WORDS = {("fail", True): ("says fail", "says pass"), ("error", True): ("counts an error", "says pass"), ("pass", False): ("says pass", "says fail")}


def _tool(profile: str) -> str:
    return "your eval" if profile == "cases-jsonl-v1" else locks.PROFILES[profile]["tool"]


def _counted(number: int, noun: str) -> str:
    return f"{number} {noun}{'' if number == 1 else 's'}"


def _own_verdicts(lock: dict, value: dict, files) -> list | None:
    """The tool's word for each locked case of one run, or None when nothing here holds it."""
    from . import imports
    if "tool" in value:
        return value["tool"]["success"]
    mine = files is not None and [locks.sha256_bytes(data) for data in files] == [item["sha256"] for item in value["source"]["files"]]
    return imports.own_verdicts(lock, files) if mine else None


def _named(cases: Counter, of: int, runs: str, words: tuple, tool: str, show) -> str:
    """One sentence for the cases of one kind. cases: in how many runs each was seen."""
    always = all(count == of for count in cases.values())
    where = ("" if of == 1 else f", in every {runs}" if always else f", in {next(iter(cases.values()))} of the {of} {runs}s" if len(cases) == 1 else
             f", in some of the {of} {runs}s")
    text = f"In {_counted(len(cases), 'case')} your lock {words[0]} and {tool} {words[1]}{where}"
    if show is None:
        return f"{text}."
    each = [show(case) + ("" if always or len(cases) == 1 else f" ({_counted(count, 'run')})") for case, count in cases.items()]
    more = f" and {len(each) - SHOWN_CASES} more" if len(each) > SHOWN_CASES else ""
    return f"{text}: {', '.join(each[:SHOWN_CASES])}{more}."


def _way_on(lock: dict, tool: str) -> str:
    """What decides, and how to count what the tool counts."""
    if locks.own_verdict_rule(lock):
        # Then only an error can differ. DeepEval says pass from the start, until a metric that decides fails.
        why = "A metric gave no answer there, or none ran that can decide. " if tool == "DeepEval" else ""
        return f"{why}TallyLock never counts an error as a pass."
    new = "with --profile deepeval-test-run-v2" if lock["profile"] == "deepeval-test-run-v1" else "without --pass-rule"
    return f"The pass rule of your lock decides. A new lock {new} takes {tool}'s own verdict."


def disagree(lock: dict, results: dict, exports: dict | None = None, runs: str = "run", plan: str | None = None, show=named) -> str | None:
    """Where the lock and the eval tool do not agree whether a case passed, or None. results: the case results of the completed runs
    by seq. exports: the files of a run by seq, where they are at hand; without them a receipt of most profiles holds only how many
    cases that were. runs: the word for a run. plan: the ID of the record, to say where the names are. show: how a name is written,
    or None for a text that holds nothing from a file."""
    counts = [value["tool_disagreements"] for value in results.values()]
    if not any(counts):
        return None
    tool, seen = _tool(lock["profile"]), {kind: Counter() for kind in _WORDS}
    for seq, value in results.items():
        if value["tool_disagreements"]:
            own = _own_verdicts(lock, value, (exports or {}).get(seq))
            if own is None:
                return _counts_only(counts, tool, runs, plan)
            for case, verdict, said in zip(lock["set"]["case_ids"], value["verdict"], own):
                if (verdict, said) in seen:
                    seen[verdict, said][case] += 1
    text = [_named(cases, len(counts), runs, _WORDS[kind], tool, show) for kind, cases in seen.items() if cases]
    return " ".join([*text, _way_on(lock, tool)])


def _counts_only(counts: list[int], tool: str, runs: str, plan: str | None) -> str:
    some = [count for count in counts if count]
    many = f"{min(some)} to {max(some)} cases" if min(some) != max(some) else _counted(some[0], "case")
    where = "" if len(counts) == 1 else f"In every {runs}, " if len(some) == len(counts) else f"In {len(some)} of the {len(counts)} {runs}s, "
    text = f"{where}{'your' if where else 'Your'} lock and {tool} do not agree whether {many} passed."
    return text + (f" To see which: tallylock score {plan[:8]}, in the repository that has the record." if plan else "")


def in_record(repo: Path, plan_id: str) -> str | None:
    """The same for a record in the folder, over all its completed runs. It reads the exports only when there is something to say."""
    from . import claims, ledger
    from .filesystem import Directory
    entries = ledger._read(repo, plan_id)[0]
    manifest, row, _ = claims.repo_attempts(repo, plan_id, entries)
    exports = {}
    for seq, value in row["case_results"].items():
        folder = Path(repo)/".tallylock"/"plans"/plan_id/"attempts"/f"run-{seq}"
        paths = [f"artifacts/{item['path']}" for item in value["source"]["files"]]
        # A redacted folder has no exports.
        if value["tool_disagreements"] and "tool" not in value and all((folder/path).is_file() for path in paths):
            with Directory(folder) as receipt:
                exports[seq] = [receipt.read(path, ledger._IMPORT_LIMIT) for path in paths]
    return disagree(manifest["metadata"]["tallylock_plan"]["lock"], row["case_results"], exports, _runs(entries, "run")) if row["case_results"] else None


def of_receipt(state: dict, runs: str = "run", show=named, at_hand: bool = True) -> str | None:
    """The same for a verified receipt file: with names when the file holds them or was exported with its outputs. at_hand: whether
    the reader can have the record itself, to look them up there."""
    from . import receipt
    lock = state["manifest"]["metadata"]["tallylock_plan"].get("lock")
    if lock is None or state["import"]["state"] != "consistent":
        return None
    results = state["import"]["case_results"]
    return disagree(lock, results, {seq: receipt.exports(state, seq) for seq, value in results.items() if value["tool_disagreements"]},
                    _runs(state["entries"], runs), state["doc"]["plan_id"] if at_hand else None, show)


def _runs(entries: list, word: str) -> str:
    """The word for a run that was counted. A failed one has no results, so beside it "every run" would say too much."""
    return word if all(entry["outcome"] == "completed" for entry in entries) else f"completed {word}"


def yardsticks(lock: dict, results: dict) -> dict:
    """What decides about each case over all runs of a side. results: the case results of the completed runs by seq. For each case: in how
    many runs it passed or failed, and its metrics by name, each with its thresholds and in how many of these runs that one decided. A
    metric that is marked flaky in all runs never decides and has no threshold here.

    A case that something else decided, such as an expectation, has no metric. One with nothing but errors and no metric, such as a crash
    before any ran, is not here: it counts as failed, and no metric can have been easier. No case is here when the metrics of a run are
    not on record: the other profiles never have them, and there can be more than a run holds."""
    found = {}
    for value in results.values():
        metrics = value.get("tool", {}).get("metrics")
        if metrics is None:
            return {}
        for case, word, own in zip(lock["set"]["case_ids"], value["verdict"], value["tool"]["case_metrics"]):
            decided = word in ("pass", "fail")
            if not own and not decided:
                continue
            runs, mine = found.get(case, (0, {}))
            found[case] = runs + decided, mine
            for metric in (metrics[place] for place in own):
                limits = mine.setdefault(metric["name"], {})
                if not metric["flaky"]:
                    limits[metric["threshold"]] = limits.get(metric["threshold"], 0) + decided
    return {case: (found[case][0], {name: dict(sorted(limits.items(), key=lambda item: _by_threshold(item[0]))) for name, limits in found[case][1].items()})
            for case in lock["set"]["case_ids"] if case in found}


def _by_threshold(limit: str | None) -> tuple:
    return limit is None, float(limit or 0), limit


def moved(was: dict, now: dict) -> list[tuple]:
    """What does not decide in the same way about the cases that both sides have, two results of yardsticks, the most cases first: the
    name of the metric, how it decided before and how it decides now, whether these are numbers, and in how many cases."""
    both, found = [(was[case], now[case]) for case in was if case in now], []
    for name in sorted({name for sides in both for _, own in sides for name in own}, key=lambda name: name.encode("utf-8")):
        alone, rest = Counter(), []
        for sides in both:
            before, after = ((runs, own.get(name)) for runs, own in sides)
            changes = _in_one_case(before, after)
            alone.update(changes)
            if not changes and before[0] and after[0]:
                rest.append((before, after))
        gone = all(name not in own for _, (_, own) in both)
        found += [(name, *change) for change in _in_all(rest, gone)] + [(name, *change, count) for change, count in alone.items()]
    return sorted(found, key=lambda change: -change[4])


def _in_one_case(before: tuple, after: tuple) -> list[tuple]:
    """How a metric decided before and how it decides now, and whether these are numbers, where one case alone shows a change. before,
    after: in how many runs the case passed or failed, and the thresholds of the metric, each with the number of these runs in which it
    decided. None: the metric is not there.

    Another threshold always counts. A metric that is gone or new counts when it decided in every run of one side, and in half of the runs
    of the other or fewer: the metrics of an agent's tools come and go with the path that it takes."""
    (runs, old), (others, new) = before, after
    if old and new and [*old] != [*new] or old and not new and runs in old.values() or new and not old and others in new.values():
        return [(in_words(old), in_words(new), False)]
    if not (old and new and runs and others):
        return []
    return [_numbers(old, limit, "in", count, runs, "run", new[limit], others) for limit, count in old.items()
            if count == runs and 2 * new[limit] <= others or new[limit] == others and 2 * count <= runs]


def _in_all(cases: list[tuple], gone: bool) -> list[tuple]:
    """The same for the results of many cases together, where no case alone shows a change, and in how many cases. Each threshold counts
    over the cases that have it in some run of one side or the other. It is named when its share of their results differs by a fifth or
    more, and by FEWEST_RESULTS or more on the side with more results. gone: no case has the metric now. Then it is named in however few results it
    decided (0.3.10): somebody can have taken it out."""
    limits, found = {limit: None for sides in cases for _, own in sides for limit in own or ()}, []
    for limit in sorted(limits, key=_by_threshold):
        mine = [sides for sides in cases if any(limit in (own or ()) for _, own in sides)]
        runs, others = (sum(sides[k][0] for sides in mine) for k in (0, 1))
        old, new = (sum((sides[k][1] or {}).get(limit, 0) for sides in mine) for k in (0, 1))
        apart = abs(old * others - new * runs)
        if gone and old or 5 * apart >= runs * others and apart >= FEWEST_RESULTS * min(runs, others):
            found.append((*_numbers(limits, limit, "decided in", old, runs, "result", new, others), len(mine)))
    return found


def _numbers(limits: dict, limit: str | None, words: str, old: int, runs: int, noun: str, new: int, others: int) -> tuple:
    which = f"{in_words([limit])} " if len(limits) > 1 else ""
    return f"{which}{words} {old} of {_counted(runs, noun)}", f"in {new} of {others}", True


def in_words(limits) -> str | None:
    """The thresholds of a metric. "" for one that never decides, None for one that is not there."""
    return None if limits is None else " and ".join("no threshold" if limit is None else limit for limit in limits)


def _change(name: str, was: str | None, now: str | None) -> str:
    """One metric that does not decide in the same way on both sides, in words."""
    if was and now:
        return f"{name} {was} before, {now} now"
    if was == "" or now == "":
        return f"{name} marked flaky {'now, not before' if was else 'before, not now'}"
    return f"{name} only {'before' if was else 'now'}"


_EASIER = "An easier metric can look like a better version, and a harder one like a worse version."


def metrics_unknown(before: dict, now: dict) -> str | None:
    """What to say when the metrics of a run are not in its case results, because they are more than those hold. before, now: the case
    results of the completed runs by seq. The other profiles never have them."""
    if not (before and now) or not any("tool" in value and value["tool"]["metrics"] is None for value in (*before.values(), *now.values())):
        return None
    from .imports.deepeval_v2 import MAX_ENTRIES, MAX_METRICS, MAX_NAME
    return ("The DeepEval metrics of your cases did not fit into the record of these runs, so this cannot show whether they changed. A run "
            f"holds up to {MAX_METRICS} different ones, with names of up to {MAX_NAME} characters, and up to {MAX_ENTRIES:,} for all its cases "
            f"together. {_EASIER} If one changed, look at that first.")


def metrics_changed(before_lock: dict, before: dict, now_lock: dict, now: dict, show=named) -> str | None:
    """What to say when the DeepEval metrics that decide about the cases of both sides are not the same, or None. before, now: as in
    metrics_unknown. Only locks of deepeval-test-run-v2 have the metrics on record. show: as in disagree."""
    found = moved(yardsticks(before_lock, before), yardsticks(now_lock, now))
    if not found:
        return None
    which = ""
    if show is not None:
        each = [f"{_change(show(name), old, new)} ({_counted(count, 'case')})" for name, old, new, _, count in found]
        more = f"; and {_counted(len(each) - SHOWN_METRICS, 'more change')}" if len(each) > SHOWN_METRICS else ""
        which = f": {'; '.join(each[:SHOWN_METRICS])}{more}"
    only_thresholds = all(old and new and not numbers for _, old, new, numbers, _ in found)
    what = "The thresholds of your DeepEval metrics" if only_thresholds else "The DeepEval metrics of your cases"
    return f"{what} are not the same on both sides{which}. {_EASIER} Look at that change first."
