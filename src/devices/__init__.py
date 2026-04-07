"""devices/__init__.py — public API and client factory."""

from clicker.devices.base import (
    BaseClient,
    DeviceProtocol,
    PROTOCOL_ICONS,
    PROTOCOL_LABELS,
    StreamingApp,
    StreamingDevice,
)
from clicker.devices.android_tv import AndroidTVClient
from clicker.devices.apple_tv   import AppleTVClient
from clicker.devices.roku       import RokuClient

__all__ = [
    'BaseClient',
    'DeviceProtocol',
    'PROTOCOL_ICONS',
    'PROTOCOL_LABELS',
    'StreamingApp',
    'StreamingDevice',
    'make_client',
]

_REGISTRY = {
    DeviceProtocol.ROKU:       RokuClient,
    DeviceProtocol.ANDROID_TV: AndroidTVClient,
    DeviceProtocol.APPLE_TV:   AppleTVClient,
}


def make_client(device: StreamingDevice) -> BaseClient:
    return _REGISTRY[device.protocol](device)
