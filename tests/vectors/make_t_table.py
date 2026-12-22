"""Write the one-sided Student t quantiles that src/tallylock/noise.py and src/tallylock/tally.py hold.

Run it in the worker: python tests/vectors/make_t_table.py
Method: for an integer number of degrees of freedom v and theta = atan(t / sqrt(v)), P(|T| <= t) is the finite sum of
Abramowitz and Stegun 26.7.3 (odd v) and 26.7.4 (even v). The sum is evaluated with 60 significant digits, t is found
by bisection to 10^-40, and the result is rounded to 7 decimals, half to even. No random numbers and no other library.
tests/test_noise.py checks that the printed table is the committed one, that the 0.025 column equals the table 0.2
shipped, and that a second method (numeric integration of the density) agrees with every entry.
"""
from __future__ import annotations

from decimal import Decimal, localcontext


ROWS = (*range(1, 31), 40, 50, 60, 80, 100, 120)
LEVELS = ("0.05", "0.025", "0.01", "0.005")
PI = Decimal("3.14159265358979323846264338327950288419716939937510582097494459230781640628620899")


def _atan(x: Decimal) -> Decimal:
    halvings = 0
    while x > Decimal("0.01"):
        x, halvings = x / (1 + (1 + x * x).sqrt()), halvings + 1
    total, power, k = x, x, 1
    while abs(power) > Decimal(10) ** -58:
        power, k = -power * x * x, k + 2
        total += power / k
    return total * 2**halvings


def central(t: Decimal, v: int) -> Decimal:
    """P(|T| <= t) for v degrees of freedom."""
    theta_tan = t / Decimal(v).sqrt()
    cos2 = 1 / (1 + theta_tan * theta_tan)
    sin, cos = theta_tan * cos2.sqrt(), cos2.sqrt()
    total = term = Decimal(1)
    if v % 2 == 0:
        for j in range(1, v // 2):
            term *= cos2 * (2 * j - 1) / (2 * j)
            total += term
        return sin * total
    if v == 1:
        return 2 * _atan(theta_tan) / PI
    for j in range(1, (v - 1) // 2):
        term *= cos2 * (2 * j) / (2 * j + 1)
        total += term
    return 2 * (_atan(theta_tan) + sin * cos * total) / PI


def quantile(level: str, v: int) -> str:
    """The t whose upper tail is level, as text with 7 decimals."""
    wanted = 1 - 2 * Decimal(level)
    low, high = Decimal(0), Decimal(1000)
    while high - low > Decimal(10) ** -40:
        middle = (low + high) / 2
        low, high = (middle, high) if central(middle, v) < wanted else (low, middle)
    return str(low.quantize(Decimal("0.0000001")))


def table() -> dict[int, tuple[str, ...]]:
    with localcontext() as context:
        context.prec = 60
        return {row: tuple(quantile(level, row) for level in LEVELS) for row in ROWS}


if __name__ == "__main__":
    print(f"# df: {', '.join(LEVELS)}")
    for row, values in table().items():
        print(f"{row}: {values!r},".replace("'", '"'))
