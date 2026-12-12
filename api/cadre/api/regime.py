from typing import Annotated

from fastapi import APIRouter, Query, Response, status

from cadre.api.audit import add_coded_history_route
from cadre.api.params import NOTE, LimitQuery, OffsetQuery, OperationDep
from cadre.authz import Action, Resource, requires
from cadre.db import ConnDep
from cadre.logic import regime as logic
from cadre.logic.operation import commit
from cadre.model import Regime, regime_table, rule_table
from cadre.shapes.common import Page
from cadre.shapes.regime import RegimeWrite, RuleRead, RuleWrite

REGIME_READ = requires(Resource.regime, Action.read)
REGIME_WRITE = requires(Resource.regime, Action.write)
RULE_READ = requires(Resource.rule, Action.read)
RULE_WRITE = requires(Resource.rule, Action.write)

regime_router = APIRouter(prefix="/regimes", tags=["Regimes"])
rule_router = APIRouter(prefix="/rules", tags=["Rules"])


@regime_router.get("", summary="List regimes", dependencies=[REGIME_READ])
async def list_regimes(
    conn: ConnDep, limit: LimitQuery = 100, offset: OffsetQuery = 0
) -> Page[Regime]:
    results, total = await logic.list_regimes(conn, limit, offset)
    return Page(results=results, total=total, limit=limit, offset=offset)


@regime_router.get("/{code}", summary="Get a regime", dependencies=[REGIME_READ])
async def get_regime(conn: ConnDep, code: str) -> Regime:
    return await logic.get_regime(conn, code)


@regime_router.patch(
    "/{code}",
    summary="Create or update a regime",
    responses={status.HTTP_201_CREATED: {"model": Regime}},
    dependencies=[REGIME_WRITE],
)
async def write_regime(
    conn: ConnDep, op: OperationDep, code: str, data: RegimeWrite, response: Response
) -> Regime:
    regime, created = await logic.write_regime(conn, code, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return regime


@regime_router.delete(
    "/{code}",
    summary="Delete a regime",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[REGIME_WRITE, NOTE],
)
async def delete_regime(conn: ConnDep, op: OperationDep, code: str) -> None:
    await logic.delete_regime(conn, code, op)
    await commit(conn, op)


@rule_router.get("", summary="List rules", dependencies=[RULE_READ])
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


@rule_router.get("/{code}", summary="Get a rule", dependencies=[RULE_READ])
async def get_rule(conn: ConnDep, code: str) -> RuleRead:
    return await logic.read_rule(conn, await logic.get_rule(conn, code))


@rule_router.patch(
    "/{code}",
    summary="Create or update a rule and its position types",
    responses={status.HTTP_201_CREATED: {"model": RuleRead}},
    dependencies=[RULE_WRITE],
)
async def write_rule(
    conn: ConnDep, op: OperationDep, code: str, data: RuleWrite, response: Response
) -> RuleRead:
    """`position_types`, when given, replaces the rule's links as a whole; left out,
    the links stay. A position type named twice is 400."""
    rule, created = await logic.write_rule(conn, code, data, op)
    await commit(conn, op)
    if created:
        response.status_code = status.HTTP_201_CREATED
    return await logic.read_rule(conn, rule)


@rule_router.delete(
    "/{code}",
    summary="Delete a rule",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[RULE_WRITE, NOTE],
)
async def delete_rule(conn: ConnDep, op: OperationDep, code: str) -> None:
    await logic.delete_rule(conn, code, op)
    await commit(conn, op)


add_coded_history_route(regime_router, regime_table)
add_coded_history_route(rule_router, rule_table)
