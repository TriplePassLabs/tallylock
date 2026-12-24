"""Plain words for a tallylock.release-gate.v2 report (0.3 N-17 and A-5): reason sentences and the evidence lines under
the table. The pull request comment has words of its own, in gatecomment.py.

Sentences hold fixed English and numbers only. Case IDs are the only text from a file, and every one passes through
the caller's escape or a code span."""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction
from math import ceil
from pathlib import PurePosixPath, PureWindowsPath
import re

from . import failures
from .imports import lock as locks
from .noise import FEWEST_RUNS, SHOWN_CASES, fewest_lost, runs_needed
from .terminal import named


TITLES = {"pass_rate": "pass rate", "cost": "cost per finished task", "interventions": "human intervention rate",
          "score": "score"}
_NEW_RECORD = "tallylock run --new-record"
COMMENT_CASES = 10
LOCK_CASES = 5
OUTSIDE = 10  # Cases of the results that the lock does not have (0.3.10; five before).
NAMED_RUNS = 10
# What to do after any change of the eval: the old commit alone would bring the old questions back.
AGAIN = ("the old version again with the new eval: keep the new test cases and the new lock, put back only what you are testing "
         "(the old prompt, model or code), and run it")


def _fixed(value: Fraction, places: int) -> str:
    """A signed value with fixed decimals, rounded half to even as the claim lines do."""
    scaled = round(value * 10**places)
    whole, rest = divmod(abs(scaled), 10**places)
    return f"{'-' if scaled < 0 else ''}{whole}.{rest:0{places}d}"


def _places(name: str) -> int:
    return 6 if name == "cost" else 3


