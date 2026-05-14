"""
pages/dialogs/apple_tv_pairing.py — ClickerAppleTVPairingDialog

PIN-based pairing with an Apple TV device via the atvremote CLI tool
(pyatv).  The dialog walks the user through:
  1. Starting the atvremote pair sub-process  →  TV shows a PIN
  2. User enters the PIN  →  pairing completes and credentials are returned
"""

from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from typing import Callable

from gi.repository import Adw, GLib, Gtk

from clicker.devices.base import StreamingDevice


# pyatv 0.17 prints success as:
#   Pairing seems to have succeeded, yey!
#   You may now use these credentials:
#   <colon-separated hex blob>
# Older versions used "<protocol>: <blob>". Match either.
_SUCCESS_RE = re.compile(r'Pairing seems to have succeeded', re.IGNORECASE)
_CRED_BLOB_RE = re.compile(r'\b([0-9a-fA-F]{32,}(?::[0-9a-fA-F]+)+)\b')


def _extract_credential(output: str) -> str:
    """Return the pyatv credential blob from `atvremote pair` stdout, or ''."""
    if not _SUCCESS_RE.search(output):
        return ''
    m = _CRED_BLOB_RE.search(output)
    return m.group(1) if m else ''


@Gtk.Template(resource_path='/land/rob/clicker/ui/apple-tv-pairing-dialog.ui')
class ClickerAppleTVPairingDialog(Adw.Dialog):
    """Walks the user through Apple TV pairing via pyatv's atvremote."""

    __gtype_name__ = 'ClickerAppleTVPairingDialog'

    status_label:  Gtk.Label    = Gtk.Template.Child()
    spinner:       Gtk.Spinner  = Gtk.Template.Child()
    pin_row:       Adw.EntryRow = Gtk.Template.Child()
    cancel_button: Gtk.Button   = Gtk.Template.Child()
    start_button:  Gtk.Button   = Gtk.Template.Child()
    submit_button: Gtk.Button   = Gtk.Template.Child()

    def __init__(
        self,
        device: StreamingDevice,
        on_paired: Callable[[dict], None],
    ) -> None:
        super().__init__()
        self.device     = device
        self._on_paired = on_paired
        self._proc: subprocess.Popen | None = None
        self._atv_proto = device.extra.get('atv_protocol', 'companion')

        # device.name comes from the Apple TV's mDNS broadcast —
        # escape it before interpolating into a markup string or any
        # device with `&`, `<`, or `>` in its name breaks Pango parsing.
        self.status_label.set_markup(
            f'Pair <b>Clicker</b> with <b>{GLib.markup_escape_text(device.name)}</b>.\n\n'
            'A PIN will appear on your Apple TV.'
        )

    # ------------------------------------------------------------------ #
    # Template callbacks
    # ------------------------------------------------------------------ #

    @Gtk.Template.Callback()
    def on_cancel_clicked(self, _btn: Gtk.Button) -> None:
        if self._proc is not None and self._proc.poll() is None:
            self._proc.terminate()
        self.close()

    @Gtk.Template.Callback()
    def on_start_clicked(self, _btn: Gtk.Button) -> None:
        atvremote = shutil.which('atvremote')
        if not atvremote:
            self._set_error(
                'Apple TV support is not available in this build.'
            )
            return

        atv_proto  = self._atv_proto
        identifier = self.device.extra.get('identifier', '')

        # DMAP (2nd/3rd gen Apple TV via Home Sharing) doesn't use PIN
        # pairing \u2014 it requires an Apple ID Home Sharing username and
        # password, which the dialog doesn't collect. Surface that
        # rather than starting a process that will silently do nothing.
        if atv_proto == 'dmap':
            self._set_error(
                'This Apple TV uses Home Sharing, which Clicker '
                "doesn't support. Use a 4th-gen or newer Apple TV."
            )
            return

        if not identifier:
            self._set_error(
                'Could not determine this Apple TV\u2019s identifier from '
                'mDNS. Try rediscovering it.'
            )
            return

        cmd = [
            atvremote,
            '--id', identifier,
            '--address', self.device.host,
            '--protocol', atv_proto,
            'pair',
        ]

        self.start_button.set_visible(False)
        self._show_spinner('Starting pairing process\u2026')

        def _start() -> None:
            try:
                self._proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    bufsize=0,
                )
                time.sleep(2.0)   # give the TV time to display the PIN
                GLib.idle_add(self._show_pin_entry)
            except Exception as exc:
                GLib.idle_add(self._set_error, str(exc))

        threading.Thread(target=_start, daemon=True).start()

    @Gtk.Template.Callback()
    def on_submit_clicked(self, _btn: Gtk.Button) -> None:
        pin = self.pin_row.get_text().strip()
        if not pin or self._proc is None:
            return

        self.submit_button.set_sensitive(False)
        self.pin_row.set_sensitive(False)
        self._show_spinner('Verifying PIN\u2026')

        proc = self._proc

        atv_proto = self._atv_proto

        def _send() -> None:
            try:
                proc.stdin.write(pin + '\n')
                proc.stdin.flush()
                proc.stdin.close()
                output = proc.stdout.read()
                proc.wait(timeout=20)

                cred = _extract_credential(output)
                if cred:
                    GLib.idle_add(self._pairing_done, {atv_proto: cred})
                else:
                    GLib.idle_add(
                        self._set_error,
                        'Pairing failed — wrong PIN?',
                    )
            except Exception as exc:
                GLib.idle_add(self._set_error, str(exc))

        threading.Thread(target=_send, daemon=True).start()

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #

    def _show_spinner(self, message: str) -> None:
        self.status_label.set_text(message)
        self.status_label.set_use_markup(False)
        self.spinner.set_visible(True)
        self.spinner.start()

    def _show_pin_entry(self) -> None:
        self.spinner.stop()
        self.spinner.set_visible(False)
        self.status_label.set_text('Enter the PIN shown on your Apple TV:')
        self.pin_row.set_visible(True)
        self.submit_button.set_visible(True)
        self.pin_row.grab_focus()

    def _pairing_done(self, creds: dict) -> None:
        self._on_paired(creds)
        self.close()

    def _set_error(self, message: str) -> None:
        self.spinner.stop()
        self.spinner.set_visible(False)
        self.status_label.set_markup(
            f'<b>Error:</b> {GLib.markup_escape_text(message)}'
        )
        self.start_button.set_visible(True)
        self.pin_row.set_visible(False)
        self.pin_row.set_sensitive(True)
        self.submit_button.set_visible(False)
        self.submit_button.set_sensitive(True)
