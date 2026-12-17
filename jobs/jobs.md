```
time (
  set -e
  export PYTHONHASHSEED=0
  run() { uv run --frozen --offline "$@" }
  uv sync --frozen --offline
  run ruff check app pipelines jobs scripts
  run mypy app pipelines jobs scripts
  run bandit -r app pipelines jobs scripts -q
  for t in unit/etl unit/oura unit/analytics integration/db integration/etl e2e/api; do
    COVERAGE_FILE=.coverage.${t/\//_} run coverage run -m pytest tests/$t -q
  done
  run coverage combine
  run coverage report
  uv build --offline
)
```