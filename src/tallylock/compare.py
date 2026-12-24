"""Compare two plans: setup fields, a Welch interval for the difference and plain verdicts."""
from __future__ import annotations

import base64
from decimal import ROUND_CEILING, ROUND_FLOOR, Decimal, localcontext
from fractions import Fraction
import hashlib
from itertools import zip_longest
import json
from pathlib import Path
import re
import shlex

from . import canonical, failures, ledger, registry as registry_module, tally
from .terminal import named


FORMAT = "tallylock.compare.v1"
_NO_CHANGES = hashlib.sha256(b"").hexdigest()
_COMMIT = re.compile(r"[0-9a-f]{40}(?:[0-9a-f]{24})?")
_COMMAND = 100  # The most characters of a command to show.
ENOUGH = 5  # Fewer runs give a range that is not reliable: docs/METHODS.md, "How often it is wrong".
_PLACES = Decimal("0.000001")


def _text(*parts):
    return " ".join(str(part) for part in parts if part is not None)


def _pair(section, *names):
    """A setup object's named values as text; None when the name or the object is missing."""
    def get(info):
        value = info.get("setup", {}).get(section)
        if not isinstance(value, dict) or names[0] not in value:
            return None
        return _text(*(value.get(name) for name in names))
    return get


def _sha(info):
    return info.get("setup", {}).get("dataset", {}).get("sha256")


def _fields(left: dict, right: dict) -> list[tuple[str, bool, object, object]]:
    """Each field as (name, blocks ranking, left value, right value); None means not recorded."""
    rows = []
    if _sha(left) and _sha(right):
        rows.append(("dataset", True, _sha(left), _sha(right)))
    else:
        rows.append(("dataset", True, _pair("dataset", "name", "version")(left), _pair("dataset", "name", "version")(right)))
    rows.append(("harness", True, _pair("harness", "name", "version")(left), _pair("harness", "name", "version")(right)))
    rows.append(("prompt template", True, left.get("setup", {}).get("prompt_template_sha256"),
                 right.get("setup", {}).get("prompt_template_sha256")))
    decoding = [info.get("setup", {}).get("decoding") for info in (left, right)]
    names = sorted(set(decoding[0] or {}) | set(decoding[1] or {}))
    if not names:
        rows.append(("decoding", True, None, None))
    for name in names:
        values = [None if not item or name not in item else (type(item[name]).__name__, item[name]) for item in decoding]
        rows.append((f"decoding.{name}", True, *values))
    rows.append(("model", False, _pair("model", "name", "revision")(left), _pair("model", "name", "revision")(right)))
    rows.append(("command", False, left.get("argv"), right.get("argv")))
    rows.append(("config files", False, left.get("configs"), right.get("configs")))
    rows.append(("code version", False, left.get("head"), right.get("head")))
    return rows


def _shown(value):
    return value[1] if isinstance(value, tuple) else value


def compare_setups(left: dict, right: dict) -> tuple[list[dict], list[dict]]:
    """Split the fields into differences and unknowns; matching fields are not listed."""
    mismatches, unknown = [], []
    for name, blocks, a, b in _fields(left, right):
        if a is None or b is None:
            unknown.append({"field": name, "missing": "both" if a is None and b is None else "left" if a is None else "right"})
        elif a != b:
            mismatches.append({"field": name, "left": _shown(a), "right": _shown(b), "blocks": blocks})
    return mismatches, unknown


def welch(left: list[Fraction], right: list[Fraction]) -> dict:
    """Exact mean difference and a 95% Welch interval; the table row never exceeds the real df."""
    a, b = tally.statistics(left), tally.statistics(right)
    diff = a["mean"] - b["mean"]
    parts = [a["variance"] / a["n"], b["variance"] / b["n"]]
    variance = parts[0] + parts[1]
    if variance == 0:
        df = a["n"] + b["n"] - 2
    else:
        df = int(variance * variance / (parts[0] ** 2 / (a["n"] - 1) + parts[1] ** 2 / (b["n"] - 1)))
    with localcontext() as context:
        context.prec = 40
        half = tally.t_quantile(df) * (Decimal(variance.numerator) / Decimal(variance.denominator)).sqrt()
        mean = Decimal(diff.numerator) / Decimal(diff.denominator)
        tied = abs(mean) <= half
        low, high = mean - half, mean + half
        shown = {"mean": (mean.quantize(_PLACES) + 0), "low": (low.quantize(_PLACES, rounding=ROUND_FLOOR) + 0),
                 "high": (high.quantize(_PLACES, rounding=ROUND_CEILING) + 0)}
    return {"difference": {name: str(value) for name, value in shown.items()}, "tied": tied, "df": df,
            "positive": diff > 0}


