"""Plans with a lock on the Receipts Board (0.3): one section for each lock, one card for each plan.

A number on a card is a group of the plan's claim set, which the registry has checked, or the pass rate of one run in the
ledger. Whether two average pass rates are clearly apart is an answer of the noise rule's code. Plans under different
locks share no axis, no rank and no comparison. Names in a lock and in a setup come from strangers, so all of them go
through _text.
"""
from __future__ import annotations

from collections import Counter
import json
from math import ceil, floor
import re
import unicodedata

from . import board, claims, evaltool, gatewords, importrow, noise, receipt, tally
from .imports import lock as locks
from .terminal import inside_quotes


STYLE = """
.key.k-run::after { content: ""; position: absolute; top: 50%; left: 50%; transform: translate(-50%, -50%); width: 1px; height: 14px; background: var(--ink); }
.note.lock, .locked .note, .locked .by { color: var(--muted); }
.rule { margin: 0 0 12px; color: var(--muted); }
.rule bdi { color: var(--ink); font-weight: 600; }
.scale.ticks { display: block; position: relative; height: 1.3em; }
.ticks span { position: absolute; bottom: 0; transform: translateX(-50%); }
.ticks span::after { content: ""; position: absolute; top: 100%; left: 50%; width: 1px; height: 4px; background: var(--faint); }
.setting { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; margin: 22px 0 8px; font-size: 0.84rem; color: var(--muted); }
.setting b { color: var(--ink); font-weight: 600; }
.locked .axis, .locked details.entry > summary { grid-template-columns: 2.2rem minmax(0, 30%) minmax(0, 1fr) 9.6rem 1.4rem; }
.locked details.entry > summary { grid-template-areas: "rank title track nums chev" "rank count track nums chev"; gap: 2px 14px; }
.locked summary > .rank { grid-area: rank; } .locked summary > .chev { grid-area: chev; } .locked summary > .track { grid-area: track; }
.locked summary > .title { grid-area: title; align-self: end; min-width: 0; font-weight: 700; font-size: 1.02rem; line-height: 1.25; }
.locked summary > .nums { grid-area: nums; white-space: normal; }
.locked .nums .score { font-size: 1.6rem; font-weight: 800; letter-spacing: -0.02em; line-height: 1.15; }
.locked .nums .pm { display: inline-block; font-size: 0.9rem; white-space: nowrap; }
.count { grid-area: count; align-self: start; color: var(--muted); font-size: 0.84rem; line-height: 1.4; }
.bad { color: var(--bad); white-space: nowrap; }
.strip { height: 32px; }
.strip::before, .strip .band, .strip .mean { top: 25px; }
.strip i { position: absolute; top: 0; width: 1px; height: 17px; margin-left: -0.5px; background: var(--ink); opacity: 0.75; }
ol.each { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(6rem, 1fr)); gap: 2px 12px;
  font-size: 0.86rem; }
ol.each b { display: inline-block; min-width: 1.6em; color: var(--muted); font-weight: 400; font-size: 0.76rem; }
ol.each .bad { font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", system-ui, sans-serif; }
@media (max-width: 720px) {
  .locked .axis { grid-template-columns: 2rem minmax(0, 1fr) auto 1.2rem; }
  .locked details.entry > summary { grid-template-columns: 2rem minmax(0, 1fr) 1.2rem; gap: 2px 10px;
    grid-template-areas: "rank title chev" ". nums nums" ". count count" "track track track"; }
  .locked summary > .nums { text-align: left; }
  .locked .nums .bestnum { display: inline-block; margin-left: 8px; }
  .locked .setup { gap: 2px 14px; } .locked .setup .chip { padding: 0; border: 0; border-radius: 0; background: none; }
  .facts .wide { grid-column: 1 / -1; }
}
@media (forced-colors: active) { .strip i, .key.k-run::after, .ticks span::after { background: CanvasText; } }
"""
COMPARED = ('<p class="note">Entries are compared by the average of their runs, not case by case. Two that are not clearly apart can '
            'still pass different cases.</p>\n')
