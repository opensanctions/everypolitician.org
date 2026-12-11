import pytest
import pytest_asyncio
from sqlalchemy.ext.asyncio import AsyncConnection

from cadre.authz import Authz
from cadre.exc import NotFound
from cadre.logic.account import create_account
from cadre.logic.operation import Operation
from cadre.logic.position import delete_position, get_position_by_key, write_position
from cadre.logic.position_page import list_pages, list_position_pages, write_page
from cadre.logic.territory import write_territory
from cadre.model import Account, AccountKind, Level, PageStatus
from cadre.shapes.common import RecordRef
from cadre.shapes.position import PositionWrite
from cadre.shapes.position_page import PositionPageWrite
from cadre.shapes.territory import TerritoryWrite


def page(url: str, **kwargs: object) -> PositionPageWrite:
    return PositionPageWrite.model_validate({"url": url, **kwargs})


@pytest_asyncio.fixture
async def positions(conn: AsyncConnection, op: Operation) -> None:
    data = TerritoryWrite(code="de", label="Germany", level=Level.national)
    await write_territory(conn, "rigour", "de", data, op)
    territory = RecordRef(namespace="rigour", key="de")
    for key in ("Q1", "Q2"):
        position = PositionWrite(label=key, territory=territory)
        await write_position(conn, "wikidata", key, position, op)


@pytest_asyncio.fixture
async def pages(
    conn: AsyncConnection,
    positions: None,
    op: Operation,
) -> None:
    for key, url, status in [
        ("Q1", "https://a.example", PageStatus.candidate),
        ("Q1", "https://b.example", PageStatus.attached),
        ("Q2", "https://a.example", PageStatus.broken),
        ("Q2", "https://c.example", PageStatus.candidate),
    ]:
        await write_page(conn, "wikidata", key, page(url, status=status), op)


@pytest.mark.asyncio
async def test_write_upserts_on_position_and_url_and_keeps_its_author(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    created, is_new = await write_page(
        conn, "wikidata", "Q1", page("https://a.example", method="search result"), op
    )
    assert is_new
    assert created.status == PageStatus.candidate
    assert created.position_id == (await get_position_by_key(conn, "wikidata", "Q1")).id
    attached, is_new = await write_page(
        conn, "wikidata", "Q1", page("https://a.example", status="attached"), op
    )
    assert not is_new
    assert attached.id == created.id
    assert attached.status == PageStatus.attached
    assert attached.method == "search result"
    assert created.author == attached.author == account.id
    other_account, _ = await create_account(
        conn, AccountKind.job, "other", None, ["admin"]
    )
    kept, _ = await write_page(
        conn,
        "wikidata",
        "Q1",
        page("https://a.example"),
        Operation(other_account, Authz(other_account), "test"),
    )
    assert kept.author == account.id
    reset, _ = await write_page(
        conn, "wikidata", "Q1", page("https://a.example", status=None), op
    )
    assert reset.status == PageStatus.candidate
    other, is_new = await write_page(
        conn, "wikidata", "Q2", page("https://a.example"), op
    )
    assert is_new and other.id != created.id


@pytest.mark.asyncio
async def test_page_changes_mark_the_position_changed(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    await conn.commit()
    before = (await get_position_by_key(conn, "wikidata", "Q1")).changed_at
    await write_page(conn, "wikidata", "Q1", page("https://a.example"), op)
    await conn.commit()
    added = (await get_position_by_key(conn, "wikidata", "Q1")).changed_at
    assert added > before
    await write_page(conn, "wikidata", "Q1", page("https://a.example"), op)
    await conn.commit()
    assert (await get_position_by_key(conn, "wikidata", "Q1")).changed_at == added
    await write_page(
        conn, "wikidata", "Q1", page("https://a.example", status="broken"), op
    )
    await conn.commit()
    assert (await get_position_by_key(conn, "wikidata", "Q1")).changed_at > added


@pytest.mark.asyncio
async def test_pages_belong_to_a_known_position(
    conn: AsyncConnection,
    positions: None,
    account: Account,
    op: Operation,
) -> None:
    with pytest.raises(NotFound):
        await write_page(conn, "wikidata", "Q999", page("https://a.example"), op)
    with pytest.raises(NotFound):
        await list_position_pages(conn, 999)


@pytest.mark.parametrize(
    ("statuses", "expected"),
    [
        (None, ["a", "b", "a", "c"]),
        ([PageStatus.candidate], ["a", "c"]),
        ([PageStatus.attached, PageStatus.broken], ["b", "a"]),
        ([PageStatus.rejected], []),
    ],
)
@pytest.mark.asyncio
async def test_queue_filters_by_status(
    conn: AsyncConnection,
    pages: None,
    statuses: list[PageStatus] | None,
    expected: list[str],
) -> None:
    results, total = await list_pages(conn, 10, 0, statuses)
    assert [p.url for p in results] == [f"https://{e}.example" for e in expected]
    assert total == len(expected)


@pytest.mark.asyncio
async def test_pages_go_with_their_position(
    conn: AsyncConnection, pages: None, op: Operation
) -> None:
    q1 = await get_position_by_key(conn, "wikidata", "Q1")
    q2 = await get_position_by_key(conn, "wikidata", "Q2")
    assert [p.url for p in await list_position_pages(conn, q1.id)] == [
        "https://a.example",
        "https://b.example",
    ]
    await delete_position(conn, q1.id, op)
    results, total = await list_pages(conn, 10, 0)
    assert total == 2
    assert {p.position_id for p in results} == {q2.id}
