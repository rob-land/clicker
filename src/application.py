"""
application.py — top-level Adw.Application subclass.
"""

from gi.repository import Adw, Gio, GLib

from clicker.const import APP_ID, APP_NAME


class ClickerApp(Adw.Application):
    __gtype_name__ = 'ClickerApp'

    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        GLib.set_application_name(APP_NAME)
        self.connect('activate', self._on_activate)

        self.set_accels_for_action('win.show-help-overlay', ['<Control>question'])
        self.set_accels_for_action('app.quit',              ['<Control>q'])

        quit_action = Gio.SimpleAction.new('quit', None)
        quit_action.connect('activate', lambda *_: self.quit())
        self.add_action(quit_action)

    # ------------------------------------------------------------------
    def _on_activate(self, app: 'ClickerApp') -> None:
        win = self.get_active_window()
        if win is None:
            # Import here so GResource is already registered
            from clicker.window import ClickerWindow
            win = ClickerWindow(application=app)
        win.present()
