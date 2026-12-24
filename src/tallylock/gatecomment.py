"""The pull request comment of tallylock gate, --comment-md (0.3 A-5). Its reader typed no command and may hold a phone: the
answer, the cases that broke and the next step come first, and what can wait stands in one fold at the end. The runs of the
baseline are the ones "before", those of the candidate the ones "now". The terminal and the summary keep the words that
somebody typed (gatewords.py).

Sentences hold fixed English and numbers only. Case IDs, tags and branches stand in code spans."""
from __future__ import annotations

from fractions import Fraction
import re

from . import failures, gatewords
from .gatewords import TITLES, _BROKE, _compared, _move, _tested, between, chance, code_span, counted
from .share import PAGE


ROWS = {**TITLES, "interventions": "human help"}  # Short names, so that no column falls off a phone.
FELL = 5  # The cases that got worse when none broke for sure.
NAMED = 5  # The cases that passed none of the runs, in a sentence. With more of them, the names stand in the fold.
REASONS = 5
_URL = re.compile(r"https://[A-Za-z0-9.-]{1,253}(:[0-9]{1,5})?/[A-Za-z0-9._~/%?=&-]{0,900}(#[A-Za-z0-9._-]{0,100})?\Z")
# A run of GitHub Actions: its page, or one of its files. A company can have GitHub at an address of its own, and only GitHub
# has the attempt in the address of a run.
_RUN = re.compile(r"https://(?:github\.com/[^/]+/[^/]+/actions/runs/[0-9]+(?:(?P<file>/artifacts/[0-9]+)|(?:#artifacts)?)"
                  r"|[^/]+/[^/]+/[^/]+/actions/runs/[0-9]+/attempts/[0-9]+(?:#artifacts)?)\Z")
_VERDICTS = {"pass": "passed", "blocked": "**failed**", "recorded": "recorded, not compared", "no_answer": "no answer"}
# The reasons that are the answer. All others that block or warn are listed.
_LEAD = ("claim_worse", "anchor_claim_worse", "claim_unclear", "anchor_claim_unclear", "runs_disagree", "anchor_runs_disagree", "too_few_runs",
         "claim_unknown", "cases_broken", "drop_within_tolerance")
_MARKS = {"no_result": "no result", "errored": "only errors or no result"}
# How the reasons speak of the anchor, and what the comment says there (0.3.8). \0 is the place of the release.
_ANCHOR = [(re.compile(old), new) for old, new in (
    (r"The anchor plan was not shown to be recorded at the anchor release commit, (.*), so the anchor was not compared\.",
     "The runs of \0 were not shown to be recorded at the commit of \0, \\1, so nothing was compared with them."),
    (r"\bThe anchor receipt file\b", "The receipt file of \0"), (r"\bThe anchor is not a receipt file\b", "The file of \0 is not a receipt file"),
    (r"\b([Tt]he) anchor's (ledger|cost)\b", "\\1 \\2 of \0"), (r" with the anchor's:", ":"), (r"\bthe anchor's (.+)\.$", "\\1 in \0."),
    (r"\b1 anchor and\b", "1 run of \0 and"), (r"\b([0-9]+) anchor and\b", "\\1 runs of \0 and"), (r"\ban anchor run\b", "a run of \0"),
    (r"\banchor (runs?|results?|attempt [0-9]+)\b", "\\1 of \0"), (r"\b[Tt]he anchor\b", "\0"))]


# The first line.

def _blocks(report: dict) -> set[str]:
    return {item["code"] for item in report["reasons"] if item["severity"] == "block"}


def _was(report: dict) -> str:
    """The word behind the runs of the baseline. With an anchor there are two older sides."""
    return "before" if report["anchor"] is None else "in the baseline"


def _without_results(report: dict) -> str | None:
    """0.3.7: the answer when one side has too few results, because its runs failed or gave only errors."""
    return gatewords.without_results(report, {"candidate": ("", ""), "baseline": ("", f" {_was(report)}")})


def _first_one(report: dict) -> bool:
    """0.3.7: nothing was compared because there is no older version yet, and nothing stops the check."""
    return report["verdict"] == "pass" and (report["no_baseline"] or {}).get("value") == "first_adoption"


def _word(report: dict) -> str:
    """The headline, with "the anchor" for a release that _first_line names. When an option makes the check fail on a drop that may be noise,
    "no clear change" is no reason."""
    if (word := _without_results(report)) is not None:
        return word
    if _first_one(report):
        return "nothing to compare with yet"
    word, blocks = gatewords.headline(report).replace("your tolerance", "the tolerance"), _blocks(report)
    if word.startswith(("better", "no clear change", "a real ")):
        for code, end in (("claim_unclear", ""), ("anchor_claim_unclear", " than the anchor")):
            if code in blocks:
                return f"it may be worse{end}"
    return word


def _first_line(report: dict, stops: set[str], code=code_span) -> str:
    """The answer, and whether the check passes: "so" only where one follows from the other. The caller knows the colour of a
    check, this one does not. stops: the reasons that leave nothing to compare. code: how a name is written."""
    word, blocks, name = _word(report), _blocks(report), report["policy"]["name"]
    if report["verdict"] == "blocked":
        follows = (word == _without_results(report)
                   or word.startswith(("worse", "it may be worse", "the cost")) or word == "not compared" and blocks & stops
                   or word == "not enough runs" and blocks & {"too_few_runs", "claim_unknown"}
                   or "disagree" in word and blocks & {"claim_unclear", "anchor_claim_unclear"})
        end = "the check fails" if follows else "the check fails for another reason"
    else:
        follows = word in ("better", "no clear change", "recorded, not compared", "nothing to compare with yet") or word.startswith("a real ")
        end = "the check passes"
    link = "so" if follows else "and" if ", but " in word else "but"
    line, tails = f"### TallyLock{'' if name == 'release' else f' ({name})'}: {word}, {link} {end}", _tails(report, code)
    but = [f", {'and' if place or ', but ' in line else 'but'} {tail}" for place, tail in enumerate(tails)]
    if "the anchor" in word:
        line = line.replace("the anchor runs", "the runs of the anchor").replace("the anchor", _release(report, code))
    return "".join([line, *but])


def _tails(report: dict, code) -> list[str]:
    """What a check that passes leaves open, behind its answer."""
    if report["verdict"] == "blocked":
        return []
    out = []
    if any(item["code"] == "anchor_claim_worse" and _softened(report, item) for item in report["reasons"]):  # 0.3.7: the base branch was worse before.
        out.append(f"still worse than {_release(report, code)}, as {code(report['context']['baseline_branch'])} already was")
    # 0.3.8: a case that has no result any more can have another name now, and then no case is new.
    count = next((item["new_lock"]["cases"] for item in report["reasons"] if item["code"] == "cases_not_locked" and item["new_cases"]), 0)
    if count and "no_result" not in report["compare"]["pass_rate"]:
        out.append(f"{count} new {'case is' if count == 1 else 'cases are'} not in the lock")
    return out


