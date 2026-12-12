from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from cadet import shapes
from tests.conftest import SAMPLES


@pytest.mark.parametrize("name", sorted(SAMPLES))
def test_each_shape_reads_its_payload_and_refuses_unknown_fields(name: str) -> None:
    shape: type[BaseModel] = getattr(shapes, name)
    sample: dict[str, Any] = SAMPLES[name]
    read = shape.model_validate(sample)
    assert read.model_dump(mode="json") == sample
    with pytest.raises(ValidationError):
        shape.model_validate({**sample, "surprise": 1})
