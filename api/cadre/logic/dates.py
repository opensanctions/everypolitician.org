"""Checks on partial ISO dates (2021, 2021-12, 2021-12-08) that the logic shares.

A partial date stands for every day it covers, so two values agree when one is
coarser than the other rather than only when they are equal. Comparisons against a
point in time belong to `rigour.dates`.
"""


def compatible(a: str | None, b: str | None) -> bool:
    """Tell whether two partial dates can describe the same day.

    A missing value contradicts nothing; otherwise the coarser value must be a prefix
    of the finer one, so 2021 agrees with 2021-12-08 and 2018 does not.
    """
    if a is None or b is None:
        return True
    return a.startswith(b) or b.startswith(a)