def _release(report: dict, code) -> str:
    """The anchor by the name of its release, when the caller gave one."""
    tag = report["anchor"]["tag"]
    return f"release {code(tag)}" if tag else "the older release"


def _of_the_release(detail: str, name: str, write) -> str:
    """What a reason says of the anchor. The first time it is called name, and then "that release". write: how to write the words around it."""
    for old, new in _ANCHOR:
        detail = old.sub(new, detail)
    first, *rest = (write(part) if part else "" for part in detail.split("\0"))
    if not rest:  # Such as "The two plans record a different dataset": it does not say which two.
        return f"Compared with {name}: {first}"
    names = [name if first else f"{name[0].upper()}{name[1:]}", *["that release"] * len(rest)]
    return first + "".join(said + part for said, part in zip(names, rest))


# The answer, a sentence for each reason. was: "before", or "in the baseline" when there is an anchor too. "Always", "never" and "every run before"
# would speak of a whole history, and on record are only the runs that are compared, so these sentences say which runs they mean (0.3.9).

def _lost(name: str, item: dict, runs: "_Runs") -> str:
    """What test B found, in words that are true for a case without a result too."""
    did = (f"passed {runs.every(item, 'baseline')} and {runs.none(item, 'candidate')}" if name == "pass_rate" else
           f"needed a human {runs.none(item, 'baseline', 'in ')} and in {runs.every(item, 'candidate')}")
    return f"{item['broken']['count']} of {counted(item['cases'], 'case')} {did}"


def _worse(name: str, item: dict, runs: "_Runs") -> str:
    """The newer side is not the candidate when the base branch is compared with the anchor."""
    test, noun, limit = item["test"], _move(name, item)[1], gatewords._tolerance(name, item)
    if item["observed"]["candidate"] is None:
        return f"N{runs.none(item, 'candidate')[1:]} finished a task, so the cost per finished task has no upper limit. The runs {runs.was} finished some."
    text = gatewords._lead(name, item) + (f", beyond the tolerance of {limit}" if limit else "")
    if name in _BROKE and "drop" not in item["causes"]:
        return (f"{text}. {_lost(name, item, runs)}, more than chance explains: with nothing changed, that many show up at most "
                f"{chance(item['broken']['p'])}.")
    if test["method"] == "welch" and test["p"] is None:
        return f"{text}. Every run on each side gave the same value, so noise does not explain the {noun}."
    return f"{text}. That is more than noise: with nothing changed, a {noun} this large shows up {gatewords._often(test, True)}."


def _unclear(name: str, item: dict, was: str) -> str:
    whose, test = gatewords.disagree(item), item["test"]
    if whose == "baseline":
        return gatewords._pulled(name, item, f"runs {was}", "their")
    if whose == "candidate" or test["method"] == "welch" and test["p"] is None:
        return gatewords.unclear(name, item, "baseline")
    left, right = between(name, item)
    return (f"The {TITLES[name]} went from {left} to {right}{' USD' if name == 'cost' else ''}, and this check cannot tell that from "
            f"noise: with nothing changed, a {_move(name, item)[1]} this large shows up {gatewords._often(test, False)}.")


def _sides(report: dict) -> dict:
    """The runs of the two compared sides: how many there are, and why some gave no results."""
    compare = report["compare"]
    older = compare["baseline"]["runs"]
    return {"candidate": {"runs": report["candidate"]["runs"] - older * compare["same_plan"], "failures": report["candidate"].get("failures", [])},
            "baseline": {"runs": older, "failures": report["baseline"].get("failures", [])}}


def _too_few(name: str, item: dict, was: str, report: dict, alone: bool, code) -> str:
    def both(runs, noun):
        return f"{counted(runs['baseline'], noun)} {was} and {runs['candidate']} now"
    if min(item["runs"].values()) < 3:
        again = " Both sides are one plan, so only its later runs count as now." if report["compare"]["same_plan"] else ""
        if short := gatewords.short_of_results(sides := _sides(report)):
            why = [text for side in short for text in failures.sentences(sides[side]["failures"], sides[side]["runs"], show=code,
                                                                         when=" now" if side == "candidate" else f" {was}")]
            return " ".join([f"An answer needs at least 3 runs with results on each side, and there are {item['runs']['baseline']} {was} and "
                             f"{item['runs']['candidate']} now.{again}", *why,
                             *([] if all(sides[side]["failures"] for side in short) else ["Record 5 runs of each version."])])
        return (f"Too few runs to judge: {both(item['runs'], 'scored run' if name == 'score' else 'completed run')}, and each side needs "
                f"at least 3.{again} Record 5 runs of each version.")
    if name == "cost" and min(item["compared_runs"].values()) < 3:
        return (f"Too few runs to judge the cost per finished task: {both(item['compared_runs'], 'run')} finished a task with every cost "
                f"known, and each side needs at least 3. {gatewords.more_runs(alone)}")
    return gatewords.too_weak(name, item, report["policy"]["min_detectable"], alone, "this project")


def _unknown(item: dict, runs: "_Runs") -> str:
    start = "The cost per finished task could not be compared"
    if item["observed"]["baseline"] is None:
        return f"{start}: {runs.none(item, 'baseline')} finished a task."
    return (f"{start}: the cost {runs.was if item['at_least']['baseline'] else 'now'} is only a lower bound, because some tasks have no "
            "recorded cost.")


def _disagree(name: str, item: dict, was: str) -> str:
    if gatewords.disagree(item) == "baseline":
        return gatewords._look_at(name, item, f"runs {was}", "the others", "that side")
    return (f"The runs disagree with each other about the {TITLES[name]}, even when the worst runs now are left out. Something such as "
            "an outage may have hit some of them. Run it again.")


def _on_the_branch(report: dict, reason: dict, code) -> str:
    """0.3.7: where the base branch stood, behind a sentence about the anchor that stops this version."""
    name, compare = reason["claim"], report["anchor"].get("baseline", {}).get("compare")
    item = compare[name] if compare and compare["reason"] is None else None
    if (reason["severity"] != "block" or reason["code"] not in ("anchor_claim_worse", "anchor_claim_unclear") or item is None
            or (shown := gatewords.value(name, item)) is None):
        return ""
    branch, main = code(report["context"]["baseline_branch"]), report["compare"][name]
    text = f" On {branch} the {TITLES[name]} was {shown}, "
    if item["state"] == "worse":
        few = gatewords.unanswered(report["anchor"]["baseline"]["results"], "{} results there")
        return f"{text}but {few}, so that does not show that {branch} was worse already."
    steps = main is not None and main["state"] != "worse" and all(Fraction(step["observed"]["worse_by"] or 0) > 0 for step in (item, main))
    return f"{text}which is not shown to be worse than {_release(report, code)}.{' So this can be a slow decline, in steps too small to see one by one.' * steps}"


