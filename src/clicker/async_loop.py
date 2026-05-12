"""
async_loop.py — a persistent asyncio event loop running on a daemon thread.

androidtvremote2 is fully async; we bridge it to the GTK/GLib main loop by
running coroutines on this background loop via run_async().

Critical: asyncio.set_event_loop() is called on the background thread so that
library code using asyncio.get_event_loop() (rather than get_running_loop())
works correctly on Python 3.12+.
"""

import asyncio
import threading
from typing import Optional

import logging

log = logging.getLogger(__name__)


_loop:   Optional[asyncio.AbstractEventLoop] = None
_thread: Optional[threading.Thread]          = None
_lock = threading.Lock()


def _run_loop(loop: asyncio.AbstractEventLoop) -> None:
    """Thread target: set the loop as current for this thread, then run it."""
    asyncio.set_event_loop(loop)
    log.debug('async_loop: background event loop started')
    loop.run_forever()
    log.debug('async_loop: background event loop stopped')


def get_loop() -> asyncio.AbstractEventLoop:
    """Return the shared background event loop, creating it on first call."""
    global _loop, _thread
    with _lock:
        if _loop is None or _loop.is_closed():
            _loop   = asyncio.new_event_loop()
            _thread = threading.Thread(
                target=_run_loop,
                args=(_loop,),
                daemon=True,
                name='clicker-async',
            )
            _thread.start()
            log.debug(f'async_loop: started thread {_thread.name}')
    return _loop


def run_async(coro) -> 'asyncio.Future':
    """
    Schedule *coro* on the background event loop.
    Returns a concurrent.futures.Future; call .result(timeout=N) to block.
    """
    loop = get_loop()
    log.debug(f'async_loop: scheduling coroutine {coro.__qualname__}')
    return asyncio.run_coroutine_threadsafe(coro, loop)
