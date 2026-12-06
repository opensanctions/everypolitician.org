"""Format rules for record namespaces and keys, the handles every write addresses.

Namespaces are uncontrolled, so only their shape is checked. Two namespaces are special:
`ep` keys are the application's own serial IDs and `wikidata` keys are QIDs.
"""

import re

from followthemoney.types import registry

from cadre.exc import InvalidWrite, Loc

NAMESPACE_EP = "ep"
NAMESPACE_RIGOUR = "rigour"
NAMESPACE_WIKIDATA = "wikidata"
NAMESPACE_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
QID_RE = re.compile(r"^Q[1-9][0-9]*$")
INTEGER_RE = re.compile(r"^[1-9][0-9]*$")


def validate_record_key(namespace: str, key: str, loc: Loc | None = None) -> None:
    """Raise `InvalidWrite` unless the namespace is a slug and the key fits it."""
    if NAMESPACE_RE.match(namespace) is None:
        raise InvalidWrite(f"Namespace is not a slug: {namespace!r}", loc=loc)
    if not registry.entity.validate(key):
        raise InvalidWrite(f"Key is not a valid identifier: {key!r}", loc=loc)
    if namespace == NAMESPACE_EP and INTEGER_RE.match(key) is None:
        raise InvalidWrite(f"Keys in the ep namespace are integers: {key!r}", loc=loc)
    if namespace == NAMESPACE_WIKIDATA and QID_RE.match(key) is None:
        raise InvalidWrite(f"Keys in the wikidata namespace are QIDs: {key!r}", loc=loc)
