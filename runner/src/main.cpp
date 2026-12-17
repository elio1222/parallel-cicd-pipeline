// main.cpp: command-line entry point for the CI/CD runner.
#include <cstdio>
#include <cstdlib>
#include <exception>
#include <filesystem>
#include <string>

#include "dag.hpp"
#include "jobfile.hpp"
#include "parallel.hpp"
#include "project.hpp"
#include "runlog.hpp"
#include "sequential.hpp"

namespace {

void usage() {
    std::fprintf(stderr,
                 "usage: runner --jobs FILE [--threads P] [--out DIR] [--project DIR] [--work-dir DIR] [--dry-run]\n"
                 "  --jobs FILE      job file (tab-separated: id, name, prereqs, command)\n"
                 "  --threads P      worker threads (default 1 = sequential baseline; >1 = OpenMP scheduler)\n"
                 "  --out DIR        where logs, jobs.csv and summary.txt go (required unless --dry-run)\n"
                 "  --project DIR    project to copy and run the jobs in (default case-study)\n"
                 "  --work-dir DIR   where the fresh project copy lives (default: system temp folder)\n"
                 "  --dry-run        print jobs, children and a topological order, then exit\n");
}

}  // namespace

int main(int argc, char** argv) {
    std::string jobs_path, out_dir, project = "case-study", work_dir;
    int threads = 1;
    bool dry_run = false;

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
        else if (a == "--project") project = value("--project");
        else if (a == "--work-dir") work_dir = value("--work-dir");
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

        if (!dry_run) {
            if (out_dir.empty()) {
                std::fprintf(stderr, "error: --out is required to run (or use --dry-run)\n");
                return 2;
            }
            namespace fs = std::filesystem;
            fs::path out = fs::absolute(out_dir);
            if (work_dir.empty()) work_dir = (fs::temp_directory_path() / "cicd-runs").string();
            // One work folder per run, named after the --out folder. We own it, so
            // clear any leftover from an earlier run with the same name.
            fs::path run_dir = fs::absolute(work_dir) / out.filename();
            fs::remove_all(run_dir);
            fs::create_directories(out);

            // NOT timed: copy the project and build its venv.
            std::string proj = (run_dir / "project").string();
            prepare_project(fs::absolute(project).string(), proj, (out / "setup.log").string());

            // Timed: only the jobs themselves.
            // p = 1 keeps the Phase 4 baseline (exact Kahn order); p > 1 uses the scheduler.
            RunResult r = threads == 1
                ? run_sequential(dag, proj, run_dir.string(), (out / "logs").string())
                : run_parallel(dag, threads, proj, run_dir.string(), (out / "logs").string());

            // NOT timed: write the run log.
            write_run_log(out.string(), dag, r);
            std::printf("%s: %d jobs, makespan %.3f s\n", r.ok ? "ok" : "FAILED", dag.size(),
                        r.makespan_ns / 1e9);
            for (int id = 1; id <= dag.size(); ++id) {
                const JobRecord& rec = r.records[id];
                if (rec.exit_code == -1) continue;
                std::printf("  %2d %-15s %7.3f s  exit=%d\n", id, dag.job(id).name.c_str(),
                            (rec.end_ns - rec.start_ns) / 1e9, rec.exit_code);
            }
            return r.ok ? 0 : 1;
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