def _sentence(report: dict, reason: dict, was: str, span=code_span) -> str:
    """One reason of _LEAD in the words of the comment. span: how a name from a file is written."""
    code, name, compare, start = reason["code"].removeprefix("anchor_"), reason["claim"], report["compare"], ""
    if code != reason["code"]:
        release = _release(report, span)
        compare, was, start = _compared(report, "anchor"), f"in {release}", f"Compared with {release}, "
    item, runs = compare[name], _Runs(compare, was)
    if code == "claim_worse":
        text = _worse(name, item, runs)
    elif code == "claim_unclear":
        text = _unclear(name, item, was)
    elif code == "too_few_runs":
        few = [claim for claim, other in _tested(compare) if other["reason"] == "too_few_runs"]
        text = _too_few(name, item, was, report, few == ["cost"] and reason["severity"] == "block", span)
    elif code == "claim_unknown":
        text = _unknown(item, runs)
    elif code == "runs_disagree":
        text = _disagree(name, item, was)
    elif code == "cases_broken":
        look = "Look at this case." if item["broken"]["count"] == 1 else "Look at these cases."
        text = (f"{_lost(name, item, runs)}, more than chance explains. {gatewords.made_up_for(name, item)}, so this is only a warning. "
                f"{look}")
    else:
        text = gatewords.within_tolerance(name, item)
    return f"{start}{text[0].lower()}{text[1:]}{_on_the_branch(report, reason, span)}" if start else text


def _softened(report: dict, reason: dict) -> bool:
    """0.3.7: whether a reason about the anchor does not stop this version, because the base branch was worse before."""
    return reason["severity"] == "warn" and reason["code"] in ("anchor_claim_worse", "anchor_claim_unclear") and (
        reason["claim"] in report["anchor"].get("baseline", {}).get("already_worse", ()))


def _leads(report: dict, reason: dict) -> bool:
    """Whether a reason is a part of the answer."""
    return reason["code"] in _LEAD and not _softened(report, reason)


def _numbers(report: dict, code) -> list[str]:
    """What the runs of a version gave that was compared with nothing. code: how a name from a file is written."""
    if (found := report["candidate"].get("results")) is None:
        return []
    runs = failures.gave(report["candidate"])
    if "mean" in found:
        return [f"The score was {found['mean']} {'on average over' if runs > 1 else 'in'} {counted(runs, 'run')}."]
    cases, total = counted(found["cases"], "case"), runs * found["cases"]
    [rate] = gatewords.rates(Fraction(found["passed"], total))
    return [f"In {counted(runs, 'run')} of your {cases}, {rate} passed. {gatewords.missing(found['missing'], total)}" if found["missing"] else
            f"Your {cases} ran {'once' if runs == 1 else f'{runs} times'}: {rate} passed.", *_never_passed(report, None, code),
            *gatewords.few_errors({"error_results": {"candidate": {**found, "results": total - found["missing"]}}}, lambda _: "results")]


def _without_a_pass(report: dict) -> dict | None:
    """0.3.8: the cases that passed in no run, unless the list of those that broke on the base branch since the release has every one of them."""
    found = report.get("never_passed")
    if found is None or not any(item["claim"] == "pass_rate" and _softened(report, item) for item in report["reasons"]):
        return found
    broken = report["anchor"]["baseline"]["compare"]["pass_rate"]["broken"]["cases"]
    return None if not found["left_out"] and set(found["cases"]) <= set(broken) else found


def _never_passed(report: dict, runs: "_Runs | None", code) -> list[str]:
    """Those cases, by name when they are few. An error or a missing result is no pass either. runs: None without a comparison."""
    if (found := _without_a_pass(report)) is None:
        return []
    item = report["compare"]["pass_rate"] if runs else None
    said = (f"passed {runs.none(item, 'baseline')} and {runs.none(item, 'candidate')}" if runs else
            f"passed none of the {failures.gave(report['candidate'])} runs")
    if found["count"] > NAMED:
        return [f"{found['count']} cases {said}."]
    return [f"P{said[1:]}: {gatewords.listed([code(case) for case in found['cases']])}."]


def _on_either_side(report: dict, runs: "_Runs", code) -> list[str]:
    """0.3.8: the cases that passed neither before nor now, and that this is not what a pull request did. Nobody can say that when the metrics,
    the test data or the lock are not the same, or when one of them had no answer on a side."""
    said = _never_passed(report, runs, code)
    changed = {"metrics_changed", "metrics_unknown", "dataset_changed", "tolerance_widened"} & {item["code"] for item in report["reasons"] if item["severity"] != "note"}
    if said and not changed and not report["never_passed"]["unanswered"] and (report["context"] or {}).get("event") in ("pull_request", "pull_request_target"):
        said.append("This pull request did not change that.")
    return _joined(said)


def _begins(report: dict, code) -> list[str]:
    """0.3.7: the numbers of the first version, and from when on there is something to compare with."""
    branch, out = (report["context"] or {}).get("baseline_branch"), _nothing(report, "", code)
    if any(item["code"] == "few_results" for item in report["reasons"]):  # So few were asked for that the baseline would have too few as well.
        return out
    return [*out, *([f"When this workflow runs on {code(branch)}, that run records the baseline for the pull requests after it."] if branch else [])]


def _nothing(report: dict, was: str, code, numbers: bool = True) -> list[str]:
    """0.3.7: what is on record about a side without results that could be compared, or about a candidate that alone has too few. numbers: also
    what the candidate gave (0.3.8), when its results are good for a comparison."""
    now, before, out = report["candidate"], report["baseline"] or {}, []
    codes, count, end = {item["code"]: item["severity"] for item in report["reasons"]}, None if now["runs"] is None else failures.gave(now), ""
    if codes.keys() & {"baseline_no_results", "baseline_mostly_errors"}:
        end, wrong = " now", [gatewords.wrong(before["results"], False)] if "baseline_mostly_errors" in codes else []
        out = [" ".join(["There is nothing to compare with.", *wrong,
                         *failures.sentences(before.get("failures", []), before["runs"], when=f" {was}", show=code)])]
    why = failures.sentences(now.get("failures", []), now["runs"], when=end, show=code) if count is not None else []
    if "no_results" in codes:
        return [" ".join(why)] if why else []
    if "mostly_errors" in codes:
        return [" ".join([gatewords.wrong(now["results"], way=False), *why])]
    said = _numbers(report, code) if numbers else []
    if "few_results" in codes:
        if not why:
            return [*out, *_joined(said), f"Warning: There {'is' if count == 1 else 'are'} only {counted(count, 'run')}, and an answer needs at least 3 on each "
                    "side. Record 5 runs of each version."]
        needs = ("An answer needs at least 3 runs with results on each side." if codes["few_results"] == "block" and not out else
                 f"{'' if codes['few_results'] == 'block' else 'Warning: '}Only {count} of the {now['runs']} runs{end} gave results, and an answer needs at "
                 "least 3 on each side.")
        return [*out, *(_joined(said) if codes["few_results"] == "warn" else []), " ".join([needs, *why])]
    if why and "too_many_failed_runs" not in codes:
        said += [f"{count} of {now['runs']} runs{end} gave results.", *why]
    return [*out, *_joined(said)]


