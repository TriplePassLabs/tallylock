"""0.3 Part 1: the noise rule against a brute-force reference, its properties, its vectors and its false-block rate."""
from fractions import Fraction
import importlib.util
from itertools import combinations, product
import json
import math
from pathlib import Path
import random
import re
import sys
import time

import pytest

from tallylock import noise, tally


VECTORS = Path(__file__).parent/"vectors"


def _load(name):
    spec = importlib.util.spec_from_file_location(name, VECTORS/f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


# Q-1. A second implementation that shares no code with noise.py: it lists every way to deal each case's runs to the
# two sides, adds up the binomial term by term and integrates the t density with Simpson's rule.

def round_up(p):
    if isinstance(p, float):
        p = Fraction(round(p * 10**12), 10**12)
    return f"{min(max(math.ceil(p * 10**4), 1), 10**4) / 10**4:.4f}"


def density(x, df):
    return (math.gamma((df + 1) / 2) / math.gamma(df / 2) / math.sqrt(df * math.pi)
            * (1 + x * x / df) ** (-(df + 1) / 2))


def upper_tail(t, df, steps=4000):
    if t < 0:
        return 1 - upper_tail(-t, df, steps)
    h = t / steps
    inside = density(0, df) + density(t, df) + sum((4 if k % 2 else 2) * density(k * h, df) for k in range(1, steps))
    return 0.5 - inside * h / 3


def mixed(spread, runs, nb):
    """Deal one more case: every hand of nb of its runs is as likely as any other."""
    hands, out = [sum(hand) for hand in combinations(runs, nb)], {}
    for total, chance in spread.items():
        for passes in hands:
            out[total + passes] = out.get(total + passes, 0) + chance / len(hands)
    return out


def reference_guard(base, cand, fewest=3):
    if len(base) < fewest or len(cand) < fewest:
        return "not_possible"
    a, b = [sum(run) for run in base], [sum(run) for run in cand]

    def agrees(a, b):
        gap = sum(a) / len(a) - sum(b) / len(b)
        spread = sum((v - sum(a) / len(a)) ** 2 for v in a) + sum((v - sum(b) / len(b)) ** 2 for v in b)
        if gap <= 1e-12 or spread < 1e-12:
            return gap > 1e-12
        df = len(a) + len(b) - 2
        return upper_tail(gap / math.sqrt(spread / df * (1 / len(a) + 1 / len(b))), df) <= .025
    kept = [b]
    while len(kept) <= len(b) // 2:  # up to half of the candidate's runs may be left out, the lowest first
        rest = list(kept[-1])
        rest.remove(min(rest))
        kept.append(rest)
    return "agrees" if any(agrees(a, rest) for rest in kept) else "disagrees"


def reference_drop(base, cand, level):
    na, nb, spread, seen, changed = len(base), len(cand), {0: Fraction(1)}, 0, 0
    for case in range(len(base[0])):
        runs = [run[case] for run in base] + [run[case] for run in cand]
        if len(set(runs)) > 1:
            changed, seen, spread = changed + 1, seen + sum(runs[na:]), mixed(spread, runs, nb)
    tail = sum((p for total, p in spread.items() if total <= seen), Fraction(0))
    return {"level": level, "p": round_up(tail), "significant": tail <= Fraction(level), "method": "exact",
            "informative_cases": changed, "run_guard": reference_guard(base, cand)}


def reference_broken(base, cand, level):
    """(test B, the broken cases, how many broken cases it takes)."""
    na, nb = len(base), len(cand)
    columns = list(zip(zip(*base), zip(*cand)))
    eligible = sum(sum(a) + sum(b) == na for a, b in columns)
    broken = [index for index, (a, b) in enumerate(columns) if all(a) and not any(b)]
    chance = Fraction(1, len(list(combinations(range(na + nb), nb))))

    def tail(eligible, count):
        return sum((math.comb(eligible, j) * chance**j * (1 - chance)**(eligible - j)
                    for j in range(count, eligible + 1)), Fraction(0))
    p, settled = tail(eligible, len(broken)), eligible - len(broken)
    notice = next((c for c in range(1, len(columns) + 1) if tail(settled + c, c) <= Fraction(level)), None)
    return {"level": level, "p": round_up(p), "significant": p <= Fraction(level), "eligible": eligible,
            "count": len(broken)}, broken, notice


def reference_half(base, cand, level, times=1):
    """0.3.4: one failed candidate run more in case after case that passed everywhere, until the normal form of test D calls
    all of them together more than chance. times: with so many times the runs, and the same cases flipping as often."""
    na, nb, cases = len(base), len(cand), len(base[0])
    if min(na, nb) < 3:
        return None
    n, z = na + nb, {"0.025": 1.959963984540054, "0.005": 2.5758293035489004}[level]
    totals = [sum(run[index] for run in [*base, *cand]) for index in range(cases)]
    spread, excess, count, seen = times * sum(na * nb * m * (n - m) / (n * n * (n - 1)) for m in totals), 0, 0, False
    na, nb, n = times * na, times * nb, times * n
    while count < nb * cases and not seen:
        count, excess, spread = count + 1, excess + nb * (n - 1) / n - (nb - 1), spread + na * nb * (n - 1) / (n * n * (n - 1))
        seen = excess > .5 and (excess - .5) ** 2 >= z * z * spread - 1e-9
    return f"{math.ceil(Fraction(count * 10**6, nb * cases)) / 10**6:.6f}" if seen else None


def reference_moved(base, cand, names, needed, way=1):
    """Every case that was good in a smaller share of the runs and did not break, the largest fall first; or with way -1 in a
    larger share, without the newly fixed ones."""
    rows = []
    for index, name in enumerate(names):
        was, now = ([run[index] for run in side] for side in (base, cand))
        move = way * (sum(now) / len(now) - sum(was) / len(was))
        if move < -1e-12 and not (all(was) and not any(now)) and not (all(now) and not any(was)):
            rows.append((round(move, 9), name.encode("utf-8"),
                         {"case": name, "baseline": (was if not needed else [1 - v for v in was]).count(1),
                          "candidate": (now if not needed else [1 - v for v in now]).count(1)}))
    return [row[2] for row in sorted(rows, key=lambda row: row[:2])]


def reference_left_out(base, cand, tolerance, level_d, level_b):
    """N-8c: the places of the lowest baseline runs, counted from 1, without which the candidate would be worse."""
    order = sorted(range(len(base)), key=lambda place: (sum(base[place]), place))
    for count in range(1, len(base) // 2 + 1):
        run, rest = base[order[count - 1]], [base[place] for place in order[count:]]
        totals, m = [sum(other) for other in rest], len(rest)
        gap = sum(totals) / m - sum(run)
        spread = sum((total - sum(totals) / m) ** 2 for total in totals)
        far = gap > 1e-9 and (spread < 1e-12 or upper_tail(gap / math.sqrt(spread / (m - 1) * (1 + 1 / m)), m - 1)
                              <= .005)
        if m >= 3 and not far or not reference_drop(rest, [run], "0.005")["significant"]:
            continue
        drop = Fraction(sum(totals), m) - Fraction(sum(sum(other) for other in cand), len(cand))
        shown = (reference_broken(rest, cand, level_b)[0]["significant"]
                 or reference_drop(rest, cand, level_d)["significant"] and reference_guard(rest, cand, 2) == "agrees")
        if shown and drop / len(run) > tolerance:
            return sorted(place + 1 for place in order[:count])
    return []


def reference_disagree(state, test, left_out):
    if state not in ("worse", "unknown") and left_out:
        return "unclear", {"side": "baseline", "runs": left_out}
    if state == "unclear" and test["significant"]:
        return state, {"side": "candidate", "runs": []}
    return state, None


def reference_state(runs, tests, gains, drop, tolerance, notice, cases, share):
    if min(runs) < 3:
        return "unknown"
    if drop > tolerance and any(tests):
        return "worse"
    if drop < 0 and any(gains):
        return "not_worse"
    if notice is None or notice > math.ceil(cases * max(tolerance, share)):
        return "unknown"
    return "unclear" if drop > tolerance else "not_worse"


def random_runs(rng, cases, runs, rates):
    return [[int(rng.random() < rates[case]) for case in range(cases)] for _ in range(runs)]


MIX = (1, 1, 1, 1, .8, .5, .2, 0)


@pytest.mark.parametrize("seed", range(100))
def test_every_field_equals_the_brute_force_reference_on_small_tables(seed):
    rng = random.Random(seed)
    cases, na, nb = rng.randint(1, 9), rng.randint(1, 5), rng.randint(1, 5 if seed < 80 else 7)
    rates = [rng.choice(MIX) for _ in range(cases)]
    broken = [0 if rng.random() < .3 else rate for rate in rates]
    base, cand = random_runs(rng, cases, na, rates), random_runs(rng, cases, nb, broken)
    names = [f"case-{index}" for index in range(cases)]
    tolerance, share = rng.choice(("0", "0.05", "0.25")), rng.choice(("0.10", "0.3", "0.5"))
    out = noise.pass_rate(base, cand, tolerance, names, share)
    before, after = ([Fraction(sum(run), cases) for run in side] for side in (base, cand))
    drop = sum(before) / na - sum(after) / nb
    assert out["observed"] == {"baseline": str(sum(before) / na), "candidate": str(sum(after) / nb),
                               "worse_by": str(drop)}
    assert out["worst"] == {"baseline": str(min(before)), "candidate": str(min(after))}

    def real_drop(test):
        return test["significant"] and test["run_guard"] == "agrees"

    def check(out, level_d, level_b, needed=False):
        for key, way in (("fell", 1), ("rose", -1)):
            moved = reference_moved(base, cand, names, needed, way)
            assert out[key] == {"count": len(moved), "cases": moved, "left_out": 0}
        test, (lost, lost_cases, notice) = reference_drop(base, cand, level_d), reference_broken(base, cand, level_b)
        won, won_cases, _ = reference_broken(cand, base, level_b)
        assert out["test"] == {**test, "half_width": reference_half(base, cand, level_d),
                               "half_width_4x": reference_half(base, cand, level_d, 4), "would_notice": notice}
        steady = [name for index, name in enumerate(names) if min(run[index] for run in base) == 1]
        assert out["broken"] == {**lost, "steady": len(steady), "cases": [names[index] for index in lost_cases], "left_out": 0}
        assert out["fixed"] == {"count": len(won_cases), "cases": [names[index] for index in won_cases],
                                "left_out": 0}
        real = [real_drop(test), lost["significant"]]
        gains = [real_drop(reference_drop(cand, base, level_d)), won["significant"]]
        state = reference_state((na, nb), real, gains, drop, Fraction(tolerance), notice, cases, Fraction(share))
        left_out = reference_left_out(base, cand, Fraction(tolerance), level_d, level_b)
        assert (out["state"], out["runs_disagree"]) == reference_disagree(state, test, left_out)
        assert out["better"] == (min(na, nb) >= 3 and drop < 0 and any(gains) and out["state"] != "unclear")
        assert out["reason"] == ("too_few_runs" if out["state"] == "unknown" else None)
        assert out["causes"] == [name for name, real in zip(("drop", "broken_cases"), real) if real and
                                 out["state"] == "worse"]
    check(out, "0.025", "0.01")
    human = noise.interventions([[1 - v for v in run] for run in base], [[1 - v for v in run] for run in cand],
                                tolerance, names, share)
    check(human, "0.005", "0.005", True)
    assert human["observed"]["worse_by"] == str(drop)
    assert human["worst"] == {"baseline": str(1 - min(before)), "candidate": str(1 - min(after))}


def test_the_full_deal_of_a_tiny_table_gives_the_same_p():
    """No convolution at all: every way to deal the runs of three cases is counted one by one."""
    base, cand = [[1, 1, 1], [1, 1, 0], [1, 0, 1]], [[0, 1, 0], [0, 0, 1]]
    runs = [[run[case] for run in base + cand] for case in range(3)]
    deals = [sum(map(sum, hand)) for hand in product(*(combinations(column, 2) for column in runs))]
    seen = sum(map(sum, cand))
    share = Fraction(sum(value <= seen for value in deals), len(deals))
    assert noise.drop_test(base, cand, "0.025")["p"] == round_up(share)


@pytest.mark.parametrize("seed", range(25))
def test_welch_equals_a_float_reference(seed):
    rng = random.Random(seed)
    low = [Fraction(rng.randint(0, 1000), 1000) for _ in range(rng.randint(2, 6))]
    high = [Fraction(rng.randint(0, 1000), 1000) + Fraction(rng.randint(0, 4), 5) for _ in range(rng.randint(2, 6))]
    out, square = noise.welch(low, high, "0.05")
    a, b = [float(v) for v in low], [float(v) for v in high]
    gap = sum(b) / len(b) - sum(a) / len(a)
    parts = [sum((v - sum(side) / len(side)) ** 2 for v in side) / (len(side) - 1) / len(side) for side in (a, b)]
    df = math.floor(sum(parts) ** 2 / (parts[0] ** 2 / (len(a) - 1) + parts[1] ** 2 / (len(b) - 1)) + 1e-9)
    p = upper_tail(gap / math.sqrt(sum(parts)), df)
    assert out["df"] == df and out["p"] == round_up(p) and out["significant"] == (p <= .05)
    assert abs(upper_tail(math.sqrt(square / Fraction(sum(parts))), df) - .05) < 1e-6
    assert 0 <= float(out["half_width"]) - math.sqrt(square) <= 1.1e-6


# The table of quantiles.

def test_t_table_is_the_generated_one_and_a_second_method_agrees():
    table = _load("make_t_table").table()
    assert table == noise._T
    for row, values in table.items():
        for level, value in zip(("0.05", "0.025", "0.01", "0.005"), values):
            assert abs(upper_tail(float(value), row, 20000) - float(level)) < 1e-7, (row, level)
    # The 0.2 table holds the same 0.025 column but for one last digit: 2.10981558 was cut, not rounded, at df 17.
    differ = {row: (tally._T975[row], values[1]) for row, values in table.items() if tally._T975[row] != values[1]}
    assert set(table) == set(tally._T975) and differ == {17: ("2.1098155", "2.1098156")}


@pytest.mark.parametrize("level, df, known", [("0.05", 1, "6.314"), ("0.05", 10, "1.812"), ("0.01", 4, "3.747"),
                                              ("0.01", 30, "2.457"), ("0.005", 8, "3.355"), ("0.005", 120, "2.617"),
                                              ("0.025", 18, "2.101")])
def test_t_table_holds_the_published_values_and_rounds_df_down(level, df, known):
    row, value = noise.t_quantile(level, df)
    assert row == df and f"{float(value):.3f}" == known
    assert noise.t_quantile(level, 45) == noise.t_quantile(level, 40)
    assert noise.t_quantile(level, 10**6) == noise.t_quantile(level, 120)


# The states of 1.6 and the evidence of N-16.

def table(*rows):
    """Runs from one text per case, '111/000' = three baseline passes then three candidate failures."""
    sides = [row.split("/") for row in rows]
    return ([[int(side[0][run]) for side in sides] for run in range(len(sides[0][0]))],
            [[int(side[1][run]) for side in sides] for run in range(len(sides[0][1]))])


def ids(count):
    return [f"c{index:03d}" for index in range(count)]


def rate(*rows, tolerance="0", **options):
    base, cand = table(*rows)
    return noise.pass_rate(base, cand, tolerance, ids(len(rows)), **options)


def test_under_three_runs_on_a_side_every_claim_is_unknown_and_the_tests_are_still_shown():
    for base, cand in (([], [[1, 0]]), ([[1, 0]], []), ([], [])):
        out = noise.pass_rate(base, cand, "0", ids(2))
        assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
        assert out["test"] is None and out["broken"] is None
        assert noise.interventions(base, cand, "0", ids(2))["state"] == "unknown"
    assert noise.pass_rate([], [[1, 0]], "0", ids(2))["observed"] == {"baseline": None, "candidate": "1/2",
                                                                    "worse_by": None}
    out = rate(*["11/00"] * 30, *["11/11"] * 30)
    assert out["state"] == "unknown" and out["test"]["significant"] and out["broken"]["significant"]
    assert out["causes"] == [] and out["test"]["run_guard"] == "not_possible"
    out = rate(*["111/00"] * 30, *["111/11"] * 30)
    assert out["state"] == "unknown"
    assert rate(*["111/000"] * 30, *["111/111"] * 30)["state"] == "worse"


def test_the_same_results_are_not_worse_and_a_small_drop_is_unclear():
    steady = ["111/111"] * 26
    assert rate(*steady, "101/110", "000/000")["state"] == "not_worse"
    out = rate("111/110", *steady, "101/101", "000/000")
    assert out["state"] == "unclear" and out["causes"] == [] and out["observed"]["worse_by"] == "1/87"
    assert rate("111/110", *steady, "101/101", "000/000", tolerance="0.1")["state"] == "not_worse"


def test_broken_cases_hidden_by_others_that_improved_are_not_worse():
    """N-8: the cases are named, the test is significant, and the claim is not worse."""
    out = rate(*["111/000"] * 3, *["000/111"] * 3, *["111/111"] * 30)
    assert out["observed"]["worse_by"] == "0" and out["state"] == "not_worse" and out["causes"] == []
    assert out["broken"]["significant"] and out["broken"]["cases"] == ids(3)
    assert out["fixed"] == {"count": 3, "cases": ids(6)[3:], "left_out": 0} and out["better"] is False
    out = rate(*["111/000"] * 3, *["000/111"] * 2, *["111/111"] * 30)
    assert out["state"] == "worse" and out["causes"] == ["broken_cases"]
    assert rate(*["111/000"] * 3, *["000/111"] * 2, *["111/111"] * 30, tolerance="0.05")["state"] == "not_worse"


def test_the_run_guard_stops_a_drop_that_one_or_two_bad_runs_made():
    for bad in (["11111/11110"] * 20, ["11111/11100"] * 20):
        out = rate(*bad, *["11111/11111"] * 20)
        assert out["test"]["significant"] and out["test"]["run_guard"] == "disagrees" and out["state"] == "unclear"
        # N-8b holds over the tolerance only.
        out = rate(*bad, *["11111/11111"] * 20, tolerance="0.3")
        assert out["test"]["run_guard"] == "disagrees" and out["state"] == "not_worse"
    out = rate(*["111/100", "111/010", "111/001"] * 4, *["111/111"] * 20)
    assert out["test"]["run_guard"] == "agrees" and out["state"] == "worse" and out["causes"] == ["drop"]


@pytest.mark.parametrize("runs, bad", [(3, 1), (5, 1), (4, 2), (5, 2), (6, 2), (6, 3), (10, 5)])
def test_a_few_very_bad_runs_do_not_hide_a_real_drop(runs, bad):
    """N-5: 30 of 100 steady cases now pass 70% and up to half of the candidate runs pass 30% of everything."""
    rng, found = random.Random(f"{bad} bad of {runs}"), 0
    for _ in range(40):
        base = [[1] * 100 for _ in range(runs)]
        cand = [[int(rng.random() < .7) for _ in range(30)] + [1] * 70 for _ in range(runs - bad)]
        cand += [[int(rng.random() < .3) for _ in range(100)] for _ in range(bad)]
        worse = noise.pass_rate(base, cand, "0", ids(100))
        found += worse["state"] == "worse"
        # The same for better: the sides are swapped as a whole, so the baseline's lowest runs may be left out.
        assert noise.pass_rate(cand, base, "0", ids(100))["better"] == (worse["state"] == "worse")
    # In 1,000 trials the rule found 96.5% with one bad run of 3 and at least 99.2% of the others.
    assert found >= (36 if runs == 3 else 38)


@pytest.mark.parametrize("base, cand, guard", [
    # What is left without the lowest run of 3 is 2 runs, and 3 degrees of freedom.
    ([10] * 3, [9, 9, 0], "agrees"), ([10] * 3, [10, 10, 0], "disagrees"), ([10] * 2, [0] * 3, "not_possible"),
    # Of 5 runs at most 2 are left out: without 3 of them these would agree.
    ([10] * 3, [0, 0, 0, 9, 9], "disagrees"), ([10] * 3, [0, 0, 9, 9, 9], "agrees"),
    # Every number up to the half counts, not only the largest: here one run, and here two of a possible three.
    ([100] * 6, [100, 93, 0, 93, 100, 93], "agrees"), ([100] * 8, [92, 0, 100, 0, 92, 100], "agrees"),
    ([100] * 6, [100, 93, 0, 100, 100, 93], "disagrees"),
    # The baseline's runs all count.
    ([10, 10, 10, 10, 0], [9] * 5, "disagrees")])
def test_the_guard_leaves_out_up_to_half_of_the_candidate_runs(base, cand, guard):
    assert noise.run_guard(base, cand) == guard
    assert reference_guard([[1] * total + [0] * (100 - total) for total in base],
                           [[1] * total + [0] * (100 - total) for total in cand]) == guard


def test_a_guard_over_thousands_of_runs_is_quick():
    started = time.process_time()  # Of this process only, so other programs do not count.
    assert noise.run_guard([100] * 10**4, [100, 50] * (10**4 // 2)) == "agrees"
    assert noise.run_guard([100] * 10**4, [100] * 5000 + [101] * 5000) == "disagrees"
    assert time.process_time() - started < 10


# N-8c: a very bad run of the baseline.

def with_bad_baseline_runs(rng, runs, bad, *, keep=.3, cases=100, loss=.3):
    """Steady cases of which 30% now pass 70%, and `bad` baseline runs, the first ones, that keep only `keep`."""
    base = [[int(rng.random() < (keep if run < bad else 1)) for _ in range(cases)] for run in range(runs)]
    rates = [1 - loss if case < cases * 3 // 10 else 1 for case in range(cases)]
    return base, random_runs(rng, cases, runs, rates)


@pytest.mark.parametrize("runs, bad, keep", [(3, 1, .5), (5, 1, .3), (10, 2, .3)])
def test_a_very_bad_baseline_run_does_not_hide_a_real_drop_without_a_warning(runs, bad, keep):
    rng, found = random.Random(f"{bad} bad of {runs} in the baseline"), 0
    for _ in range(40):
        base, cand = with_bad_baseline_runs(rng, runs, bad, keep=keep)
        out = noise.pass_rate(base, cand, "0", ids(100))
        assert out["state"] in ("unclear", "not_worse") and not out["better"]
        found += out["runs_disagree"] == {"side": "baseline", "runs": list(range(1, bad + 1))}
        # The same for the interventions, where the bad run needed a human in most cases.
        human = noise.interventions(*([[1 - flag for flag in run] for run in side] for side in (base, cand)), "0",
                                    ids(100))
        assert (human["runs_disagree"] is None) == (human["state"] == "not_worse")
        # Without the bad runs, or with nothing changed, there is nothing to warn about.
        assert noise.pass_rate(base[bad:] + base[bad:bad + 1] * bad, cand, "0", ids(100))["state"] == "worse"
        assert noise.pass_rate(base, base[bad:] + base[bad:bad + 1] * bad, "0", ids(100))["runs_disagree"] is None
    # In the simulation behind r3.5: 96%, 100% and 100%.
    assert found >= 36


def test_the_place_of_a_run_and_ties_follow_the_order_of_the_plan():
    def run(total, cases=100, shift=0):
        return [int((case + shift) % cases < total) for case in range(cases)]
    base, cand = [run(100) for _ in range(5)], [run(90) for _ in range(5)]
    base[3] = run(30)
    assert noise.pass_rate(base, cand, "0", ids(100))["runs_disagree"] == {"side": "baseline", "runs": [4]}
    # Both runs of a tie are needed here.
    base[1] = run(30, shift=50)
    assert noise.pass_rate(base, cand, "0", ids(100))["runs_disagree"] == {"side": "baseline", "runs": [2, 4]}
    # With 14 runs one of the two is enough: the first in the plan, whatever its cases are.
    base, cand = [run(100) for _ in range(14)], [[0] * 10 + [1] * 90 for _ in range(14)]
    other = [int(case < 10 or 50 <= case < 70) for case in range(100)]
    for base[4], base[8] in ((run(30), other), (other, run(30))):
        assert noise.pass_rate(base, cand, "0", ids(100))["runs_disagree"] == {"side": "baseline", "runs": [5]}


def test_a_low_baseline_run_changes_only_better_unclear_and_not_worse():
    low, full = "0" * 100, "1" * 100

    def flags(*runs):
        return [[int(char) for char in run] for run in runs]
    base, cand = flags(low, *[full] * 4), flags(*["1" * 90 + "0" * 10] * 5)
    assert noise.pass_rate(base, cand, "0", ids(100))["state"] == "unclear"
    # Worse stays worse, and a drop within the tolerance is none next to the other runs either.
    out = noise.pass_rate(flags("1" * 50 + "0" * 50, *[full] * 4), flags(*["0" * 10 + "1" * 40 + "0" * 50] * 5), "0",
                          ids(100))
    assert (out["state"], out["runs_disagree"]) == ("worse", None)
    out = noise.pass_rate(base, cand, "0.1", ids(100))
    assert (out["state"], out["runs_disagree"]) == ("not_worse", None)
    assert noise.pass_rate(base, cand, "0.0999", ids(100))["state"] == "unclear"
    # Too few runs and a check that is too weak stay unknown.
    for runs, cases in ((2, 100), (3, 10)):
        out = noise.pass_rate(flags("0" * cases, *["1" * cases] * (runs - 1)),
                              flags(*["1" * (cases - 3) + "0" * 3] * runs), "0", ids(cases))
        assert (out["state"], out["runs_disagree"]) == ("unknown", None)
    # Three cases are fixed, which would be better, and thirty others pass less often.
    fixed = flags(low, *["000" + "1" * 97] * 4)
    rng = random.Random("fixed and fallen")
    fallen = [[1] * 3 + [int(rng.random() < .6) for _ in range(30)] + [1] * 67 for _ in range(5)]
    out = noise.pass_rate(fixed, fallen, "0", ids(100))
    assert out["fixed"]["count"] == 3 and Fraction(out["observed"]["worse_by"]) < 0
    assert (out["state"], out["better"], out["runs_disagree"]["side"]) == ("unclear", False, "baseline")
    # Next to the other runs one of the two cases that chance can break did: 1.6%, and test B asks for 1%.
    two = flags("1" * 60 + "0" * 40, *["1" * 98 + "01"] * 4), flags(*["1" * 98 + "10"] * 4, "1" * 98 + "00")
    assert noise.pass_rate(*two, "0", ids(100))["runs_disagree"] is None
    # Both sides have a bad run: the baseline's is named, because without it the candidate is worse.
    base, cand = flags("0" * 40 + "1" * 60, *[full] * 4), flags(*["0" * 5 + "1" * 95] * 4, "0" * 60 + "1" * 40)
    out = noise.pass_rate(base, cand, "0", ids(100))
    assert out["test"]["significant"] and out["test"]["run_guard"] == "disagrees"
    assert out["runs_disagree"] == {"side": "baseline", "runs": [1]}


@pytest.mark.parametrize("totals, now, left_out", [
    # Run totals of 100 cases. A run stands apart when it is far below the spread of the runs above it.
    ((60, 100, 100, 100, 100), 90, [1]), ((60, 95, 100, 98, 100), 90, [1]), ((60, 80, 90, 100, 100), 90, []),
    # One low run stretches the spread that hides the other; without both of them there is none.
    ((60, 80, 100, 100, 100), 90, [1, 2]),
    # Two of 4 and one of 3 runs leave 2, which have no spread worth the name. Two of 3 are never left out.
    ((50, 60, 100, 100), 90, [1, 2]), ((60, 97, 100), 90, [1]), ((50, 60, 100), 90, []),
    # Three of 6 may be left out, three of 5 may not.
    ((50, 55, 60, 100, 100, 100), 90, [1, 2, 3]), ((50, 55, 60, 100, 100), 90, []),
    # Four cases that only this run failed are more than chance at 0.5% (1 in 625), three are not (1 in 125).
    ((96, 100, 100, 100, 100), 99, [1]), ((97, 100, 100, 100, 100), 99, [])])
def test_which_baseline_runs_stand_apart(totals, now, left_out):
    base = [[int(case < total) for case in range(100)] for total in totals]
    out = noise.pass_rate(base, [[int(case < now) for case in range(100)]] * 5, "0", ids(100))
    assert out["state"] in ("unclear", "not_worse")
    assert (out["runs_disagree"] or {"runs": []})["runs"] == left_out


def test_bad_baseline_runs_equal_the_brute_force_reference():
    warned = {1: 0, 2: 0, 3: 0}
    for seed in range(150):
        rng = random.Random(f"apart {seed}")
        cases, na, nb = rng.randint(11, 30), rng.randint(3, 6), rng.randint(3, 5)
        rates = [rng.choice((1, 1, 1, .95, .5, 0)) for _ in range(cases)]
        after = [rate * rng.choice((1, 1, .7, .5)) for rate in rates]
        low, part = rng.sample(range(na), rng.randint(0, na // 2)), rng.choice((.4, .1))
        keep = [part if run in low else 1 for run in range(na)]
        base = [[int(rng.random() < rate * part) for rate in rates] for part in keep]
        cand, tolerance = random_runs(rng, cases, nb, after), rng.choice(("0", "0.05"))
        for levels, claim, sides in ((("0.025", "0.01"), noise.pass_rate, (base, cand)),
                                     (("0.005", "0.005"), noise.interventions,
                                      tuple([[1 - flag for flag in run] for run in side] for side in (base, cand)))):
            out = claim(*sides, tolerance, ids(cases))
            left_out = reference_left_out(base, cand, Fraction(tolerance), *levels)
            if out["state"] in ("worse", "unknown"):
                assert out["runs_disagree"] is None
            elif left_out:
                assert (out["state"], out["runs_disagree"]) == ("unclear", {"side": "baseline", "runs": left_out})
                warned[len(left_out)] += 1
            else:
                assert out["runs_disagree"] in (None, {"side": "candidate", "runs": []})
    assert warned[1] >= 10 and warned[2] >= 10 and warned[3] >= 2, warned


def test_many_baseline_runs_are_quick():
    base = [[1, 1, 1, 0]] * 5000 + [[1, 1, 0, 1]] * 5000
    started = time.monotonic()
    assert noise.pass_rate(base, base[:3000], "0", ids(4))["runs_disagree"] is None
    assert time.monotonic() - started < 60


def test_exactly_the_level_is_significant():
    """1 in 20 times 1 in 2 is 2.5%, not under it."""
    out = rate("111/000", "100/000", *["111/111"] * 30)
    assert out["test"]["p"] == "0.0250" and out["test"]["significant"] is True and not out["broken"]["significant"]
    assert out["state"] == "worse" and out["causes"] == ["drop"]


def test_a_check_that_could_not_notice_enough_is_unknown_not_a_pass():
    """N-8a counts whole cases: 3 runs a side notice 2 broken cases of a steady set. 10% of 10 cases is 1, which is too
    few, and 10% of 11 cases is rounded up to 2."""
    assert rate(*["111/111"] * 11)["test"]["would_notice"] == 2
    assert rate(*["111/111"] * 11)["state"] == "not_worse"
    out = rate(*["111/111"] * 10)
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
    assert rate(*["111/111"] * 10, min_detectable="0.2")["state"] == "not_worse"
    assert rate(*["111/111"] * 10, tolerance="0.2")["state"] == "not_worse"
    # 5 runs a side notice 1 case, so a small steady set is no longer blocked for a fraction of a case.
    assert {rate(*["11111/11111"] * cases)["state"] for cases in (1, 5, 8, 10, 11, 15)} == {"not_worse"}
    # Exact: 10% of 30 is 3 and not a little more.
    out = rate(*["000/111", "111/000"] * 3, *["111/111"] * 24)
    assert out["test"]["would_notice"] == 3 and out["state"] == "not_worse"
    out = rate("111/111")
    assert out["test"]["would_notice"] is None and out["state"] == "unknown"
    # A drop that is shown to be real is worse whatever the power was, and a real gain is not held back by it.
    assert rate(*["11111/00000"] * 2, *["11111/11111"] * 8)["state"] == "worse"
    out = rate(*["000/111"] * 15, *["111/111"] * 15)
    assert out["test"]["would_notice"] == 5 > 30 * Fraction("0.10")
    assert out["state"] == "not_worse" and out["better"] is True


@pytest.mark.parametrize("settled, na, nb, level, notice", [
    (0, 3, 3, "0.01", 2), (0, 5, 5, "0.01", 1), (0, 5, 5, "0.005", 1), (0, 4, 4, "0.005", 2), (2, 5, 5, "0.01", 2),
    (1, 5, 5, "0.01", 1), (100, 3, 3, "0.01", 13), (100, 3, 3, "0.005", 13), (0, 3, 3, "0.005", 2)])
def test_what_the_check_would_notice_goes_by_test_b(settled, na, nb, level, notice):
    """N-6a: the fewest broken cases that test B calls more than chance, among the cases chance can break."""
    ways = math.comb(na + nb, nb)
    assert noise.would_notice(settled, 200, ways, level) == notice
    assert noise.broken_test(settled + notice, notice, ways, level)["significant"]
    if notice > 1:
        assert noise.would_notice(settled, notice - 1, ways, level) is None
        assert not noise.broken_test(settled + notice - 1, notice - 1, ways, level)["significant"]


def test_the_check_usually_notices_what_it_says():
    """N-6a in simulation: with that many always passing cases broken, the pass rate is worse 74 to 84 times in 100."""
    rng = random.Random("notice")
    for cases, runs in ((30, 5), (100, 3), (100, 5)):
        found = 0
        for _ in range(150):
            rates = [1] * (cases // 2) + [rng.choice(MIX) for _ in range(cases - cases // 2)]
            base = random_runs(rng, cases, runs, rates)
            quiet = noise.pass_rate(base, random_runs(rng, cases, runs, rates), "0", ids(cases))
            notice = quiet["test"]["would_notice"]
            cand = random_runs(rng, cases, runs, [0] * notice + rates[notice:])
            found += noise.pass_rate(base, cand, "0", ids(cases))["state"] == "worse"
        assert found >= 95


def half(*rows, claim=rate, key="half_width"):
    return claim(*rows)["test"][key]


def test_the_smallest_drop_that_is_no_noise_when_it_is_spread_over_many_cases():
    """The answer said how many broken cases it could have seen, and nothing about a drop in many cases."""
    # Six failed runs among 14 steady cases with 5 runs a side: six are found, and five are not.
    assert half(*["11111/11111"] * 14) == "0.085715"  # 6 / 70, rounded up
    for failed, found in ((5, False), (6, True)):
        assert rate(*["11111/01111"] * failed, *["11111/11111"] * (14 - failed))["test"]["significant"] is found
    # Cases that flip by themselves hide more. Those that never pass do not.
    flaky = ["11111/10110", "10110/11111", "01101/10101", "11011/11101"]
    assert half(*["11111/11111"] * 10, *flaky) == "0.142858" and half(*["11111/11111"] * 10, *["00000/00000"] * 4) == "0.085715"
    assert half(*["11/11"] * 40) is None and half(*["111/11"] * 40) is None
    # 6 of 6 is a drop of 1 and it is seen. One case has only 3 runs to lose, so no drop would do.
    assert half(*["111/111"] * 2) == "1.000000" and half("111/111") is None and half("111/111", key="half_width_4x") == "0.500000"
    assert half("000/000", claim=human_rate) is None and half("000/000", claim=human_rate, key="half_width_4x") == "0.750000"
    # Another number of runs on each side, and the level of the interventions.
    assert half(*["1111111111/11111"] * 20) == "0.040000" and half(*["11111/1111111111"] * 20) == "0.055000"
    assert half(*["00000/00000"] * 14, claim=human_rate) == "0.128572"
    # With four times the runs: a quarter for steady cases, and less than half for flaky ones.
    assert half(*["11111/11111"] * 14, key="half_width_4x") == "0.021429"  # 6 / 280
    assert half(*["11111/11111"] * 10, *flaky, key="half_width_4x") == "0.053572"
    assert half(*["111/111"] * 2, key="half_width_4x") == "0.250000" and half(*["11/11"] * 40, key="half_width_4x") is None


def test_a_plain_score_says_what_four_times_the_runs_could_see():
    test = noise.score(scores("0.9", "0.91", "0.89", "0.9"), scores("0.89", "0.9", "0.88", "0.9"), "higher", "0")["test"]
    assert (test["half_width"], test["half_width_4x"]) == ("0.012678", "0.006339")
    tests = [noise.score(scores("0.9", "0.91", "0.89"), scores("0.89", "0.9", f"0.88{last}"), "higher", "0")["test"] for last in range(10)]
    assert {(Fraction(test["half_width_4x"]) * 2 - Fraction(test["half_width"])) * 10**6 for test in tests} == {0, 1}  # Rounded up.
    assert noise.score(scores("0.9"), scores("0.9", "0.9"), "higher", "0")["test"] is None
    # Costs have the first number only.
    assert "half_width_4x" not in noise.cost(STEADY, NEAR, "0")["test"]


def test_what_the_check_can_see_in_a_large_set_is_found_quickly():
    side = [[1] * 100_000] * 50
    began = time.monotonic()
    assert noise.pass_rate(side, side, "0", ids(100_000))["test"]["half_width"] == "0.000002" and time.monotonic() - began < 20


def test_an_improvement_is_better_and_never_changes_the_state():
    out = rate(*["000/111"] * 5, *["111/111"] * 25)
    assert out["state"] == "not_worse" and out["better"] is True and out["fixed"]["count"] == 5
    assert rate("000/111", *["111/111"] * 30)["better"] is False
    base, cand = table(*["000/111"] * 5, *["111/111"] * 45)
    human = noise.interventions(cand, base, "0", ids(50))
    assert human["state"] == "not_worse" and human["better"] is True
    human = noise.interventions(base, cand, "0", ids(50))
    assert human["state"] == "worse" and human["better"] is False


def human_rate(*rows, tolerance="0"):
    """Here 1 is a case that needed a human."""
    base, cand = table(*rows)
    return noise.interventions(base, cand, tolerance, ids(len(rows)))


def test_cases_that_now_always_need_a_human_are_test_b_of_the_interventions():
    """1.4: test B at 0.5%, next to test D."""
    calm = ["000/000"] * 40
    out = human_rate(*["000/111"] * 3, "111/011", "111/101", "111/110", *["010/000"] * 4, *calm)
    assert not out["test"]["significant"] and out["state"] == "worse" and out["causes"] == ["broken_cases"]
    assert out["broken"]["cases"] == ids(3) and out["broken"]["level"] == "0.005"
    # Others improved: the claim is not worse and the cases are still named.
    out = human_rate(*["000/111"] * 3, *["111/000"] * 3, *calm)
    assert out["state"] == "not_worse" and out["broken"]["significant"] and out["fixed"]["count"] == 3
    # 2 of 3 eligible cases is 0.73%: enough at 1%, not at 0.5%.
    out = human_rate(*["000/111"] * 2, "010/011", *["010/000"] * 4, *calm)
    assert out["broken"]["p"] == "0.0073" and out["broken"]["significant"] is False
    assert human_rate(*["111/000"] * 3, *["000/010"] * 4, *calm)["better"] is True
    # The guard is at 2.5% here too. Without the worst run t is 5.56 with 3 degrees of freedom; 0.5% would ask for 5.84.
    out = human_rate(*["000/001"] * 9, *["000/010"] * 4, *["000/100"] * 3, "010/000", *calm)
    assert out["test"]["significant"] and out["test"]["run_guard"] == "agrees" and out["causes"] == ["drop"]


def test_only_fifty_case_ids_are_named_in_utf8_order():
    names = [f"é{index}" if index % 2 else f"z{index}" for index in range(70)]
    out = noise.pass_rate([[1] * 70] * 3, [[0] * 70] * 3, "0", names)
    wanted = sorted(names, key=lambda name: name.encode("utf-8"))
    assert out["broken"]["count"] == 70 and out["broken"]["cases"] == wanted[:50] and out["broken"]["left_out"] == 20
    assert out["fell"] == {"count": 0, "cases": [], "left_out": 0}
    out = noise.pass_rate([[1] * 70] * 3, [[0] * 70] * 2 + [[1] * 70], "0", names)["fell"]
    assert (out["count"], out["left_out"]) == (70, 20)
    assert out["cases"] == [{"case": name, "baseline": 3, "candidate": 1} for name in wanted[:50]]
    assert noise.pass_rate([], [[1] * 70], "0", names)["fell"] is None


# 1.5: cost per finished task.

def money(*runs):
    return [(Fraction(total), finished, unknown) for total, finished, unknown in runs]


STEADY = money(("1", 10, 0), ("1.1", 10, 0), ("0.9", 10, 0), ("1", 10, 0))
DEAR = money(("2", 10, 0), ("2.1", 10, 0), ("1.9", 10, 0), ("2", 10, 0))
NEAR = money(("1.02", 10, 0), ("1.12", 10, 0), ("0.92", 10, 0), ("1.02", 10, 0))


def test_cost_goes_by_welch_and_tolerance():
    out = noise.cost(STEADY, DEAR, "0")
    assert out["state"] == "worse" and out["test"]["level"] == "0.005" and out["observed"]["worse_by"] == "1/10"
    out = noise.cost(DEAR, STEADY, "0")
    assert out["state"] == "not_worse" and out["better"] is True
    # The tolerance is a share of the baseline, not USD: the cost doubled, by 0.1 USD.
    assert noise.cost(STEADY, DEAR, "1")["state"] == "not_worse"
    assert noise.cost(STEADY, DEAR, "0.99")["state"] == noise.cost(STEADY, DEAR, "0.2")["state"] == "worse"
    assert noise.cost(STEADY, NEAR, "0")["state"] == "unclear"
    flat, dearer = money(*[("1", 10, 0)] * 3), money(*[("1.1", 10, 0)] * 3)
    out = noise.cost(flat, dearer, "0")
    assert out["state"] == "worse" and out["test"] == {"level": "0.005", "p": None, "significant": True,
                                                       "method": "welch", "df": None, "half_width": "0.000000"}


def test_cost_with_unknown_costs_or_too_few_usable_runs_is_unknown():
    def state(base, cand):
        out = noise.cost(base, cand, "0")
        return out["state"], out["reason"]
    assert state(STEADY, DEAR[:2]) == state(STEADY[:2], DEAR) == state([], DEAR) == ("unknown", "too_few_runs")
    # The baseline is a lower bound, or finished nothing: unknown, as in 0.2.
    assert state(money(("1", 10, 1), *[("1", 10, 0)] * 3), DEAR) == ("unknown", "cost_unknown")
    assert state(money(*[("1", 0, 0)] * 3), DEAR) == ("unknown", "cost_unknown")
    # A run that finished nothing has no cost per finished task: it is not usable and makes the worst unbounded.
    out = noise.cost(STEADY, money(("1", 0, 0), *[("1", 10, 0)] * 2), "0")
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
    assert out["worst"]["candidate"] == "unbounded" and out["compared_runs"]["candidate"] == 2
    # A candidate that finished nothing at all in 3 runs stays worse.
    out = noise.cost(STEADY, money(*[("1", 0, 0)] * 3), "0")
    assert out["state"] == "worse" and out["observed"]["candidate"] is None and out["test"] is None


def test_a_candidate_lower_bound_is_worse_only_when_its_known_costs_show_it():
    """N-7: every run's known cost is that run's value, because the true cost can only be higher."""
    def least(runs):
        return [(total, done, 1) for total, done, _ in runs]
    out = noise.cost(STEADY, least(DEAR), "0")
    assert out["state"] == "worse" and out["compared_runs"]["candidate"] == 4
    # A baseline with fewer than 3 usable runs cannot carry the test, whatever the candidate recorded.
    short = [*STEADY[:2], *money(("0", 0, 0), ("0", 0, 0))]
    for cand in (least(DEAR), least(STEADY), DEAR):
        out = noise.cost(short, cand, "0")
        assert (out["state"], out["reason"]) == ("unknown", "too_few_runs") and out["compared_runs"]["baseline"] == 2
    assert noise.cost(STEADY, [*DEAR[:2], *least(DEAR[2:3])], "0")["state"] == "worse"
    for runs in (least(NEAR), least(STEADY), least(money(*[("0.5", 10, 0)] * 3)), [*DEAR[:1], *least(DEAR[1:2]),
                                                                                   (Fraction(1), 0, 1)]):
        out = noise.cost(STEADY, runs, "0")
        assert (out["state"], out["reason"], out["better"]) == ("unknown", "cost_unknown", False)
    assert noise.cost(STEADY, least(DEAR), "1.5")["state"] == "unknown"


def test_costs_too_uneven_to_judge_are_too_few_runs():
    """N-8a: the half width may be a quarter of the baseline cost, or the tolerance when that is wider."""
    uneven = money(("1", 10, 0), ("1.6", 10, 0), ("0.5", 10, 0), ("0.9", 10, 0))
    out = noise.cost(STEADY, uneven, "0")
    assert float(out["test"]["half_width"]) > .025
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
    assert noise.cost(STEADY, uneven, "2")["state"] == "not_worse"
    free = money(*[("0", 10, 0)] * 3)
    assert noise.cost(free, free, "0")["state"] == "not_worse"
    assert noise.cost(free, money(("0", 10, 0), ("0", 10, 0), ("1", 10, 0)), "0")["state"] == "unclear"


# 2.1: plain scores.

def scores(*values):
    return [Fraction(value) for value in values]


def test_plain_scores_go_by_direction_and_tolerance():
    high, low = scores("0.9", "0.91", "0.89", "0.9"), scores("0.7", "0.71", "0.69", "0.7")
    assert noise.score(high, low, "higher", "0")["state"] == "worse"
    assert noise.score(high, low, "lower", "0")["state"] == "not_worse"
    assert noise.score(high, low, "lower", "0")["better"] is True
    assert noise.score(low, high, "lower", "0")["state"] == "worse"
    assert noise.score(high, low, "higher", "0.2")["state"] == "not_worse"
    near = scores("0.89", "0.9", "0.88", "0.9")
    out = noise.score(high, near, "higher", "0")
    assert out["state"] == "unclear" and out["worst"] == {"baseline": "89/100", "candidate": "22/25"}
    assert noise.score(high, near, "lower", "0")["worst"]["candidate"] == "9/10"
    out = noise.score(high, low[:2], "higher", "0")
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs") and out["test"]["significant"]


def test_plain_scores_too_uneven_to_judge_are_too_few_runs():
    high, noisy = scores("0.9", "0.91", "0.89", "0.9"), scores("0.99", "0.6", "0.95", "0.9")
    out = noise.score(high, noisy, "higher", "0")
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
    assert noise.score(high, noisy, "higher", "0", "0.3")["state"] == "unclear"
    assert noise.score(high, noisy, "higher", "0.3")["state"] == "not_worse"
    # C-3: the share is of the largest absolute score of the baseline, so a mean near 0 does not matter.
    around = scores("-1", "0", "1")
    assert noise.score(around, around, "higher", "0")["reason"] == "too_few_runs"
    near = scores("-0.01", "0.01", "0", "0.01")
    assert noise.score(near, scores("0.01", "-0.01", "0", "0"), "higher", "0")["reason"] == "too_few_runs"
    assert noise.score(near, scores("0.01", "-0.01", "0", "0.3"), "lower", "0")["reason"] == "too_few_runs"
    assert noise.score([*near, Fraction(-1, 2)], [*near, Fraction(-1, 2)], "higher", "0", "0.7")["state"] == "not_worse"
    # Nothing but zeros has no share to measure, and no spread either.
    zero = scores("0", "0", "0")
    assert noise.score(zero, zero, "higher", "0")["state"] == "not_worse"
    below = scores("-0.9", "-0.91", "-0.89")
    assert noise.score(below, scores("-0.9", "-0.92", "-0.89"), "higher", "0")["state"] == "unclear"


def test_a_candidate_cannot_widen_the_floor_it_is_judged_by():
    """C-3: 20 runs at 0.80 and one of 1000 against 0.90. The mean rose, and nothing can be said."""
    out = noise.score(scores(*["0.9"] * 5), scores(*["0.8"] * 20, "1000"), "higher", "0")
    assert (out["state"], out["reason"], out["better"]) == ("unknown", "too_few_runs", False)
    out = noise.score(scores(*["0.9"] * 5), scores(*["1"] * 20, "-1000"), "lower", "0")
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
    # A baseline of zeros has no share to give, so the floor is the tolerance.
    zero, uneven = scores("0", "0", "0"), scores("0", "0.5", "0")
    assert noise.score(zero, uneven, "lower", "0")["reason"] == "too_few_runs"
    assert noise.score(zero, uneven, "lower", "0.4")["reason"] == "too_few_runs"
    assert noise.score(zero, uneven, "lower", "0.5")["state"] == "not_worse"
    assert noise.score(zero, zero, "lower", "0")["state"] == "not_worse"


@pytest.mark.parametrize("settled, most, level, runs", [
    (0, 1, "0.01", 5), (0, 1, "0.005", 5), (0, 2, "0.01", 3), (1, 1, "0.01", 5), (2, 1, "0.01", 6), (8, 1, "0.01", 6),
    (9, 1, "0.01", 7), (10, 1, "0.01", 7), (10, 1, "0.005", 7), (8, 2, "0.01", 4), (10**4, 1, "0.005", 12)])
def test_the_runs_that_would_be_enough_for_these_cases(settled, most, level, runs):
    """N-8a turned round: the smallest equal number of runs a side with which the check would notice that few cases."""
    assert noise.runs_needed(settled, most, level) == runs
    assert noise.would_notice(settled, most, math.comb(2 * runs, runs), level) is not None
    if runs > noise.FEWEST_RUNS:
        assert noise.would_notice(settled, most, math.comb(2 * runs - 2, runs - 1), level) is None


def test_seven_runs_a_side_are_enough_for_any_small_set():
    """The docs say so: up to 10 cases, every one of them flaky, and every count of cases that chance can break."""
    for cases in range(1, 11):
        for settled in range(cases + 1):
            for level in ("0.01", "0.005"):
                assert noise.runs_needed(settled, noise.fewest_lost(cases, "0", "0.10"), level) <= 7


def test_scores_whose_exact_mean_is_too_long_are_not_comparable():
    """A Fraction has no size limit, but its text has: Python writes no integer over 4,300 digits."""
    rng = random.Random("long")
    many = [Fraction(rng.randrange(1, 10**15), rng.randrange(10**15, 10**16)) for _ in range(200)]
    assert noise.score(many, many, "higher", "0") == {"state": "not_comparable"}
    assert noise.score(many[:60], many[60:120], "higher", "0")["state"] != "not_comparable"
    decimals = [Fraction(rng.randrange(1, 10**15), 10**15) for _ in range(2000)]
    assert noise.score(decimals, decimals, "higher", "0")["state"] == "not_worse"


# Q-2. Properties.

def failed_runs(test, nb, cases):
    """The test with the failed runs behind its two limits, not their share, which gets smaller with every case more."""
    return {**test, **{key: test[key] and int(Fraction(test[key]) * times * nb * cases) for key, times in (("half_width", 1), ("half_width_4x", 4))}}


@pytest.mark.parametrize("seed", range(20))
def test_order_and_settled_cases_change_no_test(seed):
    rng = random.Random(seed)
    cases, na, nb = rng.randint(3, 40), rng.randint(1, 6), rng.randint(1, 6)
    rates = [rng.choice(MIX) for _ in range(cases)]
    base, cand = random_runs(rng, cases, na, rates), random_runs(rng, cases, nb, rates)
    out = noise.pass_rate(base, cand, "0", ids(cases))
    order, runs = list(range(cases)), list(range(na))
    rng.shuffle(order)
    rng.shuffle(runs)
    assert noise.pass_rate([[run[k] for k in order] for run in base], [[run[k] for k in order] for run in cand], "0",
                           [ids(cases)[k] for k in order]) == out
    assert noise.pass_rate([base[k] for k in runs], cand, "0", ids(cases)) == out
    for value in (0, 1):
        more = noise.pass_rate([run + [value] for run in base], [run + [value] for run in cand], "0", ids(cases + 1))
        # A case that always passes is one more that could have broken, and changes nothing else.
        assert more["broken"] == {**out["broken"], "steady": out["broken"]["steady"] + value}
        assert more["fixed"] == out["fixed"] and more["fell"] == out["fell"]
        assert failed_runs(more["test"], nb, cases + 1) == failed_runs(out["test"], nb, cases) or out["test"]["would_notice"] is None
        human = noise.interventions([run + [value] for run in base], [run + [value] for run in cand], "0",
                                    ids(cases + 1))
        before = noise.interventions(base, cand, "0", ids(cases))
        assert human["broken"] == {**before["broken"], "steady": before["broken"]["steady"] + 1 - value}
        assert human["fell"] == before["fell"]


@pytest.mark.parametrize("seed", range(20))
def test_p_never_rises_as_the_candidate_loses_passes(seed):
    rng = random.Random(seed)
    cases, na, nb = rng.randint(3, 30), rng.randint(1, 6), rng.randint(1, 6)
    rates = [rng.choice(MIX) for _ in range(cases)]
    base, cand = random_runs(rng, cases, na, rates), random_runs(rng, cases, nb, rates)
    last = "1.0000"
    while any(map(any, cand)):
        p = noise.drop_test(base, cand, "0.025")["p"]
        assert p <= last
        last = p
        run, case = rng.choice([(r, c) for r, row in enumerate(cand) for c, value in enumerate(row) if value])
        cand[run][case] = 0


@pytest.mark.parametrize("seed", range(6))
@pytest.mark.parametrize("level", ["0.025", "0.005"])
def test_exact_and_normal_agree_near_the_work_bound(seed, level, monkeypatch):
    rng = random.Random(seed)
    cases, na, nb = ((900, 3, 3), (640, 5, 5), (500, 7, 4))[seed % 3]
    rates = [rng.choice((.8, .5, .2)) for _ in range(cases)]
    base, cand = random_runs(rng, cases, na, rates), random_runs(rng, cases, nb, rates)
    normal = noise._Table(base, cand, level)
    assert not normal.exact() and normal.test()[:2] == ("normal", None)
    monkeypatch.setattr(noise, "EXACT_BITS", 2**40)
    exact = noise._Table(base, cand, level)
    assert exact.test()[0] == "exact"
    # The largest number of good runs that is significant moves by one at most.
    total, odds, limit = exact.ways**exact.cases, noise._odds(level), exact.low
    middle = math.floor(exact.expected)
    while limit < middle and exact.tail(limit + 1) * odds <= total:
        limit += 1
    assert exact.low < limit < middle and normal.normal(limit - 1) and not normal.normal(limit + 2)


def test_the_work_bound_is_exactly_two_to_the_22():
    """One run a side of K changed cases: K * bitlen(2) * (K + 1) is 4,190,512 at 1447 and 4,196,304 at 1448."""
    assert noise.EXACT_BITS == 4194304
    for cases, method, p in ((1447, "exact", "0.0001"), (1448, "normal", None)):
        out = noise.drop_test([[1] * cases], [[0] * cases], "0.025")
        assert "would_notice" not in out
        assert (out["method"], out["p"], out["significant"]) == (method, p, True)


# Q-3 and Q-3a. Calibration with fixed seeds.

def rate_of(state, rng, trials, cases, na, nb, *, hard=0.0, soft=0.0, shared=0.0, outage=0.0, mix=MIX):
    """How often the pass rate gets this state. shared moves every flaky case of a run together; in an outage run every
    flaky case fails."""
    found = 0
    for _ in range(trials):
        rates = [rng.choice(mix) for _ in range(cases)]
        after = [0 if rng.random() < hard else max(0, rate - soft) for rate in rates]

        def side(chances, runs):
            out = []
            for _ in range(runs):
                move = rng.gauss(0, shared) if shared else 0
                move = -9 if rng.random() < outage else move
                out.append([int(rng.random() < (q + move if 0 < q < 1 else q)) for q in chances])
            return out
        found += noise.pass_rate(side(rates, na), side(after, nb), "0", ids(cases))["state"] == state
    return found / trials


QUIET = [("three runs", 100, 3, 3, {}, .05), ("five runs", 100, 5, 5, {}, .05), ("ten runs", 100, 10, 10, {}, .05),
         ("uneven", 100, 5, 3, {}, .05), ("small set", 30, 5, 5, {}, .05), ("large set", 400, 3, 3, {}, .05),
         # Runs that go bad together. In 1,000 or more trials these gave 6.9%, 2.3%, 4.0%, 3.6%, 4.1% and 2.1%; N-11
         # states 7.3% for the first. The bounds add the noise of 200 trials.
         ("shared 20 points, 400 cases, three runs", 400, 3, 3, {"shared": .20}, .10),
         ("shared 20 points, 400 cases, five runs", 400, 5, 5, {"shared": .20}, .08),
         ("shared 10 points, 400 cases, three runs", 400, 3, 3, {"shared": .10}, .07),
         ("shared 10 points, 100 cases, five runs", 100, 5, 5, {"shared": .10}, .05),
         ("outages, 400 cases, three runs", 400, 3, 3, {"outage": .1}, .08),
         ("outages, 100 cases, five runs", 100, 5, 5, {"outage": .1}, .05)]


@pytest.mark.parametrize("name, cases, na, nb, options, bound", QUIET, ids=[item[0] for item in QUIET])
def test_no_change_is_rarely_called_worse(name, cases, na, nb, options, bound):
    assert rate_of("worse", random.Random(f"quiet {name}"), 200, cases, na, nb, **options) <= bound


# In 1,000 trials the rule found 93%, 76%, 98%, 98% and 86% of these; the floors leave room for 200 trials.
PLANTED = [("one case in ten broken, three runs", 100, 3, 3, {"hard": .10}, .85),
           ("one case in twenty broken, five runs", 100, 5, 5, {"hard": .05}, .65),
           ("one case in twenty broken, 400 cases, three runs", 400, 3, 3, {"hard": .05}, .93),
           ("flaky cases ten points worse, five runs", 100, 5, 5, {"soft": .10}, .90),
           ("flaky cases five points worse, ten runs", 100, 10, 10, {"soft": .05}, .80)]


@pytest.mark.parametrize("name, cases, na, nb, options, floor", PLANTED, ids=[item[0] for item in PLANTED])
def test_a_planted_regression_is_found(name, cases, na, nb, options, floor):
    assert rate_of("worse", random.Random(f"planted {name}"), 200, cases, na, nb, **options) >= floor


def test_the_tables_that_say_how_many_runs_it_takes_are_what_the_rule_does():
    """docs/METHODS.md, "How many runs do I need?": the small cells again, with 200 trials each."""
    root = Path(__file__).parent.parent
    spec = importlib.util.spec_from_file_location("how_many_runs", root/"tools"/"how_many_runs.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    text = (root/"docs"/"METHODS.md").read_text("utf-8").split("## How many runs do I need?\n")[1].split("\n## ")[0]
    rows = {tuple(map(int, row[:2])): [int(share) / 100 for share in row[2:]]
            for row in re.findall(r"^\| (\d+) \| (\d+) points" + r" \| (\d+)%" * 4 + r" \|$", text, re.MULTILINE)}
    assert len(rows) == 9
    for cases, drop in ((14, 5), (14, 10), (40, 2), (40, 5), (100, 2), (100, 5)):
        for place, runs in enumerate(tool.RUNS[:2]):
            rates = tool.chances(cases)
            seen = tool.found((f"check {cases} {drop} {runs}", rates, tool.spread(rates, drop / 100), runs, 200))
            assert abs(seen - rows[cases, drop][place]) <= .10, (cases, drop, runs, seen)
    for cases, count, share in ((14, 1, 95), (40, 2, 99), (100, 2, 94), (40, 1, 69)):
        assert f"{count} of {cases} in {share}%" in text.replace("1 broken case of 14", "1 of 14")
        rates = tool.chances(cases)
        assert abs(tool.found((f"check {cases} {count}", rates, tool.broken(rates, count), 5, 200)) - share / 100) <= .08
    # The number that the check itself names is the middle: 5 to 20%, 33 to 56% and 64 to 89% for half of it, itself and half more.
    rates = tool.chances(40)
    number = tool.limit(rates, 5)
    for part, low, high in ((.5, 5, 20), (1, 33, 56), (1.5, 64, 89)):
        assert f"in {low} to {high}%" in text
        assert low / 100 <= tool.found((f"check {part}", rates, tool.spread(rates, part * number, 1), 5, 200)) <= high / 100


def test_small_sets_are_too_few_and_fifty_cases_are_enough():
    steady = (1,) * 17 + (.9, .5, 0)
    rng = random.Random("power")
    assert rate_of("unknown", rng, 200, 10, 3, 3, mix=steady) >= .75
    # With 3 runs a side it takes at least 2 broken cases, so 10 cases are always too few at 10%.
    assert rate_of("unknown", rng, 200, 10, 3, 3) >= .95
    assert rate_of("unknown", rng, 200, 50, 3, 3) == rate_of("unknown", rng, 200, 100, 5, 5) == 0


@pytest.mark.parametrize("runs", [3, 5])
def test_all_claims_together_stay_inside_the_budget(runs):
    """N-11: pass rate, cost and interventions with nothing changed; any of them worse counts."""
    rng, blocked = random.Random(f"budget {runs}"), 0
    for _ in range(300):
        rates = [rng.choice(MIX) for _ in range(60)]
        people = [rng.choice((0, 0, 0, .1, .3)) for _ in range(60)]

        def side():
            passed, needed = random_runs(rng, 60, runs, rates), random_runs(rng, 60, runs, people)
            spent = [(sum((Fraction(rng.randint(5, 40), 10**4) for _ in range(60)), Fraction(0)), sum(run), 0)
                     for run in passed]
            return passed, needed, spent
        (passed, needed, spent), (passed2, needed2, spent2) = side(), side()
        blocked += "worse" in (noise.pass_rate(passed, passed2, "0", ids(60))["state"],
                               noise.interventions(needed, needed2, "0", ids(60))["state"],
                               noise.cost(spent, spent2, "0")["state"])
    assert blocked / 300 <= .05


@pytest.mark.parametrize("before, after, limit", [(3, 30, .1), (5, 30, .1), (30, 3, .08), (10, 10, .08)])
def test_uneven_plain_scores_stay_near_five_percent(before, after, limit):
    """docs/METHODS.md: about 5% with equally many runs, up to 7% with few baseline runs against many."""
    rng = random.Random(f"uneven {before} {after}")
    worse = sum(noise.score(*([Fraction(sum(rng.random() < .85 for _ in range(20)), 20) for _ in range(runs)] for runs in (before, after)),
                            "higher", "0")["state"] == "worse" for _ in range(500))
    assert .01 < worse / 500 < limit


@pytest.mark.parametrize("direction", ["higher", "lower"])
@pytest.mark.parametrize("runs, planted", [(3, None), (5, .8)])
def test_plain_scores_keep_to_five_percent_and_find_a_planted_drop(runs, planted, direction):
    def found(shift):
        rng, worse = random.Random(f"score {runs} {direction} {shift}"), 0
        for _ in range(400):
            rates = [rng.choice(MIX) for _ in range(50)]
            before, after = ([Fraction(sum(rng.random() < q + move for q in rates), 50) for _ in range(runs)]
                             for move in (0, shift))
            before, after = (before, after) if direction == "higher" else (after, before)
            worse += noise.score(before, after, direction, "0")["state"] == "worse"
        return worse / 400
    # The Welch test runs at 5%, so 400 trials may show two standard errors more.
    assert found(0) <= .072
    if planted is not None:
        assert found(-.1) >= planted
