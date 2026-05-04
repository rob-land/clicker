"""
discovery/mdns.py — streaming device discovery via mDNS / DNS-SD.

Uses the python-zeroconf library (pip install zeroconf).

Service types:
  _androidtvremote2._tcp  Android TV / Google TV (v2 protocol)
  _androidtvremote._tcp   Android TV legacy v1 (older devices, e.g. Shield)
  _nv_shield_remote._tcp  NVIDIA Shield (older firmware)
  _mediaremotetv._tcp     Apple TV 4 era (MediaRemote protocol)
  _companion-link._tcp    Apple TV modern (tvOS 15+ Companion protocol)
  _appletv-v2._tcp        Apple TV 2nd/3rd gen (DMAP/Home Sharing)
"""

from __future__ import annotations

import threading
import time
from typing import Callable

from gi.repository import GLib

from clicker.devices.base import DeviceProtocol, StreamingDevice

_SERVICES: list[tuple[str, DeviceProtocol]] = [
    ('_androidtvremote2._tcp.local.', DeviceProtocol.ANDROID_TV),
    ('_androidtvremote._tcp.local.',  DeviceProtocol.ANDROID_TV),
    ('_nv_shield_remote._tcp.local.', DeviceProtocol.ANDROID_TV),
    ('_mediaremotetv._tcp.local.',    DeviceProtocol.APPLE_TV),
    ('_companion-link._tcp.local.',   DeviceProtocol.APPLE_TV),
    ('_appletv-v2._tcp.local.',       DeviceProtocol.APPLE_TV),
]


def discover(
    callback: Callable[[list[StreamingDevice], bool], None],
    timeout: float = 5.0,
) -> None:
    threading.Thread(target=_run, args=(callback, timeout), daemon=True).start()


def _run(
    callback: Callable[[list[StreamingDevice], bool], None],
    timeout: float,
) -> None:
    try:
        from zeroconf import ServiceBrowser, ServiceListener, Zeroconf
    except ImportError:
        print('zeroconf library not found — install with: pip install zeroconf')
        GLib.idle_add(callback, [], True)
        return

    found: dict[tuple[str, str], StreamingDevice] = {}
    lock  = threading.Lock()
    zc    = Zeroconf()

    class _Listener(ServiceListener):
        def __init__(self, default_proto: DeviceProtocol) -> None:
            self._proto = default_proto

        def add_service(self, zc: 'Zeroconf', svc_type: str, name: str) -> None:
            info = zc.get_service_info(svc_type, name)
            if not info:
                return
            addresses = info.parsed_scoped_addresses()
            if not addresses:
                return
            host = addresses[0]
            if host.startswith('0.0.0.0') or host.startswith('::'):
                return

            protocol = self._proto
            extra: dict = {}
            if protocol == DeviceProtocol.APPLE_TV and info.properties:
                raw_bt = info.properties.get(b'BluetoothAddress', b'')
                bt = raw_bt.decode('utf-8', errors='ignore') if isinstance(raw_bt, bytes) else raw_bt
                if bt:
                    extra['identifier'] = bt.replace(':', '').upper()

            display_name = (info.server or name.split('.')[0]).rstrip('.')
            dev = StreamingDevice(
                name=display_name,
                host=host,
                protocol=protocol,
                port=info.port or 0,
                extra=extra,
            )
            key = (host, protocol.value)
            with lock:
                if key not in found:
                    found[key] = dev
                    GLib.idle_add(callback, list(found.values()), False)

        def update_service(self, *_) -> None:
            pass

        def remove_service(self, *_) -> None:
            pass

    browsers = [
        ServiceBrowser(zc, svc_type, _Listener(protocol))
        for svc_type, protocol in _SERVICES
    ]
    time.sleep(timeout)
    for b in browsers:
        b.cancel()
    zc.close()
    GLib.idle_add(callback, list(found.values()), True)
