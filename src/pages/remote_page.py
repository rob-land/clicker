"""
pages/remote_page.py — ClickerRemotePage

Full remote-control layout.  Static structure and most buttons are
defined in remote-page.ui; the d-pad repeat gesture, CH-button labels,
and number-pad grid are wired up here in Python.
"""

from __future__ import annotations

import threading
import urllib.parse
from typing import TYPE_CHECKING

from gi.repository import Adw, GLib, Gtk

if TYPE_CHECKING:
    from clicker.devices.base import BaseClient

# Delay before d-pad auto-repeat starts (ms)
_HOLD_DELAY_MS   = 500
# Interval between repeated presses while held (ms)
_REPEAT_INTERVAL = 300


@Gtk.Template(resource_path='/land/rob/Clicker/ui/remote-page.ui')
class ClickerRemotePage(Gtk.Box):
    """Scrollable remote-control widget backed by a BaseClient."""

    __gtype_name__ = 'ClickerRemotePage'

    # ── Template children (must match ids in remote-page.ui) ─────────────
    power_button:     Gtk.Button       = Gtk.Template.Child()
    vol_mute_button:  Gtk.Button       = Gtk.Template.Child()
    vol_down_button:  Gtk.Button       = Gtk.Template.Child()
    vol_up_button:    Gtk.Button       = Gtk.Template.Child()

    back_button:      Gtk.Button       = Gtk.Template.Child()
    home_button:      Gtk.Button       = Gtk.Template.Child()
    options_button:   Gtk.Button       = Gtk.Template.Child()

    up_button:        Gtk.Button       = Gtk.Template.Child()
    left_button:      Gtk.Button       = Gtk.Template.Child()
    right_button:     Gtk.Button       = Gtk.Template.Child()
    down_button:      Gtk.Button       = Gtk.Template.Child()
    ok_button:        Gtk.Button       = Gtk.Template.Child()

    replay_button:    Gtk.Button       = Gtk.Template.Child()
    rewind_button:    Gtk.Button       = Gtk.Template.Child()
    play_pause_button: Gtk.Button      = Gtk.Template.Child()
    fwd_button:       Gtk.Button       = Gtk.Template.Child()

    ch_up_button:     Gtk.Button       = Gtk.Template.Child()
    ch_down_button:   Gtk.Button       = Gtk.Template.Child()
    search_button:    Gtk.Button       = Gtk.Template.Child()
    keyboard_button:  Gtk.Button       = Gtk.Template.Child()

    numpad_toggle:    Gtk.ToggleButton = Gtk.Template.Child()
    numpad_revealer:  Gtk.Revealer     = Gtk.Template.Child()
    numpad_grid:      Gtk.Grid         = Gtk.Template.Child()

    def __init__(self, client: 'BaseClient') -> None:
        super().__init__()
        self.client = client
        self._build_ch_labels()
        self._build_numpad()
        self._attach_dpad_repeat()

    # ------------------------------------------------------------------ #
    # Setup helpers
    # ------------------------------------------------------------------ #

    def _build_ch_labels(self) -> None:
        """CH↑ / CH↓ buttons get a composite icon+label child."""
        for btn, icon_name in [
            (self.ch_up_button,   'go-up-symbolic'),
            (self.ch_down_button, 'go-down-symbolic'),
        ]:
            inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
            inner.set_halign(Gtk.Align.CENTER)
            img = Gtk.Image.new_from_icon_name(icon_name)
            img.set_pixel_size(14)
            inner.append(img)
            inner.append(Gtk.Label(label='CH'))
            btn.set_child(inner)

    def _build_numpad(self) -> None:
        """Populate the numpad grid with digit buttons."""
        digits = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '*', '0', '#']
        for i, d in enumerate(digits):
            row, col = divmod(i, 3)
            btn = Gtk.Button(label=d)
            btn.set_size_request(56, 42)
            btn.add_css_class('remote-key-num')
            if d.isdigit():
                action = f'digit_{d}'
            elif d == '*':
                action = 'options'
            else:
                action = 'back'
            btn.connect('clicked', lambda _, a=action: self._press(a))
            self.numpad_grid.attach(btn, col, row, 1, 1)

    def _attach_dpad_repeat(self) -> None:
        """
        D-pad buttons use GestureClick exclusively (no separate 'clicked'
        signal) so a single tap sends exactly one keypress and a long
        press triggers auto-repeat after _HOLD_DELAY_MS.
        """
        for btn, action in [
            (self.up_button,    'up'),
            (self.down_button,  'down'),
            (self.left_button,  'left'),
            (self.right_button, 'right'),
        ]:
            self._add_repeat_gesture(btn, action)

    def _add_repeat_gesture(self, btn: Gtk.Button, action: str) -> None:
        """
        Send one keypress on tap. On long-press, wait _HOLD_DELAY_MS then
        repeat every _REPEAT_INTERVAL ms until the finger lifts.

        Uses a 'pressed' boolean as the single source of truth so that
        on_release always stops the repeat regardless of timer race conditions.
        """
        state = {'pressed': False, 'hold_id': None, 'repeat_id': None}

        def on_press(_gesture, _n, _x, _y) -> None:
            state['pressed'] = True
            self._press(action)
            state['hold_id'] = GLib.timeout_add(_HOLD_DELAY_MS, _start_repeating)

        def _start_repeating() -> bool:
            state['hold_id'] = None
            if not state['pressed']:
                return False          # released before repeat started
            state['repeat_id'] = GLib.timeout_add(_REPEAT_INTERVAL, _do_repeat)
            return False              # one-shot timeout

        def _do_repeat() -> bool:
            if not state['pressed']:
                state['repeat_id'] = None
                return False          # stop repeating
            self._press(action)
            return True               # keep repeating

        def on_release(_gesture, _n, _x, _y) -> None:
            state['pressed'] = False  # checked by both callbacks above
            if state['hold_id'] is not None:
                GLib.source_remove(state['hold_id'])
                state['hold_id'] = None
            if state['repeat_id'] is not None:
                GLib.source_remove(state['repeat_id'])
                state['repeat_id'] = None

        gesture = Gtk.GestureClick()
        gesture.connect('pressed',  on_press)
        gesture.connect('released', on_release)
        btn.add_controller(gesture)

    # ------------------------------------------------------------------ #
    # Key dispatch
    # ------------------------------------------------------------------ #

    def _press(self, action: str) -> None:
        """Send *action* to the device on a daemon thread."""
        threading.Thread(
            target=self.client.keypress, args=(action,), daemon=True
        ).start()

    # ------------------------------------------------------------------ #
    # Template callbacks — power & volume
    # ------------------------------------------------------------------ #

    @Gtk.Template.Callback()
    def on_power_clicked(self, _btn: Gtk.Button) -> None:
        self._press('power')

    @Gtk.Template.Callback()
    def on_mute_clicked(self, _btn: Gtk.Button) -> None:
        self._press('mute')

    @Gtk.Template.Callback()
    def on_vol_down_clicked(self, _btn: Gtk.Button) -> None:
        self._press('volume_down')

    @Gtk.Template.Callback()
    def on_vol_up_clicked(self, _btn: Gtk.Button) -> None:
        self._press('volume_up')

    # ── Navigation ────────────────────────────────────────────────────────

    @Gtk.Template.Callback()
    def on_back_clicked(self, _btn: Gtk.Button) -> None:
        self._press('back')

    @Gtk.Template.Callback()
    def on_home_clicked(self, _btn: Gtk.Button) -> None:
        self._press('home')

    @Gtk.Template.Callback()
    def on_options_clicked(self, _btn: Gtk.Button) -> None:
        self._press('options')

    @Gtk.Template.Callback()
    def on_ok_clicked(self, _btn: Gtk.Button) -> None:
        self._press('select')

    # ── Media ─────────────────────────────────────────────────────────────

    @Gtk.Template.Callback()
    def on_replay_clicked(self, _btn: Gtk.Button) -> None:
        self._press('instant_replay')

    @Gtk.Template.Callback()
    def on_rewind_clicked(self, _btn: Gtk.Button) -> None:
        self._press('rewind')

    @Gtk.Template.Callback()
    def on_play_pause_clicked(self, _btn: Gtk.Button) -> None:
        self._press('play_pause')

    @Gtk.Template.Callback()
    def on_fwd_clicked(self, _btn: Gtk.Button) -> None:
        self._press('fast_forward')

    # ── Channel / search / keyboard ───────────────────────────────────────

    @Gtk.Template.Callback()
    def on_ch_up_clicked(self, _btn: Gtk.Button) -> None:
        self._press('channel_up')

    @Gtk.Template.Callback()
    def on_ch_down_clicked(self, _btn: Gtk.Button) -> None:
        self._press('channel_down')

    @Gtk.Template.Callback()
    def on_search_clicked(self, _btn: Gtk.Button) -> None:
        self._press('search')

    @Gtk.Template.Callback()
    def on_keyboard_clicked(self, _btn: Gtk.Button) -> None:
        self._show_keyboard_dialog()

    # ── Number pad ────────────────────────────────────────────────────────

    @Gtk.Template.Callback()
    def on_numpad_toggled(self, btn: Gtk.ToggleButton) -> None:
        self.numpad_revealer.set_reveal_child(btn.get_active())

    # ------------------------------------------------------------------ #
    # Keyboard dialog (built programmatically — too simple for a UI file)
    # ------------------------------------------------------------------ #

    def _show_keyboard_dialog(self) -> None:
        dialog = Adw.Dialog(title='Type Text', content_width=360)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(Adw.HeaderBar())

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        box.set_margin_start(24)
        box.set_margin_end(24)

        entry = Gtk.Entry(placeholder_text='Type here\u2026', hexpand=True)
        send_btn = Gtk.Button(label='Send', halign=Gtk.Align.CENTER)
        send_btn.add_css_class('suggested-action')
        send_btn.add_css_class('pill')

        def do_send(*_) -> None:
            text = entry.get_text()
            if text:
                self._press('text_' + urllib.parse.quote(text, safe=''))
            dialog.close()

        send_btn.connect('clicked', do_send)
        entry.connect('activate', do_send)

        box.append(entry)
        box.append(send_btn)
        toolbar_view.set_content(box)
        dialog.set_child(toolbar_view)
        dialog.present(self.get_root())
