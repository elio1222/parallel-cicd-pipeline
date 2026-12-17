// project.cpp: fresh project copy for one run.
#include "project.hpp"

#include <filesystem>
#include <set>
#include <stdexcept>

#include "spawn.hpp"

namespace fs = std::filesystem;

void prepare_project(const std::string& src, const std::string& dst, const std::string& setup_log) {
    if (!fs::is_directory(src)) throw std::runtime_error("project directory not found: " + src);
    fs::create_directories(dst);

    // A copied .venv would still point at the ORIGINAL project's paths, so it is
    // rebuilt below instead. dist/ is skipped so the build job's wheels are new.
    const std::set<std::string> skip = {".venv", ".git", ".mypy_cache", ".ruff_cache",
                                        ".pytest_cache", "dist", "__pycache__"};
    for (const auto& entry : fs::directory_iterator(src)) {
        std::string name = entry.path().filename().string();
        if (skip.count(name) || name.rfind(".coverage", 0) == 0) continue;
        fs::copy(entry.path(), fs::path(dst) / name,
                 fs::copy_options::recursive | fs::copy_options::copy_symlinks);
    }

    if (fs::exists(fs::path(dst) / "uv.lock")) {
        Job setup{0, "setup", "uv sync --frozen --offline", {}};
        int rc = run_job(setup, dst, setup_log, {});   // default environment
        if (rc != 0)
            throw std::runtime_error("uv sync failed in the project copy (exit " +
                                     std::to_string(rc) + "); see " + setup_log);
    }
}
