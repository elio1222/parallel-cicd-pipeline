// main.cpp: command-line entry point for the CI/CD runner.
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <string>

#include "dag.hpp"
#include "jobfile.hpp"
#include "spawn.hpp"

namespace {

void usage() {
    std::fprintf(stderr,
                 "usage: runner --jobs FILE [--threads P] [--out DIR] [--dry-run]\n"
                 "  --jobs FILE    job file (tab-separated: id, name, prereqs, command)\n"
                 "  --threads P    worker threads (default 1)\n"
                 "  --out DIR      output directory for logs and CSV\n"
                 "  --spawn-test   run each job once, in file order, in the current dir, and print exit codes\n"
                 "                 (Phase 3 check; logs go to --out)\n"
                 "  --dry-run      print jobs, children and a topological order, then exit\n");
}

}  // namespace

int main(int argc, char** argv) {
    std::string jobs_path, out_dir;
    int threads = 1;
    bool dry_run = false, spawn_test = false;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        auto value = [&](const char* flag) -> std::string {
            if (i + 1 >= argc) {
                std::fprintf(stderr, "error: %s needs a value\n", flag);
                usage();
                std::exit(2);
            }
            return argv[++i];
        };
        if (a == "--jobs") jobs_path = value("--jobs");
        else if (a == "--threads") threads = std::atoi(value("--threads").c_str());
        else if (a == "--out") out_dir = value("--out");
        else if (a == "--dry-run") dry_run = true;
        else if (a == "--spawn-test") spawn_test = true;
        else if (a == "--help" || a == "-h") { usage(); return 0; }
        else {
            std::fprintf(stderr, "error: unknown argument '%s'\n", a.c_str());
            usage();
            return 2;
        }
    }
    if (jobs_path.empty()) {
        std::fprintf(stderr, "error: --jobs is required\n");
        usage();
        return 2;
    }
    if (threads < 1) {
        std::fprintf(stderr, "error: --threads must be >= 1\n");
        return 2;
    }

    try {
        Dag dag = load_jobs(jobs_path);
        std::vector<int> order = topo_order(dag);   // also rejects cycles

        if (spawn_test) {
            // Temporary Phase 3 check; Phase 4 replaces this with the real sequential run.
            if (out_dir.empty()) { std::fprintf(stderr, "error: --spawn-test needs --out\n"); return 2; }
            std::string out = std::filesystem::absolute(out_dir).string();
            std::string cwd = std::filesystem::current_path().string();
            std::filesystem::create_directories(out);
            for (int id : order) {
                const Job& j = dag.job(id);
                std::string log = out + "/" + j.name + ".log";
                int rc = run_job(j, cwd, log, job_env(j, out));
                std::printf("%2d %-10s exit=%d  log=%s\n", id, j.name.c_str(), rc, log.c_str());
            }
            return 0;
        }

        if (!dry_run) {
            std::fprintf(stderr, "error: running jobs is not implemented yet (Phase 4); use --dry-run\n");
            return 2;
        }

        std::printf("%d jobs in %s\n\n", dag.size(), jobs_path.c_str());
        for (int id = 1; id <= dag.size(); ++id) {
            const Job& j = dag.job(id);
            std::printf("%2d %-15s children:", id, j.name.c_str());
            if (dag.children_of(id).empty()) std::printf(" -");
            for (int c : dag.children_of(id)) std::printf(" %d", c);
            std::printf("\n");
        }
        std::printf("\ntopological order:");
        for (int id : order) std::printf(" %d", id);
        std::printf("\n");
        for (int id : order) std::printf("  %2d %s\n", id, dag.job(id).name.c_str());
    } catch (const std::exception& e) {
        std::fprintf(stderr, "error: %s\n", e.what());
        return 1;
    }
    return 0;
}
