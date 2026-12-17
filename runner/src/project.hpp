// project.hpp: makes the fresh per-run copy of the project under test.
#pragma once
#include <string>

// Copies `src` to `dst` (must not exist), leaving out the venv, caches, old
// coverage files and the old build output so every run starts clean. If the
// copy has a uv.lock it then runs `uv sync --frozen --offline` there to create
// the venv (log: `setup_log`). Not timed: call before the run's clock starts.
// Throws std::runtime_error on failure.
void prepare_project(const std::string& src, const std::string& dst, const std::string& setup_log);
