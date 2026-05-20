"""
application.py — top-level Adw.Application subclass.
"""

from gi.repository import Adw, Gio, GLib

from clicker.async_loop import AsyncRunner
from clicker.const import APP_ID, APP_NAME


class ClickerApplication(Adw.Application):

    def __init__(self) -> None:
        super().__init__(
            application_id=APP_ID,
            flags=Gio.ApplicationFlags.DEFAULT_FLAGS,
        )
        GLib.set_application_name(APP_NAME)
        self.runner: AsyncRunner | None = None

        # Registered so --help lists it and GApplication accepts the flag;
        # the actual log-level decision happens earlier in configure_logging().
        self.add_main_option(
            "debug", ord("d"), GLib.OptionFlags.NONE, GLib.OptionArg.NONE,
            "Enable debug logging", None,
        )

        self.set_accels_for_action('win.show-help-overlay', ['<Control>question'])
        self.set_accels_for_action('app.quit',              ['<Control>q'])

        quit_action = Gio.SimpleAction.new('quit', None)
        quit_action.connect('activate', lambda *_: self.quit())
        self.add_action(quit_action)

    # ------------------------------------------------------------------
    def do_startup(self) -> None:
        Adw.Application.do_startup(self)
        self.runner = AsyncRunner(name="clicker-async")

    def do_shutdown(self) -> None:
        if self.runner is not None:
            self.runner.stop()
            self.runner = None
        Adw.Application.do_shutdown(self)

    # ------------------------------------------------------------------
    def do_activate(self) -> None:
        win = self.get_active_window()
        if win is None:
            # Import here so GResource is already registered
            from clicker.window import ClickerWindow
            win = ClickerWindow(application=self)
        win.present()
