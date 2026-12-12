import pytest

from cadre.exc import InvalidWrite
from cadre.keys import validate_record_key


@pytest.mark.parametrize(
    ("namespace", "key", "valid"),
    [
        ("rigour", "de-bw", True),
        ("zavod-eu-fsf", "eu-fsf-123", True),
        ("wikidata", "Q985", True),
        ("ep", "123", True),
        ("geonames", "2950159", True),
        ("Rigour", "de", False),
        ("rigour_", "de", False),
        ("rig our", "de", False),
        ("rigour", "de bw", False),
        ("rigour", "-de", False),
        ("rigour", "", False),
        ("wikidata", "985", False),
        ("wikidata", "Q0", False),
        ("ep", "abc", False),
        ("ep", "0", False),
    ],
)
def test_namespace_and_key_formats(namespace: str, key: str, valid: bool) -> None:
    if valid:
        validate_record_key(namespace, key)
    else:
        with pytest.raises(InvalidWrite):
            validate_record_key(namespace, key)
