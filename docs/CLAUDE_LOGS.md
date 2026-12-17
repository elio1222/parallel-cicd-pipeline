# Session log

- **2026-12-10:** Phase 10 timing done: seeded full-size data (`tests/generators.py`) and generated
  tests in all six directories; `FakeOura` moved to `tests/integration/etl/conftest.py`. No app
  code changed. Medians: small 52 s, medium 85 s, large 88 s (before: 9, 15, 17); e2e 2.7 s, mypy
  3.1 s. Verified with networking off (`sandbox-exec`): 21 runs of a scratch snapshot, all jobs
  exit 0, same pass counts (5038), coverage 97.46%, wheel and sdist lists, no tracked file
  changed; ruff also passes on `tests`; five deliberate bugs were each caught. Open: commit and
  tag (waits for the user), pass the `git clone` note to the runner project.
- **2026-12-10:** Phase 9 done: coverage configured, `hatchling` pinned to 1.33.0 (outside
  `uv.lock`), final job commands and runner notes in `CLAUDE.md`. Verified with networking off
  (`sandbox-exec`) on clones of a scratch snapshot, cache filled by one `uv sync --frozen`: 21 runs
  with checks and test jobs in parallel, all jobs exit 0, same pass counts (257), coverage 97.46%,
  wheel and sdist file lists, no tracked file changed. Open: pass the `git clone` note to the
  runner project. Not committed. Next: Phase 10.
- **2026-12-10:** Phase 8 done: `tests/e2e/api` (93 tests) covers every route, including startup
  OAuth, with a test that fails if a route is added without being listed. README has tests, checks,
  response codes and relative links. No app code changed. Verified: each of the six directories
  passes alone; three full runs gave 257 passed; ruff, mypy, bandit exit 0. e2e takes under 1 s in
  pytest, to compare with mypy in Phase 10. Not committed. Next: Phase 9.
- **2026-12-10:** Phase 7 done: queries and Oura calls raise, 401 refreshes and reloads tokens,
  routes return 502 for Oura failures and 200 with nulls for empty weeks, ETL tolerates `null`
  objects and skips unsavable records, real zeros kept, mid-month window fixed, `logs/` created,
  integration tests added. Verified: each of the five directories passes alone; three full runs
  gave 164 passed, no xfail; ruff, mypy, bandit exit 0; mid-month test fails with the old code.
  Not committed. Next: Phase 8.
- **2026-12-10:** Phase 6 done: pytest configured, `tests/conftest.py` (in-memory DB, frozen
  time, blocked network, mocked Oura, `.env` loading off), made-up payloads, unit tests for etl,
  oura and analytics. Found new bugs (`null` objects and scores, real 0 in stress), added to
  Phase 7 as **Ask**. Verified: each directory passes alone (57+12, 10+4, 27+6 passed+xfailed);
  three full runs gave 94 passed, 22 xfailed; ruff, mypy, bandit exit 0. About 0.45 s per
  directory. Not committed. Next: Phase 7.
- **2026-12-10:** Phase 5 done: ruff and mypy configured in `pyproject.toml`; route dates typed as
  `date` (junk now returns 422); 30 s timeout on Oura requests; `process_*` typed with raw models.
  `noqa: BLE001` on the three swallowed errors, for Phase 7 to remove. Verified: all three checks
  exit 0; read routes and a stubbed ETL run give the same output as before; `uv build` works.
  Not committed. Next: Phase 6.
- **2026-12-10:** Phase 4 done: lazy `get_engine()` and `get_session` dependency, session passed
  through queries and summaries, OAuth moved to a lifespan handler behind `RUN_OAUTH_ON_STARTUP`
  (user chose: off), `ENV_PATH` env var, `HEADERS` removed. Verified: imports in a clean copy
  with no `.env` create no database and open no browser; all read routes return the same JSON as
  before on a seeded database; flag and `/callback` token path checked with mocks. ruff 23,
  mypy 138, bandit 5. Not committed. Next: Phase 5.
- **2026-12-10:** Phase 3 done: `pyproject.toml` (hatchling, Python 3.13), `uv.lock` with runtime
  packages at the old `requirements.txt` versions, dev tools, ignore files, README commands.
  User chose: Docker on `uv`, `requirements.txt` deleted. Installed `uv` 0.13.13 with brew;
  `.venv` was rebuilt. Verified: `uv sync --frozen` (also `--offline`), `uv build` (also
  `--offline`), wheel has all four packages, imports work in a no-dev env. Counts for Phase 5:
  ruff 23, mypy 136, bandit 5. Docker image not built (daemon off). Not committed. Next: Phase 4.
- **2026-12-10:** Phase 2 done: SQLite only (`app/database.py`), `JSON` and `UTCDateTime` columns,
  ETL parses dates and rounds into `Integer` columns, queries ordered, 30 s busy timeout, Docker
  volume, README (scripts now run as `python -m ...`). User chose: start empty, store UTC.
  Verified on a scratch copy (Python 3.14): `init_db`, round trips, ETL twice with a stubbed
  fetch, read routes, grep clean. Docker not run. Not committed. Next: Phase 3.
- **2026-12-10:** Phase 1 done: removed the AI service, both AI routes, `app/schemas/` (user's
  choice), README AI text, and `openai` with the packages only it needed (`distro`, `jiter`,
  `tqdm`, `httpx`, `httpcore`, `sniffio`). Verified in a fresh venv (Python 3.14): `pip check`,
  `app.main` imports with no OpenAI key, grep is clean. `httpx` will be needed again as a dev
  dependency for `TestClient`. Not committed. Next: Phase 2.
- **2026-12-10:** Read the PDF and code; wrote `CLAUDE.md` and `PLAN.md`; merged `todo.md` into
  the plan and recorded a baseline there. Scope changed: SQLite replaces PostgreSQL and AI
  insights are removed. No code changed. `uv` is not installed yet (`brew install uv`).
  Next: Phase 1.