def changed(info: dict) -> bool:
    """Whether a plan was recorded with changes to tracked files that were in no commit."""
    return info.get("diff_sha256") != _NO_CHANGES


def apart(infos: list[dict]) -> list[list[str]]:
    """What tells plans apart that look the same by commit and command: the words for each."""
    out = [[] for _ in infos]
    for word, key in (("changes", "diff_sha256"), ("lock", "lock"), ("config", "configs"), ("setup", "setup")):
        found = [None if not info.get(key) else canonical.digest(info[key])[:8] for info in infos]
        if len(set(found)) > 1:
            for words, digest in zip(out, found):
                words.append(f"no {word}" if digest is None else f"{word} {digest}")
    if len({info["max_attempts"] for info in infos}) > 1:
        for words, info in zip(out, infos):
            words.append(f"at most {info['max_attempts']} runs")
    return out


def made_from(head: str | None, changes: bool, words: list[str]) -> list[str]:
    """From which commit a record was made, and what tells it apart from another one that looks the same. words: see apart. The
    digits behind "and changes" stand for the changes, where two records were made from one commit with different ones."""
    own = next((word for word in words if word.startswith("changes ")), None)
    which = "" if own is None else f" ({own.removeprefix('changes ')})"
    commit = [] if head is None else [f"commit {head[:8]}{f' and changes{which}' if changes else ''}"]
    return commit + [word for word in words if word != own]


