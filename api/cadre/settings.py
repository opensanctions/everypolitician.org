"""Application settings, each read once from the environment with a `CADRE_` prefix."""

from datetime import timedelta

from rigour.env import env_bool, env_int, env_str

DATABASE_URL = env_str("CADRE_DATABASE_URL", "postgresql+asyncpg://localhost/cadre")
DEBUG = env_bool("CADRE_DEBUG", False)
LOG_JSON = env_bool("CADRE_LOG_JSON", False)
LOG_LEVEL = env_str("CADRE_LOG_LEVEL", "INFO")
HOST = env_str("CADRE_HOST", "0.0.0.0")
PORT = env_int("CADRE_PORT", 8000)
# The IAP audiences whose assertions sign users in, comma-separated: one per site
# backend (`/projects/<number>/global/backendServices/<id>`). With none set, every
# assertion is refused.
IAP_AUDIENCES = [
    a.strip() for a in env_str("CADRE_IAP_AUDIENCES", "").split(",") if a.strip()
]
# How long a lapsed person keeps their facts before the sweep slims them: six months.
LAPSE_GRACE = timedelta(days=183)

TITLE = "cadre"
DESCRIPTION = """An API for politically exposed person data: the positions that make a
person exposed, the bodies they sit in, the people who hold them, and the regimes that
say which positions count. Jobs write through this API; it enforces the integrity rules.

The conventions every resource follows:

**Addressing.** Everything sits under `/api/1`. Territories, bodies, positions, persons
and tenures carry integer ids (`/territories/12`) and are also addressed by any of
their records, an external identifier in a namespace: `/territories/r/wikidata/Q183`.
On creation a resource gets an `ep` record holding its own id, so `/r/ep/12` and `/12`
are the same thing. Body types, position types, regimes and rules carry no records;
their code is the only address (`/rules/EU-AMLR-EXECUTIVE`).

**Writes.** A write is `PATCH` by record key or by code: a key nothing holds creates
the resource and answers 201, otherwise the holder is updated and the answer is 200. A
write changes only the fields it gives, as in JSON Merge Patch: a field left out keeps
its stored value, a field sent as null goes back to what a create would give it. A
create needs every required field and no write may null one; either is 400 on the
field. References to other resources in a body are records, never ids. `same_as`
attaches further records to the resource written, merging the resources that already
hold them; a merge a rule refuses rejects the write whole. A write commits once, after
every check ran, so a failure leaves nothing behind. `DELETE` frees the resource's keys
and is refused while any row still refers to it.

**Facts.** Territories, bodies, positions, persons and tenures carry facts, per-value
statements by FollowTheMoney property with their own source and rank. A write sends them
inline in a `facts` block, which only ever adds; the response, like every single read,
embeds all of the resource's live facts, which lists never do. Retiring is separate:
`DELETE` on a record's facts, `DELETE /facts/{id}` on one, or `POST /facts/_delete`
for a batch that retires all or nothing. A job that owns some facts prunes by diffing:
it writes what it has, reads the facts in the response, and retires those of its own
it did not send.

**Merges.** `POST /<resource>/_merge` with at least two records folds the resources
holding them into the one with the lowest id; records, facts and the tenure ends that
name them follow. A rule that keeps resources distinct refuses with 409. The losers
become tombstones: a `GET` on one redirects to the survivor, any other call by that id
is 409, and calls by record key never reach one since its records moved.

**Reads.** Every read includes the resource's `records`. `updated_at` moves on every
write, `changed_at` only when a value, a record or a fact actually changed. Lists take
`limit` (1 to 1000, default 100) and `offset` and answer `results`, `total`, `limit`,
`offset` in id order. A list filter can repeat: values of one parameter are
alternatives, different parameters must all hold; a value nothing holds is an empty
page, not 404.

**Errors.** Every non-2xx response has one body: `detail`, one sentence, and
`errors`, a list of `{loc, msg, type}` naming the fields concerned. 400 is a request
the API will not apply, malformed or breaking an integrity rule; 401 a call that needs
an account and has no valid bearer token; 403 a call the account's roles do not
permit; 404 an address nothing matches, a reference in a body included; 409 a refused
merge or a call by the id of a merged-away resource.

**Authentication.** Every call needs an account. A job sends `Authorization: Bearer`
with its secret (`cadre_…`); a user signs in through Google IAP on an EveryPolitician
site, which forwards the `x-goog-iap-jwt-assertion` header. A call sends one or the
other, never both. The account's roles decide what it may read and write."""