DIGITS = 16  # Of a lock's digest. A stranger can match the first 8 of another lock by trying, but not 16.
NOT_RANKED = {"unknown": "the DeepEval metrics of {} did not fit into the record, so nobody knows them.",
              "varied": "the DeepEval metrics of {} are not the same in every run.",
              "errors": "some cases of {} have only errors or no result, so nobody can see which DeepEval metrics decide there."}
ORDER = '<p class="note">Benchmarks are in the order of their oldest checked time, not of their scores.</p>\n'
SHOWN = 4  # Conditions, and labels in one of them, that a card spells out. A lock may hold 16 with 32 labels each.
_TESTS = {">=": "is at least", ">": "is above", "<=": "is at most", "<": "is below", "==": "is"}
_OUTCOMES = {"failed": "failed", "aborted": "aborted", "budget_exceeded": "over budget"}
_SAME = str.maketrans("01i", "oll")


def _text(value) -> str:
    """Text from a file: escaped, and with every character that a reader cannot see written out."""
    return board._cell(gatewords.visible(str(value)))


def _number(digits: str) -> str:
    return f"{int(digits):,}"


def _counted(number: int, noun: str) -> str:
    return f"{number:,} {noun}{'' if number == 1 else 's'}"


def note(some: bool) -> str:
    """What a visitor needs to know to read the cards of plans with a lock. some: there are plain plans on the page too."""
    return (f'<p class="note lock">{"Some" if some else "These"} entries have a lock. It fixes the test cases and what counts as a pass '
            'before the first recorded run. Their score is the pass rate: the share of cases that passed. Each thin mark is one '
            'run.</p>\n')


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


def _groups(rows: list[dict]) -> list[list[dict]]:
    """The rankings of one lock, each best first, and behind them the rows without a rank by the reason, in the order of their titles.
    Only what was measured in the same way shares a ranking: with the same recorded settings, as the board groups plain plans, and with
    the same DeepEval metrics. An easier test gives a higher score, so the best score does not decide which ranking stands on top: it is
    the one with the most entries, then the one with the oldest checked time, then the one with the lower score."""
    found = {}
    for row in sorted(rows, key=_mean, reverse=True):
        found.setdefault((row["_unranked"] or "", board._benchmark_key(row["setup"]) or "", json.dumps(row["_metrics"])), []).append(row)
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
    for section in board._sections([row for row in rows if "lock" in row]):
        for group in _groups(section):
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
        return f'the {source}score <bdi>{_text(item["name"])}</bdi> {_TESTS[item["test"]]} {_text(item["value"])}'
    labels = [f"<bdi>{_text(label)}</bdi>" for label in item["label_in"][:SHOWN]]
    if len(item["label_in"]) > SHOWN:
        labels.append(f"{len(item['label_in']) - SHOWN} more")
    return f'the {source}label <bdi>{_text(item["name"])}</bdi> is {_listed(labels, "or")}'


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
    return "".join(f'<span class="chip">{_text(name)} <b>{_text(value)}</b></span>' for name, value in facts)


def _axis(rows: list[dict]):
    """The board's axis, at least 0.02 wide and inside the range that a pass rate can have."""
    axis = board._axis(rows)
    if axis is None:
        return None
    low, high = axis
    spare = max(0.0, 0.01 - (high - low) / 2)
    return max(0.0, low - spare), min(1.0, high + spare)


def _scale(axis) -> str:
    """Two to five round numbers above a ladder, each at its place."""
    if axis is None:
        return ""
    low, high = (100 * end for end in axis)
    steps = {step: range(ceil(low / step - 1e-9), floor(high / step + 1e-9) + 1) for step in (1, 2, 5, 10, 20, 50)}
    step = min(steps, key=lambda step: abs(len(steps[step]) - 3))
    ticks = "".join(f'<span style="left:{board._at(axis, k * step / 100)}">{k * step / 100:.{2 if step % 10 else 1}f}</span>' for k in steps[step])
    return f'<div class="axis" aria-hidden="true"><span class="scale ticks num">{ticks}</span></div>\n'


def _as_percent(rows: list[dict]) -> str:
    score = rows[0]["score"]  # The best one: rows without a score come last.
    return "" if score is None else f'<p class="note">A pass rate of {score} means {float(score) * 100:.1f}%.</p>\n'


