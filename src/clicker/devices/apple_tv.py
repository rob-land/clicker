"""
devices/apple_tv.py — Apple TV client via the pyatv library.

Holds a persistent pyatv connection on the shared asyncio loop; each
keypress is a single method call instead of a fresh ``atvremote``
subprocess. Pairing lives in pages/dialogs/apple_tv_pairing.py.
"""

from __future__ import annotations

import asyncio
import logging
import urllib.parse

from clicker.async_loop import run_async
from clicker.devices.base import BaseClient, StreamingApp, StreamingDevice

log = logging.getLogger(__name__)


def _pyatv_protocol(name: str):
    """Map our 'companion'/'mrp'/'airplay'/'dmap' string to pyatv Protocol."""
    import pyatv.const
    return {
        'companion': pyatv.const.Protocol.Companion,
        'mrp':       pyatv.const.Protocol.MRP,
        'airplay':   pyatv.const.Protocol.AirPlay,
        'dmap':      pyatv.const.Protocol.DMAP,
    }.get(name)


async def resolve_config(host: str, identifier: str | None, timeout: int = 4):
    """Targeted mDNS lookup for an Apple TV by host (+ optional identifier).

    Shared with the pairing dialog so both code paths build configs the
    same way.
    """
    import pyatv
    loop = asyncio.get_event_loop()
    configs = await pyatv.scan(
        loop=loop,
        timeout=timeout,
        hosts=[host],
        identifier=identifier or None,
    )
    if not configs:
        raise RuntimeError(f'No Apple TV found at {host}')
    return configs[0]


class AppleTVClient(BaseClient):
    """Controls an Apple TV via pyatv's library API (no subprocess)."""

    # action → method name on atv.remote_control (None ⇒ unsupported)
    KEYMAP: dict[str, str | None] = {
        'up':             'up',
        'down':           'down',
        'left':           'left',
        'right':          'right',
        'select':         'select',
        'back':           'menu',
        'home':           'home',
        'options':        'top_menu',
        'play_pause':     'play_pause',
        'rewind':         'skip_backward',
        'fast_forward':   'skip_forward',
        'instant_replay': None,
        'volume_up':      'volume_up',
        'volume_down':    'volume_down',
        'channel_up':     'channel_up',
        'channel_down':   'channel_down',
        'search':         None,
        'mute':           None,
        # Power maps to the Power interface, not RemoteControl — handled
        # explicitly in keypress(). Listed here so supports() finds it.
        'power':          'turn_off',
    }

    def __init__(self, device: StreamingDevice) -> None:
        super().__init__(device)
        self._creds: dict = device.extra.get('credentials', {})
        self._atv = None
        # Stateful — needs an explicit connect_sync() before sends work.
        self._connected = False

    # ------------------------------------------------------------------
    # Capability gates
    # ------------------------------------------------------------------

    @property
    def library_available(self) -> bool:
        try:
            import pyatv  # noqa: F401
            return True
        except ImportError:
            return False

    @property
    def is_paired(self) -> bool:
        return bool(self._creds.get('companion') or self._creds.get('mrp'))

    def supports(self, action: str) -> bool:
        # Apps and text input go through the Companion interface.
        if action in ('apps', 'text'):
            return bool(self._creds.get('companion'))
        if action == 'instant_replay':
            # Hidden duplicate of rewind (both map to skip_backward).
            return False
        return super().supports(action)

    # ------------------------------------------------------------------
    # Connection
    # ------------------------------------------------------------------

    async def _coro_connect(self) -> None:
        import pyatv
        import pyatv.const
        config = await resolve_config(
            host=self.device.host,
            identifier=self.device.extra.get('identifier'),
        )
        for service in config.services:
            proto = service.protocol
            if proto == pyatv.const.Protocol.Companion and self._creds.get('companion'):
                service.credentials = self._creds['companion']
            elif proto == pyatv.const.Protocol.MRP and self._creds.get('mrp'):
                service.credentials = self._creds['mrp']
            elif proto == pyatv.const.Protocol.AirPlay and self._creds.get('airplay'):
                service.credentials = self._creds['airplay']
        loop = asyncio.get_event_loop()
        self._atv = await pyatv.connect(config, loop)
        self._connected = True
        log.debug('apple_tv: connected to %s', self.device.host)

    def connect_sync(self) -> None:
        run_async(self._coro_connect()).result(timeout=15)

    def disconnect(self) -> None:
        atv = self._atv
        self._atv = None
        self._connected = False
        if atv is not None:
            try:
                atv.close()
            except Exception:
                log.exception('apple_tv: close error')

    def reconnect(self) -> bool:
        try:
            self.disconnect()
            self.connect_sync()
            return True
        except Exception:
            log.exception('apple_tv: reconnect failed')
            return False

    # ------------------------------------------------------------------
    # BaseClient interface
    # ------------------------------------------------------------------

    def keypress(self, action: str) -> None:
        if not self._connected or self._atv is None:
            return
        try:
            if action == 'power':
                self._run(self._atv.power.turn_off())
                return
            if action.startswith('text_'):
                text = urllib.parse.unquote(action[5:])
                self._run(self._atv.keyboard.text_set(text))
                return
            method_name = self.KEYMAP.get(action)
            if not method_name:
                return
            method = getattr(self._atv.remote_control, method_name)
            self._run(method())
        except Exception:
            log.exception(f'apple_tv: keypress error ({action})')
            self._notify_disconnect()

    def get_apps(self) -> list[StreamingApp]:
        if not self._connected or self._atv is None:
            return []
        try:
            apps = self._run(self._atv.apps.app_list(), timeout=10)
            return sorted(
                [StreamingApp(app_id=a.identifier, name=a.name) for a in apps],
                key=lambda a: a.name.lower(),
            )
        except Exception:
            log.exception('apple_tv: app_list error')
            return []

    def launch_app(self, app_id: str) -> bool:
        if not self._connected or self._atv is None:
            return False
        try:
            self._run(self._atv.apps.launch_app(app_id), timeout=8)
            return True
        except Exception:
            log.exception('apple_tv: launch error')
            self._notify_disconnect()
            return False

    def ping(self) -> bool:
        # We hold a persistent connection; "alive" maps to "connected".
        return self._connected and self._atv is not None

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _run(self, coro, timeout: float = 4.0):
        return run_async(coro).result(timeout=timeout)
