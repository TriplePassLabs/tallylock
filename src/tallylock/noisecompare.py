"""0.3 Parts 1 and 2.1: the noise rule on two receipt files (tallylock.claim-compare.v2).

claimcompare.py stays the 0.2 rule, unchanged. This module reads the same files and hands per-run results to
noise.py."""
from __future__ import annotations

from collections import Counter
from fractions import Fraction

from . import claims, compare as setups, ledger, noise, receipt, tally
from .errors import TallyLockError
from .imports import lock as locks


FORMAT = "tallylock.claim-compare.v2"
CLAIMS = ("pass_rate", "cost", "interventions", "score")
BLOCKING = ("dataset", "harness", "prompt template", "decoding")  # the setup fields that compare_setups blocks on


def _state(data: bytes) -> tuple[dict | None, str | None]:
    """One receipt file's checked state, or the reason it cannot be compared."""
    report, state = receipt.verify_state(data, check_proofs=True)
    if (report["integrity"] != "intact" or "proof_mismatch" in report or state is None
            or report["import"]["state"] == "inconsistent"):
        return None, "not_valid"
    return state, None


def _info(state: dict) -> dict:
    return state["manifest"]["metadata"]["tallylock_plan"]


def _counts(entries: list) -> dict:
    completed = sum(entry["outcome"] == "completed" for entry in entries)
    return {"runs": len(entries), "completed": completed, "failed": len(entries) - completed}


def is_earlier(base: dict, cand: dict) -> bool:
    """0.2 build note 1: the baseline's ledger lines are the first lines of the candidate's, byte for byte."""
    earlier, lines = base["doc"]["ledger"], cand["doc"]["ledger"]
    return [item.encode("utf-8") for item in lines[:len(earlier)]] == [item.encode("utf-8") for item in earlier]


def _apart(base: dict, cand: dict) -> bool:
    """Whether two ledgers of one plan have no run in common. Each line names the one before it, so with one they share the first too."""
    return base["doc"]["ledger"][0] != cand["doc"]["ledger"][0]


def _empty(reason: str | None, same_plan: bool = False, base: dict | None = None, cand: dict | None = None,
           added: int = 0) -> dict:
    states = {name: None if reason is None else {"state": "not_comparable"} for name in CLAIMS[:3]}
    return {"format": FORMAT, "reason": reason, "same_plan": same_plan, "added_cases": added,
            "baseline": None if base is None else _counts(base["entries"]),
            "candidate": None if cand is None else {**_counts(cand["entries"]), "compared": 0},
            "min_detectable": None, **states, "score": None, "setup": None}


def attempts(state: dict, after: int = 0, lock: dict | None = None) -> claims.Attempts:
    """The claim inputs of a locked plan's completed attempts after ledger line `after`. With a lock that lists fewer cases,
    as if the attempts had been recorded with that one (r3.6)."""
    own, results = _info(state)["lock"], state["import"]["case_results"]
    if lock is not None:
        places = {case: place for place, case in enumerate(own["set"]["case_ids"])}
        kept = [places[case] for case in lock["set"]["case_ids"]]
        results = {seq: {**result, **{name: [result[name][place] for place in kept]  # None: the lock has no such rule.
                                      for name in ("verdict", "cost", "interventions") if result[name] is not None}}
                   for seq, result in results.items()}
    data = claims.Attempts(lock or own, state["entries"], results)
    data.completed = [seq for seq in data.completed if seq > after]
    return data


def scored(state: dict, after: int = 0) -> tuple[list[Fraction], int]:
    """(the scores of the completed attempts after ledger line `after`, how many of those carry no score)."""
    entries = [entry for entry in state["entries"][after:] if entry["outcome"] == "completed"]
    scores = tally._scores(entries)
    return scores, len(entries) - len(scores)


def compare(baseline: bytes, candidate: bytes, min_detectable: str = noise.MIN_DETECTABLE) -> dict:
    """compare --claims with the noise rule, on two receipt files of plans with a lock."""
    (base, bad_base), (cand, bad_cand) = _state(baseline), _state(candidate)
    if bad_base or bad_cand:
        return _empty("not_valid", False, base, cand)
    if _info(base).get("lock") is None or _info(cand).get("lock") is None:
        return _empty("no_lock", False, base, cand)
    return compare_states(base, cand, min_detectable)


def _by_attempt(claim: dict, completed: list[int]) -> dict:
    """N-8c: the runs to look at under the numbers of their attempts, which a failed attempt moves on."""
    found = claim["runs_disagree"]
    return claim if found is None else {**claim, "runs_disagree": {
        **found, "runs": [completed[place - 1] for place in found["runs"]]}}


def errors(data) -> dict:
    """How many case results of these runs are errors. A case that is missing has no result."""
    flat = [verdict for column in data.columns("verdict") for verdict in column]
    return {"errors": flat.count("error"), "results": len(flat) - flat.count("missing")}


