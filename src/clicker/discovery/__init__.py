"""
discovery/__init__.py — unified device discovery.

Runs Roku SSDP and mDNS discovery in parallel, merging results into
a single stream via the caller's callback.
"""

from __future__ import annotations

import threading
from collections.abc import Callable

from clicker.devices.base import StreamingDevice
from clicker.discovery import mdns, ssdp


def discover_all(
    callback: Callable[[list[StreamingDevice], bool], None],
    timeout: float = 5.0,
) -> None:
    """
    Run all discovery methods concurrently.

    *callback(devices, done)* is invoked on the GLib main loop whenever
    a new device is found.  When all methods have completed, it is called
    once more with done=True.
    """
    all_found: dict[tuple[str, str], StreamingDevice] = {}
    lock        = threading.Lock()
    pending     = [2]   # SSDP + mDNS workers

    def _merge(
        devices: list[StreamingDevice],
        done: bool,
    ) -> bool:
        with lock:
            for dev in devices:
                key = (dev.host, dev.protocol.value)
                all_found[key] = dev
            if done:
                pending[0] -= 1
            all_done = pending[0] <= 0

        callback(list(all_found.values()), all_done)
        return False   # remove GLib idle source

    ssdp.discover(callback=_merge, timeout=timeout)
    mdns.discover(callback=_merge, timeout=timeout)
