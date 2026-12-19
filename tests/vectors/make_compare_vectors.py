"""Write the comparison vectors of 0.2 step 2 (spec 7.3): pairs of receipt files and the Part 4 states.

Run it in the worker: bash .planning/worker.sh script tests/vectors/make_compare_vectors.py
See tests/vectors/compare/README.md.
"""
from __future__ import annotations

import json
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent, HERE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import make_claim_vectors as build  # noqa: E402
from tallylock import claimcompare  # noqa: E402
from tallylock.imports import lock as locks  # noqa: E402


OUT = HERE/"compare"
NAMES = ("baseline.tallylock.json", "candidate.tallylock.json")


def lock(*, tolerance=None, case_ids=build.CASES, profile="deepeval-test-run-v1", value="1", cost="lock_declared"):
    made = build.make_lock(profile, case_ids, cost=cost, tolerance=tolerance)
    if value != "1":
        made["pass_rule"]["conditions"][0]["value"] = value
        made = locks.validate(made)
    return made


def tol(pass_rate="0", cost="0", interventions="0"):
    return {"pass_rate": pass_rate, "cost_per_finished_task": cost, "intervention_rate": interventions}


def runs(*verdicts, costs=None, counts=None, tag=""):
    """One completed import attempt per verdict string (p pass, f fail, e error, m missing)."""
    names = {"p": "pass", "f": "fail", "e": "error", "m": "missing"}
    out = []
    for index, text in enumerate(verdicts):
        verdict = [names[char] for char in text]
        spec = {"verdict": verdict, "exports": [f'{{"run": "{tag}{index}"}}'.encode()]}
        if costs is not None:
            spec["cost"] = [None if verdict[k] == "missing" else costs[index][k] for k in range(len(verdict))]
        if counts is not None:
            spec["interventions"] = [None if verdict[k] == "missing" else counts[index][k] for k in range(len(verdict))]
        out.append(spec)
    return out


def failed(count):
    return [{"failed": "import_no_rows", "exports": [b"[]"]} for _ in range(count)]


C1 = ["0.001", "0.001", "0.001"]


