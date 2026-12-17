# Execution plan

Turns this repo into the project under test for the CI/CD parallel runner: offline, isolated,
deterministic, medium pipeline at least 30 s, large 1–3 min. Read `CLAUDE.md` first
(requirements and known traps). The checkboxes here are the task checklist.

## Rules for every phase

1. Work on one phase at a time, in order.
2. Start by re-reading the files the phase touches. This plan was written from commit `85999c3`.
3. A phase is finished only when every "Done when" check has been run and passes.
4. Then tick the boxes, add a line to the session log in `CLAUDE_LOGS.md`, and stop for review.
   Commit when the user says so.
5. **Ask** marks a decision for the user. Ask before doing that task; the recommendation is
   only a suggestion.

| Phase | Area | Depends on |
|---|---|---|
| 1 | Remove AI insights | — |
| 2 | Replace PostgreSQL with SQLite | 1 |
| 3 | Packaging and tooling | 2 |
| 4 | Removing import-time side effects | 3 |
| 5 | Static checks green | 4 |
| 6 | Test harness and unit tests | 5 |
| 7 | Error handling and integration tests | 6 |
| 8 | API end-to-end tests | 7 |
| 9 | Job commands, isolation, determinism | 8 |
| 10 | Timing and freeze | 9 |

**Scope:** SQLite is the only database, for running the app as well as for tests. AI insights
are removed. `/insights/summary` stays, since it is computed without a model.

## Baseline at `85999c3`

Taken before Phases 1 and 2, so the static check counts will drop. Measured on a scratch copy with the latest tool versions and no configuration:

- ruff: 76 findings (64 auto-fixable).
- mypy: 138 errors in 6 files, without the pydantic plugin.
- bandit: 5 issues (3 requests without timeout, 2 false "hardcoded password" on token URLs).
- Importing `app.main` without `DATABASE_URI` fails.
- On an empty database, `/sleep/summary`, `/readiness/summary`, `/stress/summary`,
  `/activity/summary` and `/insights/summary` return 500.
- `/sleep?start_date=junk&end_date=junk` returns 200 with `[]`.
- `fetch_oura_data` raises `TypeError` on 401 and 500.
- `jobs/daily_db_update.py` fails on a fresh clone because `logs/` doesn't exist.

## Phase 1: Remove AI insights

**Goal:** no AI code, routes, dependency or API key.

- [x] Delete `app/services/ai_service.py`.
- [x] `main.py`: remove `/sleep/route/insights` and `/insights/ai`, and their imports.
- [x] **Ask:** `app/schemas/` is only used by `/insights/ai`. Recommendation: delete it.
      The alternative is to use the schemas as response models on the data routes.
- [x] Remove `openai` from `requirements.txt`, and dependencies only it needed (`distro`,
      `jiter`, `tqdm`; check each).
- [x] README: remove the AI features, routes, tech stack entry and `OPENAI_API_KEY`.
- [x] Tell the user they can drop `OPENAI_API_KEY` from `.env`.

**Done when:** in a fresh virtualenv from `requirements.txt`, `app.main` imports with a
`DATABASE_URI` and dummy tokens but no OpenAI key, and
`grep -rniE "openai|ai_service|insights/ai" app pipelines jobs scripts requirements.txt README.md`
finds nothing.

## Phase 2: Replace PostgreSQL with SQLite

**Goal:** the API and ETL run entirely on SQLite.

- [x] **Ask:** existing PostgreSQL data. Recommendation: start an empty SQLite database and
      re-run the ETL, which fetches from 2024-12-01. The alternative is a one-off copy script.
      Don't remove anything from PostgreSQL.
      *Decided: start empty.*
- [x] One `get_database_uri()` for the API, ETL and `init_db.py`. `DATABASE_URI` stays
      configurable and defaults to `sqlite:///data/oura.db`, resolved from the repo root.
      Create the folder if missing. Remove `DOCKER_DATABASE_URI`.
- [x] `models.py`: replace the PostgreSQL `ARRAY` columns with `JSON`.
- [x] Parse API date and datetime strings in the `extract_raw_*` functions.
- [x] **Ask:** SQLite drops time zones, and Oura timestamps carry local offsets.
      Recommendation: convert to UTC before saving and return aware UTC when reading.
      *Decided: UTC.*
