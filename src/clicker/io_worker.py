"""Single background thread for blocking device I/O.

Keypresses, app launches, and similar work are queued here instead of
spawning a new thread per action.
"""

from __future__ import annotations

import logging
import queue
import threading
from collections.abc import Callable
from typing import Any

log = logging.getLogger(__name__)

_queue: queue.Queue[tuple[Callable[..., Any], tuple, dict]] | None = None
_lock = threading.Lock()


def _ensure_worker() -> queue.Queue[tuple[Callable[..., Any], tuple, dict]]:
    global _queue
    with _lock:
        if _queue is None:
            _queue = queue.Queue()
            threading.Thread(
                target=_run, name='clicker-io', daemon=True,
            ).start()
        return _queue


def submit(fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> None:
    """Run *fn* on the shared I/O worker thread."""
    _ensure_worker().put((fn, args, kwargs))


def _run() -> None:
    assert _queue is not None
    while True:
        fn, args, kwargs = _queue.get()
        try:
            fn(*args, **kwargs)
        except Exception:
            log.exception('io_worker: %s failed', getattr(fn, '__name__', fn))
        finally:
            _queue.task_done()
