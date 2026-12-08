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

## Conventions

- **Addressing.** Paths are relative to `/api/1`. A record-addressed resource is
  reached by id or by any of its records, `persons/r/wikidata/Q7747`; a reference
  resource by code alone, `rules/EU-AMLR-EXECUTIVE`. References inside a body are
  records, made with `client.ref(namespace, key)`, never ids: the API resolves them to
  whatever resource holds the record now, so they survive merges.
- **Writes.** `client.write(resource, ref, body)` and `client.patch(path, body)`
  create (201) or update (200) and change only the fields given; a field sent as null
  goes back to its default, and a required field can never be nulled. `same_as` in a
  body attaches further records, merging the resources that hold them. A write either
  applies whole or raises; nothing is half-written.
- **Facts.** A `facts` block in a write adds facts to the record in the path, by
  FollowTheMoney property, and only ever adds. The response embeds every live fact of
  the resource, which lets a job prune what its source dropped:

  ```python
  response = client.write("territories", ref, {"facts": sent})
  stale = [
      fact["id"]
      for prop, facts in response.json()["facts"].items()
      for fact in facts
      if fact["author"] == me and not was_sent(sent, prop, fact)
  ]
  client.post("facts/_delete", {"ids": stale})
  ```

  `DELETE persons/r/{ns}/{key}/facts` retires every fact of one record; the batch call
  retires all or nothing.
- **Merges.** `client.post(f"{resource}/_merge", {"records": [ref, ref]})` folds the
  resources into the one with the lowest id. The losers redirect a `GET` to the
  survivor and answer `Conflict` to anything else by id; calls by record key never
  reach them.
- **Deletes.** `client.delete(path)` frees the keys for reuse and raises
  `InvalidWrite` while anything still refers to the resource.
- **Reads.** `client.pages(path, params=...)` walks a listing in id order; lists carry
  columns and records, never facts. A filter may repeat, its values being
  alternatives, and a value nothing holds yields nothing. `updated_at` moves on every
  write, `changed_at` only when something changed.
- **Errors.** Every non-2xx answer raises `CadreError` with the API's `detail` and
  field `errors`; `InvalidWrite` (400), `Unauthorized` (401), `Forbidden` (403),
  `NotFound` (404) and `Conflict` (409) are the ones worth catching.

The full conventions are in the API's own description at `/docs`.

The client tracks the API as built and nothing older.

Development: `uv sync`, then `make check`.