def _answer(report: dict, was: str, code=code_span) -> tuple[list[str], list[str]]:
    """What came out, and beside a worse claim what the others say. code: how a name from a file is written."""
    tested = _tested(report["compare"])
    main = gatewords.blocks_first(item for item in report["reasons"] if _leads(report, item))
    # A sentence about the anchor has numbers of its own.
    alone = [] if tested else _begins(report, code) if _first_one(report) else _nothing(report, was, code, not main)
    gains = [gatewords.better(name, item, "noise") for name, item in tested if item["better"]]
    worse = [item for item in main if item["code"].endswith("claim_worse")]
    if worse and _without_results(report) is None:  # Else the first line is about something that comes before it.
        return [_sentence(report, item, was, code) for item in worse], [
            *dict.fromkeys(_sentence(report, item, was, code) for item in main if item not in worse), *gains, *alone]
    # What the first line is about comes first: the anchor, or the baseline.
    older = [item for item in main if item["code"].startswith("anchor_")] if "the anchor" not in _word(report) else []
    out = [*dict.fromkeys(_sentence(report, item, was, code) for item in main if item not in older), *gains,
           *dict.fromkeys(_sentence(report, item, was, code) for item in older), *alone]
    if tested and not gains and all(item["code"].startswith("anchor_") for item in main):
        moved = any(Fraction(item["observed"]["worse_by"]) > 0 for _, item in tested)
        # Not "nothing": a case or a run can get worse while the others make up for it.
        out.append(f"{'Compared with the baseline, no' if main else 'No'} average got worse{' by more than its tolerance' if moved else ''}.")
    if _word(report) == "no clear change" and not _speaks_against(report):
        out[0] = f"Not shown to be worse. {out[0]}"
    return out, []


def _speaks_against(report: dict) -> bool:
    """Whether anything at all speaks against "Not shown to be worse": any reason that blocks or warns, but for the one that
    says "this check cannot tell that from noise"; a drop inside the tolerance; a run that failed."""
    reasons = [(item["code"].removeprefix("anchor_"), item["severity"]) for item in report["reasons"]]
    return any(report["compare"][side]["failed"] for side in ("baseline", "candidate")) or any(
        code != "claim_unclear" and (severity != "note" or code == "drop_within_tolerance") for code, severity in reasons)


# What else to know before the cases, and what else stops the check.

def _warnings(report: dict, was: str, code) -> list[str]:
    """What can make the whole answer worthless, right under it."""
    first = gatewords.first(report["reasons"])
    if not _tested(report["compare"]):  # There is no "before" and no "now", and only one side whose results can be meant.
        return [f"Warning: {item['detail'].replace(' candidate results ', ' results ') if item['code'] == 'errors' else item['detail']}"
                for item in first]

    def told(item):  # Whoever reads this need not be the one who chose the metrics.
        return gatewords.told(item, code, lambda text: text.replace("your DeepEval", "the DeepEval").replace("of your cases", "of the cases")
                              .replace(" before", f" {was}"))
    main, old = (((compare or {}).get("error_results", {})) for compare in (report["compare"], (report["anchor"] or {}).get("compare")))
    sides = (("candidate", main.get("candidate"), "now"), ("baseline", main.get("baseline"), was),
             ("anchor", old.get("baseline"), f"in {_release(report, code)}" if old else ""))
    return [f"Warning: {text}" for text in (
        *(gatewords.errors_first(side, count, f"results {when}", "that side") for side, count, when in sides if count and gatewords.many_errors(count)),
        *(told(item) for item in first if item["code"] in ("dataset_changed", "metrics_changed", "metrics_unknown")))]


def _too_many_failed(report: dict, blocks: bool, code) -> str:
    """How many runs failed, and why, when there are no numbers that _failed stands beside."""
    side, limit = report["candidate"], report["policy"]["max_failed_runs"]
    most = f", and {f'at most {limit}' if limit else 'none'} may fail" if blocks else ""
    said = [f"{side['failed']} of the {side['runs']} runs of this version failed{most}."]
    if not _tested(report["compare"]):
        said += failures.sentences(failures.failed(side), side["runs"], show=code)
    if blocks:
        kept, way = gatewords._anew("It stays" if side["failed"] == 1 else "They stay", gatewords.place(report["context"]))
        said += [*([f"{kept}."] if kept else []), f"If that was an outage, {way}."]
    return " ".join(said)


def _option(start: str, name: str, value, after: str, there: bool) -> list[str]:
    """How to set an option. A caller that knows the workflow file puts the place on "add this line". there: it has a value already, and
    a second line with its name would be an error."""
    way = f"change the line with `{name}` to this one" if there else "add this line"
    return [f"{start}, {way}:", f"```yaml\n{name}: {value}\n```", after]


def _lock_changed(report: dict, reason: dict) -> str:
    """The sentence about a lock that changed, without how to accept it."""
    start = f"{reason['detail'].partition('. ')[0]}."
    if reason["code"].startswith("anchor_"):  # An old release, which nobody records again.
        return start
    return f"{start} {gatewords.DECIDE if gatewords.decides(report['context']) else gatewords.to_compare(reason['accept'] != 'accept:none')}"


def _accept_the_lock(report: dict) -> list[str]:
    """The line that accepts this lock and no other: one for the baseline and the anchor."""
    found = [item for item in report["reasons"] if item["severity"] == "block" and "accept" in item]
    if not found:
        return []
    accept, now = found[0]["accept"], report["policy"]["on_lock_change"]
    gone, other = accept == "accept:none", gatewords.accepts_another(now, accept)
    after = f"The line can stay in the file: it {'does not accept another lock' if gone else 'accepts this lock only, also later'}."
    if found[0]["code"] == "lock_changed" and gatewords.decides(report["context"]):
        after += f" Or let somebody who may bypass the check merge it. {gatewords.NEW_BASELINE}"
    return _option(f"{f'{other} ' if other else ''}If the change of the lock is meant, accept {'that there is no lock any more' if gone else 'this lock and no other'}. For that",
                   "on-lock-change", accept, after, now != "block")


def _not_locked(report: dict, reason: dict, code, text) -> str:
    """The sentence about cases that the lock does not have, and where to find their names."""
    count, where = reason["new_lock"]["cases"], gatewords.place(report["context"])
    log = "says which" if count <= gatewords.OUTSIDE else "names up to ten of them"
    names = {"here": "", "workflow": f" The log of this check {log}.", "store": f" The log of the check that ran {'it' if count == 1 else 'them'} {log}."}
    said = gatewords.told(reason, code, lambda part: text(re.sub(r" To count (it|them), write a new lock\.$", "", part.replace("the candidate's results", "the results"))))
    return said + ("" if "parts" in reason else names[where])


