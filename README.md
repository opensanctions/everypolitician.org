# EveryPolitician

EveryPolitician is an open database of political office-holders: the territories of the
world, the bodies and positions in them, the people who hold those positions and when,
and the regulatory regimes that decide which positions make someone a politically
exposed person (PEP).

Office-holding is documented across thousands of small, scattered sources: parliament
sites, gazettes, government directories, annual reports. EveryPolitician gathers it with
automated scripts that write through one API. The API enforces the integrity rules of
the model and keeps every fact attributed to the source it came from.

[everypolitician.org](https://everypolitician.org/) is the public face of the database.
[OpenSanctions](https://www.opensanctions.org/) ingests a regular export of it, the
`everypolitician` dataset, into its PEP data.

## Repository

- [`api/`](api/README.md) — cadre, the API and system of record. Its design is in
  `api/docs/`.
- [`site/`](site/README.md) — everypolitician.org, a Next.js site that presents the data
  and hosts the admin pages for editing it.
- [`cadet/`](cadet/README.md) — the Python client for the API.
- [`jobs/`](jobs/) — the processes that write data in, with the reference data
  (position types, regimes and their rules) in `jobs/data/`.

EveryPolitician is a project of OpenSanctions, released under the MIT licence.
