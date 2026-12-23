#!/usr/bin/env python3
"""The tables under "How many runs do I need?" in docs/METHODS.md: how often the noise rule says worse when the pass rate
really dropped. Simulated with the rule itself and with fixed seeds, so the same command gives the same tables.

    python tools/how_many_runs.py [--trials 1000] [--workers 6]
"""

import argparse
from fractions import Fraction
from multiprocessing import Pool
import random
from statistics import median

from tallylock import noise

SETS, RUNS, DROPS = (14, 40, 100, 400), (5, 10, 20, 50), (2, 5, 10)


def chances(cases: int, every: int = 5) -> list[float]:
    """How often each case passes: one in five is flaky and passes 50 to 90% of the time, the others always pass."""
    out, flaky = [1.0] * cases, range(0, cases, every) if every else ()
    for number, case in enumerate(flaky):
        out[case] = 0.5 + 0.4 * number / max(1, len(flaky) - 1)
    return out


def spread(rates: list[float], drop: float, every: int = 3) -> list[float]:
    """The same drop of the average, spread over every third case (every=1: over all of them)."""
    hit = range(0, len(rates), every)
    return [max(0.0, rate - drop * len(rates) / len(hit)) if case in hit else rate for case, rate in enumerate(rates)]


def broken(rates: list[float], count: int) -> list[float]:
    """So many cases that always passed now always fail."""
    gone = [case for case, rate in enumerate(rates) if rate == 1][:count]
    return [0.0 if case in gone else rate for case, rate in enumerate(rates)]


def draw(rng: random.Random, rates: list[float], runs: int) -> list[list[int]]:
    return [[int(rng.random() < rate) for rate in rates] for _ in range(runs)]


def found(job: tuple) -> float:
    """The share of the trials in which the answer is worse."""
    name, before, after, runs, trials = job
    rng, names, count = random.Random(name), [str(case) for case in range(len(before))], 0
    for _ in range(trials):
        count += noise.pass_rate(draw(rng, before, runs), draw(rng, after, runs), "0", names)["state"] == "worse"
    return count / trials


def limit(rates: list[float], runs: int) -> float:
    """What the check says it could have seen, half_width, in the middle one of 25 comparisons with nothing changed."""
    rng, names = random.Random(f"limit {len(rates)} {runs}"), [str(case) for case in range(len(rates))]
    return median(float(Fraction(noise.pass_rate(draw(rng, rates, runs), draw(rng, rates, runs), "0", names)["test"]["half_width"]))
                  for _ in range(25))


def broken_counts(cases: int) -> list[int]:
    """The same drops as whole cases, at least one."""
    return sorted({max(1, round(cases * drop / 100)) for drop in DROPS})


def jobs(trials: int):
    """(table, row, column) and the job for each cell."""
    for cases in SETS:
        rates = chances(cases)
        for runs in RUNS:
            for drop in DROPS:
                yield ("spread", (cases, drop), runs), (f"spread {cases} {drop} {runs}", rates, spread(rates, drop / 100), runs, trials)
            for count in broken_counts(cases):
                yield ("broken", (cases, count), runs), (f"broken {cases} {count} {runs}", rates, broken(rates, count), runs, trials)
        for name, every in (("none", 0), ("a fifth", 5), ("half", 2)):
            rates = chances(cases, every)
            for runs in (3, 5, 10, 20):
                number = limit(rates, runs)
                for part in (0, 0.5, 1, 1.5):
                    yield ("limit", (cases, name, runs), part), (
                        f"limit {cases} {name} {runs} {part}", rates, spread(rates, part * number, 1), runs, trials)


def rows(cells: dict, table: str, columns: tuple, label) -> list[str]:
    keys = list(dict.fromkeys(row for name, row, _ in cells if name == table))
    return [f"| {label(row)} | {' | '.join(f'{100 * cells[table, row, column]:.0f}%' for column in columns)} |" for row in keys]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--trials", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    todo = dict(jobs(args.trials))
    with Pool(args.workers) as pool:
        cells = dict(zip(todo, pool.map(found, todo.values(), chunksize=1)))
    heads = " | ".join(f"{runs} runs a side" for runs in RUNS)
    print(f"| Cases | Drop of the pass rate | {heads} |\n|---|---|{'---|' * len(RUNS)}")
    print("\n".join(rows(cells, "spread", RUNS, lambda row: f"{row[0]} | {row[1]} points")))
    print(f"\n| Cases | Cases that broke | {heads} |\n|---|---|{'---|' * len(RUNS)}")
    print("\n".join(rows(cells, "broken", RUNS, lambda row: f"{row[0]} | {row[1]}")))
    print("\n| Cases | Flaky ones | Runs a side | No drop | Half of the number | The number | One and a half times |\n|---|---|---|---|---|---|---|")
    print("\n".join(rows(cells, "limit", (0, 0.5, 1, 1.5), lambda row: " | ".join(map(str, row)))))


if __name__ == "__main__":
    main()
