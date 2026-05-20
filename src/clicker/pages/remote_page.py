"""
pages/remote_page.py — ClickerRemotePage

Full remote-control layout.  Static structure and most buttons are
defined in remote-page.ui; CH-button labels are wired up here in Python.
"""

from __future__ import annotations

import urllib.parse
from typing import TYPE_CHECKING

from gi.repository import Adw, Gdk, GLib, Gtk

from clicker.devices.base import DeviceProtocol
from clicker.i18n import _
from clicker.io_worker import submit

if TYPE_CHECKING:
    from clicker.devices.base import BaseClient


def _propagate_tooltip_to_accessibility(widget: Gtk.Widget) -> None:
    """Use tooltip text as the accessible label for icon-only widgets.

    GTK4 doesn't auto-derive an accessible *name* from tooltip-text
    (only the accessible description), so screen readers announce
    icon-only buttons as "button" without this.
    """
    tooltip = widget.get_tooltip_text()
    if tooltip:
        widget.update_property([Gtk.AccessibleProperty.LABEL], [tooltip])
    child = widget.get_first_child()
    while child is not None:
        _propagate_tooltip_to_accessibility(child)
        child = child.get_next_sibling()


@Gtk.Template(resource_path='/land/rob/clicker/ui/remote-page.ui')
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

    dpad_mode_toggle:     Gtk.ToggleButton = Gtk.Template.Child()
    trackpad_mode_toggle: Gtk.ToggleButton = Gtk.Template.Child()
    dpad_stack:           Gtk.Stack        = Gtk.Template.Child()
    trackpad_area:        Gtk.Box          = Gtk.Template.Child()

    replay_button:    Gtk.Button       = Gtk.Template.Child()
    rewind_button:    Gtk.Button       = Gtk.Template.Child()
    play_pause_button: Gtk.Button      = Gtk.Template.Child()
    fwd_button:       Gtk.Button       = Gtk.Template.Child()

    ch_up_button:     Gtk.Button       = Gtk.Template.Child()
    ch_down_button:   Gtk.Button       = Gtk.Template.Child()
    search_button:    Gtk.Button       = Gtk.Template.Child()
    keyboard_button:  Gtk.Button       = Gtk.Template.Child()

    channel_row:       Gtk.Box       = Gtk.Template.Child()
    channel_separator: Gtk.Separator = Gtk.Template.Child()
    outer_box:         Gtk.Box       = Gtk.Template.Child()

    def __init__(self, client: 'BaseClient') -> None:
        super().__init__()
        self.client = client
        self._build_ch_labels()
        self._setup_trackpad()
        self._attach_key_shortcuts()
        self._customize_for_protocol()
        self._apply_supported_visibility()
        self._attach_autorepeat_to_held_buttons()
        if self.client.supports('digit_0'):
            self._build_number_pad()
        _propagate_tooltip_to_accessibility(self)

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

    def _setup_trackpad(self) -> None:
        """Drag on the trackpad surface → directional keypress; tap → select."""
        drag = Gtk.GestureDrag()
        drag.connect('drag-begin', self._on_trackpad_drag_begin)
        drag.connect('drag-end', self._on_trackpad_drag_end)
        self.trackpad_area.add_controller(drag)

    def _on_trackpad_drag_begin(self, gesture: Gtk.GestureDrag, _x: float, _y: float) -> None:
        # Claim the sequence so it doesn't reach the NavigationView's
        # swipe-back tracker or the parent ScrolledWindow.
        gesture.set_state(Gtk.EventSequenceState.CLAIMED)

    def _on_trackpad_drag_end(self, _gesture, dx: float, dy: float) -> None:
        threshold = 30  # pixels — below this counts as a tap
        if abs(dx) < threshold and abs(dy) < threshold:
            self._press('select')
            return
        if abs(dx) > abs(dy):
            self._press('right' if dx > 0 else 'left')
        else:
            self._press('down' if dy > 0 else 'up')

    def _attach_key_shortcuts(self) -> None:
        """Map keyboard keys to remote actions when this page has focus."""
        bindings = [
            (Gdk.KEY_Up,       'up'),
            (Gdk.KEY_Down,     'down'),
            (Gdk.KEY_Left,     'left'),
            (Gdk.KEY_Right,    'right'),
            (Gdk.KEY_Return,   'select'),
            (Gdk.KEY_KP_Enter, 'select'),
            (Gdk.KEY_Escape,   'back'),
            (Gdk.KEY_h,        'home'),
            (Gdk.KEY_space,    'play_pause'),
            (Gdk.KEY_comma,    'rewind'),
            (Gdk.KEY_period,   'fast_forward'),
            (Gdk.KEY_plus,     'volume_up'),
            (Gdk.KEY_equal,    'volume_up'),
            (Gdk.KEY_minus,    'volume_down'),
            (Gdk.KEY_m,        'mute'),
        ]
        for digit in range(10):
            bindings.append((getattr(Gdk, f'KEY_{digit}'), f'digit_{digit}'))
        controller = Gtk.ShortcutController()
        controller.set_scope(Gtk.ShortcutScope.MANAGED)
        for keyval, action in bindings:
            trigger = Gtk.KeyvalTrigger.new(keyval, Gdk.ModifierType(0))
            cb_action = Gtk.CallbackAction.new(
                lambda _w, _a, act=action: (self._press(act), True)[1]
            )
            controller.add_shortcut(Gtk.Shortcut.new(trigger, cb_action))
        self.add_controller(controller)

    # ------------------------------------------------------------------ #
    # Per-protocol UI
    # ------------------------------------------------------------------ #

    def _customize_for_protocol(self) -> None:
        """Tweak labels and defaults to match each platform's idioms."""
        proto = self.client.device.protocol
        if proto == DeviceProtocol.ROKU:
            self.options_button.set_tooltip_text(_('Info / *'))
        elif proto == DeviceProtocol.ANDROID_TV:
            self.options_button.set_tooltip_text(_('Menu'))
        elif proto == DeviceProtocol.APPLE_TV:
            # turn_off only puts the device to sleep — label accordingly.
            self.power_button.set_tooltip_text(_('Sleep'))
            # Apple's remote idiom is trackpad-first; d-pad stays available
            # via the toggle. set_active alone does not run on_dpad_mode_toggled.
            self.trackpad_mode_toggle.set_active(True)
            self.dpad_stack.set_visible_child_name('trackpad')

    def _apply_supported_visibility(self) -> None:
        """Hide buttons the device doesn't meaningfully support."""
        widgets: list[tuple[Gtk.Widget, str]] = [
            (self.power_button,      'power'),
            (self.vol_mute_button,   'mute'),
            (self.vol_down_button,   'volume_down'),
            (self.vol_up_button,     'volume_up'),
            (self.back_button,       'back'),
            (self.home_button,       'home'),
            (self.options_button,    'options'),
            (self.replay_button,     'instant_replay'),
            (self.rewind_button,     'rewind'),
            (self.play_pause_button, 'play_pause'),
            (self.fwd_button,        'fast_forward'),
            (self.ch_up_button,      'channel_up'),
            (self.ch_down_button,    'channel_down'),
            (self.search_button,     'search'),
            (self.keyboard_button,   'text'),
        ]
        for widget, action in widgets:
            widget.set_visible(self.client.supports(action))

        if not any(self.client.supports(a) for a in
                   ('channel_up', 'channel_down', 'search', 'text')):
            self.channel_row.set_visible(False)
            self.channel_separator.set_visible(False)

        # Roku ECP can tell us if the device is a TV; defer the check off
        # the GTK thread and reveal channel ± buttons if it is.
        from clicker.devices.roku import RokuClient
        if isinstance(self.client, RokuClient):
            submit(self._refresh_roku_tv_capabilities)

    def _refresh_roku_tv_capabilities(self) -> None:
        from clicker.devices.roku import RokuClient
        client = self.client
        if not isinstance(client, RokuClient):
            return
        if client.fetch_is_tv():
            GLib.idle_add(self._reveal_channel_buttons)

    def _reveal_channel_buttons(self) -> None:
        self.ch_up_button.set_visible(True)
        self.ch_down_button.set_visible(True)
        self.channel_row.set_visible(True)
        self.channel_separator.set_visible(True)

    def _build_number_pad(self) -> None:
        """Collapsible 0–9 pad for channel entry (Roku / Android TV)."""
        section = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        section.set_halign(Gtk.Align.CENTER)

        toggle = Gtk.ToggleButton(label=_('123'))
        toggle.add_css_class('flat')
        toggle.connect('toggled', self._on_num_pad_toggled)
        section.append(toggle)

        grid = Gtk.Grid(
            column_spacing=4,
            row_spacing=4,
            halign=Gtk.Align.CENTER,
            visible=False,
        )
        self._num_pad_grid = grid
        section.append(grid)

        layout = (
            ('1', 0, 0), ('2', 0, 1), ('3', 0, 2),
            ('4', 1, 0), ('5', 1, 1), ('6', 1, 2),
            ('7', 2, 0), ('8', 2, 1), ('9', 2, 2),
            ('0', 3, 1),
        )
        for label, row, col in layout:
            btn = Gtk.Button(label=label)
            btn.set_size_request(52, 44)
            btn.add_css_class('flat')
            digit = label
            btn.connect('clicked', lambda _b, d=digit: self._press(f'digit_{d}'))
            grid.attach(btn, col, row, 1, 1)

        sep = Gtk.Separator()
        pos = 0
        child = self.outer_box.get_first_child()
        while child is not None:
            if child == self.channel_separator:
                break
            pos += 1
            child = child.get_next_sibling()
        self.outer_box.insert(sep, pos)
        self.outer_box.insert(section, pos + 1)
        self._num_pad_separator = sep
        self._num_pad_section = section

    def _on_num_pad_toggled(self, btn: Gtk.ToggleButton) -> None:
        self._num_pad_grid.set_visible(btn.get_active())

    # ------------------------------------------------------------------ #
    # Hold-to-repeat
    # ------------------------------------------------------------------ #

    _AUTOREPEAT_INITIAL_MS = 500
    _AUTOREPEAT_INTERVAL_MS = 150

    def _attach_autorepeat_to_held_buttons(self) -> None:
        # Apple TV's subprocess-per-press backend would queue ticks
        # faster than it can drain, leaving the TV firing keypresses
        # long after the button was released.
        if self.client.device.protocol == DeviceProtocol.APPLE_TV:
            return
        for widget, action in (
            (self.vol_up_button,   'volume_up'),
            (self.vol_down_button, 'volume_down'),
            (self.ch_up_button,    'channel_up'),
            (self.ch_down_button,  'channel_down'),
            (self.up_button,       'up'),
            (self.down_button,     'down'),
            (self.left_button,     'left'),
            (self.right_button,    'right'),
        ):
            self._attach_autorepeat(widget, action)

    def _attach_autorepeat(self, widget: Gtk.Widget, action: str) -> None:
        """Hold the button to repeat *action* after an initial delay."""
        state: dict[str, int] = {'source': 0}

        def stop() -> None:
            if state['source']:
                GLib.source_remove(state['source'])
                state['source'] = 0

        def tick() -> bool:
            self._press(action)
            return True

        def first_tick() -> bool:
            self._press(action)
            state['source'] = GLib.timeout_add(self._AUTOREPEAT_INTERVAL_MS, tick)
            return False

        def on_pressed(*_) -> None:
            stop()
            state['source'] = GLib.timeout_add(self._AUTOREPEAT_INITIAL_MS, first_tick)

        gesture = Gtk.GestureClick()
        gesture.set_button(0)
        gesture.connect('pressed',  on_pressed)
        gesture.connect('released', lambda *_: stop())
        gesture.connect('cancel',   lambda *_: stop())
        widget.add_controller(gesture)

    # ------------------------------------------------------------------ #
    # Key dispatch
    # ------------------------------------------------------------------ #

    def _press(self, action: str) -> None:
        """Send *action* to the device on the shared I/O worker."""
        submit(self.client.keypress, action)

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

    @Gtk.Template.Callback()
    def on_up_clicked(self, _btn: Gtk.Button) -> None:
        self._press('up')

    @Gtk.Template.Callback()
    def on_down_clicked(self, _btn: Gtk.Button) -> None:
        self._press('down')

    @Gtk.Template.Callback()
    def on_left_clicked(self, _btn: Gtk.Button) -> None:
        self._press('left')

    @Gtk.Template.Callback()
    def on_right_clicked(self, _btn: Gtk.Button) -> None:
        self._press('right')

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

    # ── Mode toggle ──────────────────────────────────────────────────────

    @Gtk.Template.Callback()
    def on_dpad_mode_toggled(self, btn: Gtk.ToggleButton) -> None:
        self.dpad_stack.set_visible_child_name('dpad' if btn.get_active() else 'trackpad')

    # ------------------------------------------------------------------ #
    # Keyboard dialog (built programmatically — too simple for a UI file)
    # ------------------------------------------------------------------ #

    def _show_keyboard_dialog(self) -> None:
        dialog = Adw.Dialog(title=_('Type Text'), content_width=360)

        entry = Gtk.Entry(placeholder_text=_('Type here…'), hexpand=True)

        def do_send(*_) -> None:
            text = entry.get_text()
            if text:
                self._press('text_' + urllib.parse.quote(text, safe=''))
            dialog.close()

        entry.connect('activate', do_send)

        header = Adw.HeaderBar()
        header.set_show_start_title_buttons(False)
        header.set_show_end_title_buttons(False)

        cancel_btn = Gtk.Button(label=_('Cancel'))
        cancel_btn.connect('clicked', lambda *_: dialog.close())
        header.pack_start(cancel_btn)

        send_btn = Gtk.Button(label=_('Send'))
        send_btn.add_css_class('suggested-action')
        send_btn.connect('clicked', do_send)
        header.pack_end(send_btn)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        box.set_margin_top(24)
        box.set_margin_bottom(24)
        box.set_margin_start(24)
        box.set_margin_end(24)
        box.append(entry)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header)
        toolbar_view.set_content(box)

        dialog.set_child(toolbar_view)
        dialog.present(self.get_root())