def section(index: int, rows: list[dict], used: set, remark: str) -> str:
    """One lock: its cases and pass rule, and on one axis a ladder for each ranking and for the entries without a rank."""
    lock, axis, groups = rows[0]["lock"], _axis(rows), _groups(rows)
    names = set().union(*(_names(group[0]["_metrics"]) for group in groups))
    facts, metrics = [_settings(group[0]["setup"]) for group in groups], [_metrics(group[0]["_metrics"], names) for group in groups]
    common, same = _shared(facts), _shared(metrics)
    parts = [f'<section class="bench locked">\n<h2>Benchmark {index}</h2>\n<p class="bench-title">{_text(lock["name"])}</p>\n{remark}'
             f'<p class="rule">{passes_when(lock)}</p>\n<div class="setup">'
             + _chips([("Lock", lock["sha256"][:DIGITS]), ("Cases", f"{lock['case_count']:,}")]) + '</div>\n'
             + board._closed_settings(_chips(common + _few(same))) + _as_percent(rows)
             + (COMPARED if any(len(group) > 1 and group[0]["_against"] for group in groups) else "")]
    for group, own, deciding in zip(groups, facts, metrics):
        why = group[0]["_unranked"]
        if why:
            parts.append(f'<p class="setting"><span><b>Not ranked:</b> {NOT_RANKED[why].format("this entry" if len(group) == 1 else "these entries")}</span></p>\n')
        if len(groups) > 1:
            chips = _chips([fact for fact in own if fact not in common] + _few([fact for fact in deciding if fact not in same]))
            said = f"not recorded {chips}" if group[0]["setup"] is None else chips or ("" if why else "differ in a detail that is not shown")
            parts.append(f'<p class="setting">Settings: {said.strip()}</p>\n' if said else "")
        elif group[0]["setup"] is None:
            parts.append('<p class="note">No setup file was recorded here, so the prompt and the model settings are not known.</p>\n')
        parts.append(_scale(axis))
        parts.append('<ol class="ladder">\n')
        names = board._short_titles(group)
        for place, row in enumerate(group):
            if place and not why:
                parts.append({"apart": '<li class="gap" aria-hidden="true"></li>\n',
                              "close": '<li class="tie-link">not clearly apart: the gap between the averages can be run-to-run noise</li>\n',
                              "few": '<li class="tie-link">not enough runs to tell these two apart</li>\n'}[
                                  row["_against"][group[place - 1]["plan_id"]]])
            parts.append(f'<li>{_card(row, [] if why else group, axis, names, board._slug(row["title"], used))}</li>\n')
        parts.append('</ol>\n')
    return "".join(parts) + '</section>\n'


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


def remarks(sections: list[list[dict]]) -> list[str]:
    """For each section what a visitor must know below its name: that another section goes by it too. Two sections of plain plans
    say no such thing: they often have one name and other settings."""
    found = [(_look(_name(rows)), "lock" in rows[0]) for rows in sections]
    notes = []
    for place, (name, locked) in enumerate(found):
        twin = any((locked or other_locked) and _alike(name, other) for number, (other, other_locked) in enumerate(found) if number != place)
        notes.append('<p class="warn">Another benchmark on this board has the same name, or one that looks like it. They are not the same: '
                     f'{"compare the lock" if locked else "this one has no lock"}.</p>\n' if twin else "")
    return notes


# One card.

def _strip(row: dict, axis) -> str:
    """The 95% range, one thin mark for every run with a pass rate, and their average."""
    if axis is None or row["score"] is None:
        return '<span class="track strip"></span>'
    band = "" if row["range"] is None else board._band(row, axis)
    marks = "".join(f'<i style="left:{board._at(axis, attempt["score"])}"></i>' for attempt in row["attempts"] if attempt["score"] is not None)
    return (f'<span class="track strip" role="img" aria-label="Runs from {_worst(row)} to {row["best"]}">{band}{marks}'
            f'<span class="mean" style="left:{board._at(axis, row["score"])}"></span></span>')


def _worst(row: dict) -> str:
    return row["_claims"]["pass_rate"]["worst"]


