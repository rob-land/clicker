"""
debug.py — application-wide debug logging.

Enabled by passing --debug on the command line.
All modules import this and call debug.log() freely; output is silenced
unless --debug was given.
"""

import sys
import traceback

_enabled: bool = False


def enable() -> None:
    global _enabled
    _enabled = True
    log('debug mode enabled')


def enabled() -> bool:
    return _enabled


def log(message: str) -> None:
    """Print a debug message to stderr if debug mode is on."""
    if _enabled:
        print(f'[clicker] {message}', file=sys.stderr, flush=True)


def exception(message: str, exc: BaseException) -> None:
    """Print an exception with full traceback to stderr."""
    if _enabled:
        print(f'[clicker] {message}', file=sys.stderr, flush=True)
        traceback.print_exception(type(exc), exc, exc.__traceback__, file=sys.stderr)
    else:
        print(f'[clicker] Error: {exc}', file=sys.stderr, flush=True)
