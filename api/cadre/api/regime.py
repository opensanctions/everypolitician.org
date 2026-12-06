from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from cadre.api.params import LimitQuery, OffsetQuery
from cadre.db import ConnDep
from cadre.logic import regime as logic
from cadre.model import Regime
from cadre.shapes.common import Page
from cadre.shapes.regime import RegimeWrite, RuleRead, RuleWrite

regime_router = APIRouter(prefix="/regimes", tags=["Regimes"])
rule_router = APIRouter(prefix="/rules", tags=["Rules"])


@regime_router.get("", summary="List regimes")
async def list_regimes(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[Regime]:
    results, total = await logic.list_regimes(conn, limit, offset)
    return Page(results=results, total=total, limit=limit, offset=offset)


@regime_router.get("/{code}", summary="Get a regime")
async def get_regime(conn: ConnDep, code: str) -> Regime:
    return await logic.get_regime(conn, code)


@regime_router.patch(
    "/{code}",
    summary="Create or update a regime",
    responses={status.HTTP_201_CREATED: {"model": Regime}},
)
async def write_regime(
    conn: ConnDep, code: str, data: RegimeWrite, response: Response
) -> Regime:
    regime, created = await logic.write_regime(conn, code, data)
    await conn.commit()
    if created:
        response.status_code = status.HTTP_201_CREATED
    return regime


@regime_router.delete(
    "/{code}", summary="Delete a regime", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_regime(conn: ConnDep, code: str) -> None:
    await logic.delete_regime(conn, code)
    await conn.commit()


@rule_router.get("", summary="List rules")
async def list_rules(
    conn: ConnDep,
    limit: LimitQuery = 100,
    offset: OffsetQuery = 0,
    regime: Annotated[
        list[str] | None, Query(description="Rules of any of these")
    ] = None,
) -> Page[RuleRead]:
    rules, total = await logic.list_rules(conn, limit, offset, regimes=regime)
    results = await logic.read_rules(conn, rules)
    return Page(results=results, total=total, limit=limit, offset=offset)


@rule_router.get("/{code}", summary="Get a rule")
async def get_rule(conn: ConnDep, code: str) -> RuleRead:
    return await logic.read_rule(conn, await logic.get_rule(conn, code))


@rule_router.patch(
    "/{code}",
    summary="Create or update a rule and its position types",
    responses={status.HTTP_201_CREATED: {"model": RuleRead}},
)
async def write_rule(
    conn: ConnDep, code: str, data: RuleWrite, response: Response
) -> RuleRead:
    rule, created = await logic.write_rule(conn, code, data)
    await conn.commit()
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_rule(conn, rule)


@rule_router.delete(
    "/{code}", summary="Delete a rule", status_code=status.HTTP_204_NO_CONTENT
)
async def delete_rule(conn: ConnDep, code: str) -> None:
    await logic.delete_rule(conn, code)
    await conn.commit()