def _unanswered(data) -> dict[str, list[int]]:
    """The places of the cases that no run of these answered: without a result in all of them, or with an error in some and
    no result in the others."""
    seen = [set(case) for case in zip(*data.columns("verdict"))]
    return {"no_result": [place for place, kinds in enumerate(seen) if kinds == {"missing"}],
            "errored": [place for place, kinds in enumerate(seen) if "error" in kinds and kinds <= {"error", "missing"}]}


def _explained(claim: dict, before: list, after: list, names: list[str], was: dict, now: dict) -> dict:
    """A case that gives no result or only errors counts as failed, so it looks like one that broke, or like one that was
    fixed when the baseline did so. before and after say in which runs a case was good. was and now hold the places of the
    cases that no baseline run answered, and that no candidate run did but one before: no_result and errored."""
    if claim["broken"] is None:
        return claim
    out = {**claim, "fixed": dict(claim["fixed"])}
    listed = {*claim["broken"]["cases"], *claim["fixed"]["cases"],
              *(row["case"] for key in ("fell", "rose") for row in claim[key]["cases"])}
    for key, places in now.items():
        if places:
            broken = [place for place in places if all(run[place] for run in before) and not any(run[place] for run in after)]
            out[key] = {"count": len(places), "broken": len(broken),
                        "cases": [names[place] for place in places if names[place] in listed]}
    for key, places in was.items():
        if fixed := [names[place] for place in places if all(run[place] for run in after) and not any(run[place] for run in before)]:
            out["fixed"][key] = {"count": len(fixed), "cases": [name for name in fixed if name in claim["fixed"]["cases"]]}
    return out


def _dataset(state: dict) -> str | None:
    """The digest of the dataset file that the plan recorded. A receipt file passes its checks with any setup value."""
    try:
        return (ledger.validate_setup(_info(state).get("setup") or {}).get("dataset") or {}).get("sha256")
    except TallyLockError:
        return None


def missing(data) -> int:
    """How many cases of these runs have no result."""
    return sum(column.count("missing") for column in data.columns("verdict"))


def gave(values: list[dict], cases: int) -> dict:
    """0.3.7: what the finished runs of a plan with a lock gave, each with its case results. results: one for each of the lock's cases in each
    run."""
    found, codes = (Counter(item for value in values for item in value[name]) for name in ("verdict", "error"))
    return {"runs": len(values), "cases": cases, "results": len(values) * cases, "passed": found["pass"], "errors": found["error"],
            "missing": found["missing"], "error_codes": {code: codes[code] for code in sorted(code for code in codes if code is not None)}}


def mostly_errors(found: dict) -> bool:
    """Whether half of what gave() counted or more are errors or missing, so that nothing can be compared with the rest."""
    return 0 < found["results"] <= 2 * (found["errors"] + found["missing"])


def without_answer(result: dict, found: dict) -> dict:
    """A comparison in which a side gave mostly errors: as in the gate, it says nothing of the claims then. found: gave() of each such side."""
    kept = {key: value for key, value in result.items() if key not in ("error_results", "dataset_changed")}
    return {**kept, "reason": "mostly_errors", "candidate": {**result["candidate"], "compared": 0}, "min_detectable": None,
            **{name: {"state": "not_comparable"} for name in CLAIMS[:3]}, "results": found}


def answered(state: dict) -> dict:
    """The same runs, as if every case that ended in an error or has no result had passed and had needed nobody."""
    def mild(value):
        without = [verdict in ("error", "missing") for verdict in value["verdict"]]
        return {**value, "verdict": ["pass" if bad else verdict for bad, verdict in zip(without, value["verdict"])],
                "interventions": value["interventions"] and [0 if bad else count for bad, count in zip(without, value["interventions"])]}
    rows = state["import"]
    return {**state, "import": {**rows, "case_results": {seq: mild(value) for seq, value in rows["case_results"].items()}}}


