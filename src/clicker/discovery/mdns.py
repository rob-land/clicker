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

import logging
import threading
import time
from collections.abc import Callable

from gi.repository import GLib

from clicker.devices.base import DeviceProtocol, StreamingDevice

log = logging.getLogger(__name__)

_SERVICES: list[tuple[str, DeviceProtocol, str | None]] = [
    ('_androidtvremote2._tcp.local.', DeviceProtocol.ANDROID_TV, None),
    ('_androidtvremote._tcp.local.',  DeviceProtocol.ANDROID_TV, None),
    ('_nv_shield_remote._tcp.local.', DeviceProtocol.ANDROID_TV, None),
    ('_mediaremotetv._tcp.local.',    DeviceProtocol.APPLE_TV,   'mrp'),
    ('_companion-link._tcp.local.',   DeviceProtocol.APPLE_TV,   'companion'),
    ('_appletv-v2._tcp.local.',       DeviceProtocol.APPLE_TV,   'dmap'),
]

# Higher = more capable. When one device advertises multiple Apple TV
# services, the most capable one wins so atvremote pair targets the
# right protocol.
_ATV_PROTO_PRIORITY: dict[str, int] = {'companion': 3, 'mrp': 2, 'dmap': 1}


def _decode(raw) -> str:
    if isinstance(raw, bytes):
        return raw.decode('utf-8', errors='ignore')
    return raw or ''


def _apple_tv_identifier(atv_proto: str, instance: str, props: dict) -> str:
    """Best identifier for `atvremote --id` per-service."""
    if atv_proto == 'companion':
        return _decode(props.get(b'rpMRtID', b''))
    if atv_proto == 'mrp':
        # macAddress is textual ("90:dd:5d:ad:28:0b"); BluetoothAddress
        # is 6 raw bytes on tvOS 17+ and decodes to mojibake.
        mac = _decode(props.get(b'macAddress', b''))
        if mac:
            return mac.replace(':', '').upper()
        raw = props.get(b'BluetoothAddress', b'')
        if isinstance(raw, bytes) and len(raw) == 6:
            return raw.hex().upper()
        return _decode(raw).replace(':', '').upper()
    if atv_proto == 'dmap':
        # Instance name on _appletv-v2 is the Home Sharing identifier.
        return instance.split('.')[0]
    return ''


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
        # Print would be invisible under Flatpak's captured stdout;
        # log.warning lands in the rotating log file where users
        # actually look when discovery comes up empty.
        log.warning('zeroconf library not found — '
                    'install with: pip install zeroconf')
        GLib.idle_add(callback, [], True)
        return

    found: dict[tuple[str, str], StreamingDevice] = {}
    lock  = threading.Lock()
    zc    = Zeroconf()

    class _Listener(ServiceListener):
        def __init__(self, default_proto: DeviceProtocol, atv_proto: str | None) -> None:
            self._proto     = default_proto
            self._atv_proto = atv_proto

        def add_service(self, zc: Zeroconf, svc_type: str, name: str) -> None:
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
            if protocol == DeviceProtocol.APPLE_TV and self._atv_proto:
                extra['atv_protocol'] = self._atv_proto
                ident = _apple_tv_identifier(self._atv_proto, name, info.properties or {})
                if ident:
                    extra['identifier'] = ident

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
                existing = found.get(key)
                if existing is None:
                    found[key] = dev
                elif protocol == DeviceProtocol.APPLE_TV:
                    new_pri = _ATV_PROTO_PRIORITY.get(self._atv_proto or '', 0)
                    old_pri = _ATV_PROTO_PRIORITY.get(
                        existing.extra.get('atv_protocol', ''), 0
                    )
                    if new_pri > old_pri:
                        found[key] = dev
                    else:
                        return
                else:
                    return
                GLib.idle_add(callback, list(found.values()), False)

        def update_service(self, *_) -> None:
            pass

        def remove_service(self, *_) -> None:
            pass

    browsers = [
        ServiceBrowser(zc, svc_type, _Listener(protocol, atv_proto))
        for svc_type, protocol, atv_proto in _SERVICES
    ]
    time.sleep(timeout)
    for b in browsers:
        b.cancel()
    zc.close()
    GLib.idle_add(callback, list(found.values()), True)
