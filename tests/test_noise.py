"""0.3 Part 1: the noise rule against a brute-force reference, its properties, its vectors and its false-block rate."""
from fractions import Fraction
import importlib.util
from itertools import combinations, product
import json
import math
from pathlib import Path
import random
import sys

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


def reference_guard(base, cand, level):
    na, nb = len(base), len(cand)
    if na < 3 or nb < 3:
        return "not_possible"
    a, b = [sum(run) for run in base], [sum(run) for run in cand]
    gap = sum(a) / na - sum(b) / nb
    spread = sum((v - sum(a) / na) ** 2 for v in a) + sum((v - sum(b) / nb) ** 2 for v in b)
    if gap <= 1e-12:
        return "disagrees"
    if spread < 1e-12:
        return "agrees"
    t = gap / math.sqrt(spread / (na + nb - 2) * (1 / na + 1 / nb))
    return "agrees" if upper_tail(t, na + nb - 2) <= level else "disagrees"


def reference_drop(base, cand, level):
    na, nb, spread, seen, changed, expected = len(base), len(cand), {0: Fraction(1)}, 0, 0, Fraction(0)
    for case in range(len(base[0])):
        runs = [run[case] for run in base] + [run[case] for run in cand]
        if len(set(runs)) > 1:
            changed, seen, expected = changed + 1, seen + sum(runs[na:]), expected + Fraction(nb * sum(runs), na + nb)
            spread = mixed(spread, runs, nb)

    def tail(spread, value):
        return sum((p for total, p in spread.items() if total <= value), Fraction(0))

    notice, more = None, spread
    for count in range(1, len(base[0]) + 1):
        more = mixed(more, [1] * na + [0] * nb, nb)
        if tail(more, math.floor(expected)) <= Fraction(level):
            notice = count
            break
    return {"level": level, "p": round_up(tail(spread, seen)), "significant": tail(spread, seen) <= Fraction(level),
            "method": "exact", "informative_cases": changed, "run_guard": reference_guard(base, cand, float(level)),
            "would_notice": notice}


def reference_broken(base, cand):
    na, nb = len(base), len(cand)
    columns = list(zip(zip(*base), zip(*cand)))
    eligible = sum(sum(a) + sum(b) == na for a, b in columns)
    broken = [index for index, (a, b) in enumerate(columns) if all(a) and not any(b)]
    chance = Fraction(1, len(list(combinations(range(na + nb), nb))))
    tail = sum((math.comb(eligible, j) * chance**j * (1 - chance)**(eligible - j)
                for j in range(len(broken), eligible + 1)), Fraction(0))
    return {"level": "0.01", "p": round_up(tail), "significant": tail <= Fraction(1, 100), "eligible": eligible,
            "count": len(broken)}, broken


def reference_state(runs, tests, gains, drop, tolerance, notice, cases, share):
    if min(runs) < 3:
        return "unknown"
    if drop > tolerance and any(tests):
        return "worse"
    if drop < 0 and any(gains):
        return "not_worse"
    if notice is None or Fraction(notice, cases) > max(tolerance, share):
        return "unknown"
    return "unclear" if drop > tolerance else "not_worse"


def random_runs(rng, cases, runs, rates):
    return [[int(rng.random() < rates[case]) for case in range(cases)] for _ in range(runs)]


MIX = (1, 1, 1, 1, .8, .5, .2, 0)


@pytest.mark.parametrize("seed", range(80))
def test_every_field_equals_the_brute_force_reference_on_small_tables(seed):
    rng = random.Random(seed)
    cases, na, nb = rng.randint(1, 9), rng.randint(1, 5), rng.randint(1, 5)
    rates = [rng.choice(MIX) for _ in range(cases)]
    broken = [0 if rng.random() < .3 else rate for rate in rates]
    base, cand = random_runs(rng, cases, na, rates), random_runs(rng, cases, nb, broken)
    names = [f"case-{index}" for index in range(cases)]
    tolerance, share = rng.choice(("0", "0.05", "0.25")), rng.choice(("0.10", "0.3", "0.5"))
    out = noise.pass_rate(base, cand, tolerance, names, share)
    test, (lost, lost_cases) = reference_drop(base, cand, "0.025"), reference_broken(base, cand)
    assert out["test"] == test
    assert out["broken"] == {**lost, "cases": [names[index] for index in lost_cases], "left_out": 0}
    assert out["fixed"]["cases"] == [names[index] for index in reference_broken(cand, base)[1]]
    before, after = ([Fraction(sum(run), cases) for run in side] for side in (base, cand))
    drop = sum(before) / na - sum(after) / nb
    assert out["observed"] == {"baseline": str(sum(before) / na), "candidate": str(sum(after) / nb),
                               "worse_by": str(drop)}
    assert out["worst"] == {"baseline": str(min(before)), "candidate": str(min(after))}
    def real_drop(test):
        return test["significant"] and test["run_guard"] == "agrees"
    real = [real_drop(test), lost["significant"]]
    gains = [real_drop(reference_drop(cand, base, "0.025")), reference_broken(cand, base)[0]["significant"]]
    assert out["state"] == reference_state((na, nb), real, gains, drop, Fraction(tolerance), test["would_notice"],
                                           cases, Fraction(share))
    assert out["better"] == (min(na, nb) >= 3 and drop < 0 and any(gains))
    assert out["reason"] == ("too_few_runs" if out["state"] == "unknown" else None)
    assert out["causes"] == [name for name, real in zip(("drop", "broken_cases"), real) if real and
                             out["state"] == "worse"]
    human = noise.interventions([[1 - v for v in run] for run in base], [[1 - v for v in run] for run in cand],
                                tolerance, cases, share)
    test = reference_drop(base, cand, "0.005")
    assert human["test"] == test and human["observed"]["worse_by"] == str(drop)
    gains = [real_drop(reference_drop(cand, base, "0.005"))]
    assert human["state"] == reference_state((na, nb), [real_drop(test)], gains, drop, Fraction(tolerance),
                                             test["would_notice"], cases, Fraction(share))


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
        assert noise.interventions(base, cand, "0", 2)["state"] == "unknown"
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


