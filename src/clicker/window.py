"""
window.py — ClickerWindow, the application's main AdwApplicationWindow.
"""

import json
import threading

from gi.repository import Adw, Gio, GLib, Gtk

from clicker.const import APP_ID, APP_NAME, VERSION
from clicker.devices import DeviceProtocol, StreamingDevice, make_client
from clicker.devices.android_tv import AndroidTVClient


@Gtk.Template(resource_path='/land/rob/clicker/ui/window.ui')
class ClickerWindow(Adw.ApplicationWindow):
    __gtype_name__ = 'ClickerWindow'

    nav_view:      Adw.NavigationView = Gtk.Template.Child()
    toast_overlay: Adw.ToastOverlay   = Gtk.Template.Child()

    def toast(self, message: str) -> None:
        self.toast_overlay.add_toast(Adw.Toast(title=message))

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self._client = None
        self._apps_loaded = False
        self._settings = Gio.Settings(schema_id=APP_ID)
        self._setup_actions()
        self._push_discovery_page()
        self._restore_last_device()

    def _setup_actions(self) -> None:
        for name, handler in [('change-device',     self._on_change_device),
                               ('about',             self._on_about),
                               ('show-help-overlay', self._on_help_overlay)]:
            action = Gio.SimpleAction.new(name, None)
            action.connect('activate', handler)
            self.add_action(action)

    def _on_help_overlay(self, *_) -> None:
        builder = Gtk.Builder.new_from_resource('/land/rob/clicker/ui/help-overlay.ui')
        overlay = builder.get_object('help_overlay')
        overlay.set_transient_for(self)
        overlay.present()

    # ------------------------------------------------------------------
    # Discovery page
    # ------------------------------------------------------------------

    def _push_discovery_page(self) -> None:
        from clicker.pages.discovery_page import ClickerDiscoveryPage
        self._discovery_page = ClickerDiscoveryPage()
        self._discovery_page.connect('device-selected', self._on_device_selected)

        header = Adw.HeaderBar()
        header.set_show_back_button(False)

        refresh_btn = Gtk.Button(icon_name='view-refresh-symbolic')
        refresh_btn.set_tooltip_text('Search Again')
        refresh_btn.connect(
            'clicked', lambda *_: self._discovery_page.start_discovery()
        )
        header.pack_start(refresh_btn)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.set_content(self._discovery_page)

        page = Adw.NavigationPage(title=APP_NAME, tag='discovery')
        page.set_child(toolbar_view)
        self.nav_view.push(page)

    def _restore_last_device(self) -> None:
        raw = self._settings.get_string('last-device')
        if not raw:
            self._discovery_page.start_discovery()
            return
        try:
            dev = StreamingDevice.from_dict(json.loads(raw))
            self._connect_to_device(dev)
        except Exception:
            self._discovery_page.start_discovery()

    def _on_device_selected(self, _page, device: StreamingDevice) -> None:
        self._connect_to_device(device)

    # ------------------------------------------------------------------
    # Device connection
    # ------------------------------------------------------------------

    def _connect_to_device(self, device: StreamingDevice) -> None:
        client = make_client(device)

        if device.protocol == DeviceProtocol.ANDROID_TV:
            if not client.library_available:
                self.toast('Android TV support is not available in this build')
                return
            if not client.is_paired:
                self._show_androidtv_pairing(device)
                return
            def _connect():
                try:
                    client.connect_sync()
                except Exception as exc:
                    try:
                        from androidtvremote2 import InvalidAuth
                        if isinstance(exc, InvalidAuth):
                            GLib.idle_add(self._show_androidtv_pairing, device)
                            return
                    except ImportError:
                        pass
                    GLib.idle_add(
                        self.toast, f'Couldn’t connect to {device.name}'
                    )
            threading.Thread(target=_connect, daemon=True).start()

        if device.protocol == DeviceProtocol.APPLE_TV:
            import shutil
            if not shutil.which('atvremote'):
                self.toast('Apple TV support is not available in this build')
                return
            if not client.is_paired:
                self._show_appletv_pairing(device)
                return

        self._client = client
        self._settings.set_string('last-device', json.dumps(device.to_dict()))
        self._remember_device(device)
        self._push_remote_page(device)

    def _remember_device(self, device: StreamingDevice) -> None:
        """Add *device* to the known-devices list, most recent first."""
        try:
            known = json.loads(self._settings.get_string('known-devices') or '[]')
        except Exception:
            known = []
        key = (device.host, device.protocol.value)
        known = [d for d in known
                 if (d.get('host'), d.get('protocol')) != key]
        known.insert(0, device.to_dict())
        self._settings.set_string('known-devices', json.dumps(known))

    def _show_androidtv_pairing(self, device: StreamingDevice) -> None:
        from clicker.pages.dialogs.android_tv_pairing import ClickerAndroidTVPairingDialog
        def on_paired():
            self._connect_to_device(device)
        dlg = ClickerAndroidTVPairingDialog(device, on_paired)
        dlg.present(self)

    def _show_appletv_pairing(self, device: StreamingDevice) -> None:
        from clicker.pages.dialogs.apple_tv_pairing import ClickerAppleTVPairingDialog
        def on_paired(creds: dict):
            device.extra['credentials'] = creds
            self._settings.set_string('last-device', json.dumps(device.to_dict()))
            self._connect_to_device(device)
        dlg = ClickerAppleTVPairingDialog(device, on_paired)
        dlg.present(self)

    # ------------------------------------------------------------------
    # Remote page
    # ------------------------------------------------------------------

    def _push_remote_page(self, device: StreamingDevice) -> None:
        from clicker.pages.remote_page import ClickerRemotePage
        from clicker.pages.apps_page import ClickerAppsPage

        self._apps_loaded = False
        has_apps = self._client.supports('apps')

        remote_widget = ClickerRemotePage(self._client)
        window_title  = Adw.WindowTitle(title=device.name)

        header = Adw.HeaderBar()
        header.set_show_back_button(False)

        menu = Gio.Menu()
        menu.append('Change Device',      'win.change-device')
        menu.append('Keyboard Shortcuts', 'win.show-help-overlay')
        menu.append('About Clicker',      'win.about')
        header.pack_end(Gtk.MenuButton(icon_name='open-menu-symbolic', menu_model=menu))

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)

        if has_apps:
            self._apps_widget = ClickerAppsPage(self._client)
            stack = Adw.ViewStack()
            stack.add_titled_with_icon(remote_widget,      'remote',   'Remote',   'input-gaming-symbolic')
            stack.add_titled_with_icon(self._apps_widget,  'channels', 'Channels', 'tv-symbolic')
            stack.connect('notify::visible-child-name', self._on_tab_changed)

            switcher = Adw.ViewSwitcher(stack=stack, policy=Adw.ViewSwitcherPolicy.WIDE)
            header.set_title_widget(switcher)

            bottom_bar = Adw.ViewSwitcherBar(stack=stack)
            toolbar_view.set_content(stack)
            toolbar_view.add_bottom_bar(bottom_bar)
        else:
            self._apps_widget = None
            header.set_title_widget(window_title)
            toolbar_view.set_content(remote_widget)

        bin_ = Adw.BreakpointBin()
        bin_.set_size_request(360, 200)
        bin_.set_child(toolbar_view)

        if has_apps:
            narrow = Adw.Breakpoint.new(
                Adw.BreakpointCondition.parse('max-width: 550sp')
            )
            narrow.add_setter(header, 'title-widget', window_title)
            narrow.add_setter(bottom_bar, 'reveal', True)
            bin_.add_breakpoint(narrow)

        page = Adw.NavigationPage(title=device.name, tag='remote')
        page.set_child(bin_)
        self.nav_view.push(page)

    def _on_tab_changed(self, stack: Adw.ViewStack, _param) -> None:
        if stack.get_visible_child_name() == 'channels' and not self._apps_loaded:
            self._apps_loaded = True
            self._apps_widget.load_apps()

    # ------------------------------------------------------------------
    # Actions
    # ------------------------------------------------------------------

    def _on_change_device(self, *_) -> None:
        if isinstance(self._client, AndroidTVClient):
            self._client.disconnect()
        self._client = None
        self._settings.set_string('last-device', '')
        stack = self.nav_view.get_navigation_stack()
        while stack.get_n_items() > 1:
            self.nav_view.pop()
        self._discovery_page.start_discovery()

    def _on_about(self, *_) -> None:
        Adw.AboutDialog(
            application_name=APP_NAME,
            version=VERSION,
            developer_name='Rob',
            license_type=Gtk.License.GPL_3_0,
            comments='Remote control for Roku, Android TV, Google TV, and Apple TV.',
            application_icon=APP_ID,
        ).present(self)
