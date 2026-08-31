"""Import this FIRST, before numpy/pandas/anything BLAS-backed, in every
process entry point (main.py, scripts, tests). Limiting BLAS threads avoids
transient allocation failures ("OpenBLAS error: Memory allocation still
failed") observed on memory-constrained dev machines when numpy, matplotlib,
and langgraph are all loaded into one process."""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
