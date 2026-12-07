# cadet

A Python client for [cadre](../README.md), the OpenSanctions API for politically
exposed person data. It knows the API's conventions once, so that jobs don't have to:
the base URL and bearer token, the error body, paging, and record references.

    pip install opensanctions-cadet

```python
from cadet import CadreClient, NotFound

with CadreClient() as client:
    de = client.get_territory("de")
    for rule in client.all_rules(regime="EU-AMLR"):
        print(rule.code, rule.levels)
    try:
        client.get_position_type("no.such.type")
    except NotFound as error:
        print(error.detail)
```

The server is `CADRE_API_URL` (the public one when unset) and the token
`CADRE_API_TOKEN`, the secret of a job account. Reads work without a token.

Territories, regimes, rules, body types and position types have read methods. Writes,
and everything else, are raw calls with paths relative to `/api/1`:

```python
response = client.patch(
    "territories/r/rigour/de-bw",
    {
        "label": "Baden-Württemberg",
        "level": "regional",
        "parent": client.ref("rigour", "de"),
    },
)
created = response.status_code == 201
for person in client.pages("persons"):
    ...
```

The client tracks the API as built and nothing older.

Development: `uv sync`, then `make check`.
