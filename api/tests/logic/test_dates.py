import pytest

from cadre.logic.dates import compatible, earliest, latest


@pytest.mark.parametrize(
    ("a", "b", "expected"),
    [
        (None, None, True),
        (None, "2021", True),
        ("2021", "2021", True),
        ("2021", "2021-12-08", True),
        ("2021-12", "2021-12-08", True),
        ("2021", "2018", False),
        ("2025", "2024-12", False),
        ("2025-05-06", "2025-05-07", False),
    ],
    ids=[
        "both missing",
        "one missing",
        "equal",
        "year",
        "month",
        "other year",
        "other month",
        "other day",
    ],
)
def test_dates_agree_when_the_coarser_is_a_prefix(
    a: str | None, b: str | None, expected: bool
) -> None:
    assert compatible(a, b) is expected
    assert compatible(b, a) is expected


@pytest.mark.parametrize(
    ("values", "first", "last"),
    [
        ([], None, None),
        (["2021"], "2021", "2021"),
        (["2021", "2021-12-08"], "2021-12-08", "2021-12-08"),
        (["2021", "2021-12-08", "2019-05"], "2019-05", "2021-12-08"),
        (["2021-12", "2021-12", "2020"], "2020", "2021-12"),
        (["2021-03", "2021-12-08"], "2021-03", "2021-12-08"),
    ],
    ids=["none", "one", "refined", "spread", "repeated", "unrelated precisions"],
)
def test_starts_take_the_earliest_and_ends_the_latest_most_precise_date(
    values: list[str], first: str | None, last: str | None
) -> None:
    assert earliest(values) == first
    assert latest(values) == last
