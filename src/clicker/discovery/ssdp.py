"""
discovery/ssdp.py — Roku device discovery via SSDP multicast.

Sends an M-SEARCH packet to the SSDP multicast group and collects
responses from Roku devices. Each discovered host is then queried via
ECP for a friendly name and model information.
"""

from __future__ import annotations

import re
import socket
import threading
import time
from collections.abc import Callable

from gi.repository import GLib

from clicker.devices.base import DeviceProtocol, StreamingDevice
from clicker.devices.roku import RokuClient

_SSDP_ADDR = '239.255.255.250'
_SSDP_PORT = 1900
_SSDP_MSG  = (
    'M-SEARCH * HTTP/1.1\r\n'
    f'HOST: {_SSDP_ADDR}:{_SSDP_PORT}\r\n'
    'MAN: "ssdp:discover"\r\n'
    'ST: roku:ecp\r\n'
    'MX: 3\r\n'
    '\r\n'
).encode()


def discover(
    callback: Callable[[list[StreamingDevice], bool], None],
    timeout: float = 5.0,
) -> None:
    """
    Discover Roku devices via SSDP in a daemon thread.

    *callback* is called on the GLib main loop with
    (devices_so_far, is_done).  It may be called multiple times as
    devices are found, and once more with is_done=True when the timeout
    expires.
    """
    threading.Thread(target=_run, args=(callback, timeout), daemon=True).start()


def _run(
    callback: Callable[[list[StreamingDevice], bool], None],
    timeout: float,
) -> None:
    found: dict[str, StreamingDevice] = {}

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
    sock.settimeout(timeout)

    try:
        sock.sendto(_SSDP_MSG, (_SSDP_ADDR, _SSDP_PORT))
        deadline = time.monotonic() + timeout

        while time.monotonic() < deadline:
            try:
                data, _ = sock.recvfrom(65_507)
            except TimeoutError:
                break
            except OSError:
                continue

            location = _parse_location(data)
            if not location:
                continue

            m = re.match(r'http://([^:]+):(\d+)', location)
            if not m:
                continue

            host, port = m.group(1), int(m.group(2))
            if host in found:
                continue

            dev = _enrich(StreamingDevice(
                name=host, host=host, port=port, protocol=DeviceProtocol.ROKU
            ))
            found[host] = dev
            GLib.idle_add(callback, list(found.values()), False)

    finally:
        sock.close()

    GLib.idle_add(callback, list(found.values()), True)


def _parse_location(data: bytes) -> str | None:
    for line in data.decode('utf-8', errors='ignore').splitlines():
        if line.upper().startswith('LOCATION:'):
            return line.split(':', 1)[1].strip()
    return None


def _enrich(dev: StreamingDevice) -> StreamingDevice:
    """Query ECP for the device's friendly name and model."""
    try:
        info = RokuClient(dev).get_device_info()
        dev.name   = info.get('friendly-device-name') or info.get('model-name') or dev.host
        dev.model  = info.get('model-name', '')
        dev.serial = info.get('serial-number', '')
    except Exception:
        pass
    return dev