def test_the_run_guard_stops_a_drop_that_one_bad_run_made():
    out = rate(*["11111/11110"] * 20, *["11111/11111"] * 20)
    assert out["test"]["significant"] and out["test"]["run_guard"] == "disagrees" and out["state"] == "unclear"
    out = rate(*["111/100", "111/010", "111/001"] * 4, *["111/111"] * 20)
    assert out["test"]["run_guard"] == "agrees" and out["state"] == "worse" and out["causes"] == ["drop"]


def test_a_check_that_could_not_notice_enough_is_unknown_not_a_pass():
    """N-8a: 3 runs a side notice 2 broken cases of a steady set, so 19 cases are too few at 10% and 20 are enough."""
    assert rate(*["111/111"] * 20)["test"]["would_notice"] == 2
    assert rate(*["111/111"] * 20)["state"] == "not_worse"
    out = rate(*["111/111"] * 19)
    assert (out["state"], out["reason"]) == ("unknown", "too_few_runs")
    assert rate(*["111/111"] * 19, min_detectable="0.2")["state"] == "not_worse"
    assert rate(*["111/111"] * 19, tolerance="0.2")["state"] == "not_worse"
    out = rate("111/111")
    assert out["test"]["would_notice"] is None and out["state"] == "unknown"
    # A drop that is shown to be real is worse whatever the power was, and a real gain is not held back by it.
    assert rate(*["11111/00000"] * 2, *["11111/11111"] * 8)["state"] == "worse"
    for sides, notice in ((["000/111"] * 15 + ["111/111"] * 15, 4), (["00000/11111"] * 6 + ["11111/11111"] * 14, 3)):
        out = rate(*sides)
        assert out["test"]["would_notice"] == notice and Fraction(notice, len(sides)) > Fraction("0.10")
        assert out["state"] == "not_worse" and out["better"] is True


def test_an_improvement_is_better_and_never_changes_the_state():
    out = rate(*["000/111"] * 5, *["111/111"] * 25)
    assert out["state"] == "not_worse" and out["better"] is True and out["fixed"]["count"] == 5
    assert rate("000/111", *["111/111"] * 30)["better"] is False
    base, cand = table(*["000/111"] * 5, *["111/111"] * 45)
    human = noise.interventions(cand, base, "0", 50)
    assert human["state"] == "not_worse" and human["better"] is True
    human = noise.interventions(base, cand, "0", 50)
    assert human["state"] == "worse" and human["better"] is False


def test_only_fifty_case_ids_are_named_in_utf8_order():
    names = [f"é{index}" if index % 2 else f"z{index}" for index in range(70)]
    out = noise.pass_rate([[1] * 70] * 3, [[0] * 70] * 3, "0", names)
    wanted = sorted(names, key=lambda name: name.encode("utf-8"))
    assert out["broken"]["count"] == 70 and out["broken"]["cases"] == wanted[:50] and out["broken"]["left_out"] == 20


# 1.5: cost per finished task.

def money(*runs):
    return [(Fraction(total), finished, unknown) for total, finished, unknown in runs]


STEADY = money(("1", 10, 0), ("1.1", 10, 0), ("0.9", 10, 0), ("1", 10, 0))
DEAR = money(("2", 10, 0), ("2.1", 10, 0), ("1.9", 10, 0), ("2", 10, 0))
NEAR = money(("1", 10, 0), ("1.15", 10, 0), ("0.9", 10, 0), ("1", 10, 0))