def compare_states(base: dict, cand: dict, min_detectable: str, apart: bool = False) -> dict:
    """The locked claims of two states that passed their checks. Tolerances are the baseline's. apart: see compare_sides."""
    lock, other = _info(base)["lock"], _info(cand)["lock"]
    same = base["doc"]["plan_id"] == cand["doc"]["plan_id"]
    added = locks.added_cases(lock, other)
    if added is None:
        return _empty("different_lock", same, base, cand)
    if same and not is_earlier(base, cand):
        if not (apart and _apart(base, cand)):
            return _empty("forked_ledger", same, base, cand)
        same = False
    left, right = attempts(base), attempts(cand, len(base["entries"]) if same else 0, lock if added else None)  # N-1
    out = _empty(None, same, base, cand, len(added))
    out["candidate"]["compared"] = len(right.completed)
    tolerance = lock["tolerance"]

    def passes(data):
        return [[int(verdict == "pass") for verdict in column] for column in data.columns("verdict")]

    def needed(data):
        # As in 0.2: a missing case counts as needing a human.
        return [[int(verdict == "missing" or count >= 1) for verdict, count in zip(verdicts, counts)]
                for verdicts, counts in zip(data.columns("verdict"), data.columns("interventions"))]

    def money(data):
        return [(Fraction(total, claims.UNIT), finished, unknown) for total, unknown, finished in claims.spent(data)]

    def without(data):
        return [[not flag for flag in run] for run in needed(data)]

    names, was, now = lock["set"]["case_ids"], _unanswered(left), _unanswered(right)
    # What was the same before explains nothing. A case with an error had a result, so one that has none now was not run.
    now = {"no_result": sorted({*now["no_result"]} - {*was["no_result"]}),
           "errored": sorted({*now["errored"]} - {*was["no_result"], *was["errored"]})}
    found = {"baseline": errors(left), "candidate": errors(right)}
    if any(side["errors"] for side in found.values()):
        out["error_results"] = found  # Not "errors": in a report of the command line that is why it failed.
    files = _dataset(base), _dataset(cand)
    if None not in files and files[0] != files[1]:
        out["dataset_changed"] = True  # The lock fixes which cases count, not what stands in that file.
    out["min_detectable"] = min_detectable
    out["pass_rate"] = _explained(_by_attempt(noise.pass_rate(
        passes(left), passes(right), tolerance["pass_rate"], names, min_detectable), left.completed),
        passes(left), passes(right), names, was, now)
    if lock["cost"] is not None:
        out["cost"] = noise.cost(money(left), money(right), tolerance["cost_per_finished_task"])
    if lock["interventions"] is not None:
        out["interventions"] = _explained(_by_attempt(noise.interventions(
            needed(left), needed(right), tolerance["intervention_rate"], names, min_detectable), left.completed),
            without(left), without(right), names, was, now)
    return out


def _setup(base: dict, cand: dict) -> dict:
    """C-2 by field name only: what blocks, what is the change under test, which blocking settings only the baseline
    recorded and whether both sides recorded the digest of their dataset."""
    infos = []
    for state in (base, cand):
        info = _info(state)
        if info.get("setup") is not None:
            ledger.validate_setup(info["setup"])  # a receipt file passes its checks with any setup value
        infos.append({**info, "setup": info.get("setup") or {}})
    differ, unknown = setups.compare_setups(*infos)

    def names(items):
        # A decoding setting is named by its file, so only the word decoding is kept.
        return list(dict.fromkeys(item["field"].partition(".")[0] for item in items))
    digests = [(info["setup"].get("dataset") or {}).get("sha256") is not None for info in infos]
    dropped = names(item for item in unknown if item["missing"] == "right")
    return {"command_changed": any(item["field"] == "command" for item in differ),
            "blocking": names(item for item in differ if item["blocks"]),
            "baseline_only": [name for name in BLOCKING if name in dropped or name == "dataset" and
                              digests == [True, False]],
            "changed": names(item for item in differ if not item["blocks"] and item["field"] != "command"),
            "dataset_known": all(digests)}


def compare_scores(base: dict, cand: dict, direction: str, tolerance: str, min_detectable: str,
                   accept_command: bool = False, apart: bool = False) -> dict:
    """2.1: the plain scores of two states without a lock. apart: see compare_sides."""
    same = base["doc"]["plan_id"] == cand["doc"]["plan_id"]
    if same and not is_earlier(base, cand) and apart and _apart(base, cand):
        same = False
    out = {**_empty(None, same, base, cand), "min_detectable": min_detectable}
    if same and not is_earlier(base, cand):
        return {**out, "reason": "forked_ledger", "score": {"state": "not_comparable"}}
    after = len(base["entries"]) if same else 0
    out["candidate"]["compared"] = _counts(cand["entries"][after:])["completed"]
    try:
        out["setup"] = _setup(base, cand)
    except TallyLockError:
        return {**out, "reason": "setup_unreadable", "score": {"state": "not_comparable"}}
    setup_differs = bool(out["setup"]["blocking"] or out["setup"]["baseline_only"])
    if setup_differs or out["setup"]["command_changed"] and not accept_command:
        return {**out, "reason": "different_setup" if setup_differs else "different_command",
                "score": {"state": "not_comparable"}}
    (left, left_bare), (right, right_bare) = scored(base), scored(cand, after)
    out["score"] = noise.score(left, right, direction, tolerance, min_detectable)
    if out["score"]["state"] == "not_comparable":
        return {**out, "reason": "scores_too_long"}
    out["score"]["unscored"] = {"baseline": left_bare, "candidate": right_bare}
    return out


def compare_sides(base: dict | None, cand: dict | None, direction: str | None, tolerance: str, min_detectable: str,
                  accept_command: bool = False, apart: bool = False) -> dict:
    """The gate's comparison: locked claims, plain scores, or the reason neither applies. None is a broken file. apart: whether two ledgers
    of one plan without a run in common are two samples of it. For a baseline and its candidate they are not: one of them must be wrong."""
    if base is None or cand is None:
        return _empty("not_valid", False, base, cand)
    locked = [_info(state).get("lock") is not None for state in (base, cand)]
    if all(locked):
        return compare_states(base, cand, min_detectable, apart)
    if any(locked):  # C-5
        return _empty("different_lock", False, base, cand)
    if direction is None:
        return _empty("no_lock", False, base, cand)
    return compare_scores(base, cand, direction, tolerance, min_detectable, accept_command, apart)
