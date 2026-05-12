"""
main.py — entry point called by the installed launcher.

GResource bundle is loaded by the launcher *before* this module is
imported, so @Gtk.Template decorators resolve correctly.
"""

import sys
import locale
import gettext
import logging

import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from clicker.const import LOCALEDIR, APP_NAME
from clicker.logging_setup import configure_logging

log = logging.getLogger(__name__)


def main() -> int:
    configure_logging()
    # Strip --debug before GTK sees argv (GTK rejects its own unknown flags)
    args = [a for a in sys.argv[1:] if a != '--debug']

    log.info('main: starting %s', APP_NAME)
    log.debug('main: Python %s', sys.version)
    log.debug('main: LOCALEDIR=%s', LOCALEDIR)

    locale.bindtextdomain(APP_NAME.lower(), LOCALEDIR)
    locale.textdomain(APP_NAME.lower())
    gettext.bindtextdomain(APP_NAME.lower(), LOCALEDIR)
    gettext.textdomain(APP_NAME.lower())

    from clicker.application import ClickerApplication
    app = ClickerApplication()
    return app.run([sys.argv[0]] + args)