def _commands(infos: list[dict]) -> list[list[str]]:
    """The two commands as somebody types them. Of a long one, the part where they begin to differ."""
    typed = [shlex.join(info["argv"]).replace("'{seed}'", "{seed}") for info in infos]
    start = max(0, next((place for place, (a, b) in enumerate(zip_longest(*typed)) if a != b), 0) - _COMMAND // 3)
    shown = [text if len(text) <= _COMMAND else f"{'...' if start else ''}{text[start:start + _COMMAND]}{'...' if text[start + _COMMAND:] else ''}"
             for text in typed]
    return [[f"command {text}"] for text in shown]


def sides(folder: Path, before: tuple[str, dict], now: tuple[str, dict], names: tuple[str, str], again: str) -> dict:
    """What is compared with what, for the report: a sentence for each side, which is the ID of its plan and the plan, and in
    order a warning when git shows that they are the wrong way round. again: the command with the two swapped."""
    from .share import comes_before
    infos = [info for _, info in (before, now)]
    heads = [info.get("head") if isinstance(info.get("head"), str) and _COMMIT.fullmatch(info["head"]) else None for info in infos]
    one_commit = heads[0] is not None and heads[0] == heads[1]
    words = (_commands(infos) if infos[0]["argv"] != infos[1]["argv"] else
             apart(infos) if one_commit and changed(infos[0]) == changed(infos[1]) else [[], []])

    def side(name, plan, head, more):
        return f"{name}: {', '.join([f'record {plan[0][:8]}', *made_from(head, changed(plan[1]), more)])}."
    text = " ".join(map(side, names, (before, now), heads, words))
    if one_commit and before[0] != now[0] and any(map(changed, infos)):
        text += " Git cannot say which of the two came first."
    order = None
    if comes_before(folder, infos[1], infos[0]):
        order = (f"The second one was recorded at commit {heads[1][:8]}, which comes before commit {heads[0][:8]} of the first one. If the two "
                 f"are the wrong way round, swap them: {again}")
    return {"sides": text, "order": order}


def plan_in(data: bytes) -> tuple[str, dict]:
    """The ID and the plan of a receipt file that passed its check."""
    doc = json.loads(data)
    return doc["plan_id"], json.loads(doc["plan"])["metadata"]["tallylock_plan"]


def results_in(data: bytes) -> dict[int, dict]:
    """The case results of the completed runs by seq, from a receipt file of a plan with a lock that passed its check."""
    doc = json.loads(data)
    done = [json.loads(line)["outcome"] == "completed" for line in doc["ledger"]]
    return {seq: json.loads(base64.b64decode(item["score_artifact"])) for seq, (item, ok) in enumerate(zip(doc["attempts"], done), 1) if ok}


def failures_in(data: bytes, after: int = 0) -> list[dict]:
    """Why runs behind ledger line `after` gave no results (see failures.groups), from a receipt file that passed its check."""
    doc = json.loads(data)
    lock = json.loads(doc["plan"])["metadata"]["tallylock_plan"].get("lock")
    return failures.groups(*([json.loads(line) for line in lines[after:]] for lines in (
        doc["ledger"], [item["result"] for item in doc["attempts"]])), profile=lock["profile"] if lock is not None else None)


def _metrics(sides: tuple, infos: tuple) -> dict:
    """What tallylock gate warns of too, for two plans of this repository."""
    from . import gate
    rows = [_as_the_gate_reads(side)["import"] for side in sides]
    if any(row["state"] != "consistent" for row in rows):  # A plan without a lock has no import at all.
        return {}
    return gate.metrics(infos[0]["lock"], rows[0]["case_results"], infos[1]["lock"], rows[1]["case_results"])


def _side(side):
    repo, plan_id = side
    summary, scores = tally.plan_detail(Path(repo), plan_id)
    info = ledger.load_plan(Path(repo), plan_id)["metadata"]["tallylock_plan"]
    return info, summary, scores


def _entry_side(folder: Path, plan_id: str):
    """A registry entry's side: from its receipt file when it is a receipt-file entry, else from its plan folder."""
    path = folder/registry_module.RECEIPT_FILE
    if not path.is_file():
        return _side((folder, plan_id))
    doc = json.loads(path.read_bytes())
    entries = [canonical.loads(line.encode("utf-8")) for line in doc["ledger"]]
    info = canonical.loads(doc["plan"].encode("utf-8"))["metadata"]["tallylock_plan"]
    return info, registry_module.receipt_summary(doc), tally._scores(entries)


def _minus(text: str) -> str:
    return text[1:] if text.startswith("-") else f"-{text}" if text.strip("0.") else text


def _how_often(scores_a: list[Fraction], scores_b: list[Fraction]) -> str:
    """How often chance alone gives a gap this large in either direction: twice the p that tallylock gate has for one."""
    from . import gatewords, noise
    low, high = sorted((scores_a, scores_b), key=lambda scores: tally.statistics(scores)["mean"])
    p = noise.welch(low, high, noise.SCORE)[0]["p"]
    if p is None:
        return "Every run on each side gave the same value, so run-to-run noise does not explain the gap."
    # p is rounded up, so its smallest value stands for every smaller one too.
    return ("With nothing changed, a gap this large in either direction shows up "
            f"{'at most' if p == '0.0001' else 'about'} {gatewords.chance(str(2 * Decimal(p)))}.")


def _as_the_gate_reads(side) -> dict:
    """A plan of this repository, as tallylock gate reads it from its receipt file."""
    from . import claims
    repo, plan_id = side
    entries, lines = ledger._read(Path(repo), plan_id)
    manifest, row, _ = claims.repo_attempts(repo, plan_id, entries)
    return {"doc": {"plan_id": plan_id, "ledger": [line.decode("utf-8") for line in lines]}, "manifest": manifest,
            "entries": entries, "import": row}


def _would_block(left, right, info_a: dict, info_b: dict, tied: bool, enough: bool = True) -> list[str]:
    """tallylock gate asks one question only, so it needs less evidence for a loss, and it wants some to let a version pass.
    Nobody should ship a version after "tied" that the gate then blocks. enough: nothing says yet that the runs are too few."""
    from . import gatewords, noise, noisecompare
    locked, new, found = [info.get("lock") is not None for info in (info_a, info_b)], right[1][:8], {}
    if locked[0] != locked[1] or left[1] == right[1]:  # The last lines say why the gate would not compare them.
        return []
    sides = [_as_the_gate_reads(side) for side in (left, right)]
    if not locked[0]:
        for direction in ("higher", "lower") if tied else ():
            found["score"] = noisecompare.compare_scores(*sides, direction, "0", noise.MIN_DETECTABLE, True)["score"]
            if found["score"]["state"] == "worse":
                return [f"If a {direction} score is better, tallylock gate says that plan {new} is worse. It asks only that one "
                        "question, and that takes less evidence than a comparison in both directions."]
    elif all(side["import"]["state"] == "consistent" for side in sides):
        found = noisecompare.compare_states(*sides, noise.MIN_DETECTABLE)

    def those(state):
        return " and the ".join(gatewords.TITLES[name] for name in ("pass_rate", "interventions", "cost", "score")
                                if (found.get(name) or {}).get("state") == state)
    if those("worse"):
        why = ("This comparison looks at the score only." if those("worse") == gatewords.TITLES["cost"] else
               "It compares case by case and asks only for a loss, and that takes less evidence.")
        return [f"tallylock gate says that the {those('worse')} of plan {new} got worse. {why}"]
    if enough and those("unknown"):
        return [f"tallylock gate would block plan {new} all the same, because these runs do not show that the {those('unknown')} "
                "held. It says what is missing."]
    return []


def _blocking_command(old: str, new: str, info_a: dict, info_b: dict, other_command: bool) -> list[str]:
    """The gate for these two plans, as it has to be typed; or why a gate would not compare them."""
    from . import receipt
    from .imports import lock as locks
    if old == new:
        return ["Both sides are the same plan, so tallylock gate would have no new runs to judge."]
    held, way, more = [info.get("lock") for info in (info_a, info_b)], "", []
    if (held[0] is None) != (held[1] is None):
        return ["Only one of the two plans has a lock, so tallylock gate would not compare them. Record both with the lock, or both "
                "without one."]
    if held[0] is None:
        way = " --score-direction higher" + (" --on-command-change accept" if other_command else "")
        more = ["Use --score-direction lower if a lower score is better."]
        if other_command:
            more.append("--on-command-change accept says that the command may differ, because it names what you compare, such as the "
                        "model.")
    elif locks.added_cases(*held) is None:
        return ["The two plans have different locks, so tallylock gate would not compare them. A new lock may only add cases. To see what "
                f"changed and how to compare them all the same: tallylock compare {old[:8]} {new[:8]} --claims"]
    else:
        more = [f"To see which cases moved: tallylock compare {old[:8]} {new[:8]} --claims"]
    return ["compare only informs, and its exit code is 0 either way. To block a release on this, write a receipt file of each "
            "plan with tallylock export PLAN_ID --format receipt, then run:",
            f"  tallylock gate {receipt.default_name(new)} --baseline {receipt.default_name(old)}{way}", *more]


def compare(left, right) -> dict:
    """Compare two (repo_root, plan_id) sides; never ranks across a blocking difference.

    The sentences speak of the right side, the newer plan. The numbers of difference stay left minus right."""
    (info_a, _, scores_a), (info_b, _, scores_b) = _side(left), _side(right)
    mismatches, unknown = compare_setups(info_a, info_b)
    blocking = [item for item in mismatches if item["blocks"]]
    plain = []
    difference = None
    old, new = left[1][:8], right[1][:8]
    if blocking:
        verdict = "not comparable"
        reasons = ", ".join(item["field"] for item in blocking)
        plain.append(f"These runs are not comparable: they differ in {reasons}.")
        plain.append("Scores from different setups should not be ranked against each other.")
    elif len(scores_a) < 2 or len(scores_b) < 2:
        verdict = "not enough runs to tell"
        plain.append("Each side needs at least 2 scored runs to tell a real difference from noise.")
        plain.append(f"Plan {old} has {len(scores_a)} scored {'run' if len(scores_a) == 1 else 'runs'} and plan {new} has {len(scores_b)}.")
        for (repo, plan_id), scores in ((left, scores_a), (right, scores_b)):
            why = failures.in_plan(Path(repo), plan_id, scores=True)
            if len(scores) < 2 and why:
                plain.append(" ".join(failures.sentences(why, len(scores) + sum(group["runs"] for group in why),
                                                         when=f" of plan {plan_id[:8]}", show=named)))
    else:
        result = welch(scores_a, scores_b)
        difference = result["difference"]
        if result["tied"]:
            verdict = "statistically tied"
            plain.append(f"Plan {new} and plan {old} are tied: their averages differ by no more than run-to-run noise.")
        else:
            verdict = "left is higher" if result["positive"] else "right is higher"
            up, answer = ("lower", "worse") if result["positive"] else ("higher", "better")
            plain.append(f"Plan {new} scored {up} than plan {old}, by more than run-to-run noise. "
                         f"If a higher score is better, it got {answer}.")
        plain.append(f"The average of plan {new} minus that of plan {old} is {_minus(difference['mean'])}, "
                     f"with a 95% range of {_minus(difference['high'])} to {_minus(difference['low'])}.")
        # Welch's test keeps to 5% with 5 or more runs a side. With 2 against 10 it was wrong in 9% of simulated pairs.
        few = min(((len(scores), plan) for scores, plan in ((scores_a, old), (scores_b, new))), key=lambda item: item[0])
        if few[0] < ENOUGH:
            plain.append(f"Plan {few[1]} has only {few[0]} scored runs, and a range from so few is not reliable. Record {ENOUGH} or more on "
                         "each side before you decide by it.")
        elif not result["tied"]:
            plain.append(_how_often(scores_a, scores_b))
        if verdict != "left is higher":
            plain += _would_block(left, right, info_a, info_b, result["tied"], few[0] >= ENOUGH)
    if unknown:
        names = ", ".join(item["field"] for item in unknown)
        plain.append(f"These settings are not recorded on one or both sides, so they are unknown: {names}.")
    soft = [item["field"] for item in mismatches if not item["blocks"]]
    if soft:
        plain.append(f"These also differ, which is fine if it is what you are comparing: {', '.join(soft)}.")
    if difference is not None:
        plain += _blocking_command(left[1], right[1], info_a, info_b, "command" in soft)
    told = sides(Path(left[0]), (left[1], info_a), (right[1], info_b), ("Before", "Now"), f"tallylock compare {new} {old}")
    told |= _metrics((left, right), (info_a, info_b))
    return {"format": FORMAT, **told, "comparable": not blocking, "mismatches": mismatches, "unknown": unknown,
            "difference": difference, "verdict": verdict, "plain": plain}


def groups_for_board(registry: Path, *, report: dict | None = None) -> list[dict]:
    """Tied pairs (comparable and within each other's noise) and warnings for mismatched pairs.

    Ties are reported pair by pair because a tie is not transitive: A may tie B and B tie C while A beats C.

    A warning is raised only for a pair that agrees on at least one ranking field but differs on
    another, because entries with nothing in common are simply different projects.

    Plans with a lock are left out: boardlock.compare does those, and only under one lock.
    """
    registry = Path(registry)
    report = registry_module.verify_registry(registry) if report is None else report
    ids = [item["plan_id"] for item in report["entries"] if item["ok"] and tally.claim_fields(item["entry"]["claim"]) is not None]
    sides = {plan_id: _entry_side(registry/"entries"/plan_id, plan_id) for plan_id in ids}
    ties, warnings = [], []
    for index, first in enumerate(ids):
        for second in ids[index + 1:]:
            info_a, _, scores_a = sides[first]
            info_b, _, scores_b = sides[second]
            mismatches, unknown = compare_setups(info_a, info_b)
            blocking = [item["field"] for item in mismatches if item["blocks"]]
            if blocking:
                shared = [name for name, blocks, a, b in _fields(info_a, info_b) if blocks and a is not None and a == b]
                if shared:
                    warnings.append({"kind": "warning", "plan_ids": [first, second],
                                     "label": f"Not comparable, so not ranked against each other (differs in {', '.join(blocking)})"})
            elif len(scores_a) >= 2 and len(scores_b) >= 2 and welch(scores_a, scores_b)["tied"]:
                ties.append({"kind": "tie", "label": "Statistical tie", "plan_ids": [first, second]})
    return ties + warnings
