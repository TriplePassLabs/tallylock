"""Write the vectors of the 0.3 noise rule (docs/roadmap/V0.3_FLAGSHIP.md Parts 1, 2.1 and Q-4) into three folders:

noise/          the rule alone: per-run results in, every evidence field out. No receipt files.
compare-noise/  pairs of receipt files and the whole tallylock.claim-compare.v2 result.
gate-noise/     receipt files, arguments and the tallylock.release-gate.v2 verdict, reasons and texts.

Run it in the worker: python tests/vectors/make_noise_vectors.py
No clock and no network; random numbers come from fixed seeds, so running it again gives byte-identical files.
See the README.md in each folder.
"""
from __future__ import annotations

from contextlib import contextmanager
from fractions import Fraction
from functools import partial
import hashlib
import json
from pathlib import Path
import random
import shutil
import sys

HERE = Path(__file__).resolve().parent
for _path in (HERE.parent.parent/"src", HERE.parent, HERE):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import make_claim_vectors as build  # noqa: E402
import make_compare_vectors as pairs  # noqa: E402
import make_gate_vectors as gates  # noqa: E402
import make_receipt_vectors as base  # noqa: E402
from tallylock import canonical, ledger, noise, noisecompare  # noqa: E402


FOLDERS = ("noise", "compare-noise", "gate-noise")
BASE, CAND = "baseline.tallylock.json", "candidate.tallylock.json"
MIX = (1, 1, 1, 1, .8, .5, .2, 0)


# noise/: the rule alone.

def rows(*texts):
    """Runs from one text per case: '111/000' is three baseline passes, then three candidate failures."""
    sides = [text.split("/") for text in texts]
    return tuple(["".join(side[index][run] for side in sides) for run in range(len(sides[0][index]))]
                 for index in (0, 1))


def drawn(seed, cases, na, nb, *, hard=0.0, soft=0.0, mix=MIX):
    rng = random.Random(seed)
    rates = [rng.choice(mix) for _ in range(cases)]
    after = [0 if rng.random() < hard else max(0, rate - soft) for rate in rates]
    return tuple(["".join(str(int(rng.random() < q)) for q in chances) for _ in range(runs)]
                 for chances, runs in ((rates, na), (after, nb)))


def masked(seed, cases, runs, last, bad=1):
    """Steady cases of which 30 now pass 70%, and `bad` last candidate runs that pass only `last` of everything."""
    rng = random.Random(seed)
    after = ["".join(str(int(rng.random() < (.7 if case < 30 else 1))) for case in range(cases))
             for _ in range(runs - bad)]
    return ["1" * cases] * runs, [*after, *["".join(str(int(rng.random() < last)) for _ in range(cases))
                                            for _ in range(bad)]]


def counts(before, after):
    """Runs that pass so many of their cases: the first ones."""
    cases = max(*before, *after)
    return tuple(["1" * passed + "0" * (cases - passed) for passed in side] for side in (before, after))


