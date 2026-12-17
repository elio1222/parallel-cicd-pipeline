# Thin wrapper: everything C++ lives in runner/. Variables such as CXX pass through.
.PHONY: all debug tsan clean omp-check
all debug tsan clean omp-check:
	$(MAKE) -C runner $@