def _new_lock(report: dict, start: str, code) -> list[str]:
    """The commands that write a new lock, below a sentence that begins with start. A comment has them once."""
    found, there = report["new_lock"], "" if gatewords.place(report["context"]) == "here" else " in this pull request"
    words = [code(word) for word in found["fill_in"]]
    fill_in = f"Put your own {'value' if len(words) == 1 else 'values'} in place of {gatewords.listed(words)}. " if words else ""
    return [f"{start}run your eval once, write a new lock with these commands, and commit it{there}:",
            f"```sh\npipx install --force 'tallylock=={report['tallylock_version']}'\n{found['command']}\n```",
            f"{fill_in}The second command says which cases are gone and which are new. Look at those that are gone: after a run that stopped halfway, a new "
            "lock would lose the rest. Without pipx, `uv tool install` works as well, or `pip install` in a virtual environment."]


def _second_step(report: dict, code) -> list[str]:
    """0.3.10: that a new lock without some of the old cases has to be accepted, for whoever writes it now. Else the next check is red once more. Its
    digest is not known before it is written, and tallylock lock new prints the whole line."""
    now, branch = report["policy"]["on_lock_change"], (report["context"] or {}).get("baseline_branch")
    if now == "accept" or _accept_the_lock(report) or report["baseline"] is None and not branch:
        return []
    start = "A" if report["baseline"] is not None else f"When {code(branch)} has results with the old lock, a"
    return _option(f"{start} second step follows, and it fits into the same commit: nothing can be compared with the old lock then, so the next check fails until "
                   "the new lock is accepted. For that", "on-lock-change", "accept:DIGEST",
                   "The second command prints this line with the digest of the new lock in place of `DIGEST`.", now != "block")


def _count_them(report: dict, code) -> list[str]:
    """How to count the cases that the lock does not have."""
    count = next((item["new_lock"]["cases"] for item in report["reasons"] if item["code"] == "cases_not_locked"), 0)
    if not count or gatewords.of_other_cases(report):
        return []
    if gatewords.left_out(report):
        return [f"The commands for a new lock in this comment count {'it' if count == 1 else 'them'} too."]
    lost = "no_result" in ((report["compare"] or {}).get("pass_rate") or {})  # A case can have another name now.
    return [*_new_lock(report, f"To count the {'case that is' if count == 1 else f'{count} cases that are'} not in the lock, ", code),
            *(_second_step(report, code) if lost else [])]


def _not_there(report: dict, count: int, code) -> list[str]:
    """0.3.8: some cases of the lock have no result now. A new lock ends the comparison, so whoever writes it has to know first whether
    anything else got worse."""
    one, renamed = count == 1, any(item["code"] == "cases_not_locked" for item in report["reasons"])
    them = "it" if one else "them"
    return [*_new_lock(report, f"{counted(count, 'case')} {'has' if one else 'have'} no result now. Did you take {them} out on purpose"
                     f"{f', or give {them} another name' if renamed else ''}? Then look first whether anything else got worse, because a new lock would hide "
                     "that. After that, ", code), *_second_step(report, code)]


def _listed(report: dict, escape, code) -> tuple[list[str], list[str]]:
    """The other reasons that block or warn, with the names behind a changed lock; and how to set an option that lets it pass, or to write a
    new lock."""
    told = {"no_results", "mostly_errors", "few_results", "baseline_no_results", "baseline_mostly_errors"}
    few = _without_results(report) is not None and gatewords.died(report, "candidate") is not None
    if few or any(item["code"] in ("no_results", "mostly_errors", "few_results") for item in report["reasons"]):
        told.add("too_many_failed_runs")  # The answer says how many runs gave results, and why the others did not.
    if few and (old := (report["anchor"] or {}).get("compare")) and failures.gave({**report["anchor"], "runs": old["baseline"]["runs"]}) >= 3:
        told.add("anchor_too_few_runs")  # And so does this one, unless the anchor has too few as well.
    if _first_one(report) and (report["context"] or {}).get("baseline_branch"):
        told.add("no_baseline")  # So does the first line, and what looked for a release says what it looked for.
    rest = gatewords.blocks_first(item for item in report["reasons"] if item["code"] not in {*gatewords.FIRST, *told}
                                  and item["severity"] != "note" and not _leads(report, item) and not _softened(report, item)
                                  and not gatewords.old_news(report, item))

    def said(item):
        def text(part):
            return gatewords.unlinked(escape(part, 1000))
        if item["code"] == "too_many_failed_runs":
            return _too_many_failed(report, item["severity"] == "block", code)
        if item["code"] == "cases_not_locked":
            return _not_locked(report, item, code, text)
        detail = _lock_changed(report, item) if "accept" in item and item["severity"] == "block" else item["detail"]
        return _of_the_release(detail, _release(report, code), text) if item["code"].startswith("anchor_") and detail not in others else text(detail)
    label, others = {"block": "Fails the check", "warn": "Warning"}, {item["detail"] for item in rest if not item["code"].startswith("anchor_")}
    lines = [*dict.fromkeys(f"- {label[item['severity']]}: {said(item)}" for item in rest)]  # Two claims can share a sentence.
    if (more := len(lines) - REASONS) > 0:
        lines[REASONS:] = [f"- and {more} more in the job summary"]
    out = _accept_the_lock(report)
    if any((item["code"], item["severity"]) == ("too_many_failed_runs", "block") for item in rest) and failures.gave(report["candidate"]) >= 3:
        failed = report["candidate"]["failed"]
        out += _option(f"To let {counted(failed, 'failed run')} pass", "max-failed-runs", failed,
                       "Then one failed run passes in every later pull request too." if failed == 1 else
                       f"Then up to {failed} failed runs pass in every later pull request too.", report["policy"]["max_failed_runs"] > 0)
    return [*(["\n".join(lines)] if lines else []), *map(_block, gatewords.lock_lines(gatewords.news(report), code, _release(report, code) if report["anchor"] else ""))], [*out, *_count_them(report, code)]


# The cases, and what to do.

class _Runs:
    """How the comment counts the compared runs of the two sides."""

    def __init__(self, compare: dict, was: str, now: str = "now") -> None:
        self.compare, self.was, self.now = compare, was, now

    def _some(self, item: dict, side: str) -> tuple[int, str]:
        count, part = item["runs"][side], "compared " if self.compare[side]["failed"] else ""
        return count, f"{part}run{'' if count == 1 else 's'} {self.now if side == 'candidate' else self.was}"

    def every(self, item: dict, side: str) -> str:
        count, runs = self._some(item, side)
        return f"{ {1: 'the one', 2: 'both'}.get(count, f'all {count}') } {runs}"

    def none(self, item: dict, side: str, lead: str = "") -> str:
        count, runs = self._some(item, side)
        return f"not {lead}the one {runs}" if count == 1 else f"{lead}none of the {count} {runs}"

    def any(self, item: dict, side: str) -> str:
        count, runs = self._some(item, side)
        return f"{ {1: 'the one', 2: 'either of the 2'}.get(count, f'any of the {count}') } {runs}"


