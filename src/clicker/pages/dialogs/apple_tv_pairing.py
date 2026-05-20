"""
pages/dialogs/apple_tv_pairing.py — ClickerAppleTVPairingDialog

PIN-based pairing with an Apple TV via the pyatv library.
"""

from __future__ import annotations

import asyncio
import logging
import threading
from typing import Callable

from gi.repository import Adw, GLib, Gtk

from clicker.async_loop import run_async
from clicker.devices.apple_tv import _pyatv_protocol, resolve_config
from clicker.devices.base import StreamingDevice
from clicker.i18n import _

log = logging.getLogger(__name__)


def _pyatv_available() -> bool:
    try:
        import pyatv  # noqa: F401
        return True
    except ImportError:
        return False


async def _coro_start_pairing(device: StreamingDevice, atv_proto: str):
    """Targeted scan, then begin pairing on the requested protocol.

    Returns the PairingHandler, ready to accept a PIN.
    """
    import pyatv
    config = await resolve_config(
        host=device.host,
        identifier=device.extra.get('identifier'),
    )
    protocol = _pyatv_protocol(atv_proto)
    if protocol is None:
        raise RuntimeError(f'unsupported Apple TV protocol: {atv_proto}')
    loop = asyncio.get_event_loop()
    pairing = await pyatv.pair(config, protocol, loop)
    await pairing.begin()
    return pairing


async def _coro_finish_pairing(pairing, pin: str) -> str | None:
    """Submit PIN, return the credentials blob or None on failure."""
    pairing.pin(pin)
    await pairing.finish()
    creds = pairing.service.credentials if pairing.has_paired else None
    await pairing.close()
    return creds


async def _coro_close_pairing(pairing) -> None:
    try:
        await pairing.close()
    except Exception:
        log.exception('apple_tv_pairing: close error')


@Gtk.Template(resource_path='/land/rob/clicker/ui/apple-tv-pairing-dialog.ui')
class ClickerAppleTVPairingDialog(Adw.Dialog):
    """Walks the user through Apple TV pairing via pyatv."""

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
        self._pairing   = None
        self._atv_proto = device.extra.get('atv_protocol', 'companion')

        # device.name comes from the Apple TV's mDNS broadcast —
        # escape it before interpolating into a markup string or any
        # device with `&`, `<`, or `>` in its name breaks Pango parsing.
        name = GLib.markup_escape_text(device.name)
        self.status_label.set_markup(
            _('Pair <b>Clicker</b> with <b>{name}</b>.\n\n'
              'A PIN will appear on your Apple TV.').format(name=name)
        )

    # ------------------------------------------------------------------ #
    # Template callbacks
    # ------------------------------------------------------------------ #

    @Gtk.Template.Callback()
    def on_cancel_clicked(self, _btn: Gtk.Button) -> None:
        pairing = self._pairing
        self._pairing = None
        if pairing is not None:
            try:
                run_async(_coro_close_pairing(pairing))
            except Exception:
                log.exception('apple_tv_pairing: cancel close error')
        self.close()

    @Gtk.Template.Callback()
    def on_start_clicked(self, _btn: Gtk.Button) -> None:
        if not _pyatv_available():
            self._set_error(
                _('Apple TV support is not available in this build.')
            )
            return

        atv_proto = self._atv_proto
        if atv_proto == 'dmap':
            self._set_error(
                _('This Apple TV uses Home Sharing, which Clicker '
                  "doesn't support. Use a 4th-gen or newer Apple TV.")
            )
            return

        self.start_button.set_visible(False)
        self._show_spinner(_('Starting pairing process…'))

        def _start() -> None:
            try:
                pairing = run_async(
                    _coro_start_pairing(self.device, atv_proto)
                ).result(timeout=20)
                self._pairing = pairing
                GLib.idle_add(self._show_pin_entry)
            except Exception as exc:
                log.exception('apple_tv_pairing: start failed')
                GLib.idle_add(self._set_error, str(exc))

        threading.Thread(target=_start, daemon=True).start()

    @Gtk.Template.Callback()
    def on_submit_clicked(self, _btn: Gtk.Button) -> None:
        pin = self.pin_row.get_text().strip()
        if not pin or self._pairing is None:
            return

        self.submit_button.set_sensitive(False)
        self.pin_row.set_sensitive(False)
        self._show_spinner(_('Verifying PIN…'))

        pairing = self._pairing
        atv_proto = self._atv_proto

        def _send() -> None:
            try:
                creds = run_async(
                    _coro_finish_pairing(pairing, pin)
                ).result(timeout=20)
                if creds:
                    GLib.idle_add(self._pairing_done, {atv_proto: creds})
                else:
                    GLib.idle_add(
                        self._set_error,
                        _('Pairing failed — wrong PIN?'),
                    )
            except Exception as exc:
                log.exception('apple_tv_pairing: finish failed')
                GLib.idle_add(self._set_error, str(exc))
            finally:
                self._pairing = None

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
        self.status_label.set_text(_('Enter the PIN shown on your Apple TV:'))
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
            '<b>{}</b> {}'.format(
                GLib.markup_escape_text(_('Error:')),
                GLib.markup_escape_text(message),
            )
        )
        self.start_button.set_visible(True)
        self.pin_row.set_visible(False)
        self.pin_row.set_sensitive(True)
        self.submit_button.set_visible(False)
        self.submit_button.set_sensitive(True)
