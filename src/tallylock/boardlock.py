"""Plans with a lock on the Receipts Board (0.3): what is ranked against what, and what the record of a plan says.

A number on a card is a group of the plan's claim set, which the registry has checked, or the pass rate of one run in the
ledger. Whether two average pass rates are clearly apart is an answer of the noise rule's code. Plans under different
locks share no axis, no rank and no comparison. Names in a lock and in a setup come from strangers, so all of them go
through text.
"""
from __future__ import annotations

from collections import Counter
import json
import re
import unicodedata

from . import board, claims, evaltool, gatewords, importrow, noise, receipt, tally
from .imports import lock as locks
from .terminal import inside_quotes


COMPARED = ('<p class="note">Entries are compared by the average of their runs, not case by case. Two that are not clearly apart can '
            'still pass different cases.</p>\n')
DIGITS = 16  # Of a lock's digest. A stranger can match the first 8 of another lock by trying, but not 16.
NOT_RANKED = {"unknown": "the DeepEval metrics of {} did not fit into the record, so nobody knows them.",
              "varied": "the DeepEval metrics of {} are not the same in every run.",
              "errors": "some cases of {} have only errors or no result, so nobody can see which DeepEval metrics decide there."}
SHOWN = 4  # Conditions, and labels in one of them, that a card spells out. A lock may hold 16 with 32 labels each.
_TESTS = {">=": "is at least", ">": "is above", "<=": "is at most", "<": "is below", "==": "is"}
_SAME = str.maketrans("01i", "oll")


def text(value) -> str:
    """Text from a file: escaped, and with every character that a reader cannot see written out."""
    return board._cell(gatewords.visible(str(value)))


def _number(digits: str) -> str:
    return f"{int(digits):,}"


