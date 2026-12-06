"""The versioned API router; each resource contributes one router module."""

from fastapi import APIRouter

from cadre.api import territory
from cadre.shapes.common import ERROR_RESPONSES

router = APIRouter(prefix="/api/v1", responses=ERROR_RESPONSES)
router.include_router(territory.router)
