// spawn.cpp: run one job as a child process (Phase 3).
#include "spawn.hpp"

#include <fcntl.h>
#include <spawn.h>
#include <sys/wait.h>

#include <cerrno>
#include <filesystem>

extern char** environ;

std::vector<std::string> job_env(const Job& j, const std::string& run_dir) {
    // COVERAGE_FILE is NOT set here: the job files set it inline for each test job,
    // and setting it for every job would break `coverage combine` (it would look
    // for ".coverage.coverage.*" instead of ".coverage.*").
    // Each job gets its own temp dir. Create it BEFORE the job starts.
    std::string tmp = run_dir + "/tmp/" + j.name;
    std::filesystem::create_directories(tmp);
    return {
        "TMPDIR=" + tmp,
        "PYTHONHASHSEED=0",
        "RAYON_NUM_THREADS=1",
    };
}

int run_job(const Job& j, const std::string& project_dir, const std::string& log_path,
            const std::vector<std::string>& extra_env) {
    posix_spawn_file_actions_t fa;
    posix_spawn_file_actions_init(&fa);
    // stdin <- /dev/null, so a job can never block waiting for the terminal.
    posix_spawn_file_actions_addopen(&fa, 0, "/dev/null", O_RDONLY, 0);
    // stdout -> log file, stderr -> same file. The log path is resolved against
    // the RUNNER's working directory, not the project's, so pass an absolute one.
    posix_spawn_file_actions_addopen(&fa, 1, log_path.c_str(), O_WRONLY | O_CREAT | O_TRUNC, 0644);
    posix_spawn_file_actions_adddup2(&fa, 1, 2);

    // Environment = parent env + per-job extras. A parent variable with the same
    // name as an extra is dropped, so each name appears once and the extra wins.
    std::vector<std::string> env_s;
    for (char** e = environ; *e; ++e) {
        std::string entry = *e;
        std::string key = entry.substr(0, entry.find('=') + 1);   // "KEY="
        bool overridden = false;
        for (const auto& x : extra_env)
            if (x.compare(0, key.size(), key) == 0) overridden = true;
        if (!overridden) env_s.push_back(std::move(entry));
    }
    env_s.insert(env_s.end(), extra_env.begin(), extra_env.end());
    std::vector<char*> envp;
    for (auto& s : env_s) envp.push_back(s.data());
    envp.push_back(nullptr);

    // Run inside the project copy. The directory is quoted for the shell.
    std::string cmd = "cd '" + project_dir + "' && " + j.command;
    char* argv[] = {(char*)"/bin/sh", (char*)"-c", cmd.data(), nullptr};

    pid_t pid;
    int rc = posix_spawn(&pid, "/bin/sh", &fa, nullptr, argv, envp.data());
    posix_spawn_file_actions_destroy(&fa);
    if (rc != 0) return 127;   // could not start

    int status = 0;
    while (waitpid(pid, &status, 0) < 0) {
        if (errno != EINTR) return 127;
    }
    if (WIFEXITED(status)) return WEXITSTATUS(status);
    if (WIFSIGNALED(status)) return 128 + WTERMSIG(status);
    return 128;
}
