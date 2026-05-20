"""
devices/android_tv.py — Android TV / Google TV client.

Uses androidtvremote2 (pip install androidtvremote2).
No ADB or developer options required.
"""

from __future__ import annotations

import asyncio
import json
import os
import urllib.parse

from gi.repository import GLib as _GLib
from gi.repository import Gio

from clicker.async_loop import run_async
from clicker.const import APP_ID, APP_NAME
from clicker.devices.base import BaseClient, StreamingApp, StreamingDevice

import logging

log = logging.getLogger(__name__)

# Cert files stored in the user data dir — writable in Flatpak and system installs
_DATA_DIR  = os.path.join(_GLib.get_user_data_dir(), 'clicker')
_CERT_FILE = os.path.join(_DATA_DIR, 'androidtv_cert.pem')
_KEY_FILE  = os.path.join(_DATA_DIR, 'androidtv_key.pem')
_PAIRED_HOSTS_KEY = 'android-tv-paired-hosts'


def _paired_hosts_settings() -> Gio.Settings:
    return Gio.Settings(schema_id=APP_ID)


def paired_hosts_from_json(raw: str) -> set[str]:
    """Parse the GSettings JSON host list (unit-testable)."""
    try:
        hosts = json.loads(raw or '[]')
        return {h for h in hosts if isinstance(h, str) and h}
    except (json.JSONDecodeError, TypeError):
        return set()


def paired_hosts_to_json(hosts: set[str]) -> str:
    return json.dumps(sorted(hosts))


def load_paired_hosts() -> set[str]:
    raw = _paired_hosts_settings().get_string(_PAIRED_HOSTS_KEY)
    return paired_hosts_from_json(raw)


def mark_host_paired(host: str) -> None:
    hosts = load_paired_hosts()
    hosts.add(host)
    _paired_hosts_settings().set_string(_PAIRED_HOSTS_KEY, paired_hosts_to_json(hosts))


def unpair_host(host: str) -> None:
    hosts = load_paired_hosts()
    if host in hosts:
        hosts.remove(host)
        _paired_hosts_settings().set_string(_PAIRED_HOSTS_KEY, paired_hosts_to_json(hosts))


def has_client_certificate() -> bool:
    return os.path.exists(_CERT_FILE) and os.path.exists(_KEY_FILE)


COMMON_APPS: list[StreamingApp] = sorted([
    StreamingApp('com.netflix.ninja',                 'Netflix'),
    StreamingApp('com.amazon.amazonvideo.livingroom', 'Prime Video'),
    StreamingApp('com.disney.disneyplus',             'Disney+'),
    StreamingApp('com.hulu.plus',                     'Hulu'),
    StreamingApp('com.google.android.youtube.tv',     'YouTube'),
    StreamingApp('com.google.android.youtube.tvkids', 'YouTube Kids'),
    StreamingApp('com.plexapp.android',               'Plex'),
    StreamingApp('com.apple.atve.androidtv.appletv',  'Apple TV+'),
    StreamingApp('com.max.android.tv',                'Max'),
    StreamingApp('com.peacocktv.peacockandroid',       'Peacock'),
    StreamingApp('com.paramountplus.tv',               'Paramount+'),
    StreamingApp('tv.twitch.android.app',              'Twitch'),
    StreamingApp('com.spotify.tv.android',             'Spotify'),
    StreamingApp('com.tubitv',                         'Tubi'),
    StreamingApp('com.crunchyroll.crunchyroid',        'Crunchyroll'),
    StreamingApp('org.xbmc.kodi',                      'Kodi'),
    StreamingApp('org.videolan.vlc',                   'VLC'),
    StreamingApp('com.android.vending',                'Play Store'),
], key=lambda a: a.name.lower())