def _block(lines: list[str]) -> str:
    """A title and its list: an empty line between them makes it one on GitHub."""
    return "\n".join([lines[0], "", *lines[1:]] if lines[1:] else lines)


def _title(name: str, item: dict, runs: _Runs) -> str:
    """D9: with the compared runs of each side."""
    count, real, there = item["broken"]["count"], item["broken"]["significant"], "" if runs.now == "now" else f" {runs.now}"
    cases, they, end = "case" if count == 1 else "cases", "It" if count == 1 else "They", (
        ":" if real else ", which chance can do with this many runs:")
    if name == "pass_rate":
        return (f"{'Broken' if real else 'Possibly broken'} {cases}{there} ({count}). {they} passed {runs.every(item, 'baseline')} and "
                f"{runs.none(item, 'candidate')}{end}")
    return (f"{cases.capitalize()} that {'' if there else 'now always '}need{'s' if count == 1 else ''} a human{there} ({count}). {they} needed one in "
            f"{runs.every(item, 'candidate')} and {runs.none(item, 'baseline', 'in ')}{end}")


def _broken(name: str, item: dict, runs: _Runs, code) -> str:
    marks = {case: f": {words} {runs.now}" for key, words in _MARKS.items() for case in item.get(key, {}).get("cases", ())}
    return _block(gatewords._case_lines(_title(name, item, runs), item["broken"], gatewords.COMMENT_CASES, code, marks))


def _cases(compare: dict, runs: _Runs, code, worse: bool, skip: tuple | list = ()) -> list[str]:
    """The broken cases of the claims that are worse, with those that fell when none broke for sure, or of all others. skip: claims to
    leave out."""
    out = []
    for name, item in _tested(compare):
        if name not in _BROKE or name in skip or item["broken"] is None or (item["state"] == "worse") is not worse:
            continue
        if item["broken"]["count"]:
            out.append(_broken(name, item, runs, code))
        elif name == "pass_rate":
            out += _none_broke(runs)
        if worse and item["fell"]["count"]:
            out.append(_block(gatewords._moved_lines(name, item, "fell", FELL, code, runs.was)) if not item["broken"]["significant"] else
                       f"{counted(item['fell']['count'], 'other case')} {gatewords._moved(name, 'fell')} than {runs.was}.")
    return out


def _none_broke(runs: _Runs) -> list[str]:
    """Only where each side has 3 or more runs."""
    if (found := gatewords.held(runs.compare, "" if runs.was == "before" else runs.was.replace("in", " against", 1))) is None:
        return []
    (start, many, they, all_of_them, every), item = found, runs.compare["pass_rate"]
    before, now = runs.every(item, "baseline"), runs.every(item, "candidate")
    if every and all_of_them:
        return [f"{start}{many} passed {before} and {now}."]
    return [f"{start}{many} passed {before}, and {they} passed {now if every else runs.any(item, 'candidate').replace('any', 'at least one', 1)}."]


def _repaired(runs: _Runs, code) -> tuple[list[str], list[str]]:
    """0.3.9: the cases that passed none of the runs before and all of them now, for whoever repaired one: a sentence with their names, or with their
    number and a list for the fold. A few runs can say that by chance, and _fixed_cases tells it then."""
    item = runs.compare["pass_rate"]
    if item is None or item["broken"] is None or not item["fixed"]["count"] or min(item["runs"].values()) < gatewords.FEWEST_RUNS:
        return [], []
    found, did, count = item["fixed"], f"passed {runs.none(item, 'baseline')} and {runs.every(item, 'candidate')}", item["fixed"]["count"]
    # Without an answer before, an outage may be over, and nobody repaired anything.
    had = [(found[key]["count"], f"{words} {runs.was}", found[key]["cases"]) for key, words in _MARKS.items() if key in found]
    marks, whole = {case: words for _, words, cases in had for case in cases}, [f"They had {words}." for some, words, _ in had if some == count > 1]
    if count > NAMED:
        lines = gatewords._case_lines(f"Cases that {did} ({count}):", found, gatewords.COMMENT_CASES, code, {case: f": {words}" for case, words in marks.items()})
        return [" ".join([f"{count} cases {did}.", *(whole or [f"{some} of them had {words}." for some, words, _ in had])])], [_block(lines)]
    names = [code(case) + (f" ({marks[case]})" if case in marks and not whole else "") for case in found["cases"]]
    return [" ".join([f"{counted(count, 'case')} {did}: {gatewords.listed(names)}.", *whole])], []


def _before(report: dict, code) -> list[str]:
    """0.3.7: what was worse on the base branch before this version, compared with the anchor. This version did not cause it, and nobody
    can put it right by leaving this version out."""
    names = [item["claim"] for item in report["reasons"] if _softened(report, item)]
    if not names:
        return []
    old, was, now = report["anchor"], report["baseline"], report["anchor"]["compare"]
    compare, branch, release = old["baseline"]["compare"], code(report["context"]["baseline_branch"]), _release(report, code)
    runs, out = _Runs(compare, f"in {release}", f"on {branch}"), []
    for name in names:
        text = _worse(name, compare[name], runs)
        if not out or compare[name]["observed"]["candidate"] is not None:
            text = (f"On {branch} " if out else f"{branch} was already worse than {release} before this pull request: ") + f"{text[0].lower()}{text[1:]}"
        shown = gatewords.value(name, now[name])
        out.append(f"{text} {f'Now it is {shown}.' if shown else 'Now no run finished a task.'}")
    out += [_broken(name, compare[name], runs, code) for name in names if name in _BROKE and compare[name]["broken"]["count"]]
    if old["head"] is not None and old["head"] == was["head"] and old["diff_clean"] and was["diff_clean"]:
        return [*out, "The code is the same there, so look for the cause outside the code, such as the model itself."]
    since = f"commit {code(old['head'][:8])}" if old["head"] else release
    if gatewords.changes(old):
        since = f"{release} ({since} and uncommitted changes)"
    return [*out, f"Look for the cause in what changed on {branch} since {since}, or in something outside the code, such as the model itself."]


def _next(report: dict, code) -> list[str]:
    """D10: one next step that is right for every claim, and the advice for a cause that is known. Beside that, only runs to be repaired
    have a step (see gatewords.next_step)."""
    step = gatewords.next_step(report, code, anchor=_release(report, code) if report["anchor"] else None)
    count = gatewords.left_out(report)
    return [*([step] if step else []), *(_not_there(report, count, code) if count else
                                         [*_new_lock(report, "If the lock names other cases than this eval has, ", code), *_second_step(report, code)]
                                         if gatewords.of_other_cases(report) else [])]


