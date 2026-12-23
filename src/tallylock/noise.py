"""The noise rule of 0.3 (docs/roadmap/V0.3_FLAGSHIP.md, Part 1 and 2.1): is a candidate worse, or is it run-to-run
noise? Pure functions over per-run results. They read no files, no ledger and no clock.

Everything that decides is an integer or a Fraction. A p value is only shown: the tail, rounded up to 4 places.
Every claim function takes the baseline runs first and the candidate runs second and returns one claim of
tallylock.claim-compare.v2 with all its evidence."""
from __future__ import annotations

from collections import Counter
from decimal import ROUND_CEILING, Context, Decimal, localcontext
from fractions import Fraction
from functools import cached_property
from math import ceil, comb, floor, lcm

from . import tally


FEWEST_RUNS = 3  # N-2
EXACT_BITS = 2**22  # N-4: the size of the exact convolution above which the normal form is used
SHOWN_CASES = 50
MIN_DETECTABLE = "0.10"  # N-8a
COST_SHARE = Fraction(1, 4)
SCORE_BITS = 2**13  # scores whose common denominator is longer have no mean that can be written down
# N-11: the budgets are constants, not options. Interventions spend theirs twice, on tests D and B, so the five tests
# of a locked comparison add up to 5%.
PASS_RATE, BROKEN, INTERVENTIONS, COST = "0.025", "0.01", "0.005", "0.005"
GUARD = "0.025"  # N-5
APART = "0.005"  # N-8c
SCORE = "0.05"
_Z = {"0.025": Fraction("1.959963984540054"), "0.005": Fraction("2.5758293035489004")}
_LEVELS = ("0.05", "0.025", "0.01", "0.005")
# One-sided Student t quantiles by degrees of freedom, in the order of _LEVELS (tests/vectors/make_t_table.py).
_T = {
    1: ("6.3137515", "12.7062047", "31.8205160", "63.6567412"),
    2: ("2.9199856", "4.3026527", "6.9645567", "9.9248432"),
    3: ("2.3533634", "3.1824463", "4.5407029", "5.8409093"),
    4: ("2.1318468", "2.7764451", "3.7469474", "4.6040949"),
    5: ("2.0150484", "2.5705818", "3.3649300", "4.0321430"),
    6: ("1.9431803", "2.4469119", "3.1426684", "3.7074280"),
    7: ("1.8945786", "2.3646243", "2.9979516", "3.4994833"),
    8: ("1.8595480", "2.3060041", "2.8964594", "3.3553873"),
    9: ("1.8331129", "2.2621572", "2.8214379", "3.2498355"),
    10: ("1.8124611", "2.2281389", "2.7637695", "3.1692727"),
    11: ("1.7958848", "2.2009852", "2.7180792", "3.1058065"),
    12: ("1.7822876", "2.1788128", "2.6809980", "3.0545396"),
    13: ("1.7709334", "2.1603687", "2.6503088", "3.0122758"),
    14: ("1.7613101", "2.1447867", "2.6244941", "2.9768427"),
    15: ("1.7530504", "2.1314495", "2.6024803", "2.9467129"),
    16: ("1.7458837", "2.1199053", "2.5834872", "2.9207816"),
    17: ("1.7396067", "2.1098156", "2.5669340", "2.8982305"),
    18: ("1.7340636", "2.1009220", "2.5523796", "2.8784405"),
    19: ("1.7291328", "2.0930241", "2.5394832", "2.8609346"),
    20: ("1.7247182", "2.0859634", "2.5279770", "2.8453397"),
    21: ("1.7207429", "2.0796138", "2.5176480", "2.8313596"),
    22: ("1.7171444", "2.0738731", "2.5083246", "2.8187561"),
    23: ("1.7138715", "2.0686576", "2.4998667", "2.8073357"),
    24: ("1.7108821", "2.0638986", "2.4921595", "2.7969395"),
    25: ("1.7081408", "2.0595386", "2.4851072", "2.7874358"),
    26: ("1.7056179", "2.0555294", "2.4786298", "2.7787145"),
    27: ("1.7032884", "2.0518305", "2.4726599", "2.7706830"),
    28: ("1.7011309", "2.0484071", "2.4671401", "2.7632625"),
    29: ("1.6991270", "2.0452296", "2.4620214", "2.7563859"),
    30: ("1.6972609", "2.0422725", "2.4572615", "2.7499957"),
    40: ("1.6838510", "2.0210754", "2.4232568", "2.7044593"),
    50: ("1.6759050", "2.0085591", "2.4032719", "2.6777933"),
    60: ("1.6706489", "2.0002978", "2.3901195", "2.6602830"),
    80: ("1.6641246", "1.9900634", "2.3738683", "2.6386906"),
    100: ("1.6602343", "1.9839715", "2.3642174", "2.6258905"),
    120: ("1.6576509", "1.9799304", "2.3578246", "2.6174211"),
}
_SHOWN = Context(prec=50)
_PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")
_MILLIONTH = Decimal("0.000001")


