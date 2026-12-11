"""Query parameters and route descriptions shared across the routers."""

from datetime import date
from typing import Annotated

from fastapi import Query

LimitQuery = Annotated[int, Query(ge=1, le=1000)]
OffsetQuery = Annotated[int, Query(ge=0)]
AsOfQuery = Annotated[
    date | None, Query(description="The day the answer is for; today when absent.")
]

MERGE_DESCRIPTION = (
    "Folds the resources holding the given records into the one with the lowest id "
    "and answers its detail read; records all on one resource are a no-op. Records, "
    "facts and the tenure ends that name them follow; the losers become tombstones "
    "that redirect a `GET` to the survivor. 409 when a rule keeps the resources "
    "distinct, 404 on a record nothing holds."
)