# What the check can see.

def _breaks(runs: _Runs):
    """What a case does that breaks, and what those that can did before (see gatewords.noticed)."""
    def said(name, item):
        if name == "pass_rate":
            return "broke", f"passed {runs.every(item, 'baseline')}"
        return f"needed a human in {runs.every(item, 'candidate')}", f"needed none in {runs.any(item, 'baseline').replace('any of ', '', 1)}"
    return said


def _limits(tested: list[tuple[str, dict]], runs: _Runs, more: bool = True) -> list[str]:
    """What this check can miss, and with more what more runs could see. A cost with too few runs has said it already."""
    out, alone = [], len(tested) == 1
    for name, item in gatewords.answers(tested):
        test, what = item["test"], _move(name, item)[1] + ("" if alone else f" of the {TITLES[name]}")
        many = gatewords._four_times(item)
        smaller = f" More runs find smaller {_move(name, item)[1]}s: {many} the limit would be about"
        if name in _BROKE and (found := gatewords.hides(name, item)) is not None:
            limit, four = found
            out.append(f"A {what} of less than {limit} can look like noise when it is spread over many cases."
                       + (f"{smaller} {four}." if more else "") if limit else
                       f"Spread over many cases, a {what} of any size can look like noise."
                       + (f" More runs help: {many}, only one of less than about {four} could." if four and more else ""))
        elif name not in _BROKE and test["p"] is not None and (name == "score" or item["reason"] is None):
            out.append(f"A {what} of less than {gatewords._up(test['half_width'], name)} can look like noise."
                       + (f"{smaller} {gatewords._up(test['half_width_4x'], name)}." if name == "score" and more else ""))
    if missed := gatewords.noticed(tested, _breaks(runs))[1]:
        out.append(f"This check might not notice if {', or if '.join(missed)}.")
    return out


def _open(tested: list[tuple[str, dict]], runs: _Runs, word: str) -> list[str]:
    """What this check can miss, and the advice on the number of runs. word: the answer."""
    more = gatewords.advice(runs.compare)
    return [*_limits(tested, runs, gatewords.asks_for_runs(word)), *([more] if more else [])]


def _notices(tested: list[tuple[str, dict]], runs: _Runs) -> list[str]:
    found = gatewords.noticed(tested, _breaks(runs))[0]
    return [f"This check would usually notice if {', or if '.join(found)}."] if found else []


def _joined(sentences: list[str]) -> list[str]:
    """One paragraph, or none."""
    return [" ".join(sentences)] if sentences else []


# The table, the notes and the fold.

def _cells(name: str, item: dict) -> list[str]:
    """Before and now, as the sentences show them."""
    values = [item["observed"][side] for side in ("baseline", "candidate")]
    least = ["at least " if name == "cost" and item["at_least"][side] else "" for side in ("baseline", "candidate")]
    shown = between(name, item) if None not in values else [  # A cost, when no run of that side finished a task, or a side without results.
        "none" if value is None else gatewords.rates(Fraction(value))[0] if name in _BROKE else
        gatewords._least(Fraction(value), bool(bound), gatewords._places(name)) for value, bound in zip(values, least)]
    return [bound + value for bound, value in zip(least, shown)]


def _table(tested: list[tuple[str, dict]], was: str) -> list[str]:
    if not tested:
        return []
    rows = [[ROWS[name], gatewords.state_word(item), *_cells(name, item)] for name, item in tested]
    return ["\n".join([f"| | Result | {'Before' if was == 'before' else 'Baseline'} | Now |", "|---|---|---|---|",
                       *(f"| {' | '.join(row)} |" for row in rows)])]


def _new_cases(report: dict) -> list[str]:
    return [item["detail"] for item in report["reasons"] if item["code"] == "cases_added"]


def _twins(report: dict, was: str) -> list[str]:
    """A new version that may never have run. Most of the time it did, so this can wait."""
    if any((item["code"], item["severity"]) == ("identical_to_baseline", "note") for item in report["reasons"]) and (
            gatewords.headline(report) == "no clear change" and gatewords.twins(report)):
        return [gatewords.equal_runs(f"{counted(report['compare']['candidate']['compared'], 'run')} now", f"a run {was}")]
    return []


def _failed(compare: dict, was: str, why: dict | None = None) -> list[str]:
    """Always in sight: the run that crashed can be the bad one. why: for each side the sentences that say why its runs failed, or None when
    the answer has said it."""
    before, now = compare["baseline"]["failed"], compare["candidate"]["failed"]
    counts = (("baseline", was, before), ("candidate", "now", now - before if compare["same_plan"] else now))  # One plan: its file holds the runs before too.
    return _joined([" ".join([f"{counted(count, 'run')} {when} failed, so {'it was' if count == 1 else 'they were'} not compared, and these numbers do "
                              f"not show {'it' if count == 1 else 'them'}.", *((why or {}).get(side) or [])])
                    for side, when, count in counts if count and (why is None or why[side] is not None)])


def _causes(report: dict, was: str, code) -> dict:
    """What _failed says of the reasons, for each side."""
    return {name: None if gatewords.died(report, name) else failures.sentences(
        failures.failed(side), side["runs"], when=" now" if name == "candidate" else f" {was}", show=code)
        for name, side in _sides(report).items()}


def _earlier(report: dict) -> list[str]:
    """Always in sight, so that running a red check again hides nothing."""
    lines = [f"- run {item['run_id']}, attempt {item['run_attempt']}: {_VERDICTS[item['verdict']]}" for item in report["earlier_verdicts"]]
    return [_block(["Earlier checks of this commit:", *lines])] if lines else []


def _counts(compare: dict, was: str) -> str:
    """How many runs were compared."""
    main = compare["pass_rate"] or compare["score"]
    before, now = main["runs"].values()
    each = f", with {counted(main['cases'], 'case')} each" if "cases" in main else ""
    return f"{counted(before, 'run')} {was} and {now} now{each}."


def _fixed_cases(name: str, item: dict, runs: _Runs) -> list[str]:
    """The newly fixed cases, by what they did before."""
    every, none, human = runs.every(item, "baseline"), runs.none(item, "candidate", "in "), "needed a human "
    now = f"passed {runs.every(item, 'candidate')}" if name == "pass_rate" else human + none
    before = {"failed": f"failed {every} and {now}" if name == "pass_rate" else f"{human}in {every} and {none}",
              "no_result": f"had no result in {runs.any(item, 'baseline')} and {now}", "errored": f"had an error or no result in {every} and {now}"}
    return [f"{counted(found['count'], 'case')} {before[key]}." for key, found in gatewords.fixed(name, item)]


