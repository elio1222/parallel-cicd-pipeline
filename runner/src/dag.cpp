#include "dag.hpp"

#include <functional>
#include <queue>
#include <stdexcept>
#include <string>

std::vector<int> topo_order(const Dag& d) {
    const int N = d.size();
    std::vector<int> rem(N + 1);   // remaining prereqs, indexed by file id (slot 0 unused)
    for (int v = 1; v <= N; ++v) rem[v] = d.indegree_of(v);

    std::priority_queue<int, std::vector<int>, std::greater<int>> q;   // min-heap: lowest id first
    for (int v = 1; v <= N; ++v) if (rem[v] == 0) q.push(v);

    std::vector<int> order;
    while (!q.empty()) {
        int u = q.top(); q.pop();
        order.push_back(u);
        for (int w : d.children_of(u)) if (--rem[w] == 0) q.push(w);
    }

    if ((int)order.size() != N) {
        // Jobs never emitted are stuck waiting on each other: they are on or behind a cycle.
        std::string stuck;
        std::vector<bool> done(N + 1, false);
        for (int v : order) done[v] = true;
        for (int v = 1; v <= N; ++v)
            if (!done[v]) stuck += (stuck.empty() ? "" : ", ") + std::to_string(v);
        throw std::runtime_error("job file has a cycle; jobs that can never run: " + stuck);
    }
    return order;
}
