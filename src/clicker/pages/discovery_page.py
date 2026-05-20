"""
pages/discovery_page.py — ClickerDiscoveryPage
"""

from __future__ import annotations

import ipaddress
import json

from gi.repository import Adw, Gio, GObject, Gtk

from clicker.const import APP_ID
from clicker.devices.base import (
    PROTOCOL_ICONS,
    DeviceProtocol,
    StreamingDevice,
    protocol_label,
)
from clicker.discovery import discover_all
from clicker.i18n import _


class _DeviceRow(Adw.ActionRow):
    __gtype_name__ = 'ClickerDeviceRow'

    def __init__(self, device: StreamingDevice, *, live: bool) -> None:
        super().__init__()
        self.device = device
        self.set_title(device.name)

        parts = [protocol_label(device.protocol)]
        if device.model:
            parts.append(device.model)
        parts.append(device.host)
        self.set_subtitle('  •  '.join(parts))

        icon = Gtk.Image.new_from_icon_name(PROTOCOL_ICONS[device.protocol])
        icon.set_pixel_size(32)
        icon.add_css_class('dim-label')
        self.add_prefix(icon)

        if device.protocol == DeviceProtocol.APPLE_TV:
            from clicker.devices.apple_tv import AppleTVClient
            if not AppleTVClient(device).is_paired:
                self._add_pair_badge()
        elif device.protocol == DeviceProtocol.ANDROID_TV:
            from clicker.devices.android_tv import AndroidTVClient
            if not AndroidTVClient(device).is_paired:
                self._add_pair_badge()

        self._offline_label = Gtk.Label(label=_('Offline'))
        self._offline_label.add_css_class('caption')
        self._offline_label.add_css_class('dim-label')
        self.add_suffix(self._offline_label)

        self.add_suffix(Gtk.Image.new_from_icon_name('go-next-symbolic'))
        self.set_activatable(True)

        self.set_live(live)

    def _add_pair_badge(self) -> None:
        badge = Gtk.Label(label=_('Pair Required'))
        badge.add_css_class('caption')
        badge.add_css_class('accent')
        self.add_suffix(badge)

    def set_live(self, live: bool) -> None:
        self._offline_label.set_visible(not live)
        if live:
            self.remove_css_class('dim-label')
        else:
            self.add_css_class('dim-label')