def _moved(compare: dict, runs: _Runs, code) -> list[str]:
    """The cases that moved and that nothing above names."""
    said, lists, named = [], [], False
    for name, item in _tested(compare):
        if name not in _BROKE or item["broken"] is None:
            continue
        above = item["state"] == "worse" and not item["broken"]["significant"]
        said += _fixed_cases(name, item, runs) if name != "pass_rate" or min(item["runs"].values()) < gatewords.FEWEST_RUNS else _repaired(runs, code)[1]
        named = named or bool(item["broken"]["count"] or item["fixed"]["count"] or above and item["fell"]["count"])
        for key in ("fell", "rose"):
            if item[key]["count"] and not (key == "fell" and above):
                title = gatewords._moved(name, key)
                lists.append(_block([f"{title[0].upper()}{title[1:]}:", *gatewords._moved_rows(item, key, gatewords.COMMENT_CASES, code,
                                                                                              runs.was)]))
    if lists:
        lists.insert(0, f"{'Other cases' if named else 'Cases'} that moved. One case alone can move by chance.")
    return said + lists


def _all_that_never_passed(report: dict, when: str, code) -> list[str]:
    """Their names, when they are too many for a sentence."""
    if (found := _without_a_pass(report)) is None or found["count"] <= NAMED:
        return []
    return [_block(gatewords._case_lines(f"Cases that passed none of the runs{when} ({found['count']}):", found, gatewords.COMMENT_CASES, code))]


def _origins(report: dict, code) -> list[str]:
    """What the two sides are, with the words that the terminal and the reasons use for them."""
    context, out = report["context"] or {}, []
    names = {"baseline": "Before (the baseline)" if report["anchor"] is None else "The baseline",
             "candidate": "Now (the candidate)" if report["baseline"] is not None else "The candidate", "anchor": "The older release"}
    for side, name in names.items():
        info, tag, branch = report[side], context.get(f"{side}_tag"), context.get("baseline_branch") if side == "baseline" else None
        if info is not None and info["plan_id"] is not None:
            number = gatewords.number(info)
            where = f"{',' if number else ''} at commit {info['head'][:8]}{gatewords.changes(info)}" if info["head"] is not None else ""
            found = (gatewords.own_run(branch, info, code) if branch else
                     f"{('' if side == 'anchor' else 'release ') + code(tag) if tag else 'plan ' + info['plan_id'][:8]}{number}{where}")
            out.append(f"{name}: {found}.")
    if any(gatewords.old_news(report, item) for item in report["reasons"]):
        out.append("It has another lock, so nothing was compared with it.")
    return [" ".join(out)] if out else []


def _receipt(url: str) -> str:
    """How to get the file, for somebody who never saw a run of GitHub Actions: it gives its files only to who is signed in."""
    found = _RUN.match(url)
    get = (f"[get it here]({url})" if found is None else f"sign in to GitHub and [download it]({url})" if found["file"] else
           f'sign in to GitHub, open [this run]({url}), and take the file from "Artifacts" at the bottom')
    kept = " GitHub deletes the file, usually after 90 days." if found else ""
    return f"Receipt file: {get}. Then open it on [the check page]({PAGE}), which uploads nothing.{kept}"


def _links(report: dict) -> list[str]:
    context, out = report["context"] or {}, []
    receipt, run = (url if isinstance(url, str) and _URL.fullmatch(url) else None for url in map(context.get, ("receipt_url", "run_url")))
    if receipt is not None:
        out.append(_receipt(receipt))
    if run is not None:
        out.append(f"[The run of this check]({run}) has its log.")
    return out


def _fold(report: dict, runs: _Runs | None, code, worse: bool) -> list[str]:
    """Everything that can wait. Its first line holds fixed words only, and it ends the comment, so that a caller can add lines
    of its own."""
    compare, tested, parts, links = report["compare"], _tested(report["compare"]), {}, _links(report)
    if tested:
        few = gatewords.few_errors(compare, lambda side: f"results {'now' if side == 'candidate' else runs.was}")
        old = gatewords.old_baseline(report)
        parts["the runs"] = [_counts(compare, runs.was), *_twins(report, runs.was), *([old] if old else []), *_joined(few)]
        parts["cases that moved"] = _moved(compare, runs, code)
        parts["cases that passed none of the runs"] = _all_that_never_passed(report, f", {runs.was} or now", code)
        parts["what this check can see"] = _joined([*_notices(tested, runs), *(_open(tested, runs, _word(report)) if worse else [])])
    else:
        parts["cases that passed none of the runs"] = _all_that_never_passed(report, "", code)
    parts["the commits"] = _origins(report, code)
    parts["the receipt" if links and links[0].startswith("Receipt") else "the log"] = links
    names = [name for name, found in parts.items() if found]
    if not names:
        return []
    said = " and ".join(names) if len(names) < 3 else f"{', '.join(names[:-1])}, and {names[-1]}"
    return ["\n\n".join([f"<details><summary>More: {said}</summary>", *(text for found in parts.values() for text in found), "</details>"])]


def comment(report: dict, plain, escape, stops: set[str]) -> str:
    """The whole comment. The first line is the answer and nothing else. plain writes characters from a file that a reader
    cannot see as escapes, escape does the same and Markdown too. stops: the reasons that leave nothing to compare."""
    def code(value):
        return code_span(plain(value))

    compare, anchor, was = report["compare"], report["anchor"], _was(report)
    tested, worse, line = _tested(compare), _word(report).startswith("worse"), _first_line(report, stops, code)
    runs = _Runs(compare, was) if tested else None
    listed, ways = _listed(report, escape, code)
    bare = _first_line(report, stops, lambda _: "")  # A name can be anything.
    early = "not compared, " in bare or bare.endswith("another reason")
    # Beside a claim that is worse, all others wait until its cases and the next step are said.
    (answer, later), cases = _answer(report, was, code), _cases(compare, runs, code, worse)
    if hint := failures.hint(report["candidate"].get("failures", [])):  # Behind the sentence about the runs that failed.
        if tested and gatewords.died(report, "candidate") is None:
            later.insert(0, hint)
        else:
            answer.append(hint)
    if worse:
        later += _cases(compare, runs, code, False)
    if tested:
        later = [*_failed(compare, was, _causes(report, was, code)), *later]
        (later if worse else cases).extend([*_repaired(runs, code)[0], *_on_either_side(report, runs, code)])
    if anchor is not None:
        cases += _cases(anchor["compare"], _Runs(anchor["compare"], f"in {_release(report, code)}"), code, True,
                        [item["claim"] for item in report["reasons"] if _softened(report, item)])
    seen = _joined(_open(tested, runs, _word(report))) if tested and not worse else []
    # Whoever decides about a changed lock sees the numbers first.
    answer = [*answer, *ways] if early and not tested and anchor is None else [*ways, *answer] if early else answer
    out = [line, *_warnings(report, was, code), *(listed if early else []), *answer, *cases, *_next(report, code), *later, *_before(report, code), *seen,
           *([] if early else [*listed, *ways]), *_table(tested, was), *_new_cases(report), *_earlier(report), *_fold(report, runs, code, worse)]
    return "\n\n".join(out) + "\n"
