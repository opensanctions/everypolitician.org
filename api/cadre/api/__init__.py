"""The versioned API router; each resource contributes one router module."""

from fastapi import APIRouter

from cadre.api import (
    account,
    body,
    fact,
    person,
    position,
    position_page,
    regime,
    tenure,
    territory,
    types,
)
from cadre.model import (
    body_table,
    person_table,
    position_table,
    tenure_table,
    territory_table,
)
from cadre.shapes.common import ERROR_RESPONSES

router = APIRouter(prefix="/api/1", responses=ERROR_RESPONSES)

# Where a resource of each record-addressed type is read by id, for redirects.
PREFIXES: dict[str, str] = {
    territory_table.name: router.prefix + territory.router.prefix,
    body_table.name: router.prefix + body.router.prefix,
    position_table.name: router.prefix + position.router.prefix,
    person_table.name: router.prefix + person.router.prefix,
    tenure_table.name: router.prefix + tenure.router.prefix,
}
router.include_router(territory.router)
router.include_router(body.router)
router.include_router(position.router)
router.include_router(position_page.router)
router.include_router(person.router)
router.include_router(tenure.router)
router.include_router(fact.router)
router.include_router(types.body_type_router)
router.include_router(types.position_type_router)
router.include_router(regime.regime_router)
router.include_router(regime.rule_router)
router.include_router(account.router)
router.include_router(account.me_router)
