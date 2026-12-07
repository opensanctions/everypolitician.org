"""Checks on partial ISO dates (2021, 2021-12, 2021-12-08) that the logic shares.

A partial date stands for every day it covers, so two values agree when one is
coarser than the other rather than only when they are equal. Comparisons against a
point in time come from `rigour.dates`.
"""

from collections.abc import Iterable

from rigour.dates import prefix_interval


def compatible(a: str | None, b: str | None) -> bool:
    """Tell whether two partial dates can describe the same day.

    A missing value contradicts nothing; otherwise the coarser value must be a prefix
    of the finer one, so 2021 agrees with 2021-12-08 and 2018 does not.
    """
    if a is None or b is None:
        return True
    return a.startswith(b) or b.startswith(a)


def most_precise(values: Iterable[str]) -> list[str]:
    """Drop every partial date that a finer one refines, so 2021 goes beside 2021-12.

    What is left are the values no other value says more about, deduplicated and
    sorted.
    """
    unique = set(values)
    return sorted(
        v for v in unique if not any(o != v and o.startswith(v) for o in unique)
    )


def earliest(values: Iterable[str]) -> str | None:
    """Pick the earliest of the most precise dates, for a start.

    2019-05 beside 2021 and 2021-12-08 is earliest; 2021 alone loses to 2021-12-08.
    """
    refined = most_precise(values)
    if not refined:
        return None
    return min(refined, key=lambda v: (prefix_interval(v).start, v))


def latest(values: Iterable[str]) -> str | None:
    """Pick the latest of the most precise dates, for an end."""
    refined = most_precise(values)
    if not refined:
        return None
    return max(refined, key=lambda v: (prefix_interval(v).end, v))


def same_month(a: str | None, b: str | None) -> bool:
    """Tell whether two partial dates name one month, each at least that precise.

    For deciding unasked that two dates are one event: 2021-12 agrees with 2021-12-08,
    while 2021 agrees with nothing, since a year names no month.
    """
    if a is None or b is None or len(a) < 7 or len(b) < 7:
        return False
    return a[:7] == b[:7]