def t_quantile(level: str, df: int) -> tuple[int, Fraction]:
    """(row, value) of the table; between rows the next smaller df is used, which asks for more evidence."""
    row = max(row for row in _T if row <= df)
    return row, Fraction(_T[row][_LEVELS.index(level)])


def _odds(level: str) -> int:
    """A level as one in how many: 40 for 2.5%."""
    return int(1 / Fraction(level))


# Shown p values: rounded up to 4 places, so they never understate and never say zero.

def _places(parts: int) -> str:
    parts = min(max(parts, 1), 10**4)
    return f"{parts // 10**4}.{parts % 10**4:04d}"


def _share(tail: int, total: int) -> str:
    return _places(-(-tail * 10**4 // total))


def _shown(p: Decimal) -> str:
    return _places(int((p * 10**4).to_integral_value(rounding=ROUND_CEILING)))


def _decimal(value: Fraction) -> Decimal:
    return Decimal(value.numerator) / Decimal(value.denominator)


def _atan(x: Decimal) -> Decimal:
    halvings = 0
    while x > Decimal("0.01"):
        x, halvings = x / (1 + (1 + x * x).sqrt()), halvings + 1
    total, power, k = x, x, 1
    while abs(power) > Decimal("1e-48"):
        power, k = -power * x * x, k + 2
        total += power / k
    return total * 2**halvings


def _t_tail(square: Fraction, df: int) -> Decimal:
    """P(T >= t) for t >= 0 with t^2 = square: the finite sums of Abramowitz and Stegun 26.7.3 and 26.7.4."""
    cos2, sin = _decimal(df / (df + square)), _decimal(square / (df + square)).sqrt()
    odd = df % 2
    term = total = Decimal(1)
    for j in range(1, (df - 1) // 2 if odd else df // 2):
        term *= cos2 * (2 * j) / (2 * j + 1) if odd else cos2 * (2 * j - 1) / (2 * j)
        total += term
    if odd:
        cos = cos2.sqrt()
        return (1 - 2 * (_atan(sin / cos) + (sin * cos * total if df > 1 else 0)) / _PI) / 2
    return (1 - sin * total) / 2


# Test D of 1.3: each case's runs are exchangeable between the sides, given how many of them were good.

class _Table:
    """The informative cases of two sides: how many share each total m, and the candidate's good runs among them."""

    def __init__(self, base: list, cand: list, level: str) -> None:
        self.na, self.nb, self.level = len(base), len(cand), level
        self.n, self.ways = self.na + self.nb, comb(self.na + self.nb, self.nb)
        pairs = [(sum(a), sum(b)) for a, b in zip(zip(*base), zip(*cand))]
        informative = [(a + b, b) for a, b in pairs if 0 < a + b < self.n]
        self.groups, self.cases = Counter(m for m, _ in informative), len(informative)
        self.seen = sum(b for _, b in informative)
        self.low = sum(max(0, m - self.na) for m, _ in informative)
        self.expected = Fraction(self.nb * sum(m for m, _ in informative), self.n)
        self.variance = Fraction(self.na * self.nb * sum(m * (self.n - m) for m, _ in informative),
                                 self.n**2 * (self.n - 1))
        self.reach = sum(min(m, self.nb) for m, _ in informative)

    def exact(self) -> bool:
        """N-4: is the convolution small enough?"""
        return self.cases * self.ways.bit_length() * (self.reach + 1) <= EXACT_BITS

    @cached_property
    def deals(self) -> tuple[int, bytes]:
        """How many of the ways**cases deals give the candidate low, low + 1, ... good runs, as (width, digits).

        The convolution is one integer product: each count sits in a digit wide enough that it never carries."""
        width = ((self.ways**self.cases).bit_length() + 7) // 8
        product, span = 1, 0
        for m, count in sorted(self.groups.items()):
            first, last = max(0, m - self.na), min(m, self.nb)
            product *= sum(comb(m, y) * comb(self.n - m, self.nb - y) << 8 * width * (y - first)
                           for y in range(first, last + 1))**count
            span += (last - first) * count
        return width, product.to_bytes(width * (span + 1), "little")

    def tail(self, value: int) -> int:
        """The deals that give the candidate at most value good runs."""
        width, digits = self.deals
        return sum(int.from_bytes(digits[index * width:(index + 1) * width], "little")
                   for index in range(value - self.low + 1))

    def normal(self, value: int) -> bool:
        """The normal form with a continuity correction, in exact rationals."""
        excess = self.expected - value - Fraction(1, 2)
        return excess > 0 and excess * excess >= _Z[self.level]**2 * self.variance

    def test(self) -> tuple[str, str | None, bool]:
        """(method, shown p, significant) at the candidate's good runs."""
        if not self.exact():
            return "normal", None, self.normal(self.seen)
        tail, total = self.tail(self.seen), self.ways**self.cases
        return "exact", _share(tail, total), tail * _odds(self.level) <= total


def _millionths(parts: int) -> str:
    return f"{parts // 10**6}.{parts % 10**6:06d}"


def _half_width(table: _Table, cases: int, times: int = 1) -> str | None:
    """The smallest drop of the rate that test D calls more than chance, when it is spread as thin as it can be: one failed
    candidate run more in each of so many cases that passed everywhere. Such a case adds na/n to the excess and na*nb/n^2 to
    the variance. The same drop in few cases is seen earlier. None when not even a loss of every run would do. times: with
    so many times the runs on both sides. One more failed run never hides a drop, so halving finds the smallest."""
    na, nb, n = table.na, table.nb, table.n
    if min(na, nb) < FEWEST_RUNS:
        return None

    def seen(count):
        excess, spread = Fraction(count * na, n) - Fraction(1, 2), times * table.variance + Fraction(count * na * nb, n * n)
        return excess > 0 and excess * excess >= _Z[table.level]**2 * spread
    low, high = 1, times * nb * cases
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if seen(middle) else (middle + 1, high)
    return _millionths(-(-low * 10**6 // (times * nb * cases))) if seen(low) else None


def _sums(totals: list[int]) -> tuple[int, int, int]:
    return len(totals), sum(totals), sum(total * total for total in totals)


def _totals_agree(base: tuple[int, int, int], cand: tuple[int, int, int]) -> bool:
    """A pooled t test that the candidate's run totals are lower, from the runs, sum and sum of squares of each side.
    With no spread any lower mean agrees."""
    (na, left, left2), (nb, right, right2) = base, cand
    gap = Fraction(left, na) - Fraction(right, nb)
    squares = left2 - Fraction(left**2, na) + right2 - Fraction(right**2, nb)
    pooled = squares / (na + nb - 2) * (Fraction(1, na) + Fraction(1, nb))
    return gap > 0 and gap * gap >= t_quantile(GUARD, na + nb - 2)[1]**2 * pooled


def _without(sums: tuple[int, int, int], total: int) -> tuple[int, int, int]:
    return sums[0] - 1, sums[1] - total, sums[2] - total * total


def _guard_agrees(base: list[int], cand: list[int]) -> bool:
    """N-5: do the run totals, taken as single numbers, also say the candidate is lower? Up to half of the candidate's
    runs may be left out, the lowest first, so that a few very bad runs cannot hide a real drop by widening the
    spread."""
    left, right = _sums(base), _sums(cand)
    for lowest in sorted(cand)[:len(cand) // 2 + 1]:
        if _totals_agree(left, right):
            return True
        right = _without(right, lowest)
    return False


def run_guard(base: list[int], cand: list[int]) -> str:
    if min(len(base), len(cand)) < FEWEST_RUNS:
        return "not_possible"
    return "agrees" if _guard_agrees(base, cand) else "disagrees"


def drop_test(base: list, cand: list, level: str) -> dict:
    """Test D with its run guard. base and cand hold one list per run with 1 where the case was good, else 0."""
    table = _Table(base, cand, level)
    method, p, significant = table.test()
    return {"level": level, "p": p, "significant": significant, "method": method, "informative_cases": table.cases,
            "run_guard": run_guard([sum(run) for run in base], [sum(run) for run in cand]),
            "half_width": _half_width(table, len(base[0])), "half_width_4x": _half_width(table, len(base[0]), 4)}


# Test B of 1.3: cases that were good in every baseline run and in no candidate run.

def broken_test(eligible: int, count: int, ways: int, level: str) -> dict:
    """P(at least count of eligible), each with chance 1 / ways, in exact integers."""
    tail, total = 1, 10**4
    # By the union bound the tail is at most comb(eligible, count) / ways**count. At 1 in 10,000 or less it is shown
    # as 0.0001 whatever it is, so the sum is not needed.
    if count == 0 or comb(eligible, count) * total > ways**count:
        head = count <= eligible - count  # sum the shorter end: the two ends add up to ways**eligible
        first, last = (0, count) if head else (count, eligible + 1)
        term, part, total = comb(eligible, first) * (ways - 1)**(eligible - first), 0, ways**eligible
        for j in range(first, last):
            part += term
            term = term * (eligible - j) // ((j + 1) * (ways - 1))
        tail = total - part if head else part
    return {"level": level, "p": _share(tail, total), "significant": tail * _odds(level) <= total,
            "eligible": eligible, "count": count}


def would_notice(settled: int, cases: int, ways: int, level: str) -> int | None:
    """N-6a: the fewest broken cases, at most `cases`, that test B calls more than chance next to `settled` others with
    as many good runs. One more broken case never raises p, so halving finds the smallest."""
    def seen(count):
        return broken_test(settled + count, count, ways, level)["significant"]
    if not seen(cases):
        return None
    low, high = 1, cases
    while low < high:
        middle = (low + high) // 2
        low, high = (low, middle) if seen(middle) else (middle + 1, high)
    return low


def runs_needed(settled: int, most: int, level: str) -> int:
    """The smallest equal number of runs a side with which test B would notice `most` broken cases next to `settled`
    others."""
    runs = FEWEST_RUNS
    while would_notice(settled, most, comb(2 * runs, runs), level) is None:
        runs += 1
    return runs


def _broken(base: list, cand: list, level: str) -> tuple[dict, list[int]]:
    """Test B and the broken cases by index. With the sides swapped it finds the newly fixed cases."""
    na, nb = len(base), len(cand)
    pairs = [(sum(a), sum(b)) for a, b in zip(zip(*base), zip(*cand))]
    found = [index for index, pair in enumerate(pairs) if pair == (na, 0)]
    return broken_test(sum(a + b == na for a, b in pairs), len(found), comb(na + nb, nb), level), found


def _moved(base: list, cand: list, names: list[str], shown, way: int) -> dict:
    """The cases that were good in a smaller share of the runs (way 1) or in a larger one (-1), the largest move first,
    without the broken and the newly fixed ones. The counts are those of the claim: runs that passed, or runs that needed
    a human. For one case alone a move can be chance, so this says where to look and decides nothing."""
    na, nb = len(base), len(cand)
    pairs = [(sum(a), sum(b)) for a, b in zip(zip(*base), zip(*cand))]
    moves = [way * (now * na - was * nb) for was, now in pairs]
    found = sorted((index for index, pair in enumerate(pairs) if moves[index] < 0 and pair not in ((na, 0), (0, nb))),
                   key=lambda index: (moves[index], names[index].encode("utf-8")))
    return {"count": len(found), "left_out": max(0, len(found) - SHOWN_CASES),
            "cases": [{"case": names[index], "baseline": int(na * shown(Fraction(pairs[index][0], na))),
                       "candidate": int(nb * shown(Fraction(pairs[index][1], nb)))} for index in found[:SHOWN_CASES]]}


# N-8c: one very bad run of the baseline pulls its mean down and hides a real drop.

def _far_below(total: int, rest: tuple[int, int, int]) -> bool:
    """Is one run total below the others by more than their spread explains? Two runs have no spread worth the name."""
    runs, together, squares = rest
    if runs < FEWEST_RUNS:
        return True
    gap = Fraction(together, runs) - total
    variance = (squares - Fraction(together**2, runs)) / (runs - 1)
    return gap > 0 and gap * gap >= t_quantile(APART, runs - 1)[1]**2 * variance * (1 + Fraction(1, runs))


def _worse_than(rest: list, cand: list, tolerance: str, levels: tuple[str, str]) -> bool:
    """Would the candidate be worse next to these baseline runs? Two of them are enough here."""
    before, after = [sum(run) for run in rest], [sum(run) for run in cand]
    if Fraction(sum(before), len(rest)) - Fraction(sum(after), len(cand)) <= Fraction(tolerance) * len(cand[0]):
        return False
    return (_broken(rest, cand, levels[1])[0]["significant"]
            or _Table(rest, cand, levels[0]).test()[2] and _guard_agrees(before, after))


def _hiding_runs(base: list, cand: list, tolerance: str, levels: tuple[str, str]) -> list[int]:
    """The places, counted from 1, of the lowest baseline runs that stand apart from those above them and without which
    the candidate would be worse: as few as will do, or none. Equal totals stay in the order of the plan."""
    totals = [sum(run) for run in base]
    order, rest = sorted(range(len(base)), key=totals.__getitem__), _sums(totals)
    for count, place in enumerate(order[:len(base) // 2], 1):
        rest = _without(rest, totals[place])
        if not _far_below(totals[place], rest):
            continue
        others = [base[other] for other in order[count:]]
        if _Table(others, [base[place]], APART).test()[2] and _worse_than(others, cand, tolerance, levels):
            return sorted(other + 1 for other in order[:count])
    return []


def _named(found: list[int], names: list[str]) -> dict:
    """N-16: up to 50 case IDs in UTF-8 byte order and how many were left out."""
    cases = sorted((names[index] for index in found), key=lambda name: name.encode("utf-8"))
    return {"cases": cases[:SHOWN_CASES], "left_out": max(0, len(cases) - SHOWN_CASES)}


# One claim each. Rates, scores and costs are exact fractions written as text ("17/20", or "1" when whole).

def _agrees(test: dict) -> bool:
    """Test D is significant and its run guard agrees."""
    return test["significant"] and test["run_guard"] == "agrees"


def _head(base: list, cand: list, tolerance: str) -> dict:
    return {"state": "unknown", "reason": "too_few_runs", "better": False, "tolerance": tolerance,
            "runs": {"baseline": len(base), "candidate": len(cand)}}


def _pair(base, cand, **more) -> dict:
    return {name: value if value is None or isinstance(value, str) else str(value)
            for name, value in (("baseline", base), ("candidate", cand), *more.items())}


def _mean(values: list) -> Fraction | None:
    return tally.statistics(values)["mean"]


def _rates(side: list, cases: int) -> list[Fraction]:
    return [Fraction(sum(run), cases) for run in side]


def _verdict(few: bool, worse: bool, better: bool, weak: bool, beyond: bool) -> dict:
    """1.6 in order: too few runs, worse, better, too weak to say (N-8a), unclear, not worse."""
    if few or weak and not worse and not better:
        return {"state": "unknown", "reason": "too_few_runs"}
    return {"state": "worse" if worse else "unclear" if beyond else "not_worse", "reason": None, "better": better}


def fewest_lost(cases: int, tolerance: str, min_detectable: str) -> int:
    """N-8a: how many whole cases the loss is that the check must be able to notice."""
    return ceil(cases * max(Fraction(min_detectable), Fraction(tolerance)))


def _good_runs(base: list, cand: list, tolerance: str, names: list[str], min_detectable: str,
               levels: tuple[str, str], shown) -> dict:
    """1.3, 1.4 and 1.6: one list per run with 1 where the case was good. levels are those of tests D and B; shown
    turns a share of good cases into the rate of the claim."""
    cases, few = len(names), min(len(base), len(cand)) < FEWEST_RUNS
    before, after = _rates(base, cases), _rates(cand, cases)
    drop = _mean(before) - _mean(after) if base and cand else None
    out = {**_head(base, cand, tolerance), "causes": [], "cases": cases,
           "observed": _pair(shown(_mean(before)), shown(_mean(after)), worse_by=drop),
           "worst": _pair(shown(min(before, default=None)), shown(min(after, default=None))),
           "test": None, "broken": None, "fell": None, "rose": None, "fixed": None, "runs_disagree": None}
    if drop is None:
        return out
    test, (broken, lost), (fixed, gained) = (drop_test(base, cand, levels[0]), _broken(base, cand, levels[1]),
                                             _broken(cand, base, levels[1]))
    notice = would_notice(broken["eligible"] - broken["count"], cases, comb(len(base) + len(cand), len(cand)),
                          levels[1])
    beyond = drop > Fraction(tolerance)
    causes = [name for name, real in (("drop", _agrees(test)), ("broken_cases", broken["significant"]))
              if real and beyond and not few]
    better = not few and drop < 0 and (fixed["significant"] or _agrees(drop_test(cand, base, levels[0])))
    weak = notice is None or notice > fewest_lost(cases, tolerance, min_detectable)
    verdict = _verdict(few, bool(causes), better, weak, beyond)
    hiding = _hiding_runs(base, cand, tolerance, levels) if verdict["state"] in ("unclear", "not_worse") else []
    disagree = None
    if hiding:  # N-8c
        verdict, disagree = {"state": "unclear", "reason": None, "better": False}, {"side": "baseline", "runs": hiding}
    elif verdict["state"] == "unclear" and test["significant"]:  # N-8b
        disagree = {"side": "candidate", "runs": []}
    return {**out, **verdict, "causes": causes, "test": {**test, "would_notice": notice},
            "broken": {**broken, "steady": sum(map(all, zip(*base))), **_named(lost, names)},
            "fell": _moved(base, cand, names, shown, 1), "rose": _moved(base, cand, names, shown, -1),
            "fixed": {"count": len(gained), **_named(gained, names)},
            "runs_disagree": disagree}


def pass_rate(base: list, cand: list, tolerance: str, names: list[str], min_detectable: str = MIN_DETECTABLE) -> dict:
    """1.3: one list per run with 1 where the case passed; names are the case IDs in the same order."""
    return _good_runs(base, cand, tolerance, names, min_detectable, (PASS_RATE, BROKEN), lambda share: share)


def interventions(base: list, cand: list, tolerance: str, names: list[str],
                  min_detectable: str = MIN_DETECTABLE) -> dict:
    """1.4: one list per run with 1 where the case needed a human (or is missing), else 0."""
    left, right = ([[1 - flag for flag in run] for run in side] for side in (base, cand))
    return _good_runs(left, right, tolerance, names, min_detectable, (INTERVENTIONS, INTERVENTIONS),
                      lambda share: None if share is None else 1 - share)


def welch(low: list[Fraction], high: list[Fraction], level: str) -> tuple[dict, Fraction]:
    """One-sided Welch test that the mean of high is above the mean of low, and the square of its half width.

    Exact rationals; the degrees of freedom round down to a table row, as in compare.welch. When neither side varies,
    any higher mean is significant."""
    a, b = tally.statistics(low), tally.statistics(high)
    gap = b["mean"] - a["mean"]
    parts = [a["variance"] / a["n"], b["variance"] / b["n"]]
    variance = sum(parts)
    if variance == 0:
        return {"level": level, "p": None, "significant": gap > 0, "method": "welch", "df": None,
                "half_width": "0.000000"}, Fraction(0)
    df, t = t_quantile(level, floor(variance**2 / (parts[0]**2 / (a["n"] - 1) + parts[1]**2 / (b["n"] - 1))))
    square = t * t * variance
    with localcontext(_SHOWN):
        p = _t_tail(gap * gap / variance, df)
        half = _decimal(square).sqrt().quantize(_MILLIONTH, rounding=ROUND_CEILING)
        return {"level": level, "p": _shown(p if gap >= 0 else 1 - p), "significant": gap > 0 and gap * gap >= square,
                "method": "welch", "df": df, "half_width": format(half, "f")}, square


def cost(base: list, cand: list, tolerance: str) -> dict:
    """1.5: one (known USD, finished tasks, tasks with unknown cost) per run; tolerance is a share of the baseline.

    A run is usable when it finished a task and has no unknown cost. A candidate whose cost is a lower bound is judged
    on the known costs of every run that finished a task: worse stands, anything else is unknown. compared_runs counts
    the runs the test compares. reason is cost_unknown where unknown costs leave the claim unknown."""
    def headline(side):
        finished = sum(done for _, done, _ in side)
        return sum((total for total, _, _ in side), Fraction(0)) / finished if finished else None

    before, after = headline(base), headline(cand)
    least = {"baseline": before is not None and any(unknown for *_, unknown in base),
             "candidate": after is not None and any(unknown for *_, unknown in cand)}
    left = [Fraction(total) / done for total, done, unknown in base if done and not unknown]
    right = [Fraction(total) / done for total, done, unknown in cand if done and (least["candidate"] or not unknown)]
    worst = [None if not side else "unbounded" if any(not done for _, done, _ in side) else
             max(Fraction(total) / done for total, done, _ in side) for side in (base, cand)]
    out = {**_head(base, cand, tolerance), "compared_runs": {"baseline": len(left), "candidate": len(right)},
           "observed": _pair(before, after, worse_by=None if None in (before, after) else after - before),
           "at_least": least, "worst": _pair(*worst), "test": None}
    if min(len(left), len(right)) >= 2:
        out["test"], square = welch(left, right, COST)
    if min(len(base), len(cand)) < FEWEST_RUNS:
        return out
    if before is None or least["baseline"]:
        return {**out, "reason": "cost_unknown"}
    if after is None:
        return {**out, "state": "worse", "reason": None}
    few = min(len(left), len(right)) < FEWEST_RUNS
    beyond = after > before * (1 + Fraction(tolerance))
    worse = not few and beyond and out["test"]["significant"]
    if least["candidate"] and not worse and len(left) >= FEWEST_RUNS:
        return {**out, "reason": "cost_unknown"}
    better = not few and after < before and welch(right, left, COST)[0]["significant"]
    weak = not few and before > 0 and square > (max(COST_SHARE, Fraction(tolerance)) * before)**2
    return {**out, **_verdict(few, worse, better, weak, beyond)}


def score(base: list, cand: list, direction: str, tolerance: str, min_detectable: str = MIN_DETECTABLE) -> dict:
    """2.1: one score per run; direction says whether a higher or a lower score is better."""
    if lcm(*(value.denominator for value in (*base, *cand))).bit_length() > SCORE_BITS:
        return {"state": "not_comparable"}
    higher = direction == "higher"
    before, after = _mean(base), _mean(cand)
    fall = None if None in (before, after) else before - after if higher else after - before
    worst = min if higher else max
    out = {**_head(base, cand, tolerance), "direction": direction, "observed": _pair(before, after, worse_by=fall),
           "worst": _pair(worst(base, default=None), worst(cand, default=None)), "test": None}
    if min(len(base), len(cand)) < 2:
        return out
    low, high = (cand, base) if higher else (base, cand)
    (test, square), beyond = welch(low, high, SCORE), fall > Fraction(tolerance)
    out["test"] = {**test, "half_width_4x": _millionths(-(-int(Fraction(test["half_width"]) * 10**6) // 2))}
    few = min(len(base), len(cand)) < FEWEST_RUNS
    better = not few and fall < 0 and welch(high, low, SCORE)[0]["significant"]
    weak = square > max(Fraction(tolerance), Fraction(min_detectable) * max(abs(value) for value in base))**2
    return {**out, **_verdict(few, beyond and out["test"]["significant"], better, weak, beyond)}
