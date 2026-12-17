# Step 1: hand-run job times

Source of the commands: `jobs/large_dep.tsv` (run inside `case-study/`, with `PYTHONHASHSEED=0`).
Each command below is ready to paste, with `time` already in front. Record the `total` (wall-clock) seconds that `time` prints. Fill in the `seconds` columns only.

Run 1 is the cold run, run 2 is the warm run. Use run 2 as the baseline.

| id | name           | prereqs      | command                                                                                                        | run1_s | run2_s |
|----|----------------|--------------|----------------------------------------------------------------------------------------------------------------|--------|--------|
| 1  | install        | -            | `time uv sync --frozen --offline`                                                                              | 0.412       | 0.013       |
| 2  | ruff           | 1            | `time uv run --no-sync ruff check app pipelines jobs scripts`                                                  | 0.346       | 0.046       |
| 3  | mypy           | 1            | `time uv run --no-sync mypy app pipelines jobs scripts`                                                        | 2.983       | 0.181       |
| 4  | bandit         | 1            | `time uv run --no-sync bandit -r app pipelines jobs scripts -q`                                                | 0.517       | 0.144       |
| 5  | unit_etl       | 1            | `time env COVERAGE_FILE=.coverage.unit_etl uv run --no-sync coverage run -m pytest tests/unit/etl -q`          | 16.107       | 14.051       |
| 6  | unit_oura      | 1            | `time env COVERAGE_FILE=.coverage.unit_oura uv run --no-sync coverage run -m pytest tests/unit/oura -q`        | 17.225       | 17.292       |
| 7  | unit_analytics | 1            | `time env COVERAGE_FILE=.coverage.unit_analytics uv run --no-sync coverage run -m pytest tests/unit/analytics -q` | 16.227    | 16.102       |
| 8  | int_db         | 1            | `time env COVERAGE_FILE=.coverage.int_db uv run --no-sync coverage run -m pytest tests/integration/db -q`      | 15.210       | 15.456       |
| 9  | int_etl        | 1            | `time env COVERAGE_FILE=.coverage.int_etl uv run --no-sync coverage run -m pytest tests/integration/etl -q`    | 16.990       | 16.952       |
| 10 | e2e_api        | 1            | `time env COVERAGE_FILE=.coverage.e2e_api uv run --no-sync coverage run -m pytest tests/e2e/api -q`            | 3.038       | 2.989       |
| 11 | coverage       | 5,6,7,8,9,10 | `time (uv run --no-sync coverage combine && uv run --no-sync coverage report)`                                 | 0.148       | 0.145       |
| 12 | build          | 2,3,4,11     | `time uv build --offline`                                                                                      | 0.382       | 0.372       |

## Totals

| metric                          | seconds |
|---------------------------------|---------|
| sum of all jobs (run 2)         | 83.743  |
| whole sequential run (`jobs.md`)| 86.99 (1:26.99) |
| critical path (1 -> 5..10 -> 11 -> 12, longest test) | 17.822 (1 + 17.292 + 0.145 + 0.372, via job 6) |