@Gtk.Template(resource_path='/land/rob/clicker/ui/discovery-page.ui')
class ClickerDiscoveryPage(Gtk.Box):
    __gtype_name__ = 'ClickerDiscoveryPage'
    __gsignals__ = {
        'device-selected': (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    search_indicator:    Gtk.Box                = Gtk.Template.Child()
    spinner:             Gtk.Spinner            = Gtk.Template.Child()
    search_label:        Gtk.Label              = Gtk.Template.Child()
    list_scroll:         Gtk.ScrolledWindow     = Gtk.Template.Child()
    known_group:         Adw.PreferencesGroup   = Gtk.Template.Child()
    discovered_group:    Adw.PreferencesGroup   = Gtk.Template.Child()
    empty_state:         Adw.StatusPage         = Gtk.Template.Child()
    add_manually_button: Gtk.Button             = Gtk.Template.Child()

    def __init__(self) -> None:
        super().__init__()
        self._proto_list = [
            DeviceProtocol.ROKU,
            DeviceProtocol.ANDROID_TV,
            DeviceProtocol.APPLE_TV,
        ]
        self._known_rows: dict[tuple[str, DeviceProtocol], _DeviceRow] = {}
        self._discovered_rows: dict[tuple[str, DeviceProtocol], _DeviceRow] = {}
        self._discovering = False
        self._connecting = False

    # ------------------------------------------------------------------
    # Connection in progress (Android TV)
    # ------------------------------------------------------------------

    def set_connecting(self, active: bool, device_name: str = '') -> None:
        """Show or hide the connecting indicator while opening a session."""
        self._connecting = active
        self.list_scroll.set_sensitive(not active)
        self.add_manually_button.set_sensitive(not active)

        if active:
            self.search_indicator.set_visible(True)
            self.spinner.start()
            label = device_name or 'device'
            self.search_label.set_label(
                _('Connecting to {name}…').format(name=label)
            )
            return

        self.spinner.stop()
        if not self._discovering:
            self.search_indicator.set_visible(False)

    # ------------------------------------------------------------------
    # Discovery lifecycle
    # ------------------------------------------------------------------

    def start_discovery(self) -> None:
        self._connecting = False
        self.list_scroll.set_sensitive(True)
        self.add_manually_button.set_sensitive(True)
        for row in list(self._known_rows.values()):
            self.known_group.remove(row)
        for row in list(self._discovered_rows.values()):
            self.discovered_group.remove(row)
        self._known_rows.clear()
        self._discovered_rows.clear()

        for dev in self._load_known_devices():
            row = _DeviceRow(dev, live=False)
            row.connect('activated', self._on_row_activated)
            self.known_group.add(row)
            self._known_rows[(dev.host, dev.protocol)] = row

        self.known_group.set_visible(bool(self._known_rows))
        self.discovered_group.set_visible(False)
        self.empty_state.set_visible(False)
        self.list_scroll.set_visible(True)
        self.search_indicator.set_visible(True)
        self.spinner.start()
        self.search_label.set_label(_('Searching for devices…'))
        self._discovering = True

        timeout = float(
            Gio.Settings(schema_id=APP_ID).get_int('discovery-timeout')
        )
        discover_all(callback=self._on_result, timeout=timeout)

    def _on_result(self, devices: list[StreamingDevice], done: bool) -> bool:
        for dev in devices:
            key = (dev.host, dev.protocol)
            if key in self._known_rows:
                self._known_rows[key].set_live(True)
            elif key not in self._discovered_rows:
                row = _DeviceRow(dev, live=True)
                row.connect('activated', self._on_row_activated)
                self.discovered_group.add(row)
                self._discovered_rows[key] = row

        self.discovered_group.set_visible(bool(self._discovered_rows))

        if done:
            self._discovering = False
            self.spinner.stop()
            if not self._connecting:
                self.search_indicator.set_visible(False)
            if not self._known_rows and not self._discovered_rows:
                self.list_scroll.set_visible(False)
                self.empty_state.set_visible(True)
        return False

    def _on_row_activated(self, row: _DeviceRow) -> None:
        if self._connecting:
            return
        self.emit('device-selected', row.device)

    # ------------------------------------------------------------------
    # Manual-add dialog
    # ------------------------------------------------------------------

    @Gtk.Template.Callback()
    def on_add_manually_clicked(self, _btn: Gtk.Button) -> None:
        self.show_manual_dialog()

    def show_manual_dialog(self) -> None:
        dialog = Adw.Dialog(
            title=_('Add Device Manually'), content_width=360,
        )

        proto_model = Gtk.StringList()
        for p in self._proto_list:
            proto_model.append(protocol_label(p))
        proto_row = Adw.ComboRow(title=_('Protocol'), model=proto_model)

        ip_row = Adw.EntryRow(title=_('IP Address'))

        group = Adw.PreferencesGroup()
        group.add(proto_row)
        group.add(ip_row)

        def do_add(*_) -> None:
            ip = ip_row.get_text().strip()
            if not ip:
                return
            try:
                ipaddress.ip_address(ip)
            except ValueError:
                root = self.get_root()
                if root is not None and hasattr(root, 'toast'):
                    root.toast(_('Enter a valid IPv4 or IPv6 address'))
                return
            proto = self._proto_list[proto_row.get_selected()]
            dialog.close()
            self.emit(
                'device-selected',
                StreamingDevice(name=ip, host=ip, protocol=proto),
            )

        ip_row.connect('entry-activated', do_add)

        header = Adw.HeaderBar()
        header.set_show_start_title_buttons(False)
        header.set_show_end_title_buttons(False)

        cancel_btn = Gtk.Button(label=_('Cancel'))
        cancel_btn.connect('clicked', lambda *_: dialog.close())
        header.pack_start(cancel_btn)

        add_btn = Gtk.Button(label=_('Add'))
        add_btn.add_css_class('suggested-action')
        add_btn.connect('clicked', do_add)
        header.pack_end(add_btn)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        box.set_margin_start(24)
        box.set_margin_end(24)
        box.append(group)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.set_content(box)

        dialog.set_child(toolbar_view)
        dialog.present(self.get_root())

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def _load_known_devices(self) -> list[StreamingDevice]:
        try:
            raw = Gio.Settings(schema_id=APP_ID).get_string('known-devices')
            return [StreamingDevice.from_dict(d) for d in json.loads(raw or '[]')]
        except Exception:
            return []