class AndroidTVClient(BaseClient):
    """Controls Android TV / Google TV via androidtvremote2 (no ADB needed)."""

    KEYMAP: dict[str, str] = {
        'up':             'KEYCODE_DPAD_UP',
        'down':           'KEYCODE_DPAD_DOWN',
        'left':           'KEYCODE_DPAD_LEFT',
        'right':          'KEYCODE_DPAD_RIGHT',
        'select':         'KEYCODE_DPAD_CENTER',
        'back':           'KEYCODE_BACK',
        'home':           'KEYCODE_HOME',
        'options':        'KEYCODE_MENU',
        'play_pause':     'KEYCODE_MEDIA_PLAY_PAUSE',
        'rewind':         'KEYCODE_MEDIA_REWIND',
        'fast_forward':   'KEYCODE_MEDIA_FAST_FORWARD',
        'instant_replay': 'KEYCODE_MEDIA_SKIP_BACKWARD',
        'volume_up':      'KEYCODE_VOLUME_UP',
        'volume_down':    'KEYCODE_VOLUME_DOWN',
        'mute':           'KEYCODE_VOLUME_MUTE',
        'channel_up':     'KEYCODE_CHANNEL_UP',
        'channel_down':   'KEYCODE_CHANNEL_DOWN',
        'search':         'KEYCODE_SEARCH',
        'power':          'KEYCODE_POWER',
    }
    _DIGIT_KC = [
        'KEYCODE_0', 'KEYCODE_1', 'KEYCODE_2', 'KEYCODE_3', 'KEYCODE_4',
        'KEYCODE_5', 'KEYCODE_6', 'KEYCODE_7', 'KEYCODE_8', 'KEYCODE_9',
    ]

    def __init__(self, device: StreamingDevice) -> None:
        super().__init__(device)
        self._remote = None
        # Stateful protocol: need an explicit connect_sync() before sends.
        self._connected = False

    def supports(self, action: str) -> bool:
        if action in ('text', 'apps'):
            return True
        if self._is_digit_action(action):
            return True
        if action in ('channel_up', 'channel_down'):
            # Protocol can't tell a streamer from an Android TV-set, so hide
            # the buttons unconditionally — d-pad inside live-TV apps still
            # works.
            return False
        return super().supports(action)

    @property
    def library_available(self) -> bool:
        try:
            import androidtvremote2  # noqa: F401
            return True
        except ImportError:
            return False

    @property
    def is_paired(self) -> bool:
        paired = has_client_certificate() and self.device.host in load_paired_hosts()
        log.debug(
            'android_tv: is_paired=%s host=%s cert=%s',
            paired, self.device.host, _CERT_FILE,
        )
        return paired

    def _new_remote(self):
        """
        Create a fresh AndroidTVRemote instance.
        Must be called from within a coroutine running on the async loop
        so that asyncio.get_event_loop() / get_running_loop() succeed.
        """
        from androidtvremote2 import AndroidTVRemote
        loop = asyncio.get_event_loop()
        log.debug(f'android_tv: creating AndroidTVRemote on loop {id(loop)} '
                  f'host={self.device.host} cert={_CERT_FILE}')
        return AndroidTVRemote(
            client_name=APP_NAME,
            certfile=_CERT_FILE,
            keyfile=_KEY_FILE,
            host=self.device.host,
        )

    # ------------------------------------------------------------------
    # Pairing
    # ------------------------------------------------------------------

    async def _coro_start_pairing(self):
        log.debug('android_tv: _coro_start_pairing started')
        os.makedirs(_DATA_DIR, exist_ok=True)
        remote = self._new_remote()
        log.debug('android_tv: generating cert if missing')
        await remote.async_generate_cert_if_missing()
        log.debug('android_tv: starting pairing handshake')
        await remote.async_start_pairing()
        log.debug('android_tv: pairing handshake started — TV should show PIN')
        return remote

    def start_pairing_sync(self):
        """Start the pairing handshake. TV will display a PIN. Blocks."""
        log.debug('android_tv: start_pairing_sync called')
        return run_async(self._coro_start_pairing()).result(timeout=20)

    @staticmethod
    def finish_pairing_sync(remote, pin: str) -> None:
        """Complete pairing with the PIN shown on the TV. Blocks."""
        log.debug(f'android_tv: finish_pairing_sync pin={pin!r}')
        run_async(remote.async_finish_pairing(pin)).result(timeout=15)
        log.debug('android_tv: pairing complete')

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    async def _coro_connect(self) -> None:
        log.debug('android_tv: _coro_connect started')
        self._remote = self._new_remote()
        await self._remote.async_connect()
        self._connected = True
        mark_host_paired(self.device.host)
        log.debug('android_tv: connected successfully')

    def connect_sync(self) -> None:
        """Open the control connection. Raises CannotConnect / InvalidAuth."""
        log.debug('android_tv: connect_sync called')
        run_async(self._coro_connect()).result(timeout=10)

    def disconnect(self) -> None:
        log.debug('android_tv: disconnect called')
        if self._remote:
            try:
                run_async(self._remote.async_disconnect()).result(timeout=2)
            except Exception:
                log.exception('android_tv: disconnect error')
        self._connected = False
        self._remote = None

    def reconnect(self) -> bool:
        try:
            self.disconnect()
            self.connect_sync()
            return True
        except Exception:
            log.exception('android_tv: reconnect failed')
            return False

    # ------------------------------------------------------------------
    # BaseClient interface
    # ------------------------------------------------------------------

    def keypress(self, action: str) -> None:
        if not self._connected or self._remote is None:
            log.debug(f'android_tv: keypress dropped (not connected): {action}')
            return
        try:
            if action.startswith('digit_'):
                self._remote.send_key_command(self._DIGIT_KC[int(action[6:])])
            elif action.startswith('text_'):
                self._remote.send_text(urllib.parse.unquote(action[5:]))
            else:
                kc = self.KEYMAP.get(action)
                if kc:
                    log.debug(f'android_tv: keypress {action} -> {kc}')
                    self._remote.send_key_command(kc)
        except Exception:
            log.exception(f'android_tv: keypress error ({action})')
            self._notify_disconnect()

    def get_apps(self) -> list[StreamingApp]:
        return COMMON_APPS

    def launch_app(self, app_id: str) -> bool:
        if not self._connected or self._remote is None:
            return False
        try:
            log.debug(f'android_tv: launching {app_id}')
            self._remote.send_launch_app_command(app_id)
            return True
        except Exception:
            log.exception(f'android_tv: launch error ({app_id})')
            self._notify_disconnect()
            return False