- [x] Round computed values in `process_readiness` and `process_stress` before they reach
      `Integer` columns.
- [x] Order every query by `day`, then `id`. Trend, best day and worst day depend on row
      order, which the database doesn't guarantee.
- [x] Set a busy timeout, so the API and the daily ETL can use the file at the same time.
- [x] Remove `psycopg2-binary`. Ignore `data/` and `*.db` in git and Docker builds.
- [x] Docker: keep the database file on a mounted volume.
- [x] README: SQLite setup, no PostgreSQL. The user updates `DATABASE_URI` in `.env`.

**Done when:** `init_db.py` creates a new database file; a throwaway script runs each extract
and process function on a sample record, saves it, reads it back unchanged in a new session;
and `grep -rniE "postgres|psycopg|DOCKER_DATABASE" app pipelines jobs scripts requirements.txt README.md compose.yaml Dockerfile`
finds nothing.

## Phase 3: Packaging and tooling

**Goal:** `uv` installs, runs and builds the project.

- [x] Install `uv` (`brew install uv`).
- [x] Add `pyproject.toml` with the direct dependencies from `requirements.txt` (FastAPI,
      Uvicorn, SQLAlchemy, Pydantic, requests, python-dotenv, python-dateutil, httpx for the
      test client) at the same versions. Drop the `dotenv` shim.
- [x] Pin Python 3.12 or 3.13 (`requires-python` and `.python-version`). *3.13.*
- [x] Add the hatchling build system, with `app`, `pipelines`, `jobs`, `scripts` as wheel
      packages. Limit the sdist to those, `tests` and the project files, so the PDF, notes and
      local output stay out of it.
- [x] Add dev tools: ruff, mypy, bandit, pytest, coverage, responses, respx, time-machine,
      types-requests, types-python-dateutil.
- [x] Run `uv lock` and commit `uv.lock`. *Locked; the commit waits for the user.*
- [x] Add `.venv/`, `dist/`, `.coverage*` and tool caches to `.gitignore` and `.dockerignore`.
- [x] **Ask:** Docker installs from `requirements.txt` with `python:latest`. Recommendation:
      move the Dockerfile to `uv` on the pinned Python and delete `requirements.txt`.
      *Decided: move to uv. Image not built yet (Docker daemon was off).*

**Done when:** `uv sync --frozen` and `uv build` succeed; the wheel contains all four packages;
fresh ruff, mypy and bandit counts are noted for Phase 5.

## Phase 4: Removing import-time side effects

**Goal:** every module imports with no `.env`, no database file and no browser.

- [x] `db_repo.py`: lazy engine (cached `get_engine()`) and a `get_session` dependency. Pass
      the session through `query_from_db`, the `calculate_*` functions,
      `transform_sleep_route` and the routes.
- [x] `main.py`: move the OAuth `run()` into a lifespan handler behind
      `RUN_OAUTH_ON_STARTUP`. **Ask:** default for the flag. Recommendation: off, documented in
      the README.
      *Decided: off.*
- [x] `oura_service.py`: `ENV_PATH` from an env var, defaulting to `.env`. Remove the unused
      `HEADERS` global.

**Done when:** with no `.env` and no related env vars set, this exits 0 without opening a
browser or creating a database:
`uv run python -c "import app.main, pipelines.etl_facade, scripts.init_db"`.

## Phase 5: Static checks green

**Goal:** ruff, mypy and bandit exit 0 before tests are written on top of the code.

Counts after Phase 3, with no tool configuration (ruff 0.17.7, mypy 2.4.1, bandit 1.9.4):

- ruff: 23 findings (15 auto-fixable).
- mypy: 136 errors in 5 files, without the pydantic plugin.
- bandit: 5 issues (3 requests without timeout, 2 false "hardcoded password" on token URLs).

After Phase 4: ruff 23, mypy 138, bandit 5. The two new mypy errors are in `analytics_service.py`:
the session is typed now, so the wrong `-> dict` return type on `query_from_db` is checked.

- [x] Configure all three in `pyproject.toml`. *ruff and mypy; bandit needs no config, and the job
      command doesn't pass `-c`, so it wouldn't read one.* Select ruff rules explicitly, so a tool upgrade
      can't change what the job checks.
