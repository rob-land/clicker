"""
devices/base.py — shared data types and abstract base client.

Abstract action strings:
  Navigation : up · down · left · right · select
  System     : back · home · options · power
  Media      : play_pause · rewind · fast_forward · instant_replay
  Volume     : volume_up · volume_down · mute
  Channel    : channel_up · channel_down · search
  Digits     : digit_0 … digit_9
  Text       : text_<url-encoded string>
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class DeviceProtocol(Enum):
    ROKU       = 'roku'
    ANDROID_TV = 'android_tv'
    APPLE_TV   = 'apple_tv'


PROTOCOL_LABELS: dict[DeviceProtocol, str] = {
    DeviceProtocol.ROKU:       'Roku',
    DeviceProtocol.ANDROID_TV: 'Android TV / Google TV',
    DeviceProtocol.APPLE_TV:   'Apple TV',
}


def protocol_label(protocol: DeviceProtocol) -> str:
    """Return a translated protocol name for UI display."""
    from clicker.i18n import _
    return _(PROTOCOL_LABELS[protocol])

PROTOCOL_ICONS: dict[DeviceProtocol, str] = {
    DeviceProtocol.ROKU:       'tv-symbolic',
    DeviceProtocol.ANDROID_TV: 'phone-symbolic',
    DeviceProtocol.APPLE_TV:   'computer-symbolic',
}

_DEFAULT_PORTS: dict[DeviceProtocol, int] = {
    DeviceProtocol.ROKU:       8060,
    DeviceProtocol.ANDROID_TV: 6466,
    DeviceProtocol.APPLE_TV:   7000,
}


@dataclass
class StreamingDevice:
    name:     str
    host:     str
    protocol: DeviceProtocol
    port:     int  = 0
    model:    str  = ''
    serial:   str  = ''
    extra:    dict = field(default_factory=dict)

    def effective_port(self) -> int:
        return self.port or _DEFAULT_PORTS[self.protocol]

    def to_dict(self) -> dict:
        return {
            'name':     self.name,
            'host':     self.host,
            'protocol': self.protocol.value,
            'port':     self.port,
            'model':    self.model,
            'serial':   self.serial,
            'extra':    self.extra,
        }

    @staticmethod
    def from_dict(d: dict) -> 'StreamingDevice':
        d = dict(d)
        d['protocol'] = DeviceProtocol(d.pop('protocol'))
        return StreamingDevice(**d)


@dataclass
class StreamingApp:
    app_id:  str
    name:    str
    version: str = ''
    pixbuf:  Optional[object] = field(default=None, repr=False)


class BaseClient(ABC):
    # Maps abstract action strings to protocol-specific keys.
    # Subclasses override; entries with a falsy value (None / '') count as
    # unsupported so the UI can hide the corresponding button.
    KEYMAP: dict[str, str | None] = {}

    def __init__(self, device: StreamingDevice) -> None:
        self.device = device
        # True until a network operation has failed; flipping to False
        # surfaces a "Lost connection" toast via on_disconnect. Stateful
        # subclasses (AndroidTVClient) override the initial value.
        self._connected: bool = True
        self.on_disconnect: Callable[[], None] | None = None

    @abstractmethod
    def keypress(self, action: str) -> None: ...

    def _notify_disconnect(self) -> None:
        """Fire on_disconnect at most once until reconnect() succeeds."""
        if not self._connected:
            return
        self._connected = False
        if self.on_disconnect is not None:
            from gi.repository import GLib
            GLib.idle_add(self.on_disconnect)

    def reconnect(self) -> bool:
        """Try to restore connectivity. True on success.

        Default uses ping(); stateful subclasses override.
        """
        if self.ping():
            self._connected = True
            return True
        return False

    def supports(self, action: str) -> bool:
        """Return True if this device meaningfully responds to *action*.

        Two virtual actions augment the KEYMAP:
          - ``text`` — device accepts arbitrary typed text (keyboard dialog)
          - ``apps`` — device exposes an installed-apps list (Channels tab)
        """
        if action in ('text', 'apps'):
            return False
        if self._is_digit_action(action):
            return False
        return bool(self.KEYMAP.get(action))

    def get_apps(self) -> list[StreamingApp]:
        return []

    def launch_app(self, app_id: str) -> bool:
        """Launch *app_id*. Return True on success."""
        return False

    @staticmethod
    def _is_digit_action(action: str) -> bool:
        return (
            action.startswith('digit_')
            and len(action) == 7
            and action[6].isdigit()
        )

    def ping(self) -> bool:
        return False
