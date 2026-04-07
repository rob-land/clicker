"""
pages/discovery_page.py — ClickerDiscoveryPage
"""

from __future__ import annotations

from gi.repository import Adw, GLib, GObject, Gtk

from clicker.devices.base import (
    PROTOCOL_ICONS,
    PROTOCOL_LABELS,
    DeviceProtocol,
    StreamingDevice,
)
from clicker.discovery import discover_all


class _DeviceRow(Adw.ActionRow):
    __gtype_name__ = 'ClickerDeviceRow'

    def __init__(self, device: StreamingDevice) -> None:
        super().__init__()
        self.device = device
        self.set_title(device.name)

        parts = [PROTOCOL_LABELS[device.protocol]]
        if device.model:
            parts.append(device.model)
        parts.append(device.host)
        self.set_subtitle('  \u2022  '.join(parts))

        icon = Gtk.Image.new_from_icon_name(PROTOCOL_ICONS[device.protocol])
        icon.set_pixel_size(32)
        icon.add_css_class('dim-label')
        self.add_prefix(icon)

        if device.protocol == DeviceProtocol.APPLE_TV:
            from clicker.devices.apple_tv import AppleTVClient
            if not AppleTVClient(device).is_paired:
                self._add_badge()
        elif device.protocol == DeviceProtocol.ANDROID_TV:
            from clicker.devices.android_tv import _CERT_FILE
            import os
            if not os.path.exists(_CERT_FILE):
                self._add_badge()

        self.add_suffix(Gtk.Image.new_from_icon_name('go-next-symbolic'))
        self.set_activatable(True)

    def _add_badge(self) -> None:
        badge = Gtk.Label(label='Pair Required')
        badge.add_css_class('caption')
        badge.add_css_class('accent')
        self.add_suffix(badge)


@Gtk.Template(resource_path='/land/rob/Clicker/ui/discovery-page.ui')
class ClickerDiscoveryPage(Gtk.Box):
    __gtype_name__ = 'ClickerDiscoveryPage'
    __gsignals__ = {
        'device-selected': (GObject.SignalFlags.RUN_FIRST, None, (object,)),
    }

    status_page:   Adw.StatusPage       = Gtk.Template.Child()
    spinner:       Gtk.Spinner          = Gtk.Template.Child()
    device_list:   Gtk.ListBox          = Gtk.Template.Child()
    manual_clamp:  Adw.Clamp            = Gtk.Template.Child()
    manual_group:  Adw.PreferencesGroup = Gtk.Template.Child()
    retry_button:  Gtk.Button           = Gtk.Template.Child()

    def __init__(self) -> None:
        super().__init__()
        self._devices: list[StreamingDevice] = []
        self._proto_list = [
            DeviceProtocol.ROKU,
            DeviceProtocol.ANDROID_TV,
            DeviceProtocol.APPLE_TV,
        ]
        self._setup_manual_row()

    def _setup_manual_row(self) -> None:
        self._ip_row = Adw.EntryRow(title='IP Address')
        self._ip_row.connect('entry-activated', self._on_manual_add)

        proto_model = Gtk.StringList()
        for p in self._proto_list:
            proto_model.append(PROTOCOL_LABELS[p])
        self._proto_drop = Gtk.DropDown(model=proto_model)
        self._proto_drop.set_valign(Gtk.Align.CENTER)

        add_btn = Gtk.Button(icon_name='list-add-symbolic')
        add_btn.set_valign(Gtk.Align.CENTER)
        add_btn.add_css_class('flat')
        add_btn.connect('clicked', self._on_manual_add)

        self._ip_row.add_suffix(self._proto_drop)
        self._ip_row.add_suffix(add_btn)
        self.manual_group.add(self._ip_row)

    def start_discovery(self) -> None:
        self._devices.clear()
        while (row := self.device_list.get_first_child()):
            self.device_list.remove(row)
        self.device_list.set_visible(False)
        self.spinner.start()
        self.spinner.set_visible(True)
        self.retry_button.set_visible(False)
        self.manual_group.set_visible(False)
        self.manual_clamp.set_visible(False)
        self.status_page.set_title('Searching for Devices')
        self.status_page.set_description(
            'Looking for Roku, Android TV, Google TV, and Apple TV.\n'
            'Requires: pip install zeroconf'
        )
        discover_all(callback=self._on_result)

    @Gtk.Template.Callback()
    def on_retry_clicked(self, _btn: Gtk.Button) -> None:
        self.start_discovery()

    def _on_result(self, devices: list[StreamingDevice], done: bool) -> bool:
        for dev in devices:
            if not any(d.host == dev.host and d.protocol == dev.protocol
                       for d in self._devices):
                self._devices.append(dev)
                row = _DeviceRow(dev)
                row.connect('activated', self._on_row_activated)
                self.device_list.append(row)
                self.device_list.set_visible(True)

        if done:
            self.spinner.stop()
            self.spinner.set_visible(False)
            self.retry_button.set_visible(True)
            self.manual_group.set_visible(True)
            self.manual_clamp.set_visible(True)
            if self._devices:
                self.status_page.set_title('Select Your Device')
                self.status_page.set_description('Tap a device to connect.')
            else:
                self.status_page.set_title('No Devices Found')
                self.status_page.set_description(
                    'Make sure your device is on the same Wi-Fi network.\n\n'
                    'Install discovery support:\n  pip install zeroconf\n\n'
                    'Or add a device manually below.'
                )
        return False

    def _on_row_activated(self, row: _DeviceRow) -> None:
        self.emit('device-selected', row.device)

    def _on_manual_add(self, *_) -> None:
        ip = self._ip_row.get_text().strip()
        if not ip:
            return
        self._ip_row.set_text('')
        protocol = self._proto_list[self._proto_drop.get_selected()]
        self.emit('device-selected', StreamingDevice(name=ip, host=ip, protocol=protocol))
