"""BARREL: physical petroleum market intelligence for the United States."""

import os

# Two libraries reserve far more memory than this application needs. Together they made each Python process three times as
# large: 800 MB instead of 250 MB for the server at start. Both settings must be in place before numpy, scipy and pyarrow
# load, so they stand here, at the first import of the package. Set the variables yourself to choose other values.
#
# OpenBLAS (inside scipy) reserves 32 MB for each processor thread. The matrices here are small: one thread is enough, and
# several threads only wait for each other when the computer is busy.
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
# Arrow (which reads the data files) keeps the memory of files that it has finished reading. The system's own allocator
# gives it back. Reading takes the same time.
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
