"""
pages/apps_page.py — ClickerAppsPage

Lazy-loading channel / app browser backed by a BaseClient.
Roku devices get real icons fetched from the device; others show
a generic icon.
"""

from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import TYPE_CHECKING

from gi.repository import Adw, Gdk, GLib, Gtk, Pango

from clicker.i18n import _
from clicker.io_worker import submit

if TYPE_CHECKING:
    from clicker.devices.base import BaseClient, StreamingApp

_ICON_WORKERS = 6


@Gtk.Template(resource_path='/land/rob/clicker/ui/apps-page.ui')
class ClickerAppsPage(Gtk.Box):
    """Flow-box grid of installed channels / apps."""

    __gtype_name__ = 'ClickerAppsPage'

    spinner_box: Gtk.Box           = Gtk.Template.Child()
    spinner:     Gtk.Spinner       = Gtk.Template.Child()
    scroll:      Gtk.ScrolledWindow = Gtk.Template.Child()
    flow:        Gtk.FlowBox       = Gtk.Template.Child()

    def __init__(self, client: 'BaseClient') -> None:
        super().__init__()
        self.client = client
        self._load_started = False
        self._error_shown = False

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #

    def load_apps(self) -> None:
        """Start loading the app list in the background."""
        if self._load_started:
            return
        self._load_started = True
        threading.Thread(target=self._fetch, daemon=True).start()

    # ------------------------------------------------------------------ #
    # Template callbacks
    # ------------------------------------------------------------------ #

    @Gtk.Template.Callback()
    def on_app_activated(
        self,
        _flow: Gtk.FlowBox,
        child: Gtk.FlowBoxChild,
    ) -> None:
        app = child._app
        client = self.client
        app_name = app.name

        def _launch() -> None:
            ok = client.launch_app(app.app_id)
            if not ok:
                GLib.idle_add(self._launch_failed, app_name)

        submit(_launch)

    def _launch_failed(self, app_name: str) -> None:
        window = self.get_root()
        if window is not None and hasattr(window, 'toast'):
            window.toast(
                _('Couldn’t open {name}').format(name=app_name)
            )

    # ------------------------------------------------------------------ #
    # Background fetch
    # ------------------------------------------------------------------ #

    def _fetch(self) -> None:
        try:
            apps = self.client.get_apps()
            GLib.idle_add(self._populate, apps)
        except Exception:
            GLib.idle_add(self._show_error)

    def _populate(self, apps: list['StreamingApp']) -> None:
        self.spinner_box.set_visible(False)

        if not apps:
            status = Adw.StatusPage(
                title=_('No Channels Found'),
                description=_('This device returned no channel list.'),
                icon_name='tv-symbolic',
                vexpand=True,
            )
            self.append(status)
            return

        self.scroll.set_visible(True)
        for app in apps:
            self.flow.append(self._make_child(app))

        from clicker.devices.roku import RokuClient
        if isinstance(self.client, RokuClient):
            threading.Thread(
                target=self._load_icons,
                args=(apps,),
                daemon=True,
            ).start()

    def _make_child(self, app: 'StreamingApp') -> Gtk.FlowBoxChild:
        child = Gtk.FlowBoxChild(focusable=True)
        child._app = app

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        box.set_size_request(88, 100)
        box.set_halign(Gtk.Align.CENTER)
        for margin_fn in (
            box.set_margin_top, box.set_margin_bottom,
            box.set_margin_start, box.set_margin_end,
        ):
            margin_fn(8)

        avatar = Adw.Avatar(size=72, text=app.name, show_initials=True)
        app._avatar_widget = avatar

        lbl = Gtk.Label(label=app.name)
        lbl.set_max_width_chars(10)
        lbl.set_ellipsize(Pango.EllipsizeMode.END)
        lbl.add_css_class('caption')
        lbl.set_justify(Gtk.Justification.CENTER)
        lbl.set_wrap(True)
        lbl.set_lines(2)

        box.append(avatar)
        box.append(lbl)
        child.set_child(box)
        return child

    def _load_icons(self, apps: list['StreamingApp']) -> None:
        """Fetch Roku channel icons in parallel."""
        client = self.client

        def fetch_one(app: 'StreamingApp') -> tuple['StreamingApp', object | None]:
            pixbuf = client.get_icon(app)  # type: ignore[attr-defined]
            return app, pixbuf

        with ThreadPoolExecutor(max_workers=_ICON_WORKERS) as pool:
            futures = [pool.submit(fetch_one, app) for app in apps]
            for fut in as_completed(futures):
                app, pixbuf = fut.result()
                if pixbuf:
                    app.pixbuf = pixbuf
                    GLib.idle_add(self._update_icon, app)

    def _update_icon(self, app: 'StreamingApp') -> None:
        if hasattr(app, '_avatar_widget') and app.pixbuf:
            texture = Gdk.Texture.new_for_pixbuf(app.pixbuf)
            app._avatar_widget.set_custom_image(texture)

    def _show_error(self) -> None:
        if self._error_shown:
            return
        self._error_shown = True
        self.spinner_box.set_visible(False)
        window = self.get_root()
        if window is not None and hasattr(window, 'toast'):
            window.toast(_('Couldn’t load channels'))
        status = Adw.StatusPage(
            title=_('Failed to Load Channels'),
            description=_('Could not reach the device.'),
            icon_name='network-error-symbolic',
            vexpand=True,
        )
        self.append(status)
