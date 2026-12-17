#include "jobfile.hpp"

#include <algorithm>
#include <fstream>
#include <stdexcept>

namespace {

[[noreturn]] void fail(const std::string& path, int line, const std::string& msg) {
    throw std::runtime_error(path + ":" + std::to_string(line) + ": " + msg);
}

// Parses a whole string as a non-negative integer; returns false on anything else.
bool parse_int(const std::string& s, int& out) {
    if (s.empty() || s.size() > 9) return false;
    for (char c : s) if (c < '0' || c > '9') return false;
    out = std::stoi(s);
    return true;
}

std::vector<std::string> split(const std::string& s, char sep) {
    std::vector<std::string> parts;
    size_t start = 0;
    while (true) {
        size_t pos = s.find(sep, start);
        if (pos == std::string::npos) { parts.push_back(s.substr(start)); break; }
        parts.push_back(s.substr(start, pos - start));
        start = pos + 1;
    }
    return parts;
}

}  // namespace

Dag load_jobs(const std::string& path) {
    std::ifstream in(path);
    if (!in) throw std::runtime_error("cannot open job file: " + path);

    Dag d;
    std::vector<int> line_of;   // line number of each job, for error messages
    std::string line;
    int lineno = 0;

    while (std::getline(in, line)) {
        ++lineno;
        if (!line.empty() && line.back() == '\r') line.pop_back();   // tolerate CRLF
        if (line.empty() || line[0] == '#') continue;

        std::vector<std::string> f = split(line, '\t');
        if (f.size() != 4)
            fail(path, lineno, "expected 4 tab-separated fields (id, name, prereqs, command), got "
                                   + std::to_string(f.size()));

        Job j;
        if (!parse_int(f[0], j.id)) fail(path, lineno, "job id is not a number: '" + f[0] + "'");
        // IDs must be 1..N in file order: this rejects gaps, duplicates and 0-based files.
        if (j.id != (int)d.jobs_.size() + 1)
            fail(path, lineno, "job id " + f[0] + " out of order, expected " +
                                   std::to_string(d.jobs_.size() + 1));
        if (f[1].empty()) fail(path, lineno, "job name is empty");
        if (f[3].empty()) fail(path, lineno, "job command is empty");
        j.name = f[1];
        j.command = f[3];

        if (f[2] != "-") {
            for (const std::string& tok : split(f[2], ',')) {
                int u;
                if (!parse_int(tok, u)) fail(path, lineno, "bad prereq '" + tok + "'");
                if (u == j.id) fail(path, lineno, "job " + f[0] + " lists itself as a prereq");
                if (std::find(j.prereqs.begin(), j.prereqs.end(), u) != j.prereqs.end())
                    fail(path, lineno, "duplicate prereq " + tok);
                j.prereqs.push_back(u);
            }
        }
        d.jobs_.push_back(std::move(j));
        line_of.push_back(lineno);
    }

    const int N = d.size();
    if (N == 0) throw std::runtime_error(path + ": no jobs found");

    // Build children and indegree only after all lines are read: a prereq may name a later job.
    d.children_.assign(N, {});
    d.indegree_.assign(N, 0);
    for (int v = 1; v <= N; ++v) {
        for (int u : d.job(v).prereqs) {
            if (u < 1 || u > N)
                fail(path, line_of[v - 1], "job " + std::to_string(v) + " has prereq " +
                                               std::to_string(u) + " which does not exist (valid ids: 1.." +
                                               std::to_string(N) + ")");
            d.children_[u - 1].push_back(v);   // the only place that writes "-1" for edges
            d.indegree_[v - 1]++;
        }
    }
    return d;
}
