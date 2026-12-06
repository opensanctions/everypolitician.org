"""The versioned API router; each resource contributes one router module."""

from fastapi import APIRouter

from cadre.api import (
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
from cadre.shapes.common import ERROR_RESPONSES

router = APIRouter(prefix="/api/1", responses=ERROR_RESPONSES)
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