- [x] Fix mypy errors: the pydantic plugin, `process_*` parameters typed as their raw models,
      optional defaults, return types.
- [x] Type route date parameters as `date`. This changes behaviour: junk dates return 422.
- [x] Add timeouts to the Oura requests.
- [x] Fix the remaining findings. Any ignore names its rule and says why.
- [x] No other behaviour changes here; those go to Phase 7.

**Done when:** all three commands in `CLAUDE.md` exit 0.

## Phase 6: Test harness and unit tests

**Goal:** offline, deterministic unit tests.

- [x] Configure pytest: `--import-mode=importlib` (test files may share names) and
      `-p no:cacheprovider` (test jobs share one directory).
- [x] `tests/conftest.py`: in-memory SQLite (`StaticPool`, `check_same_thread=False`) fresh per
      test, dependency overrides, frozen time (time-machine, `TZ=UTC`).
- [x] Set dummy env vars before importing the app. `load_dotenv()` searches parent folders, so
      a stray `.env` must not be able to supply values.
- [x] Mock all Oura calls, and block network connections for every test.
- [x] Fixtures: made-up Oura payloads. Never copy real health data.
- [x] `unit/etl`: extract and process functions, including missing and `null` contributors.
- [x] `unit/oura`: 200, empty data, 401, 403, 429, 500.
- [x] `unit/analytics`: averages, trend, single day, empty week.
- [x] Mark tests of behaviour that is still broken `xfail(strict=True)`; Phase 7 fixes them.
- [x] Time each directory, to see early how far the pipeline is from its targets.
      *`unit/etl`, `unit/oura` and `unit/analytics` each take about 0.45 s through `uv run`, mostly
      startup; pytest itself reports about 0.1 s.*

**Done when:** each unit directory passes on its own, and three full runs give the same count.

## Phase 7: Error handling and integration tests

**Goal:** failures are visible, and the database and ETL paths are covered.

- [x] `query_from_db`: raise instead of returning `None`; drop its retry loop.
- [x] `fetch_oura_data`: raise instead of returning a JSON string. Fix 401, including reloading
      refreshed tokens.
- [x] Remove or repair the date-shifting retry in `fetch_oura_data`. An empty 200 returns at
      once today, so the shift never runs for it. **Ask:** which is intended.
      Recommendation: remove it.
      *Decided: removed.*
- [x] `calculate_*_summary`: handle empty data and `None` values.
- [x] Fix `relativedelta(day=1)` to `days=1`, with a regression test starting mid-month.
- [x] Create `logs/` in `jobs/daily_db_update.py` before logging to it.
- [x] **Ask:** what routes return on errors and empty weeks. Recommendation: 200 with
      `days_tracked: 0` for no data, 502 for Oura failures.
      *Decided: as recommended; other summary values are `null`. 403, 429 and a rejected
      `/callback` code are 502 too.*
- [x] **Ask:** `process_readiness` replaces a real `temperature_deviation` of 0 with 70.
      Recommendation: apply the default only to `None`.
      *Decided: only `None`; also applied to the readiness contributors.*
- [x] **Ask** (found in Phase 6): a `null` object (`contributors`, `heart_rate`, `hrv`,
      `readiness`, `met`, `meta`) crashes the extractor, and the ETL drops that whole month.
      Recommendation: treat `null` like a missing key.
      *Decided: as recommended.*
- [x] **Ask** (found in Phase 6): a `null` score or contributor in daily sleep or readiness
      can't be saved (`NOT NULL`), and `process_sleep` raises on a missing contributor. Either
      way the month is lost. Recommendation: skip that record and log it.
      *Decided: skip and log.*
- [x] **Ask** (found in Phase 6): `process_stress` also replaces a real 0 in `stress_high` or
      `recovery_high` with a default. Recommendation: default only `None`.
      *Decided: only `None`.*
- [x] `integration/db`: date ranges (inclusive ends), ordering, nap filter at 9000 seconds.
      Compare datetimes as naive UTC.
- [x] `integration/etl`: full pipeline, re-run without duplicates, incremental start. Assert on
      row contents, because the ETL logs and swallows exceptions.

**Done when:** all unit and integration tests pass and no `xfail` is left.

## Phase 8: API end-to-end tests

**Goal:** every route is tested through `TestClient`.