def _counted(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def note(some: bool) -> str:
    """What a visitor needs to know to read the records of plans with a lock. some: there are plain plans on the page too."""
    return (f'{"Some" if some else "These"} entries have a lock. It fixes the test cases and what counts as a pass before the first recorded run. '
            'Their score is the pass rate: the share of cases that passed.')


def figures(claim: str, summary: dict) -> dict:
    """The pass-rate line of a claim set under the names that tally.parse_claim gives a classic line."""
    rate = dict(claims.parse_set(claim))["pass_rate"]
    return {"best": summary["best_display"], "mean": "unscored" if rate["mean"] == "none" else rate["mean"], "half": rate["half"],
            **{name: int(rate[name]) for name in ("runs", "completed", "failed")}, "unscored": 0}


def details(claim: str, info: dict, attempts: claims.Attempts) -> dict:
    """What the row of a plan with a lock has beyond a plain one. Names with an underscore stay out of entries.json."""
    lock, groups = info["lock"], dict(claims.parse_set(claim))
    return {"lock": {"sha256": locks.digest(lock), "profile": lock["profile"], "pass_rule": lock["pass_rule"],
                     **{name: lock["set"][name] for name in ("name", "case_count", "tool_ref", "content_sha256")}},
            "_claims": groups, **dict(zip(("_metrics", "_unranked"), _measured(lock, attempts)))}


# What is ranked against what.

def _measured(lock: dict, attempts: claims.Attempts) -> tuple[tuple, str | None]:
    """The DeepEval metrics that decide about each case as (name, threshold), and None. Or why an entry has no rank. Strangers compete on
    a board, so what decides has to be known and the same in every run in which the case passed or failed. One that is marked flaky decides
    nothing. The other profiles have no metrics on record."""
    if lock["profile"] != "deepeval-test-run-v2":
        return (), None
    found = [set() for _ in lock["set"]["case_ids"]]
    for value in (attempts.results[seq] for seq in attempts.completed):
        if (metrics := value["tool"]["metrics"]) is None:
            return (), "unknown"
        for kinds, word, own in zip(found, value["verdict"], value["tool"]["case_metrics"]):
            if word in ("pass", "fail"):
                kinds.add(tuple((metrics[place]["name"], metrics[place]["threshold"]) for place in own if not metrics[place]["flaky"]))
    if any(len(kinds) > 1 for kinds in found):
        return (), "varied"
    return (tuple(next(iter(kinds)) for kinds in found), None) if all(found) else ((), "errors")


def groups(rows: list[dict]) -> list[list[dict]]:
    """The rankings of one test, each best first, and behind them the rows without a rank by the reason, in the order of their titles.
    Only what was measured in the same way shares a ranking: with the same recorded settings, as the board groups plain plans, and with
    the same DeepEval metrics. An easier test gives a higher score, so the best score does not decide which ranking stands on top: it is
    the one with the most entries, then the one with the oldest checked time, then the one with the lower score."""
    found = {}
    for row in sorted(rows, key=_mean, reverse=True):
        found.setdefault((row.get("_unranked") or "", board._benchmark_key(row["setup"]) or "", json.dumps(row.get("_metrics", ()))), []).append(row)
    order = sorted(found, key=lambda key: (key[0], -len(found[key]), *since(found[key])[:2], _mean(found[key][0]), key))
    return [sorted(found[key], key=lambda row: row["title"].casefold()) if key[0] else found[key] for key in order]


def _mean(row: dict):
    """The exact average pass rate; a plan without a completed run comes last."""
    mean = tally.statistics(row["_scores"])["mean"]
    return -1 if mean is None else mean


def _between(upper: dict, lower: dict) -> str:
    """apart, close or few: is the gap between two average pass rates, the higher one first, more than run-to-run noise?

    The run guard of the noise rule answers that from the pass rates of the runs. The rule's tests on single cases ask
    something else: did any case get worse? That is right for two versions of one system. Two different models never pass
    the same cases, so those tests call them apart even when they are equally good (measured in docs/METHODS.md)."""
    return {"agrees": "apart", "disagrees": "close", "not_possible": "few"}[noise.run_guard(upper["_scores"], lower["_scores"])]


def compare(rows: list[dict]) -> list[dict]:
    """Rank the rows with a lock in their groups, and give every pair that is not clearly apart for entries.json."""
    close = []
    sections = {}
    for row in rows:
        if "lock" in row:
            sections.setdefault(row["lock"]["sha256"], []).append(row)
    for section in sorted(sections.values(), key=since):
        for group in groups(section):
            for place, row in enumerate(group):
                row["_rank"], row["_against"] = "" if row["_unranked"] else place + 1, {}
                if row["_unranked"]:
                    continue
                for upper in group[:place]:
                    found = _between(upper, row)
                    upper["_against"][row["plan_id"]] = row["_against"][upper["plan_id"]] = found
                    if found == "close":
                        close.append({"kind": "tie", "label": "Averages not clearly apart", "plan_ids": [upper["plan_id"], row["plan_id"]]})
    return close


# One section.

def _listed(parts: list[str], word: str) -> str:
    return parts[0] if len(parts) == 1 else f"{', '.join(parts[:-1])} {word} {parts[-1]}"


def _condition(item: dict) -> str:
    source = "" if item["source"] == "any" else f"{item['source']} "
    if "test" in item:
        return f'the {source}score <bdi>{text(item["name"])}</bdi> {_TESTS[item["test"]]} {text(item["value"])}'
    labels = [f"<bdi>{text(label)}</bdi>" for label in item["label_in"][:SHOWN]]
    if len(item["label_in"]) > SHOWN:
        labels.append(f"{len(item['label_in']) - SHOWN} more")
    return f'the {source}label <bdi>{text(item["name"])}</bdi> is {_listed(labels, "or")}'


def passes_when(lock: dict) -> str:
    """The pass rule of a lock in words."""
    if lock["profile"] != "cases-jsonl-v1" and locks.own_verdict_rule(lock):
        return f"A case passes when {locks.PROFILES[lock['profile']]['tool']} says that it passed."
    conditions = lock["pass_rule"]["conditions"]
    parts = [_condition(item) for item in conditions[:SHOWN]]
    if len(conditions) > SHOWN:
        parts.append(f"{_counted(len(conditions) - SHOWN, 'more condition')} {'holds' if len(conditions) == SHOWN + 1 else 'hold'}")
    return f"A case passes when {_listed(parts, 'and')}."


def _settings(setup: dict | None) -> list[tuple[str, str]]:
    """The recorded settings that decide what is ranked together (board._benchmark_key), as the setup file has them, a digest
    by its first 12 characters."""
    setup = setup or {}
    harness, dataset = setup.get("harness") or {}, setup.get("dataset") or {}
    data = [("Dataset", dataset["sha256"])] if "sha256" in dataset else [("Dataset", dataset.get("name")), ("Dataset version", dataset.get("version"))]
    facts = [("Harness", harness.get("name")), ("Harness version", harness.get("version")), ("Prompt template", setup.get("prompt_template_sha256")),
             *data, *sorted((setup.get("decoding") or {}).items())]
    texts = [(name, value if isinstance(value, str) else json.dumps(value)) for name, value in facts if value is not None]
    return [(name, text[:12] if re.fullmatch("[0-9a-f]{40}|[0-9a-f]{64}", text) else text) for name, text in texts]


def _metrics(cases: tuple, names: set[str]) -> list[tuple[str, str]]:
    """What decides in one ranking, beside its settings, the most cases first. names: the metrics of all rankings of this lock."""
    count = Counter(text for own in cases for text in [f"“{inside_quotes(name)}” {limit or 'no threshold'}" for name, limit in own] or ["none"])
    texts = [f"{text} ({_counted(number, 'case')})" for text, number in sorted(count.items(), key=lambda item: (-item[1], item[0]))]
    if own := _names(cases):
        texts += [f"“{inside_quotes(name)}” in no case" for name in sorted(names - own)]
    return [("DeepEval metric", text) for text in texts]


def _names(cases: tuple) -> set[str]:
    return {name for own in cases for name, _ in own}


def _few(metrics: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """The first of them, and how many more there are: a file can hold 64."""
    more = len(metrics) - evaltool.SHOWN_METRICS
    return metrics[:evaltool.SHOWN_METRICS] + ([("DeepEval metrics", f"{more} more")] if more > 0 else [])


def _shared(lists: list[list]) -> list:
    return [item for item in lists[0] if all(item in other for other in lists)]


def _chips(facts) -> str:
    return "".join(f'<span class="chip">{text(name)} <b>{text(value)}</b></span>' for name, value in facts)


def axis(rows: list[dict]):
    """The board's axis for shares, at least 0.02 wide and inside the range that a share can have."""
    found = board._axis(rows)
    if found is None:
        return None
    low, high = found
    spare = max(0.0, 0.01 - (high - low) / 2)
    return max(0.0, low - spare), min(1.0, high + spare)


def about(rows: list[dict], lists: list[list[dict]]) -> str:
    """The lock of a test, for its description."""
    lock, score = rows[0]["lock"], next((row["score"] for row in rows if row["score"] is not None), None)
    return (f'<p class="rule">{passes_when(lock)}</p>\n<div>' + _chips([("Lock", lock["sha256"][:DIGITS]), ("Cases", f"{lock['case_count']:,}")]) + '</div>\n'
            + ("" if score is None else f'<p class="note">A pass rate of {score} means {float(score) * 100:.1f}%.</p>\n')
            + (COMPARED if any(len(group) > 1 and group[0]["_against"] for group in lists) else ""))


def settings(lists: list[list[dict]]) -> tuple[list[str], list[str], str]:
    """For each list of a test the line above it, for each ranking the words of its button, and the settings that all of them share."""
    names = set().union(*(_names(group[0].get("_metrics", ())) for group in lists))
    facts = [_settings(group[0]["setup"] if isinstance(group[0]["setup"], dict) else None) for group in lists]
    metrics = [_metrics(group[0].get("_metrics", ()), names) for group in lists]
    common, same = _shared(facts), _shared(metrics)
    lines, own = [], []
    for group, fact, deciding in zip(lists, facts, metrics):
        why, locked = group[0].get("_unranked"), "lock" in group[0]
        line = f'<p class="setting"><b>Not ranked:</b> {NOT_RANKED[why].format("this entry" if len(group) == 1 else "these entries")}</p>\n' if why else ""
        differ = [item for item in fact if item not in common]
        own.append((group[0]["setup"], differ, [item for item in deciding if item not in same], why))
        if len(lists) > 1:
            chips = _chips(differ + _few(own[-1][2]))
            said = f"not recorded {chips}" if group[0]["setup"] is None else chips or ("" if why else "differ in a detail that is not shown")
            line += f'<p class="setting">Settings: {said.strip()}</p>\n' if said else ""
        elif group[0]["setup"] is None:
            line += ('<p class="setting">No setup file was recorded here, so the prompt and the model settings are not known.</p>\n' if locked else
                     '<p class="setting">These entries recorded no setup file, so nothing says that they are of one test.</p>\n')
        lines.append(line)
    return lines, _labels([(setup, dict(differ), deciding) for setup, differ, deciding, why in own if not why]), _chips(common + _few(same))


def _labels(own: list[tuple]) -> list[str]:
    """Short words for the buttons that pick a list: one setting when it alone tells them apart, the temperature first, else all that differ."""
    # One that recorded no settings has a name of its own, and the others say only what differs among them.
    known = [facts for setup, facts, _ in own if setup is not None]
    own = [(setup, {name: value for name, value in facts.items() if any(name not in other or other[name] != value for other in known)}, deciding)
           for setup, facts, deciding in own]
    names = sorted({name for _, facts, _ in own for name in facts}, key=lambda name: (name != "temperature", name))
    for name in names:
        values = [facts.get(name) for _, facts, _ in own]
        found = [_short(f"{name[:1].upper()}{name[1:]} {value}") for value in values]
        if None not in values and len(set(found)) == len(found):
            return found
    found = []
    for setup, facts, deciding in own:
        parts = ["Settings not recorded"] if setup is None else [f"{name} {value}" for name, value in facts.items()]
        found.append(_short(", ".join(parts + [text for _, text in deciding]) or ("Settings recorded" if len(known) == 1 else "")))
    return [label if label and found.count(label) == 1 else f"{place}: {label}" if label else f"Settings {place}" for place, label in enumerate(found, 1)]


def _short(text: str) -> str:
    return text if len(text) <= 48 else f"{text[:47]}…"


# The order of the sections, and names that look the same.

def _name(rows: list[dict]) -> str:
    return rows[0]["lock"]["name"] if "lock" in rows[0] else board._benchmark_name(rows[0]["setup"])


def since(rows: list[dict]) -> tuple:
    """The place of a section among the others: its oldest timestamp that this check verified. Nobody gets one for the past, so
    a set that someone made up today does not come first. Sections without one come last, by name and then by lock."""
    moments = [receipt._moment(stamp) for row in rows for stamp in row["instant_timestamps"] if stamp["state"] == "verified"]
    return not moments, min(moments, default=("", 0)), _name(rows).casefold(), rows[0]["lock"]["sha256"] if "lock" in rows[0] else ""


def _look(name: str) -> str:
    """What is left of a name at a quick look: no case, spaces, signs or accents, one letter for 0 and o, and one for 1, i and l."""
    return "".join(char for char in unicodedata.normalize("NFKD", name) if char.isalnum()).casefold().translate(_SAME) or name


def _alike(one: str, other: str) -> bool:
    """Any letter that is not ASCII may stand for one that is, so no table of letters is needed. A false hit does no harm."""
    return len(one) == len(other) and all(a == b or a.isascii() != b.isascii() and (a + b).isalnum() for a, b in zip(one, other))


def _called(rows: list[dict], said: dict) -> set[str]:
    """Every name that a test goes by: the one on its closed line, and what its records call it."""
    recorded = {row["lock"]["name"] if "lock" in row else ((row["setup"] or {}).get("dataset") or {}).get("name") for row in rows}
    return {said.get("name") or _name(rows)} | recorded - {None}


def remarks(tests: list[dict], own: dict) -> list[str]:
    """For each test of the board what a visitor must know below its name: that another one goes by it too, by any name of the two.
    own: what the owner of the board says, by the digest of a test. Two plain tests say no such thing, because they often have one
    name, unless the owner speaks for one of them alone: then the other one must not pass for it."""
    found = [({_look(name) for name in _called(test["rows"], own.get(test["digest"], {}))}, "lock" in test["rows"][0], test["digest"] in own) for test in tests]
    notes = []
    for place, (names, locked, ours) in enumerate(found):
        twins = [other_locked for number, (others, other_locked, theirs) in enumerate(found) if number != place
                 and (locked or other_locked or ours != theirs) and any(_alike(name, other) for name in names for other in others)]
        why = "compare the lock" if locked else "this one has no lock" if any(twins) else "compare the dataset"
        notes.append('<p class="warn">Another benchmark on this board has the same name, or one that looks like it. They are not the same: '
                     f'{why}.</p>\n' if twins else "")
    return notes


# One card.

def _lowest(row: dict) -> str:
    return row["_claims"]["pass_rate"]["worst"]


def _money(groups: dict) -> str:
    """Cost per finished task as the claim says it."""
    if groups["pernone"]:
        return 'none <span class="by">(no task was finished)</span>'
    worst = ("one run finished no task" if groups["wnone"] else f'worst run {groups["wbound"] or ""}{groups["worst"]}')
    unknown = f', {_counted(int(groups["unknown"]), "case run")} with unknown cost' if int(groups["unknown"]) else ""
    return (f'{groups["pbound"] or ""}{groups["per"]} {groups["currency"]} <span class="by">({worst}{unknown}; '
            f'{"the task and its eval" if groups["scope"] == "task and eval" else "the task alone"})</span>')


def _human(groups: dict) -> str:
    """Human intervention rate as the claim says it."""
    missing = f', {_number(groups["missing"])} of them missing' if int(groups["missing"]) else ""
    return (f'{groups["rate"]} <span class="by">({_number(groups["needed"])} of {_number(groups["slots"])} case runs needed a '
            f'human{missing}; worst run {groups["worst"]})</span>')


def _facts(row: dict) -> str:
    found, rate = row["_claims"], row["_claims"]["pass_rate"]
    model = ((row["setup"] or {}).get("model") or {}).get("name")
    wide = [("Cost per finished task", _money(found["cost"]))] if "cost" in found else []
    if "intervention" in found:
        wide.append(("Human intervention rate", _human(found["intervention"])))
    facts = [("Runs", f'{_counted(row["runs"], "run")} of {_counted(row["lock"]["case_count"], "case")}, {row["failed"]:,} failed'),
             ("Case runs", f'{_number(rate["passed"])} of {_number(rate["slots"])} passed <span class="by">({_counted(int(rate["errors"]), "error")}, '
                           f'{_number(rate["missing"])} missing)</span>'),
              ("Lowest and highest run", f'{_lowest(row)} and {row["best"]} <span class="by">(not the score)</span>' if row["score"] else "none"),
              ("Model", text(model or "not recorded")), *board._origin(row)]
    return ('<dl class="facts">' + "".join(f'<div class="wide"><dt>{name}</dt><dd>{value}</dd></div>' for name, value in wide)
            + "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in facts) + "</dl>")


def _record(row: dict) -> str:
    """The board's time line. The command of a plan may hold any character, so those that a reader cannot see are written out."""
    return board._timeline({**row, "head": gatewords.visible(row["head"] or ""), "argv": [gatewords.visible(word) for word in row["argv"]]})


def _versus(row: dict, group: list[dict], names: dict) -> str:
    chips = []
    for other in [] if row["_unranked"] else group:
        if other is row:
            continue
        name, found = board._cell(names[other["plan_id"]]), row["_against"][other["plan_id"]]
        ahead = row["_rank"] < other["_rank"]
        css, text = {"apart": ("ahead", f"Ahead of {name} beyond noise") if ahead else ("", f"Behind {name} beyond noise"),
                     "close": ("tied", f"Not clearly apart from {name}"), "few": ("", f"Not enough runs to tell against {name}")}[found]
        chips.append(f'<span class="chip {css}">{text}</span>')
    return f'<div><h3>Average pass rate against the others here</h3><div class="versus">{"".join(chips)}</div></div>' if chips else ""


def panel(row: dict, group: list[dict], names: dict) -> list[str]:
    """The long record of one plan: its runs, its numbers, its lock, and all that stands behind them."""
    lock = row["lock"]
    return [board._every_run(row), _facts(row),
            f'<div><h3>The lock</h3><p class="rule"><span class="mono">{lock["sha256"][:DIGITS]}</span>, format {lock["profile"]}. '
            f'{passes_when(lock)}</p><p class="note">{" ".join(importrow.trust(lock, True)[:2])}</p></div>',
            f'<div><h3>Record</h3>{_record(row)}</div>', _versus(row, group, names), *board._to_check(row, "Claim set")]
