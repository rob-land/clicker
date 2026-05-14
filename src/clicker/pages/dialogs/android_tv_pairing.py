"""
pages/dialogs/android_tv_pairing.py — ClickerAndroidTVPairingDialog

PIN-based pairing with an Android TV / Google TV device via the
androidtvremote2 library.  The dialog walks the user through:
  1. Generating TLS certificates (once, on first pair)
  2. Initiating the pairing handshake  →  TV shows a PIN
  3. User enters the PIN  →  pairing completes
"""

from __future__ import annotations

import threading
from typing import Callable

from gi.repository import Adw, GLib, Gtk


from clicker.devices.base import StreamingDevice

import logging

log = logging.getLogger(__name__)


@Gtk.Template(resource_path='/land/rob/clicker/ui/android-tv-pairing-dialog.ui')
class ClickerAndroidTVPairingDialog(Adw.Dialog):
    """Walks the user through Android TV pairing."""

    __gtype_name__ = 'ClickerAndroidTVPairingDialog'

    status_label:  Gtk.Label    = Gtk.Template.Child()
    spinner:       Gtk.Spinner  = Gtk.Template.Child()
    pin_row:       Adw.EntryRow = Gtk.Template.Child()
    cancel_button: Gtk.Button   = Gtk.Template.Child()
    start_button:  Gtk.Button   = Gtk.Template.Child()
    submit_button: Gtk.Button   = Gtk.Template.Child()

    def __init__(
        self,
        device: StreamingDevice,
        on_paired: Callable[[], None],
    ) -> None:
        super().__init__()
        self.device     = device
        self._on_paired = on_paired
        self._remote    = None   # androidtvremote2 instance during pairing

        # device.name comes from the TV's mDNS broadcast — escape it
        # before interpolating into a markup string or a "Living Room
        # (Den & Office)" device breaks Pango's parser.
        self.status_label.set_markup(
            f'Pair <b>Clicker</b> with <b>{GLib.markup_escape_text(device.name)}</b>.\n\n'
            'A PIN will appear on your TV screen.'
        )

    # ------------------------------------------------------------------ #
    # Template callbacks
    # ------------------------------------------------------------------ #

    @Gtk.Template.Callback()
    def on_cancel_clicked(self, _btn: Gtk.Button) -> None:
        self.close()

    @Gtk.Template.Callback()
    def on_start_clicked(self, _btn: Gtk.Button) -> None:
        try:
            import androidtvremote2  # noqa: F401
        except ImportError:
            self._set_error(
                'Android TV support is not available in this build.'
            )
            return

        self.start_button.set_visible(False)
        self._show_spinner('Generating certificate and connecting\u2026')

        from clicker.devices.android_tv import AndroidTVClient
        client = AndroidTVClient(self.device)

        def _start() -> None:
            try:
                log.debug('pairing_dialog: calling start_pairing_sync')
                remote = client.start_pairing_sync()
                self._remote = remote
                log.debug('pairing_dialog: start_pairing_sync returned OK')
                GLib.idle_add(self._show_pin_entry)
            except Exception as exc:
                log.exception('pairing_dialog: start_pairing_sync failed')
                GLib.idle_add(self._set_error, str(exc))

        threading.Thread(target=_start, daemon=True).start()

    @Gtk.Template.Callback()
    def on_submit_clicked(self, _btn: Gtk.Button) -> None:
        pin = self.pin_row.get_text().strip()
        if not pin or self._remote is None:
            return

        self.submit_button.set_sensitive(False)
        self.pin_row.set_sensitive(False)
        self._show_spinner('Verifying PIN\u2026')

        remote = self._remote

        def _finish() -> None:
            try:
                log.debug(f'pairing_dialog: calling finish_pairing_sync pin={pin!r}')
                from clicker.devices.android_tv import AndroidTVClient
                AndroidTVClient.finish_pairing_sync(remote, pin)
                log.debug('pairing_dialog: finish_pairing_sync returned OK')
                GLib.idle_add(self._pairing_done)
            except Exception as exc:
                log.exception('pairing_dialog: finish_pairing_sync failed')
                GLib.idle_add(
                    self._set_error,
                    f'Pairing failed: {exc}\n\nTry again with the correct PIN.',
                )

        threading.Thread(target=_finish, daemon=True).start()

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
        self.status_label.set_text('Enter the PIN shown on your TV:')
        self.pin_row.set_visible(True)
        self.submit_button.set_visible(True)
        self.pin_row.grab_focus()

    def _pairing_done(self) -> None:
        self._on_paired()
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
