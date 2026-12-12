# cadre

A stand-alone API for politically exposed person data, named for the cadres who fill
positions. The code is layered: `cadre/api` (routers) calls `cadre/logic` (plain
functions, where the integrity rules live) over `cadre/model` (SQLAlchemy Core tables),
with `cadre/shapes` for the pydantic wire models. `docs/` holds the design documents.
Jobs live outside this directory, in `../jobs/`, and use only the API, through the
`cadet` client in `../cadet/`; `../jobs/data/` holds the reference data (position and
body types, regimes and their rules) that `regime_data` loads.

## Planning

The documents in `docs/` are written in conversation. The conventions that have worked:

- **Docs summarise what is built and specify what is not.** Mechanics of built
  behaviour live in the code, its docstrings and the OpenAPI document; a document
  keeps the decisions and the why. Unbuilt work stays specified until it is built.
- **Document inputs, do not fill gaps.** The agent's job is to write down what the user
  has decided and to find the gaps. Design decisions are the user's. Where something is
  undecided, it goes under "Open" as a question, not under the rules as a guess.
- **Short documents, agreed content.** Each document covers what is settled and what is
  open. Completeness is a trap: no section exists to be complete, no column in a model
  exists in anticipation of a need.
- **Rules and Open.** A document states the decided points as rules and lists the open
  questions, grouped by theme, as its last section. When a question is answered it moves
  up as a rule and leaves the list. The list is reworked after every round, not appended
  to.
- **Questions clarify, they do not resolve.** When a topic is unclear, ask many questions
  that sharpen the open issues. The user answers the ones they have a clear concept for;
  the rest become the Open section. Prior art (FollowTheMoney, zavod, nomenklatura,
  OpenSanctions) is a source of question framings, not of answers.
- **In discussions, assume the user has not read the full plan documents.** Restate
  what a question or proposal rests on.
- **Vocabulary is deliberate.** Writers are jobs. Candidate lookup is reconcile, not
  matching. Classification is alignment. External IDs are records. Use the terms the
  documents use; propose a new one when an existing one clashes with its meaning
  elsewhere in the stack.
- **Front matter.** Every document starts with `description`, `date` and `tags`. Dates
  are absolute.

## Code

- **Comments say why.** A comment states a constraint, a non-obvious reason or a trap
  that the code cannot. It describes the current state, never its history: no
  "previously", "ported from", "changed to".
- **Code never cites the docs.** No docstring, comment or data file names `docs/` or
  a document in it: the documents are plans that move and get deleted on their own
  schedule. What a reader of the code needs, the why included, goes in the docstring.
- **Types everywhere, strictly.** Every function is annotated; mypy runs strict.
- **Jobs are not tested.** `../jobs/` is its own project: its `make check` lints and
  type-checks it, but the suite tests the API, never a job.
- **`make check` is the gate.** Ruff, mypy strict and pytest; it passes before work is
  reported done.
- **Tests are a spec.** One test states one rule of the component and combines the
  assertions that rule needs. A boundary or regression case joins the test for its rule
  as a row or an assertion. A test module reads as the component's rules, not as a log
  of features added over time.
