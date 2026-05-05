"""
main.py — entry point called by the installed launcher.

GResource bundle is loaded by the launcher *before* this module is
imported, so @Gtk.Template decorators resolve correctly.
"""

import sys
import locale
import gettext

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from clicker.const import LOCALEDIR, APP_NAME
from clicker import debug


def main() -> int:
    # Parse --debug before GTK sees argv (GTK strips its own flags)
    args = sys.argv[1:]
    if '--debug' in args:
        debug.enable()
        args = [a for a in args if a != '--debug']

    debug.log(f'main: starting {APP_NAME}')
    debug.log(f'main: Python {sys.version}')
    debug.log(f'main: LOCALEDIR={LOCALEDIR}')

    locale.bindtextdomain(APP_NAME.lower(), LOCALEDIR)
    locale.textdomain(APP_NAME.lower())
    gettext.bindtextdomain(APP_NAME.lower(), LOCALEDIR)
    gettext.textdomain(APP_NAME.lower())

    from clicker.application import ClickerApp
    app = ClickerApp()
    return app.run([sys.argv[0]] + args)
