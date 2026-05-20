"""
devices/roku.py — Roku External Control Protocol (ECP) client.
Communicates over plain HTTP on port 8060; no pairing required.
"""

from __future__ import annotations

import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Optional

from gi.repository import GdkPixbuf


from clicker.devices.base import BaseClient, StreamingApp, StreamingDevice

import logging

log = logging.getLogger(__name__)


class RokuClient(BaseClient):
    """Controls a Roku device via the ECP HTTP API."""

    def __init__(self, device: StreamingDevice) -> None:
        super().__init__(device)
        # None = unknown until the first /query/device-info round-trip.
        # Channel ± buttons stay hidden until this flips to True.
        self._is_tv: Optional[bool] = None

    def supports(self, action: str) -> bool:
        if action in ('text', 'apps'):
            return True
        if self._is_digit_action(action):
            return True
        if action in ('channel_up', 'channel_down'):
            return bool(self._is_tv)
        return super().supports(action)

    def fetch_is_tv(self) -> bool:
        """Cache and return whether this Roku is a TV (vs. a streamer).

        Blocks on a /query/device-info round-trip the first time. Safe to
        call from a worker thread.
        """
        if self._is_tv is None:
            info = self.get_device_info()
            self._is_tv = info.get('is-tv', '').lower() == 'true'
        return bool(self._is_tv)

    KEYMAP: dict[str, str] = {
        'up':             'Up',
        'down':           'Down',
        'left':           'Left',
        'right':          'Right',
        'select':         'Select',
        'back':           'Back',
        'home':           'Home',
        'options':        'Info',
        'play_pause':     'Play',
        'rewind':         'Rev',
        'fast_forward':   'Fwd',
        'instant_replay': 'InstantReplay',
        'volume_up':      'VolumeUp',
        'volume_down':    'VolumeDown',
        'mute':           'VolumeMute',
        'channel_up':     'ChannelUp',
        'channel_down':   'ChannelDown',
        'search':         'Search',
        'power':          'Power',
    }

    @property
    def _base(self) -> str:
        return f'http://{self.device.host}:{self.device.effective_port()}'

    def _get(self, path: str, timeout: float = 4.0) -> bytes:
        req = urllib.request.Request(
            self._base + path, headers={'Accept': '*/*'}
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    def _post(self, path: str, data: bytes = b'', timeout: float = 4.0) -> bytes:
        req = urllib.request.Request(
            self._base + path, data=data, method='POST'
        )
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()

    # ------------------------------------------------------------------ #
    # BaseClient interface
    # ------------------------------------------------------------------ #

    def keypress(self, action: str) -> None:
        try:
            if action.startswith('digit_'):
                self._post(f'/keypress/Lit_{action[6:]}')
            elif action.startswith('text_'):
                for ch in urllib.parse.unquote(action[5:]):
                    self._post(f'/keypress/Lit_{urllib.parse.quote(ch, safe="")}')
            else:
                key = self.KEYMAP.get(action)
                if key:
                    self._post(f'/keypress/{key}')
        except Exception:
            log.exception(f'roku: keypress error ({action})')
            self._notify_disconnect()

    def get_apps(self) -> list[StreamingApp]:
        root = ET.fromstring(self._get('/query/apps'))
        apps = [
            StreamingApp(
                app_id=el.get('id', ''),
                name=el.text or '',
                version=el.get('version', ''),
            )
            for el in root.findall('app')
        ]
        return sorted(apps, key=lambda a: a.name.lower())

    def launch_app(self, app_id: str) -> bool:
        try:
            self._post(f'/launch/{app_id}')
            return True
        except Exception:
            log.exception('roku: launch error')
            self._notify_disconnect()
            return False

    def ping(self) -> bool:
        try:
            self._get('/query/device-info', timeout=2.0)
            return True
        except Exception:
            return False

    # ------------------------------------------------------------------ #
    # Roku-specific extras
    # ------------------------------------------------------------------ #

    def get_device_info(self) -> dict[str, str]:
        try:
            root = ET.fromstring(self._get('/query/device-info'))
            return {child.tag: (child.text or '') for child in root}
        except Exception:
            return {}

    def get_icon(self, app: StreamingApp) -> Optional[GdkPixbuf.Pixbuf]:
        try:
            raw = self._get(f'/query/icon/{app.app_id}', timeout=6.0)
            loader = GdkPixbuf.PixbufLoader()
            loader.write(raw)
            loader.close()
            pb = loader.get_pixbuf()
            return pb.scale_simple(72, 72, GdkPixbuf.InterpType.BILINEAR) if pb else None
        except Exception:
            return None
