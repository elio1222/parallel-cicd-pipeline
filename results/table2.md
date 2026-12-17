| size | baseline (s) | A staged, p=8 (s) | B dep, p=8 (s) | speedup A | speedup B | efficiency A | efficiency B |
|---|---|---|---|---|---|---|---|
| small | 50.2 [50.2-50.3] (n=5) | 22.3 [22.3-22.4] (n=5) | 19.7 [19.6-19.7] (n=5) | 2.25 | 2.55 | 0.28 | 0.32 |
| medium | 81.5 [81.3-81.9] (n=5) | 24.1 [24.1-24.1] (n=5) | 21.4 [21.4-21.4] (n=5) | 3.38 | 3.81 | 0.42 | 0.48 |
| large | 83.7 [83.7-83.7] (n=5) | 24.2 [24.2-24.3] (n=5) | 21.4 [21.3-21.4] (n=5) | 3.45 | 3.92 | 0.43 | 0.49 |

Median [Q1-Q3] makespan in seconds.

All configs (median s):

| size | baseline | A p=2 | A p=4 | A p=8 | B p=2 | B p=4 | B p=8 |
|---|---|---|---|---|---|---|---|
| small | 50.2 | 35.0 | 22.3 | 22.3 | 32.8 | 19.5 | 19.7 |
| medium | 81.5 | 51.9 | 37.1 | 24.1 | 49.8 | 34.2 | 21.4 |
| large | 83.7 | 52.1 | 36.9 | 24.2 | 49.9 | 34.4 | 21.4 |

Full results (speedup = baseline median / median; efficiency = speedup / p;
correct = timed runs that passed every check in `check_run.py`):

| size | implementation | p | median (s) | Q1-Q3 (s) | speedup | efficiency | correct |
|---|---|---|---|---|---|---|---|
| small | Sequential baseline | 1 | 50.22 | 50.19-50.27 | 1.00 | 1.00 | PASS (5/5) |
| small | A: staged | 2 | 35.02 | 34.98-35.06 | 1.43 | 0.72 | PASS (5/5) |
| small | A: staged | 4 | 22.32 | 22.31-22.36 | 2.25 | 0.56 | PASS (5/5) |
| small | A: staged | 8 | 22.32 | 22.29-22.35 | 2.25 | 0.28 | PASS (5/5) |
| small | B: dependency | 2 | 32.79 | 32.77-32.80 | 1.53 | 0.77 | PASS (5/5) |
| small | B: dependency | 4 | 19.54 | 19.48-19.54 | 2.57 | 0.64 | PASS (5/5) |
| small | B: dependency | 8 | 19.67 | 19.64-19.71 | 2.55 | 0.32 | PASS (5/5) |
| medium | Sequential baseline | 1 | 81.54 | 81.28-81.90 | 1.00 | 1.00 | PASS (5/5) |
| medium | A: staged | 2 | 51.89 | 51.63-51.91 | 1.57 | 0.79 | PASS (5/5) |
| medium | A: staged | 4 | 37.14 | 37.03-37.16 | 2.20 | 0.55 | PASS (5/5) |
| medium | A: staged | 8 | 24.12 | 24.09-24.15 | 3.38 | 0.42 | PASS (5/5) |
| medium | B: dependency | 2 | 49.81 | 49.55-49.83 | 1.64 | 0.82 | PASS (5/5) |
| medium | B: dependency | 4 | 34.23 | 34.10-34.24 | 2.38 | 0.60 | PASS (5/5) |
| medium | B: dependency | 8 | 21.41 | 21.39-21.41 | 3.81 | 0.48 | PASS (5/5) |
| large | Sequential baseline | 1 | 83.68 | 83.65-83.69 | 1.00 | 1.00 | PASS (5/5) |
| large | A: staged | 2 | 52.08 | 52.01-52.13 | 1.61 | 0.80 | PASS (5/5) |
| large | A: staged | 4 | 36.91 | 36.91-36.98 | 2.27 | 0.57 | PASS (5/5) |
| large | A: staged | 8 | 24.23 | 24.17-24.31 | 3.45 | 0.43 | PASS (5/5) |
| large | B: dependency | 2 | 49.86 | 49.77-49.91 | 1.68 | 0.84 | PASS (5/5) |
| large | B: dependency | 4 | 34.37 | 34.34-34.38 | 2.43 | 0.61 | PASS (5/5) |
| large | B: dependency | 8 | 21.36 | 21.34-21.38 | 3.92 | 0.49 | PASS (5/5) |