def low_start(seed, runs, bad, keep=.3, cases=100):
    """Steady cases of which 30% now pass 70%, and `bad` first baseline runs that pass only `keep` of everything."""
    rng = random.Random(seed)

    def run(rate, fallen=0):
        return "".join(str(int(rng.random() < (.7 if case < fallen else rate))) for case in range(cases))
    return [run(keep) for _ in range(bad)] + ["1" * cases] * (runs - bad), [run(1, cases * 3 // 10)
                                                                            for _ in range(runs)]


def needed(side):
    """The same runs for the interventions: a case that did not pass needed a human."""
    return [run.translate(str.maketrans("01", "10")) for run in side]


def flags(runs):
    return [[int(char) for char in run] for run in runs]


SAME3, SAME5 = ["111/111"] * 30, ["11111/11111"] * 30


def pass_rate_cases():
    """(name, sides, tolerance, other inputs)."""
    yield "same-results", rows(*SAME3), "0", {}
    yield "one-case-a-little-worse", rows("111/110", "101/101", "000/000", *SAME3), "0", {}
    yield "one-case-a-little-worse-within-tolerance", rows("111/110", "101/101", "000/000", *SAME3), "0.1", {}
    yield "drop-equal-to-the-tolerance", rows("1111/0110", "1111/1001", *["1111/1111"] * 38), "0.025", {}
    yield "drop-just-over-the-tolerance", rows("1111/0110", "1111/1001", *["1111/1111"] * 38), "0.0249", {}
    clear = [*["111/100", "111/010", "111/001"] * 5, *SAME3]
    yield "clear-drop", rows(*clear), "0", {}
    yield "clear-drop-within-tolerance", rows(*clear), "0.5", {}
    hidden = [*["111/000"] * 3, *["000/111"] * 3, *SAME3]
    yield "broken-cases-hidden-by-fixed-ones", rows(*hidden), "0", {}
    yield "broken-cases-and-a-small-drop", rows(*hidden[:5], *SAME3), "0", {}
    yield "broken-cases-and-a-drop-within-tolerance", rows(*hidden[:5], *SAME3), "0.05", {}
    yield "both-tests", rows(*["11111/00000"] * 6, *SAME5), "0", {}
    yield "two-broken-of-fifty", rows(*["111/000"] * 2, *["111/111"] * 48), "0", {}
    yield "one-broken-of-fifty-with-three-runs", rows("111/000", *["111/111"] * 49), "0", {}
    yield "one-broken-of-fifty-with-five-runs", rows("11111/00000", *["11111/11111"] * 49), "0", {}
    yield "newly-fixed-cases", rows(*["000/111"] * 5, *SAME3), "0", {}
    # N-8a: a clear gain adds cases that chance can break (c is 5 of 30 and 3 of 10) and is not held back by the floor.
    yield "clear-gain-on-thirty-cases", rows(*["000/111"] * 15, *["111/111"] * 15), "0", {}
    yield "clear-gain-on-twenty-cases", rows(*["00000/11111"] * 6, *["11111/11111"] * 14), "0", {}
    yield "clear-gain-on-ten-cases", rows(*["000/111"] * 4, *["111/111"] * 6), "0", {}
    yield "small-gain-on-ten-cases", rows("000/111", "000/001", *["111/111"] * 7, "001/010"), "0", {}
    yield "exactly-at-the-level", rows("111/000", "100/000", *SAME3), "0", {}
    # N-5: the guard may leave out up to half of the candidate's runs, the lowest ones, or for better the baseline's.
    yield "run-guard-agrees-without-spread", rows(*["111/100", "111/010", "111/001"] * 4, *SAME3), "0", {}
    yield "one-very-bad-run-of-five", masked("five", 100, 5, .3), "0", {}
    yield "one-very-bad-run-of-three", masked("three", 100, 3, .3), "0", {}
    yield "one-bad-run-of-five", masked("mild", 100, 5, .6), "0", {}
    yield "one-very-bad-baseline-run", masked("five", 100, 5, .3)[::-1], "0", {}
    for bad, runs in ((2, 4), (2, 5), (2, 6), (3, 6), (5, 10), (6, 10)):
        yield f"{bad}-very-bad-runs-of-{runs}", masked(f"{bad} of {runs}", 100, runs, .3, bad), "0", {}
    yield "2-very-bad-baseline-runs-of-5", masked("2 of 5", 100, 5, .3, 2)[::-1], "0", {}
    # Run totals of 20 each, then: 3 of 5 runs are bad and only 2 may be left out; one or two of 6 must be, not 3.
    yield "guard-leaves-out-no-more-than-half", counts([20] * 3, [0, 0, 0, 18, 18]), "0", {}
    yield "guard-leaves-out-one-of-six-only", counts([100] * 6, [0, 93, 93, 93, 100, 100]), "0", {}
    yield "guard-leaves-out-two-of-six-only", counts([100] * 8, [0, 0, 92, 92, 100, 100]), "0", {}
    # N-8b: the runs still disagree. The order is: worse, better, the power floor, runs_disagree, unclear, not worse.
    yield "runs-disagree-by-one-run", rows(*["11111/11110"] * 20, *SAME5), "0", {}
    yield "runs-disagree-by-two-runs", rows(*["11111/11100"] * 20, *SAME5), "0", {}
    yield "runs-disagree-within-the-tolerance", rows(*["11111/11100"] * 20, *SAME5), "0.2", {}
    yield "runs-disagree-and-broken-cases", rows(*["11111/00000"] * 3, *["11111/11100"] * 20, *SAME5), "0", {}
    yield "runs-disagree-in-a-check-that-is-too-weak", rows(*["111/110"] * 9, "111/111"), "0", {}
    yield "runs-disagree-on-an-improvement", rows(*["11110/11111"] * 20, *SAME5), "0", {}
    # N-8c: baseline runs far below the others hide a drop.
    for runs, bad, keep in ((3, 1, .5), (5, 1, .3), (10, 2, .3)):
        yield f"{bad}-of-{runs}-baseline-runs-far-below", low_start(f"low {runs}", runs, bad, keep), "0", {}
    # Without that run the candidate falls by exactly 0.1.
    steady = ["1" * 90 + "0" * 10] * 5
    for name, tolerance in (("over", "0.0999"), ("at", "0.1")):
        yield f"baseline-run-far-below-and-a-drop-{name}-the-tolerance", (["0" * 100, *["1" * 100] * 4], steady), \
            tolerance, {}
    yield "baseline-run-far-below-and-a-break-that-chance-explains", (
        ["1" * 60 + "0" * 40, *["1" * 98 + "01"] * 4], [*["1" * 98 + "10"] * 4, "1" * 98 + "00"]), "0", {}
    yield "baseline-run-far-below-and-no-drop", low_start("no drop", 5, 1)[:1] + (["1" * 100] * 5,), "0", {}
    yield "baseline-run-far-below-and-still-worse", (["1" * 50 + "0" * 50, *["1" * 100] * 4],
                                                     ["0" * 10 + "1" * 40 + "0" * 50] * 5), "0", {}
    yield "baseline-run-far-below-instead-of-better", (["0" * 100, *["000" + "1" * 97] * 4],
                                                       ["111" + run[3:] for run in low_start("better", 5, 0)[1]]), \
        "0", {}
    yield "baseline-run-far-below-in-a-set-that-is-too-small", (["0" * 10, *["1" * 10] * 2],
                                                                ["1110111000"] * 3), "0", {}
    yield "baseline-run-far-below-and-candidate-runs-that-disagree", (
        ["0" * 40 + "1" * 60, *["1" * 100] * 4], [*["0" * 5 + "1" * 95] * 4, "0" * 60 + "1" * 40]), "0", {}
    for name, totals in (("four-runs-with-two-left", (50, 60, 100, 100)),
                         ("both-runs-of-a-tie", (100, 60, 100, 60, 100)), ("three-of-six", (50, 55, 60, 100, 100, 100)),
                         ("three-of-five-are-too-many", (50, 55, 60, 100, 100)),
                         ("spread-that-explains-it", (60, 80, 90, 100, 100))):
        yield f"baseline-runs-far-below-{name}", (counts(totals, [90])[0], ["1" * 90 + "0" * 10] * 5), "0", {}
    # One of two equal totals is enough: the first in the plan.
    tie = ["1" * 100] * 14
    tie[8], tie[4] = "1" * 30 + "0" * 70, "1" * 10 + "0" * 40 + "1" * 20 + "0" * 30
    yield "baseline-runs-far-below-first-of-a-tie", (tie, ["0" * 10 + "1" * 90] * 14), "0", {}
    # Four cases that only that run failed are 1 in 625 by chance, three are 1 in 125.
    for total in (96, 97):
        yield f"baseline-run-at-{total}-of-100", (counts((total, *[100] * 4), [99])[0], ["1" * 99 + "0"] * 5), "0", {}
    # N-2: under 3 runs the tests are shown and decide nothing.
    yield "one-run-a-side", rows(*["1/0"] * 9, "0/1", *["1/1"] * 30), "0", {}
    yield "two-runs-a-side", rows(*["11/00"] * 9, *["11/11"] * 30), "0", {}
    yield "three-runs-against-two", rows(*["111/00"] * 9, *["111/11"] * 30), "0", {}
    yield "no-baseline-runs", ([], ["10"]), "0", {}
    yield "no-candidate-runs", (["10"], []), "0", {}
    # N-6a and N-8a: what the check would notice.
    # c is 2 with 3 runs a side and 1 with 5. The floor is ceil(k / 10): 1 up to 10 cases, 2 from 11.
    for cases in (5, 8, 10, 11, 15):
        yield f"steady-{cases}-cases-3-runs", rows(*["111/111"] * cases), "0", {}
        yield f"steady-{cases}-cases-5-runs", rows(*["11111/11111"] * cases), "0", {}
    yield "ten-steady-cases-with-a-wider-tolerance", rows(*["111/111"] * 10), "0.2", {}
    yield "ten-steady-cases-with-a-wider-floor", rows(*["111/111"] * 10), "0", {"min_detectable": "0.2"}
    yield "thirty-cases-with-a-tighter-floor", rows(*SAME3), "0", {"min_detectable": "0.03"}
    yield "a-floor-of-exactly-three-cases", rows(*["000/111", "111/000"] * 3, *["111/111"] * 24), "0", {}
    yield "one-case-notices-nothing", rows("111/111"), "0", {}
    yield "too-weak-but-shown-to-be-worse", rows(*["111/000"] * 3, *["111/111"] * 7), "0", {}
    yield "too-weak-with-a-small-drop", rows("111/110", "101/011", *["111/111"] * 8), "0", {}
    yield "every-case-broken", rows(*["111/000"] * 60), "0", {}
    yield "case-ids-in-utf8-order", rows(*["111/000"] * 4), "0", {"case_ids": ["b", "\U0001f600", "a", "\uffee"]}
    yield "uneven-runs", rows(*["11111/010"] * 6, "10101/111", *["11111/111"] * 30), "0", {}
    yield "uneven-runs-the-other-way", rows(*["111/01101"] * 6, "100/11111", *["111/11111"] * 30), "0", {}
    for seed, (cases, na, nb, change) in enumerate((
            (30, 5, 5, {}), (30, 3, 5, {}), (100, 3, 3, {}), (100, 3, 3, {"hard": .1}), (100, 5, 5, {}),
            (100, 5, 5, {"soft": .1}), (100, 5, 3, {"hard": .05}), (40, 10, 10, {}), (40, 10, 10, {"soft": .1}),
            (12, 20, 4, {"hard": .2}), (9, 3, 9, {"soft": .3}), (200, 3, 3, {"soft": .1}), (60, 4, 7, {}))):
        yield f"drawn-{seed + 1}-{cases}-cases-{na}-against-{nb}", drawn(f"pass {seed}", cases, na, nb, **change), \
            "0" if seed % 3 else "0.02", {}
    # N-4: K * bitlen(C(n, nB)) * (sum of min(m, nB) + 1) is 4,190,512 with 1447 changed cases and 4,196,304 with 1448.
    for cases in (1447, 1448):
        yield f"work-bound-{cases}-changed-cases", rows(*["1/0"] * (cases // 2 + 30), *["0/1"] * (
            cases - cases // 2 - 30)), "0", {}
    flaky = (.8, .5, .2)
    yield "many-cases-that-chance-can-break", drawn("added", 455, 5, 5, mix=flaky), "0", {}
    yield "normal-form-no-change", drawn("normal quiet", 700, 5, 5, mix=flaky), "0", {}
    yield "normal-form-soft-drop", drawn("normal soft", 700, 5, 5, mix=flaky, soft=.05), "0", {}


def intervention_cases():
    calm = ["000/000"] * 40
    yield "same-results", rows("010/001", "111/111", *calm), "0", {}
    yield "one-more", rows("000/010", "111/111", *calm), "0", {}
    risen = [*["000/011", "000/101", "000/110"] * 4, *calm]
    yield "clear-rise", rows(*risen), "0", {}
    yield "clear-rise-within-tolerance", rows(*risen), "0.4", {}
    yield "significant-at-1-percent-only", rows(*["000/010", "000/001", "000/100"] * 2, "000/100", "000/011", *calm), \
        "0", {}
    yield "fewer-needed", rows(*["111/000"] * 5, *calm), "0", {}
    # Test B at 0.5%: cases that needed a human in no baseline run and in every candidate run.
    yield "three-cases-that-now-always-need-a-human", rows(*["000/111"] * 3, "111/011", "111/101", "111/110",
                                                           *["010/000"] * 4, *calm), "0", {}
    yield "hidden-by-cases-that-no-longer-do", rows(*["000/111"] * 3, *["111/000"] * 3, *calm), "0", {}
    yield "within-the-tolerance", rows(*["000/111"] * 3, *calm), "0.1", {}
    yield "enough-at-1-percent-only", rows(*["000/111"] * 2, "010/011", *["010/000"] * 4, *calm), "0", {}
    yield "fewer-needed-by-test-b-only", rows(*["111/000"] * 3, *["000/010"] * 4, *calm), "0", {}
    yield "guard-at-2.5-percent", rows(*["000/001"] * 9, *["000/010"] * 4, *["000/100"] * 3, "010/000", *calm), "0", {}
    yield "run-guard-disagrees", rows(*["00000/00001"] * 20, *["00000/00000"] * 20), "0", {}
    yield "run-guard-agrees-without-the-worst-run", rows(*["00000/01111", "00000/11011", "00000/00101"] * 6,
                                                         *["00000/00001"] * 20, *["00000/00000"] * 20), "0", {}
    # N-8c with test D at 0.5%: 7 new cases are 1.6% next to the other baseline runs, 10 are 0.3%.
    for count in (7, 10):
        rise = rows(*[f"01000/{'0' * (case % 5)}1{'0' * (4 - case % 5)}" for case in range(20, 20 + count)],
                    *["01000/00000"] * 20, *["00000/00000"] * 20)
        yield f"baseline-run-far-above-and-{count}-new-cases", rise, "0", {}
    yield "2-of-10-baseline-runs-far-above", tuple(map(needed, low_start("low 10", 10, 2))), "0", {}
    yield "too-few-cases", rows(*["000/000"] * 10), "0", {}
    yield "just-enough-cases", rows(*["000/000"] * 11), "0", {}
    yield "eight-cases-with-five-runs", rows(*["00000/00000"] * 8), "0", {}
    yield "two-runs-a-side", rows(*["00/11"] * 9, *["00/00"] * 20), "0", {}
    yield "no-candidate-runs", (["10"], []), "0", {}
    for seed, (cases, na, nb, change) in enumerate(((50, 5, 5, {}), (50, 5, 5, {"soft": -.1}), (50, 3, 4, {}))):
        yield f"drawn-{seed + 1}", drawn(f"human {seed}", cases, na, nb, mix=(0, 0, 0, .1, .3), **change), "0", {}


def cost_cases():
    def runs(*items):
        return [{"cost_usd": total, "finished": finished, "unknown": unknown} for total, finished, unknown in items]
    steady = runs(("0.100", 10, 0), ("0.110", 10, 0), ("0.090", 10, 0), ("0.100", 10, 0))
    dear = runs(("0.200", 10, 0), ("0.210", 10, 0), ("0.190", 10, 0), ("0.200", 10, 0))
    near = runs(("0.102", 10, 0), ("0.112", 10, 0), ("0.092", 10, 0), ("0.102", 10, 0))
    middle = runs(("0.130", 10, 0), ("0.140", 10, 0), ("0.120", 10, 0), ("0.130", 10, 0))
    uneven = runs(("0.100", 10, 0), ("0.160", 10, 0), ("0.050", 10, 0), ("0.090", 10, 0))
    part = runs(("0.200", 10, 1))

    def least(items):
        return [{**item, "unknown": 1} for item in items]
    yield "same", steady, steady, "0"
    yield "clear-rise", steady, dear, "0"
    yield "clear-rise-within-tolerance", steady, dear, "1"
    yield "clear-rise-over-a-tolerance-of-half", steady, dear, "0.5"
    yield "significant-at-0.5-percent", steady, middle, "0"
    yield "significant-at-1-percent-only", steady, runs(("0.119", 10, 0), ("0.129", 10, 0), ("0.109", 10, 0),
                                                        ("0.119", 10, 0)), "0"
    yield "clear-fall", dear, steady, "0"
    yield "small-rise", steady, near, "0"
    yield "too-uneven-to-judge", steady, uneven, "0"
    yield "uneven-inside-a-wide-tolerance", steady, uneven, "2"
    yield "different-finished-counts", steady, runs(("0.100", 5, 0), ("0.110", 7, 0), ("0.105", 6, 0)), "0"
    yield "two-runs-a-side", steady[:2], dear[:2], "0"
    yield "two-usable-candidate-runs", steady, [*dear[:2], *runs(("0.1", 0, 0))], "0"
    yield "no-spread", runs(("0.1", 10, 0)) * 3, runs(("0.11", 10, 0)) * 3, "0"
    yield "no-spread-no-change", runs(("0.1", 10, 0)) * 3, runs(("0.1", 10, 0)) * 3, "0"
    # N-8a: a baseline cost of 0 has no share, so the floor is left out.
    yield "free-baseline", runs(("0", 10, 0)) * 3, runs(("0", 10, 0), ("0", 10, 0), ("0.1", 10, 0)), "0"
    short = runs(("0.100", 10, 0), ("0.110", 10, 0), ("0", 0, 0), ("0", 0, 0))
    yield "two-usable-baseline-runs", short, dear, "0"
    yield "two-usable-baseline-runs-and-a-candidate-lower-bound", short, least(dear), "0"
    yield "two-usable-baseline-runs-and-nothing-finished", short, runs(("0.1", 0, 0)) * 3, "0"
    yield "baseline-lower-bound", [*steady, *part], dear, "0"
    yield "baseline-finished-nothing", runs(("0.1", 0, 0)) * 3, dear, "0"
    yield "candidate-lower-bound-under-the-bar", steady, [*runs(("0.05", 10, 0)) * 3, *runs(("0.01", 10, 3))], "0"
    yield "candidate-lower-bound-clearly-over-the-bar", steady, least(dear), "0"
    yield "candidate-lower-bound-in-one-run", steady, [*dear[:2], *part], "0"
    yield "candidate-lower-bound-just-over-the-bar", steady, least(near), "0"
    yield "candidate-lower-bound-inside-the-tolerance", steady, least(dear), "1.5"
    yield "candidate-lower-bound-with-two-finishing-runs", steady, [*dear[:1], *part, *runs(("0.1", 0, 1))], "0"
    yield "candidate-finished-nothing", steady, runs(("0.1", 0, 0)) * 3, "0"
    yield "one-candidate-run-finished-nothing", steady, [*runs(("0.1", 0, 0)), *dear], "0"
    yield "no-candidate-runs", steady, [], "0"
    # The runs are dearer and the headline is not: one run finished 100 tasks.
    yield "dearer-runs-and-a-lower-headline", runs(("1.16", 1, 0)) * 5, [*runs(("1.2", 1, 0)) * 9,
                                                                        *runs(("115", 100, 0))], "0.5"


def score_cases():
    """(name, baseline, candidate, direction, tolerance, other inputs)."""
    high, low = ["9/10", "91/100", "89/100", "9/10"], ["7/10", "71/100", "69/100", "7/10"]
    near, noisy = ["89/100", "9/10", "22/25", "9/10"], ["99/100", "3/5", "19/20", "9/10"]
    yield "higher-clear-fall", high, low, "higher", "0", {}
    yield "higher-clear-rise", low, high, "higher", "0", {}
    yield "lower-clear-rise", low, high, "lower", "0", {}
    yield "lower-clear-fall", high, low, "lower", "0", {}
    yield "higher-within-tolerance", high, low, "higher", "0.2", {}
    yield "higher-just-over-tolerance", high, low, "higher", "0.199", {}
    yield "higher-within-noise", high, near, "higher", "0", {}
    yield "too-uneven-to-judge", high, noisy, "higher", "0", {}
    yield "uneven-with-a-wider-floor", high, noisy, "higher", "0", {"min_detectable": "0.3"}
    yield "uneven-with-a-wide-tolerance", high, noisy, "higher", "0.3", {}
    yield "two-runs-a-side", high[:2], low[:2], "higher", "0", {}
    yield "one-candidate-run", high, low[:1], "higher", "0", {}
    yield "no-candidate-runs", high, [], "higher", "0", {}
    yield "no-spread", ["1/2", "1/2", "1/2"], ["1/3", "1/3", "1/3"], "higher", "0", {}
    yield "one-side-without-spread", ["1/2", "1/2", "1/2"], ["1/3", "2/5", "3/8"], "higher", "0", {}
    # C-3: the floor is a share of the largest absolute score of the baseline. The candidate cannot widen it.
    yield "one-huge-candidate-score", ["9/10"] * 5, [*["4/5"] * 20, "1000"], "higher", "0", {}
    yield "one-huge-baseline-score", [*["9/10"] * 4, "1000"], ["4/5"] * 5, "higher", "0", {"min_detectable": "0.7"}
    yield "baseline-of-zeros-and-a-tolerance", ["0", "0", "0"], ["0", "1/2", "0"], "lower", "2", {}
    yield "baseline-mean-of-zero", ["0", "0", "0"], ["0", "1/2", "0"], "lower", "0", {}
    yield "around-zero", ["-1/100", "1/100", "0", "1/100"], ["1/100", "-1/100", "0", "0"], "higher", "0", {}
    yield "around-zero-with-one-large-score", ["-1/100", "1/100", "0", "1/100", "1/2"], \
        ["1/100", "-1/100", "0", "0", "1/2"], "higher", "0", {"min_detectable": "0.7"}
    yield "nothing-but-zeros", ["0", "0", "0"], ["0", "0", "0"], "higher", "0", {}
    yield "negative-scores", ["-9/10", "-91/100", "-89/100"], ["-9/10", "-23/25", "-89/100"], "higher", "0", {}
    rng = random.Random("long")
    many = [str(Fraction(rng.randrange(1, 10**15), rng.randrange(10**15, 10**16))) for _ in range(180)]
    yield "a-mean-too-long-to-write", many[:90], many[90:], "higher", "0", {}
    yield "large-scores", ["1500", "1510", "1495"], ["1490", "1502", "1470"], "higher", "5", {}
    yield "uneven-run-counts", ["1/2", "3/5", "11/20", "1/2", "3/5", "13/25", "14/25"], ["1/2", "9/20", "12/25"], \
        "higher", "0", {}


def random_tables():
    """(claim, baseline, candidate, tolerance): small tables, half of them with bad runs in the baseline."""
    for seed in range(400):
        rng = random.Random(f"table {seed}")
        cases, na, nb = rng.randint(6, 40), rng.randint(2, 9), rng.randint(2, 9)
        rates = [rng.choice((1, 1, 1, .9, .5, 0)) for _ in range(cases)]
        after = [rate * rng.choice((1, 1, 1, rng.choice((1, .7, .3)))) for rate in rates]
        poor, keep = rng.choice((0, 0, 1, 2, 3)), rng.choice((0, .3, .6))
        last = rng.choice((1, 1, 1, .3))

        def run(chances, part):
            return "".join(str(int(rng.random() < rate * part)) for rate in chances)
        left = [run(rates, keep if index < poor else 1) for index in range(na)]
        rng.shuffle(left)
        right = [run(after, last if index == 0 else 1) for index in range(nb)]
        claim = rng.choice(("pass_rate", "interventions"))
        yield claim, *((left, right) if claim == "pass_rate" else (needed(left), needed(right))), rng.choice(
            ("0", "0", "0.05"))


def rule_vectors() -> dict:
    def ids(count):
        return [f"c{index:04d}" for index in range(count)]

    out = {"constants": {
        "levels": {"pass_rate": noise.PASS_RATE, "broken_cases": noise.BROKEN, "interventions": noise.INTERVENTIONS,
                   "cost": noise.COST, "score": noise.SCORE},
        "z": {"0.025": "1.959963984540054", "0.005": "2.5758293035489004"},
        "guard": noise.GUARD, "apart": noise.APART, "exact_bits": noise.EXACT_BITS, "score_bits": noise.SCORE_BITS,
        "fewest_runs": noise.FEWEST_RUNS, "shown_cases": noise.SHOWN_CASES,
        "min_detectable": noise.MIN_DETECTABLE, "cost_half_width_share": str(noise.COST_SHARE),
        "t_levels": list(noise._LEVELS), "t": {str(row): list(values) for row, values in noise._T.items()}}}
    out["pass_rate"] = []
    for name, (left, right), tolerance, more in pass_rate_cases():
        names, floor = more.get("case_ids", ids(len((left or right)[0]))), more.get("min_detectable", "0.10")
        out["pass_rate"].append({"name": name, "baseline": left, "candidate": right, "tolerance": tolerance,
                                 "min_detectable": floor, "case_ids": names, "expected": noise.pass_rate(
                                     flags(left), flags(right), tolerance, names, floor)})
    out["interventions"] = []
    for name, (left, right), tolerance, _ in intervention_cases():
        names = ids(len((left or right)[0]))
        out["interventions"].append({
            "name": name, "baseline": left, "candidate": right, "cases": len(names), "tolerance": tolerance,
            "min_detectable": "0.10", "case_ids": names,
            "expected": noise.interventions(flags(left), flags(right), tolerance, names)})

    out["random"] = []
    for claim, left, right, tolerance in random_tables():
        found = getattr(noise, claim)(flags(left), flags(right), tolerance, ids(len(left[0])))
        out["random"].append({
            "claim": claim, "baseline": left, "candidate": right, "tolerance": tolerance, "min_detectable": "0.10",
            "expected": {**{key: found[key] for key in ("state", "better")},
                         **{key: found["test"][key] for key in ("p", "run_guard", "half_width", "half_width_4x", "would_notice")},
                         "broken": found["broken"]["count"], "runs_disagree": found["runs_disagree"]}})

    def money(side):
        return [(Fraction(item["cost_usd"]), item["finished"], item["unknown"]) for item in side]
    out["cost"] = [{"name": name, "baseline": left, "candidate": right, "tolerance": tolerance,
                    "expected": noise.cost(money(left), money(right), tolerance)}
                   for name, left, right, tolerance in cost_cases()]
    out["score"] = []
    for name, left, right, direction, tolerance, more in score_cases():
        floor = more.get("min_detectable", "0.10")
        out["score"].append({"name": name, "baseline": left, "candidate": right, "direction": direction,
                             "tolerance": tolerance, "min_detectable": floor, "expected": noise.score(
                                 [Fraction(value) for value in left], [Fraction(value) for value in right], direction,
                                 tolerance, floor)})
    return out


# Receipt files for compare-noise/ and gate-noise/.

def verdicts(side):
    """A run of '1' and '0' as the p and f that make_compare_vectors.runs reads. An m is a case without a result, and an e
    an error."""
    return ["".join({"1": "p", "m": "m", "e": "e"}.get(char, "f") for char in run) for run in side]


class Files(gates.Sides):
    """Receipt files of import plans and of plans without a lock, each with a checked token on its last head."""

    def imports(self, side, head, *, tolerance=None, tag="b", costs=None, counts=None, names=None, n=None,
                manifest=None, first=(), extra=(), human=True, setup=None, diff=gates.EMPTY, signed=None, own=None, profile=None,
                unlocked=0) -> bytes:
        """own: see own_verdicts, for every run or a list with one for each; the lock is then one of deepeval-test-run-v2. unlocked: how
        many more cases the results of the last run hold than the lock, or a list with a number for each finished run."""
        names = names or [f"case-{index + 1:03d}" for index in range(len(side[0]) if side else 16)]
        lock = build.make_lock(*(["deepeval-test-run-v2"] if own else [profile] if profile else []), case_ids=names, tolerance=tolerance,
                               interventions=human)
        specs = [*first, *pairs.runs(*verdicts(side), costs=costs, counts=counts, tag=tag), *extra]
        if own:
            each = own if isinstance(own, list) else [own] * len(specs)
            specs = [own_verdicts(spec, *what) if "verdict" in spec else spec for spec, what in zip(specs, each, strict=True)]
        if unlocked:
            each = unlocked if isinstance(unlocked, list) else [0] * (len(specs) - 1) + [unlocked]
            specs = [{**spec, "edit": lambda value, count=count: value.update(extra_rows=count)} for spec, count in zip(specs, each)] + specs[len(each):]
        n = n or max(len(specs), 1)
        with self.signed(signed):
            return self.file(lock, specs, head, n=n, diff=diff,
                             manifest=manifest or setup and with_setup(gates.plan(lock, n, head), setup=setup))

    @contextmanager
    def signed(self, time):
        """The time of the token on the last head, when it is not that of all the others."""
        forge, reply = self.builder.forge, self.builder.forge.reply
        forge.reply = reply if time is None else partial(reply, gen_time=time)
        try:
            yield
        finally:
            forge.reply = reply

    def plain(self, scores, head, *, argv=None, setup=None, n=None, manifest=None, extra=(), outputs=False) -> bytes:
        """A plan without a lock: one completed attempt per score, None for a run that printed no score."""
        specs = [{} if value is None else {"score": value} for value in scores] + list(extra)
        with command(argv or base.ARGV):
            manifest = manifest or plain_plan(head, n or len(specs), setup)
            return base.encode(self.builder.doc(specs, manifest=manifest, heads=(len(specs),),
                                                outputs=range(1, len(specs) + 1) if outputs else ()))


def own_verdicts(spec, limit, passes=(), without=0):
    """A run as deepeval-test-run-v2 records it: one metric with this threshold for every case, and DeepEval's own verdict. The cases at
    the places in passes pass for DeepEval, whatever the lock says. The first cases, as many as without says, have no metric: something
    else decided them, such as an expectation. With None as the limit, the metrics did not fit into the record."""
    said = [None if word == "missing" else word == "pass" or place in passes for place, word in enumerate(spec["verdict"])]

    def edit(value):
        value["tool"] = {"success": said, "metrics": [{"name": "Correctness [GEval]", "threshold": limit, "flaky": False}],
                         "case_metrics": [None if item is None else [0] if place >= without else [] for place, item in enumerate(said)]}
        if limit is None:
            value["tool"].update(metrics=None, case_metrics=None)
        value["tool_disagreements"] = sum(item is not None and item != (word == "pass") for item, word in zip(said, spec["verdict"]))
    return {**spec, "edit": edit}


def accepts(data: bytes) -> str:
    """The value of on-lock-change that accepts the lock in this receipt file."""
    return f"accept:{canonical.digest(json.loads(json.loads(data)['plan'])['metadata']['tallylock_plan']['lock'])}"


def lost(count, *, reason="import_unreadable", exit=1, names=(".latest_run_full.json",)):
    """Runs that gave no results, as after an eval that stopped before it wrote its file."""
    return [{"failed": reason, "exports": [], "exit": exit, "names": [*names]} for _ in range(count)]


@contextmanager
def command(argv):
    saved, base.ARGV = base.ARGV, argv
    try:
        yield
    finally:
        base.ARGV = saved


def with_setup(manifest, **more):
    """The plan with these fields, and the key that goes with them."""
    info = manifest["metadata"]["tallylock_plan"]
    identity = {"format": ledger.KEY_FORMAT, **{key: value for key, value in info.items()
                                                if key not in ("format", "plan_number", "key")}, **more}
    info.update(**more, key=canonical.digest(identity))
    return manifest


def plain_plan(head, n, setup=None):
    return with_setup(base.plan(n, setup=setup), head=head)



FLAKY = ["11111/11111", "10110/01101", "11011/10111", "01000/00100"]
WORSE = rows(*["11111/00000"] * 4, *["11111/10100", "11111/01011"] * 3, *FLAKY * 2, *["11111/11111"] * 12)
QUIET = rows(*FLAKY * 3, *["11111/11111"] * 18)
UNCLEAR = rows("11111/11110", "11111/10111", *FLAKY * 3, *["11111/11111"] * 16)
BETTER = rows(*["00000/11111"] * 4, *FLAKY * 2, *["11111/11111"] * 18)
SWAPPED = rows(*["11111/00000"] * 3, *["00000/11111"] * 3, *FLAKY * 2, *["11111/11111"] * 16)
HIDDEN = rows(*["11111/00000"] * 3, *["00000/11111"] * 2, *FLAKY * 2, *["11111/11111"] * 17)
MIXED = rows(*["11111/00000"] * 3, *["00000/11111"] * 10, *["11111/11111"] * 17)


def grown(side, *new):
    """A pair whose candidate has more cases, each given as its verdicts by run, and the names of both sides."""
    names = [f"case-{index + 1:03d}" for index in range(len(side[0][0]))]
    more = ["case-0015", *(f"new-{index:02d}" for index in range(1, len(new)))]
    columns = {**{name: [run[place] for run in side[1]] for place, name in enumerate(names)}, **dict(zip(more, new))}
    order = sorted(columns)  # A lock lists its cases in byte order, and a run gives its verdicts in the order of the lock.
    runs = ["".join(columns[name][place] for name in order) for place in range(len(side[1]))]
    return (side[0], runs), {"b_names": names, "c_names": order}


def compare_pairs(files: Files):
    """(name, baseline, candidate) of the locked comparisons; the gate cases use the same files."""
    b, c = gates.BASE_HEAD, gates.CAND_HEAD

    def pair(side, **options):
        shared = {key: options.pop(key) for key in ("tolerance", "names", "human") if key in options}
        left, right = ({key[2:]: value for key, value in options.items() if key.startswith(mark)}
                       for mark in ("b_", "c_"))
        return files.imports(side[0], b, **shared, **left), files.imports(side[1], c, tag="c", **shared, **right)

    def grown_pair(side, *new, **options):
        sides, names = grown(side, *new)
        return pair(sides, **names, **options)

    yield "worse", *pair(WORSE)
    yield "broken-cases-only", *pair(HIDDEN)
    yield "broken-cases-hidden", *pair(SWAPPED)
    yield "unclear", *pair(UNCLEAR)
    yield "not-worse", *pair(QUIET)
    yield "better", *pair(BETTER)
    yield "better-with-broken-cases", *pair(MIXED)
    yield "tolerance-holds", *pair(UNCLEAR, tolerance=pairs.tol("0.05"))
    yield "tolerance-hides-broken-cases", *pair(HIDDEN, tolerance=pairs.tol("0.05"))
    yield "tolerance-holds-a-real-drop", *pair(WORSE, tolerance=pairs.tol("0.25", "0.5"))
    yield "tolerance-passed", *pair(WORSE, tolerance=pairs.tol("0.1"))
    yield "one-run-a-side", *pair(rows(*["1/0"] * 3, "0/1", *["1/1"] * 16))
    yield "too-few-cases", *pair(rows(*["111/111"] * 10))
    yield "eight-cases-and-five-runs", *pair(rows(*["11111/11111"] * 8))

    yield "run-guard-disagrees", *pair(rows(*["11111/11110"] * 20, *["11111/11111"] * 20))
    yield "runs-disagree-within-tolerance", *pair(rows(*["11111/11100"] * 20, *["11111/11111"] * 20),
                                                  tolerance=pairs.tol("0.25", "0.5"))
    yield "one-very-bad-run", *pair(masked("five", 100, 5, .3))

    yield "work-bound-normal-form", *pair(drawn("receipt normal", 470, 5, 5, mix=(.8, .5, .2)))
    cheap, dear = ([[price] * 20 for price in prices] for prices in (("0.001", "0.0011", "0.0009", "0.001"),
                                                                     ("0.002", "0.0021", "0.0019", "0.002")))
    twenty = rows(*["1111/1111"] * 20)
    yield "cost-worse", *pair(twenty, b_costs=cheap, c_costs=dear)
    near = [[price] * 20 for price in ("0.00102", "0.00112", "0.00092", "0.00102")]
    yield "cost-unclear", *pair(twenty, b_costs=cheap, c_costs=near)
    unknown = [*dear[:3], [None, *dear[3][1:]]]
    yield "cost-candidate-lower-bound-worse", *pair(twenty, b_costs=cheap, c_costs=unknown)
    yield "cost-baseline-lower-bound-unknown", *pair(twenty, b_costs=unknown, c_costs=dear)
    human = [[int((case + run) % 7 < 5 and case < 20) for case in range(30)] for run in range(3)]
    yield "interventions-worse", *pair(rows(*["111/111"] * 30), c_counts=human)
    plan = gates.plan(build.make_lock(case_ids=[f"case-{k + 1:03d}" for k in range(len(WORSE[0][0]))]), 10, c)
    both = files.imports(WORSE[0] + WORSE[1], c, tag="l", manifest=plan, n=10)
    first = files.imports(WORSE[0], c, tag="l", manifest=plan, n=10)
    yield "same-plan-later-runs-worse", first, both
    yield "same-plan-no-later-run", first, first
    yield "same-plan-one-later-run", first, files.imports([*WORSE[0], WORSE[1][0]], c, tag="l", manifest=plan, n=10)
    yield "same-plan-forked", first, files.imports(WORSE[1], c, tag="f", manifest=plan, n=10)
    # Added with spec r3.4. The serial number of the test tokens goes back, so no older file changes.
    serial = files.builder.forge.serial
    yield "two-very-bad-runs", *pair(masked("2 of 5", 100, 5, .3, 2))
    yield "ten-flaky-cases", *pair(rows(*["11010/10100", "01010/01101"] * 5))
    # N-8c, spec r3.5.
    yield "baseline-run-far-below", *pair(low_start("low 5", 5, 1))
    left, right = low_start("two low", 5, 2)
    yield "two-baseline-runs-far-below", *pair(([left[2], left[0], left[3], left[1], left[4]], right))
    yield "baseline-run-far-below-after-a-failed-run", *pair(([left[2], left[0], *left[3:], left[2]], right),
                                                             b_first=pairs.failed(1))
    calm = [[int(case == run) for case in range(40)] for run in range(5)]
    loud = [[int(case < 30 and case % 5 == run) for case in range(40)] for run in range(5)]
    calm[1] = [int(case < 30) for case in range(40)]
    yield "baseline-run-far-above", *pair(rows(*["11111/11111"] * 40), b_counts=calm, c_counts=loud)
    # A lock that only adds cases, spec r3.6. The first new ID sorts between the old ones, so the places shift.
    yield "added-cases", *grown_pair(QUIET, "01010", "00000")
    yield "added-cases-worse", *grown_pair(WORSE, "11111", "11111")
    yield "added-cases-that-would-hide-a-drop", *grown_pair(WORSE, *["11111"] * 60)
    yield "added-cases-and-a-wider-tolerance", *grown_pair(QUIET, "11111", c_tolerance=pairs.tol("0.05"))
    yield "added-cases-that-cost-more", *grown_pair(twenty, "1111", b_costs=cheap,
                                                    c_costs=[[prices[0], "9", *prices[1:]] for prices in cheap])
    yield "added-cases-that-need-a-human", *grown_pair(rows(*["111/111"] * 30), "111", "111",
                                                       c_counts=[[0, 1, *[0] * 29, 1]] * 3)
    names = [f"case-{index + 1:03d}" for index in range(len(QUIET[0][0]))]
    yield "case-gone", *pair((QUIET[0], [run[1:] for run in QUIET[1]]), b_names=names, c_names=names[1:])
    yield "case-renamed", *pair(QUIET, b_names=names, c_names=["case-000", *names[1:]])
    # A case of the lock without a result counts as failed, and the texts say that it was not run (0.3.3).
    yield "case-without-a-result", *pair(rows("11111/mmmmm", *["11111/11111"] * 13))
    yield "cases-without-a-result-among-others", *pair(rows(
        "11111/mmmmm", "10110/mmmmm", "00000/mmmmm", "11111/m0m00", *["11111/00000"] * 2, "11011/01m01", *["11111/11111"] * 23))
    yield "case-without-a-result-hidden", *pair(rows("11111/mmmmm", "00000/11111", *["11111/11111"] * 18), human=False)
    # The other way round: these did not fail in the baseline, they were not run.
    yield "cases-without-a-result-before", *pair(rows("mmmmm/11111", "mmmmm/11111", "00000/11111", "m0m00/11111", "mmmmm/mmmmm",
                                                      "mm1mm/mmmmm", *["11111/11111"] * 24))
    # Nobody ran the first case before either, so it says nothing about the second one, which broke.
    yield "case-without-a-result-on-either-side", *pair(rows("mmmmm/mmmmm", "11111/00000", *["11111/11111"] * 12))
    # An error is no answer. It counts as failed, and the report counts the errors too (0.3.4).
    yield "errors-in-every-result", *pair(rows(*["111/eee"] * 9, "110/eee", "011/eee", "100/eee", "010/eee", "000/eee"))
    yield "errors-in-half-of-the-baseline", *pair(rows(*["eeeee/11111"] * 5, *["1e1e1/11111"] * 5, "11111/01010", "11111/10110",
                                                       *["11111/11111"] * 2))

    def helped(count, **needed):
        """Per run, whether each case needed a human: needed names the cases as c1 and gives one digit for each run."""
        return [[int(needed.get(f"c{case + 1}", "00000")[run]) for case in range(count)] for run in range(5)]
    yield "errors-among-others", *pair(
        rows("11111/eeeee", "10110/eeeee", "11111/e0e00", *["11111/00000"] * 2, "11011/01e01", "eeeee/eeeee", "11111/11111",
             "11111/mmmmm", *["11111/11111"] * 21),
        b_counts=helped(30, c10="11011"), c_counts=helped(30, c1="11111", c2="01010", c10="00100"))
    yield "errors-hidden", *pair(rows("11111/eeeee", "00000/11111", *["11111/11111"] * 18), human=False)
    yield "errors-in-one-of-ten", *pair(rows(*["e1111/11111"] * 5, *["11111/1111e"] * 4, "11111/11111"))
    yield "few-errors", *pair(rows("1111e/11111", "11111/e1111", "11111/1e111", "11111/11e11", *["11111/11111"] * 10))
    # Which cases moved, in both directions (0.3.4).
    yield "better-with-cases-that-moved", *pair(rows(*["0000000000/11111"] * 4, "0000000000/10101", "1111111111/11011",
                                                     "1111011111/11111", *["1111111111/11111"] * 13))
    # A rate that has no room to move so far, and one that has none at all.
    needs = [[int(case > 0) for case in range(10)] for run in range(5)]
    yield "little-can-get-worse", *pair(rows("11111/11111", *["00000/00000"] * 9), b_counts=needs, c_counts=needs)
    yield "one-case-that-always-passed", *pair(rows("11111/11111", *["10101/01010", "01010/10101"] * 6, "10101/01010"))
    yield "the-only-case-that-passed", *pair(rows("11110/00000", *["00000/00000"] * 9))
    yield "nothing-can-get-worse", *pair(rows(*["00000/00000"] * 10), b_counts=[[1] * 10] * 5, c_counts=[[1] * 10] * 5)
    # Each side recorded the digest of its dataset file. An easier check in that file looks like a better version.
    easy, hard = ({"dataset": {"name": "promptfooconfig.yaml", "sha256": digest * 32}} for digest in ("d2", "d1"))
    yield "dataset-changed", *pair(BETTER, b_setup=hard, c_setup=easy)
    yield "dataset-changed-with-added-cases", *grown_pair(QUIET, "11111", b_setup=hard, c_setup=easy)
    yield "dataset-the-same", *pair(QUIET, b_setup=hard, c_setup=hard)
    yield "dataset-recorded-on-one-side", *pair(BETTER, c_setup=easy)
    # A receipt file passes its checks with any setup value.
    yield "dataset-in-a-broken-setup", *pair(BETTER, b_setup=hard, c_setup={"dataset": {"name": 7, "sha256": "d2" * 32}})
    yield "many-cases-that-moved", *pair(
        rows(*["11111/11101", "10111/11111"] * 12, *["11111/11111"] * 16),
        b_counts=helped(40, c30="11010", c31="00111"), c_counts=helped(40, c30="00001", c31="01000", c32="10001"))
    # Some of the runs gave an error and the others no result, first or now. None of these cases failed there.
    yield "errors-and-no-result", *pair(rows("eemmm/11111", "11111/emmme", "10110/mmmme", "mmmmm/eeeee", "eeeee/mmmmm", "00000/11111",
                                             *["11111/11111"] * 24))
    # What blocks here is the cost. The broken case alone is inside the tolerance.
    yield "a-broken-case-inside-the-tolerance", *pair(rows("11111/00000", *["11111/11111"] * 39), tolerance=pairs.tol("0.05"))
    # Exactly half leaves nothing to compare with since 0.3.10. With one error less there is.
    yield "errors-in-almost-half-of-the-baseline", *pair(rows(*["eeeee/11111"] * 5, *["1e1e1/11111"] * 4, "1e111/11111", "11111/01010", "11111/10110",
                                                              *["11111/11111"] * 2))
    files.builder.forge.serial = serial


def gate_cases(files: Files):
    """(name, files, args, intended verdict)."""
    b, c = gates.BASE_HEAD, gates.CAND_HEAD
    both = ["--summary-md", "./summary.md", "--comment-md", "./comment.md"]
    context = {**gates.CONTEXT, "run_url": "https://github.com/example/agent/actions/runs/101/attempts/1",
               "receipt_url": "https://github.com/example/agent/actions/runs/101/attempts/1#artifacts"}

    def case(left, right, args=(), **more):
        return {BASE: left, CAND: right, "context.json": context, **more}, [*gates.RELEASE_ARGS, *args]

    same = [*gates.RELEASE_ARGS[:5], "--baseline-commit", c, *gates.RELEASE_ARGS[7:]]
    found = {name: (left, right) for name, left, right in compare_pairs(files)}
    for name, intent in (("worse", "blocked"), ("broken-cases-only", "blocked"), ("broken-cases-hidden", "pass"),
                         ("unclear", "pass"), ("not-worse", "pass"), ("better", "pass"),
                         ("better-with-broken-cases", "pass"), ("tolerance-holds", "pass"),
                         ("runs-disagree-within-tolerance", "blocked"), ("one-very-bad-run", "blocked"),
                         ("two-very-bad-runs", "blocked"), ("baseline-run-far-above", "pass"),
                         ("tolerance-hides-broken-cases", "pass"), ("tolerance-holds-a-real-drop", "pass"),
                         ("tolerance-passed", "blocked"), ("one-run-a-side", "blocked"), ("too-few-cases", "blocked"),
                         ("eight-cases-and-five-runs", "pass"), ("ten-flaky-cases", "blocked"),
                         ("run-guard-disagrees", "blocked"), ("work-bound-normal-form", "pass"),
                         ("cost-worse", "blocked"), ("cost-baseline-lower-bound-unknown", "blocked"),
                         ("interventions-worse", "blocked")):
        yield name, *case(*found[name], both), intent
    yield "unclear-blocks", *case(*found["unclear"], ["--on-unclear", "block"]), "blocked"
    every = ["--allow-unknown", "pass_rate,cost,interventions"]
    yield "too-few-runs-are-never-allowed", *case(*found["one-run-a-side"], every), "blocked"
    yield "too-few-cases-allowed", *case(*found["too-few-cases"], every), "pass"
    yield "too-few-cases-with-a-wider-floor", *case(*found["too-few-cases"], ["--min-detectable", "0.2"]), "pass"
    yield "run-guard-disagrees-cost-allowed", *case(*found["run-guard-disagrees"],
                                                    [*both, "--allow-unknown", "cost"]), "pass"
    # A run that passes little is also dear for each finished task, so the cost of these cannot be judged.
    for name in ("baseline-run-far-below", "two-baseline-runs-far-below", "baseline-run-far-below-after-a-failed-run"):
        yield name, *case(*found[name], [*both, "--allow-unknown", "cost"]), "pass"
    yield "cost-baseline-lower-bound-allowed", *case(*found["cost-baseline-lower-bound-unknown"],
                                                     [*both, "--allow-unknown", "cost"]), "pass"
    yield "earlier-verdicts", *case(*found["not-worse"], [*both, "--earlier-verdicts", "./earlier-verdicts.json"], **{
        "earlier-verdicts.json": [{"run_id": 99, "run_attempt": 1, "verdict": "blocked"},
                                  {"run_id": 99, "run_attempt": 2, "verdict": "pass"},
                                  {"run_id": 100, "run_attempt": 1, "verdict": "no_answer"}]}), "pass"
    branch = {key: value for key, value in context.items() if not key.startswith("baseline_")}
    yield "branch-baseline", *case(*found["unclear"], both, **{
        "context.json": {**branch, "baseline_branch": "main"}}), "pass"
    for name, intent in (("same-plan-later-runs-worse", "blocked"), ("same-plan-no-later-run", "blocked"),
                         ("same-plan-one-later-run", "blocked"), ("same-plan-forked", "blocked")):
        yield name, case(*found[name])[0], [*same, *both], intent
    worse = files.imports(WORSE[1], gates.ANCHOR_HEAD, tag="a")
    better = files.imports(WORSE[0], gates.ANCHOR_HEAD, tag="a")
    now = files.imports(WORSE[1], c, tag="c")
    yield "anchor-worse", *case(worse, now, ["--anchor", "./anchor.tallylock.json", "--anchor-commit",
                                             gates.ANCHOR_HEAD, "--anchor-ancestor", "--baseline-commit",
                                             gates.ANCHOR_HEAD, "--comment-md", "./comment.md"],
                                **{"anchor.tallylock.json": better}), "blocked"

    # Spec r3.6. As above, no older file changes.
    serial = files.builder.forge.serial
    for name, intent in (("added-cases", "pass"), ("added-cases-worse", "blocked"), ("case-gone", "blocked"),
                         ("added-cases-that-would-hide-a-drop", "blocked"), ("added-cases-that-cost-more", "pass")):
        yield name, *case(*found[name], both), intent
    sides, names = grown(QUIET, "11111")
    old = files.imports(sides[0], gates.ANCHOR_HEAD, tag="a", names=names["b_names"])
    before = files.imports([run[0] + "1" + run[1:] for run in sides[0]], b, names=names["c_names"])
    now = files.imports(sides[1], c, tag="c", names=names["c_names"])
    yield "anchor-with-fewer-cases", *case(before, now, [*both, "--anchor", "./anchor.tallylock.json", "--anchor-commit",
                                                         gates.ANCHOR_HEAD, "--anchor-ancestor"],
                                           **{"anchor.tallylock.json": old}), "pass"
    files.builder.forge.serial = serial

    # Plain scores.
    high = [(90, 100), (91, 100), (89, 100), (90, 100)]
    low = [(70, 100), (71, 100), (69, 100), (70, 100)]
    near = [(89, 100), (90, 100), (88, 100), (90, 100)]
    noisy = [(99, 100), (60, 100), (95, 100), (90, 100)]
    up = ["--score-direction", "higher"]
    setup = {"dataset": {"name": "golden.jsonl", "sha256": "d1" * 32}, "model": {"name": "small"}}

    def plain(left, right, args=(), *, b_=None, c_=None):
        known = {"setup": setup}
        return case(files.plain(left, b, **(known if b_ is None else b_)),
                    files.plain(right, c, **(known if c_ is None else c_)), args)

    yield "plain-higher-worse", *plain(high, low, [*up, *both]), "blocked"
    yield "plain-higher-not-worse", *plain(low, high, [*up, *both]), "pass"
    yield "plain-lower-worse", *plain(low, high, ["--score-direction", "lower"]), "blocked"
    yield "plain-lower-not-worse", *plain(high, low, ["--score-direction", "lower"]), "pass"
    yield "plain-unclear", *plain(high, near, [*up, *both]), "pass"
    yield "plain-too-uneven", *plain(high, noisy, [*up, *both]), "blocked"

    yield "plain-too-uneven-with-a-wider-floor", *plain(high, noisy, [*up, "--min-detectable", "0.3"]), "pass"
    yield "plain-within-tolerance", *plain(high, low, [*up, "--score-tolerance", "0.2"]), "pass"
    yield "plain-no-direction", *plain(high, low, both), "blocked"
    yield "plain-too-few-runs", *plain(high, low[:1], [*up, *both]), "blocked"
    yield "plain-unscored-runs", *plain(high, [*high[:3], None], up), "blocked"
    other = {"argv": ["python3", "eval.py", "--fast", "--seed", "{seed}"], "setup": setup}
    yield "plain-command-changed", *plain(high, high, up, c_=other), "blocked"
    yield "plain-command-changed-accepted", *plain(high, high, [*up, "--on-command-change", "accept"], c_=other), "pass"
    changed = {**setup, "dataset": {"name": "golden.jsonl", "sha256": "d2" * 32}}
    yield "plain-setup-changed", *plain(high, high, up, c_={"setup": changed}), "blocked"
    dropped = {"dataset": {"name": "golden.jsonl"}, "model": {"name": "small"}}
    yield "plain-setup-dropped", *plain(high, high, [*up, *both], c_={"setup": dropped}), "blocked"
    swapped = {**setup, "model": {"name": "large"}}
    yield "plain-model-changed", *plain(high, high, up, c_={"setup": swapped}), "pass"
    yield "plain-dataset-unknown", *plain(high, high, [*up, *both], b_={}), "pass"
    yield "plain-dataset-unknown-blocks", *plain(high, high, [*up, "--on-dataset-unknown", "block"], b_={}, c_={}), \
        "blocked"
    first = files.plain(high, gates.EARLIER_HEAD, outputs=True)

    def stored(direction, tolerance):
        report = {**gates.stored_gate("pass"), "format": "tallylock.release-gate.v2",
                  "policy": {"score_direction": direction, "score_tolerance": tolerance}}
        return {"store": (json.loads(first), {"100-1-release.json": report})}
    kept = [*up, "--score-tolerance", "0.02", "--store", "./store"]
    yield "plain-policy-kept", *case(files.plain(high, b, setup=setup), files.plain(high, c, setup=setup), kept,
                                     **stored("higher", "0.02")), "pass"
    yield "plain-policy-direction-changed", *case(files.plain(high, b, setup=setup), files.plain(high, c, setup=setup),
                                                  kept, **stored("lower", "0.02")), "pass"
    yield "plain-policy-tolerance-widened", *case(files.plain(high, b, setup=setup), files.plain(high, c, setup=setup),
                                                  kept, **stored("higher", "0.01")), "pass"
    locked = files.imports(QUIET[0], b)
    yield "lock-dropped", *case(locked, files.plain(high, c), up), "blocked"
    yield "lock-added", *case(files.plain(high, b), files.imports(QUIET[1], c, tag="c"), up), "blocked"
    plan = plain_plan(c, 6)
    yield "plain-same-plan-later-runs", case(files.plain(high[:3], c, manifest=plan),
                                             files.plain([*high[:3], *low[:3]], c, manifest=plan))[0], [*same, *up], \
        "blocked"

    # Case names from a file never reach Markdown as Markdown, a mention or a link.
    names = ["@org/team", "[x](http://e)", "a|b", "`tick`", "``", "<img src=x>", "#1", "https://example.com/x",
             "plain name", "x" * 128]
    sides = rows(*["1111/0000"] * len(names))
    yield "hostile-case-names", *case(files.imports(sides[0], b, names=names),
                                      files.imports(sides[1], c, tag="c", names=names), both), "blocked"
    yield "plain-one-huge-score", *plain([(90, 100)] * 3, [*[(80, 100)] * 4, (1000, 1)], [*up, *both]), "blocked"

    # Sentences that would be false without a look at the single cases, the failed attempts or the event (0.3.2).
    before, after = rows("11111/10000", "10000/11111", *["11111/11111"] * 18)
    yield "one-case-fell-and-another-rose", *case(files.imports(before, b), files.imports(after, c, tag="c"), both), "pass"
    before, after = rows(*["11111/11111"] * 8)
    yield "all-passed-beside-a-failed-run", *case(
        files.imports(before, b), files.imports(after, c, tag="c", extra=pairs.failed(1)), [*both, "--max-failed-runs", "1"]), "pass"
    for name, event in (("a-pull-request", "pull_request"), ("a-merge-queue", "merge_group"), ("the-base-branch", "push")):
        yield f"case-gone-{'on' if event == 'push' else 'in'}-{name}", *case(*found["case-gone"], both, **{
            "context.json": {**branch, "baseline_branch": "main", "event": event}}), "blocked"
    yield "all-passed-beside-a-failed-baseline-run", *case(
        files.imports(before, b, extra=pairs.failed(1)), files.imports(after, c, tag="c"), both), "pass"
    for name in ("case-without-a-result", "cases-without-a-result-among-others", "case-without-a-result-on-either-side"):
        yield name, *case(*found[name], both), "blocked"
    for name in ("case-without-a-result-hidden", "cases-without-a-result-before"):
        yield name, *case(*found[name], [*both, "--allow-unknown", "cost"]), "pass"
    for name, intent in (("errors-in-every-result", "blocked"), ("errors-among-others", "blocked"), ("errors-hidden", "pass"),
                         ("errors-and-no-result", "blocked"), ("a-broken-case-inside-the-tolerance", "blocked"),
                         ("the-only-case-that-passed", "blocked"),
                         ("few-errors", "pass"), ("better-with-cases-that-moved", "pass"), ("dataset-changed", "pass"),
                         ("dataset-changed-with-added-cases", "pass"), ("dataset-recorded-on-one-side", "pass")):
        yield name, *case(*found[name], both), intent
    yield "errors-in-half-of-the-baseline", *case(*found["errors-in-half-of-the-baseline"], [*both, "--allow-unknown", "cost"]), "blocked"
    for name in ("errors-in-almost-half-of-the-baseline", "errors-in-one-of-ten", "many-cases-that-moved", "little-can-get-worse",
                 "nothing-can-get-worse", "one-case-that-always-passed"):
        yield name, *case(*found[name], [*both, "--allow-unknown", "cost"]), "pass"
    # A run of the base branch is only recorded, and it would be the baseline of the next pull request.
    yield "errors-in-a-recorded-run", {CAND: found["errors-in-every-result"][1], "context.json": {**branch, "event": "push"}}, [
        "./candidate.tallylock.json", "--candidate-commit", c, "--record-only", "--context", "./context.json", *both], "blocked"
    before, after = rows(*["1e1e1/11111"] * 7, *["11111/11111"] * 7)
    yield "errors-in-the-anchor", *case(files.imports(after, b), files.imports(after, c, tag="c"), [
        *both, "--allow-unknown", "cost", "--anchor", "./anchor.tallylock.json", "--anchor-commit", gates.ANCHOR_HEAD, "--anchor-ancestor"],
        **{"anchor.tallylock.json": files.imports(before, gates.ANCHOR_HEAD, tag="a")}), "pass"
    old, new = ({"dataset": {"name": "promptfooconfig.yaml", "sha256": digest * 32}} for digest in ("d1", "d2"))
    yield "dataset-changed-since-the-anchor", *case(files.imports(after, b, setup=new), files.imports(after, c, tag="c", setup=new), [
        *both, "--anchor", "./anchor.tallylock.json", "--anchor-commit", gates.ANCHOR_HEAD, "--anchor-ancestor"],
        **{"anchor.tallylock.json": files.imports(after, gates.ANCHOR_HEAD, tag="a", setup=old)}), "pass"
    # What a pull request is compared with can be weeks old (0.3.6), or a version that is in no commit.
    pull = {"context.json": {**branch, "baseline_branch": "main", "event": "pull_request", "ledger_store": "not used by this check"}}
    for name, side, intent in (("worse-than-an-old-baseline", WORSE, "blocked"), ("an-old-baseline", QUIET, "pass")):
        yield name, *case(files.imports(side[0], b), files.imports(side[1], c, tag="c", signed="20261222120000Z"), both, **pull), intent
    yield "a-baseline-with-uncommitted-changes", case(
        files.imports(WORSE[0], c, diff=hashlib.sha256(b"diff --git a/prompt.txt b/prompt.txt\n").hexdigest()),
        files.imports(WORSE[1], c, tag="c"), **pull)[0], [*same, *both], "blocked"
    yield "a-failed-run", *case(files.imports(QUIET[0], b), files.imports(QUIET[1], c, tag="c", extra=pairs.failed(1)), both, **pull), "blocked"
    # DeepEval's own verdict and its metrics are on record with deepeval-test-run-v2.
    yield "another-threshold", *case(files.imports(BETTER[0], b, own=("0.7",)), files.imports(BETTER[1], c, tag="c", own=("0.5",)), both, **pull), "pass"
    sides = rows("00000/00000", *["11111/11111"] * 19)
    yield "a-rule-that-the-tool-does-not-share", *case(
        files.imports(sides[0], b, own=("0.5", (0,))), files.imports(sides[1], c, tag="c", own=("0.5", (0,))), both), "pass"
    yield "a-metric-that-cases-have-lost", *case(
        files.imports(BETTER[0], b, own=("0.7",)), files.imports(BETTER[1], c, tag="c", own=("0.7", (), 12)), both, **pull), "pass"
    yield "a-metric-that-decides-in-one-run-only", *case(files.imports(BETTER[0], b, own=("0.7",)), files.imports(
        BETTER[1], c, tag="c", own=[("0.7",), *[("0.7", (), 12)] * 4]), both, **pull), "pass"
    yield "metrics-that-are-not-on-record", *case(
        files.imports(BETTER[0], b, own=("0.7",)), files.imports(BETTER[1], c, tag="c", own=(None,)), both, **pull), "pass"
    # Many errors, another dataset file and an easier metric: all that can speak against an answer at once.
    sides, (old, new) = rows(*["11111/11111"] * 11, *["11111/eeeee"] * 3), ({"dataset": {"name": "test_support.py", "sha256": digest * 32}} for digest in ("d1", "d2"))
    yield "errors-another-dataset-file-and-another-threshold", *case(
        files.imports(sides[0], b, setup=old, own=("0.7",)), files.imports(sides[1], c, tag="c", setup=new, own=("0.5",)), both, **pull), "blocked"
    # In no single case does it decide in half of the runs or fewer.
    yield "a-metric-that-decides-in-three-of-five-runs", *case(files.imports(BETTER[0], b, own=("0.7",)), files.imports(
        BETTER[1], c, tag="c", own=[("0.7",)] * 3 + [("0.7", (), 16)] * 2), both, **pull), "pass"

    # Runs that gave no results (0.3.7). Without a baseline, the action gives an empty list of releases.
    first = {"releases.json": [], **pull}
    alone = ["./candidate.tallylock.json", "--releases", "./releases.json", "--candidate-commit", c, "--context", "./context.json", *both]
    record = [alone[0], *alone[3:5], "--record-only", *alone[5:]]
    push = {"context.json": {**branch, "event": "push", "ledger_store": "none"}}
    sixteen = rows(*["11111/11111"] * 15, "11110/10111")

    def dead(head, **more):
        return files.imports([], head, extra=lost(5, **more), tag="d")
    yield "no-results", *case(files.imports(sixteen[0], b), dead(c), both, **pull), "blocked"
    yield "no-results-and-nothing-to-compare-with", {CAND: dead(c), **first}, [*alone, "--max-failed-runs", "5"], "blocked"
    unwritten = files.imports([], c, extra=lost(5, exit=127, names=["results.jsonl"]), profile="cases-jsonl-v1")
    yield "no-results-in-a-recorded-run", {CAND: unwritten, **push}, record, "blocked"
    some = files.imports(sixteen[1][:2], c, tag="c", extra=lost(3))
    yield "two-of-five-runs-gave-results", *case(files.imports(sixteen[0], b), some, both, **pull), "blocked"
    yield "two-of-five-runs-and-nothing-to-compare-with", {CAND: some, **first}, [*alone, "--max-failed-runs", "3"], "blocked"
    yield "two-of-five-runs-in-a-recorded-run", {CAND: some, **push}, record, "recorded"
    yield "a-baseline-without-results", *case(dead(b), files.imports(sixteen[1], c, tag="c"), both), "blocked"
    old = files.imports(sixteen[0][:2], b, extra=[*lost(2), *lost(1, exit=137)])
    new = files.imports(sixteen[1][:1], c, tag="c", extra=[*lost(3), *lost(1, reason="import_malformed_json")])
    yield "too-few-results-on-both-sides", *case(old, new, both, **pull), "blocked"
    sides = rows(*["11111/eeeee"] * 9, *["11111/11eee"] * 3, *["11111/11111"] * 4)
    yield "most-results-are-errors", *case(files.imports(sides[0], b), files.imports(sides[1], c, tag="c"), both, **pull), "blocked"
    yield "most-results-of-the-baseline-are-errors", *case(files.imports(sides[1], b), files.imports(sides[0], c, tag="c"), both), "blocked"
    half = rows(*["11111/eemee"] * 12, *["11111/mmmmm"] * 4)[1]
    yield "errors-and-missing-results-only", {CAND: files.imports(half, c, tag="c", extra=lost(1)), **first}, alone, "blocked"
    # A tenth of the results and no more than half.
    yield "some-errors-in-a-recorded-run", {CAND: files.imports(rows(*["11111/11111"] * 13, *["11111/eeeee"] * 3)[1], c, tag="c"), **push}, record, "recorded"
    yield "no-task-finished", *case(*(files.imports(side, head, tag=tag) for side, head, tag in zip(rows(*["11111/00000"] * 16), (b, c), "bc")), both), "blocked"
    stopped = [{"exit": 1} for _ in range(5)]
    yield "plain-no-results", *plain(high, [], [*up, *both], c_={"setup": setup, "extra": stopped}), "blocked"
    yield "plain-no-scores", {CAND: files.plain([None] * 5, c, setup=setup), **first}, [*alone, *up], "blocked"
    # The first comment that anybody sees.
    yield "first-check", {CAND: files.imports(sixteen[1], c, tag="c"), **first}, alone, "pass"
    holes = rows(*["11111/11111"] * 13, "11111/1111e", "11111/1mm11", "11111/mm011")[1]
    yield "first-check-with-gaps", {CAND: files.imports(holes, c, tag="c", extra=lost(1)), **first}, [*alone, "--max-failed-runs", "1"], "pass"
    yield "first-check-with-too-few-runs", {CAND: files.imports(sixteen[1][:2], c, tag="c"), **first}, alone, "pass"
    yield "plain-first-check", {CAND: files.plain([(988, 1000)] * 5, c, setup=setup), **first}, [*alone, *up], "pass"
    # A run that was cut short, and runs that failed where that is allowed.
    cut = rows(*["11111/mmmmm"] * 14, "11111/11111", "11110/11011")
    yield "most-results-are-missing", *case(files.imports(cut[0], b), files.imports(cut[1], c, tag="c"), both, **pull), "blocked"
    yield "most-results-of-the-baseline-are-missing", *case(files.imports(cut[1], b), files.imports(cut[0], c, tag="c"), both, **pull), "blocked"
    yield "failed-runs-that-are-allowed", *case(files.imports(sixteen[0], b), files.imports(sixteen[1], c, tag="c", extra=lost(5)), [
        *both, "--max-failed-runs", "5"], **pull), "pass"

    def three(*cases, head=b, **more):
        """The release, the base branch and this version, from one text per case: '11111/00000/00000'."""
        then, main = rows(*(case.rpartition("/")[0] for case in cases))
        now = rows(*(case.partition("/")[2] for case in cases))[1]
        return {BASE: files.imports(main, head), CAND: files.imports(now, c, tag="c"),
                "anchor.tallylock.json": files.imports(then, gates.ANCHOR_HEAD, tag="a"),
                "context.json": {**pull["context.json"], "anchor_tag": "v1.0.1"}, **more}, [
                    *gates.RELEASE_ARGS, "--baseline-commit", head, "--anchor", "./anchor.tallylock.json", "--anchor-commit", gates.ANCHOR_HEAD,
                    "--anchor-ancestor", *both]
    # What was worse on the base branch before is no reason to stop this pull request (0.3.7).
    held = ["11111/11111/11111"] * 20 + ["11011/10111/11110", "11101/11111/10111", "11111/11111/11101", "11111/11011/11111"]
    yield "worse-than-the-release-as-the-base-branch-was", *three(*held, *["11111/00000/00000"] * 6), "pass"
    yield "better-and-still-worse-than-the-release", *three(*held, *["11111/00000/11111"] * 8, *["11111/00000/00000"] * 5), "pass"
    yield "a-slow-decline", *three(*["11111/11111/11111"] * 25, "11111/11011/11010", "11111/11110/10011", "11111/11110/01110", "11111/11111/01101",
                                   "11111/11111/01011"), "blocked"
    yield "worse-than-the-release-and-errors-on-the-base-branch", *three(*held, *["11111/eeeee/00000"] * 6), "blocked"
    # Two ledgers of one plan: the release and the base branch recorded the same commit, each for itself.
    yield "worse-than-the-release-on-the-same-commit", *three(*held, *["11111/00000/00000"] * 6, head=gates.ANCHOR_HEAD), "pass"
    # A changed lock that a person looked at: the line in the file accepts this one, and no other.
    fewer = files.imports(sixteen[1], c, tag="c", names=[f"case-{number:03d}" for number in range(2, 18)])
    for name, accept, verdict in (("one-lock-is-accepted", accepts(fewer), "pass"), ("another-lock-is-accepted", f"accept:{'0' * 64}", "blocked")):
        yield name, *case(files.imports(sixteen[0], b), fewer, [*both, "--on-lock-change", accept], **pull), verdict
    dropped = files.plain([(90, 100)] * 5, c, setup=setup)
    for name, accept, verdict in (("a-lock-that-is-gone", [], "blocked"), ("no-lock-is-accepted", ["--on-lock-change", "accept:none"], "pass")):
        yield name, *case(files.imports(sixteen[0], b), dropped, [*both, *up, *accept], **pull), verdict
    yield "another-lock-and-failed-runs", *case(
        files.imports(sixteen[0], b), files.imports(rows(*["11111/11111"] * 15)[1], c, tag="c", extra=lost(2)), both, **pull), "blocked"
    # An eval that grew faster than its lock.
    paths = {"context.json": {**pull["context.json"], "lock_path": "evals/lock.json", "import_path": ".deepeval/.latest_run_full.json"}}
    yield "cases-that-the-lock-does-not-have", *case(files.imports(sixteen[0], b), files.imports(sixteen[1], c, tag="c", unlocked=2), both, **paths), "pass"
    # What the comment names since 0.3.8: cases that are new in every run, cases that never passed, and the older release.
    yield "new-cases-in-every-run", *case(files.imports(sixteen[0], b), files.imports(sixteen[1], c, tag="c", unlocked=[2] * 5), both, **paths), "pass"
    stuck = rows(*["11111/11111"] * 14, "00000/00000", "0e000/00e00")
    yield "cases-that-never-passed", *case(files.imports(stuck[0], b), files.imports(stuck[1], c, tag="c"), both, **pull), "pass"
    yield "first-check-with-cases-that-never-passed", {CAND: files.imports(stuck[1], c, tag="c"), **first}, alone, "pass"
    crowd = rows(*["11111/11111"] * 20, *["00000/00000"] * 10, *["00000/eeeee"] * 2)
    yield "more-cases-that-never-passed-than-fit", *case(files.imports(crowd[0], b), files.imports(crowd[1], c, tag="c"), both, **pull), "pass"
    yield "a-drop-since-the-release-that-may-be-noise", *three(*["11111/11111/11111"] * 28, *["11111/11110/11110"] * 2), "pass"
    changed, args = three(*["11111/11111/11111"] * 16)
    changed["anchor.tallylock.json"] = files.imports(rows(*["11111/11111"] * 17)[0], gates.ANCHOR_HEAD, tag="a")
    yield "the-release-has-another-lock", changed, args, "blocked"


def expected_gate(report: dict) -> dict:
    out = {**gates.verdict(report), "compare": report["compare"]}
    out.update({key: report[key] for key in ("baseline_days_older", "never_passed", "new_lock") if key in report})
    for side in ("candidate", "baseline", "anchor"):  # Since 0.3.7, and only where they have something to say.
        out.update({f"{side}_{key}": report[side][key] for key in ("failures", "results") if key in (report[side] or {})})
    if main := (report["anchor"] or {}).get("baseline"):
        out["anchor_baseline"] = {key: value for key, value in main.items() if key != "compare"}
    out["reasons"] = [{key: item[key] for key in ("code", "severity", "claim", "detail", "cases", "parts", "accept", "new_lock", "new_cases") if key in item}
                      for item in report["reasons"]]
    return out


def _dump(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=1, ensure_ascii=True) + "\n")


def generate(out: Path = HERE) -> list[str]:
    for folder in FOLDERS:
        (out/folder).mkdir(parents=True, exist_ok=True)
        for old in (out/folder).iterdir():
            if old.is_dir():
                shutil.rmtree(old)
    written = []
    for name, value in rule_vectors().items():
        _dump(out/"noise"/f"{name}.json", value)
        written.append(name)
    with base.fixed_forge() as forge:
        files = Files(forge)
        for name, left, right in compare_pairs(files):
            folder = out/"compare-noise"/name
            folder.mkdir()
            (folder/BASE).write_bytes(left)
            (folder/CAND).write_bytes(right)
            _dump(folder/"expected.json", noisecompare.compare(left, right))
            written.append(name)
        root, wrong = out/"gate-noise", []
        (root/"roots").mkdir()
        (root/"roots"/"ROOTS").write_text("1\n")
        (root/"roots"/"1.der").write_bytes(forge.root)
        for name, made, args, intent in gate_cases(files):
            gates._write(root/name, made, args)
            scratch = root/".scratch"
            scratch.mkdir()
            report, summary = gates.run(root/name, scratch, "noise")
            comment = (scratch/"comment.md").read_bytes() if (scratch/"comment.md").exists() else None
            shutil.rmtree(scratch)
            if report.get("verdict") != intent:
                wrong.append(f"{name}: expected {intent}, got {report.get('verdict')}: {report.get('reasons', report)}")
                continue
            _dump(root/name/"expected.json", expected_gate(report))
            for text, data in (("expected-summary.md", summary), ("expected-comment.md", comment)):
                if data is not None:
                    (root/name/text).write_bytes(data)
            written.append(name)
    if wrong:
        raise SystemExit("\n".join(wrong))
    return written


if __name__ == "__main__":
    print(f"wrote {len(generate())} noise rule vectors")
