"""What the place where BARREL runs can do.

On a computer, Python has threads. In a web browser it has one thread and cannot start another. The public edition runs there:
see ``barrel/web.py``. Code that wants a thread asks this module, so the difference is decided in one place.

The other differences have a place of their own: tables without pyarrow in ``store/frames.py``, files and packages that arrive
only when somebody needs them in ``web.py``.
"""

from __future__ import annotations

import sys
from concurrent.futures import Executor, Future, ThreadPoolExecutor
from typing import Any, Callable

IN_BROWSER = sys.platform == "emscripten"


class Here(Executor):
    """An executor for a place without threads: the work is done when ``submit`` returns."""

    def submit(self, fn: Callable[..., Any], /, *args: Any, **kw: Any) -> Future:
        done: Future = Future()
        try:
            done.set_result(fn(*args, **kw))
        except Exception as e:
            done.set_exception(e)
        return done


def one_thread(name: str) -> Executor:
    """One thread of its own for work that must not run in several threads."""
    return Here() if IN_BROWSER else ThreadPoolExecutor(max_workers=1, thread_name_prefix=name)


def give_back_memory() -> None:
    """Let Windows take back the memory that is free inside this program. It takes a few milliseconds.

    A result that is no longer kept leaves a hole behind. Windows leaves the holes with the program until it asks, and after a day of work they add up to some 50 MB.
    """
    if sys.platform == "win32":
        import ctypes

        free_what_is_unused = (ctypes.c_ulong * 2)(1, 0)                    # HEAP_OPTIMIZE_RESOURCES_INFORMATION: its version, and no flags
        ctypes.windll.kernel32.HeapSetInformation(None, 3, free_what_is_unused, ctypes.c_size_t(8))         # 3 stands for HeapOptimizeResources, for all heaps


def ahead(begin: Callable[[], Any]) -> None:
    """Begin in the background what a later question will need. ``begin`` starts it and returns at once.

    A browser has no background, and the reader would wait for something that nobody asked for yet. So nothing happens there.
    """
    if not IN_BROWSER:
        begin()
