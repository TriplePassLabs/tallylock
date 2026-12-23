"""Plain words for a tallylock.release-gate.v2 report (0.3 N-17 and A-5): reason sentences, the evidence lines under
the table and the pull request comment.

Sentences hold fixed English and numbers only. Case IDs are the only text from a file, and every one passes through
the caller's escape or a code span."""
from __future__ import annotations

from decimal import ROUND_CEILING, Decimal
from fractions import Fraction
import re

from .noise import SHOWN_CASES, fewest_lost, runs_needed


TITLES = {"pass_rate": "pass rate", "cost": "cost per finished task", "interventions": "human intervention rate",
          "score": "score"}
COMMENT_CASES = 10
COMMENT_FELL = ("worse",)  # The states of a claim for which the comment names the cases that got worse.
COMMENT_REASONS = 5
LOCK_CASES = 5
NAMED_RUNS = 10
# What to do after any change of the eval: the old commit alone would bring the old questions back.
AGAIN = ("the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing "
         "(the old prompt, model or code), and run it")
_URL = re.compile(r"https://[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?/[A-Za-z0-9._~/%?=&-]{0,900}(#[A-Za-z0-9._-]{0,100})?\Z")


def _fixed(value: Fraction, places: int) -> str:
    """A signed value with fixed decimals, rounded half to even as the claim lines do."""
    scaled = round(value * 10**places)
    whole, rest = divmod(abs(scaled), 10**places)
    return f"{'-' if scaled < 0 else ''}{whole}.{rest:0{places}d}"


def _places(name: str) -> int:
    return 6 if name == "cost" else 3


