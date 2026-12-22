"""Spec r3.6: a candidate whose lock only adds cases is compared on the baseline's cases. The mirror: the answer is the one
that the same runs would have given if they had been recorded with the old lock."""
import importlib.util
from pathlib import Path
import random

import pytest

from tallylock import noisecompare
from tallylock.imports import lock as locks


VECTORS = Path(__file__).parent/"vectors"


@pytest.fixture(scope="module")
def make():
    spec = importlib.util.spec_from_file_location("make_noise_vectors_for_added_cases", VECTORS/"make_noise_vectors.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def drawn(seed):
    """Random runs, costs and human counts of 4 to 14 old cases and 1 to 5 new ones with names in any order."""
    draw = random.Random(f"r3.6 {seed}")
    old, new, runs = draw.randint(4, 14), draw.randint(1, 5), draw.choice([3, 4, 5])
    names = [f"{draw.choice('acxz')}{index:02d}{draw.choice(['', 'é', '-b'])}" for index in range(old + new)]
    draw.shuffle(names)
    rates = [draw.choice([0, .3, .7, 1, 1]) for _ in range(old + new)]
    shift = [draw.choice([0, 0, -.5]) for _ in range(old + new)]

    def side(count, worse):
        verdicts = ["".join("1" if draw.random() < rates[k] + worse * shift[k] else "0" for k in range(count)) for _ in range(runs)]
        costs = [[draw.choice(["0.01", "0.0123", None, "0.2"]) for _ in range(count)] for _ in range(runs)]
        return verdicts, costs, [[draw.choice([0, 0, 0, 1]) for _ in range(count)] for _ in range(runs)]
    return old, names, side(old, 0), side(old + new, 1)


@pytest.mark.parametrize("seed", range(40))
def test_added_cases_change_nothing_but_their_number(make, seed):
    with make.base.fixed_forge() as forge:
        files = make.Files(forge)
        old, names, left, right = drawn(seed)

        def receipt(side, head, tag, count):
            order = sorted(range(count), key=lambda place: names[place].encode())  # as a lock lists its cases
            verdicts, costs, counts = ([[row[place] for place in order] for row in part] for part in side)
            return files.imports(["".join(run) for run in verdicts], head, tag=tag, names=[names[place] for place in order],
                                 costs=costs, counts=counts)
        base = receipt(left, make.gates.BASE_HEAD, "b", old)
        grown = noisecompare.compare(base, receipt(right, make.gates.CAND_HEAD, "c", len(names)))
        mirror = noisecompare.compare(base, receipt(right, make.gates.CAND_HEAD, "c", old))
    assert (mirror["reason"], mirror["added_cases"]) == (None, 0)
    assert grown == {**mirror, "added_cases": len(names) - old}


def lock(**changes):
    value = {"format": "tallylock.lock.v1", "profile": "p", "options": {}, "pass_rule": 1, "cost": None, "interventions": None,
             "tolerance": {"pass_rate": "0"},
             "set": {"name": "n", "tool_ref": None, "content_sha256": None, "case_count": 2, "case_ids": ["a", "b"]}}
    given = changes.pop("ids", None)
    if given is not None:
        value["set"] = {**value["set"], "case_ids": given, "case_count": len(given), **changes.pop("set", {})}
    return {**value, **changes}


@pytest.mark.parametrize("new, added", [
    (lock(), []), (lock(tolerance={"pass_rate": "0.1"}), []), (lock(ids=["a", "b", "c"]), ["c"]),
    (lock(ids=["a", "aa", "b"], set={"name": "m", "content_sha256": "0" * 64, "tool_ref": "x"}), ["aa"]),
    (lock(ids=["a", "b", "c"], tolerance={"pass_rate": "0.1"}), ["c"]),
    (lock(ids=["a"]), None), (lock(ids=["a", "c"]), None), (lock(ids=["a", "c", "d"]), None), (lock(ids=["A", "b", "c"]), None),
    (lock(ids=["a", "b"], set={"name": "m"}), None), (lock(ids=["a", "b"], set={"content_sha256": "0" * 64}), None),
    (lock(ids=["a", "b", "c"], pass_rule=2), None), (lock(ids=["a", "b", "c"], profile="q"), None),
    (lock(ids=["a", "b", "c"], cost={"currency": "USD"}), None), (lock(ids=["a", "b", "c"], options={"x": 1}), None),
    (lock(ids=["a", "b", "c"], interventions={"matchers": []}), None),
])
def test_only_a_longer_list_with_every_old_case_counts_as_added(new, added):
    assert locks.added_cases(lock(), new) == added