def test_cost_goes_by_welch_and_tolerance():
    out = noise.cost(STEADY, DEAR, "0")
    assert out["state"] == "worse" and out["test"]["level"] == "0.01" and out["observed"]["worse_by"] == "1/10"
    out = noise.cost(DEAR, STEADY, "0")
    assert out["state"] == "not_worse" and out["better"] is True
    assert noise.cost(STEADY, DEAR, "1")["state"] == "not_worse"
    assert noise.cost(STEADY, NEAR, "0")["state"] == "unclear"
    flat, dearer = money(*[("1", 10, 0)] * 3), money(*[("1.1", 10, 0)] * 3)
    out = noise.cost(flat, dearer, "0")
    assert out["state"] == "worse" and out["test"] == {"level": "0.01", "p": None, "significant": True,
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
    assert out["worst"]["candidate"] == "unbounded" and out["usable_runs"]["candidate"] == 2
    # A candidate that finished nothing at all in 3 runs stays worse.
    out = noise.cost(STEADY, money(*[("1", 0, 0)] * 3), "0")
    assert out["state"] == "worse" and out["observed"]["candidate"] is None and out["test"] is None


def test_a_candidate_lower_bound_is_worse_only_when_its_known_costs_show_it():
    """N-7: every run's known cost is that run's value, because the true cost can only be higher."""
    def least(runs):
        return [(total, done, 1) for total, done, _ in runs]
    out = noise.cost(STEADY, least(DEAR), "0")
    assert out["state"] == "worse" and out["usable_runs"]["candidate"] == 4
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
    # A baseline mean of 0 has no share to measure against, so the power check is skipped.
    zero = scores("-1", "0", "1")
    assert noise.score(zero, zero, "higher", "0")["state"] == "not_worse"
    below = scores("-0.9", "-0.91", "-0.89")
    assert noise.score(below, scores("-0.9", "-0.92", "-0.89"), "higher", "0")["state"] == "unclear"


# Q-2. Properties.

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
        assert more["broken"] == out["broken"] and more["fixed"] == out["fixed"]
        assert more["test"] == out["test"] or out["test"]["would_notice"] is None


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
    notice = normal.would_notice(cases)
    monkeypatch.setattr(noise, "EXACT_BITS", 2**40)
    exact = noise._Table(base, cand, level)
    assert exact.test()[0] == "exact" and abs(exact.would_notice(cases) - notice) <= 1
    # The largest number of good runs that is significant moves by one at most.
    total, odds = exact.ways**exact.cases, noise._odds(level)
    limit = max(s for s, tail in enumerate(exact.tails, exact.low) if tail * odds <= total)
    assert normal.normal(limit - 1) and not normal.normal(limit + 2)


def test_the_work_bound_is_exactly_two_to_the_22():
    """One run a side of K changed cases: K * bitlen(2) * (K + 1) is 4,190,512 at 1447 and 4,196,304 at 1448."""
    assert noise.EXACT_BITS == 4194304
    for cases, method, p in ((1447, "exact", "0.0001"), (1448, "normal", None)):
        out = noise.drop_test([[1] * cases], [[0] * cases], "0.025")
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
         # Runs that go bad together. In 1,000 or more trials these gave 6.6%, 3.8%, 2.8%, 3.2%, 3.2% and 1.1%; N-11
         # states 6.7% for the first. The bounds add the noise of 200 trials.
         ("shared 20 points, 400 cases, three runs", 400, 3, 3, {"shared": .20}, .10),
         ("shared 20 points, 400 cases, five runs", 400, 5, 5, {"shared": .20}, .08),
         ("shared 10 points, 400 cases, three runs", 400, 3, 3, {"shared": .10}, .07),
         ("shared 10 points, 100 cases, five runs", 100, 5, 5, {"shared": .10}, .05),
         ("outages, 400 cases, three runs", 400, 3, 3, {"outage": .1}, .08),
         ("outages, 100 cases, five runs", 100, 5, 5, {"outage": .1}, .05)]


@pytest.mark.parametrize("name, cases, na, nb, options, bound", QUIET, ids=[item[0] for item in QUIET])
def test_no_change_is_rarely_called_worse(name, cases, na, nb, options, bound):
    assert rate_of("worse", random.Random(f"quiet {name}"), 200, cases, na, nb, **options) <= bound


# In 1,000 trials the rule found 93%, 78%, 98%, 99% and 89% of these; the floors leave room for 200 trials.
PLANTED = [("one case in ten broken, three runs", 100, 3, 3, {"hard": .10}, .85),
           ("one case in twenty broken, five runs", 100, 5, 5, {"hard": .05}, .65),
           ("one case in twenty broken, 400 cases, three runs", 400, 3, 3, {"hard": .05}, .93),
           ("flaky cases ten points worse, five runs", 100, 5, 5, {"soft": .10}, .90),
           ("flaky cases five points worse, ten runs", 100, 10, 10, {"soft": .05}, .80)]


@pytest.mark.parametrize("name, cases, na, nb, options, floor", PLANTED, ids=[item[0] for item in PLANTED])
def test_a_planted_regression_is_found(name, cases, na, nb, options, floor):
    assert rate_of("worse", random.Random(f"planted {name}"), 200, cases, na, nb, **options) >= floor


def test_small_sets_are_too_few_and_fifty_cases_are_enough():
    steady = (1,) * 17 + (.9, .5, 0)
    rng = random.Random("power")
    assert rate_of("unknown", rng, 200, 10, 3, 3, mix=steady) >= .75
    assert rate_of("unknown", rng, 200, 20, 3, 3) >= .8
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
                               noise.interventions(needed, needed2, "0", 60)["state"],
                               noise.cost(spent, spent2, "0")["state"])
    assert blocked / 300 <= .05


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