def cases():
    base = lock()
    same = runs("ppf", "ppp", costs=[C1, C1], counts=[[0, 1, 0], [0, 0, 0]])
    yield "equal-values-tolerance-0", (base, same), (base, runs("ppf", "ppp", costs=[C1, C1],
                                                                counts=[[0, 1, 0], [0, 0, 0]], tag="c"))
    yield "one-case-worse-tolerance-0", (base, same), (base, runs("pff", "ppp", costs=[C1, C1],
                                                                  counts=[[0, 1, 0], [0, 0, 0]], tag="c"))
    wide = lock(tolerance=tol("0.34", "1", "0.2"))
    yield "worse-within-baseline-tolerance", (wide, same), (wide, runs("pff", "ppp", costs=[C1, C1],
                                                                       counts=[[0, 1, 0], [0, 0, 0]], tag="c"))
    yield "candidate-tolerance-ignored", (base, same), (wide, runs("pff", "ppp", costs=[C1, C1],
                                                                   counts=[[0, 1, 0], [0, 0, 0]], tag="c"))
    yield "only-tolerance-differs-comparable", (wide, same), (base, runs("ppf", "ppp", costs=[C1, C1],
                                                                         counts=[[0, 1, 0], [0, 0, 0]], tag="c"))
    yield "different-case-ids", (base, same), (lock(case_ids=["c1", "c2", "c4"]), runs("ppf", tag="c"))
    yield "different-pass-rule", (base, same), (lock(value="0.5"), runs("ppf", tag="c"))
    yield "different-profile", (base, same), (lock(profile="langsmith-runs-v1"), runs("ppf", tag="c"))
    yield "baseline-unknown-cost", (base, runs("ppf", costs=[["0.001", None, "0.001"]])), (base, runs("ppf", tag="c"))
    yield "candidate-lower-bound-already-worse", (base, runs("ppf", costs=[C1])), (
        base, runs("ppf", costs=[["0.01", None, "0.001"]], tag="c"))
    yield "candidate-lower-bound-not-yet-worse", (base, runs("ppf", costs=[["0.01", "0.01", "0.01"]])), (
        base, runs("ppf", costs=[["0.001", None, "0.001"]], tag="c"))
    yield "candidate-finished-zero", (base, runs("ppf")), (base, runs("fff", tag="c"))
    yield "baseline-zero-completed", (base, failed(2)), (base, runs("ppf", tag="c"))
    yield "candidate-zero-completed", (base, runs("ppf")), (base, failed(1))
    yield "no-lock", (None, None), (base, runs("ppf"))
    yield "one-file-broken", (base, runs("ppf")), "broken"
    # Worst tests, pass rate: mean held but one run fell; mean fell but the worst run rose; both within tolerance.
    yield "pass-mean-held-worst-worse", (base, runs("ppf", "ppf")), (base, runs("ppp", "pff", tag="c"))
    yield "pass-mean-worse-worst-better", (base, runs("ppp", "fff")), (base, runs("pff", "pff", tag="c"))
    yield "pass-both-within-tolerance", (lock(tolerance=tol("0.34")), runs("ppp", "ppf")), (
        lock(tolerance=tol("0.34")), runs("ppf", "pff", tag="c"))
    cheap, dear = ["0.001"] * 3, ["0.003"] * 3
    yield "cost-per-held-worst-worse", (base, runs("ppp", "ppp", costs=[cheap, dear])), (
        base, runs("ppp", "ppp", costs=[["0.0005"] * 3, ["0.0035"] * 3], tag="c"))
    yield "cost-per-worse-worst-better", (base, runs("ppp", "ppp", costs=[cheap, ["0.005"] * 3])), (
        base, runs("ppp", "ppp", costs=[["0.004"] * 3, ["0.004"] * 3], tag="c"))
    yield "cost-both-within-tolerance", (lock(tolerance=tol(cost="0.5")), runs("ppp", costs=[cheap])), (
        lock(tolerance=tol(cost="0.5")), runs("ppp", costs=[["0.0014"] * 3], tag="c"))
    yield "cost-candidate-worst-unbounded", (base, runs("ppp", "ppf")), (base, runs("ppp", "fff", tag="c"))
    yield "cost-both-worst-unbounded", (base, runs("ppp", "fff")), (base, runs("ppp", "fff", tag="c"))
    yield "cost-baseline-worst-lower-bound", (base, runs("ppp", "ppp", costs=[cheap, ["0.001", None, "0.001"]])), (
        base, runs("ppp", "ppp", costs=[cheap, cheap], tag="c"))
    yield "cost-candidate-worst-lower-bound-past-bar", (base, runs("ppp", costs=[cheap])), (
        base, runs("ppp", "ppp", costs=[cheap, ["0.009", None, "0.001"]], tag="c"))
    yield "domain-unbounded-baseline-vs-lower-bound", (base, runs("ppp", "fff")), (
        base, runs("ppp", "ppp", costs=[cheap, ["0.009", None, "0.001"]], tag="c"))
    yield "domain-unbounded-baseline-vs-number", (base, runs("ppp", "fff")), (base, runs("ppp", "ppp", tag="c"))
    yield "domain-unbounded-baseline-vs-unbounded", (base, runs("ppp", "fff")), (base, runs("pff", "fff", tag="c"))
    yield "domain-lower-bound-below-bar", (base, runs("ppp", costs=[["0.01"] * 3])), (
        base, runs("ppp", costs=[["0.001", None, "0.001"]], tag="c"))
    yield "domain-lower-bound-past-bar", (base, runs("ppp", costs=[cheap])), (
        base, runs("ppp", costs=[["0.01", None, "0.001"]], tag="c"))
    low, high = [[0, 0, 0], [0, 0, 1]], [[1, 0, 0], [0, 0, 0]]
    yield "interventions-rate-held-worst-worse", (base, runs("ppp", "ppp", counts=[[1, 0, 0], [0, 0, 1]])), (
        base, runs("ppp", "ppp", counts=[[1, 1, 0], [0, 0, 0]], tag="c"))
    yield "interventions-rate-worse-worst-better", (base, runs("ppp", "ppp", counts=[[1, 1, 1], [0, 0, 0]])), (
        base, runs("ppp", "ppp", counts=[[1, 1, 0], [1, 1, 0]], tag="c"))
    yield "interventions-both-within-tolerance", (lock(tolerance=tol(interventions="0.34")),
                                                  runs("ppp", "ppp", counts=low)), (
        lock(tolerance=tol(interventions="0.34")), runs("ppp", "ppp", counts=high, tag="c"))
    yield "interventions-missing-counts-as-needed", (base, runs("ppp", counts=[[0, 0, 0]])), (
        base, runs("ppm", counts=[[0, 0, 0]], tag="c"))


def side(value):
    if value == "broken":
        return b'{"format": "tallylock.receipt-file.v1"}\n'
    made_lock, specs = value
    if made_lock is None:
        return build.base.encode(build.base.Builder(None).doc([{"score": (3, 4)}]))
    return build.encode(build.doc(made_lock, specs))


def verdict(case_dir: Path) -> dict:
    result = claimcompare.compare(*((case_dir/name).read_bytes() for name in NAMES))
    return {name: (result[name]["state"] if name in result else None) for name in ("pass_rate", "cost", "interventions")} | {
        "reason": result["reason"],
        "tests": {name: {key: value for key, value in result[name].items() if key != "state"}
                  for name in ("pass_rate", "cost", "interventions") if name in result}}


def generate(out: Path = OUT) -> list[str]:
    out.mkdir(parents=True, exist_ok=True)
    for old in out.iterdir():
        if old.is_dir():
            shutil.rmtree(old)
    names = []
    for name, baseline, candidate in cases():
        assert name not in names, name
        names.append(name)
        (out/name).mkdir()
        (out/name/NAMES[0]).write_bytes(side(baseline))
        (out/name/NAMES[1]).write_bytes(side(candidate))
        (out/name/"expected.json").write_text(json.dumps(verdict(out/name), indent=2) + "\n")
    return names


if __name__ == "__main__":
    written = generate()
    print(f"wrote {len(written)} comparison cases to {OUT}")