def _every_run(row: dict) -> str:
    """Each run by its number: its pass rate, or how it ended."""
    items = "".join(
        f'<li><b>{attempt["seq"]}</b>{attempt["score"]}</li>' if attempt["outcome"] == "completed" else
        f'<li class="bad"><b>{attempt["seq"]}</b>✕ {_OUTCOMES[attempt["outcome"]]}</li>' for attempt in row["attempts"])
    failed = (f'<div class="fails">{_counted(row["failed"], "run")} without a result: counted in the claim as failed, never averaged in.</div>'
              if row["failed"] else "")
    return f'<div><h3>Each run</h3><ol class="each num">{items}</ol>{failed}</div>'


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
    facts = [("Case runs", f'{_number(rate["passed"])} of {_number(rate["slots"])} passed <span class="by">({_counted(int(rate["errors"]), "error")}, '
                            f'{_number(rate["missing"])} missing)</span>'),
              ("Lowest and highest run", f'{_worst(row)} and {row["best"]} <span class="by">(not the score)</span>' if row["score"] else "none"),
              ("Model", _text(model or "not recorded")), *board._origin(row)]
    return ('<dl class="facts">' + "".join(f'<div class="wide"><dt>{name}</dt><dd>{value}</dd></div>' for name, value in wide)
            + "".join(f"<div><dt>{name}</dt><dd>{value}</dd></div>" for name, value in facts) + "</dl>")


def _record(row: dict) -> str:
    """The board's time line. The command of a plan may hold any character, so those that a reader cannot see are written out."""
    return board._timeline({**row, "head": gatewords.visible(row["head"] or ""), "argv": [gatewords.visible(word) for word in row["argv"]]})


def _versus(row: dict, group: list[dict], names: dict) -> str:
    chips = []
    for other in group:
        if other is row:
            continue
        name, found = board._cell(names[other["plan_id"]]), row["_against"][other["plan_id"]]
        ahead = row["_rank"] < other["_rank"]
        css, text = {"apart": ("ahead", f"Ahead of {name} beyond noise") if ahead else ("", f"Behind {name} beyond noise"),
                     "close": ("tied", f"Not clearly apart from {name}"), "few": ("", f"Not enough runs to tell against {name}")}[found]
        chips.append(f'<span class="chip {css}">{text}</span>')
    return f'<div><h3>Average pass rate against the others here</h3><div class="versus">{"".join(chips)}</div></div>' if chips else ""


def _card(row: dict, group: list[dict], axis, names: dict, slug: str) -> str:
    """The card of one plan: what it is, its pass rate, its runs, and behind them all that stands behind the number."""
    lock, shown = row["lock"], names[row["plan_id"]]
    if row["score"] is None:
        nums = '<span class="score">none</span><span class="bestnum">pass rate</span>'
    else:
        spread = "one run, no range" if row["range"] is None else f"± {row['range']}"
        nums = f'<span class="score">{row["score"]}</span><span class="pm">{spread}</span><span class="bestnum">pass rate</span>'
    ends = Counter(attempt["outcome"] for attempt in row["attempts"])
    failed = "".join(f', <span class="bad">✕ {ends[name]:,} {word}</span>' for name, word in _OUTCOMES.items() if ends[name])
    lacks = f', <span class="untimed">{row["_lacks"]}</span>' if row["_lacks"] else ""
    count = f'{_counted(row["runs"], "run")} of {_counted(lock["case_count"], "case")}{failed}{lacks}'
    panel = [f'<p class="fulltitle">{board._cell(row["title"])}</p>' if shown != row["title"] else "", board._in_browser(row), _every_run(row), _facts(row),
             f'<div><h3>The lock</h3><p class="rule"><span class="mono">{lock["sha256"][:DIGITS]}</span>, format {lock["profile"]}. '
             f'{passes_when(lock)}</p><p class="note">{" ".join(importrow.trust(lock, True)[:2])}</p></div>',
             f'<div><h3>Record</h3>{_record(row)}</div>', _versus(row, group, names), *board._to_check(row, "Claim set")]
    return (f'<details class="entry" id="{slug}"><summary><span class="rank">{row["_rank"]}</span><span class="title">{board._cell(shown)}</span>'
            f'<span class="nums num">{nums}</span><span class="count">{count}</span>{_strip(row, axis)}<span class="chev" aria-hidden="true"></span>'
            f'</summary><div class="panel"><div class="panel-in">{"".join(panel)}</div></div></details>')
