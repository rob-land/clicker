"""
devices/apple_tv.py — Apple TV client via the atvremote CLI tool.

Install: pip install pyatv
Pairing: handled by the AppleTVPairingDialog in the UI layer.
"""

from __future__ import annotations

import re
import shutil
import subprocess


from clicker.devices.base import BaseClient, StreamingApp, StreamingDevice

import logging

log = logging.getLogger(__name__)


class AppleTVClient(BaseClient):
    """Controls an Apple TV using the atvremote command-line tool (pyatv)."""

    KEYMAP: dict[str, str | None] = {
        'up':             'up',
        'down':           'down',
        'left':           'left',
        'right':          'right',
        'select':         'select',
        'back':           'menu',
        'home':           'home',
        'play_pause':     'play_pause',
        'rewind':         'skip_backward',
        'fast_forward':   'skip_forward',
        'instant_replay': 'skip_backward',
        'power':          'turn_off',
        # Not available via MRP/Companion protocol:
        'channel_up':   None,
        'channel_down': None,
        'search':       None,
        'mute':         None,
        'options':      None,
    }

    def __init__(self, device: StreamingDevice) -> None:
        super().__init__(device)
        self._atvremote = shutil.which('atvremote')
        self._creds: dict = device.extra.get('credentials', {})

    def supports(self, action: str) -> bool:
        if action == 'apps':
            return self.atvremote_available and self.is_paired
        if action == 'instant_replay':
            # Our KEYMAP maps both replay and rewind to skip_backward; hide
            # the duplicate.
            return False
        return super().supports(action)

    @property
    def atvremote_available(self) -> bool:
        return self._atvremote is not None

    @property
    def is_paired(self) -> bool:
        return bool(self._creds.get('mrp') or self._creds.get('companion'))

    def _build_cmd(self, *args) -> list[str]:
        cmd = [self._atvremote, '--address', self.device.host]
        ident = self._creds.get('identifier') or self.device.extra.get('identifier')
        if ident:
            cmd += ['--id', ident]
        for proto in ('mrp', 'airplay', 'companion'):
            if self._creds.get(proto):
                cmd += [f'--{proto}-credentials', self._creds[proto]]
        return cmd + [str(a) for a in args]

    # ------------------------------------------------------------------ #
    # BaseClient interface
    # ------------------------------------------------------------------ #

    def keypress(self, action: str) -> None:
        if not self._atvremote:
            return
        cmd_name = self.KEYMAP.get(action)
        if not cmd_name:
            return
        try:
            # Timeout (= unreachable device) raises and trips
            # _notify_disconnect; a non-zero returncode alone is too
            # noisy (atvremote exits non-zero for many benign reasons).
            subprocess.run(
                self._build_cmd(cmd_name), capture_output=True, timeout=6,
            )
        except Exception:
            log.exception(f'apple_tv: keypress error ({action})')
            self._notify_disconnect()

    def get_apps(self) -> list[StreamingApp]:
        if not self._atvremote or not self.is_paired:
            return []
        try:
            result = subprocess.run(
                self._build_cmd('apps'), capture_output=True, text=True, timeout=15
            )
            if result.returncode != 0:
                return []
            apps = []
            for line in result.stdout.splitlines():
                m = re.search(r'(.+?)\s*[-–]\s*<?([a-zA-Z0-9._-]+)>?\s*$', line.strip())
                if m:
                    name   = m.group(1).strip().lstrip('App:').strip()
                    bundle = m.group(2).strip()
                    if name and bundle:
                        apps.append(StreamingApp(app_id=bundle, name=name))
            return sorted(apps, key=lambda a: a.name.lower())
        except Exception:
            return []

    def launch_app(self, app_id: str) -> bool:
        if not self._atvremote:
            return False
        try:
            result = subprocess.run(
                self._build_cmd('launch_app', app_id),
                capture_output=True,
                timeout=10,
            )
            return result.returncode == 0
        except Exception:
            log.exception('apple_tv: launch error')
            self._notify_disconnect()
            return False

    def reconnect(self) -> bool:
        # Stateless backend (subprocess-per-call). Clear the flag and let
        # the next keypress prove reachability — if it still fails,
        # _notify_disconnect fires again.
        self._connected = True
        return True
