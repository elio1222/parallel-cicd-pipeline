CXXFLAGS ?= -std=c++20 -O2 -Wall -Wextra -fopenmp
LDFLAGS  ?= -fopenmp

# Homebrew GCC: Apple clang (/usr/bin/g++) has no -fopenmp support.
# make's built-in CXX is "c++" (Apple clang), so replace it unless overridden,
# e.g. `make CXX=g++-17`.
ifeq ($(origin CXX),default)
CXX := g++-16
endif

TARGET := main
SRCS   := main.cpp

.PHONY: all debug clean omp-check

all: $(TARGET)

$(TARGET): $(SRCS)
	$(CXX) $(CXXFLAGS) $^ -o $@ $(LDFLAGS)

debug: CXXFLAGS := -std=c++20 -O0 -g -Wall -Wextra -fopenmp -fsanitize=address,undefined
debug: LDFLAGS  := -fopenmp -fsanitize=address,undefined
debug: clean $(TARGET)

# Quick sanity check that OpenMP compiles and runs.
omp-check:
	@printf '#include <omp.h>\n#include <cstdio>\nint main(){\n#pragma omp parallel\n{\n#pragma omp critical\nstd::printf("thread %%d of %%d\\n", omp_get_thread_num(), omp_get_num_threads());\n}\n}\n' > /tmp/omp_check.cpp
	$(CXX) -std=c++20 -fopenmp /tmp/omp_check.cpp -o /tmp/omp_check && OMP_NUM_THREADS=4 /tmp/omp_check

clean:
	rm -f $(TARGET)
