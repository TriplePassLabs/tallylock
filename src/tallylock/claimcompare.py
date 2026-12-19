"""Part 4 of 0.2 step 2: is a candidate's claim worse than the baseline's? (tallylock.claim-compare.v1)"""
from __future__ import annotations

from decimal import Decimal
from fractions import Fraction

from . import claims, receipt
from .imports import lock as locks


FORMAT = "tallylock.claim-compare.v1"
UNBOUNDED = "unbounded"


def _side(data: bytes) -> dict:
    """One receipt file's checks and exact claim values, or the reason it cannot be compared."""
    report = receipt.verify_data(data, check_proofs=True)
    _, state = receipt._inspect(data)
    if (report["integrity"] != "intact" or "proof_mismatch" in report or state is None
            or report["import"]["state"] == "inconsistent"):
        return {"reason": "not_valid", "report": report}
    lock = state["manifest"]["metadata"]["tallylock_plan"].get("lock")
    if lock is None or report["import"]["state"] != "consistent":
        return {"reason": "no_lock", "report": report}
    data = claims.Attempts(lock, state["entries"], state["import"]["case_results"])
    side = {"reason": None, "lock": lock, "report": report,
            "counts": {"runs": len(state["entries"]), "completed": len(data.completed),
                       "failed": len(state["entries"]) - len(data.completed)},
            "pass_rate": claims.pass_rate(data)[1]}
    if lock["cost"] is not None:
        side["cost"] = claims.cost(data)[1]
    if lock["interventions"] is not None:
        side["interventions"] = claims.intervention(data)[1]
    return side


def _combine(*tests: str) -> str:
    if "worse" in tests:
        return "worse"
    if "unknown" in tests:
        return "unknown"
    return "not_worse"


def _higher_is_better(base, cand, name, t):
    if base["completed"] == 0 or cand["completed"] == 0:
        return "unknown"
    return "worse" if cand[name] < base[name] - t else "not_worse"


def _lower_is_better(base, cand, name, t):
    if base["completed"] == 0 or cand["completed"] == 0:
        return "unknown"
    return "worse" if cand[name] > base[name] + t else "not_worse"


def _cost_per(base, cand, t):
    """The per-task test: the unknown column first, except that a worse result from a candidate lower bound stands."""
    if base["per"] is None or base["per_bound"] or cand["completed"] == 0:
        return "unknown"
    if cand["per"] is None:
        return "worse"
    if cand["per"] > base["per"] * (1 + t):
        return "worse"
    return "unknown" if cand["per_bound"] else "not_worse"


def _cost_worst(base, cand, t):
    """The worst test in the ordered domain: numbers, then unbounded; a lower bound counts as its bound value."""
    if base["worst"] is None or base["worst_bound"] or cand["worst"] is None:
        return "unknown"
    if base["worst"] == UNBOUNDED:
        return "not_worse"
    if cand["worst"] == UNBOUNDED or cand["worst"] > base["worst"] * (1 + t):
        return "worse"
    return "unknown" if cand["worst_bound"] else "not_worse"


def _tolerance(lock, name) -> Fraction:
    return Fraction(Decimal(lock["tolerance"][name]))


def compare(baseline: bytes, candidate: bytes) -> dict:
    """One state per claim type: worse, not_worse, unknown or not_comparable, with the baseline's tolerance."""
    base, cand = _side(baseline), _side(candidate)
    out = {"format": FORMAT, "reason": None, "baseline": base.get("counts"), "candidate": cand.get("counts")}
    reason = ("not_valid" if "not_valid" in (base["reason"], cand["reason"])
              else "no_lock" if "no_lock" in (base["reason"], cand["reason"])
              else "different_lock" if locks.comparison_key(base["lock"]) != locks.comparison_key(cand["lock"])
              else None)
    if reason is not None:
        return {**out, "reason": reason,
                **{name: {"state": "not_comparable"} for name in ("pass_rate", "cost", "interventions")}}
    lock = base["lock"]
    t = _tolerance(lock, "pass_rate")
    tests = {"mean": _higher_is_better(base["pass_rate"], cand["pass_rate"], "mean", t),
             "worst": _higher_is_better(base["pass_rate"], cand["pass_rate"], "worst", t)}
    out["pass_rate"] = {"state": _combine(*tests.values()), **tests}
    if lock["cost"] is not None:
        t = _tolerance(lock, "cost_per_finished_task")
        tests = {"per": _cost_per(base["cost"], cand["cost"], t), "worst": _cost_worst(base["cost"], cand["cost"], t)}
        out["cost"] = {"state": _combine(*tests.values()), **tests}
    if lock["interventions"] is not None:
        t = _tolerance(lock, "intervention_rate")
        tests = {"rate": _lower_is_better(base["interventions"], cand["interventions"], "rate", t),
                 "worst": _lower_is_better(base["interventions"], cand["interventions"], "worst", t)}
        out["interventions"] = {"state": _combine(*tests.values()), **tests}
    return out