def _least(value: Fraction, bound: bool, places: int) -> str:
    """A value with fixed decimals, rounded down when it is only a lower bound."""
    return _fixed(Fraction(value * 10**places // 1, 10**places) if bound else value, places)


def rates(*values: Fraction) -> tuple[str, ...]:
    """Shares in percent with one decimal, or with as many as it takes: two that differ never look the same, and only all or
    nothing reads as 100.0% or 0.0%."""
    for places in range(1, 8):
        shown = [_fixed(value * 100, places) for value in values]
        if len({*shown}) == len({*values}) and all(value in (0, 1) or Fraction(text) not in (0, 100)
                                                   for value, text in zip(values, shown)):
            break
    return tuple(f"{text}%" for text in shown)


def between(name: str, evidence: dict) -> tuple[str, str]:
    """The two headline values with enough decimals to tell them apart. A cost that is only a lower bound is rounded down."""
    sides = ("baseline", "candidate")
    values = [Fraction(evidence["observed"][side]) for side in sides]
    if name in _BROKE:
        return rates(*values)
    least = [name == "cost" and evidence["at_least"][side] for side in sides]

    def shown(places):
        return tuple(_least(value, bound, places) for value, bound in zip(values, least))
    places = _places(name)
    while values[0] != values[1] and places < 9 and len(set(shown(places))) == 1:
        places += 1
    return shown(places)


def _amount(name: str, value: Fraction, places: int) -> str:
    """A drop or a rise in the unit of its claim: points for a rate."""
    return (f"{_fixed(value * 100, places - 2)} points" if name in _BROKE else
            f"{_fixed(value, places)}{' USD' if name == 'cost' else ''}")


def chance(p: str) -> str:
    """A p value as "35 times in 100" or "2 times in 10,000", so that nobody takes it for a rate: one or two digits, always
    rounded up. A p value has four decimals."""
    base = next(base for base in (100, 1000, 10000) if (count := Fraction(p) * base) >= 10 or count.denominator == 1)
    count = ceil(count)
    if count == 100 < base:
        count, base = 10, base // 10
    return f"{counted(count, 'time')} in {base:,}"


def counted(number: int, noun: str) -> str:
    return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


def listed(names: list[str]) -> str:
    """One or more names in a sentence: "a", "a and b", "a, b and c"."""
    return " and ".join([", ".join(names[:-1]), names[-1]] if len(names) > 1 else names)


def allowed(name: str, typed: str) -> str:
    """A tolerance as it was typed, and what that is in the unit of the claim."""
    value = format((Decimal(typed) * 100).normalize(), "f")
    if name == "score" or value == "0":
        return typed
    return f"{typed} ({value}% of the cost)" if name == "cost" else f"{typed} ({value}{'' if '.' in value else '.0'} points)"


def _tolerance(name: str, evidence: dict) -> str | None:
    return allowed(name, evidence["tolerance"]) if Decimal(evidence["tolerance"]) else None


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
# What a case does that breaks, and what those that can did before.
_BREAK = {"pass_rate": ("broke", "passed every baseline run"), "interventions": ("needed a human in every candidate run", "needed none in any baseline run")}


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
        return f"about {chance(test['p'])}"
    if test["p"] is None:
        return f"{'less' if real else 'more'} than {chance(test['level'])}"
    return f"{'at most' if real else 'as often as'} {chance(test['p'])}"


def worse(name: str, evidence: dict, side: str) -> str:
    """claim_worse: what moved, and how often chance alone would do it."""
    test, noun, limit = evidence["test"], _move(name, evidence)[1], _tolerance(name, evidence)
    if evidence["observed"]["candidate"] is None:
        return (f"No candidate run finished a task, so the cost per finished task has no upper limit. The {side} runs "
                "finished some.")
    text = _lead(name, evidence) + (f", beyond the tolerance of {limit}" if limit else "")
    if name in _BROKE and "drop" not in evidence["causes"]:
        text += (f". {_broken(name, evidence, side)}, more than chance explains: with nothing changed, that many show "
                 f"up at most {chance(evidence['broken']['p'])}.")
    elif test["method"] == "welch" and test["p"] is None:
        text += (". Every run on each side gave the same value, so run-to-run noise does not explain the "
                 f"{noun}.")
    else:
        text += (f". That is more than run-to-run noise: with nothing changed, a {noun} this large shows up "
                 f"{_often(test, True)}.")
        if name in _BROKE:
            text += _behind(name, evidence, side)
    return text


def value(name: str, evidence: dict) -> str | None:
    """What the newer side of a comparison has, as the sentence about it says it, or None when that is no number."""
    if None in evidence["observed"].values():
        return None
    least = "at least " if name == "cost" and evidence["at_least"]["candidate"] else ""
    return f"{least}{between(name, evidence)[1]}{' USD' if name == 'cost' else ''}"


def on_the_branch(name: str, found: dict, already: bool) -> str:
    """What a reason about the anchor says of the baseline, when the base branch's own run made it. found: see gate._on_the_branch."""
    item = found["compare"][name]
    shown = value(name, item) if found["compare"]["reason"] is None and item is not None else None
    if already:
        return f" The baseline is worse than the anchor too{f' ({shown})' if shown else ''}, so this is a warning and not a block."
    if shown is None:
        return ""
    if item["state"] == "worse":
        return f" The baseline has {shown}, but {unanswered(found['results'], 'its {} results')}, so it is not shown to be worse than the anchor."
    return f" The baseline has {shown}, which is not shown to be worse than the anchor."


def unanswered(found: dict, results: str) -> str:
    """How many results of a side are errors or missing, and which of the two."""
    count = found["errors"] + found["missing"]
    kinds = [word for word, there in (("an error" if count == 1 else "errors", found["errors"]), ("missing", found["missing"])) if there]
    return f"{count} of {results.format(found['results'])} {'is' if count == 1 else 'are'} {' or '.join(kinds)}"


def disagree(evidence: dict) -> str | None:
    """N-8b and N-8c: the side whose runs do not agree with each other. Costs and scores have no such answer."""
    return (evidence.get("runs_disagree") or {}).get("side")


def _named_runs(runs: list[int]) -> str:
    """'run 3', 'runs 2 and 4' or, when there are many, the first ten and how many more."""
    shown = [str(number) for number in runs[:NAMED_RUNS]]
    more = [f"{len(runs) - NAMED_RUNS} more"] if len(runs) > NAMED_RUNS else []
    listed = [", ".join(shown), *more] if more else [", ".join(shown[:-1]), shown[-1]] if shown[1:] else shown
    return f"{'run' if len(runs) == 1 else 'runs'} {' and '.join(listed)}"


def _pulled(name: str, evidence: dict, whose: str, its: str = "its") -> str:
    """claim_unclear by N-8c: the average of the baseline is not one to compare with."""
    left, right = between(name, evidence)
    before, after = (Fraction(evidence["observed"][part]) for part in ("baseline", "candidate"))
    went = (f"stayed at {left}" if before == after else
            f"{'fell' if after < before else 'rose'} from {left} to {right}")
    runs, falls = evidence["runs_disagree"]["runs"], _move(name, evidence)[0] == "fell"
    return (f"The {TITLES[name]} {went}, but {_named_runs(runs)} of the {whose} {'pulls' if len(runs) == 1 else 'pull'} "
            f"{its} average {'down' if falls else 'up'}.")


def place(context: dict | None) -> str:
    """Where somebody makes these runs again: "here", where a plain run adds to the record; in a "workflow", which begins a new
    one each time; or in one with a ledger "store", which goes on with the stored record of the commit."""
    context = context or {}
    if not context.get("run_id"):
        return "here"
    return "store" if (context.get("ledger_store") or "").startswith("branch") else "workflow"


def as_new(where: str) -> str:
    """What to say behind "record the baseline again", so that its old runs are not in the new record."""
    return f", as a new record ({_NEW_RECORD})" if where == "here" else ""


def _anew(stay: str, where: str) -> tuple[str, str]:
    """How to get rid of bad runs of the candidate: (what running again does not change, what does). stay: such as "They stay"."""
    return {"here": (f"{stay} in the record when you run again", f"start a new record with {_NEW_RECORD}"), "workflow": ("", "run the workflow again"),
            "store": (f"{stay} in the stored record when the workflow runs again", "make a new commit")}[where]


def stays(stay: str, where: str) -> str:
    """A sentence about bad runs where running again does not take them away. stay: see _anew."""
    kept, way = _anew(stay, where)
    return f" {kept}, so {way}." if kept else ""


def failed_runs(side: dict, limit: int, where: str | None, show) -> str:
    """too_many_failed_runs: why they failed, and the way out when it was not the version's fault. side: the candidate in the report.
    where: see place; None when nothing blocks. show: see failures.sentences."""
    failed, why = side["failed"], failures.failed(side) if failures.gave(side) >= FEWEST_RUNS else []  # Else few_results or too_few_runs says it.
    kept, way = ("", "") if where is None else _anew("It stays" if failed == 1 else "They stay", where)
    text = " ".join([f"The candidate {'record' if kept else 'plan'} holds {counted(failed, 'failed attempt')}; at most {limit} are allowed.",
                     *failures.sentences(why, side["runs"], who="candidate ", show=show)])
    if where is None:
        return text
    option = f"--max-failed-runs {failed}"
    option = f", or pass {option}" if where == "here" else f", or set max-failed-runs: {failed} (on the command line, {option})"
    # With fewer runs left nothing could be compared, whatever the option says.
    return (f"{text}{f' {kept}.' if kept else ''} If {'it' if failed == 1 else 'they'} failed for a reason outside the version, such as an outage, "
            f"{way}{option if failures.gave(side) >= FEWEST_RUNS else ''}.")


# 0.3.7: a side without results that can be compared. who and when say which side it is: "candidate " in front of the word run, as on the
# terminal, or " before" behind it, as in the comment.

SIDES = {"candidate": ("candidate ", ""), "baseline": ("baseline ", "")}


def nothing(runs: int, who: str, when: str) -> str:
    """The answer when no run of a side gave results."""
    return "no results from " + (f"any of the {runs} {who}runs" if runs > 2 else f"either of the 2 {who}runs" if runs == 2 else f"the only {who}run") + when


def only(count: int, runs: int, who: str, when: str) -> str:
    """The answer when too few runs of a side gave results, because others failed."""
    return f"only {count} of the {runs} {who}runs{when} gave results"


def _unusable(found: dict) -> tuple[int, str]:
    """How many results of a side are no results that can be compared, and what they are: the one kind when there is no other, or when that alone
    is more than half."""
    both = found["errors"] + found["missing"]
    for kind in ("errors", "missing"):
        if found[kind] == both or 2 * found[kind] > found["results"] > both:
            return found[kind], kind
    return both, "errors or missing"


def erring(side: dict, who: str, when: str) -> str:
    """The answer when most results of a side in the report are errors or missing. A case without a result neither passed nor failed."""
    found = side["results"]
    if found["errors"] + found["missing"] < found["results"]:
        count, what = _unusable(found)
        most = "half of the" if 2 * count == found["results"] else "most"
        return f"{most} {who}results{when} are {what} ({count} of {found['results']})"
    runs, end = found["runs"], when if found["runs"] == side["runs"] else f"{when} that finished"
    if found["missing"]:
        return "no case passed or failed in " + (f"any of the {runs} {who}runs" if runs > 2 else f"either of the 2 {who}runs" if runs == 2 else
                                                 f"the {'only' if end == when else 'one'} {who}run") + end
    return "every case ended in an error in " + (f"all {runs} {who}runs" if runs > 2 else f"both {who}runs" if runs == 2 else
                                                 f"the {'only' if end == when else 'one'} {who}run") + end


def _gave(count: int, runs: int, who: str) -> str:
    """The start of a sentence: how many runs of a side gave results, when not all did."""
    if count:
        return f"Only {count} of the {runs} {who}runs gave results"
    return (f"None of the {runs} {who}runs gave results" if runs > 2 else f"Neither of the 2 {who}runs gave results" if runs == 2 else
            f"The one {who}run gave no results")


def wrong(found: dict, causes: bool = True, way: bool = True) -> str:
    """What the results of a side are that cannot be compared, and with causes what can be behind that: the record does not say it. way: when
    a new lock is the way out."""
    what = _unusable(found)[1]
    rule = not {*found["error_codes"]} & {"task_error", "metric_error"}
    kinds = [("errors", "is an error", "are errors", "the eval got no answer or no score there.", "That can be the key, the service, " + (
                 "a version that stops at these cases, or a pass rule in the lock that asks for another score." if rule else
                 "or a version that stops at these cases.")),
             ("missing", "is missing", "are missing", "the results file had no result for these cases.",
              "That can be a run that stopped early or ran only some of the cases." + (
                  " If the others were taken out of the eval or have another name now, write a new lock." if way else ""))]
    out = []
    for kind, one, many, said, cause in kinds:
        if kind in what:
            out.append(f"{said[0].upper()}{said[1:]}" if what == kind else f"{found[kind]} {one if found[kind] == 1 else many}: {said}")
            out += [cause] if causes else []
    return " ".join(out)


def unusable(code: str, side: dict, name: str, where: str, show) -> str:
    """no_results and mostly_errors for a side of the report. name: "candidate", "baseline" or "anchor". where: see place."""
    end = "so there is nothing to compare" + ("" if name == "candidate" else " with")
    if code == "mostly_errors":
        found, about = side["results"], wrong(side["results"], name == "candidate")
        count, what = _unusable(found)
        said = [f"{count} of {found['results']} {name} results are {what}, {end}" + (
            f". {about}" if " or " in what else f": {about[0].lower()}{about[1:]}")]
    else:
        said = [f"{_gave(0, side['runs'], f'{name} ')}, {end}.", *failures.sentences(side["failures"], side["runs"], who=f"{name} ", show=show)]
    return " ".join([*said, *_again(name, where)])


def _again(name: str, where: str) -> list[str]:
    """The step for a side that is an old version and not a release."""
    return [f"Record the baseline again{as_new(where)}."] if name == "baseline" and where == "here" else []


def few_results(side: dict, name: str, where: str, show) -> str:
    """few_results, and too_few_runs when runs failed: what one side has, and why it is no more. name and where: see unusable."""
    count, needs = failures.gave(side), f"an answer needs at least {FEWEST_RUNS} on each side."
    if not side.get("failures"):
        return f"There {'is' if count == 1 else 'are'} {f'only {count}' if count else 'no'} {name} run{'' if count == 1 else 's'}, and {needs} Record 5 runs of each version."
    return " ".join([f"{_gave(count, side['runs'], f'{name} ')}, and {needs}",
                     *failures.sentences(side["failures"], side["runs"], who=f"{name} ", show=show), *_again(name, where)])


def without_results(report: dict, names: dict) -> str | None:
    """The answer of a check that has too few results on one side, because runs failed or gave only errors. names: who and when (see above)
    for each side."""
    codes = {item["code"] for item in report["reasons"] if item["severity"] == "block"}
    for prefix, name in (("", "candidate"), ("baseline_", "baseline")):
        if f"{prefix}no_results" in codes:
            return nothing(report[name]["runs"], *names[name])
        if f"{prefix}mostly_errors" in codes:
            return erring(report[name], *names[name])
    if not codes & {"few_results", "too_few_runs"}:
        return None
    for name in ("candidate", "baseline"):
        if report[name] is not None and (found := died(report, name)) is not None:
            return only(*found, *names[name]) if found[0] else nothing(found[1], *names[name])
    return None


def died(report: dict, name: str) -> tuple[int, int] | None:
    """(how many runs of a side gave results, how many there are), when these are too few because others gave none."""
    side, compare = report[name], report["compare"]
    runs = side["runs"] - (report["baseline"]["runs"] if name == "candidate" and compare and compare["same_plan"] else 0)
    count = failures.gave({**side, "runs": runs})
    return (count, runs) if side.get("failures") and count < FEWEST_RUNS else None


def _look_at(name: str, evidence: dict, whose: str, others: str = "its other runs", again: str | None = None, new: str = "") -> str:
    """runs_disagree by N-8c: which runs, what they hide and what to do. new: see as_new."""
    runs, falls = evidence["runs_disagree"]["runs"], _move(name, evidence)[0] == "fell"
    (are, them, those) = ("is", "it", "that run") if len(runs) == 1 else ("are", "them", "those runs")
    found = _named_runs(runs)
    return (f"{found[0].upper()}{found[1:]} of the {whose} {are} far {'below' if falls else 'above'} {others}. "
            f"Without {them}, this comparison would say that the {TITLES[name]} got worse. Check {those}, or record "
            f"{again or f'the {whose}'} again{new}.")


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


def short_of_results(sides: dict) -> list[str]:
    """The sides with too few results, when that is because runs failed. sides: runs and failures of the two sides."""
    short = [name for name in ("candidate", "baseline") if failures.gave(sides[name]) < FEWEST_RUNS]
    return short if any(sides[name]["failures"] for name in short) else []


def _one_plan(side: str) -> str:
    return f"Both files hold the same plan, so only its runs after the {side}'s last one count for the candidate."


def too_few(name: str, evidence: dict, side: str, min_detectable: str, same_plan: bool, alone: bool = False, sides: dict | None = None,
            where: str = "here", show=None) -> str:
    """too_few_runs: not enough runs, or a check too weak to call anything safe (N-2, N-7, N-8a, C-3). alone: the cost
    is the only claim in the way, so the sentence names the policy option too. sides: how many runs there are on each side, and why some gave
    no results. where and show: see few_results."""
    runs, what = evidence["runs"], "scored" if name == "score" else "completed"
    if min(runs.values()) < 3:
        again = f" {_one_plan(side)}" if same_plan else ""
        if sides is not None and (short := short_of_results(sides)):
            return " ".join(few_results(sides[name], side if name == "baseline" else name, where, show) for name in short) + again
        return (f"Too few runs to judge: the {side} has {counted(runs['baseline'], f'{what} run')} and the candidate "
                f"has {runs['candidate']}, and each side needs at least 3.{again} Record 5 runs of each version.")
    if name == "cost" and min(evidence["compared_runs"].values()) < 3:
        usable = evidence["compared_runs"]
        return (f"Too few runs to judge the cost per finished task: {usable['baseline']} {side} and "
                f"{counted(usable['candidate'], 'candidate run')} finished a task with every cost known, and each side "
                f"needs at least 3. {more_runs(alone)}")
    return too_weak(name, evidence, min_detectable, alone)


def more_runs(alone: bool) -> str:
    return "Record more runs" + (", or pass --allow-unknown cost when the cost is not something to block on." if alone else ".")


def too_weak(name: str, evidence: dict, min_detectable: str, alone: bool, asks: str = "the policy") -> str:
    """N-8a: enough runs, and still no answer."""
    start = f"This check is too weak to say that the {TITLES[name]} held. That is not a finding that it got worse."
    if name in ("cost", "score"):
        noun, half = _move(name, evidence)[1], evidence["test"]["half_width"]
        return f"{start} The runs differ so much that a {noun} of {_up(half, name)} would look like noise. {more_runs(alone)}"
    cases, broken = evidence["cases"], evidence["broken"]
    most = fewest_lost(cases, evidence["tolerance"], min_detectable)
    # Any other case that was not the same in every run can be one that counts next time.
    others = min(evidence["test"]["informative_cases"] - broken["count"], cases - most)
    enough = runs_needed(others, most, broken["level"])
    what = "broke outright" if name == "pass_rate" else "now always needed a human"
    return (f"{start} If {most} of {counted(cases, 'case')} {what}, it might not notice, and {asks} asks it to. Record at least "
            f"{enough} runs of each version to notice that.")


def _ceiling(value: str, name: str) -> Fraction:
    """A half width with the claim's decimals, rounded up, so no sentence promises more than the test can do."""
    places = _places(name)
    return Fraction(-(-Fraction(value) * 10**places // 1), 10**places)


def _up(value: str, name: str) -> str:
    return _amount(name, _ceiling(value, name), _places(name))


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


def _errors_are(results: str, count: dict) -> str:
    return f"{count['errors']} of {count['results']} {results} {'is an error' if count['errors'] == 1 else 'are errors'}"


def errors_first(side: str, count: dict, results: str | None = None, whose: str | None = None, where: str = "workflow") -> str:
    """The warning right under the answer. An error is no answer, but it counts as failed, and nothing else says so. results
    and whose are the words for that side's results and for the side. where: see place."""
    one, start = count["errors"] == 1, _errors_are(results or f"{side} results", count)
    if side == "candidate":
        return (f"{start}: the eval got no answer or no score there. {'It counts' if one else 'They count'} as "
                f"failed. Check the key, the service and its limits before you look at the cases.{stays('These runs stay', where)}")
    new = as_new(where)
    # An anchor is an old release.
    again = f" Record it again{new}{',' if new else ''} before you trust this answer." if side == "baseline" else ""
    return f"{start} and {'counts' if one else 'count'} as failed, so {whose or f'the {side}'} may look worse than it was.{again}"


def few_errors(compare: dict, results=lambda side: f"{side} results") -> list[str]:
    """The same as a quiet line, for a side with fewer."""
    return [f"{_errors_are(results(side), count)} and {'counts' if count['errors'] == 1 else 'count'} as failed."
            for side, count in compare.get("error_results", {}).items() if count["errors"] and not many_errors(count)]


def missing(count: int, total: int) -> str:
    """Results that a version did not give, when there is no other one to compare it with."""
    return f"{count} of {total} results {'is missing and counts' if count == 1 else 'are missing and count'} as failed."


def absent(count: int, when: str) -> str:
    """Some cases of the lock have no result in any candidate run. Such a case counts as failed, but nobody ran it. A new
    lock ends the comparison, so whoever writes it has to know first whether anything else broke."""
    return (f"{counted(count, 'case')} {'has' if count == 1 else 'have'} no result {when}. "
            f"{'Was it' if count == 1 else 'Were they'} taken out of the eval? Then write a new lock, but first check "
            "whether anything else got worse: a new lock would hide it.")


def not_run(compare: dict):
    """What to add to each reason why a claim looks worse, for its evidence: once, that some cases were not run."""
    left = [compare["pass_rate"]["no_result"]["count"]] if "no_result" in (compare["pass_rate"] or {}) else []

    def words(evidence: dict) -> str:
        return f" {absent(left.pop(), 'in any candidate run')}" if left and "no_result" in evidence else ""
    return words


def made_up_for(name: str, evidence: dict) -> str:
    """Why an average did not get worse although cases broke for sure."""
    moved, _ = _move(name, evidence)
    return (f"The {TITLES[name]} {moved} by no more than the tolerance of {_tolerance(name, evidence)}"
            if Fraction(evidence["observed"]["worse_by"]) > 0 else
            f"The {TITLES[name]} did not {'fall' if moved == 'fell' else 'rise'}, because other cases improved")


def broken_hidden(name: str, evidence: dict, side: str) -> str:
    """cases_broken: test B found real breakage that the average hides (N-8)."""
    return (f"{_broken(name, evidence, side)}, more than chance explains. {made_up_for(name, evidence)}, so this is a "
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


def notes(name: str, evidence: dict, side: str, where: str = "here") -> list[tuple[str, str]]:
    """N-8 to N-8c: the warnings and the note a claim that is not worse may carry, as (code, sentence). where: see place."""
    if evidence["state"] == "worse" or evidence["test"] is None or min(evidence["runs"].values()) < 3:
        return []
    out = []
    if disagree(evidence) == "baseline":
        out.append(("runs_disagree", _look_at(name, evidence, side, new=as_new(where))))
    if disagree(evidence) == "candidate":
        out.append(("runs_disagree", f"The runs disagree with each other about the {TITLES[name]}, even without the candidate's worst runs. "
                    f"Something such as an outage may have hit some of them.{stays('They stay', where) or ' Run it again.'}"))
    if name in _BROKE and evidence["broken"]["significant"]:
        out.append(("cases_broken", broken_hidden(name, evidence, side)))
    if _held(name, evidence):
        out.append(("drop_within_tolerance", within_tolerance(name, evidence)))
    return out


def better(name: str, evidence: dict, noise: str = "run-to-run noise") -> str:
    left, right = between(name, evidence)
    unit = " USD" if name == "cost" else ""
    word = "rose" if _move(name, evidence)[0] == "fell" else "fell"
    return f"The {TITLES[name]} {word} from {left} to {right}{unit}, more than {noise} explains."


def _here(name: str, evidence: dict) -> str:
    """0.3.4: the drop of this comparison beside the smallest one that is no noise, when it is smaller and no test saw it. It
    gets more decimals when it would look like no drop, or like that number."""
    limit, noun = _ceiling(evidence["test"]["half_width"], name), _move(name, evidence)[1]
    loss, found = Fraction(evidence["observed"]["worse_by"]), evidence["test"]["significant"] or name in _BROKE and evidence["broken"]["significant"]
    if not found and loss < Fraction(evidence["test"]["half_width"]):
        for places in range(_places(name), 10):
            if 0 < Fraction(_fixed(loss, places)) < limit:
                return f", and the {noun} here, {_amount(name, loss, places)}, is under that"
    return ""


def _four_times(evidence: dict) -> str:
    left, right = evidence["runs"].values()
    return f"with {f'{4 * left} runs of each version' if left == right else 'four times as many runs'}"


def undecided(tested: list[tuple[str, dict]]) -> bool:
    """0.3.10: whether the answer to these claims is "no clear change" or "not enough runs". Only then is it of use what more runs could see."""
    states = {item["state"] for _, item in tested}
    return "worse" not in states and ("unclear" in states or not any(item["better"] for _, item in tested)) and not any(_held(*claim) for claim in tested)


def asks_for_runs(answer: str) -> bool:
    """The same for the answer of a gate in words."""
    return answer.startswith(("no clear change", "not enough runs"))


def _limit_4x(name: str, evidence: dict) -> str:
    return f"More runs find smaller {_move(name, evidence)[1]}s: {_four_times(evidence)} the limit would be about {_up(evidence['test']['half_width_4x'], name)}."


def hides(name: str, evidence: dict) -> tuple[str | None, str | None] | None:
    """0.3.4: which drop can hide in the noise when it is spread over many cases: (one under so much, the same with four times
    the runs). The first is None for one of any size, when none is large enough or when the rate cannot move so far. The number
    was rounded up at the sixth decimal, so less than that is no difference."""
    test, rate = evidence["test"], Fraction(evidence["observed"]["baseline"])
    room, half, four = rate if name == "pass_rate" else 1 - rate, test["half_width"], test["half_width_4x"]
    if not room:
        return None
    if half is not None and Fraction(half) - room < Fraction(1, 10**6):
        return _up(half, name), _up(four, name)
    if evidence["state"] == "worse":
        return None
    return None, _up(four, name) if four is not None and Fraction(four) < room else None


def _spread_thin(name: str, evidence: dict, more: bool) -> str | None:
    if (found := hides(name, evidence)) is None:
        return None
    (limit, four), noun = found, _move(name, evidence)[1]
    if limit is not None:
        return (f"A {noun} of the {TITLES[name]} under {limit} can look like noise when it is spread over many "
                f"cases{_here(name, evidence)}.{f' {_limit_4x(name, evidence)}' if more else ''}")
    said = f" More runs help: {_four_times(evidence)}, only one under about {four} could." if four and more else ""
    return f"Spread over many cases, a {noun} of the {TITLES[name]} of any size can look like noise.{said}"


def answers(tested: list[tuple[str, dict]]) -> list[tuple[str, dict]]:
    """The claims whose tests say something. Fewer than three runs say nothing, and neither does a cost that is not known."""
    return [(name, item) for name, item in tested if item["test"] is not None and min(item["runs"].values()) >= 3
            and item["reason"] != "cost_unknown"]


def noticed(tested: list[tuple[str, dict]], breaks=lambda name, _: _BREAK[name]) -> tuple[list[str], list[str]]:
    """N-6a: how many broken cases the check would notice, for each claim, and where it might miss all that can break. breaks: the words of _BREAK
    for a claim."""
    found, missed = [], []
    for name, item in answers(tested):
        if name in _BROKE and (enough := item["test"]["would_notice"]) is not None and (steady := item["broken"]["steady"]):
            (what, those), count = breaks(name, item), min(enough, steady)
            can = f"out of the {steady}" if count < steady else f"the only {'one' if steady == 1 else 'ones'}"
            (found if enough <= steady else missed).append(f"{counted(count, 'case')} {what}, {can} that {those}")
    return found, missed


def could_see(tested: list[tuple[str, dict]], runs: bool | None = None) -> str | None:
    """N-6a and N-17: what this check could have seen. runs: whether to say what more runs could see, or None for what these claims say."""
    runs = undecided(tested) if runs is None else runs
    (cases, missed), spread, more = noticed(tested), [], []
    for name, evidence in answers(tested):
        test = evidence["test"]
        if name in _BROKE:
            more.append(_spread_thin(name, evidence, runs))
        elif test["p"] is not None:
            score = name == "score"
            spread.append(f"a {_move(name, evidence)[1]} of the {TITLES[name]} under {_up(test['half_width'], name)} would look like "
                          f"noise{_here(name, evidence) if score else ''}")
            more.append(_limit_4x(name, evidence) if score and runs else None)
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
    """N-17: five runs of each version."""
    fewest = fewest_runs(compare)
    return "Five runs of each version can see smaller changes than three." if fewest in (3, 4) else None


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


def _moved_rows(evidence: dict, key: str, limit: int, code, was: str = "before") -> list[str]:
    """The cases that moved one way, each with its counts."""
    item, runs = evidence[key], evidence["runs"]
    absent, erred = (evidence.get(cause, {}).get("cases", ()) for cause in ("no_result", "errored"))
    left = item["count"] - min(limit, len(item["cases"]))
    return [*[f"- {code(row['case'])}: {row['baseline']} of {counted(runs['baseline'], 'run')} {was}, "
              + ("no result now" if row["case"] in absent else
                 f"{row['candidate']} of {runs['candidate']} now{' (only errors or no result)' if row['case'] in erred else ''}")
              for row in item["cases"][:limit]], *([f"- and {left} more"] if left else [])]


def whole_lists(blocks: list[list[str]], way: str) -> list[str]:
    """The lines of these lists, and the way to the names when one of them is cut."""
    cut = any(re.fullmatch(r"- and \d+ more", block[-1]) for block in blocks)
    return [line for block in blocks for line in block] + ([f"To see up to {SHOWN_CASES} names of each list{way}"] if cut else [])


def same_results(count: int, side: str) -> str:
    return equal_runs(counted(count, "candidate run"), f"{'an anchor' if side == 'anchor' else 'a baseline'} run")


def twins(report: dict) -> bool:
    """Whether every compared candidate run gave the same results as a baseline run. Only then can "no clear change" come from a
    new version that never ran."""
    compare = report["compare"]
    after = compare["baseline"]["runs"] if compare["same_plan"] else 0
    return sum(item["seq"] > after for item in report["identical_to_baseline"]) == compare["candidate"]["compared"]


def equal_runs(some: str, other: str) -> str:
    return (f"{some} gave the same results as {other}, case by case. That is normal when most cases give the same answer every time. "
            "If it surprises you, check that the new version really ran and wrote a new results file.")


def with_names(say) -> dict | None:
    """What a reason holds of a sentence about names from a file, or None when there is nothing to say: in detail the sentence
    without them, and in parts the one with them, where text and name take turns. say(show) makes the sentence; show writes a
    name, and with None it has none."""
    names = []

    def mark(name):
        names.append(name)
        return f"\0{len(names) - 1}\0"
    if (detail := say(None)) is None:
        return None
    parts = [names[int(part)] if place % 2 else part for place, part in enumerate(say(mark).split("\0"))]
    return {"detail": detail, "parts": parts if names else None}


_THE_ANCHOR = re.compile(r"\b[Tt]he anchor\b(?!'| receipt file| plan| release commit)")


def told(reason: dict, name, text=str, release: str | None = None) -> str:
    """The sentence of a reason, with its names. name and text write a name and what stands around it. release: the anchor's release as it is
    written, for behind the first "the anchor" (0.3.8)."""
    parts = reason.get("parts") or [reason["detail"]]
    said = [(name if place % 2 else text)(part) for place, part in enumerate(parts)]
    if release and reason["code"].startswith("anchor_"):
        found = next(((place, end.end()) for place, part in enumerate(parts) if place % 2 == 0 and (end := _THE_ANCHOR.search(part))), None)
        if found is not None:
            before, after = parts[found[0]][:found[1]], parts[found[0]][found[1]:]
            said[found[0]] = f"{text(before)}, release {release}{',' if re.match(' [^(]', after) else ''}{text(after)}"
    return "".join(said)


def anchor_release(report: dict, code) -> str | None:
    """The tag of the anchor's release, when the caller gave one. code: how a name is written."""
    tag = (report["anchor"] or {}).get("tag")
    return code(tag) if tag else None


def the_anchor(report: dict, code) -> str:
    """The anchor, and which release it is."""
    release = anchor_release(report, code)
    return f"the anchor, release {release}" if release else "the anchor"


def meant(found: dict) -> dict:
    """The sentence of with_names about metrics or thresholds that somebody changed, in a check: what to do next (0.3.7)."""
    step, parts = " Is that change meant? To see what it does to the numbers, undo it and run the check again.", found["parts"]
    return {"detail": found["detail"] + step, "parts": parts and [*parts[:-1], parts[-1] + step]}


def since_the_anchor(found: dict) -> dict:
    """A sentence of with_names about the anchor. Nobody can do anything about it before the next release."""
    def ends(text):
        return text.removesuffix(" Look at that change first.").removesuffix(" If one changed, look at that first.")
    start, parts = "Compared with the anchor: ", found["parts"]
    return {"detail": start + ends(found["detail"]), "parts": parts and [start + parts[0], *parts[1:-1], ends(parts[-1])]}


# A lock that changed, and one that is behind its eval (0.3.7).

DECIDE = "That can hide a drop, so a person has to decide."
NEW_BASELINE = "The next run of the base branch then records the new baseline."


def decides(context: dict | None) -> bool:
    """Whether a person has to decide about a changed lock: the baseline comes from the base branch's own run, and a pull request cannot
    record that again."""
    context = context or {}
    return bool(context.get("baseline_branch")) and context.get("event") in ("pull_request", "pull_request_target", "merge_group")


def accepts(lock: dict | None) -> str:
    """The value of on-lock-change that accepts this lock of a candidate and no other one."""
    return f"accept:{'none' if lock is None else locks.digest(lock)}"


def accepts_another(now: str, accept: str) -> str | None:
    """What to say when the option accepts something, and not this. now: the option as it is. accept: what it should be."""
    if now in ("block", accept):
        return None
    return f"The option on-lock-change {'does not accept that' if 'accept:none' in (now, accept) else 'accepts another lock than this one'}."


def to_compare(locked: bool) -> str:
    """What to record for a comparison after a lock changed. locked: whether the candidate has one."""
    return f"To compare, record {AGAIN if locked else 'the new version again with the lock of the baseline: run it with --lock and --import'}."


def unlocked(cases: list[str], count: int, show) -> str:
    """The first names of the cases that a lock does not have, behind the sentence that says how many. A result can be without one."""
    names = [show(case) for case in cases[:OUTSIDE]]
    more = [*([f"{len(cases) - OUTSIDE} more"] if len(cases) > OUTSIDE else []), *([f"{count - len(cases)} without a name"] if count > len(cases) else [])]
    if not names:
        return ""
    return f": {', '.join([*names, *more[:-1]])}" + (f" and {more[-1]}" if more else "")


def not_locked(count: int, cases: list[str], show) -> str:
    """cases_not_locked. cases: the names that are at hand."""
    one = count == 1
    return (f"{counted(count, 'case')} in the candidate's results {'is' if one else 'are'} not in the lock, so {'it was' if one else 'they were'} not compared"
            f"{'' if show is None else unlocked(cases, count, show)}. To count {'it' if one else 'them'}, write a new lock.")


# What stands between the quotes of a command that people paste into a shell. All of it is text in every shell of a Unix, and also behind
# "run: " in a workflow file, where ": " would begin a value of its own.
_PASTED = re.compile(r"(?!.*: )[A-Za-z0-9_./+,:=@%][A-Za-z0-9 _./+,:=@%-]{0,199}")


def new_lock(lock: dict, context: dict | None) -> dict:
    """The command that writes a lock again, with the cases of the next results. A value that nobody told us, or that is not plain, has
    a word in capitals in its place, and fill_in names these words."""
    context, words, fill_in = context or {}, ["tallylock lock new --replace"], []

    def add(option, value, word):
        plain = value is not None and _PASTED.fullmatch(value) is not None
        words.append(f"--{option} '{value if plain else word}'")
        fill_in.extend([] if plain else [word])

    def path(key, end=""):
        value = context.get(key) or ""
        outside = PurePosixPath(value).is_absolute() or PureWindowsPath(value).is_absolute() or ".." in PurePosixPath(value).parts
        return None if outside or not value.endswith(end) else value
    add("profile", lock["profile"], "PROFILE")
    add("cases-from", path("import_path"), "RESULTS_FILE")
    add("name", lock["set"]["name"], "NAME")
    for name, own in (("pass_rule", not locks.own_verdict_rule(lock)), ("cost", lock["cost"] is not None), ("interventions", lock["interventions"] is not None),
                      ("options", lock["options"] != {}), ("tolerance", lock["tolerance"] != locks.DEFAULT_TOLERANCE)):
        if own:
            add(name.replace("_", "-"), None, f"{name.upper()}_FILE")
    if lock["set"]["tool_ref"] is not None:
        add("tool-ref", lock["set"]["tool_ref"], "TOOL_REF")
    if lock["set"]["content_sha256"] is not None:  # With other cases it is another one.
        add("content-sha256", None, "SHA256")
    add("out", path("lock_path", ".json"), "LOCK_FILE")
    return {"command": " ".join(words), "fill_in": fill_in}


def of_other_cases(report: dict) -> bool:
    """0.3.8: whether the lock can be that of another eval: no run gave a result for a case of it, or most results are missing."""
    side, codes = report["candidate"], {item["code"] for item in report["reasons"]}
    if "mostly_errors" in codes:
        return "missing" in _unusable(side["results"])[1]
    return "no_results" in codes and any(group["reason"] == "no_locked_case" for group in side["failures"])


def asks_for_a_lock(report: dict) -> bool:
    """0.3.8: whether the comment says to write a new lock."""
    return any(item["code"] == "cases_not_locked" for item in report["reasons"]) or left_out(report) > 0 or of_other_cases(report)


def shown_cases(cases: list[str]) -> dict:
    """Names from a file as a report has them: at most so many, and how many there are."""
    return {"count": len(cases), "cases": cases[:SHOWN_CASES], "left_out": max(0, len(cases) - SHOWN_CASES)}


def moved_cases(old: dict, new: dict) -> dict:
    """The cases that only one of two locks has. Whoever decides about a changed lock has to know which ones."""
    before, after, out = old["set"]["case_ids"], new["set"]["case_ids"], {}
    for word, own, other in (("gone", before, set(after)), ("new", after, set(before))):
        out[word] = shown_cases([case for case in own if case not in other])
    return out


def moved_lines(moved: dict, since: str, code, limit: int) -> list[list[str]]:
    """What moved_cases found, a block for each kind. since: the words for the older lock."""
    return [_case_lines(f"{'Case that is' if found['count'] == 1 else 'Cases that are'} {word} since {since} ({found['count']}):", found, limit, code)
            for word, found in moved.items() if found["count"]]


def old_news(report: dict, reason: dict) -> bool:
    """0.3.10: whether this reason only warns that the release has another lock, when this version has the lock of its baseline. Then it did not
    change the lock, and nobody has to do anything about it."""
    own = report["candidate"]["lock8"]
    return (reason["code"], reason["severity"]) == ("anchor_lock_changed", "warn") and own is not None and own == (report["baseline"] or {}).get("lock8")


def news(report: dict) -> list[dict]:
    """The reasons whose cases a reader has to look at."""
    return [item for item in report["reasons"] if not old_news(report, item)]


def lock_lines(reasons: list[dict], code, anchor: str = "the anchor") -> list[list[str]]:
    """lock_changed: the names of the cases that only one of the two locks has. anchor: the words for it."""
    return [block for item in reasons
            for block in moved_lines(item.get("cases", {}), anchor if item["code"].startswith("anchor_") else "the baseline", code, LOCK_CASES)]


def broken_title(name: str, broken: dict) -> str:
    one, real = broken["count"] == 1, broken["significant"]
    cases, end = "case" if one else "cases", ":" if real else ", which chance can do with this many runs:"
    if name == "pass_rate":
        return (f"{'Broken' if real else 'Possibly broken'} {cases} ({broken['count']}). {'It' if one else 'They'} "
                f"{_BROKE[name].format(side='baseline')}{end}")
    return (f"{cases.capitalize()} that now always need{'s' if one else ''} a human ({broken['count']}). "
            f"{'It' if one else 'They'} needed one in no baseline run and in every candidate run{end}")


def held(compare: dict, against: str) -> tuple[str, str, str, bool, bool] | None:
    """The first question about a pass rate that moved: ("No case broke. ", "21 of 30 cases", "each of them", whether these are
    all cases, whether they passed every candidate run too). None is no answer: no case could have broken. against: " against the
    baseline" when there is an anchor too, which can have broken cases of its own. A case that now always needs a human did not
    hold either."""
    rate, human = compare["pass_rate"], compare["interventions"]
    steady, cases, fell = rate["broken"]["steady"], rate["cases"], rate["fell"]
    if not steady or rate["broken"]["count"] or min(rate["runs"].values()) < 3 or disagree(rate):
        return None
    start = "" if human and human["broken"]["count"] else f"No case broke{against}. "
    # A case that passed every baseline run and not every candidate run is on that list, unless the list was cut. A failed
    # attempt gave no results, and "every run" would count it as passed.
    every = (not fell["left_out"] and not compare["baseline"]["failed"] and not compare["candidate"]["failed"]
             and all(row["baseline"] < rate["runs"]["baseline"] for row in fell["cases"]))
    all_of_them = 1 < steady == cases
    return (start, f"All {cases} cases" if all_of_them else f"{steady} of {counted(cases, 'case')}",
            "it" if steady == 1 else "each of them", all_of_them, every)


def _none_broke(compare: dict, anchored: bool) -> list[list[str]]:
    if (found := held(compare, " against the baseline" if anchored else "")) is None:
        return []
    start, many, they, all_of_them, every = found
    if every and all_of_them:
        return [[f"{start}{many} passed every run on both sides."]]
    done = "completed " if compare["baseline"]["failed"] else ""
    return [[f"{start}{many} passed every {done}baseline run, and {they} passed "
             f"{'every candidate run too' if every else 'at least one candidate run'}."]]


def _moved_lines(name: str, evidence: dict, key: str, limit: int, code, was: str = "before") -> list[str]:
    """Where to look when an average got worse (fell) or better (rose): the largest moves of single cases, which can be
    chance too."""
    count, other = evidence[key]["count"], "other " if evidence["broken" if key == "fell" else "fixed"]["count"] else ""
    title = f"{other}{'case' if count == 1 else 'cases'} that {_moved(name, key)} ({count})"
    return [f"{title[0].upper()}{title[1:]}. {'One' if count == 1 else 'The largest moves come first, and one'} case alone can also "
            "move by chance:", *_moved_rows(evidence, key, limit, code, was)]


def state_word(item: dict) -> str:
    """The state as the tables show it."""
    if item["state"] == "unknown" and item["reason"] == "too_few_runs":
        return "not enough runs"
    return "better" if item.get("better") else item["state"].replace("_", " ")


def fixed(name: str, evidence: dict) -> list[tuple[str, dict]]:
    """The newly fixed cases by what they were before: "failed", or "no_result" and "errored" for those that did not simply
    fail. Only kinds with a case, each with its count and names."""
    whole = evidence["fixed"]
    others = [(key, whole[key]) for key in _NOT_FIXED if key in whole]
    apart = {case for _, item in others for case in item["cases"]}
    failed = {"count": whole["count"] - sum(item["count"] for _, item in others), "cases": [case for case in whole["cases"] if case not in apart]}
    return [(key, item) for key, item in (("failed", failed), *others) if item["count"]]


def evidence_lines(compare: dict | None, code, limit: int, *, anchored: bool = False,
                   fell: tuple[str, ...] = ("worse", "unclear"), runs: bool | None = None) -> list[list[str]]:
    """Blocks of lines under the table: the broken cases, those that got worse, the newly fixed ones, and what the check
    could have seen. fell: the states that name the cases that got worse. anchored says that a second comparison stands
    beside this one. runs: see could_see."""
    tested, blocks = _tested(compare), []
    for name, evidence in tested:
        if name not in _BROKE or evidence["broken"] is None:
            continue
        if evidence["broken"]["count"]:
            blocks.append(_case_lines(broken_title(name, evidence["broken"]), evidence["broken"], limit, code,
                                      _marks(evidence)))
        elif name == "pass_rate":
            blocks += _none_broke(compare, anchored)
        if evidence["fell"]["count"] and evidence["state"] in fell:
            blocks.append(_moved_lines(name, evidence, "fell", limit, code))
        for key, item in fixed(name, evidence):
            title = f"{counted(item['count'], 'case')} {_FIXED[name] if key == 'failed' else _NOT_FIXED[key][name]}:"
            blocks.append(_case_lines(title, item, limit, code, _marks(evidence)))
        if evidence["better"] and evidence["rose"]["count"]:
            blocks.append(_moved_lines(name, evidence, "rose", limit, code))
    if tested and (quiet := few_errors(compare)):
        blocks.append(quiet)
    seen = [text for text in (could_see(tested, runs), advice(compare) if tested else None) if text]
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
    if (word := without_results(report, SIDES)) is not None:
        return word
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


# What to do beside a claim that is worse, and what an old baseline adds to every answer (0.3.6).

def _compared(report: dict, side: str) -> dict:
    return report["anchor"]["compare"] if side == "anchor" else report["compare"]


def left_out(report: dict) -> int:
    """How many cases nobody ran in the candidate, when that is behind a reason of this answer. It has advice of its own."""
    for reason in report["reasons"]:
        if reason["code"] in ("claim_worse", "claim_unclear", "cases_broken", "anchor_claim_worse"):
            compare = _compared(report, "anchor" if reason["code"].startswith("anchor_") else "baseline")
            if "no_result" in compare[reason["claim"]]:
                return compare["pass_rate"]["no_result"]["count"]
    return 0


_REPAIR = f"Next: repair it and record the runs again, as a new record ({_NEW_RECORD})."


def dead_runs(report: dict, show) -> list[str]:
    """How many runs of each side gave results, and why the others did not, where no reason has said it: an option can let them pass."""
    codes, out = {item["code"] for item in report["reasons"]}, []
    for name, prefix, few in (("baseline", "baseline_", "too_few_runs"), ("candidate", "", "too_few_runs"),
                              ("anchor", "anchor_baseline_", "anchor_too_few_runs")):
        side = report[name]
        if side is None or not side.get("failures"):
            continue
        # With one plan on both sides, the older runs are the baseline's.
        older = report["baseline"]["runs"] if name == "candidate" and report["compare"] and report["compare"]["same_plan"] else 0
        runs = side["runs"] - older
        count = failures.gave({**side, "runs": runs})
        if f"{prefix}no_results" in codes or count < FEWEST_RUNS and few in codes or name == "candidate" and (
                "few_results" in codes or "too_many_failed_runs" in codes and failures.gave(side) >= FEWEST_RUNS):
            continue
        out.append(_who_gave(name, runs, side["failures"], show))
    return out


def _who_gave(name: str, runs: int, found: list[dict], show) -> str:
    """How many runs of a side gave results, and why the others did not."""
    count = failures.gave({"runs": runs, "failures": found})
    return " ".join([f"{count} of {counted(runs, f'{name} run')} gave results.", *failures.sentences(found, runs, who=f"{name} ", show=show)])


def _repair(report: dict, code, again: str) -> str | None:
    """The step when the runs of one side gave no results, too few or mostly errors (0.3.7). A caller puts a link on "the log of this
    check". again: see old_baseline. With it, the sentence about the baseline has its step."""
    codes, where = {item["code"] for item in report["reasons"] if item["severity"] == "block"}, place(report["context"])
    erred, few = "mostly_errors" in codes, "too_few_runs" in codes
    if not (erred or codes & {"no_results", "few_results"} or few and died(report, "candidate")):
        if again or not (codes & {"baseline_no_results", "baseline_mostly_errors"} or few and died(report, "baseline")):
            return None
        branch = report["context"].get("baseline_branch") if where != "here" else None
        return (f"Next: run the workflow again on {code(branch)}. That records the baseline again." if branch else
                "Next: record the baseline again, or compare with another one.")
    if where == "here":
        return _REPAIR
    # A stored record can hold runs of an earlier workflow run.
    said = ("It holds what your eval printed." if erred else "It says for each run what was wrong." if where == "workflow" else
            "It says what was wrong in each run that it made.")
    kept, way = _anew("These runs stay", where)
    return f"Next: open the log of this check. {said} " + (f"{kept}, so repair it and {way}." if kept else
                                                           f"Repair it and push again, or {way} if it was an outage.")


def next_step(report: dict, code, again: str = "", anchor: str | None = None) -> str | None:
    """One step that is right for every claim that is worse, or for a candidate without results. None beside another answer, and when
    errors now or cases that nobody ran are to be looked at first. again: see old_baseline. anchor: other words for it than the_anchor has."""
    if (step := _repair(report, code, again)) is not None:
        return step
    side = {"worse": "baseline", "worse than the anchor": "anchor"}.get(headline(report))
    if side is None or left_out(report) or many_errors(_compared(report, side).get("error_results", {}).get("candidate", {"errors": 0})):
        return None
    was, now = report[side], report["candidate"]
    if side == "baseline" and (report["compare"]["same_plan"] or was["head"] is not None and was["head"] == now["head"]
                               and was["diff_clean"] and now["diff_clean"]):
        text = "Next: the code is the same on both sides, so look for the cause outside the code, such as the model itself."
    else:
        # In a code span: of a bare number GitHub makes a link to that one commit, which is not what changed since then.
        older = "the baseline" if side == "baseline" else anchor or the_anchor(report, code)
        since = f"commit {code(was['head'][:8])}" if was["head"] else older
        if changes(was):
            since = f"{older} ({since} and uncommitted changes)"
        text = f"Next: look for the cause in what changed since {since}, or in something outside the code, such as the model itself."
    old = _older(report, ", so any such change since then can be in this comparison too.", again) if side == "baseline" else None
    return f"{text} {old}" if old else text


def _older(report: dict, means: str, again: str) -> str | None:
    """No more than the timestamps say: a run can be signed later than it was made, but not before."""
    if (days := report.get("baseline_days_older")) is None:
        return None
    text = f"The baseline's runs were timestamped {days} days before the new ones{means}"
    # With one plan on both sides, the baseline is its first runs, and nobody can make those again.
    return text if report["compare"]["same_plan"] else f"{text} To leave that out, record the baseline again now{again}."


def old_baseline(report: dict, again: str = "") -> str | None:
    """A model behind an API can change while the code stays as it is. None when the next step has said it. again: how to record
    the baseline so that its old runs are not in the new record (see as_new)."""
    if headline(report) == "worse" and next_step(report, str) is not None:
        return None
    return _older(report, ". A change outside the code since then, such as the model behind an API, can be in this comparison too.", again)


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


def own_run(branch: str, side: dict, show) -> str:
    """A-2: what a branch baseline is. The caller took it from the artifact of that run."""
    where = f" at {side['head'][:8]}{changes(side)}" if side["head"] is not None else ""
    return f"the receipt recorded by this repository's own run on {show(branch)}{where}"


def number(side: dict) -> str:
    """What to say behind the ID of a record when others were made in its folder before it, such as one of the same version."""
    return f", number {side['plan_number']} in its folder" if (side.get("plan_number") or 1) > 1 else ""


def changes(side: dict) -> str:
    """What to say behind the commit of a side when it was recorded with changes that were in no commit."""
    return " and changes" if side["head"] is not None and not side["diff_clean"] else ""


# Said right under the answer, in this order, so nobody reads the cases first.
FIRST = ("errors", "anchor_errors", "dataset_changed", "metrics_changed", "metrics_unknown")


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


def new_lock_lines(report: dict, plain) -> list[str]:
    """What compare --claims has to say of a lock that changed, on the terminal."""
    if (moved := report.get("lock_changed")) is None:
        return []
    return [moved["detail"], *whole_lists(lock_lines([{"code": "lock_changed", "cases": moved["cases"] or {}}], plain), ", use --json.")]


def metrics_lines(report: dict) -> list[str]:
    """What compare has to say of DeepEval's metrics, on the terminal."""
    return [f"Warning: {told(report[code], named)}" for code in ("metrics_changed", "metrics_unknown") if report.get(code)]


def _run_counts(report: dict) -> list[str]:
    return [f"{side.capitalize()}: {counted(report[side]['runs'], 'run')}, {report[side]['completed']} completed, {report[side]['failed']} failed."
            for side in ("baseline", "candidate")]


def _no_answer_lines(report: dict) -> list[str]:
    """What compare --claims says when a side has too few results because its runs failed, or mostly errors: that alone, and once for all
    claims."""
    why, erred = report.get("failures", {}), report.get("results", {})
    if not (why or erred):
        return []
    old = report["baseline"]["runs"]
    sides = {"baseline": {"runs": old, "failures": why.get("baseline", [])},
             "candidate": {"runs": report["candidate"]["runs"] - old * report["same_plan"], "failures": why.get("candidate", [])}}
    short, lines = short_of_results(sides), []
    for name in ("candidate", "baseline"):
        side = sides[name]
        if name in erred:
            lines.append(unusable("mostly_errors", {**side, "results": erred[name]}, name, "here", named))
            if side["failures"]:
                lines.append(_who_gave(name, side["runs"], side["failures"], named))
        elif name in short:
            lines.append(unusable("no_results", side, name, "here", named) if side["failures"] and not failures.gave(side) else
                         few_results(side, name, "here", named))
        else:
            continue
        if name == "candidate":
            lines += [*([_one_plan("baseline")] if report["same_plan"] else []), *([_REPAIR] if name in erred or side["failures"] else [])]
    return [*lines, *_run_counts(report), f"Exit code {report['code']}: nothing was compared."] if lines else []


def compare_lines(report: dict, plain, foreign: tuple | list = ()) -> list[str]:
    """The terminal form of compare --claims with the noise rule. foreign: the sides that are no receipt file."""
    if alone := _no_answer_lines(report):
        return alone
    if report["reason"] is not None:
        why = no_receipt(foreign) if foreign else f"{_REASONS[report['reason']]}."
        return [f"Not comparable: {why}", *new_lock_lines(report, plain), f"Exit code {report['code']}: nothing was compared."]
    lines, absent = [f"Warning: {errors_first(side, count, where='here')}" for side, count in report.get("error_results", {}).items()
                     if many_errors(count)], not_run(report)
    if report.get("dataset_changed"):
        lines.append(f"Warning: {dataset_changed('baseline')}")
    lines += metrics_lines(report)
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
    lines += _run_counts(report)
    whose = _whose_runs({"compare": report})
    lines.append(f"Exit code 0: nothing is worse beyond the noise{f', but {whose}' if whose else ''}."
                 if report["code"] == 0 else
                 f"Exit code {report['code']}: at least one result is worse or unknown.")
    return lines