def between(name: str, evidence: dict) -> tuple[str, str]:
    """The two headline values with enough decimals to tell them apart. A cost that is only a lower bound is rounded down."""
    left, right = (Fraction(evidence["observed"][side]) for side in ("baseline", "candidate"))
    least = name == "cost" and evidence["at_least"]["candidate"]

    def shown(places):
        return _fixed(left, places), _fixed(Fraction(right * 10**places // 1, 10**places) if least else right, places)
    places = _places(name)
    while left != right and places < 9 and len(set(shown(places))) == 1:
        places += 1
    return shown(places)


def _percent(value: Decimal) -> str:
    return f"{format((value * 100).normalize(), 'f')}%"


def chance(p: str) -> str:
    """A p value as a percentage: whole from 10%, one decimal from 1%, else two; always rounded up."""
    value = Decimal(p)
    places = Decimal("0.01") if value >= Decimal("0.1") else Decimal("0.001") if value >= Decimal("0.01") else None
    return _percent(value if places is None else value.quantize(places, rounding=ROUND_CEILING))


def counted(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def _tolerance(name: str, evidence: dict) -> str | None:
    value = Decimal(evidence["tolerance"])
    if value == 0:
        return None
    return _percent(value) if name == "cost" else format(value.normalize(), "f")


def _move(name: str, evidence: dict) -> tuple[str, str]:
    """('fell', 'drop') or ('rose', 'rise'): the direction in which this claim got worse."""
    falls = name == "pass_rate" or name == "score" and evidence["direction"] == "higher"
    return ("fell", "drop") if falls else ("rose", "rise")


def _lead(name: str, evidence: dict) -> str:
    left, right = between(name, evidence)
    unit = " USD" if name == "cost" else ""
    least = "at least " if name == "cost" and evidence["at_least"]["candidate"] else ""
    return f"The {TITLES[name]} {_move(name, evidence)[0]} from {left} to {least}{right}{unit}"


# Test B in words for the two claims it covers: what a broken case did, what a fixed one did, and what they are called.
_BROKE = {"pass_rate": "passed every {side} run and no candidate run",
          "interventions": "needed a human in no {side} run and in every candidate run"}
_FIXED = {"pass_rate": "failed every baseline run and passed every candidate run",
          "interventions": "needed a human in every baseline run and in no candidate run"}
# The fixed ones that did not simply fail before.
_NOT_FIXED = {"no_result": {"pass_rate": "had no result in any baseline run and passed every candidate run",
                            "interventions": "had no result in any baseline run and needed a human in no candidate run"},
              "errored": {"pass_rate": "had an error or no result in every baseline run and passed every candidate run",
                          "interventions": "had an error or no result in every baseline run and needed a human in no candidate run"}}
_BREAK = {"pass_rate": "always passed broke", "interventions": "never needed a human now always needed one"}


def _broken(name: str, evidence: dict, side: str) -> str:
    return (f"{evidence['broken']['count']} of {counted(evidence['cases'], 'case')} "
            + _BROKE[name].format(side=side))


def _behind(name: str, evidence: dict, side: str) -> str:
    """How many cases are behind a drop of the average. The broken ones alone would look like the only ones."""
    broken, fell = evidence["broken"]["count"], evidence["fell"]["count"]
    if not fell:
        return f" {_broken(name, evidence, side)}." if broken else ""
    text = f" {broken + fell} of {counted(evidence['cases'], 'case')} {_moved(name, 'fell')} than before."
    return text + (f" {broken} of them {_BROKE[name].format(side=side)}." if broken else "")


def _often(test: dict, real: bool) -> str:
    """How often chance alone gives this result: from p, or from the level when the normal form decided. Welch's p is an
    estimate, which is too small when one side has few runs and the other many; the other tests are exact."""
    if test["method"] == "welch":
        return f"about {chance(test['p'])} of the time"
    if test["p"] is None:
        return f"{'less' if real else 'more'} than {chance(test['level'])} of the time"
    return f"{'at most' if real else 'as much as'} {chance(test['p'])} of the time"


def worse(name: str, evidence: dict, side: str) -> str:
    """claim_worse: what moved, and how often chance alone would do it."""
    test, noun, limit = evidence["test"], _move(name, evidence)[1], _tolerance(name, evidence)
    if evidence["observed"]["candidate"] is None:
        return (f"No candidate run finished a task, so the cost per finished task has no upper limit. The {side} runs "
                "finished some.")
    text = _lead(name, evidence) + (f", beyond the tolerance of {limit}" if limit else "")
    if name in _BROKE and "drop" not in evidence["causes"]:
        text += (f". {_broken(name, evidence, side)}, more than chance explains: with nothing changed, that many show "
                 f"up at most {chance(evidence['broken']['p'])} of the time.")
    elif test["method"] == "welch" and test["p"] is None:
        text += (". Every run on each side gave the same value, so run-to-run noise does not explain the "
                 f"{noun}.")
    else:
        text += (f". That is more than run-to-run noise: with nothing changed, a {noun} this large shows up "
                 f"{_often(test, True)}.")
        if name in _BROKE:
            text += _behind(name, evidence, side)
    return text


def disagree(evidence: dict) -> str | None:
    """N-8b and N-8c: the side whose runs do not agree with each other. Costs and scores have no such answer."""
    return (evidence.get("runs_disagree") or {}).get("side")


def _named_runs(runs: list[int]) -> str:
    """'run 3', 'runs 2 and 4' or, when there are many, the first ten and how many more."""
    shown = [str(number) for number in runs[:NAMED_RUNS]]
    more = [f"{len(runs) - NAMED_RUNS} more"] if len(runs) > NAMED_RUNS else []
    listed = [", ".join(shown), *more] if more else [", ".join(shown[:-1]), shown[-1]] if shown[1:] else shown
    return f"{'run' if len(runs) == 1 else 'runs'} {' and '.join(listed)}"


def _pulled(name: str, evidence: dict, side: str) -> str:
    """claim_unclear by N-8c: the average of the baseline is not one to compare with."""
    left, right = between(name, evidence)
    before, after = (Fraction(evidence["observed"][part]) for part in ("baseline", "candidate"))
    went = (f"stayed at {left}" if before == after else
            f"{'fell' if after < before else 'rose'} from {left} to {right}")
    runs, falls = evidence["runs_disagree"]["runs"], _move(name, evidence)[0] == "fell"
    return (f"The {TITLES[name]} {went}, but {_named_runs(runs)} of the {side} {'pulls' if len(runs) == 1 else 'pull'} "
            f"its average {'down' if falls else 'up'}.")


def _look_at(name: str, evidence: dict, side: str) -> str:
    """runs_disagree by N-8c: which runs, what they hide and what to do."""
    runs, falls = evidence["runs_disagree"]["runs"], _move(name, evidence)[0] == "fell"
    (are, them, those) = ("is", "it", "that run") if len(runs) == 1 else ("are", "them", "those runs")
    found = _named_runs(runs)
    return (f"{found[0].upper()}{found[1:]} of the {side} {are} far {'below' if falls else 'above'} its other runs. "
            f"Without {them}, this comparison would say that the {TITLES[name]} got worse. Check {those}, or record "
            f"the {side} again.")


def unclear(name: str, evidence: dict, side: str) -> str:
    """claim_unclear: it looks worse, and why that is not enough; or a baseline run hides that it would be."""
    test, noun, whose = evidence["test"], _move(name, evidence)[1], disagree(evidence)
    if test["method"] == "welch" and test["p"] is None:
        return f"{_lead(name, evidence)}, but the average over the runs did not get worse."
    if whose == "baseline":
        return _pulled(name, evidence, side)
    if whose == "candidate":
        return (f"{_lead(name, evidence)}. The {noun} is more than case noise explains, but only some of the runs show "
                "it.")
    return (f"{_lead(name, evidence)}. This check cannot tell it from noise: with nothing changed, a {noun} this large "
            f"shows up {_often(test, False)}.")


def too_few(name: str, evidence: dict, side: str, min_detectable: str, same_plan: bool, alone: bool = False) -> str:
    """too_few_runs: not enough runs, or a check too weak to call anything safe (N-2, N-7, N-8a, C-3). alone: the cost
    is the only claim in the way, so the sentence names the policy option too."""
    runs, what = evidence["runs"], "scored" if name == "score" else "completed"
    if min(runs.values()) < 3:
        again = (f" Both files hold the same plan, so only its runs after the {side}'s last one count for the "
                 "candidate.") if same_plan else ""
        return (f"Too few runs to judge: the {side} has {counted(runs['baseline'], f'{what} run')} and the candidate "
                f"has {runs['candidate']}, and each side needs at least 3.{again} Record 5 runs a side.")
    way = "Record more runs" + (", or pass --allow-unknown cost when the cost is not something to block on."
                                if alone else ".")
    if name == "cost" and min(evidence["compared_runs"].values()) < 3:
        usable = evidence["compared_runs"]
        return (f"Too few runs to judge the cost per finished task: {usable['baseline']} {side} and "
                f"{counted(usable['candidate'], 'candidate run')} finished a task with every cost known, and each side "
                f"needs at least 3. {way}")
    start = f"This check is too weak to say that the {TITLES[name]} held. That is not a finding that it got worse."
    if name in ("cost", "score"):
        noun, half = _move(name, evidence)[1], evidence["test"]["half_width"]
        return f"{start} The runs differ so much that a {noun} of {_up(half, name)} would look like noise. {way}"
    cases, broken = evidence["cases"], evidence["broken"]
    most = fewest_lost(cases, evidence["tolerance"], min_detectable)
    # Any other case that was not the same in every run can be one that counts next time.
    others = min(evidence["test"]["informative_cases"] - broken["count"], cases - most)
    enough = runs_needed(others, most, broken["level"])
    what = "broke outright" if name == "pass_rate" else "now always needed a human"
    return (f"{start} If {most} of {counted(cases, 'case')} {what}, it might not notice, and the policy asks it to. Record at least "
            f"{enough} runs a side to notice that.")


def _up(value: str, name: str) -> str:
    """A half width with the claim's decimals, rounded up, so no sentence promises more than the test can do."""
    places = _places(name)
    shown = _fixed(Fraction(-(-Fraction(value) * 10**places // 1), 10**places), places)
    return f"{shown} USD" if name == "cost" else shown


def unknown(evidence: dict, side: str) -> str:
    """claim_unknown: the 0.2 rules for costs that nobody recorded."""
    start = f"The cost per finished task could not be compared with the {side}'s"
    if evidence["observed"]["baseline"] is None:
        return f"{start}: no {side} run finished a task."
    who = side if evidence["at_least"]["baseline"] else "candidate"
    return f"{start}: the {who}'s cost is only a lower bound, because some tasks have no recorded cost."


def dataset_changed(side: str) -> str:
    """0.3.4: an easier check in that file looked like a better version, and nothing said that the file was another one."""
    start = "The dataset file that the runs recorded is not the same"
    if side == "anchor":
        return f"{start} in the anchor. The lock fixes which cases count, not what stands in that file."
    return (f"{start} on both sides. The lock fixes which cases count, not what stands in that file, so an easier question or check there "
            "can look like a better version. Look at that change first.")


def first(reasons: list[dict]) -> list[dict]:
    """The reasons to read before any other, because they can make the whole answer worthless."""
    return sorted((item for item in reasons if item["code"] in FIRST), key=lambda item: FIRST.index(item["code"]))


def blocks_first(reasons) -> list[dict]:
    """What blocks, then what warns, then the notes, each in the order in which the checks ran."""
    return sorted(reasons, key=lambda item: ("block", "warn", "note").index(item["severity"]))


def many_errors(count: dict) -> bool:
    """Whether so many results of a side are errors that nobody should read on before looking at them: one in ten."""
    return 0 < count["errors"] and count["results"] <= 10 * count["errors"]


def _errors_are(side: str, count: dict) -> str:
    return f"{count['errors']} of {count['results']} {side} results {'is an error' if count['errors'] == 1 else 'are errors'}"


def errors_first(side: str, count: dict) -> str:
    """The warning right under the answer. An error is no answer, but it counts as failed, and nothing else says so."""
    one = count["errors"] == 1
    if side == "candidate":
        return (f"{_errors_are(side, count)}: the eval got no answer or no score there. {'It counts' if one else 'They count'} as "
                "failed. Check the key, the service and its limits before you look at the cases.")
    again = " Record it again before you trust this answer." if side == "baseline" else ""  # An anchor is an old release.
    return f"{_errors_are(side, count)} and {'counts' if one else 'count'} as failed, so the {side} may look worse than it was.{again}"


def few_errors(compare: dict) -> list[str]:
    """The same as a quiet line, for a side with fewer."""
    return [f"{_errors_are(side, count)} and {'counts' if count['errors'] == 1 else 'count'} as failed."
            for side, count in compare.get("error_results", {}).items() if count["errors"] and not many_errors(count)]


def not_run(compare: dict):
    """What to add to each reason why a claim looks worse, for its evidence: once, that no candidate run has a result for
    some cases of the lock. Such a case counts as failed, but nobody ran it. A new lock ends the comparison, so whoever
    writes it has to know first whether anything else broke."""
    left = [compare["pass_rate"]["no_result"]["count"]] if "no_result" in (compare["pass_rate"] or {}) else []

    def words(evidence: dict) -> str:
        if not left or "no_result" not in evidence:
            return ""
        count = left.pop()
        return (f" {counted(count, 'case')} {'has' if count == 1 else 'have'} no result in any candidate run. "
                f"{'Was it' if count == 1 else 'Were they'} taken out of the eval? Then write a new lock, but first check "
                "whether anything else got worse: a new lock would hide it.")
    return words


def broken_hidden(name: str, evidence: dict, side: str) -> str:
    """cases_broken: test B found real breakage that the average hides (N-8)."""
    moved, noun = _move(name, evidence)
    why = (f"{moved} by no more than the tolerance of {_tolerance(name, evidence)}"
           if Fraction(evidence["observed"]["worse_by"]) > 0 else
           f"did not {'fall' if moved == 'fell' else 'rise'}, because other cases improved")
    return (f"{_broken(name, evidence, side)}, more than chance explains. The {TITLES[name]} {why}, so this is a "
            "warning and not a block. Look at these cases.")


def _held(name: str, evidence: dict) -> bool:
    """A change for the worse that is real by its own test and inside the tolerance (N-8). A test on single runs can be
    significant while the mean over the tasks did not get worse."""
    test = evidence["test"]
    return (evidence["state"] == "not_worse" and test is not None and test["significant"]
            and test.get("run_guard", "agrees") == "agrees" and Fraction(evidence["observed"]["worse_by"]) > 0)


def within_tolerance(name: str, evidence: dict) -> str:
    return (f"{_lead(name, evidence)}. This is a real {_move(name, evidence)[1]}, more than chance explains, but "
            f"inside the tolerance of {_tolerance(name, evidence)}.")


def notes(name: str, evidence: dict, side: str) -> list[tuple[str, str]]:
    """N-8 to N-8c: the warnings and the note a claim that is not worse may carry, as (code, sentence)."""
    if evidence["state"] == "worse" or evidence["test"] is None or min(evidence["runs"].values()) < 3:
        return []
    out = []
    if disagree(evidence) == "baseline":
        out.append(("runs_disagree", _look_at(name, evidence, side)))
    if disagree(evidence) == "candidate":
        out.append(("runs_disagree", f"The runs disagree with each other about the {TITLES[name]}, even without the "
                    "candidate's worst runs. Something such as an outage may have hit some of them. Run it again."))
    if name in _BROKE and evidence["broken"]["significant"]:
        out.append(("cases_broken", broken_hidden(name, evidence, side)))
    if _held(name, evidence):
        out.append(("drop_within_tolerance", within_tolerance(name, evidence)))
    return out


def better(name: str, evidence: dict) -> str:
    left, right = between(name, evidence)
    unit = " USD" if name == "cost" else ""
    word = "rose" if _move(name, evidence)[0] == "fell" else "fell"
    return f"The {TITLES[name]} {word} from {left} to {right}{unit}, more than run-to-run noise explains."


def _here(name: str, evidence: dict) -> str:
    """0.3.4: the drop of this comparison beside the smallest one that is no noise, when it is smaller and no test saw it. It
    gets more decimals when it would look like no drop, or like that number."""
    limit, noun = _up(evidence["test"]["half_width"], name), _move(name, evidence)[1]
    loss, found = Fraction(evidence["observed"]["worse_by"]), evidence["test"]["significant"] or name in _BROKE and evidence["broken"]["significant"]
    if not found and loss < Fraction(evidence["test"]["half_width"]):
        for places in range(_places(name), 10):
            shown = _fixed(loss, places)
            if 0 < Fraction(shown) < Fraction(limit):
                return f", and the {noun} here, {shown}, is under that"
    return ""


def _four_times(evidence: dict) -> str:
    left, right = evidence["runs"].values()
    return f"With {f'{4 * left} runs a side' if left == right else 'four times as many runs'}"


def _more_runs(name: str, evidence: dict) -> str:
    return f"{_four_times(evidence)} the limit would be about {_up(evidence['test']['half_width_4x'], name)}."


def _spread_thin(name: str, evidence: dict) -> str | None:
    """0.3.4: which drop can hide in the noise when it is spread over many cases. One of any size, when none is large enough
    or when the rate cannot move so far. The number was rounded up at the sixth decimal, so less than that is no difference."""
    test, rate, noun = evidence["test"], Fraction(evidence["observed"]["baseline"]), _move(name, evidence)[1]
    room, half, four = rate if name == "pass_rate" else 1 - rate, test["half_width"], test["half_width_4x"]
    if not room:
        return None
    if half is not None and Fraction(half) - room < Fraction(1, 10**6):
        return (f"A {noun} of the {TITLES[name]} under {_up(half, name)} can look like noise when it is spread over many "
                f"cases{_here(name, evidence)}. {_more_runs(name, evidence)}")
    if evidence["state"] == "worse":
        return None
    more = f" {_four_times(evidence)}, only one under about {_up(four, name)} could." if four is not None and Fraction(four) < room else ""
    return f"Spread over many cases, a {noun} of the {TITLES[name]} of any size can look like noise.{more}"


def could_see(tested: list[tuple[str, dict]]) -> str | None:
    """N-6a and N-17: what this check could have seen. A claim whose cost is not known has nothing to say here."""
    cases, missed, spread, more = [], [], [], []
    for name, evidence in tested:
        test = evidence["test"]
        if test is None or min(evidence["runs"].values()) < 3 or evidence["reason"] == "cost_unknown":
            continue
        if name in _BROKE:
            steady, enough = evidence["broken"]["steady"], test["would_notice"]
            if enough is not None and steady >= enough:
                cases.append(f"{enough} of {counted(evidence['cases'], 'case')} that {_BREAK[name]}")
            elif enough is not None and steady:
                missed.append(f"the {counted(steady, 'case')} that {_BREAK[name]}")
            more.append(_spread_thin(name, evidence))
        elif test["p"] is not None:
            score = name == "score"
            spread.append(f"a {_move(name, evidence)[1]} of the {TITLES[name]} under {_up(test['half_width'], name)} would look like "
                          f"noise{_here(name, evidence) if score else ''}")
            more.append(_more_runs(name, evidence) if score else None)
    parts = [", but ".join(f"it {verb} notice if {', or if '.join(found)}"
                           for verb, found in (("would usually", cases), ("might not", missed)) if found)] if cases or missed else []
    first = f"What this check could see: {', and '.join([*parts, *spread])}." if parts or spread else None
    return " ".join(text for text in (first, *more) if text) or None


def _tested(compare: dict | None) -> list[tuple[str, dict]]:
    """The claims that were compared, with their evidence."""
    if compare is None or compare["reason"] is not None:
        return []
    return [(name, compare[name]) for name in TITLES if compare[name] is not None]


def fewest_runs(compare: dict) -> int | None:
    return min((min(item["runs"].values()) for _, item in _tested(compare)), default=None)


def advice(compare: dict) -> str | None:
    """N-17: five runs a side."""
    fewest = fewest_runs(compare)
    return "Five runs a side can see smaller changes than three." if fewest in (3, 4) else None


_DID = {"pass_rate": "passed", "interventions": "needed a human"}
_WAYS = {"pass_rate": {"fell": "less often", "rose": "more often"}, "interventions": {"fell": "more often", "rose": "less often"}}


def _moved(name: str, key: str) -> str:
    """'passed less often' for the pass rate that fell, and so on."""
    return f"{_DID[name]} {_WAYS[name][key]}"


def _marks(evidence: dict) -> dict[str, str]:
    """What a list says beside a case that did not simply fail."""
    return {name: words for key, words in (("no_result", ": no result in any candidate run"),
                                           ("errored", ": an error or no result in every candidate run"))
            for name in evidence.get(key, {}).get("cases", ())}


def _case_lines(title: str, item: dict, limit: int, code, marks: dict | None = None) -> list[str]:
    left = item["count"] - min(limit, len(item["cases"]))
    return [title, *[f"- {code(name)}{(marks or {}).get(name, '')}" for name in item["cases"][:limit]],
            *([f"- and {left} more"] if left else [])]


def _moved_rows(evidence: dict, key: str, limit: int, code) -> list[str]:
    """The cases that moved one way, each with its counts."""
    item, runs = evidence[key], evidence["runs"]
    absent, erred = (evidence.get(cause, {}).get("cases", ()) for cause in ("no_result", "errored"))
    left = item["count"] - min(limit, len(item["cases"]))
    return [*[f"- {code(row['case'])}: {row['baseline']} of {counted(runs['baseline'], 'run')} before, "
              + ("no result now" if row["case"] in absent else
                 f"{row['candidate']} of {runs['candidate']} now{' (only errors or no result)' if row['case'] in erred else ''}")
              for row in item["cases"][:limit]], *([f"- and {left} more"] if left else [])]


def whole_lists(blocks: list[list[str]], way: str) -> list[str]:
    """The lines of these lists, and the way to the names when one of them is cut."""
    cut = any(re.fullmatch(r"- and \d+ more", block[-1]) for block in blocks)
    return [line for block in blocks for line in block] + ([f"To see up to {SHOWN_CASES} names of each list{way}"] if cut else [])


def same_results(count: int, side: str) -> str:
    return (f"{counted(count, 'candidate run')} gave the same results as {'an anchor' if side == 'anchor' else 'a baseline'} run, "
            "case by case. That is normal when most cases give the same answer every time. If it surprises you, check that the new "
            "version really ran and wrote a new results file.")


def lock_lines(reasons: list[dict], code) -> list[list[str]]:
    """lock_changed: the names of the cases that only one of the two locks has, a block for each kind."""
    blocks = []
    for item in reasons:
        side = "anchor" if item["code"].startswith("anchor_") else "baseline"
        for word, found in item.get("cases", {}).items():
            if found["count"]:
                title = f"{'Case that is' if found['count'] == 1 else 'Cases that are'} {word} since the {side} ({found['count']}):"
                blocks.append(_case_lines(title, found, LOCK_CASES, code))
    return blocks


def broken_title(name: str, broken: dict) -> str:
    one, real = broken["count"] == 1, broken["significant"]
    cases, end = "case" if one else "cases", ":" if real else ", which chance can do with this many runs:"
    if name == "pass_rate":
        return (f"{'Broken' if real else 'Possibly broken'} {cases} ({broken['count']}). {'It' if one else 'They'} "
                f"{_BROKE[name].format(side='baseline')}{end}")
    return (f"{cases.capitalize()} that now always need{'s' if one else ''} a human ({broken['count']}). "
            f"{'It' if one else 'They'} needed one in no baseline run and in every candidate run{end}")


def _none_broke(compare: dict, anchored: bool) -> list[list[str]]:
    """The first question about a pass rate that moved. It is no answer when no case could have broken. An anchor can have
    broken cases of its own, and a case that now always needs a human did not hold either."""
    rate, human = compare["pass_rate"], compare["interventions"]
    steady, cases, fell = rate["broken"]["steady"], rate["cases"], rate["fell"]
    if not steady:
        return []
    start = "" if human and human["broken"]["count"] else f"No case broke{' against the baseline' if anchored else ''}. "
    # A case that passed every baseline run and not every candidate run is on that list, unless the list was cut. A failed
    # attempt gave no results, and "every run" would count it as passed.
    every = (not fell["left_out"] and not compare["baseline"]["failed"] and not compare["candidate"]["failed"]
             and all(row["baseline"] < rate["runs"]["baseline"] for row in fell["cases"]))
    if every and 1 < steady == cases:
        return [[f"{start}All {cases} cases passed every run on both sides."]]
    many = f"All {cases} cases" if 1 < steady == cases else f"{steady} of {counted(cases, 'case')}"
    done = "completed " if compare["baseline"]["failed"] else ""
    return [[f"{start}{many} passed every {done}baseline run, and {'it' if steady == 1 else 'each of them'} passed "
             f"{'every candidate run too' if every else 'at least one candidate run'}."]]


def _moved_lines(name: str, evidence: dict, key: str, limit: int, code) -> list[str]:
    """Where to look when an average got worse (fell) or better (rose): the largest moves of single cases, which can be
    chance too."""
    count, other = evidence[key]["count"], "other " if evidence["broken" if key == "fell" else "fixed"]["count"] else ""
    title = f"{other}{'case' if count == 1 else 'cases'} that {_moved(name, key)} ({count})"
    return [f"{title[0].upper()}{title[1:]}. {'One' if count == 1 else 'The largest moves come first, and one'} case alone can also "
            "move by chance:", *_moved_rows(evidence, key, limit, code)]


def _shows_fell(evidence: dict, states: tuple[str, ...], brief: bool) -> bool:
    """One screen: the comment names the cases that got worse when none broke for sure."""
    return bool(evidence["fell"]["count"]) and evidence["state"] in states and not (brief and evidence["broken"]["significant"])


def fold(compare: dict | None, code) -> list[str]:
    """0.3.4: the cases that moved and that the comment does not name above, closed. Only fixed words and numbers stand
    between the tags, and the empty lines let GitHub read the lists as Markdown."""
    said, out, named = [], [], False
    for name, evidence in _tested(compare):
        if name not in _BROKE or evidence["broken"] is None:
            continue
        above = _shows_fell(evidence, COMMENT_FELL, True)
        named = named or above or bool(evidence["broken"]["count"] or evidence["fixed"]["count"])
        keys = [key for key in ("fell", "rose") if evidence[key]["count"] and not (key == "fell" and above)]
        if keys:
            said.append(", ".join(f"{evidence[key]['count']} {_moved(name, key) if key == keys[0] else _WAYS[name][key]}" for key in keys))
        for key in keys:
            title = _moved(name, key)
            out += [f"{title[0].upper()}{title[1:]}:", "", *_moved_rows(evidence, key, COMMENT_CASES, code), ""]
    if not out:
        return []
    return [f"<details><summary>{'Other cases' if named else 'Cases'} that moved ({'; '.join(said)}). One case alone can move by "
            "chance.</summary>", "", *out, "</details>", ""]


def state_word(item: dict) -> str:
    """The state as the tables show it."""
    if item["state"] == "unknown" and item["reason"] == "too_few_runs":
        return "not enough runs"
    return "better" if item.get("better") else item["state"].replace("_", " ")


def evidence_lines(compare: dict | None, code, limit: int, *, brief: bool = False, anchored: bool = False,
                   fell: tuple[str, ...] = ("worse", "unclear")) -> list[list[str]]:
    """Blocks of lines under the table: the broken cases, those that got worse, the newly fixed ones, and what the check
    could have seen. fell: the states that name the cases that got worse. brief is for the comment, and anchored says that
    a second comparison stands beside this one."""
    tested, blocks = _tested(compare), []
    for name, evidence in tested:
        if name not in _BROKE or evidence["broken"] is None:
            continue
        if evidence["broken"]["count"]:
            blocks.append(_case_lines(broken_title(name, evidence["broken"]), evidence["broken"], limit, code,
                                      _marks(evidence)))
        elif name == "pass_rate" and min(evidence["runs"].values()) >= 3 and not disagree(evidence):
            blocks += _none_broke(compare, anchored)
        if _shows_fell(evidence, fell, brief):
            blocks.append(_moved_lines(name, evidence, "fell", 5 if brief else limit, code))
        fixed = evidence["fixed"]
        others = [(fixed[key], words[name]) for key, words in _NOT_FIXED.items() if key in fixed]
        apart = {case for item, _ in others for case in item["cases"]}
        old = {"count": fixed["count"] - sum(item["count"] for item, _ in others), "cases": [case for case in fixed["cases"] if case not in apart]}
        for item, words in ((old, _FIXED[name]), *others):
            if item["count"]:
                title = f"{counted(item['count'], 'case')} {words}"
                blocks.append(_case_lines(f"{title}:", item, limit, code, _marks(evidence)) if not brief else [f"{title}."])
        if evidence["better"] and evidence["rose"]["count"] and not brief:
            blocks.append(_moved_lines(name, evidence, "rose", limit, code))
    if tested and (quiet := few_errors(compare)):
        blocks.append(quiet)
    seen = [text for text in (could_see(tested), advice(compare) if tested else None) if text]
    return [*blocks, seen] if seen else blocks


def _but(tested: list[tuple[str, dict]]) -> str:
    """The cases that really broke while the average did not (test B is significant), or that gave no answer at all."""
    for name, item in tested:
        if name in _BROKE and item["broken"] and item["broken"]["significant"]:
            count, (absent, erred) = item["broken"]["count"], (item.get(key, {}).get("broken", 0) for key in ("no_result", "errored"))
            what = (f"{'has' if count == 1 else 'have'} no result" if absent == count else
                    "gave only errors or no result" if absent + erred == count else
                    "broke" if name == "pass_rate" else f"now always {'needs' if count == 1 else 'need'} a human")
            return f" overall, but {counted(count, 'case')} {what}"
    return ""


def _whose_runs(report: dict) -> str | None:
    """N-8b and N-8c for the headline: whose runs do not agree with each other. An average of such runs is no answer,
    whatever it says."""
    compared = (("baseline", report["compare"]), ("anchor", (report.get("anchor") or {}).get("compare")))
    found = [side if whose == "baseline" else "the candidate" for side, compare in compared
             for whose in (disagree(item) for _, item in _tested(compare)) if whose]
    if not found:
        return None
    return ("the runs disagree with each other" if "the candidate" in found else
            f"the {found[0]} runs disagree with each other")


def headline(report: dict) -> str:
    """A-5: better, worse, no clear change or not enough runs; or what is more important than that."""
    compare, states = report["compare"], report["claims"].values()
    # A claim that --allow-unknown waives does not speak for the whole check.
    codes = {item["code"] for item in report["reasons"] if item["severity"] == "block"}
    if report["verdict"] == "recorded":
        return "recorded, not compared"
    if "worse" in states:
        return "worse"
    if "anchor_claim_worse" in codes:
        return "worse than the anchor"
    tested = _tested(compare)
    if not tested:
        return "not compared"
    if "too_few_runs" in codes or all(item["state"] == "unknown" for _, item in tested):
        return "not enough runs"
    if "claim_unknown" in codes:
        return "the cost is not known"
    if _whose_runs(report):
        return _whose_runs(report)
    for name, item in tested:
        if _held(name, item):
            return f"a real {_move(name, item)[1]}, inside your tolerance"
    answer = "better" if "unclear" not in states and any(item["better"] for _, item in tested) else "no clear change"
    return answer + _but(tested)


# The code points a reader cannot see, or that show text in another order: tests/vectors/display/invisible.json and
# docs/PROTOCOL.md hold the same list, and so does the verify page.
INVISIBLE = ((0x0000, 0x001F), (0x007F, 0x00A0), (0x00AD, 0x00AD), (0x034F, 0x034F), (0x061C, 0x061C),
             (0x115F, 0x1160), (0x1680, 0x1680), (0x17B4, 0x17B5), (0x180B, 0x180F), (0x2000, 0x200F),
             (0x2028, 0x202F), (0x205F, 0x206F), (0x2800, 0x2800), (0x3000, 0x3000), (0x3164, 0x3164),
             (0xD800, 0xDFFF), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF), (0xFFA0, 0xFFA0), (0xFFF0, 0xFFFB),
             (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF))
_INVISIBLE = re.compile("[" + "".join(f"\\U{first:08x}-\\U{last:08x}" for first, last in INVISIBLE) + "]")


def visible(text: str) -> str:
    """Text from a file with every invisible character written as \\u{XXXX}."""
    return _INVISIBLE.sub(lambda match: f"\\u{{{ord(match.group()):04X}}}", text)


def code_span(value: str) -> str:
    """Escaped text as a code span: GitHub reads no mention, link, reference or HTML inside one."""
    longest = max((len(run) for run in re.findall(r"`+", value)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if value[:1] in ("`", " ") or value[-1:] in ("`", " ") or not value else ""
    return f"{fence}{pad}{value}{pad}{fence}"


def unlinked(text: str) -> str:
    """GitHub turns www.x.y into a link; a backslash before the dot stops that. A reason may name a release tag, which
    holds only letters, digits and . _ + / -."""
    return re.sub(r"\.(?=[A-Za-z])", r"\\.", text)


def _link(text: str, url) -> str | None:
    return f"[{text}]({url})" if isinstance(url, str) and _URL.fullmatch(url) else None


def comment(report: dict, figures: dict, plain, escape) -> str:
    """A-5: one screen of Markdown for a pull request. The first line is the headline and nothing else; equal results
    and other notes are left to the summary. plain writes characters from a file that a reader cannot see as escapes,
    escape does the same and Markdown too."""
    def code(value):
        return code_span(plain(value))

    compare, context = report["compare"], report["context"] or {}
    tested = _tested(compare)
    done = {"pass": "check passed", "blocked": "check blocked", "recorded": "nothing blocked"}[report["verdict"]]
    out = [f"### TallyLock ({report['policy']['name']}): {headline(report)}, {done}", ""]
    for item in first(report["reasons"]):
        out += [f"Warning: {item['detail']}", ""]
    main = blocks_first(item for item in report["reasons"] if item["code"] in _LEAD)
    good = [better(name, item) for name, item in tested if item["better"]]
    lead = list(dict.fromkeys(item["detail"] for item in main)) + good
    if not lead and tested and "unknown" not in report["claims"].values():
        moved = any(Fraction(item["observed"]["worse_by"]) > 0 for _, item in tested)
        # Not "nothing": a case or a run can get worse while the others make up for it.
        lead = [f"No average got worse{' by more than its tolerance' if moved else ''}."]
    for text in lead:
        out += [text, ""]
    if tested:
        out += ["| | Baseline | Candidate | Change | Result |", "|---|---|---|---|---|"]
        for name, item in tested:
            change = "none"
            if item["observed"]["worse_by"] is not None:
                move = Fraction(item["observed"]["candidate"]) - Fraction(item["observed"]["baseline"])
                change = ("+" if move > 0 else "") + _fixed(move, _places(name))
            shown = [figures.get(side, {}).get(name, ("none",))[0] for side in ("baseline", "candidate")]
            cells = [TITLES[name], *shown, change, state_word(item)]
            out.append("| " + " | ".join(cells) + " |")
        runs = compare["pass_rate"] or compare["score"]
        cases = f" of {counted(runs['cases'], 'case')}" if "cases" in runs else ""
        added = [f" {item['detail']}" for item in report["reasons"] if item["code"] == "cases_added"]
        out += ["", f"{counted(runs['runs']['baseline'], 'baseline run')} and "
                    f"{counted(runs['runs']['candidate'], 'candidate run')}{cases}.{''.join(added)}", ""]
    for block in evidence_lines(compare, code, COMMENT_CASES, brief=True, anchored=report["anchor"] is not None, fell=COMMENT_FELL):
        out += [*([" ".join(block)] if not block[-1].startswith("- ") else [block[0], "", *block[1:]]), ""]
    out += fold(compare, code)
    rest = [item for item in report["reasons"] if item not in main and item["severity"] != "note" and item["code"] not in FIRST]
    rest = blocks_first(rest)
    if rest:
        words = {"block": "Blocked", "warn": "Warning"}
        out += [f"- {words[item['severity']]}: {unlinked(escape(item['detail'], 1000))}"
                for item in rest[:COMMENT_REASONS]]
        if len(rest) > COMMENT_REASONS:
            out.append(f"- and {len(rest) - COMMENT_REASONS} more in the job summary")
        out.append("")
    for block in lock_lines(report["reasons"], code):
        out += [block[0], "", *block[1:], ""]
    links = (_link("Receipt", context.get("receipt_url")), _link("Run", context.get("run_url")))
    facts = [link for link in links if link]
    for side in ("baseline", "candidate"):
        info, tag = report[side], context.get("baseline_tag") if side == "baseline" else None
        if info is not None and info["plan_id"] is not None:
            where = f" at commit {info['head'][:8]}" if info["head"] is not None else ""
            facts.append(f"baseline: {own_run(context['baseline_branch'], info['head'], code)}"
                         if side == "baseline" and context.get("baseline_branch") else
                         f"{side} {code(tag) if tag else 'plan ' + info['plan_id'][:8]}{where}")
    if report["anchor"] is not None and report["anchor"]["plan_id"] is not None:
        tag = context.get("anchor_tag")
        facts.append(f"anchor {code(tag) if tag else 'plan ' + report['anchor']['plan_id'][:8]}")
    out.append(" · ".join(facts))
    if report["earlier_verdicts"]:
        out += ["", "Earlier checks of this commit:", "",
                *[f"- run {item['run_id']}, attempt {item['run_attempt']}: {_VERDICTS[item['verdict']]}"
                  for item in report["earlier_verdicts"]]]
    return "\n".join(out) + "\n"


def own_run(branch: str, head: str | None, show) -> str:
    """A-2: what a branch baseline is. The caller took it from the artifact of that run."""
    where = f" at {head[:8]}" if head is not None else ""
    return f"the receipt recorded by this repository's own run on {show(branch)}{where}"


_LEAD = ("claim_worse", "anchor_claim_worse", "claim_unclear", "runs_disagree", "anchor_runs_disagree", "too_few_runs",
         "claim_unknown", "cases_broken", "drop_within_tolerance")
# Said right under the answer, in this order, so nobody reads the cases first.
FIRST = ("errors", "anchor_errors", "dataset_changed")
_VERDICTS = {"pass": "passed", "blocked": "**blocked**", "recorded": "recorded, not compared",
             "no_answer": "no answer"}


_REASONS = {"not_valid": "a receipt file is broken, or its import rows are inconsistent",
            "no_lock": "a receipt file has no lock",
            "different_lock": "the two receipt files were built from different locks",
            "forked_ledger": "both files hold the same plan, and the baseline's ledger is not an earlier copy of the "
                             "candidate's"}


def no_receipt(sides: list[str]) -> str:
    """Which sides of a comparison are no receipt file at all, and what writes one."""
    from .receipt import WRITES_ONE
    who = " and ".join(f"the {side}" for side in sides)
    return f"{who} {'is not a receipt file' if len(sides) == 1 else 'are not receipt files'}. {WRITES_ONE}"


def compare_lines(report: dict, plain, foreign: tuple | list = ()) -> list[str]:
    """The terminal form of compare --claims with the noise rule. foreign: the sides that are no receipt file."""
    if report["reason"] is not None:
        why = no_receipt(foreign) if foreign else f"{_REASONS[report['reason']]}."
        return [f"Not comparable: {why}", f"Exit code {report['code']}: nothing was compared."]
    lines, absent = [f"Warning: {errors_first(side, count)}" for side, count in report.get("error_results", {}).items()
                     if many_errors(count)], not_run(report)
    if report.get("dataset_changed"):
        lines.append(f"Warning: {dataset_changed('baseline')}")
    for name, item in _tested(report):
        word = "better" if item["better"] else item["state"].replace("_", " ")
        text = (worse(name, item, "baseline") if item["state"] == "worse" else
                unclear(name, item, "baseline") if item["state"] == "unclear" else
                unknown(item, "baseline") if item["reason"] == "cost_unknown" else
                too_few(name, item, "baseline", report["min_detectable"], report["same_plan"])
                if item["state"] == "unknown" else
                better(name, item) if item["better"] else "{} before, {} after.".format(*between(name, item)))
        title = TITLES[name]
        lines.append(f"{title[0].upper()}{title[1:]}: {word}. {text}{absent(item) if item['state'] in ('worse', 'unclear') else ''}")
        for code, text in notes(name, item, "baseline"):
            lines.append(f"{'Note' if code == 'drop_within_tolerance' else 'Warning'}: {text}{absent(item) if code == 'cases_broken' else ''}")
    lines += [line for block in evidence_lines(report, plain, SHOWN_CASES, fell=("worse", "unclear", "not_worse"))
              for line in block]
    if report["added_cases"]:
        one = report["added_cases"] == 1
        lines.append(f"{counted(report['added_cases'], 'case')} {'is' if one else 'are'} new in the candidate. The baseline does not "
                     f"have {'it, so it was' if one else 'them, so they were'} not compared.")
    for side in ("baseline", "candidate"):
        counts = report[side]
        lines.append(f"{side.capitalize()}: {counted(counts['runs'], 'run')}, {counts['completed']} completed, "
                     f"{counts['failed']} failed.")
    whose = _whose_runs({"compare": report})
    lines.append(f"Exit code 0: nothing is worse beyond the noise{f', but {whose}' if whose else ''}."
                 if report["code"] == 0 else
                 f"Exit code {report['code']}: at least one result is worse or unknown.")
    return lines