- [x] `e2e/api`: success, empty data and bad or missing parameters for every route.
- [x] `/user` and `/callback` with Oura mocked; the callback writes to a `tmp_path` env file.
- [x] Update the README: new setup commands, env vars and flags.

**Done when:** every route in `main.py` has a test and the e2e directory passes alone.

## Phase 9: Job commands, isolation, determinism

**Goal:** the pipeline behaves the same run by run and in parallel.

- [x] Configure coverage (`source`, `relative_files = true`) so per-job files combine and
      unimported files still count.
- [x] Finalize the job commands in `CLAUDE.md`, all with `uv run --frozen --offline` and the
      install job as `uv sync --frozen --offline`. The runner's job files are written from
      this list, in the runner project.
- [ ] Make run copies with `git clone` at the frozen commit, not `cp -R` of a working folder,
      so `.env`, `.venv` and tool caches are excluded. Tell the runner project.
      *Written in `CLAUDE.md`; the user still has to pass it on.*
- [x] Run the whole list on a fresh clone with networking off, after one `uv sync --frozen` to
      fill the cache. Check `uv build` works; add `--offline` if needed.
- [x] Run all test jobs at the same time, 20 times over, each with its own `COVERAGE_FILE` and
      `TMPDIR`, plus `PYTHONHASHSEED=0`.
- [x] Compare pass counts, coverage total and wheel file list across runs.
- [x] Check no job leaves tracked files changed.

**Done when:** every run matches.

## Phase 10: Timing and freeze

**Goal:** job times that make the speedup experiment meaningful.

All times are in seconds: the median of three runs, one job at a time, each run in a fresh clone
(Apple M4 Pro, 12 cores, Python 3.13).

- **Old tests:** the suite as Phase 9 left it, before this phase.
- **New tests:** the suite now, with the tests added in this phase.

**Time per job**

| Job | Old tests | New tests |
|---|---|---|
| install | 0.24 | 0.27 |
| ruff | 0.30 | 0.33 |
| mypy | 2.97 | 3.08 |
| bandit | 0.48 | 0.50 |
| test_unit_etl | 2.81 | 15.48 |
| test_unit_oura | 0.65 | 16.21 |
| test_unit_analytics | 0.79 | 16.01 |
| test_integration_db | 0.73 | 15.64 |
| test_integration_etl | 5.83 | 17.30 |
| test_e2e_api | 1.53 | 2.70 |
| coverage | 0.14 | 0.14 |
| build | 0.34 | 0.36 |

**Time per pipeline size** (sums of the jobs above, run one after another)

Every size runs install, ruff, mypy, bandit, coverage and build, plus these test jobs:

| Size | Test jobs | Old tests | New tests | Target |
|---|---|---|---|---|
| small | unit | 8.7 | 52.4 | none |
| medium | unit, integration | 15.3 | 85.3 | at least 30 |
| large | unit, integration, e2e | 16.8 | 88.0 | 60 to 180 |

Large is medium plus e2e only, and e2e stays near mypy, so medium has to be about 60 s or more
for large to reach 1 min. The five unit and integration jobs are kept about equal, so that no one
job limits the parallel makespan. Most of the time comes from seeded data (`tests/generators.py`);
to retune, change the `SEEDS`, `BLOCKS`, `MONTHS` or `MONTH_COUNTS` constants in the test files.

- [x] Time each job by hand, three times, and record the medians in a table here.
- [x] Grow tests to hit the targets: medium at least 30 s sequential, large 1–3 min. Use
      parameterized cases, longer ETL histories and bigger payloads. No `sleep`.
- [x] Keep e2e about as long as mypy.
- [x] **Ask:** this is a small codebase (under 1,500 lines once the AI code is gone) and may not reach the targets with
      meaningful tests. If it falls well short, decide between more generated test data and the
      PDF's fallback of choosing a bigger project.
      *Not triggered: targets met with generated test data, so no bigger project is needed.*
- [x] Re-run the Phase 9 checks. *21 offline runs of a scratch snapshot match.*

**Done when:** targets are met, results match across runs, and the commit is tagged.
*Targets and matching runs done; the commit and tag wait for the user.*

## Out of scope

Not needed for the runner: Oura pagination (`next_token` is ignored) and the unused `User` model.
